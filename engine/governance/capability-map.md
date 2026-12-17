# Skill 能力地图（capability-map）

> 用途：**一页看清本 skill 具备哪些能力、各自落在哪个文件、当前处于什么状态**。
> 定位：**索引层**——只回答"有什么 / 在哪 / 什么状态"；细则一律以落点文件为准（单点权威，本图不复制细则）。
> 阅读顺序：本图 → `engine/startup/startup-protocol.md`（惰性加载表 = 文件视角）→ 落点文件。
> ★ 维护义务：任何引擎机制新增/变更/退役后**同批更新本图**；本图随引擎回流源仓库。
> ★ 基准：skill 内文件 = 相对 skill 根（反引号）；**项目侧文件（tools/、docs/ 等）以文字给出，不加反引号**。
> ★ 锚约定：落点用**文件 + 节名/标题串**（禁用行号——写入即漂移，P-139）。
> ★ 状态列 = **落盘时点快照**；权威状态见 `runtime/TOOLING-TODO.md` 观察项与实测（本列由维护义务更新，不烧录细节）。

<!-- doc-lint: allow D1,D4 -->
<!-- 豁免理由：D1 = 落点/变更记录属「文件+节名」证据型长单元格，压到 60 字须删文件路径（违背 §锚约定）；
     D4 = 🆕 为本图「状态图例」自定的状态标记，非装饰 emoji。其余规则照常检查。 -->

## 状态图例

| 标记 | 含义 |
|:--:|:--|
| ✅ | 长期运行（已多迭代验证） |
| 🆕 | TOOL-INTV A+B 批（2026-10-10）新增 |
| ⏳ | 待业务迭代实测（观察项） |
| ⚠️ | 已知缺口 / 边界 |

---

## 1. 流程主干（9）

| 能力 | 说明 | 落点 | 状态 |
|:--|:--|:--|:--:|
| 七阶段流程与阶段推进 | 01→07 标准流程 + 阶段确认门 | `../flow/workflow-engine.md` · `../flow/phase-01.md`~`../flow/phase-07.md` · `../flow/phase-steps.md` | ✅ |
| 复杂度自适应 | 9 因素评分决定审查/流程强度 | `../flow/complexity-scoring.md` | ✅ |
| 步骤清单 SSOT | phase_steps 单权威 | `../flow/phase-steps.md` · `../state/state-protocol.md` §八 | ✅ |
| 迭代门禁 | 新建/废弃/暂停/删除约束 | `../gate/gate-protocol.md` §二 | ✅ |
| 中断恢复 | ACTIVE + state 双副本 + 断点续跑 | `../state/state-protocol.md` §四/§六 | ✅ |
| 轻量查询快速退出 | 只读查询不启流程 | `SKILL.md` §轻量查询 | ✅ |
| 多 Story 并行 | 单迭代多故事并行编排 | `../collab/multi-story-workflow.md` | ✅ |
| 每日工作日志 | Step E（对话结束前） | `../startup/startup-protocol-step-e.md` | ✅ |
| 本地文件自检 | Step A.5（缺文件/微核过旧时） | `../startup/startup-protocol-step-a5.md` | ✅ |

## 2. 需求澄清（01-02）（9）

