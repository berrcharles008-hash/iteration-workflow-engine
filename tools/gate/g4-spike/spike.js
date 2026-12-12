#!/usr/bin/env node
'use strict';
// ══════════════════════════════════════════════════════════════════════════
// g4-spike/spike.js —— M2b 批次 4 · P0 可行性 spike（0.5 人日）
//
// 目的（roadmap §5 M2b「headless driver 口径」证伪条件）：
//   证明 `tools/session-hub/runner.js` 能在**非交互**模式下稳定 spawn 一个子 Agent，
//   跑「读一个 pack → 返回结构化 JSON」一件事，连续 N 次（默认 3）稳定，
//   并具备**超时**与**失败分类**。
//
// 边界（与 g1-driver.py 一致，spike 不越界）：
//   · 只读 pack，不写业务文件、不写 state/ACTIVE、不改引擎
//   · 不做业务步骤编排（那是 4.1 的事），本文件只回答「worker 通道是否可用」
//
// 产出：out/spike-result.json（逐次运行 + 判定）+ out/run-<n>/（隔离工作目录）
//       runner.js 侧的会话条目与原始日志落在 tools/session-hub/{sessions,logs}/
//
// 用法：node tools/gate/g4-spike/spike.js [--runs 3] [--timeout-sec 180] [--model <id>]
// 退出码：0 = N/N 全部 ok；3 = 有失败（spike 证伪或部分不稳）；1 = 运行错误
// ══════════════════════════════════════════════════════════════════════════

const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');

const SPIKE_DIR = __dirname;
const ENGINE_ROOT = path.resolve(SPIKE_DIR, '..', '..', '..'); // g4-spike → gate → tools → 仓库根
const HUB_DIR = path.join(ENGINE_ROOT, 'tools', 'session-hub');
const OUT_DIR = path.join(SPIKE_DIR, 'out');
const PACK_SRC = path.join(SPIKE_DIR, 'pack.json');

const runner = require(path.join(HUB_DIR, 'runner.js'));

// ── 参数 ─────────────────────────────────────────────────────────────────
function parseArgv(argv) {
  const o = { runs: 3, timeoutSec: 180, model: '' };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--runs') o.runs = Number(argv[++i]) || 3;
    else if (a === '--timeout-sec') o.timeoutSec = Number(argv[++i]) || 180;
    else if (a === '--model') o.model = String(argv[++i] || '');
  }
  return o;
}

// ── claude 可执行文件解析（spawn 不做 .cmd 解析 ⇒ 必须拿到真 exe）──────────
//   实测（2026-12-11）：`where claude` = C:\nvm4w\nodejs\claude.cmd，但包内
//   有原生 `@anthropic-ai/claude-code/bin/claude.exe`；spawn 直调 exe 才免 shell。
function resolveClaudeExe() {
  const rel = path.join('node_modules', '@anthropic-ai', 'claude-code', 'bin', 'claude.exe');
  const cands = [];
  if (process.env.CLAUDE_EXE) cands.push(process.env.CLAUDE_EXE);
  try { cands.push(path.join(path.dirname(process.execPath), rel)); } catch (e) { /* ignore */ }
  try { if (process.env.APPDATA) cands.push(path.join(process.env.APPDATA, 'npm', rel)); } catch (e) { /* ignore */ }
  for (const c of cands) { try { if (c && fs.existsSync(c)) return c; } catch (e) { /* ignore */ } }
  return 'claude';
}

// ── 日志解析：runner 把子进程 stdout/stderr fd 直写日志，取最后一个 result 载荷 ──
function parseClaudeLog(text) {
  const lines = String(text || '').split(/\r?\n/);
  for (let i = lines.length - 1; i >= 0; i--) {
    const t = lines[i].trim();
    if (!t.startsWith('{')) continue;
    try {
      const j = JSON.parse(t);
      if (j && typeof j.result === 'string') return { envelope: j };
    } catch (e) { /* 非 JSON 行，跳过 */ }
  }
  return null;
}

/** 从 result 文本里取第一个 JSON 对象（容忍 ```json 包裹与前后解释文字） */
function extractJson(text) {
  const s = String(text || '').trim().replace(/^```(?:json)?/i, '').replace(/```$/, '');
  const a = s.indexOf('{');
  const b = s.lastIndexOf('}');
  if (a < 0 || b <= a) return null;
  try { return JSON.parse(s.slice(a, b + 1)); } catch (e) { return null; }
}

/** 输出契约校验（与 pack 的 rubric 对齐） */
function validateAnswer(ans, pack) {
  if (!ans || typeof ans !== 'object') return 'schema:not-object';
  if (ans.node_id !== pack.node_id) return 'schema:node_id';
  if (ans.verdict !== 'pass' && ans.verdict !== 'fail') return 'schema:verdict';
  if (!Array.isArray(ans.checks) || ans.checks.length !== pack.assertions.length) return 'schema:checks-length';
  for (const c of ans.checks) {
    if (!c || typeof c.id !== 'string') return 'schema:check-id';
    if (typeof c.pass !== 'boolean') return 'schema:check-pass';
  }
  return '';
}

