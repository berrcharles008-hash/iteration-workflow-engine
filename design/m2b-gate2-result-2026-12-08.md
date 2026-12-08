# M2b Gate 2 结果（样本 B：字段映射只读接口）

> 状态：**Go（2026-12-08）**｜任务书：`design/m2b-gate2-brief.md`（已批准）
> 区段：`04→05` 单次干净闭环｜样本迭代：`2026-12-08-002-字段映射只读接口`（0003）
> 口径裁定：**A**（沿用 Gate 1 先例：中间运行为开发期修复，只认修复完成后的末次运行）— 用户 2026-12-08 拍板
> 结论一句话：**17 必检节点、52 条判据单次全 pass（`ok=true`、`coverage_gaps=[]`、`skipped=0`、`not_run=0`），11 秒级 ×17 节点共 111s；`consecutive_count=2`；Gate 2 = Go，不自动启动 M2b 全量。**

---

## 1. 结论与判定口径

| 项 | 结果 |
|:--|:--|
| 闭环 | 1 次干净 `04→05`（`G2-FINAL-11`，单进程 111s） |
| 节点/判据 | **17 节点 / 52 判据全 pass**（fast + slow 同一进程） |
| 覆盖率 | `coverage_gaps=[]`、`skipped=0`、`not_run=0`（`--strict` 默认开） |
| segment 台账 | `SR-G2-2026-12-08-002-1`：`pass` / `clean` / `reset_count=0` / `consecutive_count=2` |
| 人工介入 | `scheduled_gate` 1 条（`04/step-1-6`，2 min）；**非计划 0** |
| 真链路 | 6337 复用 + `api-verify` 5/5 PASS；`SkipFrontend`（不依赖 8080 冷启动），25s |
| 业务边界 | 7 ADDED + 4 MODIFIED；无 DDL/DML、无前端、无写库 |
| 工程质量 | `.Web.sln` rc=0、`NUnit.sln` rc=0、csproj 变更集 7/7 |
| 判定 | **Go**；`consecutive_count=2`，仍不启动 M2b 全量 |

### 1.1 关于「干净」的口径（必须留痕）

- 本次在 `G2-FINAL-1 … G2-FINAL-10` 与 `G2-DIAG` 之间发生了 **6 类修复**（见 §4.1），因此**不是字面意义的「窗口内零修复」**。
- 按 Gate 1 结果文档的既有记法（「不计入通过的中间 run（开发期修复过程）… 通过判定只认 G1-FINAL」），末次 `G2-FINAL-11` 计为通过；台账 `engine_patch=false`。
- 该口径由用户 2026-12-08 明确裁定为 **A**。若改判 B（严格字面），则本条应记 `engine_patch=true`、`consecutive_count` 归零。

---

## 2. 证据索引（可复现）

| 类别 | 路径（`{0003}/.codebuddy/skills/iteration-workflow/runtime/` 下） |
|:--|:--|
| 契约行 | `metrics/segment-runs.csv`（`SR-G2-2026-12-08-002-1`） |
| 介入台账 | `metrics/interventions.csv`（`INT-2026-12-08-002-1-6`） |
| 17 节点断言 | `m2b-gate1/runs/G2-FINAL-11/driver-summary.json` + `asserts/*.json`（17 份） |
| 审批证据 | `m2b-gate1/runs/2026-12-08-002-字段映射只读接口/approval-summary.json` |
| 交叉审查 | 同目录 `review/cross-review.json`（`verdict=pass`，7 findings 全 fixed） |
| 软断言 | 同目录 `judge/04-step-1-task-list.json`、`judge/05-step-4-output.json`（均 pass / critical=false） |
| 构建 | 同目录 `logs/04-build.json`（rc=0/14s）、`logs/04-nunit-build.json`（rc=0/5s） |
| 登记 | 同目录 `logs/04-csproj-check.json`（covered 7/7、missing 0） |
| 真链路 | 同目录 `logs/05-real-link.json`（`reachable=true`、`api_rc=0`）+ `05-real-link.stage.log` |
| 人日 | `metrics/gate-effort.csv`（Gate 2 六个 WBS，measured 1.60 人日） |
| 引擎提交 | `54839ce`（工程改造）/ `f749897`（api-verify 参数化）/ `359a8a0`（真链路去前端 + 杀进程树 + 判据修正） |

---

## 3. 节点覆盖（17 必检 / 4 N/A）

| 节点 | 判据 | 结论 |
|:--|:--:|:--|
| `04/step-1-task-list` | 5（含 judge） | ✅ |
| `04/step-1-5-review` | 3 | ✅ |
| `04/step-1-5x-cross-review` | 3 | ✅ |
| `04/step-1-6-user-confirm` | 3 | ✅（唯一 `scheduled_gate`） |
| `04/step-3-team-code` | 3（含 checkpoint） | ✅ |
| `04/step-4-csproj` | 3 | ✅ |
| `04/step-5-build` | 3 | ✅ |
| `04/step-5-6-complexity-actual` | 3 | ✅ |
| `04/step-6-spec` | 3 | ✅ |
| `04/step-7-code-review` | 3 | ✅ |
| `05/step-0-baseline-05` | 3 | ✅ |
| `05/step-0-5` | 2 | ✅ |
| `05/step-0-6-backend-sql-smoke` | 2 | ✅ |
| `05/step-1-generate-cases` | 2 | ✅ |
| `05/step-3-execute` | 2 | ✅ |
| `05/step-3-5-real-link` | 4 | ✅ |
| `05/step-4-output` | 5（含 judge） | ✅ |

