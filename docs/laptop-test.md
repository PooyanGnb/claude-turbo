# Laptop test for phase 0, phase 1, and phase 3

Phase 1 passed on this laptop on 10 Dec 2026. A continue job, a new chat, and a Chrome job each put Claude's own reply in `result`. A health check from outside the office reached the laptop. On 11 Dec 2026 a reboot brought the server back, and a job opened the closed Microsoft Store Claude and got the reply `started`. The phase 3 checks have passed. On 14 Dec 2026 the Chrome-tab cleanup check passed: the current chat closed the tabs it had opened, then a new chat started. The steps below stay as the record of how they were run.

Run the app in the logged-in desktop session. A Windows service cannot type into Claude. Leave the PowerShell window open while you test. Do not use the mouse or keyboard on that laptop after you send a job. Claude and the driver share the screen.

## What already passed

Recorded from the office laptop on 10 Dec 2026. The account is `REZA\rezad`. The project folder is `C:\Users\rezad\claude-turbo`. Python is 3.14.11. The repo remote is `https://github.com/PooyanGnb/claude-turbo.git`. `config.toml` has a real `api_token`. Do not copy that token into this file.

| Check | Result |
|---|---|
| Install, virtualenv, `pip install -e ".[windows]"`, server starts with `driver=windows` | Passed |
| Wi-Fi IPv4 `192.168.2.33`, gateway `192.168.2.1`, router is a Speedport Smart 4 | Passed |
| Public address `217.7.197.71` | Passed |
| Speedport TCP forward, public `8787` to `192.168.2.33` port `8787` | Passed |
| Windows Firewall rule `claude-turbo 8787`, inbound TCP `8787` from any address | Passed. Left open on purpose until the four VPS addresses are listed. |
| `continue` paste and read | Passed. `job_9d4fbe3d05334594ad759cb58b1627cf`. Claude replied `pong`. `result` contains `Claude responded: pong` and `pong`. |
| `chat` `new` | Passed. `job_2af2e23ac5774f4c99294617d0c5d32f` and `job_6a5adc529a0244989fde3f4d99830581`. A new chat opened and `result` contains the funny phrase. |
| Reply text is real Unicode | Passed on `job_2af2e23ac5774f4c99294617d0c5d32f`. The saved characters are U+2014, U+201C, U+2019, and U+201D. PowerShell 5.1 prints those as `â`. |
| Chrome through the API | Passed. `job_f28c98066f2f4853a4ea8970be7cb03f`, `chat` `new`. Claude used Chrome on your computer, not the built-in browser. The page was New Tab, `chrome://newtab/`. |
| Health from outside the office | Passed that day. `curl http://217.7.197.71:8787/health` returned `{"status":"ok","driver":"windows"}`. That server build did not require a token. The current build requires `Authorization: Bearer`. Repeat the outside check with the token before treating the public door as proven again. |
| Logon task starts the server | Passed for the task registered that afternoon. User `REZA\rezad`, `LogonType` `Interactive`. `Start-ScheduledTask` opened a window that listened on `0.0.0.0:8787` with `driver=windows`. Nobody ran `python -m claude_turbo` for that start. |
| Reboot, then the task starts the server | Passed on 11 Dec 2026. After a restart the server was listening again without anyone starting Python. Health from outside returned `{"status":"ok","driver":"windows"}`. |
| Open Claude when it is closed | Passed on 11 Dec 2026. Claude is the Microsoft Store package `AnthropicPBC.Claude`. `job_1ale17b9611a469093f523a20dec03bf` (`chat` `continue`) replied `started`. |
| Log line | Passed on 11 Dec 2026. `job_dca2c06d870f40658836c9b09da0fc4c` logged `status=succeeded`, `duration=4.0s`, `webhook=ok`. The line does not contain the prompt. |
| Restart fails the running job | Passed on 11 Dec 2026. `job_70acebe95f2d4b29b89700363f938c32` is `failed` with `worker restarted while job was running`. Claude still finished the turn on screen and showed `later`. |
| Second copy and a later job | Passed on 11 Dec 2026. `.venv\Scripts\python.exe -m claude_turbo` exited with WinError 10048 because port `8787` was taken. Health stayed `ok` / `windows`. `job_e6d094d46c3f644d88c152ff8d5640ede` was accepted and Claude replied `awake`. |
| Chrome tabs from the previous chat | Passed on 14 Dec 2026. The current chat was asked to close the tabs it opened. Example Domain stayed open. Wikipedia and Hacker News were closed. Chrome stayed running. The app did not click the tab strip. |
| Windows version | Windows 11. The edition, such as Pro or Home, was not copied from `winver`. |

