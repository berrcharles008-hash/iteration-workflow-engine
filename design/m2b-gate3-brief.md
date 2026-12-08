# M2b Gate 3 任务书（已批准 2026-12-08）

> 状态：**已批准（2026-12-08）**｜五项决策见 §12；本文件口径冻结，后续不再改动
> 区段：`04→05`（第 3 次干净闭环）｜样本：**A · REQ-004-B2 写面**（§4）
> 前置：Gate 2 = Go（`design/m2b-gate2-result-2026-12-08.md`）；`consecutive_count=2`；0003 `ACTIVE=none`；最近迭代 `2026-12-08-002-字段映射只读接口` 已 `archived`
> 结论：**立项评估**。只做 1 次干净 `04→05`；Gate 3 增量 **P50 ≈4.3 人日（3.5–5.5）**，单 Gate ≤7 硬上限（`design/m2b-gate2-effort.md` §五）
> 路径约定：除注明外相对引擎仓库 `D:\sj-skills\iteration-workflow-engine`；`{0003}` = `E:\SJYL\三佳工程\master-pre\branches\dev\0003专病中心管理系统`

---

## 0. 一句话结论

Gate 3 只回答四个问题：

1. **做什么**：换第 3 个**形状不同**的真实迭代（后端**写面** + 事务原子 + 写库回滚），跑 1 次干净 `04→05`。
2. **顺带修什么**：`#100`（api-verify 两段式）、`#101`（列表 CLOB 裁剪，样本内）、`#98`（平铺产物盲区）、`R-6`（锚点 commit 不一致）。全部在样本 `04/step-1-6` 批准**之前**完成（引擎改动过窗口即失格）。
3. **做到什么算通过**：`segment-runs.csv` 第 3 行 `pass`（`consecutive_count=3`、`reset_count=0`）；单次 `--slow` 全量出单份 summary 且 `not_run=0 / skipped=0 / coverage_gaps=[]`；无修复 / 无 `step-reset` / 无窗口内 engine patch。
4. **失败怎么停**：任一红线或预算到点 ⇒ Gate 3 No-Go，`consecutive_count` 归零，退回现有 skill 工作方式，**不启动 M2b 全量**。

---

## 1. 复核边界

### 1.1 已确认事实（2026-12-08 实测，不再重查）

| 项 | 事实 | 证据 |
|:--|:--|:--|
| Gate 2 | Go；17 必检 / 52 判据全 pass（fast + slow 单进程 111s） | `design/m2b-gate2-result-2026-12-08.md` §1 |
| 连续计数 | `consecutive_count=2`（Gate 3 干净通过则为 3） | `runtime/metrics/segment-runs.csv` 2 行 `pass` |
| 0003 状态 | `ACTIVE=none`；`2026-12-08-002` 已 `archived` | `runtime/ACTIVE`（`STATUS=completed PHASE=07`） |
| 引擎仓库 | HEAD `75215da`；工作区仅 `.codebuddy/` 未跟踪 | `git log --oneline -6` |
| 引擎提交链 | `54839ce`（工程改造）/ `f749897`（api-verify 参数化）/ `359a8a0`（真链路去前端 + 杀进程树）/ `58cb261`（Gate 2 结果）/ `75215da`（人日口径） | 同上 |
| 人日 | Gate 2：estimated 5.00 / measured 1.60；双行制已定（A=Σestimated，B=Σmeasured，每 Gate ≤7） | `gate-effort.csv`；`m2b-gate2-effort.md` §五 |
| R-1 | 已关闭：`Console/TestRunner.cs` 反射运行器，32 通过 / 0 失败 / 2 跳过，`TOOLING-TODO #99` closed | 同上 §4.2 |
| 未修残留 | `#100` 两段式 / `#101` 列表 CLOB / `#98` 平铺产物 / `R-6` 锚点 commit | `TOOLING-TODO.md` 末段 |
| 0003 产物布局 | 01 收口产物按项目惯例**平铺**在 `docs/iterations/<id>/01-需求记录.md`（`#98` 的成因） | `docs/iterations/2026-12-08-002-字段映射只读接口/` |

### 1.2 开工前必须现场复核

