# M2b「可脱手」立项评估（草案 v0.1）

> 状态：**draft / 未立项**
> 日期：2026-12-03
> 范围：仅评估 **04→05** 区段；不实施 M2b、不改 04/05 步骤语义、不做 06 上线自动化、不做 M3/M4。
> 结论：**有条件 Go**。建议先批 Gate 0（6–8 人日），验证 04→05 的 driver + checkpoint + 前端 node + API node 闭环；通过后再批全量。
> 路径：引擎仓库 `D:/sj-skills/iteration-workflow-engine`；本文为评估草案，不是立项书。

## 0. 复核边界

已核对：

- 引擎仓库 `main...origin/main`，HEAD `6d6f381`。
- `engine/flow/node-spec/` 仅有 `03/step-2-output.yaml` 一个定义。
- `scripts/state-apply.py` 的 `resume --assert` 仅支持 `fast`，`--slow` 被显式拒绝。
- 04/05 步骤表、mandatory 表、实际 state 样本存在三套口径。
- M1、M2a 结论及交接基线。

未重跑：

- `audit-engine.py`、`run-state-tests.py`、`run-gate-tests.mjs` 等会写临时目录/快照的全量回归。
- 审计 `ERR 0 / WARN 75 / OK 19`、state `83/83`、gate `127/127`、template `PASSED（2 warn）`、memory_quota `PASS` 沿用交接记录。

证据限制：

- M1：baseline n=1，pilot n=3；净收益为正但幅度小。
- M2a：1 条只读 API 用例，3/3 通过，中位 1039 ms；baseline 600 s 为重建值，不是本次现场重跑。
- M1/M2a 均不构成「04→05 已可脱手」的证据；M2b 仍是可行性试验，不是收益承诺。

## 1. 结论摘要

| 项 | 结论 |
|:--|:--|
| 是否值得做 | 值得做有限试点，不值得直接全量投入 |
| 建议 | **有条件 Go** |
| 首选区段 | **04→05** |
| 首轮验收 | 3 个不同前端/页面迭代，2🟢+1🟡，无后端/SQL/DB 变更 |
| 预算 | P50 **57–68 人日**；P80 **84–104 人日**；硬上限 **110 人日** |
| 启动方式 | 先批 Gate 0（6–8 人日），不直接批全量 |
| 停止线 | 累计 70 人日仍无 3/3；或 110 人日硬上限 |

## 2. 范围冻结

| 项 | 决定 |
|:--|:--|
| 评估区段 | 仅 **04→05** |
| 首轮样本 | 3 个不同前端/页面迭代，2🟢+1🟡 |
| 首轮排除 | 后端、SQL、DB 变更；🔴；ADDED 文件；写库用例 |
| 不做 | 06 上线自动化、M3/M4、01/02/03 改造、七阶段结构改造 |
| 不改 | 04/05 步骤语义、门禁规则、`.codex` state-apply 的 Codex 守卫 |
| 不迁移 | 不批量迁移历史 state |
| node-spec | 只新增定义与校验，不内联到 `phase_steps[]` |
| 本轮动作 | 只落评估草案；是否立项另行决定 |

## 3. 区段选择：04→05

| 维度 | 01→03 | 04→05 | 判断 |
|:--|:--|:--|:--|
| mandatory node 数 | 约 21 | 约 21 | 接近 |
| 现有 node-spec | 已有 1 个 | 0 个 | 01→03 略优 |
| 区段内硬人审点 | 4 个用户确认 | 1 个 `step-1-6` | 04→05 明显优 |
| 产物可机检性 | 文档、取舍为主 | 清单、代码、构建、测试、API | 04→05 优 |
| M2a 复用 | 无 | 直接复用 | 04→05 优 |
| 失败爆炸半径 | 主要写文档 | 改代码、构建、测试库 | 01→03 优 |

结论：01→03 更安全，但 4 个人审点使「人工介入 ≤1」几乎不可达；M2b 验证的是「可脱手」，因此先做 04→05。

## 4. 现状与缺口

### 4.1 mandatory 唯一源

`mandatory` 只回答「这一步是否必须结清」，不回答「本轮是否适用、是否已做、是否通过」。

