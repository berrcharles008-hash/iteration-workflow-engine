# 迭代工作流演进蓝图（Engine Evolution Roadmap）

> 状态：**规划稿 v3（定位修订：实验清单，非交付承诺）**
> 下游：M1 接口契约已出稿 → [`m1-resume-contract.md`](m1-resume-contract.md)
> 评审：**已按 v1 清单修订，待复审** → [`engine-evolution-review-kit.md`](engine-evolution-review-kit.md)
> 建立：2026-12-02｜最后更新：2026-12-14（批次 4 完成状态同步：4.5 干净样本 2026-12-13 达成、`engine_patch=false`）
> 来源：用户判断「AI coding 的重点是自主 loop 闭环，迭代工作流不该停留在 skill 形态」
> 范围：演进假设与投资顺序 + 验证闭环机制；**不是必须完成的路线承诺**
> 不涉及：具体实施细节（见下游契约）、LoopForge 平台版能力移植（见 `run-health-scoring.md` §5）

## 0. 一句话

迭代工作流的终点不是「更厚的 skill」，而是**一份可执行的交付契约**：人只声明「什么算完成」和「什么绝不允许」，系统自己求解路径、自己验证、自己从失败中改写规则，且每次改写都要证明自己没变差。**这是方向，不是交付承诺；见 §0.1。**

### 0.1 本文定位与停止规则（v3 新增）

**本文是改进清单与实验假设，不是交付承诺。** 任何一级都允许失败；失败后退回现有 skill 工作方式，不留下架构债。

| 事项 | 定位 |
|:--|:--|
| 现有 skill / 目录结构 | 保留；不因本蓝图换外壳 |
| 判据化与可验证化 | **做**；先在 1 个真实节点试点 |
| 自动驱动（driver） | **谨慎做**；M1 试点通过后才评估 |
| 自愈 / 自改写 | **研究假设**；不排期、不给交付工期 |
| 阶段消失（M4） | **只保留方向**；不作为工程目标 |

**试点停止规则（任一命中即停，不进入 M2）**

1. 判据维护成本（人时）高于它减少的沟通与返工成本。
2. 试点节点出现 ≥2 次误判/漏判导致的返工，且无法用判据修复。
3. 需要为试点改动 `engine/` 核心结构或批量迁移存量 state。
4. 试点无法在 1 个迭代内回退到现有 skill 工作方式。

**成功标准不是“系统跑起来了”**，而是：同一真实迭代在 baseline 与试点下的可量化对比成立。

---

## 1. ★ 与既有定稿的对齐（读本文前必读）

### 1.1 不推翻 `run-health-scoring.md` §1.1.1

既有定稿结论：「是否需要换形态 = **否**。服务化 / MCP 化 / 多宿主适配都不解决任何一条现有问题」。

本文**不推翻**该结论，而是把「形态」拆成两个互不干扰的轴：

| 轴 | 问的问题 | 既有定稿 | 本文立场 |
|:--|:--|:--|:--|
| **外壳形态** | skill 还是独立服务 / MCP server / 多 IDE 适配 | 不改（§1.1.1） | 同意，本文不讨论 |
| **控制权形态** | 流程由 LLM 解释推进，还是由代码推进 | 未定稿 | **本文的全部议题** |

证据：`run-health-scoring.md` §1.1.1 的对比表已把 LoopForge 的优势记在两条上——

- 「状态写入统一 `workflow_state.py`；10 处 events append，**无手写路径**」 vs 0003「仍存 Agent 手写 YAML 路径」
- 「产物校验 `content_concepts` 章节合同 + `artifact_baseline`」 vs 0003「仅版式 lint」

**这两条优势都不是"换壳"换来的，是"控制权从 Agent 移到代码"换来的。** 既有定稿拒绝的是换壳，本文主张的是移权，两者正交、不冲突。

### 1.2 与 §5「RSI 自动改写不做」的调和

`run-health-scoring.md` §5 明确：

> RSI「一键应用」自动改写 SOP — 引擎自改风险高，与 `evolution-safety.md` 冲突；降级为「分数 + 建议清单，人工决定」

本文 M3 的「认知闭环」**服从该约束**，落法拆成三段：

1. 系统自动**生成** patch（判据 / 策略 / 门禁规则的修改提案）
2. 系统自动**回放验证**（拿历史迭代在候选引擎上重跑，出通过率对比）
3. **人批准合入**（保留 §5 的人工决定权）

即自动化的是「提案 + 验证」，不是「合入」。如此既不违反 §5，也不违反 `evolution-safety.md`。

### 1.3 与 `evolution-safety.md` 的服从关系

M3 及之后任何涉及引擎自改的动作，一律走 `engine/governance/evolution-safety.md`：

四件套硬性前置 → 修改前快照 → 变更影响声明 → 收口验证（缺一不可）→ 必要时回滚。

本文**不新设纪律**，只新增一个判据（回放通过率）作为合入的额外门槛。

---

## 2. 现状诊断（取证）

| 事实 | 取证 | 含义 |
|:--|:--|:--|
| 已有引擎骨架 | `engine/` 8 组协议域（`flow` `startup` `gate` `state` `collab` `governance` `context` `domain`） | 不是纯说明书 |
| 已有可执行层 | `scripts/` 30+ 脚本（`state-apply.py` / `validate-state.py` / `validate-artifacts.py` / `doc_lint.py` / `run-gate-tests.mjs`） | 部分判定已机器化 |
| 门禁是外部强制 | `.codebuddy/hooks/gate-check.mjs`（引擎版 `engine/gate/gate-check.mjs` 2916 行） | 唯一不依赖 Agent 自觉的面 |
| **推演已有，循环缺失** | `state-apply.py resume` 可只读算出「下一步动作」（`in_progress` → `pending`(mandatory) → `pending`(可选) → 待 `phase-advance` → 收尾），不建锁、不写盘 | **核心缺口：有单步推演，无连续驱动** |
| **步骤完成不可判定** | `phase_steps[]` 只有 `status`（`pending`/`completed`/`skipped`/`not_applicable`），**无 exit criteria 字段**；`step-complete` 仅记账不验证 | **核心缺口：完成靠 Agent 声称** |
| 自愈雏形已有 | `engine/collab/self-heal-protocol.md`：`compile`/`artifact`/`state` 三类白名单 × 各 3 次上限 + 7 项禁止清单 + `self_heal` 事件（§3 记账契约） | L0 重试与呼人雏形已有；缺 L1 换策略 / L2 降级 |
| 回放底座已有 | `engine_baseline`（`freeze-set`）+ `freeze-check`（漂移四分类）/ `freeze-restore`（§9.8） | 但它是**引擎漂移检测**，不是「历史迭代在候选引擎上重跑」 |
| 审计旁路已有 | `state.yaml` 的 `events[]`：append-only、16 类事件、明确「不做事件溯源」（§9.7） | 缺 hash chain，整体重写不可检 |
| 状态机是真的 | `runtime/*.state.yaml` 含 `phase_history` + `review_gate.result`（实测 version 64） | 闭环所需的落盘状态齐备 |
| 度量底座已有 | `runtime/metrics/`（`history.csv` / `iterations.csv` / `phase-aggregates.csv` / `scores/` / `refresh-metrics.mjs` / `score-run.mjs`） | 指标可算，不必从零建 |
| 快照能力已有 | `runtime/snapshots/` 已有 8+ 快照（`state-apply.py` 每次写前自动备份） | 回滚基础已具备，缺「任意 node 恢复」的消费端 |
| ACTIVE 是自动投影 | `state-apply.py` 双副本写两侧 `ACTIVE` Line2（§9.6），但只含 2 行摘要、不含任务明细 | 需二次读 `state.yaml`；`resume` 应成为唯一决策入口 |
| 上下文纪律靠自觉 | `SKILL.md` §上下文纪律「单轮 ≤500 行」 | 求 LLM 自律，不可审计、不可重放 |
| 产物堆积无 GC | 部署面 3749 文件 / 119M，其中 `.bak` 1928 个 | 闭环后每轮产物更多，须先解决 |

