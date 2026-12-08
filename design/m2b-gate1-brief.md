# M2b Gate 1 任务书（已确认范围）

> 状态：**已执行完毕，Gate 1 = Go（2026-12-08）** → 结果见 `design/m2b-gate1-result-2026-12-08.md`（含 5 项残留）；本文件为任务书，冻结口径不再改动
> 日期：2026-12-07（开工）｜结项：2026-12-08
> 区段：仅 `04→05`
> 样本：数据源配置列表「更新时间列 + 空态」
> 结论：**条件立项**。只做 1 次干净 `04→05`；累计 25 人日为硬止损；不进入 M2b 全量。
> 路径约定：除特别注明外，路径相对引擎仓库 `D:\sj-skills\iteration-workflow-engine`；项目侧路径相对 `E:\SJYL\三佳工程\master-pre\branches\dev\0003专病中心管理系统`。

---

## 0. 一句话结论

Gate 1 只回答三个问题：

1. **做什么**：用 1 个真实、只读、纯前端的页面迭代，跑通 1 次干净的 `04→05`。
2. **做到什么算通过**：`segment-runs.csv` 1 行 `pass`、`consecutive_count=1`、`reset_count=0`；运行期间无人工修复、无 `step-reset`、无 engine patch；非计划介入 ≤1 次且仅 `clarify`/`risk_accept`。
3. **失败怎么停**：累计 25 人日仍无 1 次干净通过，或任一红线命中 ⇒ Gate 1 No-Go，退回现有 skill 工作方式。

**预算口径**：Gate 1 增量 **14–20 人日（P50 ≈17）**；累计 **≤25 人日**为硬止损。25 人日只计 **M2b 工程投入**（node-spec / driver / 断言 / checkpoint / 验收 harness / 回归），**不含业务迭代本身的开发工时**。

---

## 1. 复核边界（开工前必须复跑）

### 1.1 已确认事实

| 项 | 事实 | 证据 |
|:--|:--|:--|
| M1 | done | `design/m1-evidence/m1-gonogo-2026-12-03.md` |
| M2a | done（GO） | `design/m2a-result-2026-12-03.md` |
| Gate 0 · P0 | done（8/8 回归；0.83 人日） | `design/m2b-gate0-p0-result.md` |
| Gate 0 · G0 | 9/9 闭环；D-1 已证伪关闭；driver 已入库并重跑 | `design/m2b-gate0-g0-result.md` §5.5/§6/§7 |
| G0 driver | `tools/gate/g0/g0-driver.ps1` + `g0-runpy.py` + fixture，已入库 | 同上 §7；`G0-RERUN-20261207` |
| 引擎仓库 | HEAD `6fcb1cc`，工作区干净 | `git status --porcelain` 空 |
| 0003 项目 | 非 git；`ACTIVE=none`，无在途迭代 | `runtime/ACTIVE` |
| 8080/6337 | `host-manager.ps1` 7/7；6337 由系统进程监听 | `test-host-manager.ps1` |

> `design/roadmap-status.csv` 仍写 `M2b-Gate0-G0=conditional-go`、`D-1 deferred`，与 G0 结果终稿不一致；开工前同步台账（见 §13）。

### 1.2 开工前必须复跑（未复跑不得开工）

| # | 项 | 命令 | 期望 |
|:--:|:--|:--|:--|
| 1 | state | `python scripts/run-state-tests.py`（设 `GIT_CEILING_DIRECTORIES=<repo>/runtime/state-apply-tests`） | 全绿（不少于 95） |
| 2 | gate 本侧 | `node scripts/run-gate-tests.mjs --project-root <0003> --ide codebuddy --hook <0003>/.codebuddy/hooks/gate-check.mjs` | `SKIP 0` 全量通过 |
| 3 | gate Codex 侧 | `node scripts/run-gate-tests.mjs --hook <0003>/.codex/hooks/gate-check.mjs --ide codex` | `SKIP 0` 全量通过 |
| 4 | audit | `python scripts/audit-engine.py --src <engine>` | `ERR 0`，A6 一致 |
| 5 | template | `python scripts/validate-template-coverage.py --skill-dir <engine>` | `PASSED` |
| 6 | node-spec | `python scripts/validate-node-spec.py` | 0 error |
| 7 | mandatory | `python scripts/run-mandatory-tests.py` | 全绿 |
| 8 | host | `powershell scripts/test-host-manager.ps1` | 7/7 |

