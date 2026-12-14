# Architecture

## Goal

Replace direct Claude API calls from onboard and the agent panel with one office laptop running Claude Desktop.

A caller sends:

- the prompt
- a return URL

This app answers immediately with a job id, runs that prompt inside Claude Desktop, then POSTs the reply to the return URL.

Claude Desktop is the worker because it already has computer use, connectors, and Claude in Chrome. Rebuilding that on the Messages API would mean owning screenshots, clicks, browser tools, and permissions ourselves. The desktop app already does that, and it is the experience we want to keep.

## Hard limits

These shape every later choice.

**No public "send this prompt" API.** Claude Desktop does not offer a supported local endpoint for submitting a chat. The app has to drive the window. A Claude Desktop update can break the driver. The driver stays behind one interface so a break is a driver fix, not an API change.

**Interactive session only.** UI automation runs in the logged-in user session. Session 0 (a Windows service) cannot focus Claude's window or send keys. Task Scheduler starts a watcher at logon. The watcher starts the server again after any exit, for as long as that user stays logged on. The screen stays on, the session stays unlocked, and a dedicated office user owns the laptop.

**One job at a time.** One desktop, one Claude window, one keyboard. A second prompt would fight the first for the input box. Extra callers wait in a queue. Parallel work means another laptop, not another thread.

**Windows computer use needs the screen.** Anthropic documents background computer use for macOS. On Windows, Claude Desktop can hide other windows while it works, and the PC has to stay awake with the app open. Do not use this laptop for normal office work during jobs.

**Computer use is permissioned.** The first time Claude needs an app, it asks. Unattended jobs stall on that dialog. Before going live, run a setup session that approves Chrome and the other apps the prompts will touch.

**The laptop can act on the office.** A prompt, or text on a webpage Claude reads, can make Claude click, browse, or open files. Use a dedicated Windows user, a work-only Chrome profile, and no personal or finance logins on this machine. Every API call needs a bearer token. The listen port is `0.0.0.0:8787`. Websites on a VPS call this laptop over the internet. The token is what stops everyone else from submitting a prompt.

## Components

```
                    HTTP
 ┌──────────────┐   POST /v1/jobs    ┌─────────────────────────────┐
 │ onboard      │ ─────────────────> │ FastAPI                      │
 │ agent panel  │ <───────────────── │  auth, validate, enqueue    │
 └──────────────┘   202 + job id     └─────────────┬───────────────┘
        ▲                                          │
        │ POST return_url                          ▼
        │ { id, status, result }            ┌─────────────┐
        └───────────────────────────────────│ SQLite      │
                                            │ job queue   │
                                            └──────┬──────┘
                                                   │ one worker
                                                   ▼
                                            ┌─────────────┐
                                            │ Driver      │
                                            │ UI Automation│
                                            └──────┬──────┘
                                                   ▼
                                            ┌─────────────┐
                                            │ Claude      │
                                            │ Desktop     │
                                            │ Cowork      │
                                            └─────────────┘
```

| Component | Responsibility |
|---|---|
| FastAPI app | Auth, request checks, `POST /v1/jobs`, `GET /v1/jobs/{id}` |
| SQLite | Durable queue. A restart does not drop a job that was accepted |
| Worker | Takes the oldest queued job, refuses to start another until it finishes |
| Driver | Puts the prompt into Claude Desktop and reads the reply |
| Webhook client | POSTs the outcome to `return_url`, retries on network failure |

Python 3.12 is the language because the project is Python and the Windows UI libraries we need are available there. FastAPI is the HTTP layer because the contract is a small JSON API with typed bodies. uvicorn serves it. SQLite is enough: one writer, one machine, no separate database to keep alive. `httpx` sends the webhook.

## Desktop driver

Version 1 uses **Windows UI Automation** through `pywinauto`:

1. Find the Claude Desktop window.
2. Focus the Cowork composer.
3. Paste the prompt (clipboard, so Unicode survives).
4. Submit it.
5. Wait until generation finishes.
6. Read the last assistant message.

Paste instead of typing. Typing is slow and mangles non-Latin text.

UI Automation on Electron is uneven. If the spike cannot read the reply text, the second driver attaches to Claude's main-process debugger and reads the page from there:

1. Turn on DevTools in Claude's developer settings so the Developer menu exists.
2. Open **Developer → Enable Main Process Debugger** once (UI Automation can click that menu).
3. Connect to the Node inspector on `127.0.0.1:9229`.
4. From the main process, run JavaScript in the Claude webview and read the last message.

Do not launch Claude with `--remote-debugging-port`. Current builds exit unless `CLAUDE_CDP_AUTH` carries a short-lived signature from Anthropic. The inspector path above is the one that does not need that flag.

