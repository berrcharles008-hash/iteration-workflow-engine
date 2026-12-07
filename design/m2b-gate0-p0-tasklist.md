# M2b Gate 0 P0 实施任务清单（草案）

> 状态：**draft / 未实施**
> 日期：2026-12-06
> 上游：`design/m2b-gate0-brief.md`
> 范围：只覆盖 Gate 0 的四项地基（P0）；不实施 G0 driver/checkpoint，不改业务代码，不 commit、不 push。
> 路径约定：除特别注明外，路径相对引擎仓库 `D:\sj-skills\iteration-workflow-engine`。

---

## 0. 结论

P0 按以下顺序实施，每项独立验收，前一项不绿不进入下一项：

1. **P0.0 开工前复核与快照**
2. **P0.1 mandatory 唯一源补齐与冲突校验**
3. **P0.2 state 写锁释放与连续写**
4. **P0.3 `segment_complete` / interventions / activity**
5. **P0.4 8080/6337 宿主管理**
6. **P0.5 回归、审计与 P0 收口**

P0 预计 **3.2–4.6 人日**；超过 4.6 人日即停，不进入 G0。

---

## 1. P0.0 开工前复核与快照

| 项 | 动作 | 通过判据 |
|:--|:--|:--|
| 1.1 | 确认引擎仓库 `main...origin/main`、HEAD 与工作区状态 | 除两个 design 文档外无未预期改动 |
| 1.2 | 按 `engine/governance/evolution-safety.md` 做修改前快照 | `runtime/snapshots/2026-12-06-m2b-gate0-p0/before/` + `MANIFEST.sha256` |
| 1.3 | 在可写/提权环境复跑 state 回归 | `RESULT: 83 passed / 0 failed` 或不少于基线 |
| 1.4 | 复跑 gate 回归 | `127/127`，不得出现已知 shim 假红 |
| 1.5 | 复跑 audit | `ERR 0`；WARN 不超过既有基线并登记 |
| 1.6 | 复跑 template / memory / node-spec | template PASSED；memory PASS；node-spec 0 error |
| 1.7 | 记录 8080/6337 现状 | 8080 未监听；6337 系统 PID 4 可复用 |
| 1.8 | 确认 `.codex` 写入边界 | 本轮不写 `.codex`，不依赖其运行时状态 |

不通过处理：

- 任一项基线不成立：先查环境/权限，不得直接进入 P0.1。
- 需要写 `.codex` 或项目侧 runtime：立即停下问用户，不得静默写。

---

## 2. P0.1 mandatory 唯一源

### 2.1 文件级改动

| 文件 | 现值 | 改为 | 理由 |
|:--|:--|:--|:--|
| `engine/flow/complexity-scoring.md` §二 | 只登记部分步骤；未登记默认 true | 补齐 04/05 全部步骤；明确 N/A、false 和默认 true | 让唯一源可机械读取 |
| `scripts/validate-mandatory.py` | 不存在 | 新增校验器 | 冲突可判定 |
| `scripts/run-mandatory-tests.py` | 不存在 | 新增隔离测试 | 防止只改文档不验证 |
| `engine/state/state-protocol.md` §9.6 | 命令表中无 mandatory 校验 | 增加一行说明：driver 在 node 前调用校验器；不新增写命令 | 让执行入口可发现 |

### 2.2 必须补齐的 §二 行

04：

- `step-0-sql-gen` / `step-0-sql-review` / `step-0-sql-exec`：🟢 N/A；🟡/🔴 mandatory=true。
- `step-1-task-list`：true。
- `step-1-5-review`：true。
- `step-1-5x-cross-review`：🟢 N/A；🟡/🔴 true。
- `step-1-6-user-confirm`：true。
- `step-3-team-code`：true。
- `step-4-csproj`：true。
- `step-5-build`：true。
- `step-5-6-complexity-actual`：true。
- `step-6-spec`：true。
- `step-7-code-review`：true。
- `step-fix-1-register` / `step-fix-1-5-handoff` / `step-fix-2-code` / `step-fix-3-build` / `step-fix-4-regress` / `step-fix-5-reclose`：false。

05：

- `step-0-baseline-05`：true。
- `step-0-frontend-build`：true。
- `step-0-5`：true。
- `step-0-6-backend-sql-smoke`：true。
- `step-1-generate-cases`：true。
- `step-2-user-review`：false。
- `step-3-execute`：true。
- `step-3-5-real-link`：true。
- `step-4-output`：true。
- `step-fix-05-1-register` / `step-fix-05-2-code` / `step-fix-05-3-regress` / `step-fix-05-4-reclose`：false。

