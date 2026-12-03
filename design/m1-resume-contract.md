# M1 接口契约：`resume --assert --pack`

> 状态：**契约稿 v3（试点范围修订，未实施；实施须按 `evolution-safety.md` 四件套另开迭代）**
> 建立：2026-12-02｜上游：`engine-evolution-roadmap.md` §5 M1
> 范围：`node-spec` 与 `phase_steps[]` 引用 schema + 断言表达式 + `resume` 扩展命令 + context pack
> 试点范围：**只做 03 技术方案 1 个节点**；机制可复用于其他节点，但本轮不要求全量
> 不涉及：`step-complete` 硬门禁（M2）、跨迭代回放（M3）

## 0. 一句话

把「下一步做什么、做没做完」从 Agent 推断，改为**脚本求值**；默认只读控制面、不阻断、不写 state。

**只读口径（v3）**：`resume --assert` 默认 `fast`，承诺 **R-control**（不写 state / ACTIVE / snapshots / 锁 / events / `gate-audit.log`）；`--slow` 显式开启 `cmd_zero`，只承诺 **R-state**（控制面零写入，允许登记写根内的构建产物变化）。

---

## 1. 设计约束（不可违反）

| # | 约束 | 理由 |
|:--:|:--|:--|
| C1 | **不新建命令**，只扩展既有 `resume`（`state-protocol.md` §9.6） | 避免命令表膨胀；`resume` 已是唯一推演入口 |
| C2 | `exit_criteria` 在 M1 **只读求值，不参与阶段推进判定** | 一次性改硬门禁会让全流程卡死；渐进是 M1/M2 分界 |
| C3 | `resume --assert` 默认承诺 **R-control**：不建锁、不备份、不写 state / ACTIVE / snapshots / events / `gate-audit.log`；`--slow` 降为 **R-state**，仅允许白名单命令写构建产物 | §9.7 硬约束；作用域必须与 T6 严格一致 |
| C4 | 向后兼容：旧 state 无 `node_spec_ref` 时输出 `unconfigured`，**不得**混同 `skipped` | 存量 60+ state 文件不能批量改；两种状态必须可分 |
| C5 | 检查器白名单化，禁止任意 shell | `cmd_zero` 只允许登记过的命令 |
| C6 | 判据定义**单点存放**于 `engine/flow/node-spec/<phase>/<step-id>.yaml`；state 只存 `node_spec_ref` + `node_spec_hash` | 避免 `phase-steps.md` 与 state 双真相、旧副本失效 |
| C7 | 断言分 `fast` / `slow` 两层；`fast` 默认执行，`slow` 仅 `--slow` 显式执行 | 保持 `resume` 轻量只读定位，构建副作用不默认发生 |

---

## 2. 判据存放与 schema（v3 修订）

### 2.1 单点存放（解决双真相）

| 载体 | 角色 | 允许存放 |
|:--|:--|:--|
| `engine/flow/node-spec/<phase>/<step-id>.yaml` | **机器可读判据唯一源** | `artifact` / `version` / `exit_criteria` / `pack_inputs` |
| `engine/flow/phase-steps.md` | **人读步骤清单唯一源** | 步骤名称、强制、触发条件、node-spec 链接；**不复制判据正文** |
| `state.yaml` `phase_steps[]` | 运行时快照 | `status` / `mandatory` / `node_spec_ref` / `node_spec_hash`；**不存判据正文** |

> 三者职责互斥。`phase-steps.md` 原「所有阶段步骤清单的唯一真相源」表述仅覆盖步骤清单，不覆盖判据定义。

### 2.2 `node-spec` 示例

```yaml
# engine/flow/node-spec/01/step-3-output.yaml
step_id: step-3-output
version: 1
artifact: docs/iterations/{iteration_id}/01-需求分析与设计/01-需求记录.md
exit_criteria:
  - id: ec-file
    desc: 产物存在
    check: file_exists
    args:
      path: "{artifact}"
  - id: ec-lint
    desc: 版式自检通过
    check: cmd_zero
    tier: fast
    args:
      cmd: "python {engine}/scripts/doc_lint.py {artifact}"
      timeout_s: 60
  - id: ec-anchor
    desc: 必需章节齐全
    check: has_headings
    args:
      path: "{artifact}"
      headings: ["## 一、", "## 二、", "## 三、"]
      mode: all
pack_inputs:
  - path: "docs/requirements/待排期需求登记.md"
    anchor: "系统支撑-25"
    max_lines: 40
```

