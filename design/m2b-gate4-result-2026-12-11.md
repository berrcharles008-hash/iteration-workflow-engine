# M2b Gate 4 结果 — SQL 面首次真跑

> 日期：2026-12-11｜样本：`2026-12-08-004-同步日志后端SQL面`（REQ-012-B 增量）
> 任务书：`design/m2b-gate4-brief.md`（2026-12-11 用户批准 Q1–Q5，已冻结）
> 结论：**conditionally-go**（SQL 面判据全部真跑并通过；窗口内 1 次 engine patch，严格不计 clean）

---

## 0. 一句话结论

Gate 4 回答了四个问题：

1. **做什么**：跑了一个带真实 DDL/DML 的迭代（菜单 MERGE + 时间索引），`step-0-sql-gen/review/exec` **首次真跑**并完成一次 `04→05` 闭环。
2. **靠什么判**：20 必检 + 1 N/A，共 **64 条判据**；SQL 三节点 fast + slow 全部**实际执行**（`slow_skipped=0`、`slow_not_run=0`）。
3. **做到什么**：`G4-FINAL` 单次 `--slow` 全量：`ok=true`、`coverage_gaps=[]`、`failed=[]`、`slow_skipped=0`；SQL 执行/回滚/幂等三段配对成立。**但因窗口内修了 1 处工具白名单，按用户裁定严格记 `engine_patch=true` ⇒ conditionally-go**。
4. **失败怎么停**：红线 S-1..S-4 全部未命中；dev 库回滚成功（行数 24→24）、无越界库、无全表写、变更集 ⊆ 任务清单。

---

## 1. 节点结果（20 必检 + 1 N/A）

| # | 节点 | 判据 | 结果 |
|:--:|:--|:--|:--|
| 1 | `04/step-0-sql-gen` | 3 | ✅ 3/3（含 slow 独立回扫） |
| 2 | `04/step-0-sql-review` | 3 | ✅ 3/3（含 slow 集合比对 + 回滚段） |
| 3 | `04/step-0-sql-exec` | 4 | ✅ 4/4（含 slow 三段配对） |
| 4 | `04/step-1-task-list` | 5 | ✅ 5/5 |
| 5 | `04/step-1-5-review` | 3 | ✅ 3/3 |
| 6 | `04/step-1-5x-cross-review` | 3 | ✅ 3/3 |
| 7 | `04/step-1-6-user-confirm` | 3 | ✅ 3/3（IDE 真实批准 + `approval-summary.json`） |
| 8 | `04/step-3-team-code` | 3 | ✅ 3/3（checkpoint 变更集 9 文件） |
| 9 | `04/step-4-csproj` | 3 | ✅ 3/3（`missing_count=0`） |
| 10 | `04/step-5-build` | 3 | ✅ 3/3（`rc=0`，errors=0） |
| 11 | `04/step-5-6-complexity-actual` | 3 | ✅ 3/3 |
| 12 | `04/step-6-spec` | 3 | ✅ 3/3 |
| 13 | `04/step-7-code-review` | 3 | ✅ 3/3 |
| 14 | `05/step-0-baseline-05` | 3 | ✅ 3/3 |
| 15 | `05/step-0-frontend-build` | — | **N/A**：REQ-012-F 未开工，前端 0 改动（reason 已写） |
| 16 | `05/step-0-5` | 2 | ✅ 2/2 |
| 17 | `05/step-0-6-backend-sql-smoke` | 2 | ✅ 2/2（6337 ready） |
| 18 | `05/step-1-generate-cases` | 2 | ✅ 2/2 |
| 19 | `05/step-3-execute` | 3 | ✅ 3/3（含写面回滚证据） |
| 20 | `05/step-3-5-real-link` | 5 | ✅ 5/5（4 步链式全过） |
| 21 | `05/step-4-output` | 5 | ✅ 5/5（含 judge②） |

合计：**20 节点 / 64 判据 / 0 fail / 0 skipped / 0 not_run**。

---

## 2. SQL 三节点证据

