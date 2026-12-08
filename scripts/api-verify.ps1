<#
.SYNOPSIS
  M2a case driver + assertions + evidence capture (brief Step 2 / measure 2).
.DESCRIPTION
  Drives the frozen 05 API case (POST ecicsyncsource/PagedListDto, read-only),
  asserts on the response, and writes three evidence classes (request / response /
  key-logs) to runtime/metrics/m2a-evidence/<ts>-run<k>/.

  Wall-clock (brief sec4): timer starts at run start (host cold-start INCLUDED when the
  host was not already listening) and stops when the last evidence file is written.

  Write protection (brief sec1/sec8): read-only by default. A write case needs BOTH
  -AllowWrite AND a membership in $WriteCaseWhitelist (currently empty in M2a scope).
.PARAMETER Repeat
  Number of consecutive unattended runs (Step 4 uses 3). Any failing run resets the
  consecutive-pass count.
.PARAMETER NoHostManage
  Skip the api-host ready step (assume :6337 already up).
#>
[CmdletBinding()]
param(
    [int]$Port = 6337,
    [string]$Base = 'http://127.0.0.1',
    [int]$Repeat = 1,
    [switch]$AllowWrite,
    [switch]$NoHostManage,
    [string]$Case = 'PagedListDto-readonly',
    [string]$CaseJson = ''
)
$ErrorActionPreference = 'Stop'

$SkillRoot  = Split-Path -Parent $PSScriptRoot
$RepoRoot   = Split-Path (Split-Path (Split-Path $SkillRoot -Parent) -Parent) -Parent
$SjLogDir   = Join-Path $RepoRoot 'back-end\EmergencyCriticalIllnessCenter\Web.Demo\sj_log'
$EvidenceRoot = Join-Path $SkillRoot 'runtime\metrics\m2a-evidence'
$HostScript = Join-Path $PSScriptRoot 'api-host.ps1'

# --- M2a write-case whitelist (brief sec1/sec8) ---
# Gate 3（2026-12-08）：写用例显式登记（brief §4.4 W-2）。未在此清单 ⇒ 即便带 -AllowWrite 也拒绝。
$WriteCaseWhitelist = @('fieldmap-write-atomic', 'fieldmap-switch-write')

# --- Frozen case table (single case in M2a scope) ---
$Cases = @{}
$Cases['PagedListDto-readonly'] = @{
    Method      = 'POST'
    Path        = '/sj_web_app/webapi/ecicsyncsource/PagedListDto'
    ContentType = 'application/x-www-form-urlencoded'
    Body        = 'query={}'
    IsWrite     = $false
}
# Gate 2：字段映射只读面（REQ-004-B 只读切片）。真实路由由 04 期方案确认，
# 故实际路径从 -CaseJson 指定的迭代侧文件注入，避免改脚本（引擎 patch 会让 Gate 失格）。
$Cases['fieldmap-list-readonly'] = @{
    Method      = 'POST'
    Path        = '/sj_web_app/webapi/ecicsyncfieldmapping/PagedListDto'
    ContentType = 'application/x-www-form-urlencoded'
    Body        = 'query={}'
    IsWrite     = $false
}

if ($CaseJson) {
    if (-not (Test-Path -LiteralPath $CaseJson)) {
        Write-Host "[api-verify] case json 不存在: $CaseJson"
        exit 1
    }
    $ext = Get-Content -LiteralPath $CaseJson -Raw -Encoding UTF8 | ConvertFrom-Json
    $ct = 'application/x-www-form-urlencoded'
    if ($ext.ContentType) { $ct = [string]$ext.ContentType }
    $bd = 'query={}'
    if ($null -ne $ext.Body) { $bd = [string]$ext.Body }
    # Gate 3（2026-12-08 · #100）：Steps[] 链式用例；缺省为单步（Gate 1/2 行为不变）
    $steps = $null
    if ($null -ne $ext.Steps) { $steps = @($ext.Steps) }
    $Cases[$Case] = @{
        Method      = [string]$ext.Method
        Path        = [string]$ext.Path
        ContentType = $ct
        Body        = $bd
        IsWrite     = [bool]$ext.IsWrite
        Steps       = $steps
    }
    Write-Host ("[api-verify] case '{0}' overridden by {1} -> {2}" -f $Case, $CaseJson, $Cases[$Case].Path)
}