**结论**：底座比初稿判断厚得多——推演（`resume`）、自愈（`self-heal`）、审计（`events[]`）、回放（`engine_baseline`）、度量（`runtime/metrics/`）均已有雏形。真正缺的只有两样：

1. **步骤完成的可判定性** — `phase_steps[]` 无 `exit_criteria`，`step-complete` 只是记账
2. **连续驱动** — `resume` 是单次只读推演，没有循环者

> ★ 本文初稿曾判断「只有 pull，没有 push、缺驱动者」，经 `engine/state/state-protocol.md` §9.6–9.8 与 `engine/collab/self-heal-protocol.md` 实证后修正。修正留痕见本节与附 A。

---

## 3. 终极形态

### 3.1 三层能力（有依赖顺序，非并列）

| 能力 | 精确含义 | 可观测定义 | 依赖 |
|:--|:--|:--|:--|
| **闭环** | 任务从进入到验收通过，人不搬运状态 | 无人值守时长占比 ≥ 80%；介入点只剩「口径不清 / 风险接受」 | 判据可机器求值 |
| **自愈** | 失败后自行诊断 → 换策略 → 恢复 | 自愈成功率 ≥ 70%，**误自愈率 ≤ 2%** | 闭环（否则无法定位失败点） |
| **自适应** | 依据历史迭代改写自身规则 | 规则 patch 过回放验证，历史通过率不下降 | 自愈 + 回放能力 |

三者不能同时追求，必须按序：闭环是前提，自愈是闭环的鲁棒性，自适应是闭环的进化能力。

### 3.2 「全自动」的限定条款

**「全自动」只能限定为「在已定义判据范围内的全自动」。** 判据之外的模糊地带永远需要人——这不是能力不足，是结构性的：判据完备性永远小于需求模糊性。

任何声称「无需人审」的设计一律视为缺陷设计，不予采纳。

### 3.3 终局刻画

> 没有 `phase-01`~`phase-07`，只有四要素：**目标**（business invariant）/ **约束**（绝不允许）/ **判据**（done 的可求值定义）/ **能力**（工具 + 上下文供给）。路径由求解得出，同一需求可能走 3 步也可能走 9 步。

### 3.4 职责边界（v2 新增）

职责按「谁有决策权、谁只执行」切分，不按「谁更聪明」切分。越界即视为流程缺陷。

| 角色 | 决策权 | 执行职责 | 明确禁止 |
|:--|:--|:--|:--|
| **人** | 口径澄清、风险接受、上线批准、engine patch 合入 | 在系统发出的介入请求上给出结论 | 手工搬运 state、替 Agent 推断下一步 |
| **脚本引擎** | 「下一步是什么」、断言求值、状态写入、事件记账 | 按 state 推进、输出证据、拒绝白名单外命令 | 生成业务内容、解释模糊需求 |
| **Agent worker** | 在 context pack 范围内选择实现手段 | 生成产物、调用白名单工具、回报证据 | 自行推断下一步、手写 state/events、越包读取 |
| **独立 judge（自动软断言）** | 无最终决策权 | 按 rubric 输出评分与证据 | 与生产者共享上下文、改写产物、代替人做风险接受 |
| **方案作者** | 设计方向、路线取舍、评审答辩 | 修订设计稿、登记裁决、发起复审 | 把方向性决策交给评审方或 AI 代写 |
| **评审方** | 按 Review Kit 判定通过 / 不通过 / 需改 | 附证据位置、只读评审 | 修改被审文件、替作者给方案 |

> 本表是后续所有「人机分工」表述的唯一口径；正文其他表格与本表冲突时，以本表为准。

**探索例外（v3）**：01–03 的探索性工作允许 Agent 提出备选路径与假设，不强制“只能由 `resume` 给出下一步”；但任何 state 变更、阶段推进、步骤完成仍必须走脚本。04–05 的执行态才适用“下一步只能由 `resume` 给出”。

---

## 4. 演进假设与投资顺序（非承诺）

下表是**投资顺序**，不是版本承诺。只有“试点 / 已立项”范围给工期；M3/M4 不进入排期。

| 级 | 名称 | 定位 | 启动条件 | 工期 / 承诺 | 依据 |
|:--|:--|:--|:--|:--|:--|
| **M0** | 手动执行（现状） | 基线 | — | — | — |
| **M1** | 判据化试点 | **试点（1 个真实节点）** | 选定节点 + baseline 数据 | 3–5 人日；不改造七阶段 | §5 M1 |
| **M2a** | 验证可编程 | **独立评估** | M1 试点通过 + 05 验证痛点量化 | 15–25 人日评估上限；未过即停 | §5 M2a |
| **M2b** | 可脱手 | **条件启动** | M1 + M2a 均通过 | Gate 1/2=Go；毕业判据已达成（`consecutive_count=3`，2026-12-09）；**全量已批准（2026-12-11，Q1–Q6）** | §5 M2b |
| **M3** | 自愈 / 自改写 | **研究假设，不排期** | 需单独立项与证据 | 未估算 | §5 M3 |
| **M4** | 阶段消失 | **研究方向** | 不排期 | 未估算 | §5 M4 |

> **里程碑状态（2026-12-14 更新）**：M1=done（试点 3/3，Go/No-Go=继续评估 M2a；M1-BACKFLOW=done）；M2a=done（GO）；M2b=Gate 0 Go；**Gate 1=Go**（13 必检 / 41 判据，`consecutive_count=1`）；**Gate 2=Go**（17 必检 / 52 判据，`consecutive_count=2`，见 `design/m2b-gate2-result-2026-12-08.md`）；**Gate 3 = conditionally-go（2026-12-09）**——样本 `2026-12-08-003-字段映射写面` 17 节点 / 52 判据全 pass，窗口内修 `#103` ⇒ `engine_patch=true`，用户裁定不计 clean，`consecutive_count` 保持 2；**补跑 clean 样本达成毕业判据（2026-12-09）**——`2026-12-09-001-同步日志只读接口`（`SR-GC-…-1`，`engine_patch=false`）⇒ **`consecutive_count=3`**；Gate 4 SQL 面当时未立项（同日 15:45 收口，conditionally-go）；**2026-12-11 拍板**：范围收缩 04→05 单区段、写面记 conditionally-go、最小 headless 排批次 4、`#105` 入批次 1；**2026-12-11 全量已批准**（Q1–Q6，Gate 4 收口后），见 `design/m2b-full-scope-decision-2026-12-11.md`；**批次 4=完成（2026-12-13）**——4.5 干净样本 `2026-12-13-002`（`SR-G5-2026-12-13-002-1`，`engine_patch=false` / `reset_count=0`）。

> **工期口径**：只对已立项范围有效；M3/M4 不给交付工期。任何“必须完成”的表述都不成立。