### 2.3 `phase_steps[]` 扩展

```yaml
phase_steps:
  - id: step-3-output
    name: 生成01-需求记录.md
    status: pending
    mandatory: true
    node_spec_ref: "01/step-3-output"
    node_spec_hash: "a3f9c1d2"   # sha256(node-spec 规范化内容)[0:8]
```

**`node-spec` 字段约束**

| 字段 | 必填 | 说明 |
|:--|:--:|:--|
| `step_id` | ✅ | 必须与文件名一致，并与该 phase 的 canonical 步骤行一致 |
| `version` | ✅ | 定义版本；变更判据必须递增 |
| `artifact` | — | 产物路径，供 `{artifact}` 占位符 |
| `exit_criteria[]` | — | 断言列表；缺省 = 无判据 |
| `exit_criteria[].id` | ✅ | 断言 id，本 step 内唯一 |
| `exit_criteria[].desc` | ✅ | 人读描述（输出到 `--assert` 报告） |
| `exit_criteria[].check` | ✅ | 必须命中 §3 白名单 |
| `exit_criteria[].tier` | — | 缺省按 §3：结构检查 `fast`，`cmd_zero` `slow`；显式值优先 |
| `exit_criteria[].args` | ✅ | 检查器参数；同 `check` 的 schema |
| `exit_criteria[].mode` | — | `all`（默认）/ `any`，仅对返回集合的检查器生效 |
| `exit_criteria[].blocking` | — | M1 **一律按 `false`**；M2 才启用 |
| `pack_inputs[]` | — | 上下文包输入；缺省时 `--pack` 退化输出 |

**`phase_steps[]` 字段约束**

| 字段 | 必填 | 说明 |
|:--|:--:|:--|
| `node_spec_ref` | — | `<phase>/<step-id>`；缺省 = 旧 state；允许 `phase_steps[].id` 带运行时后缀（如 `step-3-output-02`），查找以 ref 为准 |
| `node_spec_hash` | — | 与 `node_spec_ref` 同时存在；`canonical = json.dumps(spec, sort_keys=True, ensure_ascii=False, separators=(",",":"))`，`hash = sha256(canonical)[0:8]`；注释、空白、键序不影响 |

**运行时 ID 规则**：同一 canonical `step_id` 被复制到不同 phase 时，`phase_steps[].id = "<step_id>-<phase>"`（如 `step-3-output-02`），`node_spec_ref` 仍为 `<phase>/<step_id>`。`step-complete` / `step-skip` 必须用 `--ref <phase>/<step-id>` 定位；旧 state 才允许 `--id`，裸 id 命中多条时直接报错。

### 2.4 状态与兼容（区分未配置 / 跳过 / 未运行 / 失效 / 缺失）

**node 级状态 `node_spec.status`**

| 状态 | 含义 | 触发条件 | M1 行为 |
|:--|:--|:--|:--|
| `unconfigured` | 从未配置判据 | 无 `node_spec_ref` | 报告「未配置」，不报错；不计入判据覆盖率 |
| `configured` | 配置有效 | ref 存在且 hash 匹配 | 正常求值每条 criterion |
| `stale` | 定义已变更 | ref 存在但 hash 不匹配 | 用**当前** node-spec 求值，标 `definition_source: current`，附 `stale` 警告；**M1 不回写 state** |
| `missing` | 定义文件不存在或不可读 | ref 存在但文件缺失 / 解析失败 / 无权限 | 报告 `missing` + 路径；不 crash，不计入覆盖率 |

**criterion 级结果 `criterion.result`**

| 结果 | 含义 | 触发条件 |
|:--|:--|:--|
| `pass` | 断言通过 | 检查器返回 true |
| `fail` | 断言失败 | 检查器返回 false |
| `skipped` | 配置存在但前置缺失 | `{artifact}` 缺省、命令不在白名单、文件不可读 |
| `not_run` | 本层未启用，未求值 | `tier=slow` 但未带 `--slow` |

