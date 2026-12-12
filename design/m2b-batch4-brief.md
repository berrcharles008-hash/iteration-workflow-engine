# M2b 批次 4 任务书 · 最小 headless driver（草案 · 待批准）

> 状态：**草案 · 待用户批准**（P2：批准前不动 4.1–4.5 代码；仅 P0 spike 已按任务要求先行实测）
> 区段：`04→05`（单区段，沿用 Q1=A）｜样本：**D-1=①** —— 先按 06/07 收口 `2026-12-08-004`，再新开一个 04 期迭代当首跑样本
> 上游：`design/m2b-full-scope-decision-2026-12-11.md`（Q1–Q6）· `design/m2b-batch-tracker.md` 批次 4 · `design/engine-evolution-roadmap.md` §5 M2b
> 路径基准：相对引擎仓库 `D:\sj-skills\iteration-workflow-engine`；`{0003}` = `E:\SJYL\三佳工程\master-pre\branches\dev\0003专病中心管理系统`；`{IDE}` = `.codebuddy`
> 预算：**P50 9.0 / P80 12.0 人日**；批准上限 12、硬止损 16（不变）

## 结论摘要

- **P0 spike = 可行**：`runner.js` 非交互 spawn 子 Agent **6/6 成功**（两轮 3 连跑），单次墙钟 13.3–18.2 s，输出 100% 符合契约；
  负向对照（`--timeout-sec 2`）正确分类 `timeout` ⇒ 超时与失败分类不是死代码。**D-3 证伪条件未触发，批次 4 继续**。
- **关键发现（改变实施口径）**：本机**无** `@tencent-ai/codebuddy-code` CLI（`where codebuddy` 为空），qqbot 配置里的
  `codebuddy -p` 在本机不可执行 ⇒ worker 改用 **D-4=① `claude -p`**，且必须 spawn 包内原生 `bin/claude.exe`（`.cmd` 不被 spawn 解析）。
- **范围不变**：4.1 骨架 / 4.2 人审点 STOP / 4.3 独立 judge / 4.4 `resume --from` / 4.5 无人值守验证；**不碰 06 自动化、不碰 01→03**。
- **R-control 守住**：driver 不直接改 `state.yaml`/`ACTIVE`，一切状态回写只经既有 `scripts/state-apply.py`；driver 只读断言 + 编排。
- **窗口分离（P3）**：开发窗改完代码 → 双套回归全绿 → **冻结 HEAD** → 验证窗零引擎改动 → 跑 1 次 `04→05`。
  Gate 4 的教训（窗口内修 `SLOW_CMD_PREFIX` ⇒ `engine_patch=true`）在本批必须复现不了。
- **新增风险（spike 实测暴露）**：worker 单次成本约 **$0.066**（读 pack 级别任务），真实业务节点成本未测 ⇒ 成本列为风险 R-7，不计入人日预算。

## 0. 一句话

批次 4 只回答一个问题：把「人驱动 + 断言编排」升级为「**调度器驱动 + 断言编排**」——
让 `04→05` 里除 `04/step-1-6` 人审点之外的节点，由 driver 自动 spawn worker 做完、断言、回写、checkpoint、推进下一个节点，
中断后可从任意 node 续跑，且验证窗内引擎零改动。

## 1. 前置决策留痕（2026-12-11，已拍板）

| # | 议题 | 决定 | 依据 / 影响 |
|:--:|:--|:--|:--|
| D-1 | 验证样本来源 | **① 先收口 004 再新开 04 迭代** | 004 现仅 01–05 文档、停在 05，无可跑的 `04→05`；收口成本业务侧 1.0–1.5 人日，**单列不计工程预算**（§4.3 口径） |
| D-2 | 开闸 | **① 不开闸，按实测推进** | 探针实测：写引擎仓库与 `{0003}/.codebuddy/` 均未被拦（探针已删、`git status` 干净）；一旦被拦即停并请用户手建 `.gate-bypass`（ttl 480） |
| D-3 | spike 证伪后的处置 | 沿用 roadmap：取消批次 4，M2b 结论降级「人机协作 + 断言编排」，**不改范围** | 本轮未触发 |
| D-4 | worker CLI | **① `claude -p`（spawn `bin/claude.exe`）** | codebuddy CLI 缺失；`claude 2.1.341` 已验证 `-p --output-format json` 稳定；`codex 0.174.0` 留作备选 |

## 2. P0 spike 结论（已完成，0.5 人日包内）

### 2.1 落地物

