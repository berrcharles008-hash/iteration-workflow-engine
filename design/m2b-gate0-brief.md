# M2b Gate 0 任务书（已确认范围）

> 状态：**已确认范围，未立项、未实施**
> 日期：2026-12-06
> 区段：仅 `04→05`
> 范围：Gate 0 = P0 地基 + G0 薄闭环；不是 M2b 全量实施
> 结论：**有条件 Go**。先完成 P0，再执行 G0；通过后才评估 Gate 1/首轮 3 个真实迭代。
> 路径约定：除特别注明外，路径相对引擎仓库 `D:\sj-skills\iteration-workflow-engine`；项目侧路径相对 `E:\SJYL\三佳工程\master-pre\branches\dev\0003专病中心管理系统`。

---

## 0. 一句话结论

Gate 0 只回答三个问题：

1. **做什么**：补齐四项地基，并跑通 `04→05` 的一条薄闭环。
2. **做到什么算通过**：薄闭环干净 1/1、无状态污染、无越界代码、checkpoint 可恢复、审批摘要完整。
3. **失败怎么停**：任一红线命中立即 STOP；回退现有 skill 工作方式；不进入 M2b 全量。

Gate 0 合计 **6.0–8.0 人日**，硬上限 8 人日。四项地基预计 **3.2–4.6 人日**，超过 2–3 人日阈值，因此单列为 **P0**；P0 不通过不得进入 G0。

---

## 1. 复核边界

已复核：

- 引擎仓库 `main...origin/main`，HEAD `6d6f381`；工作区仅有未跟踪的 `design/m2b-assessment-draft.md`。
- 项目根不是 git 仓库。
- M1=done（试点 3/3，Go；baseline n=1、pilot n=3；净收益为正但幅度小）。
- M2a=done（1 条只读 API 用例 3/3，中位 1039 ms；baseline 600 s 为重建值）。
- M2b=not started（未立项、未实施）。
- 2026-12-03 基线：审计 `ERR 0 / WARN 75 / OK 19`；state `83/83`；gate `127/127`；template `PASSED（2 warn）`；memory_quota `PASS`。
- 当前端口：8080 未监听；6337 由系统进程监听，PID 4。
- 前端 dev server 配置端口 8080，代理指向 `http://localhost:6337`，见 `front-end/ecic_critical_illness_center/build/webpack.dev.conf.js`。

复核限制：

- 本轮 state 回归在只读沙箱内因 `.codex` 目录权限报 `PermissionError`，未完成。
- gate 回归在沙箱内为 1/127，126 项为已知 Codex shim `EPERM` 假红，不作为回归结论。
- audit 未在可写环境复跑。
- 上述三项暂采信交接基线；Gate 0 开工时必须在可写环境复跑，未复跑不得开工 G0。

---

## 2. 目标与非目标

### 2.1 目标

| # | 目标 | 说明 |
|:--:|:--|:--|
| 1 | 验证 `04→05` 的 driver | 读 `resume --json`，驱动 node，写 state，到人审点 STOP |
| 2 | 验证 checkpoint | 每 node 落 manifest/快照，支持中断后恢复续跑 |
| 3 | 验证 1 个 04 前端 node | 只在 fixture 内改 1 个前端文件，不碰业务源码 |
| 4 | 验证 1 个 05 API node | 只跑 M2a 冻结的 1 条只读 API 用例 |
| 5 | 验证 scheduled gate | 到 `04/step-1-6-user-confirm` STOP，生成审批摘要 |
| 6 | 验证四项地基 | mandatory、写锁、事件/CSV、8080/6337 宿主管理 |

### 2.2 非目标

| 不做 | 边界 |
|:--|:--|
| 不做完整 21 个 node-spec | Gate 0 只做 04/05 各 1 个薄切片 |
| 不做 3 个真实前端迭代 | 3 个不同迭代、2🟢+1🟡 另行立项 |
| 不做 LLM judge | Gate 0 摘要中软断言标 `not_run`，不计入通过 |
| 不做 01/02/03/06/07 改造 | 不改变七阶段结构 |
| 不做 M3/M4 | 不进入自愈/自改写/阶段消失 |
| 不迁移历史 state | 只对 Gate 0 fixture 和后续新迭代按新口径初始化 |
| 不改 `.codex` 的 state-apply Codex 守卫 | 不改宿主解析、别名、分发逻辑 |
| 不改业务源码 | `front-end/**`、`back-end/**` 源文件不改 |
| 不 commit、不 push | 本文件落盘后也不提交 |

---

## 3. 进入条件

