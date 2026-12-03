# M1 baseline 回算证据 · 2026-12-02-003

> 目的：补全 `pilot-baseline.csv` 的两个 `unknown`；不新增 baseline 迭代，不启动试点。
> 结论：历史会话时间戳足以回算，原 baseline 行原位更新。

## 输入源

| 源 | 位置 | 用途 |
|:--|:--|:--|
| 会话转录 | `C:\Users\pongsan\.codebuddy\projects\e-SJYL-三佳工程-master-pre-branches-dev-0003专病中心管理系统\f3794e8b-8963-494e-8115-bf40d416c983.jsonl` | 用户输入、首个 `function_call`、返工时间窗 |
| state | `.codebuddy/skills/iteration-workflow/runtime/2026-12-02-003-基线口径分段与类型落账.state.yaml` | 03 阶段边界；`completed_at=2026-12-02T15:15` |
| 02 评审 | `docs/iterations/2026-12-02-003-基线口径分段与类型落账/02-需求评审/02-需求评审.md` | 4 问一次收敛；AC-3/AC-4 后续修订 |
| 03 方案 | `docs/iterations/2026-12-02-003-基线口径分段与类型落账/03-技术方案/03-技术方案.md` | 试算修正与 AC-3/AC-4 最终口径 |
| 05 报告 | `docs/iterations/2026-12-02-003-基线口径分段与类型落账/05-测试验证/05-测试验证报告.md` | 13 通过 / 1 静态验证 / 0 失败 / 0 缺陷 |
| 07 报告 | `docs/iterations/2026-12-02-003-基线口径分段与类型落账/07-迭代回顾/07-迭代回顾报告.md` | 问题清单与返工分类 |

## 回算口径与结果

| 指标 | 值 | 计算依据 |
|:--|:--:|:--|
| `human_questions_to_first_action` | `1` | 03 阶段开始后，`14:56:10` 用户输入「继续 03」；`14:56:15` 首个 `function_call` 为 `Read phase-03.md`。后续 `请继续` 发生在限流之后且首个动作已完成，不计数。 |
| `context_rework_minutes` | `5.7` | `15:04:43` / `15:05:47` 试算实测枚举 9/25 行无类型；按原实现「无类型整行不进样本」会令 log n 5→2、分位全 null。返工窗口取 `15:05:47` 试算完成 → `15:11:29` 方案/AC 修订完成 = `342s ≈ 5.7min`；此前探索不计入返工。 |
| `acceptance_miss_count` | `0` | 05 为 13 通过 / 1 静态验证 / 0 失败 / 0 缺陷；未发现验收漏判。 |
| `acceptance_false_positive_count` | `0` | 03 的 AC-3「unmapped 为空」在验收运行前已自纠为 `Σtypes=n`，未产生误判结果。 |
| `acceptance_rework_count` | `0` | 03/04 各有一次方案内修正；03 修正发生在验收前，04 为指标自引用修正，均不计入验收返工。 |
| `criteria_maintenance_minutes` | `0` | baseline 无 `node-spec` 机器判据，03 沿用人工审查；无独立判据维护工时。 |

## 排除项

- 03 交叉审查 Agent 连接中断后重派（约 3min）属于基础设施失败，不是上下文缺失。
- 04 首次全量 refresh 暴露「本迭代自包含」后增加自排除（07 记为约 20min）不在 `03/step-2-output` 范围内，未计入本行。
- 不把 `unknown` 按 0 补齐；本次所有补全值均有会话时间戳或验收报告证据。

## 结论

baseline 行的两个 unknown 已可靠回算，可用于后续 pilot 对比；本次不需要补跑新的 baseline 迭代。