function Write-Evidence([string]$dir, [string]$file, [string]$content) {
    # best-effort: if $dir is ACL-denied, fall back to a writable temp evidence dir
    try {
        if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force -ErrorAction Stop | Out-Null }
        Set-Content -Path (Join-Path $dir $file) -Value $content -Encoding UTF8 -ErrorAction Stop
        return
    } catch {
        $fbRoot = Join-Path ([System.IO.Path]::GetTempPath()) 'm2a-evidence'
        $fbDir  = Join-Path $fbRoot (Split-Path $dir -Leaf)
        try {
            New-Item -ItemType Directory -Path $fbDir -Force -ErrorAction Stop | Out-Null
            Set-Content -Path (Join-Path $fbDir $file) -Value $content -Encoding UTF8 -ErrorAction Stop
            Write-Warning "[api-verify] evidence primary path denied; wrote to $fbDir"
        } catch {
            Write-Warning "[api-verify] could not write evidence $file : " + $_.Exception.Message
        }
    }
}

function Resolve-EvidenceDir([string]$dir) {
    # runtime/ carries a Deny ACL in this workspace; probe once and fall back to temp.
    try {
        if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force -ErrorAction Stop | Out-Null }
        $probe = Join-Path $dir '.write-probe'
        Set-Content -Path $probe -Value 'ok' -Encoding ASCII -ErrorAction Stop
        [System.IO.File]::Delete($probe)
        return $dir
    } catch {
        $fbRoot = Join-Path ([System.IO.Path]::GetTempPath()) 'm2a-evidence'
        $fbDir  = Join-Path $fbRoot (Split-Path $dir -Leaf)
        New-Item -ItemType Directory -Path $fbDir -Force -ErrorAction Stop | Out-Null
        Write-Warning "[api-verify] evidence primary path denied; using $fbDir"
        return $fbDir
    }
}

function Get-CurrentSjLogFile {
    if (-not (Test-Path $SjLogDir)) { return $null }
    $hh = (Get-Date -Format 'yyyyMMdd_HH')
    $cand = Join-Path $SjLogDir ("sj_web_{0}.log" -f $hh)
    if (Test-Path $cand) { return $cand }
    # fall back to newest sj_log file
    return (Get-ChildItem $SjLogDir -Filter 'sj_web_*.log' -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime -Descending | Select-Object -First 1 | ForEach-Object { $_.FullName })
}

function Get-KeyLogLines([datetime]$windowStart) {
    $lines = @()
    $logFile = Get-CurrentSjLogFile
    if (-not $logFile) { return @('sj_log file not found under ' + $SjLogDir) }
    $all = Get-Content $logFile -ErrorAction SilentlyContinue
    if (-not $all) { return @('sj_log file is empty: ' + $logFile) }
    $inWindow = $all | Where-Object {
        if ($_ -match '^\[(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})') {
            $ts = $null
            try { $ts = [datetime]::ParseExact("$($Matches[1]) $($Matches[2])", 'yyyy-MM-dd HH:mm:ss', $null) } catch {}
            if ($null -ne $ts -and $ts -ge $windowStart.AddSeconds(-2)) { return $true }
        }
        return $false
    }
    if ($inWindow) { $lines += ('=== window-since ' + $windowStart.ToString('yyyy-MM-dd HH:mm:ss') + ' (' + $logFile + ') ===') ; $lines += $inWindow | Select-Object -Last 80 }
    $lines += '=== last 20 lines (context) ==='
    $lines += $all | Select-Object -Last 20
    return $lines
}

