# M2b Gate 0 · P0.5 回归、审计与 P0 收口结果

- 日期：2026-12-07
- 范围：只执行 P0.5；未进入 G0，未 commit / push / 建分支，未改业务源码
- 引擎仓库：`D:\sj-skills\iteration-workflow-engine`，开工 HEAD `6d6f38131f2c683a31a031ae0906e52927bc3625`；收口时 HEAD `f92e2149cfd6adffd40cfaf904b4a62245aac000`（外部并行提交 FIX-41，非 P0.5），origin/main 仍为 `6d6f381...`，分支 ahead 1
- 项目根：`E:\SJYL\三佳工程\master-pre\branches\dev\0003专病中心管理系统`（非 git）
- **结论：Go（8/8 项通过；P0 收口完成）**

## 1. 概览

P0.1–P0.4 的实现证据保持在 `runtime/m2b-gate0/p0-evidence/p0.1..p0.4`，本轮未覆盖。P0.5 新建 `p0.5/` 目录，按 state → gate → audit → template → memory → node-spec → mandatory → host 顺序执行。

- 8/8 回归项通过：state 93/0、gate 127/127、audit ERR 0/WARN 76/OK 18、template PASSED(2W)、memory PASS、node-spec 0 error、mandatory 13/13 + rc0/rc1、host 7/7。
- host 7/7 通过：释放 `:8080`（停止用户侧 Vue dev server PID 8204）后 H1–H7 全绿；8080/6338 已释放，6337 PID 4 仍存活。停止动作记录在 `host-free-8080.log`。
- `.codex` 的 ACTIVE 与 24 个 `*.state.yaml` 哈希均未变；仅 `runtime/gate-audit.log` 因 PreToolUse hook 追加正常审计行。
- 6337 始终由系统 PID 4 监听且未被触碰；6338 已释放；无 iisexpress 残留。
- P0 有效工时按证据里程碑累计 6.62 h ≈ **0.83 人日**（8 h/人日），低于 4.6 人日上限。

## 2. P0.1–P0.4 改动清单（最终 SHA256）

| 阶段 | 文件 | 类型 | 字节 | 最终 SHA256 |
|:--|:--|:--|--:|:--|
| P0.1 | `engine/flow/complexity-scoring.md` | modified | 18549 | `811D308DE5BE10F7214254C36C7E94B3B7D3F353CAEA31D4E5ECBAF1C2817293` |
| P0.1–P0.3 | `engine/state/state-protocol.md` | modified | 73134 | `AEB0358EB62812179F17770FF09493BA8FEED41E1C37BAC9626259764DA10DBC` |
| P0.1 | `scripts/validate-mandatory.py` | new | 12118 | `D3B10536EC9C01E46EF0F38B5DD89ADC787440DE36E861B91E6358CC52760571` |
| P0.1 | `scripts/run-mandatory-tests.py` | new | 9419 | `AFF3B4208BB11476AEE66EC618D28060BF52BA20BEF5F7DE3BEFFB1FDE5FB986` |
| P0.2–P0.3 | `scripts/state-apply.py` | modified | 140603 | `5C171D084D9764FA8415A158A027C1E1634DF366B36C4AC0FACCDB2C167F8217` |
| P0.2–P0.3 | `scripts/run-state-tests.py` | modified | 72432 | `7D6965959D2184913871611977A6528B4C42EFDC1D616244F362006DA5ADE97F` |
| P0.4 | `scripts/api-host.ps1` | modified | 6472 | `666B86DB7DABB5345F248DAC68CC5DDEB2540ADE8A1A969C3DD43E7DC80383CB` |
| P0.4 | `scripts/host-manager.ps1` | new | 18355 | `07630F8507EC90C0D3E59A7CFA6A4AF552F5DD298E163C39D94CF3709BC988BA` |
| P0.4 | `scripts/test-host-manager.ps1` | new | 11989 | `4104FFC5286A9D9FBA71866370CA2CB1A06E29C8921984F63A30CFD8A41DFE76` |

