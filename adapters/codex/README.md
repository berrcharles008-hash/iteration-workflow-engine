# Codex Adapter

> 状态：实验性、已做本机验证。面向 Codex CLI / Codex IDE 扩展的项目级接入。
> 原始目标版本：Codex CLI `0.171.0-alpha.13.2`（Windows）。

## 1. 安装

必须在**目标项目根目录**执行安装器（安装器以当前目录作为项目根）：

```powershell
cd <目标项目根>
powershell -NoProfile -ExecutionPolicy Bypass `
  -File "<引擎仓库>\scripts\install.ps1" -Ide codex
```

本适配当前只覆盖 Windows PowerShell 安装器 `install.ps1`；`install.sh` 尚未注册
`.codex/hooks.json`，Linux/macOS 暂不应按“Codex 已全量接入”使用。

已有 `.codex` 目录时安装器会先备份（除非显式加 `-NoBackup`）。重复执行是幂等的：
不会重复追加门禁 Hook，也不会覆盖 `.codex/hooks.json` 中的其他 Hook。
Codex 安装的 Step 8 会执行 `--ide codex` 回归；回归失败时安装器直接 `exit 1`，
不会把“Hook 文件在、门禁不可用”的半装报告成成功。

## 2. 安装产物

```text
<项目>/
├── .codex/
│   ├── hooks/
│   │   └── gate-check.mjs
│   ├── hooks.json
│   └── skills/
│       └── iteration-workflow/
│           ├── SKILL.md
│           ├── engine/
│           ├── project/
│           └── scripts/
```

- `.codex/skills/iteration-workflow/`：Codex 加载的 Skill。
- `.codex/hooks/gate-check.mjs`：项目级 Hook 入口。
- `.codex/hooks.json`：Codex 项目级 Hook 注册。
- 状态与审计默认在 Skill 的 `runtime/`、宿主侧 `.codex/temp/` 下。

## 3. Hook 注册

安装器会写入或保守合并如下结构；命令使用**项目绝对路径**，因此从项目子目录启动 Codex
也能找到 Hook：

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": ".*",
        "hooks": [
          {
            "type": "command",
            "command": "node \"D:\\path\\to\\project\\.codex\\hooks\\gate-check.mjs\"",
            "timeout": 15
          }
        ]
      }
    ]
  }
}
```

注意：

- **必须信任项目 `.codex` 层**。Codex 不会在未信任的项目中执行项目级 Hook；请按 Codex
  启动时的项目信任提示批准，再重新打开项目。
- Codex CLI `0.171.0-alpha.13.2`（Windows）实测：Hook 以非零码退出时可能只显示
  `PreToolUse Failed` 并**继续执行工具**，不能把 `exit 2` 当作可靠阻断。因此安装器必须注册
  `.codex/hooks/gate-check.mjs` 这个 shim；shim 会把实现层的 `exit 2` 转成 Codex 支持的
  `permissionDecision: "deny"` JSON。**不要**把 `hooks.json` 直接指向
  `engine/gate/gate-check.mjs`。
- 移动项目目录后，绝对路径会失效；重新运行安装器即可修正。
- `.codex/hooks.json` 不是合法 JSON 时，安装器会保留备份并硬失败，不会静默重建用户配置。
- 修改门禁 `PreToolUse` 之外，安装器还会幂等注册 `team-wait-guard` 三条：PreToolUse
  `--dispatch`（matcher `.*`）、Stop `--stop-guard`（matcher `.*`）、PostToolUse `--bind-ask`
  （matcher `Bash|execute_command`）；保留既有 gate-check 条目并做三事件自校验。

### 3.1 POSIX 手工注册模板（`install.sh` 不写 `hooks.json`）

`install.sh` 只复制 Hook 文件、不写注册（运行结束会打印警告）。Linux/macOS 需在**项目根**
手工补注册；命令必须是**项目绝对路径**，否则从子目录启动 Codex 时找不到脚本：

