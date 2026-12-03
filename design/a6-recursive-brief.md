# A6 回流比对面递归化 Brief（#87）

> 状态：四件套已确认，已完成（2026-12-03）｜建立：2026-12-03
> 范围：`scripts/audit-engine.py` A6 递归 + 双向并集；`.codex` 同步；`engine/flow/phase-01.md` 回流。不启动 M2b、不改 01/04/七阶段、不改 `.codex` state-apply 的 Codex 守卫。
> 决策：后缀 `.md` / `.py`；跳过 `__pycache__`；`.yaml` 本批不纳入；`.mjs` 排除。

## 0. 一句话

把 A6 从“顶层单向 listdir”改为“`engine/` + `scripts/` 递归双向并集”，使 71 个 `.md` / `.py` 全部进入比对面，并回流 `phase-01.md` 的 REQ-027 口径。

## 1. ① 合理性论证（真实失效案例 + 结构性证据）

- 2026-12-03 实测：`.codex` 与引擎 `engine/flow/phase-01.md` 不一致，缺 3 段 REQ-027 口径（`calibers.log.types[类型]` / `caliber="log"` / `refresh-metrics` 自动 `--force`）；但当前 A6 只扫 `engine/*.md` 与 `scripts/*.py` 顶层，仍报 `A6 与源仓库一致` = 假绿。
- 递归试算：`engine/` + `scripts/` 共 71 个 `.md` / `.py`（48 + 23）。按内容比较：68 个字节一致；2 个仅 EOL 差异（`engine/governance/capability-map.md`、`scripts/audit-engine.py` 为 CRLF vs LF）；1 个真实差异 `engine/flow/phase-01.md`。`read()` 走文本模式，默认把 CRLF 归一为 LF，故 2 个 EOL 差异不会误报。
- 结构性证据：现实现遍历项目侧文件后去源仓库找同名文件，**源仓库新增而项目侧缺失的文件永远不会进入循环**；这与“回流水位”方向相反，换机/重装会静默漏文件。
- 结论：不是风格问题，是比对面缺失 + 单向遍历导致的假绿。

## 2. ② 关联影响分析（逐文件实证）

| 文件 | 现状 | 本批动作 |
|:--|:--|:--|
| `scripts/audit-engine.py` | `a6_reflux` 用 `os.listdir` 顶层、单向、后缀 `.md` / `.py` | 改 `os.walk` 递归 + 双向并集 + 覆盖计数 |
| `.codex/.../scripts/audit-engine.py` | 与引擎内容一致（CRLF） | 同步同一改动，保留 CRLF |
| `engine/flow/phase-01.md` | 引擎侧含 REQ-027 三段；`.codex` 缺 | `.codex` 锚点回填 3 段 |
| `.codex/.../engine/flow/phase-01.md` | 缺 3 段 | 锚点精确替换，不整文件覆盖 |
| `engine/governance/consistency-checklist.md` | A6 行写“逐文件比对” | 无需改（递归后更准确）；范围记录在 Brief / 台账 |
| `design/roadmap-status.csv` / roadmap | 无 #87 条目 | 本批只在 `TOOLING-TODO` 关闭；不扩 roadmap |
| `runtime/snapshots/...` | 无本批快照 | 新增 before 快照 + `MANIFEST.sha256` |

- 不涉及 gate / state / install / 模板；A6 仅在 `--src` 时执行，无 `--src` 继续 SKIP。
- `.codex` 与引擎均在沙箱写根外，实施需提权；gate / state 回归需沙箱外运行。

## 3. ③ 完整方案（逐文件 现值 → 改为 → 理由）

### 3.1 `scripts/audit-engine.py`

- 新增常量：
  - `A6_EXTS = ('.md', '.py')`
  - `A6_SKIP_DIRS = {'__pycache__'}`
- 新增 `_a6_files(root, sub)`：`os.walk` 收集相对路径；`dirnames[:] = sorted(...)` 跳过 `__pycache__`；返回 `{rel: abs_path}`。
- `a6_reflux`：
  1. 保留 `--src` 必须是引擎仓库根（含 `engine/` 或 `scripts/`）的护栏。
  2. 对 `engine`、`scripts` 分别取项目侧 / 源侧 map，按 `sorted(set(a) | set(b))` 遍历。
  3. 源侧缺失 ⇒ `（项目侧缺失）`；项目侧缺失 ⇒ `（源仓库缺失）`；两侧都有 ⇒ 剥 `{{...}}` 后比较，不一致 ⇒ 相对路径。
  4. `checked` 计数；OK 消息 `与源仓库一致（覆盖 %d 文件）`；WARN 消息 `不一致 %d 项（覆盖 %d 文件）`。
