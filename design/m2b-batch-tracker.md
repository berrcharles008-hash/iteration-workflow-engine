# M2b 剩余批次进度台账

> 状态：**唯一进度台账**（2026-12-11 建立）
> 上游：`design/engine-evolution-roadmap.md` §5 M2b「剩余批次与决策」、§9.3 v2.4 拍板
> 权威分工：工具项细状态以项目侧 `runtime/TOOLING-TODO.md` 为准；批次级进度以本表为准；设计决策以 roadmap §9.3 为准。
> 更新规则：每完成一项，改「状态」+ 贴「证据」；状态枚举 = 未开工 / 进行中 / 完成 / 阻塞 / 取消。
> 不含：M3/M4（研究假设，不排期）、06 上线自动化（明确不做）。

## 批次总览

| 批次 | 名称 | 依赖 | 估算（草案） | 状态 |
|:--|:--|:--|:--|:--|
| 1 | 工具债清算 | 无 | 2–3 人日 | **完成**（2026-12-11） |
| 2 | Gate 4 SQL 面 | 批次 1 | 4–6 人日 | **完成（conditionally-go，2026-12-11）**：2.1/2.2/2.3/2.4 全落地；SQL 面首次真跑全 pass，但因窗口内修慢命令白名单记 `engine_patch=true` |
| 3 | 全量裁定 + 估时 + 批准 | 批次 2 | 0.5–1 人日 | **完成**（2026-12-11）：Q1–Q6 已批准；范围 = A（04→05）；增量预算 12 人日 P50（推荐包 10.0 / P80 13.5） |
| 4 | 最小 headless driver | 批次 3 裁定 | 9–12 人日（P50 9.0 / P80 12.0，已重估） | **完成（2026-12-13）**：4.1–4.5 全达成；4.5 以干净样本 `2026-12-13-002` 取得 `engine_patch=false` / `reset_count=0` 的一次 `04→05` 通跑（`SR-G5-2026-12-13-002-1`）；12-12 失败与方案 B 手工补码留痕见 `design/m2b-batch4-result-2026-12-12.md` |

## 批次 1：工具债清算

| # | 事项 | 完成判据 | 证据 | 状态 |
|:--|:--|:--|:--|:--|
| 1.1 | `#105` N/A 节点跳过 slow（spec/state 感知 `not_applicable`） | 零前端样本不再真跑 `npm run build`；`dist/` 无新写 | `TOOLING-TODO #105` closed · `run-state-tests` **T65 PASS** · driver 夹具 `B1-NA2`：`ok=true gaps=0 na=2 slow_na=1`（slow 未执行） | 完成 |
| 1.2 | `#104①` checkpoint 路径口径统一（`checkpoint.py` 与 node-spec 引用一致） | 直跑 checkpoint 不再手工镜像目录 | `TOOLING-TODO #104` ① closed · 直跑 `checkpoint.py snapshot`（无 `--run-id`）落 `checkpoints/04-step-3-team-code/` ⇒ `ec-checkpoint=pass` / `ec-checkpoint-node=pass`（改前为 `02-04-…` 永不命中） | 完成 |
| 1.3 | `#104②` 未纳管新增文件假绿 | `added_files>0` 且 `changed_files` 不含 ⇒ driver 记 GAP | `TOOLING-TODO #104` ② closed · 0003 实测 `untracked_files=18`（代码 3 = 2 `.cs` + 1 `.sql`；噪声 0）· legacy manifest ⇒ gap `change-set-added-not-changed`；新 manifest ⇒ gap `change-set-untracked-code`（`doc/readme.md` 不计） | 完成 |
| 1.4 | `#110` `append-steps` 校验 `id`/`mandatory` 对照 `phase-steps.md` | 错误 id 或 mandatory 落盘即拒绝 | `TOOLING-TODO #110` closed · **T61**（未知 id 零写入）/ **T62**（mandatory 不符提示正确值）/ **T63**（`-NN` 后缀放行）/ **T64**（跨阶段 id 提示所属阶段）全 PASS | 完成 |
| 1.5 | 证据层口径入 Gate 模板 | 模板含 `True/true`、行首锚点、章节名预清单 | 本文件 **附录 A（A1–A7）** | 完成 |
| 1.6 | 回归 | `run-gate-tests.mjs` + `run-state-tests.py` 全绿（gate 各 2 次） | `state`：引擎 **106/107**（唯一红 T20c = 既有，改前基线 101/102 同红）· `gate`：CodeBuddy **110/110** ×2、Codex **134/134** ×2 · `validate-node-spec` **19/0** · 实例侧 `.codebuddy` **116/116** · A6 **4 项既有**（union-mode，见下） | 完成 |

