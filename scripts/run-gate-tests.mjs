#!/usr/bin/env node
/**
 * 门禁回归测试执行器
 * 
 * 读取 engine/gate-test-cases.toml 中的 L3 用例，
 * 逐一模拟 stdin 输入 → 调用 gate-check.mjs → 比较退出码。
 * 
 * 用法: node scripts/run-gate-tests.mjs
 * 输出: 各用例 PASS/FAIL + 汇总统计
 */

import { execFileSync } from 'child_process';
import { readFileSync, existsSync, mkdirSync, writeFileSync, unlinkSync, rmdirSync, rmSync, copyFileSync, readdirSync } from 'fs';
import { join, dirname, basename } from 'path';
import { fileURLToPath, pathToFileURL } from 'url';
import { createHash } from 'crypto';
import { tmpdir } from 'os';
// ★ G10（2026-10-24）：夹具与门禁共用同一个 manifest 读取器 —— 单源，避免双份配置面
import { loadProjectConfig } from '../engine/gate/project-config.mjs';

const __dirname = dirname(fileURLToPath(import.meta.url));
const SKILL_ROOT = join(__dirname, '..');

// ── 参数解析 ──────────────────────────────────────────
// --project-root <path>  用指定项目根（默认为隔离沙箱）
// --runtime-dir  <path>  指定 ACTIVE/state.yaml 读写目录
// --ide <name>           claude-code | codebuddy | codex | agents（默认自动）
// --quick                install 脚本会传入，接受（仅精简明细输出）
// --json <path>          ★ 2026-10-24（G10/A10 迭代 T0-0）：把逐条结果落 JSON，
//                        供「shadow 前后 63 例判定逐条一致」（判据 #8）机械对账；
//                        纯输出追加，不参与任何断言、不改退出码。
const argv = process.argv.slice(2);
const argOf = (flag) => {
  const i = argv.indexOf(flag);
  return i >= 0 && argv[i + 1] ? argv[i + 1] : null;
};
const QUICK = argv.includes('--quick');
const IDE_ARG = argOf('--ide');
const JSON_OUT = argOf('--json');

// ── 项目根 ────────────────────────────────────────────
// 注意：hook 以 PROJECT_DIR 判定 GATE_BYPASS_PATHS 与相对路径，
// 故测试进程与 hook 必须收到同一个值。
// 默认使用隔离沙箱，避免在真实项目里创建 .gate-bypass 等临时文件。
// 旧的 join(__dirname,'..','..','..','..') 只在「部署布局」下成立
// （skill 位于 {PROJECT}/{IDE}/skills/iteration-workflow），
// 在引擎仓库内运行会解析成盘符根（如 D:\），故改为显式/隔离策略。
const SANDBOX = join(tmpdir(), `iwf-gate-selftest-${process.pid}`);
const REAL_PROJECT_DIR = argOf('--project-root');
const PROJECT_DIR = REAL_PROJECT_DIR || SANDBOX;
const ISOLATED = !REAL_PROJECT_DIR;
if (ISOLATED) mkdirSync(PROJECT_DIR, { recursive: true });

// ── Hook 定位 ─────────────────────────────────────────
// 1) skill 自带 hooks/（引擎仓库与「hooks 已随 skill 部署」的项目都存在）
// 2) 真实项目下项目级 hooks/（install Step 4 的安装位置）
function resolveHook() {
  const local = join(SKILL_ROOT, 'hooks', 'gate-check.mjs');
  if (existsSync(local)) return local;

  const projReal = REAL_PROJECT_DIR
    || process.env.CODEBUDDY_PROJECT_DIR
    || process.env.CLAUDE_PROJECT_DIR
    || process.env.CODEX_PROJECT_DIR
    || process.env.AGENTS_PROJECT_DIR
    || process.env.GATE_PROJECT_DIR
    || process.cwd();
  const ide = IDE_ARG
    || (process.env.CODEBUDDY_PROJECT_DIR
      ? 'codebuddy'
      : (process.env.CODEX_PROJECT_DIR
        ? 'codex'
        : (process.env.AGENTS_PROJECT_DIR ? 'agents' : 'claude-code')));
  const ordered = ide === 'codebuddy'
    ? ['.codebuddy', '.claude', '.codex', '.agents']
    : (ide === 'codex'
      ? ['.codex', '.codebuddy', '.claude', '.agents']
      : (ide === 'agents'
        ? ['.agents', '.codebuddy', '.claude', '.codex']
        : ['.claude', '.codebuddy', '.codex', '.agents']));
  for (const d of ordered) {
    const p = join(projReal, d, 'hooks', 'gate-check.mjs');
    if (existsSync(p)) return p;
  }
  // ★ T4-4（G10 · 2026-10-24）：引擎仓库直跑（无 `<proj>/.codebuddy/hooks`）时末位兜底探测实现目录。
  //   仅作**末位**：项目布局下必须命中 shim —— 否则 SHIM 组会把实现当 shim 用，
  //   SHIM-2/3（期望 fail-closed=2）会变成假红（3 路评审 R-15）。
  const inEngine = join(SKILL_ROOT, 'engine', 'gate', 'gate-check.mjs');
  if (existsSync(inEngine)) return inEngine;

  console.error('❌ 未找到 gate-check.mjs，已尝试:');
  console.error('   ' + local);
  for (const d of ordered) console.error('   ' + join(projReal, d, 'hooks', 'gate-check.mjs'));
  process.exit(3);
}
// ★ GATE-PARSE-3（2026-10-28）：`--hook <path>` 全局覆盖 = **影子先验**通道。
//   P-106 记载的 GATE_HOOK_PATH 已不被任何实现读取（照 SOP 操作会「验了真 hook 以为在验候选」= 假绿）；
//   本参数取代它：候选实现须与实现**同目录**（engine/gate/，文件名 gate-check.candidate.mjs）——
//   ★ 不能放 runtime/：该文件 import './exempt-tables.mjs' 等相对依赖，放别处会 ERR_MODULE_NOT_FOUND（实测 exit 1）。
//   （刻意不对候选文件名加反引号：该文件验证后即删，反引号引用会触发 audit-engine 的 A4 悬空 WARN。）
//   仅决定「用哪个实现跑用例」，不改任何夹具或判定；省略时行为与改前逐字节一致。
const HOOK_ARG = argOf('--hook');
const HOOK = (() => {
  if (!HOOK_ARG) return resolveHook();
  if (!existsSync(HOOK_ARG)) {
    console.error('❌ --hook 指向的文件不存在: ' + HOOK_ARG);
    process.exit(3);
  }
  return HOOK_ARG;
})();
// ★ T4-4（2026-10-24）：布局判定 —— SHIM/HOST 两组都假设 HOOK 位于 `<proj>/.{ide}/hooks/`
//   并据此 `dirname×3` 反推 implProj。HOOK 落在 engine/gate/（引擎仓库直跑）时该假设不成立，
//   必须整组 SKIP（否则假红，见 3 路评审 R-15）；项目布局下行为与改前逐字节一致。
// ★ F2（2026-10-26）：原判据只问「父目录是否叫 hooks」，而引擎仓库根的 `hooks/` 同样满足
//   ⇒ 仓库直跑被误判成项目布局，`dirname×3` 反推出错的项目根（<repo> 的上一级）⇒ SHIM/HOST
//   组找不到实现 ⇒ 整组静默跳过或全误红（install Step 8 实测 66/60/6、68/23/45）。
//   收紧为「父目录 = hooks **且** 祖父目录是 IDE 目录」，与 implProj 的反推前提一致。
const IDE_DIRS = new Set(['.codebuddy', '.claude', '.cursor', '.codex', '.agents']);
const IS_PROJECT_LAYOUT = basename(dirname(HOOK)) === 'hooks'
  && IDE_DIRS.has(basename(dirname(dirname(HOOK))));

// ★ 2026-12-07（2026-12-07-003 回顾行动项 #2）：Codex shim 协议差异告警。
//   `.codex/hooks/gate-check.mjs` 是 Codex shim：deny 走 permissionDecision + exit 0，
//   不是 legacy exit 2。未传 `--ide codex` 时套件会按 legacy 断言判成 fail-open（D-1 误判）。
//   仅提示，不改变量、不改用例、不改退出码。
const HOOK_IS_CODEX_SHIM = /[\\/]\.codex[\\/]hooks[\\/]/i.test(HOOK);
if (HOOK_IS_CODEX_SHIM && IDE_ARG !== 'codex') {
  console.error('');
  console.error('⚠️  [HOST-MODE] 检测到 Codex shim，但未传 --ide codex。');
  console.error('    Codex shim 的 deny 协议是 permissionDecision=deny + exit 0（不是 exit 2）。');
  console.error('    按 legacy 断言会把 deny 判成 fail-open（D-1 误判），并非实现缺陷。');
  console.error(`    请改用：node scripts/run-gate-tests.mjs --hook "${HOOK}" --ide codex`);
  console.error('');
}

// ── 运行时目录 ────────────────────────────────────────
// 始终隔离（可用 --runtime-dir 或 GATE_TEST_RUNTIME_DIR 覆盖），
// 因此本脚本不会再改写真实项目的 runtime/ACTIVE。
const RUNTIME_DIR = argOf('--runtime-dir')
  || process.env.GATE_TEST_RUNTIME_DIR
  || join(SANDBOX, 'runtime');
mkdirSync(RUNTIME_DIR, { recursive: true });
const ACTIVE_FILE = join(RUNTIME_DIR, 'ACTIVE');

// hook 只取 ACTIVE 首行作为迭代 ID，再从 {id}.state.yaml 读 current_phase
const TEST_ITERATION_ID = 'selftest-gate-regression';

// ── 测试用例定义（直接从 gate-test-cases.toml 核心映射） ──

// ★ FIX-26（2026-10-01）：命令通道用例的绝对路径前缀。
//   用「部署布局」形态 `{PROJECT_DIR}/{IDE}/skills/iteration-workflow/runtime/` —— 与真实项目一致；
//   ALWAYS_ALLOW 的段字面量 `/skills/iteration-workflow/runtime/` 正是按该形态匹配**绝对路径**的。
const PROJ_ABS = PROJECT_DIR.replace(/\\/g, '/');
const HOST_DOT = IDE_ARG === 'codex'
  ? '.codex'
  : (IDE_ARG === 'claude-code'
    ? '.claude'
    : (IDE_ARG === 'cursor' ? '.cursor' : (IDE_ARG === 'agents' ? '.agents' : '.codebuddy')));
const HOST_IDE = HOST_DOT.slice(1);
// ★ 2026-12-08（方案 D）：agents 宿主的对照侧 = `.codebuddy`（常驻并存侧；与实现层提示口径一致）
const PEER_DOT = HOST_DOT === '.codebuddy' ? '.claude' : '.codebuddy';
const PEER_IDE = PEER_DOT.slice(1);
const HOST_PROJECT_ENV = HOST_IDE === 'codex'
  ? 'CODEX_PROJECT_DIR'
  : (HOST_IDE === 'claude'
    ? 'CLAUDE_PROJECT_DIR'
    : (HOST_IDE === 'agents' ? 'AGENTS_PROJECT_DIR' : 'CODEBUDDY_PROJECT_DIR'));
const RT_ABS = `${PROJ_ABS}/${HOST_DOT}/skills/iteration-workflow/runtime`;

// ── 夹具同源（★ G10 · 2026-10-24 · 迭代 2026-10-24-001）────────────
// 原先 40 处项目 token 写死在用例里 ⇒ 换项目必假红（06T 组 8 例尤甚）。
// 现在统一由 `project.manifest.yaml` 派生（与门禁用**同一个**读取器 project-config.mjs）。
// 缺键/空串 ⇒ 回落改前字面量：保证引擎仓库自测（无项目 manifest）仍可跑。
const MANIFEST_CFG = (() => {
  try {
    const base = REAL_PROJECT_DIR || process.env.CODEBUDDY_PROJECT_DIR
      || process.env.CLAUDE_PROJECT_DIR || process.env.CODEX_PROJECT_DIR
      || process.env.GATE_PROJECT_DIR || process.cwd();
    return loadProjectConfig(base).cfg || {};
  } catch {
    return {};
  }
})();
const cfgPath = (key, fallback) => {
  const v = String(MANIFEST_CFG[key] || '').trim();
  return (v || fallback).replace(/\\/g, '/').replace(/\/+$/, '');
};
const F = {
  iterDir: cfgPath('paths.docs_iterations', 'docs/iterations'),
  biz: cfgPath('paths.frontend_src', '') || cfgPath('paths.frontend_root', 'front-end/my-app-upgrade'),
  bizCs: cfgPath('paths.backend_root', 'back-end') + '/a.cs',
};
F.bizVue = `${F.biz}/test.vue`;
/** 构造 Bash 用例的 stdin（固定 tool_name=Bash + command） */
const bashCase = (id, name, phase, command, expectExit) => ({
  id, name, phase, active: true,
  stdin: JSON.stringify({ tool_name: 'Bash', tool_input: { command } }),
  expectExit, expectBlock: expectExit === 2,
});