> node 状态与 criterion 结果不在同一层，不互斥；`unconfigured` / `stale` / `missing` 绝不混入 criterion 的 `skipped`。

**变更与重算规则**

- 判据变更必须递增 `version`，hash 随之变化；旧 state 不批量迁移。
- M1 只报告 `stale`，不重钉 hash；重钉必须走显式 `node-spec-pin`（M2 提供），不得在下一次任意写入时静默更新。
- 历史 state 的 `stale` 重算口径 = 当前 node-spec + 历史产物路径；报告须同时给出旧 hash 与新 hash。

**占位符**（仅这两个，不做通用模板引擎）

| 占位符 | 展开为 |
|:--|:--|
| `{artifact}` | 当前 node-spec 的 `artifact`；缺省则相关 criterion 判 `skipped` |
| `{engine}` | 引擎根目录（`resolve_side()` 解析结果） |

---

## 3. 检查器白名单（M1 只做 5 个）

| `check` | 语义 | `args` | 返回 |
|:--|:--|:--|:--|
| `file_exists` | 文件存在且非空 | `path` | bool |
| `has_headings` | 文档含指定标题 | `path` · `headings[]` · `mode` | bool |
| `cmd_zero` | 命令退出码 0（白名单命令） | `cmd` · `timeout_s` | bool + 输出末 5 行 |
| `yaml_field` | state 字段满足条件 | `path` · `key` · `equals?` | bool |
| `json_has` | JSON 含指定指针 | `path` · `pointer` | bool |

**分层规则**

| `check` | 默认 tier | 说明 |
|:--|:--|:--|
| `file_exists` / `has_headings` / `yaml_field` / `json_has` | `fast` | 不启动子进程，属于 R-control |
| `cmd_zero` | `slow` | 默认不执行；`--slow` 才执行，属于 R-state |
| `cmd_zero` + 显式 `tier: fast` | `fast` | 仅允许只读脚本（`doc_lint.py` / `validate-state.py` / `validate-artifacts.py` / 下列 3 个精确命名的 check 脚本） |

**`cmd_zero` 命令白名单**（硬编码，不可配置）：

```
python {engine}/scripts/doc_lint.py
python {engine}/scripts/validate-state.py
python {engine}/scripts/validate-artifacts.py
python {engine}/scripts/check-03-page-tables.py
python {engine}/scripts/check-05-render-list.py
python {engine}/scripts/check-s1-anchors.py
msbuild（仅消费本地 .sln，不引网络）
npm run build
npm run test
```

**写根登记（硬编码）**：白名单条目必须同时登记 `cwd` 与 `write_roots`，未登记即拒绝执行。禁止使用 `check-*.py` 一类通配符。

| 命令 | `argv` 约束 | `cwd` | `write_roots` | tier |
|:--|:--|:--|:--|:--|
| `python {engine}/scripts/doc_lint.py` | 脚本路径 + 一个产物路径 | `{engine}` | 无 | fast |
| `python {engine}/scripts/validate-state.py` | 脚本路径 + 一个 state 路径 | `{engine}` | 无 | fast |
| `python {engine}/scripts/validate-artifacts.py` | 脚本路径 + 一个产物路径 | `{engine}` | 无 | fast |
| `python {engine}/scripts/check-03-page-tables.py` | 脚本路径 + 一个产物路径 | `{engine}` | 无 | fast |
| `python {engine}/scripts/check-05-render-list.py` | 脚本路径 + 一个产物路径 | `{engine}` | 无 | fast |
| `python {engine}/scripts/check-s1-anchors.py` | 脚本路径 + 一个产物路径 | `{engine}` | 无 | fast |
| `msbuild` | `msbuild <sln> /t:Build /p:Configuration=<Debug\|Release>`；禁 `/t:Clean` 与任意 `/p:` | `{sln_dir}` | `{sln_dir}/obj/` · `{sln_dir}/bin/` | slow |
| `npm run build` | 精确 `npm run build`，无附加参数 | `{frontend}` | `{frontend}/node_modules/.cache/` · `{frontend}/dist/` · `{frontend}/temp/` | slow |
| `npm run test` | 精确 `npm run test`，无附加参数 | `{frontend}` | `{frontend}/node_modules/.cache/` · `{frontend}/coverage/` · `{frontend}/temp/` | slow |

