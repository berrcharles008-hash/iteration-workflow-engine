# M1「判据化试点」立项/收口单（追溯版 · 2026-12-03）

> 状态：**done（2026-12-03）**——试点 3/3 完成，Go/No-Go = 继续评估 M2a。
> 说明：本单为**补记**。试点先于立项单执行；现按既有证据回填，不新增范围、不重跑试点。
> 定位：roadmap §4/§5 的单节点试点；不改造七阶段；**不作为 driver 依据**。

## 1. 结论

批准并完成 M1：`03/step-2-output` 单节点、`fast` 断言层、3 个真实迭代（`2026-12-03-001/002/003`）。四项毕业判据全部满足；净收益为正但幅度小。

## 2. 上游

| 文件 | 作用 |
|:--|:--|
| `engine-evolution-roadmap.md` §5 M1 | 里程碑定义 / 毕业判据 |
| `m1-pilot-brief.md` | 范围冻结 / 执行顺序 |
| `m1-resume-contract.md` | `resume --assert/--pack` 接口契约 |
| `m1-backflow-result-2026-12-03.md` | 代码 / 判据 / 回归回流结果 |

## 3. 范围冻结

- 节点：仅 `03/step-2-output`。
- 判据：`engine/flow/node-spec/03/step-2-output.yaml` v1（hash `18930f0e`），2 条 fast 断言（`ec-file` / `ec-anchor`）。
- pack 输入：01 需求记录 + 02 需求评审 + `project/project.manifest.yaml`。
- 只读：state 不回写；`--slow` 不启用。
- 不做：七阶段改造、01/05 节点、driver、LLM-judge、M2b。

## 4. 交付物

| 交付物 | 落点 |
|:--|:--|
| 判据定义 | `engine/flow/node-spec/03/step-2-output.yaml` |
| 断言 / 上下文包 | `scripts/state-apply.py`（`resume --assert/--pack`） |
| 回归 | `scripts/run-state-tests.py` T30–T37 |
| baseline + pilot 数据 | `design/m1-evidence/pilot-baseline.csv` |
| 判据维护成本 | `design/m1-evidence/criteria-maintenance.csv` |
| 历史回放 | `design/m1-evidence/pilot-replay.md` |
| Go/No-Go | `design/m1-evidence/m1-gonogo-2026-12-03.md` |

## 5. 试点数据

| iteration_id | mode | questions | rework min | miss | false pos | accept rework | criteria min |
|:--|:--|--:|--:|--:|--:|--:|--:|
| `2026-12-02-003` | baseline | 1 | 5.7 | 0 | 0 | 0 | 0 |
| `2026-12-03-001` | pilot | 0 | 4.0 | 0 | 0 | 0 | 0 |
| `2026-12-03-002` | pilot | 1 | 5.0 | 0 | 0 | 0 | 0 |
| `2026-12-03-003` | pilot | 0 | 6.0 | 0 | 0 | 0 | 0 |

## 6. Go / No-Go

| 判据 | 数据 | 判定 |
|:--|:--|:--:|
| 提问次数下降 ≥50% | baseline 1 → pilot 0/1/0（均值 0.33），下降 66.7% | ✓ |
| 误判/漏判返工 ≤1 | 3 个 pilot 的 miss / false positive / accept rework 全 0 | ✓ |
| 净收益 > 0 | 提问节省 + 返工节省（≈2.1 min）− 判据维护 0 = 正 | ✓（幅度小） |
| 可一键回退 | 删除 03 node-spec 即回退；`resume` 无参行为不变；无 state 迁移 | ✓ |

结论：**继续评估 M2a**。数据局限：baseline n=1 为会话回算，pilot n=3；收益幅度小，扩节点前需再验证可复制性。

## 7. 回退

删除 `engine/flow/node-spec/03/step-2-output.yaml`；`resume` 无参数行为不变；`--assert` 只读，无 state 回滚需求。

## 8. 立项信息

| 项 | 值 |
|:--|:--|
| 编号（补记） | `M1-2026-12-03` |
| 状态 | done |
| 证据 | `design/m1-evidence/`（含 MANIFEST.sha256） |
| 关联里程碑 | M1=done；M1-BACKFLOW=done；M2a=done；M2b=not started |