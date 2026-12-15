"""HTTP API. POST a prompt and a return URL, then read the job or wait for the webhook."""

from __future__ import annotations

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.requests import Request

from claude_turbo.config import ReturnUrlError, Settings, check_return_url
from claude_turbo.drivers.base import Driver
from claude_turbo.request_log import RequestLog
from claude_turbo.store import IdempotencyConflict, Store
from claude_turbo.worker import Worker


class CreateJobBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str
    return_url: str
    chat: Literal["new", "continue"] = "new"
    metadata: dict[str, Any] = Field(default_factory=dict)


def create_app(
    settings: Settings,
    store: Store,
    driver: Driver,
    *,
    http_client: httpx.Client | None = None,
    start_worker: bool = True,
) -> FastAPI:
    requests = RequestLog(settings.request_log)
    worker = Worker(store, driver, settings, client=http_client, request_log=requests)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        print(
            f"claude-turbo listening on http://{settings.host}:{settings.port} "
            f"(driver={settings.driver})",
            flush=True,
        )
        if settings.request_log:
            print(f"request log {settings.request_log}", flush=True)
        if not settings.allowlist:
            print(
                "warning: return URL allowlist is empty; any http or https URL is accepted",
                flush=True,
            )
        if start_worker:
            worker.start()
        for job in store.interrupted:
            requests.write(
                event="finished",
                job_id=job.id,
                ip=job.client_ip,
                chat=job.chat,
                status=job.status,
                prompt=job.prompt,
                result=job.result,
                error=job.error,
            )
        store.interrupted = []
        yield
        if start_worker:
            worker.stop()

    app = FastAPI(
        title="claude-turbo",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.worker = worker
    app.state.settings = settings

    def token_ok(authorization: str | None) -> bool:
        if not authorization:
            return False
        expected = f"Bearer {settings.api_token}"
        if len(authorization) != len(expected):
            return False
        return secrets.compare_digest(authorization, expected)

    def authorized(authorization: Annotated[str | None, Header()] = None) -> None:
        if not token_ok(authorization):
            raise HTTPException(status_code=401, detail="invalid token")

    @app.middleware("http")
    async def require_token(request: Request, call_next):
        if not token_ok(request.headers.get("authorization")):
            requests.write(
                event="rejected",
                ip=_client_ip(request),
                method=request.method,
                path=request.url.path,
                status=401,
            )
            return JSONResponse(status_code=401, content={"detail": "invalid token"})
        return await call_next(request)

    @app.get("/health")
    def health(_: None = Depends(authorized)) -> dict[str, str]:
        return {"status": "ok", "driver": settings.driver}

    @app.post("/v1/jobs", status_code=202)
    def create_job(
        body: CreateJobBody,
        request: Request,
        _: None = Depends(authorized),
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ) -> dict[str, str]:
        ip = _client_ip(request)
        prompt = body.prompt.strip()
        if not prompt:
            requests.write(event="rejected", ip=ip, path="/v1/jobs", status=422, detail="prompt is empty")
            raise HTTPException(status_code=422, detail="prompt is empty")
        try:
            check_return_url(body.return_url, settings.allowlist)
        except ReturnUrlError as exc:
            requests.write(
                event="rejected",
                ip=ip,
                path="/v1/jobs",
                status=422,
                detail=str(exc),
                prompt=prompt,
            )
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        key = idempotency_key.strip() if idempotency_key else None
        prior = store.find_idempotency(key) if key else None
        try:
            job = store.create_job(
                prompt=prompt,
                return_url=body.return_url.strip(),
                metadata=body.metadata,
                idempotency_key=key or None,
                chat=body.chat,
                client_ip=ip if prior is None else "",
            )
        except IdempotencyConflict as exc:
            requests.write(
                event="rejected",
                ip=ip,
                path="/v1/jobs",
                status=409,
                detail="idempotency key already used with a different request",
                prompt=prompt,
            )
            raise HTTPException(
                status_code=409,
                detail="idempotency key already used with a different request",
            ) from exc
        response = {"id": job.id, "status": job.status, "chat": job.chat}
        record = {
            "job_id": job.id,
            "ip": ip,
            "chat": job.chat,
            "prompt": prompt,
            "return_url": job.return_url,
            "metadata": job.metadata,
            "response": response,
        }
        if prior is not None:
            requests.write(event="replayed", **record)
        else:
            requests.write(event="accepted", **record)
        return response

    @app.get("/v1/jobs/{job_id}")
    def read_job(job_id: str, _: None = Depends(authorized)) -> dict:
        job = store.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="job not found")
        return job.as_dict()

    return app


def _client_ip(request: Request) -> str:
    if request.client is None:
        return ""
    return request.client.host or ""