`result` still includes the sidebar and other window labels along with the reply. That did not fail these jobs.

Not confirmed on screen, and not required for phase 3:

- The Computer use switch was not opened in Settings. The Chrome job shows computer use is working.
- `winver` was not copied. The laptop is Windows 11. The edition, Pro or Home, is still unread.
- The firewall rule still allows every address. The four VPS addresses are not listed yet.

## Get the code onto the laptop

On the laptop the project is already cloned. Update it with:

```powershell
cd C:\Users\rezad\claude-turbo
git pull
```

A new machine clones `https://github.com/PooyanGnb/claude-turbo.git`. Leave out `.venv`. `config.toml` is not in git.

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

The LAN address, the public address, and the port forward passed. See the table above. Windows is 11. Computer use was not confirmed from the Settings switch. The Chrome job is the proof that it works.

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
$token = "THE_TOKEN_FROM_config.toml"
Invoke-RestMethod http://127.0.0.1:8787/health -Headers @{ Authorization = "Bearer $token" }
```

Pass: `status` is `ok` and `driver` is `windows`. The same call with no `Authorization` header is rejected with `401`.

### 2. One prompt, current chat

Click the Claude prompt box once so a chat is open. Then do not touch the laptop.

Use `chat: continue` for the first try. That pastes into the open chat. `new` clicks the sidebar control labeled New chat. That control passed on this laptop. See the table above.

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

Passed on this laptop: `job_9d4fbe3d05334594ad759cb58b1627cf`.

### 3. A new chat

Repeat the post with `"chat": "new"` and a prompt such as `Reply with exactly the word fresh.` If the job fails with `could not start a new Claude chat`, phase 1 can still pass from the `continue` test. Write that failure into question 12. The button label has to be fixed before `new` works.

Passed on this laptop: `job_2af2e23ac5774f4c99294617d0c5d32f` and `job_6a5adc529a0244989fde3f4d99830581`.

When this server run has already handled a chat, a later `chat` `new` asks that Claude chat to close the Chrome tabs it opened, then starts a new chat. Tabs that were already open before it stay open. `continue` does not close Chrome tabs. Quit Chrome is not used. The first job of a server run only remembers which tabs were already open.

### 4. Chrome, only after a text reply worked

Post one more job, `chat` `continue` or `new` depending on which one worked:

```text
Open Chrome and tell me the title of the page you land on. Then stop.
```

If Claude says the extension is not connected, open Chrome and sign the Claude extension into the same account, then send the job again. If it asks to use Chrome and nobody is there to approve it, the job sits until the 12 minute limit and then fails. Approve Chrome, then send the job again. Do not accept the built-in Claude browser.

Pass: `status` is `succeeded` and `result` describes the Chrome page.

Passed on this laptop: `job_f28c98066f2f4853a4ea8970be7cb03f`. The page was New Tab, `chrome://newtab/`.

### 5. Reach the laptop from outside

From the VPS, or any network that is not the office Wi-Fi:

```bash
curl -H "Authorization: Bearer THE_TOKEN" http://PUBLIC_IP:8787/health
```

`PUBLIC_IP` is `217.7.197.71`. Pass: the same health JSON. A curl with no `Authorization` header is `401` on the current build. If the token call fails while step 1 worked, the app is fine and the router forward or the Windows firewall is not.

Passed on 10 Dec 2026 against the build that did not require a token. Repeat this step with the bearer token on the current build.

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

Phase 0 passed for the address, the forward, Windows 11, and computer use through the Chrome job. The `winver` edition string was not copied.

Phase 1 passed. The `pong` job, the new-chat jobs, and the Chrome job are in the table at the top.

## If a job fails

Read `error` from `GET /v1/jobs/JOB_ID`. Keep the server window text too.

