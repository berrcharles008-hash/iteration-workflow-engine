# 门禁协议

> 定义迭代工作流的三道门禁规则：修改门禁、迭代门禁、步骤门禁。
> 本文件是门禁规则的**唯一真相源（Single Source of Truth）**。
> 路径占位符（`{{ITERATIONS_DIR}}` 等）运行时从 `project/project.manifest.yaml` 注入。

> ★ **实现位置分层（HOOK-SLIM-1 · 2026-10-01 用户拍板）**：
> 本协议的实现代码位于 **`engine/gate/gate-check.mjs`**——下文各条目中的「实现：…」均指该文件。
> `{IDE}/hooks/gate-check.mjs` 已降为**转发 shim**：按候选路径定位实现后 `await import()`，
> 实现缺失时 fail-closed（exit 2）并在 stderr 输出重装指引（反制 install.ps1 注释所警惕的「Hook 静默失效」）。
> ★ **FIX-48（2026-10-11 · 用户裁定 R1=A）**：候选全空时 shim 追加一步**反推**——CLI bg 隔离区
> （git worktree：`<根>/{IDE}/worktrees/bg-<id>`）内 `.git` 为**文件**（单行 `gitdir: <主仓库>/.git/worktrees/<id>`），
> 取其前段得主仓库根、加载主仓库的 `engine/gate/gate-check.mjs`（headless 身份在实现层 FIX-47 豁免照常生效，
> **不新增放行面**）；反推失败（含解析异常）⇒ 维持 fail-closed。同批加固：`await import()` 包 try/catch——
> 加载抛错原为非 2 码退出（=静默放行）⇒ 现收窄为 exit 2。★ 层间分工不变：**shim 只做"加载"（候选 + 反推），
> 所有策略判定仍在 `engine/gate/`**（HOOK-SLIM-1 动机不受影响）。
> **动机（实测）**：IDE 对 `{IDE}/hooks/**` 的写入强制人工确认且无用户可见开关
> （`autoApprovalSettings` 全开、`maxRequests=-1` 仍弹；`disabledSecurityCategories` 可选类别仅
> `injection/scriptExec/powershell` 三个命令内容扫描类别，不含文件写入保护），而 `{IDE}/skills/**`
> 写入实测不触发（含 `.mjs`）⇒ 策略改动落 `engine/gate/` 后，迭代中不再需要用户手点「运行」。
> **兼容性**：命令示例 `node {IDE}/hooks/gate-check.mjs`（见 `gate-decision-table.md` 主表）**仍然有效**，
> 入口路径未变；分发由 install Step 2（`engine/` 整目录 `Copy-Item -Recurse`）与 sync-back（`-Recurse` 回流）
> 保证，install.ps1 / install.sh 本身零改动。

---

## 一、修改门禁协议

### 核心理念

任何代码修改都有风险。即使改动再小（改 label、改文案），也需要影响评估、回测用例、阶段审批。Agent 不得在迭代流程外直接修改代码文件。

**触发条件**：Agent 准备调用写入类工具（replace_in_file / write_to_file / delete_file）时。
**优先级**：★ 门禁检查优先于一切用户指令。即使用户明确说"帮我修改XX"，也必须先过门禁。

### 门禁规则

```
Agent 准备修改文件
    ↓
读取 runtime/ACTIVE → 单文件内容（O(1)，仿 Git HEAD 指针）
    ├── ACTIVE 不存在 或 内容为 "none"
    │   └── 回退扫描 runtime/*.state.yaml（兜底，防止 ACTIVE 失同步）
    │       ├── 无 iteration_status=in_progress 的迭代 → 确认 BLOCK，输出：
    │       │   ╔══════════════════════════════════════════════════╗
    │       │   ║  🛑 修改门禁：当前无活跃迭代                    ║
    │       │   ║                                                  ║
    │       │   ║  所有代码修改必须经过迭代工作流。                ║
    │       │   ║  请选择：                                        ║
    │       │   ║  1️⃣ 为此需求创建新迭代（推荐）                   ║
    │       │   ║  2️⃣ 将需求并入当前某个已有迭代                   ║
    │       │   ║                                          [gate: agent] ║
    │       │   ╚══════════════════════════════════════════════════╝
    │       │   等待用户选择，Agent 不得自行绕过。
    │       │   ★ 等待方式（A/B/D + 时限/退化）见 `engine/collab/waiting-protocol.md`。
    │       │
    │       └── 有 in_progress 的迭代（ACTIVE 失同步）
    │           → 修复 ACTIVE 写入正确迭代ID → 从顶部重新进入
    │
    └── ACTIVE 内容为迭代ID → 读取 runtime/{ID}.state.yaml
        ├── state.yaml 不存在 → ACTIVE 损坏，回退扫描（同上）
        ├── iteration_status 为 completed / abandoned / paused（ACTIVE 失同步）
        │   └── 修复 ACTIVE="none" → 回退扫描
        └── iteration_status 为 in_progress → 正常门禁流程
            ├── current_phase != "04-开发实现" → BLOCK，输出：
            │   ╔══════════════════════════════════════════════════╗
            │   ║  🛑 修改门禁：当前不处于开发阶段                ║
            │   ║                                                  ║
            │   ║  当前阶段：{current_phase} - {phase_status}      ║
            │   ║  代码修改仅在 04-开发实现 阶段允许。             ║
            │   ║  ★ 05 阶段例外：L1 小修走「阶段级预授权」——      ║
            │   ║    确认一次 + gate_window + fix_files 成对留痕    ║
            │   ║    （§三-C / state-protocol §3.3 R8）。           ║
            │   ║  请选择：                                        ║
            │   ║  1️⃣ 继续推进当前迭代到 04 阶段                   ║
            │   ║  2️⃣ 将本修改作为独立需求新建迭代                 ║
            │   ║                                          [gate: agent] ║
            │   ╚══════════════════════════════════════════════════╝
            │
            └── current_phase == "04-开发实现" → 校验文件迭代归属（★ 2026-06-29 故障后新增）
                ├── 文件路径含 docs/iterations/{id}/ → id 与活跃迭代ID是否一致？
                │   ├── 一致 → ALLOW，继续正常执行
                │   └── 不一致 → BLOCK，输出：
                │       ╔══════════════════════════════════════════════════╗
                │       ║  🛑 修改门禁：文件不属于当前活跃迭代            ║
                │       ║                                                  ║
                │       ║  要修改的文件属于迭代 {file_id}                  ║
                │       ║  该迭代状态：{file_iter_status}                 ║
                │       ║  当前活跃迭代：{active_id}（04阶段）             ║
                │       ║                                                  ║
                │       ║  已完成迭代的交付物不能直接修改。                ║
                │       ║  请选择：                                        ║
                │       ║  1️⃣ 重新打开 {file_id} 迭代（回退到04阶段）      ║
                │       ║  2️⃣ 将本修改作为独立需求新建迭代                 ║
                │       ║                                          [gate: agent] ║
                │       ╚══════════════════════════════════════════════════╝
                │
                ├── 文件路径不在 docs/iterations/ 下（普通源代码）→ ALLOW
                └── ★ 删除/移动类操作（Delete 工具 / Bash 删除段）→ 追加「清单锚定」校验
                    （见下节「04 阶段的删除类操作校验」；未登记即 BLOCK，fail-closed）
```

> ★ **FIX-11（2026-09-16）**：上述决策树**不适用** `{IDE}/memory/` 工作记忆写入/维护（与迭代状态无关、任何阶段放行；范围严格限定 memory/，不含 temp/hooks/skills）—— 规则与实现见 §四 门禁豁免 FIX-11 条目（实现 = `engine/gate/gate-check.mjs` 的元层写入豁免判定）。
> ★ **FIX-12②（2026-09-17 · 01/03 于 2026-11-24 扩充）**：01/03（仅 `docs/requirements/*.md`）与 05/06/07 阶段的「本职文档产出」按阶段化豁免表放行（业务代码与命令仍拦）—— 规则与实现见 §四 门禁豁免 FIX-12② 条目（阶段豁免判定；排除 Bash 伪路径 `[CMD] …`，放行写 `STAGE_ALLOW` 审计）。
> ★ **FIX-16（2026-09-17）**：07 阶段另放行写 `project/lessons-learned.md`（模式库；`project/` 其它文件仍拦）—— 规则与实现见 §四 门禁豁免 FIX-16 条目（`STAGE_EXEMPT_PATHS['07'].files`，**精确后缀匹配、自动跨 IDE 前缀**）。
>
> ★ **G01 真值源派生（2026-10-24 迭代 `2026-10-24-001` · 批次 1A）**：三张豁免表的**数据**已迁至
> `engine/gate/exempt-tables.mjs`（判定逻辑仍在 `engine/gate/gate-check.mjs`）。生效口径由
> `GATE_EXEMPT_MODE` 决定：
>
> | 模式 | 生效表 | 副作用 |
> |:--|:--|:--|
> | `shadow`（**缺省**） | **字面量现值**（与改前逐字节相同） | 派生结果只写 `EXEMPT_SHADOW` 审计（`eq=/mf=/n=`） |
> | `derive` | manifest 派生（`paths.docs_iterations` / `kb_dir` / `specs_dir`） | 放行面随配置变化 —— **切换需独占验证窗口** |
>
> 因此本迭代「放行面零变化」是**构造性**的，不依赖测试证明。派生等价性口径：24 项字面量 =
> 12 项 manifest 派生 + 12 项常量（引擎自引用 4 · 记忆目录 2 · 可行性目录 2 · 结构项 4）；
> 缺键**或空串**一律回落现值。对账入口 = `node engine/gate/derive-exempt.mjs --print`（`schema:1`），
> 由 `audit-engine.py` 的 **A10-c** 校验（Python 独立算期望 + 冻结基线 + 变异沙箱）。
> 另：headless 身份变量名改由 `project.short_name` 派生（`{SHORT_NAME}_HANDOFF_OWNER`），
> 上一代硬编码旧名兼容一版（G03；全称见 `engine/governance/evolution-safety.md` 变更记录，实现见 `engine/gate/gate-check.mjs`）。