> 口径提醒：gate 套件总数随宿主模式变化（`--ide codebuddy` / `--ide codex`），以套件自报 `SKIP 0` 为全量口径；不得把两种参数的通过数直接对比。
> ★ codex 侧**不要加** `--project-root`：夹具的 runtime 根与真实项目根不一致，`AP-STATE-UPD` 会假失败（2026-12-07 实测；隔离沙箱口径 127/127）。
>
> **复跑结果（2026-12-07）**：state `95/95`；gate CodeBuddy `103/103`；gate Codex `127/127`（隔离沙箱口径）；audit `ERR 0 / WARN 77 / A6 一致`；template `PASSED(2W)`；node-spec `1 file / 0 error`；mandatory `16/16`；host `7/7`。八项全绿。

---

## 2. 目标与非目标

### 2.1 目标

| # | 目标 | 说明 |
|:--:|:--|:--|
| 1 | 1 个真实页面迭代 | 数据源配置列表「更新时间列 + 空态」，只读、纯前端 |
| 2 | 13 个必检节点 | 21 个 04/05 节点中实际触发的 13 个；其余 8 个 `not_applicable` + reason |
| 3 | driver 从 3 节点扩到 13 节点 | 复用 `tools/gate/g0/`，补 `team-code` / `step-3-5` 两个执行器 |
| 4 | 双轨断言 | 硬断言 `fast + slow`；软断言 2 个节点、独立上下文 judge |
| 5 | 真实链路 | `05/step-3-5` 自动拉起 8080/6337 并真跑；API 不再 `dry_run` |
| 6 | 1 次干净闭环 | 无修复、无 `step-reset`、无 engine patch |

### 2.2 非目标

| 不做 | 边界 |
|:--|:--|
| 不做完整 21 个 node-spec | Gate 1 只覆盖样本触发的 13 个；剩余节点留给 Gate 2/3 |
| 不做全量 driver / 全节点软断言 | 只做 13 节点与 2 个软断言节点 |
| 不做 2/3 个真实迭代 | Gate 1 只跑 1 个样本 |
| 不做后端 / SQL / DB 变更 | 样本是纯前端只读页面 |
| 不做 ADDED 文件 | 只改现有文件；新增文件即 No-Go |
| 不做写库用例 | 不点停用/保存/清理；空态用「查不到」构造 |
| 不做 06/07 改造 | 不把上线执行自动化 |
| 不做 M3/M4 | 不进入自愈/自改写/阶段消失 |
| 不迁移历史 state | 只对 Gate 1 新迭代按 `complexity-scoring.md` §二初始化 |
| 不改 `.codex` 守卫 | 不改宿主解析、别名、分发逻辑 |

---

## 3. 进入条件

| 阶段 | 进入条件 |
|:--|:--|
| 开工 | 用户批准本任务书；§1.2 八项复跑全绿；引擎仓库修改前快照完成；`engine/**` 写入权限就绪；`.codex` 保持只读 |
| 样本迭代 | 0003 新开迭代完成 01→03；`ACTIVE` 指向该迭代；起始状态无 open defect、无 pending blocker、任务清单尚未确认 |
| 04 执行 | `resume --json` 下一步为 `04/step-1-task-list`；state 按 `complexity-scoring.md` §二初始化 |
| 05 执行 | 04 全部 mandatory 节点完成；`04/step-1-6-user-confirm` 已获真实批准；`build` 无未处置错误 |
| 真链路 | 8080 可由 host-manager 冷启动/复用；6337 可复用；健康探测通过 |

任一条不满足即 STOP，不得以「先跑起来再补」绕过。

---

## 4. 样本：数据源配置列表「更新时间列 + 空态」

### 4.1 样本冻结