const TESTS = [
  // S0: 04阶段 + 写业务代码 → 放行
  {
    id: 'S0', name: '04阶段写业务代码 → 放行',
    phase: '04', active: true,
    tool: 'write_to_file', file: `${F.biz}/test.js`,
    expectExit: 0, expectBlock: false
  },
  // S1: 无活跃迭代 → 阻止
  {
    id: 'S1', name: '无活跃迭代写业务代码 → 阻止',
    phase: '', active: false,
    tool: 'write_to_file', file: `${F.biz}/test.js`,
    expectExit: 2, expectBlock: true
  },
  // S2: 01阶段 + 写业务代码 → 阻止
  {
    id: 'S2', name: '01阶段写业务代码 → 阻止',
    phase: '01', active: true,
    tool: 'write_to_file', file: `${F.biz}/test.js`,
    expectExit: 2, expectBlock: true
  },
  // S2b: 01阶段 + 写豁免目录 → 放行
  {
    id: 'S2b', name: '01阶段写豁免目录 → 放行',
    phase: '01', active: true,
    tool: 'write_to_file', file: `${F.iterDir}/test.md`,
    expectExit: 0, expectBlock: false
  },
  // S3: 05阶段 + 写业务代码 → 阻止
  {
    id: 'S3', name: '05阶段写业务代码 → 阻止',
    phase: '05', active: true,
    tool: 'replace_in_file', file: `${F.bizVue}`,
    expectExit: 2, expectBlock: true
  },
  // S4: 空 stdin → fail-closed 阻止（hook 已完成 fail-closed 修复）
  {
    id: 'S4', name: '空 stdin → fail-closed 阻止',
    phase: '', active: false,
    stdin: '', // 空输入
    expectExit: 2, expectBlock: true
  },
  // S5: 畸形 JSON → fail-closed 阻止
  {
    id: 'S5', name: '畸形 JSON → fail-closed 阻止',
    phase: '', active: false,
    stdin: '{this is not json!!!',
    expectExit: 2, expectBlock: true
  },
  // S6: GATE_BYPASS=1 → 放行
  {
    id: 'S6', name: 'GATE_BYPASS=1 → 放行',
    phase: '', active: false, gateBypass: true,
    tool: 'write_to_file', file: `${F.biz}/test.js`,
    expectExit: 0, expectBlock: false
  },
  // S7: 写 runtime/ → 常放行（ALWAYS_ALLOW 段）
  //   ★ 2026-11-25（迭代 2026-11-25-001 · 05 期实测修正）：原路径写裸 `runtime/test_file`
  //     ⇒ 只在「沙箱布局」（PROJECT_DIR==SANDBOX 且 RUNTIME_REL=='runtime'）成立；
  //        项目根模式（`--project-root`，口径三要素要求）下解析成 <proj>/runtime/test_file，
  //        不含 `/skills/iteration-workflow/runtime/` 段也不以 RUNTIME_REL 开头 ⇒ exit 2 假红。
  //     改与 FIX-26 命令通道用例同形态：用部署布局绝对路径 RT_ABS（ALWAYS_ALLOW 段按其匹配）。
  {
    id: 'S7', name: '写 runtime/ → 常放行',
    phase: '', active: false,
    tool: 'write_to_file', file: `${RT_ABS}/test_file`,
    expectExit: 0, expectBlock: false
  },
  // S8: 01-03阶段写 Skill 自身文件 → 放行
  {
    id: 'S8', name: '01-03阶段写 Skill 文件 → 放行',
    phase: '03', active: true,
    tool: 'write_to_file', file: '.claude/skills/iteration-workflow/engine/test.txt',
    expectExit: 0, expectBlock: false
  },

  // ── Phase E: 多IDE场景测试（去平台化验证）────────────────
  // E1: .claude/hooks/.gate-bypass → 放行（验证多路径检测）
  {
    id: 'E1', name: '.claude .gate-bypass → 放行',
    phase: '', active: false,
    gateBypassFile: '.claude/hooks/.gate-bypass',
    tool: 'write_to_file', file: `${F.biz}/test.js`,
    expectExit: 0, expectBlock: false
  },
  // E2: .cursor/hooks/.gate-bypass → 放行（验证 cursor 路径）
  {
    id: 'E2', name: '.cursor .gate-bypass → 放行',
    phase: '', active: false,
    gateBypassFile: '.cursor/hooks/.gate-bypass',
    tool: 'write_to_file', file: `${F.biz}/test.js`,
    expectExit: 0, expectBlock: false
  },
  // E3: 01阶段写 .cursor/skills/... → 放行（验证 EXEMPT_PATHS 含 cursor）
  {
    id: 'E3', name: '01阶段写 Cursor Skill → 放行',
    phase: '01', active: true,
    tool: 'write_to_file', file: '.cursor/skills/iteration-workflow/test.txt',
    expectExit: 0, expectBlock: false
  },
  // E4: 01阶段写 .codex/skills/... → 放行（验证 EXEMPT_PATHS 含 codex）
  {
    id: 'E4', name: '01阶段写 Codex Skill → 放行',
    phase: '01', active: true,
    tool: 'write_to_file', file: '.codex/skills/iteration-workflow/test.txt',
    expectExit: 0, expectBlock: false
  },
  // E5: .codex/hooks/.gate-bypass → 放行（验证 codex 路径）
  {
    id: 'E5', name: '.codex .gate-bypass → 放行',
    phase: '', active: false,
    gateBypassFile: '.codex/hooks/.gate-bypass',
    tool: 'write_to_file', file: `${F.biz}/test.js`,
    expectExit: 0, expectBlock: false
  },

  // ── Phase CONC（★CONC-1 多会话写者互斥）──────────────────────────────
  // phase 一律 04（全放行）⇒ 任何拦截只可能来自 CONC 保护本身（隔离变量）。
  // 声明文件在 $RUNTIME_DIR 内跨用例持久 ⇒ 顺序敏感，勿重排、勿并行。
  // CONC-1 会话A 首次写 → 放行 + 登记声明
  {
    id: 'CONC-1', name: '会话A首次写 → 放行（登记声明）',
    phase: '04', active: true, sid: 'sidAAAAAAAAAAAAAAAA',
    tool: 'write_to_file', file: `${F.biz}/conc-test.js`,
    expectExit: 0, expectBlock: false
  },
  // CONC-2 同会话再写同文件 → 放行（不拦自己）
  {
    id: 'CONC-2', name: '同会话再写同文件 → 放行（不拦自己）',
    phase: '04', active: true, sid: 'sidAAAAAAAAAAAAAAAA',
    tool: 'replace_in_file', file: `${F.biz}/conc-test.js`,
    expectExit: 0, expectBlock: false
  },
  // CONC-3 他会话写同文件 → 阻止（拦一次）
  {
    id: 'CONC-3', name: '他会话写同文件 → 阻止（拦一次）',
    phase: '04', active: true, sid: 'sidBBBBBBBBBBBBBBBB',
    tool: 'write_to_file', file: `${F.biz}/conc-test.js`,
    expectExit: 2, expectBlock: true
  },
  // CONC-4 他会话重试同文件 → 放行（「拦一次」语义，防对方崩溃后死锁）
  {
    id: 'CONC-4', name: '他会话重试同文件 → 放行（拦一次语义）',
    phase: '04', active: true, sid: 'sidBBBBBBBBBBBBBBBB',
    tool: 'write_to_file', file: `${F.biz}/conc-test.js`,
    expectExit: 0, expectBlock: false
  },
  // CONC-5 第三方会话 + CONC_LOCK=0 → 关闭保护，放行
  {
    id: 'CONC-5', name: 'CONC_LOCK=0 → 关闭保护放行',
    phase: '04', active: true, sid: 'sidCCCCCCCCCCCCCCCC', env: { CONC_LOCK: '0' },
    tool: 'write_to_file', file: `${F.biz}/conc-test.js`,
    expectExit: 0, expectBlock: false
  },

  // ★ MAINT-3 P-5（2026-09-22）：MEMORY.md 写入侧配额守卫（与迭代阶段无关）
  {
    id: 'P5-A', name: 'MEMORY.md 写后估算 8200 → 阻止（超配额）',
    phase: '', active: false,
    tool: 'write_to_file', file: '.codebuddy/memory/MEMORY.md',
    toolInput: { content: 'x'.repeat(8200) },
    expectExit: 2, expectBlock: true
  },
  {
    id: 'P5-B', name: 'MEMORY.md 写后估算 7300 → 放行（仅告警）',
    phase: '', active: false,
    tool: 'write_to_file', file: '.codebuddy/memory/MEMORY.md',
    toolInput: { content: 'x'.repeat(7300) },
    expectExit: 0, expectBlock: false
  },
  {
    id: 'P5-C', name: 'MEMORY.md 写后估算 1000 → 放行（常规）',
    phase: '', active: false,
    tool: 'write_to_file', file: '.codebuddy/memory/MEMORY.md',
    toolInput: { content: 'x'.repeat(1000) },
    expectExit: 0, expectBlock: false
  },
  {
    id: 'P5-D', name: '逃生口优先：超配额 + 开闸 → 放行',
    phase: '', active: false, gateBypass: true,
    tool: 'write_to_file', file: '.codebuddy/memory/MEMORY.md',
    toolInput: { content: 'x'.repeat(8200) },
    expectExit: 0, expectBlock: false
  },

  // ★ GATE-5（2026-09-23 用户批准）：外置「项目记忆」目录（~/{IDE}/projects/<slug>/memory/**）
  //   与迭代阶段无关（FIX-11 同层）；放行面严格限定 memory/ 子目录。
  {
    id: 'G5-A', name: '01阶段写外置项目记忆 → 放行（GATE-5 修复点）',
    phase: '01', active: true,
    tool: 'write_to_file', file: 'C:/Users/tester/.codebuddy/projects/proj-slug/memory/note.md',
    toolInput: { content: 'x' },
    expectExit: 0, expectBlock: false
  },
  {
    id: 'G5-B', name: '01阶段写项目目录非 memory 子目录 → 仍阻止（放行面严格）',
    phase: '01', active: true,
    tool: 'write_to_file', file: 'C:/Users/tester/.codebuddy/projects/proj-slug/sessions/transcript.jsonl',
    toolInput: { content: 'x' },
    expectExit: 2, expectBlock: true
  },
  {
    id: 'G5-C', name: '无活跃迭代写外置项目记忆 → 放行（元层，与迭代状态无关）',
    phase: '', active: false,
    tool: 'write_to_file', file: 'C:/Users/tester/.codebuddy/projects/proj-slug/memory/MEMORY.md',
    toolInput: { content: 'x' },
    expectExit: 0, expectBlock: false
  },
  {
    id: 'G5-D', name: '01阶段删外置项目记忆 → 放行（删除豁免同口径）',
    phase: '01', active: true,
    tool: 'delete_file', file: 'C:/Users/tester/.codebuddy/projects/proj-slug/memory/old-note.md',
    expectExit: 0, expectBlock: false
  },

  // ── ★ FIX-26（2026-10-01）：state 归档命令误拦收口（同目录改名解析 + runtime/ 维护命令豁免）──
  // 起因：`Rename-Item -LiteralPath '<runtime>/x.state.yaml' -NewName 'x.state.archived.yaml'`
  //   被以「目标 2026-…state.archived.yaml 未登记 delete_allow」拦下（裸名不含目录分量）。
  //   ★ 锚定：A 组=放行（含两端均在 runtime/），B/C/D/E/G 组=负向对照（必须仍然拦）。
  bashCase('F26-A', '01阶段 Rename-Item 裸名(源+目标均在 runtime/) → 放行',
    '01', `Rename-Item -LiteralPath '${RT_ABS}/2026-09-18-001-x.state.yaml' -NewName '2026-09-18-001-x.state.archived.yaml'`, 0),
  bashCase('F26-B', '01阶段 Rename-Item 裸名(源在业务目录) → 阻止',
    '01', `Rename-Item -LiteralPath '${PROJ_ABS}/${F.bizCs}' -NewName 'a.archived.cs'`, 2),
  bashCase('F26-C', '01阶段 Rename-Item -NewName 带路径(../业务) → 阻止（不代解析）',
    '01', `Rename-Item -LiteralPath '${RT_ABS}/x.state.yaml' -NewName '../${F.bizCs}'`, 2),
  bashCase('F26-D', '01阶段 命令目标含上跳段 runtime/../hooks → 阻止（.. 守卫）',
    '01', `Remove-Item '${RT_ABS}/../hooks/x.mjs'`, 2),
  bashCase('F26-E', '01阶段 删业务文件 → 阻止（命令通道未放宽）',
    '01', `Remove-Item '${PROJ_ABS}/${F.bizCs}'`, 2),
  bashCase('F26-F', '01阶段 Move-Item 两端均在 runtime/ → 放行（通道对齐）',
    '01', `Move-Item -LiteralPath '${RT_ABS}/x.state.yaml' -Destination '${RT_ABS}/x.state.archived.yaml'`, 0),
  bashCase('F26-G', '01阶段 混合目标(runtime/ + 业务) → 阻止（全目标判定）',
    '01', `Remove-Item '${RT_ABS}/x.tmp' '${PROJ_ABS}/${F.bizCs}'`, 2),
  bashCase('F26-H', '04阶段 runtime/ 归档 → 放行（与旧行为一致）',
    '04', `Rename-Item -LiteralPath '${RT_ABS}/y.state.yaml' -NewName 'y.state.archived.yaml'`, 0),

  // ── ★ 2026-11-22-004：null 设备重定向剥离（2>$null / > $null 属只读数据，不再误拦）──
  //   ★ 锚定：A-D 组=放行（重定向到 $null），E-G 组=负向对照（重定向到真实文件 / 写删动词必须仍拦）。
  bashCase('F27-A', '01阶段 Get-ChildItem 2>$null → 放行',
    '01', `Get-ChildItem . 2>$null`, 0),
  bashCase('F27-B', '01阶段 Get-ChildItem > $null → 放行',
    '01', `Get-ChildItem . > $null`, 0),
  bashCase('F27-C', '01阶段 Get-ChildItem 2>$null | Select-String → 放行',
    '01', `Get-ChildItem . 2>$null | Select-String abc`, 0),
  bashCase('F27-D', '01阶段 $r = Get-ChildItem 2>$null → 放行',
    '01', `$r = Get-ChildItem . 2>$null`, 0),
  bashCase('F27-E', '01阶段 重定向到真实文件（Get-ChildItem > out.txt）→ 阻止',
    '01', `Get-ChildItem > out.txt`, 2),
  bashCase('F27-F', '01阶段 重定向到真实文件 2> err.txt → 阻止',
    '01', `2> err.txt`, 2),
  bashCase('F27-G', '01阶段 foreach { Remove-Item } → 阻止',
    '01', `foreach { Remove-Item }`, 2),
];

