# M2b Gate 2 任务书（已批准 2026-12-08）

> 状态：**已批准（2026-12-08）**｜四项决策见 §12；本文件口径冻结，后续不再改动
> 区段：`04→05`（第 2 次干净闭环）｜样本：**A · REQ-004-B 只读切片**（§4.2）
> 前置：Gate 1 = Go（`design/m2b-gate1-result-2026-12-08.md`）；0003 `ACTIVE=none`
> 结论：**立项**。只做 1 次干净 `04→05`；Gate 2 增量 **P50 ≈5.0 人日（4.0–6.5）**；止损按 **D1-A 双口径**重裁（§3.2）。
> 路径约定：除注明外相对引擎仓库 `D:\sj-skills\iteration-workflow-engine`；`{0003}` = `E:\SJYL\三佳工程\master-pre\branches\dev\0003专病中心管理系统`。

---

## 0. 一句话结论

Gate 2 只回答四个问题：

1. **做什么**：换一个**形状不同**的真实迭代（含后端改动）跑 1 次干净 `04→05`，把 Gate 1 未验的后端 slow 层（csproj / msbuild / 后端冒烟 / 新增文件登记）纳入必检。
2. **顺带修什么**：Gate 1 的三项未闭合残留（人日未计量、证据拼接、checkpoint 不可恢复）+ 本轮新查出的 2 个证据完整性漏洞。
3. **做到什么算通过**：`segment-runs.csv` 第 2 行 `pass`（`consecutive_count=2`、`reset_count=0`）；**单次 `--slow` 全量**出单份 summary 且 `not_run=0 / skipped=0 / coverage_gaps=[]`；无修复 / 无 `step-reset` / 无 engine patch。
4. **失败怎么停**：任一红线命中或预算到点 ⇒ Gate 2 No-Go，退回现有 skill 工作方式，不启动 M2b 全量。

---

## 1. 复核边界

### 1.1 已确认事实（2026-12-08 实测）

| 项 | 事实 | 证据 |
|:--|:--|:--|
| Gate 1 | Go；13 必检 41 条判据全 pass（fast 37 + slow 4）；8 N/A | `design/m2b-gate1-result-2026-12-08.md` §1/§5 |
| 连续计数 | `consecutive_count=1`（Gate 2 干净通过则为 2） | 同上 §6.2 |
| 0003 状态 | `ACTIVE=none`；最近 state 为 `2026-12-08-001-qqbot静默语义分层`（已 `archived`） | `runtime/ACTIVE`；`runtime/*.state.archived.yaml` |
| 引擎仓库 | HEAD `ec33060`，工作区待确认 | `git log --oneline -3` |
| 开闸 | `{0003}/.codebuddy/hooks/.gate-bypass`（`ttlMinutes=45`，2026-12-08 10:25 起，10:29 实测存在） | 文件 mtime + 内容 |
| 8080/6337 | 可拉起/复用（Gate 1 实测 `reachable=true`） | `m2b-gate1/runs/G1-LINK-OK2` |

### 1.2 五项残留的核对结果（含 2 处事实修正）

| # | Gate 1 记录 | 2026-12-08 实测 | 结论 |
|:--:|:--|:--|:--|
| 1 | 人日未计量 | 全仓库无 `criteria-maintenance.csv`、无 Gate 级工时台账；`runtime/metrics/` 只有迭代级 CSV | **成立**，Gate 2 必修（§6.1） |
| 2 | 通过证据是拼接 | `g1-driver.py:112-141` 的 `ok = (rc==0 and not failed)`，**`not_run`/`skipped` 一律不计失败**；`state-apply.py:1177-1182` 未启用的 tier 记 `not_run`，`judge_json` 文件缺失记 `skipped`（`state-apply.py:1082-1090`）。⇒ fast-only 跑也能 `ok=true` | **成立且更严重**：不修则「单次 `--slow`」也证明不了全覆盖（§6.2） |
| 3 | `checkpoints/` 为空 | **不成立**：`m2b-gate1/runs/2026-12-07-004-…/checkpoints/02-04-step-3-team-code/manifest.json` 存在 | **改判**：真实缺口 = 只有 1/13 节点、只有 sha 无 restorable 副本、无 `restore` 通道（§6.3） |
| 4 | 门禁回归抖动（`TOOLING-TODO #94`） | 未复现（Gate 1 后 3 次 103/103） | 维持观察，Gate 2 复跑仍出现即立缺陷（§6.4） |
| 5 | 构建 slow 长期 `not_run` | 已由 `G1-BUILD-SLOW-20261208` 关闭 | **确认关闭**，不重复处理 |

### 1.3 本轮新查出的缺口（Gate 1 未登记）

