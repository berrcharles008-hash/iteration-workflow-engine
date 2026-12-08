# cs-build.ps1 —— 后端 .NET Framework 解决方案构建（Gate 2 / 04-step-5-build slow 层）
#
# 背景：本机 msbuild 不在 PATH（VS 装在 VS18 Enterprise），Gate 1 从未验过后端编译。
# 本脚本用 vswhere 解析 msbuild，固定 Debug 配置构建 .Web.sln，产出 log + JSON 摘要，
# 供 node-spec 的 `cmd_exit`（slow）+ `yaml_field rc==0`（fast）判定。
#
# 用法：
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts/cs-build.ps1 `
#       -Sln back-end/EmergencyCriticalIllnessCenter/SJ.ECIC.CriticalIllnessCenter.Web.sln `
#       -Json <skill>/runtime/m2b-gate1/runs/<iter>/logs/04-build.json `
#       -Log  <skill>/runtime/m2b-gate1/runs/<iter>/logs/04-build.log
#
# 退出码：0 = 构建成功；非 0 = 构建失败或环境缺失（rc 原样透传 msbuild 的 exit code）

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Sln,
    [string]$Configuration = 'Debug',
    [string]$Json = '',
    [string]$Log = '',
    [int]$TimeoutSec = 1800
)
$ErrorActionPreference = 'Continue'
$startedAt = Get-Date

function Resolve-MsBuild {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    if (Test-Path $vswhere) {
        $p = & $vswhere -latest -products * -requires Microsoft.Component.MSBuild -find 'MSBuild\**\Bin\MSBuild.exe' 2>$null |
             Select-Object -First 1
        if ($p -and (Test-Path $p)) { return $p }
    }
    $cmd = Get-Command msbuild.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

function Write-Summary([hashtable]$data) {
    if (-not $Json) { return }
    $dir = Split-Path -Parent $Json
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    ($data | ConvertTo-Json -Depth 6) | Set-Content -LiteralPath $Json -Encoding UTF8
}

$slnPath = if ([System.IO.Path]::IsPathRooted($Sln)) { $Sln } else { Join-Path (Get-Location) $Sln }
$summary = @{
    sln          = $slnPath
    configuration = $Configuration
    msbuild      = ''
    rc           = -1
    timed_out    = $false
    started_at   = $startedAt.ToString('yyyy-MM-ddTHH:mm:ss')
    finished_at  = ''
    wall_s       = 0
    log          = $Log
    outputs      = @()
    errors       = @()
}

if (-not (Test-Path $slnPath)) {
    $summary.errors += "sln 不存在: $slnPath"
    Write-Host "[build] FAIL sln 不存在: $slnPath"
    Write-Summary $summary
    exit 2
}

$msbuild = Resolve-MsBuild
if (-not $msbuild) {
    $summary.errors += 'msbuild 未找到（vswhere 与 PATH 均失败）'
    Write-Host '[build] FAIL msbuild 未找到'
    Write-Summary $summary
    exit 3
}
$summary.msbuild = $msbuild
Write-Host "[build] msbuild=$msbuild"
Write-Host "[build] sln=$slnPath"

$logPath = $Log
if ($logPath) {
    $logDir = Split-Path -Parent $logPath
    if ($logDir -and -not (Test-Path $logDir)) { New-Item -ItemType Directory -Force -Path $logDir | Out-Null }
}

$argv = @($slnPath, "/p:Configuration=$Configuration", '/t:Build', '/v:minimal', '/nologo', '/m')
$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = $msbuild
$psi.Arguments = ($argv | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' '
$psi.UseShellExecute = $false
$psi.RedirectStandardOutput = $true
$psi.RedirectStandardError = $true
$psi.CreateNoWindow = $true

$proc = New-Object System.Diagnostics.Process
$proc.StartInfo = $psi
[void]$proc.Start()
$outTask = $proc.StandardOutput.ReadToEndAsync()
$errTask = $proc.StandardError.ReadToEndAsync()
if (-not $proc.WaitForExit($TimeoutSec * 1000)) {
    $summary.timed_out = $true
    try { $proc.Kill() } catch { }
    Write-Host "[build] TIMEOUT ${TimeoutSec}s"
} else {
    [void]$proc.WaitForExit()
}
$stdout = $outTask.Result
$stderr = $errTask.Result
$rc = $proc.ExitCode

$combined = ($stdout + "`n" + $stderr)
if ($logPath) { $combined | Set-Content -LiteralPath $logPath -Encoding UTF8 }

$errLines = ($combined -split "`r?`n") | Where-Object { $_ -match ':\s*error\s|error MSB|Build FAILED' } |
            Select-Object -First 40
$summary.errors = @($errLines)
$summary.rc = if ($summary.timed_out) { 124 } else { $rc }

# 构建产物：本次构建后写入的 dll（mtime >= startedAt）
$slnDir = Split-Path -Parent $slnPath
$outputs = @()
Get-ChildItem -LiteralPath $slnDir -Recurse -Filter '*.dll' -ErrorAction SilentlyContinue |
    Where-Object { $_.LastWriteTime -ge $startedAt.AddSeconds(-5) -and $_.FullName -notmatch '\\obj\\' } |
    Select-Object -First 40 |
    ForEach-Object { $outputs += @{ path = $_.FullName; mtime = $_.LastWriteTime.ToString('yyyy-MM-ddTHH:mm:ss') } }
$summary.outputs = $outputs

$finishedAt = Get-Date
$summary.finished_at = $finishedAt.ToString('yyyy-MM-ddTHH:mm:ss')
$summary.wall_s = [int]($finishedAt - $startedAt).TotalSeconds
Write-Summary $summary

Write-Host ("[build] rc={0} wall={1}s outputs={2} errors={3}" -f $summary.rc, $summary.wall_s, $summary.outputs.Count, $summary.errors.Count)
if ($summary.errors.Count -gt 0) { $summary.errors | Select-Object -First 8 | ForEach-Object { Write-Host "[build] $($_)" } }
exit $summary.rc
