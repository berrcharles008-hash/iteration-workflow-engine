#!/usr/bin/env node
/**
 * log-archive.js —— qqbot 日志归档 / 过期清理（CommonJS，模块 + CLI 双用）
 * 只增删 <root>/runtime/archive/** 与 <active>.tmp，绝不删除活跃文件。
 */
'use strict';
const fs = require('fs');
const { join, resolve, basename, extname, relative, isAbsolute, sep } = require('path');

const ROOT_DEFAULT = __dirname, ARCHIVE_REL = join('runtime', 'archive'), DAY_MS = 86400000;
const LOG_FILES = ['service.log', 'watchdog.log', 'gate-confirmations.log'];
const JSONL_FILES = ['inbox.jsonl', 'notify-log.jsonl'];
const RETENTION_DEFAULT = 90, MAX_LOG_BYTES_DEFAULT = 1048576;
const USAGE = '用法: node log-archive.js [--root <dir>] [--retention <days>] [--max-log-bytes <n>] [--dry-run] [--json]\n'
  + '  --root <dir>        qqbot 根目录（默认脚本目录）\n  --retention <days>  归档保留天数（默认 90）\n'
  + '  --max-log-bytes <n> .log 轮转阈值（默认 1048576）\n  --dry-run           只出计划不落盘\n  --json              输出合并 JSON';

const pad2 = (n) => (n < 10 ? '0' : '') + n;
const toDate = (v) => { const d = v instanceof Date ? v : new Date(v == null ? Date.now() : v); return isNaN(d.getTime()) ? null : d; };
const resolveRoot = (root) => resolve(root ? String(root) : ROOT_DEFAULT);
const archiveDirOf = (root) => join(resolveRoot(root), ARCHIVE_REL);
const ymOf = (d) => String(d.getFullYear()) + pad2(d.getMonth() + 1);
const stampOf = (d) => ymOf(d) + pad2(d.getDate()) + pad2(d.getHours()) + pad2(d.getMinutes()) + pad2(d.getSeconds());
const monthIdxOf = (d) => d.getFullYear() * 12 + d.getMonth();
const ymOfIdx = (i) => String(Math.floor(i / 12)) + pad2((i % 12) + 1);
const statSafe = (p) => { try { return fs.statSync(p); } catch (e) { return null; } };
const isUnder = (base, p) => { const rel = relative(base, p); return !!rel && rel !== '..' && !rel.startsWith('..' + sep) && !isAbsolute(rel); };
const toInt = (v, dflt, min) => { const n = Number(v); return isFinite(n) && Math.floor(n) === n && n >= min ? n : dflt; };
const splitLines = (t) => { const s = String(t || ''); if (!s) return []; const a = s.split(/\r?\n/); if (a[a.length - 1] === '') a.pop(); return a; };
const locate = (root, name) => { const a = join(root, name); return fs.existsSync(a) ? a : join(root, 'runtime', name); };
function uniquePath(dir, name, taken) {
  const ext = extname(name), stem = ext ? name.slice(0, -ext.length) : name;
  let i = 0, abs = join(dir, name);
  while (fs.existsSync(abs) || (taken && taken.has(abs))) { i += 1; abs = join(dir, stem + '-' + i + ext); }
  if (taken) taken.add(abs);
  return abs;
}

function rotateIfNeeded(file, o) {
  o = o || {};
  const root = resolveRoot(o.root), now = toDate(o.now) || new Date();
  const maxBytes = toInt(o.maxLogBytes, MAX_LOG_BYTES_DEFAULT, 0);
  const src = isAbsolute(String(file)) ? String(file) : join(root, String(file));
  const st = statSafe(src);
  if (!st || !st.isFile() || st.size <= maxBytes) return { rotated: false };
  const dir = join(archiveDirOf(root), ymOf(now)), base = basename(src), ext = extname(base);
  const stem = ext ? base.slice(0, -ext.length) : base;
  const to = uniquePath(dir, stem + '-' + stampOf(now) + ext, o.taken);
  const rec = { rotated: true, file: src, to: to, bytes: st.size };
  if (o.dryRun) return Object.assign({ dryRun: true }, rec);
  try { fs.mkdirSync(dir, { recursive: true }); fs.renameSync(src, to); return rec; }
  catch (e) { return { rotated: false, error: e.message }; }
}