**批次完成判据**：1.1–1.6 全完成，且无新增 open 工具项。

**1.6 遗留（不阻断批次 1，需单独立项）**：`audit-engine.py --src` 后 A6 = **4 项**，全部是
2026-12-10「sync-runtime 并集模式」特性（实例侧已上线、引擎仓库未回流）：`engine/startup/startup-protocol.md` ·
`engine/state/state-protocol.md` · `scripts/run-state-tests.py` · `scripts/sync-runtime.py`。
本批已把 `scripts/state-apply.py` 的 A6 差异清零；这 4 项属另一特性回流，不纳入批次 1（改动面超出 1.1–1.6）。

**裁定 A（2026-12-11 用户拍板）**：**接受 A6=4 水位**，登记为 Gate 4 立项前的独立小任务
（估 0.5–1 人日：搬 `sync-runtime.py` 并集实现 + `startup-protocol.md` / `state-protocol.md` 两处文档 +
实例侧 T52–T60 用例，改完跑双套回归到 A6=0）。台账登记 = 项目侧 `runtime/TOOLING-TODO.md` **#111**（open）。
⇒ 批次 2 可**并行准备**（SQL node-spec 与任务书不依赖该项），但 Gate 4 **首次 clean 跑**前应把 #111 关闭。
★ **2026-12-11 已关闭**：4 文件回流引擎仓库（`scripts/sync-runtime.py` 并集实现 / `engine/startup/startup-protocol.md` / `engine/state/state-protocol.md` / `scripts/run-state-tests.py` T52–T60），`audit-engine.py --src` **A6 = 0**。

## 批次 2：Gate 4 SQL 面

| # | 事项 | 完成判据 | 证据 | 状态 |
|:--|:--|:--|:--|:--|
| 2.1 | 3 个 SQL node-spec：`04/step-0-sql-gen`、`-sql-review`、`-sql-exec` | `validate-node-spec.py` PASS | **完成（2026-12-11）**：`validate-node-spec.py` = **22 文件 / 0 error**（改前 19 + 3；开工单写 23，与实测差 1，以实测为准）· 每节点 1 fast + 1 slow（sql-gen 3 判据 / review 3 / exec 4）· 配套新增 `scripts/check-sql-scripts.py`（gen/review/exec 三模式；正例 3/3 rc=0，反例：DML 无幂等 rc=1、全表 DELETE rc=1、未回滚 `rows_after` 偏移 rc=1）· sql-exec 为「执行段 + 回滚段 + 幂等段」三段配对（非只判 rc=0） | `engine/flow/node-spec/04/` |
| 2.2 | Gate 4 任务书（样本 `2026-12-08-004-同步日志后端SQL面`、红线 S-1..S-4、20 必检 / 1 N/A） | 任务书批准并冻结 | **完成（2026-12-11）**：`design/m2b-gate4-brief.md`（20 必检 / 1 N/A 逐节点表、S-1..S-4 逐条定义、证据层口径引附录 A、STOP 与回滚点、WBS 双行制）。**用户已批准 Q1–Q5（IDE，2026-12-11），文件已置「已批准冻结」**；样本审批摘要见 `runtime/m2b-gate1/runs/2026-12-08-004-…/approval-summary.json` | `design/m2b-gate4-brief.md` |
| 2.3 | 样本迭代一次干净 `04→05` | `segment-runs.csv` 新行 `pass`、`engine_patch=false`、`reset_count=0` | **完成（2026-12-11，conditionally）**：`G4-FINAL` 20 节点 / 64 判据 / 0 fail / 0 skipped / 0 not_run、`gaps=0`、`ok=true`；`SR-G4-2026-12-08-004-1` = pass / **engine_patch=true**（D-1 白名单）/ reset=0 ⇒ 不计 clean，`consecutive_count` 保持 3 | `design/m2b-gate4-result-2026-12-11.md` |
| 2.4 | SQL 面 clean 达成，SQL 覆盖闭环 | SQL 节点全 `completed`，N/A 带 reason | **完成（2026-12-11）**：gen/review/exec 三节点 fast+slow **全部实际执行**（`slow_skipped=0`）；三段配对 executed=1 / restored=true / rerun_rc=0；唯一 N/A = 前端构建（带 reason）。**「clean」按严格口径未达成**（窗口内 engine patch），SQL 覆盖本身已闭环 | 同上 |