```bash
# 在项目根执行（HOOK_ABS 必须是绝对路径）
HOOK_ABS="$(pwd)/.codex/hooks/gate-check.mjs"
test -f "$HOOK_ABS" || { echo "hook missing: $HOOK_ABS"; exit 1; }

mkdir -p .codex
cat > .codex/hooks.json <<EOF
{
  "hooks": {
    "PreToolUse": [
      { "matcher": ".*",
        "hooks": [ { "type": "command", "command": "node \"$HOOK_ABS\"", "timeout": 15 } ] }
    ]
  }
}
EOF

node -e "JSON.parse(require('fs').readFileSync('.codex/hooks.json','utf8'))" \
  && echo "hooks.json OK"
```

已有 `.codex/hooks.json` 时**不要**直接覆盖：把上面 `hooks.PreToolUse[]` 那一条并入既有数组，
其余条目原样保留（与 `install.ps1` Step 4b 的幂等合并口径一致）。注册后按第 5 节验证；
未注册的形态 = Hook 文件在位但宿主永不调用 = 门禁静默失效。

## 4. `apply_patch` 门禁

Codex 的文件编辑主要走 `apply_patch`，其载荷没有独立的 `filePath`，路径在
`tool_input.command` 的 patch 文本中。Codex adapter 的 Hook 会解析并逐个校验：

- `*** Add File: <path>`
- `*** Update File: <path>`
- `*** Move to: <path>`（同时校验源路径的删除语义和目标路径的写入语义）
- `*** Delete File: <path>`

安全规则：

- patch 缺失 `*** Begin Patch` / `*** End Patch`、没有任何文件操作、出现未知操作头或
  路径无法提取时，**fail-closed**（阻断）。
- 一个 patch 含多个文件时，任一文件未过门禁，整个 patch 在落盘前阻断；不存在“部分写入”。
- 删除操作按删除门禁处理，需要当前阶段/`delete_allow` 豁免；不能借 `apply_patch`
  绕过删除门禁。
- 路径穿越（如 `docs/iterations/../../back-end/x.cs`）按解析后的目标校验，不能绕过
  目录门禁。

门禁结果仍由同一套阶段、并发锁、镜像面、handoff 锁和 state 直写规则判定；
Codex 只是新增了宿主识别和 patch 入口，不应产生第二套业务规则。

## 5. 验证

在安装后的项目根执行：

```powershell
codex --version
codex debug prompt-input "probe" | Select-String iteration-workflow

node .codex\skills\iteration-workflow\scripts\run-gate-tests.mjs --ide codex
python .codex\skills\iteration-workflow\scripts\run-state-tests.py
```

> ★ **非交互复验必带 `--dangerously-bypass-hook-trust`**（V4 实证，2026-11-30）：
> `codex exec "…"` 在不加该 flag 时 hook **零调用**（文件直接落盘、无 `PreToolUse` 记录）——
> 此时看到的"通过"是**假绿**，不是门禁生效。正确形态：
>
> ```powershell
> codex exec --dangerously-bypass-hook-trust "在 docs/iterations/_probe.md 写入一行"
> ```
>
> 判据不看命令输出，而看两处副作用：`.codex/temp/gate-events.jsonl` 出现 `kind=block`、
> 目标文件**不存在**。该 flag 只影响 hook 信任确认，不改变门禁判定。

验收标准：

- `codex debug prompt-input` 能看到 `iteration-workflow` Skill。
- 门禁回归全部 PASS，无 FAIL；`--quick` 只精简明细，不作为验收口径。
- 从 `.codex` 安装副本运行 `run-state-tests.py` 也须全部通过（本机基线 75/75；
  测试夹具固定为 `.codebuddy`/`.claude` 双栏，Codex 宿主由 T29 单独覆盖）。