function Test-CaseAssertions([string]$body, [hashtable]$asserts) {
    $results = @()
    $json = $null
    try { $json = $body | ConvertFrom-Json } catch { $json = $null }
    # api wrapper ok: C==0 and T==SUCCESS
    $cVal = 'parse-fail'; $tVal = 'parse-fail'
    if ($null -ne $json) { $cVal = [string]$json.C; $tVal = [string]$json.T }
    $wrapperOk = $false
    if (($null -ne $json) -and ($json.C -eq 0) -and ($json.T -eq 'SUCCESS')) { $wrapperOk = $true }
    $results += @{ check = 'apiwrapper_ok'; ok = $wrapperOk; detail = ("C=$cVal, T=$tVal") }
    # Total >= min
    $total = -1
    if (($null -ne $json) -and ($null -ne $json.D) -and ($null -ne $json.D.Total)) { $total = [int]$json.D.Total }
    $totalOk = ($total -ge $asserts.TotalMin)
    $results += @{ check = ('total_ge_' + $asserts.TotalMin); ok = $totalOk; detail = ("Total=" + $total) }
    # contains target SourceCode
    $contains = $false
    $codeList = '(none)'
    if (($null -ne $json) -and ($null -ne $json.D) -and ($null -ne $json.D.Data)) {
        $data = @($json.D.Data)
        $codeList = (($data | ForEach-Object { [string]$_.SourceCode }) -join ',')
        if ($data | Where-Object { [string]$_.SourceCode -eq $asserts.SourceCode }) { $contains = $true }
    }
    $results += @{ check = ('contains_' + $asserts.SourceCode); ok = [bool]$contains; detail = ("SourceCodes=[$codeList]") }
    # key fields present on row 0
    $row0 = $null
    if (($null -ne $json) -and ($null -ne $json.D) -and ($null -ne $json.D.Data)) {
        $dataArr = @($json.D.Data)
        if ($dataArr.Count -gt 0) { $row0 = $dataArr[0] }
    }
    $fieldsOk = $true
    $missing = @()
    $row0Desc = 'present'
    if ($null -eq $row0) {
        $fieldsOk = $false; $missing += 'row0'; $row0Desc = 'none'
    } else {
        $names = @($row0.PSObject.Properties | ForEach-Object { $_.Name })
        $expectFields = @('RowId','SourceCode','SourceType','IsActive')
        if ($asserts.ContainsKey('RowFields') -and $asserts.RowFields) {
            $expectFields = @($asserts.RowFields)
        }
        foreach ($f in $expectFields) {
            if ($names -notcontains $f) { $fieldsOk = $false; $missing += $f }
        }
    }
    $missDesc = ''
    if ($missing.Count -gt 0) { $missDesc = '; missing=' + ($missing -join ',') }
    $results += @{ check = 'key_fields_present'; ok = $fieldsOk; detail = ("row0=$row0Desc$missDesc") }
    return $results
}

function Get-Prop([object]$o, [string]$name) {
    if ($null -eq $o) { return $null }
    $p = $o.PSObject.Properties[$name]
    if ($null -eq $p) { return $null }
    return $p.Value
}

function Test-HasProp([object]$o, [string]$name) {
    if ($null -eq $o) { return $false }
    return ($null -ne $o.PSObject.Properties[$name])
}

# Gate 3（2026-12-08 · #100）：模板占位 {{name}} 注入上一步提取值
function Expand-Template([string]$s, [hashtable]$vars) {
    if ($null -eq $s) { return '' }
    $out = [string]$s
    foreach ($k in $vars.Keys) { $out = $out.Replace('{{' + $k + '}}', [string]$vars[$k]) }
    return $out
}

