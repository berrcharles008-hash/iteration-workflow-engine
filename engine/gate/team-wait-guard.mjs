#!/usr/bin/env node
/**
 * team-wait-guard —— 团队等待硬门禁（2026-10-27 新增）
 *
 * 解决的问题（反复复发，见 memory/pivas_stop_hook_block_semantics.md）：
 *   主 Agent 派发异步成员后，把"等它回报"写成自然语言就结束回合 ⇒ 平台判 completed 并
 *   `stopping inbox polling` ⇒ 成员回传永久 read=false（只有用户消息能恢复）。
 *   历次修复（双层判据 / 人工唤醒 / stall-watcher / 回合内等待）全在 prompt 软约束层，
 *   模型一次不照做即失效。本脚本把"结束回合前必须核对收口"做进 **Stop hook**：
 *   平台层拒绝结束 + stderr 回灌给模型（语义已实测，见 .codebuddy/temp/stop-probe/）。
 *
 * 四种模式（同文件，靠 argv 分流）：
 *   --dispatch    PreToolUse：识别「异步成员派发」→ 记台账，永远 exit 0。
 *                 CodeBuddy：task 且 tool_input.name 非空；Codex：collaborationspawn_agent
 *                 且 tool_input.task_name 非空；Codex 的 collaborationwait_agent 只记 waits[]
 *   --stop-guard  Stop：本会话有未核对的派发 ⇒ stderr + exit 2（阻断结束）；否则 exit 0
 *   --bind-ask    PostToolUse：从 ask.js shell 返回解析 #id，按 hook session_id 钉归属
 *   --status      打印台账（人工排查）
 *   --selftest    内置回归（43 场景，不依赖 stdin）
 *
 * 安全设计（重要，勿改）：
 *   · **fail-open**：任何自身异常 / stdin 不可解析 ⇒ exit 0 放行。理由与 gate-check 相反 ——
 *     门禁拦的是"危险写操作"，本脚本拦的是"结束回合"，脚本 bug 若 fail-closed 会让所有
 *     会话无法结束（连修都没法修）。异常一律写日志留痕。
 *   · **防死循环**：`stop_hook_active === true`（平台"续跑后再次结束"标记）恒放行；
 *     且每批派发只拦一次（`guarded`），二者互为冗余，覆盖未传该字段的宿主。
 *   · **窗口**：派发超过 WAIT_WINDOW_MIN 分钟的记录视为陈旧 ⇒ 放行（避免隔夜记录误拦）。
 *
 * 台账：<IDE>/temp/team-wait-guard.json   日志：<IDE>/temp/team-wait-guard.log
 */
import { readFileSync, writeFileSync, existsSync, appendFileSync, mkdirSync, readdirSync } from 'fs';
import { join, dirname } from 'path';
import { fileURLToPath } from 'url';

// ── 路径推导：<ROOT>/<IDE>/skills/iteration-workflow/engine/gate/ 上溯 4 层 = <IDE> ──
const SELF = fileURLToPath(import.meta.url);
const GATE_DIR = dirname(SELF);
// ★ 变量名**不可回退为 IDE_DIR**（2026-10-27 实测 · audit A10-f 踩坑）：
//   audit-engine.py 的 A10-f 把「文档反引号内的 UPPER_SNAKE」∩「engine/gate/*.mjs 顶层 const」
//   做「只拦新增」的计数守门；而既有文档 ../context/template-injection.md:111 里就写着 `IDE_DIR` ⇒
//   本目录一旦出现同名 const，耦合计数 17→18 立即 ERR（本次正是因此红）。
//   推论：**在 engine/gate/ 新增顶层 UPPER_SNAKE 前，先 grep engine/**/*.md 的反引号词**，
//   否则会无声扩大符号域并让 audit 变红。
const IDE_ROOT = join(GATE_DIR, '..', '..', '..', '..');
const TMP_DIR = join(IDE_ROOT, 'temp');
const STATE_FILE = join(TMP_DIR, 'team-wait-guard.json');
const LOG_FILE = join(TMP_DIR, 'team-wait-guard.log');
// ★ TOOL-QQWAIT-2（2026-10-28）：ask 台账（由 `tools/qqbot/ask.js` 写入，本守卫**只读**）。
//   为什么读台账而不是解析命令行：PreToolUse 阶段拿不到 `#id`（id 由服务端分配、只出现在工具返回）；
//   按 `/ask\.js/` 匹配文本又会把 `Get-Content …ask.js` 之类全记成登记（误拦概率≈1）。
//   ★ 变量名刻意用小驼峰：engine/gate/ 新增**顶层 UPPER_SNAKE** 会撞 audit-engine.py 的 A10-f
//     常量计数基线（17），超基线是 **ERR 不是 warn** —— 同款踩坑见本文件 IDE_ROOT 处注释。
//   ★ 用 let（非 const）：`--selftest` 会把它改指向隔离文件，**绝不能让自测读到生产台账**
//     （否则真实存在的未消费登记会让「① 无派发 ⇒ 放行」等既有用例红，且红得莫名其妙）。
let askLedger = join(TMP_DIR, 'qq-ask-ledger.json');
// ★ 2026-12-15 bind 台账：PostToolUse（--bind-ask）独占写、Stop 侧只读。
//   独立 append-only JSONL —— **禁止**写进 qq-ask-ledger.json：ask.js 的 RMW + slice(-400)
//   裁剪会与 hook 双写互相吞事件（文档 §13.2 F2）；JSONL 半写只丢一行，不会毁掉整份归属。
//   照 askLedger 用 let：--selftest 重定向到隔离文件，绝不能让自测读到生产 bind。
let bindFile = join(TMP_DIR, 'qq-ask-bind.jsonl');

const WAIT_WINDOW_MIN = 90;              // 派发记录有效期（分钟）
const WAIT_WINDOW_MS = WAIT_WINDOW_MIN * 60 * 1000;
const MAX_DISPATCH_PER_SESSION = 10;     // 台账容量（防无限增长）

function log(tag, msg) {
  try {
    mkdirSync(TMP_DIR, { recursive: true });
    appendFileSync(LOG_FILE, `[${new Date().toISOString()}] ${tag} ${msg}\n`, 'utf-8');
  } catch { /* 留痕失败不影响判定 */ }
}

function parseStdin(raw) {
  try {
    return JSON.parse(String(raw || '').replace(/^\uFEFF/, '') || '{}');
  } catch (e) {
    return { __parseError: String((e && e.message) || e) };
  }
}

/**
 * 异步读 stdin —— ★ 不可改回 readFileSync(0)：
 *   2026-10-27 实测 `Get-Content | node` 管道下 readFileSync(0) 恒读空 ⇒ 台账不落、静默失效；
 *   与 gate-check.mjs 的 process.stdin 事件流写法保持一致（同一宿主同一路径已验证可用）。
 *   超时/异常一律返回 __parseError ⇒ 调用方 fail-open 放行。
 */
function readStdin(timeoutMs = 3000) {
  return new Promise((resolve) => {
    try {
      if (process.stdin.isTTY) return resolve({ __parseError: 'stdin is TTY' });
      let data = '';
      const timer = setTimeout(() => resolve(parseStdin(data) && { __parseError: 'stdin timeout' }), timeoutMs);
      process.stdin.setEncoding('utf-8');
      process.stdin.on('data', (c) => { data += String(c).replace(/^\uFEFF/, ''); });
      process.stdin.on('end', () => { clearTimeout(timer); resolve(parseStdin(data)); });
      process.stdin.on('error', (e) => { clearTimeout(timer); resolve({ __parseError: 'stdin error: ' + String(e && e.message) }); });
    } catch (e) {
      resolve({ __parseError: String((e && e.message) || e) });
    }
  });
}