The API does not care which driver is active. Both implement `submit(prompt, chat)` and `wait_for_reply(timeout)`. `chat` is `new` or `continue`.

`driver = "auto"` picks `windows` on Windows and `fake` everywhere else. The fake driver returns a stand-in reply so the queue and webhook can run before the laptop is checked. Selectors for the real window are the part Phase 1 will correct; see question 12 in [questions.md](questions.md).

## Job lifecycle

1. Caller sends `POST /v1/jobs` with a bearer token.
2. The app checks the token, the prompt, and the return URL. An empty allowlist accepts any `http` or `https` URL. A non-empty allowlist must include that host.
3. It stores a row with status `queued` and returns `202`.
4. The worker sets status `running`, calls the driver, and waits. `chat` is `new` or `continue`. `new` asks the current Claude chat to close the Chrome tabs that chat opened, waits for that reply, then starts a new Claude chat. Tabs that were already open before that chat stay open, and Chrome is not quit. `continue` leaves the Chrome tabs alone and pastes into the chat already on screen. There is one window, so `continue` follows whatever chat is open, which is the previous job's chat when jobs run one after another.
5. On success it stores the text and sets `succeeded`. On timeout or a driver error it sets `failed` and stores the reason.
6. It POSTs the outcome to `return_url`. Delivery failure does not change the job result. The attempt count and last error are stored, and the client retries with backoff.
7. `GET /v1/jobs/{id}` always returns the stored job, so a caller can recover if the webhook was missed.

Suggested timeout for a job is 12 minutes, configurable. A job that is still `running` after a process restart is marked `failed` with reason `worker restarted while job was running`. Claude may still be finishing that turn; the next job starts a new turn only after the driver sees an idle composer.

## API

The caller contract for onboard and the agent panel is in [api.md](api.md).

`Authorization: Bearer <token>` on every request. A missing or wrong token is `401`, including `/health` and any unknown path. The interactive docs and OpenAPI schema are not served. The token lives in a local config file that is not committed.

### Create a job

`POST /v1/jobs`

```json
{
  "prompt": "Open the roster page and list who is out today.",
  "return_url": "https://onboard.example/hooks/claude",
  "chat": "new",
  "metadata": { "source": "onboard", "request_id": "abc" }
}
```

`metadata` is optional and is copied into the webhook unchanged. `chat` is optional and defaults to `new`. The other value is `continue`.

`202 Accepted`

```json
{
  "id": "job_01h...",
  "status": "queued",
  "chat": "new"
}
```

`401` bad token. `422` missing prompt or return URL not on the allowlist.

An optional `Idempotency-Key` header returns the original job if the same key is posted again.

### Read a job

`GET /v1/jobs/{id}`

```json
{
  "id": "job_01h...",
  "status": "succeeded",
  "result": "Three people are out today: ...",
  "error": null,
  "chat": "new",
  "metadata": { "source": "onboard", "request_id": "abc" },
  "created_at": "2026-12-09T00:00:00Z",
  "finished_at": "2026-12-09T00:02:10Z"
}
```

`status` is `queued`, `running`, `succeeded`, or `failed`.

### Health

`GET /health` uses the same bearer token. It returns `{"status": "ok", "driver": "fake"}` so you can check that the port is open. `driver` is the resolved driver name.

### Webhook

`POST` to the job's `return_url`. Same JSON shape as the GET body. Header `X-Claude-Turbo-Token` carries a shared secret when one is configured, so the caller can reject forged callbacks.

Retries: 5 attempts. The first is immediate. The waits before the later attempts are 2s, 5s, 15s, and 30s. Retry only on connection errors and HTTP 408, 429, and 5xx.

## Config

A local `config.toml`, not committed. `config.example.toml` lists every key. Defaults match [questions.md](questions.md):

- listen `0.0.0.0:8787` (all interfaces, so a router forward has something to hit)
- API bearer token (required; the example value `change-me` is rejected)
- webhook shared secret (empty omits the header)
- return URL allowlist (empty allows any `http` or `https` URL)
- job timeout seconds (720)
- driver (`auto`, `fake`, or `windows`)
- path to Claude Desktop (empty uses the newest `app-*` install under `%LOCALAPPDATA%\AnthropicClaude` and starts it when the window is closed)
- log file (default `claude-turbo.log`; prompt text only when `log_prompts` is true)
- request log (default `claude-turbo-requests.log`): one JSON object per line with the caller IP, the prompt, and the result

## What this app does not do

- It does not call the Claude Messages API.
- It does not run two prompts at once.
- It does not accept calls without the bearer token, including when the listen port is forwarded.
- It does not approve new computer-use permission dialogs by itself. Those are a setup step.
- It does not stream tokens. Callers get the finished reply.