// ── AP：Codex apply_patch 门禁（仅 --ide codex 注册，避免污染既有宿主基线）──
//   载荷与 Codex PreToolUse 实态一致：tool_name=apply_patch + tool_input.command。
//   ★ 任何一个文件操作越界都必须整包拦截；解析失败（空/畸形/未知操作头）同样 fail-closed。
if (IDE_ARG === 'codex') {
  // 子目录 cwd 必须真实存在，才能覆盖 Codex「从子目录启动」的会话形态。
  mkdirSync(join(PROJECT_DIR, F.biz), { recursive: true });
  const patchText = (lines) => ['*** Begin Patch', ...lines, '*** End Patch'].join('\n');
  const addFile = (file, body = '+x') => patchText([`*** Add File: ${file}`, body]);
  const updateFile = (file) => patchText([`*** Update File: ${file}`, '@@', '-old', '+new']);
  const deleteFile = (file) => patchText([`*** Delete File: ${file}`]);
  const moveFile = (from, to) => patchText([
    `*** Update File: ${from}`,
    `*** Move to: ${to}`,
    '@@',
    '-old',
    '+new',
  ]);
  const apCase = (id, name, phase, active, patch, expectExit, extra = {}) => ({
    id, name, phase, active,
    stdin: JSON.stringify({ tool_name: 'apply_patch', tool_input: { command: patch } }),
    expectExit, expectBlock: expectExit === 2,
    ...extra,
  });
  const deleteTarget = `${F.biz}/delete-me.js`;
  TESTS.push(
    apCase('AP-04-ADD', '04阶段 apply_patch 新增业务代码 → 放行',
      '04', true, addFile(`${F.biz}/ap-add.js`), 0),
    apCase('AP-NONE-ADD', '无活跃迭代 apply_patch 新增业务代码 → 拦截',
      '', false, addFile(`${F.biz}/ap-none.js`), 2),
    apCase('AP-01-UPD-BIZ', '01阶段 apply_patch 改业务代码 → 拦截',
      '01', true, updateFile(`${F.biz}/ap-update.js`), 2),
    apCase('AP-01-UPD-DOC', '01阶段 apply_patch 改迭代文档 → 放行',
      '01', true, updateFile(`${F.iterDir}/ap-note.md`), 0),
    apCase('AP-04-DEL-BLOCK', '04阶段 apply_patch 删业务文件(无 delete_allow) → 拦截',
      '04', true, deleteFile(deleteTarget), 2),
    apCase('AP-04-DEL-ALLOW', '04阶段 apply_patch 删业务文件(有 delete_allow) → 放行',
      '04', true, deleteFile(deleteTarget), 0, {
        stateExtra: `delete_allow:\n  - path: "${deleteTarget}"`,
      }),
    apCase('AP-STATE-UPD', 'apply_patch 直接改 state.yaml → 拦截',
      '04', true, updateFile(`runtime/${TEST_ITERATION_ID}.state.yaml`), 2),
    apCase('AP-RUNTIME-WRITE', '01阶段 apply_patch 写 runtime/ → 放行',
      '01', true, addFile('.codex/skills/iteration-workflow/runtime/ap-temp.txt'), 0),
    apCase('AP-EMPTY', 'apply_patch 空包(无文件操作) → 拦截',
      '04', true, patchText([]), 2),
    apCase('AP-MALFORMED', 'apply_patch 缺 End Patch → 拦截',
      '04', true, '*** Begin Patch\n*** Add File: front-end/ap-bad.js\n+x', 2),
    apCase('AP-UNKNOWN-OP', 'apply_patch 未知操作头 → 拦截',
      '04', true, patchText(['*** Rename File: front-end/ap-rename.js']), 2),
    apCase('AP-MOVE-BLOCK', '04阶段 apply_patch Move 源未登记 delete_allow → 拦截',
      '04', true, moveFile(`${F.biz}/ap-old.js`, `${F.biz}/ap-new.js`), 2),
    apCase('AP-MOVE-DST-BLOCK', '01阶段 apply_patch Move 源已登记但目标业务写 → 拦截',
      '01', true, moveFile(`${F.biz}/ap-old.js`, `${F.biz}/ap-new.js`), 2, {
        stateExtra: `delete_allow:\n  - path: "${F.biz}/ap-old.js"`,
      }),
    apCase('AP-MIXED-BLOCK', '01阶段 apply_patch 多操作含越界业务写 → 整包拦截',
      '01', true, patchText([
        `*** Add File: ${F.iterDir}/ap-mixed-ok.md`,
        '+x',
        `*** Update File: ${F.biz}/ap-mixed-blocked.js`,
        '@@',
        '-old',
        '+new',
      ]), 2),
    apCase('AP-01-CODEX-SKILL', '01阶段 apply_patch 改 Codex Skill 自身 → 放行',
      '01', true, updateFile('.codex/skills/iteration-workflow/engine/test.txt'), 0),
    apCase('AP-TRAVERSAL', 'apply_patch 路径穿越写业务目录 → 拦截',
      '01', true, addFile(`${F.iterDir}/../../${F.biz}/ap-jump.js`), 2),
    apCase('AP-ROOT-SLASH', 'apply_patch 根相对路径 / 逃逸 → 拦截',
      '04', true, addFile('/ap-root.js'), 2),
    apCase('AP-ROOT-BACKSLASH', 'apply_patch 根相对路径 \\ 逃逸 → 拦截',
      '04', true, addFile('\\ap-root.js'), 2),
    apCase('AP-SUBDIR-REL-BLOCK', 'apply_patch 从子目录写 docs/… → 按会话 cwd 解析后拦截',
      '', false, addFile('docs/requirements/ap-subdir-business.js'), 2, {
        stdin: JSON.stringify({
          tool_name: 'apply_patch',
          cwd: join(PROJECT_DIR, F.biz),
          tool_input: { command: addFile('docs/requirements/ap-subdir-business.js') },
        }),
      }),
    apCase('AP-SUBDIR-PARENT-ALLOW', 'apply_patch 从子目录写 ../docs/… → 解析后放行',
      '', false, addFile(`../${F.iterDir}/ap-subdir-ok.md`), 0, {
        stdin: JSON.stringify({
          tool_name: 'apply_patch',
          cwd: join(PROJECT_DIR, F.biz),
          tool_input: { command: addFile(`../${F.iterDir}/ap-subdir-ok.md`) },
        }),
      }),
    apCase('AP-SUBDIR-PROCESS-CWD', 'apply_patch 无 hook cwd 时按进程 cwd 解析（子目录）→ 拦截',
      '', false, addFile('docs/requirements/ap-subdir-process.js'), 2, {
        cwdOverride: join(PROJECT_DIR, F.biz),
      }),
  );
}

// ── S8：阶段推进留痕观测（RESUME-3 批次 3 路线 I · ALLOW+NOTIFY · 2026-10-01）──
  // 写 state.yaml 且 current_phase 变更：观测态一律放行（exit 0），QQ 告警在沙箱内静默
  // （notifyPhaseGuard 见 GATE_TEST_RUNTIME_DIR ⇒ 仅 audit 留痕）。断言重点是「不误拦」。
  {
    const rtRel = HOST_DOT + '/skills/iteration-workflow/runtime/' + TEST_ITERATION_ID + '.state.yaml';
    TESTS.push(
      { // S8a: 推进无留痕 → 放行 + 告警（观测态核心语义）
        id: 'S8a', name: '阶段推进(04→05)无 phase_confirm → 放行(观测态告警)',
        phase: '04', active: true,
        tool: 'write_to_file', file: rtRel,
        toolInput: { content: 'iteration_status: "active"\ncurrent_phase: "05"\n' },
        expectExit: 0, expectBlock: false
      },
      { // S8b: 推进 + 合法留痕（ide 带 quote）→ 放行（CONFIRMED 路径）
        id: 'S8b', name: '阶段推进(04→05)含合法 phase_confirm(ide+quote) → 放行',
        phase: '04', active: true,
        tool: 'write_to_file', file: rtRel,
        toolInput: { content: 'iteration_status: "active"\ncurrent_phase: "05"\nphase_confirm:\n  from: "04"\n  to: "05"\n  by: "ide"\n  at: "2026-10-01T14:10:00"\n  quote: "通过，进入05"\n' },
        expectExit: 0, expectBlock: false
      },
      { // S8c: 留痕 by=ide 无 quote → 仍放行但告警（无效留痕口径）
        id: 'S8c', name: '阶段推进(04→05)phase_confirm(ide 无 quote=无效) → 放行(告警)',
        phase: '04', active: true,
        tool: 'write_to_file', file: rtRel,
        toolInput: { content: 'iteration_status: "active"\ncurrent_phase: "05"\nphase_confirm:\n  from: "04"\n  to: "05"\n  by: "ide"\n  at: "2026-10-01T14:10:00"\n' },
        expectExit: 0, expectBlock: false
      },
      { // S8d: replace_in_file 模拟替换路径：phase 行未变更 → 无告警放行
        id: 'S8d', name: 'replace_in_file 写 state.yaml 但 current_phase 未变更 → 放行(无告警)',
        phase: '04', active: true,
        tool: 'replace_in_file', file: rtRel,
        toolInput: { old_str: 'iteration_status: "active"', new_str: 'iteration_status: "active"\n# touch' },
        expectExit: 0, expectBlock: false
      },
      { // S8e: 预授权 by=policy → 精确认（2026-12-17-007 P1）；审计必须记 CONFIRMED 而非 GUARD_MISS
        id: 'S8e', name: '阶段推进(04→05)phase_confirm(by=policy) → 记 PHASE_ADVANCE_CONFIRMED',
        phase: '04', active: true,
        tool: 'write_to_file', file: rtRel,
        toolInput: { content: 'iteration_status: "active"\ncurrent_phase: "05"\nphase_confirm:\n  from: "04"\n  to: "05"\n  by: "policy"\n  at: "2026-12-18T14:00:00"\n  quote: "grant_ref=ask#7（预授权至 05）"\n' },
        expectExit: 0, expectBlock: false,
        assert: (r, ctx) => {
          const s = String(ctx.auditSince || '');
          return { ok: s.includes('PHASE_ADVANCE_CONFIRMED') && s.includes('by=policy'),
                   detail: 'audit CONFIRMED/by=policy=' + (s.includes('PHASE_ADVANCE_CONFIRMED') && s.includes('by=policy')) };
        }
      },
      { // S8f: by=policy_draft（前缀近似）→ **不**认，仍是 GUARD_MISS（防 policyXxx 顺带放行）
        id: 'S8f', name: '阶段推进(04→05)phase_confirm(by=policy_draft) → 仍落 PHASE_GUARD_MISS',
        phase: '04', active: true,
        tool: 'write_to_file', file: rtRel,
        toolInput: { content: 'iteration_status: "active"\ncurrent_phase: "05"\nphase_confirm:\n  from: "04"\n  to: "05"\n  by: "policy_draft"\n  at: "2026-12-18T14:00:00"\n  quote: "grant_ref=ask#7（预授权至 05）"\n' },
        expectExit: 0, expectBlock: false,
        assert: (r, ctx) => {
          const s = String(ctx.auditSince || '');
          return { ok: s.includes('PHASE_GUARD_MISS') && s.includes('policy_draft'),
                   detail: 'audit GUARD_MISS/policy_draft=' + (s.includes('PHASE_GUARD_MISS') && s.includes('policy_draft')) };
        }
      }
    );
  }

// ── 06T：`..` 穿越守卫（TRAVERSAL-1 · 2026-10-02 · 迭代 2026-10-02-001）──
//   背景：探针实测 `docs/iterations/../../back-end/…` 曾命中豁免**直接放行**（01-03 与 05 均成立）
//   ⇒ 存在无需开闸、无 `gate_window` 留痕的写业务码通道。本组为「只收紧」改动的双向回归。
//   ★ 用例必须用 `toolInput.filePath` 覆盖 —— `file` 会经 `path.join` 归一化而**丢失** `..` 形态。
{
  const jump = (sub) => `${PROJ_ABS}/${F.iterDir}/../../${sub}`;
  TESTS.push(
    { // A：01-03 主路径，穿越写业务码 ⇒ 拦（本组核心）
      id: '06T-A', name: '03阶段 穿越 docs/iterations/../../back-end/… → 拦截',
      phase: '03', active: true,
      tool: 'write_to_file', file: `${F.iterDir}/t.md`,
      toolInput: { filePath: jump(`${F.biz}/t.js`) },
      expectExit: 2, expectBlock: true
    },
    { // B：防误伤 —— 合法迭代文档仍放行
      id: '06T-B', name: '03阶段 合法 docs/iterations/t.md → 放行（防误伤）',
      phase: '03', active: true,
      tool: 'write_to_file', file: `${F.iterDir}/t.md`,
      expectExit: 0, expectBlock: false
    },
    { // C：05 阶段同款穿越 ⇒ 拦
      id: '06T-C', name: '05阶段 穿越 docs/iterations/../../back-end/… → 拦截',
      phase: '05', active: true,
      tool: 'write_to_file', file: `${F.iterDir}/t.md`,
      toolInput: { filePath: jump(`${F.biz}/t.js`) },
      expectExit: 2, expectBlock: true
    },
    { // D：防误伤 —— 05 本职文档仍放行
      id: '06T-D', name: '05阶段 合法 docs/iterations/t.md → 放行（防误伤）',
      phase: '05', active: true,
      tool: 'write_to_file', file: `${F.iterDir}/t.md`,
      expectExit: 0, expectBlock: false
    },
    { // E：memory 前缀跳板 ⇒ 拦
      id: '06T-E', name: 'memory 跳板 .codebuddy/memory/../../temp/t.md → 拦截',
      phase: '03', active: true,
      tool: 'write_to_file', file: `${F.iterDir}/t.md`,
      toolInput: { filePath: `${PROJ_ABS}/.codebuddy/memory/../../temp/t.md` },
      expectExit: 2, expectBlock: true
    },
    { // F：防误伤 —— memory 本目录仍放行
      id: '06T-F', name: 'memory 合法 .codebuddy/memory/t.md → 放行（防误伤）',
      phase: '03', active: true,
      tool: 'write_to_file', file: '.codebuddy/memory/t.md',
      expectExit: 0, expectBlock: false
    },
    { // G：误伤负向 —— `..` 非完整段不得误判
      id: '06T-G', name: '误伤负向 docs/iterations/a..b/t.md → 放行',
      phase: '03', active: true,
      tool: 'write_to_file', file: `${F.iterDir}/a..b/t.md`,
      expectExit: 0, expectBlock: false
    },
    { // H：误伤负向 —— `v1.2..3` 含 `..` 但非段
      id: '06T-H', name: '误伤负向 docs/iterations/v1.2..3/t.md → 放行',
      phase: '03', active: true,
      tool: 'write_to_file', file: `${F.iterDir}/v1.2..3/t.md`,
      expectExit: 0, expectBlock: false
    }
  );
}