| # | 缺口 | 证据 | 影响 |
|:--:|:--|:--|:--|
| N-1 | driver 节点集**硬编码 13 个**，且不看 state 的 `mandatory` | `tools/gate/g1/g1-driver.py:28-42` | 后端样本新增 5 个必检节点后，driver 不会自动覆盖；漏跑也无告警 |
| N-2 | driver 输出目录硬编码 `m2b-gate1` | `g1-driver.py:100` | Gate 2 证据与 Gate 1 混目录，需人工区分 |
| N-3 | 无 node-spec 的节点静默通过 | `criteria_view()` 返回空 `criteria`；`status=unconfigured` 不产生 fail | 「补了 13 个 spec」可被误读为「21 个节点都有判据」 |
| N-4 | `api-verify.ps1` 只登记 **1 个用例** `PagedListDto-readonly`；`g1-real-link.ps1` 不传 `-Case` | `scripts/api-verify.ps1:27,41-44`；`scripts/g1-real-link.ps1:145-146` | 后端样本的 2 个只读 API 无法真调，真链路会退化成「验旧端点」 |
| N-5 | `step-3-team-code.yaml` 的 `pack_inputs` anchor 写死「阶段三：前端」 | 该 spec `pack_inputs` 段 | 后端样本取不到上下文包（只影响 `--pack`，不影响断言） |

### 1.4 开工前必须复跑（八项，口径同 Gate 1）

| # | 项 | 命令 | 期望 |
|:--:|:--|:--|:--|
| 1 | state | `python scripts/run-state-tests.py`（设 `GIT_CEILING_DIRECTORIES=<repo>/runtime/state-apply-tests`） | 全绿（≥95） |
| 2 | gate CodeBuddy | `node scripts/run-gate-tests.mjs --project-root {0003} --ide codebuddy --hook {0003}/.codebuddy/hooks/gate-check.mjs` | `SKIP 0` 全过 |
| 3 | gate Codex | `node scripts/run-gate-tests.mjs --hook {0003}/.codex/hooks/gate-check.mjs --ide codex` | `SKIP 0` 全过；**不加** `--project-root` |
| 4 | audit | `python scripts/audit-engine.py --src <engine>` | `ERR 0` |
| 5 | template | `python scripts/validate-template-coverage.py --skill-dir <engine>` | `PASSED` |
| 6 | node-spec | `python scripts/validate-node-spec.py` | 0 error |
| 7 | mandatory | `python scripts/run-mandatory-tests.py` | 全绿 |
| 8 | host | `powershell scripts/test-host-manager.ps1` | 7/7 |

> 八项中第 2/3 项即残留 4 的观察窗；**失败必须捕获用例号**（`--verbose` 落日志），不得只记「又绿了」。

---

## 2. 目标与非目标

### 2.1 目标

| # | 目标 | 说明 |
|:--:|:--|:--|
| 1 | 1 个含后端的真实迭代 | 形状与 Gate 1 不同：ADDED 文件 + csproj + 编译 + 后端冒烟 + 只读 API 真调 |
| 2 | 17 个必检节点 | 21 个 04/05 节点中后端样本触发的 17 个；其余 4 个 `not_applicable` + reason |
| 3 | 单次 `--slow` 全量 | 一次 `g1-driver.py --slow` 出单份 summary；`not_run=0`、`skipped=0`、`coverage_gaps=[]` |
| 4 | 人日可计量 | 逐 WBS 开工/收工登记；验收按实测值判定 25/新上限 |
| 5 | checkpoint 可恢复 | 每个必检节点 1 份可还原 checkpoint + `restore --dry-run` 实测 |
| 6 | 1 次干净闭环 | 无修复、无 `step-reset`、无 engine patch |

### 2.2 非目标

| 不做 | 边界 |
|:--|:--|
| 不补全 21 个 node-spec | 只补后端样本触发的 5 个（§5.2） |
| 不做全节点软断言 | 仍只有 `04/step-1-task-list`、`05/step-4-output` 两个 judge |
| 不做 06/07 自动化 | 不动上线执行 |
| 不做 M3/M4 | 不自愈、不自改写、不改七阶段 |
| 不放开写库用例 | 样本验证仍只读；保存/停用/切换类接口不进 05 用例 |
| 不动 `.codex` 守卫 | 宿主解析、别名、分发保持只读 |
| 不启动 M2b 全量 | Gate 2 通过也只到「可评估 Gate 3」 |

---

## 3. 预算与止损口径（已批准：D1-A 双口径）

### 3.1 事实：现行 25 人日已越线