- Codex 门禁用例至少覆盖：04 阶段 patch 放行、无活跃迭代/01 阶段 patch 阻断、
  `apply_patch` 删除门禁、state 直写、runtime 豁免、畸形 patch、Move 源路径和混合 patch。
- 本机基线（2026-11-30，Codex CLI `0.171.0-alpha.13.2` Windows）：安装态门禁
  `127 PASS / 0 FAIL / 0 SKIP`，状态脚本 `75 passed / 0 failed`；重复安装后
  `.codex/hooks.json` 哈希不变。
- 端到端实测（Codex CLI `0.171.0-alpha.13.2`，2026-11-30）：
  - `apply_patch` 在 04 阶段新增业务文件：Hook 显示 `PreToolUse Completed`，文件落盘；
  - `apply_patch` 在 01 阶段新增业务文件：Hook 显示 `PreToolUse Blocked`，文件未落盘；
  - shell 写命令（`Set-Content`）在 01 阶段：Hook 显示 `PreToolUse Blocked`，文件未落盘。

## 6. 支持边界

| 能力 | 状态 | 说明 |
|---|---|---|
| Skill 发现 | 已验证 | 本机 Codex 可从 `.codex/skills/` 发现；官方文档更推荐 `.agents/skills/`，当前安装器不安装该镜像。 |
| 修改门禁 | 已接入 | `apply_patch` 的 Add/Update/Move/Delete 均进入门禁。 |
| Hook 注册 | 已接入 | `.codex/hooks.json` → `PreToolUse`，安装后有结构化自检。 |
| 跨平台安装 | **仅 Windows** | 已验证 `install.ps1 -Ide codex`；`install.sh` 未接入 `.codex/hooks.json`。 |
| 命令通道门禁 | 沿用现有语义 | Codex shell 工具名与 Claude/CodeBuddy 不完全相同，需以回归结果为准。 |
| Team Agent / 子代理收口 | **已支持（2026-12-17）** | 注册 `team-wait-guard` 三条 hook：`collaborationspawn_agent` + `task_name` 记派发、`collaborationwait_agent` 记 `waits[]` 作消费者证据、Stop 以 stderr + exit 2 阻断。auto-resume 仍不承诺。 |
| 冷启动记忆微核 | **不适用** | Codex 不使用 `.codebuddy/memory/MEMORY.md`；安装器跳过 `setup-gate.py`。 |
| `.claude`/`.codebuddy` 状态双写 | 不承诺 | Codex 使用自身 `.codex/skills/.../runtime/`；现有双写规则仍以原宿主为准。 |

## 7. 故障排查

### Skill 未加载

- 确认从项目根启动 Codex，或让 Codex 打开该目录。
- 执行 `codex debug prompt-input "probe"`，检查输出中是否有 `iteration-workflow`。
- 若当前 Codex 版本只扫描 `.agents/skills/`，不要假设门禁已生效；先补 adapter 再使用。

### Hook 未触发

- 先确认项目 `.codex` 层已被信任。
- 校验 JSON：

  ```powershell
  Get-Content .codex\hooks.json -Raw | ConvertFrom-Json | Out-Null
  ```

- 确认 `hooks.PreToolUse[].hooks[].command` 中的绝对路径存在。
- 检查 Codex 是否输出了 Hook 执行错误或超时；当前安装器设置 `timeout: 15`。

### 门禁误判

- 查看 `.codex/temp/gate-events.jsonl`（或当前实现配置的审计文件）确认
  `host=codex`、`runtime=.codex/skills/iteration-workflow/runtime` 与 patch 路径解析结果。
- 用最小 `apply_patch` 复现，并运行 `run-gate-tests.mjs --ide codex` 对照。

## 8. 安全

项目级 Hook 会在 Codex 运行时执行本地 Node 脚本。只在你信任的仓库中启用；
安装器不会把已有项目 Hook 替换掉，但会修改 `.codex/hooks.json` 并保留备份。
