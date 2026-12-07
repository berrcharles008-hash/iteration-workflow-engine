<#
.SYNOPSIS
  P0.4 smoke tests for host-manager.ps1 (H1-H7).
.DESCRIPTION
  Exercises 8080 cold start / reuse / stop, 6337 reuse (system PID 4),
  6338 cold start / stop, startup failure evidence, and stop refusal for
  non-managed listeners. Requires the project frontend and Web.Demo paths.
.PARAMETER ProjectRoot
  Project workspace root. Defaults to IWF_PROJECT_ROOT or the current
  directory when it contains front-end/ecic_critical_illness_center.
#>
[CmdletBinding()]
param(
    [string]$ProjectRoot = $env:IWF_PROJECT_ROOT
)
$ErrorActionPreference = 'Stop'

$SkillRoot   = Split-Path -Parent $PSScriptRoot
$HostMgr     = Join-Path $PSScriptRoot 'host-manager.ps1'
$RuntimeDir  = Join-Path $SkillRoot 'runtime\m2b-gate0'
$FailureFile = Join-Path $RuntimeDir 'host-failure.json'
$FrontendRel = 'front-end\ecic_critical_illness_center'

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
    Write-Host 'project root not found: pass -ProjectRoot or set IWF_PROJECT_ROOT'
    exit 2
}

$Results = @()
function Check([string]$Name, [bool]$Condition, [string]$Detail = '') {
    $script:Results += [pscustomobject]@{ name = $Name; ok = $Condition; detail = $Detail }
    if ($Condition) {
        Write-Host ("  PASS {0}" -f $Name)
    } else {
        Write-Host ("  FAIL {0}  {1}" -f $Name, $Detail)
    }
}

function Invoke-HostManager([string[]]$Arguments) {
    $tag = [guid]::NewGuid().ToString('N')
    $outFile = Join-Path $env:TEMP ("host-manager-$tag.out")
    $errFile = Join-Path $env:TEMP ("host-manager-$tag.err")
    $all = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $HostMgr) + $Arguments
    $proc = Start-Process -FilePath 'powershell.exe' -ArgumentList $all `
        -RedirectStandardOutput $outFile -RedirectStandardError $errFile `
        -WindowStyle Hidden -PassThru
    while (-not $proc.HasExited) { Start-Sleep -Milliseconds 200 }
    $proc.WaitForExit()
    $stdout = ''
    $stderr = ''
    if (Test-Path -LiteralPath $outFile) {
        $rawOut = Get-Content -LiteralPath $outFile -Raw -ErrorAction SilentlyContinue
        if ($null -ne $rawOut) { $stdout = $rawOut }
    }
    if (Test-Path -LiteralPath $errFile) {
        $rawErr = Get-Content -LiteralPath $errFile -Raw -ErrorAction SilentlyContinue
        if ($null -ne $rawErr) { $stderr = $rawErr }
    }
    $rc = $proc.ExitCode
    $text = $stdout + $stderr
    $json = Convert-JsonSafe $stdout
    if ($null -eq $json) { $json = Convert-JsonSafe $text }
    foreach ($f in @($outFile, $errFile)) {
        try {
            if (Test-Path -LiteralPath $f) { Remove-Item -LiteralPath $f -Force -ErrorAction Stop }
        } catch { }
    }
    return [pscustomobject]@{ rc = $rc; out = $text; json = $json }
}

function Convert-JsonSafe([string]$Text) {
    if (-not $Text) { return $null }
    try { return ($Text | ConvertFrom-Json) } catch { return $null }
}

function Get-FirstHost($Json) {
    if ($null -eq $Json) { return $null }
    $hosts = @($Json.hosts)
    if ($hosts.Count -eq 0) { return $null }
    return $hosts[0]
}

function Get-PortStatus([int]$p) {
    $r = Invoke-HostManager @('status', '-Port', "$p", '-ProjectRoot', $ProjectRoot, '-Json')
    $j = Convert-JsonSafe $r.out
    return Get-FirstHost $j
}

function Get-StateEntry([int]$p) {
    $f = Join-Path $RuntimeDir 'host-state.json'
    if (-not (Test-Path -LiteralPath $f)) { return $null }
    try {
        $o = Get-Content -LiteralPath $f -Raw | ConvertFrom-Json
        foreach ($h in @($o.hosts)) {
            if ($null -ne $h -and [int]$h.port -eq $p) { return $h }
        }
    } catch { }
    return $null
}

Write-Host '=== host-manager smoke tests (H1-H7) ==='
Write-Host ("projectRoot={0}" -f $ProjectRoot)

