# M1 回流 Brief（A1–A3）

> 状态：四件套已确认，实施中｜建立：2026-12-03
> 范围：只回流 `resume --assert/--pack` 到引擎 SSOT + 03 单节点判据 + 回归。不启动 M1 试点、不启 M2b、不改 01/04/七阶段。
> 决策：write_guard=B（控制面守卫）；台账=A（M1=not started + M1-BACKFLOW 单列）；提交=B（两笔）。

## 0. 一句话

把只存在于 `.codex` 的 M1 实现回流到引擎，补齐校验与回归，使 A6 归零且功能可用、可测、可回滚。

## 1. ① 合理性论证（真实失效案例）

- 2026-12-03 审计 A6 WARN：`.codex` 与引擎 `scripts/state-apply.py` 不一致。实测项目侧 2,609 行 / 118,841 B，引擎侧 1,891 行 / 89,072 B，净增 718 行；其中 683 行是 M1 `resume --assert/--pack` 主体。
- 该实现仅存在于实例：`git log --all -S NODE_SPEC_DIR -- scripts/state-apply.py` 为空；换机、重装、`install.ps1` 覆盖即丢失。
- `engine/flow/node-spec/` 引擎侧不存在；实例侧已有 `03/step-2-output.yaml`（12-02，hash `18930f0e`）。代码与判据都只在实例 ⇒ 换机即丢。
- `scripts/run-state-tests.py` 两侧 SHA256 相同，对 assert/pack 零用例。
- 结论：不是风格漂移，是“未回流功能 + 未配置试点 + 未覆盖代码”。

## 2. ② 关联影响分析（逐文件实证）

| 文件 | 现状 | 本批动作 |
|:--|:--|:--|
| `scripts/state-apply.py` | 1,891 行；缺 5 段（docstring 6 行、`import shlex`、`parse_steps` 2 处、M1 主体 683 行、`main()` 28 行） | 按 5 段精确移植，不整文件覆盖 |
| `scripts/validate-node-spec.py` | 不存在 | 新增 schema/ref/hash 校验 |
| `engine/flow/node-spec/03/step-2-output.yaml` | 引擎侧不存在；实例侧已有（hash 18930f0e） | 以实例版为准入库 |
| `scripts/run-state-tests.py` | 75/75；零 assert/pack 用例 | 新增 T30–T37 共 8 例 |
| `engine/flow/phase-steps.md` | 工作树已有 +1 行（判据不在此文件） | 保留并入第一笔 |
| `engine/state/state-protocol.md` | 工作树已有 +1 行（扩展作用域） | 保留并入第一笔 |
| `design/m1-pilot-brief.md` / `m1-resume-contract.md` / `engine-evolution-review-kit.md` | 未跟踪（12-02） | 随第一笔入库 |
| `design/roadmap-status.csv` | 只有 M2a/M2b | 增加 M1=not started、M1-BACKFLOW=in progress |
| `design/engine-evolution-roadmap.md` | 里程碑状态只写 M2a/M2b | 补 M1 / M1-BACKFLOW 状态 |
| `.codex` 部署副本 | 漂移源 | 收口时同步并记录 SHA256 |

补充：A6 仅扫 `engine/*.md` 与 `scripts/*.py` 顶层且不递归；`engine/flow/*` 与 `engine/flow/node-spec/*` 不在其覆盖面。本批靠双向 state 回归与 SHA256 兜底；A6 递归化另登记 #87。

## 3. ③ 完整方案（逐文件 现值 → 改为 → 理由）

### 3.1 `scripts/state-apply.py`

- 现值：无 `NODE_SPEC_DIR` / `RESUME_FLAGS` / `--assert` / `--pack`；`main()` 对 `resume` 只做 `--json`。
- 改为：
  1. 移植 docstring 用法、`import shlex`、`parse_steps` 的 `node_spec_ref/node_spec_hash`、M1 主体 683 行、`main()` 分派。
  2. 新增 `_control_plane_snapshot(rt_dir, iid)` / `_control_plane_diff(before, after)`：对 state、ACTIVE、snapshots/、锁、gate-audit.log、state-apply.log、write-claims.jsonl 做 SHA256 前后比对；`--assert` 输出 `write_guard.scope="control-plane"`，有变化即列出 violations。
  3. 新增 `STATE_APPLY_NODE_SPEC_DIR` 测试口：仅当 `STATE_APPLY_ROOT` 或 `GATE_TEST_SANDBOX=1` 同现时生效，否则忽略。
  4. 保留 `--slow` 显式拒绝（M1 只做 fast）。
- 理由：只补能力与可测性，不改变无参数 `resume` 行为；控制面守卫直接兑现 R-control 承诺。

### 3.2 `scripts/validate-node-spec.py`（新增）

- 校验：路径 `<phase>/<step-id>.yaml`、`step_id` 与文件名一致、`version` 正整数、`exit_criteria[].id` 唯一、`check` 命中白名单、`tier ∈ {fast,slow}`、`pack_inputs[].max_lines` 非负。
- 交叉校验：`step_id` 必须出现在 `engine/flow/phase-0X.md`。
- 输出：默认人读；`--json` 输出 `{ok, errors, files, hashes}`。rc=0/1。
- 理由：契约 §6 要求的定义校验；与 `state-apply.py` 共用 canonical hash 算法，防双口径。

### 3.3 `engine/flow/node-spec/03/step-2-output.yaml`（新增）

