# 七阶段步骤清单（集中维护）

> 从 `workflow-engine.md` 提取。本文件是所有阶段步骤清单的**唯一真相源（Single Source of Truth）**。
> 进入阶段时 Agent 从本文件提取对应阶段的步骤，写入 `state.yaml` 的 `phase_steps`。
> 回退阶段时从本文件获取默认步骤清单（见 [../state/state-protocol.md](../state/state-protocol.md) §5.2）。
> ★ **「强制」列与「触发条件」列仅为引用展示**：`mandatory` 的唯一权威源 = `complexity-scoring.md` §二（SKILL.md 原则 12 附注）；本文件不重复默认值语义，冲突时以该表为准。
> ★ **判据不在此文件**：`exit_criteria` / `pack_inputs` 的唯一机器可读源为 `engine/flow/node-spec/<phase>/<step-id>.yaml`（见 `design/m1-resume-contract.md` §2）；本文件只保留人读步骤与引用。
> 判据定义校验：`python scripts/validate-node-spec.py`（M1；定义文件在 `engine/flow/node-spec/<phase>/<step-id>.yaml`）。

---

## 阶段一：01-需求分析与设计

| 步骤ID | 步骤名称 | 强制 | 触发条件 |
|--------|---------|:--:|---------|
| step-0-init-state | 创建 state.yaml + 写入 ACTIVE | ✅ | 新迭代（首次进入 01） |
| step-1-read-specs | 读取Spec活文档获取项目上下文 | ✅ | 始终 |
| step-1-5 | 模块范围定位（读 L1 总览 + 匹配相关 L2 模块） | ✅ | 始终 |
| step-1.6-dir-diff | 迭代开始目录对比（scan 后端 BLL + 前端 pages → 对比 L1 模块列表 → 输出 +/-/~ 差异） | — | 始终 |
| step-2-classify | 判断需求类型（Bug类/功能类），选择对应模板 | ✅ | 始终 |
| step-2-5 | 闭环追问（复述确认 → 动态追问 → 5W2H 兜底） | ✅ | 始终 |
| step-2-6 | 共享语言建立（生成 CONTEXT.md 术语映射快照） | ✅ | 始终 |
| step-2-7-estimate | 初估（类型基线） | — | 始终（🟢 `mandatory=false`，按 `complexity-scoring.md` §二） |
| step-3-output | 生成01-需求记录.md | ✅ | 始终 |
| step-4-user-confirm | 用户确认需求文档 | ✅ | 始终 |

### step-0-init-state 详细说明

> **根因修复**：此前协议 `../state/state-protocol.md` §二规定了"新建迭代必须创建 state.yaml + ACTIVE"，但执行流程文件中未将其列为阶段步骤，导致 Agent 遗漏。
> 
> 执行要求：
> 1. 创建 `runtime/{ITERATION_ID}.state.yaml`，写入 `iteration_id`、`iteration_status: "in_progress"`、`current_phase: "01"`、`phase_status: "in_progress"`、初始 `phase_steps`、`phase_history`、`blockers: []`
> 2. 写入 `runtime/ACTIVE` → `{ITERATION_ID}`
> 3. 创建 `docs/iterations/{ITERATION_ID}/` 目录结构（01-07 子目录）
> 4. 更新 `docs/iterations/README.md` 迭代清单

---

## 阶段二：02-需求评审

| 步骤ID | 步骤名称 | 强制 | 触发条件 |
|--------|---------|:--:|---------|
| step-1-review | Agent以reviewer视角审阅，提出问题 | ✅ | 始终 |
| step-1x-review | 外部模型审查（优先）+ 降级Agent审查 | — | 🔴（应执行）/ 🟡（可选）/ 🟢（跳过）；`mandatory=false` |
| step-2-user-resolve | 用户逐项确认或驳回问题 | ✅ | 始终 |
| step-3-output | 生成02-需求评审.md | ✅ | 始终 |
| step-4-review-gate | 写入评审门禁结果到 state.yaml | ✅ | 始终 |
| step-5-user-confirm | 用户确认"评审通过" | ✅ | 始终 |

