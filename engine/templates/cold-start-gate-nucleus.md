<!-- NUCLEUS-BEGIN v1.20 -->
<!-- cold-start-gate-nucleus v1.20 · SSOT: engine/gate/gate-protocol.md · 钩子失效时的 Prompt 层兜底
    v1.20（2026-12-08 · 方案 D · agents 升格第 5 宿主）：渲染占位符 IDE_DIR 的硬路径改为「本宿主 IDE 目录」+
       五宿主对照表 —— 同一模板落到 4 个产物（`.codebuddy/memory/MEMORY.md` · `CLAUDE.md` ·
       `.cursorrules` · `AGENTS.md`）时不再依赖渲染期替换；原 `AGENTS.md` 是人工改成 `.agents` 的孤本，
       与渲染产物无校验 ⇒ 双产物漂移的根因。**不新增写放行面**。
    v1.19（2026-11-26 · 收口修复）：gate-protocol 引用补全 gate/ 层（MEMORY.md 指针 D2）；worktrees 去反引号（D1）。
    v1.18（2026-11-26 · 文档目录统一）：requirements/ → docs/requirements/（含 iteration-context；feasibility 死豁免移除）。
    v1.17（2026-10-19 · FIX-ALLOW-1 方案 A）：05 例外从「须用户逐缺陷开闸」改为「阶段级一次预授权」
       （进 05 发一张确认卡，窗口内逐缺陷自主修；ttl 240/480；收口 revoke + 对照）。**不新增写放行面**
       ——确认与执行仍由用户/qqbot 服务完成，Agent 不得自建标记（GAP-4 不变）。
     v1.16（2026-10-11）：补 headless 口径——FIX-47（上一代硬编码旧名，见 `engine/governance/evolution-safety.md` 变更记录；身份整体免门禁，由接管
       任务书纪律 + QQ 确认门约束）与 FIX-48（CLI 隔离区 `{IDE}/worktrees/` 内由 shim 反推主仓库
       实现加载；隔离区内容为**陈旧 git 快照** ⇒ 读写一律用主仓库绝对路径）。**不新增写放行面**。
     v1.15（2026-10-02 · 方案 α）：01-03 补 `docs/requirements/iteration-context/`（仅 .md，R-14）；04 补
       delete_allow 条目结构（裸路径不识别）与 Move/Copy 双端核；05 补「开闸就地修」（gate_window +
       fix_files 成对，校验 [R8]）；★ 引擎**不新增写放行面**。历史沿革见 git 记录（v1.14 GATE-5 外置项目记忆 /
       v1.13 Skill 自身可写 / v1.12 逃生口时效 / v1.11 模式库 / v1.10 阶段化豁免）。 -->

## ★ 修改门禁（最高优先级）

**`{IDE}` = 本宿主的 IDE 目录**（按宿主取值，下文一律按此展开）：

| 宿主 | `{IDE}` |
|------|---------|
| CodeBuddy | `.codebuddy` |
| Claude Code | `.claude` |
| Cursor | `.cursor` |
| Codex | `.codex` |
| deepai-code | `.agents` |

写/删前读 `{IDE}/skills/iteration-workflow/runtime/ACTIVE` → `{ID}.state.yaml` 的 `current_phase`：
**仅 04 全放行**（删除/移动类另需命中 `delete_allow`，写成 `- path: "<相对路径>"`；★ Move/Copy 同时核**目标**路径）；**01-03** 只许迭代目录 + `{IDE}/skills/iteration-workflow/`（Skill 自身）+ `docs/knowledge-base/`（FIX-23）+ `{IDE}/memory/` + `docs/requirements/iteration-context/`（**仅 .md**，R-14）；
**05/06/07** 只许本职文档（05/07 = `docs/iterations/`；06 = `docs/iterations/` · `docs/knowledge-base/` ·
`docs/requirements` 的 `.md`；07 另加 `project/lessons-learned.md`）；其余一律拦（含所有 Bash 命令）。
★ **05 例外（阶段级预授权 · 方案 A 2026-10-19）**：仅 **L1 且不涉后端码**的小修（`step-fix-05-*`）；
进 05 发**一次**预授权卡（ttl 240/480）⇒ 窗口内逐缺陷自主修；`defects[].gate_window` 与 `fix_files` **必须成对**
（校验 = `validate-state.py` **[R8]**）；涉后端码回 04；元层仍单独确认。
豁免：`runtime/` · `{IDE}/memory/` + 外置项目记忆 `~/{IDE}/projects/*/memory/`（**与迭代状态无关**）· 05/06/07 本职文档（上）·
**headless 身份**（`{SHORT_NAME}_HANDOFF_OWNER` 存在 ⇒ 实现层整体放行；FIX-47——其纪律由接管任务书 + QQ 确认门约束。
变量名按 `project.short_name` 派生（G03，2026-10-24）；旧名兼容一版（全称见 `engine/governance/evolution-safety.md` 变更记录，实现见 `engine/gate/gate-check.mjs`））。
★ 若你在 CLI 隔离区（`{IDE}` 下的 worktrees 目录，内容为陈旧 git 快照）：读写/state/ask 一律用**主仓库绝对路径**（FIX-48）。
逃生口：`GATE_BYPASS=1` 或 `{IDE}/hooks/.gate-bypass`（**用完即删** + `gate-audit.log` 留痕；
标记内可写 `ttlMinutes=N` / `expire=ISO` 自动失效，空标记=永久）；**收尾必检：标记已删**。
完整决策树与阻断话术见 `engine/gate/gate-protocol.md`；hook 生效时为确定性硬拦（Write/Edit/Bash）。
<!-- NUCLEUS-END -->