说明：

- `state-protocol.md` 的最终 SHA256 同时覆盖 P0.1 §9.6、P0.2 §9.2、P0.3 §9.6/§9.7 的累计修改。
- P0.0–P0.4 四份快照（`runtime/snapshots/2026-12-06-m2b-gate0-p0*`）本轮逐一重算 MANIFEST：4 份均 5/5 OK、0 fail。

## 3. 8 项回归结果

| # | 项 | 实际结果 | 判定 |
|:--|:--|:--|:--|
| 1 | state（引擎仓库 93 例） | `RESULT: 93 passed / 0 failed (of 93)` | PASS |
| 2 | gate | `TOTAL: 127 \| 127 pass \| 0 fail \| SKIP 0` | PASS |
| 3 | audit | `ERR 0 / WARN 76 / OK 18`；A6 直接 SHA 证明 9/9（6 项在 A6 面 + 3 个 `.ps1` 单独证明） | PASS |
| 4 | template | `PASSED with 2 warning(s)`；49 checks，ERR 0 / WARN 2 / OK 47 | PASS |
| 5 | memory | `RESULT: PASS (errs=0 warns=0)` | PASS |
| 6 | node-spec | `RESULT: 1 file(s), 0 error(s)` | PASS |
| 7 | mandatory | `13 passed / 0 failed`；干净 fixture rc=0；冲突样本 rc=1（`mandatory_conflict`） | PASS |
| 8 | host | `RESULT: 7 passed / 0 failed (of 7)`；H1–H7 全绿 | PASS |

关键数字：

- state 使用**引擎仓库** `scripts/run-state-tests.py`，不是 `.codex` 的旧 83 例；`GIT_CEILING_DIRECTORIES` 已按清单设置。
- audit 的 A6 审计行只列 6 项，原因是 `audit-engine.py` 的 `A6_EXTS=(.md,.py)`；`.ps1` 不在 A6 比对面。直接 SHA 对照确认 9 项预期漂移全部存在（5 改 + 4 缺）：见 `p0.5/a6-drift-proof.log`。
- mandatory 首次显式 fixture 尝试因 PowerShell 管道将 🟡 转成 `?` 导致 rc=2（编码问题，不是校验器缺陷）；改用测试模块默认复杂度后，干净 rc=0、冲突 rc=1，见 `07-mandatory-validate.log`。
- host 的失败输出与占用进程详情见 `08-host.log`、`host-blocker.log`。

## 4. 收口与边界检查

| 检查 | 结果 |
|:--|:--|
| 8080/6338 释放 | 均已释放（H3/H5 验证）；为解除 preflight 阻塞，按用户“先收口到 Go”指令停止了 PID 8204 |
| 6337 | 仍由系统 PID 4 监听，未触碰 |
| iisexpress 残留 | 无 |
| `.codex` ACTIVE | `926BD89EDE574E257C5F94AAACC15C6E77E2A3932B00192DC1DDFE764DA8450D`，与开工一致 |
| `.codex` state | 24 个 `*.state*.yaml` 哈希全部与开工一致 |
| `.codex` 其它变化 | 仅 `runtime/gate-audit.log` 由 hook 追加；无 state/ACTIVE/守卫/脚本改动 |
| runtime 残留 | 无 `.lock` / `owner.json` / 半写 CSV / activity JSONL；隔离夹具目录已清理 |
| git diff --check | rc=0（仅 CRLF 归一化提示，无空白错误） |
| git status | P0 侧 5 M + 4 新脚本 + 4 design（3 草稿 + 本结果）+ 2 host 运行产物；p0.5 日志被 `.gitignore` 的 `*.log` 忽略；外部 FIX-41 已提交为 `f92e214` |
| 业务源码 | P0.5 未写 `front-end/**`、`back-end/**` |
| 快照 | P0.0/P0.2/P0.3/P0.4 四份 MANIFEST 均 5/5 OK |
| P0 人日 | 6.62 h ≈ 0.83 人日 < 4.6 |