| 能力 | 说明 | 落点 | 状态 |
|:--|:--|:--|:--:|
| 复述确认 | 先复述意图请确认，未确认不进追问 | `../flow/phase-01.md` §step-2-5 步 0 | 🆕⏳ |
| 动态追问 | 每轮 ≤3 问，无新暴露即收敛 | `../flow/phase-01.md` §step-2-5 步 1 | 🆕⏳ |
| 5W2H 兜底校验 | 七维完备性下限 | `../flow/phase-01.md` §step-2-5 步 2 | ✅ |
| 需求歧义消解 | ≥2 种解释 ⇒ 列候选选 | `../flow/phase-02.md` §需求歧义消解 | 🆕⏳ |
| 必须/建议分层 | 必须项缺失 ⇒ 🟡 不放过（正文两段） | `../flow/phase-02.md` "★ 必须明确 / 建议明确"两段 | 🆕⏳ |
| 澄清复审轮 | 新信息 ⇒ 复审；上限 3 | `../flow/phase-02.md` §澄清复审轮 | 🆕⏳ |
| 业务规则三段式 | 功能点/业务规则/验收标准闭环 | `templates/phase-01-需求记录.md` §4.1 · `templates/phase-02-需求评审.md` §3.1 | 🆕⏳ |
| 共享语言 CONTEXT | 术语映射快照 | `../flow/phase-01.md` §step-2-6 | ✅ |
| 目录对比 dir-diff | 起点扫目录 vs L1 | `../flow/phase-01.md` §step-1.6-dir-diff | ✅ |

## 3. 知识蒸馏（04-07）（8）

| 能力 | 说明 | 落点 | 状态 |
|:--|:--|:--|:--:|
| 模式候选现场登记 | 审查问题即记 `PC-xxx`（4 类） | `../flow/phase-04.md` §Step 5.5b | 🆕⏳ |
| 候选区清池 | 07 逐条转正/丢弃 | `../flow/phase-07.md` §Step 3 附 · `project/lessons-learned.md` 候选区 | 🆕⏳ |
| 置信度维护 | 0~1 分档 + 07 升降档 + 蒸馏剥离 | `../governance/lessons-learned.md` §七 | 🆕⏳ |
| 知识资产抽取 | 骨架/问答 → 项目层模板（两段式） | `../flow/phase-07.md` §Step 3 附 | 🆕⏳⚠️ |
| 端到端复盘 | 07 全等级 + 立即写入 + 落地验证 | `../flow/phase-07.md` §Step 5 / §6.1 | ✅ |
| 模式库蒸馏 | 活跃 >15 ⇒ 01-03 窗口 | `../governance/lessons-learned.md` §七 | ✅ |
| 前置注入 | 01 起点全量注入活跃区（≤20/≤10K） | `../flow/phase-01.md` 前置步骤 3 | 🆕⏳ |
| 事故案例库 | 编号/根因/内化位置 | `project/lessons-learned.md` 事故记录区 | ✅ |

## 4. 门禁与安全（11）

| 能力 | 说明 | 落点 | 状态 |
|:--|:--|:--|:--:|
| 修改门禁 | PreToolUse hook 阶段化放行面 | `engine/gate/gate-check.mjs` · `../gate/gate-protocol.md` §一 | ✅ |
| 门禁决策表 | 判定场景速查 | `../gate/gate-decision-table.md` | ✅ |
| 逃生口 | 手动标记（用户创建） | `../gate/gate-protocol.md` §一/§四 | ✅ |
| QQ 开闸通道 | 确认卡 ⇒ 服务执行 ⇒ revoke | 项目侧 tools/qqbot/request-confirm.js · tools/gate/open-bypass.js | ✅ |
| 关闸验证三件套 | 复现/负向对照/回归（措辞源 P-118） | `../gate/gate-protocol.md` §一/§四 · `project/lessons-learned.md` P-118 | ✅ |
| 删除类清单锚定 | delete_allow + `- path:` 结构 | `../gate/gate-protocol.md` §04 阶段的删除类操作校验 | ✅ |
| 多会话写者互斥 | 同文件并发写保护（CONC） | `engine/gate/gate-check.mjs` | ✅ |
| 不可逆动作决策回路 | 授权 + 登记双要件 | `engine/gate/gate-check.mjs`（IRREVERSIBLE_RE）· `../gate/gate-protocol.md` | ✅ |
| 记忆配额守卫 | MEMORY.md 写前估算 + 拦截 | `engine/gate/gate-check.mjs` | ✅ |
| VCS 判定档（G12） | `vcs.type` 派生三张判定表（svn/git/none）；缺省**逐元素等价**（含 flags 与顺序） | `engine/gate/vcs-profile.mjs` · `../gate/gate-protocol.md` §四-A | ✅ |
| 出站通知适配器（G11） | 三处出站统一 `send()`（静默下沉 + `mode` 分通道）；入站 ask 不入 | `engine/gate/notify-adapter.mjs` | ✅ |