function loadState(file) {
  try {
    if (existsSync(file)) {
      // ★ 必剥 BOM：PowerShell `Set-Content -Encoding UTF8`（PS 5.1）手改台账会带 \uFEFF，
      //   JSON.parse 直接抛错 ⇒ 被 catch 吞掉返回空台账 ⇒ **静默永不拦截**（2026-10-27 实测踩坑；
      //   自测用的是 node writeFileSync 无 BOM，故 selftest 全绿也照样暴露不出来）。
      const s = JSON.parse(readFileSync(file, 'utf-8').replace(/^\uFEFF/, ''));
      if (s && typeof s === 'object' && s.sessions) return s;
    }
  } catch (e) { log('STATE_ERR', String((e && e.message) || e)); }
  return { sessions: {} };
}

function saveState(state, file) {
  try {
    mkdirSync(TMP_DIR, { recursive: true });
    writeFileSync(file, JSON.stringify(state, null, 1), 'utf-8');
  } catch (e) { log('STATE_SAVE_ERR', String((e && e.message) || e)); }
}

// ── 派发识别：异步成员 = task 工具且携带 name（同步子代理无 name，天然阻塞，不需看守） ──
const DISPATCH_TOOL_RE = /^(task|agent|subagent|dispatch_agent|team_member|collaboration_*spawn_agent)$/i;

/**
 * 会话目录名（convId）—— 跨事件**精确**关联键。
 * 2026-10-27 实测：PreToolUse 与 Stop 的 `session_id` 不同源，但两者 stdin 都带
 * `transcript_path`（形如 …/<工作区hash>/<convId>/index.json）⇒ 取路径中**最后一个** 32 位
 * 十六进制段即 convId（工作区 hash 在前，取尾段天然避开）。
 */
function extractConvId(inp) {
  const p = String((inp && inp.transcript_path) || '');
  if (!p) return '';
  const segs = p.split(/[\\/]/);
  for (let i = segs.length - 1; i >= 0; i -= 1) {
    // ★ 2026-12-15 形态修复：现网会话目录是 <36 位 dashed uuid>/<同名 .jsonl>，旧实现只认
    //   裸 32 位 hex 段 ⇒ 自 2026-11-27 起恒返回 ''（日志 conv=- 1606 条实证）。
    //   先剥 .jsonl 后缀，再兼容 32-hex 与 36 位 dashed 两种会话 id（见 2026-12-14 跨会话误拦文档 §3.4）
    const seg = String(segs[i] || '').replace(/\.jsonl?$/i, '');
    if (/^[0-9a-f]{32}$/i.test(seg)) return seg.toLowerCase();
    if (/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(seg)) return seg.toLowerCase();
  }
  return '';
}

function extractDispatch(inp) {
  const tool = String(inp.tool_name || '');
  if (!DISPATCH_TOOL_RE.test(tool)) return null;
  const ti = inp.tool_input || {};
  const name = ti.name || ti.agent_name || ti.member_name || ti.task_name || '';
  if (!name || typeof name !== 'string') return null;
  return { name, subagent: ti.subagent_name || ti.agentType || '', convId: extractConvId(inp) };
}

/**
 * Codex 宿主：等待是同步工具调用（collaborationwait_agent），不是派发成员。
 * 命中返回 { convId }，由 handleDispatch 记入 sessions[sid].waits[] 作为消费者证据；
 * 不写 dispatched[]，不触发 Stop 的派发守卫。
 */
function extractWait(inp) {
  const tool = String(inp.tool_name || '');
  if (!/^collaboration_*wait_agent$/i.test(tool)) return null;
  return { convId: extractConvId(inp) };
}

/**
 * 成员会话判据 —— 本项目 hook 是**项目级全局**，team 成员会话同样会触发 Stop。
 * 依据（2026-10-27 实测 `<IDE>/teams/<leadConv>/_auto_<leadConv>/config.json`）：
 *   · `mainConversationId` = lead 会话 id（主 Agent）；
 *   · `members[]` 只列真实成员（hook-probe / loop-probe …），**lead 不在其中**；
 *   · 成员会话的 Stop `session_id` 恰好等于其 `members[].sessionId`。
 * ⇒ 命中 members 且 ≠ mainConversationId 即为成员会话，必须放行（否则成员被拦后
 *   会收到「继续未完成任务」续跑，空转且污染其 max_turns 预算，实测已发生一次）。
 * 纯函数（teamsDir 可注入）便于自测。
 */
function isTeamMemberSessionIn(teamsDir, sid) {
  const target = String(sid || '').toLowerCase();
  if (!target || !teamsDir || !existsSync(teamsDir)) return false;
  let convs = [];
  try { convs = readdirSync(teamsDir); } catch { return false; }
  for (const conv of convs) {
    const convDir = join(teamsDir, conv);
    let teams = [];
    try { teams = readdirSync(convDir); } catch { continue; }
    for (const t of teams) {
      const cfgPath = join(convDir, t, 'config.json');
      if (!existsSync(cfgPath)) continue;
      let cfg;
      try { cfg = JSON.parse(readFileSync(cfgPath, 'utf-8').replace(/^\uFEFF/, '')); } catch { continue; }
      const main = String(cfg.mainConversationId || conv || '').toLowerCase();
      const members = Array.isArray(cfg.members) ? cfg.members : [];
      for (const m of members) {
        const ms = String((m && m.sessionId) || '').toLowerCase();
        if (ms && ms === target && ms !== main) return true;
      }
    }
  }
  return false;
}

/**
 * ★ TOOL-QQWAIT-2（2026-10-28）：读 ask 台账。纯文本 JSON，零外部依赖、零 HTTP
 *（Stop hook 只有 10s 上限，且服务可能停 ⇒ 不能查 `/pending`）。
 * 损坏/半写一律返回空台账 ⇒ 判据不触发（fail-open，与本脚本总体安全设计一致）。
 */
function loadAskLedger(file) {
  try {
    if (!existsSync(file)) return { events: [] };
    const j = JSON.parse(readFileSync(file, 'utf-8').replace(/^\uFEFF/, ''));
    if (j && Array.isArray(j.events)) return j;
  } catch (e) { log('ASK_LEDGER_ERR', String((e && e.message) || e)); }
  return { events: [] };
}

/**
 * 读 bind 台账（append-only JSONL）。坏行 / 半写行**逐行跳过**，绝不让一行坏数据整文件失效。
 * 只用于 PostToolUse 写入的归属记录（`{event:'bind', id, conv, pathConv, toolUseId, t, ts}`）。
 */
function loadBinds(file) {
  const out = [];
  try {
    if (!existsSync(file)) return out;
    const raw = readFileSync(file, 'utf-8').replace(/^\uFEFF/, '');
    for (const line of raw.split(/\r?\n/)) {
      const s = line.trim();
      if (!s) continue;
      try { const o = JSON.parse(s); if (o && o.id != null) out.push(o); } catch { /* 半写行跳过 */ }
    }
  } catch (e) { log('BIND_ERR', String((e && e.message) || e)); }
  return out;
}