**批次完成判据**：2.1–2.4 全完成，SQL 面无未验缺口。

## 批次 3：全量裁定 + 估时 + 批准

| # | 事项 | 完成判据 | 证据 | 状态 |
|:--|:--|:--|:--|:--|
| 3.1 | 范围裁定落定（04→05 单区段；06/07 边界确认） | 决策记录 | **完成（2026-12-11）**：A 采纳（B/C 逐项列功能损失/风险/回滚成本 + F-1..F-3 失败自检）；`design/m2b-full-scope-decision-2026-12-11.md` §2 · 用户裁决 Q1=A | 完成 |
| 3.2 | 全量估时（按现有 node-spec/driver 基线重估，不复用 12-03 草案数字） | 估时表 + 依据 | **完成（2026-12-11）**：W-1..W-8 双行制；批次 4 重估 P50 9.0 / P80 12.0（草案 8–14）；已花 41.08 重算区间 30.08–44.08；推荐包 P50 10.0 / P80 13.5 | 完成 |
| 3.3 | 用户批准 M2b 全量 | 批准记录 | **完成（2026-12-11T16:19）**：IDE 四问拍板，Q1–Q6 全按建议；QQ `ask.js #1` 已登记（HTTP 200）但用户端未收到 ⇒ IDE 兜底；留痕见决策文档 §8 | 完成 |

**批次完成判据**：3.1–3.3 全完成，全量进入批准态。**⇒ 已达成（2026-12-11）**。

## 批次 4：最小 headless driver

| # | 事项 | 完成判据 | 证据 | 状态 |
|:--|:--|:--|:--|:--|
| 4.1 | driver 骨架：`resume` → pack → worker → assert → `step-complete` → checkpoint → next | 单区段自动推进 | **达成（2026-12-12）**：`tools/gate/g4/g4-driver.py`（HEAD `c8199a9`）；夹具 `T5/T14` 走通 assert→step-complete→checkpoint→node_done；`events.jsonl` 覆盖 run_start/node_assert/node_start/worker_done/node_skip/step_complete/checkpoint/node_done/stop/phase_advance/segment_complete/approval_recorded/judge_done | 达成 |
| 4.2 | 人审点 STOP + 审批摘要 | `04/step-1-6` 自动 STOP，摘要字段完整 | **达成（2026-12-12）**：`runs/T1-dry/approval-summary.json`（A6 20 必填 + `decided_at/by/quote`）、`intervention-request.json`、`approval-summary.md`；`--approve-by/--approve-quote` 建档（不代填） | 达成 |
| 4.3 | 独立 judge 上下文机制化 | judge 独立 spawn，仅收 pack/rubric，输出 JSON | **达成（2026-12-12）**：`runs/T12-judge/judge/05-step-3-execute.json` = `class=ok` / `verdict=fail,score=67`；judge cwd 隔离 + 入参只拷 pack/rubric | 达成 |
| 4.4 | `resume --from` 断点续跑 | 中断后从任意 node 续跑成功 | **达成（2026-12-12）**：`runs/T4-resume`（越过人审点）、`runs/T5-from`（`--from 05/step-3-execute` 起跑） | 达成 |
| 4.5 | 无人值守验证 | 1 次 `04→05` 人工介入仅 `scheduled_gate` | **达成（clean，2026-12-13）**：干净样本 `2026-12-13-002-同步执行框架L2文档`，`runs/G4-2026-12-13-10{1,2,3}` 走完 04→05；人工介入仅 1 次 `04/step-1-6`，worker 26.9–47.7 s/节点（原 22.5 min）、judge 模型不同四凭证齐；**窗口内引擎零改动**（HEAD `4d44d83`）⇒ `engine_patch=false`、`reset_count=0`；缺口仅 slow 层未启用。前序 `2026-12-13-001` 为 conditionally（6 次引擎改动）`SR-G5-2026-12-13-001-1`，本行以其后的干净复跑为准 | 达成 |

