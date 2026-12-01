# 01-需求记录 · Codex adapter 回流

<!-- 填写纪律（SSOT：engine/domain/doc-style-guide.md）
     ① 表格列 ≤6、单元格 ≤60 字；超长内容改"小标题 + 缩进列表"
     ② 正文只写当前生效结论；过程痕迹进附录 A/B
     ③ 结构增强：>200 行加 `## 目录`；引用写相对链接；图示用 Mermaid
     ④ 生成后自检：python scripts/doc_lint.py <本文件> -->

| 项 | 值 |
|:--|:--|
| 迭代 ID | `2026-12-01-001-Codex适配回流`（原拟 `2026-11-30-001`，号已被占用） |
| 阶段 | 01-需求分析与设计 |
| 状态 | ⏳ 进行中（待 02-需求评审） |
| 复杂度 | 🟡 中等（5 分，明细见附录 A） |
| 上游 | Codex 会话 `01a22a1c…` 的临时副本 PoC + 用户 2026-11-30 裁定 |
| 更新时间 | 2026-12-01 |

> 宿主说明：本迭代走 0003 的迭代机制（2026-11-30 编号已被 qqbot 迭代占用 ⇒ 改 `2026-12-01-001`）。
> **权威 01 产物**在 `0003/docs/iterations/2026-12-01-001-Codex适配回流/01-需求分析与设计/01-需求记录.md`；
> 本文是引擎仓库侧**同期副本**，内容以 0003 侧为准，后续增补只改那边。

---

## 目录