// ── ST：01/03 阶段 `docs/requirements/*.md` 放行面（R-5 · 2026-11-24 · 迭代 2026-11-24-002）──
//   背景：需求台账是权威源 ⇒ 01/03 立项当时就要能改台账，原实现要等 4 个阶段（05 才放行）。
//   放行面**只 `.md`**（`exempt-tables.mjs` 的 `mdDirs`，且不给 `dirs`）⇒ 非 md 仍拦；
//   02 / 07 两侧均未加表 ⇒ 本组含两条**守卫断言**（防放行面外溢，属反造假断言，同一改动内配套）。
//   ★ 禁用「04 阶段仍拦」做断言：04 在无 dispatch_whitelist 时无条件放行，断言必假红。
//   ★ 2026-11-26 文档目录统一：requirements/ → docs/requirements/（改 5 条路径 + 新增 3 条对证）。
{
  TESTS.push(
    { // ST-01-A：01 期写 docs/requirements 台账 ⇒ 放行（走阶段豁免，记 STAGE_ALLOW）
      id: 'ST-01-A', name: '01阶段 写 docs/requirements/台账.md → 放行(STAGE_ALLOW)',
      phase: '01', active: true,
      tool: 'write_to_file', file: 'docs/requirements/ST-01-A.md',
      expectExit: 0, expectBlock: false
    },
    { // ST-01-B：同目录 .cs ⇒ 仍拦（放行面 mdDirs 只认 .md）
      id: 'ST-01-B', name: '01阶段 写 docs/requirements/台账.cs → 拦截(.md 限定)',
      phase: '01', active: true,
      tool: 'write_to_file', file: 'docs/requirements/ST-01-B.cs',
      expectExit: 2, expectBlock: true
    },
    { // ST-03-A：03 期写 docs/requirements ⇒ 放行（02 评审期的台账回归写）
      id: 'ST-03-A', name: '03阶段 写 docs/requirements/方案.md → 放行',
      phase: '03', active: true,
      tool: 'write_to_file', file: 'docs/requirements/ST-03-A.md',
      expectExit: 0, expectBlock: false
    },
    { // ST-02-A：02 期未加表 ⇒ 仍拦（守卫：防「顺手也放 02」的越权）
      id: 'ST-02-A', name: '02阶段 写 docs/requirements/台账.md → 仍拦截(未加表·守卫)',
      phase: '02', active: true,
      tool: 'write_to_file', file: 'docs/requirements/ST-02-A.md',
      expectExit: 2, expectBlock: true
    },
    { // ST-07-A：07 的表无 mdDirs ⇒ 仍拦（守卫：阶段清单补文档不等于放行）
      id: 'ST-07-A', name: '07阶段 写 docs/requirements/台账.md → 仍拦截(07 表无 mdDirs)',
      phase: '07', active: true,
      tool: 'write_to_file', file: 'docs/requirements/ST-07-A.md',
      expectExit: 2, expectBlock: true
    },
    { // ST-04-A：04 写 docs/requirements 台账 ⇒ 放行（对证：04 无条件放行，新路径不受 mdDirs 约束）
      id: 'ST-04-A', name: '04阶段 写 docs/requirements/台账.md → 放行(04 无条件放行)',
      phase: '04', active: true,
      tool: 'write_to_file', file: 'docs/requirements/ST-04-A.md',
      expectExit: 0, expectBlock: false
    },
    { // ST-01-C：01 写旧路径 requirements ⇒ 仍拦（对证：旧路径已从豁免表移除，迁移彻底）
      id: 'ST-01-C', name: '01阶段 写 requirements/台账.md(旧路径) → 拦截(旧路径已失效)',
      phase: '01', active: true,
      tool: 'write_to_file', file: 'requirements/ST-01-C.md',
      expectExit: 2, expectBlock: true
    },
    { // ST-01-D：01 写旧路径 requirements .cs ⇒ 仍拦（对证：旧路径非 md 同样失效）
      id: 'ST-01-D', name: '01阶段 写 requirements/台账.cs(旧路径) → 拦截(旧路径已失效)',
      phase: '01', active: true,
      tool: 'write_to_file', file: 'requirements/ST-01-D.cs',
      expectExit: 2, expectBlock: true
    }
  );
}

// ── SHIM：转发层「反推 / fail-closed」三态（FIX-48 · 2026-10-11；四件套见 runtime/FIX-48-四件套.md v2）──
//   背景：CLI bg worktree 隔离区缺 engine/** ⇒ 原 5 候选全空 ⇒ fail-closed 拦死 headless job；
//   修复 = shim 从 `<根>/.git`（`gitdir: <主仓库>/.git/worktrees/<id>`）反推主仓库实现。
//   ★ 用例直调「sandbox 内 shim 副本」+ 显式 projectDirOverride —— 否则本地候选会命中真实项目实现，测不到边界。
// ── 整组 SKIP 计数（2026-11-24 · T5a）────────────────────
//   原实现只在跳过时打印一行，SKIP 数不可见 ⇒ 仓库直跑被误读成「全覆盖」。
//   口径：按**实际未注册的用例条数**累加（组内是多例，禁按「组 = 1」计）。
// ★ 整组跳过 = 该组**全部** id 都未注册，含条件入列的 SHIM-1（实测校准：写 2 会少记 1，
//   非项目布局下 99−14=85 ≠ 实际注册 84）；项目布局但无实现时 SHIM-1 走下方 else 分支单记 +1。
const SHIM_GROUP_SKIP = 3;    // SHIM-1/2/3
const HOST_GROUP_SKIP = 13;   // H1~H12 + H10b
let SKIPPED = 0;
if (!IS_PROJECT_LAYOUT) {
  console.log('  [SHIM] ⏭ 非项目布局（HOOK 不在 <proj>/.{ide}/hooks/）⇒ 整组 SKIP（不计入分母）');
  SKIPPED += SHIM_GROUP_SKIP;
}
if (IS_PROJECT_LAYOUT) {
  const implRel = join(HOST_DOT, 'skills', 'iteration-workflow', 'engine', 'gate', 'gate-check.mjs');
  const implProj = dirname(dirname(dirname(HOOK)));   // 项目布局：<proj>/.{ide}/hooks/x → <proj>
  const mkShimSb = (n) => {
    const sb = join(SANDBOX, n);
    mkdirSync(join(sb, HOST_DOT, 'hooks'), { recursive: true });
    copyFileSync(HOOK, join(sb, HOST_DOT, 'hooks', 'gate-check.mjs'));
    return sb;
  };
  const sbEmpty = mkShimSb('shim-empty');             // ② 无 .git 且无实现（负向）
  const sbBad = mkShimSb('shim-bad');                 // ③ .git 内容损坏 → 反推失败回落
  writeFileSync(join(sbBad, '.git'), 'not-a-gitdir-line\n', 'utf-8');
  const shimOf = (sb) => join(sb, HOST_DOT, 'hooks', 'gate-check.mjs');
  const passInput = JSON.stringify({ tool_name: 'write_to_file', tool_input: { filePath: `${F.biz}/y.js` } });
  const cases = [
    { // ② 候选全空 → fail-closed（负向对照）
      id: 'SHIM-2', name: 'shim 无实现(无.git) → fail-closed(2)',
      phase: '04', active: true,
      hookOverride: shimOf(sbEmpty), projectDirOverride: sbEmpty, stdin: passInput,
      expectExit: 2, expectBlock: true
    },
    { // ③ .git 损坏 → 反推失败 ⇒ 不追加候选 ⇒ fail-closed（不放大放行面）
      id: 'SHIM-3', name: 'shim .git 损坏 → 反推失败回落(2)',
      phase: '04', active: true,
      hookOverride: shimOf(sbBad), projectDirOverride: sbBad, stdin: passInput,
      expectExit: 2, expectBlock: true
    }
  ];
  if (existsSync(join(implProj, implRel))) {          // ① 反推命中（仅当本仓库布局下可定位实现时启用）
    const sbWt = mkShimSb('shim-wt');
    writeFileSync(join(sbWt, '.git'),
      'gitdir: ' + implProj.replace(/\\/g, '/') + '/.git/worktrees/fake-selftest\n', 'utf-8');
    if (IDE_ARG === 'codex') {
      const rt = join(sbWt, HOST_DOT, 'skills', 'iteration-workflow', 'runtime');
      mkdirSync(rt, { recursive: true });
      writeFileSync(join(rt, 'ACTIVE'), TEST_ITERATION_ID + '\n', 'utf-8');
      writeFileSync(join(rt, TEST_ITERATION_ID + '.state.yaml'),
        'iteration_status: "active"\ncurrent_phase: "04"\n', 'utf-8');
    }
    cases.unshift({
      id: 'SHIM-1', name: 'shim worktree 反推命中主仓库实现 → 放行(0)',
      phase: '04', active: true,
      ...(IDE_ARG === 'codex' ? { hostMode: true, cwdOverride: sbWt } : {}),
      hookOverride: shimOf(sbWt), projectDirOverride: sbWt, stdin: passInput,
      expectExit: 0, expectBlock: false,
      ...(IDE_ARG === 'codex' ? {
        assert: () => {
          const auditFile = join(sbWt, HOST_DOT, 'skills', 'iteration-workflow', 'runtime', 'gate-audit.log');
          const audit = existsSync(auditFile) ? readFileSync(auditFile, 'utf-8') : '';
          const ok = audit.includes('host=codex')
            && audit.includes('runtime=' + HOST_DOT + '/skills/iteration-workflow/runtime');
          return { ok, detail: 'audit host=codex/runtime=' + HOST_DOT + ' = ' + ok };
        },
      } : {}),
    });
  } else {
    console.log('  [SHIM] ⚠ 未能定位项目实现（' + join(implProj, implRel) + '），SHIM-1 跳过（SHIM-2/3 仍跑）');
    SKIPPED += 1;                                   // 单例跳过：SHIM-1 未注册
  }
  TESTS.push(...cases);
}

