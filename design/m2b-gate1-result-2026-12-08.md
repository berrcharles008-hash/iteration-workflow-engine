# M2b Gate 1 结果（样本 A：数据源配置列表「更新时间列 + 空态」）

> 状态：**Go**（2026-12-08）｜任务书：`design/m2b-gate1-brief.md`
> 区段：`04→05` 单次干净闭环｜样本迭代：`2026-12-07-004-数据源列表可读性`（0003）
> 前置实施记录：`{0003}/.codebuddy/skills/iteration-workflow/runtime/m2b-gate1/g1-prereq-result-20261207.md`
> 结论一句话：**1 次干净 `04→05` 达成，13 个必检节点全 pass（37 fast + 4 slow），8 个 N/A 带理由；无修复 / 无 `step-reset` / 无 engine patch；Gate 1 = Go，可评估 Gate 2，不自动启动 M2b 全量。**

---

## 1. 结论与判定口径

| 项 | 结果 |
|:--|:--|
| 闭环 | 1 次干净 `04→05`（`2026-12-07T18:23 → 2026-12-08T09:15`） |
| segment 台账 | `segment-runs.csv` 1 行 `pass`，`attempt=1`，`reset_count=0`，`human_repair/engine_patch/rollback=false` |
| 人工介入 | 1 条，且为计划内 `scheduled_gate`（`04/step-1-6-user-confirm`，2 min）；非计划介入 0 |
| 节点断言 | 13/13 节点通过；41 条判据全 pass（fast 37 + slow 4），0 fail |
| 软断言 | 2 份独立 judge JSON，均 `verdict=pass`、`critical=false` |
| 真链路 | 8080/6337 复用成功，`api-verify 1/1 PASS`，`reachable=true` |
| 边界 | 业务变更 1 文件（+20/−1）；无后端/SQL/DB、无 ADDED、无写库 |
| 预算 | **未计量**（见 §4 残留 1）；按会话窗口 12-07~12-08 判断，远未触及 25 人日止损 |
| 判定 | **Go**（brief §11）；下一步 = Gate 2 立项与估时，**不**自动进入 M2b 全量 |

---

## 2. 证据索引（可复现）

| 类别 | 路径 |
|:--|:--|
| 契约行 | `{0003}/.codebuddy/skills/iteration-workflow/runtime/metrics/segment-runs.csv`（`SR-G1-2026-12-07-004-1`） |
| 介入台账 | 同目录 `metrics/interventions.csv`（`INT-2026-12-07-004-1-6`） |
| 13 节点 fast 全量 | 同 skill `runtime/m2b-gate1/runs/G1-FINAL/driver-summary.json`（`finished_at=2026-12-08T09:14`，`ok=true`） |
| 构建 slow 补跑 | `…/runs/G1-BUILD-SLOW-20261208/driver-summary.json`（`2026-12-08T10:11`，3/3 pass，`rc=0`，墙钟 119s） |
| 真链路 slow | `…/runs/G1-LINK-OK2/driver-summary.json`；产物 `…/runs/2026-12-07-004-数据源列表可读性/logs/05-real-link.json`（`reachable=true, api_rc=0`） |
| 软断言 | `…/runs/2026-12-07-004-数据源列表可读性/judge/04-step-1-task-list.json`、`05-step-4-output.json` |
| segment 事件 | `{0003}/…/runtime/2026-12-07-004-数据源列表可读性.state.yaml`（`segment_complete`，version 55） |
| 验收产物 | `{0003}/docs/iterations/2026-12-07-004-数据源列表可读性/`（01–05、07） |

> 路径约定：`{0003}` = `E:\SJYL\三佳工程\master-pre\branches\dev\0003专病中心管理系统`；`…/runs/` = `{0003}/.codebuddy/skills/iteration-workflow/runtime/m2b-gate1/runs/`。

---

## 3. brief §9 验收判据逐条对照

| 判据 | 结果 | 证据 |
|:--|:--:|:--|
| 闭环次数 1 次干净 | ✅ | `segment-runs.csv` 1 行 `pass` |
| 连续性（无修复/`step-reset`/patch） | ✅ | `reset_count=0`；`terminal_reason=clean` |
| 非计划介入 ≤1 且仅 clarify/risk_accept | ✅ | 仅 1 条 `scheduled_gate`，非计划 0 |
| 13 节点 `completed` + 8 N/A + reason | ✅ | `G1-FINAL` 13 节点；state 内 `not_applicable` 8 处带 `skip_reason` |
| `blockers[]` 为空 | ✅ | state `blockers: []`、`defects: []` |
| 事件与 CSV 一致 | ✅ | `segment_complete SR-G1-2026-12-07-004-1 … result=pass` |
| 真链路真跑 | ✅ | `G1-LINK-OK2` + `05-real-link.json` |
| 只读（无保存/停用/清理/造数） | ✅ | `05-测试验证报告.md` C-4/C-5 |
| 无后端/SQL/DB、无 ADDED | ✅ | 改动仅 `sync_source_settings.ts`（+20/−1） |
| state / ACTIVE / 产物三方一致 | ✅ | `ACTIVE` 于 `2026-12-08T10:02` 归零（PHASE=07 completed）；state `phase_status=completed` |
| 2 个节点独立 judge JSON | ✅ | 两份 judge 均 `pass`、`critical=false` |
| §1.2 八项回归全绿 | ✅ | 2026-12-07 实测：state 95/95、gate 103/103（CodeBuddy）+127/127（Codex，隔离口径）、audit ERR 0、template PASSED、node-spec 0 error、mandatory 16/16、host 7/7 |
| 累计 M2b 工程人日 ≤25 | ⚠️ 未计量 | 见 §4 残留 1 |

