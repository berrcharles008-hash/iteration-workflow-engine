# 阶段一：01-需求分析与设计

**前置步骤**：
1. **step-0-init-state**（仅新迭代首次进入时执行）：创建 `runtime/{ITERATION_ID}.state.yaml` + 写入 `runtime/ACTIVE` + 创建迭代目录结构 + 更新 README 迭代清单。详见 `phase-steps.md` §阶段一步骤清单。
  - 立项后台账该条：状态 → 已排期，关联迭代列写本迭代全名（权威源 `{{SPECS_DIR}}/待排期需求登记.md`）。
2. 读取 `{{SPECS_DIR}}/` 下的项目上下文文件清单（详见 `project/context-conventions.md` → 一、项目上下文文件清单）获取项目上下文 + 读取 `{{KB_DIR}}/` 下的 L1/L2/L3 知识库。
   - 知识库**不存在** → 执行 `python scripts/gen-knowledge-base.py` 生成
   - 知识库**过时** → 执行 `python scripts/gen-knowledge-base.py --check` 检测（**只读，任何阶段可跑**）
     - ★ **FIX-23（2026-09-20）**：`docs/knowledge-base/` 已加入 01-03 放行表 ⇒ 本阶段**可**刷新知识库。
     - 检出"过时/缺失"时的处置：**直接 `--force` 刷新**（`python …` 命令按纯读放行、脚本内写文件不经门禁，
       ★ 2026-09-20 实测：03 阶段 `--check` 正常执行）
     - 若 Bash 被判为危险命令而拦 ⇒ 提示用户开逃生口，或留待 **06 阶段** `step-2-5-kb-refresh`（无条件 `--force`）刷新
     - 刷新后仍应就关键改动点**实地核实**，不把 L1/L2 当唯一事实源
3. **模式库前置注入（B6）**：读取 `project/lessons-learned.md`「活跃模式」区**全量**注入上下文
   ——防"AI 不知道自己不知道什么"导致的历史教训重演；
   - **数量以机器统计为准**（`runtime/check-distill.mjs` 实测 ACTIVE 值，勿写死静态数字）。【v2：评审 C-09】
   - **退出码必须读（2026-11-05 BATCH-B）**：`0` = 未越线；`3` = 活跃超阈值 ⇒ **本窗口必须蒸馏**（`engine/governance/lessons-learned.md` §七）；
     `1` = 工具故障（文件不可读/结构变更）⇒ 修工具或登记 `runtime/TOOLING-TODO.md`，**不得**当作超阈值去搬条目。
     只抄 `ACTIVE=` 数字而不看码 = 红灯无人消费，本条与 §七 的触发条件就此脱钩。
   - **安全阀（v2，评审 C-11；★ 2026-11-04 改截断方向）**：≤20 条 且 ≤10K 字符；超限**从头截断（保留尾部 = 编号最大/最新的条目）**并在记录中提示"已截断头部"。
    - 理由：活跃表按编号**升序**排列，尾部即**最新**条目；从尾截会先丢掉最该被看到的教训（旧口径"截断尾部"与"注入最新教训"的意图相反）。
    - 同步面（2026-11-04 已核）：`engine/governance/lessons-learned.md`、`engine/context/context-discipline.md` 无同口径表述，仅本处需改。
   - 活跃区为空 ⇒ 静默跳过；注入后在 `01-需求记录.md` 结论摘要区记录"模式注入：N 条（P-xxx…）"。
   - ★ 一次性（仅进入 01 时），**不进核心必读 4 个**；读取量约 30 行，不破单轮 ≤500 行红线。
   - ★ **超阈值时本窗口执行蒸馏**（`engine/governance/lessons-learned.md` §七）：01-03 窗口 skill 全目录已豁免 ⇒ **免开闸**；仅 none 态需开闸（2026-10-14 澄清）。

**目标**：明确需求范围、梳理现状、识别痛点、产出需求文档。

**产出**：
- 通用需求：`01-需求分析与设计/01-需求记录.md`（模板：`phase-01-需求记录.md`，🟢简单用 `phase-01-需求文档-lite.md`，优先级见启动协议 §模板解析优先级）
- **Bug 类需求**：`01-需求分析与设计/01-需求记录.md`（模板：`bug-requirement-template.md`，优先级见启动协议 §模板解析优先级）
  - 判断标准：迭代标题含"修复"/"Bug"/"fix"关键词，或需求描述为"XX异常/XX不对/XX报错"
  - Bug 模板必须包含：根因分析、影响范围、修复方案、验证方式