| 项 | 人日 | 口径 |
|:--|--:|:--|
| Gate 0 · P0 | 0.83 | 实测 |
| Gate 0 · G0 | ≤8.00 | 任务书上限（**未单列实测**） |
| Gate 1 | P50 17.0（14–20） | 任务书估时（**未计量**，仅业务 0.8 h 有记录） |
| 小计（Gate 2 未开工） | **≈25.8** | 已超 25 |
| Gate 2 增量（本文件 §7） | 5.0（4.0–6.5） | 估时 |
| 累计（P50） | **≈30.8** | — |

Gate 1 结果判「未触及 25 人日」的依据是「会话窗口判断」，其前提正是残留 1（无台账）。**只要按任务书 P50 计入 Gate 1，25 人日上限在 Gate 2 开工前即已破。**

### 3.2 处置裁决（2026-12-08：**D1-A 双口径**）

| 选项 | 内容 | 结论 |
|:--|:--|:--|
| **D1-A** | 止损改为**双口径**：①「已完成 Gate 实测人日和 ≤25」为硬止损（Gate 0/1 按实测补登，缺失部分按 P50 记 `estimated` 并标注比例）；②Gate 2 单增量上限 **≤7 人日** | **已选** |
| D1-B | 维持 25 不改 ⇒ Gate 2 判定为已触发止损，No-Go | 否决 |
| D1-C | 维持 25，把 Gate 2 压到 ≤3 人日（只修 coverage + 台账 + restore） | 否决 |

**D1-A 执行细则（冻结）**

| 项 | 口径 |
|:--|:--|
| 止损 A（累计） | `Σ hours where basis=measured` **≤25 人日**；Gate 0/1 补登行 `basis=estimated` |
| 缺失率上限 | `estimated` 行占比 ≤25%；若超限，该条止损判据记为 `undetermined` 并在 Gate 2 结果中单列，**不得按 0 补齐** |
| 止损 B（本轮） | Gate 2 增量实测 ≤7 人日（P50 5.0，§7） |
| 到点条件 | A 或 B 任一越线且仍无 1 次干净通过 ⇒ Gate 2 No-Go |
| 记录 | 补登依据写入 `design/m2b-gate2-effort.md`（会话时间戳 + 产物 mtime），不伪造 `measured` |

---

## 4. 样本（已批准：A · REQ-004-B 只读切片）

### 4.1 候选对比（`docs/requirements/待排期需求登记.md` 实测）

| 候选 | 业务估时 | 覆盖的节点 | 风险 |
|:--|--:|:--|:--|
| **A. REQ-004-B 只读切片**（DTO + 校验 Mgr + 2 个只读 API + csproj + NUnit） | 0.8–1.2 | csproj / build / spec / 后端冒烟 / 真链路（只读）/ 交叉审查 | 需求需二次拆分；只读切片不产生 UI 消费方（惰性代码） |
| B. REQ-004-B 全量（9 WebApi + 整组启停原子） | 2.0–2.5 | 同 A，另含切换/启停（写库） | 单轮干净通过概率显著下降；写库接口进 05 即触 Gate 1 红线口径 |
| C. REQ-012-B（日志列表/详情/清理 + 菜单 DML） | 1.8 | 同 A，另含 3 个 SQL 节点（DML） | 菜单 DML 写库；`step-0-sql-*` 三节点需同时补 spec，增量 +1 人日 |

> REQ-025 已结案（`2026-12-02-001`），不能再作样本；`待排期` 中**含后端的只剩 B/C**，故 A 需批准「再拆一刀」。**2026-12-08 已批准**：本案取 A，写面 7 个 API 另立 **REQ-004-B2**（在本迭代 01 立项时登记台账，不并入本迭代）。

### 4.2 样本冻结：A · REQ-004-B 只读切片（2026-12-08 批准）

理由（逐条对应 Gate 2 目的）：

1. **形状不同**：从「纯前端 1 文件 MODIFIED」变为「后端多文件 ADDED + csproj + 编译」，正好覆盖 Gate 1 的 4 个 N/A → 必检。
2. **不放开写库**：只读切片 = `GetList` / `GetDetail`，05 仍维持「无写库」红线，不必新裁红线。
3. **单轮干净概率可控**：0.8–1.2 人日，与 Gate 1 的 0.8 h 同量级偏大但不失控。
4. **可判定**：NUnit 全绿 + `msbuild` rc=0 + 2 个只读 API 真返数据，三类 slow 证据齐。

冻结口径（2026-12-08 已批准，后续不再改）：