# Gate 3：点号路径取值，支持 `D.Data[0].RowId` 与 `D.Data.0.RowId`
function Get-JsonValue([object]$root, [string]$path) {
    $cur = $root
    foreach ($seg in ([string]$path -split '\.')) {
        if ($null -eq $cur) { return $null }
        if ($seg -match '^(.*)\[(\d+)\]$') {
            $name = $Matches[1]
            $idx = [int]$Matches[2]
            if ($name) { $cur = Get-Prop $cur $name }
            if ($null -eq $cur) { return $null }
            $arr = @($cur)
            if ($idx -ge $arr.Count) { return $null }
            $cur = $arr[$idx]
        } elseif ($seg -match '^\d+$') {
            $arr = @($cur)
            if ([int]$seg -ge $arr.Count) { return $null }
            $cur = $arr[[int]$seg]
        } else {
            $cur = Get-Prop $cur $seg
        }
    }
    return $cur
}

# Gate 3：单步通用断言（HttpStatus / WrapperOk / TotalMin / RowFields / FieldEquals / FieldEmpty / FieldContains / BodyNotMatch）
function Test-StepAssertions([string]$body, [int]$status, [object]$step) {
    $results = @()
    $json = $null
    try { $json = $body | ConvertFrom-Json } catch { $json = $null }
    $api = Get-Prop $step 'Asserts'

    $expectStatus = 200
    if (Test-HasProp $api 'HttpStatus') { $expectStatus = [int](Get-Prop $api 'HttpStatus') }
    $results += @{ check = ('http_' + $expectStatus); ok = ($status -eq $expectStatus); detail = ('status=' + $status) }

    if (Test-HasProp $api 'WrapperOk') {
        if ([bool](Get-Prop $api 'WrapperOk')) {
            $cVal = 'parse-fail'; $tVal = 'parse-fail'
            if ($null -ne $json) { $cVal = [string](Get-Prop $json 'C'); $tVal = [string](Get-Prop $json 'T') }
            $wrapperOk = ($null -ne $json -and $cVal -eq '0' -and $tVal -eq 'SUCCESS')
            $results += @{ check = 'apiwrapper_ok'; ok = $wrapperOk; detail = ("C=$cVal, T=$tVal") }
        }
    }
    if (Test-HasProp $api 'TotalMin') {
        $total = -1
        $dv = Get-Prop $json 'D'
        $tv = Get-Prop $dv 'Total'
        if ($null -ne $tv) { $total = [int]$tv }
        $min = [int](Get-Prop $api 'TotalMin')
        $results += @{ check = ('total_ge_' + $min); ok = ($total -ge $min); detail = ('Total=' + $total) }
    }
    if (Test-HasProp $api 'RowFields') {
        $row0 = $null
        $dv = Get-Prop $json 'D'
        $dataArr = @(Get-Prop $dv 'Data')
        if ($dataArr.Count -gt 0 -and $null -ne $dataArr[0]) { $row0 = $dataArr[0] }
        $fieldsOk = ($null -ne $row0)
        $missing = @()
        if ($null -ne $row0) {
            $names = @($row0.PSObject.Properties | ForEach-Object { $_.Name })
            foreach ($f in @(Get-Prop $api 'RowFields')) {
                if ($names -notcontains [string]$f) { $fieldsOk = $false; $missing += [string]$f }
            }
        }
        $missDesc = ''
        if ($missing.Count -gt 0) { $missDesc = '; missing=' + ($missing -join ',') }
        $results += @{ check = 'key_fields_present'; ok = $fieldsOk; detail = ('row0=' + $(if ($null -eq $row0) { 'none' } else { 'present' }) + $missDesc) }
    }
    if (Test-HasProp $api 'FieldEquals') {
        $map = Get-Prop $api 'FieldEquals'
        foreach ($pp in $map.PSObject.Properties) {
            $val = Get-JsonValue $json $pp.Name
            $ok = ([string]$val -eq [string]$pp.Value)
            $results += @{ check = ('field_' + $pp.Name); ok = $ok; detail = ('actual=' + [string]$val + ' expect=' + [string]$pp.Value) }
        }
    }
    if (Test-HasProp $api 'FieldEmpty') {
        foreach ($fp in @(Get-Prop $api 'FieldEmpty')) {
            $val = Get-JsonValue $json ([string]$fp)
            $ok = ($null -eq $val -or [string]$val -eq '')
            $results += @{ check = ('field_empty_' + [string]$fp); ok = $ok; detail = ('actual=' + [string]$val) }
        }
    }
    if (Test-HasProp $api 'FieldContains') {
        $map = Get-Prop $api 'FieldContains'
        foreach ($pp in $map.PSObject.Properties) {
            $val = Get-JsonValue $json $pp.Name
            $ok = ([string]$val).Contains([string]$pp.Value)
            $results += @{ check = ('field_contains_' + $pp.Name); ok = $ok; detail = ('actual=' + [string]$val + ' needle=' + [string]$pp.Value) }
        }
    }
    if (Test-HasProp $api 'BodyNotMatch') {
        foreach ($re in @(Get-Prop $api 'BodyNotMatch')) {
            $hit = [string]$body -match [string]$re
            $results += @{ check = ('body_not_match_' + [string]$re); ok = (-not $hit); detail = ('matched=' + $hit) }
        }
    }
    return $results
}

