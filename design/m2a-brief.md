# M2a「验证可编程」Brief（已定稿 · v1 · 2026-12-03）

> 用途：M2a 立项执行入口。只带这一份 + roadmap §5 M2a + M2a Go/No-Go 评估即可开工。
> 上游：`engine-evolution-roadmap.md` v3 §5 M2a · `m2a-gonogo-2026-12-03.md`（有条件 GO）
> 状态：**已定稿（frozen v1）**——立项批准前不扩范围。引擎仓库 SSOT = `design/m2a-brief.md`；project 侧 `runtime/metrics/m2a-brief.md` 为只读副本，二者内容一致。
> 版本：**v1（正式归档 · 2026-12-03）**——本版冻结；后续改动须升 v2 并在 §9 记变更。
> 核心用例已验证：2026-12-03 实测 `POST ecicsyncsource/PagedListDto`（form `query={}`）→ `Total=6`（见 §2.1）。

## 0. 一句话

只验证一件事：把 **05 阶段的 API 真调通道**（Web.Demo 宿主 + 32 位 IIS Express + 反斜杠路径）做成**可编程断言**——一条真实 API 用例可连续 3 次无人工重复执行通过，失败时自动给出请求/响应/关键日志三类证据。

## 1. 冻结范围

| 项 | 决定 |
|:--|:--|
| 验证对象 | 1 条真实 API 用例：`POST ecicsyncsource/PagedListDto`（只读，真实 6 条数据源；基线 `Total=6`） |
| 调用方式 | `POST /sj_web_app/webapi/ecicsyncsource/PagedListDto`，`Content-Type: application/x-www-form-urlencoded`，body `query=<json>`；`PageIndex` 1 起（0 返回空） |
| 宿主 | `back-end/EmergencyCriticalIllnessCenter/Web.Demo`（现有 IIS `:6337` / IIS Express，32 位应用池） |
| 用例驱动 | 脚本化请求 + 响应断言（状态码 / 关键字段 / Total 值），落在 `scripts/`（PowerShell，05 阶段可消费） |
| 脚本语言 | 统一 PowerShell（`.ps1`）：启停 / 端口 / 用例驱动 / 断言 / 日志同一种语言 |
| 日志采集 | IIS 请求日志 + `sj_log` 业务日志 + 失败时抓取的响应体，统一落 `runtime/` 下证据目录 |
| 失败分类 | 4 类（反斜杠路径 / 参数绑定 / BLL 反射 / **父页字典接口缺失**），见 §5 |
| 断言层级 | `fast`（只读 HTTP + 文件判读）；构建类归 `slow`，M2a 默认不跑 |
| 写入保护 | R-control：只读控制面；响应断言只读 DB，不写开发库 |
| 运行次数 | 同一条用例连续 3 次（无人工修复 / 无 step-reset / 无脚本 patch） |
| 工期 | 15–25 人日**评估上限**（举措 15–25 人日 + 本 brief 执行 0 新增口径；超线即止损） |

**不做**：headless driver、双轨断言（LLM-judge）、checkpoint、06 上线自动化、01/04 节点、M3/M4。

## 2. 必读材料

1. `engine-evolution-roadmap.md`：§0.1 停止规则、§4 投资顺序、§5 M2a、§6.1 指标体系。
2. `m2a-gonogo-2026-12-03.md`（project 侧 `runtime/metrics/`）：两处吸收项（第 4 类失败 + 副作用可控）。
3. `docs/iterations/2026-12-01-004-数据源配置表单提示收敛/05-测试验证/05-补充-本地目测复验.md`：05 环境 SOP（`:8080` dev server → `:6337` IIS → 登录 `000000-32767/111111` → 真实 6 条源）。
4. `engine/flow/phase-05.md`：05 阶段模板与降级人工规则。

### 2.1 用例调用基线（2026-12-03 实测，可复现）

| 探测 | 请求 | 结果 | 结论 |
|:--|:--|:--|:--|
| 裸 GET | `GET .../PagedListDto` | `Total=0 / Data=[]`（HTTP 200） | 错误用法，勿用 |
| 正确 POST | `POST .../PagedListDto`，body `query={}` | HTTP 200，`Total=6`，`Data[0].SourceCode=CHEST_PAIN_SYNC_API` | 基线用例成立 |
| 分页边界 | `query={"PageIndex":0,"PageSize":20}` | `Total=0`（仍返回首条 Data） | `PageIndex` 1 起 |
| 鉴权 | 无会话直连 | HTTP 200 正常返回 | 该只读接口不强制登录态（登录态仍按 05 SOP 备） |

依据：`front-end/ecic_critical_illness_center/src/bll/ecic/net/sync_source/sync_source.ts:24`（`Ajax.Post('query='+query)`）、`back-end/EmergencyCriticalIllnessCenter/Inf/Queries/SyncSourceQuery.cs`。

## 3. 执行顺序

### Step 0 · 记录 05 baseline（0.5 天）

按现有方式（人工 CDP 6 步 SOP）跑通 1 次 `ecicsyncsource/PagedListDto` 验证，记录：

- 单次墙钟（人工 SOP 全程）
- 人工介入步骤数（起服务 / 登录 / 开弹窗 / 读 DOM / 量测）
- 失败定位耗时（制造一次失败，记录找原因用时）

落盘：`runtime/metrics/m2a-baseline.csv`（`mode=baseline`）。

### Step 1 · 固化启停 / 端口占用（举措 1，5–8 天）