| 项 | 决定 |
|:--|:--|
| 范围 | `SyncFieldMappingDto` + 校验类（4 校验 + `CheckCanEnable` 只读判定）+ `SyncFieldMappingMgr` 只读面 + 2 个只读 WebApi（List / Detail）+ csproj 登记 + NUnit 校验用例 |
| 不含 | 整组启停原子、`SwitchTo`、`ORA-00001` 文案化、其余 7 个 API（另立 **REQ-004-B2** 登记，不并入本迭代） |
| 新增文件 | 允许（ADDED 是本轮要验的对象）；须在 04 任务清单「新增文件」节逐条登记 |
| 复杂度 | 预估 🟡 5–7 分 ⇒ `step-1-5x-cross-review` 必检 |
| 业务工时 | 单列，不计入 Gate 2 工程人日 |
| 拆分登记 | 01 立项时在 `docs/requirements/待排期需求登记.md` 增 REQ-004-B2 行（写面 7 API），并把 REQ-004-B 的范围收窄到本表「范围」 |

### 4.3 验收标准（AC）

| AC | 内容 | 验证方式 |
|:--|:--|:--|
| AC-1 | 2 个只读 API 在 dev 库返回真实分页/详情数据（HTTP 200 + 结构符合 DTO） | `api-verify.ps1 -Case fieldmap-list-readonly`（新增用例）真调，非 dry-run |
| AC-2 | 4 条校验规则对负向输入给出预期错误码/文案 | NUnit 用例全绿（`msbuild` 后执行） |
| AC-3 | 新增 `.cs` 全部登记进对应 `.csproj`，`.Web.sln` 编译 `rc=0` | `check-csproj-include.py` + `cs-build.ps1` |
| AC-4 | 只读：验证过程不写库（不调保存/启停/切换） | 05 报告 C-4/C-5 + 真链路只调 GET |

### 4.4 样本红线（任一命中 ⇒ 该次 Gate 2 No-Go）

1. 需要 DDL / DML（SQL 节点从 N/A 变必检 ⇒ 样本失控）；
2. 验证触发写库；
3. 改动溢出到前端文件（本轮不验前端 slow 层）；
4. 业务范围超出 §4.2 冻结口径（例如顺手把 7 个写面 API 做了）。

---

## 5. 节点子集（17 必检 + 4 N/A）

### 5.1 04 节点

| # | 节点 | 状态 | 理由 / 备注 |
|:--:|:--|:--|:--|
| 1 | `step-0-sql-gen` | N/A | 无 DDL/DML |
| 2 | `step-0-sql-review` | N/A | 无 SQL |
| 3 | `step-0-sql-exec` | N/A | 无 SQL |
| 4 | `step-1-task-list` | **必检** | 已有 spec；含「新增文件」登记 |
| 5 | `step-1-5-review` | **必检** | 已有 spec |
| 6 | `step-1-5x-cross-review` | **必检（新）** | 🟡 复杂度触发；Gate 1 因 🟢 为 N/A |
| 7 | `step-1-6-user-confirm` | **必检** | scheduled gate，必须 STOP |
| 8 | `step-3-team-code` | **必检** | 已有 spec；需修 anchor（N-5） |
| 9 | `step-4-csproj` | **必检（新）** | ADDED `.cs` 登记 |
| 10 | `step-5-build` | **必检（新）** | `.Web.sln` 编译（slow） |
| 11 | `step-5-6-complexity-actual` | **必检** | 已有 spec |
| 12 | `step-6-spec` | **必检（新）** | ADDED 文件登记与 spec 覆盖 |
| 13 | `step-7-code-review` | **必检** | 已有 spec |

### 5.2 05 节点

| # | 节点 | 状态 | 理由 / 备注 |
|:--:|:--|:--|:--|
| 14 | `step-0-baseline-05` | **必检** | 已有 spec |
| 15 | `step-0-frontend-build` | N/A | 无前端改动（`dist` 不重建） |
| 16 | `step-0-5` | **必检** | 已有 spec |
| 17 | `step-0-6-backend-sql-smoke` | **必检（新）** | 新编译 dll 可加载 + 端点可达（无 SQL 变更，只做冒烟） |
| 18 | `step-1-generate-cases` | **必检** | 已有 spec |
| 19 | `step-3-execute` | **必检** | 已有 spec |
| 20 | `step-3-5-real-link` | **必检** | 已有 spec；需扩 `-Case` 透传（N-4） |
| 21 | `step-4-output` | **必检** | 已有 spec |

### 5.3 新增 node-spec（5 个）与配套检查器