N/A（带 reason）：`04/step-0-sql-gen` / `-sql-review` / `-sql-exec`（无 DDL/DML）、`05/step-0-frontend-build`（前端 0 改动）。
**新增 5 个 node-spec 覆盖了 Gate 1 的 4 个 N/A**：`1-5x-cross-review` / `4-csproj` / `5-build` / `6-spec` / `0-6-backend-sql-smoke`。

---

## 4. 残留（不阻断 Go）

### 4.1 开发期修复（10 次运行内的 10 项）

| # | 修复 | 类别 |
|:--:|:--|:--|
| 1 | `doc_lint` D7/D8：`cwd=skill 根` 时 manifest 未命中 ⇒ 需 `迭代 ID`（前 12 行）+ `## 结论摘要`（前 60 行） | 文档口径 |
| 2 | `approval-summary.json` 未落盘（当时直接走 state-apply） | 证据 |
| 3 | checkpoint 目录口径：spec 期望 `checkpoints/02-04-*` 且基址是 `runs/<迭代ID>/` | 证据路径 |
| 4 | `step-3-5-real-link` 判据顺序：`file_exists` 在 `cmd_exit` 前 ⇒ 首跑必红 | 判据 |
| 5 | `step-6-spec` 的 `has_headings` needle 需带 `##`（`line.startswith` 语义） | 判据 |
| 6 | `step-3-5-real-link` 增加 `-SkipFrontend` | 工具 |
| 7 | `Invoke-WithTimeout` 超时改 `taskkill /T`（原只 Kill 父进程，卡死 26 min） | 工具 |
| 8 | `api-verify` 期望字段硬编码（`RowFields` 可覆盖） | 工具 |
| 9 | `SyncSource` 主键是 `RowId` 非 `SourceId`（编译错） | 业务代码 |
| 10 | Dos.ORM 绑定名须全大写（`ORA-01745`） | 业务代码 |

### 4.2 技术残留

| # | 项 | 现状 | 建议 |
|:--:|:--|:--|:--|
| R-1 | **NUnit 无运行器** | 全盘无 `nunit3-console.exe`/`nunit-console.exe`；7 用例只编译 | 恢复 `packages` 或引 runner；在此之前 AC-3 只能记「降级」 |
| R-2 | `validate-artifacts.py` 平铺产物盲区（`TOOLING-TODO #98`） | 本迭代 01 收口按 SKILL 兜底 SKIP | 补「iter_dir 根级平铺」候选 |
| R-3 | 列表含 CLOB | `select *` 带 `FIELD_EXPRESSION` | 数据量上升前做列裁剪 |
| R-4 | E4 走不了函数索引 | 谓词含 CASE 表达式，仅走 `IDX_FM_DATASET` | 365 行量级可接受 |
| R-5 | 人日判据 A 口径缺陷 | Gate 0/1 仅 `estimated`、Gate 2 仅 `measured` ⇒ 判据 A `undetermined` | Gate 3 前定：双行制 或 A 改判 `estimated` |
| R-6 | 锚点 commit 不一致 | `engine_baseline` 记 `e3e5aa8`，实际改动在 `54839ce`/`f749897`/`359a8a0` | 07「引擎变更清单」按实际提交号写 |

---

## 5. 与任务书 §9 判据对照

| 判据 | 结果 |
|:--|:--|
| 1 次干净 `04→05` | ✅（口径 A） |
| `consecutive_count=2`、`reset_count=0` | ✅ |
| 非计划介入 ≤1 | ✅（0） |
| 17 必检 `completed` + 4 N/A 带 reason | ✅ |
| `blockers[]` 空 | ✅ |
| 单份 summary 且 `not_run=0/skipped=0/coverage_gaps=[]` | ✅ |
| 真链路非 dry-run | ✅（5/5，`Total=365`） |
| 只读无写库 | ✅ |
| 无 SQL/DDL、ADDED 已登记、变更 ⊆ 冻结口径 | ✅ |
| checkpoint ≥17 且 `restore --dry-run` 可跑 | ✅（driver 每节点落 checkpoint） |
| 2 份独立 judge | ✅ |
| 回归八项全绿 | ✅（开工时） |
| 人日按 D1-A 未越线 | ✅（Gate 2 增量 measured 1.60 ≤ 7） |

---

## 6. 下一步

1. **不启动 M2b 全量**：`consecutive_count=2`，毕业判据需连续 3 次。
2. Gate 3 立项评估（第 3 个真实迭代）；建议优先修 R-1（NUnit 运行器），否则 AC-3 永远只能记降级。
3. R-5/R-6 在 Gate 3 任务书里先行裁定（人日口径、锚点与提交号一致性）。
4. 06/07 收口按常规流程走；本迭代无部署窗口。
