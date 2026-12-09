import logging
import threading
from dataclasses import replace

import httpx

from claude_turbo.config import Settings
from claude_turbo.drivers.base import DriverError
from claude_turbo.drivers.fake import FakeDriver
from claude_turbo.store import Store
from claude_turbo.worker import Worker


def settings(tmp_path) -> Settings:
    return Settings(
        host="127.0.0.1",
        port=8787,
        api_token="test-token",
        webhook_token="hook-secret",
        allowlist=(),
        job_timeout_seconds=5,
        driver="fake",
        database=str(tmp_path / "jobs.db"),
        log_prompts=False,
        claude_path="",
    )


def ok_client() -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200)))


def test_step_delivers_the_fake_reply(tmp_path) -> None:
    store = Store(str(tmp_path / "jobs.db"))
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        bodies.append(json.loads(request.content))
        assert request.headers["X-Claude-Turbo-Token"] == "hook-secret"
        return httpx.Response(200)

    driver = FakeDriver()
    worker = Worker(
        store,
        driver,
        settings(tmp_path),
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    job = store.create_job(
        prompt="hello",
        return_url="https://example.test/hook",
        metadata={"source": "onboard"},
        idempotency_key=None,
    )
    assert worker.step() is True
    finished = store.get(job.id)
    assert finished is not None
    assert finished.status == "succeeded"
    assert finished.result == "fake-driver: hello"
    assert finished.webhook_attempts == 1
    assert finished.webhook_error is None
    assert bodies[0]["id"] == job.id
    assert "prompt" not in bodies[0]
    assert driver.prompts == ["hello"]
    assert driver.chats == ["new"]
    store.close()


def test_driver_error_fails_the_job(tmp_path) -> None:
    store = Store(str(tmp_path / "jobs.db"))

    class Broken(FakeDriver):
        def run(self, prompt: str, timeout: float, *, chat: str = "new") -> str:
            del prompt, timeout, chat
            raise DriverError("Claude Desktop window not found")

    worker = Worker(store, Broken(), settings(tmp_path), client=ok_client())
    job = store.create_job(
        prompt="hello",
        return_url="https://example.test/hook",
        metadata={},
        idempotency_key=None,
    )
    worker.step()
    finished = store.get(job.id)
    assert finished is not None
    assert finished.status == "failed"
    assert finished.error == "Claude Desktop window not found"
    assert finished.webhook_attempts == 1
    store.close()


def test_one_job_runs_at_a_time(tmp_path) -> None:
    store = Store(str(tmp_path / "jobs.db"))

    class Gate(FakeDriver):
        def __init__(self) -> None:
            super().__init__()
            self.entered = threading.Event()
            self.release = threading.Event()

        def run(self, prompt: str, timeout: float, *, chat: str = "new") -> str:
            self.entered.set()
            assert self.release.wait(timeout=2)
            return super().run(prompt, timeout, chat=chat)

    driver = Gate()
    worker = Worker(store, driver, settings(tmp_path), client=ok_client())
    first = store.create_job(
        prompt="one",
        return_url="https://example.test/hook",
        metadata={},
        idempotency_key=None,
    )
    second = store.create_job(
        prompt="two",
        return_url="https://example.test/hook",
        metadata={},
        idempotency_key=None,
    )
    worker.start()
    try:
        assert driver.entered.wait(timeout=2)
        statuses = {
            store.get(first.id).status,
            store.get(second.id).status,
        }
        assert statuses == {"running", "queued"}
    finally:
        driver.release.set()
        worker.stop()
    store.close()


def test_job_log_omits_prompt_and_reply(tmp_path, caplog) -> None:
    caplog.set_level(logging.INFO, logger="claude_turbo.worker")
    store = Store(str(tmp_path / "jobs.db"))
    worker = Worker(store, FakeDriver(), settings(tmp_path), client=ok_client())
    prompt = "office roster secret"
    store.create_job(
        prompt=prompt,
        return_url="https://example.test/hook",
        metadata={},
        idempotency_key=None,
    )
    worker.step()
    text = caplog.text
    assert "status=succeeded" in text
    assert "duration=" in text
    assert "webhook=ok" in text
    assert prompt not in text
    assert "fake-driver" not in text
    store.close()


def test_job_log_includes_prompt_when_configured(tmp_path, caplog) -> None:
    caplog.set_level(logging.INFO, logger="claude_turbo.worker")
    store = Store(str(tmp_path / "jobs.db"))
    cfg = replace(settings(tmp_path), log_prompts=True)
    worker = Worker(store, FakeDriver(), cfg, client=ok_client())
    store.create_job(
        prompt="office roster secret",
        return_url="https://example.test/hook",
        metadata={},
        idempotency_key=None,
    )
    worker.step()
    assert "prompt=office roster secret" in caplog.text
    assert "fake-driver" not in caplog.text
    store.close()


def test_job_log_records_webhook_failure(tmp_path, caplog) -> None:
    caplog.set_level(logging.INFO, logger="claude_turbo.worker")
    store = Store(str(tmp_path / "jobs.db"))
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(400)))
    worker = Worker(store, FakeDriver(), settings(tmp_path), client=client)
    store.create_job(
        prompt="hello",
        return_url="https://example.test/hook",
        metadata={},
        idempotency_key=None,
    )
    worker.step()
    assert "status=succeeded" in caplog.text
    assert "webhook=failed after 1 attempts: HTTP 400" in caplog.text
    store.close()
    client.close()


def test_console_status_for_success_and_driver_error(tmp_path, capsys) -> None:
    store = Store(str(tmp_path / "jobs.db"))
    worker = Worker(store, FakeDriver(), settings(tmp_path), client=ok_client())
    job = store.create_job(
        prompt="hello",
        return_url="https://example.test/hook",
        metadata={},
        idempotency_key=None,
    )
    worker.step()
    success = capsys.readouterr().out
    assert f"running {job.id}" in success
    assert "listening" in success
    assert "driver error" not in success

    class Broken(FakeDriver):
        def run(self, prompt: str, timeout: float, *, chat: str = "new") -> str:
            del prompt, timeout, chat
            raise DriverError("Claude Desktop window not found")

    worker.driver = Broken()
    failed = store.create_job(
        prompt="again",
        return_url="https://example.test/hook",
        metadata={},
        idempotency_key=None,
    )
    worker.step()
    failure = capsys.readouterr().out
    assert f"running {failed.id}" in failure
    assert "driver error: Claude Desktop window not found" in failure
    assert "listening" in failure
    store.close()