- [结论摘要](#结论摘要)
- [1. 需求背景与目标](#1-需求背景与目标)
- [2. 现状分析](#2-现状分析)
- [3. 痛点梳理](#3-痛点梳理)
- [4. 改造范围界定](#4-改造范围界定)
- [5. 预期效果与验收标准](#5-预期效果与验收标准)
- [6. 待决议与已决议](#6-待决议与已决议)
- [待办与风险](#待办与风险)
- [附录 A · 复杂度评估](#附录-a--复杂度评估评分明细)
- [附录 B · 取证实测记录](#附录-b--取证实测记录)
- [附录 C · 复述确认与追问记录](#附录-c--复述确认与追问记录)
- [附录 D · 变更记录](#附录-d--变更记录)

---

## 结论摘要

- **要做什么**：把 Codex 宿主接入本引擎的修改门禁（宿主识别、`apply_patch` 校验、shim 协议、安装注册、回归与文档）。
- **为什么**：当前 Codex 下门禁可被完全绕过（`apply_patch` 不在监听面、Hook 未注册、`exit 2` 为 fail-open）。
- **范围**：做 9 项（A~I）；不做 4 项（见 §4.2）。
- **决议**：Q1~Q6 全部收口（见 §6），范围锁定 **A1~A8 八项 + 两条补救**；`install.sh` 只改提示文案。
- **下一步**：02-需求评审 → 03-技术方案（行级方案与影响面逐个 read_file 实证）。
- **模式注入**：0 条（本仓库无 `project/lessons-learned.md`，未注入）。

---

## 1. 需求背景与目标

### 1.1 背景

Codex 会加载本 Skill（`.codex/skills/iteration-workflow/`），但**运行层不兼容**：门禁不拦 `apply_patch`、Hook 未注册即静默失效、非零退出码被宿主忽略。
一次已完成的 PoC 在临时副本上补出了可用的 Codex 适配，但**未回本仓库、未过本仓库基线回归**。用户裁定：先落档为 01-需求，验证通过前不得移植。

### 1.2 目标（本迭代完成后）

1. Codex 宿主下修改门禁**真实生效**：`apply_patch` 的增/改/删/移全部进入阶段判定。
2. 安装一次即完成「Skill + Hook 文件 + `hooks.json` 注册」三件套，且注册可结构化自检。
3. 三宿主（CodeBuddy / Claude Code / Codex）共用同一套判定规则，无第二套业务规则。
4. 适配边界（仅 Windows、无 Team 门禁、无冷启动微核）在仓库文档中有唯一权威表述。

---

## 2. 现状分析

### 2.1 当前实现方式

| 层 | 文件 | 现状 |
|:--|:--|:--|
| 宿主识别 | `engine/gate/gate-check.mjs:113` | 白名单仅 `codebuddy`/`claude`，codex 判未知宿主 |
| 宿主识别 | 同文件 `:118` | 环境链只有 `CODEBUDDY_PROJECT_DIR` / `CLAUDE_PROJECT_DIR` |
| 工具监听 | 同文件 `:811` | `WATCHED_TOOLS` 不含 `apply_patch` ⇒ 直放行 |
| Shim | `hooks/gate-check.mjs` | 只按候选路径 `import` 实现；实现缺失 `exit 2` |
| 安装 | `scripts/install.ps1` | Codex 只复制 hook 文件，不写 `.codex/hooks.json` |
| 安装 | `scripts/install.sh:279` | 仅打印 `✅ Codex Hook installed`，无注册步骤 |
| 状态 | `scripts/state-apply.py` | `ANSWER_SIDES` 只有 codebuddy/claude |
| 回归 | `scripts/run-gate-tests.mjs` | HOST 组硬编码 `.codebuddy` 实现路径 |
| 文档 | `engine/startup/startup-protocol.md:29` | 明示「Codex 不承诺引擎副本存在」 |

### 2.2 数据流（目标态）

```mermaid
flowchart LR
    CDX["Codex 工具调用"] --> HJ["项目 .codex/hooks.json<br/>PreToolUse"]
    HJ --> SHIM[".codex/hooks/gate-check.mjs<br/>shim：exit 2 → deny JSON"]
    SHIM --> IMPL["engine/gate/gate-check.mjs"]
    IMPL --> AP["apply_patch 解析<br/>Add/Update/Delete/Move"]
    IMPL --> ST["runtime 状态 + 阶段判定"]
    IMPL --> EV[".codex/temp/gate-events.jsonl"]
```

### 2.3 关键文件

| # | 文件 | 作用 |
|:--:|:--|:--|
| 1 | `engine/gate/gate-check.mjs` | 判定实现（唯一改判定面的文件） |
| 2 | `hooks/gate-check.mjs` | 协议翻译层（Codex 必需） |
| 3 | `scripts/install.ps1` | Windows 安装与注册自检 |
| 4 | `scripts/install.sh` | Linux/macOS 安装（仅改提示文案） |
| 5 | `scripts/run-gate-tests.mjs` | 门禁回归器 |
| 6 | `scripts/state-apply.py` | state 写入通道与宿主解析 |
| 7 | `scripts/run-state-tests.py` | 状态脚本回归 |
| 8 | `adapters/codex/README.md` | 适配说明（待回流新增） |

---

## 3. 痛点梳理

| # | 痛点 | 说明 |
|:--:|:--|:--|
| 1 | 门禁可被完全绕过 | Codex 编辑走 `apply_patch`，该工具名不在监听面 |
| 2 | fail-open 被误当已拦 | 宿主把非零码包装为 `PreToolUse Failed` 后继续执行 |
| 3 | 装了但不触发 | 安装器只复制 hook 文件，`hooks.json` 缺失 |
| 4 | 跨宿主读错状态 | 同一进程带多个 `*_PROJECT_DIR` 时会读到另一侧 runtime |
| 5 | 跨平台不齐 | `install.sh` 无注册逻辑，连 CodeBuddy 亦然 |
| 6 | 文档口径互相矛盾 | 启动协议称「不承诺」，适配文档称「已接入」 |

---

## 4. 改造范围界定

### 4.1 改造内容

#### A. 宿主识别扩展（来源：痛点 4）

- 入参：`GATE_HOST_IDE` / `CODEBUDDY_PROJECT_DIR` / `CLAUDE_PROJECT_DIR` / `CODEX_PROJECT_DIR` / 脚本自身位置。
- 行为：宿主白名单增 `codex`；注入值优先决定 `PROJECT_DIR`；本侧 runtime = `.codex/skills/iteration-workflow/runtime`。
- 出参：`HOST_IDE`、`RUNTIME_DIR`、审计文件路径。
- 业务规则：未知宿主**仍 fail-closed**，不做存在性猜测；不得因新增宿主改变既有两宿主的解析顺序。

#### B. `apply_patch` 门禁（来源：痛点 1）

- 入参：`tool_name=apply_patch` + `tool_input.command` 的 patch 文本 + 会话 `cwd`。
- 行为：解析 `*** Add/Update/Delete File`、`*** Move to`；逐操作复用既有阶段判定。
- 出参：放行 或 阻断（含原因）。
- 业务规则：缺 `Begin/End Patch`、无文件操作、未知操作头、路径不可提取 ⇒ 阻断；多文件任一不过 ⇒ 整包阻断；`/x`、`C:x`、`..` 逃逸 ⇒ 阻断；Move 需「源删除 + 目标写入」双过。

#### C. Shim 协议适配（来源：痛点 2）

- 入参：宿主 stdin JSON。
- 行为：子进程执行实现，捕获 `exit 2`/崩溃，改写为 `permissionDecision: "deny"` 并 `exit 0`。
- 出参：Codex 可识别的 PreToolUse JSON。
- 业务规则：shim 只翻译不判定；本侧实现缺失 ⇒ fail-closed，不回落他宿主副本；命令必须为项目绝对路径。

#### D. 安装器注册与自检（来源：痛点 3）

- 入参：`-Ide codex` + 项目根。
- 行为：写/保守合并 `.codex/hooks.json` 的 `hooks.PreToolUse`；重复执行幂等；JSON 非法先备份再硬失败。
- 出参：注册后的 `hooks.json` + 自检结论。
- 业务规则：注册校验必须确认命令指向本次安装的绝对路径；校验失败 ⇒ `exit 1`，不得报「装好了」。
- **补救二（Q1 决后新增）**：`install.sh:279` 的 `✅ Codex Hook installed` 是假绿（文件拷了、门禁未注册）。
  改为明确警告「hook 文件已复制，`hooks.json` 未注册 ⇒ 门禁不生效」，**不**新增注册逻辑。

#### E. 状态脚本宿主枚举（来源：痛点 4）

- 行为：`state-apply.py` 的宿主集合加 `codex`，支持 `codex-cli`/`openai-codex` 别名与 `CODEX_PROJECT_DIR`。
- 业务规则：与门禁侧解析顺序保持一致；未知宿主维持失败。

#### F. 门禁回归扩展（来源：痛点 1/2）

- 行为：新增 `--ide codex`；把 HOST 组的宿主硬编码改为按宿主推导；补 `apply_patch` 与 shim 用例。
- 业务规则：既有两宿主用例**必须零回归**；分母以输出 `TOTAL` 为准，不引用历史数字。

#### G. 启动协议取值表（来源：痛点 6）

- 行为：`{IDE}` 取值由两值扩为三值，注明 Codex 副本经 adapter 接入、Team 语义未适配。

#### H. 适配说明文档（来源：痛点 6）

- 行为：回流 `adapters/codex/README.md`（安装/产物/注册/规则/验证/边界/排障/安全）。
- **补救一（Q1 决后新增）**：上述文档与 `README.md` 的 Codex 段给出 POSIX 手工注册模板
  （`.codex/hooks.json` 可直接复制的 JSON + 必须指向 shim + 项目需被信任），让无平权也可接入。
- **V4 补充（2026-11-30）**：A8 的验证步骤须写明「`codex exec` 默认不执行项目 hooks，
  必须加 `--dangerously-bypass-hook-trust`」，否则验到的是一份假绿（实测：不加时 hook 零调用）。

#### I. 治理面同步（来源：痛点 6）

- 行为：`capability-map.md` 增 Codex 能力行并刷新「门禁回归例数」；`gate-protocol.md` 补宿主协议差异与 CONC 写类工具口径；`README.md` 补 `-Ide codex`。
- **Q5 订正（2026-11-30）**：`gate-protocol.md` 实为 **3 处**——`:837` 宿主解析注（三级 → 加 Codex）、
  `:839` CONC 写类工具（补 `apply_patch`）、`:744` 估算口径（`apply_patch` 无 `content`/`old_str`）；
  `:715` 属历史实证，不动。
- 业务规则：文档只能有一个权威表述，冲突时以 `adapters/codex/README.md` 的支持边界表为准。

### 4.2 不动范围

- 不改：CodeBuddy / Claude Code 两宿主的判定语义与解析顺序。
- 不做：Team Agent 等待门禁（`team-wait-guard.mjs` 不注册）。
- 不做：Codex 冷启动微核（`AGENTS.md`）—— 待 Q3 裁决（建议不做）。
- 不改：`scripts/install.sh` 的注册逻辑（Q1 决：不平权）；只改 `:279` 的提示文案（补救二）。
- 不回流：临时副本的 `runtime/state-apply-tests/**` 测试产物。
- 不动：`exempt-tables.mjs` 的 `MEMORY_DIRS`（Codex 无 MEMORY.md 机制）。

---

## 5. 预期效果与验收标准

1. Codex 下在 01 阶段改业务文件被阻断、04 阶段放行，行为与其他宿主一致。
2. 安装一次即注册成功，重复安装不改 `hooks.json` 字节。
3. 三宿主回归全绿，既有宿主零回归。
4. 支持边界在仓库内只有一处权威表述。

### 5.1 验收标准（可验证判据）

| # | 判据 | 验证方式 |
|:--:|:--|:--|
| 1 | 两宿主结果与基线完全一致 | ✅ V2 已达成：102 条逐条零差异 |
| 2 | patch 各类载荷判定符合期望 | ✅ V3 已达成：独立 28/28 + 自带 21/21 |
| 3 | deny JSON 真阻断、exit 2 复现 fail-open | ✅ V4：shim 拦截（未落盘）；直连实现层 fail-open 复现 |
| 4 | 安装三探针全过 | ✅ V5：127/127/0/0 全量口径；非法 JSON 硬失败 |
| 5 | 状态脚本全过且未知宿主失败 | ✅ V6：75/75；未知宿主 rc=2 |
| 6 | 文档无旧数字残留 | ✅ V7：三口径 + README Codex 段；doc_lint 0/0 |

---

## 6. 待决议与已决议

| # | 议题 | 结论 |
|:--:|:--|:--|
| Q1 | `install.sh` 本次是否平权 | **已决议：不平权**（补救一/二见 §4.1 D、H） |
| Q2 | `adapters/codex/README.md` 是否随安装分发 | **已决议：入库不分发**（A8 只在仓库） |
| Q3 | 是否做 Codex 冷启动微核（`AGENTS.md`） | **已决议：不做**（Step 7 跳过 codex） |
| Q4 | Team Agent 等待门禁何时支持 | **已决议：本迭代不做**；替代方案见 §6.1 |
| Q5 | `gate-protocol.md` 两处是否同批改 | **已决议：同批改**（实测 3 处，见 §4.1 I） |
| Q6 | 本迭代是否占用编号走七阶段 | **已决议：走七阶段**（用户 2026-11-30） |
| D1 | 是否可直接移植临时副本 | **已决议：不行**（未经方案验证不得移植） |

**Q1~Q5 取证（2026-11-30，供逐项裁决）**：

> 下列「建议」为 Agent 取向，**未经用户确认前不作决议**；裁决方式 = 与用户逐项过，一项一条结论。

- Q1：`install.sh` 现对 claude-code / codebuddy **也不做** JSON 注册（全文无 `settings.json` 合并逻辑，
  仅 cursor 一条 echo 提示）；只给 codex 加注册会造出三宿主里唯一的「POSIX 侧自动注册」不一致，
  且本机无 Linux 环境可验 ⇒ 不在本迭代引入不可验证的分支，改由文档写明边界。**（已决：A）**
- Q2：副本 `install.ps1` 的 Step 3 只分发 cursor / generic 的差异文件，**无** `adapters\codex` 条目；
  故 README 随仓库入库、不进 skill 目录，避免出现第二份会漂移的说明。**（已决：A）**
- Q3：Step 7 的 `setup-gate.py --ide` 只支持 codebuddy / claude-code / cursor；`AGENTS.md` 属全新产物，
  且本机无法验证 Codex 是否加载（与 V4 同一受限通道）⇒ 未验证不新增。**（已决：A）**
- Q4：Step 4b-2 的注册条件硬编码 `$DetectedIde -eq "codebuddy"`；`team-wait-guard` 依赖 PreToolUse(task)
  与 Stop 语义，Codex 的 Stop 等价物未实测 ⇒ 不注册，避免「装了不触发」。**（已决：A，替代方案见 §6.1）**
- Q5：`gate-protocol.md` §七 CONC 写类工具现写「`Write` / `Edit` 全项目」；若不同批，`apply_patch`
  在实现里进 CONC、在文档里却不在列，属自相矛盾。同批改，并与 A7 的 `{IDE}` 三值同步。
  **（已决：A；实测 3 处而非 2 处 —— 另含 `:744` 的 `apply_patch` 估算口径，`:715` 属历史实证不动）**

### 6.1 Team 收口门禁的替代方案（后续调研，未登记需求）

Q4 取 A 只解决「本迭代不做」，不解决「Codex 下团队模式无硬门禁」。以下三项独立于本迭代推进，
**不改 `engine/` 代码**，取证与设计先落文档，验证通过后再按需求立项。

- ① **事件语义普查**：确认 Codex 是否提供 Stop / 子代理结束等价事件，及其触发时机、可用字段
  （`session_id`、`transcript_path`）与退出码语义。取证通道：`codex --help` / `codex debug --help`
  离线输出 + 官方文档 + 一次真实回合的 hook 事件日志（落 `.codex/temp/`）。
  判据：拿到「事件名 + 字段清单 + 非零码是否阻断」的可复现实测；缺任一项不进入 ②。
- ② **阻断信号设计**：现行 guard 用 `exit 2 + stderr 回灌`，而 Codex 对非零码只当
  `PreToolUse Failed` 并继续执行（A8 §3 实测）。候选三条：`permissionDecision=deny` JSON
  （目前只在 PreTool 阶段证实可用）、台账 + `run-gate-tests` 事后断言、或降级为「软约束 + 显式告警」。
  判据：三条各自写明「在什么情况下失效」，选定一条并注明失效模式。
- ③ **注册载体**：CodeBuddy 走 `settings.json`，Codex 无该文件；需确认能否复用 `.codex/hooks.json`
  的 Stop 段（若 Codex 根本不读 Stop 段，② 只剩「事后断言」路线）。
  判据：给出可复制的配置样例 + 一条能证明「注册已生效」的观测手段。

> 前置：与 V4 同一受限通道 —— 独立 `codex.exe` 连不上 `model_provider=magpie`，
> ①②③ 均需在 IDE 会话内执行，否则只能停在文档推演，不得据此改代码。

---

## 待办与风险

| # | 事项 | 落点 | 状态 |
|:--:|:--|:--|:--:|
| 1 | 答 Q1~Q5 收口方案面 | 本文件 §6 | ✅ 五项全决 |
| 2 | 固化本仓库回归基线（V1） | 附录 B·V1 | ✅ |
| 3 | 既有判定面漂移 | `gate-check.mjs` | ✅ V2 已验证零回归 |
| 4 | fail-open 误判为已拦 | `hooks/gate-check.mjs` | ✅ V4 实测：直连实现层文件落盘 |
| 5 | 测试分母历史数字混用 | 文档与回归输出 | ⚠️ 一律以 `TOTAL` 为准 |
| 6 | 回归取根被 IDE env 污染 | `run-gate-tests.mjs` | ⚠️ V5：带 env 111≠127 |
| 7 | Codex Team 门禁替代方案（①~③） | 本文件 §6.1 | ⏳ |

---

## 附录 A · 复杂度评估（评分明细）

| # | 因素 | 得分 | 依据 |
|:--:|:--|:--:|:--|
| 1 | new_db_table | 0 | 无数据库变更 |
| 2 | new_api | 0 | 无对外 API |
| 3 | affected_files | 2 | 8 个文件（≥6 档） |
| 4 | new_module | 1 | 新增 Codex 适配面 |
| 5 | new_layer_file | 1 | 新增 `adapters/codex/README.md` |
| 6 | layer_modification | 1 | 多处新增函数/分支 |
| 7 | database_logic_change | 0 | 无 |
| 8 | ddl_change | 0 | 无 |
| 9 | cross_module_impact | 0 | 同仓库单团队 |

合计 5 分 ⇒ 🟡 中等（3~5 档）。不触发硬下限（无 DB/API/跨库因素），评分结论无需抬升。

---

## 附录 B · 取证实测记录

**比对方法**：本仓库 166 文件 vs 临时副本 177 文件，逐文件 SHA256（排除 `.git`/`node_modules`/`__pycache__`）。结论 = 7 改 + 1 增 + 11 项测试产物。

| # | 文件 | 增/删 | 性质 |
|:--:|:--|:--:|:--|
| A1 | `engine/gate/gate-check.mjs` | +314/−27 | 判定面 |
| A2 | `hooks/gate-check.mjs` | +135/−17 | 协议层 |
| A3 | `scripts/install.ps1` | +199/−6 | 安装（v2.10.0） |
| A4 | `scripts/state-apply.py` | +12/−6 | 宿主枚举 |
| A5 | `scripts/run-gate-tests.mjs` | +422/−75 | 回归 |
| A6 | `scripts/run-state-tests.py` | +94/−8 | 状态回归 |
| A7 | `engine/startup/startup-protocol.md` | +3/−3 | 文档 |
| A8 | `adapters/codex/README.md` | 新增 175 行 | 文档 |

其余取证锚点（逐个文件实读）：

- `engine/gate/gate-check.mjs:811` —— `WATCHED_TOOLS` 不含 `apply_patch`
- `engine/gate/gate-check.mjs:113` —— 宿主白名单仅 codebuddy/claude
- `engine/gate/gate-check.mjs:118` —— 环境链无 `CODEX_PROJECT_DIR`
- `engine/gate/exempt-tables.mjs:29` —— 已含 `.codex/skills/iteration-workflow/`
- `scripts/install.sh:279` —— 仅 echo，不写 `hooks.json`
- `scripts/install.ps1:1121` —— `$nucleusSupported` 不含 codex
- `engine/governance/capability-map.md:117` —— 「门禁回归 48 例」旧口径

### V1 基线实测（2026-11-30，本仓 HEAD `480d0f4`）

| # | 口径 | TOTAL | ✅ | ❌ | SKIP |
|:--:|:--|:--:|:--:|:--:|:--:|
| 1 | 源仓库直跑（默认） | 87 | 87 | 0 | 15 |
| 2 | 源仓库直跑 `--ide codebuddy` | 87 | 87 | 0 | 15 |
| 3 | 安装态 `.codebuddy`（默认） | 102 | 102 | 0 | 0 |
| 4 | 安装态 `.codebuddy` `--ide codebuddy` | 102 | 102 | 0 | 0 |
| 5 | 安装态 `.claude`（默认） | 102 | 102 | 0 | 0 |
| 6 | 任一布局 `--ide claude-code` | 102 | 96 | 6 | 0 |

结论：

- **比对面取 #3（102/102/0/0）**；V2 必须在同一布局（`.codebuddy` 安装态）下复跑后与 #3 逐条比对。
- 源仓直跑的 15 SKIP 恰为 HOST/SHIM 组（`IS_PROJECT_LAYOUT=false`）⇒ 该口径**不能**证明宿主行为零回归。
- #6 的 6 例红（S8a-d / AD-A / AD-C）是 harness 已知口径限制，源码注释已自证：`--ide` 只在非项目布局注入 `GATE_HOST_IDE`。
  项目布局下显式传 `claude-code` 会把 state 直写判成「非本宿主侧」。**不得**作为回归依据。
- 布局复现要点：把仓库复制为 `<root>/.codebuddy/skills/iteration-workflow/`，**不带 `hooks/`**。
  带上 `hooks/` 会让 `resolveHook()` 命中 skill 自身 hooks，退回非项目布局；shim 另放 `<root>/.codebuddy/hooks/`。

**未复跑声明**：适配文档的「安装态 127 PASS」需 Codex 适配（102 + AP/CDX 组）后才出现，本仓当前无从复现；「state 75/75」仍未复跑。

> 2026-11-30 补：两项均已复现 —— Codex 适配安装态 127/127/0/0（附录 B·V5），state 75/75（附录 B·V6）。

### V2 结果（2026-11-30，只换 A1）

| # | 口径 | TOTAL | ✅ | ❌ | 逐条差异 |
|:--:|:--|:--:|:--:|:--:|:--:|
| 1 | 安装态 `.codebuddy`（默认） | 102 | 102 | 0 | 0 |
| 2 | 安装态 `.codebuddy` `--ide codebuddy` | 102 | 102 | 0 | 0 |

- 换入文件：`engine/gate/gate-check.mjs` 153,294 B → 163,546 B（sha16 `24A5A315…` → `4684821C…`），其余文件零改动。
- 逐条口径：`--json` 输出按 `id` 对账，102 条的 **id 集合 / exitCode / isPass 三项全等**，无新增、无消失、无判定翻转。
- 结论：A1 对既有两宿主**判定面零回归**，可进入 V3（`apply_patch` 语料）与 V4（shim 真机）。

### V3 结果（2026-11-30，独立语料）

| # | 组 | 例数 | 结果 |
|:--:|:--|:--:|:--:|
| 1 | 阶段面：04 放行 / 01 拦业务 / 01 放文档与 runtime / none 拦业务放文档 | 13 | ✅ 13 |
| 2 | 删除与移动：无 allow 拦 / 有 allow 放 / Move 源未登记拦 | 3 | ✅ 3 |
| 3 | state 直写（patch 改 `current_phase`） | 1 | ✅ 1 |
| 4 | 畸形载荷：缺 Begin/End、空包、未知操作头、空路径 | 5 | ✅ 5 |
| 5 | 路径逃逸：`..`、`/`、`\`、`C:`、项目外绝对、多文件混合 | 6 | ✅ 6 |

- 合计 **28 / 28 PASS**，无静默放行。harness = `_codex-adapter-tmp\_v3\run-v3.mjs`，与被测仓库自带的 AP 组互不依赖。
- 自带 AP 组另跑 21 / 21 PASS（含子目录 cwd、Skill 自身豁免、Move 目标拦截），两套语料在同一实现上一致。
- 本组补上了 AP 组未覆盖的六类：BOM+CRLF、`*** End of File`、盘符相对、项目外绝对路径、01-ADD、none 态。

### V4 状态（2026-11-30，未取得最终字节的真机证据）

| # | 尝试 | 结果 |
|:--:|:--|:--|
| 1 | `codex.exe exec`（`--trust`，无 stdin 重定向） | 9m18s 无副作用，进程卡在 stdin 读取 |
| 2 | `--dangerously-bypass-hook-trust` | 仍卡 stdin；随后 `ERROR: Reconnecting... 1/5` |
| 3 | 加 `< /dev/null` + `workspace-write` | 6m47s 内无任何工具调用，`gate-events.jsonl` 未生成 |

- **结论：本环境无法从独立 CLI 跑 V4**。`model_provider=magpie` 依赖 IDE 会话，standalone `codex.exe` 连不上；三轮均在模型阶段失败，未进入 Hook。
- 既有真机证据（`codex-e2e-20261130-1050`，同日 10:50~10:59）对应的是**较早版本**：impl 差 +75/−19、shim 差 +29/−12。
  差异性质已核：shim 的改动集中在**项目根解析与侧隔离**（`GATE_PROJECT_DIR` 优先、安装态不回落对侧），`emitCodexDeny` 的 deny-JSON 出口未变。
- 因此：**协议路径**（`exit 2` → fail-open / deny JSON → 真阻断）有旧版真机证据；**最终字节**的该项证据仍缺。
- 复跑前提：在 IDE 会话内（provider 可用）对 `_codex-adapter-tmp\_v4\proj` 执行一次 `apply_patch` 写入。
  验收判据：目标文件未落盘，且 `gate-events.jsonl` 出现 `kind=block`。
  该工程已就绪：`.codex/skills`（无 `hooks/`）、`.codex/hooks/gate-check.mjs`、`.codex/hooks.json`、`runtime` 固定 01 阶段。

### V4 复测（2026-11-30 17:47，仍未取得；但失败模式已拆开）

| # | 尝试 | 现象 |
|:--:|:--|:--|
| 1 | PowerShell 直调 `codex exec`（无 stdin 重定向） | 无输出即退出，日志停在 `Reading additional input from stdin` |
| 2 | PowerShell 重定向到文件后再读回 | 同上，证实卡在非交互 stdin |
| 3 | bash + `< /dev/null` | 进入会话头，随后 `ERROR: Reconnecting... 1/5` |

- 环境优于首次：`127.0.0.1:3425` 在听；`magpie` 与 IDE 的 `codex app-server` 进程均在运行；
  版本 `codex-cli 0.171.0-alpha.13.2`（与 A8 一致）；`_v4\proj` 在 config 中 `trust_level=trusted`。
- **关键区分**：首次两次「卡住」是 **stdin 问题**，不是模型问题 —— 加 `< /dev/null` 后立刻进到模型阶段。
- 仍失败的一环：standalone `exec` 在网关处中断；同一时刻 IDE 的 `codex` 进程与 `:3425` 有三条
  ESTABLISHED 连接 ⇒ 网关对 IDE 会话可用、对独立 exec 不可用（疑似会话或令牌绑定，未取证到根因）。
- 旁证：`codex debug` 只有 `models` / `app-server` / `prompt-input`，**无 hook 测试入口**；
  `codex doctor` 可运行，但会被本机程序黑名单截断（`sc.exe` 被拦），不能当诊断依据。
- 结论（**已被下一节推翻，保留作过程记录**）：当时判断「自动化侧没有模型无关的替代通道」。
  18:05 证明并不需要避开模型 —— 换一个未限额的模型即可跑通（见 V4 完成节），本节清单不再执行。

### V4 完成（2026-11-30 18:05~18:09，三条实证）

| # | 实验 | 接线 | 阶段 | 结果 |
|:--:|:--|:--|:--:|:--|
| 1 | 负向 | shim | 01 | 文件未落盘；审计 `kind=block`（阶段规则） |
| 2 | 正向 | shim | 04 | 首击 CONC 拦、重试放行，文件落盘 |
| 3 | fail-open | 直连实现层 | 01 | Codex 记 `PreToolUse Failed`，文件仍落盘 |

- 命题成立：**shim 的 deny JSON 真能阻断**（#1 文件不存在 + 审计原因「当前处于 01 阶段」）；
  **直连实现层的 `exit 2` 被忽略**（#3 文件落盘，审计同为 block）—— A2 的必要性由实测确认。
- **关键坑（新增，必须回流进 A8）**：`codex exec` **默认不执行项目 hooks**。不加
  `--dangerously-bypass-hook-trust` 时，0.171 与 0.172 各跑一次，hook 零调用、文件直接落盘
  —— 与痛点 3 同型的假绿。A8 §5 的验证步骤须补该 flag，并写明「不加 = 验不到门禁」。
- `--json` 事件流里**没有** hook 事件，只能看 stderr 的 `hook: PreToolUse` 与
  `Completed` / `Failed`；判据要按 stderr 取，不能只看 JSON。
- 默认模型 `workbuddy/deepseek-v4.1-flash` 返回 **429（额度耗尽）**，`Reconnecting 1/5` 就是它的重试；
  换 `workbuddy/hy4flash-free` 立刻可跑。此项解释了此前所有「连不上 provider」的表现。
- 直连实现层会按 env/cwd 取项目根：首测读到我 shell 的 `CODEBUDDY_PROJECT_DIR`（0003，且有开闸标记）
  ⇒ 被 bypass 放行；清空 env 后才复现真 fail-open。**这反证了 shim 设定 `GATE_PROJECT_DIR` 的必要性**。
- CONC 并发写保护对 `apply_patch` 同样生效（#2 首击被拦），印证 Q5 对 `:839` / `:744` 的修订是必须的。
- 现场已还原：`hooks.json` 回 shim、`ACTIVE`/`state` 回 01、探针文件删除；
  审计留 `_v4\proj\.codex\temp\gate-events.jsonl`（副本 `_v4\v4-gate-events-final.jsonl`）。

### V5 安装三探针（2026-11-30，Windows，`install.ps1 -Ide codex`）

| # | 探针 | 动作 | 结果 |
|:--:|:--|:--|:--|
| 1 | 干净安装 | 空目录直跑 `-Ide codex` | exit 0，注册校验通过 |
| 2 | 重复安装 | 同命令再跑一次 | exit 0，SHA256 不变 |
| 3 | 非法 JSON | 改写 `{bad` 后重跑 | exit 1，备份保留，未重建 |

- 样本：`_codex-adapter-tmp\_v5\clean`；安装源 = 临时副本 `…-20261130-095513`。
- `hooks.json`（790 B，sha256 `9c1522a2…c32cd2f`）注册 `hooks.PreToolUse[].hooks[].command` =
  `node "<工程根>\.codex\hooks\gate-check.mjs"`，`matcher=.*`、`timeout=15`，指向本工程绝对路径。
- 未触发「手填 manifest」分支：安装器自动由 template 建 manifest 并 bootstrap（`specs_dir` 空 → `.codex/specs`）。
- 干净目录也会产出**空**的 `.codex.backup.<ts>`（Step 1 先建 IDE 目录、Step 2 再备份）；三次运行共 3 个。
- 非法 JSON 分支符合设计：`hooks.json.bak-20261130-164104` 落盘（内容即 `{bad`），原文件未被重写。
- 探针后已用运行前快照还原 `hooks.json`，SHA256 回到 `9c1522a2…`，目录保持可用。

**★ 口径警示（本次最重要的发现）**：执行 shell 继承了 IDE 注入的 `CODEBUDDY_PROJECT_DIR` /
`CLAUDE_PROJECT_DIR`（指向 0003 项目），回归器把 env 当项目根优先 ⇒ 串到对侧路径。同一安装态下：

| 环境 | TOTAL | ✅ | ❌ | SKIP |
|:--|:--:|:--:|:--:|:--:|
| 带 IDE 注入（PowerShell 口径） | 111 | 111 | 0 | 16 |
| 带 IDE 注入（bash 口径） | 113 | 92 | 21 | 14 |
| 清空两变量（两 shell 一致） | 127 | 127 | 0 | 0 |

- V5 采纳 **127/127/0/0（SKIP 0）**：只有 SKIP 为 0 才是全量口径（回归器自己的提示）。
- 带 env 的两种结果彼此都不一致，且 SKIP≠0 或 AP 组全红 ⇒ **均不得作验收依据**。
- 安装器 Step 8 自检同样继承该 env，它打印的 `111 PASS` 属「非全量口径的绿」，不等于 127。
  该项属回归器取根优先级问题（与适配改动无关），已在「待办与风险」登记。

### V6 状态脚本回归（2026-11-30）

| # | 口径 | 实测 | 结论 |
|:--:|:--|:--|:--:|
| 1 | `_v4\proj` 安装态（A1~A8 全在，runtime 固定 01） | 75 passed / 0 failed | ✅ |
| 2 | 宿主解析 T29a~T29f（含 `codex-cli` 别名） | 6 / 6 PASS | ✅ |
| 3 | 未知宿主 fail-closed（清空 env + `GATE_HOST_IDE=bogus`） | rc=2 | ✅ |

- 命令：`cd _v4\proj && python .codex/skills/iteration-workflow/scripts/run-state-tests.py`，未退回副本根跑。
- 75/75 为**首次实测**；适配文档所称「基线 75/75」此前只是引用，现已落到实测。
- T29 六例覆盖：宿主注入 / 别名归一 / 脚本自位置 / `sync-runtime` 发现 / `CODEX_PROJECT_DIR` / 双 env 优先级。
- 未知宿主探针把脚本副本放在中性路径 `_v6probe/a/b/scripts/`，使四级解析全空，确认「不猜一侧」而非回落。

### V7 文档数字与安装说明（2026-11-30）

| # | 文件 | 改动 | 校验 |
|:--:|:--|:--|:--|
| 1 | `capability-map.md` | 门禁回归 48 例 → 87/102/127 三口径 | doc_lint 0/0 |
| 2 | 同上 | 状态机回归 T1~T26 → T1~T29（75 例） | doc_lint 0/0 |
| 3 | `README.md` | 新增中英「Codex 宿主」安装段 | doc_lint 0/0 |
| 4 | `README.md` | 存量版式：8 条 ERROR 真修 + 3 处旗帜 emoji + 长行折行 | doc_lint 0/0 |

- 三口径写法：`87 源仓 / 102 两宿主安装态 / 127 Codex 适配态（全量看 SKIP=0）`；
  同时删除「48 例」与「157/157」两个历史数字，避免继续漂移。
- README 边界三条：仅 Windows；`install.sh` 未接入 `hooks.json`（Linux/macOS 无 Hook 门禁）；
  注册随回流生效 —— 当前 HEAD 只复制 hook 文件、不写注册项，段落里显式标注该状态。
- doc_lint 收口口径（如实记录）：基线 **10 E / 71 W**。ERROR 全部真修；存量 WARN 按版式规范
  （`doc-style-guide.md:5`「ERROR 必修，WARN 人工判断」）用单规则豁免收口：
  `capability-map` → `allow D1,D4`，README → `allow D1,D13`，理由写在两文件内注释。
- 豁免的两类属结构性冲突，非偷懒：英文按字符计长 60 必超（同格中文合规）；ASCII 框图为示意、
  目录树为文件结构，改 Mermaid 会失真。
- 复验：`python scripts/doc_lint.py README.md engine/governance/capability-map.md
  design/codex-adapter-backport.md` ⇒ ERROR 0 / WARN 0。

---

## 附录 C · 复述确认与追问记录

- **用户原话 1**：「先落档，在未经过方案验证的情况下不可以直接移植。」
- **复述**：产物形态 = 方案文档；本迭代 04 阶段开工前必须先有 §5.1 的验证结论，禁止拿临时副本直接覆盖本仓库代码。
- **用户原话 2**：「转成七阶段迭代下的 01-需求。」
- **复述**：本文按 `engine/templates/phase-01-需求记录.md` 结构改写，落 `design/`（CONTRIBUTING §5），迭代 ID `2026-11-30-001`，下一步 02-需求评审。
- **用户原话 3**：「先逐项裁决 Q1~Q5。」→ 随后明确「我们一个一个来裁决」。
- **复述**：Q1~Q5 改为**逐项过**：每项先给取证与选项，用户确认一项再进下一项；
  Agent 取向只作「建议」留在 §6，不预先写成「已决议」。
- **已作废**：曾按批量口径把 Q1~Q5 一次性回填「已决议」，用户要求逐项后已撤回。

---

## 附录 D · 变更记录

| 日期 | 内容 |
|:--|:--|
| 2026-11-30 | 首版：草稿转 01-需求结构，补评分/判据/决议 |
| 2026-11-30 | 已登记 0003 项目需求台账 **REQ-022**（待排期，不授权移植） |
| 2026-11-30 | V1 基线实测完成：源仓 87/87/15 SKIP；安装态 102/102/0/0（附录 B·V1） |
| 2026-11-30 | V2 通过：只换 A1 后两口径仍 102/102/0/0，逐条零差异（附录 B·V2） |
| 2026-11-30 | V3 通过：独立语料 28/28 + 自带 AP 组 21/21（附录 B·V3） |
| 2026-11-30 | V4 未取得最终字节真机证据：CLI 连不上 provider；旧 e2e 为早期版本（附录 B·V4） |
| 2026-11-30 | V5 通过：三探针全过；全量口径 127/127/0/0（附录 B·V5） |
| 2026-11-30 | V6 通过：state 回归 75/75，未知宿主 rc=2，T29a~f 全 PASS（附录 B·V6） |
| 2026-11-30 | V7 完成：三口径 + README Codex 段，doc_lint 0/0（附录 B·V7） |
| 2026-11-30 | Q1~Q5 改为逐项裁决：批量结论撤回，仅保留取证与建议 |
| 2026-11-30 | Q1 决：不平权；加补救一（文档手工注册模板）、补救二（`install.sh` 提示改警告） |
| 2026-11-30 | Q2 决：`adapters/codex/README.md` 入库不分发（Step 3 不加分支） |
| 2026-11-30 | Q3 决：不做 Codex 冷启动微核，Step 7 维持跳过 codex |
| 2026-11-30 | Q4 决：本迭代不做 Team 等待门禁；替代方案 ①~③ 另立调研（§6.1） |
| 2026-11-30 | Q5 决：`gate-protocol.md` 同批改，实测 3 处（订正原「两处」）；Q1~Q5 全收口 |
| 2026-11-30 | V4 复测：网关仍拒独立 exec；确认「卡 stdin」与「模型失败」是两件事（附录 B·V4 复测） |
| 2026-11-30 | V4 完成：shim 拦截 / 直连 fail-open / 04 放行；发现 exec 默认不跑 hook |