| node-spec | 判据要点（fast / slow） | 配套 |
|:--|:--|:--|
| `04/step-1-5x-cross-review.yaml` | 交叉审查记录 JSON 存在 + `verdict` 合法 + 审查对象哈希非空 | 产物 `runs/{iter}/review/cross-review.json` |
| `04/step-4-csproj.yaml` | `cmd_zero`: 所有变更/新增 `.cs` 均在某个 `.csproj` 中被 `<Compile Include>` 命中 | 新脚本 `scripts/check-csproj-include.py`（按 `--sln-dir` 扫 csproj，未命中即 rc=1） |
| `04/step-5-build.yaml` | `cmd_exit`（slow）: `.Web.sln` `Build` `rc=0`；`has_headings`: 04 任务清单含编译结论 | 新脚本 `scripts/cs-build.ps1`（vswhere 解析 msbuild，`/p:Configuration=Debug /t:Build /v:minimal`，落日志 + rc） |
| `04/step-6-spec.yaml` | ADDED 清单与 checkpoint manifest `added_files` 一致；04 文档含「新增文件」节 | 复用 `has_headings` + `json_has` |
| `05/step-0-6-backend-sql-smoke.yaml` | `cmd_exit`（slow）: 宿主起停 + 1 个只读端点 200；`json_has`: 冒烟结果 `reachable=true` | 复用 `host-manager.ps1` / `api-host.ps1`，落 `runs/{iter}/logs/05-backend-smoke.json` |

> **证据根口径（2026-12-08 已拍板：沿用）**：不再逐文件改 `m2b-gate1` 路径（6 个 spec 引用它，改动面大且无收益）。正式声明 `{0003}/…/runtime/m2b-gate1/` 为「M2b gate 统一证据根」，Gate 2 只改 **run_id 前缀 `G2-`**，并由 driver `--run-root` 参数化（默认该根）。Gate 3 沿用同一口径。

---

## 6. 残留修法（逐条，含落点）

### 6.1 R1 · 人日可计量

| 项 | 做法 |
|:--|:--|
| 载体 | 新建 `{0003}/.codebuddy/skills/iteration-workflow/runtime/metrics/gate-effort.csv`，表头 `gate,wbs,item,start_at,end_at,hours,basis,note`；`basis ∈ {measured,estimated}` |
| 时机 | 每个 WBS **开工一行（end_at/hours 空）+ 收工回填同行**；不做事后推算 |
| 验收 | Gate 2 收口时 `hours` 求和 = `Σ`；`estimated` 行占比 ≤25%；缺失行 = 0 |
| 历史补登 | Gate 0/1 各补 1 行合计（`basis=estimated`），并在 `design/m2b-gate2-effort.md` 记补登依据（会话时间戳 + 产物 mtime），**不伪造 measured** |

### 6.2 R2 · 单次 `--slow` 全量 + 覆盖率硬断言

| 项 | 做法 | 落点 |
|:--|:--|:--|
| 1 | `g1-driver.py` 增 `--strict`（**默认开**）：逐节点要求 `node_spec.status=='configured'` 且 `len(criteria)>0` 且 `fail==0` 且 `not_run==0` 且 `skipped==0`；任一不满足 → 记 `coverage_gaps[]`，`rc=3` | `tools/gate/g1/g1-driver.py` |
| 2 | 增 `--run-root`（默认 `m2b-gate1`）与 `--run-id`（`G2-` 前缀），消除 N-2 | 同上 |
| 3 | 节点集改为**数据驱动**：`--nodes` 显式列表，或从 `state.yaml` 的 `phase_steps[mandatory=true]` 取（取到的节点若无 spec 则按 strict 判 `coverage_gap`），消除 N-1/N-3 | 同上 |
| 4 | judge 时序：软断言仍在节点完成时产出（`04/step-1-task-list`、`05/step-4-output`），**最终 `--slow` 全量必须在两份 judge JSON 落盘之后执行**；缺文件即 `skipped` → strict 直接 rc=3，不允许拼接 | 运行步骤 §8.2 第 12 步 |
| 5 | 报告 `summary` 增字段：`assert_tiers:['fast','slow']`、`coverage_gaps`、`slow_pass`、`slow_not_run`、`slow_skipped` | 同上 |

> 关键点：只加「跑一次 `--slow`」不解决残留 2 —— `_check_judge_json` 缺文件返回 `skipped`、`_evaluate_criteria` 未启用 tier 返回 `not_run`，两者都不进 `failed`。**必须同时收紧 `ok` 判定**，否则「一次全量」仍是可伪造的通过。

### 6.3 R3 · checkpoint 项目化与恢复演练

现状（实测）：`checkpoints/02-04-step-3-team-code/manifest.json` 只有 `state_sha256` / `active_sha256` / `changed_files` / `diff_lines`，**无 state 副本**；13 个节点只覆盖 1 个；无 `restore` 通道。