> **版式纪律**：产出文档须遵循 `engine/domain/doc-style-guide.md`（表格 ≤6 列、单元格 ≤60 字、结论前置、过程进附录）；生成后自检 `python scripts/doc_lint.py <文件>`（ERROR 必修）。

**引擎基线（F1，01 收口一次性）**：`python scripts/state-apply.py freeze-set [--phase NN]` 记冻结面
（`engine/` `scripts/` `project/` `hooks/` `skill/` 五根位，键为与根位无关的逻辑前缀）的 sha16 + 仓库 `commit`。
基线语义 = **首次触碰引擎之前**：01-03 免开闸窗口内若已改引擎，须在 04 首次写盘前补跑，不补则基线失真；
错过该时点 ⇒ 本迭代 F1 降级为仅登记 `commit`（不做逐文件漂移归因）。

**交付标准**：用户确认需求文档无误，明确表示"需求分析完成"或"进入需求评审"；**文档版式自检 ERROR 0**（`python scripts/doc_lint.py <文档>`）
★ 等待方式（A/B/D + 时限/退化）见 `engine/collab/waiting-protocol.md`。

### 步骤清单（进入阶段时写入 phase_steps）

| 步骤ID | 步骤名称 | 强制 | 触发条件 |
|--------|---------|:--:|---------|
| step-0-init-state | 创建 state.yaml + 写入 ACTIVE | ✅ | 新迭代（首次进入 01） |
| step-1-read-specs | 读取Spec活文档获取项目上下文 | ✅ | 始终 |
| step-1-5 | 模块范围定位（读L1总览+匹配相关L2模块） | ✅ | 始终 |
| step-1.6-dir-diff | 迭代开始目录对比（scan后端BLL+前端pages → 对比L1模块列表 → 输出+/-/~差异） | — | 始终 |
| step-2-classify | 判断需求类型（Bug类/功能类），选择对应模板 | ✅ | 始终 |
| step-2-5 | 闭环追问（复述确认 → 动态追问 → 5W2H 兜底） | ✅ | 始终 |
| step-2-6 | 共享语言建立（生成CONTEXT.md术语映射快照） | ✅ | 始终 |
| step-2-7-estimate | 初估（类型基线） | — | 始终（🟢 `mandatory=false`，按 `complexity-scoring.md` §二） |
| step-3-output | 生成01-需求记录.md | ✅ | 始终 |
| step-4-user-confirm | 用户确认需求文档 | ✅ | 始终 |

### step-1.6-dir-diff 详细说明

> 每次迭代开始时（phase-01 step-1），扫描实际目录结构与 `{{KB_DIR}}/L1-overview.md` 模块列表对比，检测模块新增/删除/重命名。

**执行流程**：
1. **Scan** 后端 `{{backend_layers.bll.dir}}/` + 前端 `{{frontend_layers.page.dir}}/` 目录，提取模块级目录清单
2. **对比** `{{KB_DIR}}/L1-overview.md` 中的模块列表
3. **输出差异**：
   - `+` 新增模块（目录存在但 L1 未收录）→ 提醒用户执行 gen-l1 更新
   - `-` 删除模块（L1 收录但目录不存在）→ 标记待清理
   - `~` 目录变化（模块名相同但文件数或子目录变化）→ 提醒 L2 wiki 可能过时
4. **★ 知识库陈旧处置**（发现任一差异时执行）：
   ```
   python scripts/gen-knowledge-base.py --check          # 确认过时范围（含文件指纹比对）
   python scripts/gen-knowledge-base.py --force          # 刷新（01-03 已放行 docs/knowledge-base/ · FIX-23）
   # 或精准刷新：--level L2 --force --module {变化模块名}
   ```
   - ★ **FIX-23（2026-09-20）**：`docs/knowledge-base/` 已加入 01-03 放行表 ⇒ "发现差异即自动刷新、
     不需用户确认"**恢复可执行**。
   - **01/02/03 阶段的动作**：`--check` → 有差异即 `--force` 刷新（`python` 命令按纯读放行；
     脚本内部写文件不经门禁 ★ 实测 03 阶段可跑）。
   - ★ **与 04 / 06 的口径区别（勿混）**：01-03 刷新的定位是「**读前兜底**」—— 有**消费者**
     （01/03 探索随即要读 L1/L2），刷完立即被读，投入合理；04 末代码未经验证且**无消费者**
     （05/06 不读 L1/L2）⇒ 04 **禁止**刷新（见 `phase-04.md` §知识库刷新）。**最终态一律以 06
     `step-2-5-kb-refresh` 的无条件刷新为准**，01-03 的中间态不得当作"最终产物映射"。
   - 若 Bash 被判危险命令而拦 ⇒ 提示用户开逃生口，或留待 **06** 无条件刷新。
   - 刷新后本轮探索仍应就关键改动点实地核实，**不把 L1/L2 当唯一事实源**。

