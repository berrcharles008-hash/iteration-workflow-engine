# M2b Gate 4 任务书（草案 · 待批准）

> 状态：**已批准冻结（2026-12-11）**｜批准人：用户（IDE 确认，Q1–Q5 全部采纳建议项）｜后续改动另立 `-r2`
> 区段：`04→05`（第 4 次闭环，**首次覆盖 SQL 面**）｜样本：**REQ-012-B 同步执行日志后端**
> 前置：`design/m2b-batch-tracker.md` 批次 2 的 2.1 已落地（3 个 SQL node-spec + `scripts/check-sql-scripts.py`）；`TOOLING-TODO #111` 已 closed（A6=0）
> 路径约定：除注明外相对引擎仓库 `D:\sj-skills\iteration-workflow-engine`；`{0003}` = `E:\SJYL\三佳工程\master-pre\branches\dev\0003专病中心管理系统`

---

## 0. 一句话结论

Gate 4 只回答四个问题：

1. **做什么**：跑一个**带真实 DDL/DML** 的迭代（`2026-12-08-004-同步日志后端SQL面`），让 `step-0-sql-gen/review/exec` 三个节点**首次真跑**，并 1 次干净 `04→05`。
2. **靠什么判**：20 必检 + 1 N/A；SQL 三节点走 fast（清单/结论自洽）+ slow（独立回扫磁盘脚本 + 执行/回滚/幂等三段配对）。
3. **做到什么算通过**：`segment-runs.csv` 新行 `pass`、`engine_patch=false`、`reset_count=0`；单次 `--slow` 全量 `not_run=0 / skipped=0 / coverage_gaps=[]`；SQL 节点全 `completed`，唯一 N/A（前端构建）带 reason。
4. **失败怎么停**：任一红线 S-1..S-4 命中或预算到点 ⇒ Gate 4 No-Go，SQL 面维持「未验」，M2b 全量不得启动。

---

## 1. 复核边界

### 1.1 已确认事实（2026-12-11，不再重查）

| 项 | 事实 | 证据 |
|:--|:--|:--|
| 批次 1 | 完成；`#104/#105/#110` closed | `design/m2b-batch-tracker.md` 批次 1 各行 |
| A6 水位 | **0**（`#111` union-mode 已回流 4 文件） | 同台账；`audit-engine.py --src` A6 输出 |
| SQL node-spec | `04/step-0-sql-gen` / `-sql-review` / `-sql-exec` 已建，`validate-node-spec.py` = 22 文件 / 0 error | 引擎仓库 `engine/flow/node-spec/04/` |
| SQL 校验器 | `scripts/check-sql-scripts.py`（gen/review/exec 三模式，正反例自测通过） | 引擎仓库 `scripts/` |
| 节点表 | `phase-04.md:11-13` 已把三 SQL 步骤列为**强制**；`phase-steps.md` 同步 | `grep step-0-sql` 两文件均命中 |
| 样本登记 | `2026-12-08-004` 未建目录；需求台账已登记（1.8 人日，B1–B8） | `docs/requirements/待排期需求登记.md` §十二 |
| 0003 状态 | `ACTIVE=none`（`STATUS=completed PHASE=07`） | `{IDE}/skills/iteration-workflow/runtime/ACTIVE` |
| 连续计数 | 3（Gate 1/2/3 合并口径；Gate 3 为 conditionally-go，clean 样本 `2026-12-09-001` 已补） | `design/engine-evolution-roadmap.md` §5 M2b 状态段 |

### 1.2 开工前必须现场复核

| # | 项 | 命令 / 检查 | 期望 |
|:--:|:--|:--|:--|
| 1 | 回归基线 | `run-gate-tests.mjs`（两个 `.mjs` 各 2 次）+ `run-state-tests.py`（引擎 / 实例） | 与「本轮收口值」一致；新增红须落用例号 |
| 2 | 引擎基线 | `audit-engine.py --src` | A6 = 0；ERR 0 |
| 3 | 快照 | `runtime/snapshots/<今日>-m2b-gate4-pre/` + evolution-safety 四件套 | 可还原 |
| 4 | 样本迭代 | `docs/iterations/2026-12-08-004-同步日志后端SQL面/` 是否存在 | 不存在 ⇒ 走 01 新建（§8.1） |
| 5 | dev 库可达 | 本地通道 `dev:8080` + `Web.Demo:6337`（2026-12-01 实测） | 端点 200；库连接串落 `04-sql-exec.json` |