> ★ 上表用户确认类步骤（step-2-user-resolve / step-5-user-confirm 等）的等待方式（A/B/D + 时限/退化）见 `engine/collab/waiting-protocol.md`。

**step-4-review-gate 执行要求**：
- 读取 `02-需求评审/02-需求评审.md` 的结论复选框
- 映射到 `review_gate.result`：
  - "通过（无修改意见）" → `"passed"`
  - "通过（有修改意见，已记录）" → `"conditionally_passed"`
  - "不通过，需重新设计" → `"rejected"` + `rejection_reason`
- 写入当前迭代 `phase_history` 中 phase "02" 条目的 `review_gate` 字段

---

## 阶段三：03-技术方案

| 步骤ID | 步骤名称 | 强制 | 触发条件 |
|--------|---------|:--:|---------|
| step-1-explore | 代码探索（含六步定位漏斗子步骤 `step-1.1` ~ `step-1.6`） | — | 按需 |
| step-3-rescore | 复杂度复评（用探索所得实际文件清单重算；03 **必经**） | ✅ | 始终 |
| step-2-output | 产出技术方案文档 | ✅ | 始终 |
| step-3-self-review | 自主审查L1/L2（关键符号验证） | ✅ | 始终 |
| step-3x-cross-review | 独立Agent交叉审查L1/L2 | ✅ | 🟡🔴 |
| step-3-5-reestimate | 复估（收窄） | — | 始终（step-2-output 后；🟢 `mandatory=false`，按 §二） |
| step-4-review-gate | 评审边界与通过标准检查（4项） | ✅ | 始终 |
| step-5-fix-verify | 修复验证（3项） | ✅ | 审查发现问题后 |
| step-5-review-gate-result | 写入评审门禁结果到 state.yaml | ✅ | 始终 |
| step-6-user-confirm | 用户确认方案通过 | ✅ | 始终 |

> ★ 本阶段用户确认类步骤的等待方式（A/B/D + ask.js 登记铁律）见 [../collab/waiting-protocol.md](../collab/waiting-protocol.md)。

**step-5-review-gate-result 执行要求**：
- 在 step-5-fix-verify 完成后（或跳过时）、step-6-user-confirm 之前执行
- 读取 03 方案评审结论（4 项检查 + 自主审查）
- 映射到 `review_gate.result`：
  - 4 项检查全部通过 → `"passed"`
  - 任一检查发现致命问题 → `"rejected"` + `rejection_reason`
- 写入当前迭代 `phase_history` 中 phase "03" 条目的 `review_gate` 字段

---

## 阶段四：04-开发实现

