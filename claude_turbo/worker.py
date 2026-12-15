"""Run queued jobs one at a time, then deliver each result to its return URL."""

from __future__ import annotations

import logging
import threading
from datetime import datetime

import httpx

from claude_turbo.config import Settings
from claude_turbo.drivers.base import Driver, DriverError
from claude_turbo.request_log import RequestLog
from claude_turbo.store import Job, Store
from claude_turbo.webhook import deliver

log = logging.getLogger("claude_turbo.worker")


def job_duration_seconds(started_at: str | None, finished_at: str | None) -> float | None:
    if not started_at or not finished_at:
        return None
    start = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
    finish = datetime.fromisoformat(finished_at.replace("Z", "+00:00"))
    return max(0.0, (finish - start).total_seconds())


def format_job_log(
    job: Job,
    *,
    webhook_attempts: int,
    webhook_error: str | None,
    include_prompt: bool,
) -> str:
    """One log line: id, status, duration, and errors. The reply text is omitted."""
    parts = [job.id, f"status={job.status}"]
    duration = job_duration_seconds(job.started_at, job.finished_at)
    if duration is not None:
        parts.append(f"duration={duration:.1f}s")
    if job.error:
        parts.append(f"error={job.error}")
    if webhook_error:
        parts.append(f"webhook=failed after {webhook_attempts} attempts: {webhook_error}")
    else:
        parts.append("webhook=ok")
    if include_prompt:
        parts.append(f"prompt={job.prompt}")
    return " ".join(parts)


def console_status(line: str) -> None:
    print(line, flush=True)


class Worker:
    def __init__(
        self,
        store: Store,
        driver: Driver,
        settings: Settings,
        client: httpx.Client | None = None,
        request_log: RequestLog | None = None,
    ) -> None:
        self.store = store
        self.driver = driver
        self.settings = settings
        self.request_log = request_log
        self.client = client or httpx.Client(timeout=30.0)
        self._owns_client = client is None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self.run_forever,
            name="claude-turbo-worker",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        if self._owns_client:
            self.client.close()

    def run_forever(self) -> None:
        while not self._stop.is_set():
            if not self.step():
                self._stop.wait(0.2)

    def step(self) -> bool:
        job = self.store.claim_next()
        if job is None:
            return False
        self._execute(job)
        return True

    def _execute(self, job: Job) -> None:
        console_status(f"running {job.id}")
        try:
            self._run_and_deliver(job)
        finally:
            console_status("listening")

    def _run_and_deliver(self, job: Job) -> None:
        try:
            result = self.driver.run(
                job.prompt,
                timeout=self.settings.job_timeout_seconds,
                chat=job.chat,
            )
        except DriverError as exc:
            console_status(f"driver error: {exc}")
            self.store.finish(job.id, status="failed", error=str(exc))
        except Exception as exc:
            log.exception("job %s failed", job.id)
            console_status(f"driver error: {exc}")
            self.store.finish(job.id, status="failed", error=f"driver failed: {exc}")
        else:
            if not result or not result.strip():
                self.store.finish(job.id, status="failed", error="Claude returned an empty reply")
            else:
                self.store.finish(job.id, status="succeeded", result=result)
        finished = self.store.get(job.id)
        if finished is None:
            return
        attempts, error = deliver(
            finished.return_url,
            finished.as_dict(),
            self.settings.webhook_token,
            self.client,
        )
        self.store.record_webhook(job.id, attempts, error)
        recorded = self.store.get(job.id) or finished
        if self.request_log is not None:
            return_data = recorded.as_dict()
            self.request_log.write(
                event="finished",
                job_id=recorded.id,
                ip=recorded.client_ip,
                chat=recorded.chat,
                status=recorded.status,
                prompt=recorded.prompt,
                result=recorded.result,
                error=recorded.error,
                return_url=recorded.return_url,
                metadata=recorded.metadata,
                return_data=return_data,
                webhook_attempts=attempts,
                webhook_error=error,
            )
        log.info(
            "%s",
            format_job_log(
                recorded,
                webhook_attempts=attempts,
                webhook_error=error,
                include_prompt=self.settings.log_prompts,
            ),
        )