> **天花板判断（三佳，假设）**：当前栈（Oracle + WebForms + 32 位 IIS Express、复杂参数绑不上、BLL 反射直调不可用）单轮验证成本极高。**在「单轮验证中位耗时 ≤ 30 秒且可离线复现」未成立前**，M4 不可达。该判断是**假设**，不构成 M3 排期依据；证伪条件见 §5 M4。

---

## 5. 逐级演进方案

### 5.0 跨级约定：只读作用域与断言分层（v2 新增）

「只读」必须带作用域，否则不可验收。本路线图只承认以下两级：

| 级别 | 承诺 | 覆盖路径 | 允许的例外 | 验证方式 |
|:--|:--|:--|:--|:--|
| **R-control** | 控制面零写入 | `state.yaml` / `ACTIVE` / `snapshots/` / 锁文件 / `events[]` / `gate-audit.log` | 无 | 前后路径快照 hash + mtime |
| **R-state** | 状态控制面零写入 | 同 R-control | 仅 `cmd_zero` 白名单条目登记的写根：`{sln_dir}/obj/` `{sln_dir}/bin/` `{frontend}/node_modules/.cache/` `{frontend}/dist/` `{frontend}/coverage/` `{frontend}/temp/` | 同 R-control；写根逐项做前后 hash/mtime 比对 |

**断言分层**（与 `m1-resume-contract.md` 一致）：

- `fast`：`file_exists` / `has_headings` / `yaml_field` / `json_has`，以及显式标 `tier: fast` 的只读脚本（`doc_lint.py` / `validate-state.py` / `validate-artifacts.py` / 下列 3 个精确命名的 check 脚本）；秒级完成。
- `slow`：`cmd_zero` 中的构建类命令（`msbuild` / `npm run build|test`），允许写构建产物，耗时可达分钟级。
- `resume --assert` 默认只跑 `fast`，属于 **R-control**；`--slow` 显式开启 `slow`，属于 **R-state**。
- `cmd_zero` 的调用证据只进 `--assert` 输出，**不追加 `gate-audit.log`**；需要持久审计时由 M2 driver 负责，不塞进只读命令。

> 「只读推演」在本文中一律指 `fast` 路径；`--slow` 是「只读推演 + 白名单构建副作用」，不得默认执行。

**写保护（write guard，v2.3）**：`cmd_zero` 白名单条目必须同时登记 `cwd` 与 `write_roots`，未登记即拒绝执行。`--slow` 执行前后扫描项目根下除 `write_roots` 外的全部路径；发现任何变化即记 `write_guard_violation`，该条判 `fail` 并在证据中列出变化路径。禁止使用 `temp/` 这类泛化路径，必须写全限定根。

**作用域（v2.3）**：R-control / R-state 的承诺范围**仅限项目根内**；项目根外的用户缓存、全局 npm 缓存、系统临时目录不在承诺范围，`--assert` 输出必须声明 `scope=project-root`。`fast` 路径统一设置 `PYTHONDONTWRITEBYTECODE=1`，禁止 `__pycache__` 写入；若仍出现，按 `write_guard_violation` 处理。

### M1 · 判据化试点（单节点）

**门槛**：选定 1 个真实节点 + 记录 1 个真实迭代 baseline
**试点节点（作者决定）**：03 技术方案。理由：产物结构稳定、可机器判据化、不依赖 05 API 通道；01 探索性强，05 依赖 M2a，均不作为首个试点。
**目标**：只证明“判据化 + 最小上下文包”在 1 个节点上有净收益，**不改造七阶段**。
**毕业判据（试点通过）**：
1. 连续 3 个真实迭代：`human_questions_to_first_action` 较 baseline 下降 ≥50%。
2. 节点验收误判/漏判导致的返工 ≤1 次。
3. 判据维护人时 < 节省的沟通 + 返工人时。
4. 可一键回退到现有 skill 工作方式，且无需迁移存量 state。

| # | 举措 | 落点 |
|:--|:--|:--|
| 1 | **单节点判据**：只为 03 的 1 个 node 建 `engine/flow/node-spec/03/<step-id>.yaml`；state 只存 `node_spec_ref` + `node_spec_hash`。 | `engine/flow/node-spec/03/` · `engine/state/state-protocol.md` §8 |
| 2 | **扩展 `resume`**：加 `--assert`（默认 `fast`，`--slow` 才跑 `cmd_zero`）与 `--pack`，先服务 03 节点 | `scripts/state-apply.py` |
| 3 | **上下文包**：只做 03 节点的 pack（带 hash），输入清单来自 `pack_inputs`；LLM 只收包、不自 search/read | 取代 `SKILL.md` §上下文纪律 |
| 4 | **下一步权威范围**：执行态（04/05）与 state 变更只能由 `resume` 给出；01–03 的探索性讨论允许 Agent 提出备选，但**不得据此推进 state** | `SKILL.md` + `engine/state/` |

**不做**：不改造七阶段、不配 3 个节点、不放开无人值守、不批量迁移存量 state。

> 判据文件包含 `exit_criteria` / `pack_inputs` / `artifact` / `version`；`phase_steps[]` 不复制判据正文；`phase-steps.md` 只保留人读步骤与引用链接。

**试点工期（3–5 人日，不含全量）**

| 项 | 人日 | 前置 |
|:--|:--:|:--|
| 1 个 node-spec + schema 子集 + 校验 | 0.5 | 节点选定 |
| 5 个检查器 + 白名单 + fast/slow + write guard | 1.5 | schema 定稿 |
| `--assert` 人读 / JSON | 0.5 | 检查器可用 |
| `--pack` 段抽取 + hash | 0.5 | `pack_inputs` 定稿 |
| T1–T12 子集 + 3 个真实迭代 | 1.0 | 上述完成 |
| 四件套 + 回退演练 | 0.5 | 全部通过 |

> 契约 §8 的 **≈1,040 行 / 9–10 人日**是全量范围估算；M1 试点只执行上述子集，以 3–5 人日为排期口径，不据此承诺七阶段改造。

---

### M2 · 条件启动（M2a / M2b）

**门槛**：M1 毕业
**总目标（2026-12-11 拍板收缩）**：**04→05 单区段**可连续跑完，人只在区段边界出现；**01→03 明确排除**（决策与证伪条件见本节末「剩余批次与决策」）。
**结构约束**：M2a 是独立门槛，**M2a 未通过不得启动 M2b**；不得把验证通道的工期藏进 driver 估算。

#### M2a · 验证可编程（独立评估，不默认立项）

**状态**：done（2026-12-03，GO；3/3 无人连续通过，中位 1,039 ms，P/B/R/D/X 分类验证通过）。

**目标**：把 05 阶段的 API 真调通道（Web.Demo 宿主 + 32 位 IIS Express + 反斜杠路径）做成可编程断言
**通过判据**：一条真实 API 用例连续 3 次无人工重复执行通过；单次墙钟 ≤ 10 分钟；失败时输出请求、响应、关键日志三类证据。

| # | 举措 | 落点 | 前置 | 人日 |
|:--|:--|:--|:--|:--:|
| 1 | 固化 Web.Demo 启动 / 停止 / 端口占用处理（32 位 IIS Express） | 05 阶段脚本 | 05 环境可启动 | 5–8 |
| 2 | 真实 API 用例驱动 + 响应断言 + 日志采集 | `scripts/` + 05 模板 | 举措 1 + 测试账号/数据 | 6–10 |
| 3 | 反斜杠路径 / 参数绑定 / BLL 反射三类已知坑的失败分类 | 05 阶段脚本 | 举措 2 + 日志采集 | 4–7 |

