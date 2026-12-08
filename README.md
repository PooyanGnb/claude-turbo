# claude-turbo

A Python app for a dedicated Windows office laptop. It listens on the office network, accepts a prompt and a return URL, drives **Claude Desktop** (Cowork, with computer use), and posts Claude's reply to that URL.

Callers such as onboard and the agent panel talk to this app the way they would talk to a small job API. They do not call the Claude Messages API. Claude Desktop stays open on the laptop and does the real work: Chrome, links, files, and the other desktop tools already set up there.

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
| How it stays running | Tray-less console process, started at user logon |

Why these, and the limits of driving Claude Desktop, are in [docs/architecture.md](docs/architecture.md). The build order is in [docs/roadmap.md](docs/roadmap.md). Facts we do not know yet, and the default the code uses for each one, are in [docs/questions.md](docs/questions.md).

## Office laptop rules

The app has to run in a logged-in desktop session. A Windows service cannot type into Claude Desktop. The laptop stays awake, unlocked, and logged into a dedicated office account. Claude Desktop stays open. On Windows, computer use uses the screen while a job runs, so this machine is for this service, not for someone working at the same time.

## Known so far

The office machine is a Windows laptop with Claude Desktop and Chrome installed. The ISP address is fixed, and the router already forwards a port. Nothing listens there until this app binds it. The default listen address is `0.0.0.0:8787`.

Windows version, computer use, the Claude plan, and the forwarded port number are still open. They are listed in [docs/questions.md](docs/questions.md). The app runs against the assumption under each question, and we change config or the driver when an answer replaces that assumption.