| `error` | What it means |
|---|---|
| `Claude Desktop window not found` | Claude was not open. A chat title such as `Pong test` still counts, because the driver also matches the `claude.exe` process. If Claude was closed, the driver tries to start it first. |
| `Claude Desktop was not found` | No `app-*` install and no Microsoft Store package `AnthropicPBC.Claude` were found. Set `claude_path` in `config.toml` to `Claude.exe`. |
| `Claude Desktop did not become ready` | Claude was started, or was already open, and the composer did not appear within 60 seconds. |
| `could not start a new Claude chat` | Send `chat` as `continue`, or tell us the real label of the new-chat button. |
| `timed out waiting for Claude reply; the window text did not change` | The paste may have worked, but Windows could not read the message text. Question 12 is "no". This is the known Electron risk. Stop here and report it. |
| `could not paste the prompt into Claude Desktop` | The window was found and the keystrokes failed. Report the rest of the error. |
| `pywinauto could not load` or `DLL load failed while importing win32ui` | The package is installed, but its DLLs are hidden inside the virtualenv. From the project folder run `copy .venv\Lib\site-packages\pywin32_system32\*.dll .venv\Scripts\` and start the server again. |
| status stays `running` until 12 minutes, screen shows an approval popup | Approve the app Claude asked for, then send a new job. |

## Phase 3 — stay running

Phase 1 has passed. Pull the latest `main` before this section. The restart watcher is in that copy.

Stop the server with Ctrl+C before each restart below. Leave Claude's screen alone after you send a job.

Use the same `$token` as phase 1. Jobs in this section use `chat = continue`, so a missing New chat button does not fail phase 3.

### 1. Console status and the log file

Start the server with Claude Desktop already open:

```powershell
python -m claude_turbo
```

Pass for the startup line: it still contains `listening` and `driver=windows`.

In a second PowerShell window:

```powershell
$token = "THE_TOKEN_FROM_config.toml"
$body = @{
  prompt = "Reply with exactly the word logged and nothing else."
  return_url = "https://httpbin.org/post"
  chat = "continue"
} | ConvertTo-Json

Invoke-RestMethod http://127.0.0.1:8787/v1/jobs `
  -Method Post `
  -Headers @{ Authorization = "Bearer $token" } `
  -ContentType "application/json" `
  -Body $body
```

Watch the server window. Then read the log from the project folder:

```powershell
Get-Content .\claude-turbo.log -Tail 5
```

Pass when all of these are true:

- The server window showed `running job_…` and then `listening`.
- `GET /v1/jobs/JOB_ID` has `status` `succeeded` and `result` contains `logged`.
- The log line for that job id contains `status=succeeded`, `duration=`, and `webhook=ok`.
- The log file does not contain the prompt text `Reply with exactly the word logged`.

### 2. Start Claude when it is closed

Stop the server with Ctrl+C. Quit Claude Desktop, including the tray icon, so no Claude window is open. Start the server again.

Post another `continue` job. Prompt: `Reply with exactly the word started and nothing else.`

Pass: within about a minute Claude's window opens by itself, `status` is `succeeded`, and `result` contains `started`. You did not open Claude yourself.

A Microsoft Store install (`AnthropicPBC.Claude`) is started from the Start menu app id. `claude_path` stays empty for that install. If `error` contains `Set claude_path` and the package is not the Store app, find the real program and put that path in `config.toml`:

```powershell
Get-ChildItem "$env:LOCALAPPDATA\AnthropicClaude\app-*\claude.exe"
```

Use the path inside the newest `app-*` folder. Restart the server and send the job again. Do not point `claude_path` at `AnthropicClaude\claude.exe` with no `app-*` folder. That stub crashes.

### 3. A restart fails the job that was running

Claude can stay open. Start the server. Post a job whose prompt is:

```text
Wait 45 seconds, then reply with exactly the word later.
```

When the server window shows `running job_…`, press Ctrl+C in that window. Start the server again. Read the same job id:

```powershell
Invoke-RestMethod http://127.0.0.1:8787/v1/jobs/JOB_ID `
  -Headers @{ Authorization = "Bearer $token" }
```

Pass: `status` is `failed` and `error` is `worker restarted while job was running`.

Wait until Claude looks idle. The interrupted turn may still finish on screen. Then post `Reply with exactly the word pong and nothing else.` Pass: that new job is `succeeded`. The queue recovered.

### 4. Logon task

Stop the server with Ctrl+C so port 8787 is free.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\register-logon-task.ps1
(Get-ScheduledTask -TaskName claude-turbo).Principal.LogonType
Start-ScheduledTask -TaskName claude-turbo
```

Pass for the task itself: `LogonType` is `Interactive`.

Passed on this laptop for the task registered on 10 Dec 2026: `REZA\rezad`, `LogonType` `Interactive`, and a window that listened with `driver=windows`. That registration started Python directly. Re-register after pulling `scripts/run-forever.ps1`, then confirm the window begins with `starting claude-turbo`. The second copy and the `awake` job were not run.

Wait a few seconds, then from the second window:

```powershell
Invoke-RestMethod http://127.0.0.1:8787/health -Headers @{ Authorization = "Bearer $token" }
```

Pass: `status` is `ok` and `driver` is `windows`. You did not run `python -m claude_turbo` yourself. A console window may appear. If it does not, the health check and `claude-turbo.log` are the proof. The same call with no `Authorization` header is `401`.

In that same second window, try to start another copy:

```powershell
python -m claude_turbo
```

Pass: that process exits because the port is already taken, and another health check still returns `ok`.

Post one more `continue` job: `Reply with exactly the word awake and nothing else.` Pass: `status` is `succeeded` and `result` contains `awake`.