- artifact：`docs/iterations/{iteration_id}/03-技术方案/03-技术方案.md`
- exit_criteria：`ec-file`（file_exists）、`ec-headings`（has_headings，取模板稳定标题 `## 1. 现状与痛点` / `## 2. 改造方案` / `## 3. 代码改动范围` / `## 5. 验收断言`）、`ec-lint`（cmd_zero fast，`doc_lint.py`）。
- pack_inputs：`docs/requirements/待排期需求登记.md`（anchor `系统支撑-25`，40 行）、`docs/knowledge-base/L1-overview.md`（40 行）。
- 理由：只配 03 一个节点，符合 M1 “单节点试点”；不向 state 内联判据。

### 3.4 `scripts/run-state-tests.py`

新增 T30–T37：
- T30 `unconfigured`（契约 T1）
- T31 `--pack` hash 确定性 + 定义变更 hash 必变（T4）
- T32 无参数 `resume` 与 node-spec 存在与否逐字一致（T5）
- T33 R-control：state/ACTIVE/gate-audit.log 哈希不变 + `write_guard` 控制面零违例（T6a）
- T34 `{artifact}` 缺省 ⇒ skipped（T8）
- T35 定义变更 ⇒ stale + 新旧 hash（T9）
- T36 slow ⇒ not_run；`--slow` 显式拒绝；非白名单 cmd ⇒ skipped（T7/T10）
- T37 ref 指向不存在文件 ⇒ missing + 路径（T11）

### 3.5 台账

- `design/roadmap-status.csv` 增加：
  - `M1,not started,...,"试点未启动；回流 A1–A3 进行中"`
  - `M1-BACKFLOW,in progress,...,"A1 code + A2 node-spec + A3 tests"`
- `design/engine-evolution-roadmap.md` 里程碑状态行补 `M1=not started（试点未启动；M1-BACKFLOW=...）`。
- `.codebuddy/.../TOOLING-TODO.md`：A1–A3 收口后关闭 #86；A6 递归化另登记 #87。

### 3.6 `.codex` 同步

- 同步 `state-apply.py`、`validate-node-spec.py`、`node-spec/03/step-2-output.yaml`、`run-state-tests.py`。
- 记录每个文件 SHA256 到 result 文档；两侧必须逐字节一致。

## 4. ④ 方案准确性自评（薄弱点 / 不确定项）

- `write_guard` 只守控制面，不是项目根全量；T6b/T6c 属 `--slow`，本批不验收，契约需注明。
- fast 仍可能执行 6 个白名单脚本；控制面守卫能发现越界写，但项目根其他目录不在运行时扫描面。
- 只配 03 一个节点，不迁移任何存量 state。
- A6 仍浅比较；本批用双跑 state 回归 + 双向 SHA256 兜底。#87 仅登记，不夹带。
- 控制面含 `gate-audit.log`（实例 1.4 MB）与 80 个快照文件（1.47 MB）；每次 assert 多一次 SHA256，成本可接受。
- 并发宿主写控制面会误报；FIX-49 已规定单写侧，本批不新增并发面。
- 文本按原始字节哈希，CRLF 不影响判定。
- 引擎仓库与 `.codex` 均在沙箱写根外，实施需提权；gate 回归需沙箱外运行。
- 本批**不完成 M1 试点**，台账不得把 M1 记 done。

## 5. 验收判据

| # | 命令 | 期望 |
|:--:|:--|:--|
| 1 | `python scripts/run-state-tests.py`（引擎） | 83/83 PASS |
| 2 | `python scripts/validate-node-spec.py`（引擎） | rc=0，03 节点 OK |
| 3 | `python scripts/audit-engine.py --src d:\sj-skills\iteration-workflow-engine` | ERR 0 / WARN ≤75 / A6 一致 |
| 4 | `python scripts/validate-template-coverage.py --skill-dir <skill>` | ERR:0 |
| 5 | `node scripts/run-gate-tests.mjs --ide codex` | 127/127（沙箱外） |
| 6 | `.codex` 侧同跑 1/2 | 与引擎一致 |
| 7 | 目标文件两侧 SHA256 | 全一致 |
| 8 | `resume --assert --json` 前后 | state/ACTIVE/gate-audit.log 哈希不变，`write_guard.violations=[]` |

## 6. 回滚

1. 快照：`runtime/snapshots/2026-12-03-m1-backflow/before/`（含 MANIFEST.sha256）。
2. 还原：按 MANIFEST 逐文件 `Copy-Item` 回相对路径。
3. 代码回滚：`git revert <第二笔提交>`；第一笔定义层可保留（node-spec 为惰性数据）。
4. 回滚后重跑 state 回归与 A6。

## 7. 执行顺序

A1 代码移植（0.5–1 人日）→ A2 校验器 + node-spec（0.5）→ A3 回归（0.5–1）→ 收口（0.5）。合计约 2–3 人日。

## 8. 实施补记（2026-12-03）

- 实例侧已有 03 判据（hash 18930f0e），以实例版为 SSOT 入库。
- 为消除 A1 孤儿告警，engine/flow/phase-steps.md 增一行 alidate-node-spec.py 引用。
- 引擎侧 state 回归 82/83：T20c 因引擎仓库本身是 git 仓库而失败；.codex 非 git 侧 83/83。
- M1 试点已于 2026-12-03 完成 3/3（见 `design/m1-evidence/`）；本批只做回流，不重跑试点。