| 项 | 决定 |
|:--|:--|
| 页面 | 参数设置 → 数据源配置列表 |
| 文件 | `front-end/ecic_critical_illness_center/src/pages/ecic/system_manage/parameters_config/sync_source_settings.ts`（必要时同目录 `.vue` / `.less` 微调） |
| 类型 | 现有页面改造（MODIFIED），**不新增文件** |
| 数据 | 只读；`PagedListDto` 已返回 `UpdateTime`（`SyncSourceMgr.cs:113` 的 `select *` + `SyncSource.Extension.cs:41` 映射） |
| 复杂度 | 🟢 |
| 业务估时 | 3–4 h（**不计入 Gate 1 人日**） |

### 4.2 验收标准

| AC | 内容 | 验证方式 |
|:--|:--|:--|
| AC-1 | 列表新增「更新时间」列，显示 `UpdateTime`（`yyyy-MM-dd HH:mm`），空值显示 `-`；列宽/固定列不破坏现有布局 | 打开页面，列存在且与数据一致；不写库，仅观察 |
| AC-2 | 查询结果为空时显示中文「暂无数据」，不再空白 | 输入不存在的数据源编码查询，出现「暂无数据」 |

### 4.3 现状证据

| 事实 | 证据 |
|:--|:--|
| DTO 已有 `UpdateTime`，前端未消费 | `src/model/ecic/sync_source/sync_source_dto.ts:82` |
| 列表接口 `select *`，DTO 映射含 `UpdateTime` | `BLL/SyncSourceMgr.cs:113`；`Inf/Entities/Extensions/SyncSource.Extension.cs:41` |
| 列表 `suppressNoRowsOverlay: true`，注释称「保留自定义空态」但页面无自定义空态 | `sync_source_settings.ts:298` |
| `et-table` 自带中文空态模板与 `showNoRowsOverlay()` | `components/base/et_table/et_table.vue:398-428` |

### 4.4 样本红线

- 出现以下任一情况 ⇒ **该次 Gate 1 No-Go**，不得以豁免继续：
  1. 需要新增文件（ADDED）；
  2. 需要改后端 / SQL / DB；
  3. 验证动作触发写库（保存、停用、清理、造数）；
  4. 改动超出 `sync_source_settings.*` 与必要样式。

---

## 5. 节点子集（13 必检 + 8 N/A）

### 5.1 04 节点

| # | 节点 | 状态 | 理由 |
|:--:|:--|:--|:--|
| 1 | `step-0-sql-gen` | N/A | 无 DDL/DML |
| 2 | `step-0-sql-review` | N/A | 无 SQL |
| 3 | `step-0-sql-exec` | N/A | 无 SQL |
| 4 | `step-1-task-list` | **必检** | 始终 |
| 5 | `step-1-5-review` | **必检** | 始终 |
| 6 | `step-1-5x-cross-review` | N/A | 样本为 🟢 |
| 7 | `step-1-6-user-confirm` | **必检** | scheduled gate，必须 STOP |
| 8 | `step-3-team-code` | **必检** | 前端代码改动 |
| 9 | `step-4-csproj` | N/A | 无 C# 新增/删除 |
| 10 | `step-5-build` | N/A | 无 C# 变更；前端构建在 05 |
| 11 | `step-5-6-complexity-actual` | **必检** | 始终 |
| 12 | `step-6-spec` | N/A | 无 ADDED 文件 |
| 13 | `step-7-code-review` | **必检** | 始终 |

### 5.2 05 节点

| # | 节点 | 状态 | 理由 |
|:--:|:--|:--|:--|
| 14 | `step-0-baseline-05` | **必检** | 始终 |
| 15 | `step-0-frontend-build` | **必检** | 前端改动 |
| 16 | `step-0-5` | **必检** | 始终 |
| 17 | `step-0-6-backend-sql-smoke` | N/A | 无后端/SQL/DB 变更 |
| 18 | `step-1-generate-cases` | **必检** | 始终 |
| 19 | `step-3-execute` | **必检** | 始终 |
| 20 | `step-3-5-real-link` | **必检** | 页面真链路 |
| 21 | `step-4-output` | **必检** | 始终 |

> 13 个必检节点各建 1 个 `engine/flow/node-spec/<phase>/<step-id>.yaml`；8 个 N/A 节点只写 `status:not_applicable` + `reason`，不建 node-spec。`validate-mandatory.py` / `validate-state.py` 必须能区分「N/A 有理由」与「未处理」。