function buildPrompt(pack) {
  return [
    '你是 M2b headless driver 的 worker。本次只做一件事：读取当前目录下的 pack.json，按 pack.rubric 逐条判定 pack.assertions。',
    '输出契约（严格）：只输出一个 JSON 对象，不要 markdown 代码块，不要任何解释文字。',
    '{"node_id":"<pack.node_id>","verdict":"pass|fail","checks":[{"id":"<断言 id>","pass":true,"reason":"<简短理由>"}]}',
    'verdict 规则：全部 checks.pass=true ⇒ "pass"，否则 "fail"。禁止改动 pack.json。',
  ].join('\n');
}

function killTree(pid) {
  try { spawnSync('taskkill', ['/PID', String(pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore' }); } catch (e) { /* ignore */ }
}

// ── 单次运行 ──────────────────────────────────────────────────────────────
function runOnce(i, opt, claudeExe, pack, prompt) {
  const workDir = path.join(OUT_DIR, 'run-' + i);
  fs.mkdirSync(workDir, { recursive: true });
  fs.copyFileSync(PACK_SRC, path.join(workDir, 'pack.json'));

  const cmd = [claudeExe, '-p', '--output-format', 'json', '--permission-mode', 'acceptEdits'];
  if (opt.model) cmd.push('--model', opt.model);
  cmd.push(prompt);

  const startedAt = Date.now();
  const r = runner.registerAndSpawn({ tool: 'claude', project: 'demo', cwd: workDir, cmd: cmd, tags: ['m2b-b4-spike'] });
  const rec = {
    run: i, session_id: r.entry.id, pid: r.entry.pid, log_path: r.entry.logPath,
    started_at: new Date(startedAt).toISOString(), duration_ms: null,
    exit_code: null, timed_out: false, class: '', answer: null, detail: '',
  };

  return new Promise((resolve) => {
    let settled = false;
    const timer = setTimeout(() => {
      if (settled) return;
      rec.timed_out = true;
      killTree(r.entry.pid);
    }, opt.timeoutSec * 1000);

    const finish = (code, signal) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      rec.exit_code = (typeof code === 'number') ? code : null;
      rec.duration_ms = Date.now() - startedAt;

      let text = '';
      try { text = fs.readFileSync(rec.log_path, 'utf8'); } catch (e) { /* 日志缺失按空处理 */ }

      if (rec.timed_out) { rec.class = 'timeout'; rec.detail = 'exceeded ' + opt.timeoutSec + 's'; }
      else if (typeof code !== 'number') { rec.class = 'killed'; rec.detail = 'signal ' + signal; }
      else if (code !== 0) { rec.class = 'exit-nonzero'; rec.detail = 'rc=' + code; }
      else {
        const env = parseClaudeLog(text);
        if (!env) { rec.class = 'no-result-envelope'; rec.detail = '日志中无 result JSON 行'; }
        else {
          const ans = extractJson(env.envelope.result);
          if (!ans) { rec.class = 'no-json-in-answer'; rec.detail = String(env.envelope.result).slice(0, 200); }
          else {
            const bad = validateAnswer(ans, pack);
            rec.answer = ans;
            if (bad) { rec.class = 'schema-mismatch'; rec.detail = bad; }
            else { rec.class = 'ok'; rec.detail = 'verdict=' + ans.verdict; }
          }
          rec.cost_usd = env.envelope.total_cost_usd;
        }
      }
      resolve(rec);
    };

    r.child.on('exit', finish);
    r.child.on('error', (e) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      rec.class = 'spawn-error';
      rec.detail = (e && e.message) || 'spawn error';
      rec.duration_ms = Date.now() - startedAt;
      resolve(rec);
    });
  });
}

(async function main() {
  const opt = parseArgv(process.argv.slice(2));
  const pack = JSON.parse(fs.readFileSync(PACK_SRC, 'utf8').replace(/^\uFEFF/, ''));
  const prompt = buildPrompt(pack);
  const claudeExe = resolveClaudeExe();
  fs.mkdirSync(OUT_DIR, { recursive: true });

  process.stdout.write('[spike] claude=' + claudeExe + ' runs=' + opt.runs + ' timeout=' + opt.timeoutSec + 's\n');

  const runs = [];
  for (let i = 1; i <= opt.runs; i++) {
    const rec = await runOnce(i, opt, claudeExe, pack, prompt);
    runs.push(rec);
    process.stdout.write('[spike] run ' + i + ' class=' + rec.class + ' dur=' + rec.duration_ms + 'ms ' + rec.detail + '\n');
  }

  const okCount = runs.filter((r) => r.class === 'ok').length;
  const classes = {};
  for (const r of runs) classes[r.class] = (classes[r.class] || 0) + 1;
  const verdict = {
    claude_exe: claudeExe, runs_requested: opt.runs, runs_ok: okCount,
    timeout_sec: opt.timeoutSec, class_histogram: classes,
    stable: okCount === opt.runs,
    conclusion: okCount === opt.runs
      ? '可行：' + opt.runs + '/N 全部返回符合契约的结构化 JSON，且有超时与失败分类'
      : '不稳/证伪：' + okCount + '/' + opt.runs + ' 成功，见 class_histogram',
  };

  const outFile = path.join(OUT_DIR, 'spike-result.json');
  runner.writeJsonAtomic(outFile, { generated_at: new Date().toISOString(), verdict: verdict, runs: runs });
  process.stdout.write('[spike] ' + JSON.stringify(verdict) + '\n');
  process.stdout.write('[spike] out=' + outFile + '\n');
  process.exit(okCount === opt.runs ? 0 : 3);
})();