| # | 项 | 命令 / 检查 | 期望 |
|:--:|:--|:--|:--|
| 1 | 开闸 | `{0003}/.codebuddy/hooks/.gate-bypass`（用户手动建，`ttlMinutes=45`） | 存在且未过期；**Agent 不自建** |
| 2 | 八项回归 | 同 Gate 2 §1.4（state / gate×2 / audit / template / node-spec / mandatory / host） | 全绿，gate 各跑 2 次；失败必须落用例号 |
| 3 | 引擎快照 | `runtime/snapshots/2026-12-08-m2b-gate3-pre/` + `evolution-safety.md` 四件套 | 快照可还原 |
| 4 | 引擎基线 | `freeze-set --repo` 在**引擎提交完成之后**执行（`R-6`） | `engine_baseline.commit` = 实际 HEAD |

---

## 2. 目标与非目标

### 2.1 目标

| # | 目标 | 说明 |
|:--:|:--|:--|
| 1 | 第 3 个形状不同的真实迭代 | 后端**写面**：整组启停原子 / 按组切换 / 唯一键冲突文案；验事务与回滚，而非只读查询 |
| 2 | 17 个必检节点 | 04 的 10 个 + 05 的 7 个；4 个 `not_applicable` + reason（3 SQL + 前端构建） |
| 3 | 单次 `--slow` 全量 | 一次 `g1-driver.py --slow` 出单份 summary；`not_run=0`、`skipped=0`、`coverage_gaps=[]` |
| 4 | 写库可回滚 | 写用例走白名单 + `-AllowWrite`；结束后状态/行数回基线，落 `05-write-rollback.json` |
| 5 | 四条残留闭合 | `#100` / `#101` / `#98` / `R-6` 各带证据；`#101` 计入**业务**工时，其余计入 Gate 3 工程增量 |
| 6 | 1 次干净闭环 | 窗口内无修复、无 `step-reset`、无 engine patch |
| 7 | 人日双行制 | 每个 WBS 一行 `estimated` + 一行 `measured`；缺 `estimated` 即判据 A `undetermined` |

### 2.2 非目标

| 不做 | 边界 |
|:--|:--|
| 不做 SQL 三节点 | 样本无 DDL/DML；`step-0-sql-*` 维持 N/A（SQL 覆盖留到 M2b 全量前置，§12-Q5） |
| 不做前端 | 字段映射前端（REQ-004-F）不在本 Gate；`step-0-frontend-build` 维持 N/A |
| 不补新 node-spec | 0 个新增，复用 Gate 2 的 5 个（§5.3）；仅给 2 个既有 spec 加判据 |
| 不做 06/07 自动化 | 不动上线执行 |
| 不做 M3/M4 | 不自愈、不自改写、不改七阶段 |
| 不触现网 | 写库仅 dev 库；无 DDL、无生产库、无造数溢出（红线 §4.4） |
| 不启动 M2b 全量 | Gate 3 通过 = 达到毕业判据，仍须单独批准全量 |

---

## 3. 预算口径（双行制，已定）

| 项 | 口径 |
|:--|:--|
| A（预算） | `Σ estimated` = 人日工程量（P50 计划值）；Gate 3 增量 **≤7** |
| B（墙钟） | `Σ measured` = 实际执行墙钟；Gate 3 增量 **≤7** |
| 行制 | 每个 WBS 开工写 `estimated`、收工写 `measured`；同行 `gate+wbs` 成对 |
| 缺失率 | 双行缺任一 ⇒ 判据 `undetermined`，**不得按 0 补齐**；`estimated` 占比只作观察 |
| 累计 | 只作记录；不再设「累计 25」硬止损 |

> 依据：`design/m2b-gate2-effort.md` §五（2026-12-08 用户批准）。Gate 2 实测 1.60 / 估 5.00 = −68%，成因是「人类工程速度 vs Agent 辅助墙钟」两个尺度，**不据此下调** Gate 3 估算。

---

## 4. 样本选择（3 候选 + 推荐）

### 4.1 候选对比（`docs/requirements/待排期需求登记.md` 实测）

| 候选 | 业务估时 | 节点面 | 写库 | 增量特征 | 主要风险 |
|:--|--:|:--|:--:|:--|:--|
| **A. REQ-004-B2 写面**（整组启停原子 / `SwitchTo` / `ORA-00001` 文案 + 其余 7 API） | 1.0–1.5 | **17 必检 / 4 N/A** | 是（dev） | 事务原子 + 写库回滚 + `List→Detail` 链式 | 需改「只读」红线；写用例要白名单与回滚证据 |
| **B. REQ-012-B 日志后端**（分页 / 详情 / 清理 + 菜单 DML + 索引评估） | 1.8 | **20 必检 / 1 N/A** | 是（dev） | 唯一能覆盖 SQL 三节点的候选 | 需 3 个新 node-spec；菜单 DML 回滚面更宽；单轮干净概率最低 |
| **C. REQ-004-F 字段映射前端**（入口 + 六件套 + 三页签 + 整组交互） | 2.5–3 | **17 必检 / 4 N/A** | 否 | 多文件前端 + `dist` 重建 | 维持只读红线，但写面仍未验；前端构建 slow 与 Gate 1 重复；UI 交互方差大 |

