#!/usr/bin/env node
'use strict';
/**
 * open-bypass.js —— 门禁逃生口「开闸执行器」。
 *
 * 设计目标：把「用户手动敲 Set-Content」换成「Agent 请求 → QQ 提示 → 用户确认 → 自动开闸」，
 *          同时**不放松** GAP-4「Agent 不得自建逃生口」——
 *          本脚本只在「服务进程 + 用户已确认」的上下文中才会真正落标记。
 *
 * 三重护栏（缺一即拒）：
 *   ① 环境令牌：必须存在 QQ_CONFIRM_ID —— 只有 tools/qqbot 服务执行「用户已确认的待确认项」时注入
 *      （qqbot-service.js execEnv → execDecoded；Agent 自己的 Bash 无此变量）。
 *   ② 答复回执：.codebuddy/temp/qq-answers/<id>.json 必须存在、answer=confirm、ts 新鲜（≤3 分钟）、未被用过。
 *   ③ TTL 有界 + 写后自检：2..480 分钟；拒绝空标记（永久）；写完按 hook 同款正则复解析，
 *      解析不到 ttl ⇒ 立即删除标记（防「内容不合规 ⇒ hook 当 forever 处理」的静默永久放行）。
 *
 * 用法（仅服务/用户调用；Agent 直跑会被 ① 拒绝，退出码 2）：
 *   node tools/gate/open-bypass.js --ttl 240      # 开闸 240 分钟
 *   node tools/gate/open-bypass.js --status       # 查看标记状态（只读，免确认）
 *   node tools/gate/open-bypass.js --revoke       # 关闸（收紧动作，免确认）
 *
 * 输出：全部为 ASCII，便于 service.log / 终端回显；退出码 0=成功 2=拒绝/参数错。
 */
const fs = require('fs');
const path = require('path');

const PROJ = path.resolve(__dirname, '..', '..');
const MARKER = path.join(PROJ, '.codebuddy', 'hooks', '.gate-bypass');
const ANSWER_DIR = path.join(PROJ, '.codebuddy', 'temp', 'qq-answers');
const LOG = path.join(PROJ, '.codebuddy', 'temp', 'open-bypass.log');

const MIN_TTL = 2;
const MAX_TTL = 480;
const FRESH_MS = 3 * 60 * 1000;
// 与 engine/gate/gate-check.mjs 的 bypassFileState() 保持同款解析（改一处必须改两处）
const TTL_RE = /ttl\s*(?:minutes?)?\s*[=:]\s*(\d+)/i;
const EXPIRE_RE = /expire\s*[=:]\s*([0-9T:+\-.Zz ]{8,})/i;

function hasFlag(f) { return process.argv.includes(f); }
function pick(f) {
  const i = process.argv.indexOf(f);
  if (i < 0) return null;
  return process.argv[i + 1] == null ? '' : process.argv[i + 1];
}
function logLine(s) {
  try {
    fs.mkdirSync(path.dirname(LOG), { recursive: true });
    fs.appendFileSync(LOG, new Date().toISOString() + ' ' + s + '\n', 'utf8');
  } catch (e) { /* 日志失败不致命 */ }
}
function emitHuman(msg) { try { console.log(msg); } catch (e) { /* ignore */ } }
function emitJson(o) { try { console.log(JSON.stringify(o)); } catch (e) { /* ignore */ } }
function refuse(why, extra) {
  logLine('REFUSE ' + why + ' ' + JSON.stringify(extra || {}));
  emitHuman('REFUSED: ' + why);
  emitJson(Object.assign({ ok: false, action: 'refuse', why: why }, extra || {}));
  process.exit(2);
}

/** 标记文件现状（与 hook bypassFileState 同语义） */
function markerState() {
  if (!fs.existsSync(MARKER)) return { exists: false, active: false };
  let raw = '';
  try { raw = String(fs.readFileSync(MARKER, 'utf8') || '').trim(); } catch (e) { raw = ''; }
  const st = fs.statSync(MARKER);
  const base = { exists: true, content: raw, mtime: st.mtime.toISOString() };
  if (!raw) return Object.assign(base, { mode: 'forever(empty)', active: true, ttlMinutes: null, expiresAt: null });
  const exp = raw.match(EXPIRE_RE);
  const ttl = raw.match(TTL_RE);
  let until = null;
  if (exp) until = Date.parse(String(exp[1]).trim().replace(' ', 'T'));
  else if (ttl) until = st.mtimeMs + Number(ttl[1]) * 60000;
  return Object.assign(base, {
    mode: ttl ? 'ttl' : (exp ? 'expire' : 'unparsed(=forever per hook)'),
    ttlMinutes: ttl ? Number(ttl[1]) : null,
    expiresAt: until ? new Date(until).toISOString() : null,
    active: !(until && Date.now() > until),
    remainingMin: until ? Math.round((until - Date.now()) / 60000) : null,
  });
}

