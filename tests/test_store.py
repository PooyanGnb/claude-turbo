from claude_turbo.store import IdempotencyConflict, Store
import pytest


def test_restart_fails_a_running_job(tmp_path) -> None:
    path = str(tmp_path / "jobs.db")
    store = Store(path)
    job = store.create_job(
        prompt="hello",
        return_url="https://example.test/hook",
        metadata={},
        idempotency_key=None,
    )
    assert store.claim_next().id == job.id
    store.close()

    reopened = Store(path)
    restored = reopened.get(job.id)
    assert restored is not None
    assert restored.status == "failed"
    assert restored.error == "worker restarted while job was running"
    reopened.close()


def test_idempotency_replays_the_same_body(tmp_path) -> None:
    store = Store(str(tmp_path / "jobs.db"))
    first = store.create_job(
        prompt="hello",
        return_url="https://example.test/hook",
        metadata={"source": "onboard"},
        idempotency_key="abc",
    )
    second = store.create_job(
        prompt="hello",
        return_url="https://example.test/hook",
        metadata={"source": "onboard"},
        idempotency_key="abc",
    )
    assert second.id == first.id
    with pytest.raises(IdempotencyConflict):
        store.create_job(
            prompt="other",
            return_url="https://example.test/hook",
            metadata={"source": "onboard"},
            idempotency_key="abc",
        )
    with pytest.raises(IdempotencyConflict):
        store.create_job(
            prompt="hello",
            return_url="https://example.test/hook",
            metadata={"source": "onboard"},
            idempotency_key="abc",
            chat="continue",
        )
    store.close()