> `REQ-004-B2` 是 Gate 2 冻结口径明确拆出的另一半（`m2b-gate2-brief.md` §4.2「写面 7 API 另立 REQ-004-B2」），需求已登记、依赖（Mgr/DTO/校验基线）已由 Gate 2 交付。

### 4.2 已选定：A · REQ-004-B2 写面（红线改写已批准）

理由（逐条对应 Gate 3 目的）：

1. **形状不同且不可替代**：Gate 1 = 前端只读、Gate 2 = 后端只读；写面是唯一还没被任何 Gate 验过的生产层，也是 `#100` 两段式的真实消费方。
2. **方差最低**：`ISyncFieldMappingMgr` / DTO / 4 条校验 / `CheckCanEnable` 已在 Gate 2 交付，本轮只是在其上加写方法与原子性 ⇒ 「第 3 次连续通过」的概率最高。
3. **残留自然落点**：`#101` 的 `select *`（`SyncFieldMappingMgr.cs:89/256`）就在同一文件；`#100` 的 `List→Detail` 与写后回读同属链式调用。
4. **成本可控**：业务 1.0–1.5 人日 + 引擎增量 P50 4.3（§7），双行制均 ≤7。
5. **不新增 node-spec**：节点面与 Gate 2 完全一致（17/4），第 3 次与第 2 次**严格可比**；毕业判据要求「连续」而不是「扩面」。

代价与损失（必须同时接受）：

| # | 代价 | 处置 |
|:--:|:--|:--|
| 1 | **写库**打破 Gate 1/2 的「只读」红线 | §4.4 改写为「dev 库 + 白名单 + 回滚」四条；不触现网 |
| 2 | SQL 三节点仍 N/A，毕业时 SQL 面未验 | §12-Q5：M2b 全量前置 = 先补 3 个 SQL node-spec + 一次 SQL 样本（Gate 4 或全量首批） |
| 3 | 写失败可能污染 dev 库 | 开工前导出目标 batch group 快照；回滚失败即 STOP（§10） |
| 4 | `api-verify` 需支持写用例，引擎改动量上升 | 计入 WBS2（1.5 人日），仍在 ≤7 内 |

### 4.3 未采用的备选：C（只读前端）

> 仅当「维持只读红线」时才成立；2026-12-08 已批准 Q2 改写红线，故本条不执行，保留作对照。

| 项 | 影响 |
|:--|:--|
| 红线 | 维持「只读」，不需新裁 |
| 代价 | 写面与事务原子仍未验；`#100` 无真实消费方（只能用手工两段式）；`#101` 不顺路 |
| 毕业口径 | Gate 3 通过后须在结果文档显式记「写面未验」，M2b 全量的首个样本必须是写面 |
| 结论 | **不推荐**：等于用第 3 次机会重复 Gate 1 的形状 |

### 4.4 样本红线（已批准，任一命中 ⇒ 该次 Gate 3 No-Go）

| # | 红线 | 判定 |
|:--:|:--|:--|
| W-1 | 写库仅限 0003 **dev 库**；不触现网、不触 0002/0010 | 连接串/实例名留痕 |
| W-2 | 写操作必须在 `api-verify.ps1` 的 `$WriteCaseWhitelist` 显式登记，且命令行带 `-AllowWrite` | 未登记即拒绝 |
| W-3 | 每次写后必须回滚：行数、`IS_ACTIVE`、`BATCH_GROUP_ID` 回基线，落 `05-write-rollback.json`（`restored=true` / `baseline_match=true`） | 回滚失败即 STOP |
| W-4 | 无 DDL、无造数溢出、无前端文件改动；业务范围不超 §4.5 冻结口径 | 变更集比对 |

### 4.5 样本冻结口径（已批准）