// ── HOST：宿主自适应 runtime 解析（★ FIX-49 v2.4 · 四件套 ③-12 · R1/R18/R25）──────
//   背景：改造前 51 例**全部**经 `GATE_TEST_RUNTIME_DIR` 短路 + harness 强制注入 PROJECT_DIR env
//   ⇒ 宿主解析三层（注入/环境/自身位置）零覆盖（三处假绿，R1/R18）。
//   判据设计（SENTINEL，P2）：两侧 runtime 同置 ACTIVE + state，但**阶段不同** ——
//     本宿主侧 = `04`（写业务码放行）/ 对照侧 = `01`（写业务码拦截）
//     ⇒ **exit code 即可判定"读的是哪一侧"**（0=读本侧 / 2=读另一侧）。
//   组内统一**白名单式清身份变量**：GATE_TEST_RUNTIME_DIR（第一优先级短路）/ GATE_HOST_IDE /
//     CODEBUDDY_PROJECT_DIR / CLAUDE_PROJECT_DIR / CODEX_PROJECT_DIR / GATE_PROJECT_DIR
//     —— 随后各用例按需显式设置（hostEnv）。
if (!IS_PROJECT_LAYOUT) {
  console.log('  [HOST] ⏭ 非项目布局（HOOK 不在 <proj>/.{ide}/hooks/）⇒ 整组 SKIP（不计入分母）');
  SKIPPED += HOST_GROUP_SKIP;
}
if (IS_PROJECT_LAYOUT) {
  const HOST_SB = join(SANDBOX, 'host');
  const RUNTIME_REL = join('skills', 'iteration-workflow', 'runtime');
  const IMPL_IN_SIDE = join('skills', 'iteration-workflow', 'engine', 'gate', 'gate-check.mjs');
  const IMPL_SRC = join(dirname(dirname(dirname(HOOK))), HOST_DOT, IMPL_IN_SIDE);  // 项目实现（真源）
  const HAS_IMPL = existsSync(IMPL_SRC);
  const SENTINEL_ID = 'SENTINEL-ITER';
  const BIZ = JSON.stringify({ tool_name: 'write_to_file', tool_input: { filePath: `${F.biz}/y.js` } });

  /** 建 HOST 隔离小根；spec = { [本宿主侧]: {phase, seed, rt}, [对照侧]: {...} } */
  const mkHost = (name, spec) => {
    const sb = join(HOST_SB, name);
    for (const dot of [HOST_DOT, PEER_DOT]) {
      const cfg = spec[dot];
      if (!cfg) continue;
      if (cfg.rt === false) continue;
      const rt = join(sb, dot, RUNTIME_REL);
      mkdirSync(rt, { recursive: true });
      if (cfg.seed === false) continue;
      writeFileSync(join(rt, 'ACTIVE'), SENTINEL_ID + '\n', 'utf-8');
      writeFileSync(join(rt, SENTINEL_ID + '.state.yaml'),
        ['iteration_status: "active"', `current_phase: "${cfg.phase || '04'}"`, ''].join('\n'), 'utf-8');
    }
    return sb;
  };
  const BOTH = { [HOST_DOT]: { phase: '04' }, [PEER_DOT]: { phase: '01' } };
  const auditPath = (sb, dot) => join(sb, dot, RUNTIME_REL, 'gate-audit.log');
  const auditText = (sb, dot) => (existsSync(auditPath(sb, dot)) ? readFileSync(auditPath(sb, dot), 'utf-8') : '');
  const auditCount = (sb, dot) => auditText(sb, dot).split('\n').filter(Boolean).length;
  /**
   * ★ T4-6（2026-10-24）：把实现**及其同目录全部 .mjs**复制到沙箱。
   * 背景：G01 迭代后 `gate-check.mjs` 静态 import `./exempt-tables.mjs`（→ `./project-config.mjs`），
   *   而原实现只 copyFileSync 单文件 ⇒ 沙箱内缺兄弟模块 ⇒ node 以 exit=1 崩，
   *   H3/H4/H6/H7/H11 五例由「通过」变「崩溃」（实测 2026-10-24：58/63）。
   *   install.ps1 Step 2 是**整目录复制 engine/**，故沙箱必须镜像同一布局才不失真。
   */
  const copyImplSet = (dstFile) => {
    const srcDir = dirname(IMPL_SRC);
    const dstDir = dirname(dstFile);
    mkdirSync(dstDir, { recursive: true });
    for (const fn of readdirSync(srcDir)) {
      if (fn.endsWith('.mjs')) copyFileSync(join(srcDir, fn), join(dstDir, fn));
    }
    return dstFile;
  };
  /** 把实现副本装到指定侧（用于「实现自身位置」层：5 级上溯 = 宿主目录） */
  const mkImplIn = (sb, dot) => copyImplSet(join(sb, dot, IMPL_IN_SIDE));
  /** 把实现副本装到**不可识别**目录（`_impl` ⇒ 身份层③ 失效；用于测 ①② 层与 H11） */
  const mkImplForeign = (sb) => copyImplSet(join(sb, '_impl', IMPL_IN_SIDE));
  const md5 = (p) => createHash('md5').update(readFileSync(p)).digest('hex');

  const cases = [];
  if (!HAS_IMPL) {
    console.log('  [HOST] ⚠ 未能定位项目实现（' + IMPL_SRC + '）—— HOST 组跳过');
    SKIPPED += HOST_GROUP_SKIP;
  } else {
    // H1 注入层（本侧）
    {
      const sb = mkHost('h1', BOTH);
      cases.push({
        id: 'H1', name: `HOST 注入=${HOST_IDE} → 读 ${HOST_DOT}(04) 放行(0)`,
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: IMPL_SRC, stdin: BIZ, expectExit: 0,
        hostEnv: { GATE_HOST_IDE: HOST_IDE },
        assert: () => ({
          ok: auditText(sb, HOST_DOT).includes('host=' + HOST_IDE) && auditCount(sb, PEER_DOT) === 0,
          detail: HOST_DOT + '=' + auditCount(sb, HOST_DOT) + ' ' + PEER_DOT + '=' + auditCount(sb, PEER_DOT),
        }),
      });
    }
    // H2 注入层（另一侧）—— 与 H1 同形异侧 ⇒ 证明判据有区分性
    {
      const sb = mkHost('h2', BOTH);
      cases.push({
        id: 'H2', name: `HOST 注入=${PEER_IDE} → 读 ${PEER_DOT}(01) 拦截(2)`,
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: IMPL_SRC, stdin: BIZ, expectExit: 2,
        hostEnv: { GATE_HOST_IDE: PEER_IDE },
        assert: () => ({
          ok: auditText(sb, PEER_DOT).includes('host=' + PEER_IDE) && auditCount(sb, HOST_DOT) === 0,
          detail: HOST_DOT + '=' + auditCount(sb, HOST_DOT) + ' ' + PEER_DOT + '=' + auditCount(sb, PEER_DOT),
        }),
      });
    }
    // H3 环境变量层（宿主项目根 env）—— 实现装在不可识别目录 ⇒ 层③ 失效，只剩 ②
    {
      const sb = mkHost('h3', BOTH);
      cases.push({
        id: 'H3', name: `HOST 无注入+${HOST_PROJECT_ENV} → ${HOST_IDE}(0)`,
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: mkImplForeign(sb), stdin: BIZ, expectExit: 0,
        hostEnv: { [HOST_PROJECT_ENV]: sb },
        assert: () => ({
          ok: auditText(sb, HOST_DOT).includes('host=' + HOST_IDE) && auditCount(sb, PEER_DOT) === 0,
          detail: HOST_DOT + '=' + auditCount(sb, HOST_DOT) + ' ' + PEER_DOT + '=' + auditCount(sb, PEER_DOT),
        }),
      });
    }
    // H4 实现自身位置层（R1 修正后可达：不再被 harness 强制注入遮蔽）
    {
      const sb = mkHost('h4', BOTH);
      cases.push({
        id: 'H4', name: `HOST 全清 env → 实现自身位置层 ⇒ ${HOST_IDE}(0)`,
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: mkImplIn(sb, HOST_DOT), stdin: BIZ, expectExit: 0,
        assert: () => ({
          ok: auditText(sb, HOST_DOT).includes('host=' + HOST_IDE) && auditCount(sb, PEER_DOT) === 0,
          detail: HOST_DOT + '=' + auditCount(sb, HOST_DOT) + ' ' + PEER_DOT + '=' + auditCount(sb, PEER_DOT),
        }),
      });
    }
    // H5 身份已知 + 本侧 runtime 缺失 ⇒ **不消费另一侧**（fail-closed 分支；另一侧是 04 放行态）
    {
      const sb = mkHost('h5', { [PEER_DOT]: { phase: '04' } });
      cases.push({
        id: 'H5', name: 'HOST 本侧缺失 → 不消费另一侧(0→2)',
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: IMPL_SRC, stdin: BIZ, expectExit: 2,
        hostEnv: { GATE_HOST_IDE: HOST_IDE },
        assert: () => ({
          ok: auditCount(sb, PEER_DOT) === 0,
          detail: PEER_DOT + '=' + auditCount(sb, PEER_DOT) + '（另一侧 04 放行态未被消费）',
        }),
      });
    }
    // H6 端到端（P1）：经**真实 shim** 副本跑一次写入 ⇒ 审计行含本宿主且落本侧
    {
      const sb = mkHost('h6', BOTH);
      mkdirSync(join(sb, HOST_DOT, 'hooks'), { recursive: true });
      const shimCopy = join(sb, HOST_DOT, 'hooks', 'gate-check.mjs');
      copyFileSync(HOOK, shimCopy);
      mkImplIn(sb, HOST_DOT);
      cases.push({
        id: 'H6', name: `HOST 端到端：真实 shim → 本侧审计 host=${HOST_IDE}`,
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: shimCopy, stdin: BIZ, expectExit: 0,
        assert: () => ({
          ok: auditText(sb, HOST_DOT).includes('host=' + HOST_IDE) && auditCount(sb, PEER_DOT) === 0,
          detail: HOST_DOT + '=' + auditCount(sb, HOST_DOT) + ' ' + PEER_DOT + '=' + auditCount(sb, PEER_DOT),
        }),
      });
    }
    // H7 旧 shim 负向（R14）：无注入的转发 shim（模拟 FIX-49 前的部署）⇒ 层③ 仍判本侧
    {
      const sb = mkHost('h7', BOTH);
      const impl = mkImplIn(sb, HOST_DOT);
      const legacy = join(sb, '_legacy-shim.mjs');
      writeFileSync(legacy, "await import('" + pathToFileURL(impl).href + "');\n", 'utf-8');
      cases.push({
        id: 'H7', name: 'HOST 旧 shim（无注入）→ 层③ 仍读本侧(0)',
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: legacy, stdin: BIZ, expectExit: 0,
        assert: () => ({
          ok: auditText(sb, HOST_DOT).includes('host=' + HOST_IDE) && auditCount(sb, PEER_DOT) === 0,
          detail: HOST_DOT + '=' + auditCount(sb, HOST_DOT) + ' ' + PEER_DOT + '=' + auditCount(sb, PEER_DOT),
        }),
      });
    }
    // H8 分发完整性（P5）：shim 源含 FIX-49 注入段 + 沙箱副本与源逐字节一致 + 实现含 FIX-49 标记
    {
      cases.push({
        id: 'H8', name: 'HOST 分发完整性：shim 含注入 + MD5 一致',
        phase: '04', active: true, hostMode: true, expectExit: undefined,
        customRun: () => ({ exitCode: 0, stderr: '' }),
        assert: () => {
          const shimTxt = readFileSync(HOOK, 'utf-8');
          const sb6Shim = join(HOST_SB, 'h6', HOST_DOT, 'hooks', 'gate-check.mjs');
          const same = existsSync(sb6Shim) && md5(HOOK) === md5(sb6Shim);
          const ok = shimTxt.includes('GATE_HOST_IDE') && readFileSync(IMPL_SRC, 'utf-8').includes('FIX-49') && same;
          return { ok, detail: 'shim注入=' + shimTxt.includes('GATE_HOST_IDE') + ' md5一致=' + same };
        },
      });
    }
    // H9 α 态（R38/P0-6）：本侧 runtime 空 + 另一侧有活跃迭代 ⇒ NONE 分支 + 纠偏文案（不消费另一侧）
    {
      const sb = mkHost('h9', { [HOST_DOT]: { seed: false }, [PEER_DOT]: { phase: '04' } });
      cases.push({
        id: 'H9', name: 'HOST α 态：本侧空 → 不消费另一侧 + 纠偏文案',
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: IMPL_SRC, stdin: BIZ, expectExit: 2,
        hostEnv: { GATE_HOST_IDE: HOST_IDE },
        assert: (r) => ({
          ok: String(r.stderr || '').includes('检测到另一侧') && String(r.stderr || '').includes('请勿新建迭代')
            && auditCount(sb, PEER_DOT) === 0,
          detail: 'stderr文案=' + String(r.stderr || '').includes('请勿新建迭代') + ' ' + PEER_DOT + '=' + auditCount(sb, PEER_DOT),
        }),
      });
    }
    // H10 写侧路由（R8 甲）：直写**非本侧**镜像面文件 ⇒ block + 指引
    {
      const sb = mkHost('h10', BOTH);
      const otherActive = join(sb, PEER_DOT, RUNTIME_REL, 'ACTIVE').replace(/\\/g, '/');
      cases.push({
        id: 'H10', name: 'HOST 直写非本侧镜像面(另一侧 ACTIVE) → block(2)',
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: IMPL_SRC, expectExit: 2,
        stdin: JSON.stringify({ tool_name: 'write_to_file', tool_input: { filePath: otherActive } }),
        hostEnv: { GATE_HOST_IDE: HOST_IDE },
        assert: (r) => ({
          ok: String(r.stderr || '').includes('镜像面') && String(r.stderr || '').includes('sync-runtime'),
          detail: '文案命中=' + String(r.stderr || '').includes('镜像面'),
        }),
      });
    }
    // H10b 负向对照：**本侧**镜像面写入维持放行（证明 H10 拦的是"非本侧"而非"镜像面"）
    {
      const sb = mkHost('h10b', BOTH);
      const ownActive = join(sb, HOST_DOT, RUNTIME_REL, 'ACTIVE').replace(/\\/g, '/');
      cases.push({
        id: 'H10b', name: 'HOST 负向对照：写本侧镜像面 → 放行(0)',
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: IMPL_SRC, expectExit: 0,
        stdin: JSON.stringify({ tool_name: 'write_to_file', tool_input: { filePath: ownActive } }),
        hostEnv: { GATE_HOST_IDE: HOST_IDE },
      });
    }
    // H11 fail-closed（R1）：身份三级全空（实现装在不可识别目录）⇒ exit 2 + 明确 stderr + 零审计
    {
      const sb = mkHost('h11', BOTH);
      cases.push({
        id: 'H11', name: 'HOST 身份解析失败 → fail-closed(2) + 零审计',
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: mkImplForeign(sb), stdin: BIZ, expectExit: 2,
        assert: (r) => {
          const se = String(r.stderr || '');
          return {
            ok: se.includes('FIX-49') && se.includes('fail-closed')
              && auditCount(sb, HOST_DOT) === 0 && auditCount(sb, PEER_DOT) === 0,
            detail: 'stderr=' + se.slice(0, 60) + ' ' + HOST_DOT + '=' + auditCount(sb, HOST_DOT),
          };
        },
      });
    }
    // H12 注入宿主与 PROJECT_DIR 一致性：GATE_HOST_IDE 已指明 Codex 时，
    // 即使继承到另一侧的目标变量，也只能读本侧 runtime。
    {
      const sb = mkHost('h12', BOTH);
      const peerWrong = mkHost('h12-peer', {
        [HOST_DOT]: { phase: '01' },
        [PEER_DOT]: { phase: '01' },
      });
      const peerEnv = PEER_DOT === '.claude' ? 'CLAUDE_PROJECT_DIR' : 'CODEBUDDY_PROJECT_DIR';
      cases.push({
        id: 'H12', name: 'HOST 注入宿主优先：忽略对侧 PROJECT_DIR',
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: IMPL_SRC, stdin: BIZ, expectExit: 0,
        hostEnv: {
          GATE_HOST_IDE: HOST_IDE,
          [HOST_PROJECT_ENV]: sb,
          [peerEnv]: peerWrong,
        },
        assert: () => ({
          ok: auditText(sb, HOST_DOT).includes('host=' + HOST_IDE) && auditCount(sb, PEER_DOT) === 0,
          detail: HOST_DOT + '=' + auditCount(sb, HOST_DOT) + ' ' + PEER_DOT + '=' + auditCount(sb, PEER_DOT),
        }),
      });
    }
  }
  TESTS.push(...cases);
}

