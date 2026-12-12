# M2b 批次 4 结果 · 最小 headless driver（4.1–4.5）

> 状态：**部分完成**（4.1–4.4 达成；4.5 未达成）｜日期：2026-12-12
> 上游：`design/m2b-batch4-brief.md`（已批准）· `design/m2b-full-scope-decision-2026-12-11.md` §4.2 · `design/m2b-batch-tracker.md` 批次 4
> 样本：`2026-12-12-001-同步日志前端日志页`（REQ-012-F，用户 2026-12-12 拍板）

## 结论摘要

- **4.1–4.4 达成**：`tools/gate/g4/g4-driver.py` 实现 `resume → pack → worker → assert → step-complete → checkpoint → next`、
  事件流、人审点 STOP + A6 20 字段审批摘要、独立 judge、`--from` 断点续跑；夹具实测 STOP/续跑/通过链/judge 全部按设计工作。
- **4.5 部分达成**：真跑 `G4-2026-12-12-003` 在首个业务节点失败（worker 1270 s 输出工具轨迹、零产物）；
  **方案 A（收紧约束）后 `-004` 成功**：worker 自动产出 3 份 04 产物、全部断言通过，并按设计 **STOP 在人审点**
  `04/step-1-6-user-confirm`（rc=10）。门后 04 与 05 段待批准续跑。
- **根因判定**：不是 `runner.js` 通道问题（P0 spike 6/6 通过），而是**生产层契约不成立**——当前默认模型
  （`crowllm/step-5-preview:free`）在长任务上不遵守「只输出 JSON」的强约束，且单节点耗时 21 min 量级。
- **回写口径**：验证窗内改了 2 次 `tools/gate/g4`（解码崩溃 / 阶段取值）⇒ 如实记 `engine_patch=true`，
  `current_streak` 保持归零；`consecutive_count` 冻结 3 不动。

## 一、四项 AC 对照

| AC | 判据 | 结果 | 证据 |
|:--|:--|:--:|:--|
| 4.1 | 单区段自动推进（resume→…→next 循环 + 事件） | **达成** | `runtime/g4-tests/.../T5..T14`：assert→step-complete→checkpoint→node_done 全链；`events.jsonl` 13 类事件 |
| 4.2 | `04/step-1-6` 自动 STOP + A6 摘要 | **达成** | `runs/T1-dry/approval-summary.json`（20 必填 + 3 扩展字段）、`intervention-request.json`、`.md` |
| 4.3 | 独立 judge（只收 pack/rubric，输出 JSON） | **达成** | `runs/T12-judge/judge/05-step-3-execute.json`：`class=ok`、`verdict=fail/67`（与生产者不同进程、cwd 隔离） |
| 4.4 | `resume --from` 断点续跑 | **达成** | `runs/T4-resume`（越过人审点续跑）、`runs/T5-from`（`--from 05/step-3-execute`） |
| 4.5 | 1 次 `04→05`，介入仅 `scheduled_gate` | **部分达成** | `runs/G4-2026-12-12-004`：3 个真实 04 节点自动产出并通过断言，**按设计 STOP 在 `04/step-1-6`**（rc=10）；门后 04 与 05 段待批准后续跑 |

## 二、真跑三次尝试（如实记录）

| # | run_id | 结尾 | 分类 / 原因 |
|:--:|:--|:--|:--|
| 1 | `G4-2026-12-12-001` | 15m13s 崩 | `taskkill` 输出 GBK 被严格 utf-8 解码 ⇒ `UnicodeDecodeError`（工具缺陷，非样本问题） |
| 2 | `G4-2026-12-12-002` | 1s 停 | `resume` 载荷键名是 `phase` 而我读 `current_phase` ⇒ 每节点误走阶段边界 |
| 3 | `G4-2026-12-12-003` | 21m23s 停 | worker 1270 s 输出工具轨迹不成 JSON ⇒ `worker-no-json-in-answer`；零产物 |
| 4 | `G4-2026-12-12-004` | **43m12s，STOP 在人审点** | **收紧约束后有效**：worker 依次产出 `04-开发任务清单.md`（10.9 KB）/ 审查 / 交叉审查，3 节点全过断言 → `STOP@04/step-1-6-user-confirm(scheduled_gate)`，rc=10 |

> 1/2 两次在「无产物、无 state 变更」时即中止，故不计入区段尝试；3 为正式验证窗（HEAD `c8199a9`）。

## 三、为什么 4.5 不可达（证据链）