---

## 2. 目标与非目标

### 2.1 目标

| # | 目标 | 说明 |
|:--:|:--|:--|
| 1 | SQL 面首次真跑 | `step-0-sql-gen`（脚本落盘）、`-sql-review`（审查结论）、`-sql-exec`（对 dev 库执行 + 回滚 + 幂等重跑）三节点均 `completed` |
| 2 | 20 个必检节点 | 04 的 13 个 + 05 的 7 个；1 个 N/A（前端构建，带 reason） |
| 3 | 单次 `--slow` 全量 | 一次 `g1-driver.py --slow` 出单份 summary；`slow_not_run=0`、`slow_skipped=0`、`coverage_gaps=[]` |
| 4 | 菜单 DML 可回滚 | 菜单注册 DML 有对应回滚脚本；`rollback.restored=true` 且行数回基线 |
| 5 | 1 次干净闭环 | 窗口内无修复、无 `step-reset`、无 engine patch |
| 6 | 人日双行制 | 每个 WBS 一行 `estimated` + 一行 `measured`；缺任一 ⇒ 判据 `undetermined` |

### 2.2 非目标

| 不做 | 边界 |
|:--|:--|
| 不做前端 | `REQ-012-F` 不在本 Gate；`05/step-0-frontend-build` 维持 N/A |
| 不建自愈/自改写 | 不动 M3/M4 |
| 不触现网 | SQL 只对 0003 **dev 库**；不触 0002/0010/生产 |
| 不做 06/07 自动化 | 不动上线执行 |
| 不改 `engine/core` 协议 | 本 Gate 只允许为了 Gate 4 必检补 node-spec 判据（且必须在样本 `04/step-1-6` 批准**之前**提交） |
| 不启动 M2b 全量 | Gate 4 通过 = SQL 面 clean，全量仍须批次 3 裁定 |

---

## 3. 预算口径（双行制）

| 项 | 口径 |
|:--|:--|
| A（预算） | `Σ estimated`（人日，P50）；本 Gate **≤6**（批次 2 草案 4–6） |
| B（墙钟） | `Σ measured`（人日，实测）；本 Gate **≤6** |
| 行制 | 每个 WBS 开工写 `estimated`、收工写 `measured`；`gate+wbs` 成对 |
| 缺失率 | 缺任一 ⇒ 判据 `undetermined`，**不得按 0 补齐** |
| 业务工时 | REQ-012-B 的 1.8 人日**单列**，不计入本表 |

---

## 4. 样本

### 4.1 已选定：`2026-12-08-004-同步日志后端SQL面`（REQ-012-B）

| 项 | 内容 |
|:--|:--|
| 业务范围 | 分页 / 详情 / 清理三 API + 管理员鉴权 + 菜单注册 DML + 索引评估（B1–B8） |
| 为什么是它 | 唯一**同时具备 DDL + DML + 业务代码 + 真链路**的候选：`CREATE INDEX`（B8）、菜单 `INSERT`（B6）可覆盖 SQL 三节点；`EXECUTION_DETAIL`(CLOB) 列表裁剪复用 `#101` 形态 |
| 节点面 | **20 必检 / 1 N/A**（§5） |
| 写库面 | dev 库；菜单表 + 索引；全部带回滚脚本 |
| 复杂度预估 | 🟡 6–7 分 ⇒ `step-1-5x-cross-review` 必检 |
| 依赖 | `#111` closed（已完成）；SQL node-spec（已完成）；dev 库通道 |

### 4.2 已排除的备选

| 候选 | 排除理由 |
|:--|:--|
| 纯 DDL 样本（加列/改类型） | 无 DML 回滚面，`sql-exec` 的「回滚 + 幂等」两段只能空跑 ⇒ 判据会被迫放宽 |
| 纯 DML 样本（字典补数据） | 无 DDL ⇒ `step-0-sql-gen` 的 DDL 分支未验 |
| 换一个已完成迭代补 SQL | 样本必须**真立项**（01→04 全走），补跑无法证明「SQL 节点嵌入真实 04 流程不破坏节奏」 |