### 04 阶段的删除类操作校验（★ FIX-9 · 2026-09-14 用户定）

> 原则：**不在当前迭代任务清单内的文件，不得被删除。**

**触发**：`delete_file`（规范化名 `Delete`）／ Bash 命令段命中删除或移动类动词
（`del` / `erase` / `rm` / `rmdir` / `rd` / `Remove-Item` / `Move-Item` / `Rename-Item` / `mv` / `move` / `ren` / `rename` / `svn delete|rm|remove|move|mv|rename` / `git rm|mv`）。
移动/重命名一并纳管 —— 原路径将消失。

**★ FIX-9d（2026-09-15）追加**：

- **Git 丢弃类**（工作区内容消失，等价删除）：
  `git clean`（`-n`/`--dry-run` 仅预演 → 放行）、`git restore`（`--staged` 且无 `--worktree` 仅动索引 → 放行）、
  `git checkout` 带 `--` 或 `.`（丢弃改动）；`git checkout <branch>` 切分支**不**判定。
- **解释器内联**（`python -c` / `node -e` / `powershell -Command` … 内含 `os.remove(` / `rmtree(` / `unlink(` 且带路径）
  **仅审计**（`AUDIT_SUSPECT` 写 `gate-audit.log`），**不拦截** —— 硬拦需整段文本扫描，会重蹈 FIX-9b 修掉的误判
  （代码片段 / 注释 / commit message 中出现删除 API 字样会被误伤）。
- **未纳入**：`robocopy /MIR`（可选加固）、`tar` / `7z` 覆盖解包（本项目实测零使用）。

**校验顺序**（fail-closed）：

| 步 | 判定 | 结果 |
|:--:|------|------|
| 1 | 目标命中「删除豁免」（工程性/维护性删除） | ALLOW |
| 2 | 目标 ∈ `state.yaml` 的 `delete_allow` | ALLOW |
| 3 | 其他（`delete_allow` 缺失/为空、项目外路径、删除段无明确路径） | **BLOCK** |

**删除豁免清单**（无需登记）：
`skills/iteration-workflow/runtime/`（工作流自身）· `{IDE}/temp/` · `{IDE}/memory/` ·
`node_modules/` · `dist/` · `obj/` · `bin/` · `.vs/` · `*.bak*` · `*.tmp|log|orig|rej|swp|old`

**`delete_allow` 录入**（任务清单 → `state.yaml`，step-1-6 用户确认任务清单后执行）：
- 来源 = 任务清单中类型为 `DELETED` 的项（计划删除）+ `ADDED` 的项（自建文件可自删）
- 格式：`- { path: "相对路径", task_id: "T5-11", from: "DELETED" }`
- `path` 以 `/` 结尾 = 目录前缀；含 `*` = 通配；仅文件名 = basename 后缀匹配
- 清单外的删除需求 → 先增补清单项并请用户确认，或走逃生口（留痕）

**留痕**：放行（`DELETE_ALLOW`）与拦截（`BLOCK`）均写入 `runtime/gate-audit.log`。

**与阶段门禁的关系**：删除校验是**前置门** —— 通过后仍须过阶段门禁
（01-03 受 `EXEMPT_PATHS` 与阶段豁免表约束；00/05/06/07 一律阻止；04 放行）
⇒ 其他阶段对删除是「双门」，**比 04 阶段更严**，不存在"其他阶段可随意删除"。

### ★ TRAVERSAL-1（2026-10-02 · 迭代 `2026-10-02-001`）路径上跳段守卫（**只收紧**）

> 背景（探针实测 2026-10-02）：`docs/iterations/../../back-end/…cs` 这类**含上跳段**的路径，
> 在 01-03 与 05 **均命中豁免前缀而直接放行** ⇒ 存在一条**无需开闸、无 `gate_window` 留痕**的写业务码通道。

- **规则**：所有**前缀/包含型**豁免判定，路径含**完整上跳段**（`..`）⇒ **不认定豁免**（fail-closed）。
- **覆盖判定点**（实现 `engine/gate/gate-check.mjs`，由上跳段守卫统一承担）：
  ① 阶段豁免判定（01/03/05/06/07/NONE）② 元层写入豁免判定（memory）③ 01-03 的豁免前缀表
  ④ 01-03 的仅文档豁免表 ⑤ 删除豁免判定。
- **不适用**：E3 内置豁免 —— 其入参已过 E3 路径归一化（天然剥除 `..` 段），无需再加。
- **判据**：只认**完整路径段**的 `..`（`a/../b`、`../x`、`x/..`）；**不误伤** `a..b`、`v1.2..3`。
- **话术**：命中时提示「路径含上跳段（..）……请改写成不含 `..` 的字面路径后重试」（与 GATE-6 同口径）。
- **回归**：`scripts/run-gate-tests.mjs` 的 **06T 组 8 用例**（含 3 条正向防误伤用例）。

> ★ **FIX-11（2026-09-16）例外**：`{IDE}/memory/` 属**元层豁免**（见 §四），
> 其删除在 `ACTIVE=none` 与 00/05/06/07 阶段同样放行；其余豁免目录（`temp/`、`obj/`、`bin/`…）
> **仍受阶段门禁约束**（例：none 阶段删 `{IDE}/temp/x.md` 仍被拦）。

### E-3 派发白名单校验（`dispatch_whitelist`）（★ 2026-10-02 补章 · R-9 收口）

> 背景：本文件自declare「门禁规则唯一真相源」，但 E-3 白名单细则此前**只**散落在
> `engine/collab/team-agent-strategy.md` §七（本文件 0 命中）⇒ 规则双源。本章为**补登记**（该实现 2026-09-30 已落，本次未改）。

- **数据源**：`state.yaml` 的 `dispatch_whitelist`（**文件名级**匹配；派发时由主 Agent 写入，双副本同步）。
- **判定**：04 阶段分支内校验（`gate-check.mjs` 的 `gateCheck` 04 分支；Bash 经 `targets` 传入）；
  白名单外的写入 ⇒ `BLOCK` + 审计 tag `WHITELIST_BLOCK`。
- **边界**：① 仅约束**成员派发**场景（未配置 ⇒ 走旧路径，**不默认开启**）；② 删除/移动类**不受**本校验约束
  （走 §一「删除类操作校验」的前置门）；③ `.tmp` 派生项：条目 + `.tmp` 后缀**豁免**（2026-10-01 用户拍板选 ①，
  理由 = 原子写 `<目标>.tmp → 改名覆盖` 是派发纪律要求）；**业务区 `back-end|front-end/**/*.tmp` 仍拦**。
- **录入格式（★ 必须写进拦截话术 —— GATE-DEL-1 教训：格式不在提示里 ⇒ 首次必踩）**：

```yaml
dispatch_whitelist:
  - path: "<后端根>/.../BLL/XxxMgr.cs"
  - path: "<前端根>/src/pages/xxx/xxx_list.ts"
```

> ⇒ 必须写成 `- path: "<项目内相对路径>"`（**裸字符串不被识别**；与 `delete_allow` 同构）。
> 实现：删除类校验先做豁免过滤、全豁免项交回阶段门禁；主门禁判定再对 memory 放行。

**强度上限（如实声明）**：`runtime/` 属 `ALWAYS_ALLOW` ⇒ `delete_allow` 本身可被 Agent 修改，
故本机制保证的是「**删除必须先登记并经用户确认**」的流程约束 + 可追溯性，非不可绕过；
最终防线仍为 SVN/git 提交前的人工审阅。

**路径判定增强（GATE-6 · 2026-09-24，现行 hook 行为）**：命令的路径提取环节对**同一条命令内**做 shell 变量赋值收集与字面替换（支持变量套变量，最多 3 轮）；解析不出的变量**原样保留 ⇒ 仍 fail-closed**（**不扩大放行面**，只消除「能解析却被误拦」的假阳性）；拦截话术追加「门禁只能字面判定，请改写字面路径」。沿革与回归详见 `runtime/gate-protocol-CHANGELOG.md` 及 `runtime/TOOLING-TODO.md` GATE-6 工单。

**★ GATE-PARSE-3 补充（2026-10-28）—— 值型动作参的枚举值不计入删除目标**：
`-ErrorAction SilentlyContinue` 之类（`-{Error,Warning,Information,Progress}Action` + `$*Preference` 的 7 个合法值 `SilentlyContinue/Stop/Continue/Ignore/Inquire/Suspend/Break` + `Default`）在目标提取前剔除 —— 否则值本身会变成「删除目标」（实测 100 天内 14/72 条 `DELETE_TARGETS` 记录被污染，含 1 条实际拦截）。
★ **`-Include` / `-Filter` / `-Exclude` / `-Depth` 的值一律不剔除**：它们是「目标集定义式」，剔掉会让 `delete_allow` 的目录前缀误放行（构造性反例：`Remove-Item -Path back-end -Include *.cs -Recurse` 配 `delete_allow: back-end/`，改前 BLOCK、剔后 ALLOW）。
★ **未解析变量仍 fail-closed**（本条口径不变）：降级为审计会打开「两步绕过」—— `$x="<业务路径>"`（命令 1，无危险段）+ `Remove-Item $x`（命令 2，目标不可静态判定），`delete_allow` 登记制度即形同废止。