| 项 | 做法 | 落点 |
|:--|:--|:--|
| 1 | 新增 `tools/gate/g2/checkpoint.py`：`snapshot --node <phase>/<step> --iteration <id>` 写 `runs/{iter}/checkpoints/<seq>-<phase>-<step>/{manifest.json, state.yaml.copy, ACTIVE.copy, tasklist.sha256}` | 新建（driver 侧，**不改 `state-apply.py` 核心**，避免 8 项回归连带） |
| 2 | `restore --node <ref> --dry-run`：比对当前 `state.yaml` / `ACTIVE` 的 sha256 与 checkpoint，输出 `changed / unchanged / missing` 三类 + 可还原来源路径（checkpoint 副本 或 `runtime/snapshots/*.bak`）；**缺 `--dry-run` 一律 rc=2 拒绝** | 同上 |
| 3 | driver 在每节点断言前自动 `snapshot`（`--checkpoint` 开关，默认开），使 checkpoint 覆盖 ≥17 个节点 | `g1-driver.py` |
| 4 | 验收：`restore --dry-run` 对 17 个 checkpoint **全部 rc=0**，且回滚演练 1 次（恢复 1 个节点 → `validate-state.py` 通过 → 再前进） | §9 |

> 复用 `state-apply.py` 每次写前落 `runtime/snapshots/*.bak` 的既有能力作为兜底还原源；checkpoint 只补「节点边界」语义。

### 6.4 R4 · 门禁回归抖动

| 项 | 做法 |
|:--|:--|
| 复跑 | §1.4 第 2/3 项各跑 2 次；失败必须落用例号（`--verbose > log`） |
| 判定 | 2 次均绿 ⇒ 维持观察；任一次出现具体用例失败 ⇒ 立 Gate 2 缺陷 `D-1`（P1），修完才继续；**不得以「下次又绿」关闭** |
| 不改 | 不为了「变绿」改夹具或放宽断言 |

### 6.5 R5 · 真链路扩用例（N-4）

| 项 | 做法 |
|:--|:--|
| `api-verify.ps1` | `$Cases` 增 `fieldmap-list-readonly`（`GET` 只读，含 3 条断言：HTTP 200 / 结构字段 / 空结果不报错） |
| `g1-real-link.ps1` | 增 `-Case` 参数并透传给 `api-verify.ps1` |
| node-spec | `05/step-3-5-real-link` 的 `cmd_exit` 加 `-Case {case}`（由样本决定，写进 04 任务清单） |

---

## 7. WBS 与估时（Gate 2 增量）

| WBS | 工作包 | 内容 | P50 |
|:--:|:--|:--|--:|
| 1 | 口径与台账 | 本文件定稿、§3 止损重裁落档、`gate-effort.csv` 建表 + Gate 0/1 补登、roadmap 台账同步 | 0.5 |
| 2 | driver 改造 | `--strict` 覆盖率断言、`--nodes` 数据驱动、`--run-root`、summary 扩字段 | 1.0 |
| 3 | node-spec 5 个 + 2 脚本 | 5 个 YAML + `check-csproj-include.py` + `cs-build.ps1` | 1.5 |
| 4 | checkpoint | `checkpoint.py`（snapshot / restore --dry-run）+ driver 接线 + 17 节点覆盖 + 回滚演练 | 1.0 |
| 5 | 真链路扩用例 | `api-verify` 新 case + `-Case` 透传 + node-spec 参数 | 0.5 |
| 6 | 回归与收口 | 八项复跑 ×2、抖动捕获、四件套（快照/影响声明/改动清单/收口验证）、结果文档 | 0.5 |
| **合计** | | | **5.0（4.0–6.5）** |

> 业务迭代工时（0.8–1.2 人日）单列，**不计入**本表。
> 不承诺 P80；D1-A 给出的单增量上限为 **≤7 人日**，本表 P50 5.0 留 2.0 人日余量。若实测逼近 7 人日仍未跑通闭环，按 §10.1 判定 No-Go，不得追加预算。

---

## 8. 运行步骤（1 次干净 `04→05`）

### 8.1 前置

1. 用户批准本文件 + §12 四项决策；§1.4 八项复跑全绿（各 2 次）。
2. 引擎仓库修改前快照：`runtime/snapshots/2026-12-08-m2b-gate2-pre/` + 变更影响声明（`evolution-safety.md` 四件套）。
3. 0003 新开迭代（01→03 完成），`ACTIVE` 指向它；无 open defect / pending blocker；任务清单未确认。
4. 按 `complexity-scoring.md` §二初始化 04/05 全部节点 `mandatory`；本样本 17 必检、4 N/A（带 reason）。
5. `gate-effort.csv` 就位；WBS1 开工行已写。

### 8.2 04→05