**L1 覆盖规则**（决议F）：
- `auto-generated: true` → 可被 gen-l1 自动覆盖更新
- `auto-generated: false` → 仅人工编辑，Agent 仅输出差异建议，不覆盖
- step-1.6-dir-diff 永不自动覆盖 `auto-generated: false` 的 L1

**输出格式**：
```
🔍 目录对比结果：
+ 新增模块：ModuleName1 (path/to/dir)
- 删除模块：ModuleName2 (L1收录但目录不存在)
~ 目录变化：ModuleName3 (文件数 15→18)
→ 建议：执行 `python scripts/gen-knowledge-base.py --level L1` 更新 L1-overview.md
```

### step-2-5 详细说明：闭环追问（复述确认 → 动态追问 → 5W2H 兜底）

> 在 step-2-classify（判断需求类型）之后、step-3-output（生成需求文档）之前执行。

**目的**：通过结构化追问消除需求理解偏差，避免需求理解不到位导致后续阶段返工。

**执行流程**：
0. **复述确认（A1）**：Agent 先用自己的话复述核心意图（做什么 / 为谁做 / 关键约束），
   请用户确认无偏或纠正；**未获回应前不进入追问**。复述与确认结果记入 `01-需求记录.md` 附录 C。
   - 复述内容可直接复用「结论摘要」草稿（防两套话术）。【v2：评审 C-02】
   - 🟢 简单需求豁免本步（标准版记入附录 C；🟢 走 lite 模板时无需记录）；Bug 类保留（现象/影响面复述价值高）。
1. **动态追问（主路径）**：基于复述与用户回答，逐轮追问"本轮回答新暴露的模糊点"——
   新术语 / 新角色 / 新数据 / 新边界，四类任一出现即继续追问；无新暴露即收敛。
   **上限**：每轮 ≤3 问（超 3 个模糊点取影响最大者优先）。【v2：评审 C-03】
2. **5W2H 兜底校验（下限）**：追问收敛后按七维度逐维校验：已覆盖 或 明示"不适用"。
   - WHO（相关人员）/ WHAT（具体内容）/ WHY（为什么）/ WHEN（时间）/ WHERE（范围）/
     HOW MUCH（量级）/ HOW（约束与参考）
3. 问题清单 + 复述确认结果写入「附录 C · 复述确认与追问记录」
4. 用户逐项确认/补充
5. 将用户答复合并到需求文档正文

**完成条件**：复述已获用户确认（或纠正）+ 动态追问已收敛（无新暴露模糊点）+ 5W2H 七维兜底校验完成（每维：已确认 或 明示"不适用"）。

**回退机制**：若闭环追问（动态追问 / 5W2H 兜底）改变需求类型（Bug→功能新增、🟢→🔴），回退到 step-2-classify 重新分类。

### step-2-6 详细说明：共享语言建立（生成 CONTEXT.md）

> 在 step-2-5（闭环追问）之后、step-3-output（生成需求文档）之前执行。

**目的**：在需求分析阶段就建立术语映射，避免到 06 归档阶段才发现术语不一致导致理解偏差。

**执行流程**：
1. Agent 从 `{{KB_DIR}}/L3-glossary.md` 和 Spec 活文档提取本次迭代涉及的术语
2. 生成 `{{SPECS_DIR}}/iteration-context/{ITERATION_ID}-context.md`（迭代范围子集快照）
3. 用户确认术语映射

**生成时机**：01 阶段 Agent 自动提取生成初稿。03 阶段可修正，**修正确认后写入只读声明**。04 起不可修改。

**文件位置**：`{{SPECS_DIR}}/iteration-context/{ITERATION_ID}-context.md`（相对于项目根目录）。

**模板结构**：
- 迭代目标（一句话）
- 涉及模块（后端/前端）
- 术语映射表（需求用词 → 代码命名 → 来源）
- 接口/实体/页面子集
- 来源 Spec 文件
- 只读声明（04 起不可修改）