**止损线**：25 人日后仍不能连续 3 次通过，暂停 M2b，退回「人工验证 + 局部脚本化」，并重估路线。

> 15–25 人日是**评估上限**，不是已批准工期；M2a 未通过不进入 M2b。

#### M2b · 可脱手

**状态（2026-12-11 更新）**：Gate 0 Go；**Gate 1=Go / Gate 2=Go（2026-12-08）**——Gate 2：样本 `2026-12-08-002-字段映射只读接口` 1 次干净 `04→05`，17 必检 / 52 判据全 pass，`consecutive_count=2`，证据 `design/m2b-gate2-result-2026-12-08.md`；**Gate 3 = conditionally-go（2026-12-09）**——样本 `2026-12-08-003-字段映射写面`（REQ-004-B2 写面）17 节点 / 52 判据全 pass、`gaps=0`，但窗口内修 `#103`（`g1-real-link` 正则大小写）⇒ `engine_patch=true`，用户裁定「条件通过、不计 clean」，`consecutive_count` 保持 2；**无独立 result 文档**，结案证据见 0003 项目 `docs/iterations/2026-12-08-003-字段映射写面/07-迭代回顾.md` 与 `segment-runs.csv`（`SR-G3-…-1`）。**补跑 clean 样本后毕业判据达成（2026-12-09）**——`2026-12-09-001-同步日志只读接口`（`SR-GC-…-1`）`engine_patch=false`、17 节点全 pass，**`consecutive_count=3`**；**M2b 全量已批准（2026-12-11，批次 3 · Q1–Q6）**——范围 = A（`04→05` 单区段）、增量预算 12 人日 P50（推荐包 10.0 / P80 13.5），见 `design/m2b-full-scope-decision-2026-12-11.md`。

**待办（2026-12-11 更新）**：① ~~Gate 3 样本~~ 已跑（conditionally-go，2026-12-09，见上）；② ~~Gate 4 SQL 面~~ **已跑（conditionally-go，2026-12-11）**——样本 `2026-12-08-004-同步日志后端SQL面`：`G4-FINAL` 20 节点 / 64 判据 / 0 fail / 0 skip、`gaps=0`，SQL 三节点 fast+slow 全执行、三段配对成立；**窗口内修 `SLOW_CMD_PREFIX` 加 python ⇒ `engine_patch=true`**（严格不计 clean，`consecutive_count` 保持 3），见 `design/m2b-gate4-result-2026-12-11.md`；③ ~~M2b 全量估时与批准~~ **已完成（2026-12-11，批次 3）**——Q1–Q6 全按建议批准：范围 A、不计入 conditionally-go、启动批次 4（P50 9.0 / P80 12.0）、增量上限 12 人日、区段内 21/21、计量口径 1 人日 = 8 人时。

**写面 clean 口径（2026-12-11 拍板）**：Gate 3 写面以 **conditionally-go** 结案——17/52 全 pass、`05-write-rollback.json` 实测 `steps_total=6` / `restored=true` / 回基线 349/349，折扣仅 `#103` 工具修复致 `engine_patch=true`。**不补写面 clean 样本**；仅当全量验收明确要求「每种样本形状各一次 clean」时才补（成本 = 业务 1.0–1.5 + 工程 1–2 人日）。

**目标**：在 M2a 的验证通道之上，让 **04→05 单区段**可连续推进
**毕业判据**：单区段连续跑完 3 次，人工介入 ≤ 1 次/区段，且介入类型仅为「口径不清 / 风险接受」

**「跑完」定义**：区段内全部 `mandatory` node 达到 `completed` 且 `exit_criteria` 全部 pass（或 `not_applicable` 且附理由）；无 open blocker；已产生 `segment_complete` 事件；期间无回滚、无返工。

**「连续 3 次」定义**：3 次区段运行之间无人工修复、无 `step-reset`、无 engine patch；任意一次不满足即计数归零。

| # | 举措 | 落点 | 前置 | 人日 |
|:--|:--|:--|:--|:--:|
| 1 | **headless driver**：子 Agent 当 worker，调度器按 state 推进，到「人审点」自动 STOP 并生成审批摘要 | `engine/flow/workflow-engine.md` 升级 | M2a 通过 + `resume` / node-spec 可用 | 待估 |
| 2 | **双轨断言**：硬断言（编译 / 测试 / lint / gate，自动）+ 软断言（**独立上下文**的 LLM-judge 跑需求覆盖度 / 方案取舍，禁止与生产者同上下文） | `engine/gate/` | M2a 通过 + 独立 judge 上下文 | 待估 |
| 3 | **checkpoint 与中断恢复**：每 node 落快照，支持会话中断后从任意 node 续跑 | `runtime/snapshots/` | 举措 1 的事件模型 | 待估 |

**不做**：不把 06 上线执行自动化。业务风险不匹配，保留人工触发。

> M2b 是**条件启动**，不是交付承诺；Gate 1 已 Go（结果与残留见 `design/m2b-gate1-result-2026-12-08.md`，含人日未计量、slow 证据拼接、checkpoint 未项目化三项待 Gate 2 修）；
> Gate 2 已估（estimated 5.00 / measured 1.60，双行制 ≤7）；Gate 3 条件通过、补跑 clean 样本使 `consecutive_count=3` 达成毕业判据；
> **M2b 全量已批准（2026-12-11）**——Gate 4 收口后完成裁定/估时/批准（`design/m2b-full-scope-decision-2026-12-11.md`）；**批次 4 已完成（2026-12-13）**，04→05 单区段无人值守跑通（`SR-G5-2026-12-13-002-1`）。

**剩余批次与决策（2026-12-11 拍板）**

| 批次 | 内容 | 依赖 | 估算（草案，需重估） | 状态 |
|:--|:--|:--|:--|:--|
| 1 | 工具债：`#104` checkpoint 路径 + 新文件假绿、`#105` N/A 跳过 slow、`#110` append-steps 校验 mandatory、证据层口径入 Gate 模板 | 无 | 2–3 人日 | **完成（2026-12-11）**：1.1–1.6 全落地，A6=0 |
| 2 | Gate 4 SQL 面：3 个 SQL node-spec + SQL 样本 + 红线 S-1..S-4 | 批次 1 | 4–6 人日 | **完成（conditionally-go，2026-12-11）**：2.1/2.2/2.3/2.4 全落地；SQL 面首次真跑全 pass，窗口内 1 次 engine patch |
| 3 | 全量范围裁定 + 估时 + 批准 | 批次 2 | 0.5–1 人日 | **完成（2026-12-11）**：Q1–Q6 批准，范围 A，增量预算 12 人日 P50 |
| 4 | 最小 headless driver：复用 `tools/session-hub/runner.js` + `tools/gate/g1/g1-driver.py`，只打通 04→05 自动推进 + 1 个人审点 STOP + 审批摘要 | 批次 3 裁定 | 9–12（P50 9.0 / P80 12.0；12-03 草案 12–18 已重估） | **完成（2026-12-13）**：4.1–4.5 全达成（`tools/gate/g4/g4-driver.py`）；4.5 以干净样本 `2026-12-13-002` 达成（`SR-G5-2026-12-13-002-1`，`engine_patch=false` / `reset_count=0`） |

> 事项级进度、完成判据与证据见唯一台账 [`m2b-batch-tracker.md`](m2b-batch-tracker.md)。

