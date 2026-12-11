# Questions

Unknowns live here. The app does not read this file. When an answer should change behavior, we update config or the driver in the same change.

Write a new answer on the **Answer** line. Leave it blank while it is still unknown.

## Known

- The office machine is a Windows 11 laptop. The edition, such as Pro or Home, was not copied from `winver`.
- Claude Desktop is installed. Jobs go to the main composer, not Claude Code.
- Chrome is installed. Computer use must be on so Claude can open that Chrome, with the office accounts and the connected MCP servers.
- The Claude plan is Pro ($20). That plan includes Cowork and computer use. Stay on it until usage limits get in the way.
- The screen stays on 24/7.
- The ISP has a fixed public address. The laptop's Wi-Fi address is `192.168.2.33` (gateway `192.168.2.1`).
- Port `8787` is the listen port. The app opens it by binding `0.0.0.0:8787`.
- Websites on a VPS call this laptop over the internet. Every call needs the bearer token.
- Onboard and the agent panel are not callers yet. This app is the API they will call after it exists.
- A job may run for 12 minutes (`job_timeout_seconds` is 720).
- Each request chooses `chat`: `new` (default) or `continue`.

## Open

### 1. Windows version

Run `winver` on the laptop. We need the edition, for example Windows 11 Pro.

**Why:** UI Automation exists on Windows 10 and 11. A version only matters if the laptop is too old for the current Claude Desktop.

**Assumption:** Windows 10 or 11, and the same driver code for both.

**Answer:** Windows 11. The edition was not copied from the `winver` window.

### 2. Computer use

In Claude Desktop: Settings → Capabilities → Computer use → **Enable computer use**.

**Why:** This is why the desktop app is used instead of the Claude API. Claude should open Chrome with the office accounts, use the MCP servers already connected there, and read what is on screen.

**Assumption:** The toggle is turned on by hand. The app does not change it. The first time Claude needs Chrome, someone still has to approve that app.

**Answer:** On. The Settings switch was not opened. The Chrome job `job_f28c98066f2f4853a4ea8970be7cb03f` opened the office Chrome on New Tab.

### 3. Claude plan

**Why:** Computer use on Windows is included with Pro, Max, and Ultra.

**Assumption:** None in code. The desktop app is already installed and signed in.

**Answer:** Pro, $20 a month. Do not upgrade yet. Move to Max only if Pro usage runs out while jobs are running.

### 4. Which Claude surface

**Why:** Claude Code is a different product. Chrome with the office accounts is the main Claude Desktop composer. On current Pro plans, Chat and Cowork are often one box. If the app still shows both, Cowork is the one that can open Chrome.

**Assumption:** Paste into the open main composer. Do not switch to Claude Code. Do not click a mode the driver cannot see yet.

**Answer:** Not Claude Code. Open Claude Desktop, type into the normal prompt, and let it open Chrome and answer. If Chat and Cowork are separate buttons, use Cowork.

### 5. New chat or the same chat

**Why:** Website jobs are often unrelated. A caller sometimes needs the previous thread.

**Assumption:** The body field `chat` is `new` or `continue`. Omitted means `new`. `new` clicks a button titled New chat or New task, then pastes. `continue` pastes into the chat already on screen. One window means `continue` follows that open chat, not an older chat from another caller after a later job has started.

**Answer:** Each request chooses. Continue the same chat, or start a new one.

### 6. Return URL hosts and webhook secret

**Why:** The VPS sites that will receive replies do not call this app yet.

**Assumption:** `allowlist` is empty, so any `http` or `https` URL is accepted. `webhook_token` is empty, so `X-Claude-Turbo-Token` is not sent. Fill both when the platform URLs and the shared secret exist.

**Answer:** Those platforms are not built as callers yet. Finish this app, then point them at it. No host list and no webhook secret until then.

### 7. Volume and time limit

**Why:** One laptop runs one job at a time. The timeout marks a stuck job failed.

**Assumption:** One at a time. `job_timeout_seconds` is 720.

**Answer:** 12 minutes. Jobs per hour are not set.

### 8. Forwarded port and LAN address

**Why:** The app binds that port. The router forward does nothing until something listens.

**Assumption:** Listen on `0.0.0.0:8787`, which includes `192.168.2.33`. The router forward for 8787 must target that address.

**Answer:** Wi-Fi IPv4 `192.168.2.33`, gateway `192.168.2.1`. Port `8787`. Public address `217.7.197.71`. The Speedport forward and the firewall rule passed on 10 Dec 2026.

### 9. Who should be able to connect

**Why:** A public forward means anyone who has the token can submit a prompt that drives the desktop.

**Assumption:** Bind all interfaces and require `Authorization: Bearer`. The example token `change-me` is rejected at startup.

**Answer:** Reachable from the internet. Websites on a VPS call this laptop. The laptop is the Claude Desktop server.

### 10. Session

**Why:** The Windows driver attaches to an open Claude window. It cannot type into a locked session or a Windows service.

**Assumption:** When `driver` is `windows`, Claude Desktop is open on the unlocked screen. The fake driver does not need that.

**Answer:** The screen stays on 24/7.

### 11. How a prompt is submitted

**Why:** Callers only speak HTTP. The app has to get the text into Claude Desktop.

**Assumption:** Paste with the clipboard, then press Enter. Shift+Enter is not used. Change this on the laptop if Enter does not send.

**Answer:** The prompt arrives as an API request. The app puts it into Claude Desktop whichever way works.

### 12. What the driver can read

On the laptop, does Windows UI Automation return Claude's reply, or only window chrome?

**Why:** Claude Desktop is Electron. UI Automation sometimes cannot see the message text. If it cannot, the driver switches to the Node inspector path described in [architecture.md](architecture.md). The New chat button name is part of this too.

**Assumption:** Read text controls from the Claude window. If the text never changes, the job fails with a timeout instead of returning a guessed reply. A `new` job fails if no New chat or New task button is found, instead of pasting into the old chat.

**Answer:** Yes. `continue` job `job_9d4fbe3d05334594ad759cb58b1627cf` returned `pong`. `chat` `new` passed on `job_2af2e23ac5774f4c99294617d0c5d32f` and `job_6a5adc529a0244989fde3f4d99830581`. Chrome passed on `job_f28c98066f2f4853a4ea8970be7cb03f`: office Chrome, New Tab, `chrome://newtab/`. `result` also includes window labels.