function rewriteActive(file, keep, baseStat, onCommit) {
  const tmp = file + '.tmp';
  try { fs.writeFileSync(tmp, keep.length ? keep.join('\n') + '\n' : '', 'utf8'); }
  catch (e) { try { fs.unlinkSync(tmp); } catch (e2) { /* ignore */ } return { error: e.message }; }
  const cur = statSafe(file);
  if (!cur || cur.size !== baseStat.size || cur.mtimeMs !== baseStat.mtimeMs) {
    try { fs.unlinkSync(tmp); } catch (e) { /* ignore */ }
    return { aborted: true };
  }
  try {
    if (typeof onCommit === 'function') onCommit();
    fs.renameSync(tmp, file);
    return { ok: true };
  } catch (e) {
    try { fs.unlinkSync(tmp); } catch (e2) { /* ignore */ }
    return { error: e.message };
  }
}
function appendArchive(root, ym, name, lines) {
  if (!lines.length) return null;
  const base = archiveDirOf(root), dir = join(base, ym), to = join(dir, name);
  if (!isUnder(base, to)) throw new Error('archive path escaped: ' + to);
  fs.mkdirSync(dir, { recursive: true });
  fs.appendFileSync(to, lines.join('\n') + '\n', 'utf8');
  return to;
}

function groupNotifyLines(lines, curMonth, res, file) {
  const keys = [], groups = new Map();
  const blank = (k, line) => groups.set(k, { lines: [line], month: null, verify: false, bestRank: 0, bestStatus: null, bestTs: '' });
  lines.forEach((line, i) => {
    if (!line.trim()) { const k = '__blank:' + i; keys.push(k); blank(k, line); return; }
    let rec = null;
    try { rec = JSON.parse(line); } catch (e) { res.errors.push({ file: file, op: 'parse', error: 'line ' + (i + 1) + ': ' + e.message }); }
    if (!rec || typeof rec !== 'object') { const k = '__bad:' + i; keys.push(k); blank(k, line); return; }
    const ref = rec.ref == null ? '' : String(rec.ref), k = ref ? 'ref:' + ref : '__line:' + i;
    keys.push(k);
    let g = groups.get(k);
    if (!g) { g = { lines: [], month: null, verify: false, bestRank: 0, bestStatus: null, bestTs: '' }; groups.set(k, g); }
    g.lines.push(line);
    const d = toDate(rec.ts);
    if (d) { const mi = monthIdxOf(d); if (g.month === null || mi > g.month) g.month = mi; }
    // 组内取「最高 phase」的状态（verify>terminal>enqueue），同 phase 取 ts 最新 —— 与读侧 resolveLedger 同口径
    const rank = rec.phase === 'verify' ? 3 : (rec.phase === 'terminal' ? 2 : 1);
    const status = rec.status == null || rec.status === '' ? 'unknown' : String(rec.status);
    g.verify = g.verify || rec.phase === 'verify';
    if (rank > g.bestRank || (rank === g.bestRank && String(rec.ts || '') >= String(g.bestTs || ''))) {
      g.bestRank = rank; g.bestStatus = status; g.bestTs = rec.ts;
    }
  });
  const verdict = new Map();
  groups.forEach((g, k) => {
    // 待核 = 无 verify 且组内最高 phase 仍是 unknown（旧行无 status 亦归 unknown）；空白/坏行组不算待核
    const pending = g.bestRank > 0 && !g.verify && (g.bestStatus === 'unknown' || g.bestStatus == null);
    if (pending) res.keptPending += g.lines.length;
    verdict.set(k, g.month !== null && g.month < curMonth && !pending ? g.month : -1);
  });
  const keep = [], buckets = new Map();
  lines.forEach((line, i) => {
    const mi = verdict.get(keys[i]);
    if (mi === -1) { keep.push(line); return; }
    const ym = ymOfIdx(mi);
    if (!buckets.has(ym)) buckets.set(ym, []);
    buckets.get(ym).push(line);
  });
  return { keep: keep, buckets: buckets };
}
function collectInboxLines(lines, curMonth) {
  const keep = [], buckets = new Map();
  lines.forEach((line) => {
    let rec = null;
    if (line.trim()) { try { rec = JSON.parse(line); } catch (e) { rec = null; } }
    const d = rec && typeof rec === 'object' ? toDate(rec.ts) : null;
    if (!d || monthIdxOf(d) >= curMonth) { keep.push(line); return; }
    const ym = ymOf(d);
    if (!buckets.has(ym)) buckets.set(ym, []);
    buckets.get(ym).push(line);
  });
  return { keep: keep, buckets: buckets };
}
function archiveJsonlFile(o) {
  const file = o.file, name = basename(file), st = statSafe(file);
  if (!st || !st.isFile()) return;
  let text = '';
  try { text = fs.readFileSync(file, 'utf8'); } catch (e) { o.res.errors.push({ file: file, op: 'read', error: e.message }); return; }
  const lines = splitLines(text);
  const out = o.mode === 'notify' ? groupNotifyLines(lines, o.curMonth, o.res, file) : collectInboxLines(lines, o.curMonth);
  if (!out.buckets.size) return;
  const plan = [];
  out.buckets.forEach((ls, ym) => plan.push({ ym: ym, lines: ls, to: join(archiveDirOf(o.root), ym, name) }));
  if (o.dryRun) { plan.forEach((p) => o.res.archived.push({ file: file, to: p.to, lines: p.lines.length, dryRun: true })); return; }
  const r = rewriteActive(file, out.keep, st, () => { plan.forEach((p) => { const t = appendArchive(o.root, p.ym, name, p.lines); if (t) p.to = t; }); });
  if (r.aborted) { o.res.aborted.push({ file: file, reason: 'changed-during-archive' }); return; }
  if (r.error) { o.res.errors.push({ file: file, op: 'rewrite', error: r.error }); return; }
  plan.forEach((p) => o.res.archived.push({ file: file, to: p.to, lines: p.lines.length }));
}

