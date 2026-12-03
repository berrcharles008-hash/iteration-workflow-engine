# M1 回流结果（2026-12-03 · M1-BACKFLOW）

> 状态：**done**｜范围：A1 代码 + A2 node-spec/校验 + A3 回归｜**不包含 M1 试点**
> 决策：write_guard=B（控制面守卫）/ 台账=A（M1=not started + M1-BACKFLOW 单列）/ 提交=B（两笔）

## 1. 交付

| 文件 | 动作 |
|:--|:--|
| `scripts/state-apply.py` | 5 段精确移植 + 控制面守卫 + `STATE_APPLY_NODE_SPEC_DIR` 测试口 |
| `scripts/validate-node-spec.py` | 新增 schema / ref / hash 校验 |
| `engine/flow/node-spec/03/step-2-output.yaml` | 以实例侧 12-02 版为 SSOT 入库（hash `18930f0e`） |
| `scripts/run-state-tests.py` | 新增 T30–T37（8 例） |
| `engine/flow/phase-steps.md` | 判据说明 + 校验器引用（消除 A1 孤儿） |
| `engine/state/state-protocol.md` | 扩展作用域说明（12-02 +1 行） |
| `design/m1-backflow-brief.md` | 四件套 |
| `design/roadmap-status.csv` / `engine-evolution-roadmap.md` | M1 / M1-BACKFLOW 台账 |

## 2. 双侧 SHA256

| 文件 | SHA256 |
|:--|:--|
| `scripts/state-apply.py` | `CAB8A2C126A625C71855EC423695F8EE743C7A34D9BFE8BB054D89DFC0D03C33` |
| `scripts/validate-node-spec.py` | `FF8D97E7DB736323F8FCCF22ED7ED601F08A22EF5AE3D73A39700D440B740068` |
| `scripts/run-state-tests.py` | `9F88F3E46709A10F0B55C82C5D674D55304198C648B61F83E1827A39A7D478D3` |
| `engine/flow/node-spec/03/step-2-output.yaml` | `6E7FB2623B1C9772C7DB2771312A421682A90AB607E3648BA0479BEE45288E72` |
| `engine/flow/phase-steps.md` | `056925AE5422D99EE9B94B749BF1C00433D9AA8F2E3C9AE0CB44DBADE827E5B6` |
| `engine/state/state-protocol.md` | `6727A81434EC933E63EA67FBDBDDDC61639AD82EC0447F532C2EF00F5FF35ECE` |

## 3. 验证

| # | 命令 / 判据 | 结果 |
|:--:|:--|:--|
| 1 | `.codex` `scripts/run-state-tests.py` | **83/83 PASS** |
| 2 | 引擎 `scripts/run-state-tests.py` | 82/83；仅 T20c 失败（引擎仓库自身是 git 仓库，`_t20_nogit` 冒泡到 repo root）——环境差异，非代码回归 |
| 3 | `.codex` `scripts/validate-node-spec.py` | 1 file / 0 error；hash `18930f0e` |
| 4 | `audit-engine.py --src <engine>` | **ERR 0 / WARN 75 / OK 19**；A1 53/53；**A6 一致** |
| 5 | `validate-template-coverage.py` | PASSED（2 warnings = 基线） |
| 6 | `run-gate-tests.mjs --ide codex` | **127/127（100%）** |
| 7 | `memory_quota.py --index-check` | FAIL(errs=1)：缺 `## 一、项目记忆文件清单`，`.codebuddy` / `.codex` 两侧均缺，**预存**，见 #88 |
| 8 | T33 R-control | state / ACTIVE / gate-audit.log 哈希前后不变；`write_guard.scope=control-plane`、`violations=[]` |

## 4. 遗留

- **M1 试点已于 2026-12-03 完成 3/3**（`2026-12-03-001/002/003`，Go/No-Go=继续评估 M2a）；本批只完成回流，不重跑试点。
- `--slow` 未启用；T6b/T6c（项目根写保护）留给 `--slow` 启用时。
- **#87**：`audit-engine.py` A6 只扫 `engine/*.md` 与 `scripts/*.py` 顶层，不递归；node-spec 与 `engine/flow/*` 不在比对面。
- **#88**：`memory_quota.py --index-check` 的 `context-conventions.md` 缺 `## 一、项目记忆文件清单`，预存文档缺口。
- `audit-engine.py` 的 A10 在沙箱内会 `PermissionError`；`run-gate-tests` 在沙箱内会 `EPERM`；均需沙箱外运行。

## 5. 回滚

1. 快照：`runtime/snapshots/2026-12-03-m1-backflow/before/`（含 `MANIFEST.sha256`）。
2. 还原：按 MANIFEST 逐文件复制回相对路径。
3. 代码回滚：`git revert <第二笔提交>`；第一笔定义层可保留（node-spec 为惰性数据）。
4. 回滚后重跑 state 回归与 A6。