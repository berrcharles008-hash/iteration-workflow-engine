# 阶段四：04-开发实现（★ Team Agent 模式）

**目标**：按照技术方案完成全部代码编写。

**执行方式**：Team Agent 模式（详见 `engine/collab/team-agent-strategy.md`）。

### 步骤清单（进入阶段时写入 phase_steps）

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
| step-fix-1-5-handoff | 缺陷修复交接卡生成（★ 短会话前置，见 §Step F §F0） | — | step-fix-1-register 完成 |
| step-fix-2-code | 缺陷修复编码（含 csproj 注册；短会话内执行） | — | step-fix-1-5-handoff 完成 |
| step-fix-3-build | 缺陷修复构建验证（涉后端码必须 `/t:Rebuild`） | — | step-fix-2-code 完成 |
| step-fix-4-regress | 失败用例回归（含动作链用例） | — | step-fix-3-build 完成 |
| step-fix-5-reclose | 缺陷关闭（置 `fixed`）并回 05 | — | step-fix-4-regress 通过 |

> **step-7-code-review 产出**：`04-代码审查报告.md`（可并入 `04-开发任务清单.md` 附录；标准命名见 `workflow-engine.md` §标准文件命名）。

> ⚠️ **步骤序号 ≠ 执行顺序**：step-1-5x 排在 step-1-5 之后仅为编号有序。实际执行时互审与自审**同时启动**（见 Step 1.5x 并行约定）。
>
> 进入阶段时，Agent 根据实际触发条件选择性写入 phase_steps（如无 SQL 变更则 step-0-* 设为 `not_applicable`）。
>
> ★ **缺陷修复窗口（2026-09-23 DEFECT-1 新增）**：`step-fix-*` **六步**（含 `step-fix-1-5-handoff`）**挂本阶段**（04 是唯一免开闸的合法落盘窗口），仅在「存在 `open` 缺陷且 `design_changed=false`」时写入；收口后回 05，既有用例结果保留（`../state/state-protocol.md` §5.3）。**禁止**自造游离步骤块。

**★ 写入方式（P-239 · 2026-11-04 内联模板）**：`phase_steps` 是**跨阶段累积**的，初始化本阶段只能**块末追加**。

| # | 硬约束 | 违反后果 |
|---|---|---|
| 1 | 禁整块替换（块区间一次性赋值的形态） | 删掉前序阶段全部步骤记录（2026-11-01 删 35 条、11-04 删 12 条） |
| 2 | **禁从 `runtime/_steps_*.py` 复制** | 该目录正反两类历史脚本并存，形态不可辨 |
| 3 | 追加后必须打印 total 并核对 | 期望值 = 各阶段步骤数之和 |

```python
# 通用模板：只替换 PATH 与 STEPS（按上表填全），其余照抄
import io, os, re
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '<迭代ID>.state.yaml')
STEPS = [('step-0-sql-gen', '数据库脚本生成', 'pending', True)]

lines = io.open(PATH, encoding='utf-8').read().split('\n')
i = lines.index('phase_steps:')
end = len(lines)
for j in range(i + 1, len(lines)):
    if re.match(r'^[A-Za-z_][A-Za-z0-9_]*:', lines[j]):
        end = j
        break

existing = set()
for j in range(i + 1, end):
    m = re.match(r'^  - id: "([^"]+)"', lines[j])
    if m:
        existing.add(m.group(1))
dup = [s[0] for s in STEPS if s[0] in existing]
if dup:
    raise SystemExit('ABORT: step id 已存在: %s' % ','.join(dup))

out = []
for sid, name, status, mandatory in STEPS:
    out += ['  - id: "%s"' % sid, '    name: "%s"' % name,
            '    status: "%s"' % status, '    mandatory: %s' % ('true' if mandatory else 'false')]
lines[end:end] = out          # ★ 块末追加（唯一正确形态）

with io.open(PATH, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(lines))
print('appended %d; total = %d' % (len(STEPS), len(existing) + len(STEPS)))
```

### Step 0：数据库脚本生成与执行（涉 DML/DDL 变更时强制）

> 凡 03-技术方案 中有数据库表/数据变更（INSERT/UPDATE/DELETE/ALTER/CREATE），必须执行此步骤。

#### Step 0.1：生成 SQL 脚本文件

> 详细规则见 `project/build-verify.yaml` → `sql_generation`。

从 `project/build-verify.yaml` → `sql_generation` 读取：
- 存放路径：`sql_generation.output_dir`
- 命名格式：`sql_generation.file_naming`
- DML 包裹语法：`sql_generation.dml_wrapper.{{database.type}}`
- 文件头模板：`sql_generation.header_template`
- 可重复执行策略：`sql_generation.idempotency`
- 注释规范：`sql_generation.comment_style`

#### Step 0.2：脚本审查（★ 强制，纳入 Step 5 审查范围）

> 详细规则见 `project/build-verify.yaml` → `sql_review`。

从 `project/build-verify.yaml` → `sql_review` 读取检查清单，逐条执行。

#### Step 0.3：通过对应 MCP 执行（编码阶段开始时）

> 详细规则见 `project/build-verify.yaml` → `sql_execution`。

在 Step 1 任务清单审核通过、进入真实编码阶段后：

1. **读取脚本头"目标库"声明**
2. **按映射表选择 MCP**：从 `project/build-verify.yaml` → `sql_execution.mcp_mapping` 查找对应 MCP 服务器
3. **按编号顺序执行** `sql/` 目录下所有脚本
4. **验证执行结果**：按 `sql_execution.verify_method` 验证
5. **脚本执行成功后才开始后续编码任务**

> 若脚本目标库无对应 MCP → 暂停执行，提示用户补充 MCP 配置。
> 脚本头缺少目标库声明 → 审查不通过，退回 Step 0.2 补全。
> ★ 此处"暂停等用户"的等待方式（三选一 + 时限/退化）见 `engine/collab/waiting-protocol.md`。

---

### Step 1：创建开发任务清单