## 5. 状态与恢复（7）

| 能力 | 说明 | 落点 | 状态 |
|:--|:--|:--|:--:|
| state 双副本 | 本宿主侧 canonical + 镜像面白名单（FIX-49；v2.4 = 单写本侧，跨侧一致经 `sync-runtime.py` 按需收敛） | `../state/state-protocol.md` §三/§六/§9.0 | ✅ |
| state-apply 意图通道 | 22 命令（set-block 非只读；含 ★只读 5 条：resume / artifact-check / freeze-check / freeze-restore / -h） | `scripts/state-apply.py` · `../state/state-protocol.md` §9.6 | ✅ |
| 脚本失败限次自愈 | 3 类白名单 × 各 3 次 + 7 项禁止清单 + `self_heal` 事件契约 | `engine/collab/self-heal-protocol.md` §1 | ✅ |
| 严格校验 | YAML + 字段/枚举 | `scripts/validate-state.py` | ✅ |
| 备份与留痕 | 每次写 state 自动备份 | `../state/state-protocol.md` | ✅ |
| ACTIVE 指针协议 | 2 行格式 + 释放铁律 | `../state/state-protocol.md` §六 | ✅ |
| 预估与偏差 | `estimate_*` 5 字段（[R9] 成组 / 数值 / 枚举）+ 看板三列现算（不落 state） | `scripts/validate-state.py` · `../state/state-protocol.md` §3.3 · 项目侧 tools/gen_iteration_board.py | ✅ |
| 引擎冻结基线 | `engine_baseline` 5 根位 sha + commit；幂等 / 四分类 / 还原清单（F1 · 2026-11-20-002） | `scripts/state-apply.py` `freeze-*` · `../state/state-protocol.md` §9.8 | ✅ |

## 6. 协作与异步（9）

| 能力 | 说明 | 落点 | 状态 |
|:--|:--|:--|:--:|
| Team 并行决策 | 四维判据 + ≤3 / ≤15 万 | `../collab/team-agent-strategy.md` | ✅ |
| 成员直写白名单 | dispatch_whitelist | `../flow/phase-04.md` · `engine/gate/gate-check.mjs` | ✅ |
| 成员增量落盘 | team-out + 完成标记 | `../flow/phase-04.md` | ✅ |
| 等待协议 A/B/D | 工位（`ask.js` 默认等待，**无「只登记」分支**；`--no-wait` 已删除）/ headless / QQ 唤醒（waiter 成员 `send_message`）；不可逆门禁卡 = 单向知会（无待确认项） | `../collab/waiting-protocol.md` | ✅ |
| QQ 指令集 | /help · 开新迭代 · 继续 · 模型列表 | 项目侧 tools/qqbot/ | ✅ |
| 确认门 QQ 登记 | 未登记 ⇒ 单向提醒（G1） | `engine/gate/gate-check.mjs` | ✅ |
| 接管会话面板 | hub 确认/接管/派发（共享型可选组件；`-WithSessionHub` 只分发代码，不登记项目/不起服务） | 宿主层 %LOCALAPPDATA%\codebuddy-hub（源 = 引擎仓库 tools/session-hub/） | ✅ |
| 成员等待协议 | 回合内等待（team-out 标记分片轮询 ≤10min + 总 30min 超时兜底） | `../flow/phase-04.md` · `../collab/team-agent-strategy.md` | ⏳ |
| Codex 宿主 Team 等待 | `spawn_agent` / `wait_agent` 映射；主 Agent 结束回合前必须收口；team-wait-guard 三事件已接入（selftest 43/43 + headless 实测），auto-resume 仍不承诺 | `../flow/phase-04.md` · `../collab/team-agent-strategy.md` · `../collab/waiting-protocol.md` §6 ⑦ | ✅ |