**写保护（write guard）**：`--slow` 执行前记录项目根下除 `write_roots` 外全部路径的 mtime + size；执行后复核。任何越界变化记 `write_guard_violation`，该条判 `fail`，证据列出变化路径；M1 不中断后续断言，但全部 `write_guard_violation` 必须出现在摘要。作用域 `scope=project-root`；项目根外缓存不承诺。所有 Python 命令统一注入 `PYTHONDONTWRITEBYTECODE=1`，`__pycache__` 若出现按越界处理。

**审计口径（v3 修订）**：`--assert` 调用 `cmd_zero` 时，证据只写入输出（`evidence` / JSON），**不追加 `gate-audit.log`**。需要持久审计时由 M2 driver 记录，避免只读命令写审计文件。

**明确不做**（记录理由，防止后续被要求加）

| 不做 | 理由 |
|:--|:--|
| 正则内容匹配 | 易碎，改一句话就红；改用 `has_headings` 这类结构判据 |
| 任意 shell | 安全面失控 |
| 网络请求 | 引入不确定性，破坏只读可重放 |
| LLM 判定 | M1 必须是确定性的；LLM-judge 属 M2 软断言 |

---

## 4. `resume --assert` 输出契约

```bash
python {engine}/scripts/state-apply.py resume --assert [--slow] [--json]
```

**人读输出**

```
ITERATION  2026-12-02-002-采集断流恢复
STATUS     in_progress   PHASE 04
SCOPE      R-state (fast+slow)       # 示例为 --slow；默认 R-control (fast)

NEXT       step-4-impl  实现采集断流恢复（必须）
           NODE_SPEC 04/step-4-impl v1 · configured · hash a3f9c1d2

CRITERIA   本 node 4 条 · 过 2 · 未过 1 · 跳过 1 · 未运行 0
  ✅ ec-file     产物存在        fast  docs/iterations/.../04-开发任务清单.md
  ✅ ec-lint     版式自检通过    fast  rc=0
  ❌ ec-compile  编译通过        slow  rc=1  | error CS0246: 未能找到类型 Foo
  ⚠ ec-anchor   章节齐全        fast  skipped: {artifact} 缺省
WRITE_GUARD 无越界写入

BLOCKERS   0
EVENTS     最近 3 条（略）
```

**JSON 输出**（`--json`）

```json
{
  "iteration_id": "2026-12-02-002-采集断流恢复",
  "iteration_status": "in_progress",
  "current_phase": "04",
  "assert_scope": "R-state",
  "assert_tiers": ["fast", "slow"],
  "next": {
    "step_id": "step-4-impl",
    "name": "实现采集断流恢复",
    "mandatory": true,
    "node_spec": {
      "ref": "04/step-4-impl",
      "hash": "a3f9c1d2",
      "status": "configured",
      "version": 1,
      "definition_source": "pinned"
    },
    "criteria_summary": { "total": 4, "pass": 2, "fail": 1, "skipped": 1, "not_run": 0 },
    "write_guard": { "violations": [], "scanned": true },
    "exit_criteria": [
      { "id": "ec-compile", "desc": "编译通过", "check": "cmd_zero", "tier": "slow", "result": "fail",
        "evidence": "rc=1 | error CS0246: 未能找到类型 Foo" }
    ]
  },
  "blockers": [],
  "recent_events": []
}
```

**状态口径**

- `node_spec.status ∈ {unconfigured, configured, stale, missing}`；`stale` 时 `definition_source = current`，并附 `pinned_hash` / `current_hash`；`missing` 附 `ref` 与失败原因。
- `criteria_summary.skipped` 只统计「已配置但前置缺失」；`unconfigured` / `stale` / `missing` 是 node 状态，不混入 criterion 计数。
- `--assert` 不带 `--slow` 时，`tier=slow` 的 criterion 输出 `not_run: 需 --slow`，不执行子进程。
- `write_guard.violations` 非空时，每项附 `path` / `change`；该次 `--assert` 视为 `R-state` 失败证据。

**退出码**：始终 `0`（M1 只报告）。断言失败靠 `criteria_summary.fail > 0` 判断。M2 引入 `--strict` 后才返回非零。

---

## 5. `resume --pack` 上下文包契约