| 项 | 决定 |
|:--|:--|
| 范围 | `SyncFieldMappingMgr` 写面：`Save` / 整组启停原子 / `SwitchTo(batchGroupId)` / `ORA-00001` 文案化 / 缺失字段预览；`ISyncFieldMappingMgr` 契约扩展 + csproj + NUnit 写面用例 |
| 含 | 7 个写/管理 API；写后回读；`List→Detail` 链式（`#100`）；列表 CLOB 裁剪（`#101`） |
| 不含 | 前端（REQ-004-F）、SQL/DDL、造数、现网发布、`REQ-004-R` 回归 |
| 新增文件 | 允许（ADDED 仍须在 04 任务清单「新增文件」节登记并过 `step-4-csproj`） |
| 复杂度 | 预估 🟡 5–7 分 ⇒ `step-1-5x-cross-review` 必检 |
| 业务工时 | 单列，不计入 Gate 3 工程增量 |

### 4.6 验收标准（AC）

| AC | 内容 | 验证方式 |
|:--|:--|:--|
| AC-1 | 整组启停原子：停用/启用一组 `BATCH_GROUP_ID` 时全组同进同退，无部分提交 | 真链路写用例 + 写后回读 + NUnit |
| AC-2 | `SwitchTo` 原子：目标组启用、原组停用，组间无中间态 | 真链路写用例 + 回读 + 回滚 |
| AC-3 | `ORA-00001` 文案化：重复键返回可读错误码/文案，不落半条数据 | NUnit 负向 + 真链路负向 |
| AC-4 | `List→Detail` 两段式：列表取 `RowId` 注入详情请求，两步均 PASS | `api-verify` `Steps[]`（`#100`） |
| AC-5 | 写库回滚：行数/`IS_ACTIVE`/`BATCH_GROUP_ID` 回基线 | `05-write-rollback.json` + 基线快照 |
| AC-6 | 列表不带 CLOB（`FIELD_EXPRESSION` 为空），详情仍返回 | 响应体积/字段断言（`#101`） |
| AC-7 | 新增 `.cs` 全部登记，`.Web.sln` 编译 `rc=0` | `check-csproj-include.py` + `cs-build.ps1` |

---

## 5. 节点子集（17 必检 + 4 N/A）

### 5.1 04 节点（13 → 10 必检）

| # | 节点 | 状态 | 理由 |
|:--:|:--|:--|:--|
| 1 | `step-0-sql-gen` | N/A | 无 DDL/DML |
| 2 | `step-0-sql-review` | N/A | 无 SQL |
| 3 | `step-0-sql-exec` | N/A | 无 SQL |
| 4 | `step-1-task-list` | 必检 | 含「新增文件」节 + judge① |
| 5 | `step-1-5-review` | 必检 | — |
| 6 | `step-1-5x-cross-review` | 必检 | 🟡 复杂度触发（Gate 2 新 spec 复用） |
| 7 | `step-1-6-user-confirm` | 必检 | scheduled gate，必须 STOP |
| 8 | `step-3-team-code` | 必检 | 写面实现；每节点 checkpoint |
| 9 | `step-4-csproj` | 必检 | ADDED `.cs` 登记 |
| 10 | `step-5-build` | 必检 | `.Web.sln` 编译（slow） |
| 11 | `step-5-6-complexity-actual` | 必检 | — |
| 12 | `step-6-spec` | 必检 | ADDED 与 checkpoint manifest 一致 |
| 13 | `step-7-code-review` | 必检 | 写面事务/回滚重点 |

### 5.2 05 节点（8 → 7 必检）

| # | 节点 | 状态 | 理由 |
|:--:|:--|:--|:--|
| 14 | `step-0-baseline-05` | 必检 | — |
| 15 | `step-0-frontend-build` | N/A | 前端 0 改动 |
| 16 | `step-0-5` | 必检 | — |
| 17 | `step-0-6-backend-sql-smoke` | 必检 | 新 dll 可加载 + 端点可达（无 SQL 变更，只冒烟） |
| 18 | `step-1-generate-cases` | 必检 | 用例覆盖 AC-1..AC-7 |
| 19 | `step-3-execute` | 必检 | NUnit（32 基线 + 写面新增）+ **写回滚证据** |
| 20 | `step-3-5-real-link` | 必检 | 只读用例 + 写用例（`Steps[]` 链式）+ 回滚 |
| 21 | `step-4-output` | 必检 | 含 judge② |

合计：**17 必检 / 4 N/A（均带 reason）**。