**批次完成判据**：4.1–4.5 全完成，且 1 次无人值守跑通。**当前 4.1–4.5 全完成，且 2026-12-13 以干净样本取得 `engine_patch=false` 的 1 次 04→05 通跑 ⇒ 批次达完成判据。**
**证伪条件**：`session-hub/runner.js` 无法非交互稳定跑子 Agent ⇒ 退回「人机协作 + 断言编排」，批次 4 取消。
> 2026-12-12 实测补充：runner 通道**未证伪**（spike 6/6）；不达标的是**生产层契约**——默认模型在业务节点上
> 输出工具轨迹而非 JSON、单节点 21 min 未收敛。处置见 `design/m2b-batch4-result-2026-12-12.md` §五 A/B/C。

## 变更记录

| 日期 | 事件 |
|:--|:--|
| 2026-12-11 | 建立台账；批次 1–4 登记，状态均为未开工/未立项 |
| 2026-12-11 | 批次 1（1.1–1.5）落地 + 附录 A；1.6 回归进行中（详见各行证据） |
| 2026-12-11 | `#111` union-mode 回流完成（A6 **4 → 0**）；批次 2 开工，2.1（3 个 SQL node-spec + 校验器）/ 2.2（Gate 4 任务书草案）完成；2.3/2.4 仍未立项 |
| 2026-12-11 | **批次 2 收口**：2.3（样本 `2026-12-08-004` 一次 `04→05`，`G4-FINAL` 20 节点 / 64 判据 / gaps=0）+ 2.4（SQL 三节点全 completed、三段配对）完成，结果 **conditionally-go**——窗口内修 `SLOW_CMD_PREFIX`（加 python，`0b0dd51`）⇒ `engine_patch=true`；结果文档 `design/m2b-gate4-result-2026-12-11.md`；`SR-G4-2026-12-08-004-1` 入 `segment-runs.csv` |
| 2026-12-11 | **批次 3 收口**：3.1 范围（Q1=A）+ 3.2 估时（批次 4 重估 P50 9.0 / P80 12.0；推荐包 10.0 / 13.5；已花 41.08 重算 30.08–44.08）+ 3.3 批准（IDE 16:19，Q1–Q6 全按建议）；决策文档 `design/m2b-full-scope-decision-2026-12-11.md`；批次 4 转「已批准、未开工」 |
| 2026-12-12 | **批次 4 部分收口**：P0 spike 可行（6/6，`tools/gate/g4-spike`）；4.1–4.4 落地并夹具验证（`tools/gate/g4/g4-driver.py`，含 STOP/审批摘要/独立 judge/`--from`）；4.5 **未达成**——真跑停在首个业务节点（worker 1270s 输出非 JSON、零产物）⇒ 记 `engine_patch=true`（窗内 2 次工具修复）、`current_streak` 归零；结果文档 `design/m2b-batch4-result-2026-12-12.md`，下一步 A/B/C 待拍板 |
| 2026-12-12（补） | **门后 04 方案 B 补 Exit**：B-1 定级为环境/模型层缺陷（非引擎缺陷，spike 6/6 已证通道可用）；停派 worker，Agent 手工补码 11/11 文件（10 清单 + 1 必需 MPA 入口 ts），`npm run build` rc=0、`tsc --noEmit` 0 错误、`step-1-6`/`step-3-team-code`/`step-7-code-review` 已推进（state v44）；4.5 维持「未达成」（手工补码不构成无人值守证据）。新增认知：MPA 入口 = html + `src/entry/cis/*.ts` 成对，否则页面不进打包（`build/webpack.entry.js:27`） |
| 2026-12-12（补 2） | **B-1 判据硬化（方案 B′ 前半）**：查实 team-code 的 3 条判据只验 manifest（且 manifest 的 `change_set=svn` 取自整个工作副本），叠加 `worker_prompt`「只准写 1 个文件」⇒ 写一份 manifest 即可全过 = CR-1 假绿根因。新增 `scripts/check-added-files.py`（按任务清单 ADDED 行逐个 `file_exists`，基准目录自动探测）+ 白名单 + node-spec 增 `ec-added-files` 判据（3→4）。自测：正向 rc=0、负向 rc=1、部署面 4 判据全 pass；回归 115/116（T20c 既有）。**真跑未做**：本迭代 11 文件已由手工补码落地，重跑要么假绿要么覆盖已交付实现 ⇒ 4.5 须在干净样本上验 |
| 2026-12-12（补 3） | **B-1 关闭（选项 2）**：用户拍板不在本迭代补真跑——判据硬化已生效，4.5 改为**下个真实迭代自然取证**（每次 `step-3-team-code` 都会执行 `ec-added-files`，无需专门造样本）；4.5 维持「未达成」不改判；`blocker-rm B-1`（state v44→v45）。遗留判据：若下个迭代该判据在 worker 模式下失败 ⇒ 证明单文件约束无法承载多文件节点，直接转方案 B（拆节点） |
| 2026-12-13（补验） | **ec-soft-judge 真跑补验**：对 2026-12-13-002 已归档样本只读补跑（assert_scope=R-control，未改 state）；04/step-1-task-list 与 05/step-4-output 均 pass；judge=group/glm-5.3[1m] ≠ worker、四凭证齐；engine_patch=true（g4-driver 186 行，diff 见 runtime/m2b-b4/runs/G4-SOFTJUDGE-2026-12-13-002/engine-patch.diff）；独立补验，不参与 consecutive_count/current_streak。**无需四侧回流**：g4 不在部署面（`sync-skills.ps1` 同步项不含 `tools/gate`，0003 项目 skill 亦无 `tools/` 副本）⇒ 只在本仓库提交 |

