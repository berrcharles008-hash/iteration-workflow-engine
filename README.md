# sj-iteration-workflow-engine

<p align="center">
  <a href="#中文">🇨🇳 中文</a> · <a href="#english">🇬🇧 English</a>
</p>

---

<a name="中文"></a>

## 🇨🇳 迭代开发工作流引擎

> 七阶段标准化流程，为 AI 驱动的开发协作而生。

将代码变更纳入结构化迭代流程，解决"AI 直接改代码 → 无法追踪 → 反复出同类问题"的困境。通过**门禁协议**、**状态文件**、**自动复盘**三大机制，确保每次修改都有记录、有审查、有沉淀。

### 核心概念

```
┌─────────────────────────────────────────────────────────┐
│                   七阶段工作流                            │
│                                                         │
│  01       02       03       04       05       06       07│
│ 需求 →  评审 →  方案 →  开发 →  测试 →  发布 →  回顾    │
│                                                         │
│  ───── 门禁协议 ──── 状态文件 ──── 自动复盘 ──────────  │
└─────────────────────────────────────────────────────────┘
```

| 阶段 | 产出 | 核心动作 |
|:----:|------|---------|
| 01-需求分析 | 需求文档 | 读取 Spec 活文档 → 与用户确认需求 |
| 02-需求评审 | 评审记录 | Reviewer 视角审阅 → 提出问题 → 用户决议 |
| 03-技术方案 | 技术方案设计 | 代码探索 → 方案 → Delta 标记 → 命名冲突预检 |
| 04-开发实现 | 任务清单 + 代码 | 清单生成 → 审查 → 确认 → Team Agent 并行编码 → 构建 → 代码审查 |
| 05-测试验证 | 测试报告 | 构建验证 → 用例生成 → 自动执行 → 降级手动 |
| 06-发布上线 | 上线记录 | 编译 → 部署 → Spec 活文档更新 → 归档 |
| 07-迭代回顾 | 迭代回顾报告 | 总结反思 → 问题清单 → 模式沉淀 → 归档释放 |

### 目录结构

```
sj-iteration-workflow-engine/
├── engine/                          ← 核心引擎文件（2026-11-24 起按 8 组分区）
│   ├── flow/                        ← 主流程：workflow-engine · phase-steps · phase-01~07 · complexity-scoring
│   ├── startup/                     ← 启动协议：startup-protocol（+ step-a5 / step-e）
│   ├── gate/                        ← 门禁协议 + 实现：gate-protocol · gate-decision-table · *.mjs（7 个）
│   ├── state/                       ← 状态读写规范：state-protocol
│   ├── collab/                      ← 协作：waiting · team-agent · cross-review · multi-story · self-heal
│   ├── governance/                  ← 治理：evolution-safety · consistency-checklist · capability-map · lessons-learned
│   ├── context/                     ← 上下文纪律：context-discipline · template-injection
│   ├── domain/                      ← 领域规范：naming-conflict-check · delta-marking · doc-style-guide
│   ├── rules/                       ← 规则注入清单（manifest.json，唯一事实源）
│   └── templates/                   ← 阶段文档模板（18 个 md + manifest.json）
├── design/                          ← 设计文档（分层架构、方案分析等）
├── scripts/                         ← 工具脚本
│   ├── review-models-configurator.py
│   ├── review-gateway.py
│   ├── setup-gate.py                ← 微核注入脚本 (P-045)
│   ├── gen-knowledge-base.py        ← L1/L2/L3 知识库生成/过时检测
│   ├── init-checklist.ps1           ← 项目初始化向导 (P-039)
│   └── run-gate-tests.mjs           ← 门禁回归测试
├── SKILL.md                         ← Claude Code 入口
└── SKILL.template.md                ← 新项目初始化模板
```

### 核心机制

> ★ `engine/governance/capability-map.md` = 全部能力的索引层（11 域 · 78 项 · 状态标记）；本 README 只列目录与核心机制，新增/变更机制后须同批更新能力地图。

#### 三道门禁

| 门禁 | 拦截时机 | 拦截条件 |
|:----:|---------|---------|
| **修改门禁** | Agent 准备写入文件时 | 无活跃迭代 或 不在 04 阶段 |
| **迭代门禁** | 用户请求新迭代时 | 当前迭代未完成 |
| **步骤门禁** | 跳转阶段时 | 前置步骤未完成 |