| 步骤ID | 步骤名称 | 强制 | 触发条件 |
|--------|---------|:--:|---------|
| step-0-sql-gen | 数据库脚本生成 | ✅ | 03-技术方案中有 DDL/DML 变更 |
| step-0-sql-review | 脚本审查 | ✅ | step-0-sql-gen 完成 |
| step-0-sql-exec | 脚本执行 | ✅ | step-0-sql-review 通过 |
| step-1-task-list | 任务清单生成 | ✅ | 始终 |
| step-1-5-review | 任务清单审查（自审） | ✅ | 始终 |
| step-1-5x-cross-review | 独立Agent交叉审查任务清单 | ✅ | 🟡🔴 |
| step-1-6-user-confirm | 用户确认任务清单通过 | ✅ | 始终 |
| step-3-team-code | Team 编码 | — | step-1-6-user-confirm 完成 |
| step-4-csproj | csproj 注册 | ✅ | 有新增/删除 C# 文件 |
| step-5-build | 编译验证 | ✅ | 有 C# 变更 |
| step-5-6-complexity-actual | 复杂度实际值回填（Step 5.6，仅记录不改等级） | ✅ | 始终（🟢 可简写） |
| step-6-spec | Spec 合规验证 | ✅ | 🔴复杂级 + 有 ADDED 文件 |
| step-7-code-review | 代码审查 | ✅ | 始终 |
| step-fix-1-register | 缺陷登记（写入 `defects[]` + 与 05 报告对账） | — | 存在 `open` 缺陷且 `design_changed=false` |
| step-fix-1-5-handoff | 缺陷修复交接卡生成（★ 短会话前置；卡片字段与落盘路径见 `phase-04.md` Step F §F0） | — | step-fix-1-register 完成 |
| step-fix-2-code | 缺陷修复编码（含 csproj 注册） | — | step-fix-1-5-handoff 完成 |
| step-fix-3-build | 缺陷修复构建验证（涉后端码必须 `/t:Rebuild`；★ 命令禁 `>` / `2>&1` 重定向） | — | step-fix-2-code 完成 |
| step-fix-4-regress | 失败用例回归（含动作链用例） | — | step-fix-3-build 完成 |
| step-fix-5-reclose | 缺陷关闭（置 `fixed`）并回 05 | — | step-fix-4-regress 通过 |

> ★ 本阶段用户确认类步骤的等待方式（A/B/D + ask.js 登记铁律）见 [../collab/waiting-protocol.md](../collab/waiting-protocol.md)。
>
> 进入阶段时，Agent 根据实际触发条件选择性写入 phase_steps（如无 SQL 变更则 step-0-* 设为 `not_applicable`）。
>
> ★ **缺陷修复窗口（2026-09-23 DEFECT-1 新增）**：`step-fix-1-register` ~ `step-fix-5-reclose` **六步**（含 2026-10-12 新增的 `step-fix-1-5-handoff`）**挂 04 阶段**，仅当「存在 `open` 缺陷且 `design_changed=false`」时写入 `phase_steps`（`mandatory=false`）。收口后回 05，**既有用例结果保留**（见 `../state/state-protocol.md` §5.3）。
> ★ **禁止**再自造游离步骤块 —— 历史 `phase_steps_04_d1fix`、`step-d18-*` 均未被本 SSOT 收录，导致审计与一致性检查看不见修复过程。

---

## 阶段五：05-测试验证

| 步骤ID | 步骤名称 | 强制 | 触发条件 |
|--------|---------|:--:|---------|
| step-0-baseline-05 | M1 基线记录（baseline-set --phase 05） | ✅ | 始终 |
| step-0-frontend-build | 前端构建验证 | ✅ | 涉前端变更 |
| step-0-5 | 合规检查（4 条通用规则：路径一致性 / 镜像面自洽〔本侧；跨侧 version 仅报告〕/ Markdown 结构 / 跨文档引用） | ✅ | 始终 |
| step-0-6-backend-sql-smoke | 后端真库冒烟（`--sql-smoke` + `--test-schema`） | ✅ | 始终（2026-10-30 强制化） |
| step-1-generate-cases | 自动生成测试用例 | ✅ | 始终 |
| step-2-user-review | 用户审核用例 | — | 可选 |
| step-3-execute | 自动执行【自动】用例 | ✅ | 始终 |
| step-3-5-real-link | 真链路全页面矩阵 + 端点覆盖对账 | ✅ | 始终（2026-10-30 强制化；需 8080+6337 常驻，不可达 ⇒ 降级手动并登记 `deferred` 理由） |
| step-4-output | 生成测试报告 | ✅ | 始终 |
| step-fix-05-1-register | 缺陷登记（写入 `defects[]` + 根因分档 + 判 `design_changed` + `[MECH:*]` 机制标记（可被已建机制拦截时必填）） | — | 存在 `open` 缺陷 |
| step-fix-05-2-code | 就地修复编码（**05 期预授权窗口内**；窗口未开 ⇒ 发一次预授权卡；涉后端码 ⇒ 不得就地修，回 04） | — | step-fix-05-1-register 完成 |
| step-fix-05-3-regress | 失败用例回归（含动作链用例；**既有用例结果不回改**，新增续接编号） | — | step-fix-05-2-code 完成 |
| step-fix-05-4-reclose | 缺陷关闭（置 `fixed` + `verified_by` + 按 §3.3 R8 补 `fix_files`） | — | step-fix-05-3-regress 通过 |