### 2.3 语义

- `N/A` 只表示 `status=not_applicable`，不把 `mandatory` 改成 false。
- `not_applicable` 必须带 reason；Gate 0 的 fixture 也要有 reason。
- `phase-steps.md` 的“强制”列只展示，不参与判定；P0 不修改该文件。
- Agent 不得自行改写 `mandatory`；校验器只读。

### 2.4 `validate-mandatory.py` 契约

```text
python scripts/validate-mandatory.py --root <skill-root> --state <state.yaml> [--json]
```

输出：

- `ok`
- `iteration_id`
- `phase`
- `checked_steps`
- `conflicts[]`：`step_id`、`expected`、`actual`、`reason`
- `missing_steps[]`、`duplicate_steps[]`

退出码：

- `0`：无冲突
- `1`：有冲突
- `2`：输入/解析错误

### 2.5 测试样本

| 用例 | 期望 |
|:--|:--|
| 04/05 干净 fixture | rc=0，0 conflict |
| 将 `step-1-6-user-confirm` 改成 false | rc=1，报 `mandatory_conflict` |
| 将 `step-2-user-review` 改成 true | rc=1 |
| 将 `step-fix-2-code` 改成 true | rc=1 |
| 缺少 `step-5-build` | rc=1，报 `missing_steps` |
| 重复 step id | rc=1，报 `duplicate_steps` |
| N/A 步骤 `mandatory=true + status=not_applicable + reason` | rc=0 |
| 步骤 ID 不在表中 | rc=1，报未知 step |

### 2.6 验收

- `python scripts/run-mandatory-tests.py` 全绿。
- `python scripts/validate-node-spec.py --root .` 仍 0 error。
- 不修改 `engine/flow/phase-steps.md`。
- 不修改 `.codex`。

---

## 3. P0.2 state 写锁

### 3.1 文件级改动

| 文件 | 现值 | 改为 | 理由 |
|:--|:--|:--|:--|
| `scripts/state-apply.py` | `.lock` 目录 + mtime 60s TTL；已有 `finally` 释放 | 增加 `owner.json`（pid/host/acquired_at/command）；死 PID 或 TTL 过期可回收；统一 UTF-8 子进程读取 | 消除残留锁与 GBK 异常 |
| `engine/state/state-protocol.md` §9.2 | 锁规格只写 mkdir + TTL | 补 owner 元数据与回收判据 | 协议与实现一致 |
| `scripts/run-state-tests.py` | T3/T4 覆盖占用/TTL | 新增 T38–T41 | 覆盖连续写与死锁恢复 |

### 3.2 锁行为

1. 获取：`mkdir` 成功 → 写 `owner.json`。
2. 已存在：
   - 读 owner；同 host 且 PID 不存在 → 删除并重试一次。
   - TTL >60s → 删除并重试一次。
   - 否则报持有者信息，rc=2。
3. 释放：`try/finally` 删除 `.lock`；异常路径也执行。
4. `STATE_FORCE_WRITE=1`：保持现有语义，跳过锁与版本比对。
5. `resume` / `freeze-check` / `freeze-restore`：仍在建锁前返回，不改变。

### 3.3 测试

| 用例 | 期望 |
|:--|:--|
| T38 连续 10 次 `step-complete`，不 sleep | 10/10 rc=0；version +10；无 `.lock` |
| T39 owner PID 已死 | 下次写入自动回收并 rc=0 |
| T40 owner PID 存活 | rc=2，输出 pid/host |
| T41 owner.json 损坏 | 按 TTL 兜底；不得 crash |
| T3/T4 既有 | 保持通过 |

### 3.4 验收

- `run-state-tests.py` 全绿，计数不少于 83 + 新增。
- 连续写后 `validate-state` rc=0。
- 无残留 `.lock`、无残留 `owner.json`。
- 不改变 `STATE_FORCE_WRITE` 的既有测试。

---

## 4. P0.3 事件与 CSV

### 4.1 文件级改动

| 文件 | 现值 | 改为 | 理由 |
|:--|:--|:--|:--|
| `scripts/state-apply.py` | 无 segment/intervention/activity 命令 | 新增 4 个命令与 helper | 产生最小证据 |
| `engine/state/state-protocol.md` §9.6 | 命令表无三事件 | 增加命令、payload、CSV 路径 | 协议可执行 |
| `engine/state/state-protocol.md` §9.7 | 事件最小集无三事件 | 增加 `intervention_requested` / `intervention_resolved` / `segment_complete` | 事件审计 |
| `scripts/run-state-tests.py` | 无相关用例 | 新增 T42–T47 | 覆盖幂等/回填/只追加 |