| 值 | 含义 | 门禁行为 |
|:--|:--|:--|
| `true` | 必须处理：完成、明确 N/A、或用户显式跳过 | `pending` 时阻断 |
| `false` | 可选 | `pending` 时提示，但不阻断 |

当前有三套口径：

- `phase-steps.md` 的「强制」列。
- `complexity-scoring.md` §二，文档声明其为唯一权威源，且「未登记默认 true」。
- 实际 `state.yaml` 的 `mandatory` 布尔值。

代表样本 `2026-12-01-004` 把 `step-0-sql-gen`、`step-1-5x-cross-review`、`step-3-team-code`、`step-4-csproj`、`step-6-spec`、`step-0-6-backend-sql-smoke` 写成了 `mandatory:false`。这些可能是「本轮不适用」，但正确表达应是：`mandatory:true` + `status:not_applicable` + `reason`。

冻结规则：

| 规则 | 内容 |
|:--|:--|
| 唯一源 | `complexity-scoring.md` §二；`phase-steps.md` 的「强制」列只展示、不判定 |
| 补齐表 | 04/05 全部步骤显式登记；可选步骤登记为 `mandatory=false` |
| 不混用 | `mandatory` 只表示是否必须处理；SQL/前端/ADDED 触发由 `trigger` 决定 |
| 不适用 | 条件不满足时写 `not_applicable` + `reason`，不写 `mandatory:false` |
| 冲突处理 | 验收迭代 state 与表不一致 ⇒ driver STOP，报 `mandatory_conflict` |
| 历史 state | 不批量迁移；只对 M2b 新验收迭代按表初始化 |
| 校验 | 增加 04/05 步骤覆盖检查和「禁止 Agent 改写 mandatory」回归 |

### 4.2 04/05 mandatory 清单

按 `complexity-scoring.md` §二「未登记默认 true」与 `phase-steps.md` 04/05 步骤表，happy-path 为 21 个；条件节点可 `not_applicable`，但不改 `mandatory`。

| # | 04 节点 | 触发 |
|:--:|:--|:--|
| 1 | `step-0-sql-gen` | 有 DDL/DML |
| 2 | `step-0-sql-review` | 上一步完成 |
| 3 | `step-0-sql-exec` | 审查通过 |
| 4 | `step-1-task-list` | 始终 |
| 5 | `step-1-5-review` | 始终 |
| 6 | `step-1-5x-cross-review` | 🟡/🔴 |
| 7 | `step-1-6-user-confirm` | 始终 |
| 8 | `step-3-team-code` | 任务清单确认后 |
| 9 | `step-4-csproj` | 新增/删除 C# |
| 10 | `step-5-build` | 有 C# 变更 |
| 11 | `step-5-6-complexity-actual` | 始终 |
| 12 | `step-6-spec` | 🔴 + ADDED 文件 |
| 13 | `step-7-code-review` | 始终 |

| # | 05 节点 | 触发 |
|:--:|:--|:--|
| 14 | `step-0-baseline-05` | 始终 |
| 15 | `step-0-frontend-build` | 前端变更 |
| 16 | `step-0-5` | 始终 |
| 17 | `step-0-6-backend-sql-smoke` | 有后端/SQL/DB 变更；纯前端可 N/A |
| 18 | `step-1-generate-cases` | 始终 |
| 19 | `step-3-execute` | 始终 |
| 20 | `step-3-5-real-link` | 页面/真链路 |
| 21 | `step-4-output` | 始终 |

### 4.3 node-spec 缺口与预估