## 7. 质量与审计（14）

| 能力 | 说明 | 落点 | 状态 |
|:--|:--|:--|:--:|
| 交叉审查 | 02/03/04 独立 Agent | `../collab/cross-review-protocol.md` | ✅ |
| 外部审查模型路由 | 多模型配置 + 降级（原则 13） | `../collab/cross-review-protocol.md` §八 · `scripts/review-models-configurator.py` · `scripts/review-gateway.py` | ✅ |
| Spec 合规验证 | 04 Step 4.7 | `../flow/phase-04.md` §Step 4.7 | ✅ |
| 代码审查矩阵 | 层触发 + 铁律 | `project/code-review-rules.md` · `../flow/phase-04.md` §Step 5 | ✅ |
| 一致性审计 A1~A12 | 引擎自审（A10-b/c/d/e · A10-f 实现符号耦合自 2026-10-25 实检；A11 页面两表自 2026-11-01；A12 模式库义务自 2026-11-05） | `scripts/audit-engine.py` · `consistency-checklist.md` | ✅ |
| 03 两表完整性机检（**M1/M2 执行面，非新机制**） | 有前端页面改动的 03 缺 §2.3.1/§2.3.2 ⇒ 判红；极简豁免 / 存量只 WARN | `scripts/check-03-page-tables.py` · `../flow/phase-03.md` 通过条件 · A11 | ✅ |
| 占位符扫描与归零 | 五类 schema 分类 + 未归类归零 + CSV 指标 | `scripts/scan-placeholders.py` · `../context/template-injection.md` §2.4 | ✅ |
| 模板覆盖校验 | R1~R5/W1~W5 | `scripts/validate-template-coverage.py` | ✅ |
| 门禁回归 | 87 源仓 / 110 两宿主安装态 / 134 Codex 适配态（全量看 SKIP=0） | `scripts/run-gate-tests.mjs` | ✅ |
| 状态机回归 | T1~T30（102 例） | `scripts/run-state-tests.py` | ✅ |
| 记忆配额检查 | 索引 + 分片 | `scripts/memory_quota.py` | ✅ |
| 文档版式 | doc_lint | `scripts/doc_lint.py` · `../domain/doc-style-guide.md` | ✅ |
| 缺陷台账 | defects[] 即时登记 | `../state/state-protocol.md` · `../flow/phase-05.md` | ✅ |
| 引擎自演进安全 | 四件套 + 快照 + 收口 + 回流 | `evolution-safety.md` | ✅ |

## 8. 度量与看板（引擎 1 + 项目侧 3）

| 能力 | 说明 | 落点 | 状态 |
|:--|:--|:--|:--:|
| 迭代看板 | BOARD.md + board.html | 项目侧实现（引擎不提供，需项目自建） | ⚠️ |
| 阶段消耗 | 净工时 + wall-clock | 项目侧实现（引擎不提供，需项目自建） | ⚠️ |
| metrics 链 | phase-align → refresh | `runtime/metrics/` | ✅ |
| 崩溃监控 | HostStarvation 采样 | 项目侧实现（引擎不提供，需项目自建） | ⚠️ |

### 8-A 项目侧建议实现（引擎不提供）

以下三项由项目按需自建：引擎只约定口径（数据从哪来、写到哪、字段含义），**不提供实现**，
也不因其缺失而阻塞任何阶段。历史实现是某个项目的既有代码，不随引擎分发。

1. **迭代看板** —— 从迭代状态文件汇总出可读看板（Markdown + 可折叠 HTML），字段口径与状态文件一致；
2. **阶段消耗** —— 按阶段记录净工时与墙钟时长，落在迭代目录内，供回顾与偏差度量使用；
3. **崩溃监控** —— 采样宿主进程资源曲线与结构性事件，用于事后定性崩溃根因（无采样器时相关结论只能是推测）。