> ★ 本阶段用户确认类步骤的等待方式（A/B/D + ask.js 登记铁律）见 [../collab/waiting-protocol.md](../collab/waiting-protocol.md)。
>
> ★ **05 侧缺陷修复窗口（2026-10-02 E-2 新增；方案 α）**：这四个步骤把历史上「游离自造步骤块」正规化
> （先例：`2026-09-28-001` 六条缺陷、`2026-09-30-002` 五条缺陷均在 05 就地修但步骤未进 SSOT）。
> **与 04 侧 `step-fix-*` 的分工**：① 不涉后端码、无需 `/t:Rebuild` 的 L1 小修 ⇒ **05 侧就地**（**阶段级一次预授权**覆盖整窗 + `fix_files` 对账，口径见 `phase-05.md` §步骤清单注记）；
> ② 涉后端码 / 需重跑构建 ⇒ **回 04** 走 `step-fix-1-register` ~ `-5-reclose`（04 是唯一免开闸窗口）。
> ③ 无论走哪侧，**既有用例结果保留、新增续接编号**（`../state/state-protocol.md` §5.3）。

---

## 阶段六：06-发布上线

| 步骤ID | 步骤名称 | 强制 | 触发条件 |
|--------|---------|:--:|---------|
| step-0-baseline-06 | M1 基线记录（baseline-set --phase 06） | ✅ | 始终 |
| step-1-deploy-stage1 | 发布到开发测试服务器 | ✅ | 始终 |
| step-1.2-backup-capture | 捕获客户服务器备份基线 | ✅ | `deploy-config.yaml` 中 `stage2_manual.enabled==true` |
| step-1.5-deploy-stage2 | 生成客户部署清单 + 指导执行 | ✅ | `step-1.status=="completed"` 且 `stage2_manual.enabled==true` |
| step-2-spec-update | Spec活文档更新 | ✅ | 始终 |
| step-2-5-kb-refresh | 知识库刷新（无条件 `--force`，代码已为最终态） | ✅ | 始终 |
| step-3-archive | 迭代状态归档（推进到07） | ✅ | 始终 |
| step-4-archive-check | 归档检查：检查 `10-临时/` 是否清空，未清空则分类移出 | ✅ | 始终 |

> ★ 本阶段用户确认类步骤的等待方式（A/B/D + ask.js 登记铁律）见 [../collab/waiting-protocol.md](../collab/waiting-protocol.md)。
>
> **依赖链**：step-1 → (enabled? → step-1.2 → step-1.5) → step-2 → **step-2-5** → step-3 → step-4
> 
> **step-1.2-backup-capture 执行要求**：
> 1. 从 step-1 的构建输出目录捕获文件清单 + 内容快照
> 2. 生成 `06-发布上线/backup_manifest.yaml`：`{文件路径: {sha256, size, mtime}}`
> 3. 打包备份到 `{backup_dir}/{ITERATION_ID}_{timestamp}/`
> 4. 回滚方案据此生成具体恢复命令（非占位符）
> 
> **step-1.5-deploy-stage2 执行要求**：
> - 前置条件：`step-1.status=="completed"` AND `stage2_manual.enabled==true`
> - 若 step-1 失败 → step-1.5 自动 `blocked`，原因："测试部署未通过"
> - 若 enabled==false → step-1.5 为 `not_applicable`
> - **变更文件清单提取顺序**（三级 fallback）：
>   1. 优先从 `04-开发实现/04-任务清单.md` 提取任务产出文件路径
>   2. 若无任务清单，从 `git diff --name-only` 提取（限于迭代分支）
>   3. 两者均无 → 提示用户手动提供变更文件列表
> - 结合 step-1.2 的备份清单 + 变更文件清单，填充 `06-发布上线/06-发布上线记录.md` 的"阶段2：客户服务器部署"章节
> - 回滚方案基于 step-1.2 的 `backup_manifest.yaml` 自动生成具体恢复命令
> - 提示用户按清单执行，每步反馈结果，Agent 写入上线记录