### 5. Reboot

Restart the laptop and log on. Do not start Python. Reconnect AnyDesk after the desktop is up. A sign-out drops the AnyDesk session. That is expected.

```powershell
$token = "THE_TOKEN_FROM_config.toml"
Invoke-RestMethod http://127.0.0.1:8787/health -Headers @{ Authorization = "Bearer $token" }
Get-ScheduledTaskInfo -TaskName claude-turbo | Select-Object LastTaskResult
```

Pass: health is `ok` with `driver` `windows`. You did not start the server by hand. The task window shows `starting claude-turbo`. `LastTaskResult` may be `267009` while that window is still running. That value means the task has not exited.

If health fails, read `claude-turbo.log`. The usual cause is the manual server was still running at logon, or `.venv\Scripts\python.exe` is missing.

## Phase 3 pass

Phase 3 passed on 11 Dec 2026.

- A closed Claude Desktop was opened by a job, and Claude replied `started`.
- The log line for `job_dca2c06d870f40658836c9b09da0fc4c` has `status=succeeded` and `webhook=ok`, and it does not contain the prompt.
- `job_70acebe95f2d4b29b89700363f938c32` was `running` when the server stopped and is `failed` with `worker restarted while job was running`.
- After a reboot and logon, health from outside returned `ok` with `driver` `windows` before anyone started Python.
- A second `.venv\Scripts\python.exe -m claude_turbo` exited because port `8787` was taken, and the task kept serving. Claude then replied `awake`.

## Chrome tabs from the previous chat

Passed on 14 Dec 2026. Before a later `chat` `new`, the current Claude chat is asked to close the Chrome tabs that chat opened. Tabs that were already open when this server process handled its first job stay open. `continue` does not close tabs. Chrome is not quit. The first job of a server process only remembers the open tabs. The app does not click the tab strip itself.

Close the server window and wait until the new one says `starting claude-turbo` and then `listening`. That clears the tab memory. A server that has already handled a job in this run will not treat the next job as the first one.

Tabs are matched by title, so each page in this check has a different title. In Chrome, open `https://example.com` (title `Example Domain`) and close every other tab. Leave Chrome open.

`$token` is the `api_token` from `config.toml`. Send the jobs from a second PowerShell window. Do not touch the laptop after each post until the server says `listening`. Do not accept Claude's built-in browser.

### 1. First job records the open tab

```powershell
$body = '{"prompt":"Open a new Chrome tab, leave the Example Domain tab alone, and go to https://www.wikipedia.org. Tell me the page title. Then stop. Do not close any tabs.","return_url":"https://httpbin.org/post","chat":"new"}'
Invoke-RestMethod http://127.0.0.1:8787/v1/jobs -Method Post -Headers @{ Authorization = "Bearer $token" } -ContentType "application/json" -Body $body
```

Pass: `status` is `succeeded`. Chrome is still open. Both of these tabs are open, and nothing was closed:

- `Example Domain` at `https://example.com`
- `Wikipedia` at `https://www.wikipedia.org`

### 2. Continue leaves those tabs open

```powershell
$body = '{"prompt":"Open another new Chrome tab, leave the existing tabs alone, and go to https://news.ycombinator.com. Tell me the page title. Then stop. Do not close any tabs.","return_url":"https://httpbin.org/post","chat":"continue"}'
Invoke-RestMethod http://127.0.0.1:8787/v1/jobs -Method Post -Headers @{ Authorization = "Bearer $token" } -ContentType "application/json" -Body $body
```

Pass: `status` is `succeeded`. Chrome was not quit. All three tabs are still open: `Example Domain`, `Wikipedia`, and `Hacker News`.

### 3. A new chat closes only the tabs the previous chat opened

```powershell
$body = '{"prompt":"Reply with exactly the word tabs and nothing else.","return_url":"https://httpbin.org/post","chat":"new"}'
Invoke-RestMethod http://127.0.0.1:8787/v1/jobs -Method Post -Headers @{ Authorization = "Bearer $token" } -ContentType "application/json" -Body $body
```

Pass when all of these are true:

- `status` is `succeeded` and `result` contains `tabs`.
- `Example Domain` is still open.
- `Wikipedia` and `Hacker News` are closed.
- Chrome is still running.
- `C:\Users\rezad\claude-turbo\claude-turbo.log` has a line `asking the current Claude chat to close Chrome tabs:` naming Wikipedia and Hacker News, then `current Claude chat finished the Chrome tab close`.

If Claude reused the `Example Domain` tab instead of opening a new one, this check does not count. Close the extra tabs, leave only `https://example.com`, restart the server window, and send the three jobs again.
