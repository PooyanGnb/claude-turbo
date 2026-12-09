"""Run queued jobs one at a time, then deliver each result to its return URL."""

from __future__ import annotations

import logging
import threading

import httpx

from claude_turbo.config import Settings
from claude_turbo.drivers.base import Driver, DriverError
from claude_turbo.store import Job, Store
from claude_turbo.webhook import deliver

log = logging.getLogger("claude_turbo.worker")


class Worker:
    def __init__(
        self,
        store: Store,
        driver: Driver,
        settings: Settings,
        client: httpx.Client | None = None,
    ) -> None:
        self.store = store
        self.driver = driver
        self.settings = settings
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
        if self.settings.log_prompts:
            log.info("running %s prompt=%s", job.id, job.prompt)
        else:
            log.info("running %s chat=%s", job.id, job.chat)
        try:
            result = self.driver.run(
                job.prompt,
                timeout=self.settings.job_timeout_seconds,
                chat=job.chat,
            )
        except DriverError as exc:
            self.store.finish(job.id, status="failed", error=str(exc))
        except Exception as exc:
            log.exception("job %s failed", job.id)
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
        if error:
            log.warning("webhook for %s failed after %s attempts: %s", job.id, attempts, error)
        else:
            log.info("finished %s status=%s", job.id, finished.status)