---

## 阶段七：07-迭代回顾

| 步骤ID | 步骤名称 | 强制 | 🟢 | 🟡 | 🔴 |
|--------|---------|:--:|:--:|:--:|:--:|
| step-0-baseline-07 | M1 基线记录（baseline-set --phase 07） | ✅ | ✅ | ✅ | ✅ |
| step-1-summary | 迭代总结（做了什么/做对了什么/可改进什么） | ✅ | 精简 | 标准 | 完整 |
| step-2-issues | 问题清单（本次迭代遇到的问题） | ✅ | 精简 | 标准 | 完整 |
| step-3-patterns | 模式沉淀（写入 lessons-learned 模式库） | — | 跳过 | 按需 | ✅ |
| step-3-5-workflow-audit | 工作流一致性审计（`scripts/audit-engine.py`，❌ 登记 TOOLING-TODO） | ✅ | ✅ | ✅ | ✅ |
| step-3-6-attribution | 偏差归因 | — | 跳过 | ✅ | ✅ |
| step-4-actions | 行动项（改进措施落实到人） | — | 跳过 | ✅ | ✅ |
| step-5-lessons | 正向模式提炼 | ✅ | ✅ | ✅ | ✅ |
| step-6-archive | 回顾归档（更新 state.yaml 完成 07，刷新机器投影，释放 ACTIVE；§6.1 自检 **7 项**，第 4 项 = `runtime/check-distill.mjs` 退出码） | ✅ | ✅ | ✅ | ✅ |

---
## 步骤编号约定

使用了 `step-Xx-` 字母后缀编号策略，`x` 表示交叉审查（cross-review）：

| 编号 | 含义 |
|------|------|
| `step-1x` | 与 02 阶段 step-1（Agent 自审）并行 |
| `step-3x` | 与 03 阶段 step-3（自审）并行 |
| `step-1-5x` | 与 04 阶段 step-1-5（任务清单自审）并行 |

详细行为定义见 [../collab/cross-review-protocol.md](../collab/cross-review-protocol.md)。

---

## 变更记录