**01→03 排除理由（2026-12-11 拍板）**：4 个用户确认均在区段内部（01/`step-4`、02/`step-2`、02/`step-5`、03/`step-6`），与「人只在区段边界出现」结构性冲突；01/02 的 node-spec 覆盖为 0（03 仅 1 个），补约 20 个估 P50 12–18。**证伪/重启条件**：若 M2b 全量目标改为「七阶段一次不搬状态」，重新评估本项，工期翻倍。

**headless driver 口径（2026-12-11 拍板）**：当前 3 次 clean 为「人驱动 + 断言编排」，`g1-driver.py` 明确「不执行业务步骤、不写 state」；「可脱手」要名副其实需批次 4。**证伪条件**：若 `tools/session-hub/runner.js` 无法在非交互模式稳定跑子 Agent，退回「人机协作 + 断言编排」并重定义 M2b 结论。

**批次 4 实测（2026-12-12）**：通道**未证伪**——spike 读 pack → 返回契约 JSON 6/6 稳定、超时与 7 类失败分类可用；
4.1–4.4 已落地（`tools/gate/g4/g4-driver.py`）。但真跑停在首个业务节点：worker 1270 s 输出工具调用轨迹而非 JSON、
零产物 ⇒ **4.5 未达成**，`segment-runs.csv` 记 `fail`、`engine_patch=true`（窗内 2 次工具修复）。
**门后 04 处置（2026-12-12 补）**：B-1 定级为环境/模型层缺陷（非引擎缺陷），停止派 worker，改 Agent 手工补码——
11/11 文件落盘（10 个清单文件 + 1 个必需 MPA 入口 ts）、`npm run build` rc=0、`tsc --noEmit` 0 错误，业务侧 04 已闭合；
但**手工补码不是无人值守证据，4.5 维持「未达成」**，批次 4 仍未达完成判据（★ 2026-12-13 已改判，见下「批次 4 收口」）。
结论：headless 的瓶颈不在 spawn 通道，而在**模型对长任务输出契约的遵守度 + 节点粒度**；
处置 A（换模型/收紧约束重跑）/ B（拆子任务）/ C（降级为人机协作）见 `design/m2b-batch4-result-2026-12-12.md` §五。
衍生改进项：MPA 入口须按 **html + `src/entry/cis/*.ts` 成对**登记（`build/webpack.entry.js:27` 只扫 `src/entry`）。

**B-1 判据硬化（2026-12-12 补 2）**：查明 `04/step-3-team-code` 的 3 条判据只验 checkpoint manifest，
且 manifest 的 `change_set=svn` 取自整个工作副本 ⇒ 与 `worker_prompt`「只准写 1 个文件」叠加，
写一份 manifest 即可全过（CR-1 假绿根因）。已新增 `ec-added-files` 判据（按任务清单 ADDED 行逐个
`file_exists`，脚本 `scripts/check-added-files.py`，正负自测通过、回归 115/116 与基线一致）。
**4.5 真跑仍待干净样本**：本迭代 11 文件已手工落地，重跑无法证伪 worker 能力。
**拍板（2026-12-12，选项 2）**：本迭代不补真跑，4.5 维持「未达成」；改由**下个真实迭代自然取证**
（`ec-added-files` 每次都会执行）。若下个迭代该判据在 worker 模式下失败 ⇒ 直接转方案 B（拆节点）。
`B-1` 已 `blocker-rm` 关闭（根因已定位并加固）。

**批次 4 收口（2026-12-13）**：4.1–4.5 **全达成**。4.5 以干净样本 `2026-12-13-002-同步执行框架L2文档` 取得：04→05 全节点自动推进、人工介入仅 `04/step-1-6` 一次、worker 26.9–47.7 s/节点、`engine_patch=false` / `reset_count=0`（`SR-G5-2026-12-13-002-1`）；前序 `2026-12-13-001` 因窗口内 6 次引擎改动记 conditionally。披露：`ec-soft-judge` 仍为 `not_run`（slow 未启用）；driver 已补 `complexity_actual` 回填（`d4d25fc`）。事项级证据见 [`m2b-batch-tracker.md`](m2b-batch-tracker.md) §批次 4。

---

### M3 · 自愈 / 自改写（研究假设，不排期）

**门槛**：不设排期门槛；须单独立项并先取得 M2 的实测数据
**目标**：端到端闭环 + 失败自愈 + 跨迭代学习（**研究方向，不是交付目标**）
**毕业判据**：人的工作量与迭代数量**不呈线性**——迭代数翻倍，`Σ human_minutes` 增幅 ≤ 30%（loop 成立唯一的经济学判据）。
**判据口径**：数据来自 §6.1 锁定的介入记录；`human_minutes` 缺失率 > 10% 时判据不成立（不得按 0 补齐）。

| # | 举措 | 落点 |
|:--|:--|:--|
| 1 | **自愈栈补全**：L0（3 类 × 3 次）已有，补 L1 换策略 / L2 降级 / L3 自动回滚（`step-reset` 为雏形）；核心是**误自愈闸门**——任何「自动修好」必须再过独立验证 | `engine/collab/self-heal-protocol.md` |
| 2 | **审计补 hash chain**：`events[]` 已是 append-only 旁路，但整体重写不可检；加前项 hash 链 + `.gate-bypass` 留痕（TTL + 审计 + 07 复盘条目） | `engine/state/` + `engine/gate/` |
| 3 | **认知闭环**：07 产出不再只是报告，而是对 engine 的 patch 提案；按 §1.2 三段式（生成 → 回放验证 → 人批合入）。回放器复用 `engine_baseline` / `freeze-restore` 的还原能力，新增「历史迭代在候选引擎上重跑」 | `engine/governance/` · `scripts/` |
| 4 | **产物保留策略**：热 / 温 / 冷分层 + GC，先清 1928 个 `.bak` | `runtime/` |

**不排期说明**：M3 不给交付工期、不进入路线承诺。以下为待验证假设：

- H3.1：误自愈率能稳定 ≤2%——目前无证据；若做不到，M3 不成立。
- H3.2：历史回放能代表未来迭代——需先证明回放样本与真实迭代分布一致。
- H3.3：LLM-judge 比人工评审更可靠——需与人工评审做同批对照。
- H3.4：引擎自改写能提升回放通过率——需先有回放通过率基线。

---

### M4 · 自适应（方向标；可达性为假设，待证伪）

**门槛**：M3 + 单轮验证中位耗时 ≤ 30 秒且可离线复现
**目标**：`phase-01`~`07` 消失，只剩四要素（§3.3）

| # | 举措 |
|:--|:--|
| 1 | `engine/flow/` 重构为「约束与判据目录」，不再有步骤剧本 |
| 2 | 判据引擎支持组合与冲突检测（新判据与既有判据矛盾时自动拦截） |
| 3 | 跨项目判据平台化（单项目 → 引擎仓库 → 组织级） |

**M4 的存在意义**：作为方向标，约束 M3 的设计**不得写死阶段概念**，须预留「判据可插拔」的结构。

**假设与证伪（v2 新增）**

- 假设 H1：三佳当前栈的单轮验证成本无法降到「秒级且可离线复现」，因此 M4 不划算。
- 证伪条件 F1：05 阶段改为**离线 fixture 回放**（不起 IIS、不连库）后，历史迭代回放中位耗时 ≤ 30 秒。
- 证伪后处理：M4 由「不可达」改判为「可达但当前不划算」，并重新估算；证伪前不得把 M4 当排期目标，也不得用它否定 M3 的判据可插拔设计。

---

## 6. 验证闭环机制

### 6.1 指标体系