---

## 6. Gate 1 工程最小集

| 工作 | 落点 | 复用 | P50 |
|:--|:--|:--|--:|
| 13 个 node-spec + 检查器 | `engine/flow/node-spec/04|05/*.yaml`；优先复用 `doc_lint.py` / `validate-state.py` / `validate-artifacts.py` | M1 的 03 节点 schema | 6 |
| driver 扩展 3→13 | `tools/gate/g1/`（或复用 `tools/gate/g0/g0-driver.ps1`）；补 `team-code` / `step-3-5` 执行器、重试/失败分类 | G0 driver | 3.5 |
| 硬断言接线 | `resume --assert` 默认 `fast`；`--slow` 接 `npm run build` + 真 API | M2a `api-verify.ps1` | 1.5 |
| 软断言 | 仅 `04/step-1-task-list`、`05/step-4-output` 两个节点；独立上下文 judge + rubric JSON | 交叉审查协议 | 2.5 |
| 宿主接线 | `05/step-3-5` 调用 `host-manager.ps1` 拉起/复用 8080/6337 | P0.4 | 1 |
| checkpoint 真实项目化 | 任务清单声明文件 + state/ACTIVE + hash；`restore --dry-run`；`resume --from` | G0 checkpoint | 1.5 |
| 验收 harness / 回归 / 文档 | `segment_complete` / `segment-runs` / `interventions` / `activity`；8 项回归复跑 | P0.3 | 1 |
| **合计** | | | **≈17（14–20）** |

不做：全量 21 node-spec；全节点软断言；06 自动化；写用例隔离。

---

## 7. WBS 与估时

| WBS | 工作包 | 内容 | P50 |
|:--|:--|:--|--:|
| 1 | 口径与台账 | Gate 1 范围、样本冻结、roadmap 台账同步 | 0.5 |
| 2 | node-spec 13 个 | 判据、检查器、pack_inputs、hash | 6 |
| 3 | driver 扩展 | 13 节点调度、STOP、重试、失败分类 | 3.5 |
| 4 | 双轨断言 | 硬断言 `fast/slow` + 2 个软断言节点 | 4 |
| 5 | checkpoint / harness | 真实项目 checkpoint、CSV、3 次计数 | 2.5 |
| 6 | 回归与文档 | 8 项回归、审计、回退演练、文档 | 0.5 |
| **合计** | | | **≈17** |

> **P80 不承诺**：本任务书只给 P50；**累计 25 人日为硬止损**，到点未通过即 Gate 1 No-Go，不追加预算、不按 P80 放宽。
> Gate 0 已消耗：P0 实测 0.83 人日；G0 未在结果中单列人日，按 Gate 0 任务书上限 8 计。
> 业务迭代（样本 A 的 3–4 h）单独记账，不计入本表；若把业务工时计入，Gate 1 必然被误判超限。

---

## 8. 运行步骤（1 次干净 04→05）

### 8.1 前置

1. 新建 0003 迭代（`2026-12-XX-00X-数据源列表可读性`），完成 01→03。
2. 按 `complexity-scoring.md` §二初始化 04/05 全部节点 `mandatory`；本样本 13 个必检、8 个 N/A。
3. 确认 `ACTIVE` 指向该迭代；无 open defect / pending blocker；任务清单未确认。
4. 记录 `.codex` 真实 state/ACTIVE 哈希；`STATE_APPLY_ROOT` 指向 Gate 1 独立证据根。

### 8.2 04→05

