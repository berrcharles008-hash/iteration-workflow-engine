<#
.SYNOPSIS
  M2b Gate 0 P0.4 host manager: 8080 frontend dev server + 6337/6338 IIS Express.
.DESCRIPTION
  Unified start / stop / status / ready entry for the two Gate 0 hosts.
  Reuses an already-listening port (owned=false); only stops processes this
  script started. The system IIS listener on :6337 (PID 4) is never touched.
  Runtime evidence lives under runtime/m2b-gate0/.
.PARAMETER Command
  start | stop | status | ready
.PARAMETER ProjectRoot
  Project workspace root. Defaults to IWF_PROJECT_ROOT or the current directory
  when it contains front-end/ecic_critical_illness_center.
.PARAMETER Port
  0 = manage 8080 + 6337 (default); 8080 / 6337 / 6338 = manage one port.
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('start','stop','status','ready')]
    [string]$Command = 'status',
    [string]$ProjectRoot = $env:IWF_PROJECT_ROOT,
    [int]$Port = 0,
    [string]$WebDemo = '',
    [int]$FrontendTimeoutSec = 180,
    [int]$ApiTimeoutSec = 60,
    [switch]$Json
)
$ErrorActionPreference = 'Stop'

$SkillRoot   = Split-Path -Parent $PSScriptRoot
$RuntimeDir  = Join-Path $SkillRoot 'runtime\m2b-gate0'
$StateFile   = Join-Path $RuntimeDir 'host-state.json'
$FailureFile = Join-Path $RuntimeDir 'host-failure.json'
$LogDir      = Join-Path $RuntimeDir 'logs'
$ApiHost     = Join-Path $PSScriptRoot 'api-host.ps1'
$ProbePath   = '/sj_web_app/webapi/ecicsyncsource/PagedListDto'
$FrontendRel = 'front-end\ecic_critical_illness_center'

# 删除临时/日志文件：句柄仍被托管进程占用时只跳过，不中断启动流程
# （safe-delete 包装会把 IOException 当终止性错误抛出，-ErrorAction SilentlyContinue 压不住）
function Remove-FileQuiet([string[]]$paths) {
    foreach ($p in $paths) {
        try {
            if ($p -and (Test-Path -LiteralPath $p)) {
                Remove-Item -LiteralPath $p -Force -ErrorAction Stop
            }
        } catch { }
    }
}

function Resolve-ProjectRoot([string]$hint) {
    $candidates = @()
    if ($hint) { $candidates += $hint }
    if ($env:IWF_PROJECT_ROOT) { $candidates += $env:IWF_PROJECT_ROOT }
    if ($PWD) { $candidates += $PWD.Path }
    $installed = Split-Path (Split-Path (Split-Path $SkillRoot -Parent) -Parent) -Parent
    if ($installed) { $candidates += $installed }
    foreach ($c in $candidates) {
        if (-not $c) { continue }
        try {
            $full = (Resolve-Path -LiteralPath $c -ErrorAction Stop).Path
            if (Test-Path -LiteralPath (Join-Path $full $FrontendRel)) { return $full }
        } catch { }
    }
    return ''
}

$ProjectRoot = Resolve-ProjectRoot $ProjectRoot
if (-not $ProjectRoot) {
    Write-Error 'project root not found: pass -ProjectRoot or set IWF_PROJECT_ROOT (must contain front-end/ecic_critical_illness_center)'
    exit 2
}
$FrontendDir = Join-Path $ProjectRoot $FrontendRel
if (-not $WebDemo) {
    $WebDemo = Join-Path $ProjectRoot 'back-end\EmergencyCriticalIllnessCenter\Web.Demo'
}

function Ensure-RuntimeDir {
    if (-not (Test-Path -LiteralPath $RuntimeDir)) {
        New-Item -ItemType Directory -Path $RuntimeDir -Force | Out-Null
    }
    if (-not (Test-Path -LiteralPath $LogDir)) {
        New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
    }
}

function Get-ListenerPid([int]$p) {
    foreach ($l in (netstat -ano 2>$null | Select-String (':{0} ' -f $p) | Select-String 'LISTENING')) {
        if ($l.Line -match 'LISTENING\s+(\d+)\s*$') { return [int]$Matches[1] }
    }
    return $null
}

