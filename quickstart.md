# 5 分钟快速入门

> 这不是完整的 Skill 文档，而是认知地图——告诉你去哪找什么。

## 一、一句话定位 [10s]

`iteration-workflow` 是一个 AI 辅助的迭代开发流程引擎。
你告诉 Agent"我要开始一个新需求"，它按 7 个阶段引导你——从需求分析到上线回顾。

---

## 二、流程概览 [2min]

### 七阶段环

```
01-需求分析 → 02-需求评审 → 03-技术方案 → 04-开发实现
                                                 ↓
              07-迭代回顾 ← 06-发布上线 ← 05-测试验证
```

每个阶段产出对应的文档（`需求文档.md` / `技术方案.md` / `测试报告.md` 等），
前一阶段的产出是下一阶段的输入。

### ACTIVE 指针

`runtime/ACTIVE` 文件记录"当前活跃的迭代 ID"。会话启动时 Agent 读取它，
自动恢复到上次中断的位置。**同一时间只有一个活跃迭代**。

### 任务清单

开发阶段（04）生成 `开发任务清单.md`，里面是按模块拆分的待办任务。
**进度完全由任务清单的勾选状态决定**——不打勾就是没做完。

---

## 三、关键规则 [1min]

### ★ 门禁铁律

**任何代码修改前，必须先过门禁检查。** 这是硬约束，三层防线：

| 门禁层 | 触发时机 | 作用 |
|--------|---------|------|
| 修改门禁 | Agent 准备调用写入工具时 | 确认存在活跃迭代、在 04 阶段 |
| 迭代门禁 | 用户请求"开始新迭代"时 | 检查无冲突的进行中迭代 |
| 步骤门禁 | 阶段推进时 | 确认上一步骤的 mandatory 项已完成 |

> **教训**：2026-07-15，"开始实施"不在触发词列表导致门禁被绕过。
> 如果你收到门禁阻止提示，说明保护机制正常工作——不是故障。

---

## 四、第一次使用 [1min]

### ⚠️ 前置步骤：注入冷启动门禁微核（CodeBuddy IDE 用户）

如果你使用 **CodeBuddy IDE**（非 Claude Code CLI），首次安装后需执行一次：

```bash
cd .codebuddy/skills/iteration-workflow
python scripts/setup-gate.py
```

> Claude Code CLI 用户可跳过——Hook 层已提供硬拦截保护。
> 也可在首次对话中由 Step A.5 自动检测并提示注入。

### 新项目初始化向导

在新项目中接入时，运行交互式向导自动完成全套配置：

```powershell
cd .codebuddy/skills/iteration-workflow
pwsh scripts/init-checklist.ps1 -ProjectPath "你的项目路径"
```

向导会引导你完成：`project.manifest.yaml` 项目配置、编码规范、审查规则、门禁微核注入等。
也可手动编辑 `project/` 下的配置文件（见下节文件地图）。

### 可选组件（默认都不装）

安装 skill 时**先问两句**（人或 Agent 执行安装都适用）：

> 1. 需要「QQ 通知通道」吗？把任务完成/待确认事项推到手机 QQ，并在你离开工位时驱动会话继续。要就加 `-WithQqbot`。
> 2. 需要「会话监控面板」吗？一个本地网页统一查看/回放各 CLI 会话（**一个实例服务多项目**）。要就加 `-WithSessionHub`。
>
> 默认都**不装**；跳过之后随时可补装。

```powershell
# 装：安装期一并带（两者可同时或分别加）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1 -WithQqbot
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1 -WithSessionHub

# 补装（skill 早已装好，之后才想要）：轻量，不备份、不重装引擎
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1 -WithQqbot -ComponentsOnly
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1 -WithSessionHub -ComponentsOnly

# 查状态（两个组件一起报）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1 -ComponentsOnly
```

装完只是「文件到位」：真正启用要你自己执行（凭据 / 自启 / 通知开关 / 项目登记都在那一步）。

- qqbot：在项目根跑 `powershell -File tools\qqbot\install-all.ps1`。细节见 `tools/qqbot/README.md`。
- session-hub：跑 `%LOCALAPPDATA%\codebuddy-hub\install-all.ps1 -ProjectRoot <项目根> -ProjectId <id>`
  —— 共享型**代码不在项目里**（主动拷进项目会与运行实例抢 18766 端口），细节见 `tools/session-hub/README.md`。
- 另有 `gate`（开闸执行器 `tools\gate\open-bypass.js`）：**随 `-WithQqbot` 同装、无独立开关**（执行器离开 QQ 服务即不可用，白名单也住在 qqbot 实例配置里）。要让「QQ 卡片确认」真的执行命令，还须在 `tools\qqbot\daemon.config.json` 放开
  `"commandAllowlist": ["node tools/gate/open-bypass.js"]` 并重启服务；判据 = `/health` 的 `cmdPolicy` 从 `config-only` 变 `allowlist`。

均仅 Windows（install.sh 接受同名参数但只提示、不拷贝）。

状态别把「目录在」当成「已生效」——两类组件的判据不同：