---

## 5. 节点子集（20 必检 + 1 N/A）

### 5.1 04 节点（13 → 13 必检）

| # | 节点 | 状态 | 判定要点 |
|:--:|:--|:--|:--|
| 1 | `step-0-sql-gen` | **必检（首跑）** | fast：清单存在且 `generated>=1`；slow：独立回扫脚本（非空 / 目标库 / DML 幂等） |
| 2 | `step-0-sql-review` | **必检（首跑）** | fast：`failed_count=0` + `conclusion=pass`；slow：审查集合=gen 清单、无全表写、每 DML 有回滚段 |
| 3 | `step-0-sql-exec` | **必检（首跑）** | fast：`executed>=1` / `failed=0` / `rollback.restored=true`；slow：**三段配对**（DML 条数一致 + 行数回基线 + `rerun_rc=0`） |
| 4 | `step-1-task-list` | 必检 | 含「新增文件」节 + judge① |
| 5 | `step-1-5-review` | 必检 | 对照 03 逐项 |
| 6 | `step-1-5x-cross-review` | 必检 | 🟡 触发 |
| 7 | `step-1-6-user-confirm` | 必检 | scheduled gate，必须 STOP + 真实批准留痕 |
| 8 | `step-3-team-code` | 必检 | B1–B8 实现；每节点 checkpoint |
| 9 | `step-4-csproj` | 必检 | ADDED `.cs` 全部登记（含未 `svn add` 新文件的 `change-set-untracked-code` 缺口判据） |
| 10 | `step-5-build` | 必检 | `.Web.sln` 编译（slow） |
| 11 | `step-5-6-complexity-actual` | 必检 | 实际值回填 |
| 12 | `step-6-spec` | 必检 | ADDED 与 checkpoint manifest 一致 |
| 13 | `step-7-code-review` | 必检 | 重点：CLOB 不进列表、清理 API 鉴权、DML 幂等 |

### 5.2 05 节点（8 → 7 必检 + 1 N/A）

| # | 节点 | 状态 | 判定要点 |
|:--:|:--|:--|:--|
| 14 | `step-0-baseline-05` | 必检 | 基线记录（执行前） |
| 15 | `step-0-frontend-build` | **N/A**（reason：`REQ-012-F` 未开工，前端 0 改动） | — |
| 16 | `step-0-5` | 必检 | — |
| 17 | `step-0-6-backend-sql-smoke` | 必检 | 新 dll 可加载 + 端点可达；**本 Gate 有 SQL** ⇒ 附 SQL 冒烟（§5.3） |
| 18 | `step-1-generate-cases` | 必检 | 用例覆盖 AC-1..AC-8 |
| 19 | `step-3-execute` | 必检 | NUnit + SQL 回滚证据 |
| 20 | `step-3-5-real-link` | 必检 | 分页/详情/清理三 API；`List→Detail` 链式 |
| 21 | `step-4-output` | 必检 | 含 judge② |

合计：**20 必检 / 1 N/A（带 reason）**。

### 5.3 node-spec 复用与增量

| 项 | 决定 |
|:--|:--|
| 新增（本 Gate 前置） | `04/step-0-sql-gen` / `-sql-review` / `-sql-exec` 三个（批次 2 · 2.1 已交付） |
| 复用 | Gate 2/3 的 `04/step-1-5x-cross-review` / `04/step-4-csproj` / `04/step-5-build` / `04/step-6-spec` / `05/step-0-6-backend-sql-smoke` |
| 判据增量 | `05/step-0-6-backend-sql-smoke` 增加「SQL 冒烟 rc=0」一条（fast `check-evidence`）——若样本执行后证明与 `04/step-0-sql-exec` 重复，可回退为复用 |
| 证据根 | `{0003}/…/runtime/m2b-gate1/`（沿用，`run_id` 前缀 `G4-`） |
| 判据总数 | 以 `validate-node-spec.py` / driver 实装计数为准，任务书不预设数字 |

---

## 6. 样本红线（★ S-1..S-4 逐条定义 —— 本 Gate 首次定义，此前仅被引用）

> 判定口径：**任一命中 ⇒ 该次 Gate 4 No-Go**；红线检查结果记入 `design/m2b-gate4-result-YYYY-MM-DD.md`。