| # | 事实 | 证据 |
|:--:|:--|:--|
| F-1 | 通道本身可用：读 pack → 返回契约 JSON，3 连跑 6/6 稳定 | `tools/gate/g4-spike/out/spike-result.json` |
| F-2 | 业务节点耗时远超预期（1270 s，且未收敛） | `runs/...-003/logs/04-step-1-task-list.log`（`duration_ms=1268776`） |
| F-3 | 同一任务下模型输出「工具调用 XML」而非 JSON | 同上 `result` 字段内容 |
| F-4 | 零产物：`04-开发任务清单.md` 未生成 | `docs/iterations/2026-12-12-001-…/` 仅 01/02/03 |
| F-5 | 分类器工作正常（不是静默假绿） | `driver-summary.failed[0].kind = worker-no-json-in-answer` |

## 四、红线与预算

| 项 | 结果 |
|:--|:--|
| R-1 driver 不直写 state | 遵守：全部经 `state-apply step-complete/phase-advance` |
| R-2 不自建/自删 bypass | 遵守：标记由用户手建（`ttlMinutes=480`） |
| R-3 不改 0003 业务代码 | 遵守：本轮唯一 0003 侧写入是样本迭代文档 01–03 与 state/ACTIVE |
| R-4 不回写历史 `engine_patch` | 遵守：`SR-G3`/`SR-G4` 两行未动 |
| R-5 不跨单位相加 | 遵守：本表只用人日与墙钟分列 |
| R-6 验证窗零引擎改动 | **未遵守**：窗内 2 次工具修复（见「回写口径」），如实记 `engine_patch=true` |
| 预算 | P50 已用 ≈ **3.0 人日**（spike 0.5 + driver 骨架/judge/resume 2.5）；未超 12 上限 |

## 五、下一步（需用户拍板）

| 方案 | 内容 | 代价 / 风险 |
|:--|:--|:--|
| A | **换更强模型或给 worker 加「单文件、单产物、禁探索」硬约束**后重跑 4.5 | 1 次真跑 ≈ 30 min；不保证一次成功 |
| B | **拆节点粒度**：把 04/step-1-task-list 拆成「读样本 → 写骨架 → 补表格」三个子任务，逐段断言 | 需扩 node-spec 或 driver 支持子任务，工程 1–2 人日 |
| C | **接受现状，M2b 结论降级为「人机协作 + 断言编排」**（按 roadmap 证伪条款） | 零额外成本；4.5 永久未验 |

## 六、证据索引

| 物 | 路径 |
|:--|:--|
| driver | `tools/gate/g4/g4-driver.py`（HEAD `c8199a9`） |
| spike | `tools/gate/g4-spike/`（脚本 / pack / 正负向 JSON） |
| 夹具固件 | `runtime/g4-tests/root/`（gitignore） |
| 真跑证据 | 0003 `runtime/m2b-b4/runs/G4-2026-12-12-00{1,2,3}/` |
| 回归 | CodeBuddy 110/110 ×2 · Codex 134/134 ×2（`--ide codex`）· state 115/116（T20c 既有）· 实例 116/116 · node-spec 22/0 · audit ERR 0 |

## 七、续跑指令（下次会话直接照抄）

人审点批准已登记（`by=ide`，2026-12-12，原话「批准，继续 04 门后 + 05」，store 在 0003 `runtime/m2b-b4/approvals/2026-12-12-001-…json`）。

```bash
# 1) 续跑 04 门后（team-code / 复杂度 / 代码审查），预计 45–60 min
python tools/gate/g4/g4-driver.py --project-root "<0003>" \
  --state-apply "<0003>/.codebuddy/skills/iteration-workflow/scripts/state-apply.py" \
  --engine-root "D:/sj-skills/iteration-workflow-engine" \
  --worker real --worker-timeout-sec 1800 --resume --run-id G4-2026-12-12-005
# 2) 若停在 rc=12（phase-steps-missing）：先 append 05 的 9 个 step，再 --resume 继续 05
python "<0003>/.codebuddy/skills/iteration-workflow/scripts/state-apply.py" append-steps \
  --steps "step-0-baseline-05|M1 基线记录|pending|true;step-0-frontend-build|前端构建验证|pending|true;step-0-5|合规检查|pending|true;step-0-6-backend-sql-smoke|后端真库冒烟|pending|true;step-1-generate-cases|自动生成测试用例|pending|true;step-2-user-review|用户审核用例|pending|false;step-3-execute|自动执行用例|pending|true;step-3-5-real-link|真链路全页面矩阵|pending|true;step-4-output|生成测试报告|pending|true"
```

## 八、变更记录

| 日期 | 变更 |
|:--|:--|
| 2026-12-12 | 建文件：4.1–4.4 达成 / 4.5 未达成；三次尝试与根因证据；下一步 A/B/C 待拍板 |