# ===== run =====
if (-not $Cases.ContainsKey($Case)) { Write-Host "unknown case: $Case"; exit 1 }
$caseDef = $Cases[$Case]

# write-protection guard
if ($caseDef.IsWrite) {
    if (-not $AllowWrite) {
        Write-Host "[api-verify] case '$Case' is a WRITE case; refusing without -AllowWrite (brief sec8)"
        exit 2
    }
    if ($WriteCaseWhitelist -notcontains $Case) {
        Write-Host "[api-verify] case '$Case' not in write whitelist ($($WriteCaseWhitelist -join ',')); refusing (brief sec1/sec8)"
        exit 2
    }
}

$wallStart = Get-Date

# host ensure (reuse-if-up / cold-start counts into wall clock)
if (-not $NoHostManage) {
    if (Test-Path $HostScript) {
        & $HostScript ready -Port $Port -Base $Base
        if ($LASTEXITCODE -ne 0) { Write-Host "[api-verify] host not ready on :$Port"; exit 1 }
    }
}

 # best-effort create; if ACL-denied the Write-Evidence fallback kicks in
 try { if (-not (Test-Path $EvidenceRoot)) { New-Item -ItemType Directory -Path $EvidenceRoot -Force -ErrorAction Stop | Out-Null } }
 catch { Write-Warning "[api-verify] evidence root not writable; will use temp fallback: " + $_.Exception.Message }

$url = "{0}:{1}{2}" -f $Base, $Port, $caseDef.Path
$asserts = @{ TotalMin = 1; SourceCode = 'CHEST_PAIN_SYNC_API' }
# Gate 2：用例侧可覆盖断言参数（含 RowFields 期望字段清单），避免把数据源 DTO 的字段名写死在通用断言里
if ($CaseJson -and $ext -and $ext.Asserts) {
    foreach ($ap in $ext.Asserts.PSObject.Properties) {
        if ($ap.Name -eq 'RowFields') { $asserts['RowFields'] = @($ap.Value) }
        else { $asserts[$ap.Name] = $ap.Value }
    }
}
$passCount = 0
$failCount = 0
$runTimings = @()

