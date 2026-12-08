# Roadmap

Unanswered laptop questions do not block the build. The Windows driver still has to be proven on the laptop. Each unknown, and the default the code uses until it is answered, is in [questions.md](questions.md).

## Phase 0 — Office machine

Exit: the open items in [questions.md](questions.md) have answers.

Known now:

- The machine is a Windows laptop. The edition is still open.
- Claude Desktop is installed.
- Chrome is installed.
- The ISP address is fixed and the router already has a port forward. This app opens that port by listening. The default is `0.0.0.0:8787`.

Still to check on the laptop: Windows version, computer use, the Claude plan, which surface receives the paste, and the forwarded port number.

## Phase 1 — Driver spike

Exit: a script on the laptop submits one prompt to Cowork and prints the reply. No HTTP yet.

- Launch or attach to the already-open Claude Desktop window.
- Paste a fixed prompt and submit it.
- Wait until the reply finishes, with a timeout.
- Print the reply text.
- If UI Automation cannot read the text, switch the spike to the Node inspector path in [architecture.md](architecture.md) before writing more code.

This phase is the risk. Later phases assume it passed.

## Phase 2 — Job API

Exit: from another machine on the LAN, `POST /v1/jobs` runs a prompt and the laptop POSTs the reply to a test return URL.

- FastAPI app with the contract in [architecture.md](architecture.md).
- Bearer token and return URL allowlist.
- SQLite queue, single worker, statuses `queued` / `running` / `succeeded` / `failed`.
- Webhook POST with the retry schedule.
- `GET /v1/jobs/{id}` for when the webhook is missed.
- Each job uses a new Cowork task if Phase 0 showed that a fresh task is reliable. Otherwise reuse one task and record that limit.

## Phase 3 — Stay running

Exit: the laptop can reboot, the user logs on, and the API is listening again without a person starting it.

- Task Scheduler trigger at logon.
- If Claude Desktop is closed, start it and wait until the composer is ready.
- A job left `running` across a restart is marked `failed`.
- A local log file with job id, status, duration, and errors. Prompt text stays out of the log unless config turns that on.
- A one-line console status is enough here: `listening`, `running job_…`, or `driver error`.

## Phase 4 — Callers

Exit: onboard or the agent panel sends a real prompt and stores the webhook body.

- Agree the webhook secret and the allowlist hosts.
- Caller treats `202` as accepted, not as the answer.
- Caller verifies `X-Claude-Turbo-Token` and the job id.
- One timeout on the caller side longer than this app's job timeout, so it does not assume failure while Claude is still working.

## Later, only if a real job needs it

- Tray icon with pause and the current job id.
- Attachments or a screenshot field on the webhook.
- A second laptop for a second queue, if one screen is not enough throughput.
- Inspector driver as the default, if UI Automation breaks more than once on Claude updates.

## Out of scope

- A public hosted service.
- Streaming partial replies.
- Driving the Claude Messages API as a fallback.
- Letting the worker click through computer-use permission popups on its own.

## Done for a first release

A caller on the LAN can submit a prompt and a return URL, the office laptop runs it in Claude Desktop Cowork, and the finished text arrives at that URL or is readable with `GET /v1/jobs/{id}`.