function monthlyArchive(opts) {
  const o = opts || {}, root = resolveRoot(o.root), now = toDate(o.now) || new Date();
  const dryRun = !!o.dryRun, maxLogBytes = toInt(o.maxLogBytes, MAX_LOG_BYTES_DEFAULT, 0);
  const curMonth = monthIdxOf(now), taken = new Set();
  const res = { rotated: [], archived: [], keptPending: 0, aborted: [], errors: [] };

  LOG_FILES.forEach((name) => {
    const src = locate(root, name);
    const rr = rotateIfNeeded(src, { root: root, maxLogBytes: maxLogBytes, now: now, dryRun: dryRun, taken: taken });
    if (rr.rotated) { res.rotated.push({ file: rr.file, to: rr.to, bytes: rr.bytes }); return; }
    if (rr.error) { res.errors.push({ file: src, op: 'rotate', error: rr.error }); return; }
    const st = statSafe(src);
    if (!st || !st.isFile() || monthIdxOf(new Date(st.mtime)) >= curMonth) return;
    const dir = join(archiveDirOf(root), ymOf(new Date(st.mtime))), dest = join(dir, basename(src));
    const rec = { file: src, to: dest, bytes: st.size };
    if (dryRun) { res.archived.push(rec); return; }
    try {
      fs.mkdirSync(dir, { recursive: true });
      if (fs.existsSync(dest)) { fs.appendFileSync(dest, fs.readFileSync(src)); fs.unlinkSync(src); }
      else fs.renameSync(src, dest);
      res.archived.push(rec);
    } catch (e) { res.errors.push({ file: src, op: 'archive', error: e.message }); }
  });

  JSONL_FILES.forEach((name) => archiveJsonlFile({
    root: root, file: locate(root, name), mode: name.indexOf('notify-log') === 0 ? 'notify' : 'inbox',
    curMonth: curMonth, dryRun: dryRun, res: res,
  }));
  return res;
}