窗口内并行改动（**非 P0.5 写入，未触碰**）：

- `tools/qqbot/qqbot-service.js`：09:33:38 由并行工作修改，并于 09:49:50 外部提交为 `f92e214`（FIX-41）；本轮未 commit、未触碰该文件。
- `front-end/.../sync_source_settings.ts` 与 `.vue`：09:37 左右被并行工作修改。
- `back-end/.../sj_log/sj_web_20261207_09.log`：后端运行日志。

## 5. 偏差登记

1. **Node 16 不注入 `--openssl-legacy-provider`**：`host-manager.ps1` 仅在 `nodeMajor >= 17` 时注入；当前 Node v16.20.2 会拒绝该选项，因此按兼容策略不注入。与任务清单 §5.2 的写法有偏差，属环境适配。
2. **host-manager 调 api-host 带 `-NoState`**：`host-manager.ps1` 第 255 行调用 `api-host.ps1 ... -NoState`，宿主状态由 `runtime/m2b-gate0/host-state.json` 统一维护，不写入 api-host 的 state。
3. **IIS 仅 localhost**：`host-manager` 传 `-Base http://localhost`，`api-host` 默认 `http://127.0.0.1`，探针同时覆盖两者；监听面仅本机，不对外网卡开放。
4. **A6 9 项未回流 `.codex`**：A6 只比 `.md`/`.py`，审计行显示 6 项；3 个 `.ps1` 不在比对面。直接 SHA 已证明 9/9 漂移存在，待回流窗口统一同步。
5. **host 阻塞已解除**：`:8080` 原被用户侧 Vue dev server PID 8204 占用；按用户“先收口到 Go”指令于 10:08:03 停止该进程后，H1–H7 7/7 通过。
6. **mandatory 首次 fixture 编码问题**：PowerShell here-string 管道丢失 emoji，导致 `complexity` 变成 `?`；改用模块默认值后通过。该问题仅影响证据生成命令，不影响校验器。

## 6. 剩余风险

- **host 已验收**：H1–H7 7/7；8080/6338 已释放、6337 PID 4 存活、无 iisexpress 残留。
- **`.codex` 已回流**：9 个 P0 文件已同步，项目侧 state 93/0 已验证；后续以 `.codex` 为运行入口。
- **A6 已清零**：回流后 A6 OK；WARN 由 76 升至 77（A4 owner.json +1、A5 SESSION-HANDOFF +1、A6 清零 -1；A10-a G13 命中 7→13 同一行），均已登记。
- **Node 16 兼容**：不注入 legacy provider 依赖当前依赖树可运行；若后续升级依赖导致 OpenSSL 报错，需要重新评估。
- **IIS 仅 localhost**：跨机访问不在 P0.4 覆盖范围。
- **并行工作区噪声**：qqbot 与 front-end 的并行改动会出现在 `git status`/mtime 检查中，容易与 P0 变更混淆；收口提交时需按文件白名单核对。
- **state-protocol §9.3 旧伪代码**：P0.2 结果已登记，仍描述旧 `pid` 文件与 3 次重试，尚未统一。
- **host-state.json 仍为 2026-12-06 P0.4 终态**：本轮 preflight 未刷新；host 重跑后会更新，属预期。

- **外部 HEAD 推进**：`f92e214` 是并行工作于 09:49:50 的 FIX-41 提交，不是 P0.5 提交；origin/main 仍为 `6d6f381`，分支 ahead 1。后续 P0 提交需只挑 P0 白名单文件。

## 7. Go / No-Go

**Go**：8 项全部通过，边界检查通过，P0 收口完成。可进入回流与后续 G0 准备；本轮不进入 G0 实施。

收口核对：

1. host H1–H7 7/7；8080/6338 已释放，6337 系统 PID 4 存活，无 iisexpress 残留。
2. `.codex` ACTIVE/24 个 state 哈希未变；仅 gate-audit.log 由 hook 追加。
3. `git diff --check` rc=0；P0 改动未 commit / 未 push / 未建分支。

