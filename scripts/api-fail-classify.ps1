<#
.SYNOPSIS
  M2a failure classifier (brief Step 3 / measure 3): attribute a failed api-verify run
  to one of the 4 known classes + unknown (X), and emit the remediation hint.
.DESCRIPTION
  Consumes an evidence dir produced by api-verify.ps1 (request.txt / response.txt /
  keylogs.txt / result.json) and returns a classification:
    P  backslash-path   -> normalize to forward slashes, retry once, else human
    B  param-binding    -> complex param not bound / BLL reflection unavailable (human)
    R  BLL-reflection   -> reflection direct-call / type-instance-not-found (human)
    D  dict-interface   -> parent-page dict (ETDictTriage...Groups) missing -> list 0
                           (auto: switch case to direct data API, register D evidence)
    X  unknown          -> human triage required; MUST NOT be silently passed
.PARAMETER EvidenceDir
  Path to one run dir under runtime/metrics/m2a-evidence/.
.PARAMETER AutoRetry
  When a P-class is detected, normalize backslashes and re-issue the request once.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$EvidenceDir,
    [int]$Port = 6337,
    [string]$Base = 'http://127.0.0.1',
    [switch]$AutoRetry
)
$ErrorActionPreference = 'Stop'

if (-not (Test-Path $EvidenceDir)) { Write-Host "evidence dir not found: $EvidenceDir"; exit 1 }

$req   = Get-Content (Join-Path $EvidenceDir 'request.txt')  -ErrorAction SilentlyContinue
$resp  = Get-Content (Join-Path $EvidenceDir 'response.txt') -ErrorAction SilentlyContinue -Raw
$logs  = Get-Content (Join-Path $EvidenceDir 'keylogs.txt')  -ErrorAction SilentlyContinue -Raw
$resJson = $null
try { $resJson = (Get-Content (Join-Path $EvidenceDir 'result.json') -Raw | ConvertFrom-Json) } catch {}

# normalize null evidence to '' so .Contains() is safe
if ($null -eq $req)  { $req = '' }
if ($null -eq $resp) { $resp = '' }
if ($null -eq $logs) { $logs = '' }

# Chinese match tokens built from Unicode code points, so this .ps1 stays ASCII-only.
# (Windows PowerShell 5.1 decodes BOM-less UTF-8 source with the system ANSI code page,
#  which would corrupt literal Chinese and make the regexes silently never match.)
function New-CnToken([int[]]$cps) {
    $sb = New-Object System.Text.StringBuilder
    foreach ($c in $cps) { [void]$sb.Append([char]$c) }
    return $sb.ToString()
}
$CN_TYPE_NOT_FOUND       = New-CnToken @(0x6807,0x6ce8,0x540d,0x79f0,0x6307,0x5b9a,0x7c7b,0x578b,0x5b9e,0x4f8b,0x672a,0x627e,0x5230)
$CN_TYPE_NOT_FOUND_SHORT = New-CnToken @(0x6307,0x5b9a,0x7c7b,0x578b,0x5b9e,0x4f8b,0x672a,0x627e,0x5230)
$CN_REFLECTION           = New-CnToken @(0x53cd,0x5c04)
$CN_BIND                 = New-CnToken @(0x7ed1,0x5b9a)