数据源统一走**项目侧** skill runtime：`{project}/.codebuddy/skills/iteration-workflow/runtime/metrics/`（`refresh-metrics.mjs` 采集，`score-run.mjs` 计算）；引擎仓库自身的 `runtime/` 不是指标源。新增指标在既有 CSV schema 上扩展列，不另建管道。

**A. 交付质量**

| 指标 | 定义 | 目标 |
|:--|:--|:--|
| 节点一次通过率 | 首轮过 gate 的 node 比例 | ≥ 85% |
| 返工率 | 同 node 重试次数 / node 总数 | ≤ 0.3 |
| 缺陷逃逸率 | 05 之后发现的缺陷 / 缺陷总数 | M3 起 ≤ 10% |
| 人审驳回率 | 人驳回的审批 / 人审总数 | ≤ 20% |

**B. 闭环健康度（核心）**

| 指标 | 定义 | 目标 |
|:--|:--|:--|
| 人工介入次数/迭代 | `origin=requested` 且 `blocking=true` 的 `intervention_requested` 事件数 / 迭代；与 `interventions.csv` 同 `intervention_id` 行一一对应；人主动查看或未请求的编辑记 `origin=unrequested`，单独统计，不计入该比率 | M1 不降 → M3 **与迭代数脱钩** |
| 介入类型分布 | `clarify` / `risk_accept` / `approval` / `system_stall` / `other`；一次请求只归一类 | `system_stall` → 0 |
| 无人值守时长占比 | 见下方公式；`T` 取迭代窗口，扣除人工活跃与 stalled 区间 | M3 ≥ 80% |
| 中断恢复率 | 会话中断后自动续跑的比例 | M2 ≥ 90% |
| 状态一致率 | state vs `ACTIVE` vs 产物 三方一致 | 100% |
| **误自愈率** | 自动修复但结果错误的比例 | **≤ 2%（红线）** |

**无人值守公式**：`(T − Σhuman_active − Σstalled) / T`；`T = windowEnd − windowStart`（`runtime/metrics/iterations.csv`）。`human_active = ∪[requested_at, resolved_at]`，仅取 `origin=requested & blocking=true` 且裁到窗口内。`stalled` = 连续 >600 秒无 `activity` 心跳且无 active `command_id` 的区间，裁到窗口内。

**边界说明**：系统卡死 8 小时属于 `stalled`，**不计入**无人值守；若卡死由无人处理导致，同时记一条 `system_stall` 介入。`human_active` 只统计阻塞型介入，不统计事后浏览。合法长构建/长测试必须由 driver 每 60 秒写 `activity` 心跳并携带 `command_id`，否则按 `stalled` 计。`human_minutes` 列类型为整数或字符串 `unknown`；求和时排除 `unknown`，缺失率 = `unknown` 行 / 总行，>10% 时 M3 判据不成立。

**C. 经济性**

| 指标 | 定义 | 用途 |
|:--|:--|:--|
| 单位迭代人工工时 | `Σ human_minutes / 迭代`，含 `requested` 与 `unrequested`；`human_minutes` 由人在介入结案时填写，缺失记 `unknown`，禁止按 0 补齐 | 判断闭环是否真成立 |
| 单轮验证耗时 | 一次完整 `fast + slow` 验证的墙钟时间，取 `verify_start` 到最后一个结果落盘；以最近 10 次中位数计 | **决定 M4 是否可行的唯一变量** |
| 上下文包命中率 | 被产物实际引用的 pack 段数 / pack 总段数（不是行数比） | 成本控制 |
| 判据覆盖率 | 至少配 1 条内容级判据（`has_headings` / `cmd_zero`）的 node 数 / 全部 node 数；`unconfigured` 与 `stale` 均计为未覆盖 | M2 门槛 |
| 判据维护人时 | 每个迭代维护 node-spec / 判据 / 迁移的人时 | 必须 < 节省的沟通 + 返工人时 |
| 试点净收益 | `节省的沟通/返工人时 − 判据维护人时` | M1 试点 > 0 才继续 |

**D. 演进自身（元指标）**

| 指标 | 定义 | 目标 |
|:--|:--|:--|
| 回放通过率 | 历史迭代在当前引擎重跑通过比例 | 只升不降 |
| 规则变更回滚率 | 改完又撤的 patch 比例 | ≤ 15% |
| 阶段耗时趋势 | 各 node 耗时环比 | 识别退化 |

**M1 锁定字段（v3 修订，schema 冻结，采集可后置）**

| 载体 | 字段 | 说明 |
|:--|:--|:--|
| `runtime/metrics/interventions.csv` | `intervention_id` · `iteration_id` · `phase` · `step_id` · `origin` · `blocking` · `type` · `requested_at` · `resolved_at` · `human_minutes` · `resolution` · `channel` | `origin ∈ {requested, unrequested}`；`blocking ∈ {true, false}`；`human_minutes` 必填，未知写 `unknown` |
| `runtime/metrics/activity.jsonl` | `ts` · `iteration_id` · `phase` · `step_id` · `kind` · `command_id` · `last_progress_at` · `detail` | `kind ∈ {command_start, command_end, progress, heartbeat}`；driver 每 60 秒 heartbeat |
| `runtime/metrics/m2a-evidence/<ts>-runN/last-summary.json` | `run_id` · `case_id` · `iteration_id` · `tier` · `started_at` · `finished_at` · `result` · `slow_cmd` · `evidence_ref` | `tier ∈ {fast, slow}`；`case_id` 为 M2a 真实 API 用例标识；**目录证据，不建 CSV** |
| `runtime/metrics/iterations-extra.csv` | `iteration_id` · `first_action_at` · `human_questions_to_first_action` · `segment_run_count` | M1 **append-only**，避免被 `refresh-metrics.mjs` 重建覆盖；M2 再合并进 `iterations.csv` 投影 |
| `runtime/metrics/segment-runs.csv` | `segment_run_id` · `iteration_id` · `segment_id` · `attempt` · `started_at` · `finished_at` · `result` · `terminal_reason` · `human_repair` · `engine_patch` · `rollback` · `reset_count` | 支撑 M2b「连续 3 次」计数；任一修复/回滚即断连 |
| `runtime/metrics/pilot-baseline.csv` | `iteration_id` · `node_id` · `mode` · `human_questions_to_first_action` · `context_rework_minutes` · `state_handling_minutes` · `acceptance_miss_count` | `mode ∈ {baseline, pilot}`；M1 试点对比的唯一数据源 |
| `runtime/metrics/criteria-maintenance.csv` | `iteration_id` · `node_id` · `maintain_minutes` · `change_type` · `note` | 判据维护成本；与 baseline 节省人时比较 |
| `events[]` | 新增 `intervention_requested` / `intervention_resolved` / `segment_complete` | **禁止 Agent 手写**；写入命令见下表 |

| 事件 | 唯一写入命令 | 启用阶段 |
|:--|:--|:--|
| `intervention_requested` | `state-apply.py intervention-request` | M2 |
| `intervention_resolved` | `state-apply.py intervention-resolve` | M2 |
| `segment_complete` | `state-apply.py segment-complete` | M2b |

| 事件 | 必填 payload |
|:--|:--|
| `intervention_requested` | `intervention_id` · `iteration_id` · `phase` · `step_id` · `origin` · `blocking` · `type` · `requested_at` · `channel` · `summary` |
| `intervention_resolved` | `intervention_id` · `resolved_at` · `human_minutes` · `resolution` |
| `segment_complete` | `segment_run_id` · `segment_id` · `attempt` · `result` · `terminal_reason` · `consecutive_count` · `no_repair` · `no_rollback` |