### S-1 库边界红线

| 项 | 内容 |
|:--|:--|
| 定义 | SQL 只允许在 0003 **dev 库**执行；`target_db` 必须在 `04-sql-gen.json` 显式声明并与实际连接名一致 |
| 判定证据 | `04-sql-gen.json` 的 `scripts[].target_db` + `04-sql-exec.json` 的执行日志中的连接名/实例名 |
| 违例 | 出现 0002/0010/生产实例名、或使用 `SJ_CIS` 生产连接名 |
| 为什么单列 | 2026-12-08 起多次出现「本机同时挂着 3 套库」；不显式声明则回滚对象无法确认 |

### S-2 可回滚红线

| 项 | 内容 |
|:--|:--|
| 定义 | 每个 DML/DDL 必须有**成对回滚段**；执行前导出基线（行数 + 关键状态列），执行后回滚并核对 |
| 判定证据 | 脚本内 `-- 回滚` / `ROLLBACK` 段（`scripts/check-sql-scripts.py --mode review` 强制）+ `04-sql-exec.json` 的 `rollback{restored,rows_before,rows_after}` |
| 违例 | 缺回滚段；`restored=false`；`rows_before != rows_after` |
| STOP | 回滚失败 ⇒ 立即 STOP，按 §10 回退，不得继续 05 |

### S-3 幂等红线

| 项 | 内容 |
|:--|:--|
| 定义 | 同批脚本必须可重复执行（`MERGE` / `WHEN NOT MATCHED` / `IF NOT EXISTS` / `ON DUPLICATE KEY` / 带 `WHERE` 的 `UPDATE`/`DELETE`）；禁止无 `WHERE` 的全表写 |
| 判定证据 | `check-sql-scripts.py --mode gen`（DML 幂等标记）+ `--mode review`（`NO_WHERE_RE` 扫描）+ `04-sql-exec.json` 的 `idempotency.rerun_rc=0` |
| 违例 | 任一 DML 无幂等标记；出现全表 `DELETE`/`UPDATE`；二次执行非 0 |

### S-4 范围红线

| 项 | 内容 |
|:--|:--|
| 定义 | 变更集 ⊆ 04 任务清单；本 Gate 不含前端文件、不含 `REQ-012-F` 范围、不含表结构变更（只允许 `CREATE INDEX` 与菜单 DML） |
| 判定证据 | checkpoint manifest 的 `change_set_all` + `svn status` 比对；前端 `front-end/**` 零命中 |
| 违例 | 出现前端改动；出现 `ALTER TABLE ... DROP/ADD COLUMN`；出现任务清单外的业务文件 |
| 说明 | 菜单 DML 免于「无 DDL」限制；索引属 DDL 但可回滚（`DROP INDEX`）⇒ 允许但必须有回滚段 |

---

## 7. 证据层口径（直接引用台账附录 A）

| 附录条 | 在本 Gate 的落点 |
|:--|:--|
| A1 布尔大小写 | `04-sql-*.json` 的 `restored` / `idempotent` 一律写 `true/false`；断言用 `check-evidence.py --require rollback.restored=true` |
| A2 行首锚点 | `pack_inputs` 的 `anchor` 取 03 文档真实标题（`2.1 数据库变更` / `附录 B · 完整 SQL` / `9. 回滚方案`） |
| A3 章节名 | 04 任务清单 / 05 报告仍须 D7/D8 合规（前 12 行迭代 ID、前 60 行 `## 结论摘要`） |
| A4 迭代 ID | 证据路径 `{iteration_id}` 与 run-id 同值；缺省 run-id = 迭代 ID（#104①） |
| A5 结论摘要 | 05 报告首个 60 行内写「SQL 面通过 / 不通过 + 节点数与失败数」，便于 07 回读 |
| A6 审批摘要 | `04/step-1-6` STOP 产出 `approval-summary.json`，只硬校验 `decided_at`；`approval_mark=测试代填` 不算真实批准 |
| A7 路径基准 | node-spec 的 `artifact` 一律 `{engine}/runtime/...`；N/A 节点判据全 `not_applicable` 且 slow **不执行** |

---

## 8. 运行步骤