**★ FIX-26（2026-10-01 · 用户批准 · 开闸实施）state 归档命令误拦收口**（三处，均为「消除假阳性/收紧」，非放宽）：
- **① 同目录改名解析**：`Rename-Item -LiteralPath '<path>' -NewName '<裸名>'` 中，`-NewName` 只接受**名称**（PowerShell 语义，给路径会报错）⇒ 其目录 ≡ `-Path` 的父目录，可静态确定；
  同目录改名解析：`-NewName` 为裸名且同段**恰好一个**带目录分量的目标作锚点时，将该裸名展开为 `{锚点父目录}/{裸名}` 后再交删除类校验判定，留痕 `RENAME_SAMEDIR`。
  边界：仅认 `Rename-Item`/`rni`；`-NewName` 带路径 / 无锚点 / 多锚点 ⇒ 原样返回（继续 fail-closed）。**`Move-Item`/`Copy-Item`/`Remove-Item` 不适用**（其路径参数是完整路径，裸名按 CWD 解析，不能假定同目录）。
  起因（实测 `gate-audit.log` 2026-10-01T08:47:27Z）：归档命令报的目标是裸名 `…state.archived.yaml` ⇒ 不匹配 `runtime/` 前缀而 BLOCK，**同一命令的源路径却已按 runtime/ 豁免放行** ⇒ 两端判定自相矛盾。
- **② `runtime/` 状态维护命令豁免**（关闭通道不一致）：**所有危险段**的目标都落在 `ALWAYS_ALLOW`（`skills/iteration-workflow/runtime/`）内时放行，留痕 `STAGE_ALLOW [CMD-RUNTIME]`；
  任一目标解析不出 / 项目外绝对路径 / 落在非 runtime 目录 ⇒ 返回 null，继续走原阶段门禁（fail-closed 不变）。判定由「runtime 维护命令目标解析」承担。
  依据：文件工具写/删 runtime/ 在第 1 关无条件放行，而命令通道在 01-03 一律拦（FIX-24）——同一路径两种结果（实测 2026-10-01T08:48:37Z：`DELETE_EXEMPT` 已放行、随后被阶段层拦），使归档 state 等维护动作只能开闸或绕道。
- **③ 上跳段守卫（`isAlwaysAllow`）**：路径含 `..` 段一律不认定豁免（原实现只看前缀，`<runtime>/../../hooks/x` 会被判「在 runtime 内」被判豁免）。只收紧、不放宽，为 ② 的放行面兜住路径穿越。

**回归**：`scripts/run-gate-tests.mjs` 新增 F26-A…F26-H（1 组放行 + 5 组负向对照 + 04 期对照），全套 40/40 PASS（2026-10-01 实测）；同时新增 3 处 `..` 守卫相关对照。

---

### stdin 解析面（★ GATE-PARSE-3 · 2026-10-28 · SSOT 补齐）

> 本节补齐此前**未进本文档**的解析层口径。2026-10-27 工单①（「双 BOM 拦合法 Write」）即因「文档无此条 + 检索到过期备份副本」而误报 —— 现行实现对 BOM 前缀处理正确。

**BOM（FIX-14① · 2026-09-17 已实现）**：stdin **逐块**剥块首 `\uFEFF`，并在解析前再剥前缀 `\uFEFF+` 后 `trim()`（双保险）。
实测六种形态（单/双/三 BOM、BOM+空格、BOM+换行、前置换行+BOM）**全部正常解析**。
JSON token **之间**出现 U+FEFF 属语法非法（JSON 规范不容许该处为空白的 U+FEFF）⇒ 仍 fail-closed。
依据：ES2015 起 WhiteSpace 含 `<ZWNBSP>`(=U+FEFF) ⇒ `String.prototype.trim()` 亦可剥除前缀 BOM。

**空输入**：TTY ⇒ 放行（留痕 `HOOK_NO_STDIN`）；pipe 空 / 仅空白 ⇒ fail-closed。

**超时边界（已知，不视为缺陷）**：stdin 读取窗口 3000ms，超时后以**当前缓冲**判定；截断的 JSON 必然解析失败 ⇒ fail-closed。
为便于定性，解析失败时额外留痕 `HOOK_PARSE_FAIL ended=<bool> timedOut=<bool> bytes=<n>`：
`ended=false` ⇒ 输入没送完（截断，**不是** BOM/编码问题）；`ended=true` ⇒ 真畸形。
★ **禁止**任何「截断/修补后再解析」的实现 —— `filePath` 缺失会落入「无文件路径 ⇒ 放行」分支，属静默放行。

---

### 逃生口自建拦截（★ GAP-4/加固① · 2026-09-16）

> 原则：**逃生口（`.gate-bypass`）只能由用户手动开启，Agent 不得自建。**

**触发**：Bash 命令文本命中「创建 `.gate-bypass`」的写入语义 ——
`fsutil file createnew` ／ 重定向（`>` `>>`）／ `copy`·`Copy-Item`·`xcopy`·`robocopy`·`tee` ／
`New-Item`·`ni`·`Set-Content`·`Add-Content`·`Out-File`·`touch` ／ 解释器与脚本（`python`·`node`·`ruby`·`perl`·`php`）。

**判定粒度**：★ 用**整条命令**（而非 `splitCommandChain` 拆出的段）—— 内联脚本含**未引号** `;` 会被拆段，
导致 "python" 与 ".gate-bypass" 分居两段而**漏检**（FIX-9d 同源教训；★FIX-50 起引号内分隔符不拆，本结论不变）；
模式内以 `[^\n]*` 允许跨段关联。

**强度**：**绝对拦截** —— 不经阶段门禁（**04 阶段同样拒绝**，因 04 的「写入放行」≠ 可自建逃生口）；
命中即写 `gate-audit.log` 的 `BLOCK [BYPASS-CREATE] …` 并输出阻断框。
与 `DANGEROUS_CMD_PATTERNS` 的区别：后者仅「触发门禁」、放行与否交阶段判定；本判定**直接 block**。