| 表 | 唯一写入命令 |
|:--|:--|
| `interventions.csv` | `state-apply.py intervention-request`（追加）/ `intervention-resolve`（按 id 回填） |
| `activity.jsonl` | M2 driver 心跳写入；M1 手工录入 |
| `m2a-evidence/`（不建表） | `scripts/api-verify.ps1 -Repeat N` 自动落盘 `<ts>-runN/` + `last-summary.json` |
| `segment-runs.csv` | `state-apply.py segment-complete` |
| `iterations-extra.csv` | M1 手工 append；M2 由 `refresh-metrics.mjs` 合并 |

> M1 只要求**字段冻结并可手工录入**，不产生上述新事件；自动采集在 M2 接入。M3 的毕业判据只认这些字段，不认口头估算。

### 6.2 三条反馈回路

| 回路 | 周期 | 内容 | 落点 |
|:--|:--|:--|:--|
| **即时** | 秒级 | 节点断言失败 → 自动重试 / 换策略 | driver 内 |
| **迭代** | 单迭代 | 07 复盘 → 指标趋势 → engine patch 提案 | `runtime/metrics/` |
| **演进** | 5 迭代 / 月度 | 是否升阶、是否回退 | 升阶评审 |

### 6.3 评估节点

| 节点 | 频率 | 判定者 | 产出 |
|:--|:--|:--|:--|
| 节点断言 | 每 node | 机器 | pass/fail + 证据 |
| 阶段门禁 | 每 phase | 机器 + 软断言（独立上下文） | gate 结论 |
| 迭代验收 | 每迭代 | 人（仅上线 / 口径） | 上线决策 |
| **升阶评审** | 每 5 迭代 | 人 + 数据 | 升阶 / 维持 / 回退 |
| 全量回放 | 季度 | 机器 | 回放通过率 |

升阶评审是防「跃迁过快」的唯一闸门。**必须带数据，不接受「感觉变好了」。**

### 6.4 纠偏手段（分级，越级需留痕）

| 级 | 手段 | 触发条件 | 上限 | 现状 |
|:--|:--|:--|:--|:--|
| L0 | 同策略重试 | 偶发失败 | 3 次（与现协议对齐） | ✅ `self-heal` 已实现（3 类白名单 × 各 3 次） |
| L1 | 换策略（换上下文包 / 换模型 / 拆小任务） | L0 用尽 | 2 次 | ❌ 未实现 |
| L2 | 降级（跳过非关键 node，登记 debt） | L1 用尽 | 仅 optional node | ⚠️ 有 `step-skip`，但需人工理由，非自动 |
| L3 | 回滚到上个 checkpoint | 状态污染 / 断言矛盾 | — | ⚠️ `step-reset` / `freeze-restore` 为雏形 |
| L4 | **熔断 + 呼人** | 见下 | 必须人工复位 | ⚠️ `blocker-add` 是呼人雏形，无自动熔断判据 |

**熔断硬条件（任一触发即停，禁止自动继续）**

1. 同一 node 连续失败 ≥ 3 次
2. 状态三方不一致
3. 检测到门禁被绕过（`.gate-bypass` 无对应审计条目）
4. 单迭代成本超基线 200%
5. 误自愈率超 2%

### 6.5 可回溯（四件事缺一不可）

1. **状态变更留痕** — ✅ 已实现：`events[]` append-only（16 类事件，§9.7）；⚠️ 缺 hash chain，整体重写不可检
2. **上下文可重放** — ❌ 未实现：context pack 尚不存在
3. **产物快照** — ✅ 已实现：`state-apply.py` 每次写前备份 `runtime/snapshots/`；`engine_baseline` 记引擎冻结点
4. **决策可解释** — ❌ 未实现：自动决策尚无「依据哪条判据 / 哪个指标」的记录

### 6.6 元闭环（闭环的闭环）

```
迭代执行 → 指标偏离 → 定位到某判据/策略 → 生成 patch 提案
        → 历史迭代回放验证 → 人批准合入 / 不通过则丢弃
        → 回放通过率纳入下轮升阶评审
```

**关键约束**：任何 engine patch **不得以「本次迭代感觉更好」为合入理由**，只认回放通过率。此约束是 `run-health-scoring.md` §5 人工决定权与 `evolution-safety.md` 四件套之外，本篇新增的唯一硬门槛。

---

## 7. 边界：明确不做

| 不做 | 理由 |
|:--|:--|
| M1 阶段改造七阶段 | 先用 1 个真实节点证明净收益，避免全面文档/状态改造成本 |
| M3/M4 作为交付承诺 | 证据不足，只登记为研究假设/方向 |
| M1 阶段上无人值守 | 判据未做实，自动化放大噪声 |
| 06 上线全自动 | 业务风险不匹配，保留人工触发 |
| M3 前做跨迭代规则改写 | 没有回放能力就是赌博 |
| 用「感觉」判断升阶 | 必须带指标 |
| 在 H1 未证伪前追求 M4 | 当前判断是假设；未证伪前不排期，见 §5 M4 |
| 自动合入 engine patch | 违反 §1.2 / §5，保留人批 |
| 把 Skill 砍光 | 领域知识（FRX ColSpan 逐行 =8、Oracle 表名全大写等）永远需要 prose；要移走的是**流程控制** prose，不是知识 |
| 换外壳形态（服务化 / MCP 化 / 多宿主） | 同 `run-health-scoring.md` §1.1.1，本文不复议 |

---

## 8. 最小启动包（M1 单节点试点，三件）

1. **单节点判据** — 只建 `engine/flow/node-spec/03/<step-id>.yaml`（03 技术方案），`phase_steps[]` 只存 `node_spec_ref` + `node_spec_hash`
2. **`resume --assert [--slow] --pack`** — 在既有只读命令上扩展（**不新建 `iwf next`**）；默认 `fast` / R-control，`--slow` 才跑构建；回答「下一步做什么 + 最小上下文 + 怎么验收」
3. **Baseline + 试点指标** — 先记录 1 个真实迭代的 `pilot-baseline.csv`，再跑试点；至少对比「下一步提问次数、上下文返工人时、验收误判、判据维护人时」四项

三件按 §7（契约 T1–T12）验收后，只判定**试点是否通过**；通过才评估 M2a，不自动进入 M2b，不改造七阶段。

三件按 §7（契约 T1–T12）验收后 M1 毕业，且都不需要推翻现有 `engine/` 结构。

---

## 9. 评审裁决（v3，作者本人修订）

本节记录对 `engine-evolution-review-kit.md` v1 的逐题裁决与作者决定。复审时只核对本节与正文是否一致，不把本节当作新论据。

| 题 | 裁决 | 作者决定（方向性） | 正文落点 |
|:--:|:--|:--|:--|
| Q1 | 需改 | 「只读」拆为 R-control / R-state；`--assert` 默认 `fast`，`--slow` 显式开启；`cmd_zero` 登记 `cwd` + `write_roots` 并加 write guard；`cmd_zero` 不写 `gate-audit.log`；T6 拆为 T6a/T6b/T6c | §5.0；契约 C3 / C7 / T6 |
| Q2 | 需改 | 判据定义单点存放 `engine/flow/node-spec/<phase>/<step-id>.yaml`；state 只存 `node_spec_ref` + `node_spec_hash`；状态区分 `unconfigured` / `stale` / `missing`，结果区分 `skipped` / `not_run` | §5 M1 举措 1；契约 §2 |
| Q3 | 需改 | M1 冻结介入字段与口径；补 `origin` / `blocking` / `activity` / `segment-runs`；`human_minutes` 缺失记 `unknown`；卡死计入 `stalled`，不计无人值守；「跑完」按区段全 mandatory 通过定义 | §6.1；§5 M2b |
| Q4 | 需改 | M1 改为单节点试点（3–5 人日）；M2a 独立评估（15–25 评估上限）；M2b 条件启动、待估；M3 不排期 | §4；§5 M1/M2/M3 |
| Q5 | 需改 | M4 可达性标为假设 H1，给出证伪条件 F1；证伪后改判「可达但不划算」，不直接判不可达 | §4 注；§5 M4 |