- 理由：递归覆盖所有子目录；双向并集覆盖“引擎新增 / 项目缺失”；不引入 `.mjs` 假阳性。

### 3.2 后缀边界

- `.md` / `.py`：纳入，71 文件。
- `.yaml`：本批不纳入。仅 `engine/flow/node-spec/03/step-2-output.yaml` 1 个，当前两侧一致；该文件已有 `validate-node-spec.py` 的 canonical hash 校验，A6 覆盖冗余。后续如需统一可另开小单。
- `.mjs`：不纳入。`engine/gate/gate-check.mjs` 与 `.codex` 有 3 行 × 2 处 Codex 独立运行时 marker（`otherSideStateHint` / `alphaStateLines`），属预期宿主差异；纳入会恒 WARN，除非加白名单，反而削弱 A6。
- `.ps1` / `.json` / `.sh`：本批不扩；当前 0 差异，避免一次改动扩大验收面。

### 3.3 `engine/flow/phase-01.md` → `.codex`

- 3 处锚点替换：
  1. step-2-7 查基线：`types[{类型}]` → `calibers.log.types[{类型}]`，补 log 口径回退与 `calibers.old` 禁用。
  2. 锚点登记：`types[{类型}]` → `calibers.log.types[{类型}]`，补 `iterations[]` 仅取 `caliber="log"`。
  3. 基线重建：补 `refresh-metrics` 成功后自动 `--force` 重建说明。
- 不整文件覆盖；替换后与引擎侧逐字节一致（EOL 均为 LF）。

### 3.4 台账与交接

- `TOOLING-TODO.md` #87 改 closed，写明递归范围 / 后缀 / `.mjs` 排除理由 / 71 文件。
- `SESSION-HANDOFF.md` 遗留改 #87 closed，回归基线补 A6 覆盖 71。

## 4. ④ 方案准确性自评（薄弱点 / 不确定项）

- 双向并集是新行为：未来若引擎仓库有 `.md` / `.py` 故意不分发，会报“项目侧缺失”；当前实测 0，属可接受收紧。
- `.yaml` 仍未覆盖；由 node-spec hash 校验兜底，不是完全无保护。
- `.mjs` 仍未覆盖；`gate-check.mjs` 的宿主差异无法用同一文本比较，其他 8 个 `.mjs` 的漂移仍靠 gate 回归 / 人工。
- `read()` 的 EOL 归一依赖文本模式；二进制 / 非 UTF-8 文件不纳入。
- 71 文件规模下 `os.walk` 成本可忽略；A6 仍只在 `--src` 时运行。
- `.codex` 同步需保留 CRLF，引擎侧保留 LF；逐字节哈希会因 EOL 不同而不同，但 A6 按文本比较。
- 本批不改 `state-apply.py` 的 Codex 守卫（属预期差异）。

## 5. 验收判据

| # | 命令 | 期望 |
|:--:|:--|:--|
| 1 | `python .codex/skills/iteration-workflow/scripts/audit-engine.py --src d:\sj-skills\iteration-workflow-engine` | ERR 0 / WARN 75 / OK 19；A6 OK 覆盖 71 |
| 2 | `python .codex/skills/iteration-workflow/scripts/run-state-tests.py` | 83/83 |
| 3 | `node .codex/skills/iteration-workflow/scripts/run-gate-tests.mjs --ide codex` | 127/127（沙箱外） |
| 4 | `.codebuddy` / `.codex` `memory_quota --index-check` | PASS |
| 5 | `validate-template-coverage.py` | PASSED（2 warn） |
| 6 | 两侧 `scripts/audit-engine.py` 内容比对 | 仅 EOL 差异 |
| 7 | `.codex` `phase-01.md` vs 引擎 | 逐字节一致 |

## 6. 回滚

1. 快照：引擎 `runtime/snapshots/2026-12-03-87-a6-recursive/before/`；`.codex/.../runtime/snapshots/2026-12-03-87/before/`。
2. 还原：按 `MANIFEST.sha256` 逐文件复制回相对路径。
3. 代码回滚：`git checkout -- scripts/audit-engine.py`（引擎）；`.codex` 从快照还原。
4. 回滚后重跑审计、state、gate。