**提及（mention）的审计分档（★ GATE-PARSE-3 · 2026-10-28）**：命中解释器且邻近**无写迹象**时**不拦**，但按形态留痕 ——
`.gate-bypass` 以**路径形态 token** 出现（前边界含 `/` `\` 空白 引号 `=` `:` `(` `)` `,` `;` `{` `}` `[` `]`）⇒ `AUDIT_SUSPECT [BYPASS-MENTION form=path]`；
仅出现在**消息型参数值**（`--what/--text/--prompt/--message/--msg/--title/--body/--reason/--desc/--summary/--note`）或非路径形态 ⇒ `AUDIT_MENTION [BYPASS-MENTION form=text]`。
**记录不删**：「脚本代写」形态（如 `node s.js --what ".codebuddy\hooks\.gate-bypass"`）的唯一痕迹就是这条。
★ 本分档**只决定审计 kind**，不影响拦截判定（模式表与写迹象窗口仍按命令**原文**计算）。
实测依据：2026-09-18~10-28 共 13 条历史命中全为噪声（通知正文 3 / 只读 `Test-Path` 复合命令 6 / 维护命令正文 2 / 其它 2）。

> ★ **FIX-25（2026-09-20 · 用户拍板「档 2」）· 危险段假阳性收窄**：`DANGEROUS_CMD_PATTERNS` 的「输出重定向」模式现行值为 `/[^=>-]>\s*\S/`（`->` 文本箭头 / `=>` JS 箭头 / `>=` 比较符**不是重定向运算符**，不再误拦；实证误拦例与回归对照详见 `runtime/TOOLING-TODO.md` FIX-25 条目）。
> ★ **同日订正一处对外口径**：`execute_command` **不是阶段禁行** —— 只读命令（跑脚本 / `dir` / `Get-Content` / `git status` 等）在**任何阶段**都放行；只有「危险段」才回落阶段门禁。
> **残留（登记待裁决）**：`A >= B` 形态仍被判危险（比较符非重定向；工单 = `runtime/TOOLING-TODO.md` FIX-25 条目）。
> **回归基线**：GATE-A / GATE-A2 后 **157/157**（BASE 0 失败 · FIX 127/127 · GATE-A 组 30/30；沿革 93 → 97 → 127 → 157）。
> ★ **FIX-50（2026-10-14）后**：**176/176**（BASE 0 失败 · FIX 146/146 · GATE-A 组 30/30；沿革追加 → 176）。
> ★ **GATE-PARSE-3（2026-10-28）后**：`scripts/run-gate-tests.mjs` **87/87**（本仓库布局实测；改动前 81/81 ⇒ 新增 6 例，既有 81 条逐条 `exitCode` 零翻转）。
> ★ **分母不可互换**：上两行的 157/176 是 **legacy 驱动**（`gate-regression-test.py` 的 FIX 146 + GATEA 30）的分母；`run-gate-tests.mjs` 的分母随布局变化（项目布局含 SHIM/HOST 组，引擎仓库布局整组 SKIP）。
> ★ **分母口径三要素（2026-11-24 · T5b）**：**必须项目根跑** ｜ **项目布局基线 99**（原 94 + 迭代 `2026-11-24-002` 新增 5 例：ST-01-A/ST-01-B/ST-03-A/ST-02-A/ST-07-A）｜ **SKIP 必须为 0** —— 输出 `SKIP: k` 非 0 即「该次未跑全量」（非项目布局 / 未定位实现），禁与项目根全量结果互比。
>
> ★ **GATE-A（2026-10-01 · 用户拍板「方案 A」）· 只读命令误拦收口** —— 本口径的落地实现：
> **起因**：改动前实测（探针 `runtime/probe-readonly-gate.mjs`，26 条纯只读样本）**误拦 10 条**：
> ① `powershell|pwsh -Command|-c "…"`（含 `cmd /c "…"`）被判「解释器内联 = 任意代码执行」——
> 实证 `gate-audit.log` 2026-10-01T08:13:17/18Z 两条 `Get-Process` / `Get-ChildItem` 被拦；
> ② 写/删/移动**动词**全文词匹配 ⇒ `Select-String -Pattern 'move'`、`git log --grep=move` 被拦；
> ③ 重定向 `>` 命中引号内文本 ⇒ `Select-String -Pattern 'a > b'` 被拦；
> ④ 命中后无路径可豁免 ⇒ 非 04 阶段一律 block，且话术错位为「仅允许修改迭代产出目录」。
>
> **实现（三条，现行 hook 行为）**：
> 1. **包装剥壳**（`unwrapWholeShellCommand` / `unwrapQuotedPayload`）：**仅当整条命令就是一个可完整解析的包装**
>    （`powershell|pwsh … -Command|-c "…"` / `cmd /c "…"`）才剥壳（最多 3 层），内层交回判定链；
>    解析不出（引号未闭合 / 闭引号后仍有语句 / `-EncodedCommand`）⇒ **放弃剥壳，仍按原逻辑（fail-closed）**。
>    `node -e` / `python -c` / `bash -c` **不剥**（真·任意代码执行，保持拦）。
> 2. **命令位动词判定 + 引号感知**（`WRITE_DELETE_VERB_AT_POS_RE` / `hasWriteDeleteAtCommandPos` / `stripQuotedText`）：
>    写/删/移动动词仅在**命令位**（段首 · `;|&` 分隔符 · `{}()` · 带空格赋值等号后）判定；
>    判定前剔除**成对**引号内文本（引号内 = 数据；未闭合引号原样保留 ⇒ 不剥壳 ⇒ 拦）。
> 3. **话术分流**（`cmdGateLines`）：`[CMD] …` 拦截不再复用文件话术，改为报**命中规则** + 只读替代路径
>    （`read_file` / `search_content` 不受门禁约束）。
>
> **补口（GATE-A2 · 2026-10-01 同日）**：GATE-A② 曾收窄出 1 处放行窗口 —— `$x=Remove-Item y`
> （`=` 两侧无空格）不被 `\s=\s` 切子句 ⇒ 子句首整坨不匹配 `^remove-item` ⇒ **零成本绕过**（探针取证）。
> 现于命令位判定前先剥 `PS_ASSIGN_PREFIX_RE`（**只剥 `$` 开头变量** `$x=` / `$env:X=` / `$a[0]=`，
> 不碰 `FOO=bar` bash 前缀、不碰 `--grep=move` 参数值）。取证：探针 3 样本 allow → BLOCK，
> 负向对照 **6/6**；回归 **157/157**（GATE-A 组 30/30）。
> **回滚**：A2 = `patch-gate-A2.mjs --rollback`（备份 `gate-check.mjs.bak-pre-GATE-A2`）；A = `patch-gate-A.mjs --rollback`（备份 `gate-check.mjs.bak-pre-GATE-A`）。

> ★ **FIX-50（2026-10-14 · 迭代 2026-10-14-001 · 用户立项拍板）· 切段引号感知**（消除假阳性 / 只收紧，不新增放行面）：
> **起因**：`gate-audit.log` 2026-10-14T01:12:22Z —— 只读命令中正则文本 `'from |FROM |…|delete |DELETE '` 的 `|` 被
> `splitCommandChain` 当管道切出独立段 `delete ` ⇒ `isDeleteSegment` 首 token 命中 ⇒ `deleteGate` 空目标误拦（话术「命令: delete」）。
> **实现**：`splitCommandChain` 改游标扫描型**引号感知**切分 —— 引号内 `| ; &` 换行不切分、段内保留原文（供
> `extractPathsFromCommand` 提取真实路径）；`` ` `` 转义（仅双引号态内）/ 单双引号状态独立 / 换行不重置 /
> **未闭合引号整体回退原 split**（fail-closed 六约束，见 `runtime/FIX-50-四件套.md` §③）。
> **边界**：删除语义层（`isDeleteSegment` / `deleteGate` / `extractPathsFromCommand`）零改动；
> 引号外分隔符切分行为与原正则**结果等价**（全量 BASE 回归零翻转证明）。
> **回归**：FIX-50 组 13 条（引号内四种分隔符放行 + 未闭合/闭合紧邻/PS 转义/异种引号仍拦 + `04A2` 登记向可证伪），
> `gate-regression-test.py` **FIX 146/146 · BASE 0 失败**、`run-gate-tests.mjs` **51/51**。
> **依据**：`runtime/FIX-50-四件套.md` + `docs/iterations/2026-10-14-001-门禁切段引号感知修复/03-技术方案/03-技术方案.md`（3 路评审 + step-3x）；快照 `runtime/snapshots/2026-10-14-fix50/before/`。

**不受影响**：① **删除**标记 —— 标记存在时上游逃生口检查已 `exit(0)` 放行，本判定不会被触达
（标记不存在时删除会被拦，属无害）；② **只读查询**（如 `git check-ignore -v .gate-bypass`）—— 不匹配创建语义。

**已知代价（如实声明）**：元层维护（改 `skills/` 等非豁免路径）时 **Agent 无法自行开闸**，
须由用户手动创建标记 —— 此即「人开的闸」的设计意图，非缺陷。

### 时效逃生口与放行可见（★ FIX-12① · 2026-09-18）

> 问题：标记"用完即删"纯靠人工纪律 —— 曾发生遗忘导致**跨 ~18h 静默全放行**（`gate-audit.log` 有痕但无人察觉）。

**规则**：

1. **时效**：标记内容可写 `ttlMinutes=N`（按文件 mtime 起算）或 `expire=ISO8601`；到期后 hook 视为**不存在**
   （记 `BYPASS_EXPIRED`）⇒ 忘记删除也不会永久放行。**空标记（0 字节）保持"永久有效"** —— 兼容既有开闸习惯。
2. **放行可见**：因标记放行时，hook 向 **stderr** 输出 `WARNING: bypass marker ACTIVE …`（含路径与到期时间），促使当场收口。
3. **收尾检查**：微核逃生口行已补「**收尾必检：标记已删**」。

**审计分类**：`BYPASS reason=.gate-bypass_file forever(empty)` ／ `… ttl until=<ISO>` ／ `BYPASS_EXPIRED … mode=expired`。

### ★ 05 期阶段级预授权（FIX-ALLOW-1 方案 A · 2026-10-19 用户拍板）

> 背景：05 期「每缺陷一次确认」实测 2026-10-07~10-19 共 **131 次 OPEN**（日均 ~10、峰值 21），
> 用户确认成为主要打断源。方案 A = **确认次数从 N（缺陷数）降到 1（阶段）**；
> **不改变**「人开的闸」原则 —— 确认与执行仍由用户 QQ + qqbot 服务完成。

**规则**：

1. **一次授权**：进入 05 阶段（或首个需就地修的 L1 缺陷出现）时发一张预授权卡 ——
   `node tools/qqbot/request-confirm.js --prompt "05 期就地修复预授权：覆盖本迭代 05 期全部 L1 不涉后端码缺陷，TTL <N>" --command "node tools/gate/open-bypass.js --ttl <N>"`；
   用户确认一次后服务开闸。**Agent 仍不得直跑执行器或自建标记**（GAP-4 红线不变）。
2. **窗口内自主**：逐缺陷修复**不再逐条发卡**；每缺陷仍必须登记 `gate_window`（confirm id + 时段）与 `fix_files`（`../state/state-protocol.md` §3.3 R8 成对校验不变）。
3. **TTL**：240（半日）/ 480（全天，`open-bypass.js` 上限）；跨天或窗口被并行会话 `--revoke` 连坐关闭 ⇒ **重发同一**预授权卡（恢复同一授权，非新决策）。
4. **收口**：05 收口（推进 06 前）主动 `--revoke` + 关闸负向对照（05 期业务区探针被拦）+ 逐条 `gate_window` 对账。
5. **边界**：预授权**仅**覆盖 05 期 L1 不涉后端码的业务码就地修；**不**覆盖 L2/L3、涉后端码、06/07 阶段、元层（`skills/**` / `hooks/**`）——元层改动仍单独确认。
6. **验收判据**：单迭代 05 期 OPEN 次数 ≈ 阶段天数（1 次/天）而非缺陷数；`gate_window`/`fix_files` 零缺失；收口 revoke + 对照有留痕。

**依据**：`runtime/TOOLING-TODO.md` FIX-ALLOW-1 · 项目记忆 fix_allow 决策链（六次改判）。

---

### 兜底分支：ACTIVE=none 但 state.yaml 显示 07 待执行

**触发条件**：`ACTIVE Line 1 = "none"` + 存在 `state.yaml` 文件 `iteration_status=completed` 且 `current_phase="07"`（或 `iteration_status=in_progress` 且 `current_phase="07"`）

**判定**：06 阶段异常释放了 ACTIVE，但 07-迭代回顾 尚未执行。