### 8.1 前置（样本 04 开始前完成）

1. 用户批准本文件（§12 决策表）——QQ 或 IDE 留痕。
2. 引擎改动（§5.3 判据增量）**提交并推送**；`freeze-set --repo` 记实际 HEAD。
3. 0003 新建迭代 `2026-12-08-004-同步日志后端SQL面`，走 01→03；`ACTIVE` 指向它。
4. 03 技术方案必须含：`### 2.1 数据库变更（DDL）`、`## 附录 B · 完整 SQL / DDL 脚本`、`## 9. 回滚方案`（node-spec 的 pack 锚点依赖）。
5. 按 `complexity-scoring.md` §二 初始化 04/05 的 `mandatory`：20 必检、1 N/A（带 reason）。
6. 导出 dev 库基线：菜单表目标行 + 目标索引存在性 + 日志表行数。

### 8.2 04→05

| 步 | 动作 | 通过证据 |
|:--:|:--|:--|
| 1 | `resume --json` → `04/step-0-sql-gen`；生成 `sql/*.sql` + `04-sql-gen.json` | `check-sql-scripts.py --mode gen` rc=0 |
| 2 | `04/step-0-sql-review`；逐项审查并落 `04-sql-review.json` | `failed_count=0` + slow 复扫 rc=0 |
| 3 | `04/step-0-sql-exec`；对 dev 库执行 → 回滚 → 二次执行 | `04-sql-exec.json` 三段齐全，slow 配对 rc=0 |
| 4 | `04/step-1-task-list` → `1-5` → `1-5x` → `1-6` **STOP** | `approval-summary.json` 完整；用户真实批准 |
| 5 | `04/step-3-team-code`（B1–B8）→ `step-4-csproj` → `step-5-build` → `step-5-6` → `step-6-spec` → `step-7-code-review` | 变更集 ⊆ 清单；`msbuild rc=0`；ADDED 一致 |
| 6 | `phase-advance 05`；`step-0-baseline-05` / `step-0-frontend-build`(N/A) / `step-0-5` | state 自洽、`current_phase=05` |
| 7 | `step-0-6-backend-sql-smoke`（slow） | dll 可加载 + 端点 200 |
| 8 | `step-1-generate-cases` / `step-3-execute` | 用例覆盖 AC-1..AC-8；NUnit 全绿；SQL 回滚证据 |
| 9 | `step-3-5-real-link`（slow） | 分页/详情/清理 + `List→Detail` 2 步 PASS |
| 10 | `step-4-output`（judge②） | 报告齐全、`doc_lint` ERROR 0 |
| 11 | **最终 `g1-driver.py --slow --nodes <20> --run-id G4-FINAL`** | 单份 summary：`ok=true`、`coverage_gaps=[]`、`slow_skipped=0` |
| 12 | `segment-complete` | `result=pass`、`no_repair=true`、`no_rollback=true`、`reset_count=0` |

### 8.3 证据清单

- `runtime/metrics/segment-runs.csv`：新行 `pass`、`reset_count=0`、`engine_patch=false`
- `runtime/metrics/gate-effort.csv`：Gate4 六个 WBS × 2 行（estimated + measured）
- `runtime/m2b-gate1/runs/G4-FINAL/`：`asserts/*.json`、`driver-summary.json`
- `runs/{iter}/logs/04-sql-gen.json` / `-gen-check.json` / `-review.json` / `-review-check.json` / `-exec.json` / `-exec-check.json`
- `runs/{iter}/checkpoints/`：≥20 份；`restore --dry-run` 全部 rc=0
- 菜单 DML 回滚脚本 + dev 库基线快照（行数 / 索引存在性）

---

## 9. 验收判据（AC）

