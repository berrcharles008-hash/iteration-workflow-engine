# M2b Gate 2 人日台账（补登依据 + 结算口径）

> 建立：2026-12-08｜任务书：`design/m2b-gate2-brief.md` §3.2（D1-A 双口径）/ §6.1（R1）
> 唯一数据源：`{0003}/.codebuddy/skills/iteration-workflow/runtime/metrics/gate-effort.csv`（append-only）
> 本文件只记**补登依据与结算方法**，不复制数值；数值以 CSV 为准

## 一、字段口径

| 字段 | 取值 | 约束 |
|:--|:--|:--|
| `gate` | `Gate0` / `Gate1` / `Gate2` | — |
| `wbs` | `hist` 或 `WBS1..WBS6` | `hist` = 历史补登 |
| `item` | 工作包名（≤60 字） | 与任务书 §7 WBS 同名 |
| `start_at` / `end_at` | `YYYY-MM-DDTHH:MM` | 收工行须双填 |
| `hours` | **人日**（1 人日 = 8 人时），2 位小数 | 未知填 `unknown`，**禁止按 0 补齐** |
| `basis` | `measured` / `estimated` | 实跑计时 = measured；事后推算 = estimated |
| `note` | 依据或异常说明 | — |

> ★ **两种口径不可直接比较**：`estimated` 行是**人日工程估时**（P50 计划值），`measured` 行是**实际墙钟**（本机 Agent 辅助执行）。
> Gate 2 的 6 个 WBS 全部记 `measured`，合计 ≈0.8 人日，远低于 P50 5.0 —— 说明「估算按人类工程速度、实测按辅助执行」两个尺度不同。
> 因此 D1-A 的判据 B（≤7 人日）用 `measured` 判「本轮花掉多少」，判据 A（累计 ≤25）用 `measured` 判「实花」，两者都偏宽松；
> 若要让 25 人日真正约束「人类等效投入」，应改用 `estimated` 行求和（Gate 0/1 已有，Gate 2 需另补估算行）。**此差异已在 Gate 2 结果文档单列，不在本台账内擅自换算。**

> 登记规则：每个 WBS **开工写一行（`end_at`/`hours` 空）**，收工回填同一行。不做事后整段推算。

## 二、D1-A 止损计算（2026-12-08 裁决）

| 判据 | 公式 | 上限 |
|:--|:--|:--|
| A（累计） | `Σ hours where basis=measured`（含 Gate 0/1 中标记 measured 的部分） | ≤25 人日 |
| 缺失率 | 每个 WBS **必须**有 1 行 `estimated` + 1 行 `measured`（双行制） | 缺 `estimated` ⇒ 判据 A `undetermined` |
| B（本轮） | `Σ hours where gate=Gate2` | ≤7 人日 |

结算（当前值）：

```bash
python - <<'PY'
import csv,collections
p=r"E:\SJYL\三佳工程\master-pre\branches\dev\0003专病中心管理系统\.codebuddy\skills\iteration-workflow\runtime\metrics\gate-effort.csv"
rows=list(csv.DictReader(open(p,encoding="utf-8-sig")))
meas=[float(r["hours"]) for r in rows if r["hours"] and r["basis"]=="measured"]
est =[float(r["hours"]) for r in rows if r["hours"] and r["basis"]=="estimated"]
print("measured=%.2f estimated=%.2f est_ratio=%.0f%% 累计(measured+est)=%.2f" %
      (sum(meas),sum(est),100*len(est)/max(1,len(meas)+len(est)),sum(meas)+sum(est)))
PY
```

> 口径提醒：`estimated` 与 `measured` **不相加**用于判据 A（A 只认 measured）；两者之和仅作参照。这与 Gate 1 结果剔除「人日未计量」的处理一致。

## 三、历史补登依据（Gate 0 / Gate 1，均 `estimated`）

| 行 | 数值 | 依据 | 可信度 |
|:--|--:|:--|:--|
| Gate0 | 8.83 | P0 实测 0.83 人日（`design/m2b-gate0-p0-result.md`）+ G0 按 Gate 0 任务书上限 8（G0 结果未单列人日） | 中：G0 部分为上限推估，非实测 |
| Gate1 | 17.00 | Gate 1 任务书 §7 P50 ≈17（区间 14–20）；实测仅有业务工时 0.8 h（`2026-12-07-004` 05 报告）与运行窗 12-07T18:23 → 12-08T09:15 | 低：未逐工作包计量，正是残留 1 的成因 |