| 阶段 | 进入条件 |
|:--|:--|
| P0 开工 | 用户批准 Gate 0；确认隔离 fixture；修改前快照完成；引擎仓库写入已提权；`.codex` 保持只读 |
| G0 闭环开工 | P0 四项全部通过；真实 `.codex` state/ACTIVE 未被改动；8080/6337 可用 |
| G0 闭环执行 | `STATE_APPLY_ROOT` 指向 `runtime/m2b-gate0/` 隔离根；所有运行证据落在隔离根 |

P0 四项未全部通过时，G0 不得开工，也不得以“先跑起来再补”为理由绕过。

---

## 4. P0：四项地基

### 4.1 mandatory 唯一源补齐与冲突校验

**口径**

- `mandatory` 只回答“这一步是否必须结清”，不回答“本轮是否适用、是否已做、是否通过”。
- 唯一源 = `engine/flow/complexity-scoring.md` §二。
- `phase-steps.md` 的“强制”列只展示，不参与判定；Gate 0 不修改该文件。
- `N/A` 只改 `status=not_applicable`，不把 `mandatory` 改成 `false`。
- 条件不满足写 `not_applicable` + reason；`mandatory` 仍按 §二。
- 仅 `step-2-user-review` 与 04/05 的 fix 窗口步骤显式 `mandatory=false`。
- Agent 不得自行改写 `mandatory`。

**最小实现**

- 在 §二补齐 04/05 全部步骤，包括 `step-1-5-review`、`step-1-6-user-confirm`、`step-3-team-code`、`step-4-csproj`、`step-5-build`、`step-5-6-complexity-actual`、`step-6-spec`、`step-7-code-review`、05 全部步骤和 fix 步骤。
- 新增 `scripts/validate-mandatory.py`：解析 §二表，与目标 state 的 `phase_steps[]` 对比。
- 冲突输出 `mandatory_conflict`，至少包含 `iteration_id`、`phase`、`step_id`、`expected`、`actual`。
- driver 在每个 node 前运行校验；冲突即 STOP，不执行该 node。

**验收**

- 干净 fixture 校验通过。
- 注入一条 `mandatory=false` 的冲突后，driver STOP 且不写 state。
- 对 `step-3-team-code`、`step-2-user-review`、fix 步骤三类样本判定正确。
- 不修改 `.codex` 的 Codex guard。

**估时**：0.7–1.0 人日。

### 4.2 state 写锁释放与连续写修复

**现状**

- `scripts/state-apply.py` 已有外层 `finally` 释放锁的路径。
- 历史 #46/#64 仍记录残留锁与 60s TTL 阻塞；Gate 0 要证明“已修好”，不是只靠等待 TTL。

**最小实现**

- 补齐锁 owner 元数据：PID、host、acquired_at、command。
- 锁存在时：owner PID 已死或 TTL 过期，可安全回收；否则报出持有者信息并退出。
- 子进程统一 UTF-8 读取，避免 GBK `UnicodeDecodeError` 跳过清理路径。
- 保留 `STATE_FORCE_WRITE` 现有语义，不新增绕过面。
- 不重写锁协议，不改变 `resume` 只读路径。

**验收**

- fixture 上连续 10 次 `step-complete`，不插 `Start-Sleep`，全部 rc=0。
- `version` 连续递增 10 次。
- 最后一次结束后无残留 `.lock`。
- `validate-state` rc=0。
- 模拟持锁进程崩溃后，下一次写入可恢复；不得依赖 60s 等待。

**估时**：0.5–0.8 人日。

### 4.3 `segment_complete` / `interventions` / `activity` 最小事件与 CSV

**命令**

| 命令 | 行为 |
|:--|:--|
| `state-apply.py segment-complete --file <json>` | 写 `events[]` + `segment-runs.csv` |
| `state-apply.py intervention-request --file <json>` | 追加 `interventions.csv` + `events[]` |
| `state-apply.py intervention-resolve --file <json>` | 按 `intervention_id` 回填 CSV + `events[]` |
| `state-apply.py activity-record --file <json>` | 只追加 `activity.jsonl`，不写 state/ACTIVE |

**最小 schema**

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

**约束**

- `segment_complete` 按 `segment_run_id` 幂等；重复调用零写入。
- `intervention-request/resolve` 按 `intervention_id` 幂等。
- `activity-record` 只 append，不触发 state 写入、不加锁、不写 ACTIVE。
- `scheduled_gate=true` 只用于计划内人审，不计普通介入次数。
- 事件与 CSV 必须一致；CSV 写失败不得留下半条 state 事件。

**验收**