### 5.3 node-spec 复用（0 新增，2 处加判据）

| 项 | 决定 |
|:--|:--|
| 复用 Gate 2 的 5 个 spec | `04/step-1-5x-cross-review` / `04/step-4-csproj` / `04/step-5-build` / `04/step-6-spec` / `05/step-0-6-backend-sql-smoke` —— **全部复用，不改路径** |
| 判据增量① | `05/step-3-execute` 增 `json_has`：`logs/05-write-rollback.json` 的 `/restored` = true、`/baseline_match` = true |
| 判据增量② | `05/step-3-5-real-link` 增 `json_has`：`/steps_total >= 2`、`/all_steps_pass` = true（只读用例保持 1 步，附加判定按用例类型分流） |
| 判据总数 | 预计 **55**（Gate 2 的 52 + 3）；以 `validate-node-spec.py` 实装计数为准 |
| 证据根 | **沿用** `{0003}/…/runtime/m2b-gate1/`，仅 `run_id` 前缀改 `G3-`（同 Gate 2 §5.3 声明，不逐 spec 改路径） |

---

## 6. 残留修法（逐条，含落点与工作量）

> 时序硬约束：四条残留的引擎侧改动必须在样本 `04/step-1-6` 批准**之前**提交；否则窗口内 engine patch ⇒ 本次不计 `clean`（同 Gate 2 口径 A 的边界）。

| # | 现状 | 做法 | 落点 | 工作量（P50） | 验证 |
|:--:|:--|:--|:--|--:|:--|
| `#100` | `api-verify.ps1` 只支持单段式：`$Cases[$Case]` 一个请求体，无法「列表取 `RowId` 再查详情/再写再回读」 | 用例模型增 `Steps[]`（每步 `Name/Method/Path/Body/Assert`）；`Extract` 支持点路径（`data[0].RowId`）注入下一步 `Body` 占位符 `{{prev.RowId}}`；任一步失败 ⇒ 带 `step_index` 退出 1；单步用例走旧分支，向后兼容 | `scripts/api-verify.ps1`；`scripts/g1-real-link.ps1` 增 `-AllowWrite` 透传（仅当 case 在白名单） | 1.0 | 本地对现有 `fieldmap-list-readonly` 跑旧路径 PASS；新用例 2 步 PASS；负向（第二步 500）带 `step_index` 退出 1 |
| `#101` | `SyncFieldMappingMgr.PagedListDto:89` 用 `select *`，把 `FIELD_EXPRESSION`(CLOB) 带进列表；`Detail:256` 也 `select *` | 列表 SQL 改显式列清单（去掉 `FIELD_EXPRESSION`），详情保留 CLOB；DTO 字段不变，仅列表侧为 `null` | `back-end/.../BLL/SyncFieldMappingMgr.cs`（业务代码，计入**业务**工时） | 0.2 | 列表响应不含 CLOB/字段为空；详情仍返回；`#400` 无消费方（REQ-004-F 未开工）⇒ 无前端回归面 |
| `#98` | `validate-artifacts.phase_dir_candidates` 只返回 `iter_dir` 的**子目录**；平铺产物（`01-需求记录.md` 在迭代根）恒判 missing | `find_artifact_files` 增加「迭代根直扫」候选：按 `filenames` 精确匹配根级文件；`collect_phase_files`（baseline 用）**不改**，避免把 README/07 等根级 md 计入 baseline | `scripts/validate-artifacts.py` | 0.5 | 正例：平铺 `01-需求记录.md` 命中；反例：缺失仍 missing；子目录布局不受影响；reuse 判据不误报 |
| `R-6` | `engine_baseline` 记 `e3e5aa8`，Gate 2 实际改动在 `54839ce`/`f749897`/`359a8a0`；`freeze-set` 一次性锚无法补 commit（`TOOLING-TODO #74`） | ① 口径：07「引擎变更清单」一律写实际提交号；② 能力：`freeze-set` 增 `--reanchor`（只补 `source.commit`，不重算 files sha；无 `--reanchor` 时保持 `ALREADY FROZEN` 幂等） | `scripts/state-apply.py` + 07 模板口径（`engine/flow/phase-07.md`） | 0.5 | 样本 01 的 `freeze-set --repo` 落实际 HEAD；重复执行仍幂等；07 清单与 `git log` 一致 |

> `#101` 是业务代码（样本迭代的改动），**不**计引擎增量；`#100`/`#98`/`R-6` 计入 Gate 3 工程 WBS。