#### 状态持久化

每次操作后自动写入 `runtime/{ITERATION_ID}.state.yaml`，对话重启后自动恢复上下文。

#### 自动复盘

每个阶段结束时自动执行五步复盘，提炼模式写入 `lessons-learned.md`，持续进化。

### 快速开始

#### 在项目中接入

引擎代码已直接内嵌在 `{IDE}/skills/iteration-workflow/` 中，无需额外安装。首次使用 Skill 时会自动引导配置。

项目级配置位于 `project/` 目录下，请根据项目实际情况编辑：

- `project.manifest.yaml` — 项目路径和技术栈配置
- `coding-conventions.md` — 项目编码规范
- `code-review-rules.md` — 代码审查规则矩阵
- `deploy-config.yaml` — 部署配置

> 或运行交互式初始化向导，自动完成全套配置：
> ```powershell
> pwsh scripts/init-checklist.ps1 -ProjectPath "你的项目路径"
> ```

#### 可选组件（默认不装）

可选组件与核心引擎分开分发：默认**不安装**，需要时显式开启。安装期由安装器（或代为执行安装的 Agent）先问一句「是否需要 QQ 通知通道 / 会话监控面板」，同意才装、拒绝则不装。组件分两类（per-project vs 共享型），两个**开关**互相独立；`gate` 没有自己的开关 —— 它随 `-WithQqbot` 同装（执行器离开 QQ 服务即不可用，理由见下表注）。

| 组件 | 类型 | 作用 | 开关 |
|---|---|---|---|
| `qqbot` | per-project | QQ 通知 + 双向确认：任务完成推送、待确认 `#N` 回执、工位外驱动会话继续、成员卡死告警 | `install.ps1 -WithQqbot` |
| `gate` | per-project（随 qqbot 同装） | 开闸执行器 `tools/gate/open-bypass.js`：让「QQ 卡片确认」真正落 `.gate-bypass` 标记（Agent 直跑仍被拒，用户确认 + TTL + 审计三重护栏） | 无独立开关，随 `-WithQqbot` |
| `session-hub` | 共享型（一进程服务 N 个项目） | 会话监控中心：登记 + 实时查看 + 回放各 CLI headless 会话，`/p/<id>/` 按项目隔离 | `install.ps1 -WithSessionHub` |

> `gate` 为什么不设独立开关：它的第一道护栏是环境令牌 `QQ_CONFIRM_ID`，**只有 qqbot 服务执行「用户已确认的待确认项」时才会注入**；允许哪些命令执行的白名单也住在 qqbot 的实例配置（`tools/qqbot/daemon.config.json` → `commandAllowlist`）。单独装执行器只会得到「装了没人能调」或「白名单指向不存在的文件」两种半装。

```powershell
# 安装期一并装（Windows）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1 -WithQqbot
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1 -WithSessionHub

# 已装过 skill，之后才想加（轻量：不备份 IDE 目录、不重装引擎）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1 -WithQqbot -ComponentsOnly
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1 -WithSessionHub -ComponentsOnly

# 只查组件状态（两个组件一起报）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1 -ComponentsOnly
```

边界（刻意如此，勿当成缺失）：