| 项 | 路径 | 说明 |
|:--|:--|:--|
| spike 脚本 | `tools/gate/g4-spike/spike.js` | 经 `runner.registerAndSpawn` spawn worker；含 per-run 超时树杀 + 6 类失败分类 + 契约校验 |
| 输入 pack | `tools/gate/g4-spike/pack.json` | 最小 pack：3 条断言 + rubric + 输出契约 |
| 正向证据 | `tools/gate/g4-spike/out/spike-result.json` | 3 连跑，`class_histogram={"ok":3}` |
| 负向对照 | `tools/gate/g4-spike/out/spike-result-timeout-control.json` | `--timeout-sec 2` ⇒ `class=timeout`，2308 ms 被杀 |
| hub 配置 | `tools/session-hub/hub.config.json` | **`.gitignore` 已忽略**（per-instance 配置），仅登记 1 个 demo 项目根 |

### 2.2 实测数据（墙钟，非人日）

| 轮次 | 次数 | 时长 | 分类 | 单次成本 |
|:--|:--:|:--|:--|:--|
| 试跑 | 1 | 47.6 s | ok | — |
| 正向 1 | 3 | 42.1 / 15.8 / 19.6 s | ok ×3 | — |
| 负向对照 | 1 | 2.3 s（超时杀） | timeout | — |
| 正向 2 | 3 | 18.2 / 13.3 / 14.6 s | ok ×3 | $0.066 / $0.067 / $0.066 |

> 合计 **6/6 ok**（两轮正向）、1/1 负向分类正确。冷启动首次偏慢（42–48 s），热态 13–20 s。
> `measured` 仅计脚本执行 ≈ **0.05 h**；spike 的设计与文档未单独计时，不补 0（§0.2 第 5 条口径）。

### 2.3 失败分类（已实现，逐类可复现）

`timeout` / `killed` / `exit-nonzero` / `no-result-envelope` / `no-json-in-answer` / `schema-mismatch` / `spawn-error`；
`ok` 需同时满足 rc=0 + 日志内有 result 信封 + 答案可解析 + 契约校验通过（`node_id` / `verdict` / `checks` 长度与类型）。

### 2.4 能力边界（写进 driver 前置认知）

| 结论 | 证据 |
|:--|:--|
| `runner.js` 是**工具无关**的 spawn 封装，只要给 exe 就能非交互跑 | `runner.js:175` `spawn(cmd[0], cmd.slice(1))`，无 shell |
| Windows 下 `.cmd` 不被 spawn 解析 ⇒ 必须拿原生 exe | `where claude` 返回 `.cmd`，实际改 spawn `node_modules/@anthropic-ai/claude-code/bin/claude.exe` |
| runner 的 stdout 一律落日志文件，**不回传父进程** | `stdio:['pipe', logFd, logFd]`；故 driver 必须读 `entry.logPath` 解析结果 |
| runner 需要 `hub.config.json` 的 `projects[]` 才能解析项目根 | `registerAndSpawn` 缺配置直接抛错（无目录推导） |
| claude 会混入非 JSON 噪声行（如 `[claude-code:unrecognized_model]`） | 解析必须逐行试 JSON、取最后一个带 `result` 的信封 |

## 3. 目标与非目标

### 3.1 目标

| # | 目标 | 落点 |
|:--:|:--|:--|
| 1 | `resume → pack → worker → assert → step-complete → checkpoint → next` 闭环 | `tools/gate/g4/g4-driver.py`（新） |
| 2 | 事件模型：`node_start` / `node_assert` / `node_done` / `stop` / `step_complete` / `checkpoint` / `segment_complete` | `<run-root>/runs/<run-id>/events.jsonl` |
| 3 | `04/step-1-6`（scheduled_gate）自动 STOP + 22 字段审批摘要 | `approval-summary.json`（附录 A6 契约） |
| 4 | 独立 judge：独立进程、只收 pack/rubric、输出 JSON | `tools/gate/g4/judge.py`（或 driver 子命令 `--judge`） |
| 5 | `resume --from <phase>/<step>` 断点续跑 | 读 `events.jsonl` + checkpoint manifest 复原 |

### 3.2 非目标（明确不做）

| # | 不做 | 理由 |
|:--:|:--|:--|
| N-1 | 06 上线执行自动化 | 已定不做（roadmap §7）；业务风险不匹配 |
| N-2 | 01→03 纳入区段 | Q1=A 已排除；4 个用户确认点在区段内部 |
| N-3 | driver 直接写 `state.yaml` / `ACTIVE` | 破 R-control；一律经 `state-apply.py` |
| N-4 | 把条件通过（`conditionally-go`）当 clean | Q2 已定：不计入毕业 |
| N-5 | 补 node-spec / 补 clean 样本 | Q5 已定：区段内 21/21，区段外不补 |