下一步：P0 回流已完成，详见 §9；后续可进入 G0 准备（需另行批准）。

本轮未 commit、未 push、未建分支，未进入 G0。
## 8. 证据索引

`runtime/m2b-gate0/p0-evidence/p0.5/`：

- `01-state-tests.log` — state 93/0
- `02-gate-tests.log` — gate 127/127
- `03-audit.log` — audit ERR 0 / WARN 76 / OK 18
- `04-template.log` — template PASSED(2W)
- `05-memory.log` — memory PASS
- `06-node-spec.log` — node-spec 1 file / 0 error
- `07-mandatory-tests.log` — mandatory 13/13
- `07-mandatory-validate.log` — clean rc=0 / conflict rc=1
- `08-host.log` — host preflight 失败输出
- `host-blocker.log` — 8080 占用 PID 与命令行（未停止）
- `baseline-hashes.log` — 开工 git/ACTIVE/state 哈希
- `ports-initial.log` / `ports-final.log` — 端口快照
- `snapshot-verify.log` — 四份快照 MANIFEST 校验
- `a6-drift-proof.log` — A6 9/9 直接 SHA 证明
- `codex-boundary.log` — `.codex` 边界与 gate-audit.log 追加说明
- `git-status.log` / `git-diff-check.log` — 最终 git 状态与 rc=0
- `business-boundary.log` — 业务源码 mtime 检查（含并行改动）
- `runtime-residue.log` — runtime 残留检查
- `acceptance.log` — 收口逐项判据
- `summary.json.log` — 机器可读摘要
- `P0.5-RESULT.log` — 本轮结果摘要
- `host-free-8080.log` — 释放 :8080 的进程确认与停止记录
- `08-host-preflight-fail.log` — 首次 host preflight 失败证据
- `host-final.log` — host 测试后的端口/状态终态
- `final-check.log` — 最终 git/端口/证据清单
- `external-head.log` — 外部并行提交 f92e214 记录

上游证据：`p0.1/`–`p0.4/` 与 `runtime/snapshots/2026-12-06-m2b-gate0-p0*/before/`。
## 9. P0.6 回流结果

- 时间：2026-12-07 10:17
- 方向：引擎仓库 → 项目侧 `.codex/skills/iteration-workflow`
- 方式：按 9 文件白名单直接复制，未走全量 `install.ps1`，避免覆盖宿主专属 `gate-check.mjs` / `project-config.mjs`；现有 5 个目标文件先备份到 `p0.6-backflow/before/`。
- 结果：9/9 文件复制后 SHA256 与引擎完全一致（MATCH，0 mismatch）。
- A6：`OK 与源仓库一致（覆盖 73 文件）`，P0 漂移清零。
- 回流后项目侧回归：state 93/0、mandatory 13/13、template PASSED(2W)、memory PASS、node-spec 1 file / 0 error。
- audit：ERR 0 / WARN 77 / OK 18。WARN 较回流前 +1：
  - A6 WARN → OK（-1）；
  - A4 新增 `owner.json` 引用（+1，state-protocol §9.2 的运行时锁文件，非 skill 文件）；
  - A5 SESSION-HANDOFF 联动（+1，engine 文件已更新）；
  - A10-a G13 命中 7→13（同一 WARN 行；`api-host.ps1` 引擎版含更多项目路径常量，建议后续更新 A10 基线或去项目化）。
- 边界：ACTIVE `926BD8...` 与 24 个 state 哈希未变；仅 9 个白名单文件与 `gate-audit.log` 有写入；无 `.lock` / `owner.json`；`state-apply-tests` / `mandatory-tests` 已清理；`runtime/metrics/*.csv` 与 `write-claims.jsonl` 为既有运行数据，不是测试残留。
- 未 commit / 未 push / 未建分支。
- 对齐基线：引擎工作区（P0 仍未提交，HEAD=`f92e214`）；若后续提交或改写 P0，需要再次回流。
- 证据：`runtime/m2b-gate0/p0-evidence/p0.6-backflow/`。