| 步 | 动作 | 通过证据 |
|:--:|:--|:--|
| 1 | `resume --json` → `04/step-1-task-list` | next 正确、只读 |
| 2 | 任务清单（含「新增文件」节）+ 自审 + 交叉审查 | `step-1-task-list` / `1-5` / `1-5x` 完成；judge①落盘 |
| 3 | `04/step-1-6-user-confirm` **STOP**，生成审批摘要，等用户真实批准 | `approval-summary.json` 完整、`scheduled_gate=true` |
| 4 | 用户批准 → `intervention-resolve` → 完成 1-6 | 审批证据完整 |
| 5 | `04/step-3-team-code`：只按冻结口径改/增文件；每节点 checkpoint | 变更集 ⊆ 任务清单；`checkpoints/` 覆盖 |
| 6 | `step-4-csproj` / `step-5-build` / `step-5-6` / `step-6-spec` / `step-7-code-review` | `.csproj` 命中、`msbuild rc=0`、复杂度回填、ADDED 一致、审查记录 |
| 7 | `phase-advance 05`；`step-0-baseline-05` / `step-0-5` | 基线记录、state 自洽、`current_phase=05` |
| 8 | `step-0-6-backend-sql-smoke`（slow） | dll 可加载、端点 200、`reachable=true` |
| 9 | `step-1-generate-cases` / `step-3-execute` | 用例覆盖 AC-1..AC-4；NUnit 全绿 |
| 10 | `step-3-5-real-link`（slow，`-Case fieldmap-list-readonly`） | 8080/6337 起停成功；API 真返数据；**不 dry-run** |
| 11 | `step-4-output`（含 judge②） | 报告齐全、`doc_lint` 0、judge②落盘 |
| 12 | **最终 `g1-driver.py --slow --nodes <17>` 一次全量** | 单份 `G2-FINAL/driver-summary.json`：`ok=true`、`coverage_gaps=[]`、`slow_skipped=0` |
| 13 | `segment-complete` | `result=pass`、`no_repair=true`、`no_rollback=true`、`consecutive_count=2` |

### 8.3 证据清单

- `runtime/metrics/segment-runs.csv`：第 2 行 `pass`，`reset_count=0`。
- `runtime/metrics/interventions.csv`：`scheduled_gate` 1 条；非计划 ≤1 且仅 `clarify`/`risk_accept`。
- `runtime/metrics/activity.jsonl`：driver 每 60 秒心跳（带 `command_id`），长构建期间不断。
- `runtime/metrics/gate-effort.csv`：6 个 WBS 各 1 行（开工/收工回填）。
- `runtime/m2b-gate1/runs/G2-FINAL/`：`asserts/*.json`（21 条中的 17）、`driver-summary.json`、`coverage_gaps=[]`。
- `runs/{iter}/checkpoints/`：≥17 份；`restore --dry-run` 全部 rc=0。
- `runs/{iter}/judge/`：2 份独立 judge JSON。
- 真实 `.codex` state/ACTIVE 前后哈希一致；业务源码变更 ⊆ 任务清单。

---

## 9. 验收判据

| 判据 | 通过条件 |
|:--|:--|
| 闭环次数 | 1 次干净 `04→05`；`segment-runs.csv` 第 2 行 `pass` |
| 连续性 | `consecutive_count=2`、`reset_count=0`；无人工修复、无 `step-reset`、无 engine patch |
| 人工介入 | 非计划 ≤1 且仅 `clarify`/`risk_accept`；`scheduled_gate` 单列 |
| 强制节点 | 17 个 `completed`；4 个 `not_applicable` + reason |
| **证据完整性** | 单份 summary 且 `not_run=0`、`skipped=0`、`coverage_gaps=[]`、`assert_tiers=['fast','slow']` |
| 真链路 | `-Case fieldmap-list-readonly` 真调返回数据；8080/6337 起停成功 |
| 编译 | `.Web.sln` `rc=0`；`check-csproj-include.py` rc=0 |
| 只读 | 05 无保存/启停/切换/造数；真链路仅 GET |
| 边界 | 无 SQL 变更；ADDED 已登记；变更 ⊆ 冻结口径 |
| checkpoint | ≥17 份；`restore --dry-run` 17/17 rc=0；回滚演练 1 次成功 |
| 状态一致 | state / `ACTIVE` / 产物三方一致；真实 `.codex` 未改写 |
| 软断言 | 2 份独立 judge JSON；`critical` 阻断 |
| 回归 | §1.4 八项全绿（gate 各 2 次） |
| 人日 | `gate-effort.csv` 无缺失行；`estimated` 占比 ≤25%；按 §3 重裁后的上限未越 |
| blocker | `blockers[]` 空 |

> 通过 ≠「跑起来了」：必须 **单次进程内** 完成 fast 全量 + 5 条 slow（build / backend-smoke / real-link / 2 judge 校验），且 strict 覆盖率断言无缺口。修复后的重跑不得计为同一次。

---

## 10. 止损与回退

### 10.1 立即 STOP