- 重复调用 `segment-complete` 返回幂等，无重复行。
- `intervention-request` 写 `scheduled_gate=true` 行，`intervention-resolve` 正确回填。
- activity 连续心跳可见，且 state/ACTIVE 哈希不变。
- `segment-runs.csv` 与 `events[]` 各一条，字段完整。

**估时**：1.0–1.4 人日。

### 4.4 8080/6337 自动启停、复用、健康探测、失败通知

**现状**

- `scripts/api-host.ps1` 已支持 6337 复用/启动/停止。
- 8080 没有自动管理。
- 6337 当前由系统进程占用，不得杀掉。

**最小实现**

- 扩展 `api-host.ps1` 或新增 `scripts/host-manager.ps1`，统一管理 8080/6337。
- 6337：端口已监听则复用；未监听则启动 32 位 IIS Express；只停止自己启动的 PID。
- 8080：端口已监听则复用；未监听则在 `front-end/ecic_critical_illness_center` 执行 `npm run dev`，设置 `NODE_OPTIONS=--openssl-legacy-provider`、`BROWSER=none`。
- 健康探测：6337 用 M2a 只读探针；8080 用 HTTP 请求检查非 5xx 且页面可访问。
- 超时：6337 60s；8080 180s。
- 失败：写 `runtime/m2b-gate0/host-failure.json`，非零退出，driver STOP。
- 停止：只停止自己启动的 PID；系统 PID 4 保持不动。

**验收**

- 8080 冷启动、复用、停止三条路径通过。
- 6337 复用路径通过。
- 6337 冷启动/停止分支在 6338 隔离端口验证，不杀系统进程。
- 启动失败时 `host-failure.json` 存在且 driver 不继续。

**估时**：1.0–1.4 人日。

---

## 5. G0：最小闭环

### 5.1 已确认的 node 选择

| 项 | 选择 |
|:--|:--|
| 04 前端 node | `04/step-3-team-code` 的 fixture 薄切片 |
| 05 API node | `05/step-3-execute`，只执行 M2a 冻结的只读 API 用例 |
| 人审点 | `04/step-1-6-user-confirm` |
| 前端工程 | `front-end/ecic_critical_illness_center` |
| API 用例 | `PagedListDto-readonly`，`POST /sj_web_app/webapi/ecicsyncsource/PagedListDto` |

04 前端 node 只在 `runtime/m2b-gate0/fixture/frontend/` 内改 1 个文件；不修改 `front-end/**` 业务源码。

### 5.2 fixture 结构

```text
runtime/m2b-gate0/
  fixture/
    state/.codex/skills/iteration-workflow/runtime/<iteration>.state.yaml
    state/.codex/skills/iteration-workflow/runtime/ACTIVE
    frontend/
    api/
  runs/<run_id>/
    approval-summary.md
    approval-summary.json
    checkpoints/
      01-04-step-1-6-user-confirm/
      02-04-step-3-team-code/
      03-05-step-3-execute/
    logs/
    host-failure.json        # 仅在失败时存在
```

fixture state 中：

- 04/05 全部步骤按 §二写齐 `mandatory`。
- 无关节点预置为 `completed`。
- 只保留 `04/step-1-6-user-confirm`、`04/step-3-team-code`、`05/step-3-execute` 为 `pending`。
- 预置 completed 仅用于验证 driver 机制，**不作为真实迭代通过证据**。

### 5.3 闭环步骤

| 步骤 | 动作 | 通过证据 |
|:--:|:--|:--|
| 0 | 建立隔离根；记录真实 `.codex` state/ACTIVE 哈希 | 前后哈希一致 |
| 1 | `resume --json`，下一步为 `04/step-1-6-user-confirm` | 只读，不写 state |
| 2 | 写 `intervention_requested`（`scheduled_gate=true`、`blocking=true`、`type=approval`） | CSV + event 各一条 |
| 3 | 生成审批摘要并 STOP，不完成 1-6 | 摘要完整；无代码改动 |
| 4 | fixture 模拟批准；`intervention-resolve`；完成 1-6；fixture `phase-advance` 到 05 | 审批证据完整；fixture 批准标注为测试代填 |
| 5 | 执行 `04/step-3-team-code`：只改 fixture 前端文件，产出结果 JSON | node 通过；checkpoint 02 写入 |
| 6 | 模拟中断：终止 driver，保留 checkpoint | checkpoint 可读、hash 完整 |
| 7 | 从 checkpoint 02 恢复，`resume` 进入 `05/step-3-execute` | 04 前端 node 不重跑 |
| 8 | 执行 M2a 只读 API 用例 1 次 | `last-summary.json` 中 `pass=1`、`fail=0` |
| 9 | 写 checkpoint 03；调用 `segment-complete` | `result=pass`、`no_repair=true`、`no_rollback=true`、`consecutive_count=1` |

