# M2b Gate 0 · G0 薄闭环任务清单

- 日期：2026-12-07
- 范围：仅 P0 之后的 G0 薄闭环（04→05）；P0 已完成并 Go
- 边界：不改业务源码；不改真实 `.codex` state/ACTIVE/守卫/脚本；不 commit/push/建分支；不进 Gate 1
- 引擎仓库：`D:\sj-skills\iteration-workflow-engine`
- 基线：开工 HEAD `a709d45`（外部 FIX-42/43 在 `f92e214` 之后追加；P0 仍未提交）；ACTIVE SHA256 `926BD89EDE574E257C5F94AAACC15C6E77E2A3932B00192DC1DDFE764DA8450D`
- 修改前快照：`runtime/m2b-gate0/g0-evidence/before/`（9 个文件 + MANIFEST）
- 影响声明：G0 仅在 `runtime/m2b-gate0/` 与 `design/m2b-gate0-g0-*.md` 新增/修改薄闭环 driver、fixture、checkpoint、审批摘要与验收 harness；不触碰 `engine/**`、`scripts/**` 既有文件、`front-end/**`、`back-end/**`、真实 `.codex` state/ACTIVE。新增脚本位于 `runtime/m2b-gate0/tools/`，A6 漂移为预期，登记待回流。

## G0.1 driver + fixture（1.0–1.2 人日）

- [ ] `scripts/g0-driver.ps1`（薄闭环 driver）和 `scripts/g0-checkpoint.ps1` 落地；只读 resume / 按 node 调用 executor / STOP gate / checkpoint 恢复。
- [ ] `runtime/m2b-gate0/fixture/state/.codex/skills/iteration-workflow/runtime/` 下 fixture state（仅 3 个 pending node，其余无关节点 completed）+ ACTIVE。
- [ ] `runtime/m2b-gate0/fixture/frontend/` 下代填前端文件；`fixture/api/` 下 M2a 只读用例证据样本。

## G0.2 checkpoint（0.8–1.0 人日）

- [ ] checkpoint `01-04-step-1-6-user-confirm`、`02-04-step-3-team-code`、`03-05-step-3-execute`。
- [ ] 每个 checkpoint：`manifest.json`、`state.yaml.bak`、`ACTIVE.bak`、`artifacts/`；`restore --dry-run` 校验 hash；`driver --resume-from` 不重跑已完成 node。

## G0.3 scheduled gate + 审批摘要（0.4–0.5 人日）

- [ ] `04/step-1-6-user-confirm` 前 `intervention_requested`（`scheduled_gate=true`、`blocking=true`、`type=approval`）。
- [ ] `runs/<run_id>/approval-summary.md/.json` 覆盖 brief §5.4 全部必填字段；未批准 STOP，不 `step-complete` 1-6，不进入编码。
- [ ] fixture 批准标注「测试代填」；`intervention-resolve` 回填后完成 1-6、`phase-advance` 到 05。

## G0.4 验收 harness + 回归（0.6–0.7 人日）

- [ ] 9 步闭环每步证据落 `runs/<run_id>/logs/` 与 `g0-evidence/`。
- [ ] 干净 1/1：1-6 STOP 到 `segment-complete` 之间无人工修复、无 `step-reset`、无 engine patch。
- [ ] 回归：state 93/0、gate 127/127、audit ERR0、template、memory、node-spec、mandatory、host；真实 `.codex` state/ACTIVE 前后哈希不变；业务源码哈希不变；fixture `validate-state` rc=0。
- [ ] `design/m2b-gate0-g0-result.md` 给出 Go/No-Go 并登记预期 A6 漂移。

## 9 步闭环验收矩阵

| # | 步骤 | 证据 |
|---|---|---|
| 1 | resume --json 下一步 1-6，只读 | logs/01-resume.json + mtime/hash |
| 2 | intervention_requested 字段 | interventions.csv + events[] |
| 3 | 审批摘要 + STOP | approval-summary.md/.json + logs/03-stop |
| 4 | 测试代填批准 → resolve → 1-6 → advance 05 | approval.json + logs/04-approval |
| 5 | 04 team-code 只改 fixture 文件 → checkpoint 02 | artifact hash + checkpoint 02 |
| 6 | 模拟中断 + checkpoint 可读/hash 完整 | logs/06-interrupt + manifest |
| 7 | resume-from checkpoint 02 → 05，不重跑 04 | logs/07-resume + node-run-count |
| 8 | 只读 API 用例 1 次，pass=1 fail=0 | last-summary.json + request/response |
| 9 | checkpoint 03 + segment-complete | segment-runs.csv + events[] |

## 止损与恢复

- 任一红线命中（状态污染、越过人审、checkpoint 不可恢复、业务源码变更、hash 不一致、宿主误杀、预算超限）立即 STOP 并写报告。
- 开发期失败可修，但修复后必须从第 1 步重跑；不得把修复后运行伪装成连续通过。
- 同一候选版本连续 2 次闭环失败 ⇒ No-Go。

