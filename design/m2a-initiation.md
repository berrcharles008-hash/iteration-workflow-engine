# M2a「验证可编程」立项单（v1 · 2026-12-03）

> 状态：**已完成（done，2026-12-03）**——M2a GO；M2b 未启动。结论见 `m2a-result-2026-12-03.md`。
> 定位：M2a 是 roadmap §4/§5 的**独立评估**，不默认立项；未过不得进入 M2b。
> 范围冻结：`m2a-brief.md` v1（正式归档）；本单不新增范围。

## 1. 立项结论（建议）

**建议批准 M2a 独立评估立项。** 依据：

- M1 单节点试点通过：`m1-gonogo-2026-12-03.md` 四项判据全满足，结论「继续评估 M2a」。
- 05 验证痛点已量化：05 墙钟占迭代 36%~80%；每轮靠人工 CDP 6 步 SOP，环境脆弱。
- 首条真实用例已实测：2026-12-03 `POST ecicsyncsource/PagedListDto`（form `query={}`）→ `Total=6`。

## 2. 上游三件套（立项输入）

| # | 文件 | 版本/日期 | 作用 |
|:--|:--|:--|:--|
| 1 | `engine-evolution-roadmap.md` §5 M2a | v3 | 里程碑定义 + 通过判据 + 止损线 |
| 2 | `m2a-gonogo-2026-12-03.md` | 2026-12-03 | 启动条件核对 + 两处吸收项 |
| 3 | `m2a-brief.md` | v1（正式归档） | 范围冻结 + 执行顺序 + 验收口径 |

## 3. 范围冻结（不放宽）

- 只做 1 条真实 API 用例：`POST ecicsyncsource/PagedListDto`（只读，基线 `Total=6`）。
- 只做 05 API 真调通道：Web.Demo 宿主 + 32 位 IIS Express / IIS `:6337`。
- 脚本统一 PowerShell（`.ps1`）：`api-host` / `api-verify` / `api-fail-classify`。
- 失败分类 4 类：反斜杠路径 / 参数绑定 / BLL 反射 / 父页字典接口缺失。
- 不做 M2b、driver、LLM-judge、checkpoint、06 上线自动化、01/04 节点、七阶段改造。

## 4. 交付物（对应 brief Step 0–5）

| 交付物 | 落点 | 来源 |
|:--|:--|:--|
| 05 baseline | 引擎 SSOT：`design/m2a-baseline.csv`；项目侧运行副本：`runtime/metrics/m2a-baseline.csv` | Step 0 |
| 启停 / 端口脚本 | `scripts/api-host.ps1` | 举措 1 / Step 1 |
| 用例驱动 + 断言 + 日志 | `scripts/api-verify.ps1` | 举措 2 / Step 2 |
| 失败分类器 | `scripts/api-fail-classify.ps1` | 举措 3 / Step 3 |
| 证据目录 | `runtime/metrics/m2a-evidence/<ts>/` | Step 2–4 |
| Go / No-Go 结论 | 一页结论（baseline vs M2a） | Step 5 |

## 5. 验收判据（roadmap §5 M2a，全部满足才通过）

1. 一条真实 API 用例**连续 3 次**无人工重复执行通过（3 次间无人工修复 / step-reset / engine patch）。
2. 单次墙钟 **≤ 10 分钟**（3 次中位数，含宿主冷启；口径见 brief §4）。
3. 失败时输出**请求 / 响应 / 关键日志**三类证据（分类器可归因）。

**止损线**：累计 **25 人日**仍不满足 ⇒ 暂停 M2b，退回「人工验证 + 局部脚本化」，重估路线。

## 6. 工期与资源（评估上限，非承诺）

| 举措 | 人日 | 前置 |
|:--|:--:|:--|
| 1 固化 Web.Demo 启停 / 端口 | 5–8 | 05 环境可启动（已具备） |
| 2 API 用例驱动 + 断言 + 日志 | 6–10 | 举措 1 + 测试账号 / 数据（已具备） |
| 3 4 类失败分类 | 4–7 | 举措 2 + 日志采集 |
| **合计** | **15–25（上限）** | 超线即止损 |

> 15–25 人日为**评估上限，不是已批准工期**；批准立项 ≠ 批准工期，执行前须另立估算。

## 7. 风险与吸收项

1. **M1 收益薄**：M1 净收益主要来自提问次数，返工节省小；M2a 价值须落在「05 人工 CDP 6 步 SOP 程序化」，执行中需重新论证净收益。
2. **父页字典接口缺失**（`ETDictTriage…Groups` → 列表恒 0 / `isAdmin=false`）：列为第 4 类失败；用例走直连数据接口绕开。
3. **测试副作用**：默认只读断言；写操作须 `--allow-write` 白名单 + 披露。
4. **环境口径**：当前 `:6337` 为 IIS 站点（应用池 `sj.ecic`），IIS Express 双架构已装；`deploy-config.yaml` `stage1.target=TBD` 不阻断 M2a（验证通道非上线）。

## 8. 回退

删除 `scripts/api-host.ps1` / `scripts/api-verify.ps1` / `scripts/api-fail-classify.ps1` + `m2a-baseline.csv` / `m2a-evidence/`；05 阶段回到人工 SOP，七阶段与 state 零改动。

## 9. 立项信息

| 项 | 值 |
|:--|:--|
| 立项编号（建议） | `M2A-2026-12-03` |
| 申请人 | 待填 |
| 批准人 | 项目负责人（2026-12-03 会话确认） |
| 立项日期 | 2026-12-03 |
| 状态 | 已完成（done） |
| 关联里程碑 | M2a=done（2026-12-03，GO）；M2b=not started |

## 10. 批准后入场

按 `m2a-brief.md` §7 开场提示词起新会话，先读 §2 三件套 + 05 SOP，再执行 Step 0→5。