| 日期 | 版本 | 变更 |
|------|------|------|
| 2026-07-08 | 1.0 | 从 workflow-engine.md 提取，成为步骤清单唯一真相源（对应迭代 012 P2-6） |
| 2026-07-12 | 1.1 | 新增 step-1x-pre-review（02可选）/ step-3x-cross-review（03强制🟡🔴）/ step-1-5x-cross-review（04强制🟡🔴），支持独立Agent交叉审查协议。详细行为定义见 `engine/cross-review-protocol.md` |
| 2026-07-18 | 1.2 | 02 阶段 step-1x-review 升级：🔴 复杂级强制（外部模型优先），🟡 可选。`step-1x-cross-review` 更名为 `step-1x-review` 以反映外部模型路由优先级 |
| 2026-07-19 | 1.3 | 补充步骤编号约定文档；合并项目侧补充步骤到各阶段表格 |
| 2026-07-23 | 1.4 | F05: 06 阶段新增 step-1.2-backup-capture + step-1.5-deploy-stage2，客户部署清单结构化 |
| 2026-09-20 | 1.5 | 06 阶段新增 **step-2-5-kb-refresh**（知识库无条件刷新，位于 spec 回写后 / 归档前）—— 刷新点由"04 末"迁至此处（代码已过 05 测试 = 最终态）；依赖链同步更新。详见 `phase-06.md` §step-2-5-kb-refresh |
| 2026-09-20 | 1.6 | ★ **02 步骤口径订正（独立审查回流）**：`step-1x-cross-review` → **`step-1x-review`**（与 2026-07-18 v1.2 更名一致）；"强制"列 `🔴` → **`—`**（该列语义 = `mandatory`，而 `mandatory` 的**唯一权威源**是 `complexity-scoring.md` §二，其中 02 = `mandatory=false`；原 `🔴` 与 03/04 交叉审查行的 `✅` 风格亦不一致）。**执行要求（🔴 应执行/🟡 可选/🟢 跳过）改列于"触发条件"列**，与 `mandatory` 两维度分离。联动：`consistency-checklist.md`（02/06 步骤清单）、`complexity-scoring.md`（ID 统一 + 登记 `step-2-5-kb-refresh` + 补"未登记默认 true"规则） |
| 2026-09-20 | 1.7 | ★ **AUDIT-2 清偿（审计脚本首跑发现）**：补登记长期漏登的 **7 个**步骤 —— 阶段一 `step-1-5`（模块范围定位）· `step-1.6-dir-diff`（目录对比）· `step-2-5`（闭环追问）· `step-2-6`（共享语言）；阶段三 `step-3-rescore`（复杂度复评，03 必经）；阶段四 `step-5-6-complexity-actual`（复杂度实际值回填）；阶段五 `step-0-5`（合规检查）。**根因** = 各 `phase-0X.md` 的步骤表被扩充时未同步本表（本表自称 SSOT 却长期滞后）。联动订正：`phase-05.md`（`step-4-7` → `step-6-spec`）、`phase-04.md`（补 `step-7-code-review` 产出说明）。判据：`python scripts/audit-engine.py` 的 A2 ERR → 0 |
| 2026-10-07 | 1.8 | ★ **TOOL-QQGATE 项 A**：阶段三/四/五/六各补一行 waiting-protocol 指针（用户确认类步骤等待方式 A/B/D + ask.js 登记铁律），对齐阶段二既有指针。根因 = #19 迭代 02/03 确认点漏发 QQ 通知；联动项 B（state-apply.py 附注）/ C（G1 强制化立项）见 `runtime/TOOLING-TODO.md` |
| 2026-10-10 | 1.9 | ★ **TOOL-INTV A 批（需求澄清访谈化）**：阶段一 `step-2-5` 名称更新为「闭环追问（复述确认 → 动态追问 → 5W2H 兜底）」，与 `phase-01.md` 双处同步（原「5W2H 七维度穷举生成问题清单」）。零新增步骤 ID；实施基准 `runtime/TOOL-INTV-四件套.md` v2 |
| 2026-10-12 | 1.10 | ★ **FIX-SHORTSESS**：04 修复窗口新增 `step-fix-1-5-handoff`（交接卡生成，register 后 / code 前），`step-fix-2-code` 触发改挂 handoff，五步扩为**六步**。定义见 `phase-04.md` Step F §F0。零脚本/门禁改动 |\r\n| 2026-10-14 | 1.11 | ★ **#67 预估与偏差度量**：三表各加 1 行（`step-2-7-estimate` 初估 / `step-3-5-reestimate` 复估 / `step-3-6-attribution` 归因）；强制列取 `—`；头部补 mandatory 权威源注记；phase-01/03/07 补行 + 执行说明；登记见 `complexity-scoring.md` §二 |
| 2026-10-23 | 1.12 | ★ MOTIV-RECHECK：§F0 动机数据无法复现（实测 >600k 轮次=0）⇒ 4.8min·轮作废、交接卡降级、step 保留；03 新增 §3.0 改动点锚点表（必填）。详见 `_跨迭代专题/2026-10-23-FIX-SHORTSESS-A-B验证清单` |