**读取优先级**（按阶段区分，消除自循环）：
- 01 step-1/2（需求分析中）：`{{KB_DIR}}/L3-glossary.md` → Spec 活文档（CONTEXT.md 尚未生成）
- 01 step-2-6 完成之后：CONTEXT.md 已生成，后续步骤可读取
- 03+（技术方案起）：CONTEXT.md → `{{KB_DIR}}/L3-glossary.md` → Spec 活文档

### step-2-7-estimate 详细说明：初估（类型基线）

> 在 step-2-6（共享语言建立）之后、step-3-output（生成 01-需求记录.md）之前执行；`mandatory` 取值以 `complexity-scoring.md` §二为准（🟢=`false`、🟡/🔴=`true`）。

**目的**：需求定稿时给出工作量区间，供 03 复估收窄 + 看板偏差对账（口径 = Agent 净工时 = Σ 单轮 elapsedMs，**不含**会话等待/挂起，与看板「实际」同口径；墙钟含等待仅作参考列，不参与偏差）。

**执行流程**：
1. **打类型标签**：按 04 任务清单的文件分布占比最大者取 4 类之一 —— `page`（页面）/ `backend`（后端接口流程）/ `engine`（引擎工具门禁）/ `defect`（缺陷修复）；
2. **查基线**：读 `runtime/metrics/estimate-baseline.json` 的 `calibers.log.types[{类型}]`（顶层 `types` 即 log 口径，二者等价）；类型样本 < `sample_gate`(5) ⇒ 回退 `calibers.log.global` 并标注「回退全局」；**log 口径 global 仍 < gate（分位为 null）⇒ 转人工估值并标注「log 口径 n<N，无分位」**；★ 不得跨口径借用 `calibers.old`（旧源口径仅供对比）；`p10`/`p90` 已输出但暂不参与取值（`lo`=`p25`、`hi`=`p75` 不变）；
3. **写 5 字段（stage="01"）**：`estimate_net_h` = 类型 `median`；`estimate_lo` = `p25`；`estimate_hi` = `p75`；`estimate_stage` = `"01"`；`estimate_basis` = `"{类型}:{规模档}"`（规模档人工登记，本期不做自动抽取）；
4. 初估值记入 `01-需求记录.md`；03 覆盖写后**不回改** 01 记录。

**锚点登记（H3，2026-11-25 起强制）**：读 `estimate-baseline.json` 的 `calibers.log.types[{类型}]` 与近 5 个同类迭代
（`iterations[]` 逐行带 `caliber`，**只取 `caliber="log"` 的行**）`net_h`，在 `01-需求记录.md` 写一行「预估锚点：同类历史实际中位 X h（n=N，P25/P75 = a/b）」；
本次估值偏离该中位 >50% 时须在同一行写明理由（如「含跨仓回流」「首做无先例」）。
无锚点且无数值的 01 记录视为 step-2-7 未完成。

**写入通道**（`state-apply.py patch` 只覆盖**已存在**顶层键 ⇒ 新增键无命令通道）：
1. **首写**：用文件工具改 **canonical** state（`.claude/skills/iteration-workflow/runtime/{迭代ID}.state.yaml`）插入上述 5 键；
2. **触发同步**：紧跟一条**会实际写盘**的命令完成「双副本 + ACTIVE + validate」同步（如 `python scripts/state-apply.py task-done --id <刚完成的 T 编号>`、`summary --text "…"`、或 `patch`）。
   ★ 2026-10-14 实跑教训：对**已是 completed** 的步骤执行 `step-complete` 会走「无需变更（幂等）」分支、**提前返回而不落盘** ⇒ canonical 侧新键不会同步到 IDE 侧（`validate-state.py` 读的是 IDE 侧，故会「假绿」）；
3. **收口**：`python scripts/validate-state.py` → [R9] `check_estimate` ERROR 0。

**基线重建**（路径相对引擎根）：`node runtime/metrics/gen-estimate-baseline.mjs`（无 `--force` 且当日已生成 ⇒ 跳过；重算才加 `--force`）。★ `refresh-metrics` 成功尾巴已自动 `--force` 重建（失败只 warn），本命令手动跑仅用于调试或改口径常量后。

**引号陷阱（★ 落盘纪律）**：`estimate_stage` 必须带引号写为 `"01"` / `"03"` —— 未加引号时 YAML 解析为 int `1`/`3`，[R9] 按 §3.3 逐字判红（命令通道 `state-apply.py set_scalar` 默认 `quote=True`，不产此坑）。