function Classify([string]$req, [string]$resp, [string]$logs) {
    # P: backslash path in URL
    if ($req -match 'url=.*\\' -or $req -match '\\') {
        return @{ class = 'P'; label = 'backslash-path';
            detail = 'URL contains backslashes -> 404/500 expected';
            remediation = 'AUTO: normalize to forward-slash, retry once; if still failing -> human' }
    }
    # R: BLL reflection type-instance not found (from key logs / response)
    if ($resp.Contains($CN_TYPE_NOT_FOUND) -or $resp.Contains($CN_TYPE_NOT_FOUND_SHORT) -or
        $logs.Contains($CN_TYPE_NOT_FOUND) -or $logs.Contains($CN_REFLECTION)) {
        return @{ class = 'R'; label = 'BLL-reflection';
            detail = 'reflection direct-call / type-instance-not-found in response or key logs'
            remediation = 'HUMAN: stack limitation (roadmap sec4 ceiling); do not auto-fix' }
    }
    # D: parent dict interface missing -> list stays 0 / isAdmin=false
    if (($resp -match 'ETDictTriage' -and $resp -match 'Total"\s*:\s*0') -or
        ($resp -match '"Total":0' -and $resp -match 'ETDictTriage') -or
        ($logs -match 'ETDictTriage')) {
        return @{ class = 'D'; label = 'dict-interface';
            detail = 'parent-page dict interface (ETDictTriage...Groups) missing -> list 0 / isAdmin=false'
            remediation = 'AUTO: switch case to direct data API (ecicsyncsource/*), register D-class evidence' }
    }
    # B: param binding (complex/nested/array not bound) - heuristics
    if ($resp.Contains($CN_BIND) -or $resp -match 'binding' -or $resp -match 'Cannot bind' -or $resp -match 'parameter.*required') {
        return @{ class = 'B'; label = 'param-binding';
            detail = 'complex param not bound / BLL reflection unavailable'
            remediation = 'HUMAN: current-stack limitation' }
    }
    # D: generic list-stays-zero with no data (distinct from P/R above)
    if ($resp -match '"Total":0' -and $resp -match '"Data":\s*\[\s*\]') {
        return @{ class = 'D'; label = 'dict-interface (or empty-data)';
            detail = 'Total=0 + empty Data: either dict-missing (D) or genuinely empty; verify direct API'
            remediation = 'AUTO: rerun direct ecicsyncsource case; if direct returns Total>0 -> D-class (dict missing); else genuine 0' }
    }
    # X: unknown -> human
    return @{ class = 'X'; label = 'unknown';
        detail = 'no known class matched; evidence attached for manual triage'
        remediation = 'HUMAN: MUST triage before counting (brief sec8.4: X may not be silently passed)' }
}

# If the verdict is PASS, no classification needed.
if ($resJson -and $resJson.pass -eq $true) {
    Write-Host ("[api-fail-classify] run PASS -> no failure to classify")
    exit 0
}

$c = Classify $req $resp $logs

# Auto-retry path for P class
if ($c.class -eq 'P' -and $AutoRetry) {
    Write-Host '[api-fail-classify] P-class detected -> attempting forward-slash normalize + 1 retry'
    $normReq = $req -replace '\\', '/'
    $url = $null
    if ($normReq -match 'url=(\S+)') { $url = $Matches[1] }
    if ($url) {
        try {
            $retry = Invoke-WebRequest -Uri $url -Method POST -ContentType 'application/x-www-form-urlencoded' -Body 'query={}' -UseBasicParsing -TimeoutSec 12 -ErrorAction Stop
            if ($retry.StatusCode -eq 200) {
                $c.detail = 'P-class: retry with forward-slash SUCCEEDED (Total in retry body below)'
                $c.remediation = 'resolved-by-auto-retry'
                $retry.Content.Substring(0, [Math]::Min(400, $retry.Content.Length)) | Out-Host
            }
        } catch {
            $c.remediation = 'P-class auto-retry FAILED -> human'
        }
    }
}

# D-class auto note
if ($c.class -eq 'D') {
    Write-Host '[api-fail-classify] D-class (dict-interface) -> recommended: switch case to direct data API; registering D-class evidence'
}

# emit classification JSON
$out = @{
    evidenceDir = $EvidenceDir
    verdictPass = ($resJson -and $resJson.pass -eq $true)
    class = $c.class
    label = $c.label
    detail = $c.detail
    remediation = $c.remediation
    countedAs = 'counted'
}
if ($c.class -eq 'X') { $out.countedAs = 'NOT-COUNTED (human triage required)' }
$out | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $EvidenceDir 'classification.json') -Encoding UTF8
Write-Host ("[api-fail-classify] class={0} ({1}) => {2}" -f $c.class, $c.label, $c.remediation)
exit 0