**修订纪律**

- 以上均为作者决策，不由评审方或 AI 代定；AI 只允许做格式、空项、引用定位等非方向性修补。
- 本稿作为被审定稿，须按原 Q1–Q5 复审；新增验收 T6a/T6b/T9/T10 一并复审。
- 复审不通过时，回到本表改「作者决定」，再改正文；不得只改正文不登记裁决。

### 9.1 v2.3 复审修订（作者裁决）

| 复审项 | 作者决定 | 落点 |
|:--|:--|:--|
| R1 写保护 | R-state 例外收敛为白名单命令登记的 `write_roots`；作用域限定项目根；`--slow` 前后扫描非写根，越界记 `write_guard_violation`；fast 注入 `PYTHONDONTWRITEBYTECODE=1`；T6b/T6c 覆盖同一清单 | §5.0；契约 §3 / T6b / T6c |
| R2 唯一键 | node-spec 改为 `<phase>/<step-id>` 分层键；`node_spec_ref` 为查找键，`phase_steps[].id` 允许运行时后缀（如 `step-3-output-02`）；新增 `missing` / `not_run` | 契约 §2 |
| R3 埋点载体 | 补 `origin` / `blocking` / `activity` / `segment-runs` / `case_id`；明确总时长取 `windowStart/windowEnd`、`unknown` 排除与缺失率、payload 定位字段、`iterations-extra.csv` 持久通道 | §6.1 |
| R4 工期引用 | 删除旧工期数字引用；M2a/M2b 表补齐前置依赖列 | §5 M1 / M2a / M2b |
| R5 M4 假设 | 维持 H1/F1 表述，不改判为事实 | §4 注；§5 M4 |
| R6 职责表 | 职责表纳入 §9 裁决；新增「独立 judge（自动软断言）」角色 | §3.4；本节 |
| R7 写根登记 | 白名单脚本逐条登记；删除通配符授权；补 `argv` 精确约束；T6b/T6c 引用同一写根表 | 契约 §3 |
| R8 写入链路 | `append-steps` 写 ref/hash；`step-complete` / `step-skip` 必须 `--ref`；定义重名后缀规则；新增 T12 重名测试 | 契约 §2 / §6 / §7 |
| R9 指标载体 | 已补 `interventions.csv` / `segment-runs.csv` 唯一写入命令；`verifications.csv` **不建表**，M2a 证据走 `m2a-evidence/` 目录；`iterations-extra.csv` 为 M1 追加表 | §6.1 |
| R10 口径统一 | 修正 PACK 示例为完整路径；统一 `runtime/metrics/` 根；行数统一为 ≈1,040；`phase-steps.md` 引用改 `<phase>/<step-id>` | 契约 §5；§6.1；phase-steps.md |
| 额外发现 | 修正 01 产物路径、统一 `runtime/metrics/` 路径、`check-*.py` 改显式脚本名、`iterations.csv` 沿用 `windowStart/windowEnd` | 契约 §2 / §3；§6.1 |

### 9.2 v3 定位修订（作者裁决）

| 事项 | 作者决定 | 落点 |
|:--|:--|:--|
| 蓝图定位 | 改为改进清单与实验假设，不是交付承诺；允许失败并回退现有 skill | §0.1 |
| M1 范围 | 只试点 03 技术方案 1 个节点，3–5 人日；不改造七阶段 | §4；§5 M1；§8 |
| M2 | M2a 独立评估、不默认立项；M2b 仅在 M1 + M2a 通过后另估 | §4；§5 M2a / M2b |
| M3 / M4 | M3 研究假设、不排期；M4 仅研究方向 | §4；§5 M3 / M4 |
| 推断边界 | 01–03 允许探索性备选；04–05 执行态才强制“下一步由 `resume` 给出” | §3.4；§5 M1 |
| 试点停止 | 维护成本高于收益、误判返工、需改核心结构、无法回退，任一命中即停 | §0.1 |

### 9.3 v2.4 里程碑拍板（作者裁决，2026-12-11）

| 事项 | 作者决定 | 落点 |
|:--|:--|:--|
| M2b 范围 | 收缩为 **04→05 单区段**；01→03 排除，附证伪条件 | §5 M2b 总目标 / 剩余批次 |
| 写面 clean | 不补；Gate 3 以 conditionally-go 结案，显式记录 | §5 M2b 写面 clean 口径 |
| headless driver | 做**最小版**，排批次 4（复用 `session-hub/runner.js` + `g1-driver.py`） | §5 M2b 剩余批次 |
| `dist/` 副作用 | 修 `#105`（N/A 跳过 slow），`dist/` 保留不还原（已 `svn:ignore`，23M） | §5 M2b 批次 1 |
| M2b 全量批准 | 批次 3 裁定：范围 A / 不计入 conditionally-go / 启动批次 4 / 增量 12 人日 / 区段内 21/21 / 1 人日 = 8 人时 | `design/m2b-full-scope-decision-2026-12-11.md` · §5 M2b |

---

## 附 A：取证记录（2026-12-02）

| 项 | 命令 / 来源 | 结果 |
|:--|:--|:--|
| 部署面体量 | `find . -type f \| wc -l` / `du -sh` | 3749 文件 / 119M |
| `.bak` 堆积 | `find . -type f \| sed 's/.*\.//' \| sort \| uniq -c` | 1928 个 |
| 门禁规模 | `wc -l engine/gate/gate-check.mjs` | 2916 行 |
| 状态机版本 | `runtime/2026-11-17-001-集成验证.state.yaml` | `version: 64` |
| ACTIVE 投影 | `runtime/ACTIVE` | 2 行；04 执行期实测 `TASKS=0/0` |
| 度量底座 | 项目侧 `ls runtime/metrics/` | `history.csv` `iterations.csv` `phase-aggregates.csv` `scores/` `refresh-metrics.mjs` `score-run.mjs` |
| 快照能力 | `ls runtime/snapshots/` | 8+ 快照目录 |
| 推演命令 | `engine/state/state-protocol.md` §9.6 命令表 / §9.7 | `resume [--json]` 只读返回下一步；不建锁、不写盘 |
| 自愈能力 | `engine/collab/self-heal-protocol.md` §1 / §3 | 3 类白名单 × 各 3 次；7 项禁止清单；`self_heal` 事件 |
| 审计能力 | `engine/state/state-protocol.md` §9.7 | `events[]` append-only，16 类事件，明确不做事件溯源 |
| 回放底座 | `engine/state/state-protocol.md` §9.8 | `engine_baseline` / `freeze-check` / `freeze-restore` |
| 步骤判定字段 | `engine/state/state-protocol.md` §8.2 + `engine/flow/phase-steps.md` | 仅 `status` 枚举，**无 exit criteria 字段** |
| 既有定稿对齐 | `design/run-health-scoring.md` §1.1.1 / §5 | 见 §1.1、§1.2 |