## 4. WBS 双行制（estimated 人日 / measured 墙钟 h，禁相加）

| WBS | 内容 | P50 | P80 | measured | 依据 |
|:--|:--|:--:|:--:|:--|:--|
| P0 | 可行性 spike（runner.js 非交互 spawn worker） | 0.5 | 0.5 | **0.05 h**（仅脚本执行；设计未单列） | 本轮实测：6/6 ok + 超时对照 |
| W-1 | driver 骨架 4.1：resume → pack → worker → assert → step-complete → checkpoint → next + 事件模型 | 3.0 | 4.0 | 未实测 | `g1-driver.py` 断言层已有；新增 worker spawn / 事件 / 状态回写 |
| W-2 | 人审点 STOP 4.2 + 审批摘要（A6 22 字段） | 1.5 | 2.0 | 未实测 | Gate 4 曾落 `approval-summary.json`，本次补 STOP 判定 |
| W-3 | 独立 judge 4.3（独立 spawn，只收 pack/rubric） | 1.5 | 2.0 | 未实测 | 无既有实现；spike 已证明 spawn+JSON 可行（复用通道） |
| W-4 | `resume --from` 4.4 | 1.5 | 2.0 | 未实测 | `checkpoint.py` 1.00（Gate 2）+ restore 接线 0.50 |
| W-5 | 回归 + 1 次 `04→05` 无人值守首跑 + 收口文档 4.5 | 1.5 | 2.0 | 未实测 | Gate 4 WBS6 0.70（回归 + 三跑 + 文档） |
| **小计** | 批次 4 | **9.5** | **12.5** | — | 含 P0 0.5；不含 W-6/W-7（Q2/Q5 已判不启动） |

> **预算核对**：小计 P50 9.5 ≤ 批准上限 12；P80 12.5 ≤ 硬止损 16。P80/P50 = 1.32 ≤ 1.6。
> **禁**：`measured` 与人日相加或换算；未实测一律写「未实测」，不补 0。
> 业务侧成本（收口 004 + 新开样本）单列：**1.0–1.5 人日**，不计入本表。

## 5. AC 4.1–4.5（逐条可复现证据）

| AC | 完成判据 | 证据物 | 验证方式 |
|:--|:--|:--|:--|
| 4.1 | 单区段自动推进：`resume` 起跑后无需人工点击，连续推进至下一 STOP 或区段结束 | `events.jsonl` + `driver-summary.json` | 跑一次 04 期迭代（可先夹具），节点按序 `node_done`，无人工干预 |
| 4.2 | `04/step-1-6` 自动 STOP，摘要 22 字段齐全 | `approval-summary.json` + `.md` | `check-evidence.py` 逐键断言；`/decided_at` 缺 ⇒ 不得判过 |
| 4.3 | judge 独立 spawn，输入仅 pack/rubric，输出 JSON 可校验 | `judge-<node>.json` + spawn 记录 | 断言 judge 进程未读 state（入参清单 + cwd 隔离），与 producer 不同会话 |
| 4.4 | 中断后 `resume --from` 从任意 node 续跑成功 | 续跑日志（`attempt=2`） | 手动中断（kill）后 `--from 05/step-3-execute` 续跑，前序节点不重跑 |
| 4.5 | 1 次 `04→05`，人工介入仅 `scheduled_gate` | `segment-runs.csv` 新行 + `interventions.csv` | 新行 `result=pass`；介入类型枚举仅 `scheduled_gate` |

## 6. 红线（任一命中即停）

| # | 红线 | 检查点 |
|:--:|:--|:--|
| R-1 | driver 不得直接写 `state.yaml` / `ACTIVE` | 代码审查 + `git diff` 不得出现直接 yaml 写 |
| R-2 | Agent 不自建 / 不自删 `.gate-bypass` | 全批次零 bypass 文件 |
| R-3 | 不改 `{0003}` 业务代码 | `git`/`svn status` 只含引擎侧与迭代文档 |
| R-4 | 不回写 Gate 3 / Gate 4 的 `engine_patch` | `segment-runs.csv` 历史 5 行不动 |
| R-5 | `estimated` 与 `measured` 不混算 | 台账/结果文档逐列核对 |
| R-6 | 验证窗内零引擎改动 | 冻结 HEAD 与验证前 HEAD 一致 |

## 7. STOP 与回滚点