---

## 7. WBS 与估时（Gate 3 增量）

| WBS | 工作包 | 内容 | estimated P50 | measured 预期 |
|:--:|:--|:--|--:|--:|
| 1 | 口径与台账 | 本文件定稿、四项拍板落档、`gate-effort.csv` 建 Gate3 双行、roadmap/TOOLING-TODO 同步 | 0.50 | 0.30 |
| 2 | `#100` 两段式 + 写用例通道 | `Steps[]` + `Extract` + 占位符 + 白名单 + `-AllowWrite` 透传 + 负向用例 | 1.50 | 0.50 |
| 3 | `#98` 平铺产物 | 根级直扫候选 + 正负例 | 0.50 | 0.20 |
| 4 | `R-6` 锚点 | `freeze-set --reanchor` + 07 口径 | 0.50 | 0.20 |
| 5 | 判据增量 | 2 个 spec 加 3 条判据 + `validate-node-spec` 复跑 | 0.50 | 0.20 |
| 6 | 回归与收口 | 八项 ×2、快照/影响声明/改动清单/收口验证、结果文档、引擎提交 | 0.75 | 0.40 |
| **合计** | | | **4.25（3.5–5.5）** | **≈1.80（1.2–2.2）** |

> - 业务迭代工时（REQ-004-B2 1.0–1.5 + `#101` 0.2 ≈ **1.2–1.7 人日**）**单列**，不计入本表。
> - Gate 3 上限：`Σ estimated ≤7` 且 `Σ measured ≤7`；本表 estimated 4.25 留 2.75 余量。
> - `measured` 预期按 Gate 2 的 32% 比率外推，**只作观察，不作验收判据**（判据是「≤7」而非「接近预期」）。

---

## 8. 运行步骤（1 次干净 `04→05`）

### 8.1 前置（必须在样本 04 开始前完成）

1. 用户批准本文件 + §12 五项决策；`{0003}/.codebuddy/hooks/.gate-bypass` 存在（用户手动建，`ttlMinutes=45`）。
2. 引擎仓库修改前快照 `runtime/snapshots/2026-12-08-m2b-gate3-pre/` + `evolution-safety.md` 四件套。
3. 按 §6 完成 `#100`/`#98`/`R-6` + §5.3 判据增量，跑八项回归（gate 各 2 次），**提交并推送**引擎仓库。
4. `freeze-set --repo` 记录实际 HEAD（`R-6` 验证点）；`gate-effort.csv` 写 Gate3/WBS1 的 `estimated` 行。
5. 0003 新开迭代（01→03 完成），`ACTIVE` 指向它；无 open defect / pending blocker；任务清单未确认。
6. 按 `complexity-scoring.md` §二初始化 04/05 全部节点 `mandatory`：17 必检、4 N/A（带 reason）。
7. 导出写库目标基线：目标 `BATCH_GROUP_ID` 的 `ROW_ID/IS_ACTIVE/BATCH_GROUP_ID` 快照（回滚依据）。

### 8.2 04→05

| 步 | 动作 | 通过证据 |
|:--:|:--|:--|
| 1 | `resume --json` → `04/step-1-task-list` | next 正确、只读 |
| 2 | 任务清单（含「新增文件」节）+ 自审 + 交叉审查 | 3 节点完成；judge①落盘 |
| 3 | `04/step-1-6-user-confirm` **STOP**，生成审批摘要，等用户真实批准 | `approval-summary.json` 完整、`scheduled_gate=true` |
| 4 | 用户批准 → `intervention-resolve` → 完成 1-6 | 审批证据完整 |
| 5 | `04/step-3-team-code`：写面实现 + `#101` 列表裁剪；每节点 checkpoint | 变更集 ⊆ 任务清单；checkpoint 覆盖 |
| 6 | `step-4-csproj` / `step-5-build` / `step-5-6` / `step-6-spec` / `step-7-code-review` | csproj 命中、`msbuild rc=0`、复杂度回填、ADDED 一致、审查记录 |
| 7 | `phase-advance 05`；`step-0-baseline-05` / `step-0-5` | 基线记录、state 自洽、`current_phase=05` |
| 8 | `step-0-6-backend-sql-smoke`（slow） | 新 dll 可加载、端点 200、`reachable=true` |
| 9 | `step-1-generate-cases` / `step-3-execute` | 用例覆盖 AC-1..AC-7；NUnit 全绿；写回滚证据落盘 |
| 10 | `step-3-5-real-link`（slow）：只读用例 + 写用例（`Steps[]`） | 8080/6337 起停成功；`List→Detail` 2 步 PASS；写后回读 + 回滚 PASS；**非 dry-run** |
| 11 | `step-4-output`（含 judge②） | 报告齐全、`doc_lint` 0、judge②落盘 |
| 12 | **最终 `g1-driver.py --slow --nodes <17> --run-id G3-FINAL` 一次全量** | 单份 `G3-FINAL/driver-summary.json`：`ok=true`、`coverage_gaps=[]`、`slow_skipped=0` |
| 13 | `segment-complete` | `result=pass`、`no_repair=true`、`no_rollback=true`、`consecutive_count=3` |