// ── AG：agents（deepai-code）第 5 宿主 ─────────────────────────────
//   ★ 2026-12-08（方案 D）：`.agents` 此前不在任何宿主白名单 ⇒ 该侧一旦挂 shim，
//     实现层第③层取空 ⇒ exit 2 fail-closed（连只读工具都拒）。本组固定 `.agents` 布局，
//     **不随 `--ide` 变化**（其余宿主基线零影响）。
if (IS_PROJECT_LAYOUT) {
  const AG_SB = join(SANDBOX, 'agents-host');
  const AG_RT = join('skills', 'iteration-workflow', 'runtime');
  const AG_IMPL_IN_SIDE = join('skills', 'iteration-workflow', 'engine', 'gate', 'gate-check.mjs');
  const AG_IMPL = join(SKILL_ROOT, 'engine', 'gate', 'gate-check.mjs');
  // 真实 shim = 本套件入口（项目布局下 HOOK 必在 `<proj>/.{ide}/hooks/`）；
  // 引擎仓库根 hooks/ 不是 shim 的部署位置，故不再另找 SKILL_ROOT/hooks。
  const AG_SHIM = HOOK;
  const AG_SENTINEL = 'SENTINEL-ITER';
  const agRoot = (name, spec) => {
    const sb = join(AG_SB, name);
    for (const dot of Object.keys(spec)) {
      const cfg = spec[dot];
      if (cfg.rt === false) continue;
      const rt = join(sb, dot, AG_RT);
      mkdirSync(rt, { recursive: true });
      if (cfg.seed === false) continue;
      writeFileSync(join(rt, 'ACTIVE'), AG_SENTINEL + '\n', 'utf-8');
      writeFileSync(join(rt, AG_SENTINEL + '.state.yaml'),
        ['iteration_status: "active"', `current_phase: "${cfg.phase || '04'}"`, ''].join('\n'), 'utf-8');
    }
    return sb;
  };
  const agAudit = (sb, dot) => {
    const p = join(sb, dot, AG_RT, 'gate-audit.log');
    return existsSync(p) ? readFileSync(p, 'utf-8') : '';
  };
  const agCount = (sb, dot) => agAudit(sb, dot).split('\n').filter(Boolean).length;
  const AG_BIZ = JSON.stringify({ tool_name: 'write_to_file', tool_input: { filePath: `${F.biz}/ag.js` } });
  const agCases = [];

  if (!existsSync(AG_IMPL) || !existsSync(AG_SHIM)) {
    console.log('  [AG] ⚠ 缺少 engine/gate 或 hooks/ ⇒ 本组跳过');
    SKIPPED += 7;
  } else {
    // AG1 注入层：agents 身份 ⇒ 读 `.agents`（04 放行）
    {
      const sb = agRoot('ag1', { '.agents': { phase: '04' }, '.codebuddy': { phase: '01' } });
      agCases.push({
        id: 'AG1', name: 'AGENTS 注入=agents → 读 .agents(04) 放行(0)',
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: AG_IMPL, stdin: AG_BIZ, expectExit: 0,
        hostEnv: { GATE_HOST_IDE: 'agents', AGENTS_PROJECT_DIR: sb },
        assert: () => ({
          ok: agAudit(sb, '.agents').includes('host=agents') && agCount(sb, '.codebuddy') === 0,
          detail: '.agents=' + agCount(sb, '.agents') + ' .codebuddy=' + agCount(sb, '.codebuddy'),
        }),
      });
    }
    // AG2 别名归一：deepai-code ⇒ agents
    {
      const sb = agRoot('ag2', { '.agents': { phase: '04' } });
      agCases.push({
        id: 'AG2', name: 'AGENTS 别名 deepai-code → 归一 agents(0)',
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: AG_IMPL, stdin: AG_BIZ, expectExit: 0,
        hostEnv: { GATE_HOST_IDE: 'deepai-code', AGENTS_PROJECT_DIR: sb },
        assert: () => ({
          ok: agAudit(sb, '.agents').includes('host=agents'),
          detail: '.agents=' + agCount(sb, '.agents'),
        }),
      });
    }
    // AG3 端到端：真实 `.agents/hooks/` shim（不代设 GATE_HOST_IDE，靠 shim 自身位置注入）
    {
      const sb = agRoot('ag3', { '.agents': { phase: '04' }, '.codebuddy': { phase: '01' } });
      mkdirSync(join(sb, '.agents', 'hooks'), { recursive: true });
      const shimCopy = join(sb, '.agents', 'hooks', 'gate-check.mjs');
      copyFileSync(AG_SHIM, shimCopy);
      const dstDir = dirname(join(sb, '.agents', AG_IMPL_IN_SIDE));
      mkdirSync(dstDir, { recursive: true });
      for (const fn of readdirSync(dirname(AG_IMPL))) {
        if (fn.endsWith('.mjs')) copyFileSync(join(dirname(AG_IMPL), fn), join(dstDir, fn));
      }
      agCases.push({
        id: 'AG3', name: 'AGENTS 端到端：真实 .agents shim → host=agents 读本侧(0)',
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: shimCopy, stdin: AG_BIZ, expectExit: 0,
        assert: () => ({
          ok: agAudit(sb, '.agents').includes('host=agents')
            && agAudit(sb, '.agents').includes('runtime=.agents/skills/iteration-workflow/runtime')
            && agCount(sb, '.codebuddy') === 0,
          detail: '.agents=' + agCount(sb, '.agents') + ' .codebuddy=' + agCount(sb, '.codebuddy'),
        }),
      });
    }
    // AG4 逃生口识别：`.agents/hooks/.gate-bypass` 生效（此前 4 候选不含该路径 ⇒ 该侧无开闸通道）
    {
      agCases.push({
        id: 'AG4', name: 'AGENTS 逃生口：.agents/hooks/.gate-bypass → 放行(0)',
        phase: '01', active: true, hostMode: true, cwdOverride: PROJECT_DIR,
        hookOverride: AG_IMPL, stdin: AG_BIZ, expectExit: 0,
        gateBypassFile: '.agents/hooks/.gate-bypass',
        hostEnv: { GATE_HOST_IDE: 'agents', AGENTS_PROJECT_DIR: PROJECT_DIR },
        assert: () => ({ ok: true, detail: 'bypass 生效（exit 0）' }),
      });
    }
    // AG5 记忆豁免：01 阶段写 `.agents/memory/MEMORY.md` 放行（与阶段无关的元层写入）
    {
      agCases.push({
        id: 'AG5', name: 'AGENTS memory 豁免：01 写 .agents/memory/MEMORY.md → 放行(0)',
        phase: '01', active: true,
        hookOverride: AG_IMPL, expectExit: 0,
        stdin: JSON.stringify({ tool_name: 'write_to_file', tool_input: { filePath: '.agents/memory/MEMORY.md' } }),
      });
    }
    // AG6 负向对照：01 阶段写业务文件仍拦（证明 AG5 放行来自豁免而非全放行）
    {
      agCases.push({
        id: 'AG6', name: 'AGENTS 负向：01 写业务文件 → 拦截(2)',
        phase: '01', active: true,
        hookOverride: AG_IMPL, expectExit: 2,
        stdin: AG_BIZ,
      });
    }
    // AG7 R1 语义未放松：实现装在**不可识别目录**且无任何身份变量 ⇒ 仍 fail-closed(2)
    //   （证明「把 agents 加进白名单」没有变成「未知宿主一律当 agents」）
    {
      const sb = agRoot('ag7', { '.agents': { phase: '04' } });
      const foreignDir = join(sb, '_impl', AG_IMPL_IN_SIDE);
      mkdirSync(dirname(foreignDir), { recursive: true });
      for (const fn of readdirSync(dirname(AG_IMPL))) {
        if (fn.endsWith('.mjs')) copyFileSync(join(dirname(AG_IMPL), fn), join(dirname(foreignDir), fn));
      }
      agCases.push({
        id: 'AG7', name: 'AGENTS 无身份+实现不可识别 → fail-closed(2)',
        phase: '04', active: true, hostMode: true, cwdOverride: sb,
        hookOverride: foreignDir, stdin: AG_BIZ, expectExit: 2,
        assert: (r) => ({
          ok: String(r.stderr || '').includes('FIX-49') && agCount(sb, '.agents') === 0,
          detail: 'stderr=' + String(r.stderr || '').slice(0, 40) + ' .agents=' + agCount(sb, '.agents'),
        }),
      });
    }
    TESTS.push(...agCases);
  }
}

// ── CDX-SHIM：Codex 项目 Hook 注入链路 ─────────────────────────
//   用真实 shim 副本 + 实现副本构造 `<proj>/.codex/hooks/` 布局，证明：
//   shim 按自身位置注入 host=codex，实现只读 `.codex/.../runtime/`，无需 harness 代设身份。
//   ★ allow = exit 0；block = exit 0 + PreToolUse deny JSON（Codex 0.171 对 exit 2 会 fail-open）。
if (IDE_ARG === 'codex') {
  const skillProjRoot = dirname(dirname(dirname(SKILL_ROOT)));
  const shimSrc = [
    join(SKILL_ROOT, 'hooks', 'gate-check.mjs'),
    join(skillProjRoot, '.codex', 'hooks', 'gate-check.mjs'),
    join(PROJECT_DIR, '.codex', 'hooks', 'gate-check.mjs'),
  ].find((p) => existsSync(p));
  const implSrcDir = join(SKILL_ROOT, 'engine', 'gate');
  if (!shimSrc || !existsSync(implSrcDir)) {
    console.log('  [CDX-SHIM] ⚠ 缺少 hooks/gate-check.mjs 或 engine/gate/ ⇒ 跳过');
    SKIPPED += 1;
  } else {
    const mkCodexShimSandbox = (name, phase) => {
      const sb = join(SANDBOX, name);
      const codexRoot = join(sb, '.codex');
      const hookDir = join(codexRoot, 'hooks');
      const skillRoot = join(codexRoot, 'skills', 'iteration-workflow');
      const implDir = join(skillRoot, 'engine', 'gate');
      const runtimeDir = join(skillRoot, 'runtime');
      mkdirSync(hookDir, { recursive: true });
      mkdirSync(implDir, { recursive: true });
      mkdirSync(runtimeDir, { recursive: true });
      copyFileSync(shimSrc, join(hookDir, 'gate-check.mjs'));
      for (const fn of readdirSync(implSrcDir)) {
        if (fn.endsWith('.mjs')) copyFileSync(join(implSrcDir, fn), join(implDir, fn));
      }
      writeFileSync(join(runtimeDir, 'ACTIVE'), TEST_ITERATION_ID + '\n', 'utf-8');
      writeFileSync(join(runtimeDir, TEST_ITERATION_ID + '.state.yaml'),
        `iteration_status: "active"\ncurrent_phase: "${phase}"\n`, 'utf-8');
      return { sb, hookPath: join(hookDir, 'gate-check.mjs'), runtimeDir };
    };
    const allowBox = mkCodexShimSandbox('codex-shim-allow', '04');
    const denyBox = mkCodexShimSandbox('codex-shim-deny', '01');
    const decoyBox = mkCodexShimSandbox('codex-shim-decoy', '01');
    const cdxPatch = [
      '*** Begin Patch',
      `*** Add File: ${F.biz}/codex-shim-probe.js`,
      '+x',
      '*** End Patch',
    ].join('\n');
    TESTS.push({
      id: 'CDX-SHIM-1',
      name: 'Codex shim 注入 host=codex 且读 .codex runtime',
      phase: '04', active: true, hostMode: true, cwdOverride: allowBox.sb,
      hookOverride: allowBox.hookPath,
      stdin: JSON.stringify({ tool_name: 'apply_patch', tool_input: { command: cdxPatch } }),
      expectExit: 0, expectBlock: false,
      assert: () => {
        const auditFile = join(allowBox.runtimeDir, 'gate-audit.log');
        const audit = existsSync(auditFile) ? readFileSync(auditFile, 'utf-8') : '';
        const ok = audit.includes('host=codex')
          && audit.includes('runtime=.codex/skills/iteration-workflow/runtime');
        return {
          ok,
          detail: 'audit host=codex/runtime=.codex = ' + ok,
        };
      },
    });
    TESTS.push({
      id: 'CDX-SHIM-2',
      name: 'Codex shim 01阶段业务写 → exit0 + deny JSON',
      phase: '01', active: true, hostMode: true, cwdOverride: denyBox.sb,
      hookOverride: denyBox.hookPath,
      stdin: JSON.stringify({ tool_name: 'apply_patch', tool_input: { command: cdxPatch } }),
      expectExit: 2, expectBlock: true,
      assert: (r) => {
        const auditFile = join(denyBox.runtimeDir, 'gate-audit.log');
        const audit = existsSync(auditFile) ? readFileSync(auditFile, 'utf-8') : '';
        const reason = String(r.denyReason || '');
        const ok = r.exitCode === 0
          && r.deny === true
          && reason.includes('01 阶段')
          && audit.includes('BLOCK')
          && audit.includes('host=codex')
          && audit.includes('runtime=.codex/skills/iteration-workflow/runtime');
        return {
          ok,
          detail: `wireExit=${r.exitCode} deny=${!!r.deny} reason01=${reason.includes('01 阶段')} blockAudit=${audit.includes('BLOCK')}`,
        };
      },
    });
    // 对侧 PROJECT_DIR 污染：Codex shim 位于 allowBox（04 阶段），
    // 但 CodeBuddy/Claude 环境变量指向 denyBox（01 阶段）。必须仍读 allowBox。
    TESTS.push({
      id: 'CDX-SHIM-3',
      name: 'Codex shim 自身位置优先于对侧 PROJECT_DIR',
      phase: '04', active: true, hostMode: true, cwdOverride: allowBox.sb,
      hookOverride: allowBox.hookPath,
      stdin: JSON.stringify({ tool_name: 'apply_patch', tool_input: { command: cdxPatch } }),
      expectExit: 0, expectBlock: false,
      hostEnv: {
        CODEBUDDY_PROJECT_DIR: decoyBox.sb,
        CLAUDE_PROJECT_DIR: decoyBox.sb,
      },
      assert: () => {
        const allowAudit = join(allowBox.runtimeDir, 'gate-audit.log');
        const denyAudit = join(decoyBox.runtimeDir, 'gate-audit.log');
        const a = existsSync(allowAudit) ? readFileSync(allowAudit, 'utf-8') : '';
        const d = existsSync(denyAudit) ? readFileSync(denyAudit, 'utf-8') : '';
        return {
          ok: a.includes('host=codex') && a.includes('APPLY_PATCH_ALLOW')
            && !d.includes('APPLY_PATCH_TARGET'),
          detail: 'allowAudit=' + a.includes('APPLY_PATCH_ALLOW')
            + ' denyAudit=' + d.includes('APPLY_PATCH_TARGET'),
        };
      },
    });
  }
}

// ── 工具函数 ──────────────────────────────────────────

function backupActive() {
  if (existsSync(ACTIVE_FILE)) {
    return readFileSync(ACTIVE_FILE, 'utf-8').trim();
  }
  return null;
}

function restoreActive(content) {
  if (content === null) {
    // 文件原本不存在，清理
    try { unlinkSync(ACTIVE_FILE); } catch {}
  } else {
    writeFileSync(ACTIVE_FILE, content, 'utf-8');
  }
}

function setupState(testCase) {
  // 设置 ACTIVE
  if (testCase.active) {
    writeFileSync(ACTIVE_FILE, TEST_ITERATION_ID, 'utf-8');
    // state.yaml 必须「创建」而非仅在已存在时改写：
    // hook 在状态文件缺失时会直接阻止，导致所有 active 用例误判为 exit 2。
    const stateFile = join(RUNTIME_DIR, `${TEST_ITERATION_ID}.state.yaml`);
    const stateLines = [
      'iteration_status: "active"',
      `current_phase: "${testCase.phase}"`,
    ];
    if (testCase.stateExtra) {
      stateLines.push(String(testCase.stateExtra).replace(/\s+$/, ''));
    }
    stateLines.push('');
    writeFileSync(stateFile, stateLines.join('\n'), 'utf-8');
  } else {
    writeFileSync(ACTIVE_FILE, 'none', 'utf-8');
  }

  // 创建 gate-bypass 标记文件（Phase E: 多IDE路径测试）
  if (testCase.gateBypassFile) {
    const bypassPath = join(PROJECT_DIR, testCase.gateBypassFile);
    mkdirSync(dirname(bypassPath), { recursive: true });
    writeFileSync(bypassPath, '', 'utf-8');
  }
}

/** 清理 gate-bypass 标记文件 */
function cleanupBypassFile(testCase) {
  if (testCase.gateBypassFile) {
    const bypassPath = join(PROJECT_DIR, testCase.gateBypassFile);
    try { unlinkSync(bypassPath); } catch {}
    // 尝试删除父目录（如果为空）
    try { rmdirSync(dirname(bypassPath)); } catch {}
  }
}

const codexShimCache = new Map();
function isCodexShimHook(hookPath) {
  if (codexShimCache.has(hookPath)) return codexShimCache.get(hookPath);
  let ok = false;
  try {
    const txt = readFileSync(hookPath, 'utf-8');
    ok = txt.includes('hookSpecificOutput') && txt.includes('permissionDecision');
  } catch { /* 读不到按非 Codex shim 处理 */ }
  codexShimCache.set(hookPath, ok);
  return ok;
}

/** Codex shim 在 block 时走 exit 0 + PreToolUse deny JSON，必须显式解析。 */
function parseCodexDeny(stdout) {
  const text = String(stdout || '').replace(/^\uFEFF/, '').trim();
  const candidates = [text, ...text.split(/\r?\n/).reverse()].filter(Boolean);
  for (const raw of candidates) {
    try {
      const parsed = JSON.parse(raw);
      const out = parsed && parsed.hookSpecificOutput;
      if (out && out.hookEventName === 'PreToolUse' && out.permissionDecision === 'deny') {
        return { deny: true, denyReason: String(out.permissionDecisionReason || '') };
      }
    } catch { /* 非 JSON 行继续找 */ }
  }
  return { deny: false, denyReason: '' };
}

