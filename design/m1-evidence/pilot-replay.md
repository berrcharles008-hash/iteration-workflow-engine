# M1 历史回放 dry run（2026-12-02）

| 项 | 值 |
|:--|:--|
| 节点 | `03/step-2-output` |
| 历史迭代 | `2026-12-02-003-基线口径分段与类型落账` |
| 回放方式 | 隔离根 `temp/m1-replay` + `resume --assert --ref 03/step-2-output`；真实 state 未改动 |
| 断言层级 | `fast`（R-control） |

## 结果

| 用例 | 期望 | 实测 |
|:--|:--|:--|
| 已配置 + 产物完整 | `configured`，2/2 pass | ✅ `configured`，2/2 pass |
| 产物缺失 | `ec-file` fail；`ec-anchor` skipped | ✅ fail 1 / skipped 1 |
| 章节缺失 | `ec-anchor` fail，证据列缺失项 | ✅ fail 1，证据含缺失标题 |
| hash 不匹配 | `stale`，用当前定义求值，state 不回写 | ✅ `stale`，pinned/current hash 同时输出 |
| 无 `node_spec_ref` | `unconfigured`，skipped=0 | ✅ `unconfigured`，skipped=0 |
| 定义文件缺失 | `missing`，不 crash | ✅ `missing` + 路径 |
| 同 state 连续 `--pack` | pack hash 一致 | ✅ 连续两次 hash 相同 |
| `--pack --max-lines` 变化 | pack hash 随之变化 | ✅ hash 变化，显式 `[truncated]` |
| 执行前后 state | mtime/hash 不变，无锁/快照/审计写入 | ✅ 全部用例 state hash 不变 |

## 误判记录

| # | 现象 | 根因 | 处置 |
|:--:|:--|:--|:--|
| 1 | 首次回放把历史文档的 `### 2.2 数据流设计` / `### 3.0 改动点锚点表` 判为缺失 | node-spec 标题层级写成 `##`，与实际模板的 `###` 不一致 | 判据改为 `###`；重跑 12/12 命中 |

> 结论：M1 的 03 单节点判据在历史产物上可区分「产物缺失 / 章节缺失 / hash stale」，且 `--assert` / `--pack` 未写控制面。
