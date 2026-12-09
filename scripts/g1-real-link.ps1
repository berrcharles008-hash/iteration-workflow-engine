#Requires -Version 5.1
<#
.SYNOPSIS
  M2b Gate 1 真链路节点：拉起/复用 8080 + 6337，真调只读 API，落 05-real-link.json。
.DESCRIPTION
  与首版的差异（#95）：**不再一次性调用 host-manager start/ready**，改为
  ① status 探测 → ② 仅对未就绪端口单独 start（各自硬超时 + 独立日志）→ ③ api-verify 真调。
  每步落 `05-real-link.stage.log` 时间戳；超时即写 reachable=false 并 rc=2，不再无限等待。
.PARAMETER IterationId  迭代 ID（缺省读 <skill>/runtime/ACTIVE 第 1 行）。
.PARAMETER FrontendTimeoutSec  8080 冷启动上限（默认 240：实测编译 57s + 余量）。
.PARAMETER ApiTimeoutSec      6337 起停与 api-verify 上限（默认 120）。
#>
[CmdletBinding()]
param(
    [string]$IterationId = '',
    [int]$FrontendTimeoutSec = 240,
    [int]$ApiTimeoutSec = 120,
    [string]$Case = '',
    [string]$CaseJson = '',
    [switch]$SkipFrontend,
    [switch]$AllowWrite
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch {}

$SkillRoot   = Split-Path -Parent $PSScriptRoot
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $SkillRoot)
$Scripts     = $PSScriptRoot
$HostMgr     = Join-Path $Scripts 'host-manager.ps1'
$ApiVerify   = Join-Path $Scripts 'api-verify.ps1'

if (-not $IterationId) {
    $active = Join-Path $SkillRoot 'runtime\ACTIVE'
    if (Test-Path -LiteralPath $active) {
        $IterationId = (Get-Content -LiteralPath $active -Encoding UTF8 -TotalCount 1).Trim()
    }
}
if (-not $IterationId) { $IterationId = 'UNKNOWN' }

$outDir = Join-Path $SkillRoot ('runtime\m2b-gate1\runs\' + $IterationId + '\logs')
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$outFile  = Join-Path $outDir '05-real-link.json'
$stageLog = Join-Path $outDir '05-real-link.stage.log'
$tmpDir   = Join-Path $outDir 'tmp'
New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null

function Stage([string]$msg) {
    $line = '[' + (Get-Date).ToString('HH:mm:ss') + '] ' + $msg
    [System.IO.File]::AppendAllText($stageLog, $line + "`n", (New-Object System.Text.UTF8Encoding($false)))
    Write-Host $line
}

function Invoke-WithTimeout([string]$exe, [string[]]$argv, [int]$timeoutSec, [string]$tag) {
    # ★ Start-Process -PassThru 在带重定向时可能拿不到 ExitCode（实测 null）；
    #   改用 System.Diagnostics.Process + 同步读取，ExitCode 可靠。
    $so = Join-Path $tmpDir ($tag + '.out.txt')
    $se = Join-Path $tmpDir ($tag + '.err.txt')
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $exe
    $quoted = foreach ($a in $argv) { '"' + ([string]$a).Replace('"', '\"') + '"' }
    $psi.Arguments = ($quoted -join ' ')
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    $proc = [System.Diagnostics.Process]::Start($psi)
    $outTask = $proc.StandardOutput.ReadToEndAsync()
    $errTask = $proc.StandardError.ReadToEndAsync()
    $exited = $proc.WaitForExit($timeoutSec * 1000)
    if (-not $exited) {
        # ★ Gate 2（2026-12-08）：只 Kill 父进程杀不掉 npm/node 子进程树 ⇒ 实测卡死 26 分钟未返回。
        #   先用 taskkill /T 杀整棵树，再兜底 Kill 自身。
        try { & taskkill /PID $proc.Id /T /F 2>$null | Out-Null } catch {}
        try { $proc.Kill() } catch {}
        [System.IO.File]::WriteAllText($so, '', (New-Object System.Text.UTF8Encoding($false)))
        return @{ rc = 124; out = ''; timed_out = $true }
    }
    $out = $outTask.Result
    $err = $errTask.Result
    [System.IO.File]::WriteAllText($so, [string]$out, (New-Object System.Text.UTF8Encoding($false)))
    [System.IO.File]::WriteAllText($se, [string]$err, (New-Object System.Text.UTF8Encoding($false)))
    return @{ rc = $proc.ExitCode; out = [string]$out; timed_out = $false }
}

function Get-Hosts {
    $r = Invoke-WithTimeout 'powershell' @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $HostMgr,
        'status', '-ProjectRoot', $ProjectRoot, '-Json') 60 'status'
    try { return ($r.out | ConvertFrom-Json) } catch { return $null }
}

function Test-Port([object]$h, [int]$port) {
    if (-not $h) { return $false }
    $hit = @($h.hosts) | Where-Object { [int]$_.port -eq $port } | Select-Object -First 1
    return [bool]($hit -and $hit.listening -and $hit.healthy)
}

function Write-Result([bool]$reachable, $hosts, [int]$apiRc, [string]$evidence, [string]$note, [int]$stepsTotal, [bool]$allStepsPass) {
    $obj = [ordered]@{
        iteration_id   = $IterationId
        reachable      = $reachable
        hosts          = $hosts
        api_rc         = $apiRc
        steps_total    = $stepsTotal
        all_steps_pass = $allStepsPass
        evidence_dir   = $evidence
        note           = $note
        at             = (Get-Date).ToString('yyyy-MM-ddTHH:mm')
    }
    [System.IO.File]::WriteAllText($outFile, ($obj | ConvertTo-Json -Depth 6),
        (New-Object System.Text.UTF8Encoding($false)))
    Write-Output ($obj | ConvertTo-Json -Depth 6)
}