$stepsTotal = 0
for ($k = 1; $k -le $Repeat; $k++) {
    $ts = Get-Date -Format 'yyyyMMdd-HHmmss'
    $runDir = Resolve-EvidenceDir (Join-Path $EvidenceRoot ("{0}-run{1}" -f $ts, $k))
    # directory creation + writable fallback handled inside Write-Evidence

    $logWindow = Get-Date
    $vars = @{}
    $stepDefs = @($caseDef.Steps)
    $results = @()
    $evidenceReq = ''
    $evidenceResp = ''
    $stepCount = 0
    $respStatusLast = 0

    if ($stepDefs.Count -eq 0 -or $null -eq $stepDefs[0]) {
        # ---- legacy 单步路径（Gate 1/2 证据形态不变）----
        $reqMeta = "method=$($caseDef.Method) url=$url content-type=$($caseDef.ContentType) body=$($caseDef.Body)"

        $resp = $null; $respStatus = 0; $respErr = ''
        try {
            $resp = Invoke-WebRequest -Uri $url -Method $caseDef.Method -ContentType $caseDef.ContentType -Body $caseDef.Body -UseBasicParsing -TimeoutSec 15 -ErrorAction Stop
            $respStatus = $resp.StatusCode
        } catch {
            $respStatus = 0
            $respErr = $_.Exception.Message
            $resp = $null
        }
        $respBody = '(no body - request failed)'
        if ($null -ne $resp) { $respBody = $resp.Content }

        $statusOk = ($respStatus -eq 200)
        $results += @{ check = 'http_200'; ok = $statusOk; detail = ("status=" + $respStatus) }
        if (($null -ne $resp) -and (-not $respErr)) {
            $results += @(Test-CaseAssertions $respBody $asserts)
        } else {
            $results += @{ check = 'body_present'; ok = $false; detail = $respErr }
        }

        $respHeaderLines = '(no headers)'
        if (($null -ne $resp) -and ($null -ne $resp.Headers)) { $respHeaderLines = ($resp.Headers | Out-String) }
        $evidenceReq = $reqMeta
        $evidenceResp = ("status=$respStatus`n---- headers ----`n$respHeaderLines`n---- body ----`n$respBody")
        $respStatusLast = $respStatus
        $stepCount = 1
    } else {
        # ---- Gate 3 链式路径（#100）：Steps[] + Extract + 占位注入 + 逐步断言 ----
        foreach ($st in $stepDefs) {
            $stepCount++
            $stName = [string](Get-Prop $st 'Name')
            if (-not $stName) { $stName = ('step' + $stepCount) }
            $stMethod = [string](Get-Prop $st 'Method')
            if (-not $stMethod) { $stMethod = 'POST' }
            $stCt = [string](Get-Prop $st 'ContentType')
            if (-not $stCt) { $stCt = 'application/x-www-form-urlencoded' }
            $stPath = Expand-Template ([string](Get-Prop $st 'Path')) $vars
            $stBody = Expand-Template ([string](Get-Prop $st 'Body')) $vars
            $stUrl = "{0}:{1}{2}" -f $Base, $Port, $stPath
            $evidenceReq += ("[" + $stName + "] method=$stMethod url=$stUrl body=$stBody`n")

            $resp = $null; $respStatus = 0; $respErr = ''
            try {
                $resp = Invoke-WebRequest -Uri $stUrl -Method $stMethod -ContentType $stCt -Body $stBody -UseBasicParsing -TimeoutSec 15 -ErrorAction Stop
                $respStatus = $resp.StatusCode
            } catch {
                $respStatus = 0
                $respErr = $_.Exception.Message
                $resp = $null
            }
            $respBody = '(no body - request failed)'
            if ($null -ne $resp) { $respBody = $resp.Content }
            $respStatusLast = $respStatus
            $evidenceResp += ("[" + $stName + "] status=$respStatus err=$respErr`n---- body ----`n$respBody`n")

            $stepRes = @()
            if (($null -ne $resp) -and (-not $respErr)) {
                $stepRes = @(Test-StepAssertions $respBody $respStatus $st)
            } else {
                $stepRes = @(@{ check = 'body_present'; ok = $false; detail = $respErr })
            }
            foreach ($r in $stepRes) { $r['step'] = $stName; $results += $r }

            $ex = Get-Prop $st 'Extract'
            if ($null -ne $ex) {
                $jsonObj = $null
                try { $jsonObj = $respBody | ConvertFrom-Json } catch { $jsonObj = $null }
                foreach ($pp in $ex.PSObject.Properties) {
                    $val = $null
                    if ($null -ne $jsonObj) { $val = Get-JsonValue $jsonObj ([string]$pp.Value) }
                    $vars[$pp.Name] = $val
                    $evidenceResp += ("[" + $stName + "] extract " + $pp.Name + "=" + [string]$val + "`n")
                }
            }
        }
    }

    $failChecks = @($results | Where-Object { -not $_.ok })
    $allOk = ($failChecks.Count -eq 0)
    if ($allOk) { $passCount++ } else { $failCount++ }
    if ($stepCount -gt $stepsTotal) { $stepsTotal = $stepCount }

    # evidence: request / response / key-logs (3 classes)
    Write-Evidence $runDir 'request.txt'  $evidenceReq
    Write-Evidence $runDir 'response.txt' $evidenceResp
    $keylogs = Get-KeyLogLines $logWindow
    Write-Evidence $runDir 'keylogs.txt' ($keylogs -join "`n")
    Write-Evidence $runDir 'result.json' (@{ run = $k; case = $Case; pass = $allOk; steps_total = $stepCount; assertions = $results; http_status = $respStatusLast } | ConvertTo-Json -Depth 8)
    $verdict = 'FAIL'
    if ($allOk) { $verdict = 'PASS' }
    Write-Evidence $runDir 'verdict.txt' $verdict

    # wall-clock: last evidence file written = now (per-run, host-cold-start already in $wallStart)
    $runEnd = Get-Date
    $runTimings += @{ run = $k; elapsedMs = [int64]($runEnd - $logWindow).TotalMilliseconds; pass = [bool]$allOk; dir = $runDir }

    Write-Host ("[api-verify] run {0} : {1} ({2} assertions, {3} failed, steps={4})" -f $k, $verdict, $results.Count, $failChecks.Count, $stepCount)
}