| 节点 | 产物/证据 | exit_criteria 预估 | pack_inputs 预估 | P50 |
|:--|:--|:--|:--|--:|
| `04/step-0-sql-gen` | SQL 脚本 | 文件存在、含 DDL/DML、与 03 一致 | 03 §2/§3、DB manifest、SQL 模板 | 0.3–0.5 |
| `04/step-0-sql-review` | 审查记录 | 审查章节、无未处置高风险 SQL | SQL、03、审查清单 | 0.3–0.5 |
| `04/step-0-sql-exec` | 执行证据 | 执行日志、目标库、结果 | SQL、测试库、state | 0.6–1.0 |
| `04/step-1-task-list` | `04-开发任务清单.md` | 文件、固定标题、5 列、03 改动逐项映射 | 03 §3/§5/§7、模板 | 0.8–1.2 |
| `04/step-1-5-review` | 清单审查节 | 审查结论、问题处置、无未决项 | 清单、03 | 0.3–0.5 |
| `04/step-1-5x-cross-review` | 交叉审查附录 | 独立审查报告、🔴/🟡 处置 | 清单、03、协议 | 0.4–0.8 |
| `04/step-1-6-user-confirm` | state 确认字段 | `phase_confirm`/确认记录 | 清单、审批摘要 | 0.2–0.3 |
| `04/step-3-team-code` | 代码变更 | 变更文件 ⊆ 清单、无越界、关键签名存在 | 清单、03、文件上下文 | 1.5–2.5 |
| `04/step-4-csproj` | `.csproj` | 新增/删除 C# 已注册 | 清单、csproj、manifest | 0.6–1.0 |
| `04/step-5-build` | 构建日志 | 退出码 0、无编译错误 | sln、构建命令 | 0.4–0.8 |
| `04/step-5-6-complexity-actual` | state 字段 | `complexity_actual` 已写 | 03、清单 | 0.2–0.3 |
| `04/step-6-spec` | Spec 对账 | ADDED 文件存在且符合 03 | 03、实际文件 | 0.8–1.2 |
| `04/step-7-code-review` | 代码审查报告 | 审查节、发现项处置 | 变更文件、规则 | 0.6–1.0 |
| `05/step-0-baseline-05` | baseline 记录 | `artifact_baseline` 存在 | state、阶段目录 | 0.2–0.3 |
| `05/step-0-frontend-build` | 构建日志 | `npm run build` 退出 0 | package、前端目录 | 0.3–0.6 |
| `05/step-0-5` | 合规证据 | doc_lint/路径/引用通过 | 01–05 文档、manifest | 0.6–1.0 |
| `05/step-0-6` | SQL smoke 证据 | 真跑通过，或纯前端 N/A + reason | Console、DB、test schema | 0.8–1.5 |
| `05/step-1-generate-cases` | 用例文件 | 覆盖 03 AC、编号连续 | 03 AC、清单、模板 | 0.6–1.0 |
| `05/step-3-execute` | 执行结果 | 用例结果、通过率、证据 | 用例、环境 | 0.8–1.5 |
| `05/step-3-5-real-link` | 矩阵/端点对账 | 页面矩阵、端点覆盖、无 deferred | 8080/6337、页面、端点 | 1.0–1.8 |
| `05/step-4-output` | `05-测试验证报告.md` | 固定标题、结论、缺陷台账 | 全部结果、模板 | 0.5–0.8 |

node-spec 合计约 **12–18 P50**，P80 约 **20–26**。主要成本在 `team-code`、`spec`、`0-6`、`3-5` 的自定义检查器。

### 4.4 driver / 双轨断言 / checkpoint 现状

| 能力 | 现状 | 缺口 | 分类 |
|:--|:--|:--|:--|
| headless driver | 无 | 没有按 state 推进、STOP、审批摘要的执行器 | 阻塞 |
| 硬断言 | `resume --assert` 只跑 `fast`，`--slow` 被拒绝 | 构建、API、前端测试无法纳入同一链 | 阻塞 |
| 软断言 | 有交叉审查协议 | 无 judge rubric、证据格式、独立上下文强制 | 阻塞 |
| checkpoint | 每次写 state 前备份 | 无 node 级 manifest/restore；项目非 git | 阻塞 |
| 事件/度量 | 无 `segment-complete`/`intervention-*`/`verify-record` | 无法产生 `segment_complete` | 阻塞 |
| mandatory | 三套口径 | driver 可能把强制节点当可选 | 阻塞 |
| 8080 启停 | 无自动启动 | `step-3-5` 环境依赖人工 | 阻塞/1–2 人日 |
| 6337 启停 | M2a `api-host.ps1` 可用 | 需接入 driver | 可复用 |
| state 写锁 | #46/#64 残留锁、60s TTL | 连续 node 写入会卡 | 阻塞 |
| 跨宿主度量 | #70/#77 | 介入/无人值守统计可能失真 | 影响可信度 |
| 在途看板 | #16 | 可能漏渲染进行中迭代 | 仅观测 |

