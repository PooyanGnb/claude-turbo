# Registers claude-turbo to start when the current user logs on.
# Run this only after phase 1 has passed. See docs/laptop-test.md.
#
# The task uses an interactive logon. A task set to run whether or not
# the user is logged on cannot type into Claude Desktop.

param(
    [string]$ProjectDir = ""
)

$ErrorActionPreference = "Stop"

if (-not $ProjectDir) {
    $ProjectDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}

$Python = Join-Path $ProjectDir ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python)) {
    Write-Error "Python was not found at $Python. From the project folder, create the virtualenv and run: pip install -e '.[windows]'"
}

$User = "$env:USERDOMAIN\$env:USERNAME"
$Action = New-ScheduledTaskAction -Execute $Python -Argument "-m claude_turbo" -WorkingDirectory $ProjectDir
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $User
$Principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited
# ExecutionTimeLimit zero means the process is not stopped after three days.
# A non-zero exit is started again. Closing the window on purpose is a clean exit.
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName "claude-turbo" -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Force | Out-Null

Write-Output "Registered claude-turbo to start at logon for $User."
Write-Output "The task runs in the interactive session, so it can type into Claude Desktop."
Write-Output "Do not also start python -m claude_turbo by hand. A second start fails because the port is already taken."