在 `04-开发实现/{{DOC_04_TASK_LIST}}` 自动生成任务表格（模板：`phase-04-开发任务清单.md`，优先级见启动协议 §模板解析优先级），按依赖关系排序（SQL脚本→Net→BLL→Domain→Page→Route）。

> **表格列固定 5 列**（编号/类型/文件/状态/**模式**）；「模式」列填 `[模式: P-xxx]` 或 `—`，采纳口径见 Step 1.5。关键签名与验证证据写在下方的"条目块"（见模板 §1.1 示例），禁止塞进表格单元格。每个任务编号格式 `T{阶段序号}-{任务序号}`，类型取值 `ADDED`/`MODIFIED`/`DELETED`/`同步`，状态列 `⬜` 开始 → `✅` 完成。代码片段仅写关键签名或伪代码，禁止粘贴完整实现。
>
> **版式纪律**：产出文档须遵循 `engine/domain/doc-style-guide.md`；生成后自检 `python scripts/doc_lint.py <文件>`（ERROR 必修）。

### Step 1.5：任务清单审查（★ 强制，不可跳过）

逐项对照 `03-技术方案/{{DOC_03_TECHNICAL}}`：

| 检查项 | 说明 |
|--------|------|
| 任务完整性 | 方案中所有改动文件是否都有对应任务 |
| 路径一致性 | 文件路径、类名、方法名是否与方案一致 |
| **★ 关键约束一致性（强制）** | **ADDED 类型任务**：必须核对任务描述中的**命名空间**、**继承关系**、**目录位置**是否与方案完全一致。**禁止"参照XXX模式"模糊描述，必须显式写出继承类和命名空间**。具体约定见 `project/context-conventions.md` → 二、后端类型约定 |
| 命名冲突 | MODIFIED-追加类型任务，搜索目标文件是否已存在同名方法 |
| 依赖关系 | 任务依赖图是否与方案阶段划分一致 |
| **页面契约落地（强制）** | 03 §2.3.1 列定义表 / §2.3.2 检索条件表的**每一项**都有对应任务，或显式标注「无需改动」。缺项 ⇒ 清单不完整 |
| **模式回填（强制）** | 采纳的模式逐条写进「模式」列；04+05 合计 ≥3 条（机器判据 = audit A12-d） |

审查后必须输出：**"已对照技术方案审查，共 N 项，无遗漏"** 或 **"发现遗漏 X 项，已补全"**。

方案变更时任务清单必须联动更新并重新执行审查（强制联动）。

### Step 1.5x：独立 Agent 交叉审查（★ 强制，🟡🔴）

> 主 Agent 启动独立 Agent 进行交叉审查（与自审同时启动）。

**审查内容**：逐项对照技术方案，检查任务完整性、路径一致性、关键约束一致性、命名冲突、依赖关系（与 Step 1.5 相同维度，独立执行）。

**执行流程**：
1. 主 Agent 启动独立 Agent，传入审查指令模板（详见 `engine/collab/cross-review-protocol.md` §4.2）
   - 运行时将 `{{任务清单路径}}` / `{{技术方案路径}}` 替换为对应绝对路径
   - `{{PROJECT_ROOT}}` 替换为项目根目录绝对路径
   - ★ **探针与超时降级**：派发前按协议 §二-C 做能力探针（60s）；探针失败或正式审查超时/无回报（🟡180s/🔴240s 每路）⇒ 立即取消成员，转 §二-C 机械核对清单并在附录 A 记 `mode=mechanical-degraded`（不得静默跳过；主 Agent 自审照常执行）
2. 独立 Agent 读取任务清单 + 技术方案 → 输出分级审查报告（🔴致命/🟡严重/🔵轻微/💡建议）
   - ★ **派发前先组装锚点包**（待验文件/符号 → 绝对路径 → 行号，来源 = 本清单 + 03 改动范围表），并按模块/维度分片（🟡2 路×≤30 次 / 🔴2~4 路×≤40 次工具调用，口径以协议 §二-B 为准）；**审查对象仍是清单全文**，锚点包约束的是"主动探索范围"（禁止无目标全库 `rglob`）。详见 `engine/collab/cross-review-protocol.md` §二-B / §三-A / §六
3. 主 Agent 按合并规则处理（🔴🟡→必须修复，🔵→可选，💡→记录）

**并行约定**：独立 Agent 与主 Agent 自审**同时启动**（主 Agent 先 `task` 派发独立 Agent，再立即执行自身自审），互不阻塞。⚠️ 步骤清单中的序号不代表执行顺序。

**适用复杂度**：🟡🔴（🟢 跳过）。

审查后必须输出：**"独立Agent交叉审查完成：共 N 项，🔴X 🟡Y 🔵Z 💡W（除误报外已全部处理）"**。

### Step 1.6：用户确认任务清单（★ 强制，不可跳过）

> **这是 04 阶段最后一个审查节点。通过后进入编码，不可逆。**

Agent 必须在 step-1-5-review 完成后，输出以下信息并等待用户确认：

1. 任务清单摘要（任务总数 N、后端 M 项、前端 K 项、验证 X 项）
2. 依赖关系确认（并行组是否合理）
3. ★ 如有 ADDED 类型任务，确认命名空间和继承关系

```
📋 任务清单审查完成，共 {N} 项任务：
- 后端：{M} 项（T1→T...）
- 前端：{K} 项（T...→T...）
- 验证：{X} 项（T...→T...）
依赖关系已确认无误。

请确认任务清单是否通过？确认后将进入 Team 编码阶段（不可逆）。
```

**交付标准**：用户明确表示"任务清单通过" / "确认" / "开始编码"；**清单版式自检 ERROR 0**（`python scripts/doc_lint.py <清单>`，含 `## 目录` / 相对链接 / Mermaid）。

**★ 等待方式（三选一 A/B/D + 时限/退化/铁律）**：**细则唯一来源 = `engine/collab/waiting-protocol.md`**（2026-10-01 正本化迁移 · RESUME-3；含 A 总时限 30 分钟、QQ-WAKE-1 读回、消费动作、非 team 会话判据）。核心判据：用户在工位→**A**（`ask.js` 登记 + 自轮询）；人离位且会话存活可派 team→**D**（waiter 代等 2×15 分钟）；会话已停或无 team→**B**（headless 接管）。判据与模板见 `tools/qqbot/README.md` 方案 A/B/D。★ 可选工具前置判据：A/B/D 依赖 `tools/qqbot/`，**无该目录的项目静默跳过** QQ 途径，退化为回合内等待（2026-10-05 tools/qqbot 入库分发后适用）。

**禁止行为**：
- ❌ Agent 在用户未确认的情况下直接创建 Team 并派发任务
- ❌ 自动审查完成后就跳到 step-3-team-code
- ❌ 将 step-1-5-review 的输出等同于用户确认

> 事故案例：2026-07-01-007 迭代中，step-1-5-review 完成后 Agent 直接创建 Team 进行代码派发，
> 跳过了用户对任务清单的人为评审环节，导致用户无法在编码前审查任务拆分的合理性。

### Step 2：创建 Team 并派发任务

**Step 2 前置 · 引擎基线快照检查（F1，默认只报告）**：

> 首次写盘前执行 `python scripts/state-apply.py freeze-check --phase 04`：只读 state（不建锁、不写 ACTIVE / 备份），
> 默认 rc=0；有漂移则列出 `changed` / `added` / `missing`，无 `engine_baseline` 则单行 `SKIP(no baseline)`。
> 结论登记到 `04-开发实现.md` 或实施记录；本迭代自举改 `engine/**`，`changed` 非空属预期，不改变派发。

**Step 2.0（★ 2026-09-24 新增，派发前执行）：挂载崩溃监控采样器**

> 崩溃**根因仍未定性**——平台抓的 cpu profile 存在 `%TEMP%\codebuddy-starvat*`，
> 会被系统清理，事后补查不到。只有编码期间挂着采样器，才可能拿到成因证据。

```powershell
Start-Process powershell -WindowStyle Hidden -ArgumentList @(
  '-NoProfile','-ExecutionPolicy','Bypass','-File','tools\eh-monitor.ps1','-DurationMin','180')
```

- ★ **[CodeBuddy-only]** 本 Step 2.0 的采样器为 CodeBuddy 平台专属产物；
  非 CodeBuddy 宿主（Claude Code 等）**静默跳过**本步，其余派发纪律不受影响。
- 产物（`{IDE}/temp/eh-monitor/`）：`samples-<ts>.csv` 进程 CPU/内存曲线、
  `events-<ts>.log` 结构化事件（HostStarvation / EH 冷启动 / hook 超时 / RSS）、
  `profiles/` 自动抢救的 cpu profile
- 提前停止：`New-Item {IDE}/temp/eh-monitor/.stop -Force`（脚本启动时会清残留标记）
- **已实测**（2026-09-24 16:07）：该启动命令**不被门禁拦截**；
  采样显示常驻 40 个 CodeBuddy 进程、合计 **8.5GB** —— 系统级内存压力背景
- 崩溃发生后：把 `profiles/` 与 `events-*.log` 交给分析方，并回写 `project/lessons-learned.md`

> 派发前读取 `project/agent-prompt-examples.md`，按模板组装 Agent prompt。
> 并行决策算法见 `engine/collab/team-agent-strategy.md`。
> ★ Team Agent **默认**仅生成**业务代码**不写入业务文件，写入由主 Agent 统一执行（★ 白名单试点例外见下方 Step 2）。
> ★ **崩溃防护强制**（宿主终止会导致成员与回传产出一并丢失）：
>   同批并行 ≤3、单成员上下文 ≤15 万 token、每个成员 prompt 必含【产出落盘】段
>   （`engine/collab/team-agent-strategy.md` §二维度五 / §七）；宿主终止后走 §八 宿主中断恢复。
> ★ **慢成员预防强制**（2026-09-29 实证：任务过大 → msgs=130 轮次爆炸 + 上下文膨胀，非 EH 饥饿）：
>   派发前落实拆小（2~3 文件/成员）+ prompt 必含【任务范围与报告上限】段（只读清单内文件、报告 ≤16KB）
>   （`engine/collab/team-agent-strategy.md` §九）；成员久无响应**先走 §九 判别清单定性**再干预，勿误判为宿主崩溃；
>   收尾对账 msgs（>50）与报告大小（>16KB），超标项回写 `project/lessons-learned.md`。
> ★ **大文件定点读 + 禁成员 shell 自测（2026-10-03 实证追加）**：成员反复翻 2000+ 行大文件是
>   "模型请求 2000 次上限暂停"的直接成因（该暂停确认只在成员 tab，主会话零提示 ⇒ 静默卡死）；
>   shell 命令不在 acceptEdits/白名单覆盖内（仅 Write/Edit），成员一跑必弹确认。成员 prompt 硬约束：
>   大文件（>500 行）只准 `read_file` 定点读（offset/limit 单次 ≤80 行）；**禁止执行任何 shell/编译/
>   语法自测命令**，此类校验由主 Agent 收口统一做。
> ★ **成员等待协议（2026-10-16 v2 修订，取代 2026-10-03「人工唤醒协议」）**：平台的团队等待/唤醒通道
>   是**尽力而为、不是保证** —— 2026-10-16 同一 team 日志实测：派发回合结束可建立等待态、成员回传可唤醒
>   （建立 3 次 / 唤醒 3 次），**但 lead 回合结束存在三分支**：进入 `waiting_team_members` / 被判
>   `completed` / 被判 `error`（11:15:49 实测 = API 429「额度已用尽」）—— 后两者均 `stopping inbox
>   polling`，成员回传此后无人处理，且**只有用户消息能恢复**；触发条件未定（活跃会话数 2/1/0、是否派发、
>   有无未读消息等候选均与样本不完全吻合）⇒ **禁止据此写任何平台规则断言**，更**不得把平台唤醒放进
>   关键路径**。成员"已完成"的**唯一权威判据 = 磁盘**（`{IDE}/temp/team-out/<成员>.md` 的
>   `TEAM-OUT-COMPLETE` 标记）。据此采用**成员等待（回合内等待，区别于「等用户」）**：
>   ① **派发后不结束回合**：以**单条命令分片轮询**上述标记，**单片 ≤10 分钟**（长跑上限 900s 的实测对象
>      是成员 `Start-Sleep`，非 lead 回合 ⇒ **留 ≥1/3 缓冲，不得顶格**），有成员未完成即续片；
>   ② **总等待上限 30 分钟**：全部完成 ⇒ 立即按 Step 2.5 双层判据收口并派下一批；
>   ③ **超时与中断**：超时 ⇒ 结束回合并按 `engine/collab/waiting-protocol.md` 走 A 模式（`ask.js` 登记 +
>      30 分钟时限）通知用户；**等待期若平台报错（429 额度/限流、宿主中断）导致回合死亡 ⇒ 回合内兜底
>      不可达**（11:15:49 实测）⇒ 外部可见性由项目侧成员卡死/限流定向通知承担（tools/qqbot，
>      TOOL-MEMBERSTALL 的限流信号面）；**进入等待前必须在回合内输出一行可见等待行**
>      「等待中：<成员名…>｜标记：`{IDE}/temp/team-out/<成员名>.md`」以便中断后可判；
>   ④ 等待期**不改 `phase_status`**（成员等待 ≠ 等用户；`blocked` 标注口径仅适用用户确认等待）；
>      成员消息若被平台注入当前回合（Injected to running agent 实测存在）⇒ **不改变等待循环**，
>      收口时统一读 inbox（`engine/collab/waiting-protocol.md` §4）；
>   ⑤ 宿主差异：非 CodeBuddy 宿主（无 team 能力）不适用本协议（退化为 `-p` 直跑，见
>      `engine/collab/team-agent-strategy.md` §六-b）。
>   ⑥ ★ **平台级硬门禁（2026-10-27 上线，唯一不依赖模型自觉的一层）**：`engine/gate/team-wait-guard.mjs`
>      挂两条 hook —— PreToolUse `--dispatch`（识别 `task` 且 `tool_input.name` 非空的**异步成员派发**，
>      记 `{IDE}/temp/team-wait-guard.json`）、Stop `--stop-guard`（本会话有**未核对派发** ⇒ **exit 2
>      拒绝结束回合** + stderr 回灌核对指令：读成员回传 / 查 `TEAM-OUT-COMPLETE` / 用 `svn diff`；
>      若成员仍在跑则必须改用**命令分片轮询**而非文字"等它回报"）。防死循环：`stop_hook_active===true`
>      恒放行 + 每批派发只拦一次（`guarded`）+ 派发超 90 分钟视为陈旧放行；脚本自身异常一律 **fail-open**。
>      依据：Stop hook `exit 2` = 阻断结束 + stderr 回灌，2026-10-27 探针实测成立（`{IDE}/temp/stop-probe/`）。
>      **意义**：①~⑤ 全是 prompt 软约束（模型一次不照做即失效，事故反复复发的根因），本层把
>      "结束回合前必须核对收口"变成平台强制；同步派发（`task` 不带 `name`）天然阻塞，不入台账。
>      ★ **只对 lead 生效**：hook 是项目级全局，**team 成员会话同样触发 Stop** ⇒ 按
>      `{IDE}/teams/<leadConv>/<team>/config.json` 的 `members[].sessionId`（≠ `mainConversationId`）
>      识别成员会话并放行。否则成员被拦后会被平台以「继续未完成任务」续跑（空转 + 白耗其 max_turns，
>      2026-10-27 实测发生过一次）。排查时看 `{IDE}/temp/team-wait-guard.log` 的 `STOP_ENTER/STOP_SKIP` 行。
>   ⑦ ★ **上限暂停自动续跑（2026-10-27 上线 · 2026-10-29 改造 · TOOL-AUTORESUME）**：成员触顶
>      （`isMax*Limit: true`）即「执行已暂停」，平台无对外机制点「继续」，**同队 `send_message` 注入
>      「请继续执行未完成的任务。」可秒级复活**（2026-10-27 实测 0.5~0.7s；2026-10-29 复测 1.9s）。
>      ★ **窗口口径（2026-10-29 更正，旧文写"仅 1~4 分钟"不准）**：lead 回合进行中时，暂停会话实测
>      存活 **≥12 分钟**（`cleanupSession` 是 lead 回合结束后的 sweeper 触发的）⇒ 真瓶颈是
>      **检测延迟**（IDE 日志落盘滞后 17~60s），不是窗口。
>      ▶ **检测常驻化**：不再派 team 成员每 75s 轮询（该成员 `max_turns=8` 会**自己先触顶** —— 2026-10-28
>      实测观察者成了被救对象，同批 4 次暂停 0 注入）。改由 **qqbot 服务内常驻 tick** 调用
>      `auto-resume-waiter.mjs` 的 `once()`（配置 `autoResume.intervalSec`，默认 15s），
>      判定 `INJECT` 时写信号 `{IDE}/temp/auto-resume-signal.json`。
>      ▶ **注入仍由成员执行**：建队时派一名 waiter（同 team、`subagent_type=general-purpose`（不依赖专属 Agent 定义）、
>      `mode=bypassPermissions`、`max_turns`≤8），其循环 = 跑
>      `node tools/qqbot/auto-resume-waiter.mjs --wait-signal --timeout 300`（**一次调用阻塞覆盖 300s**，
>      返回 JSON 后再跑下一条 ⇒ 8 步预算可覆盖约 40 分钟），拿到信号即
>      `send_message(recipient=<recipient>)` 注入 `text`；判据全在脚本内，waiter **零判断自由度**。
>      ▶ **暂停队列**：并发多个触顶逐个处理；某条目标已 `cleanupSession` 只作废该条、**继续试下一条**
>      （2026-10-28 单槽覆盖 + `GUARD` 直接放弃 ⇒ 3 个并发只剩 1 个候选且已死 ⇒ 0 注入）。
>      ▶ 红线（不变）：目标会话已 `cleanupSession`/`Agent destroyed` 不注入；窗内出现 IDE 恢复锚
>      （`userInput=请继续执行未完成的任务。`）不注入；每暂停事件只注入一次；只注入本队成员。
>      ▶ **观察窗按「读到时刻」算**（IDE 日志写缓冲 25~110s；按锚点时间戳判负会误报 `NO-RESUME` 并把
>      `failed` 粘滞），脚本保留 600s 迟到锚纠正窗；每 tick 写 `temp/auto-resume-waiter.log`，
>      含 `lagSec` / `queue` / `detectLagSec`（命中率从此可量测）。
>      ▶ ★ **这只是兜底**：触顶绝大多数是**我方派发预算**造成的 ⇒ 见 `../collab/team-agent-strategy.md` §七
>      「一个成员 = 一个可交付单元」，把任务切进预算内，**从源头消灭触顶**；真发生触顶一律按
>      「正常收束」处理（成员最后一步必写 `TEAM-OUT-COMPLETE`，lead 见截断即重派下一单元）。
>   ★ **否决记录（2026-10-16）**：不采用"派发后结束回合 + 依赖平台唤醒下一步"（同日两例停摆丢回传）；
>     不采用"waiter 成员代等"（成员消息对已停 poller 的 lead 无效，10-03 + 10-16 双证）；
>     "同步子代理天然阻塞"为**未验证假设**，不写入本条。

1. 根据任务依赖图，按分组批量 task 派发 Team Agent（同批 ≤3）
2. 每个 Team Agent 每完成一个文件，**先增量落盘**到 `{IDE}/temp/team-out/<成员名>.md`，
   再输出代码内容（**默认**不调用 write_file/replace_in_file 写业务文件）
   ★ 白名单试点批次例外（2026-09-29 新增，**默认关闭**）：仅**派发时显式列出的白名单文件**
   可直写（`mode=acceptEdits`），其余仍走本默认；白名单须**双写**（`engine/collab/team-agent-strategy.md` §七
   与本 Step 派发模板各一份），**越界即回收白名单**。
   ★ **门禁层（2026-09-30 新增 · E-3，细则唯一来源 = `../collab/team-agent-strategy.md` §七 门禁层硬化条）**：
   白名单须同步写入 `runtime/{ITERATION_ID}.state.yaml` 的 `dispatch_whitelist:` 段（条目 `- "路径"`；
   ★ **FIX-49 v2.4（2026-10-15）：判定源 = 本宿主侧**（单写本侧，写路径零跨侧触碰）—— 跨宿主接力前跑
   `scripts/sync-runtime.py` 收敛，原"`.codebuddy` 为源 / `.claude` 为判定源"口径废止）；
   门禁 **04 阶段四档**处置（无段=关闭 / ≥1=启用 / 空数组 & 解析异常 = 留痕放行）；覆盖**仅写类工具**（Bash/Delete 不在其列）；
   **派发前置判据**：解析条数 ≥1，否则不得派发；**清除时点 = 04 收口**（删段）。
3. 主 Agent 收集所有 Agent 输出，生成统一变更预览

### Step 2.5：批量变更预览与确认（★ 强制）

> 所有 Team Agent 完成后，在写入**非白名单**文件之前执行。
>
> ★ **"完成"= 双层判据**（2026-09-29 修订；`engine/collab/team-agent-strategy.md` §三 Step 6 / §九）：
> ① **写入已停止**：team-out 落盘标记（`TEAM-OUT-COMPLETE`）+ 目标文件 LastWriteTime
> （后者在直写模式下降级为「在产出 vs 空转」判别）；
> ② **产出正确**：`svn diff` 真实 diff 核对（白名单直写批次以②为准）。
> 界面成员状态仅作参考。

主 Agent 输出统一变更预览：

```
📦 变更预览 — 共 {N} 个文件：

| 文件 | 操作 | 行数 | 说明 |
|------|:---:|:---:|------|
| back-end/.../Entity.cs | 新建 | +45 | 新增 XxxEntity |
| back-end/.../BLL.cs | 追加 | +32 | 新增 GetXxx 方法 |
| front-end/src/pages/foo.vue | 替换 | ±18 | 修改表单提交逻辑 |
```

**交付标准**：用户明确确认后，主 Agent 批量写入**非白名单**文件；**白名单直写文件**以 ② 层
`svn diff` 核对确认（此后的完整性校验/编译验证等继续按现有流程执行）。

> ★ **等待方式**：细则唯一来源 = `engine/collab/waiting-protocol.md`（A 自轮询 / D 成员代等 / B headless；判据与 waiter 模板见 `tools/qqbot/README.md` 方案 A/B/D；无 `tools/qqbot/` 的项目跳过 QQ 途径，回合内等待）。
> 本步是**写入前最后一道确认**、窗口通常最长 ⇒ 人已离位且本会话存活时优先 **D（成员代等）**。

> ★ **主 Agent 批量写入必须原子写**（2026-09-24 新增）
>
> **起因**：宿主可能在写入过程中异常终止，半截文件会被后续编译/校验当作"已完成"而漏改，
> 且崩溃恢复时无法判定完整性。
>
> **写法**（逐个文件）：`写入 <目标>.tmp` → `Move-Item <目标>.tmp <目标> -Force`，
> 全部完成后核对无 `.tmp` 残留。
>
> **实测**（2026-09-24）：`{IDE}/temp/**` 与业务目录（`tools/`）下的
> `Move-Item` / `Copy-Item` / `Remove-Item *.tmp|*.bak` **均未被门禁拦截**，可直接用。

### Step 3：Agent 完成后更新清单

每个 Agent 完成后，立即更新 `开发任务清单.md` 对应任务的状态列：`⬜`（未开始）→ `✅`（已完成）。
**同时按 `engine/state/state-protocol.md` 更新 `runtime/` 状态文件。**

### Step 4：完整性校验

- 检查所有文件是否存在于指定路径
- 检查 import/using 引用是否正确
- 运行 `read_lints` 检查语法错误

### Step 4.5：后端编译单元注册（★ 强制）

> 注册规则见 `project.manifest.yaml` → `compilation_units`。

执行后输出：**"编译单元注册完成：{按实际层数输出}"**

### Step 4.6：后端构建验证（★ 强制）

> 编译命令见 `project/build-verify.yaml` → `backend.build_command`。

| 结果 | 处理 |
|------|------|
| ✅ 通过 | 继续进入 Step 5 |
| ❌ 有 error | 停止，修复后重试（最多 3 次） |
| ⚠️ warning | 记录但不阻塞；★ 但**项目若在 `build-verify.yaml` 配置了额外通过判据**（`success_criteria` 或专用判据段），**以项目判据为准**（项目判据可将某类 warning 升格为阻塞） |

> ★ **失败先查自愈判定（REQ-008 · 2026-11-22）**：`❌ 有 error` 时的「修 → 重试」不再凭经验，
> 一律按 `engine/collab/self-heal-protocol.md` §1 判定表执行 —— 白名单 3 类（`compile` / `artifact` / `state`）
> 各限 3 次，每次经 `state-apply.py self-heal` 记 `self_heal` 事件；第 4 次改 `blocker-add`
> （detail 带 `escalated_from=self_heal`）。**判断类失败**（评审驳回 / 需求歧义 / 门禁拦截 /
> 环境不可用）**不得进自愈**，见该文件 §2 清单。

输出：**"后端构建验证：{success_criteria} — 通过 ✅"**

### Step 4.7：Spec 合规验证（★ 强制，🔴复杂级 + 有 ADDED 文件时）

> 阻止"任务清单描述正确但代码写错"类问题。Step 4.6 编译通过 ≠ 代码符合 Spec。

**触发条件**：迭代为 🔴 复杂级，且任务清单中有 ADDED 类型文件。

| 检查项 | 验证方式 |
|--------|---------|
| **命名空间** | `read_file` 读取实际文件，检查 `namespace` 声明是否与 Spec 标注一致 |
| **继承关系** | 检查 `class Xxx : BaseClass` 是否与 Spec 一致（基类约定见 `project/context-conventions.md` → 二、后端类型约定） |
| **目录位置** | 检查文件所在物理目录是否与 Spec 路径一致 |
| **类名后缀** | 类名后缀规则见 `project/context-conventions.md` → 二、后端类型约定（2.2 类名后缀约定） |

**执行**：从 Spec 的「代码改动范围」表格提取 ADDED 文件，逐一打开实际文件比对。比对失败 → ❌ 阻塞，修正后重跑 Step 4.6 + Step 4.7。

输出：**"Spec 合规验证：N 项全部一致 ✅"** 或 **"发现 M 项不一致，已修正 → 重跑编译"**。

### Step 5：自动代码审查

> 详细规则见 `project/code-review-rules.md`

```
Step 5.1: 读取开发任务清单 → 提取变更文件 + 操作类型
Step 5.2: 按目录匹配规则矩阵触发条件，未改动层跳过
Step 5.3: 根据复杂度等级确定规则激活/跳过
Step 5.4: 逐条执行规则 → 记录通过/建议/问题
Step 5.5: 生成审查报告（🟢并入清单 / 🟡独立简报 / 🔴完整报告）
Step 5.5b: 模式候选登记（审查问题中可跨迭代复用者 → project/lessons-learned.md「模式候选区」）
Step 5.6: 复杂度实际值回填（见下方 ★ Step 5.6，仅记录不改等级）
```

### ★ Step 5.5b：模式候选登记（现场 · B1）

> 目的：把"审查问题 → 踩坑记录"的蒸馏时点从 07 回顾前移到**问题现场**（防遗忘；07 仍负责转正）。

**判定（满足任一即候选）**：① 机制/契约类（命名 / 路径 / 参数个数 / 字段缺失 / 接口形态）；
② 静默失败类（无报错但结果错）；③ 同类问题 ≥2 处；④ 自动化陷阱（构建 / 测试 / 桩化 / 门禁）。
**排除**：一次性笔误、纯语法错误、环境偶发。

**落点**：`project/lessons-learned.md` →「模式候选区」追加一行（**PC-xxx** 编号 + 置信度初值 **0.5**）。
无候选 ⇒ 在审查报告中写"本轮无模式候选"。

**转正**：07 Step 3 逐条处置（转正 ⇒ 分配 P-编号入活跃表；丢弃 ⇒ 删除）；候选区条目不参与蒸馏计数。
**分域**（v2，评审 C-06/B#5）：本条"候选"= 04 现场登记的**待转正工作项**，与 `engine/flow/phase-07.md` Step 3
所禁"把模式写入列为'候选/建议/待后续迭代'"（07 拖延借口）**异域**，勿混。

### ★ Step 5.6：复杂度实际值回填（记录，不改变等级）

> **目的**：04 编码完成后，实际改动（文件数 / 是否新增表或接口 / 是否跨模块）已成事实，回填 `complexity_actual` 供 05、06 参考，并为阈值校准积累数据点。

**执行**：对照 04 实际产物重算 9 因素得分，写入 `state.yaml`（字段见 `../state/state-protocol.md`）：

```yaml
complexity_actual: "🟡"          # 实际复算等级
complexity_actual_factors:       # 实际命中因素
  - id: "new_api"
    score: 2
complexity_actual_note: "04 实际新增 4 个文件、1 个接口，与 03 复评一致"
```

**★ 时序约束（如实声明）**：
- 本步骤**不自动修改 `complexity` 等级**，也**无法追溯改变 04 已发生的审查强度**（交叉审查、Spec 合规验证等已按原等级执行完毕）。
- **价值边界**：使 05 / 06 按更贴近实际的强度执行 + 长期可测量校准。
- 若实际值与当前等级差异显著 **且 05 / 06 尚未开始**，Agent **应提示用户**是否调整 `complexity`；用户确认后才写入 `complexity_adjustments`（降级不得跨两级）。

### ★ 知识库刷新：不在 04 阶段执行（显式说明）

> **决策（2026-09-20）**：04 末尾代码**尚未经 05 测试验证**，此时刷新知识库会产出"未验证中间态快照"，
> 且带有新的 `generated_at` 时间戳，外观与"最新"无异 ⇒ **比不刷更具误导性**。
> 05 阶段可能出现新增/删除文件与类（新增 DTO、拆分工具类、补迁移脚本），04 末快照即失效。

**正确刷新点 = 06-发布上线**（代码已通过 05 测试，为最终态），详见 `engine/flow/phase-06.md` §step-2-5-kb-refresh。

**04 阶段唯一动作**：在任务清单收尾时确认 `ADDED`/`DELETED` 项已如实登记（供 06 刷新时对照），**不执行** `gen-knowledge-base.py`。

### ★ Step 5.7：崩溃监控数据回收（2026-09-24 新增；仅当 Step 2.0 挂过采样器时执行）

> **为何必做**：宿主崩溃**根因未定性**，平台抓取的 cpu profile 存于 `%TEMP%\codebuddy-starvat*`
> 且会被系统清理 —— 本轮采样数据是唯一的成因证据来源，编码结束不导出即**证据灭失**。

| 动作 | 命令 / 位置 |
|------|------------|
| 停止采样 | `New-Item {IDE}/temp/eh-monitor/.stop -Force`（脚本到时亦自动退出） |
| 取回事件日志 | `{IDE}/temp/eh-monitor/events-*.log`（HostStarvation / EH 冷启动 / hook 超时 / RSS） |
| 取回资源曲线 | `{IDE}/temp/eh-monitor/samples-*.csv` |
| 取回 cpu profile | `{IDE}/temp/eh-monitor/profiles/`（有则交分析方） |
| 记录重派开销 | 本轮曾发生宿主终止时：记录「重派耗时 vs 首次耗时」实测值 |

★ 本轮若发生宿主终止：把 `events-*.log` 关键片段 + 重派开销**实测值**回写
`project/lessons-learned.md`，替换其中的估算口径（避免收益长期停留在估算）。

**交付标准**：所有任务 ✅ 完成，无 🔴 阻塞级审查问题，**模式候选已登记（有/无）**，用户确认"开发完成"；**清单状态列已回填 + 版式自检 ERROR 0**（`python scripts/doc_lint.py <清单>`）

> ★ 本处"等用户确认开发完成"的等待方式（三选一 + 时限/退化）见 `engine/collab/waiting-protocol.md`。

---

### ★ Step F：缺陷修复窗口（2026-09-23 DEFECT-1 新增；按需触发）

> **触发**：05 发现缺陷，且 `defects[]` 该条 `design_changed=false`（L1 实现缺陷 —— 03 技术方案仍成立）。
> **为何挂 04**：04 是唯一**免开闸**的合法落盘窗口（`../gate/gate-protocol.md` §一：`current_phase == "04"` ⇒ 写入全放行）；
> 05 阶段文档豁免表仅放行 `docs/iterations/`，源码/工程文件写入会被拦。**选项甲已定：不新增放行面。**

**六步（SSOT = `phase-steps.md`）**：

| 步骤 | 动作 | 关键要求 |
|------|------|---------|
| step-fix-1-register | 缺陷登记 | 写入 `defects[]`（`id` / `severity` / `root_cause_level: "L1"` / `design_changed: false`）；★ 与 05 报告「缺陷记录」节按 id 对账 |
| step-fix-1-5-handoff | 交接卡生成（§F0） | 落 `docs/iterations/<迭代ID>/04-开发实现/fix-handoff-D<n>.md`；**12 项字段齐全后**才开短会话执行 code / build / regress |
| step-fix-2-code | 修复编码 | 含项目构建文件的编译单元注册；改动文件须落在 03 方案 / 04 清单**已列范围**内（短会话内执行） |
| step-fix-3-build | 构建验证 | 涉后端码必须 `/t:Rebuild`（增量 Build 抓不到 CS1591/CS1573）；命令**禁 `>` / `2>&1` 重定向**（会命中危险段回落门禁） |
| step-fix-4-regress | 回归 | 失败用例 + 其动作链用例；★ 既有用例结果**不回改**，新增用例**续接编号** |
| step-fix-5-reclose | 缺陷关闭 | `defects[].status="fixed"` + `fixed_at` + `verified_by`；回 05 —— 三-C 会拦「仍有 `open` 缺陷时推进 06」 |

#### §F0 缺陷修复交接卡（2026-10-12 FIX-SHORTSESS 新增；★ 短会话前置，对应 `step-fix-1-5-handoff`）

**动机（2026-10-12 实测取证）**：

> 迭代 `2026-10-11-001-M2审核工作台二` 单日 16 个缺陷 / 10 个修复窗口。按轮 `lastStepInputTokens` 分桶：
> >600k 上下文轮次占 73%，单轮中位 **309s**、p90 **998s**；<200k 轮次中位仅 **20.5s** —— **15 倍差**。
> 同期单缺陷 `opened_at → fixed_at` 中位只有 8~18min ⇒ **"改 bug 慢"的瓶颈在会话上下文，不在编码本身**。
> 另：19 个会话 entry 的 Σ跨度 830.6min vs Σ轮内 366.7min（轮内仅占 44%）⇒ 一半墙钟是空档。

> ★★ **2026-10-23 复核：上述动机数据无法复现 ⇒ 收益估算已撤回（保留原文仅作历史记录）。**
>
> 用 `metrics/sessions/*.json` 的 `rounds[]` 重算同一迭代（119 轮 / 36 entries，覆盖 `phase-aggregates.csv` 所记 125 轮的 95%）：
> - `max(lastStepInputTokens) = 498,197` ⇒ **>600k 轮次 = 0**（该值与 `phase-aggregates.csv` 各阶段 `maxLastStepInputTokens` 的最大值一致，排除读取错误）；
> - 分桶单轮中位：0-100k **130.3s** / 100-200k **311.9s** / 200-300k **266.9s** / 300-400k **288.0s** / 400-600k **78.3s** ⇒ 不呈正相关，反而**逆相关**；
> - 每 entry **首轮中位 324.5s** > 非首轮 **173.7s** ⇒ **开新会话首轮更慢**（重建上下文的固定开销）。
>
> 证据：`docs/iterations/_跨迭代专题/verify-shortsess-motivation.py`（只读可复跑）；完整结论见 `docs/iterations/_跨迭代专题/2026-10-23-FIX-SHORTSESS-A-B验证清单（可执行）.md` §★前置。
>
> **口径影响（强制）**：
> 1. 「单轮节省 ≈ 4.8min/轮」成本守恒式**作废**，不得据此估算收益或写入方案；
> 2. 交接卡**降级为文档化/交接手段**（防隐性上下文丢失），不再作为提速手段；
> 3. 效果判据「单轮中位 ≤60s」**不作为验收门槛**；若要重启 A/B，须先按「同类任务口径」重新取证（同一类改动在高/低上下文下的耗时对照，而非全量轮次分桶）；
> 4. `step-fix-1-5-handoff` 步骤**保留** —— 卡片的信息固化价值独立于本条证伪。

**执行模型**：主会话只做 `step-fix-1-register` + `step-fix-1-5-handoff` + `step-fix-5-reclose`；`step-fix-2-code` / `-3-build` / `-4-regress` 三步在**新开的短会话**中执行 —— 交接卡即该短会话的全部上下文来源。

**成本守恒（★ 决定是否值得开短会话）**：~~单轮节省 ≈ 309s（>600k 上下文）− 20.5s（<200k）≈ **4.8min/轮**~~ **—— 本估算 2026-10-23 已作废（见上方复核块），不得用于收益测算。** 仍成立的纪律：交接卡**必须与 `defect-add` 同轮产出**（一次输出 = state-apply 命令 + 卡片文件），否则单独占一轮大上下文将吃掉收益。

> 判据：短会话内预计 **≥2 轮**才启用交接；**1 轮可完成的微修**（改一个文案 / 一处 CSS）**不交接**，留在主会话直接做（例：D-16/D-17/D-18 类）。

**交接卡必含字段（12 项 = 8 通用 + 4 缺陷专属）**：

- 通用 8 项（沿用 `runtime/NEXT-SESSION-HANDOFF.md` 与 `runtime/TOOL-INTV-实施开工交接.md` 既有范式）：
  - ① 一句话启动话术 ② 恢复入口（`runtime/ACTIVE` / state 路径 / `defects[]` 台账 / 既有用例结果保留口径）
  - ③ 已裁定事项（标注「勿重开讨论」）④ 事实源（文件:行号）⑤ 坑清单（实测、带行号）
  - ⑥ 基线实测值 + 复现命令 ⑦ 收口必检项 ⑧ 当前状态快照
- 缺陷专属 4 项：
  - ⑨ `fix_files` **精确路径清单** ⑩ 判档（L1 / L2 / L3）+ 方案依据行号
  - ⑪ 构建命令**原文**（涉后端码 `/t:Rebuild`；★ 禁 `>` / `2>&1` 重定向，会命中危险段回落门禁）
  - ⑫ 用例名（NUnit / E2E spec，新增用例续接编号）

**落盘路径**：`docs/iterations/<迭代ID>/04-开发实现/fix-handoff-D<n>.md`（05 / 06 阶段文档豁免表均放行该目录 ⇒ 无需开闸）。

**一缺陷一窗口**：每个修复窗口只处理 1 个缺陷；同根因批量合并必须在 `step-fix-*` 的 `note` 标注。

> 引擎对窗口内缺陷条数**无**限制 —— `phase-steps.md` 触发条件只写「存在 `open` 缺陷」，2026-10-12 的 F4 窗口一次修 D-12~D-15 四条亦为惯例 ⇒ 本条纯纪律。

**串行纪律（★ 防 CONC_BLOCK）**：短会话必须**串行**开启，前一窗口未收口不得启下一个。2026-10-12 同迭代实测：并发写保护 9 次 + `CONC_BLOCK` 7 次 = 16 次真实阻断。

**收尾归一化**：短会话结束必须跑一次 `state-apply summary`，否则主会话读不到进展。

> ★ **主会话自己用文件工具改写 state 后，同样要跑一次 `state-apply summary`** —— 实测 2026-10-13（迭代 `2026-10-12-001` 窗口 F1）：`replace_in_file` 直写 `.claude` 侧**不会双写**，`.codebuddy` 侧缺 `step-fix-*` 行而 `version` 却相同 ⇒ 只看 version 会误判"已同步"。判别 = 两侧**行数 + 关键行**同时比对，勿只比 version。

> canonical 在 `.claude` 侧；该命令完成双写 + ACTIVE Line2 同步 + validate + 备份留痕。

**效果判据（A/B 验证口径）**：短会话组单轮中位 **≤60s** 且缺陷**无 reopen**（不因漏改 fixture / 漏回写而重开）。判据不成立 ⇒ 交接卡非关键因子，本方案需重估。

**禁止**：

- ① 自造游离步骤块（历史 `phase_steps_04_d1fix`、`step-d18-*` 未被 SSOT 收录 ⇒ 审计看不见）
- ② 在 05 就地改码（除非用户手动开闸，且须在 `defects[].gate_window` 留痕）
- ③ L2 / L3 缺陷走本窗口（必须按判据回退 03 / 01）
- ④ **跳过交接卡直接开短会话**（隐性上下文丢失 ⇒ 漏改 e2e fixture / 漏回写文档）
- ⑤ **并行开启多个短会话**（命中 CONC_BLOCK，反而更慢）
