# Questions

Unknowns live here. The app does not read this file. Each open question has the assumption the code uses until you write an answer. When an answer should change behavior, we update config or the driver in the same change.

Write the answer on the **Answer** line. Leave it blank while it is still unknown.

## Known

- The office machine is a Windows laptop. The edition is not known yet.
- Claude Desktop is installed.
- Chrome is installed.
- The ISP has a fixed public address, and the router already has a port forward. Nothing is listening on that port yet. This app opens it by binding the port when it runs.
- Callers will be onboard and the agent panel. Their hostnames are not known yet.

## Open

### 1. Windows version

Run `winver` on the laptop. We need the edition, for example Windows 11 Pro.

**Why:** UI Automation exists on Windows 10 and 11. A version only matters if the laptop is too old for the current Claude Desktop.

**Assumption:** Windows 10 or 11, and the same driver code for both.

**Answer:**

### 2. Computer use

In Claude Desktop: Settings → Capabilities → Computer use → **Enable computer use**. Is it on?

**Why:** With it on, Claude can open Chrome and follow links. With it off, the same paste still runs, and Claude can only answer as chat.

**Assumption:** The driver pastes into the open Claude window either way. We do not toggle this setting from code.

**Answer:**

### 3. Claude plan

Pro, Max, Team, or Enterprise?

**Why:** Computer use on Windows needs a paid plan. Team and Enterprise also need an owner to turn the feature on.

**Assumption:** None in code. The desktop app is already installed and signed in.

**Answer:**

### 4. Which Claude surface

Should jobs land in Cowork, Chat, or Code?

**Why:** Cowork is the surface that can open Chrome and follow links. Chat will not do that work.

**Assumption:** Paste into whatever composer is already focused. Do not switch modes until this is answered.

**Answer:**

### 5. New task or one long chat

Should each job start a new Cowork task, or continue the chat that is already open?

**Why:** A new task keeps jobs from mixing. One long chat is simpler and is what the first Windows driver does.

**Assumption:** Reuse the open composer. Do not click New task.

**Answer:**

### 6. Return URL hosts and webhook secret

Which hosts may receive the reply? Should the webhook send a shared secret?

**Why:** An empty allowlist accepts any `http` or `https` URL. A secret lets onboard reject a forged callback.

**Assumption:** `allowlist` is empty. `webhook_token` is empty, so `X-Claude-Turbo-Token` is not sent.

**Answer:**

### 7. Volume and time limit

About how many jobs per hour, and how long may one prompt run?

**Why:** One laptop runs one job at a time. The timeout marks a stuck job failed.

**Assumption:** One at a time. `job_timeout_seconds` is 600.

**Answer:**

### 8. Forwarded port and LAN address

Which TCP port is forwarded on the router, and to which LAN IP on the laptop?

**Why:** The app binds that port. The router forward does nothing until something listens.

**Assumption:** Listen on `0.0.0.0:8787`. Change `port` in `config.toml` on the laptop if the forward uses another port. That file is not committed.

**Answer:**

### 9. Who should be able to connect

Is the router forward meant to be reachable from the internet, or only from the office LAN?

**Why:** A public forward means anyone who has the token can submit a prompt that drives the desktop.

**Assumption:** Bind all interfaces and require `Authorization: Bearer`. The router decides who can reach the port. The example token `change-me` is rejected at startup.

**Answer:**

### 10. Session

Is Claude signed in on that laptop, and can the screen stay on and unlocked while jobs run?

**Why:** The Windows driver attaches to an open Claude window. It cannot type into a locked session or a Windows service.

**Assumption:** When `driver` is `windows`, Claude is already open and the session is unlocked. The fake driver used on other systems does not need this.

**Answer:**

### 11. How a prompt is submitted

In the Cowork composer, does Enter send the prompt?

**Why:** The Windows driver pastes with the clipboard and then sends Enter.

**Assumption:** Enter sends. Shift+Enter is not used.

**Answer:**

### 12. What the driver can read

On the laptop, does Windows UI Automation return Claude's reply, or only window chrome?

**Why:** Claude Desktop is Electron. UI Automation sometimes cannot see the message text. If it cannot, the driver switches to the Node inspector path described in [architecture.md](architecture.md).

**Assumption:** Read text controls from the Claude window. If the text never changes, the job fails with a timeout instead of returning a guessed reply.

**Answer:**