---

## 附录 A：Gate 证据层口径预清单

> 用途：批次 2（Gate 4 SQL 面）写任务书/判据时**直接抄**，避免重复踩「证据层假红/假绿」。
> 每条都带实证来源（编号 = 项目侧 `runtime/TOOLING-TODO.md` 或引擎侧 `design/` 文档）。

### A1 布尔大小写（True / true）

| 规则 | 说明 | 来源 |
|:--|:--|:--|
| PowerShell 打印 `True`/`False`，JSON/state 是 `true`/`false` | 任何用 PowerShell 正则解析 Python/JSON 输出的地方**必须** `RegexOptions.IgnoreCase` + `ToLowerInvariant()`；否则恒不匹配并静默回退默认值 | `#103`（`g1-real-link.ps1` 把 `all_steps_pass=True` 读成不匹配 ⇒ `restored=false` 假红） |
| node-spec 断言一律写小写 | `check-evidence.py --require key=true`；`yaml_field.equals` 也是字符串比较（写 `"0"`） | `scripts/check-evidence.py` `norm()` |
| 证据 JSON 自己写布尔时用 `[bool]` 真值 | `ConvertTo-Json` 输出小写；不要手工拼 `"True"` 字符串 | `tools/gate/g0/g0-driver.ps1` |

### A2 行首锚点

| 规则 | 说明 | 来源 |
|:--|:--|:--|
| `has_headings` = `line.strip().startswith(needle)` | 章节名/标记必须**行首**（允许缩进）；正文中提到同名文字不算命中 | `scripts/state-apply.py:_heading_found()` |
| 不要用 Markdown 装饰变体 | `**结论摘要**` / `结论摘要：` / 行内 `` `## 结论摘要` `` 都不命中 `## 结论摘要` | 同上 |
| `mode: any` 只要求任一 heading 命中 | 多锚点想全要 ⇒ `mode: all`（缺省） | `engine/flow/node-spec/` |

### A3 章节名（doc_lint）

| 规则 | 判据 | 来源 |
|:--|:--|:--|
| D7 迭代 ID 元信息 | 文档**前 12 行**必须含「迭代 ID」（或「迭代ID」） | `scripts/doc_lint.py` `META_HEAD_LINES = 12` |
| D8 结论摘要 | 正文**前 60 行**内必须有 `## 结论摘要` 小节 | 同上 `SUMMARY_HEAD_LINES = 60` |
| D1 / D2 版式 | 单元格 > 200 字符 / 单行 > 300 字符 = ERROR | 同上 |
| 只对迭代文档生效 | 引擎说明文件/示例文件不适用 D3/D7/D8 | 同上 `_is_iteration_doc()` |

### A4 迭代 ID 与 D7

| 规则 | 说明 |
|:--|:--|
| 迭代目录名 = `YYYY-MM-DD-NNN-中文名`，与 state `iteration_id` 一致 | `validate-artifacts.py` 按目录名定位产物 |
| 证据路径里的 `{iteration_id}` 与 run-id 同值 | 批次 1 后 `checkpoint.py` / `g1-driver.py` 的**缺省 run-id = 迭代 ID**（#104①）；要留多次运行历史才显式 `--run-id` |
| 04 文档头必须带迭代 ID | 否则 `doc_lint` D7 直接 ERROR，`04/step-3-team-code` 的 `cmd_zero` 判据必红 |

### A5 结论摘要与 D8

