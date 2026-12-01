param(
  [switch]$WhatIf,
  [switch]$Uninstall,
  [switch]$Refresh,
  [string]$TaskName = 'ECIC-DailyInspect-0003',
  [string]$DailyAt = '09:00'
)
# install-daily-inspect.ps1 -- REQ-009: register tools\daily-inspect.ps1 as a per-user DAILY task.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\qqbot\install-daily-inspect.ps1 -WhatIf
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\qqbot\install-daily-inspect.ps1
#   ... -Refresh     append -Refresh to the task action (full metrics+board refresh, ~4 min)
#   ... -Uninstall   remove the task
#
# Triggers: daily at $DailyAt AND at logon (the logon run doubles as a catch-up when the machine was
#   off at $DailyAt; -StartWhenAvailable also covers missed runs). Settings mirror install-watchdog.ps1
#   (allow on batteries, do not stop on batteries, ignore new instances). No ExecutionTimeLimit: the
#   default 3-day cap is irrelevant for a script that finishes in seconds (or ~4 min with -Refresh).
# Principal: current user / Interactive / Limited -- same as the QQ watchdog.
# ASCII-only on purpose (PowerShell 5.1 decodes BOM-less scripts as ANSI).
$ErrorActionPreference = 'Continue'
$scriptDir = $PSScriptRoot
$proj = Split-Path (Split-Path $scriptDir -Parent) -Parent
$inspect = Join-Path $proj 'tools\daily-inspect.ps1'
$me = "$env:USERDOMAIN\$env:USERNAME"

$arg = "-NoProfile -ExecutionPolicy Bypass -File `"$inspect`""
if ($Refresh) { $arg = $arg + ' -Refresh' }

if ($WhatIf) {
  Write-Host '=== dry run (nothing is registered) ==='
  Write-Host ("task name : " + $TaskName)
  Write-Host ("triggers  : daily at " + $DailyAt + " + at logon (" + $me + ")")
  Write-Host ("action    : powershell.exe " + $arg)
  Write-Host ("workdir   : " + $proj)
  Write-Host ("settings  : StartWhenAvailable + AllowStartIfOnBatteries + DontStopIfGoingOnBatteries + MultipleInstances=IgnoreNew")
  Write-Host ("principal : " + $me + " / Interactive / Limited")
  Write-Host ("script    : " + $inspect)
  Write-Host ("exists    : " + (Test-Path -LiteralPath $inspect))
  exit 0
}

if ($Uninstall) {
  try {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction Stop
    Write-Host ("scheduled task removed: " + $TaskName)
  } catch {
    Write-Host ("no scheduled task to remove (" + $TaskName + "): " + $_.Exception.Message)
  }
  exit 0
}

if (-not (Test-Path -LiteralPath $inspect)) { Write-Host ("missing: " + $inspect); exit 1 }

$registered = $false
try {
  $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg -WorkingDirectory $proj
  $tDaily = New-ScheduledTaskTrigger -Daily -At $DailyAt
  $tLogon = New-ScheduledTaskTrigger -AtLogOn -User $me
  $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -MultipleInstances IgnoreNew
  $principal = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Limited
  Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger @($tDaily, $tLogon) `
    -Settings $settings -Principal $principal -Force `
    -Description 'REQ-009 daily inspection: engine freeze drift + metrics freshness + board self-check + ledger consistency' | Out-Null
  $registered = $true
  Write-Host ("scheduled task registered: " + $TaskName + " (daily " + $DailyAt + " + logon; StartWhenAvailable)")
} catch {
  Write-Host ("Register-ScheduledTask failed: " + $_.Exception.Message) -ForegroundColor Red
  Write-Host 'falling back to schtasks /SC DAILY (no logon trigger, no StartWhenAvailable)'
  schtasks /Create /TN $TaskName /TR ("powershell.exe " + $arg) /SC DAILY /ST $DailyAt /F
  if ($LASTEXITCODE -ne 0) {
    Write-Host 'schtasks fallback failed too (creating a task may require elevation on this host)' -ForegroundColor Red
    exit 1
  }
  $registered = $true
  Write-Host ("scheduled task registered (fallback): " + $TaskName)
}

if (-not $registered) { exit 1 }

Write-Host ''
Write-Host '--- registered ---'
try {
  Get-ScheduledTask -TaskName $TaskName -ErrorAction Stop |
    Select-Object TaskName, State | Format-Table -AutoSize | Out-String | Write-Host
  Get-ScheduledTaskInfo -TaskName $TaskName -ErrorAction Stop |
    Select-Object LastRunTime, LastTaskResult, NextRunTime | Format-List | Out-String | Write-Host
} catch {
  schtasks /Query /TN $TaskName
}

Write-Host '--- verify now (foreground, no push) ---'
Write-Host ("powershell -NoProfile -ExecutionPolicy Bypass -File `"" + $inspect + "`" -NoNotify")
Write-Host '--- verify now (foreground, real push) ---'
Write-Host ("powershell -NoProfile -ExecutionPolicy Bypass -File `"" + $inspect + "`"")
Write-Host ("--- uninstall: powershell -NoProfile -ExecutionPolicy Bypass -File `"" + (Join-Path $scriptDir 'install-daily-inspect.ps1') + "`" -Uninstall")
Write-Host ("--- log: " + (Join-Path $proj 'tools\inspect-log') + " (latest.json / daily .log)")
exit 0