| 触发 | 动作 |
|:--|:--|
| §3 重裁后的预算上限到点仍无干净通过 | Gate 2 No-Go，停止 M2b |
| 8080/6337 起停或健康探测失败 | 写 `host-failure.json`；该次不得计 pass |
| `coverage_gaps` 非空且非「本轮未配 spec」的预期项 | 判定证据不足，STOP 并补 spec |
| judge 文件缺失却仍出 `ok=true` | 判定 strict 未生效，STOP（不得手工改 summary） |
| state 写锁残留 / 锁持有者不可识别 | STOP |
| 真实 `.codex` state/ACTIVE 被改写 | 判定状态污染，STOP |
| checkpoint 缺副本 / `restore --dry-run` rc≠0 | 判定不可恢复，STOP |
| 1-6 未获批准却继续 | 判定 gate 失效，STOP |
| 业务越界（DDL/DML、前端改动、写库、超冻结口径） | 判定越界，STOP |
| 同一候选连续 2 次闭环失败 | Gate 2 No-Go |

### 10.2 回退顺序

1. 关闭 driver 新增开关（`--strict` 可回退为告警模式），停止产生新证据。
2. 从 `runtime/snapshots/2026-12-08-m2b-gate2-pre/` 恢复引擎文件；node-spec 保持惰性数据。
3. 从 checkpoint / `runtime/snapshots/*.bak` 恢复 state/ACTIVE；不依赖 git（0003 非 git）。
4. 只停由本次启动的 8080；6337 系统进程不动。
5. 写停止报告；不 commit、不 push、不进入 M2b 全量。
6. 按 `evolution-safety.md` 收口四件套。

---

## 11. Go / No-Go

| 结论 | 条件 |
|:--|:--|
| **Go** | 1 次干净 `04→05`；17 必检 + 4 N/A；单次 `--slow` 全量且 strict 无缺口；checkpoint 可恢复；只读无写库；无越界；回归全绿；人日按重裁口径未越；用户确认 |
| **No-Go** | 任一红线/止损命中；预算到点；证据靠拼接或依赖 `skipped`；checkpoint 不可恢复；无法证明无污染 |
| Go 后动作 | 进入 Gate 3 立项评估（第 3 个真实迭代）；`consecutive_count=2`，仍**不**启动 M2b 全量 |
| No-Go 后动作 | 回退 skill 工作方式；保留证据；不启动 M3/M4 |

---

## 12. 已确认口径（2026-12-08）

| # | 事项 | 结论 |
|:--:|:--|:--|
| 1 | 预算止损口径 | **D1-A 双口径**：实测累计 ≤25 人日（缺失记 `estimated`，占比 ≤25%）+ Gate 2 增量 ≤7 人日 |
| 2 | 样本 | **A · REQ-004-B 只读切片**（DTO + 校验 Mgr + 2 只读 API + csproj + NUnit）；写面 7 API 另立 REQ-004-B2 |
| 3 | 证据根命名 | **沿用** `runtime/m2b-gate1/`，run_id 用 `G2-`；不逐 spec 改 `m2b-gate2` |
| 4 | checkpoint 落点 | **driver 侧** `tools/gate/g2/checkpoint.py`，不改 `state-apply.py` 核心 |
| 5 | 驱动方式 | 单次 `g1-driver.py --slow` 全量出单份 summary，且 `--strict` 覆盖率断言默认开（§6.2） |
| 6 | 门禁回归 | 八项各跑 2 次；失败须落用例号，不得以「下次又绿」关闭（§6.4） |

> 本表为 Gate 2 唯一冻结口径；正文与本节冲突时，以本节为准（同 Gate 1 §12 惯例）。

---

## 13. 下一步

1. ~~用户拍板 §12 四项~~ **已完成（2026-12-08）**：D1-A 双口径 / 样本 A / 证据根沿用 / checkpoint 落 driver 侧；本文件已冻结。
2. §1.4 八项复跑（gate 各 2 次）+ 引擎仓库修改前快照 `runtime/snapshots/2026-12-08-m2b-gate2-pre/` + 变更影响声明（四件套）。
3. 按 §7 WBS 1→6 实施；每个 WBS 开工/收工即回填 `gate-effort.csv`（WBS1 先建表）。
4. 在 0003 新开样本迭代至 03（01 期同步登记 REQ-004-B2 并收窄 REQ-004-B 范围），按 §8 执行 1 次干净 `04→05`。
5. 出 `design/m2b-gate2-result-YYYY-MM-DD.md`；**Gate 2 通过也不启动 M2b 全量**（下一步只是 Gate 3 立项评估）。
6. 引擎侧改动（driver `--strict`/`--run-root`/`--nodes`、`checkpoint.py`、5 个 node-spec、`check-csproj-include.py`、`cs-build.ps1`、`api-verify` 新 case）随结果一并提交入库。