/**
 * 把工具返回 `tool_response` 归一成文本，兼容三形态：
 *   字符串 / `{stdout|stderr|output|content|text}` / 内容块数组 `[{type:'text',text}]`。
 * PostToolUse stdin 的 Bash `tool_response` 是 object（`{exitCode, stdout, stderr, …}`）。
 */
function respText(tr) {
  if (tr == null) return '';
  if (typeof tr === 'string') return tr;
  if (Array.isArray(tr)) {
    return tr.map((x) => (x && typeof x === 'object' && typeof x.text === 'string')
      ? x.text : (typeof x === 'string' ? x : '')).join('\n');
  }
  if (typeof tr === 'object') {
    const parts = [];
    for (const k of ['stdout', 'stderr', 'output', 'content', 'text']) {
      const v = tr[k];
      if (typeof v === 'string') parts.push(v);
      else if (Array.isArray(v)) parts.push(v.map((x) => (x && x.text) || '').join('\n'));
    }
    return parts.join('\n');
  }
  return '';
}

/**
 * ★ 2026-12-15（方案 B · PostToolUse 权威 bind）：从 ask.js 的 shell 工具返回里解析 `#id`，
 *   把「这个确认项属于哪个会话」用 hook 自己的 `session_id` 钉死，写一条单行 bind 到独立 JSONL。
 *   严格判定（防误 bind，见文档 §6.2b）：
 *     ① 只处理 shell 工具（matcher 已收窄，这里再兜一层）；
 *     ② 命令必须含 `ask.js` 且含 `--prompt`（Get-Content/Select-String/type 之类不 bind）；
 *     ③ 强签名：人类通道 `#id=(\d+)` + `#ts=<ISO>`；`--json` 通道兜底 `"id":N`；
 *     ④ 台账必须存在窗口内同 id 的 register（否则视为文档/日志文本误命中）；
 *     ⑤ 同 `tool_use_id` 幂等，不重复写。
 *   **永远 exit 0 由调用方保证**；本函数任何异常都吞掉只记日志（fail-open）。
 */
