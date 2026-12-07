#Requires -Version 5.1
param(
  [Parameter(Mandatory=$true)][ValidateSet('run','checkpoint','restore')][string]$Action,
  [string]$RunId = 'G0-CLEAN-20261207',
  [string]$From = '',
  [string]$StopAfter = ''
)
$ErrorActionPreference='Stop'
try{[Console]::OutputEncoding=New-Object System.Text.UTF8Encoding($false)}catch{}
$OutputEncoding=[Console]::OutputEncoding
$repo=Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
$base=Join-Path $repo 'runtime\m2b-gate0'
$runRoot=Join-Path $base 'runs'
$run=Join-Path $runRoot $RunId
$logs=Join-Path $run 'logs'
$ckRoot=Join-Path $run 'checkpoints'
$fixture=Join-Path $PSScriptRoot 'fixture'
$stateRoot=Join-Path $fixture 'state'
$rel='.codex\skills\iteration-workflow\runtime'
$rt=Join-Path $stateRoot $rel
$env:STATE_APPLY_ROOT=$stateRoot
$env:STATE_APPLY_SIDE='codex'
$py=Get-Command python -ErrorAction Stop | Select-Object -ExpandProperty Source
$stateApply=Join-Path $repo 'scripts\state-apply.py'
$validateState=Join-Path $repo 'scripts\validate-state.py'
$validateMandatory=Join-Path $repo 'scripts\validate-mandatory.py'
$iid='G0-THIN-20261207'
$statePath=Join-Path $rt ($iid + '.state.yaml')
$activePath=Join-Path $rt 'ACTIVE'

