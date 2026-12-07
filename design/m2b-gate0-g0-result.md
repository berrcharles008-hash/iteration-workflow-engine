# M2b Gate 0 · G0 薄闭环结果

- 日期：2026-12-07｜范围：只执行 G0（04→05 薄闭环 9 步），未进入 Gate 1
- 引擎仓库：`D:\sj-skills\iteration-workflow-engine`；G0 期 HEAD `e946f0a`，收口期含本迭代修复
- 归属迭代：`2026-12-07-002-Gate0收口`（G0 运行本身发生在该迭代立项之前，证据未重跑）
- **结论：Conditional Go**——9/9 闭环成立；1 项实现差异（`.codex` gate fail-open）登记为 D-1 延迟处置

## 1. 结论摘要

| 项 | 结果 |
|:--|:--|
| 9 步闭环 | 9/9；`segment-runs.csv` = `SR-G0-001 / pass / clean / reset_count=0` |
| checkpoint | 01/02/03 三份；`state.yaml.bak` 与 manifest `state_sha256` 逐份一致（2/2 match） |
| 审批门 | `intervention_requested`（`scheduled_gate=true`、`blocking=true`、`type=approval`）1 条；停门期间 1-6 保持 `pending`、无改码 |
| 事件 | `segment_complete` 1 条（state version 8）与 CSV 1 行一致 |
| host | **H1–H7 7/7**（本迭代修 `host-manager.ps1` + `test-host-manager.ps1` 后） |
| gate | `.codebuddy` **103/103**、`.codex`（`--ide codex`）**127/127**，均 SKIP 0 |
| audit | ERR 0 / WARN 77 / OK 18；**A6 回流后一致（覆盖 73 文件）** |
| 其余回归 | state 95/0、mandatory 16/16、template PASSED(2W)、node-spec 0 err、memory PASS |

## 2. 9 步验收矩阵

| # | 步骤 | 结果 | 证据 |
|:--:|:--|:--|:--|
| 1 | `resume --json` → `step-1-6-user-confirm` | PASS（只读） | `runtime/m2b-gate0/runs/G0-CLEAN-20261207/logs/01-resume.json` |
| 2 | `intervention_requested` 字段完整 | PASS | `fixture/.../runtime/metrics/interventions.csv` + `02-intervention-request.log` |
| 3 | 审批摘要 + STOP，1-6 仍 pending | PASS | `approval-summary.md/.json` + `03-stop.log` |
| 4 | 测试代填 → resolve → 1-6 → advance 05 | PASS | `04-intervention-resolve.log`、`04-step-complete-1-6.log`、`04-phase-advance-05.log` |
| 5 | team-code 只改 fixture → checkpoint 02 | PASS | `fixture/frontend/g0-node-marker.txt`=`AFTER-G0-TEAM-CODE`；`checkpoints/02-…` |
| 6 | 模拟中断 + checkpoint hash 完整 | PASS | `06-interrupt.log` + `g0-evidence/06-checkpoint-integrity.log` |
| 7 | checkpoint 02 续跑 → 05，不重跑 04 | PASS | `07-resume-after-restore.json`（next=`step-3-execute`） |
| 8 | 只读 API 用例 1 次 | PASS（**replay**，`dry_run=true`） | `runs/.../last-summary.json` |
| 9 | checkpoint 03 + `segment-complete` | PASS | `checkpoints/03-…` + `segment-runs.csv` + `events[].segment_complete` |

## 3. 回归口径（复跑命令）

| 项 | 命令 | 结果 |
|:--|:--|:--|
| state | `python scripts/run-state-tests.py`（`GIT_CEILING_DIRECTORIES=<repo>/runtime/state-apply-tests`） | 95/0 |
| gate 本侧 | `node scripts/run-gate-tests.mjs --project-root <0003> --ide codebuddy --hook <0003>/.codebuddy/hooks/gate-check.mjs` | 103/103，SKIP 0 |
| gate 对照侧 | `node scripts/run-gate-tests.mjs --hook <0003>/.codex/hooks/gate-check.mjs` | 7 例 fail-open（D-1） |
| audit | `python scripts/audit-engine.py --src <engine>`（cwd=`.codex` 实例） | ERR 0；A6 一致 |
| template | `python scripts/validate-template-coverage.py --skill-dir <engine>` | PASSED(2W) |
| memory | `python .codebuddy/.../memory_quota.py`（cwd=项目根） | 2473/8000，无 err/warn |
| node-spec | `python scripts/validate-node-spec.py` | 1 file / 0 error |
| mandatory | `python scripts/run-mandatory-tests.py` | 16/16 |
| host | `powershell scripts/test-host-manager.ps1` | **7/7** |