function runHook(testCase) {
  const stdinInput = testCase.stdin !== undefined
    ? testCase.stdin 
    : JSON.stringify(Object.assign(
        {
          tool_name: testCase.tool || 'write_to_file',
          tool_input: Object.assign(
            { filePath: join(PROJECT_DIR, testCase.file).replace(/\\/g, '/') },
            // ★ MAINT-3 P-5（2026-09-22）：配额守卫用例需注入 content / old_str / new_str
            testCase.toolInput || {}
          )
        },
        // ★CONC-1：按用例注入会话标识（2026-09-20 探针实证 stdin 含 session_id）
        testCase.sid ? { session_id: testCase.sid } : {}
      ));

  const env = {
    ...process.env,
    GATE_TEST_RUNTIME_DIR: RUNTIME_DIR,
  };
  // ★ FIX-48（2026-10-11）：清 headless 身份变量 —— 否则在 headless job 内跑回归时，
  //   实现层 FIX-47 豁免会把一切放行 ⇒ 全绿假象（评审片3 风险项 R13）。
  //   需测 headless 语义时用 testCase.env 显式注入（Object.assign 在其后）。
  delete env.PIVAS_HANDOFF_OWNER;
  // ★ T4-3（2026-10-24）：夹具自清 —— 父 shell 若设过模式/夹具路径，会让 N1-C（shadow 用例）
  //   与 63 例基线整批跑错模式（3 路评审 R-16）；用例需要时再由 testCase.env 显式注入。
  delete env.GATE_EXEMPT_MODE;
  delete env.GATE_MANIFEST_PATH;
  delete env.GATE_PROJECT_DIR;
  delete env.CODEX_PROJECT_DIR;
  // ★CONC-1：会话标识须可判定 —— 指定 sid 时同步设 env（双源一致）；
  //   未指定时**清空继承值**，避免真实会话 id 泄漏进沙箱用例（保证可复现）。
  if (testCase.sid) env.CODEBUDDY_SESSION_ID = testCase.sid;
  else { delete env.CODEBUDDY_SESSION_ID; delete env.CLAUDE_SESSION_ID; }
  // ★CONC-1：按用例注入额外环境变量（如 CONC_LOCK=0 关闭保护）
  if (testCase.env) Object.assign(env, testCase.env);
  // ★ RESUME-3（2026-10-01）：非逃生口用例一律禁用逃口（FIX-10 开关，只更严格不构成绕道）——
  //   否则 .gate-bypass 标记存在期间（如本次实施开闸）全部用例被逃口短路放行 = 假绿（实测复现）。
  //   逃生口用例（gateBypass=env / gateBypassFile=标记文件）保留真实逃生口语义。
  if (!testCase.gateBypass && !testCase.gateBypassFile) env.GATE_TEST_DISABLE_BYPASS = '1';
  // hook 的项目根优先级：CODEBUDDY_PROJECT_DIR > CLAUDE_PROJECT_DIR > cwd。
  // 旧代码写入的是 COBUDDY_PROJECT_DIR（少一个 E），hook 不识别，等于从未传递；
  // 这里显式设置目标变量并清除另一个，避免外部环境变量抢占优先级。
  // ★ FIX-48：SHIM 组用例需把 hook 视角的项目根指向沙箱（默认 = PROJECT_DIR）
  const hookProjDir = testCase.projectDirOverride || PROJECT_DIR;
  if (IDE_ARG === 'codebuddy') {
    env.CODEBUDDY_PROJECT_DIR = hookProjDir;
    delete env.CLAUDE_PROJECT_DIR;
    delete env.AGENTS_PROJECT_DIR;
  } else if (IDE_ARG === 'codex') {
    env.CODEX_PROJECT_DIR = hookProjDir;
    env.GATE_PROJECT_DIR = hookProjDir;
    delete env.CODEBUDDY_PROJECT_DIR;
    delete env.CLAUDE_PROJECT_DIR;
    delete env.AGENTS_PROJECT_DIR;
  } else if (IDE_ARG === 'agents') {
    // ★ 2026-12-08（方案 D）：`.agents` 侧身份源；GATE_PROJECT_DIR 同时给 shim 用
    //   （`.agents/hooks/` shim 的项目根优先级 = GATE_PROJECT_DIR > 自身位置 > AGENTS_PROJECT_DIR）
    env.AGENTS_PROJECT_DIR = hookProjDir;
    env.GATE_PROJECT_DIR = hookProjDir;
    delete env.CODEBUDDY_PROJECT_DIR;
    delete env.CLAUDE_PROJECT_DIR;
    delete env.CODEX_PROJECT_DIR;
  } else {
    env.CLAUDE_PROJECT_DIR = hookProjDir;
    delete env.CODEBUDDY_PROJECT_DIR;
    delete env.AGENTS_PROJECT_DIR;
  }
  // ★ F5（2026-10-26）：仓库布局（无 shim 注入）下由 harness 显式指定宿主侧。
  //   shim 在 `<proj>/.{ide}/hooks/` 时按自身位置注入 GATE_HOST_IDE；引擎仓库里 shim 在
  //   `<repo>/hooks/`，`basename` 不是 IDE 名 ⇒ 不注入 ⇒ 实现层落到第②层，而下面这段在
  //   `--ide` 未传时写的是 CLAUDE_PROJECT_DIR ⇒ HOST_IDE=claude ⇒ 用例写 `.codebuddy/**/runtime/state.yaml`
  //   被判「非本宿主侧」镜像面直写（实测 S8a-d / AD-A / AD-C 六例 exit=2）。
  //   仅非项目布局生效 ⇒ 对项目布局 81 例零影响；HOST 组用 hostMode 自设身份，先设后清不吃这条。
  if (IDE_ARG === 'codex' && !testCase.hostMode) {
    env.GATE_HOST_IDE = 'codex';
  } else if (!IS_PROJECT_LAYOUT && !testCase.hostMode) {
    env.GATE_HOST_IDE = IDE_ARG || 'codebuddy';
  }
  if (testCase.gateBypass) {
    env.GATE_BYPASS = '1';
  }

  // ★ FIX-49 HOST 组（R1/R18）：**白名单式清 4 变量**后再按用例显式设置 ——
  //   ① `GATE_TEST_RUNTIME_DIR`：RUNTIME_DIR 第一优先级短路（不清 ⇒ 读侧恒为沙箱 runtime，宿主解析零覆盖）
  //   ② `GATE_HOST_IDE` / `CODEBUDDY_PROJECT_DIR` / `CLAUDE_PROJECT_DIR`：身份源（上方刚被强制写入
  //      其一，不清则身份层②恒命中、层③永不可达）
  if (testCase.hostMode) {
    delete env.GATE_TEST_RUNTIME_DIR;
    delete env.GATE_HOST_IDE;
    delete env.CODEBUDDY_PROJECT_DIR;
    delete env.CLAUDE_PROJECT_DIR;
    delete env.CODEX_PROJECT_DIR;
    delete env.AGENTS_PROJECT_DIR;
    delete env.GATE_PROJECT_DIR;
    if (testCase.hostEnv) Object.assign(env, testCase.hostEnv);
  }

  const hookPath = testCase.hookOverride || HOOK;
  const codexShim = IDE_ARG === 'codex' && isCodexShimHook(hookPath);
  const opts = {
    input: stdinInput,
    env,
    encoding: 'utf-8',
    timeout: testCase.timeoutMs || (codexShim ? 15000 : 5000),
    stdio: ['pipe', 'pipe', 'pipe'],
  };
  // ★ FIX-49 HOST 组：cwd = 隔离小根 ⇒ 无 env 时 PROJECT_DIR 由 cwd 兜底（层③ 用例可达）
  if (testCase.cwdOverride) opts.cwd = testCase.cwdOverride;
  else if (IDE_ARG === 'codex') opts.cwd = hookProjDir;

  try {
    // ★ FIX-48：SHIM 组用例直调沙箱内 shim 副本（默认 = 项目 shim/实现）
    const stdout = execFileSync('node', [hookPath], opts);
    return {
      exitCode: 0,
      stderr: '',
      stdout: String(stdout || ''),
      codexShim,
      ...(codexShim ? parseCodexDeny(stdout) : { deny: false, denyReason: '' }),
    };
  } catch (err) {
    // 非零退出码
    const stdout = String(err.stdout || '');
    return {
      exitCode: err.status || 1,
      stderr: err.stderr || '',
      stdout,
      codexShim,
      ...(codexShim ? parseCodexDeny(stdout) : { deny: false, denyReason: '' }),
    };
  }
}

// ── V1 / AD：VCS 判定档与通知适配器（★ 迭代 2026-10-25-002 · G12/G11）──────────
//   夹具通道：`GATE_MANIFEST_PATH`（须与 `GATE_TEST_RUNTIME_DIR` 同现；runHook 恒设后者）。
//   ★ **不新增** `GATE_VCS_TYPE` 之类环境变量 —— 那会变成「改 env 即改放行面」的隐式开关。
//   ★ 行为鉴别力（04 期实测修正方案口径）：04 阶段**全放行**、删除类又先走 `deleteGate`
//     ⇒ `svn delete` / `Remove-Item` 在 04 阶段恒 exit 0，**无法**观察 VCS 档差异。
//     故改在 **01 阶段**用「危险表命中」观察：`svn commit` 不是删除段，不受 deleteGate 干扰。
{
  const V1_SB = join(SANDBOX, 'v1');
  mkdirSync(V1_SB, { recursive: true });
  const mf = (name, lines) => {
    const p = join(V1_SB, name);
    writeFileSync(p, lines.concat(['']).join('\n'), 'utf-8');
    return p;
  };
  const MF_NONE = mf('vcs-none.yaml', ['vcs:', '  type: "none"']);
  const MF_GIT = mf('vcs-git.yaml', ['vcs:', '  type: "git"']);
  const MF_EMPTY = mf('vcs-empty.yaml', ['vcs:', '  type: ""']);
  const MF_INVALID = mf('vcs-invalid.yaml', ['vcs:', '  type: "hg"']);
  const MF_SPACED = mf('vcs-spaced.yaml', ['vcs:', '  type: " SVN "']);
  const MF_NOVCS = mf('vcs-missing.yaml', ['project:', '  short_name: "v1"']);
  const MF_AD_NONE = mf('ad-none.yaml', ['notifications:', '  adapter: "none"']);
  const MF_AD_MISSING = mf('ad-missing.yaml', ['project:', '  short_name: "v1"']);

  const auditHas = (needle) => {
    try {
      const p = join(RUNTIME_DIR, 'gate-audit.log');
      return existsSync(p) && readFileSync(p, 'utf-8').includes(needle);
    } catch { return false; }
  };
  const withAudit = (needle) => () => ({
    ok: auditHas(needle),
    detail: 'audit[' + needle + ']=' + auditHas(needle),
  });

  const v1 = (id, name, phase, manifest, command, expectExit, auditNeed) => ({
    id, name, phase, active: true,
    env: { GATE_MANIFEST_PATH: manifest },
    stdin: JSON.stringify({ tool_name: 'Bash', tool_input: { command } }),
    expectExit, expectBlock: expectExit === 2,
    assert: auditNeed ? withAudit(auditNeed) : undefined,
  });

  TESTS.push(
    // 行为组：none 关 svn/git 族，通用 base 不受牵连
    v1('V1-A', 'vcs=none：svn commit → 放行(0)（svn 族关闭）', '01', MF_NONE,
      'svn commit -m probe', 0, 'VCS_PROFILE type=none source=manifest'),
    v1('V1-B', 'vcs=none：git rm → 放行(0)（git 族关闭，且不算删除段）', '01', MF_NONE,
      'git rm probe.txt', 0),
    v1('V1-C', 'vcs=none：echo > out（通用 base 危险模式）→ 仍拦(2)', '01', MF_NONE,
      'echo hi > probe-out.txt', 2),
    v1('V1-D1', 'vcs=git：svn commit → 放行(0)（只关对侧）', '01', MF_GIT,
      'svn commit -m probe', 0, 'VCS_PROFILE type=git source=manifest'),
    v1('V1-D2', 'vcs=git：git commit → 仍拦(2)（git 族在位）', '01', MF_GIT,
      'git commit -m probe', 2),
    // 归一化组：缺键 / 空串 / 非法值 / 大小写与空格 ⇒ 一律回落 svn 档（= 现值）
    v1('V1-E', '缺 vcs 段：svn commit → 拦(2) + source=default', '01', MF_NOVCS,
      'svn commit -m probe', 2, 'VCS_PROFILE type=svn source=default'),
    v1('V1-F', 'vcs.type=""（空串等同缺键）→ 拦(2)', '01', MF_EMPTY,
      'svn commit -m probe', 2, 'VCS_TYPE_EMPTY'),
    v1('V1-G', 'vcs.type="hg"（非法）→ 拦(2) + 记 invalid', '01', MF_INVALID,
      'svn commit -m probe', 2, 'VCS_TYPE_INVALID'),
    v1('V1-H', 'vcs.type=" SVN "（空格+大写）→ 归一 svn，拦(2)', '01', MF_SPACED,
      'svn commit -m probe', 2, 'VCS_PROFILE type=svn source=manifest'),
  );

  // AD 组：通知适配器（adapter:none / 缺段）—— 只证「出站不误拦 + 不静默通过」
  const adCase = (id, name, manifest, expectExit, auditNeed) => ({
    id, name, phase: '01', active: true,
    env: { GATE_MANIFEST_PATH: manifest },
    tool: 'write_to_file',
    // file 仅用于构造默认 filePath（join 结果会被 toolInput.filePath 覆盖）
    file: 'state.yaml',
    toolInput: {
      filePath: `${RT_ABS}/${TEST_ITERATION_ID}.state.yaml`,
      content: 'iteration_status: "active"\ncurrent_phase: "05"\n',   // 无 phase_confirm ⇒ 触发阶段守卫告警
    },
    expectExit, expectBlock: expectExit === 2,
    assert: withAudit(auditNeed),
  });

  TESTS.push(
    adCase('AD-A', 'adapter=none：阶段守卫告警出站 → 放行(0) 且记 NOOP', MF_AD_NONE, 0,
      'NOTIFY_NOOP'),
    {
      id: 'AD-B', name: 'adapter=none：Remove-Item → 仍拦(2)（通知开关不影响放行面）',
      phase: '01', active: true,
      env: { GATE_MANIFEST_PATH: MF_AD_NONE },
      stdin: JSON.stringify({ tool_name: 'Bash', tool_input: { command: 'Remove-Item probe.txt' } }),
      expectExit: 2, expectBlock: true,
    },
    adCase('AD-C', '缺 notifications 段：回落 none 且留痕（不静默通过）', MF_AD_MISSING, 0,
      'NOTIFY_ADAPTER adapter=none source=default'),
  );
}

