<#
Runs weekly_update.ps1 unattended (Windows Task Scheduler), saves everything it prints to
data\logs\weekly_update_<date>_<time>.log and opens the log when it ends. It commits and pushes nothing.

    .\scripts\scheduled_update.ps1
#>
param(
    [string]$EnvPath = "$env:USERPROFILE\anaconda3\envs\nhl"
)

$repo = Split-Path $PSScriptRoot -Parent
$logs = Join-Path $repo "data\logs"
New-Item -ItemType Directory -Force $logs | Out-Null
$log = Join-Path $logs ("weekly_update_{0}.log" -f (Get-Date -Format "yyyy-MM-dd_HHmm"))
$errors = "$log.err"

$env:PATH = "$EnvPath;$EnvPath\Library\bin;$EnvPath\Scripts;$env:PATH"
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$weekly = Join-Path $PSScriptRoot "weekly_update.ps1"
$run = Start-Process powershell.exe -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$weekly`"" `
    -WorkingDirectory $repo -NoNewWindow -Wait -PassThru -RedirectStandardOutput $log -RedirectStandardError $errors

Add-Content -Path $log -Encoding utf8 -Value (Get-Content $errors -Encoding utf8)
Remove-Item $errors
$result = if ($run.ExitCode -eq 0) { "RESULT: OK. Look at the app, then commit app_data." }
          else { "RESULT: FAILED (exit code $($run.ExitCode)). Nothing to commit until this is fixed; read the lines above." }
Add-Content -Path $log -Encoding utf8 -Value "", $result

Start-Process notepad.exe -ArgumentList "`"$log`""
exit $run.ExitCode
