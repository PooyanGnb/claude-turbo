# Laptop test for phase 0 and phase 1

Phase 1 is not finished yet. The API and the Windows driver are in this repo. They pass when this laptop pastes one prompt into Claude Desktop and the job result is Claude's reply.

Run the app in the logged-in desktop session. A Windows service cannot type into Claude. Leave the PowerShell window open while you test. Do not use the mouse or keyboard on that laptop after you send a job. Claude and the driver share the screen.

## Get the code onto the laptop

This repo has no GitHub remote yet, so `git pull` on the laptop has nothing to pull. Use one of these.

**Copy the folder.** Copy this project onto the laptop. Leave out `.venv`. `config.toml` does not exist yet. That is expected.

**GitHub, if you want pull later.** On the Mac that has this repo, create an empty GitHub repository, push `main`, then on the laptop:

```powershell
git clone YOUR_REPOSITORY_URL claude-turbo
cd claude-turbo
```

Replace `YOUR_REPOSITORY_URL` with the URL from that repository.

## Phase 0 — check the laptop before the API

Do these with Claude Desktop, before `python -m claude_turbo`.

1. Press `Win + R`, run `winver`, and write the full Windows name into `docs/questions.md` question 1. Example: Windows 11 Pro.
2. Install Python 3.12 from [python.org](https://www.python.org/downloads/windows/) if `py -3` is missing. In the installer, enable **Add python.exe to PATH**. Check:

```powershell
py -3 --version
```

3. Open Claude Desktop and sign in on the Pro plan.
4. Settings → Capabilities → Computer use → turn **Enable computer use** on. Question 2 stays "not confirmed" until you have seen this switch on.
5. If the app shows separate **Chat** and **Cowork** controls, open **Cowork**. If there is only one prompt box, use that. Do not open Claude Code.
6. Chrome is installed. Install the **Claude** extension in that Chrome, open Chrome, and sign the extension into the same account as Claude Desktop. The extension icon should show that it is connected. Then ask Claude yourself to open Chrome. If it asks permission, approve it. The API will not click that dialog, and it will not use Claude's built-in browser. The office Chrome, with its accounts, is the one we want.
7. Leave Claude Desktop open. The screen stays on and unlocked. Power settings: when plugged in, never sleep.
8. Find the laptop's LAN address. In PowerShell:

```powershell
ipconfig
```

Write the IPv4 address of the Wi-Fi or Ethernet adapter into question 8. Ignore `127.0.0.1`. The router forward for port **8787** must point at that address. The public ISP address is the one the VPS will use later. You can read it on the router's WAN page.

Phase 0 is passed when questions 1, 2, and 8 in `docs/questions.md` have real answers, computer use is on, and a hand-typed Chrome prompt has been approved.

## Install and start

In the project folder:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[windows]"
copy config.example.toml config.toml
```

If PowerShell refuses the activate script:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Edit `config.toml`:

- Set `api_token` to a long secret. `change-me` is rejected.
- Leave `port` at `8787`.
- Leave `driver` at `auto`. On Windows that selects the real Claude driver.
- Do not commit `config.toml`.

Start, from the same folder, with Claude Desktop already open:

```powershell
python -m claude_turbo
```

The window should print:

```text
claude-turbo listening on http://0.0.0.0:8787 (driver=windows)
```

`driver=windows` is required. `driver=fake` means this is not running on Windows, or `driver` in `config.toml` was set to `fake`.

If Windows asks whether to allow Python on private and public networks, allow it. That is the firewall opening port 8787.

Leave this window running.

## Phase 1 — prove Claude answers

### 1. Health on the laptop

Open a second PowerShell window:

```powershell
Invoke-RestMethod http://127.0.0.1:8787/health
```

Pass: `status` is `ok` and `driver` is `windows`.

### 2. One prompt, current chat

Click the Claude prompt box once so a chat is open. Then do not touch the laptop.

Use `chat: continue` for the first try. That pastes into the open chat. `new` also clicks a button named **New chat** or **New task**, and that button name is still unproven.

```powershell
$token = "THE_TOKEN_FROM_config.toml"
$body = @{
  prompt = "Reply with exactly the word pong and nothing else."
  return_url = "https://httpbin.org/post"
  chat = "continue"
} | ConvertTo-Json

Invoke-RestMethod http://127.0.0.1:8787/v1/jobs `
  -Method Post `
  -Headers @{ Authorization = "Bearer $token" } `
  -ContentType "application/json" `
  -Body $body
```

You get an `id` and status `queued`. Watch Claude Desktop. The prompt should appear there and Claude should answer. Then:

```powershell
Invoke-RestMethod http://127.0.0.1:8787/v1/jobs/JOB_ID `
  -Headers @{ Authorization = "Bearer $token" }
```

Replace `JOB_ID` with the id from the post.

Pass when all of these are true:

- Claude Desktop showed the prompt without you typing it.
- `status` is `succeeded`.
- `result` contains Claude's reply, including `pong`.
- `result` does not start with `fake-driver:`.

`return_url` is only where the finished JSON is posted. `https://httpbin.org/post` answers 200 so the webhook can finish. The proof is the `result` field from the GET. Onboard and the agent panel do not exist as callers yet.

### 3. A new chat

Repeat the post with `"chat": "new"` and a prompt such as `Reply with exactly the word fresh.` If the job fails with `could not start a new Claude chat`, phase 1 can still pass from the `continue` test. Write that failure into question 12. The button label has to be fixed before `new` works.

### 4. Chrome, only after a text reply worked

Post one more job, `chat` `continue` or `new` depending on which one worked:

```text
Open Chrome and tell me the title of the page you land on. Then stop.
```

If Claude says the extension is not connected, open Chrome and sign the Claude extension into the same account, then send the job again. If it asks to use Chrome and nobody is there to approve it, the job sits until the 12 minute limit and then fails. Approve Chrome, then send the job again. Do not accept the built-in Claude browser.

Pass: `status` is `succeeded` and `result` describes the Chrome page.

### 5. Reach the laptop from outside

From the VPS, or any network that is not the office Wi-Fi:

```bash
curl http://PUBLIC_IP:8787/health
```

`PUBLIC_IP` is the ISP address. Pass: the same health JSON. If this fails while step 1 worked, the app is fine and the router forward or the Windows firewall is not.

## Write these answers down

In `docs/questions.md`:

| Question | What to write |
|---|---|
| 1 | The `winver` text |
| 2 | Computer use is on, after you saw the switch |
| 8 | The IPv4 address from `ipconfig` |
| 12 | Whether `continue` returned the reply, whether `new` found a button, and the `error` text if a job failed |

Bring that file back, or paste the four answers into chat.

## Pass

Phase 0 is passed when the table above is filled in, computer use is on, and a manual Chrome prompt was approved.

Phase 1 is passed when one API job shows Claude's own reply in `result`. A Chrome job is the stronger pass. A `pong` reply is enough to prove the paste-and-read path.

## If a job fails

Read `error` from `GET /v1/jobs/JOB_ID`. Keep the server window text too.

| `error` | What it means |
|---|---|
| `Claude Desktop window not found` | No window titled Claude was there when the prompt was pasted. If Claude was closed, the driver tries to start it first. |
| `Claude Desktop was not found` | No `app-*` install was found. Set `claude_path` in `config.toml` to `Claude.exe`. |
| `Claude Desktop did not become ready` | Claude was started, or was already open, and the composer did not appear within 60 seconds. |
| `could not start a new Claude chat` | Send `chat` as `continue`, or tell us the real label of the new-chat button. |
| `timed out waiting for Claude reply; the window text did not change` | The paste may have worked, but Windows could not read the message text. Question 12 is "no". This is the known Electron risk. Stop here and report it. |
| `could not paste the prompt into Claude Desktop` | The window was found and the keystrokes failed. Report the rest of the error. |
| `pywinauto could not load` or `DLL load failed while importing win32ui` | The package is installed, but its DLLs are hidden inside the virtualenv. From the project folder run `copy .venv\Lib\site-packages\pywin32_system32\*.dll .venv\Scripts\` and start the server again. |
| status stays `running` until 12 minutes, screen shows an approval popup | Approve the app Claude asked for, then send a new job. |

## Phase 3 — start at logon

Do this only after phase 1 has passed. The task starts the API at logon. If the driver is still wrong, leave the task unregistered.

In the project folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\register-logon-task.ps1
```

The task is named `claude-turbo`. It runs as the user who registered it, and only in that user's interactive session. That is the session that can type into Claude. Leave the screen unlocked.

After the next logon the API is already listening. Do not also run `python -m claude_turbo` in a second window. The second start fails because port 8787 is already taken.

The console prints `listening` when idle, `running job_…` while a job runs, and `driver error: …` when the driver fails. Job id, status, duration, and errors are appended to `claude-turbo.log`. Prompt text stays out of that file unless `log_prompts` is true.

If Claude Desktop is closed, the driver starts the newest `app-*` install under `%LOCALAPPDATA%\AnthropicClaude` and waits up to 60 seconds for the composer. Set `claude_path` in `config.toml` when Claude lives somewhere else.
