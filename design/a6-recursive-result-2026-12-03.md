# A6 递归化结果（2026-12-03 · #87）

> 状态：done｜范围：A6 递归 + 双向并集；`.codex` 同步；`engine/flow/phase-01.md` 回流
> 决策：后缀 `.md` / `.py`；跳过 `__pycache__`；`.yaml` 本批不纳入；`.mjs` 排除

## 1. 交付

| 文件 | 动作 |
|:--|:--|
| `scripts/audit-engine.py` | `a6_reflux` 改 `os.walk` 递归 + 双向并集 + 覆盖计数 |
| `.codex/.../scripts/audit-engine.py` | 同步同一改动，保留 CRLF |
| `.codex/.../engine/flow/phase-01.md` | 锚点回填 3 处 REQ-027 口径 |
| `design/a6-recursive-brief.md` | 四件套 |
| `design/a6-recursive-result-2026-12-03.md` | 本结果文档 |

## 2. 双侧 SHA256

| 文件 | SHA256 |
|:--|:--|
| `scripts/audit-engine.py`（引擎，LF） | `120fd1b7b152200a1a41dcf1400f9d5db1e76ff72405f86804ba02ed8c4084d7` |
| `scripts/audit-engine.py`（`.codex`，CRLF） | `8873f623099be5bdf0628c2f97e9cb0ce6826248588c86a6fadf186d1a9dc178` |
| `engine/flow/phase-01.md`（引擎） | `9a84b9946db0fd8b0df23d99739a398615a6828f1c619a6ec52a06524398cee4` |
| `engine/flow/phase-01.md`（`.codex`） | `9a84b9946db0fd8b0df23d99739a398615a6828f1c619a6ec52a06524398cee4` |

- `audit-engine.py` 两侧哈希不同仅因 EOL（引擎 LF / `.codex` CRLF）；归一 EOL 后内容逐字一致。
- `phase-01.md` 两侧逐字节一致。

## 3. 验证

| # | 命令 / 判据 | 结果 |
|:--:|:--|:--|
| 1 | `.codex` `audit-engine.py --src <engine>` | **ERR 0 / WARN 75 / OK 19**；A6 **OK 覆盖 71 文件** |
| 2 | `.codex` `run-state-tests.py` | **83/83 PASS** |
| 3 | `.codex` `run-gate-tests.mjs --ide codex` | **127/127（100%）** |
| 4 | `.codebuddy` / `.codex` `memory_quota.py --index-check` | **PASS (errs=0 warns=0)** |
| 5 | `validate-template-coverage.py --skill-dir .codex/...` | **PASSED（2 warn）** |
| 6 | `.codex` `phase-01.md` vs 引擎 | 逐字节一致 |
| 7 | `audit-engine.py` 两侧内容（归一 EOL） | 一致 |
| 8 | A6 中间态（回流前） | `WARN 1 项（覆盖 71 文件）：engine/flow/phase-01.md`，证明递归面生效 |

## 4. 影响与残留

- A6 现在覆盖 `engine/` + `scripts/` 递归 `.md` / `.py` 共 71 文件；同时报告“项目侧缺失”和“源仓库缺失”。
- `.mjs` 未纳入：`engine/gate/gate-check.mjs` 有 3 行 × 2 处 Codex 独立运行时 marker（`otherSideStateHint` / `alphaStateLines`），属预期宿主差异。
- `.yaml` 未纳入：仅 `engine/flow/node-spec/03/step-2-output.yaml` 1 个且当前一致，由 `validate-node-spec.py` 的 canonical hash 校验兜底。
- 双向并集会在未来报“引擎有、项目无”的新文件；当前实测 0，属可接受收紧。
- 本批未改 `state-apply.py` 的 Codex 守卫、01/04/七阶段，未启动 M2b。

## 5. 回滚

1. 引擎快照：`runtime/snapshots/2026-12-03-87-a6-recursive/before/`（含 `MANIFEST.sha256`）。
2. `.codex` 快照：`.codex/skills/iteration-workflow/runtime/snapshots/2026-12-03-87/before/`（含 `MANIFEST.sha256`）。
3. 还原：按 MANIFEST 逐文件复制回相对路径；引擎也可 `git checkout -- scripts/audit-engine.py`。
4. 回滚后重跑审计、state、gate。