- 写 05 阶段脚本：`start-host` / `stop-host` / `port-guard`（32 位 IIS Express，Web.Demo）；
- 端口被占检测与释放（`:8080` / `:6337` 现状为 IIS 站点；脚本只固化「已起即复用、未起才启动」，不静默杀非本通道进程）；
- 就绪判据：`netstat` LISTENING + 一次探测请求 200。

产物：`scripts/api-host.ps1`（启停 / 端口）。

### Step 2 · 真实 API 用例驱动 + 断言 + 日志采集（举措 2，6–10 天）

- 1 条用例（`PagedListDto`）：`POST` + form `query=`（`PageIndex`≥1）→ 响应断言（状态码 200 / `Total>=1` 且含 `CHEST_PAIN_SYNC_API` / 关键字段）→ 证据采集；
- **副作用可控**：默认只读断言；任何写操作须显式 `--allow-write` 且用例白名单登记（对齐 R-state 白名单思想）；
- 日志采集三件套：请求体 / 响应体 / IIS + `sj_log` 关键行，落 `runtime/metrics/m2a-evidence/<ts>/`。

产物：`scripts/api-verify.ps1`（用例驱动 + 断言 + 日志采集）。

### Step 3 · 4 类失败分类（举措 3，4–7 天）

按 §5 失败分类表实现归类器；每类给「判定特征 + 处置建议（人工/自动）」。

产物：`scripts/api-fail-classify.ps1`（四类归因 + 证据输出）。

### Step 4 · 连续 3 次（1 天）

同一用例连续跑 3 次，全程无人工修复 / 无脚本改动；任一次失败即计数归零。

### Step 5 · Go / No-Go（0.5 天）

写一页结论：baseline vs M2a（§6 判据）。只给「继续（M2b 可另立项评估）/ 停止」两个结论。

## 4. 单次墙钟口径

- 起点：脚本 `start` 发令（宿主已就绪时从用例请求发起计）；终点：最后一个证据文件落盘；
- 宿主冷启计入（端口占用 / 未启动场景）；dev server / IIS 已常驻时不计起服务；
- 目标 **≤ 10 分钟/次**（roadmap §5 M2a 判据 2），取 3 次中位数。

## 5. 失败 4 分类（吸收项落地）

| 类 | 判定特征 | 处置 |
|:--|:--|:--|
| P 反斜杠路径 | URL 含 `\` 或路径大小写/斜杠不一致导致 404/500 | 自动：规范化为正斜杠后重试 1 次，仍失败则人工 |
| B 参数绑定 | 复杂参数（嵌套/数组）绑不上、BLL 反射直调不可用 | 人工（当前栈限制，roadmap §4 天花板判断） |
| R BLL 反射 | 反射直调失败 / 类型实例未找到（`标注名称指定类型实例未找到`） | 人工 |
| D 字典接口缺失 | `ETDictTriage…Groups` 缺失 → 列表恒 0 / `isAdmin=false`（004 迭代已发现） | 自动：用例断言改为直连数据接口（`ecicsyncsource/*`），绕开父页字典；登记 D 类证据 |

未知失败一律归 `X`（人工定位），不得静默放行。

## 6. Go / No-Go 判据（roadmap §5 M2a）

全部满足才通过：

1. 一条真实 API 用例**连续 3 次**无人工重复执行通过（3 次间无人工修复 / step-reset / engine patch）；
2. 单次墙钟 ≤ 10 分钟（§4 口径，3 次中位数）；
3. 失败时输出**请求 / 响应 / 关键日志**三类证据（§5 分类器可归因）。

任一不满足或超 25 人日评估上限 ⇒ 暂停，不进 M2b；退回「人工验证 + 局部脚本化」，重估路线。

**回退**：删除 `scripts/api-host.ps1` / `scripts/api-verify.ps1` / `scripts/api-fail-classify.ps1` + `m2a-baseline.csv` / `m2a-evidence/`；05 阶段回到人工 SOP，七阶段与 state 零改动。

## 7. 新会话开场提示词（立项后启用）

```text
按 M2a 验证可编程 brief 执行，先读：
<engine-repo>/design/m2a-brief.md

范围：只做 05 API 通道 1 条用例（PagedListDto 只读）+ 4 类失败分类；脚本统一 PowerShell（.ps1）；先 Step 0 baseline，再举措 1→2→3；
不碰 driver / LLM-judge / checkpoint；默认只读断言，写操作须显式 --allow-write；遇到范围外需求先停下问我。
```

## 8. 禁止事项

1. 不把 M2a 通过解释为「可以上 M2b driver」——M2b 须另立项估时（roadmap §5 M2b 条件启动）。
2. 默认用例不写开发库；`Version` 类写副作用必须 `--allow-write` 白名单 + 披露（沿用 004 迭代副作用披露口径）。
3. 不因「顺便」改 01/04 节点或七阶段模板。
4. 失败分类不得静默合并：`X` 类必须人工定位后才可计数。

## 9. 版本与归档

| 版本 | 日期 | 状态 | 依据 |
|:--|:--|:--|:--|
| v1 | 2026-12-03 | 正式归档（frozen） | roadmap §5 M2a + `m2a-gonogo-2026-12-03.md` + 2026-12-03 用例实测（§2.1） |

- SSOT：`d:\sj-skills\iteration-workflow-engine\design\m2a-brief.md`
- 副本：project 侧 `.codex/skills/iteration-workflow/runtime/metrics/m2a-brief.md`（只读，与 SSOT 内容一致）
- 变更规则：任何改动须升 v2，v1 保留可追溯，不得原地改写。