## 5. M2b 三举措最小方案

| 举措 | 最小实现 | 边界 |
|:--|:--|:--|
| headless driver | 读 `resume --json` → pack → 子 Agent worker → 硬/软断言 → `step-complete` → checkpoint → 下一 node；到人审点 STOP 并生成摘要 | worker 不写 state、不自行推断下一步、不越包读取 |
| 双轨断言 | 硬断言：node-spec `fast` + 白名单 `slow` + M2a API + build/test；软断言：独立上下文 judge 按 rubric 输出 JSON | judge 不放宽硬断言，不做风险接受，不改产物 |
| checkpoint | 每 node 前后记录 state/ACTIVE、声明产物、任务清单改动文件；manifest + hash；支持 `restore --dry-run` 和 `resume --from` | 不做全仓快照；不依赖 git |

审批摘要至少包含：区段/run id、完成/失败 node、硬/软断言结果、待确认问题、风险、建议动作、回退点。

## 6. 已确认的五项口径

| # | 决策 |
|:--:|:--|
| 1 | `04/step-1-6` 记为 `scheduled_gate`，不计入普通介入次数；必须 STOP、留审批证据 |
| 2 | 首轮采用 A 档有界验收：3 个前端/页面迭代；纯前端 `step-0-6` 可 N/A；`step-3-5` 自动拉起 8080/6337 并真跑 |
| 3 | `mandatory` 只由 `complexity-scoring.md` §二决定；无 SQL/前端等只改 applicability/status，不改 mandatory；冲突 STOP |
| 4 | 3 个不同前端/页面迭代，2🟢+1🟡；均无后端/SQL/DB；不足 3 个不启动验收 |
| 5 | 预算 P50 57–68 / P80 84–104，硬上限 110；judge 仅 `critical` 阻断，误报 >1/3 关闭阻断权 |

## 7. WBS 与估时

| WBS | 工作包 | 内容 | P50 | P80 |
|:--|:--|:--|--:|--:|
| 1 | 口径冻结 | mandatory 唯一源、区段边界、审批门、N/A 规则 | 1–2 | 2–3 |
| 2 | node-spec 补齐 | 21 个节点、检查器、pack_inputs、hash/pin | 12–18 | 20–26 |
| 3 | headless driver | 调度、worker、STOP、摘要、重试、失败分类 | 12–18 | 22–28 |
| 4 | 双轨断言 | 硬断言接线、独立 judge、rubric、合并规则 | 10–14 | 17–22 |
| 5 | checkpoint | node 级 manifest、快照、restore、续跑 | 5–7 | 9–12 |
| 6 | 验收 harness | `segment_complete`、`segment-runs`、`interventions`、`activity`、3 次编排 | 6–9 | 10–14 |
| 7 | 回归与文档 | state/gate 回归、审计、回退演练、文档 | 5–7 | 8–12 |
| 合计 | | | **57–68** | **84–104** |

待估项：

- Codex 子 Agent worker 适配器：**3–5 人日**，若宿主接口不可复用。
- 写用例隔离/测试数据回滚：**2–4 人日**，首轮不纳入。
- 若 Gate 0 证明 8080 启动与 worker 适配可复用，预算可回落到 P50 55–65 / P80 80–100。

以上为工程估算，不是承诺；最大不确定性在 Codex worker 适配、`team-code`/`spec` 检查器和 05 真链路环境。

## 8. 验收方案

| 判据 | 采集 | 判定 |
|:--|:--|:--|
| 单区段连续 3 次 | `segment-runs.csv`，独立 `segment_run_id` | 3 次均 `pass` |
| 样本 | 3 个不同前端/页面迭代，2🟢+1🟡 | 不足 3 个不启动 |
| 人工介入 | `interventions.csv`；`scheduled_gate` 单列 | 非计划介入 ≤1；仅 `clarify`/`risk_accept` |
| 强制节点 | state + `resume --assert` | `completed` 或 `not_applicable` + reason |
| 无 blocker | `blockers[]` | 必须为空 |
| 无回滚/返工 | `events[]` 无 `step_reset`/修复窗口；`reset_count=0` | 任一命中即断连 |
| `segment_complete` | state event + CSV | 两者一致 |
| 真链路 | `step-3-5` 自动拉起 8080/6337 并真跑 | 启动失败则该次失败，不降级 |
| 纯前端 SQL | `step-0-6` N/A | 必须有「无后端/SQL/DB 变更」理由 |
| 软断言 | 独立 judge JSON | `critical` 阻断；`major` 记录；误报 >1/3 关闭阻断 |