**动作**：
1. 恢复 ACTIVE Line 1 = 该迭代 ID，Line 2 = `STATUS=completed PHASE=07`
2. 提示用户："检测到 {迭代ID} 的 07-迭代回顾 阶段被跳过，是否现在执行？"
3. 等待用户确认后进入 07 阶段
   ★ 等待方式（A/B/D + 时限/退化）见 `engine/collab/waiting-protocol.md`。

---

## 自修改影响声明

> 修改本文件 §一~§三（门禁触发规则）时，须在修改完成后输出以下声明。
> 注意：修改 §五/§六（影响等级/回滚模板）等非门禁触发规则时**不强制**输出此声明。

### 声明模板

修改涉及门禁触发条件（新增/删除/修改门禁规则的检查逻辑）时，
Agent 必须在完成修改后输出：

```
⚠️ 门禁自修改影响声明：
- 变更范围：（简述改了什么门禁规则）
- 影响面：新规则将/不会影响当前进行中的迭代
- 降级路径：如果新规则有问题，回退方式为（描述回退步骤）
```

| 变更类型 | 需输出声明？ | 理由 |
|---------|:---:|------|
| 新增门禁触发条件 | ✅ 必须 | 可能意外拦截正常操作 |
| 删除门禁触发条件 | ✅ 必须 | 可能打开绕过窗口 |
| 修改门禁规则内的检查逻辑 | ✅ 必须 | 行为变更可能影响进行中迭代 |
| 修改 §五 影响等级/§六 回滚模板 | ❌ 不必须 | 非门禁触发规则，不影响行为 |

---

## 二、迭代门禁协议

> 解决问题：当前迭代尚未完成（如卡在 04 阶段），用户直接要求"进入新迭代"，可能导致旧迭代残留、状态丢失。
> 核心机制：Agent 在响应「开新迭代」类请求前，必须检查是否有活跃的 `runtime/*.state.yaml`。

### 门禁规则

```
用户请求"新迭代"/"下一个迭代"/"开始新需求"
    ↓
读取 runtime/ACTIVE → 单文件内容（O(1)，仿 Git HEAD 指针）
    ├── ACTIVE 不存在 或 内容为 "none"
    │   └── 兜底扫描 runtime/*.state.yaml（确保 ACTIVE 未失同步）
    │       ├── 不存在 in_progress/paused 的迭代 → ALL_CLEAR：继续创建新迭代
    │       └── 存在（ACTIVE 失同步）→ 修复 ACTIVE 写入迭代ID → BLOCK
    │
    └── ACTIVE 内容为迭代ID → 读取 runtime/{ID}.state.yaml
        ├── state.yaml 不存在 → ACTIVE 损坏，回退扫描
        └── state.yaml 存在 → 检查 iteration_status
            ├── completed → 修复 ACTIVE="none" → ALL_CLEAR
            ├── abandoned → 修复 ACTIVE="none" → ALL_CLEAR（不阻塞，提示"迭代{ID}已废弃"）
            └── in_progress 或 paused → BLOCK，输出：
                ╔══════════════════════════════════════════════╗
                ║  🛑 迭代门禁：存在未完成的迭代                ║
                ║                                              ║
                ║  迭代编号：{ITERATION_ID}                     ║
                ║  整体状态：{iteration_status}                 ║
                ║  当前阶段：{current_phase} - {phase_status}   ║
                ║  已完成阶段：{从 phase_history 提取}          ║
                ║  待执行阶段：{phase_history 中缺失的 01~07}   ║
                ║                                              ║
                ║  ❌ 无法跳至新迭代。                         ║
                ║                                              ║
                ║  可选操作：                                   ║
                ║  1️⃣ 继续当前迭代（进入下一待执行阶段）        ║
                ║  2️⃣ 归档当前迭代（需走完 05→06→07 全部阶段）    ║
                ║  3️⃣ 强制跳过（需说明理由，当前迭代标记        ║
                ║     paused，下次访问时重新激活）              ║
                ║                                      [gate: agent] ║
                ╚══════════════════════════════════════════════╝

                请选择 1️⃣ / 2️⃣ / 3️⃣：
```

★ 等待方式（A/B/D + 时限/退化）见 `engine/collab/waiting-protocol.md`。

### 强制跳过协议

用户选择选项 3️⃣ 时：
- Agent 将当前 state.yaml 的 `phase_status` 设为 `paused`，并写入 `pause_reason`
- 下次用户提及该迭代编号时，Agent 自动检测 `paused` 状态并提示恢复
- 禁止静默归档——archive 操作必须经过 06 阶段

### 迭代废弃/暂停确认协议

> 解决问题：用户说"取消/不要/砍掉/算了/不做/废弃"时，paused 与 abandoned 语义边界不清。
> Agent 必须给出明确确认框，区分「暂时暂停（可恢复）」与「永久废弃（不可恢复）」。

```
用户请求包含「取消/不要/砍掉/算了/不做/废弃」且当前有活跃迭代
    ↓
Agent 必须输出确认框（禁止直接废弃或直接暂停，不判断用户意图）：
    ╔══════════════════════════════════════════════╗
    ║  ⚠️  确认操作：当前迭代 {ITERATION_ID}       ║
    ║                                              ║
    ║  您希望如何处理当前迭代？                     ║
    ║                                              ║
    ║  1️⃣ 暂时暂停（可恢复）                        ║
    ║     → phase_status = "paused"，所有进度保留， ║
    ║     下次访问时自动提示恢复                    ║
    ║                                              ║
    ║  2️⃣ 永久废弃（不可恢复 🔴）                   ║
    ║     → iteration_status = "abandoned"，未完成  ║
    ║     步骤全部跳过，知识保留但不可恢复执行       ║
    ║                                              ║
    ║  3️⃣ 取消（不做任何操作，继续当前迭代）         ║
    ║                                      [gate: agent] ║
    ╚══════════════════════════════════════════════╝

    请选择 1️⃣ / 2️⃣ / 3️⃣：
```

★ 等待方式（A/B/D + 时限/退化）见 `engine/collab/waiting-protocol.md`。