### 8.3 证据清单

- `runtime/metrics/segment-runs.csv`：第 3 行 `pass`，`reset_count=0`。
- `runtime/metrics/interventions.csv`：`scheduled_gate` 1 条；非计划 ≤1 且仅 `clarify`/`risk_accept`。
- `runtime/metrics/gate-effort.csv`：Gate3 六个 WBS × 2 行（estimated + measured），无缺失。
- `runtime/m2b-gate1/runs/G3-FINAL/`：`asserts/*.json`（17 份）、`driver-summary.json`、`coverage_gaps=[]`。
- `runs/{iter}/logs/05-write-rollback.json`：`restored=true` / `baseline_match=true`。
- `runs/{iter}/logs/05-real-link.json`：`steps_total>=2`、`all_steps_pass=true`。
- `runs/{iter}/checkpoints/`：≥17 份；`restore --dry-run` 全部 rc=0。
- `runs/{iter}/judge/`：2 份独立 judge JSON。
- `#100`/`#98`/`R-6` 修复证据：`api-verify` 两段式日志、`validate-artifacts` 正负例输出、`freeze-set` 后 `engine_baseline.commit`。
- 业务源码变更 ⊆ 任务清单；真实 `.codex` state/ACTIVE 前后哈希一致。

---

## 9. 验收判据

| 判据 | 通过条件 |
|:--|:--|
| 闭环次数 | 1 次干净 `04→05`；`segment-runs.csv` 第 3 行 `pass` |
| 连续性 | **`consecutive_count=3`**、`reset_count=0`；无人工修复、无 `step-reset`、无窗口内 engine patch |
| 人工介入 | 非计划 ≤1 且仅 `clarify`/`risk_accept`；`scheduled_gate` 单列 |
| 强制节点 | 17 个 `completed`；4 个 `not_applicable` + reason |
| 证据完整性 | 单份 summary 且 `not_run=0`、`skipped=0`、`coverage_gaps=[]`、`assert_tiers=['fast','slow']` |
| 真链路 | 只读用例 PASS + 写用例（≥2 步）PASS；写后回读与回滚 PASS |
| 写库边界 | 仅 dev 库；白名单内；`05-write-rollback.json` `restored=true`；无 DDL/前端/现网 |
| 编译 | `.Web.sln` `rc=0`；`check-csproj-include.py` rc=0 |
| 残留 | `#100`/`#98`/`R-6` 修复证据齐；`#101` 列表无 CLOB 且详情保留 |
| checkpoint | ≥17 份；`restore --dry-run` 17/17 rc=0；回滚演练 1 次成功 |
| 状态一致 | state / `ACTIVE` / 产物三方一致；真实 `.codex` 未改写 |
| 软断言 | 2 份独立 judge JSON；`critical` 阻断 |
| 回归 | 八项全绿（gate 各 2 次） |
| 人日 | 每个 WBS 双行齐全；`Σ estimated ≤7`、`Σ measured ≤7` |
| blocker | `blockers[]` 空 |

> 通过 ≠「跑起来了」：必须**单次进程内**完成 fast 全量 + slow（build / backend-smoke / real-link 只读+写 / 2 judge 校验），且 strict 覆盖率断言无缺口。修复后的重跑不得计为同一次。

---

## 10. 止损与回退

### 10.1 立即 STOP