/** 用户确认令牌核验（环境令牌 + 答复回执） */
function verifyConsent() {
  const id = String(process.env.QQ_CONFIRM_ID || '').trim();
  if (!/^\d+$/.test(id)) {
    return { ok: false, why: 'no_confirm_token', hint: 'QQ_CONFIRM_ID missing: only qqbot service may run this after user confirm (direct agent run is refused)' };
  }
  const file = path.join(ANSWER_DIR, id + '.json');
  let rec;
  try { rec = JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, '')); }
  catch (e) { return { ok: false, why: 'answer_file_missing', answerFile: file }; }
  if (String(rec.id) !== id) return { ok: false, why: 'answer_id_mismatch', answerFile: file };
  if (String(rec.answer) !== 'confirm') return { ok: false, why: 'answer_not_confirm', answer: String(rec.answer) };
  const ts = Date.parse(rec.ts || '');
  if (!ts || Date.now() - ts > FRESH_MS) return { ok: false, why: 'answer_stale', ts: rec.ts, freshMs: FRESH_MS };
  if (rec.bypassUsedAt) return { ok: false, why: 'answer_already_used', bypassUsedAt: rec.bypassUsedAt };
  return { ok: true, id: id, file: file, rec: rec };
}
function stampUsed(v) {
  try { v.rec.bypassUsedAt = new Date().toISOString(); fs.writeFileSync(v.file, JSON.stringify(v.rec), 'utf8'); }
  catch (e) { /* 标记失败不致命（仍有新鲜度窗口兜底） */ }
}

// ── 只读：状态 ─────────────────────────────────────────────
if (hasFlag('--status')) {
  const st = markerState();
  emitHuman('marker: ' + MARKER);
  emitHuman(JSON.stringify(st));
  emitJson(Object.assign({ ok: true, action: 'status', marker: MARKER }, st));
  process.exit(0);
}

// ── 收紧：关闸（免确认） ────────────────────────────────────
if (hasFlag('--revoke')) {
  const before = markerState();
  if (before.exists) {
    try { fs.unlinkSync(MARKER); } catch (e) { refuse('revoke_failed', { err: e.message }); }
  }
  const after = markerState();
  logLine('REVOKE removed=' + before.exists);
  emitHuman('marker removed=' + before.exists + ' nowExists=' + after.exists);
  emitJson({ ok: true, action: 'revoke', removed: before.exists, content: before.exists ? before.content : null });
  process.exit(0);
}

// ── 开闸 ──────────────────────────────────────────────────
const ttlRaw = pick('--ttl');
const ttl = Number(ttlRaw);
if (!Number.isInteger(ttl) || ttl < MIN_TTL || ttl > MAX_TTL) {
  refuse('bad_ttl', { ttlRaw: ttlRaw, min: MIN_TTL, max: MAX_TTL, hint: '--ttl required, integer ' + MIN_TTL + '..' + MAX_TTL + ' minutes' });
}
const v = verifyConsent();
if (!v.ok) {
  refuse(v.why, { hint: v.hint, answer: v.answer, ts: v.ts, answerFile: v.answerFile });
}

const before = markerState();
const content = 'ttlMinutes=' + ttl;
const tmp = MARKER + '.tmp-open';
try {
  fs.mkdirSync(path.dirname(MARKER), { recursive: true });
  fs.writeFileSync(tmp, content, 'utf8');
  fs.renameSync(tmp, MARKER);          // 原子替换 + 刷新 mtime（TTL 起点）
} catch (e) {
  try { if (fs.existsSync(tmp)) fs.unlinkSync(tmp); } catch (e2) { /* ignore */ }
  refuse('write_failed', { err: e.message });
}

const st = markerState();
if (!(st.active && st.mode === 'ttl' && st.ttlMinutes === ttl)) {
  try { fs.unlinkSync(MARKER); } catch (e) { /* ignore */ }
  refuse('postcheck_failed', { state: st, note: 'marker removed to avoid permanent bypass' });
}
stampUsed(v);
logLine('OPEN ttl=' + ttl + ' confirmId=' + v.id + ' until=' + st.expiresAt + ' prev=' + (before.exists ? before.content : '(none)'));
emitHuman('bypass OPEN ttl=' + ttl + 'min until=' + st.expiresAt + ' confirm#' + v.id);
emitJson({
  ok: true, action: 'open', confirmId: Number(v.id), ttlMinutes: ttl,
  marker: MARKER, content: content, expiresAt: st.expiresAt,
  previous: before.exists ? before.content : null,
});
process.exit(0);