## 4. 边界

| 检查 | 结果 |
|:--|:--|
| 真实 `.codex` ACTIVE | `926BD89E…8450D`，与 G0 baseline 一致；内容 `none` |
| 真实 `.codex` state | 24 个，无新增/改写（G0 只写 fixture 副本） |
| runtime 残留 | 无 `.lock` / `owner.json` |
| 业务源码 | 未写 `front-end/**`、`back-end/**` |
| 仓库 | `git diff --check` rc=0；HEAD 曾与 origin/main 同步（`e946f0a`） |

## 5. 偏差登记

1. **driver 三处缺陷在开跑前修复**：`L44` 三行合并成一行（语法错 `&` 保留字）；`RunPy` 形参 `$args` 撞自动变量导致状态路径未传入；GBK 解码 UTF-8 使 JSON 尾引号被替换（补 `Console.OutputEncoding` + `python -X utf8`）。三次失败均发生在任何 state 写入之前。
2. **safe-delete 守卫拦截批量删除**：driver 每调 Python 都 `Remove-Item` 临时 payload ⇒ 触发 bulk guard；改为固定 `.payload.tmp.json` 覆盖写、不删除。
3. **API 节点是冻结样本回放**：`dry_run=true`，证据来自 `fixture/api/paged-list-dto-readonly.json`；真链路留 Gate 1。
4. **gate 计数口径**：P0.5 记 127 例、本次 103 例，三处脚本哈希一致（`de2084…`），差异来自调用参数改变注册组；以套件自报「SKIP 0 即全量」为准。
5. **`.codex` gate 7 例「失败」= 口径错配（已关闭）**：`.codex/hooks/gate-check.mjs` 是 Codex shim，按 Codex 0.171 协议返回 `PreToolUse.permissionDecision=deny` + exit 0（套件注释写明 exit 2 会被 Codex fail-open）；此前按 `exit=2` 断言才误判为 fail-open。加 `--ide codex` 复跑 = **127/127，SKIP 0**。
6. **`runtime/` 已整体 gitignore**（`e946f0a`）：G0 driver/fixture/证据均未入库，复制仓库后无法直接复跑。

## 6. Go / No-Go

**Conditional Go**：Gate 0 要证的「1 个 04 node + 1 个 05 node 的 driver/checkpoint 闭环」成立，9/9 无人工修复、无 `step-reset`、无 engine patch。D-1 已证伪关闭（测试口径错配，非实现缺陷）；Gate 1 前剩一项工程项：driver/fixture 迁入 `tools/gate/g0/`（本文件成稿后已执行，证据见 §7 的 `G0-RERUN-20261207`）。

## 7. 证据索引

`runtime/m2b-gate0/runs/G0-CLEAN-20261207/`：`baseline.json`、`logs/01…09`、`checkpoints/01|02|03`、`last-summary.json`、`segment-complete.json`。
`runtime/m2b-gate0/runs/G0-RERUN-20261207/`：迁移到 `tools/gate/g0/` 后从 seed 重跑的同一 9 步（`SR-G0-001 pass`、3 个 checkpoint）。
`tools/gate/g0/`：driver（`g0-driver.ps1` / `g0-runpy.py`）+ `fixture/`（seed state / api 冻结样本 / frontend marker），**已入库**；证据仍写 `runtime/m2b-gate0/`（gitignore）。
`runtime/m2b-gate0/g0-evidence/`：`before/`、`06-checkpoint-integrity.log`。
`runtime/m2b-gate0/gate0-closeout-before/`：回流前 8 文件 + `MANIFEST.txt`。