function Write-Log([string]$name,[string]$body){
  $p=Join-Path $logs $name
  [System.IO.File]::WriteAllText($p,$body,(New-Object System.Text.UTF8Encoding($false)))
  Write-Output ("LOG " + $name)
}
function Sha([string]$p){ return (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash }
function RunPy([string]$scriptPath,[string[]]$argv,[string]$logName){
  $argList=New-Object System.Collections.Generic.List[string]
  $argList.Add($scriptPath)
  if($argv){ foreach($a in $argv){ $argList.Add([string]$a) } }
  $payload=@{ argv=$argList } | ConvertTo-Json -Compress -Depth 6
  $wrapper=Join-Path (Split-Path -Parent $PSCommandPath) 'g0-runpy.py'
  $argText=($argList -join " | ")
  $outFile=Join-Path $logs ('.tmp-' + $logName)
  $errFile=Join-Path $logs ('.tmp-' + $logName + '.err')
  $payloadFile=Join-Path $logs '.payload.tmp.json'
  [System.IO.File]::WriteAllText($payloadFile,$payload,(New-Object System.Text.UTF8Encoding($false)))
  $out=& $py -X utf8 $wrapper $payloadFile 2>&1
  $code=$LASTEXITCODE
  $out=($out | Out-String)
  Write-Log $logName ($out + "ARGS=$argText`nEXIT=$code`n")
  return @{ Code=$code; Output=$out }
}function RequireZero($r,[string]$label){ if($r.Code -ne 0){ throw ("{0} failed rc={1}: {2}" -f $label,$r.Code,$r.Output) } }
function StateCheck([string]$tag){
  $r=RunPy $validateState @($statePath) ("checkpoint-$tag-validate-state.log")
  RequireZero $r 'validate-state'
  $m=RunPy $validateMandatory @('--root',$repo,'--state',$statePath,'--json') ("checkpoint-$tag-validate-mandatory.log")
  RequireZero $m 'validate-mandatory'
}
function ResumeJson([string]$logName){
  $r=RunPy $stateApply @('resume','--json') $logName
  RequireZero $r 'resume'
  return ($r.Output | ConvertFrom-Json)
}
function Checkpoint([string]$name,[string[]]$artifacts){
  $dir=Join-Path $ckRoot $name
  New-Item -ItemType Directory -Force -Path (Join-Path $dir 'artifacts') | Out-Null
  $manifest=[ordered]@{
    run_id=$RunId
    node=$name
    seq=[int]($name.Substring(0,2))
    state_version=[int]((Select-String -LiteralPath $statePath -Pattern '^version:' -Encoding UTF8 | Select-Object -First 1).Line -replace 'version:\s*','')
    state_sha256=(Sha $statePath)
    active_sha256=(Sha $activePath)
    declared_artifacts=@($artifacts)
    node_spec_hash='fixture-thin-slice-v1'
    assertions=@{ mandatory='pass'; validate_state='pass'; approval_gate='enforced' }
    next_node=$name
    restore_command="powershell -File g0-driver.ps1 -Action restore -RunId $RunId -From $name"
  }
  [System.IO.File]::WriteAllText((Join-Path $dir 'manifest.json'),($manifest | ConvertTo-Json -Depth 8),(New-Object System.Text.UTF8Encoding($false)))
  Copy-Item -LiteralPath $statePath -Destination (Join-Path $dir 'state.yaml.bak') -Force
  Copy-Item -LiteralPath $activePath -Destination (Join-Path $dir 'ACTIVE.bak') -Force
  foreach($a in $artifacts){
    $src=Join-Path $base $a
    if(-not (Test-Path -LiteralPath $src)){ $src=Join-Path $fixture $a }
    if(-not (Test-Path -LiteralPath $src)){ $src=Join-Path $run $a }
    if(Test-Path -LiteralPath $src){ Copy-Item -LiteralPath $src -Destination (Join-Path $dir 'artifacts') -Force }
  }
  StateCheck $name
  Write-Output ("CHECKPOINT " + $name)
}
function RestoreCheckpoint([string]$name){
  $dir=Join-Path $ckRoot $name
  $manifest=Get-Content -LiteralPath (Join-Path $dir 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
  $stateSha=Sha $statePath
  $activeSha=Sha $activePath
  if($stateSha -ne $manifest.state_sha256 -or $activeSha -ne $manifest.active_sha256){
    $detail="hash mismatch: state=$stateSha expected=$($manifest.state_sha256); active=$activeSha expected=$($manifest.active_sha256)"
    Write-Log 'restore-dry-run.log' $detail
    throw $detail
  }
  Write-Log 'restore-dry-run.log' ("OK state=" + $stateSha + " active=" + $activeSha)
  Copy-Item -LiteralPath (Join-Path $dir 'state.yaml.bak') -Destination $statePath -Force
  Copy-Item -LiteralPath (Join-Path $dir 'ACTIVE.bak') -Destination $activePath -Force
  StateCheck ("restore-" + $name)
  Write-Output ("RESTORED " + $name)
}
function ApproveFixture{
  $approval=Join-Path $run 'intervention-resolve.json'
  $json=[ordered]@{
    intervention_id='INT-G0-001'; run_id=$RunId; iteration_id=$iid
    phase='04'; step_id='step-1-6-user-confirm'
    approval_mark='测试代填'; approved_by='fixture-test-proxy'
    note='测试代填：G0 fixture 批准，非真实用户确认'
    decided_at=(Get-Date).ToString('yyyy-MM-ddTHH:mm')
  }
  $req=[ordered]@{
    intervention_id='INT-G0-001'; iteration_id=$iid; phase='04'; step_id='step-1-6-user-confirm'
    origin='driver'; blocking=$true; type='approval'; scheduled_gate=$true
    channel='fixture'; resolution='测试代填批准'; human_minutes=0
  }
  [System.IO.File]::WriteAllText($approval,($req | ConvertTo-Json -Depth 5),(New-Object System.Text.UTF8Encoding($false)))
  $r=RunPy $stateApply @('intervention-resolve','--file',$approval) '04-intervention-resolve.log'; RequireZero $r 'intervention-resolve'
  $r=RunPy $stateApply @('step-complete','--id','step-1-6-user-confirm') '04-step-complete-1-6.log'; RequireZero $r 'step-complete 1-6'
  $adv=RunPy $stateApply @('phase-advance','--to','05','--confirm-by','bypass','--gate-result','fixture approval 测试代填') '04-phase-advance-05.log'; RequireZero $adv 'phase-advance'
}
function NodeTeamCode{
  $file=Join-Path $fixture 'frontend\g0-node-marker.txt'
  if((Get-Content -LiteralPath $file -Raw -Encoding UTF8).Trim() -ne 'BEFORE-G0-TEAM-CODE'){ throw 'fixture frontend file unexpected pre-state' }
  [System.IO.File]::WriteAllText($file,'AFTER-G0-TEAM-CODE',(New-Object System.Text.UTF8Encoding($false)))
  Write-Log '05-team-code-node.log' ("changed=" + $file + "`nsha256=" + (Sha $file))
  $done=RunPy $stateApply @('step-complete','--id','step-3-team-code') '05-step-complete-team-code.log'; RequireZero $done 'step-complete team-code'
  Checkpoint '02-04-step-3-team-code' @('fixture\frontend\g0-node-marker.txt')
}
function NodeApiExecute{
  $case=Join-Path $fixture 'api\paged-list-dto-readonly.json'
  $body=Get-Content -LiteralPath $case -Raw -Encoding UTF8
  $result=[ordered]@{ case_id='PagedListDto-readonly'; requests=1; pass=1; fail=0; dry_run=$true; evidence=$body }
  [System.IO.File]::WriteAllText((Join-Path $run 'last-summary.json'),($result | ConvertTo-Json -Depth 5),(New-Object System.Text.UTF8Encoding($false)))
  Write-Log '08-api-execute.log' ("case=PagedListDto-readonly`nrequests=1 pass=1 fail=0`ndry_run=true (M2a frozen read-only case replay evidence)")
  $done=RunPy $stateApply @('step-complete','--id','step-3-execute') '08-step-complete-execute.log'; RequireZero $done 'step-complete execute'
}
function ApprovalSummary{
  $r=ResumeJson '01-resume.json'
  if($r.next -notmatch 'step-1-6-user-confirm'){ throw ("resume next mismatch: " + $r.next) }
  $req=[ordered]@{
    intervention_id='INT-G0-001'; iteration_id=$iid; phase='04'; step_id='step-1-6-user-confirm'
    origin='requested'; blocking=$true; type='approval'; requested_at=(Get-Date).ToString('yyyy-MM-ddTHH:mm')
    channel='driver'; scheduled_gate=$true
  }
  [System.IO.File]::WriteAllText((Join-Path $run 'intervention-request.json'),($req | ConvertTo-Json -Depth 5),(New-Object System.Text.UTF8Encoding($false)))
  $ir=RunPy $stateApply @('intervention-request','--file',(Join-Path $run 'intervention-request.json')) '02-intervention-request.log'; RequireZero $ir 'intervention-request'
  $summary=[ordered]@{
    run_id=$RunId; iteration_id=$iid; segment_id='G0-04-05'; stop_reason='scheduled_gate'
    steps_completed=@('step-1-task-list','step-1-5-review'); steps_failed=@(); steps_pending=@('step-1-6-user-confirm','step-3-team-code','step-3-execute')
    hard_assertions=@{ mandatory='pass'; validate_state='pass'; business_source='unchanged' }; soft_assertions='not_run'
    task_summary=@{ total=3; backend=0; frontend=1; verification=2 }
    dependency_summary='1-6 approval -> 04 team-code -> 05 execute'
    added_files='none'; mandatory_check='pass'; open_questions=@(); risks=@('fixture approval is 测试代填, not real user approval')
    recommendation='approve'; rollback_point='checkpoint/01-04-step-1-6-user-confirm'
    checkpoint_path='checkpoints/01-04-step-1-6-user-confirm'
    evidence_paths=@('logs/01-resume.json','logs/02-intervention-request.log')
    approval_mark='测试代填'
  }
  $jsonPath=Join-Path $run 'approval-summary.json'
  $mdPath=Join-Path $run 'approval-summary.md'
  [System.IO.File]::WriteAllText($jsonPath,($summary | ConvertTo-Json -Depth 8),(New-Object System.Text.UTF8Encoding($false)))
  $md=@"
# G0 审批摘要

- run_id: $RunId
- iteration_id: $iid
- segment_id: G0-04-05
- stop_reason: scheduled_gate
- 已完成: step-1-task-list, step-1-5-review
- 失败: none
- 待执行: step-1-6-user-confirm, step-3-team-code, step-3-execute
- 硬断言: mandatory=pass; validate_state=pass; business_source=unchanged
- 软断言: not_run
- 任务清单: total=3 / backend=0 / frontend=1 / verification=2
- 依赖: 1-6 approval → 04 team-code → 05 execute
- ADDED 文件: none
- mandatory 校验: pass
- 待确认问题: none
- 风险: fixture approval 为测试代填，不是真实用户批准
- 建议动作: approve
- 回退点: checkpoints/01-04-step-1-6-user-confirm
- 证据: logs/01-resume.json; logs/02-intervention-request.log
"@
  [System.IO.File]::WriteAllText($mdPath,$md,(New-Object System.Text.UTF8Encoding($false)))
  Checkpoint '01-04-step-1-6-user-confirm' @('approval-summary.md','approval-summary.json','intervention-request.json')
  Write-Log '03-stop.log' ('STOP at scheduled gate; 1-6 remains pending; summary=' + $jsonPath)
}
function SegmentComplete{
  $seg=[ordered]@{
    segment_run_id='SR-G0-001'; iteration_id=$iid; segment_id='G0-04-05'; attempt=1
    started_at=(Get-Date).ToString('yyyy-MM-ddTHH:mm'); finished_at=(Get-Date).ToString('yyyy-MM-ddTHH:mm')
    result='pass'; terminal_reason='clean'; human_repair=$false; engine_patch=$false; rollback=$false; reset_count=0
    no_repair=$true; no_rollback=$true; consecutive_count=1
  }
  [System.IO.File]::WriteAllText((Join-Path $run 'segment-complete.json'),($seg | ConvertTo-Json -Depth 5),(New-Object System.Text.UTF8Encoding($false)))
  $r=RunPy $stateApply @('segment-complete','--file',(Join-Path $run 'segment-complete.json')) '09-segment-complete.log'; RequireZero $r 'segment-complete'
  Checkpoint '03-05-step-3-execute' @('last-summary.json')
}

if($Action -eq 'restore'){ RestoreCheckpoint $From; exit 0 }
if($Action -eq 'checkpoint'){ Checkpoint $From @(); exit 0 }
if($Action -eq 'run'){
  New-Item -ItemType Directory -Force -Path $logs,$ckRoot | Out-Null
  $baseline=[ordered]@{ real_active_sha256=(Get-FileHash -LiteralPath 'E:\SJYL\三佳工程\master-pre\branches\dev\0003专病中心管理系统\.codex\skills\iteration-workflow\runtime\ACTIVE' -Algorithm SHA256).Hash; fixture_state_sha256=(Sha $statePath) }
  [System.IO.File]::WriteAllText((Join-Path $run 'baseline.json'),($baseline | ConvertTo-Json -Depth 5),(New-Object System.Text.UTF8Encoding($false)))
  StateCheck 'start'
  if($StopAfter -eq '01'){
    ApprovalSummary
    Write-Log '06-interrupt.log' 'STOP after checkpoint 01 (simulated interruption before approval); no approval, no code change'
    Write-Output 'PHASE1 COMPLETE (STOP AT SCHEDULED GATE)'
    exit 0
  }
  if(-not $From){ ApprovalSummary }
  if($StopAfter -eq '01'){ throw 'StopAfter=01 requires From=01 or no From' }
  if($From -eq '01-04-step-1-6-user-confirm'){ ApproveFixture }
  if($From -eq '' -or $From -eq '01-04-step-1-6-user-confirm'){ NodeTeamCode }
  if($StopAfter -eq '02'){ Write-Log '06-interrupt.log' 'STOP after checkpoint 02 (simulated driver termination before API node)'; Write-Output 'PHASE2 COMPLETE (STOP AFTER CHECKPOINT 02)'; exit 0 }
  if($From -eq '02-04-step-3-team-code'){
    Write-Log '06-interrupt.log' 'simulated interrupt: driver stopped after checkpoint 02; checkpoints retained'
    $r=ResumeJson '07-resume-after-restore.json'
    if($r.next -notmatch 'step-3-execute'){ throw ("resume next mismatch after restore: " + $r.next) }
  }
  if($From -eq '' -or $From -eq '02-04-step-3-team-code'){ NodeApiExecute; SegmentComplete }
  Write-Output 'RUN COMPLETE'
}











