# Sync-back script: copy engine/template/script layers from the workspace skill
# to a source engine repo checkout.
# ASCII-only on purpose: Windows PowerShell 5.1 reads BOM-less UTF-8 as ANSI.
#
# Repo path resolution (highest priority first):
#   1) -RepoPath <path>
#   2) $env:IWF_ENGINE_SRC   (same env var as `audit-engine.py --src` / A6 reflux level)
#   3) neither -> exit 1 with a hint (the engine repo must never be hard-coded here)
param([string]$RepoPath, [string[]]$SkipDirs, [switch]$Commit)

$ErrorActionPreference = 'Stop'
$cur = Split-Path -Parent $PSScriptRoot                       # <cb>\skills\iteration-workflow
$cb  = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))  # <cb>\.codebuddy
$dst = if ($RepoPath) { $RepoPath } elseif ($env:IWF_ENGINE_SRC) { $env:IWF_ENGINE_SRC } else {
    Write-Host 'Engine repo path is not specified.'
    Write-Host '  Use :  -RepoPath <path-to-engine-repo>'
    Write-Host '  Or  :  set env IWF_ENGINE_SRC=<path-to-engine-repo>'
    exit 1
}
if (-not (Test-Path -LiteralPath $dst)) {
    Write-Host ("Engine repo path does not exist: {0}" -f $dst)
    exit 1
}
$msgFile = Join-Path $PSScriptRoot 'sync-back-commit-msg.txt'

$skipList = if ($SkipDirs) { $SkipDirs } else { @('project', 'runtime', 'design', 'adapters', 'docs', 'tests') }
$skipDirs = '\\(' + ($skipList -join '|') + ')\\'
$excl = '__pycache__|\.pyc$|\.bak$|sync-back-commit-msg\.txt|sync-back-to-engine-repo\.ps1'

$copied = @()
foreach ($f in (Get-ChildItem $cur -Recurse -File | Where-Object { $_.FullName -notmatch $skipDirs -and $_.Name -notmatch $excl })) {
    $rel = $f.FullName.Substring($cur.Length + 1)
    $t = Join-Path $dst $rel
    $need = -not (Test-Path -LiteralPath $t) -or ((Get-FileHash -LiteralPath $f.FullName).Hash -ne (Get-FileHash -LiteralPath $t).Hash)
    if ($need) {
        $dir = Split-Path -Parent $t
        if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
        Copy-Item -LiteralPath $f.FullName -Destination $t -Force
        $copied += $rel
    }
}
Write-Host ("Copied {0} file(s):" -f $copied.Count)
$copied | ForEach-Object { Write-Host "  $_" }

# gate-check.mjs: workspace copy lives at <cb>\hooks\gate-check.mjs; keep the newer one
$curHook = Join-Path $cb 'hooks\gate-check.mjs'
$dstHook = Join-Path $dst 'hooks\gate-check.mjs'
if (Test-Path -LiteralPath $curHook) {
    $ct = (Get-Item -LiteralPath $curHook).LastWriteTime
    $dt = if (Test-Path -LiteralPath $dstHook) { (Get-Item -LiteralPath $dstHook).LastWriteTime } else { [datetime]::MinValue }
    Write-Host ("gate-check.mjs | ws-side: {0} | repo-side: {1}" -f $ct, $dt)
    if ($ct -gt $dt) {
        Copy-Item -LiteralPath $curHook -Destination $dstHook -Force
        Write-Host '  -> ws-side newer; overwrote hooks/gate-check.mjs'
    } else {
        Write-Host '  -> repo-side newer; kept as-is'
    }
}

if ($Commit) {
    git -C $dst add -A
    git -C $dst status --short
    git -C $dst commit -F $msgFile
    Write-Host 'Committed.'
} else {
    Write-Host 'Not committed (no -Commit).'
}