补登**不伪造 measured**：两行统一 `basis=estimated`，`note` 写明推算来源。若后续能从会话时间戳还原逐工作包工时，另起新行并保留原行（append-only，不覆盖）。

## 四、当前状态（随 WBS 推进更新）

| WBS | 状态 | 人日 | 依据 |
|:--|:--|--:|:--|
| WBS1 口径与台账 | 已完成（2026-12-08） | 0.50 | 实测：brief 定稿 + 四项裁决落档 + 台账建表 + Gate0/1 补登（含开工八项回归 10:38–10:52） |
| WBS2 driver 改造 | 已完成 | 0.10 | `--strict` 冒烟 rc=3；`--run-root`/`--nodes`/`--expect-nodes` 生效 |
| WBS3 node-spec 5 个 + 2 脚本 | 已完成 | 0.20 | node-spec 19 files / 0 error；实测 `.Web.sln` 构建 rc=0 / 50s |
| WBS4 checkpoint | 已完成（实现 + 冒烟） | 0.10 | `snapshot` rc=0 / `restore --dry-run` 三类 diff / 缺 `--dry-run` rc=2 |
| WBS5 真链路扩用例 | 已完成 | 0.20 | 部署面 `-CaseJson` 实测 1/1 PASS（5 断言，2.5s） |
| WBS6 回归与收口 | 已完成 | 0.50 | state 97/97 · gate 103/103 + 127/127 · audit ERR0/WARN70 · node-spec 19/0 · mandatory 16/16 · host 7/7 |
| **合计（Gate 2 增量）** | | **1.60** | 全部 `measured`；P50 估算 5.0 |

### 四.1 结算结论（2026-12-08）

| 判据 | 值 | 判定 |
|:--|:--|:--|
| 判据 B（Gate 2 增量 ≤7 人日） | **1.60**（measured） | **通过**，余量 5.40 |
| 判据 A（累计 measured ≤25） | measured 合计 **1.60**（Gate 0/1 全为 estimated） | **`undetermined`**：A 只认 `measured`，而 Gate 0/1 无实测行 ⇒ 既不能证成也不能证伪（不是「通过」） |
| 缺失率（estimated 行占比 ≤25%） | 2/8 = **25%** | 恰在上限边界，**不得再新增 estimated 行** |
| 与 P50 估值的偏差 | 实测 1.60 / 估算 5.0 = **−68%** | 成因：估算按人类工程速度，实测为 Agent 辅助墙钟；**不可据此下调后续 Gate 估算** |

> ★ **口径缺陷（须在 Gate 3 前裁定）**：D1-A 的双口径在本次落地后暴露断点——Gate 0/1 只有 `estimated`、Gate 2 只有 `measured`，判据 A 因此记为 `undetermined`。
> 修正方向：① 每个 Gate 同时产出 `estimated` 与 `measured` 两行；② 或把 A 改为「`estimated` 求和 ≤25」，B 保留 `measured`。本文件不改判据，交由 Gate 2 结果文档裁定。

## 五、口径重裁（2026-12-08 收尾，用户批准）

原 D1-A 的判据 A（`Σ measured ≤25`）在落地后暴露断点：Gate 0/1 只有 `estimated`、Gate 2 只有 `measured` ⇒ A 恒 `undetermined`。裁定如下：

| 项 | 新口径 |
|:--|:--|
| 行制 | **双行制**：每个 WBS 开工写 `estimated`（P50 计划值）、收工写 `measured`（墙钟），同行 `gate+wbs` 成对 |
| 判据 A | **`Σ estimated`** 表示「人日工程投入」，作预算口径；`measured` 只作「实际耗时」观察，两者**不相加、不换算** |
| 判据 B | 保留 `Σ measured`（Gate 增量 ≤7）作「本轮实际墙钟」上限 |
| 累计上限 | **废弃「累计 25 人日」硬止损**，改为 **「每个 Gate 增量 ≤7 人日」**；累计值只作记录 |

**依据（实测）**：补登 Gate 2 的 6 行 `estimated`（P50 拆分 0.5/1.0/1.5/1.0/0.5/0.5 = 5.0）后，
`Σ estimated = 8.83（Gate0）+ 17.00（Gate1）+ 5.00（Gate2）= 30.83`。
即「累计 25」在 Gate 2 开工前就已被历史 25.83 突破，该上限从来不是「Gate 2 是否超支」的有效判据。
改按 Gate 增量控制后：Gate 2 = 5.00（估）/ 1.60（实测），均 ≤7。

> 影响面：Gate 3 任务书 §3 直接引用本节口径；`gate-effort.csv` 行数由 8 增至 14（7 对成对行 + 2 行历史）。