$listener6337 = $null
foreach ($line in (netstat -ano 2>$null | Select-String ':6337 ' | Select-String 'LISTENING')) {
    if ($line.Line -match 'LISTENING\s+(\d+)\s*$') { $listener6337 = [int]$Matches[1]; break }
}
if ($null -eq $listener6337) {
    Write-Host 'preflight failed: :6337 is not listening (system IIS prerequisite missing)'
    exit 2
}
if ($listener6337 -ne 4) {
    Write-Host ("preflight failed: :6337 listener pid is {0}, expected system PID 4" -f $listener6337)
    exit 2
}
Write-Host ("preflight: :6337 listener pid={0}" -f $listener6337)

$null = Invoke-HostManager @('stop', '-Port', '8080', '-ProjectRoot', $ProjectRoot, '-Json')
$null = Invoke-HostManager @('stop', '-Port', '6338', '-ProjectRoot', $ProjectRoot, '-Json')
$pre8080 = Get-PortStatus 8080
$pre6338 = Get-PortStatus 6338
if ($pre8080 -and $pre8080.listening) {
    Write-Host 'preflight failed: :8080 already listening and not managed by host-manager'
    exit 2
}
if ($pre6338 -and $pre6338.listening) {
    Write-Host 'preflight failed: :6338 already listening and not managed by host-manager'
    exit 2
}
Remove-Item -LiteralPath $FailureFile -Force -ErrorAction SilentlyContinue

$ownedPid8080 = $null
$listenerPid8080 = $null