---

## 4. 残留（不阻断 Go，但须在 Gate 2 修）

| # | 项 | 现状 | 处置 |
|:--:|:--|:--|:--|
| 1 | **人日未计量** | Gate 0 P0 有 0.83 人日，G0 按上限 8 计；Gate 1 增量无逐项人日台账，只有会话窗口（12-07 16:30 → 12-08 10:12）与业务工时 0.8 h | Gate 2 起把「人日」作为驱动输入（每工作包开工/收工登记），否则 25 人日止损无法用数据判定 |
| 2 | **通过证据是拼接而非单次 `--slow` 全量** | `G1-FINAL` 为 fast-only（4 条 slow `not_run`）；4 条 slow 分别由 `G1-BUILD-SLOW-20261208`、`G1-LINK-OK2`、两份 judge 证明。样本与 state 版本相同，但不是同一次进程内完成 | Gate 2 改为一次 `g1-driver.py --slow` 全量出单份 summary；本轮不重跑原因：real-link 会重新拉起 8080/6337，属额外副作用 |
| 3 | **checkpoint 未项目化** | `runs/<迭代>/checkpoints/` 为空；`restore --dry-run` 未在本项目接线 | Gate 2 第 5 工作包补真实 checkpoint + 恢复演练 |
| 4 | **门禁回归抖动** | 4 次采样中 1 次 3 例失败，未捕获用例号，后续 3 次 103/103 | `TOOLING-TODO #94` 持续观察，Gate 2 复跑再次出现即升级处理 |
| 5 | 构建 slow 曾长期 `not_run` | `G1-BUILD-OK`（12-07 18:30）只跑 fast；本轮补跑前无 `npm run build` 的 slow pass 记录 | **已关闭**：`G1-BUILD-SLOW-20261208`（`rc=0`，3/3 pass） |

**不计入通过的中间 run**（开发期修复过程，均 `ok=false`）：`G1-BASELINE-20261207`、`G1-LINK-OK`、`G1-REVIEW-OK`、`G1-BUILD-OK`（fast 全过、停在 `05/step-1-generate-cases` 缺文件）、`G1-05-OUT`（judge 未产）。按 brief §9「修复后必须从头重跑，不能把修复后的运行伪装成连续通过」，通过判定只认 `G1-FINAL` + 4 条 slow 证据。

---

## 5. 节点与判据覆盖

| 节点 | fast | slow | 结论 |
|:--|:--:|:--|:--|
| `04/step-1-task-list` | pass | judge pass | ✅ |
| `04/step-1-5-review` | pass | — | ✅ |
| `04/step-1-6-user-confirm` | pass | — | ✅（唯一 `scheduled_gate`） |
| `04/step-3-team-code` | pass | — | ✅ |
| `04/step-5-6-complexity-actual` | pass | — | ✅ |
| `04/step-7-code-review` | pass | — | ✅ |
| `05/step-0-baseline-05` | pass | — | ✅ |
| `05/step-0-frontend-build` | pass | `npm run build` rc=0 | ✅ |
| `05/step-0-5` | pass | — | ✅ |
| `05/step-1-generate-cases` | pass | — | ✅ |
| `05/step-3-execute` | pass | — | ✅ |
| `05/step-3-5-real-link` | pass | 8080/6337 + `api-verify` | ✅ |
| `05/step-4-output` | pass | judge pass | ✅ |

合计：fast 37 条 + slow 4 条 = **41 条判据全 pass**；8 个 N/A 节点按 brief §5 保留理由、不补判据。

---

## 6. 下一步

1. **Gate 2 立项与估时**（第 2 个真实迭代）：按 §4 残留 1/2/3 修正驱动方式，把「单次 `--slow` 全量」「逐工作包人日登记」「checkpoint 恢复」写进任务书。
2. **M2b 全量不启动**：毕业判据「单区段连续 3 次干净」当前 `consecutive_count=1`，全量仍未估值。
3. 引擎侧改动（node-spec 13 个、`tools/gate/g1/g1-driver.py`、`state-apply.py` 的 `step-na`/`append-steps`、`cmd_exit`/`judge_json`）随本结果一并提交入库。
