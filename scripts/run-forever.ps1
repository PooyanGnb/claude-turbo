# Start claude-turbo again after any exit. The scheduled task runs this script.
# The script stays in this window. Closing the window ends the loop; the task
# starts the script again while the same user is still logged on.

$ErrorActionPreference = "Continue"
$ProjectDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $ProjectDir
$Python = Join-Path $ProjectDir ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $Python)) {
    Write-Output "Python was not found at $Python"
    exit 1
}

while ($true) {
    Write-Output "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') starting claude-turbo"
    & $Python -m claude_turbo
    $code = $LASTEXITCODE
    if ($null -eq $code) {
        $code = 1
    }
    Write-Output "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') claude-turbo exited with code $code. Starting again in 5 seconds."
    Start-Sleep -Seconds 5
}