function purgeExpired(opts) {
  const o = opts || {}, root = resolveRoot(o.root), now = toDate(o.now) || new Date();
  const days = toInt(o.retentionDays, RETENTION_DEFAULT, 0), dryRun = !!o.dryRun;
  const res = { deleted: [], errors: [] }, base = archiveDirOf(root);
  if (!statSafe(base)) return res;
  const cutoff = now.getTime() - days * DAY_MS, dirs = [];
  (function walk(d) {
    let ents = [];
    try { ents = fs.readdirSync(d, { withFileTypes: true }); } catch (e) { res.errors.push({ file: d, op: 'readdir', error: e.message }); return; }
    ents.forEach((ent) => {
      const p = join(d, ent.name);
      if (!isUnder(base, p)) return;
      if (ent.isDirectory()) { dirs.push(p); walk(p); return; }
      if (!ent.isFile()) return;
      const st = statSafe(p);
      if (!st || st.mtimeMs >= cutoff) return;
      try {
        if (!dryRun) fs.unlinkSync(p);
        res.deleted.push({ file: p, mtime: new Date(st.mtime).toISOString() });
      } catch (e) { res.errors.push({ file: p, op: 'unlink', error: e.message }); }
    });
  })(base);
  if (dryRun) return res;
  dirs.sort((a, b) => b.length - a.length).forEach((d) => {
    if (d === base || !isUnder(base, d)) return;
    try { if (fs.readdirSync(d).length === 0) fs.rmdirSync(d); }
    catch (e) { res.errors.push({ file: d, op: 'rmdir', error: e.message }); }
  });
  return res;
}

function parseArgs(argv) {
  const opts = { root: ROOT_DEFAULT, retention: RETENTION_DEFAULT, maxLogBytes: MAX_LOG_BYTES_DEFAULT, dryRun: false };
  let wantJson = false, help = false;
  for (let i = 0; i < argv.length; i += 1) {
    const raw = argv[i];
    let key = raw, inline = null;
    if (key.slice(0, 2) === '--' && key.indexOf('=') > 0) { inline = key.slice(key.indexOf('=') + 1); key = key.slice(0, key.indexOf('=')); }
    const val = () => {
      if (inline !== null) { if (!inline) throw new Error(key + ' 取值不可为空'); return inline; }
      const v = argv[i + 1];
      if (v === undefined || v.slice(0, 2) === '--') throw new Error(key + ' 缺少取值');
      i += 1; return v;
    };
    const num = (min) => { const n = Number(val()); if (!isFinite(n) || Math.floor(n) !== n || n < min) throw new Error(key + ' 需要 >= ' + min + ' 的整数'); return n; };
    if (key === '--root') opts.root = val();
    else if (key === '--retention') opts.retention = num(0);
    else if (key === '--max-log-bytes') opts.maxLogBytes = num(0);
    else if (key === '--dry-run') { if (inline !== null) throw new Error('--dry-run 不接受取值'); opts.dryRun = true; }
    else if (key === '--json') { if (inline !== null) throw new Error('--json 不接受取值'); wantJson = true; }
    else if (key === '--help' || key === '-h') help = true;
    else throw new Error('未知参数: ' + raw);
  }
  return { opts: opts, wantJson: wantJson, help: help };
}

function main(argv) {
  const args = Array.isArray(argv) ? argv : process.argv.slice(2);
  let p;
  try { p = parseArgs(args); }
  catch (e) { console.error('[ERROR] ' + e.message + '\n' + USAGE); process.exitCode = 1; return 1; }
  if (p.help) { console.log(USAGE); process.exitCode = 0; return 0; }
  const now = new Date(), o = p.opts;
  const a = monthlyArchive({ root: o.root, now: now, dryRun: o.dryRun, maxLogBytes: o.maxLogBytes });
  const b = purgeExpired({ root: o.root, retentionDays: o.retention, now: now, dryRun: o.dryRun });
  const out = {
    ok: true, dryRun: o.dryRun, root: resolveRoot(o.root), rotated: a.rotated, archived: a.archived,
    keptPending: a.keptPending, aborted: a.aborted, deleted: b.deleted, errors: a.errors.concat(b.errors),
  };
  if (p.wantJson) console.log(JSON.stringify(out, null, 2));
  else console.log('log-archive' + (o.dryRun ? ' [dry-run]' : '') + ' rotated=' + out.rotated.length + ' archived=' + out.archived.length
    + ' keptPending=' + out.keptPending + ' aborted=' + out.aborted.length + ' deleted=' + out.deleted.length + ' errors=' + out.errors.length);
  process.exitCode = 0;
  return 0;
}

module.exports = { rotateIfNeeded, monthlyArchive, purgeExpired, main };

if (require.main === module) process.exitCode = main(process.argv.slice(2));