| 组件 | 状态 | 判据 | 下一步 |
|---|---|---|---|
| qqbot | 未分发 | `<项目根>\tools\qqbot` 不存在 | `-WithQqbot -ComponentsOnly` |
| qqbot | 已分发未启用 | 目录在，但 manifest 的 `notifications.adapter` 不是 `qqbot` | 跑一次 `tools\qqbot\install-all.ps1` |
| qqbot | 已启用 | 目录在 **且** adapter = `qqbot` | `curl http://127.0.0.1:18765/health` |
| gate | 未分发 | `<项目根>\tools\gate\open-bypass.js` 不存在 | 重跑 `-WithQqbot -ComponentsOnly`（随 qqbot 同装） |
| gate | 已分发未放开 | 文件在，但 `commandAllowlist` 为空 / 不含该脚本（`/health` 仍 `config-only`） | 在 `tools\qqbot\daemon.config.json` 加一行并重启服务 |
| gate | 已启用 | `/health` 的 `cmdPolicy=allowlist` | 发卡：`node tools\qqbot\request-confirm.js --command "node tools/gate/open-bypass.js --ttl N"` |
| session-hub | 未分发 | `%LOCALAPPDATA%\codebuddy-hub\server.js` 不存在 | `-WithSessionHub -ComponentsOnly` |
| session-hub | 已分发未启用 | 代码在，但本项目 id 不在 `projects[]` | `install-all.ps1 -ProjectRoot <根> -ProjectId <id>` |
| session-hub | 已启用 | 在清单 **且** `/p/<id>/health` 200 | 打开 `http://127.0.0.1:18766/p/<id>/` |
| session-hub | 已登记但探活失败 | 在清单但探活不通（端口冲突 / 未启动） | `%LOCALAPPDATA%\codebuddy-hub\start-hub.ps1` |

查询：`scripts\install.ps1 -ComponentsOnly`（只读）。组件的通用规范（位置与主从、唯一入口、三态/四态、生命周期、共享型 L5）见引擎仓库 design/optional-component-distribution.md。

### 典型对话

```
你：开始一个新迭代
Agent：→ 创建迭代 → 进入 01 需求分析 → 问你需求细节
你：（描述需求）
Agent：→ 生成需求文档 → 进入 02 需求评审 → 评审结果
你：通过
Agent：→ 进入 03 技术方案 → 探索代码 → 生成方案
你：确认方案
Agent：→ 进入 04 开发实现 → 生成任务清单 → 逐一实现
你：确认任务完成
Agent：→ 进入 05 测试验证 → 生成用例 → 自动执行
...
```

### ⚠️ 你需要参与确认的阶段

| 阶段 | 你的介入点 |
|:---:|------|
| 02 需求评审 | 审阅 Agent 的评审结果，决定通过/修正 |
| 03 技术方案 | 确认方案方向是否可行 |
| 05 测试验证 | 手动测试 Agent 无法自动执行的用例 |
| 06 发布上线 | 确认部署完成 |

**Agent 不会全自动跑完全程**——关键决策点必须等你确认后才进入下一阶段。

---

## 五、常用意图速查 [30s]

| 你想做的事 | 对 Agent 说 | 会发生什么 |
|-----------|-----------|-----------|
| 看当前进度 | "当前什么阶段？" | 只读 `ACTIVE` 文件，瞬间返回 |
| 看任务清单 | "查看任务清单" | 读 `ACTIVE` + 任务清单 + `state.yaml` |
| 开始新需求 | "开始一个新迭代" | 全量加载，创建迭代，进入 01 阶段 |
| 修改代码 | "帮我改一下 XX" | 先过门禁 → 确认在正确的阶段 → 执行修改 |
| 继续上次 | "继续迭代" | 恢复上次中断位置的上下文 |
| 发布部署 | "部署到测试服务器" | 进入 06 阶段流程 |
| 归档 | "归档迭代" | 06 阶段归档 → 进入 07 回顾 |

---

## 六、文件地图（核心 6 个） [30s]

| 文件 | 干什么的 | 什么时候看 |
|------|---------|-----------|
| `SKILL.md` | Skill 入口，路由表 + 原则摘要 | 首次了解 |
| `engine/gate/gate-protocol.md` | 三道门禁完整规则 | 想知道"为什么改不了代码" |
| `engine/flow/workflow-engine.md` | 七阶段详细定义 | 想深入理解某个阶段 |
| `engine/state/state-protocol.md` | 状态文件格式与读写规则 | 排查状态文件问题 |
| `engine/flow/phase-steps.md` | 各阶段步骤清单（唯一真源） | 确认某阶段的步骤是否完整 |
| `project/project.manifest.yaml` | 项目配置（路径/技术栈/编译单元） | 新项目接入 |

> 完整文件清单 48 个，日常使用只需这 6 个。

---

## ⚠️ 常见误解 [30s]

| 误解 | 实际情况 |
|------|---------|
| "Agent 会全自动完成所有阶段" | 不会。02/03/05/06 阶段你必须参与确认和决策。 |
| "门禁阻断 = 出 bug 了" | 门禁阻断是**保护机制正常工作**。没活跃迭代就改代码可能造成数据混乱。 |
| "任何说法都能触发 Skill" | 虽然已大幅拓宽触发词，但极端边缘的表述仍可能漏掉。如果你说了改代码但 Agent 没走门禁，说"先过门禁"即可纠正。 |
| "暂停的迭代会自动恢复" | 暂停后你需要明确说"恢复迭代"才会继续，不会自动悄悄继续。 |
