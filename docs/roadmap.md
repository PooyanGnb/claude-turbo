# Roadmap

Unanswered laptop questions do not block the build. The Windows driver still has to be proven on the laptop. Each unknown, and the default the code uses until it is answered, is in [questions.md](questions.md).

## Phase 0 — Office machine

Exit: the open items in [questions.md](questions.md) have answers.

Known now:

- The machine is Windows 11. The edition, such as Pro or Home, was not copied from `winver`.
- Claude Desktop is installed. Use the main composer, not Claude Code. Cowork if Chat and Cowork are still separate.
- Chrome is installed. Computer use is working: a job opened the office Chrome on New Tab. The Settings switch was not opened.
- The plan is Pro ($20). No upgrade until usage runs out.
- The screen stays on 24/7.
- Port `8787` on Wi-Fi `192.168.2.33`. The public address is `217.7.197.71`.
- VPS websites call this laptop over the internet. Their platforms are not pointed here yet.
- A job may run 12 minutes. Each request sends `chat` as `new` or `continue`.

Phase 0 is passed for the facts the laptop test recorded. The `winver` edition string is the only blank.

## Phase 1 — Driver spike

Passed on 10 Dec 2026. A `continue` job returned `pong`, `chat` `new` opened a new chat, and a Chrome job read the office Chrome New Tab page. The outside health check that day did not send a bearer token. Repeat that check with the token. Steps and job ids are in [laptop-test.md](laptop-test.md).

- Attach to the open Claude Desktop window.
- Paste a prompt and submit it with Enter.
- Wait until the reply text settles, with a timeout.
- Return that text.
- If UI Automation cannot read the text, switch to the Node inspector path in [architecture.md](architecture.md) before relying on it.

This phase is the risk.

## Phase 2 — Job API

In the repo now, and covered by tests with the fake driver. On the laptop, copy `config.example.toml` to `config.toml`, set `api_token`, set `driver` to `windows`, and set `port` if the router does not forward 8787.

- `POST /v1/jobs`, `GET /v1/jobs/{id}`, and `GET /health`, with the bearer token from config.
- Empty allowlist allows any http or https URL until question 6 is answered.
- SQLite queue, one worker, and a running job is failed after a restart.
- Webhook POST with retries.
- `GET /v1/jobs/{id}` for when the webhook is missed.
- Each job sends `chat` as `new` or `continue`. `new` is the default.

## Phase 3 — Stay running

In the repo now. The Mac tests cover the launch decision, the log line, and the console status. The laptop steps are in [laptop-test.md](laptop-test.md) under Phase 3. Do those after phase 1 passes.

Exit: the laptop can reboot, the user logs on, and the API is listening again without a person starting it.

- Task Scheduler starts `scripts/run-forever.ps1` at logon, in the interactive session. That script starts the server again after any exit, and the task starts the script again if its window is closed. It runs only while that user stays logged on.
- If Claude Desktop is closed, start the newest `app-*` install, or the Microsoft Store package `AnthropicPBC.Claude`, and wait until the composer is ready. Set `claude_path` when that install is somewhere else.
- A job left `running` across a restart is marked `failed`.
- `log_file` records job id, status, duration, and errors. Prompt text stays out unless `log_prompts` is true.
- `request_log` stores every request: caller IP, prompt, and result.
- Console status is `listening`, `running job_…`, or `driver error`. The startup line still includes the listen address.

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