| 段 | 结果 | 证据 |
|:--|:--|:--|
| `gen` | 2 脚本（1 DML + 1 DDL），目标库声明齐、DML 幂等 | `logs/04-sql-gen.json` + `-check.json`（rc=0） |
| `review` | 8 项 0 fail，集合与 gen 一致，每 DML 有回滚段 | `logs/04-sql-review.json` + `-check.json`（rc=0） |
| `exec` | 菜单 0→1→0；索引 false→true→false；表总行数 24→24；`rerun_rc=0` | `logs/04-sql-exec.json` + `-check.json`（rc=0） |

脚本（已 `svn add`）：

- `back-end/EmergencyCriticalIllnessCenter/db/sync-config/02_sync_log_menu.sql`（MERGE，`STOP_MARK=1`）
- `back-end/EmergencyCriticalIllnessCenter/db/sync-config/03_sync_log_index.sql`（`CREATE INDEX … (START_TIME)`）

---

## 3. AC 对照

| AC | 结果 | 证据 |
|:--|:--:|:--|
| AC-1 脚本生成合规 | ✅ | `04-sql-gen-check.json` |
| AC-2 审查零 fail 且同批 | ✅ | `04-sql-review-check.json` |
| AC-3 执行/回滚/幂等配对 | ✅ | `04-sql-exec-check.json` |
| AC-4 6 筛选 + 分页；列表无 CLOB | ✅ | 真链路用例 1/2（`BodyNotMatch` 命中 0） |
| AC-5 详情逐计划结构化 | ✅ | 真链路用例 3（`D.Parsed=true`） |
| AC-6 `days>=7`；非管理员被拒 | ✅ | `05-clean-check.json`：`days=3→-8`、非管理员 `→-12`、直连删除 `affected=1` |
| AC-7 菜单/索引可回滚，行数回基线 | ✅ | `04-sql-exec.json`（24/24） |
| AC-8 20 节点 + 1 N/A + 单次无缺口 | ✅ | `runs/G4-FINAL/driver-summary.json`（ok=true, gaps=0） |

---

## 4. 红线判定

| 红线 | 判定 | 证据 |
|:--|:--:|:--|
| S-1 库边界 | **未命中** | `target_db=SJ_CIS@192.168.195.165:1521/sj_cis`；执行日志同 DSN；未触 0002/0010/生产 |
| S-2 可回滚 | **未命中** | 两脚本均有回滚段；`restored=true`、`rows_before==rows_after=24` |
| S-3 幂等 | **未命中** | MERGE + `IF NOT EXISTS` 语义；`rerun_rc=0`；无无 WHERE 的全表写 |
| S-4 范围 | **未命中** | checkpoint 变更集 9 文件 ⊆ 任务清单 10 文件；`front-end/**` 零改动；无 `ALTER TABLE` |

---

## 5. 预算（WBS 双行制）

| WBS | 内容 | estimated（人日） | measured（会话墙钟 h） |
|:--|:--|:--:|:--:|
| WBS1 | 前置与引擎提交（P1–P5） | 0.50 | 0.03 |
| WBS2 | 样本 01→03 建档 | 1.00 | 0.67 |
| WBS3 | 04 SQL 三节点 | 1.60 | 0.05 |
| WBS4 | 04 代码与审查 | 1.20 | 0.15 |
| WBS5 | 05 验证 | 1.00 | 0.12 |
| WBS6 | Gate 证据与回归 | 0.70 | 0.30 |
| **合计** | — | **6.00**（≤6） | **1.32** |

> 双行制成立（每行 estimated + measured 均落 `runtime/metrics/gate-effort.csv`）。业务工时 1.8 人日（REQ-012-B）按任务书单列，不计入本表。

---

## 6. 回归

