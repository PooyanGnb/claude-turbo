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
$PowerShell = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$Watcher = Join-Path $PSScriptRoot "run-forever.ps1"
$Action = New-ScheduledTaskAction `
    -Execute $PowerShell `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$Watcher`"" `
    -WorkingDirectory $ProjectDir
# At logon, and again every minute while this user stays logged on.
# IgnoreNew means a minute tick does nothing when the watcher is already up.
$AtLogon = New-ScheduledTaskTrigger -AtLogOn -User $User
$KeepAlive = New-ScheduledTaskTrigger `
    -Once `
    -At (Get-Date) `
    -RepetitionInterval (New-TimeSpan -Minutes 1) `
    -RepetitionDuration (New-TimeSpan -Days 9999)
$Principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited
# ExecutionTimeLimit zero means Windows does not stop the watcher after three days.
# RestartCount brings the watcher back when this window is closed.
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask `
    -TaskName "claude-turbo" `
    -Action $Action `
    -Trigger $AtLogon, $KeepAlive `
    -Principal $Principal `
    -Settings $Settings `
    -Force | Out-Null

Write-Output "Registered claude-turbo for $User."
Write-Output "It starts when that user logs on, and starts again if the app exits."
Write-Output "Leave the task window open. Do not also start python -m claude_turbo by hand."
