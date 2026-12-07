<#
.SYNOPSIS
  M2a host manager (brief Step 1 / measure 1): make the 05 API channel host ready on :6337.
.DESCRIPTION
  Reuses an already-listening :6337 (full IIS, app pool sj.ecic, physical Web.Demo).
  Only starts a 32-bit IIS Express instance when :6337 is down. It NEVER stops or
  kills non-channel (system IIS / w3wp) processes. State of "did we start it" is
  tracked in runtime/m2a-host.state so `stop` only stops what this script started.
.PARAMETER Command
  start | stop | status | ready
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)][ValidateSet('start','stop','status','ready')][string]$Command = 'status',
    [int]$Port = 6337,
    [string]$Base = 'http://127.0.0.1',
    [string]$WebDemo = '',
    [switch]$NoState,
    [int]$ProbeTimeoutSec = 60
)
$ErrorActionPreference = 'Stop'

$SkillRoot  = Split-Path -Parent $PSScriptRoot
$StateFile  = Join-Path $SkillRoot 'runtime\m2a-host.state'
$RepoRoot   = Split-Path (Split-Path (Split-Path $SkillRoot -Parent) -Parent) -Parent
if (-not $WebDemo) { $WebDemo = Join-Path $RepoRoot 'back-end\EmergencyCriticalIllnessCenter\Web.Demo' }
$IisExpress = 'C:\Program Files (x86)\IIS Express\iisexpress.exe'
$ProbePath  = '/sj_web_app/webapi/ecicsyncsource/PagedListDto'

function Test-PortListening([int]$p) {
    # netstat works without elevation; Get-NetTCPConnection can throw AccessDenied
    $hit = netstat -ano 2>$null | Select-String (':{0} ' -f $p) | Select-String 'LISTENING'
    return ($null -ne $hit)
}
function Get-ListenerInfo([int]$p) {
    foreach ($l in (netstat -ano 2>$null | Select-String (':{0} ' -f $p) | Select-String 'LISTENING')) {
        if ($l.Line -match 'LISTENING\s+(\d+)\s*$') { return @{ Pid = [int]$Matches[1] } }
    }
    return $null
}
function Test-HostProbe([string]$base, [int]$p) {
    foreach ($b in @($base, 'http://localhost')) {
        try {
            $r = Invoke-WebRequest -Uri ("{0}:{1}{2}" -f $b, $p, $ProbePath) -Method POST `
                 -ContentType 'application/x-www-form-urlencoded' -Body 'query={}' `
                 -UseBasicParsing -TimeoutSec 8 -ErrorAction Stop
            if ($r.StatusCode -eq 200) { return $true }
        } catch { }
    }
    return $false
}
function Save-HostState([int]$startPid) {
    if ($NoState) { return }
    # best-effort: if the primary state location is ACL-denied, fall back to a writable temp
    $s = @{ host = 'iis-express-x86'; port = $Port; startedPid = $startPid; startedAt = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'); note = 'M2a-managed IIS Express instance' }
    $json = $s | ConvertTo-Json
    try {
        $dir = Split-Path -Parent $StateFile
        if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force -ErrorAction Stop | Out-Null }
        Set-Content -Path $StateFile -Value $json -Encoding UTF8 -ErrorAction Stop
        return
    } catch {
        $fallback = Join-Path ([System.IO.Path]::GetTempPath()) 'm2a-host.state'
        try { Set-Content -Path $fallback -Value $json -Encoding UTF8 -ErrorAction Stop
              Write-Warning "[api-host] primary state path denied; wrote to $fallback" }
        catch { Write-Warning "[api-host] could not persist host state: " + $_.Exception.Message }
    }
}
function Start-IisExpress([int]$p) {
    if (-not (Test-Path $IisExpress)) { throw "IIS Express not found: $IisExpress" }
    $pathArg = '/path:"{0}"' -f $WebDemo
    $argList = @("/port:$p", $pathArg, '/clr:v4.0')
    Write-Host "[api-host] starting IIS Express (port $p, path $WebDemo)"
    return (Start-Process -FilePath $IisExpress -ArgumentList $argList -WindowStyle Hidden -PassThru)
}
function Wait-Ready([string]$b, [int]$p) {
    $deadline = (Get-Date).AddSeconds($ProbeTimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if (Test-HostProbe $b $p) { return $true }
        Start-Sleep -Seconds 1
    }
    return $false
}

switch ($Command) {
    'status' {
        $listening = Test-PortListening $Port
        $info = Get-ListenerInfo $Port
        $probe = if ($listening) { Test-HostProbe $Base $Port } else { $false }
        [pscustomobject]@{ port = $Port; listening = $listening; listenerPid = $info.Pid; probe200 = $probe } | ConvertTo-Json
    }
    'ready' {
        if (Test-PortListening $Port) {
            Write-Host "[api-host] :$Port already listening -> reused (system IIS / existing listener, not started)"
            exit 0
        }
        $proc = Start-IisExpress $Port
        Write-Host "[api-host] IIS Express pid $($proc.Id) starting on :$Port"
        if (Wait-Ready $Base $Port) {
            Save-HostState $proc.Id
            Write-Host "[api-host] IIS Express started (pid $($proc.Id)) -> :$Port ready"
            exit 0
        }
        if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
        Write-Host "[api-host] IIS Express did not reach 200 on :$Port within ${ProbeTimeoutSec}s"
        exit 1
    }
    'start' {
        if (Test-PortListening $Port) { Write-Host "[api-host] :$Port already in use -> reuse, not starting a second host"; exit 0 }
        $proc = Start-IisExpress $Port
        Write-Host "[api-host] IIS Express pid $($proc.Id) starting on :$Port"
        if (Wait-Ready $Base $Port) { Save-HostState $proc.Id; Write-Host "[api-host] IIS Express started (pid $($proc.Id))"; exit 0 }
        if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
        Write-Host "[api-host] start timeout"; exit 1
    }
    'stop' {
        $startPid = $null
        if (Test-Path $StateFile) { $startPid = (Get-Content $StateFile -Raw | ConvertFrom-Json).startedPid }
        if ($null -eq $startPid) {
            Write-Host "[api-host] no M2a-managed IIS Express recorded -> nothing to stop (system IIS left untouched)"
            exit 0
        }
        $proc = Get-Process -Id $startPid -ErrorAction SilentlyContinue
        if ($null -eq $proc) {
            Write-Host "[api-host] recorded pid $startPid not running -> state cleared"
            Remove-Item $StateFile -ErrorAction SilentlyContinue
            exit 0
        }
        if ($proc.ProcessName -ne 'iisexpress') {
            Write-Host "[api-host] recorded pid is not iisexpress -> refusing to stop (safety)"
            exit 1
        }
        Stop-Process -Id $proc.Id -Force
        Remove-Item $StateFile -ErrorAction SilentlyContinue
        Write-Host "[api-host] stopped M2a IIS Express pid $($proc.Id)"
        exit 0
    }
}