### 4.2 命令

```text
state-apply.py segment-complete --file <json>
state-apply.py intervention-request --file <json>
state-apply.py intervention-resolve --file <json>
state-apply.py activity-record --file <json>
```

### 4.3 CSV / JSONL

路径：`runtime/metrics/`。

`segment-runs.csv`：

```text
segment_run_id,iteration_id,segment_id,attempt,started_at,finished_at,result,terminal_reason,human_repair,engine_patch,rollback,reset_count
```

`interventions.csv`：

```text
intervention_id,iteration_id,phase,step_id,origin,blocking,type,requested_at,resolved_at,human_minutes,resolution,channel,scheduled_gate
```

`activity.jsonl`：

```text
ts,iteration_id,phase,step_id,kind,command_id,last_progress_at,detail
```

### 4.4 幂等与事务

- `segment-complete` 以 `segment_run_id` 去重；重复调用输出 `ALREADY COMPLETE`，rc=0，零写入。
- `intervention-request` 以 `intervention_id` 去重；重复请求不追加。
- `intervention-resolve` 只更新已存在行；未找到 rc=2。
- `activity-record` 只 append；不建锁、不写 state、不写 ACTIVE。
- state 写入沿用现有锁/备份/validate/回滚链；CSV 写失败不得留下 state 事件。
- `scheduled_gate` 缺省 false；Gate 0 的 1-6 必须显式 true。

### 4.5 测试

| 用例 | 期望 |
|:--|:--|
| T42 `segment-complete` 首次 | event + CSV 各一条，rc=0 |
| T43 `segment-complete` 重复 | rc=0，零新增，version 不变 |
| T44 `intervention-request` | CSV 行含 `scheduled_gate=true`，event 一条 |
| T45 `intervention-resolve` | 同一行回填 `resolved_at/human_minutes/resolution` |
| T46 `activity-record` | JSONL 追加；state/ACTIVE 哈希不变；无 `.lock` |
| T47 CSV 目录不可写 | state 回滚，rc=1，无半条事件 |

### 4.6 验收

- 4 个命令在独立 fixture 上通过。
- `segment-runs.csv` 与 `events[]` 一致。
- `interventions.csv` 可区分 `scheduled_gate`。
- activity 不产生 state 污染。
- `run-state-tests.py` 全绿。

---

## 5. P0.4 8080/6337 宿主管理

### 5.1 文件级改动

| 文件 | 现值 | 改为 | 理由 |
|:--|:--|:--|:--|
| `scripts/host-manager.ps1` | 不存在 | 新增统一入口：start/stop/status/ready | 管理 8080 + 6337 |
| `scripts/api-host.ps1` | 仅 6337 | 保持兼容；供 host-manager 调用 | 复用现有 IIS Express 逻辑 |
| `scripts/test-host-manager.ps1` | 不存在 | 新增 smoke 测试 | 覆盖启停/复用/失败 |
| `engine/state/state-protocol.md` | 无宿主状态说明 | 不新增协议；仅在设计文档记录运行产物 | 避免把宿主状态写进 state |

### 5.2 行为

| 端口 | 启动 | 复用 | 停止 |
|:--|:--|:--|:--|
| 8080 | cwd `front-end/ecic_critical_illness_center`，`npm run dev`，`NODE_OPTIONS=--openssl-legacy-provider`，`BROWSER=none` | 已监听则 `owned=false` | 只停本脚本启动的进程树 |
| 6337 | 调 `api-host.ps1 -Port 6337` | 已监听则复用系统 IIS | 只停本脚本启动的 PID；系统 PID 4 不动 |
| 6338 | 调 `api-host.ps1 -Port 6338` | 冷启动/停止分支测试 | 只停本脚本启动的 PID |

### 5.3 运行产物

```text
runtime/m2b-gate0/host-state.json
runtime/m2b-gate0/logs/8080.out.log
runtime/m2b-gate0/logs/8080.err.log
runtime/m2b-gate0/logs/6337.out.log
runtime/m2b-gate0/logs/6338.out.log
runtime/m2b-gate0/host-failure.json
```

### 5.4 健康与失败

- 8080：HTTP 请求 `http://127.0.0.1:8080/`，非 5xx 视为健康；超时 180s。
- 6337/6338：POST M2a 探针，HTTP 200；超时 60s。
- 启动失败：写 `host-failure.json`（command/port/pid/error/log_tail），非零退出。
- 停止后：端口必须释放；未释放则失败并保留证据。
- 禁止停止 `owned=false` 的进程。

### 5.5 测试