try {
    # H1: 8080 cold start within 180s, owned=true
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $r1 = Invoke-HostManager @('start', '-Port', '8080', '-ProjectRoot', $ProjectRoot, '-Json')
    $sw.Stop()
    $j1 = Convert-JsonSafe $r1.out
    $h1 = Get-FirstHost $j1
    $s1 = Get-PortStatus 8080
    $ok1 = ($j1 -and $j1.ok -eq $true -and $h1 -and
            $h1.owned -eq $true -and $h1.healthy -eq $true -and
            $s1 -and $s1.listening -eq $true -and $sw.Elapsed.TotalSeconds -le 180)
    Check 'H1 8080 cold start (healthy <=180s, owned=true)' $ok1 `
        ("ok={0} elapsed={1:N1}s owned={2} healthy={3} listening={4}" -f $j1.ok, $sw.Elapsed.TotalSeconds, $h1.owned, $h1.healthy, $s1.listening)
    if ($h1) { $ownedPid8080 = $h1.pid }
    if ($s1) { $listenerPid8080 = $s1.listenerPid }

    # H2: 8080 reuse, no second process, owned=false
    $r2 = Invoke-HostManager @('start', '-Port', '8080', '-ProjectRoot', $ProjectRoot, '-Json')
    $j2 = Convert-JsonSafe $r2.out
    $h2 = Get-FirstHost $j2
    $s2 = Get-PortStatus 8080
    $ownedAlive8080 = $false
    if ($ownedPid8080) {
        $ownedAlive8080 = ($null -ne (Get-Process -Id $ownedPid8080 -ErrorAction SilentlyContinue))
    }
    $ok2 = ($j2 -and $j2.ok -eq $true -and $h2 -and $h2.owned -eq $false -and
            $s2 -and $s2.listening -eq $true -and
            $s2.listenerPid -eq $listenerPid8080 -and
            $ownedAlive8080)
    Check 'H2 8080 reuse (no second process, owned=false)' $ok2 `
        ("ok={0} owned={1} listener={2}/{3}" -f $j2.ok, $h2.owned, $s2.listenerPid, $listenerPid8080)

    # H3: 8080 stop, process tree gone, port released
    $r3 = Invoke-HostManager @('stop', '-Port', '8080', '-ProjectRoot', $ProjectRoot, '-Json')
    $j3 = Convert-JsonSafe $r3.out
    $s3 = Get-PortStatus 8080
    $ownedAliveAfterStop = $false
    if ($ownedPid8080) {
        $ownedAliveAfterStop = ($null -ne (Get-Process -Id $ownedPid8080 -ErrorAction SilentlyContinue))
    }
    $st3 = Get-StateEntry 8080
    $ok3 = ($j3 -and $j3.ok -eq $true -and $s3 -and $s3.listening -eq $false -and
            (-not $ownedAliveAfterStop) -and $st3 -and $st3.owned -eq $false -and $st3.healthy -eq $false)
    Check 'H3 8080 stop (process tree gone, port released)' $ok3 `
        ("ok={0} listening={1} ownedPidAlive={2} stateOwned={3} stateHealthy={4}" -f `
            $j3.ok, $s3.listening, $ownedAliveAfterStop, $(if ($st3) { $st3.owned } else { $null }), $(if ($st3) { $st3.healthy } else { $null }))

    # H4: 6337 reuse, system PID 4 untouched, owned=false
    $r4 = Invoke-HostManager @('start', '-Port', '6337', '-ProjectRoot', $ProjectRoot, '-Json')
    $j4 = Convert-JsonSafe $r4.out
    $h4 = Get-FirstHost $j4
    $s4 = Get-PortStatus 6337
    $ok4 = ($j4 -and $j4.ok -eq $true -and $h4 -and $h4.owned -eq $false -and
            $s4 -and $s4.listening -eq $true -and $s4.listenerPid -eq 4 -and
            $null -ne (Get-Process -Id 4 -ErrorAction SilentlyContinue))
    Check 'H4 6337 reuse (system PID 4 alive, owned=false)' $ok4 `
        ("ok={0} owned={1} listener={2}" -f $j4.ok, $h4.owned, $s4.listenerPid)

    # H5: 6338 cold start / stop
    $r5 = Invoke-HostManager @('start', '-Port', '6338', '-ProjectRoot', $ProjectRoot, '-Json')
    $j5 = Convert-JsonSafe $r5.out
    $h5 = Get-FirstHost $j5
    $s5 = Get-PortStatus 6338
    $start5 = ($j5 -and $j5.ok -eq $true -and $h5 -and $h5.owned -eq $true -and
               $h5.healthy -eq $true -and $s5 -and $s5.listening -eq $true)
    $r5s = Invoke-HostManager @('stop', '-Port', '6338', '-ProjectRoot', $ProjectRoot, '-Json')
    $j5s = Convert-JsonSafe $r5s.out
    $s5s = Get-PortStatus 6338
    $st5 = Get-StateEntry 6338
    $ok5 = ($start5 -and $j5s -and $j5s.ok -eq $true -and $s5s -and $s5s.listening -eq $false -and
            $st5 -and $st5.owned -eq $false -and $st5.healthy -eq $false)
    Check 'H5 6338 cold start/stop (port released)' $ok5 `
        ("start_ok={0} owned={1} healthy={2} stop_ok={3} listening_after={4} stateOwned={5}" -f `
            $j5.ok, $h5.owned, $h5.healthy, $j5s.ok, $s5s.listening, $(if ($st5) { $st5.owned } else { $null }))

    # H6: startup failure writes host-failure.json and exits non-zero
    $bogus = Join-Path $env:TEMP ('p04-bogus-webdemo-' + $PID)
    New-Item -ItemType Directory -Path $bogus -Force | Out-Null
    try {
        $r6 = Invoke-HostManager @('start', '-Port', '6338', '-ProjectRoot', $ProjectRoot, '-WebDemo', $bogus, '-ApiTimeoutSec', '5', '-Json')
        $fj = $null
        if (Test-Path -LiteralPath $FailureFile) {
            try { $fj = Get-Content -LiteralPath $FailureFile -Raw | ConvertFrom-Json } catch { $fj = $null }
        }
        $s6 = Get-PortStatus 6338
        $j6 = Convert-JsonSafe $r6.out
        $ok6 = ($j6 -and $j6.ok -eq $false -and $j6.failure -and $fj -and [int]$fj.port -eq 6338 -and
                $s6 -and $s6.listening -eq $false)
        Check 'H6 startup failure (ok=false + host-failure.json)' $ok6 `
            ("ok={0} failure={1} port={2} listening={3}" -f $j6.ok, (Test-Path -LiteralPath $FailureFile), $(if ($fj) { $fj.port } else { $null }), $s6.listening)
    } finally {
        if (Test-Path -LiteralPath $bogus) { Remove-Item -LiteralPath $bogus -Recurse -Force }
    }

    # H7: stop refuses non-managed 6337, PID 4 untouched
    $r7 = Invoke-HostManager @('stop', '-Port', '6337', '-ProjectRoot', $ProjectRoot, '-Json')
    $j7 = Convert-JsonSafe $r7.out
    $s7 = Get-PortStatus 6337
    $refused7 = $false
    if ($j7) {
        $h7 = @($j7.hosts)
        if ($h7.Count -gt 0 -and $h7[0].refused -eq $true) { $refused7 = $true }
    }
    $ok7 = ($j7 -and $j7.ok -eq $false -and $refused7 -and $s7 -and $s7.listening -eq $true -and
            $s7.listenerPid -eq 4 -and $null -ne (Get-Process -Id 4 -ErrorAction SilentlyContinue))
    Check 'H7 non-managed stop refused (PID 4 untouched)' $ok7 `
        ("refused={0} listener={1}" -f $refused7, $s7.listenerPid)
} finally {
    $null = Invoke-HostManager @('stop', '-Port', '8080', '-ProjectRoot', $ProjectRoot, '-Json')
    $null = Invoke-HostManager @('stop', '-Port', '6338', '-ProjectRoot', $ProjectRoot, '-Json')
}

$fails = @($Results | Where-Object { -not $_.ok })
Write-Host ''
Write-Host ("RESULT: {0} passed / {1} failed (of {2})" -f ($Results.Count - $fails.Count), $fails.Count, $Results.Count)
if ($fails.Count -gt 0) {
    foreach ($f in $fails) { Write-Host ("  FAILED: {0}  {1}" -f $f.name, $f.detail) }
    exit 1
}
exit 0