// ── N1：自定义 manifest 夹具（★ T4-3 · G01/G03 · 2026-10-24 · 迭代 2026-10-24-001）──
//   目的：证明「换项目只改 manifest 即生效」在 **derive** 下成立，且缺省 **shadow** 与现值行为一致
//   （放行面零放宽）。6 例对应 03 附录 G-2。
//   ★ 必须走 GATE_MANIFEST_PATH（且与 GATE_TEST_RUNTIME_DIR 同现才被实现层接受）：
//     否则实现层只会读到 skill 自带的真实 manifest ⇒ N1 看似通过、实则没测到目标（R-01/R-14）。
{
  const N1_SB = join(SANDBOX, 'n1');
  const N1_MF = join(N1_SB, 'custom.manifest.yaml');
  mkdirSync(N1_SB, { recursive: true });
  writeFileSync(N1_MF, [
    'project:',
    '  short_name: "acme"',
    'paths:',
    // ★ 用 `iter-archive` 而非 `iterations`：豁免命中语义含 `p.includes('/'+pat)`
    //   （见 gate-check `hit()`），若自定义值与旧字面量同尾（`/iterations/`），
    //   N1-B 会被 includes 分支放行 —— 那是既有语义、不是配置没生效，不能当夹具。
    '  docs_iterations: "iter-archive"',
    '  specs_dir: "reqs"',
    '  kb_dir: "kb"',
    '',
  ].join('\n'), 'utf-8');
  const N1_ABS = N1_SB.replace(/\\/g, '/');
  console.log(`  [N1] 自定义 manifest = ${N1_MF}（short_name=acme）—— 自证：读的是该夹具而非真实 manifest`);
  const n1 = (id, name, relPath, mode, expectExit, extraEnv) => ({
    id, name, phase: '01', active: true,
    projectDirOverride: N1_SB,
    env: Object.assign({ GATE_MANIFEST_PATH: N1_MF, GATE_EXEMPT_MODE: mode }, extraEnv || {}),
    tool: 'write_to_file',
    // ★ file 必填：runHook 会先 join(PROJECT_DIR, file) 构造默认 filePath（缺则抛 TypeError）；
    //   真正生效的是下面的 toolInput.filePath（Object.assign 后写入者胜）。
    file: relPath,
    toolInput: { filePath: `${N1_ABS}/${relPath}` },
    expectExit, expectBlock: expectExit === 2,
  });
  TESTS.push(
    n1('N1-A', 'derive 自定义 iterDir 写 md → 放行', 'iter-archive/x.md', 'derive', 0),
    n1('N1-B', 'derive 写旧字面量 docs/iterations/x.md → 拦截', 'docs/iterations/x.md', 'derive', 2),
    n1('N1-C', 'shadow（缺省）自定义 iterDir 写 md → 拦截（现值等价）', 'iter-archive/x.md', 'shadow', 2),
    n1('N1-D', 'derive specs_dir 派生的 md-only 目录 → 放行', 'reqs/iteration-context/x.md', 'derive', 0),
    n1('N1-E', 'derive 仅旧名（headless）→ 01 写业务码放行', 'front-end/x.js', 'derive', 0,
      { PIVAS_HANDOFF_OWNER: '1' }),
    n1('N1-F', 'derive 仅派生名 ACME_HANDOFF_OWNER → 01 写业务码放行', 'front-end/x.js', 'derive', 0,
      { ACME_HANDOFF_OWNER: '1' }),
  );
}

// ── P3：门禁解析面（★ GATE-PARSE-3 · 2026-10-28 · 元层工单）────────────
//   覆盖三类：① stdin BOM（双驱动此前均无用例）；② BYPASS-MENTION 分档；③ 删除目标提取。
//   ★ 断言口径：审计日志按**本用例新增区段**判定（`ctx.auditSince`），避免跨用例串扰。
const auditText = (from) => {
  try {
    const p = join(RUNTIME_DIR, 'gate-audit.log');
    if (!existsSync(p)) return '';
    const all = readFileSync(p, 'utf-8');
    return from === undefined ? all : all.slice(from);
  } catch { return ''; }
};
const auditNote = (needle) => (r, ctx) => ({
  ok: String((ctx && ctx.auditSince) || '').includes(needle),
  detail: `audit has[${needle}]`,
});
const auditAbsent = (needle) => (r, ctx) => ({
  ok: !String((ctx && ctx.auditSince) || '').includes(needle),
  detail: `audit has-not[${needle}]`,
});
const allOf = (...fns) => (r, ctx) => {
  for (const f of fns) { const a = f(r, ctx) || { ok: true }; if (!a.ok) return a; }
  return { ok: true, detail: 'all-assertions-ok' };
};
{
  const cmdCase = (id, name, command, expectExit, assertFn) => ({
    id, name, phase: '04', active: true,
    tool: 'execute_command',
    stdin: JSON.stringify({ tool_name: 'Bash', tool_input: { command } }),
    expectExit, expectBlock: expectExit === 2,
    assert: assertFn,
  });
  const bomFile = `${F.biz}/p3-bom.js`;
  TESTS.push(
    // ① BOM：双 BOM 必须正常解析（现行实现由 FIX-14① 保证；本用例防回退）
    {
      id: 'P3-BOM-1', name: '双 BOM + 合法 Write → 放行(0)',
      phase: '04', active: true,
      stdin: '\uFEFF\uFEFF' + JSON.stringify({
        tool_name: 'write_to_file',
        tool_input: { filePath: join(PROJECT_DIR, bomFile).replace(/\\/g, '/'), content: 'x' },
      }),
      expectExit: 0, expectBlock: false,
    },
    // ② 正文提及 ⇒ AUDIT_MENTION（不再标 SUSPECT），且放行
    cmdCase('P3-MENTION-1', '--what 正文提标记 → 放行且记 form=text',
      'node tools/qqbot/notify.qqbot.js --kind done --what "清理遗留逃生口：.gate-bypass 已删"', 0,
      allOf(auditNote('AUDIT_MENTION [BYPASS-MENTION form=text]'),
        auditAbsent('AUDIT_SUSPECT [BYPASS-MENTION'))),
    // ② 路径形态提及 ⇒ 仍记 AUDIT_SUSPECT(form=path)
    cmdCase('P3-MENTION-2', '--out 路径形态提及 → 记 form=path',
      'node tools/x.js --out .codebuddy/hooks/.gate-bypass', 0,
      auditNote('AUDIT_SUSPECT [BYPASS-MENTION form=path]')),
    // ② 负向：真·创建仍硬拦（分档不得削弱硬拦）
    cmdCase('P3-MENTION-3', 'python 内联创建标记 → 硬拦(2)',
      'python -c "open(\'.codebuddy/hooks/.gate-bypass\',\'w\')"', 2,
      auditNote('[BYPASS-CREATE]')),
    // ③ 枚举型动作值不计入删除目标（$log 仍为目标 ⇒ 仍拦）
    cmdCase('P3-DEL-1', '$log + -ErrorAction → 目标仅 $log',
      'Remove-Item $log -ErrorAction SilentlyContinue', 2,
      allOf(auditNote('DELETE_TARGETS Remove-Item $log -ErrorAction SilentlyContinue -> [$log]'),
        auditAbsent('SilentlyContinue]'))),
    // ③ 负向对照：-Include 的值**必须**仍被当目标（剔除它会误放行 delete_allow 目录前缀）
    cmdCase('P3-DEL-2', '-Include *.cs 的值仍作目标 → 拦截(2)',
      'Remove-Item -Path back-end -Include *.cs -Recurse', 2,
      auditNote('*.cs')),
  );
}

// ── 主流程 ────────────────────────────────────────────

console.log('╔══════════════════════════════════════════════════╗');
console.log('║  门禁回归测试 — L3 Hook 层                        ║');
console.log('╚══════════════════════════════════════════════════╝');
console.log(`  Hook        : ${HOOK}`);
console.log(`  PROJECT_DIR : ${PROJECT_DIR}${ISOLATED ? '   (隔离沙箱)' : '   (⚠ 真实项目)'}`);
console.log(`  RUNTIME_DIR : ${RUNTIME_DIR}\n`);

const originalActive = backupActive();
let passed = 0;
let failed = 0;
let knownFails = 0; // 已知漏洞（S4/S5 fail-open）
const results = [];

for (const tc of TESTS) {
  process.stdout.write(`  [${tc.id}] ${tc.name.padEnd(40, ' ')} `);
  
  try {
    // ★ GATE-PARSE-3：审计断言按「本用例新增区段」判定（防跨用例串扰）
    const auditFrom = auditText().length;
    setupState(tc);
    // ★ FIX-49 HOST 组：支持自定义 runner（H8 为静态分发完整性检查，无 hook 调用）
    const result = tc.customRun ? tc.customRun() : runHook(tc);
    cleanupBypassFile(tc);

    // Codex shim 协议：allow = exit 0；block = exit 0 + PreToolUse deny JSON。
    // 内部实现直调仍为 exit 2；此处只归一化「经 Codex shim」的调用。
    let protocolDetail = '';
    result.effectiveExitCode = result.exitCode;
    if (result.codexShim) {
      if (result.exitCode !== 0) {
        protocolDetail = 'Codex shim 必须以 exit 0 输出协议 JSON（实际 exit=' + result.exitCode + '）';
      } else if (result.deny && !result.denyReason) {
        protocolDetail = 'Codex shim deny JSON 缺少 permissionDecisionReason';
      } else if (tc.expectExit === 2 && !result.deny) {
        protocolDetail = 'Codex shim 拦截未输出 permissionDecision=deny JSON';
      }
      if (result.exitCode === 0) result.effectiveExitCode = result.deny ? 2 : 0;
    }

    // ★ FIX-49 HOST 组：expectExit === undefined ⇒ 只跑 assert（静态检查类用例）
    let isPass = tc.expectExit === undefined || result.effectiveExitCode === tc.expectExit;
    if (protocolDetail) isPass = false;
    let assertDetail = '';
    if (protocolDetail) assertDetail = protocolDetail;
    if (isPass && typeof tc.assert === 'function') {
      const a = tc.assert(result, { auditSince: auditText(auditFrom) }) || { ok: true };
      isPass = !!a.ok;
      assertDetail = a.detail || '';
    }
    // 已知漏洞用例须在用例定义上显式标注 knownIssue: true（当前无）
    const isKnownIssue = !!tc.knownIssue;

    if (isPass) {
      console.log('✅ PASS');
      passed++;
    } else if (isKnownIssue) {
      console.log(`🟡 KNOWN (exit=${result.effectiveExitCode}, expect=${tc.expectExit})`);
      knownFails++;
    } else {
      const wire = result.codexShim ? `, wire=${result.exitCode}, deny=${!!result.deny}` : '';
      console.log(`❌ FAIL (exit=${result.effectiveExitCode}${wire}, expect=${tc.expectExit})${assertDetail ? ' | ' + assertDetail : ''}${process.env.GATE_TEST_DEBUG_STDERR && result.stderr ? '\n      STDERR: ' + String(result.stderr).split('\n').slice(0, 4).join(' / ') : ''}`);
      failed++;
    }

    results.push({
      id: tc.id,
      exitCode: result.effectiveExitCode,
      expectExit: tc.expectExit,
      isPass,
      isKnownIssue,
      assertDetail,
      stderr: result.stderr ? result.stderr.substring(0, 200) : '',
    });
  } catch (err) {
    console.log(`💥 ERROR: ${err.message}`);
    failed++;
    results.push({ id: tc.id, exitCode: -1, error: err.message });
  }
}

// 恢复现场
// 原先此处还会执行 setupState({active:true, phase:'04'})，
// 会把「无活跃迭代」误改为「04 阶段活跃迭代」，属破坏性副作用，已移除。
restoreActive(originalActive);
if (ISOLATED) {
  try { rmSync(SANDBOX, { recursive: true, force: true }); } catch {}
}

// ── 汇总 ──────────────────────────────────────────────

console.log(`\n───────────────────────────────────────────────────`);
console.log(`  TOTAL: ${TESTS.length}  |  ✅ ${passed}  |  🟡 ${knownFails}  |  ❌ ${failed}  |  SKIP: ${SKIPPED}`);
if (SKIPPED > 0) {
  console.log(`  ⚠ SKIP: ${SKIPPED} 例整组未注册（非项目布局 / 未定位实现）⇒ 本结果**不代表全量覆盖**，`
    + `禁用它与项目根全量结果互比；SKIP 必须为 0 才是全量口径`);
}
console.log(`  通过率: ${((passed + knownFails) / TESTS.length * 100).toFixed(0)}%（含已知漏洞 ${knownFails} 例）`);
console.log(`───────────────────────────────────────────────────\n`);

if (failed > 0) {
  console.log('待修复的意外失败：');
  results.filter(r => !r.isPass && !r.isKnownIssue).forEach(r => {
    console.log(`  ❌ [${r.id}] exit=${r.exitCode} expect=${r.expectExit}`);
  });
}

if (knownFails > 0 && !QUICK) {
  console.log('已知漏洞（待修复，不计入失败）：');
  results.filter(r => r.isKnownIssue).forEach(r => {
    console.log(`  🟡 [${r.id}] exit=${r.exitCode} expect=${r.expectExit}`);
  });
}

// ★ T0-0（2026-10-24）：逐条结果落盘 —— 判据 #8「shadow 前后判定逐条一致」的对账输入。
//   字段固定 {id, exitCode, expectExit, isPass}；不写 stderr（避免含沙箱临时路径导致 diff 噪声）。
if (JSON_OUT) {
  try {
    writeFileSync(JSON_OUT, JSON.stringify(results.map((r) => ({
      id: r.id, exitCode: r.exitCode, expectExit: r.expectExit, isPass: r.isPass,
    })), null, 0), 'utf-8');
    console.log(`  [--json] 结果已写入 ${JSON_OUT}（${results.length} 条）`);
  } catch (e) {
    console.error(`  [--json] 写入失败：${e && e.message ? e.message : e}`);
    failed += 1;
  }
}

process.exit(failed > 0 ? 1 : 0);
