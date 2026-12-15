# API for other platforms

This is the contract for onboard, the agent panel, and any other platform that wants Claude Desktop on the office laptop to do the work. Those platforms call this HTTP API. They do not call the Claude Messages API.

The laptop runs one job at a time. `POST /v1/jobs` accepts the work and returns immediately. The reply arrives later, either as a POST to the `return_url` you sent, or from `GET /v1/jobs/{id}`.

Base URL today:

```text
http://217.7.197.71:8787
```

There is no domain and no TLS yet. Send the bearer token only to this host.

## Auth

Every request needs this header, including health checks and unknown paths:

```text
Authorization: Bearer <api_token>
```

`api_token` is the value in the laptop's `config.toml`. It is not in git. A missing or wrong token is `401`:

```json
{ "detail": "invalid token" }
```

The header must be the scheme `Bearer`, one space, then the token. Extra JSON fields on a body are rejected.

## POST /v1/jobs

Create a job.

```http
POST /v1/jobs
Authorization: Bearer <api_token>
Content-Type: application/json
Idempotency-Key: optional-stable-key
```

```json
{
  "prompt": "Open the roster page and list who is out today.",
  "return_url": "https://onboard.example/hooks/claude",
  "chat": "new",
  "metadata": { "source": "onboard", "request_id": "abc" }
}
```

| Field | Required | Meaning |
|---|---|---|
| `prompt` | yes | Text pasted into Claude Desktop. Blank text is `422`. Leading and trailing space is removed. |
| `return_url` | yes | Where the finished job is POSTed. Must be `http` or `https`. |
| `chat` | no | `new` or `continue`. Omitted means `new`. |
| `metadata` | no | JSON object. Copied into the webhook and the GET body unchanged. Use it for your own id. |

`chat` `new` asks the current Claude chat to close the Chrome tabs that chat opened, then starts a new Claude chat. Tabs that were already open before that chat stay open. `chat` `continue` pastes into the chat already on screen and leaves Chrome tabs alone. One laptop means `continue` follows whatever chat is open, which is the previous job when jobs run one after another.

`202 Accepted` means the job is queued. It is not the reply.

```json
{
  "id": "job_9d4fbe3d05334594ad759cb58b1627cf",
  "status": "queued",
  "chat": "new"
}
```

Save `id`. You need it if the webhook does not arrive.

| Status | When |
|---|---|
| `401` | Missing or wrong bearer token. |
| `409` | The same `Idempotency-Key` was sent again with a different prompt, return URL, metadata, or `chat`. |
| `422` | The prompt is empty, the return URL is not `http` or `https`, or that host is not on the allowlist. |

An empty allowlist accepts any `http` or `https` URL. That is the current setting. When a host list is configured, `return_url` must use one of those hosts.

Send the same `Idempotency-Key` when you retry a POST that might have succeeded. The same key and the same body return the original job again, still as `202`.

## GET /v1/jobs/{id}

Read the stored job. Use this when the webhook is late or never arrives.

```http
GET /v1/jobs/job_9d4fbe3d05334594ad759cb58b1627cf
Authorization: Bearer <api_token>
```

```json
{
  "id": "job_9d4fbe3d05334594ad759cb58b1627cf",
  "status": "succeeded",
  "result": "Claude responded: pong\npong",
  "error": null,
  "chat": "new",
  "metadata": { "source": "onboard", "request_id": "abc" },
  "created_at": "2026-12-10T12:00:00Z",
  "finished_at": "2026-12-10T12:01:10Z"
}
```

| Field | Meaning |
|---|---|
| `status` | `queued`, `running`, `succeeded`, or `failed`. |
| `result` | Claude's reply when `status` is `succeeded`. `null` until then. The text can include window labels around the reply. Read the reply from that text. |
| `error` | Why the job failed. `null` on success. |
| `metadata` | The object you sent. |
| `created_at`, `finished_at` | UTC timestamps. `finished_at` is `null` until the job ends. |

The prompt is not in this body.

`404` means that id is not on the laptop:

```json
{ "detail": "job not found" }
```

## GET /health

Check that the laptop is listening.

```http
GET /health
Authorization: Bearer <api_token>
```

```json
{ "status": "ok", "driver": "windows" }
```

`driver` is `windows` on the office laptop. `fake` means this process is not driving Claude Desktop.

## Webhook

When the job finishes, the laptop POSTs the same JSON shape as `GET /v1/jobs/{id}` to the job's `return_url`.

```http
POST /hooks/claude
Content-Type: application/json
X-Claude-Turbo-Token: <webhook_token>
```

`X-Claude-Turbo-Token` is sent only when `webhook_token` is set on the laptop. It is empty today, so the header is omitted. When a shared secret is agreed, require that header and reject any other value.

Your endpoint should return `200`–`299`. The laptop retries on connection errors and on HTTP `408`, `429`, and `500`–`599`. It tries 5 times. The first try is immediate. The waits before the later tries are 2 seconds, 5 seconds, 15 seconds, and 30 seconds. Any other HTTP status is not retried. Redirects are not followed.

A failed webhook does not change the job. `status` stays `succeeded` or `failed`. Recover with `GET /v1/jobs/{id}`.

## What a platform should do

1. POST the prompt, your webhook URL, and `metadata` that contains your own request id.
2. Treat `202` as accepted. Store `id`. Show the user that the work is queued, not finished.
3. Accept the webhook, check the token when one is configured, and store `result` or `error` against the job id and your `metadata`.
4. If the webhook does not arrive, GET the job until `status` is `succeeded` or `failed`.

The 12-minute limit starts when the laptop starts that job, not when you POST. Jobs wait in a queue, one at a time. Do not give up at 12 minutes from the POST. Wait for the webhook, and keep GET as the backup.

Use `chat` `new` for a task that must not see the previous conversation. Use `continue` only when you need the chat that is already on the laptop screen.

`result` on a real laptop is Claude's own text, sometimes with extra window labels. A reply that starts with `fake-driver:` is the stand-in driver, not Claude.

## Request log

The laptop appends one JSON object per line to `claude-turbo-requests.log` (or the `request_log` path in `config.toml`). An accepted line stores the caller IP, the prompt, `return_url`, `metadata`, and the `202` body. A finished line stores those plus `result`, `error`, and `return_data`, which is the JSON posted to `return_url`. A rejected call is recorded with the IP and the status. The bearer token is not written. This file is on the laptop. It is not part of the webhook.

## Errors you can show

| `error` | What happened |
|---|---|
| `worker restarted while job was running` | The laptop process stopped while this job was running. Send a new job. |
| `Claude Desktop window not found` | Claude was not open and could not be attached. |
| `Claude Desktop was not found` | The Claude install path is missing. |
| `Claude Desktop did not become ready` | Claude was started and the composer did not appear within 60 seconds. |
| `could not start a new Claude chat` | `chat` was `new` and the New chat control was not found. |
| `timed out waiting for Claude reply; the window text did not change` | The wait reached the job limit before a new reply was visible. |
| `Claude returned an empty reply` | The window changed and the text that was read was blank. |