| 触发 | 动作 |
|:--|:--|
| `Σ estimated` 或 `Σ measured` 到 7 人日仍无干净通过 | Gate 3 No-Go，`consecutive_count` 归零，停止 M2b |
| 写库未回滚 / 行数与基线不符 / 目标组状态不一致 | 判定数据污染，STOP + 立即按快照回滚 |
| 写操作落到非 dev 库 / 出现 DDL / 改前端 | 判定越界，STOP |
| 8080/6337 起停或健康探测失败 | 写 `host-failure.json`；该次不得计 pass |
| `coverage_gaps` 非空且非预期项 | 判定证据不足，STOP 并补 spec |
| judge 文件缺失却仍出 `ok=true` | 判定 strict 未生效，STOP（不得手工改 summary） |
| state 写锁残留 / 锁持有者不可识别 | STOP |
| 真实 `.codex` state/ACTIVE 被改写 | 判定状态污染，STOP |
| checkpoint 缺副本 / `restore --dry-run` rc≠0 | 判定不可恢复，STOP |
| 1-6 未获批准却继续 | 判定 gate 失效，STOP |
| 窗口内出现 engine patch | 本次不计 `clean`，按 Gate 2 口径处理（或判 No-Go） |
| 同一候选连续 2 次闭环失败 | Gate 3 No-Go |

### 10.2 回退顺序

1. 停止产生新证据；关闭 driver 新增开关（`--no-strict` 仅用于诊断，不得作为通过证据）。
2. **先回滚数据**：按 §8.1 第 7 步快照恢复 `IS_ACTIVE` / `BATCH_GROUP_ID`；校验行数与基线一致；落回滚记录。
3. 从 `runtime/snapshots/2026-12-08-m2b-gate3-pre/` 恢复引擎文件；node-spec 判据增量可保留为惰性数据。
4. 从 checkpoint / `runtime/snapshots/*.bak` 恢复 state/ACTIVE（0003 非 git）。
5. 只停由本次启动的 8080；6337 系统进程不动。
6. 写停止报告；不 commit、不 push、不进入 M2b 全量；按 `evolution-safety.md` 收口四件套。

---

## 11. Go / No-Go

| 结论 | 条件 |
|:--|:--|
| **Go** | 1 次干净 `04→05`；17 必检 + 4 N/A；单次 `--slow` 全量 strict 无缺口；写库回滚成功；四条残留闭合；回归全绿；人日双行制 ≤7；用户确认 |
| **No-Go** | 任一红线/止损命中；预算到点；证据靠拼接；写库不可回滚；无法证明无污染 |
| Go 后动作 | **达到 M2b 毕业判据（单区段连续 3 次）**；但仍须单独批准 M2b 全量；全量前置 = 补 SQL 三节点 spec + 一次 SQL 样本 |
| No-Go 后动作 | `consecutive_count` 归零；回退 skill 工作方式；保留证据；不启动 M3/M4 |

---

## 12. 已确认口径（2026-12-08 用户批准）

| # | 事项 | 结论 |
|:--:|:--|:--|
| Q1 | 样本 | **A · REQ-004-B2 写面**（1.0–1.5 人日，17 必检 / 4 N/A）；B/C 不采用 |
| Q2 | 只读红线 | **改写为 W-1..W-4**：dev 库 + 写用例白名单 + 写后回滚 + 无 DDL/现网/前端 |
| Q3 | 证据根 | **沿用** `runtime/m2b-gate1/`，`run_id` 用 `G3-`；不新建 `m2b-gate3/` |
| Q4 | 残留归属 | `#101` 计**业务**工时；`#100`/`#98`/`R-6` 计 **Gate 3 工程增量** |
| Q5 | SQL 覆盖 | **本 Gate 不做**；写成 M2b 全量前置条件（补 3 个 SQL node-spec + 一次 SQL 样本） |

> 本表为 Gate 3 的唯一冻结口径；正文与本节冲突时以本节为准（同 Gate 1/2 §12 惯例）。

---

## 13. 下一步

1. ~~用户拍板 §12 五项~~ **已完成（2026-12-08）**：A 样本 / 红线 W-1..W-4 / 证据根沿用 / 归属 / SQL 留全量前置；本文件已冻结。
2. 引擎仓库改前快照 `runtime/snapshots/2026-12-08-m2b-gate3-pre/` + 八项复跑（gate 各 2 次）→ 按 §7 WBS 1→6 实施（全部在样本 1-6 之前提交）。
3. 0003 新开样本迭代至 03；`gate-effort.csv` 写 Gate3 双行；执行 §8 的 1 次干净 `04→05`。
4. 出 `design/m2b-gate3-result-YYYY-MM-DD.md`；通过后 `consecutive_count=3`，**仍不自动启动 M2b 全量**。