| 编号 | 触发条件 | 动作 |
|:--|:--|:--|
| STOP-1 | spike 证伪（已排除）或任一 AC 需放宽 R-control 才能过 | 取消批次 4，结论降级，范围不变 |
| STOP-2 | `04/step-1-6` 人审点 | 产出审批摘要后**暂停等用户**（`scheduled_gate`，不计入介入上限） |
| STOP-3 | P50 超 12 人日仍未打通 4.1，或 P80 逼近 16 | 停止实施，出结果文档说明缺口 |
| STOP-4 | 回归出现无法归因的红 | 停止并隔离，不得以「既有红」草率归因 |
| RP-0 | 开发窗结束、验证窗开始前 | 记录冻结 HEAD；验证窗内任何引擎改动 ⇒ 记 `engine_patch=true` 并说明 |
| RP-1 | 4.1 首次跑动样本前 | `runtime/snapshots/<日期>-m2b-b4-pre/` + 样本 state 备份 |

## 8. 窗口分离（P3，硬约束）

| 窗 | 允许 | 禁止 |
|:--|:--|:--|
| 开发窗 | 改 `tools/gate/g4/**`、`engine/flow/**`（事件模型）、`scripts/**`（如需）、`design/**` | 跑验证样本 |
| 冻结点 | 回归四套全绿后记录 HEAD（`git rev-parse HEAD`） | — |
| 验证窗 | 只跑 `04→05`、只落证据 | **任何引擎/工具改动**（含白名单、正则、报告格式） |

> 若验证窗内确实必须改（如慢命令白名单漏登记），**如实记 `engine_patch=true`、`current_streak` 归零**，
> 不得改历史行、不得把 conditionally-go 写成 clean。

## 9. 执行序列

| 步 | 内容 | 产出 |
|:--:|:--|:--|
| S0 | 收口 `2026-12-08-004`（06/07 文档 + `phase-advance`）并新开 04 期样本迭代 | 样本 state 就绪 |
| S1 | P0 spike（**已完成**） | 本文件 §2 |
| S2 | 4.1 driver 骨架 + 事件模型 | `g4-driver.py` + `events.jsonl` |
| S3 | 4.2 STOP + 审批摘要 | `approval-summary.json` |
| S4 | 4.3 独立 judge | `judge-*.json` |
| S5 | 4.4 `resume --from` | 续跑日志 |
| S6 | 回归：`run-gate-tests.mjs` ×2（CodeBuddy + Codex hook）/ `run-state-tests.py`（引擎 + 实例）/ `validate-node-spec.py` / `audit-engine.py --src`（A6=0） | 全绿 + 冻结 HEAD |
| S7 | 4.5 验证窗：1 次 `04→05` | `segment-runs.csv` 新行 |
| S8 | 收口：结果文档 + 台账 + roadmap §5 + 变更记录，`git diff` 摘要经用户确认后提交 | 提交 |

## 10. 风险与预案

| # | 风险 | 预案 |
|:--:|:--|:--|
| R-7 | worker 成本未估（spike 单次 $0.066 仅读 pack；真实节点远高） | 结果文档单列成本观察，不并入人日；超预期则缩小 4.5 样本节点数 |
| R-8 | claude 冷启动 40 s+ 致超时误判 | 单 worker 超时默认 180 s（实测最慢 47.6 s，余量 3.8 倍） |
| R-9 | 同上下文污染（judge 与 producer 同会话） | judge 独立进程 + 入参白名单 + cwd 隔离，禁读 state 与 04 文档 |
| R-10 | runner 日志无回传，解析依赖日志格式 | 已有 `parseClaudeLog` + 7 类失败分类；格式变动落 `no-result-envelope` 可定位 |
| R-11 | 004 收口引入业务侧延误 | 收口单独排期；若延误则批次 4 停在 4.4，4.5 顺延（AC 4.5 另行结案） |

## 11. 证据索引

| 物 | 路径 |
|:--|:--|
| spike 脚本 / pack | `tools/gate/g4-spike/spike.js`、`tools/gate/g4-spike/pack.json` |
| spike 正向证据 | `tools/gate/g4-spike/out/spike-result.json` |
| spike 负向对照 | `tools/gate/g4-spike/out/spike-result-timeout-control.json` |
| runner 会话与原始日志 | `tools/session-hub/sessions/*.json`、`tools/session-hub/logs/*.log`（均 gitignore） |

## 12. 变更记录

| 日期 | 变更 |
|:--|:--|
| 2026-12-11 | 建文件：P0 spike 结论（6/6 可行）+ D-1/D-2/D-4 留痕 + WBS 双行制 + AC 4.1–4.5 + 红线/STOP/窗口分离；状态=草案待批准 |