function Test-PortListening([int]$p) {
    return ($null -ne (Get-ListenerPid $p))
}

function Read-HostState {
    if (Test-Path -LiteralPath $StateFile) {
        try {
            $o = Get-Content -LiteralPath $StateFile -Raw | ConvertFrom-Json
            if ($o -and $o.PSObject.Properties['hosts']) { return $o }
        } catch { }
    }
    return [pscustomobject]@{ updatedAt = $null; projectRoot = $ProjectRoot; hosts = @() }
}

function Save-HostState($state) {
    Ensure-RuntimeDir
    $state.updatedAt = (Get-Date).ToString('o')
    $state.projectRoot = $ProjectRoot
    $tmp = $StateFile + '.tmp'
    $state | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $tmp -Encoding UTF8
    Move-Item -LiteralPath $tmp -Destination $StateFile -Force
}

function Set-HostEntry($state, $entry) {
    $list = @()
    foreach ($h in @($state.hosts)) {
        if ($null -eq $h) { continue }
        if ([int]$h.port -ne [int]$entry.port) { $list += $h }
    }
    $list += $entry
    $state.hosts = @($list)
}

function Get-HostEntry($state, [int]$p) {
    foreach ($h in @($state.hosts)) {
        if ($null -eq $h) { continue }
        if ([int]$h.port -eq $p) { return $h }
    }
    return $null
}

function Get-LogTail([string]$path, [int]$lines = 40) {
    if (-not $path -or -not (Test-Path -LiteralPath $path)) { return '' }
    try {
        return ((Get-Content -LiteralPath $path -Tail $lines -ErrorAction Stop) -join "`n")
    } catch {
        return ''
    }
}

function Write-HostFailure {
    param([string]$CommandName, [int]$TargetPort, $ProcessId, [string]$ErrorMessage, [string]$LogPath)
    Ensure-RuntimeDir
    $obj = [ordered]@{
        at = (Get-Date).ToString('o')
        command = $CommandName
        port = $TargetPort
        pid = $ProcessId
        error = $ErrorMessage
        log = $LogPath
        log_tail = (Get-LogTail $LogPath)
    }
    $obj | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $FailureFile -Encoding UTF8
}

function Test-FrontendHealthy {
    try {
        $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8080/' -UseBasicParsing -TimeoutSec 5 -ErrorAction Stop
        return ([int]$r.StatusCode -lt 500)
    } catch {
        $resp = $_.Exception.Response
        if ($resp) {
            try { return ([int]$resp.StatusCode -lt 500) } catch { }
        }
        return $false
    }
}

function Test-ApiProbe([int]$p) {
    foreach ($b in @('http://127.0.0.1', 'http://localhost')) {
        try {
            $r = Invoke-WebRequest -Uri ("{0}:{1}{2}" -f $b, $p, $ProbePath) -Method POST `
                -ContentType 'application/x-www-form-urlencoded' -Body 'query={}' `
                -UseBasicParsing -TimeoutSec 8 -ErrorAction Stop
            if ([int]$r.StatusCode -eq 200) { return $true }
        } catch { }
    }
    return $false
}

function Stop-ProcessTree([int]$ProcessId) {
    $proc = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if ($null -eq $proc) { return $true }
    & taskkill.exe /PID $ProcessId /T /F 2>&1 | Out-Null
    Start-Sleep -Milliseconds 500
    return ($null -eq (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue))
}

function Wait-PortReleased([int]$p, [int]$TimeoutSec = 30) {
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if (-not (Test-PortListening $p)) { return $true }
        Start-Sleep -Seconds 1
    }
    return (-not (Test-PortListening $p))
}

