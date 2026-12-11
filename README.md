# claude-turbo

A Python app for a dedicated Windows office laptop. It listens on the office network, accepts a prompt and a return URL, drives **Claude Desktop** (Cowork, with computer use), and posts Claude's reply to that URL.

Callers such as onboard and the agent panel talk to this app the way they would talk to a small job API. They do not call the Claude Messages API. The request and webhook contract is in [docs/api.md](docs/api.md). Claude Desktop stays open on the laptop and does the real work: Chrome, links, files, and the other desktop tools already set up there.

```
caller                    this laptop                         caller
  |                            |                                |
  |  POST /v1/jobs             |                                |
  |  prompt + return_url       |                                |
  |--------------------------->|                                |
  |  202 { id, status }        |                                |
  |<---------------------------|                                |
  |                            | paste prompt into Claude       |
  |                            | Desktop, wait for the reply    |
  |                            |                                |
  |                            |  POST return_url               |
  |                            |  { id, status, result }        |
  |                            |------------------------------->|
```

## Stack

| Piece | Choice |
|---|---|
| Language | Python 3.12 on Windows |
| HTTP API | FastAPI + uvicorn |
| Jobs | SQLite queue, one job at a time |
| Desktop driver | Windows UI Automation first (`pywinauto`), Node inspector only if that cannot read the reply |
| Callbacks | `httpx`, with retries |
| How it stays running | Logon task. A watcher starts the server again after any exit while that user stays logged on |

Why these, and the limits of driving Claude Desktop, are in [docs/architecture.md](docs/architecture.md). The build order is in [docs/roadmap.md](docs/roadmap.md). Facts we do not know yet, and the default the code uses for each one, are in [docs/questions.md](docs/questions.md).

## Office laptop rules

The app has to run in a logged-in desktop session. A Windows service cannot type into Claude Desktop. The laptop stays awake, unlocked, and logged into a dedicated office account. Claude Desktop stays open. On Windows, computer use uses the screen while a job runs, so this machine is for this service, not for someone working at the same time.

## Known so far

The office machine is a Windows laptop with Claude Desktop and Chrome installed. The plan is Pro ($20). Computer use must be on. The screen stays on. VPS websites call this laptop over the internet on port `8787`. A job may run 12 minutes, and each request chooses a new Claude chat or the one already open.

The laptop is Windows 11. Its Wi-Fi address is `192.168.2.33` and its public address is `217.7.197.71`. A continue job, a new chat, and a Chrome job have each returned Claude's reply. Details are in [docs/questions.md](docs/questions.md) and [docs/laptop-test.md](docs/laptop-test.md).

## Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp config.example.toml config.toml
```

Set `api_token` in `config.toml`. The example value `change-me` is rejected. Then:

```bash
python -m claude_turbo
```

The process binds `0.0.0.0:8787` unless `config.toml` says otherwise. That is what opens the port. On Windows, the first launch may ask to allow Python through the firewall. Every request needs `Authorization: Bearer`, including `GET /health`.

Off Windows, `driver = "auto"` uses the fake driver. A job still goes through the queue and the webhook, and the reply is `fake-driver:` plus the prompt. On the laptop, activate the virtualenv with `.venv\Scripts\activate` and install the Windows extra:

```bash
pip install -e ".[windows]"
```

Set `driver = "windows"` and leave Claude Desktop open in a logged-in session. Change `port` if the router forwards a port other than 8787.

The steps to copy this onto the office laptop and pass phase 0, phase 1, and phase 3 are in [docs/laptop-test.md](docs/laptop-test.md).