- 安装器**只拷贝** tools 目录下的 qqbot 工具包 → `<项目根>\tools\qqbot`，并幂等追加 .gitignore 规则（凭据文件 qqbot.creds.json 含 secret，禁止入库）；
- `-WithQqbot` 同批拷贝 `tools\gate\open-bypass.js`：它**无需排除清单**（无 secret / 无 runtime / 无实例配置），但白名单是**每项目手改**的实例配置 —— 装完还须在 `tools\qqbot\daemon.config.json` 放开 `"commandAllowlist": ["node tools/gate/open-bypass.js"]`，`/health` 的 `cmdPolicy` 从 `config-only` 变 `allowlist` 才算真正生效；
- 它**不会**注册自启、创建计划任务、启动服务、改 `notifications.adapter` —— 这几项都是单机单实例（快捷方式名 / 计划任务名 / 端口 18765 全局唯一，第二个项目装一遍会静默顶掉第一个），必须由你在自己项目里执行 tools\qqbot\install-all.ps1；
- 组件的启用、运维与卸载见 tools/qqbot/README.md；
- **状态三态**：未分发 / 已分发**未启用** / 已启用 —— 查询用 `install.ps1 -ComponentsOnly`（只读，不改任何文件）。判据唯一来源是 manifest 的 `notifications.adapter`，「目录在」不等于「已生效」；`gate` 的额外判据是 `/health` 的 `cmdPolicy=allowlist`（文件在 ≠ 命令被允许）；
- **分发源 = 引擎仓库顶层的 tools 目录，不常驻项目**（不在 skill 目录里留副本：副本无更新责任人，且容易被误当活实例跑）；
- 该组件仅支持 Windows；install.sh 接受同名参数但只提示、不拷贝（装一份跑不起来的工具包比不装更糟）。
- **session-hub 是共享型**：安装器只把代码同步到宿主层 `%LOCALAPPDATA%\codebuddy-hub`，**不在项目侧留任何副本**（第二份代码会与运行实例抢 18766 端口），也不写 .gitignore（项目侧零落盘）。登记项目 / 启动 / 自启必须你显式执行 `%LOCALAPPDATA%\codebuddy-hub\install-all.ps1 -ProjectRoot <项目根> -ProjectId <id>`；
- **共享型是四态**：未分发 / 代码在但**本项目未登记**（`projects[]` 里没有本项目，最容易误读的一态）/ 已启用（本项目在清单 **且** `/p/<id>/health` 200）/ 已登记但探活失败（degraded）。无前缀 `/health` 只代表缺省项目，不能证明本项目已启用；规则见 design/optional-component-distribution.md L5。

### 项目级覆盖

项目可在 `{IDE}/skills/iteration-workflow/project/` 下创建以下文件覆盖引擎默认行为：

| 文件 | 用途 | Git 跟踪 |
|------|------|:--------:|
| `project.manifest.yaml` | 项目路径和技术栈配置 | ✅ |
| `coding-conventions.md` | 项目编码规范 | ✅ |
| `code-review-rules.md` | 项目代码审查规则矩阵 | ✅ |
| `context-conventions.md` | 项目上下文约定 | ✅ |
| `deploy-config.yaml` | 部署配置 | ✅ |
| `lessons-learned.md` | 项目级模式库 | ❌ 本地 |
| `review-models.json` | 外部审查模型 API 配置 | ❌ 本地 |

### 设计原则

1. **文档驱动** — 每个阶段的产出文档是下一阶段的输入
2. **门禁强制** — 所有代码修改必须经过门禁检查
3. **渐进采用** — 不强制配置外部模型，不配置则自动降级为默认行为
4. **自我进化** — 引擎自身也遵循七阶段工作流迭代改进
5. **与工具无关** — 设计上不绑定 Claude Code，可适配其他 AI 编码工具

---

<a name="english"></a>

## 🇬🇧 Iteration Workflow Engine

> A 7-phase standardized workflow engine designed for AI-driven development collaboration.

Structure code changes into a disciplined iteration process, solving the "AI modifies code directly → no traceability → same issues recur" dilemma. Three core mechanisms — **Gate Protocol**, **State Persistence**, and **Auto Retrospective** — ensure every change is tracked, reviewed, and learned from.

### Core Concepts

```
┌─────────────────────────────────────────────────────────┐
│                  7-Phase Workflow                        │
│                                                         │
│  01       02       03       04       05       06       07│
│ Req. →  Review →  Design →  Code →  Test →  Deploy →   │
│                                                         │
│  ─── Gate Protocol ─ State File ─ Auto Retrospect ───  │
└─────────────────────────────────────────────────────────┘
```

| Phase | Output | Key Actions |
|:-----:|--------|-------------|
| 01-Requirement | Requirement doc | Read spec docs → confirm with user |
| 02-Review | Review record | Reviewer perspective → raise issues → user resolution |
| 03-Technical Design | Design doc | Code exploration → solution → Delta tags → naming conflict check |
| 04-Implementation | Task list + code | Task list generation → review → confirm → Team Agent parallel coding → build → code review |
| 05-Verification | Test report | Build verification → test case generation → auto execution → manual fallback |
| 06-Release | Release record | Compile → deploy → spec doc update → archive |
| 07-Retrospective | Retro report | Summary → issue list → pattern extraction → archive release |