## 9. 上下文与文档纪律（8）

| 能力 | 说明 | 落点 | 状态 |
|:--|:--|:--|:--:|
| 定点读纪律 | R1~R5 + ≤500 行/轮 | `../context/context-discipline.md` | ✅ |
| 大文件定点读映射 | 6 文件场景 → 节 | `../startup/startup-protocol.md` §引擎大文件定点读映射 | ✅ |
| 知识库生成 | L1/L2/L3 + 过时检测 | `scripts/gen-knowledge-base.py` | ✅ |
| 变量注入 | `{{占位符}}` 协议 + 五类 schema（51 种闭合）+ 写盘前失败 | `../context/template-injection.md` §2.4 · `scripts/inject-template.py` | ✅ |
| Delta 标记 | ADDED/MODIFIED | `../domain/delta-marking.md` | ✅ |
| 版式规范 | D1~D10 | `../domain/doc-style-guide.md` | ✅ |
| 模板解析优先级 | project 覆盖 engine | `../startup/startup-protocol.md` §模板解析优先级 | ✅ |
| 命名冲突预检 | 03 阶段必做 | `../domain/naming-conflict-check.md` | ✅ |

## 10. 项目层可配置面（3）

| 能力 | 说明 | 落点 | 状态 |
|:--|:--|:--|:--:|
| 项目配置文件 | manifest / build-verify / deploy-config / 规范 / 审查矩阵 / context / 模式库 / review-models | `project/` | ✅ |
| 项目层模板覆盖 | 同名覆盖（路线 5；目录**未创建**，首次抽取时建） | `../startup/startup-protocol.md` §模板解析优先级 | 🆕⚠️ |
| 配置的多语言消费 | `kb-terms.yaml`（L3 术语三段）· `memory-audit.yaml`（记忆白名单）· manifest `vcs.type` / `notifications.adapter`；JS 侧 `engine/gate/project-config.mjs`、Python 侧 `scripts/project_config.py`（**同口径**：零依赖 / 永不 throw / 定位基准 = SKILL_ROOT / 空串等同缺键） | `project/` · `scripts/project_config.py` | ✅ |

## 11. 安装与初始化（5）

| 能力 | 说明 | 落点 | 状态 |
|:--|:--|:--|:--:|
| 安装/初始化向导 | 项目接入与配置引导 | `scripts/init-checklist.ps1` | ✅ |
| 门禁注入 | 微核/钩子安装 | `scripts/setup-gate.py` | ✅ |
| 领域插件 | **未接线**（G02 · 2026-10-25）：规则迁至项目侧示例，不被任何代码加载 | 项目侧自建（样板见 domain-rules.example.md） | ⚠️ |
| 回流同步 | 工作副本 → 源仓库 | `scripts/sync-back-to-engine-repo.ps1` | ✅ |
| 引擎版本号 | 由 F1 `freeze-set` 落地（迭代 2026-11-20-002） | `scripts/state-apply.py` `freeze-*` · `../state/state-protocol.md` §9.8 | ✅ |

## 缺口与边界（汇总）

1. 🆕 机制均**待业务迭代实测**（观察项：B1 候选区首登记/07 清池 · B5 置信度 07 升降档 · B6 首迭代注入）；
2. ⚠️ **覆盖不到的三种情形**：🟢 迭代 07 Step 3 跳过 · 无候选的迭代 B1 只走"无候选声明"分支 · 纯文档迭代无 04；
3. ⚠️ `project/templates/` **未创建**（裁定 C-07：首次真实抽取才建，无强制钩子）；
4. ⚠️ **源仓库回流水位**滞后（A6 含 A+B 批 15 文件 + 本批 3 文件 ⇒ 待回流窗口）；
5. ⚠️ 既有 drift（非本批引入，登记观察项）：惰性加载表自称"全部资源文件清单"但漏 9 个 engine md；`rules/` 上游内容未核；
6. ⚠️ 本图自身 drift 风险 ⇒ 维护义务 + 状态快照声明；**"落点存在性校验"已登记为后续工单**（audit 扩展候选）。