### 5.4 审批摘要

路径：`runtime/m2b-gate0/runs/<run_id>/approval-summary.md` + `.json`。

必填字段：

- `run_id`、`iteration_id`、`segment_id`
- `stop_reason=scheduled_gate`
- 已完成 / 失败 / 待执行 node 列表
- 硬断言结果；软断言标 `not_run`
- 任务清单摘要：总数、后端、前端、验证
- 依赖关系摘要
- ADDED 文件与命名/继承关系；无则写 `none`
- `mandatory` 校验结果
- 待确认问题（如有）
- 风险
- 建议动作：approve / reject / clarify
- 回退点与 checkpoint 路径
- 证据路径

1-6 未获批准时，driver 不得调用 `step-complete` 完成该步骤，不得进入编码。

### 5.5 checkpoint

每个 node 前后各落一个 checkpoint：

- `manifest.json`：run、node、seq、state version、state/ACTIVE hash、declared artifacts、node-spec hash、断言结果、next node、restore command。
- `state.yaml.bak`、`ACTIVE.bak`。
- `artifacts/`：只复制任务清单声明的文件，不做全仓快照。
- `restore --dry-run` 校验 hash；不一致拒绝恢复。
- `driver --resume-from <checkpoint>` 恢复后调用 `resume`，不重跑已完成 node。

---

## 6. WBS 与估时

| WBS | 工作包 | 主要产出 | 人日 |
|:--|:--|:--|--:|
| P0.1 | mandatory 唯一源 | §二补齐、`validate-mandatory.py`、冲突测试 | 0.7–1.0 |
| P0.2 | 写锁与连续写 | `state-apply.py` 锁诊断/释放、连续写回归 | 0.5–0.8 |
| P0.3 | 事件与 CSV | 三个命令、CSV/JSONL、幂等与回滚 | 1.0–1.4 |
| P0.4 | 8080/6337 宿主管理 | 启停、复用、健康探测、失败通知 | 1.0–1.4 |
| P0 小计 | | | **3.2–4.6** |
| G0.1 | driver 与 fixture | `resume` 调度、04/05 executor、fixture state | 1.0–1.2 |
| G0.2 | checkpoint | manifest、快照、dry-run restore、resume-from | 0.8–1.0 |
| G0.3 | scheduled gate | 1-6 STOP、intervention、审批摘要 | 0.4–0.5 |
| G0.4 | 验收 harness 与回归 | 中断演练、回归、文档 | 0.6–0.7 |
| G0 小计 | | | **2.8–3.4** |
| **合计** | | | **6.0–8.0** |

止损：

- P0 >4.6 人日即停。
- G0 >3.4 人日或总计 >8 人日即停。
- Gate 0 计入 M2b 总预算；通过后再估全量。

---

## 7. 验收判据

| 判据 | 通过条件 | 证据 |
|:--|:--|:--|
| mandatory | 干净 fixture 通过；注入冲突后 STOP；无假阳性 | validator 输出、state、driver 日志 |
| 写锁 | 10 次连续写无等待全部 rc=0；无残留锁；version 单调 | `run-state-tests` 扩展用例 |
| 事件/CSV | `segment-complete` 幂等；interventions/activity 字段完整；`scheduled_gate` 可识别 | `events[]`、三个 CSV/JSONL |
| 宿主 | 8080 冷启动/复用/停止；6337 复用；6338 冷启动分支；失败通知；不杀系统 PID 4 | `host-manager status --json`、PID/日志 |
| scheduled gate | 到 1-6 STOP；未批准不得完成 1-6；摘要完整 | `approval-summary.md/.json`、intervention 行 |
| 04 前端 node | fixture 文件存在且结果 JSON 校验通过；无业务源码改动 | checkpoint、文件哈希 |
| 05 API node | M2a 只读用例 1 次通过；`pass=1`、`fail=0` | `last-summary.json`、请求/响应/日志 |
| checkpoint | 中断后恢复；04 前端 node 不重跑；hash 一致；继续到 API node | manifest、restore 日志、resume 输出 |
| `segment_complete` | event 与 CSV 一致；`no_repair=true`、`no_rollback=true`、`consecutive_count=1` | state 与 `segment-runs.csv` |
| 无状态污染 | 真实 `.codex` state/ACTIVE 前后 SHA256 不变；fixture state `validate-state` rc=0；无重复事件 | 前后哈希清单 |
| 无越界代码 | `front-end/**`、`back-end/**` 业务源码哈希不变；`.codex` guard 未改；仅允许引擎脚本/文档/fixture/构建产物变化 | 变更清单、SHA256 |
| 回归 | state 全部通过（不少于 83）、gate 127/127、audit `ERR 0`、template PASSED、memory PASS、node-spec 0 error | 四脚本输出 |
| 预算 | 实际 ≤8 人日；P0 ≤4.6；G0 ≤3.4 | 工时记录 |