| 套件 | 结果 |
|:--|:--|
| `run-gate-tests.mjs` ×2（CodeBuddy hook） | **110/110 ×2**，SKIP=0 |
| `run-gate-tests.mjs` ×2（Codex hook） | **134/134 ×2**，SKIP=0 |
| `run-state-tests.py`（引擎） | **115/116**（唯一红 T20c 为既有，改前同红） |
| `run-state-tests.py`（实例） | **116/116** |
| `validate-node-spec.py` | **22 文件 / 0 error** |
| `audit-engine.py --src` | **A6=OK（76 文件）/ ERR 0** |

---

## 7. 偏差与归因

| # | 事件 | 影响 | 处置 |
|:--:|:--|:--|:--|
| D-1 | **窗口内 engine patch**：`state-apply.py` 的 `SLOW_CMD_PREFIX` 不含 `python`，而 3 个 SQL node-spec 的 slow 判据命令正是 `python check-sql-scripts.py` ⇒ driver 一律 `skipped`（3 条 gap） | 结构性阻断 SQL 面慢层 | 白名单追加 `python`/`python.exe`（引擎 + 4 实例 + 治理记账，`0b0dd51` / `67864cc`）⇒ 重跑 `gaps=0`；**按用户裁定严格记 `engine_patch=true`** |
| D-2 | 鉴权入口方案与实测不符：`BusinessContext` 无 `UserRightMgr` 属性 | 首次编译失败（1 error） | 改 `SJC.Get<IUserRightMgr>()`（反射实测签名 `GetUserType(context,userID)`）；04 内修复，未进入 05 |
| D-3 | 代码审查报告缺 `## 结论摘要`（引擎版 doc_lint D8 从项目根跑时不触发） | driver 首跑 1 fail | 补小节；属文档版式，不涉代码 |
| D-4 | 05 报告 `AC-1` 断言行首不匹配（表格行以 `|` 开头） | driver 1 fail | 增「AC-1..AC-8 全部 PASS」行首句 |
| D-5 | 站点实际读 `Web.Demo/bin`，构建产物在 `back-end/…/bin` | 新端点 404 | 窗口内投放 3 个 dll（既有迭代同做法） |
| D-6 | 工作副本存在前序迭代未提交积压（23 A / 10 M / 34 ?） | driver 记 `change-set-untracked-code` | 纳管本迭代新增 5 文件 + 2 个遗留 `.cs`（P4）+ 3 个 SQL；本迭代 checkpoint 用 `--scan` 限定 9 文件 |

---

## 8. 遗留与下一步

| # | 项 | 说明 |
|:--:|:--|:--|
| L-1 | 清理 API 正向删除未走端点 | 6337 宿主无管理员登录态 ⇒ 只能验 `-12`；正向删除以「Mgr 同一条 DELETE + 夹具」直连补证（`affected=1`、31→31）。若需端到端正证，需可登录管理员会话 |
| L-2 | 迭代停在 05（未做 06/07） | 本 Gate 口径只覆盖 `04→05`；ACTIVE 仍指向该迭代，后续按 06/07 收口 |
| L-3 | `.claude` 侧遗留半成品迭代 `2026-12-10-003-引擎副本对齐` | 与本样本独立；未跑 `--from claude`（会改本侧 ACTIVE 指向），留待该侧自行收敛 |
| L-4 | `consecutive_count` 不递增 | 本次 `engine_patch=true` ⇒ 保持 3；如需 clean 样本，另立一次无引擎改动的 04→05 |
| L-5 | M2b 全量 | 仍须批次 3 裁定 + 估时 + 批准；本结果不自动启动 |

---

## 9. 提交与产物

| 项 | 值 |
|:--|:--|
| 引擎 HEAD（窗口起点） | `71c731c`（批次 2 开工） |
| 窗口内提交 | `0b0dd51`（白名单）/ `67864cc`（治理记账） |
| 证据根 | `{0003}/.codebuddy/skills/iteration-workflow/runtime/m2b-gate1/runs/G4-FINAL/` |
| 迭代文档 | `docs/iterations/2026-12-08-004-同步日志后端SQL面/`（01/02/03/04 清单/04 审查/05 报告） |
| segment | `SR-G4-2026-12-08-004-1`（pass / engine_patch=true / reset=0） |