---

## 变更记录

| 日期 | 内容 |
|:--|:--|
| 2026-10-10 | 首次落盘：11 域 · 78 项能力索引 + 状态标记 + 缺口汇总（TOOL-CAPMAP；含 TOOL-INTV A+B 批 7 项新机制） |
| 2026-10-10 | v2（评审后）：补 11 项（外部审查路由/知识库/Step E/Step A.5/门禁决策表/状态机回归/安装初始化×2/领域插件/回流/版本号）· 修 4 处错锚（须/建议分层 → 正文两段；关闸三件套 → §一/§四+P-118；不可逆回路 → 补 gate-check.mjs；接管面板 → session-hub）· 项目侧路径去反引号 · 基准/状态快照声明 |
| 2026-10-14 | §5 状态与恢复 **+1 行「预估与偏差」**（`estimate_*` 5 字段 · [R9] 成组/数值/枚举 + 看板三列现算不落 state）· **节计数 `（5）`→`（6）`** + 本行。依据迭代 `2026-10-14-002-迭代工作量预估与偏差度量`（#67；原 B#2「state-apply 10 命令 → 11」随决策 A 失效，改判为本能力行） |
| 2026-10-16 | §6 **+1 行「成员等待协议」**（回合内等待取代 2026-10-03 人工唤醒协议）+ 节计数 `（7）`→`（8）` + 本行。依据元层工单 TEAM-2（3 路评审核定 v2：`runtime/TEAM-2-四件套.md` + `runtime/TEAM-2-评审-3路.md`）；状态标 ⏳ = 待业务迭代实测首单 |
| 2026-10-25 | §7 **+1 行「占位符扫描与归零」** + 节计数 `（12）`→`（13）`；同步把「一致性审计 A1~A8」更正为 **A1~A10**（b/e 已实检）+ §9「变量注入」补五类 schema/写盘前失败锚点 + 本行。依据迭代 `2026-10-25-001-引擎注入链与占位符二分` |
| 2026-11-01 | §7 **+1 行「03 两表完整性机检（M1/M2 执行面，非新机制）」** + 节计数 `（13）`→`（14）`；「一致性审计 A1~A10」更正为 **A1~A11** + 本行。依据迭代 `2026-11-01-001-已建机制强制执行`（批 2 · 项 2-1）；★ 计入的是**既有机制的判据载体**，不是第 8 项机制 |
| 2026-10-25 | §4 **+2 行**「VCS 判定档（G12）」「出站通知适配器（G11）」+ 节计数 `（9）`→`（11）`；§10 **+1 行**「配置的多语言消费」（含 `scripts/project_config.py` 指针）+ 节计数 `（2）`→`（3）` + 本行。依据迭代 `2026-10-25-002-引擎VCS归位与脚本去项目化` |
| 2026-11-19 | §6「接管会话面板」**更正落点**：项目侧 tools/session-hub/ 已退役 ⇒ 宿主层 %LOCALAPPDATA%\codebuddy-hub（源在引擎仓库 tools/session-hub/），并补 `-WithSessionHub` 开关说明（只分发代码）。依据 session-hub 吸收为共享型可选组件（fabce44 + design/optional-component-distribution.md v0.2 L5）+ 本行 |
| 2026-12-08 | §7 两行口径更新：门禁回归 **102 → 110 两宿主安装态**（源仓 87 不变；Codex 侧 127 不变 = 旧副本未跟随）、状态机回归 **T1~T29（75 例）→ T1~T30（102 例）**（原计数已漂移，本次取实测值）。依据方案 D「agents 升格第 5 宿主」（`.agents` / deepai-code）：新增 AG 组 7 例 + T30 5 例，实现/脚本/文档同批 |