function Start-FrontendHost {
    $listener = Get-ListenerPid 8080
    if ($null -ne $listener) {
        return @{ port = 8080; owned = $false; pid = $listener; process = 'existing';
                  startedAt = $null; command = 'reuse'; cwd = $null; logOut = $null;
                  logErr = $null; healthy = (Test-FrontendHealthy) }
    }
    if (-not (Test-Path -LiteralPath $FrontendDir)) { throw "frontend dir not found: $FrontendDir" }
    Ensure-RuntimeDir
    $outLog = Join-Path $LogDir '8080.out.log'
    $errLog = Join-Path $LogDir '8080.err.log'
    Remove-FileQuiet @($outLog, $errLog)

    $oldNode = $env:NODE_OPTIONS
    $oldBrowser = $env:BROWSER
    $nodeMajor = 0
    try {
        $nodeVer = (& node --version) 2>$null
        if ($nodeVer -match 'v(\d+)') { $nodeMajor = [int]$Matches[1] }
    } catch { }
    # Node 16 rejects --openssl-legacy-provider in NODE_OPTIONS; only inject when supported.
    if ($nodeMajor -ge 17) { $env:NODE_OPTIONS = '--openssl-legacy-provider' }
    $env:BROWSER = 'none'
    try {
        $proc = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', 'npm run dev' `
            -WorkingDirectory $FrontendDir -RedirectStandardOutput $outLog `
            -RedirectStandardError $errLog -WindowStyle Hidden -PassThru
    } finally {
        if ($null -eq $oldNode) { Remove-Item Env:NODE_OPTIONS -ErrorAction SilentlyContinue }
        else { $env:NODE_OPTIONS = $oldNode }
        if ($null -eq $oldBrowser) { Remove-Item Env:BROWSER -ErrorAction SilentlyContinue }
        else { $env:BROWSER = $oldBrowser }
    }

    $deadline = (Get-Date).AddSeconds($FrontendTimeoutSec)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 2
        if (Test-FrontendHealthy) {
            return @{ port = 8080; owned = $true; pid = $proc.Id; process = 'cmd';
                      startedAt = (Get-Date).ToString('o'); command = 'npm run dev';
                      cwd = $FrontendDir; logOut = $outLog; logErr = $errLog; healthy = $true }
        }
        if ($proc.HasExited) { break }
    }
    if (-not $proc.HasExited) { Stop-ProcessTree $proc.Id | Out-Null }
    throw "8080 did not become healthy within ${FrontendTimeoutSec}s (log: $outLog)"
}

function Start-ApiHost([int]$p) {
    $listener = Get-ListenerPid $p
    if ($null -ne $listener) {
        return @{ port = $p; owned = $false; pid = $listener; process = 'existing';
                  startedAt = $null; command = 'reuse'; cwd = $null; logOut = $null;
                  logErr = $null; healthy = (Test-ApiProbe $p) }
    }
    if (-not (Test-Path -LiteralPath $WebDemo)) { throw "Web.Demo not found: $WebDemo" }
    if (-not (Test-Path -LiteralPath $ApiHost)) { throw "api-host.ps1 not found: $ApiHost" }
    Ensure-RuntimeDir
    $log = Join-Path $LogDir ("{0}.out.log" -f $p)
    Remove-FileQuiet @($log)

    $tag = [guid]::NewGuid().ToString('N')
    $tmpOut = Join-Path $env:TEMP ("api-host-$tag.out")
    $tmpErr = Join-Path $env:TEMP ("api-host-$tag.err")
    $argList = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $ApiHost, 'start',
                 '-Port', "$p", '-WebDemo', $WebDemo, '-Base', 'http://localhost', '-NoState',
                 '-ProbeTimeoutSec', "$ApiTimeoutSec")
    $child = Start-Process -FilePath 'powershell.exe' -ArgumentList $argList `
        -RedirectStandardOutput $tmpOut -RedirectStandardError $tmpErr `
        -WindowStyle Hidden -PassThru
    while (-not $child.HasExited) { Start-Sleep -Milliseconds 200 }
    $child.WaitForExit()
    $out = @()
    if (Test-Path -LiteralPath $tmpOut) { $out += Get-Content -LiteralPath $tmpOut -ErrorAction SilentlyContinue }
    if (Test-Path -LiteralPath $tmpErr) { $out += Get-Content -LiteralPath $tmpErr -ErrorAction SilentlyContinue }
    Remove-FileQuiet @($tmpOut, $tmpErr)
    $out | Set-Content -LiteralPath $log -Encoding UTF8

    $joined = $out -join "`n"
    $procPid = $null
    if ($joined -match 'pid\s+(\d+)') { $procPid = [int]$Matches[1] }
    if ($joined -notmatch 'IIS Express started') {
        if ($null -ne $procPid) { Stop-ProcessTree $procPid | Out-Null }
        throw "api-host start failed on :$p (log: $log)"
    }
    if ($null -eq $procPid) { throw "api-host start reported success but no pid on :$p" }
    if (-not (Test-ApiProbe $p)) {
        Stop-ProcessTree $procPid | Out-Null
        throw "api-host start reported success but probe failed on :$p"
    }
    return @{ port = $p; owned = $true; pid = $procPid; process = 'iisexpress';
              startedAt = (Get-Date).ToString('o'); command = ('api-host start -Port {0}' -f $p);
              cwd = $WebDemo; logOut = $log; logErr = $null; healthy = $true }
}

function Start-Target([int]$p) {
    if ($p -eq 8080) { return Start-FrontendHost }
    if ($p -eq 6337 -or $p -eq 6338) { return Start-ApiHost $p }
    throw "unsupported port: $p"
}

function Get-TargetStatus([int]$p) {
    $state = Read-HostState
    $entry = Get-HostEntry $state $p
    $listener = Get-ListenerPid $p
    $healthy = $false
    if ($null -ne $listener) {
        if ($p -eq 8080) { $healthy = Test-FrontendHealthy } else { $healthy = Test-ApiProbe $p }
    }
    $owned = $false
    $ownedPid = $null
    if ($null -ne $entry) {
        $owned = [bool]$entry.owned
        $ownedPid = $entry.pid
    }
    return @{ port = $p; listening = ($null -ne $listener); listenerPid = $listener;
              healthy = $healthy; owned = $owned; ownedPid = $ownedPid }
}

function Stop-Target([int]$p, [bool]$Explicit) {
    $state = Read-HostState
    $entry = Get-HostEntry $state $p
    $listener = Get-ListenerPid $p
    if ($null -eq $entry -or -not [bool]$entry.owned) {
        if ($Explicit -and ($null -ne $listener)) {
            return @{ port = $p; ok = $false; refused = $true; skipped = $false;
                      reason = 'owned=false (not started by host-manager)'; listenerPid = $listener }
        }
        return @{ port = $p; ok = $true; refused = $false; skipped = $true;
                  reason = 'nothing owned to stop'; listenerPid = $listener }
    }

    $ownedPid = 0
    try { $ownedPid = [int]$entry.pid } catch { $ownedPid = 0 }
    $proc = if ($ownedPid -gt 0) { Get-Process -Id $ownedPid -ErrorAction SilentlyContinue } else { $null }
    if ($null -eq $proc) {
        $entry.owned = $false
        $entry.pid = $null
        $entry | Add-Member -NotePropertyName healthy -NotePropertyValue $false -Force
        $entry | Add-Member -NotePropertyName stoppedAt -NotePropertyValue (Get-Date).ToString('o') -Force
        Set-HostEntry $state $entry
        Save-HostState $state
        if ($null -ne $listener) {
            return @{ port = $p; ok = $false; refused = $true; skipped = $false;
                      reason = 'recorded pid is gone but port is still listening'; listenerPid = $listener }
        }
        return @{ port = $p; ok = $true; refused = $false; skipped = $true;
                  reason = 'recorded pid already exited'; listenerPid = $null }
    }

    $allowed = @('cmd', 'node', 'iisexpress')
    if ($allowed -notcontains $proc.ProcessName) {
        return @{ port = $p; ok = $false; refused = $true; skipped = $false;
                  reason = ('records pid {0} is {1}, refusing to stop' -f $ownedPid, $proc.ProcessName);
                  listenerPid = $listener }
    }

    Stop-ProcessTree $ownedPid | Out-Null
    $released = Wait-PortReleased $p 30
    $entry.owned = $false
    $entry.pid = $null
    $entry | Add-Member -NotePropertyName healthy -NotePropertyValue $false -Force
    $entry | Add-Member -NotePropertyName stoppedAt -NotePropertyValue (Get-Date).ToString('o') -Force
    Set-HostEntry $state $entry
    Save-HostState $state
    if (-not $released) {
        return @{ port = $p; ok = $false; refused = $false; skipped = $false;
                  reason = 'owned process stopped but port was not released'; listenerPid = (Get-ListenerPid $p) }
    }
    return @{ port = $p; ok = $true; refused = $false; skipped = $false;
              reason = 'stopped'; listenerPid = $null }
}

$targets = if ($Port -ne 0) { @($Port) } else { @(8080, 6337) }
foreach ($p in $targets) {
    if ($p -notin @(8080, 6337, 6338)) {
        Write-Error "unsupported port: $p (allowed: 8080 / 6337 / 6338)"
        exit 2
    }
}

if ($Command -eq 'status') {
    $results = @()
    foreach ($p in $targets) { $results += Get-TargetStatus $p }
    $payload = [pscustomobject]@{ ok = $true; command = 'status'; projectRoot = $ProjectRoot; hosts = @($results) }
    if ($Json) {
        $payload | ConvertTo-Json -Depth 8
    } else {
        foreach ($r in $results) {
            Write-Host ("[{0}] listening={1} healthy={2} owned={3} listenerPid={4}" -f $r.port, $r.listening, $r.healthy, $r.owned, $r.listenerPid)
        }
    }
    exit 0
}

if ($Command -eq 'stop') {
    $results = @()
    $hardFail = $false
    $failure = $null
    $explicit = ($targets.Count -eq 1)
    foreach ($p in $targets) {
        $r = Stop-Target $p $explicit
        $results += $r
        if (-not $r.ok) {
            $hardFail = $true
            if (-not $r.refused) {
                $logPath = if ($p -eq 8080) { Join-Path $LogDir '8080.out.log' } else { Join-Path $LogDir ("{0}.out.log" -f $p) }
                Write-HostFailure -CommandName 'stop' -TargetPort $p -ProcessId (Get-ListenerPid $p) -ErrorMessage $r.reason -LogPath $logPath
                $failure = [ordered]@{ port = $p; error = $r.reason; log = $logPath }
            }
        }
    }
    $payload = [pscustomobject]@{ ok = (-not $hardFail); command = 'stop'; projectRoot = $ProjectRoot; hosts = @($results); failure = $failure }
    if ($Json) {
        $payload | ConvertTo-Json -Depth 8
    } else {
        foreach ($r in $results) {
            Write-Host ("[{0}] ok={1} refused={2} skipped={3} reason={4}" -f $r.port, $r.ok, $r.refused, $r.skipped, $r.reason)
        }
    }
    if ($explicit -and $results[0].refused) { exit 3 }
    if ($hardFail) { exit 1 }
    exit 0
}

Ensure-RuntimeDir
Remove-Item -LiteralPath $FailureFile -Force -ErrorAction SilentlyContinue
$state = Read-HostState
$results = @()
$failure = $null
$hardFail = $false
foreach ($p in $targets) {
    try {
        $entry = Start-Target $p
        $existing = Get-HostEntry $state $p
        $keepManaged = $false
        if (-not [bool]$entry.owned -and $null -ne $existing -and [bool]$existing.owned) {
            $existingPid = 0
            try { $existingPid = [int]$existing.pid } catch { $existingPid = 0 }
            if ($existingPid -gt 0 -and $null -ne (Get-Process -Id $existingPid -ErrorAction SilentlyContinue)) {
                $keepManaged = $true
            }
        }
        if (-not $keepManaged) {
            Set-HostEntry $state $entry
            Save-HostState $state
        }
        $results += $entry
    } catch {
        $msg = $_.Exception.Message
        $logPath = if ($p -eq 8080) { Join-Path $LogDir '8080.out.log' } else { Join-Path $LogDir ("{0}.out.log" -f $p) }
        Write-HostFailure -CommandName $Command -TargetPort $p -ProcessId (Get-ListenerPid $p) -ErrorMessage $msg -LogPath $logPath
        $failure = [ordered]@{ port = $p; error = $msg; log = $logPath }
        $hardFail = $true
        break
    }
}
$payload = [pscustomobject]@{ ok = (-not $hardFail); command = $Command; projectRoot = $ProjectRoot; hosts = @($results); failure = $failure }
if ($Json) {
    $payload | ConvertTo-Json -Depth 8
} else {
    foreach ($r in $results) {
        Write-Host ("[{0}] owned={1} pid={2} healthy={3}" -f $r.port, $r.owned, $r.pid, $r.healthy)
    }
    if ($failure) { Write-Host ("[failure] port={0} error={1}" -f $failure.port, $failure.error) }
}
if ($hardFail) { exit 1 }
exit 0