| 步 | 动作 | 通过证据 |
|:--:|:--|:--|
| 1 | `resume --json` → `04/step-1-task-list` | 只读；next 正确 |
| 2 | 生成/审查任务清单 | `step-1-task-list` / `step-1-5-review` 完成 |
| 3 | 到 `04/step-1-6-user-confirm` **STOP**，生成审批摘要 | `scheduled_gate=true`、`blocking=true`、`type=approval`；摘要完整 |
| 4 | 用户真实批准（非测试代填）→ `intervention-resolve` → 完成 1-6 | 审批证据完整 |
| 5 | `04/step-3-team-code`：只改 2 个 AC 涉及的文件 | 变更文件 ⊆ 任务清单；checkpoint |
| 6 | `step-5-6-complexity-actual` / `step-7-code-review` | 完成 + 审查记录 |
| 7 | `phase-advance` 05；`step-0-baseline-05` / `step-0-frontend-build` / `step-0-5` | 构建退出 0；0-6 N/A + reason |
| 8 | `step-1-generate-cases` / `step-3-execute` | 用例覆盖 AC-1/AC-2；结果 pass |
| 9 | `step-3-5-real-link`：host-manager 拉起/复用 8080/6337；真调 `PagedListDto` | 页面可达、API 真返回；**不 dry-run** |
| 10 | `step-4-output` + `segment-complete` | `result=pass`、`no_repair=true`、`no_rollback=true`、`consecutive_count=1` |

### 8.3 证据

- `runtime/metrics/segment-runs.csv`：1 行，`reset_count=0`。
- `runtime/metrics/interventions.csv`：`scheduled_gate` 1 条；非计划介入 ≤1。
- `runtime/metrics/activity.jsonl`：每 60 秒心跳，带 `command_id`。
- `runtime/m2b-gate1/runs/<run_id>/`：审批摘要、checkpoint、日志、断言 JSON。
- 真实 `.codex` state/ACTIVE 前后哈希一致；业务源码变更仅限样本文件。

---

## 9. 验收判据

| 判据 | 通过条件 |
|:--|:--|
| 闭环次数 | 1 次干净 `04→05`；`segment-runs.csv` `pass` |
| 连续性 | `consecutive_count=1`、`reset_count=0`；运行期间无人工修复、无 `step-reset`、无 engine patch |
| 人工介入 | 非计划介入 ≤1 次，且仅 `clarify` / `risk_accept`；`scheduled_gate` 单列、不计入 |
| 强制节点 | 13 个 `completed`；8 个 `not_applicable` + reason |
| blocker | `blockers[]` 为空 |
| 事件/CSV | `segment_complete` 事件与 CSV 一致 |
| 真链路 | `05/step-3-5` 真跑；8080/6337 启动/复用成功；失败即该次失败，不得人工恢复后改记 pass |
| 只读 | 样本验证不含保存/停用/清理/造数；无写库 |
| 边界 | 无后端/SQL/DB 变更；无 ADDED 文件；业务源码变更 ⊆ 任务清单 |
| 状态一致 | state / `ACTIVE` / 产物三方一致；真实 `.codex` 未被改写 |
| 软断言 | 2 个节点输出独立 judge JSON；`critical` 阻断；误报 >1/3 关闭阻断权并登记 |
| 回归 | §1.2 八项全绿 |
| 预算 | 累计 M2b 工程人日 ≤25；业务迭代工时单列 |

最终验收必须是一次**干净闭环 1/1**：从 `04/step-1-6` STOP 到 `segment-complete` 之间无修复、无 `step-reset`、无 engine patch。开发期失败可修，但修复后必须从头重跑，不能把修复后的运行伪装成连续通过。

---

## 10. 止损与回退

### 10.1 立即 STOP

| 触发 | 动作 |
|:--|:--|
| 累计 M2b 工程人日 >25 仍无 1 次干净通过 | Gate 1 No-Go，停止 M2b |
| 8080/6337 启动或健康探测失败 | 写 `host-failure.json`，该次不得计 pass |
| state 写锁残留 / 连续写需等待 60s / 锁持有者不可识别 | STOP，不进入下一 node |
| 真实 `.codex` state/ACTIVE 被修改，或 state 校验失败 | 判定状态污染，STOP |
| checkpoint hash 不一致 / restore 失败 / resume 重跑已完成 node | 判定不可恢复，STOP |
| 1-6 未获批准却继续执行，或摘要缺必填项 | 判定 gate 失效，STOP |
| 业务源码越界 / 新增文件 / 后端或 SQL 变更 | 判定越界，STOP |
| 样本验证触发写库 | 判定违反只读红线，STOP |
| 门禁被绕过且无审计条目 | 判定门禁失效，STOP |
| 同一候选连续 2 次闭环失败 | Gate 1 No-Go |