### Directory Structure

```
sj-iteration-workflow-engine/
├── engine/                          ← Core engine files (8 groups since 2026-11-24)
│   ├── flow/                        ← Flow: workflow-engine · phase-steps · phase-01~07 · complexity-scoring
│   ├── startup/                     ← Startup protocol: startup-protocol (+ step-a5 / step-e)
│   ├── gate/                        ← Gate protocol + implementation: gate-protocol · gate-decision-table · *.mjs
│   ├── state/                       ← State file R/W specification: state-protocol
│   ├── collab/                      ← Collaboration: waiting · team-agent · cross-review · multi-story · self-heal
│   ├── governance/                  ← Governance: evolution-safety · consistency-checklist · capability-map · lessons-learned
│   ├── context/                     ← Context discipline: context-discipline · template-injection
│   ├── domain/                      ← Domain rules: naming-conflict-check · delta-marking · doc-style-guide
│   ├── rules/                       ← Rule injection manifest (manifest.json, single source of truth)
│   └── templates/                   ← Phase document templates (18 md + manifest.json)
├── design/                          ← Design documents (layering, analysis, etc.)
├── scripts/                         ← Tool scripts
│   ├── review-models-configurator.py
│   ├── review-gateway.py
│   ├── setup-gate.py                ← Nucleus injection (P-045)
│   ├── gen-knowledge-base.py        ← L1/L2/L3 knowledge base generator
│   ├── init-checklist.ps1           ← Project init wizard (P-039)
│   └── run-gate-tests.mjs           ← Gate regression test
├── SKILL.md                         ← Claude Code SKILL entry
└── SKILL.template.md                ← Project init template
```

### Core Mechanisms

> ★ `engine/governance/capability-map.md` = the index layer of all capabilities (11 domains · 78 items · status marks); this README lists only the directory tree and core mechanisms — update the capability map in the same batch as any mechanism change.

#### Three Gates

| Gate | Trigger | Block Condition |
|:----:|---------|-----------------|
| **Modification Gate** | Agent about to write files | No active iteration or not in phase 04 |
| **Iteration Gate** | User requests new iteration | Current iteration not completed |
| **Step Gate** | Phase transition requested | Prerequisite steps incomplete |

#### State Persistence

State is automatically written to `runtime/{ITERATION_ID}.state.yaml` after each operation, enabling context recovery across conversation restarts.

#### Auto Retrospective

At the end of each phase, a 5-step retrospective runs automatically, extracting patterns into `lessons-learned.md` for continuous improvement.

### Quick Start

#### Add to Your Project

The engine code is already embedded in `{IDE}/skills/iteration-workflow/` — no additional installation required. Configuration is auto-prompted on first Skill load.

Project-level configuration lives in `project/`. Edit these files to match your project:

- `project.manifest.yaml` — Project paths & tech stack
- `coding-conventions.md` — Project coding conventions
- `code-review-rules.md` — Code review rules matrix
- `deploy-config.yaml` — Deploy configuration

> Or run the interactive setup wizard:
> ```powershell
> pwsh scripts/init-checklist.ps1 -ProjectPath "your-project-path"
> ```

#### Optional Component (off by default)

Optional components ship separately from the core engine: **nothing is installed by default**; opt in explicitly. At install time the installer (or the agent driving it) should first ask "do you want the QQ notification channel / session monitor?" — install only on a yes. Components come in two types (per-project vs shared) and the two **switches** are independent; `gate` has no switch of its own — it ships with `-WithQqbot` (the executor is useless without the QQ service, see the note below the table).

| Component | Type | What it does | Switch |
|---|---|---|---|
| `qqbot` | per-project | QQ notifications + two-way confirmation: completion push, pending `#N` replies, driving a session while away from the desk, stalled-teammate alerts | `install.ps1 -WithQqbot` |
| `gate` | per-project (shipped with qqbot) | Bypass executor `tools/gate/open-bypass.js`: turns a QQ-card confirmation into an actual `.gate-bypass` marker (a direct agent run is still refused — user confirm + TTL + audit) | no separate switch, ships with `-WithQqbot` |
| `session-hub` | shared (one process serves N projects) | Session monitor: register + live view + replay of headless CLI sessions, isolated per project under `/p/<id>/` | `install.ps1 -WithSessionHub` |