| AC | 内容 | 验证方式 |
|:--|:--|:--|
| AC-1 | 脚本生成合规：清单齐全、目标库声明、DML 幂等 | `check-sql-scripts.py --mode gen` rc=0 |
| AC-2 | 审查零 fail 且与 gen 清单同一批脚本 | `--mode review` rc=0 |
| AC-3 | 执行/回滚/幂等三段配对 | `--mode exec` rc=0 |
| AC-4 | 分页支持 6 个筛选 + 分页；**列表不含 `EXECUTION_DETAIL`** | 真链路响应字段断言 |
| AC-5 | 详情返回逐计划结构化结果（`TargetField/SourceCode/IsSuccess/ErrorMessage/DurationMs`） | 真链路 `Steps[]` 链式 |
| AC-6 | 清理 API：`days>=7` 下限；非管理员被拒 | 负向用例（403/业务错误码） |
| AC-7 | 菜单 DML 与索引可回滚，行数回基线 | `04-sql-exec.json` + 基线快照 |
| AC-8 | 20 节点全 `completed`、1 N/A 带 reason；单次 `--slow` 无缺口 | `G4-FINAL/driver-summary.json` |

---

## 10. STOP 点与回滚点

### 10.1 立即 STOP

| 触发 | 动作 |
|:--|:--|
| S-1..S-4 任一命中 | Gate 4 No-Go，落违规证据 |
| 回滚失败 / 行数与基线不符 | STOP + 立即按基线快照回滚 dev 库 |
| `coverage_gaps` 非空且非预期 | STOP，补判据后重跑（重跑不计同一次） |
| 1-6 未获真实批准却继续 | STOP（gate 失效） |
| 窗口内出现 engine patch | 本次不计 `clean` |
| `Σ estimated` 或 `Σ measured` 到 6 人日仍无干净通过 | No-Go |
| dev 库不可达 / 6337 通道失败 | STOP；该次不计 pass |

### 10.2 回滚点

| 层 | 回滚点 |
|:--|:--|
| 数据 | 执行前基线快照（菜单表行 + 索引存在性 + 日志表行数）+ 脚本内回滚段 |
| 引擎文件 | `runtime/snapshots/<今日>-m2b-gate4-pre/` |
| state / ACTIVE | checkpoint 副本 + `runtime/snapshots/*.bak` |
| 样本迭代 | 01→03 可保留（无副作用）；04 代码改动按 0003 svn 状态回退 |

---

## 11. Go / No-Go

| 结论 | 条件 |
|:--|:--|
| **Go** | 1 次干净 `04→05`；20 必检 + 1 N/A；SQL 三节点 fast+slow 全 pass；回滚/幂等证据齐；单次 `--slow` 无缺口；回归全绿；人日双行制 ≤6；用户确认 |
| **No-Go** | 任一红线/STOP 命中；SQL 面靠 N/A 糊过；证据拼接；dev 库不可回滚 |
| Go 后动作 | 批次 2 的 2.3/2.4 完成 ⇒ SQL 面 clean 达成 ⇒ 进批次 3（全量裁定 + 估时 + 批准） |
| No-Go 后动作 | SQL 面维持「未验」；M2b 全量不得启动；保留证据，按 §10 回退 |

---

## 12. 待批准决策（批准后冻结为本文件唯一口径）

| # | 事项 | 建议 | 备选 |
|:--:|:--|:--|:--|
| Q1 | 样本 | `2026-12-08-004-同步日志后端SQL面`（REQ-012-B，1.8 人日） | 换纯 DDL / 纯 DML 样本（§4.2 已排除） |
| Q2 | 红线 S-1..S-4 | 采纳 §6 逐条定义 | 增删条目须写明替代判定 |
| Q3 | 证据根 | 沿用 `runtime/m2b-gate1/`，`run_id` = `G4-` | 新建 `runtime/m2b-gate4/`（不推荐：历史对比断链） |
| Q4 | 05 SQL 冒烟 | `step-0-6-backend-sql-smoke` 增 1 条 SQL 冒烟判据 | 复用 `04/step-0-sql-exec` 结果（更省，但跨阶段引用） |
| Q5 | 预算 | `Σ estimated ≤6`（草案 5.0，留 1.0 余量） | 若 2.3 发现样本需重做 01→03，允许一次性重估（须留痕） |

---

## 13. 下一步

1. 用户批准 §12（QQ 或 IDE 留痕）⇒ 本文件冻结。
2. 批次 2 的 2.1/2.2 在台账置「完成」；`#111` 置 closed（已完成）。
3. 另起会话执行 2.3（新开样本迭代 + 一次干净 `04→05`）与 2.4（SQL 覆盖闭环）。
4. 出 `design/m2b-gate4-result-YYYY-MM-DD.md`；Go ⇒ 进批次 3。