最终验收必须是一次**干净闭环 1/1**：从 1-6 STOP 到 `segment-complete` 之间无人工修复、无 `step-reset`、无 engine patch。开发期失败可修，但修复后必须从头重跑，不能把修复后的运行伪装成连续通过。

---

## 8. 止损与回退

| 触发条件 | 立即动作 |
|:--|:--|
| 8080 或 6337 启动/健康探测失败，或 stop 触碰非托管进程 | STOP，写 `host-failure.json`，该次不得计 pass |
| state 写锁残留，或连续写需等待 60s，或锁持有者不可识别 | STOP，不进入下一 node |
| 真实 `.codex` state/ACTIVE 被修改，或 fixture `validate-state` 失败 | STOP，判定状态污染 |
| checkpoint hash 不一致、restore 失败、resume 重跑已完成 node | STOP，判定 checkpoint 不可恢复 |
| 1-6 未获批准却继续执行，或摘要缺少必填项 | STOP，判定 gate 失效 |
| 业务源码被修改、`.codex` guard 被改、改动超出批准清单 | STOP，判定越界 |
| mandatory 冲突校验无法区分注入冲突，或对干净 fixture 误报 | STOP，回退 P0.1 |
| 同一候选版本连续 2 次闭环失败 | No-Go |
| P0 >4.6 人日或总计 >8 人日 | 硬停 |

回退顺序：

1. 关闭 driver feature flag，不再产生新写入。
2. 从修改前快照恢复引擎文件；`.codex` 保持未修改。
3. 删除 `runtime/m2b-gate0/` fixture、checkpoint 和临时证据；停止仅由本次启动的 8080 进程，6337 系统进程保持不动。
4. 复核真实 `.codex` state/ACTIVE 哈希；如被误改，从快照恢复并运行 `validate-state`。
5. 写停止报告；不 commit、不 push、不进入 M2b 全量。

---

## 9. Go / No-Go

| 结论 | 条件 |
|:--|:--|
| **Go** | P0 四项全绿；G0 薄闭环干净 1/1；无状态污染；无越界代码；checkpoint 可恢复；审批摘要完整；回归通过；总工时 ≤8；用户明确批准 |
| **No-Go** | 任一止损命中；P0 未完成；闭环 1/1 未通过；无法证明无污染；checkpoint 不可恢复；预算超限；用户未批准 |
| Go 后动作 | 进入 Gate 1/3 个真实前端迭代的立项与估时；不自动启动 M2b 全量 |
| No-Go 后动作 | 回退现有 skill 工作方式；保留证据与结论；不启动 M3/M4 |

---

## 10. 已确认口径

| # | 事项 | 结论 |
|:--:|:--|:--|
| 1 | 04 前端 node | 采用 `04/step-3-team-code` 的 fixture 薄切片；只改 fixture 内 1 个前端文件，不碰业务源码 |
| 2 | 05 API node | 采用 `05/step-3-execute`，只跑 M2a 1 条只读 API 用例；不用 `step-3-5` 单页薄切片 |
| 3 | fixture | 允许将无关 mandatory 节点预置为 `completed`，只留 1-6、04 前端 node、05 API node 为 pending；结果不计入真实 3/3 |
| 4 | `scheduled_gate` | 在 `interventions.csv` 新增布尔列 `scheduled_gate`，并在事件 detail 标记 |
| 5 | 6337 冷启动 | 6337 验证复用；另用 6338 验证冷启动/停止分支；不停止系统 PID 4 |
| 6 | 前端工程 | Gate 0 只测 `front-end/ecic_critical_illness_center` |
| 7 | 预算 | P0 3.2–4.6 + G0 2.8–3.4 = 6.0–8.0 人日；P0 >4.6 或总计 >8 即停 |

---

## 11. 下一步

1. 用户确认本任务书。
2. 另开 Gate 0 实施窗口，按 `evolution-safety.md` 做四件套、快照和影响声明。
3. 先执行 P0；P0 全绿后再执行 G0。
4. Gate 0 通过后只进入 Gate 1/真实 3 迭代评估；是否实施 M2b 全量另行决定。