function handleBindAsk(inp, file) {
  // ① 只处理 shell 工具
  const tool = String(inp.tool_name || '');
  if (!/^(bash|execute_command)$/i.test(tool)) return { code: 0 };
  // ② 命令必须含 ask.js 且含 --prompt
  const ti = inp.tool_input || {};
  const cmd = String(ti.command || ti.cmd || '');
  if (!/ask\.js/i.test(cmd) || !/--prompt/.test(cmd)) return { code: 0 };
  // ③ 输出截断（tool_response 可能 MB 级，避免超 10s）
  let text = respText(inp.tool_response);
  if (text.length > 16384) text = text.slice(0, 8192) + '\n' + text.slice(-8192);
  // ④ 强签名：人类通道 #id=N + #ts=<ISO>；--json 通道兜底 "id":N
  const ids = [...text.matchAll(/#id=(\d+)/g)];
  const hasTs = /#ts=\d{4}-\d{2}-\d{2}T/.test(text);
  let id = null;
  if (ids.length && hasTs) id = ids[ids.length - 1][1];
  if (id == null) {
    const jids = [...text.matchAll(/"id"\s*:\s*(\d+)/g)];
    if (jids.length) id = jids[jids.length - 1][1];
  }
  if (id == null) return { code: 0 };
  // ⑤ 台账必须存在窗口内同 id 的 register
  const now = Date.now();
  const regs = loadAskLedger(askLedger).events
    .filter((e) => e && e.event === 'register' && String(e.id) === String(id));
  if (!regs.some((r) => Number(r.t || 0) && now - Number(r.t) <= WAIT_WINDOW_MS)) return { code: 0 };
  // ⑥ 幂等：同 tool_use_id 不重复写
  const tuid = String(inp.tool_use_id || '');
  if (tuid && loadBinds(file).some((b) => String(b.toolUseId || '') === tuid)) return { code: 0 };
  // ⑦ 单行 append（半写只丢一行）
  const rec = { event: 'bind', id: Number(id), conv: String(inp.session_id || ''),
    pathConv: extractConvId(inp), toolUseId: tuid, t: now, ts: new Date(now).toISOString() };
  try {
    mkdirSync(TMP_DIR, { recursive: true });
    appendFileSync(file, JSON.stringify(rec) + '\n', 'utf-8');
    log('BIND', `id=${id} conv=${(rec.conv || '-').slice(0, 8)} pathConv=${(rec.pathConv || '-').slice(0, 8)}`);
  } catch (e) { log('BIND_WRITE_ERR', String((e && e.message) || e)); }
  return { code: 0 };
}

/**
 * 判「本会话登记过 ask，但没有任何消费者证据」。
 * 纯函数（state / ledger 路径可注入）⇒ 供 --selftest 直接调用。
 *
 * 判据 = 以下四条同时成立（缺一即放行）：
 *   ① 台账里有 register 事件，且 id 未 consumed、未 giveup，且未超窗（沿用 90min 常量）；
 *   ② 该登记不是 `--handoff`（模式 B：服务端确认后会起 headless 消费）；
 *   ③ 该登记之后本会话没有派发过 waiter 成员（模式 D：成员 send_message 就是消费者）；
 *   ④ 同一 conv 的同一 `#N` 尚未被拦过（每 id 只拦一次，防死循环）。
 *
 * ★ 为什么需要 ① 的 consumed/giveup 两个白名单（不加就会误拦正常流程）：
 *   · consumed：ask.js 默认等待命中后继续干活，本回合内**不会再有命令行记录** ⇒ 只有台账能证明有人读过；
 *   · giveup：waiting-protocol §3 规定「≤6 片，片满停止等待」⇒ 用尽后结束回合是**协议要求的**行为。
 * ★ 为什么 ② 不算"自声明豁免"：`--handoff` 不是"关掉等待"，它把消费责任移交给服务端
 *   （用户答复会 runHeadless 起新会话）⇒ 消费者从"本进程"换成"headless"，不是没有消费者。
 * ★ 归属匹配（2026-12-15 修复，见 docs/iterations/_adhoc/2026-12-14-team-wait-guard-cross-session.md）：
 *   · `sameSess()` 归一（去横线+小写）后再比 —— 台账里 32-hex 与 36-dashed 并存，裸 === 会静默 fail-open；
 *   · 登记 `conv` 来自子进程环境变量（Agent 通道内实测准确），但**不能**信任为权威；
 *   · ★ 删除 `none-global` 全局兜底：精确匹配失败时**必须放行**（fail-open），不得把其他会话的
 *     ask 算到本会话头上 —— 这是跨会话误拦的根因（2026-12-09 一天 5 个不同会话被同一 id=5 误拦）。
 *   · 日志记 `ASK_MATCH=none-owner` 留痕；提示文案归属不明时禁止写「本会话」。
 */
function sameSess(a, b) {
  const n = (v) => String(v || '').trim().toLowerCase().replace(/-/g, '');
  const x = n(a); const y = n(b);
  return !!x && !!y && x === y;
}
function judgeAsk(sid, myConv, state, ledgerFile) {
  const ev = loadAskLedger(ledgerFile).events.filter((e) => e && e.id != null);
  if (!ev.length) return null;
  const now = Date.now();
  const regs = new Map(); const consumed = new Set(); const giveup = new Set();
  for (const e of ev) {
    const id = String(e.id);
    if (e.event === 'register') regs.set(id, e);           // 同 id 多次登记 ⇒ 取最后一条
    else if (e.event === 'consumed') consumed.add(id);
    else if (e.event === 'giveup') giveup.add(id);
  }
  const cands = [];
  for (const [id, r] of regs) {
    const t = Number(r.t || 0);
    if (!t || now - t > WAIT_WINDOW_MS) continue;
    if (consumed.has(id) || giveup.has(id)) continue;
    if (r.handoff) continue;
    cands.push(r);
  }
  if (!cands.length) return null;

  // ★ 2026-12-15 bind 接入（方案 B）：bind 来自 PostToolUse 的权威 session_id（§6.2）。
  //   同 id 取最新；**仅当「不早于 register」才生效**（服务启动后 id 会从 1 复用 ⇒ 旧 bind 必须失效）。
  const bmap = new Map();
  for (const b of loadBinds(bindFile)) {
    const k = String(b.id); const prev = bmap.get(k);
    if (!prev || Number(b.t || 0) >= Number(prev.t || 0)) bmap.set(k, b);
  }
  // ★ 保守默认 **register 优先**：bind 与 register 不同源时，bind 优先会把 A 的确认项算到 B
  //   = 重演跨会话误拦；register 优先最坏只是 fail-open。只有实测 bind.conv === stop.sid
  //   （§9 第 8 步）后才允许放开为 bind 优先。
  const owners = cands.map((r) => {
    const b = bmap.get(String(r.id));
    const fresh = !!(b && Number(b.t || 0) >= Number(r.t || 0) - 1000);
    const conflict = !!(fresh && b.conv && r.conv && !sameSess(b.conv, r.conv));
    const useBind = fresh && (!r.conv || sameSess(b.conv, r.conv));
    return { r, owner: useBind ? (b.conv || r.conv) : (r.conv || ''),
             ownerSource: useBind ? 'bind' : 'register', conflict };
  });
  // ★ 严格归属：只认本会话（sid 或 myConv）；归属不明 ⇒ 放行（不写「本会话」，见 §6.4）。
  const mine = owners.filter((x) => x.owner && (sameSess(x.owner, sid) || sameSess(x.owner, myConv)));
  if (!mine.length) {
    log('ASK_MATCH=none-owner', `sid=${String(sid).slice(0, 8)} myConv=${(myConv || '-').slice(0, 8)} cands=${cands.length}`);
    return null;
  }
  const pickX = mine[mine.length - 1];
  const pick = pickX.r;
  const pickTs = Number(pick.t || 0);

  // 模式 D：登记之后派过 waiter 成员（CodeBuddy）或调用过 wait_agent（Codex）⇒ 有消费者
  // ★ 2026-12-15：只查**登记所属会话**（owner 命中的 state 记录）+ 当前会话的派发记录，
  //   不再扫描所有会话 —— 否则「其他会话派过 waiter」会被误当本会话消费者证据（§6.3）。
  // ★ 2026-12-17 Codex：wait_agent 是同步工具，记在 sessions[].waits[]（不混入 dispatched[]），
  //   与 dispatched[] 同为「登记之后的消费者证据」。
  const ownRec = state.sessions[sid] || {};
  const ownDispatched = Array.isArray(ownRec.dispatched) ? ownRec.dispatched : [];
  const ownWaits = Array.isArray(ownRec.waits) ? ownRec.waits : [];
  const owned = Object.keys(state.sessions)
    .filter((k) => sameSess(k, pickX.owner) || sameSess(k, sid) || sameSess(k, myConv))
    .map((k) => state.sessions[k]);
  const consumers = ([]).concat(
    ownDispatched,
    ownWaits,
    owned.reduce((acc, r) => acc.concat(
      Array.isArray(r && r.dispatched) ? r.dispatched : [],
      Array.isArray(r && r.waits) ? r.waits : [],
    ), []),
  )
    .filter((d) => d && Number(d.ts || 0) >= pickTs);
  if (consumers.length) return null;

  // 每个 id 只拦一次（不因新登记重置 ⇒ 防「拦→重跑 ask→再拦」livelock）
  // ★ 键归一（去横线+小写）避免同会话两个键导致重复拦；写回用归一键，读时双读旧键一版。
  const norm = (v) => String(v || '').trim().toLowerCase().replace(/-/g, '');
  const key = norm(myConv || sid);
  const rawKey = myConv || sid;
  const guardedFor = (state.askGuarded
    && (state.askGuarded[key] || state.askGuarded[rawKey])) || '';
  if (guardedFor === String(pick.id)) return null;

  const how = pickX.ownerSource === 'bind' ? 'bind'
    : (sameSess(pick.conv, sid) ? 'sid' : 'conv');
  return { id: String(pick.id), kind: String(pick.kind || ''), ts: pickTs, how, key,
           owner: pickX.owner || '', ownerSource: pickX.ownerSource, conflict: pickX.conflict };
}

/** 返回 { code, stderr } —— 纯函数，供 --selftest 直接调用 */
function handleDispatch(inp, file) {
  const d = extractDispatch(inp);
  const w = d ? null : extractWait(inp);
  if (!d && !w) return { code: 0, stderr: '' };
  const sid = String(inp.session_id || 'unknown');
  const state = loadState(file);
  const rec = state.sessions[sid] || { dispatched: [], guarded: false };
  if (w) {
    // Codex：wait_agent 是同步等待工具 —— 只记消费者证据，不动派发台账/看守位。
    if (!Array.isArray(rec.waits)) rec.waits = [];
    rec.waits.push({ ts: Date.now(), convId: w.convId || '' });
    if (rec.waits.length > MAX_DISPATCH_PER_SESSION) {
      rec.waits = rec.waits.slice(-MAX_DISPATCH_PER_SESSION);
    }
    state.sessions[sid] = rec;
    saveState(state, file);
    log('WAIT', `${sid.slice(0, 8)} conv=${(w.convId || '-').slice(0, 8)} keys=[${Object.keys(inp).join(',')}]`);
    return { code: 0, stderr: '' };
  }
  rec.dispatched.push({ name: d.name, subagent: d.subagent, ts: Date.now(), convId: d.convId || '' });
  if (rec.dispatched.length > MAX_DISPATCH_PER_SESSION) {
    rec.dispatched = rec.dispatched.slice(-MAX_DISPATCH_PER_SESSION);
  }
  rec.guarded = false;                       // 新派发 = 新批次，重置看守位
  state.sessions[sid] = rec;
  // ★ 顶层"最近派发"= 跨事件关联键（2026-10-27 实测：Stop 与 PreToolUse 的 session_id
  //   **不是同一个值**，PreToolUse 报 09a2de36…、Stop 报 deeb25a4… ⇒ 仅按 session 精确匹配
  //   会"记账成功但永不拦截"的静默失效）。session 精确匹配优先，未命中退回本字段。
  state.lastDispatch = { name: d.name, ts: Date.now(), sessionId: sid, convId: d.convId || '' };
  state.globalGuarded = false;
  saveState(state, file);
  log('DISPATCH', `${sid.slice(0, 8)} conv=${(d.convId || '-').slice(0, 8)} member=${d.name} keys=[${Object.keys(inp).join(',')}]`);
  return { code: 0, stderr: '' };
}

function handleStop(inp, file, ledger) {
  const askFile = ledger || askLedger;
  if (inp.__parseError) {
    log('STOP_SKIP', 'stdin 不可解析（fail-open）: ' + inp.__parseError);
    return { code: 0, stderr: '' };
  }
  const sid = String(inp.session_id || '');
  if (!sid) { log('STOP_SKIP', '无 session_id（fail-open）'); return { code: 0, stderr: '' }; }

  // ★ 取证位（2026-10-27）：Stop 是**项目级全局** hook，team 成员会话同样会触发。
  //   必须能事后回答"某一跳 Stop 来自主 Agent 还是成员会话"——否则成员被误拦会被误读成
  //   平台故障（成员侧表现为收到「继续未完成任务」续跑，与平台 max_turns 续跑同形）。
  //   判据候选 = `agent_type`（主 Agent = craft，见日志 [BaseAgent:craft]）；先留痕再定黑名单。
  log('STOP_ENTER', `${sid.slice(0, 8)} conv=${(extractConvId(inp) || '-').slice(0, 8)} agent=${inp.agent_type || '-'} active=${inp.stop_hook_active === true} loop=${inp.loop_count ?? '-'}`);

  // 防死循环①：平台"续跑后再次结束"标记 ⇒ 直接放行
  if (inp.stop_hook_active === true) {
    log('STOP_SKIP', `${sid.slice(0, 8)} stop_hook_active=true loop=${inp.loop_count ?? '?'}`);
    return { code: 0, stderr: '' };
  }

  // ★ 成员会话排除（2026-10-27 实测事故修复）：成员结束回合同样触发本 hook，被拦后会被
  //   平台以「继续未完成任务」续跑 ⇒ 空转 + 消耗其 max_turns。只对 lead（主 Agent）生效。
  if (isTeamMemberSessionIn(join(IDE_ROOT, 'teams'), sid)) {
    log('STOP_SKIP', `${sid.slice(0, 8)} 成员会话（非 lead）⇒ 放行`);
    return { code: 0, stderr: '' };
  }

  const state = loadState(file);
  let rec = state.sessions[sid];
  const myConv = extractConvId(inp);

  // ★ TOOL-QQWAIT-2（2026-10-28）：**先判 ask，再判派发**。
  //   顺序不可调换：第 6 例空转的形状正是「没派过任何成员」⇒ 旧代码在下面 `!matchedBy` 处
  //   直接 `STOP_SKIP 无本会话派发台账 ⇒ 放行`，ask 判据永远没有机会执行。
  try {
    const hit = judgeAsk(sid, myConv, state, askFile);
    if (hit) {
      const t = new Date(hit.ts);
      const hhmm = isNaN(t) ? '?' : `${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}`;
      const msg = [
        `[team-wait-guard] 本会话登记过 QQ 确认项 #${hit.id}（${hhmm}${hit.kind ? '，kind=' + hit.kind : ''}），但**没有任何消费者证据** —— 拒绝结束本回合。`,
        '判据（四条同时成立才拦）：台账里该 #N 未 consumed（没有进程读到答复）、未 giveup（6 片未用尽）、非 --handoff、登记后也没派过 waiter。',
        '结束前必须三选一：',
        '  (A) 不要结束回合 —— 登记本身就是等待（默认 300s/片，本项尚未等到答复）；',
        '  (B) 立刻派 waiter 成员（模式 D）—— 用户 QQ 回复后经 send_message 唤醒本会话；',
        '  (C) 登记时带 --handoff（模式 B），交 headless 接管。',
        '说明：不得只写「等它回报」；同一个 #N 只拦一次，不会死循环。',
      ].join('\n');
      state.askGuarded = state.askGuarded || {};
      state.askGuarded[hit.key] = hit.id;
      saveState(state, file);
      log('ASK_BLOCK', `${sid.slice(0, 8)} conv=${(myConv || '-').slice(0, 8)} id=${hit.id} match=${hit.how} owner=${(hit.owner || '-').slice(0, 8)} ownerSource=${hit.ownerSource || 'register'} conflict=${hit.conflict ? 1 : 0}`);
      return { code: 2, stderr: msg };
    }
  } catch (e) { log('ASK_JUDGE_ERR', String((e && e.message) || e)); }

  let matchedBy = (rec && Array.isArray(rec.dispatched) && rec.dispatched.length) ? 'session' : '';

  // ② convId 精确匹配（session_id 不同源时的正解，2026-10-27 实测：两者都带 transcript_path）
  if (!matchedBy && myConv) {
    const hit = Object.keys(state.sessions)
      .map((k) => state.sessions[k])
      .find((r) => r && Array.isArray(r.dispatched) && r.dispatched.some((d) => d && d.convId === myConv));
    if (hit) { rec = hit; matchedBy = 'conv'; }
  }

  // ★ 已删除「工作区最近派发（global）」退路（2026-10-27 当日撤回）：它建立在
  //   「Stop 与 PreToolUse 的 session_id 不同源」这一**错误推断**上 —— 实际那个不同值的 Stop
  //   来自**成员会话**（deeb25a4=hook-probe、5a02b407=loop-probe），主会话两侧恒为 lead convId。
  //   保留它只会让成员/其它会话被误拦。现在：无本会话台账 ⇒ 放行并留痕。
  if (!matchedBy) {
    log('STOP_SKIP', `${sid.slice(0, 8)} conv=${(myConv || '-').slice(0, 8)} 无本会话派发台账 ⇒ 放行`);
    return { code: 0, stderr: '' };
  }

  // 防死循环②：每批派发只拦一次（globalGuarded 为单一开关，rec.guarded 兼容旧台账）
  if (state.globalGuarded || rec.guarded) {
    log('STOP_SKIP', `${sid.slice(0, 8)} [${matchedBy}] 同批已拦过一次`);
    return { code: 0, stderr: '' };
  }

  const last = rec.dispatched[rec.dispatched.length - 1];
  const age = Date.now() - Number(last.ts || 0);
  if (!last.ts || age > WAIT_WINDOW_MS) {
    log('STOP_SKIP', `${sid.slice(0, 8)} 派发记录陈旧（${Math.round(age / 60000)}min > ${WAIT_WINDOW_MIN}min）`);
    return { code: 0, stderr: '' };
  }

  rec.guarded = true;
  state.globalGuarded = true;
  if (matchedBy === 'session') state.sessions[sid] = rec;
  saveState(state, file);

  const names = rec.dispatched.map((x) => {
    const t = x.ts ? new Date(x.ts) : null;
    const hhmm = t && !isNaN(t)
      ? `${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}`
      : '?';
    return `${x.name}(${hhmm})`;
  }).join('、');

  const msg = [
    `[team-wait-guard] 本会话 ${Math.round(age / 60000)} 分钟前派发过异步成员：${names}，尚未核对收口 —— 拒绝结束本回合。`,
    '结束前必须二选一：',
    '  (A) 确认已收口：读成员回传 / 查 .codebuddy/temp/team-out/<成员>.md 是否含 TEAM-OUT-COMPLETE / 用 svn diff 核对业务文件；',
    '  (B) 成员仍在跑：不要用文字「等它回报」——改用命令做回合内等待（单条命令分片轮询标记，单片 ≤10 分钟、总上限 30 分钟），',
    '      或明确写出「为何无需等待」的磁盘级证据（文件 LastWriteTime / diff 状态）。',
    '说明：本拦截每批派发只触发一次；下一次结束请求（stop_hook_active=true）自动放行，不会死循环。',
  ].join('\n');
  log('STOP_BLOCK', `${sid.slice(0, 8)} [${matchedBy}] ${names}`);
  return { code: 2, stderr: msg };
}

// ── 自测：纯函数调用，不依赖真实 stdin ──
function selftest() {
  const file = join(TMP_DIR, 'team-wait-guard.selftest.json');
  const lf = join(TMP_DIR, 'qq-ask-ledger.selftest.json');
  askLedger = lf;
  // ★ bind 隔离：照 askLedger 用独立 selftest 文件，绝不读生产 qq-ask-bind.jsonl（否则自测乱红）。
  const bf = join(TMP_DIR, 'qq-ask-bind.selftest.jsonl');
  bindFile = bf;
  try { if (existsSync(file)) writeFileSync(file, '{"sessions":{}}', 'utf-8'); } catch { /* ignore */ }
  const resetAsk = () => { try { writeFileSync(lf, '{"events":[]}', 'utf-8'); } catch { /* ignore */ } };
  const resetBind = () => { try { writeFileSync(bf, '', 'utf-8'); } catch { /* ignore */ } };
  const reset = () => {
    try { writeFileSync(file, '{"sessions":{}}', 'utf-8'); } catch { /* ignore */ }
    resetAsk();
    resetBind();
  };
  const cases = [];
  const T = (name, fn) => { try { const ok = fn(); cases.push([ok, name]); } catch (e) { cases.push([false, name + ' :: ' + e.message]); } };

  const SID = 'selftest-conv';
  const stopIn = (extra = {}) => ({ session_id: SID, hook_event_name: 'Stop', stop_hook_active: false, ...extra });
  const dispatchIn = (name) => ({ session_id: SID, tool_name: 'task', tool_input: { name, subagent_name: 'code-explorer' } });

  T('① 无派发记录 ⇒ 放行', () => { reset(); return handleStop(stopIn(), file).code === 0; });
  T('② 同步子代理（无 name）不记台账', () => { reset(); const r = handleDispatch({ session_id: SID, tool_name: 'task', tool_input: { subagent_name: 'code-explorer' } }, file); return r.code === 0 && !loadState(file).sessions[SID]; });
  T('③ 派发后首次结束 ⇒ 拦截(2) 且 stderr 含成员名', () => { reset(); handleDispatch(dispatchIn('m-page'), file); const r = handleStop(stopIn(), file); return r.code === 2 && r.stderr.includes('m-page'); });
  T('④ 同批第二次结束 ⇒ 放行（每批只拦一次）', () => { const r = handleStop(stopIn(), file); return r.code === 0; });
  T('⑤ stop_hook_active=true ⇒ 恒放行（防死循环）', () => { reset(); handleDispatch(dispatchIn('m-a'), file); return handleStop(stopIn({ stop_hook_active: true, loop_count: 1 }), file).code === 0; });
  T('⑥ 派发记录超窗(>90min) ⇒ 放行', () => {
    reset();
    const st = { sessions: { [SID]: { dispatched: [{ name: 'old', ts: Date.now() - (WAIT_WINDOW_MS + 60000) }], guarded: false } } };
    writeFileSync(file, JSON.stringify(st), 'utf-8');
    return handleStop(stopIn(), file).code === 0;
  });
  T('⑦ 新派发重置看守位 ⇒ 再次拦截', () => {
    reset(); handleDispatch(dispatchIn('m-b'), file); handleStop(stopIn(), file);
    handleDispatch(dispatchIn('m-c'), file);
    return handleStop(stopIn(), file).code === 2;
  });
  T('⑧ stdin 不可解析 ⇒ 放行(fail-open)', () => handleStop({ __parseError: 'boom' }, file).code === 0);
  T('⑨ 台账带 UTF-8 BOM 仍能拦截（防 PS Set-Content 手改导致静默失效）', () => {
    reset();
    handleDispatch(dispatchIn('m-bom'), file);
    writeFileSync(file, '\uFEFF' + readFileSync(file, 'utf-8'), 'utf-8');
    return handleStop(stopIn(), file).code === 2;
  });
  T('⑩ 非本会话且无 convId 匹配 ⇒ 放行（工作区退路已撤回，防误拦成员/他会话）', () => {
    reset();
    handleDispatch(dispatchIn('m-cross'), file);                     // session = selftest-conv
    return handleStop(stopIn({ session_id: 'another-conv-id' }), file).code === 0;
  });
  T('⑪ 成员会话判据：members[].sessionId 命中判真、lead(mainConversationId) 判假', () => {
    const root = join(TMP_DIR, 'selftest-teams');
    const tdir = join(root, 'leadconv', '_auto_leadconv');
    mkdirSync(tdir, { recursive: true });
    writeFileSync(join(tdir, 'config.json'), JSON.stringify({
      name: '_auto_leadconv',
      mainConversationId: 'leadconv',
      members: [{ name: 'm-mem', sessionId: '0123456789abcdef0123456789abcdef' }],
    }), 'utf-8');
    return isTeamMemberSessionIn(root, '0123456789abcdef0123456789abcdef') === true
      && isTeamMemberSessionIn(root, 'leadconv') === false;
  });
  T('⑫ convId 精确匹配：session_id 不同但 transcript 会话目录相同 ⇒ 拦截（优先于工作区退路）', () => {
    reset();
    const CONV = '0123456789abcdef0123456789abcdef';
    const tp = `C:/x/history/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/${CONV}/index.json`;
    handleDispatch({ session_id: 'conv-a', tool_name: 'task', tool_input: { name: 'm-conv' }, transcript_path: tp }, file);
    const r = handleStop({ session_id: 'conv-b', stop_hook_active: false, transcript_path: tp }, file);
    return r.code === 2 && r.stderr.includes('m-conv');
  });

  // ── ★ TOOL-QQWAIT-2（2026-10-28）：ask 判据（登记后必须有消费者）──
  //   事故形状（第 6 例）：只登记 ask + 结束回合，无任何派发 ⇒ 旧判据 `无本会话派发台账 ⇒ 放行`。
  // ★ 2026-12-15 修复后追加：跨会话不得误拦（文档 §7.1 用例 1–8）。
  const writeLedger = (events) => writeFileSync(lf, JSON.stringify({ events: events }), 'utf-8');
  const regEv = (id, extra) => Object.assign({ id: id, conv: SID, t: Date.now(), event: 'register', kind: 'decision', handoff: false }, extra || {});

  T('⑬ ask 登记后无任何消费者 ⇒ 拦截(2)，stderr 含 #id', () => {
    reset(); writeLedger([regEv(41)]);
    const r = handleStop(stopIn(), file);
    return r.code === 2 && r.stderr.indexOf('#41') >= 0;
  });
  T('⑬b 真实 36 位 dashed 会话目录名 + transcript_path ⇒ 归属正确（extractConvId 修复）', () => {
    reset(); writeLedger([regEv(47, { conv: 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee' })]);
    const tp = `C:/x/history/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee.jsonl`;
    const r = handleStop(stopIn({ transcript_path: tp }), file);
    return r.code === 2 && r.stderr.indexOf('#47') >= 0;
  });
  T('⑭ 同一 #N 第二次结束 ⇒ 放行（每 id 只拦一次，防 livelock）', () => handleStop(stopIn(), file).code === 0);
  T('⑮ 有 consumed 事件 ⇒ 放行（默认等待命中后继续干活不得误拦）', () => {
    reset(); writeLedger([regEv(42), { id: 42, t: Date.now(), event: 'consumed', answer: 'choice' }]);
    return handleStop(stopIn(), file).code === 0;
  });
  T('⑯ giveup（6 片用尽）⇒ 放行（§3 协议要求停止等待）', () => {
    reset(); writeLedger([regEv(43), { id: 43, t: Date.now(), event: 'wait-end' }, { id: 43, t: Date.now(), event: 'giveup' }]);
    return handleStop(stopIn(), file).code === 0;
  });
  T('⑰ --handoff（模式 B）⇒ 放行（服务端起 headless 消费）', () => {
    reset(); writeLedger([regEv(44, { handoff: true })]);
    return handleStop(stopIn(), file).code === 0;
  });
  T('⑱ 登记之后派了 waiter ⇒ 不按 ask 判据拦（模式 D）', () => {
    reset(); writeLedger([regEv(45, { t: Date.now() - 5000 })]);   // ★ 回拨 5s：登记与派发同毫秒时也应算「登记之后派过 waiter」
    handleDispatch(dispatchIn('waiter-q'), file);
    const r = handleStop(stopIn(), file);
    return r.stderr.indexOf('#45') < 0;
  });
  T('⑲ ask 台账损坏 ⇒ 放行(fail-open)，不得误拦', () => {
    reset(); writeFileSync(lf, '{broken', 'utf-8');
    return handleStop(stopIn(), file).code === 0;
  });
  T('⑳ 超窗(>90min)的未消费登记 ⇒ 放行', () => {
    reset(); writeLedger([{ id: 46, conv: SID, t: Date.now() - (WAIT_WINDOW_MS + 60000), event: 'register' }]);
    return handleStop(stopIn(), file).code === 0;
  });
  // ── ★ 2026-12-15 跨会话回归（文档 §7.1 用例 1–8 的最小集）──
  T('㉑ 会话 A 有未消费 ask，会话 B Stop ⇒ 放行 ASK_MATCH=none-owner（不得跨会话误拦）', () => {
    reset(); writeLedger([regEv(51, { conv: 'session-A' })]);
    const r = handleStop(stopIn({ session_id: 'session-B' }), file);
    return r.code === 0;
  });
  T('㉒ 会话 A 有未消费 ask，会话 A Stop（专业：仅 sid 命中）⇒ 仍拦截一次', () => {
    reset(); writeLedger([regEv(52, { conv: 'session-A' })]);
    const r1 = handleStop(stopIn({ session_id: 'session-A' }), file);
    return r1.code === 2 && r1.stderr.indexOf('#52') >= 0;
  });
  T('㉓ 无 bind、register.conv 错误（未知会话）⇒ 放行（不得全局兜底）', () => {
    reset(); writeLedger([regEv(53, { conv: 'unknown-session' })]);
    return handleStop(stopIn({ session_id: 'session-C' }), file).code === 0;
  });
  T('㉔ 其他会话派发过 waiter，本会话无 ⇒ 不得视为本会话消费者（仍拦）', () => {
    reset();
    writeLedger([regEv(54, { t: Date.now() - 1000 })]);
    // 其他会话的派发记录
    writeFileSync(file, JSON.stringify({ sessions: { 'other-conv': { dispatched: [{ name: 'm-other', ts: Date.now() }], guarded: false } } }), 'utf-8');
    const r = handleStop(stopIn(), file);
    return r.stderr.indexOf('#54') >= 0;   // 仍应拦（无本会话消费者）
  });
  T('㉕ 本会话登记后派过 waiter ⇒ ask 判据放行（模式 D 不退化；dispatch 守卫按既有行为拦「未核收口」）', () => {
    reset(); writeLedger([regEv(55, { t: Date.now() - 8000 })]);
    handleDispatch(dispatchIn('waiter-same'), file);
    const r = handleStop(stopIn(), file);
    // ask 判据不得产出 #55 拦截；dispatch 守卫拦的是「新派发未核收口」属既有设计
    return r.stderr.indexOf('#55') < 0;
  });
  T('㉖ 台账 32-hex 与 36-dashed 并存时归一匹配成功 ⇒ 拦截（sameSess 生效）', () => {
    reset(); writeLedger([{ id: 56, conv: 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee', t: Date.now(), event: 'register' }]);
    const tp = 'C:/x/history/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/aaaaaaaabbbbccccddddeeeeeeeeeeee';   // 32-hex 目录
    const r = handleStop(stopIn({ transcript_path: tp }), file);
    return r.code === 2 && r.stderr.indexOf('#56') >= 0;
  });
  T('㉗ 无 register/bind 归属且 myConv 为空 ⇒ 放行（fail-open）', () => {
    reset(); writeLedger([regEv(57, { conv: 'some-other-session' })]);
    const r = handleStop(stopIn({ session_id: 'zzz', transcript_path: 'C:/x/y' }), file);
    return r.code === 0;
  });

  // ── ★ 2026-12-15 方案 B：PostToolUse 权威 bind（文档 §7.1 用例 3/4/9–12/14–16/18 + 幂等）──
  const bindEv = (id, conv, extra) => Object.assign({ event: 'bind', id: id, conv: conv, t: Date.now(), ts: new Date().toISOString() }, extra || {});
  const writeBind = (arr) => writeFileSync(bf, arr.map((o) => JSON.stringify(o)).join('\n') + '\n', 'utf-8');
  const bindIn = (extra) => Object.assign({
    tool_name: 'Bash',
    tool_input: { command: 'node tools/qqbot/ask.js --prompt hi' },
    tool_response: '', tool_use_id: '', session_id: SID,
  }, extra || {});

  T('㉘ 用例3：A 登记，bind 归属 B（冲突）⇒ B Stop 不被误归属（register 优先 owner=A，B 放行）', () => {
    reset(); writeLedger([regEv(60, { conv: 'session-A' })]); writeBind([bindEv(60, 'session-B')]);
    return handleStop(stopIn({ session_id: 'session-B' }), file).code === 0;
  });
  T('㉙ 用例4：bind 归属 A 且与 register 一致 ⇒ A Stop 拦截（how=bind）', () => {
    reset(); writeLedger([regEv(61, { conv: SID })]); writeBind([bindEv(61, SID)]);
    const hit = judgeAsk(SID, '', { sessions: {} }, lf);
    return !!hit && hit.how === 'bind' && hit.ownerSource === 'bind';
  });
  T('㉚ 用例9：tool_response 文本含 #id= + #ts= ⇒ 正确 bind 到该 id', () => {
    reset(); writeLedger([regEv(62)]);
    handleBindAsk(bindIn({ tool_response: '已登记 "#' + 62 + '" 并推送 QQ\n#id=62\n#ts=2026-12-15T00:00:00.000Z', tool_use_id: 'tu-9' }), bf);
    return loadBinds(bf).some((b) => String(b.id) === '62' && String(b.toolUseId) === 'tu-9');
  });
  T('㉛ 用例10：--json 输出 {"id":N,...}（无 #id/#ts）⇒ 仍能 bind', () => {
    reset(); writeLedger([regEv(63)]);
    handleBindAsk(bindIn({ tool_response: '{"id":63,"answer":"confirm","allowed":true}', tool_use_id: 'tu-10',
      tool_input: { command: 'node tools/qqbot/ask.js --prompt hi --json' } }), bf);
    return loadBinds(bf).some((b) => String(b.id) === '63');
  });
  T('㉜ 用例11：旧 bind（t 早于 register 超 1s）⇒ 不采用，按 register 归属（本会话仍拦）', () => {
    reset(); writeLedger([regEv(64, { conv: SID })]);
    writeBind([bindEv(64, 'other-session', { t: Date.now() - 10000 })]);
    const r = handleStop(stopIn(), file);
    return r.code === 2 && r.stderr.indexOf('#64') >= 0;
  });
  T('㉝ 用例12：bind 与 register 冲突 ⇒ register 优先（owner=register）+ conflict=1', () => {
    reset(); writeLedger([regEv(65, { conv: 'session-A' })]); writeBind([bindEv(65, 'session-B')]);
    const hit = judgeAsk('session-A', '', { sessions: {} }, lf);
    return !!hit && hit.owner === 'session-A' && hit.ownerSource === 'register' && hit.conflict === true;
  });
  T('㉞ 用例14：tool_response 三形态（string / {stdout} / [{type,text}]）均能 bind', () => {
    reset(); writeLedger([regEv(66), regEv(67), regEv(68)]);
    handleBindAsk(bindIn({ tool_response: '#id=66\n#ts=2026-12-15T00:00:00Z', tool_use_id: 'tu-14a' }), bf);
    handleBindAsk(bindIn({ tool_response: { stdout: '#id=67\n#ts=2026-12-15T00:00:00Z', stderr: '' }, tool_use_id: 'tu-14b' }), bf);
    handleBindAsk(bindIn({ tool_response: [{ type: 'text', text: '#id=68\n#ts=2026-12-15T00:00:00Z' }], tool_use_id: 'tu-14c' }), bf);
    const ids = loadBinds(bf).map((b) => String(b.id));
    return ids.includes('66') && ids.includes('67') && ids.includes('68');
  });
  T('㉟ 用例15：命令不含 ask.js（grep "#id=12"）⇒ 不 bind', () => {
    reset(); writeLedger([regEv(69)]);
    handleBindAsk(bindIn({ tool_input: { command: 'grep "#id=12" docs/x.md' },
      tool_response: '#id=69\n#ts=2026-12-15T00:00:00Z', tool_use_id: 'tu-15' }), bf);
    return loadBinds(bf).length === 0;
  });
  T('㊱ 用例16：命令含 ask.js 但输出无 #ts（非 --json）⇒ 不 bind', () => {
    reset(); writeLedger([regEv(70)]);
    handleBindAsk(bindIn({ tool_response: '#id=70', tool_use_id: 'tu-16' }), bf);
    return loadBinds(bf).length === 0;
  });
  T('㊲ 用例18：bind 文件含坏行/半写行 ⇒ 跳过坏行，其余 bind 仍生效', () => {
    reset(); writeLedger([regEv(71, { conv: SID })]);
    writeFileSync(bf, JSON.stringify(bindEv(71, SID)) + '\n{"event":"bind","id":72', 'utf-8');
    const hit = judgeAsk(SID, '', { sessions: {} }, lf);
    return loadBinds(bf).length === 1 && !!hit && hit.id === '71' && hit.ownerSource === 'bind';
  });
  T('㊳ 幂等：同 tool_use_id 重复触发 ⇒ bind 不重复写', () => {
    reset(); writeLedger([regEv(73)]);
    const in1 = bindIn({ tool_response: '#id=73\n#ts=2026-12-15T00:00:00Z', tool_use_id: 'tu-idem' });
    handleBindAsk(in1, bf); handleBindAsk(in1, bf);
    return loadBinds(bf).filter((b) => String(b.id) === '73').length === 1;
  });

  // ── ★ 2026-12-17 Codex 宿主适配回归（㊴~㊷）──
  T('㊴ Codex：collaborationspawn_agent + task_name 登记成员名', () => {
    reset();
    const r = handleDispatch({ session_id: SID, tool_name: 'collaborationspawn_agent',
      tool_input: { fork_turns: 'all', message: 'x', task_name: 'math_check' } }, file);
    const rec = loadState(file).sessions[SID] || {};
    const arr = Array.isArray(rec.dispatched) ? rec.dispatched : [];
    return r.code === 0 && arr.length === 1 && arr[0].name === 'math_check';
  });
  T('㊵ Codex：collaborationwait_agent 作为消费者证据 ⇒ Stop 放行（wait-only）', () => {
    reset();
    writeLedger([regEv(80, { conv: '' })]);
    writeBind([bindEv(80, SID)]);
    const rw = handleDispatch({ session_id: SID, tool_name: 'collaborationwait_agent', tool_input: { timeout_ms: 1000 } }, file);
    const rec = loadState(file).sessions[SID] || {};
    const rs = handleStop(stopIn(), file);
    return rw.code === 0 && Array.isArray(rec.waits) && rec.waits.length === 1
      && Array.isArray(rec.dispatched) && rec.dispatched.length === 0 && rs.code === 0;
  });
  T('㊶ Codex：他会话的 wait_agent 不算本会话消费者证据（仍拦）', () => {
    reset();
    writeLedger([regEv(81, { conv: SID })]);
    handleDispatch({ session_id: 'other-conv', tool_name: 'collaborationwait_agent', tool_input: { timeout_ms: 1000 } }, file);
    const r = handleStop(stopIn(), file);
    return r.code === 2 && r.stderr.indexOf('#81') >= 0;
  });
  T('㊷ Codex：PostToolUse 字符串 tool_response 仍可 bind（ask.js 回归）', () => {
    reset();
    writeLedger([regEv(82, { conv: '' })]);
    handleBindAsk({
      tool_name: 'Bash',
      tool_input: { command: 'node tools/qqbot/ask.js --prompt hi' },
      tool_response: '已登记 "#' + 82 + '" 并推送 QQ\n#id=82\n#ts=2026-12-17T00:00:00.000Z',
      tool_use_id: 'tu-codex-str', session_id: SID,
    }, bf);
    const b = loadBinds(bf);
    return b.length === 1 && String(b[0].id) === '82' && String(b[0].conv) === SID;
  });

  const pass = cases.filter(([ok]) => ok).length;
  for (const [ok, name] of cases) process.stdout.write(`${ok ? '✅' : '❌'} ${name}\n`);
  process.stdout.write(`\nteam-wait-guard selftest: ${pass}/${cases.length}\n`);
  return pass === cases.length ? 0 : 1;
}

// ── 入口 ──
const argv = process.argv.slice(2);
if (argv.includes('--selftest')) {
  process.exit(selftest());
}
if (argv.includes('--status')) {
  const st = loadState(STATE_FILE);
  process.stdout.write(JSON.stringify(st, null, 1) + '\n');
  process.exit(0);
}
if (argv.includes('--dispatch')) {
  const inp = await readStdin();
  let r;
  try { r = handleDispatch(inp, STATE_FILE); } catch (e) { log('DISPATCH_ERR', String((e && e.message) || e)); r = { code: 0, stderr: '' }; }
  if (r.stderr) process.stderr.write(r.stderr);
  process.exit(r.code);
}
if (argv.includes('--bind-ask')) {
  // PostToolUse 权威 bind：永远 exit 0、不写 stdout；任何异常都吞掉只记日志（fail-open）。
  const inp = await readStdin();
  try { handleBindAsk(inp, bindFile); } catch (e) { log('BIND_ASK_ERR', String((e && e.message) || e)); }
  process.exit(0);
}
if (argv.includes('--stop-guard')) {
  const inp = await readStdin();
  let r;
  try { r = handleStop(inp, STATE_FILE); } catch (e) { log('STOP_ERR', String((e && e.message) || e)); r = { code: 0, stderr: '' }; }
  if (r.stderr) process.stderr.write(r.stderr);
  process.exit(r.code);
}
process.stdout.write('team-wait-guard: 用法 --dispatch | --stop-guard | --bind-ask | --status | --selftest\n');
process.exit(0);
