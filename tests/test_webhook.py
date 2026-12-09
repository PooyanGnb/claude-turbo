import httpx

from claude_turbo.webhook import deliver


def test_retries_server_errors_then_succeeds() -> None:
    calls = {"n": 0}
    delays: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        assert request.headers["X-Claude-Turbo-Token"] == "secret"
        if calls["n"] < 3:
            return httpx.Response(500)
        return httpx.Response(200)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    attempts, error = deliver(
        "https://example.test/hook",
        {"id": "job_1", "status": "succeeded"},
        "secret",
        client,
        sleep=delays.append,
    )
    assert attempts == 3
    assert error is None
    assert delays == [2, 5]


def test_client_error_is_not_retried() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        del request
        calls["n"] += 1
        return httpx.Response(400)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    attempts, error = deliver(
        "https://example.test/hook",
        {"id": "job_1"},
        "",
        client,
        sleep=lambda delay: None,
    )
    assert attempts == 1
    assert error == "HTTP 400"
    assert calls["n"] == 1