```bash
python {engine}/scripts/state-apply.py resume --pack [--max-lines 500] [--json]
```

**输出结构**

```
PACK a3f9c1d2   01/step-3-output   生成 01-需求记录.md（必须）
  TASK    生成 01-需求记录.md，按 phase-01-需求记录.md 模板
  INPUT   ① docs/requirements/待排期需求登记.md §系统支撑-25 [L12-48]
          ② docs/knowledge-base/L1-overview.md           [L1-40]
  TEMPLATE engine/templates/phase-01-需求记录.md
  CRITERIA ec-file / ec-lint / ec-anchor
  PRECEDENT docs/iterations/2026-11-24-002/01-需求分析与设计/01-需求记录.md（摘要 3 行）
  DENY     全文读取、跨阶段预读（context-discipline）
  BUDGET   已分配 288 / 500 行
```

**确定性约束**

| # | 约束 |
|:--:|:--|
| P1 | 输入清单**只由 node 定义 + 段落锚点**决定，不由 LLM 选择 |
| P2 | `hash = sha256(canonical_json(所有 segment 按序))[0:8]`；canonical 规则同 §2.3；同 hash 必得同 pack |
| P3 | 超预算时按优先级（TASK > CRITERIA > TEMPLATE > INPUT > PRECEDENT）截断，**显式标 `[truncated]`**，不静默丢 |
| P4 | `PRECEDENT` 只给摘要（≤3 行），不给全文 |

**输入段定义从哪来**：`pack_inputs` 与 `exit_criteria` 同在 `engine/flow/node-spec/<phase>/<step-id>.yaml`，不在 `phase_steps[]` 中复制：

```yaml
# engine/flow/node-spec/01/step-3-output.yaml（节选）
pack_inputs:
  - path: "docs/requirements/待排期需求登记.md"
    anchor: "系统支撑-25"
    max_lines: 40
  - path: "docs/knowledge-base/L1-overview.md"
    anchor: null
    max_lines: 40
```

无 `pack_inputs` ⇒ `--pack` 退化为只输出 TASK / TEMPLATE / CRITERIA / DENY（仍可用）。pack hash 同时纳入当前 `node_spec_hash`，判据变更即 pack hash 变更。

---

## 6. 与既有组件的关系（渐进策略）

| 既有组件 | M1 变化 | M2 才做 |
|:--|:--|:--|
| `resume` | 加 `--assert [--slow]` / `--pack`；**无参数行为逐字不变**；未实现的扩展参数必须显式报错，禁止静默忽略 | 加 `--strict` 返回非零 |
| `step-complete` / `step-skip` | 新 state 必须 `--ref <phase>/<step-id>`；旧 state 才允许 `--id`，裸 id 命中多条时直接报错 | 加 `--require-criteria` 硬门禁 |
| `append-steps` / 初始化 | 新写入的 step 必须同时写 `node_spec_ref` + `node_spec_hash`；旧 state 保持缺省 | 批量迁移工具 |
| `validate-state.py` | 新增 R 规则：`node_spec_ref` / `node_spec_hash` 成对与格式合法性；新增 `validate-node-spec.py` 校验定义文件 | 定义变更的迁移工具 |
| `self-heal` | 消费 `--assert` 的 fail 项作为 `attempt` 依据 | 接 L1 换策略 |
| `doc_lint.py` | 不变（被 `cmd_zero` 调用） | — |
| `SKILL.md` | 加一条：**下一步只能由 `resume` 给出**，禁止 Agent 自行推断 | 删除散文式流程控制 |

---

## 7. 验收自测（M1 毕业判据）