> Why `gate` has no switch of its own: its first guard is the `QQ_CONFIRM_ID` env token, which **only the qqbot service injects when it executes a user-confirmed pending item**; the command allowlist also lives in the qqbot instance config (`tools/qqbot/daemon.config.json` → `commandAllowlist`). Shipping the executor alone yields "nobody can invoke it" or "the allowlist points at a missing file".

```powershell
# Install together with the skill (Windows)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1 -WithQqbot
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1 -WithSessionHub

# Skill already installed, add it later (light: no IDE backup, no engine re-copy)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1 -WithQqbot -ComponentsOnly
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1 -WithSessionHub -ComponentsOnly

# Status only (reports both components)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1 -ComponentsOnly
```

Boundaries (by design, not omissions):

- The installer **only copies** the qqbot toolkit under tools → `<project root>\tools\qqbot`, and idempotently appends .gitignore rules (the credentials file qqbot.creds.json holds a secret — never commit it);
- `-WithQqbot` also copies `tools\gate\open-bypass.js`: it needs **no exclusion list** (no secret / no runtime / no instance config), but the allowlist is a **per-project, hand-edited** instance setting — after installing you must open `"commandAllowlist": ["node tools/gate/open-bypass.js"]` in `tools\qqbot\daemon.config.json`; only when `/health` reports `cmdPolicy: allowlist` (up from `config-only`) is it really enabled;
- It does **not** register autostart, create the scheduled task, start the service, or flip `notifications.adapter` — those are per-host singletons (shortcut name / task name / port 18765 are globally unique; a second project silently takes over the first), so you must run tools\qqbot\install-all.ps1 in your own project;
- Enable / operate / uninstall: see tools/qqbot/README.md;
- **Three states**: not distributed / distributed but **not enabled** / enabled — query with `install.ps1 -ComponentsOnly` (read-only). The single source of truth is `notifications.adapter` in the manifest; "the directory exists" is not "it is active". For `gate` the extra criterion is `cmdPolicy=allowlist` on `/health` (file present ≠ command allowed);
- **Distribution source = the top-level tools directory of the engine repo; it does not live in the project** (no copy inside the skill dir: a copy has no update owner and is easily mistaken for the live instance);
- Windows only. install.sh accepts the same flags but only prints a note (shipping a toolkit that cannot run is worse than not shipping it).
- **session-hub is a shared component**: the installer only syncs code to the host layer `%LOCALAPPDATA%\codebuddy-hub` — it leaves **no copy in the project** (a second copy fights the live instance for port 18766) and touches no .gitignore (zero project-side writes). Registering the project / starting / autostart must be done by you: `%LOCALAPPDATA%\codebuddy-hub\install-all.ps1 -ProjectRoot <root> -ProjectId <id>`;
- **Shared components have four states**: not distributed / code present but **this project is not registered** (not in `projects[]` — the easiest one to misread) / enabled (in the list **and** `/p/<id>/health` returns 200) / registered but probe failed (degraded). A prefix-less `/health` only reflects the default project and does not prove this project is enabled; see design/optional-component-distribution.md L5.

### Project-Level Overrides

Projects can override engine defaults by creating files under `{IDE}/skills/iteration-workflow/project/`:

| File | Purpose | Git Tracked |
|------|---------|:-----------:|
| `project.manifest.yaml` | Project paths & tech stack | ✅ |
| `coding-conventions.md` | Project coding conventions | ✅ |
| `code-review-rules.md` | Code review rules matrix | ✅ |
| `context-conventions.md` | Project context conventions | ✅ |
| `deploy-config.yaml` | Deploy configuration | ✅ |
| `lessons-learned.md` | Project pattern library | ❌ Local |
| `review-models.json` | External review model config | ❌ Local |

### Design Principles

1. **Document-Driven** — Each phase's output is the next phase's input
2. **Gate-Enforced** — All code changes must pass gate checks
3. **Progressive Adoption** — External models are optional; zero-config defaults to built-in behavior
4. **Self-Evolving** — The engine itself follows the same 7-phase workflow for improvements
5. **Tool-Agnostic** — Designed for Claude Code but adaptable to any AI coding assistant