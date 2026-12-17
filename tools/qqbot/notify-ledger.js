'use strict';
// notify-ledger.js —— 推送台账读写层（REQ-009b / T1-1）：append-only JSONL，字段序固定
// ts,kind,session,what,via,status,errcode,message_id,ref,phase,verified,verified_at,created_at,latency_ms,
// accepted_at,timeout_ms,submit_latency_ms,reply_latency_ms,delivery_source；绝不抛出；归档只读。
const fs = require('fs');
const path = require('path');

const DIR = path.join(__dirname, 'runtime');
const FILE = path.join(DIR, 'notify-log.jsonl');
const ARCHIVE_DIR = path.join(DIR, 'archive');
const MAX_BYTES = 1024 * 1024;
const PHASE_RANK = { verify: 3, terminal: 2, enqueue: 1 };   // 未知/缺失按 enqueue(1)

function makeRef() { return 'r-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 6); }
function s(v) { return v == null ? '' : String(v); }

function append(rec) {
  try {
    const f = rec || {};
    const out = {                       // 键序即落盘顺序
      ts: f.ts ? String(f.ts) : new Date().toISOString(),
      kind: s(f.kind),
      session: s(f.session),
      what: s(f.what).slice(0, 120),
      via: s(f.via),
      status: f.status == null || f.status === '' ? 'unknown' : String(f.status),
      errcode: f.errcode === undefined ? null : f.errcode,
      message_id: f.message_id === undefined ? null : f.message_id,
      ref: f.ref === undefined || f.ref === '' ? null : String(f.ref),
      phase: f.phase == null || f.phase === '' ? 'enqueue' : String(f.phase),
      verified: f.verified === true,
      verified_at: f.verified_at === undefined ? null : f.verified_at,
      created_at: f.created_at === undefined ? null : f.created_at,
      latency_ms: f.latency_ms === undefined ? null : f.latency_ms,
      // ★ REQ-033：三段口径字段（旧消费方只取已有关键，追加不影响）
      accepted_at: f.accepted_at === undefined ? null : f.accepted_at,
      timeout_ms: f.timeout_ms === undefined ? null : f.timeout_ms,
      submit_latency_ms: f.submit_latency_ms === undefined ? null : f.submit_latency_ms,
      reply_latency_ms: f.reply_latency_ms === undefined ? null : f.reply_latency_ms,
      delivery_source: f.delivery_source === undefined ? null : f.delivery_source,
    };
    fs.mkdirSync(DIR, { recursive: true });
    try { if (fs.statSync(FILE).size > MAX_BYTES) console.error('[WARN] notify-log.jsonl > 1MB (archive pending)'); } catch (e) {}
    fs.appendFileSync(FILE, JSON.stringify(out) + '\n', 'utf8');
    return { ok: true };
  } catch (e) {
    const msg = e && e.message ? e.message : String(e);
    try { console.error('[WARN] notify-ledger append failed: ' + msg); } catch (e2) {}
    return { ok: false, error: msg };
  }
}

function listArchiveFiles() {
  const out = [];
  const walk = (d) => {
    let ents;
    try { ents = fs.readdirSync(d, { withFileTypes: true }); } catch (e) { return; }
    for (const ent of ents) {
      const fp = path.join(d, ent.name);
      if (ent.isDirectory()) walk(fp);
      else if (/notify-log.*\.jsonl$/.test(ent.name)) out.push(fp);
    }
  };
  walk(ARCHIVE_DIR);
  out.sort();
  return out;
}

function parseFile(fp) {
  const rows = []; let bad = 0; let txt;
  try { txt = fs.readFileSync(fp, 'utf8'); } catch (e) { return { rows, bad }; }
  for (const line of txt.split(/\r?\n/)) {
    const t = line.trim();
    if (!t) continue;
    try {
      const o = JSON.parse(t);
      if (o && typeof o === 'object' && !Array.isArray(o)) rows.push(o); else bad++;
    } catch (e) { bad++; }
  }
  return { rows, bad };
}

function readAll(opts) {
  const o = opts || {};
  const a = parseFile(FILE);
  let rows = a.rows, bad = a.bad;
  if (o.includeArchive) {
    for (const fp of listArchiveFiles()) { const r = parseFile(fp); rows = rows.concat(r.rows); bad += r.bad; }
  }
  return { rows, bad };            // rows 保留原始对象，bad = 坏行计数
}

// 按 ref 归并（无 ref ⇒ '__noref:<下标>' 各自独立）；verify>terminal>enqueue，同 phase 取 ts 最大；旧行补 status/phase。
function resolveLedger(rows) {
  const list = Array.isArray(rows) ? rows : [];
  const picked = new Map();
  for (let i = 0; i < list.length; i++) {
    const raw = list[i] || {};
    const hasRef = raw.ref != null && String(raw.ref) !== '';
    const key = hasRef ? String(raw.ref) : '__noref:' + i;
    const status = raw.status == null || raw.status === '' ? 'unknown' : String(raw.status);
    const phase = raw.phase == null || raw.phase === '' ? 'enqueue' : String(raw.phase);
    if (phase === 'answer') continue;
    const row = Object.assign({}, raw, { status: status, phase: phase });
    const rank = PHASE_RANK[phase] || 1;
    const prev = picked.get(key);
    if (!prev || rank > prev.rank || (rank === prev.rank && String(row.ts || '') > String(prev.row.ts || ''))) {
      picked.set(key, { ref: hasRef ? String(raw.ref) : null, status: status, verified: raw.verified === true, row: row, rank: rank });
    }
  }
  const out = new Map();
  picked.forEach((v, k) => { out.set(k, { ref: v.ref, status: v.status, verified: v.verified, row: v.row }); });
  return out;
}

// 回填投递校验（phase=verify 恒压下）
function appendVerify(o) {
  const f = o || {};
  return append({
    kind: f.kind, session: f.session, what: f.what, via: '',
    status: f.result === 'delivered' ? 'delivered' : 'failed',
    errcode: f.errcode, message_id: f.message_id, ref: f.ref,
    phase: 'verify', verified: true, verified_at: new Date().toISOString(),
  });
}

module.exports = { makeRef, append, readAll, resolveLedger, appendVerify };