- 选择 1️⃣ → 执行 [强制跳过协议](#强制跳过协议)
- 选择 2️⃣ → 执行 [迭代废弃协议](../state/state-protocol.md#二-state-写入时机协议)（写入 abandoned 相关字段）
- 选择 3️⃣ → 取消，正常响应用户

### 迭代删除门禁协议

> 解决问题：Agent 收到"删除迭代"指令后不经校验直接执行，导致已归档迭代的完整知识资产被不可逆删除。

```
用户请求"删除迭代" / "删除 XXX 迭代"
    ↓
强制步骤 1：定位迭代状态文件
    ├── 无状态文件 → 提示"未找到该迭代"
    └── 有状态文件 → 进入步骤 2
    ↓
强制步骤 2：检查迭代状态
    ├── *.state.archived.yaml（已归档）
    │   └── 🛑 BLOCK：禁止删除！
    │       "❌ 该迭代已归档，包含需求文档、技术方案、代码实现、
    │        上线记录等完整知识资产，不可删除。"
    │       → 对话结束，不接受理由
    │
    ├── iteration_status = "in_progress"（进行中）
    │   └── ⚠️ 警告："该迭代正在进行中，删除将丢失所有进度。
    │       包括 N/N 任务中的已完成部分。确定要删除吗？"
    │       → 用户确认后再执行
    │
    ├── phase_status = "paused"（暂停）
        │   └── ⚠️ 警告："该迭代处于暂停状态。确定要删除吗？"
        │       → 用户确认后再执行
        │
    └── iteration_status = "abandoned"（已废弃）
        └── ⚠️ 警告："该迭代已标记为废弃，删除将永久移除所有知识资产。
            废弃原因：{abandon_reason}。确定要删除吗？"
            → 用户确认后再执行
```

★ 上述删除确认各分支的等待方式（A/B/D + 时限/退化）见 `engine/collab/waiting-protocol.md`。

**核心规则**：**已归档 = 不可删除，不接受任何理由。**（在 [../flow/workflow-engine.md#迭代门禁协议](../flow/workflow-engine.md#迭代门禁协议) 章节也有引用）

---

## 三、步骤门禁协议

> 解决问题：用户的口令直接穿透流程，导致强制步骤被跳过。
> 核心机制：Agent 将每个阶段的步骤写入 `state.yaml` 的 `phase_steps`，在**进入阶段时一次性初始化**；后续响应**仅在满足重武装触发条件时拦截**，避免每轮都扫描的 token 浪费。

### 三-A. 阶段转换评审门禁（Phase Transition Review Gate）

> 解决问题：评审不通过时，Agent 仍可推进到下一阶段。
> 核心机制：从 02 或 03 阶段推进到下一阶段前，检查 `phase_history[N].review_gate.result`。

```
推进阶段 M → M+1（M 为 02 或 03）
    ↓
检查 phase_history[M].review_gate.result
    ├── 不存在 review_gate（legacy） → 允许推进（向后兼容）
    ├── "passed" → 允许推进
    ├── "conditionally_passed"（仅 02） → 允许推进
    └── "rejected" → BLOCK：
            "🛑 评审未通过，不能进入下一阶段"
            "阶段：{M}，原因：{rejection_reason}"
            "请选择：1️⃣ 重新执行评审  2️⃣ 强制跳过"
```

★ 等待方式（A/B/D + 时限/退化）见 `engine/collab/waiting-protocol.md`。

- 强制跳过写法：在 `review_gate` 上追加 `overridden_by` / `override_reason` / `overridden_at`
- 完整规则见 [../state/state-protocol.md](../state/state-protocol.md) §3.1 review_gate

### 三-B. 阶段推进确认门禁（Phase Advance Confirmation Gate）

> 解决问题：Agent 产出阶段文档后，在未经用户明确确认的情况下直接修改 `current_phase` 推进阶段。
> 事故案例：014 迭代，Agent 产出 03-技术方案后在同一轮次直接将 `current_phase` 从 "03" 推进到 "04"，跳过用户评审确认。
> 核心机制：修改 `current_phase` 字段前，必须验证本轮用户的指令中包含明确的"阶段通过/确认"意图。

#### 触发条件

Agent 准备修改 `runtime/{id}.state.yaml` 的 `current_phase` 字段（即将 M → M+1）。

#### 门禁规则

```
Agent 准备修改 current_phase（M → M+1）
    ↓
检查：当前轮次用户的指令中是否包含"阶段确认通过"意图？
    ├── 明确通过语：
    │     "通过" / "确认" / "OK" / "没问题" / "可以" /
    │     "进入XX阶段" / "进入0X" / "下一阶段" / "继续到下一阶段" /
    │     "方案没问题"/"评审通过"
    │   → ALLOW，允许推进 current_phase
    │
    └── 不包含以上明确通过语（如用户只说"继续"、或Agent在产出文档
        后同一轮次直接推进）→ 🛑 BLOCK：
            ╔══════════════════════════════════════════════════╗
            ║  🛑 阶段推进门禁：缺少用户确认                    ║
            ║                                                  ║
            ║  正在尝试推进：{M} → {M+1}                        ║
            ║  当前阶段 {M} 产出已生成，但未经用户评审确认。   ║
            ║                                                  ║
            ║  ★ 原则 #8：逐阶段确认，不可跳过。               ║
            ║  Agent 不得在产出文档后直接推进 current_phase。   ║
            ║  请等待用户明确确认（"通过"/"没问题"/"进入下一阶段"等）║
            ║                                      [gate: agent] ║
            ╚══════════════════════════════════════════════════╝
            终止推进，保持 current_phase = M。
```

#### 确认留痕（phase_confirm · RESUME-3 批次 3 路线 I，2026-10-01 新增）

ALLOW 后的推进写入 = **同一次写入**中更新 `current_phase` + 落 `phase_confirm` 留痕段（schema 见 `../state/state-protocol.md` §phase_confirm）：

```yaml
phase_confirm:
  from: "04"
  to: "05"
  by: "ide"              # qq#N（QQ 确认门登记已消费）/ ide（本会话通过语）/ handoff（headless 继承上一代硬编码旧名，见 engine/gate/gate-check.mjs）/ bypass（逃生口，走 BYPASS 审计）/ policy（★ 预授权，精确匹配，见下方「policy 分支」）
  at: "2026-10-01T01:40:00"
  quote: "通过，进入05"   # ★ by=ide 时必填：用户通过语**逐字原文**（无 quote 视为无效留痕；
                          #   引用无授权答复 / 含 answer= 等元数据会被 state-apply 拒绝，见 waiting-protocol §5/§8）
```

- ★ **事故教训（2026-10-01 实锤）**：迭代 2026-09-30-002 的 04→05 由离机指令「完成后关机」驱动连续收口——该指令**不含**上述通过语清单 ⇒ §三-B 被穿透且事后无法审计（`phase_history[04]` 无 review_gate、无任何确认字段）。`phase_confirm` 即为堵此审计盲区。
- `by:"qq#N"` 须对应已消费登记；`by:"ide"` 的 quote 必须是**本轮用户原话（逐字）**；合写判定 = 仅以 `current_phase` 单字段合取（与 `iteration_status` 等其他字段合写**仍须留痕**，防漏网）。
- ★ **无原话的答复不得作为 `by:"ide"` 来源**（TOOL-ANSWERKIND · 2026-10-20）：`defer-ide`（QQ 作废、未作答）/`cancel`/`timeout` 天生无"用户通过语"；机器校验在 `state-apply.py`（`--quote-src` 逐字命中 / 元数据拒绝 / 引用无授权 `ask#N` 拒绝），细则见 `../collab/waiting-protocol.md` §5/§8。
- **观测期说明**：`gate-check.mjs` 对 current_phase 变更当前为**通知不拦截**（fail-open，QQ 推送留痕缺失告警）；强制化（fail-closed 拦截）须另行拍板（RESUME-3 批次 3 路线 I → G1）。
- 等待用户确认的方式（A/B/D + 时限/退化）见 `engine/collab/waiting-protocol.md`。

#### `policy` 分支（★ 2026-12-17-007 P1 预授权）

- **语义**：用户在某一轮**一次性**授权「到某阶段前不再逐段确认」，凭据仍是已登记的 `ask#N`。
- **判定**：`state-apply.py` 走**精确匹配** `by == 'policy'`（不进 `startswith` 前缀组，防 `policyXxx`）；
  `gate-check.mjs` 的 `okConfirm` 同样用 `String(c.by) === 'policy'` 精确判定。
- **前置**：`state.yaml` 有 `run_policy` 块且 7 条校验全过（见 `../state/state-protocol.md` §9.6-A），
  其中 **目标 05 时 `04/step-1-6-user-confirm` 必须 completed** —— 预授权不会放宽 04 的人工批准。
- **留痕**：`phase_confirm.by="policy"` + `quote="grant_ref=ask#N（预授权至 05）"`（自动生成，仍过 `verify_quote`）。
- **硬停**：`stop_on` 六条；其中 `design_changed` / blockers 由校验链机械拒绝，
  `self_heal_exhausted` / `context_budget_yellow` 为纪律项（07 审计）。

#### 与 三-A 的关系

| 门禁 | 检查内容 | 触发时机 |
|------|---------|---------|
| **三-A** 评审门禁 | 评审是否通过（`review_gate.result`） | 推进 02→03 或 03→04 时 |
| **三-B** 确认门禁 | 用户是否明确确认（本轮指令含通过语） | **任何** current_phase 变更时 |

两条门禁都通过，才允许推进阶段。三-A 检查"质量"，三-B 检查"流程合规"。

#### "继续"歧义处理

| 用户指令 | Agent 应执行 | 推进 current_phase？ |
|---------|-------------|:--:|
| "继续"（无上下文） | 在当前阶段内继续推进工作 | ❌ |
| "继续到下一阶段" / "进入04" | 推进到下一阶段 | ✅（先过三-A和三-B） |
| "通过" / "没问题" | 标记当前阶段完成 → 询问是否推进 | ❌（需等推进指令） |
| "通过，进入下一阶段" | 标记完成 + 推进 | ✅ |

#### 豁免

以下情况不触发此门禁：
- `current_phase` 在同一阶段内不变更（如仅更新 `phase_status`、`last_updated`、`phase_steps[N].status`）
- 06→07 推进（06 已含部署确认，等同用户确认）

#### 输出格式参考

**本门禁执行前**，Agent 应先按 `../flow/workflow-engine.md` 的「阶段完成提示模板」输出清晰的可操作选项（A.进入下一阶段 / B.审查本轮产出 / C.其他指令），引导用户选择。

> 两个阶段的区分：阶段完成提示模板是**输出规范**（Agent 对用户说的最后一句话），本门禁是**检查规范**（收到用户回复后检查是否含明确通过语）。模板在前，门禁在后，顺序不可颠倒。

### 三-C. 阶段推进前的步骤结清门禁（Step Settlement Gate）

> 解决问题：阶段内强制步骤（mandatory step）仍为 pending，Agent 即因用户"已发布/已验证"等事实陈述推进到下一阶段，导致强制步骤被静默越过（014 迭代 P-028 事故）。
> 核心机制：修改 current_phase 前，检查当前阶段 phase_steps 中所有 `mandatory: true` 的步骤是否均为 completed / skipped。

#### 触发条件
Agent 准备修改 current_phase（M → M+1），且 M 阶段存在 `mandatory: true` 的步骤。

#### 门禁规则

★ **第一步（2026-09-23 DEFECT-1 新增）：缺陷台账检查**（`state.yaml` 的 `defects[]`）
    ├── 无 `defects` 字段 或 无 `status == "open"` 条目 → 通过，继续第二步
    └── 存在 `status == "open"` 的缺陷 → **BLOCK**，输出处置选项：
         ① **走 04 修复窗口**（`step-fix-1-register` ~ `-5-reclose`）→ 修完回归、置 `fixed` 后方可推进
           ★ **05 侧修复窗口（2026-10-02 E-5 新增）**：**不涉后端码、无需 `/t:Rebuild`** 的 L1 小修
             ⇒ 走 `step-fix-05-1-register` ~ `-4-reclose`（SSOT = `../flow/phase-steps.md` §阶段五）；
             **阶段级一次预授权**（2026-10-19 方案 A：进 05 发一张确认卡 ⇒ 窗口内逐缺陷自主修），
             且 `defects[].gate_window` 与 `fix_files` **成对**（机器校验 = `../state/state-protocol.md` §3.3 R8）
         ② **用户显式 defer** → 置 `status: "deferred"` + 写 `defer_reason`（视为通过，但须在 05 报告「遗留问题」节列出）
         ③ **判定为 L2 / L3** → 按阶段回退协议退回 03 / 01，**不得**走修复窗口
        ⚠️ 禁止在存在 open 缺陷时推进 06（防「带未关闭缺陷进上线」）。

★ **第二步：步骤结清检查**
扫描与阻断算法见 [../state/state-protocol.md](../state/state-protocol.md) §8.3（gate_check 伪代码，含多 Story 聚合）：存在 pending 的 mandatory 步骤 → 阻断，先结清再推进：
         ① 该步骤确已实质完成（如用户已手动发布 = 真实环境验证）
            → 置 status: completed + completed_reason: "{理由}"
         ② 该步骤被有意跳过（如用户确认无需执行）
            → 置 status: skipped + skip_reason: "{理由}"
         ③ 结清全部 pending mandatory 步骤后，才允许修改 current_phase
        ⚠️ 禁止带着 pending 强制步骤直接推进（等同静默跳过，违反用户跳过覆盖规则）。

#### 与 三-B 的关系
| 门禁 | 检查内容 | 触发时机 |
|------|---------|---------|
| **三-B** 确认门禁 | 用户是否明确确认（含通过语） | 任何 current_phase 变更时 |
| **三-C** 结清门禁 | ① 本阶段强制步骤是否均已 completed/skipped ② `defects[]` 无 `open` 条目（2026-09-23 新增） | 任何 current_phase 变更时（含 06→07） |
两条门禁都通过，才允许推进阶段。三-B 检查"流程确认"，三-C 检查"步骤结清"。

> **06→07 推进说明**：三-B 确认门禁豁免 06→07（因 06 已含部署确认），但 **三-C 结清门禁正常执行**——必须检查 06 阶段所有 mandatory 步骤（含 step-4-archive-check）均已 completed/skipped，才能推进到 07。两条门禁独立执行，三-C 不受三-B 豁免影响。

### 门禁规则（条件重武装）

```
进入阶段 → 将本阶段所有步骤写入 state.yaml phase_steps（一次性初始化）
    ↓
每次用户请求 → 检查"重武装触发条件"（满足任一即拦截）：
    ├── 触发条件：
    │     ① 用户指令跳步：未确认 03/04 即要求写码
    │     ② Agent 自检跳步：当前 mandatory step 仍为方案审查/任务确认却要落码
    │     ③ 恢复后首轮：state-protocol 恢复逻辑已显式输出"当前应执行步骤"
    ├── 命中 → 扫描 phase_steps，找到第一个 pending 强制步骤 → BLOCK：
    │         "⚠️ 步骤门禁：{step-name} 尚未完成（强制步骤），
    │          无法跳至您请求的操作。是否先执行 {step-name}？"
    ├── 用户要求跳过 → 写入 status: skipped + skip_reason
    └── 未命中 → ALL_CLEAR：正常响应用户请求
```

> **恢复逻辑硬规则**：state-protocol 恢复后必须显式输出"当前应执行步骤"，防止步骤信息内化后丢失（见 [../state/state-protocol.md](../state/state-protocol.md) 第八节）。

### 用户跳过覆盖

强制步骤可被跳过，但必须显式确认并记录理由：
- Agent 不得静默跳过
- 跳过理由写入 `state.yaml` 的 `skip_reason` 字段

---

## 四、门禁豁免

以下操作**不触发**修改门禁：
- 读取文件（read_file / search_content / search_file）
- 创建迭代文档目录和文档文件（docs/iterations/ 下的 .md 文件）
- ★ **写入/刷新 `docs/knowledge-base/`**（FIX-23 · 2026-09-20）—— **01-03 阶段同样放行**：
  依据 = `phase-01` 前置步骤与 step-1.6 要求"知识库过时时刷新"，但 `docs/knowledge-base/` 原不在
  `EXEMPT_PATHS` ⇒ Agent 用 Write/Edit 工具维护知识库在 01-03 被拦，**与文档要求互斥**（实证：知识库自 2026-09-16 起停更）。
  知识库是**纯生成物**（`gen-knowledge-base.py` 产出，非业务代码）⇒ 按最小授权放行该目录。
  注：脚本执行（`python scripts/gen-knowledge-base.py`）走 Bash 纯读判定、脚本内部写文件不经门禁 ⇒
  **技术上本就可在 01-03 执行**（★ 2026-09-20 实测通过）；本条放行用于消除"文档要求 vs 门禁"的口径冲突。
  实现：`EXEMPT_PATHS` 增列 `docs/knowledge-base/`（与 06 阶段 `STAGE_EXEMPT_PATHS` 口径对齐）。
- 修改 `{IDE}/skills/iteration-workflow/` 下的 Skill 自身文件（**仅 01-03 阶段**，由 `EXEMPT_PATHS` 放行；
  05/06/07 与 `ACTIVE=none` 仍拦，见 §一决策树）
  ★ FIX-24（2026-09-20）：01-03 分支 **Bash 伪路径不享路径豁免**（`[CMD] …` 经 `raw.startsWith('[')` 守卫；放行写 `EXEMPT_ALLOW` 审计留痕）。
- 删除/移动类操作命中「删除豁免」清单的（见 §一「04 阶段的删除类操作校验」）
- ★ **命令通道的删除豁免与 `runtime/` 维护命令**（FIX-26 · 2026-10-01）：
  `Rename-Item -NewName '<裸名>'` 先按**源文件父目录**展开再判豁免（同目录改名 = PowerShell 语义，非猜测）；
  **所有危险段**的目标都落在 `skills/iteration-workflow/runtime/` 内时，命令通道与文件工具同口径放行
  （归档 / 清理 state 文件等维护动作），留痕 `STAGE_ALLOW [CMD-RUNTIME]`；路径含 `..` 段一律不认定豁免。
  条件不满足（解析不出 / 项目外路径 / 混有非 runtime 目标）⇒ 仍 fail-closed。
  注：其余豁免目录（`temp/` · `memory/` 等）的命令通道**仍受阶段门禁约束**（FIX-24 口径不变）。
- ★ **写入/修改 `{IDE}/memory/` 下的工作记忆文件**（FIX-11 · 2026-09-16）——**与迭代状态无关**：
  `ACTIVE=none` 与 00/05/06/07 阶段同样放行（依据：记忆维护属元层，≠ 业务迭代；
  且系统级要求「每次完成任务必须写记忆」）。范围**严格限定** `{IDE}/memory/`：
  `{IDE}/temp/`、`{IDE}/hooks/` **不在此列**（元层改动仍走逃生口）；
  `{IDE}/skills/` 另享「仅 01-03 阶段放行」（见上条第 3 项），与本条「与阶段无关」的豁免性质不同。
- ★ **写入/修改外置「项目记忆」目录**（`~/{IDE}/projects/<slug>/memory/**`；GATE-5 · 2026-09-23）——
  与上条**同层同性质**（工作记忆维护属元层；`ACTIVE=none` 与 00/05/06/07 同样放行）：
  CodeBuddy 系 IDE 的**项目级**记忆落在用户目录、不在工作区内 ⇒ 原 `{IDE}/memory/` 模式恒不命中（01/02 阶段各实测 1 次误拦）。
  范围**严格限定** `projects/<slug>/memory/`：`projects/<slug>/` 下其它内容（会话记录 / 转录）**不在此列**；
  实现 = `engine/gate/gate-check.mjs` 的 `META_WRITE_EXEMPT_RE`（写入侧）与 `DELETE_EXEMPT_PATTERNS`（删除侧）。
- ★ **`{IDE}/memory/MEMORY.md` 的写入侧配额守卫**（MAINT-3 P-5 · 2026-09-22 用户批准）——
  在 FIX-11 的 memory 豁免**之上**追加的唯一约束：写前估算「写后 UTF-16 码元」，
  **> 8000 拦一次**（超限会被 IDE 从头部截断、尾部丢失）、**> 7200 仅 stderr 告警**（余量 <10%）。
  - 实现：`engine/gate/gate-check.mjs` 的 MEMORY.md 配额守卫（在主门禁判定的元层写入豁免分支内调用）；
    估算口径：`write_to_file`/`Write` 用 `content`；`replace_in_file`/`Edit` 在 `old_str` **唯一命中**时
    按替换差值计算（含 `\n ⇄ \r\n` 兼容），其余情形 ⇒ **fail-open**（放行 + `MEMORY_QUOTA_SKIP` 留痕）。
    ★ CODEX-ADAPTER（2026-12-01）：Codex 的 `apply_patch` 载荷**没有** `content` / `old_str`（补丁是
    diff 文本）⇒ 一律走 **fail-open**（不估算、放行 + `MEMORY_QUOTA_SKIP` 留痕）；MEMORY.md 的配额保护
    仍由 `Write`/`Edit` 两条通道覆盖，不因 Codex 接入而放宽。
  - 语义：与 FIX-11 同层（**与迭代阶段无关**）；**逃生口优先级更高**（上游已放行）；
    开关 `MEMORY_QUOTA_GUARD=0`；估算含 ±行尾差异（≈行数），可用 `memory_quota.py` 复核实际值。
  - 依据：`{IDE}/memory/` 原为**零写入约束**，三次逼近/越限（09-14 丢尾 151 行 / 09-17 余量 4.5% /
    09-22 距 WARN 线 88 码元）全部靠人工发现 ⇒ `runtime/TOOLING-TODO.md` MAINT-3 P-5。
- ★ **01/03 与 05/06/07 阶段的「本职文档产出」**（FIX-12② · 2026-09-17；01/03 于 2026-11-24 扩充）—— **阶段化最小授权**：
  原实现仅在 01-03 分支做 `EXEMPT_PATHS` 判定，05/06/07 走裸 block，与本节「创建迭代文档目录和文档文件」矛盾
  （实证：06/07 每次归档均需人工开逃生口）。现按阶段放行 ——
  **01/03** → `docs/requirements/**/*.md`（R-5 决议：立项/方案阶段即改需求台账与需求记录，台账是权威源）—— ★ 仅 `.md`；
  **05** → `docs/iterations/`（测试报告）；
  **06** → `docs/iterations/` · `docs/knowledge-base/` · `docs/requirements/**/*.md`
  （上线记录 / 知识库刷新 / **spec 活文档更新**，phase-06 强制项）；
  **07** → `docs/iterations/`（回顾报告）· `{IDE}/skills/iteration-workflow/project/lessons-learned.md`（**模式库写入**，FIX-16）；
  **仍拦（fail-closed）**：`ACTIVE=none` 全部、业务区（`back-end/` `front-end/` `sql/` …）、
  **02** 的 `docs/requirements/` 全部、01/03 的 `docs/requirements` 非 `.md` 文件、05/07 的 `docs/requirements/`、
  06 的 `docs/requirements` 非 `.md` 文件、07 的 `project/` 其它文件、**所有 Bash 命令**（伪路径不享豁免）。
  实现：`engine/gate/gate-check.mjs` 的阶段化豁免表 + 阶段豁免判定；放行写 `STAGE_ALLOW` 审计。
- ⛔ **创建逃生口标记（`.gate-bypass`）**（GAP-4/加固① · 2026-09-16）—— **不在豁免范围**：
  由 §一「逃生口自建拦截」**绝对拒绝**（任何阶段，含 04）。逃生口须由**用户手动开启**；
  **删除**标记不受此限（标记存在时上游逃生口检查已放行）。

### 四-A. VCS 判定档（`vcs.type` · G12 · 2026-10-25）

> 依据迭代 `2026-10-25-002-引擎VCS归位与脚本去项目化`。真值源 = `project/project.manifest.yaml`
> 顶层 `vcs.type`；派生单源 = `engine/gate/vcs-profile.mjs`（`gate-check.mjs` 装载期 IIFE 求值一次）。

| 配置值 | 通用 base | svn 族 | git 族 | 与改前现值关系 |
|:--|:--:|:--:|:--:|:--|
| 缺键 / 空串 / 非法值 / 大小写混写 | ✓ | ✓ | ✓ | **逐元素等价**（回落 svn；audit 记 `default` / `invalid`） |
| `svn` | ✓ | ✓ | ✓ | 等价（工作区可能并存 git 检出：skills 仓库 / worktree ⇒ 关掉 git 族会把 `git commit` 从阻断退化为放行） |
| `git` | ✓ | ✗ | ✓ | 少拦 svn 族（opt-in） |
| `none` | ✓ | ✗ | ✗ | 仅通用动词与原语（`Remove-Item` / 重定向 / 打包压缩**仍拦**） |

- **方向性不变式**：任何取值相对现值**只会更少拦截**，缺省档恒等于现值（含 flags 与元素顺序）。
- 求值抛错 ⇒ 回落到未过滤的字面量档（**未过滤全量现值** = 收紧方向），审计记 `VCS_PROFILE_FALLBACK`。
  仅 `import` 级语法错不在 try/catch 内 ⇒ 由 `node --check` 前置拦截。
- **禁止** `new RegExp([...].join('|'))` 式拼接：只允许搬运既有 RegExp 字面量
  （拼接极易造出 `^(?:)` 这类 source 非空但全匹配的表达式 ⇒ 放行面全开）。产物须过探针守卫
  （不得匹配 `__gate_probe_no_match__`）。
- `deleteSegmentSubs` 用 `Map`（普通对象会命中原型键 `constructor`/`toString` ⇒ `.test` 非函数）；
  **不得含 `git` 键**（`:1684-1688` 的 git 只读例外须先于查表）；VCS 族未启用时必须 `return false`
  而非继续扫下一 token（否则 `:1691` 通用正则里的 `delete` 仍会命中 ⇒ `none` 档形同未生效）。
- 回归：`scripts/run-gate-tests.mjs` **V1 组 9 例**（行为 5 + 归一化 4）。观察窗口必须是 **01 阶段**：
  04 阶段全放行、删除类又先走 `deleteGate` ⇒ 用 `svn delete` 在 04 阶段测不出档位差异。

---

## 五、影响等级分类（ITIL 对齐）

> 门禁通过后，Agent 须在进入 03-技术方案 前对修改评估影响等级，决定执行深度。

| 等级 | 代号 | 判据 | 允许跳过阶段 | 回滚方案 |
|:----:|------|------|:-----------:|:------:|
| 🔵 标准 | Standard | 改文案/修样式/加注释，影响 <2 文件 | 02评审 | 可选 |
| 🟡 正常 | Normal | 改逻辑/增字段/增页面，影响 2-5 文件 | 无 | **必须** |
| 🔴 紧急 | Emergency | 修线上 Bug/数据修复，影响 1-3 文件 | 02评审、05部分 | **必须** |

**等级评估流程**：
1. Agent 评估后输出等级 + 理由
2. 用户确认或手动调整等级
3. 等级写入 `runtime/*.state.yaml` 的 `impact_level` 字段

---

## 六、回滚方案模板（🟡🔴 等级强制）

> Normal 和 Emergency 等级修改必须在 03-技术方案 中包含以下回滚计划。
> Standard 等级可选。

```markdown
### 回滚计划

| 维度 | 内容 |
|------|------|
| 回滚触发条件 | {什么情况下需要回滚，如：上线后报错/Bug 增加/性能劣化} |
| 回滚操作步骤 | 1. {git revert <commit>} 2. {恢复配置/回滚SQL} 3. {验证} |
| 回滚验证方法 | {如何确认回滚成功，如：执行冒烟测试/检查报表数据} |
| 预估回滚耗时 | {分钟数} |
| 回滚责任人 | {执行者} |
```

---

## 七、多会话写者互斥（CONC-1 · 2026-09-20，**fail-open**）

> 触发场景：同一工作区同时打开多个 IDE 会话（2026-09-20 实证：5 秒内观测到两个不同 `session_id` 调用同一 hook）。
> 缺口：`../state/state-protocol.md` §九 只保护 `state.yaml`；FIX-17e 只防 headless↔IDE；**IDE ⇄ IDE 之间原为零互斥**。
> 危害：`write_to_file` 全量重写会**静默吞掉对方改动**（2026-08-19 有真实案底：并行编辑吞掉更新注记并需人工补回）。

| 维度 | 规则 |
|------|------|
| 存储 | `$RUNTIME_DIR/write-claims.jsonl`（append-only；读取仅取末 800 行） |
| 注 | ★ FIX-49：`$RUNTIME_DIR` = **当前宿主侧**（`{IDE}/skills/iteration-workflow/runtime/`，宿主身份三级解析 + 解析失败 fail-closed）；★ CODEX-ADAPTER（2026-12-01）：三级解析中 env 层含 `CODEX_PROJECT_DIR`，`GATE_HOST_IDE` 认 `codex` 及其别名 `codex-cli` / `openai-codex` —— 见 `../state/state-protocol.md §9.0`；★ 方案 D（2026-12-08）：新增第 5 宿主 `agents`（deepai-code，目录 `.agents`，别名 `deepai-code` / `deepai`），逃生口候选与 memory 豁免同批纳入 —— 见同节 |
| 键 | `(session_id, 项目相对路径)`；`session_id` 取 stdin `session_id` ＞ `CODEBUDDY_SESSION_ID` ＞ `transcript_path` 的 convId 段（三源兜底） |
| 范围 | 写类工具（`Write` / `Edit`）**全项目**；★ CODEX-ADAPTER（2026-12-01）：Codex `apply_patch` 同样纳入，但按 patch 内**每个文件路径**逐条登记（Add/Update/Move 目标 + Delete 源），任一命中即拦；白名单排除：`runtime/`、`{IDE}/memory/`、`{IDE}/temp/`、`node_modules|dist|obj|bin|.vs`、`*.log|tmp|bak` |
| 拦 | 他会话在 **TTL 10min** 内写过同一文件 ⇒ 阻止（exit 2），提示先 `read_file` 重读 |
| 放行 | 同会话 · 声明过期 · **同 `(sid,路径)` 在 GRACE 5min 内重试**（「拦一次」语义 —— 防对方会话崩溃后死锁） |
| 关闭 | `CONC_LOCK=0|off` 或标记文件 `hooks/.conc-off` |
| ★ 边界 | 与阶段门禁**正交**、**fail-open**（本关自身异常绝不阻断写入）；**不改** `../state/state-protocol.md` §九 |

实现：`engine/gate/gate-check.mjs` → 并发写锁检查｜回归：`scripts/run-gate-tests.mjs` 的 `CONC-1~5`｜工单：`runtime/TOOLING-TODO.md` → CONC-1。

---

★ 变更沿革（原文 42 行）已于 2026-09-25 **逐字迁出**至 `runtime/gate-protocol-CHANGELOG.md`（SLIM-2）；工单级详情见 `runtime/TOOLING-TODO.md`。

**最后更新**：2026-12-01（**CODEX-ADAPTER：§六 MEMORY 估算口径补 `apply_patch` fail-open、§七 宿主解析注补 `CODEX_PROJECT_DIR`、§七 写类工具范围补 `apply_patch` 逐路径登记**；规则本体与前三条口径零变化）。

**前次更新**：2026-09-24 GATE-6（命令内 shell 变量字面展开 —— 规则结论见 §一「路径判定增强（GATE-6）」）。
