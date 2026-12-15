import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from claude_turbo.app import create_app
from claude_turbo.config import Settings
from claude_turbo.drivers.fake import FakeDriver
from claude_turbo.store import Store


@pytest.fixture
def stack(tmp_path):
    cfg = Settings(
        host="127.0.0.1",
        port=8787,
        api_token="test-token",
        webhook_token="",
        allowlist=(),
        job_timeout_seconds=5,
        driver="fake",
        database=str(tmp_path / "jobs.db"),
        log_prompts=False,
        claude_path="",
        request_log=str(tmp_path / "requests.log"),
    )
    store = Store(cfg.database)
    http = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200)))
    app = create_app(cfg, store, FakeDriver(), http_client=http, start_worker=False)
    with TestClient(app) as client:
        yield client, app, store
    store.close()


def test_every_request_needs_a_token(stack) -> None:
    client, _, _ = stack
    for path in ("/health", "/v1/jobs", "/docs", "/openapi.json", "/no-such"):
        assert client.get(path).status_code == 401
    wrong = client.get("/health", headers={"Authorization": "Bearer wrong"})
    assert wrong.status_code == 401
    health = client.get("/health", headers={"Authorization": "Bearer test-token"})
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "driver": "fake"}
    assert client.get("/docs", headers={"Authorization": "Bearer test-token"}).status_code == 404


def test_create_and_read_job(stack) -> None:
    client, app, _ = stack
    created = client.post(
        "/v1/jobs",
        headers={"Authorization": "Bearer test-token"},
        json={
            "prompt": "  hello  ",
            "return_url": "https://example.test/hook",
            "metadata": {"source": "onboard"},
        },
    )
    assert created.status_code == 202
    body = created.json()
    assert body["status"] == "queued"
    assert body["id"].startswith("job_")

    queued = client.get(f"/v1/jobs/{body['id']}", headers={"Authorization": "Bearer test-token"})
    assert queued.status_code == 200
    assert queued.json()["status"] == "queued"
    assert queued.json()["result"] is None
    assert "prompt" not in queued.json()

    assert app.state.worker.step() is True
    done = client.get(f"/v1/jobs/{body['id']}", headers={"Authorization": "Bearer test-token"})
    assert done.json()["status"] == "succeeded"
    assert done.json()["result"] == "fake-driver: hello"
    assert done.json()["metadata"] == {"source": "onboard"}
    assert done.json()["chat"] == "new"


def test_auth_and_validation(stack) -> None:
    client, _, _ = stack
    assert client.post("/v1/jobs", json={"prompt": "x", "return_url": "https://a.test"}).status_code == 401
    assert (
        client.post(
            "/v1/jobs",
            headers={"Authorization": "Bearer wrong"},
            json={"prompt": "x", "return_url": "https://a.test"},
        ).status_code
        == 401
    )
    empty = client.post(
        "/v1/jobs",
        headers={"Authorization": "Bearer test-token"},
        json={"prompt": "   ", "return_url": "https://a.test"},
    )
    assert empty.status_code == 422
    bad_url = client.post(
        "/v1/jobs",
        headers={"Authorization": "Bearer test-token"},
        json={"prompt": "x", "return_url": "not a url"},
    )
    assert bad_url.status_code == 422
    missing = client.get("/v1/jobs/job_missing", headers={"Authorization": "Bearer test-token"})
    assert missing.status_code == 404


def test_allowlist_rejects_other_hosts(tmp_path) -> None:
    cfg = Settings(
        host="127.0.0.1",
        port=8787,
        api_token="test-token",
        webhook_token="",
        allowlist=("onboard.example",),
        job_timeout_seconds=5,
        driver="fake",
        database=str(tmp_path / "jobs.db"),
        log_prompts=False,
        claude_path="",
        request_log=str(tmp_path / "requests.log"),
    )
    store = Store(cfg.database)
    app = create_app(cfg, store, FakeDriver(), start_worker=False)
    with TestClient(app) as client:
        rejected = client.post(
            "/v1/jobs",
            headers={"Authorization": "Bearer test-token"},
            json={"prompt": "x", "return_url": "https://other.example/hook"},
        )
        assert rejected.status_code == 422
        accepted = client.post(
            "/v1/jobs",
            headers={"Authorization": "Bearer test-token"},
            json={"prompt": "x", "return_url": "https://onboard.example/hook"},
        )
        assert accepted.status_code == 202
    store.close()


def test_continue_chat(stack) -> None:
    client, app, _ = stack
    created = client.post(
        "/v1/jobs",
        headers={"Authorization": "Bearer test-token"},
        json={
            "prompt": "keep going",
            "return_url": "https://example.test/hook",
            "chat": "continue",
        },
    )
    assert created.status_code == 202
    assert created.json()["chat"] == "continue"
    assert app.state.worker.step() is True
    assert app.state.worker.driver.chats == ["continue"]
    rejected = client.post(
        "/v1/jobs",
        headers={"Authorization": "Bearer test-token"},
        json={"prompt": "x", "return_url": "https://example.test/hook", "chat": "other"},
    )
    assert rejected.status_code == 422


def test_idempotency_key(stack) -> None:
    client, _, _ = stack
    headers = {"Authorization": "Bearer test-token", "Idempotency-Key": "same"}
    payload = {"prompt": "hello", "return_url": "https://example.test/hook"}
    first = client.post("/v1/jobs", headers=headers, json=payload)
    second = client.post("/v1/jobs", headers=headers, json=payload)
    assert first.json()["id"] == second.json()["id"]
    conflict = client.post(
        "/v1/jobs",
        headers=headers,
        json={"prompt": "different", "return_url": "https://example.test/hook"},
    )
    assert conflict.status_code == 409


def test_request_log_stores_ip_prompt_and_result(stack) -> None:
    client, app, _ = stack
    denied = client.get("/health")
    assert denied.status_code == 401
    created = client.post(
        "/v1/jobs",
        headers={"Authorization": "Bearer test-token"},
        json={
            "prompt": "who is out",
            "return_url": "https://example.test/hook",
            "chat": "new",
        },
    )
    assert created.status_code == 202
    assert app.state.worker.step() is True
    records = [
        json.loads(line)
        for line in Path(app.state.settings.request_log).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert any(row["event"] == "rejected" and row["status"] == 401 and row["ip"] for row in records)
    accepted = next(row for row in records if row["event"] == "accepted")
    finished = next(row for row in records if row["event"] == "finished")
    assert accepted["ip"]
    assert accepted["prompt"] == "who is out"
    assert finished["job_id"] == accepted["job_id"]
    assert finished["ip"] == accepted["ip"]
    assert finished["status"] == "succeeded"
    assert finished["result"] == "fake-driver: who is out"
    assert finished["prompt"] == "who is out"
    assert finished["return_url"] == "https://example.test/hook"
    assert finished["return_data"]["id"] == accepted["job_id"]
    assert finished["return_data"]["result"] == "fake-driver: who is out"
    assert accepted["response"]["status"] == "queued"