| 规则 | 说明 |
|:--|:--|
| 每个迭代文档首 60 行内必须有 `## 结论摘要` | 缺即 D8 ERROR |
| 结论摘要要可判定 | 写明「通过 / 不通过 / 降级」+ 关键数字（节点数、判据数、失败数），便于 07 回读 |
| 证据文件（JSON/日志）不适用 D7/D8 | 只对 `.md` 迭代文档生效 |

### A6 approval-summary 标准产出

| 项 | 口径 |
|:--|:--|
| 路径 | `<skill>/runtime/<run-root>/runs/<run-id>/approval-summary.json`（同名 `.md` 为人读版） |
| 触发 | `04/step-1-6-user-confirm`（scheduled gate）STOP 时产出；`intervention-request` 先落 `intervention-request.json` |
| 必填字段 | `run_id` / `iteration_id` / `segment_id` / `stop_reason` / `steps_completed[]` / `steps_failed[]` / `steps_pending[]` / `hard_assertions{}` / `soft_assertions` / `task_summary{}` / `dependency_summary` / `added_files` / `mandatory_check` / `open_questions[]` / `risks[]` / `recommendation` / `rollback_point` / `checkpoint_path` / `evidence_paths[]` / `approval_mark` |
| 硬判据 | `04/step-1-6-user-confirm` 只硬校验 `/decided_at`（真实批准留痕）——`approval_mark=测试代填` 不得当作真实批准 |
| 强度补丁 | `json_has` 只判键存在（#97）⇒ 取值断言用 `check-evidence.py --require key=value` |

### A7 证据落点与路径基准（补充）

| 规则 | 说明 | 来源 |
|:--|:--|:--|
| node-spec 的 `path` / `artifact` 按**项目根**解析 | skill 侧 runtime 必须写 `{engine}/runtime/...`，不能写裸 `runtime/...` | `#96` |
| 证据层判据优先级 | `file_exists` < `has_headings`/`json_has` < `check-evidence`（取值）< `cmd_exit`（slow，真跑） | `engine/flow/node-spec/` |
| N/A 节点 | state 步骤 `not_applicable` ⇒ 判据全 `not_applicable` + `n/a(reason)`，slow **不执行**；driver 记 `na_nodes[]` 不记缺口 | 批次 1 · `#105` |
| 变更集可信度 | checkpoint manifest 的 `untracked_files` 含代码后缀 ⇒ `change-set-untracked-code` 缺口（未 `svn add` 的新 .cs 不可见 = 假绿） | 批次 1 · `#104②` |

| 2026-12-13 | **4.5 复验（方案 A）**：换 worker 模型（group/deepseek-v4.1-flash）把单节点从 22.5 min 压到 29–66 s；工具黑名单补 `PowerShell`；样本 `2026-12-13-001` 走完 04→05，人工介入仅 1 次 `04/step-1-6`；窗口内 6 次引擎改动 + 3 次 reset + 1 次 state 回滚 ⇒ 记 conditionally，不计 clean |
| 2026-12-13（补） | **4.5 干净复跑达成**：新样本 `2026-12-13-002`，冻结 HEAD `4d44d83`，04→05 全自动、人工介入仅 `04/step-1-6`、`engine_patch=false`/`reset_count=0`；`SR-G5-2026-12-13-002-1`。披露：driver 无 `complexity_actual` 回填能力（该节点需预置后续跑） |
| 2026-12-13（补 2） | `complexity_actual` 回填能力补齐（`d4d25fc`）：worker 按 complexity-scoring 判定、driver 校验后经 state-apply 落盘；夹具 `T-COMPLEXITY` 通过。另完成 `.codex` 窄口径对齐（6 脚本 + node-spec，state 回归 110/111→116/116、node-spec 22/0、门禁 134/134）；`.claude`/`.agents` 留给 `2026-12-10-003-引擎副本对齐` 收口 |
| 2026-12-14 | **状态同步（非行为变更）**：总览表批次 4 由「部分完成（2026-12-12）」改为「完成（2026-12-13）」，与 §批次 4 完成判据行对齐；证据不变（`SR-G5-2026-12-13-002-1`，`engine_patch=false` / `reset_count=0`） |
| 2026-12-14 | **介入计量接线（迭代 `2026-12-14-003`）**：`tools/gate/g4/g4-driver.py` 增 `emit_intervention_request` / `emit_intervention_resolve` / `Heartbeat`（STOP、批准、长任务三钩子，全 fail-open）；隔离夹具 17/17 PASS；`interventions.csv` 由手工 2 行转为每次区段自动落账 |