### 10.2 回退顺序

1. 关闭 driver feature flag，不再产生新写入。
2. 从修改前快照恢复引擎文件；node-spec 保持惰性数据，不批量迁移 state。
3. 从 checkpoint 恢复 state/ACTIVE；不依赖 git（0003 非 git）。
4. 停止仅由本次启动的 8080 进程；6337 系统进程保持不动。
5. 写停止报告；不 commit、不 push、不进入 M2b 全量。
6. 按 `engine/governance/evolution-safety.md` 完成四件套：修改前快照、变更影响声明、改动清单、收口验证。

---

## 11. Go / No-Go

| 结论 | 条件 |
|:--|:--|
| **Go** | 1 次干净 `04→05`；13 必检 + 8 N/A；无修复/reset/patch；非计划介入 ≤1；真链路通过；只读无写库；无越界；回归全绿；累计 ≤25 人日；用户确认 |
| **No-Go** | 任一止损命中；25 人日到点仍无干净通过；出现 ADDED / 后端 / SQL / DB / 写库；无法证明无污染；checkpoint 不可恢复 |
| Go 后动作 | 进入 Gate 2 的立项与估时（第 2 个真实迭代）；**不自动启动 M2b 全量** |
| No-Go 后动作 | 回退现有 skill 工作方式；保留证据与结论；不启动 M3/M4 |

---

## 12. 已确认口径（2026-12-07）

| # | 事项 | 结论 |
|:--:|:--|:--|
| 1 | Gate 1 立项 | 用户批准 |
| 2 | Gate 1 样本 | 数据源配置列表「更新时间列 + 空态」；只读、纯前端、无 ADDED |
| 3 | 节点策略 | 只补样本触发的 13 个；8 个 N/A + reason；不一次补 21 个 |
| 4 | 预算 | 增量 14–20 人日（P50 ≈17）；累计 25 人日硬止损；业务迭代工时单列 |
| 5 | 首轮边界 | 排除后端/SQL/DB、ADDED 文件、写库用例 |
| 6 | 日志页 | `REQ-012-F` 留 Gate 2/3；需先做 `REQ-012-B`，不进 Gate 1 |
| 7 | Gate 0 状态 | D-1 已关闭；driver 在 `tools/gate/g0/`；`roadmap-status.csv` 待同步 |
| 8 | 不做 | 06 自动化、M3/M4、七阶段改造、历史 state 批量迁移 |

---

## 13. 下一步

0. ~~补 gate 套件告警~~ **已完成（2026-12-07）**：`scripts/run-gate-tests.mjs` 增加 `[HOST-MODE]` 告警；快照/影响声明见 `runtime/snapshots/2026-12-07-m2b-gate1-pre/`。
1. ~~同步台账~~ **已完成（2026-12-07）**：`roadmap-status.csv` 与 roadmap §4/§5 已改为「M2b=Gate 0 Go；Gate 1 已立项、样本 A」。
2. ~~复跑 §1.2 八项~~ **已完成（2026-12-07）**：八项全绿（结果见 §1.2 注）。
3. ~~在 0003 新建 Gate 1 样本迭代，完成 01→03~~ **已完成**：`2026-12-07-004-数据源列表可读性`。
4. ~~按 `evolution-safety.md` 做四件套与快照，实施 §6 最小集~~ **已完成（2026-12-07）**：node-spec 13 个、`g1-driver.py`、`step-na`/`append-steps`、`cmd_exit`/`judge_json`。
5. ~~执行 §8 的 1 次干净 `04→05`，按 §9 验收~~ **已完成（2026-12-08）**：`SR-G1-2026-12-07-004-1` `pass`，13 节点 41 条判据全 pass。
6. ~~Gate 1 评审~~ **已判定 = Go**（2026-12-08）：Go ⇒ 下一步是 Gate 2 立项与估时；**不自动启动 M2b 全量**。残留 5 项（人日未计量 / slow 证据拼接 / checkpoint 未项目化 / 门禁回归抖动 / build slow 已关闭）随 Gate 2 一并处理。
