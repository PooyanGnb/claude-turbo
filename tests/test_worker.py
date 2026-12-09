import threading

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