验收样本冻结：

- 3 个不同迭代，不用同一迭代重跑 3 次替代。
- 2🟢 + 1🟡；至少覆盖一次 `step-1-5x-cross-review`。
- 至少 1 个有真实布局/交互改动，避免 `step-3-5` 空跑。
- 起始状态无 open defect、无 pending blocker、任务清单尚未确认。
- 8080/6337 自动启动失败 ⇒ 该次失败；人工恢复后不能改记为 pass。

## 9. 风险、依赖与止损

| 风险/依赖 | 影响 | 处理 |
|:--|:--|:--|
| mandatory 三套口径 | driver 分母不稳 | 冻结唯一源；冲突 STOP；不迁移历史 state |
| state 写锁 | 连续 node 写入失败 | 修 `finally` 释放 + PID 校验 |
| 05.0.6 | 后端迭代无法真通过 | 首轮限纯前端；后端另补 `--sql-smoke` |
| 05.3.5 | 环境不可达导致 3/3 失败 | 8080/6337 自动启停 + 健康探测；失败即该次失败 |
| M2a 只读 | 写用例未覆盖 | 首轮只读；写用例另立隔离 |
| judge 独立性 | 软断言自评 | 独立 session + 仅给 pack/rubric |
| 项目非 git | checkpoint 成本高 | 只快照任务清单声明文件 |
| 跨宿主度量 | 介入统计失真 | 验收以 driver 自写 CSV 为准 |
| Codex worker 适配 | 可能起不来 | Gate 0 先验证；否则停止 |
| 在途看板 | 观察不到进行中迭代 | 不阻塞，用摘要补位 |

| 闸门 | 时点 | 不通过即停 |
|:--|:--|:--|
| Gate 0 | 累计 6–8 人日 | 不能完成 1 个 04 node + 1 个 05 node 的 driver/checkpoint 闭环 |
| Gate 1 | 累计 25 人日 | 不能完成 1 次干净 04→05 |
| Gate 2 | 累计 50 人日 | 不能完成 2 次连续 |
| Gate 3 | 累计 70 人日 | 不能完成 3/3 |
| 硬上限 | 110 人日 | 停止，不进入 M3 |
| 质量红线 | 任意时点 | 误通过 >2、状态污染、越界代码、绕过门禁、回滚/返工 |

回退方式：

1. 关闭 driver feature flag，回到现有 skill 工作方式。
2. 删除新增 driver/验收脚本；node-spec 保持惰性数据。
3. state 只增字段不迁移；`resume` 无参行为保持不变。
4. 必要时从 checkpoint 恢复；不依赖 git（项目根非 git）。

## 10. Go/No-Go 条件

| 条件 | Go | No-Go |
|:--|:--|:--|
| mandatory 唯一源冻结 | 必须 | 未冻结即 No-Go |
| state 写锁修复 | 必须 | 未修即 No-Go |
| `segment_complete` 等命令可用 | 必须 | 缺失即 No-Go |
| 8080/6337 自动启停可用 | 必须 | 不可用即首轮 No-Go |
| 3 个合格前端/页面迭代 | 必须 | 不足即暂不启动 |
| 独立 judge 上下文 | 必须 | 不可用则只做 Gate 0 |
| 预算与止损 | 批准 | 未批只做评估 |

## 11. 结论与下一步

**有条件 Go：先批 Gate 0（6–8 人日），验证 04→05 的 driver + checkpoint + 1 个前端 node + 1 个 API node 闭环；通过后再批全量。**

不建议直接进入 M2b 全量，也不建议先做 01→03。当前首要工作不是写 driver，而是先冻结 mandatory 口径、修 state 写锁、补 `segment_complete` 和 8080/6337 自动启停；这些不完成，3/3 验收无法成立。

未决问题：0。

本轮未改代码、未 commit、未 push。
