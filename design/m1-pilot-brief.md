# M1 单节点试点 Brief

> 用途：新会话执行入口。只带这一份 + 两份上游文档即可开工。
> 上游：`engine-evolution-roadmap.md` v3 · `m1-resume-contract.md` v3
> 状态：**待执行**（设计已冻结，不再扩范围）

## 0. 一句话

只验证一件事：在 **03 技术方案** 的 `step-2-output` 节点上，用机器判据 + 最小上下文包，能否**净减少**人工提问、上下文返工和验收漏判。

## 1. 冻结范围

| 项 | 决定 |
|:--|:--|
| 试点节点 | `03/step-2-output`（产出技术方案文档） |
| 断言层级 | 只做 `fast`；`--slow` 不启用 |
| 判据存放 | `engine/flow/node-spec/03/step-2-output.yaml` |
| state 变化 | 只读求值，不写 state / ACTIVE / snapshots / events |
| 扩展命令 | `resume --assert` / `resume --pack`，不新建命令 |
| 迭代数量 | 3 个真实迭代 |
| 工期 | 3–5 人日 |

**不做**：七阶段改造、01/05 节点、driver、LLM-judge、自愈、历史回放、M3/M4。

## 2. 必读材料

1. `engine-evolution-roadmap.md`：§0.1 定位与停止规则、§4 投资顺序、§5 M1。
2. `m1-resume-contract.md`：§2 判据 schema、§3 检查器与写根、§7 验收 T1–T12。
3. `engine/flow/phase-03.md`：`step-2-output` 的产物与模板。

不需要重读评审历史；裁决已记录在 roadmap §9。

## 3. 执行顺序

### Step 0 · 记录 baseline（0.5 天）

选 1 个真实迭代，按现有 skill 方式跑完 03/`step-2-output`，记录：

- 到第一步动作的人工提问次数
- 上下文缺失导致的重复读取/返工人时
- 验收漏判/误判次数
- 维护 03 判据的人时（baseline 可记 0 或人工检查耗时）

落盘：`runtime/metrics/pilot-baseline.csv`（`mode=baseline`）。

### Step 1 · 写 node-spec（0.5 天）

只建一个文件：

```yaml
# engine/flow/node-spec/03/step-2-output.yaml
step_id: step-2-output
version: 1
artifact: docs/iterations/{iteration_id}/03-技术方案/...
exit_criteria:
  - id: ec-file
    desc: 产物存在
    check: file_exists
    args: { path: "{artifact}" }
  - id: ec-anchor
    desc: 必需章节齐全
    check: has_headings
    args: { path: "{artifact}", headings: [...], mode: all }
pack_inputs:
  - path: ...
```

产物路径必须以 `phase-03.md` 的实际约定为准，不能照抄示例。

### Step 2 · 实现 `resume --assert` / `--pack`（2 天）

- 默认 `fast`；不实现 `--slow` 的分支可以显式报错，禁止静默忽略。
- `--assert` 输出人读 + JSON；`unconfigured/stale/missing` 与 `skipped/not_run` 分离。
- 只读控制面；写入保护按契约 §3。

### Step 3 · 历史回放 dry run（0.5 天）

拿 1 个已完成的历史 03 节点跑 `--assert`：

- 不写 state；
- 验证判据能识别“产物缺失 / 章节缺失 / hash stale”；
- 记录误判。

### Step 4 · 3 个真实迭代（1–1.5 天）

每个迭代记录 `mode=pilot` 的同一组指标；同时记录 `criteria-maintenance.csv`。

### Step 5 · Go / No-Go（0.5 天）

写一页结论：baseline vs pilot。只给“继续评估 M2a / 停止”两个结论。

## 4. 指标与落盘

| 指标 | 来源 | 用途 |
|:--|:--|:--|
| 下一步提问次数 | `pilot-baseline.csv` | 主收益 |
| 上下文返工人时 | `pilot-baseline.csv` | 主收益 |
| 验收漏判/误判 | `pilot-baseline.csv` | 质量红线 |
| 判据维护人时 | `criteria-maintenance.csv` | 成本 |

**净收益 = 节省的沟通/返工人时 − 判据维护人时。**

## 5. Go / No-Go

全部满足才继续：

- 提问次数下降 ≥50%；
- 误判/漏判返工 ≤1 次；
- 净收益 > 0；
- 可一键回退，无需迁移存量 state。

任一不满足：停止，保留现有 skill，不进入 M2。

## 6. 回退

删除 `engine/flow/node-spec/03/step-2-output.yaml`，`resume` 无参数行为保持不变；因 `--assert` 不写 state，无需回滚数据。

## 7. 新会话开场提示词

```text
按 M1 单节点试点执行，先读：
d:\sj-skills\iteration-workflow-engine\design\m1-pilot-brief.md

范围：只做 03/step-2-output；只做 fast；先记录 baseline，再实现 node-spec 与 resume --assert/--pack。
不要扩到七阶段、M2、M3；不要写 state；遇到范围外需求先停下问我。
```

## 8. 禁止事项

1. 不因“顺便”给 01/05 节点配判据。
2. 不把 `--assert` 做成写缓存/写审计。
3. 不把 M1 试点通过解释为“可以上 driver”。
4. 不用“感觉更顺”替代 baseline 对比。