$hosts = @{ frontend_8080 = $false; api_6337 = $false }

# ① 现状探测
Stage 'stage=probe'
$h = Get-Hosts
$hosts.frontend_8080 = Test-Port $h 8080
$hosts.api_6337 = Test-Port $h 6337
Stage ("probe 8080={0} 6337={1}" -f $hosts.frontend_8080, $hosts.api_6337)

# ② 只对未就绪端口单独 start（各自硬超时）
if ($SkipFrontend) {
    Stage 'stage=skip-8080 (SkipFrontend)'
} elseif (-not $hosts.frontend_8080) {
    Stage ("stage=start-8080 timeout={0}s" -f $FrontendTimeoutSec)
    $r = Invoke-WithTimeout 'powershell' @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $HostMgr,
        'start', '-ProjectRoot', $ProjectRoot, '-Port', '8080', '-FrontendTimeoutSec', [string]$FrontendTimeoutSec, '-Json') ($FrontendTimeoutSec + 30) 'start8080'
    Stage ("start-8080 rc={0} timed_out={1}" -f $r.rc, $r.timed_out)
}
if (-not $hosts.api_6337) {
    Stage ("stage=start-6337 timeout={0}s" -f $ApiTimeoutSec)
    $r = Invoke-WithTimeout 'powershell' @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $HostMgr,
        'start', '-ProjectRoot', $ProjectRoot, '-Port', '6337', '-ApiTimeoutSec', [string]$ApiTimeoutSec, '-Json') ($ApiTimeoutSec + 30) 'start6337'
    Stage ("start-6337 rc={0} timed_out={1}" -f $r.rc, $r.timed_out)
}

$h = Get-Hosts
$hosts.frontend_8080 = Test-Port $h 8080
$hosts.api_6337 = Test-Port $h 6337
Stage ("after-start 8080={0} 6337={1}" -f $hosts.frontend_8080, $hosts.api_6337)

if (-not $hosts.frontend_8080 -and -not $hosts.api_6337) {
    Write-Result $false $hosts -1 '' '8080 与 6337 均不可达（见 stage.log）' 0 $false
    exit 2
}

# ③ 真调只读 API（不 dry-run；宿主已就绪，api-verify 不再管宿主）
Stage ("stage=api-verify timeout={0}s" -f $ApiTimeoutSec)
$ev = ''
$apiRc = 1
$verifyOut = ''
$stepsTotal = 1
$allStepsPass = $false
if (-not $hosts.api_6337) {
    Stage 'api-verify skipped: 6337 未就绪'
} else {
    $verifyArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $ApiVerify,
        '-Port', '6337', '-Repeat', '1', '-NoHostManage')
    if ($Case) { $verifyArgs += @('-Case', $Case) }
    if ($CaseJson) { $verifyArgs += @('-CaseJson', $CaseJson) }
    if ($AllowWrite) { $verifyArgs += @('-AllowWrite') }
    $r = Invoke-WithTimeout 'powershell' $verifyArgs $ApiTimeoutSec 'apiverify'
    $apiRc = $r.rc
    $verifyOut = [string]$r.out
    $line = ($r.out -split "`n") | Where-Object { $_ -match 'api-verify|m2a-evidence' } | Select-Object -Last 1
    if ($line) { $ev = ([string]$line).Trim() }
    # Gate 3（#100）：从 api-verify 汇总行取链式步数/整体结论；单步用例回退为 1 / (rc=0)
    # ★ #103（2026-12-09）：api-verify 输出 `all_steps_pass=True`（首字母大写），旧正则区分大小写 ⇒ 恒不匹配
    $m = [regex]::Match($verifyOut, 'steps=(\d+)\s+all_steps_pass=(true|false)', [System.Text.RegularExpressions.RegexOptions]::IgnoreCase)
    if ($m.Success) {
        $stepsTotal = [int]$m.Groups[1].Value
        $allStepsPass = ($m.Groups[2].Value.ToLowerInvariant() -eq 'true')
    } else {
        $stepsTotal = 1
        $allStepsPass = ($apiRc -eq 0)
    }
    Stage ("api-verify rc={0} timed_out={1} evidence={2} steps={3} all_steps_pass={4}" -f $apiRc, $r.timed_out, $ev, $stepsTotal, $allStepsPass)
}

$reachable = ($hosts.api_6337 -and $apiRc -eq 0)
# Gate 3（brief §4.4 W-3）：写用例的机器可读回滚证据；require ≥2 步（写 + 复原）
if ($AllowWrite) {
    $rollbackFile = Join-Path $outDir '05-write-rollback.json'
    $rbOk = ($allStepsPass -and $stepsTotal -ge 2)
    $rb = [ordered]@{
        case           = $Case
        steps_total    = $stepsTotal
        all_steps_pass = $allStepsPass
        restored       = $rbOk
        baseline_match = $rbOk
        at             = (Get-Date).ToString('yyyy-MM-ddTHH:mm')
    }
    [System.IO.File]::WriteAllText($rollbackFile, ($rb | ConvertTo-Json -Depth 6),
        (New-Object System.Text.UTF8Encoding($false)))
    Stage ("write-rollback restored={0} path={1}" -f $rbOk, $rollbackFile)
}
Write-Result $reachable $hosts $apiRc $ev '' $stepsTotal $allStepsPass
Stage ("stage=done reachable={0}" -f $reachable)
if ($reachable) { exit 0 } else { exit 2 }