| # | 用例 | 期望 |
|:--:|:--|:--|
| T1 | 旧 state 无 `node_spec_ref` | `--assert` 输出 `unconfigured`，不报错；`skipped` 计数为 0 |
| T2 | 全部已执行断言通过 | `pass == total − skipped`，`fail == 0`；被 `--slow` 跳过的项不计失败 |
| T3 | 断言失败 | 退出码仍 0；`fail > 0` 且 `evidence` 非空 |
| T4 | `--pack` 同 state 连续两次 | hash 完全一致；改 node-spec 后 hash 必变 |
| T5 | `resume` 无参数 | 输出与改造前**逐字一致**（回归基线） |
| T6a | `--assert`（fast）执行前后 | 项目根内除 `write_roots` 外全部路径（含 state / `events[]` / ACTIVE / snapshots / 锁 / `gate-audit.log`）的 mtime 与 hash **均不变**（R-control） |
| T6b | `--assert --slow` 执行前后 | 项目根内除登记 `write_roots` 外全部路径**均不变**；仅写根允许变化（R-state） |
| T6c | 构造一次越出 `write_roots` 的写入 | `write_guard_violation` 被记录，证据列出路径，该条判 `fail` |
| T7 | `cmd_zero` 传入白名单外命令 | 拒绝执行，断言判 `skipped` + `reason: 非白名单命令` |
| T8 | `artifact` 缺省但配了 `{artifact}` 断言 | 判 `skipped`，不 crash |
| T9 | node-spec 变更后跑旧 state | 判 `stale`；用当前定义求值；state 不被回写 |
| T10 | 不带 `--slow` 跑含 `tier: slow` 的 node | 该条 `not_run: 需 --slow`，不启动子进程；`SCOPE=R-control` |
| T11 | `node_spec_ref` 指向不存在 / 不可读文件 | 判 `missing` + 路径，不 crash；不计入判据覆盖率 |
| T12 | 01/02 存在同名 `step-3-output`，执行 `step-complete --ref 02/step-3-output` | 只更新 02 行；`--id step-3-output` 命中多条时报错 |

> T5、T6a、T6b、T6c 是硬回归：`resume` 的只读性与写保护一旦破坏，`self-heal` 与评分链路都会误判。T6a / T6b / T6c 的覆盖范围必须与 §0 的 R-control / R-state 定义逐字一致。

---

## 8. 工作量与风险

| 项 | 行数估算 | 人日 |
|:--|:--|:--:|
| `node-spec` schema + 校验 + 3 个 node 迁移 | ~150 行 | 1.5 |
| 5 个检查器 + 白名单 + fast/slow 分层 + write guard | ~280 行 | 2.0 |
| `--assert` 渲染（人读 + JSON） | ~150 行 | 1.0 |
| `--pack` 段抽取（anchor 定位 + 预算截断 + hash） | ~180 行 | 1.5 |
| 测试 T1–T12 + 3 个真实 node 联调 | ~280 行 | 2.0–3.0 |
| 四件套 + 文档收口 | — | 1.0 |
| 合计 | **≈ 1,040 行** | **9–10 人日** |

> **≈1,040 行 / 9–10 人日**是全量机制的实现估算，不是 M1 承诺。M1 只做 03 单节点试点，按路线图 §5 M1 的 **3–5 人日**执行。

| 风险 | 对策 |
|:--|:--|
| 断言写得松（只有 `file_exists`）⇒ 又回到「Agent 声称」 | 每 step 至少一条**内容级**判据（`has_headings` 或 `cmd_zero`），只有 `file_exists` 的 step 在 `--assert` 报告里标 `⚠ weak` |
| `cmd_zero` 成逃逸口 | 白名单硬编码；`--assert` 证据只进输出，不写 `gate-audit.log`；持久审计由 M2 driver 负责 |
| pack 体积反超直接读 | `--max-lines` 硬上限 + 超预算显式标 `[truncated]` |
| `{artifact}` 路径含中文/空格 | 统一走 `pathlib`，命令拼接一律 `subprocess` 列表形式，不做字符串拼接 |
| 判据变更后旧 state 静默用新定义 | 必须输出 `stale` + 新旧 hash；重钉只走显式 `node-spec-pin`（M2），禁止任意写入时更新 |

---

## 9. 实施前置（开工必做）

1. 按 `engine/governance/evolution-safety.md` 四件套：快照 → 影响声明 → 实施 → 收口验证
2. 先跑 `scripts/run-state-tests.py`（T1~T26）取基线，改造后必须全绿
3. 落地顺序：`node-spec` 校验 → 3 个 node-spec 文件 → 检查器 + 分层 + write guard → `--assert` → `--pack` → T1–T12 → 跑 3 个真实 node 验证
4. M1 只在 `engine/flow/node-spec/03/` 配 03 技术方案 1 个 node；不向 `phase_steps[]` 内联判据，不铺 01/05，不改造七阶段