| 用例 | 期望 |
|:--|:--|
| H1 8080 冷启动 | 180s 内健康；`owned=true` |
| H2 8080 复用 | 不启动第二个进程；`owned=false` |
| H3 8080 停止 | 只停本次启动的进程树；端口释放 |
| H4 6337 复用 | 不杀 PID 4；`owned=false` |
| H5 6338 冷启动/停止 | 启停成功；端口释放 |
| H6 启动失败 | 非零退出 + `host-failure.json` |
| H7 非托管进程 | stop 拒绝，不杀 |

### 5.6 验收

- `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-host-manager.ps1` 全绿。
- 8080/6337 的 start/stop/status 可重复执行。
- 6337 系统进程始终存活。
- 失败证据可被 driver 读取。

---

## 6. P0.5 回归、审计与收口

### 6.1 必跑命令

```powershell
python .codex/skills/iteration-workflow/scripts/run-state-tests.py
node .codex/skills/iteration-workflow/scripts/run-gate-tests.mjs --ide codex
python .codex/skills/iteration-workflow/scripts/audit-engine.py --src D:\sj-skills\iteration-workflow-engine
python .codex/skills/iteration-workflow/scripts/validate-template-coverage.py --skill-dir .codex/skills/iteration-workflow
python .codex/skills/iteration-workflow/scripts/memory_quota.py --index-check
python scripts/validate-node-spec.py --root .
python scripts/validate-mandatory.py --root . --state <fixture>
python scripts/run-mandatory-tests.py
```

### 6.2 收口判据

| 项 | 判据 |
|:--|:--|
| state | 全部通过，不少于 83 + 新增 |
| gate | 127/127 |
| audit | ERR 0；WARN 不超过基线并登记 |
| template | PASSED |
| memory | PASS |
| node-spec | 0 error |
| mandatory | 干净 fixture rc=0；冲突样本 rc=1 |
| host | H1–H7 全绿 |
| 状态污染 | 真实 `.codex` state/ACTIVE 哈希不变 |
| 越界 | 只改 P0 清单内文件；业务源码零改动 |
| 预算 | P0 ≤4.6 人日 |

### 6.3 收口产物

- `runtime/snapshots/2026-12-06-m2b-gate0-p0/before/` + `MANIFEST.sha256`
- `design/m2b-gate0-p0-result.md`（实施后写，记录改动、测试、偏差、剩余风险）
- `runtime/m2b-gate0/p0-evidence/`（命令输出、CSV 样本、host 日志）

---

## 7. 依赖与顺序

```text
P0.0
  → P0.1
  → P0.2
  → P0.3
  → P0.4
  → P0.5
```

- P0.1/P0.2 可并行，但建议串行，避免测试夹具互相干扰。
- P0.3 依赖 P0.2 的锁行为。
- P0.4 不依赖 P0.1–P0.3，但放在最后可减少环境噪声。
- P0.5 必须等 P0.1–P0.4 全绿。

---

## 8. 止损

| 触发 | 动作 |
|:--|:--|
| 开工前基线不成立 | 停止，先修环境/权限 |
| mandatory 校验无法区分冲突 | 回退 P0.1，不进入 P0.2 |
| 连续 10 次写仍撞锁 | 回退 P0.2，不进入 P0.3 |
| 事件/CSV 出现半写入或重复 | 回退 P0.3，不进入 P0.4 |
| 8080/6337 启停不可靠或杀非托管进程 | 回退 P0.4，不进入 P0.5 |
| 真实 `.codex` state/ACTIVE 被改 | 立即停，按快照恢复 |
| 业务源码被改 | 立即停，回退并登记越界 |
| P0 >4.6 人日 | 硬停，不进入 G0 |

---

## 9. 回退

1. 停止 P0 实施，不再产生新写入。
2. 按 `runtime/snapshots/2026-12-06-m2b-gate0-p0/before/` 恢复文件。
3. 删除新增脚本/测试/设计产物（保留 `m2b-gate0-brief.md` 与本任务清单）。
4. 停止 host-manager 启动的进程；6337 系统进程不动。
5. 复核 `.codex` state/ACTIVE 哈希；必要时恢复。
6. 写停止记录，不 commit、不 push。

---

## 10. 明确不做

- 不实施 G0 driver、checkpoint、fixture 闭环。
- 不新增 04/05 node-spec。
- 不修改 `engine/flow/phase-04.md`、`phase-05.md`、`phase-steps.md`。
- 不修改 `.codex` 的 state-apply Codex 守卫。
- 不改 `front-end/**`、`back-end/**` 业务源码。
- 不迁移历史 state。
- 不 commit、不 push。