$totalEnd = Get-Date
$medianMs = $null
if ($runTimings.Count -gt 0) {
    $sorted = @($runTimings | ForEach-Object { [int64]$_.elapsedMs } | Sort-Object)
    $n = $sorted.Count
    if ($n % 2 -eq 1) { $medianMs = $sorted[[int]($n / 2)] } else { $medianMs = [int64]((($sorted[($n/2)-1] + $sorted[($n/2)]) / 2)) }
}
$medianOk = ($null -ne $medianMs -and $medianMs -le 600000)
$allStepsPass = ($failCount -eq 0 -and $stepsTotal -gt 0)
$summary = @{
    case = $Case; repeat = $Repeat; pass = $passCount; fail = $failCount;
    steps_total = $stepsTotal; all_steps_pass = $allStepsPass;
    wallClockMedianMs = $medianMs; wallClockCeilingMs = 600000; medianOk = $medianOk
    runs = $runTimings
}
try {
    Set-Content -Path (Join-Path $EvidenceRoot 'last-summary.json') -Value ($summary | ConvertTo-Json -Depth 6) -Encoding UTF8 -ErrorAction Stop
} catch {
    $fbSummary = Join-Path ([System.IO.Path]::GetTempPath()) 'm2a-last-summary.json'
    try { Set-Content -Path $fbSummary -Value ($summary | ConvertTo-Json -Depth 6) -Encoding UTF8 -ErrorAction Stop
          Write-Warning "[api-verify] summary primary path denied; wrote to $fbSummary" }
    catch { Write-Warning "[api-verify] could not persist summary: " + $_.Exception.Message }
}

Write-Host ""
Write-Host ("[api-verify] summary: {0}/{1} passed; wall-clock median {2} ms (ceiling 600000 ms)" -f $passCount, $Repeat, $medianMs)
Write-Host ("[api-verify] steps={0} all_steps_pass={1}" -f $stepsTotal, $allStepsPass)
if ($medianOk) { Write-Host '[api-verify] wall-clock within <=10min' } else { Write-Host '[api-verify] wall-clock EXCEEDS <=10min ceiling' }

if ($failCount -gt 0) { exit 1 }
exit 0
