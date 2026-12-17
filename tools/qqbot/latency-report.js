#!/usr/bin/env node
/**
 * latency-report.js —— QQ 确认卡回复时延分布统计（只读）
 *
 * 用法：
 *   node tools/qqbot/latency-report.js [--days N] [--since YYYY-MM-DD] [--until YYYY-MM-DD]
 *                                     [--json] [--dir <tools/qqbot 目录>]
 *
 * 口径（用户裁定 Q-2）：
 *   - 只统计**真实回复**的时延；`timeout`（超时无回复）不计入延迟分布，记 latencyMs=null；
 *   - ★ REQ-033：延迟口径 = 登记→答复（answer−ASK）；`windowConsumed` = 该延迟 ÷ 有效窗口
 *     （分母=`[ASK #N]` 行的 `timeoutMs=`；历史行缺失 ⇒ 记 n/a，不用默认值猜）；
 *   - ★ REQ-033：超时单列 = timeout / total（total = service.log 中已配对结案的 ASK 数）；
 *   - 数据源（缺文件不报错，视为空）：
 *       1) service.log：`YYYY-MM-DD HH:MM:SS [ASK #N] ...` 与 `[ANSWER #N] <reason>`
 *          按 #id 用栈配对最近未配对的 ASK（处理重启后 id 复用）；
 *          `reason === 'timeout'` 记 null，其余 latencyMs = answerTs - askTs (ms)；
 *          记录 date（ASK 日期）与 reason。--since/--until/--days 按 ASK 日期过滤。
 *       2) inbox.jsonl：带数字 `latencyMs` 的行按 `kind` 归入 byKind（REQ-033 起）；
 *          `latencyMs: null` 计入无回复样本。
 *       3) runtime/notify-log.jsonl：`phase === 'answer'` 行，数字 `latency_ms` 按 `kind`
 *          归入 byKind；与 inbox 双写 ⇒ 按 `ref` 去重；`latency_ms: null` 计入无回复样本。
 *   - 仅对非 null 延迟数组计算 n / min / p50 / p90 / max / avg（最近秩法）。
 *   - --days N：以当前日期为基准取最近 N 天（since = today - N 天）；显式 --since 优先。
 */

'use strict';

const fs = require('fs');
const path = require('path');

const DAY_MS = 86400000;

function readText(file) {
  try {
    return fs.readFileSync(file, 'utf8');
  } catch (e) {
    return '';
  }
}

function parseDateOnly(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(s || '').trim());
  if (!m) return null;
  return { y: Number(m[1]), mo: Number(m[2]), d: Number(m[3]) };
}

function formatDate(d) {
  const p = (n) => (n < 10 ? '0' : '') + n;
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate());
}

/** 解析 `YYYY-MM-DD HH:MM:SS`（本地时间）→ epoch ms；失败返回 null */
function parseLocalTs(dateStr, timeStr) {
  const dm = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr);
  const tm = /^(\d{2}):(\d{2}):(\d{2})$/.exec(timeStr);
  if (!dm || !tm) return null;
  const dt = new Date(Number(dm[1]), Number(dm[2]) - 1, Number(dm[3]),
    Number(tm[1]), Number(tm[2]), Number(tm[3]));
  const t = dt.getTime();
  return Number.isFinite(t) ? t : null;
}

/** 统计工具：对非 null 延迟数组计算 n/min/p50/p90/max/avg（最近秩法；decimals 供比率列用） */
function calcStats(arr, decimals) {
  const a = (arr || []).filter((x) => typeof x === 'number' && Number.isFinite(x));
  if (!a.length) {
    return { n: 0, min: null, p50: null, p90: null, max: null, avg: null };
  }
  const s = a.slice().sort((x, y) => x - y);
  const pick = (p) => s[Math.min(s.length - 1, Math.max(0, Math.ceil(p * s.length) - 1))];
  const sum = s.reduce((acc, v) => acc + v, 0);
  const k = Math.pow(10, Number.isFinite(decimals) ? decimals : 1);
  const r = (v) => Math.round(v * k) / k;
  return {
    n: s.length,
    min: r(s[0]),
    p50: r(pick(0.5)),
    p90: r(pick(0.9)),
    max: r(s[s.length - 1]),
    avg: r(sum / s.length)
  };
}

/**
 * 解析 service.log：按 #id 用栈配对 ASK → ANSWER
 * @returns {Array<{id:number, date:string, ts:number, reason:string, latencyMs:number|null}>}
 */
function parseServiceLog(text) {
  const lines = String(text || '').replace(/^\uFEFF/, '').split(/\r?\n/);
  const stacks = new Map(); // id -> [{ts, date}]
  const out = [];
  for (const raw of lines) {
    const line = raw.trim();
    if (!line) continue;
    const head = /^(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2}:\d{2})\s+(.*)$/.exec(line);
    if (!head) continue;
    const date = head[1];
    const ts = parseLocalTs(head[1], head[2]);
    if (ts == null) continue;
    const rest = head[3];

    let m = /\[ASK #(\d+)\]/.exec(rest);
    if (m) {
      const id = Number(m[1]);
      if (!stacks.has(id)) stacks.set(id, []);
      // ★ REQ-033：ASK 行新增 timeoutMs/kind/createdAt（缺省按 0/''）
      const tmo = /timeoutMs=(\d+)/.exec(rest);
      const kd = /kind=([A-Za-z0-9_-]+)/.exec(rest);
      const cr = /createdAt=(\d+)/.exec(rest);
      stacks.get(id).push({
        ts, date,
        askTs: cr ? Number(cr[1]) : ts,
        timeoutMs: tmo ? Number(tmo[1]) : 0,
        kind: kd ? String(kd[1]) : ''
      });
      continue;
    }

    m = /\[ANSWER #(\d+)\]\s*(.*)$/.exec(rest);
    if (m) {
      const id = Number(m[1]);
      const reasonRaw = String(m[2] || '').trim();
      const reason = (reasonRaw.split(/\s+/)[0] || '').trim();
      const st = stacks.get(id);
      if (!st || !st.length) continue;
      const ask = st.pop(); // 最近未配对的 ASK（重启后 id 复用安全）
      const isTimeout = /^timeout$/i.test(reason);
      const latencyMs = isTimeout ? null : (ts - ask.ts);
      out.push({ id, date: ask.date, ts: ask.ts, askTs: ask.askTs,
        timeoutMs: ask.timeoutMs, kind: ask.kind, reason, latencyMs });
    }
  }
  return out;
}

function eachJsonl(file, fn) {
  const text = readText(file);
  if (!text) return;
  for (const raw of text.replace(/^\uFEFF/, '').split(/\r?\n/)) {
    const line = raw.trim();
    if (!line) continue;
    let obj;
    try { obj = JSON.parse(line); } catch (e) { continue; }
    if (obj && typeof obj === 'object') fn(obj);
  }
}

/** 过滤范围（按 YYYY-MM-DD 字符串比较；since/until 可空） */
function inRange(date, since, until) {
  if (since && date < since) return false;
  if (until && date > until) return false;
  return true;
}

function collect(opts) {
  const o = opts || {};
  const dir = o.dir || __dirname;

  // 1) service.log（按 ASK 日期过滤）—— 总体/按日/窗口消耗率的唯一配对源
  const pairs = parseServiceLog(readText(path.join(dir, 'service.log')))
    .filter((r) => inRange(r.date, o.since, o.until));

  const dayNums = {};          // date -> number[]
  const dayWin = {};           // date -> ratio[]
  const dayMeta = {};          // date -> {total, timeout}
  const logNums = [];
  const winNums = [];
  const timeoutByDay = {};
  const timeoutByKind = {};
  let timeout = 0;
  for (const r of pairs) {
    if (!dayMeta[r.date]) dayMeta[r.date] = { total: 0, timeout: 0 };
    dayMeta[r.date].total++;
    if (r.latencyMs == null) {
      timeout++;
      dayMeta[r.date].timeout++;
      timeoutByDay[r.date] = (timeoutByDay[r.date] || 0) + 1;
      const tk = r.kind || 'unknown';
      timeoutByKind[tk] = (timeoutByKind[tk] || 0) + 1;
    } else {
      logNums.push(r.latencyMs);
      (dayNums[r.date] = dayNums[r.date] || []).push(r.latencyMs);
      if (r.timeoutMs > 0) {
        const ratio = r.latencyMs / r.timeoutMs;
        winNums.push(ratio);
        (dayWin[r.date] = dayWin[r.date] || []).push(ratio);
      }
    }
  }

  // 2) byKind：notify-log 为**主源**（REQ-029 起每张已登记卡都有 ref），inbox 仅作兜底；
  //    两源双写 ⇒ 按 ref 去重。历史 inbox 行无 kind/ref，与 notify 行无法配对，故不并算（避免重复）。
  const inboxRows = [];
  let inboxNoReply = 0;
  eachJsonl(path.join(dir, 'inbox.jsonl'), (row) => {
    if (!Object.prototype.hasOwnProperty.call(row, 'latencyMs')) return;
    if (typeof row.latencyMs === 'number' && Number.isFinite(row.latencyMs)) {
      inboxRows.push({ kind: String(row.kind || 'unknown'), ref: String(row.ref || ''), latencyMs: row.latencyMs });
    } else {
      inboxNoReply++; // latencyMs: null（或非法值）计入无回复样本
    }
  });

  // 3) runtime/notify-log.jsonl（phase='answer' + kind / ref / latency_ms）
  const notifyRows = [];
  let notifyNoReply = 0;
  eachJsonl(path.join(dir, 'runtime', 'notify-log.jsonl'), (row) => {
    if (row.phase !== 'answer') return;
    if (typeof row.latency_ms === 'number' && Number.isFinite(row.latency_ms)) {
      notifyRows.push({ kind: String(row.kind || 'unknown'), ref: String(row.ref || ''), latencyMs: row.latency_ms });
    } else {
      notifyNoReply++;
    }
  });
  const kindRows = notifyRows.length ? notifyRows : inboxRows;
  const seenRef = new Set();
  const kindNums = {};
  for (const row of kindRows) {
    const key = row.ref ? ('ref:' + row.ref) : ('k:' + row.kind + '|' + row.latencyMs);
    if (seenRef.has(key)) continue;
    seenRef.add(key);
    (kindNums[row.kind] = kindNums[row.kind] || []).push(row.latencyMs);
  }

  // 汇总
  const byDay = {};
  for (const d of Object.keys(dayNums).sort()) {
    byDay[d] = Object.assign({}, calcStats(dayNums[d]), {
      windowConsumed: calcStats(dayWin[d] || [], 4),
      total: dayMeta[d].total,
      timeout: dayMeta[d].timeout
    });
  }
  // 仅含无回复/超时的日期也保留
  for (const d of Object.keys(dayMeta).sort()) {
    if (!byDay[d]) {
      byDay[d] = Object.assign({}, calcStats([]), {
        windowConsumed: calcStats([], 4),
        total: dayMeta[d].total,
        timeout: dayMeta[d].timeout
      });
    }
  }

  const byKind = {};
  for (const k of Object.keys(kindNums).sort()) {
    byKind[k] = calcStats(kindNums[k]);
  }

  const total = pairs.length;
  const timeoutRate = total > 0 ? Math.round((timeout / total) * 10000) / 10000 : 0;

  const overall = Object.assign({}, calcStats(logNums), {
    windowConsumed: calcStats(winNums, 4),
    total,
    timeout,
    timeoutRate,
    noReply: inboxNoReply + notifyNoReply
  });

  return {
    range: { since: o.since || null, until: o.until || null, days: o.days || null },
    overall,
    byDay,
    byKind,
    // ★ REQ-033 ③：timeout 单列（不入延迟分位）
    timeouts: { total: timeout, rate: timeoutRate, byDay: timeoutByDay, byKind: timeoutByKind },
    timeoutRate
  };
}

function fmtMs(v) {
  return v == null ? '-' : String(v) + 'ms';
}

function pad(s, n) {
  const str = String(s);
  return str.length >= n ? str : str + ' '.repeat(n - str.length);
}

function renderText(rep) {
  const L = [];
  const r = rep.range;
  const rangeText = (r.since || r.until)
    ? (r.since || '*') + ' ~ ' + (r.until || '*')
    : '(全部)';
  L.push('QQ 机器人确认时延报告  范围: ' + rangeText);
  const ov = rep.overall;
  L.push('总体: 已结案配对=' + ov.total + '  超时=' + ov.timeout
    + '  超时率=' + (ov.timeoutRate * 100).toFixed(2) + '%'
    + '  真实回复样本=' + ov.n + '  无回复样本(inbox+notify)=' + ov.noReply);
  if (!ov.n) {
    L.push('  (无可统计的真实回复延迟)');
  } else {
    L.push('  n=' + ov.n + ' min=' + fmtMs(ov.min) + ' p50=' + fmtMs(ov.p50)
      + ' p90=' + fmtMs(ov.p90) + ' max=' + fmtMs(ov.max) + ' avg=' + fmtMs(ov.avg));
  }
  // ★ REQ-033 ③：窗口消耗率（答复延迟 ÷ 该卡有效窗口；分母缺失的历史样本不计入）
  const wc = ov.windowConsumed || { n: 0 };
  L.push('窗口消耗率: ' + (wc.n
    ? ('n=' + wc.n + ' p50=' + fmtPct(wc.p50) + ' p90=' + fmtPct(wc.p90) + ' max=' + fmtPct(wc.max))
    : 'n/a（历史样本缺 timeoutMs）'));

  const days = Object.keys(rep.byDay);
  L.push('');
  L.push('按日 (service.log，按 ASK 日期):');
  if (!days.length) {
    L.push('  (无数据)');
  } else {
    L.push('  ' + pad('date', 12) + pad('n', 5) + pad('min', 10) + pad('p50', 10)
      + pad('p90', 10) + pad('max', 10) + pad('avg', 10) + pad('winP50', 10)
      + pad('total', 7) + 'timeout');
    for (const d of days) {
      const x = rep.byDay[d];
      L.push('  ' + pad(d, 12) + pad(x.n, 5) + pad(fmtMs(x.min), 10) + pad(fmtMs(x.p50), 10)
        + pad(fmtMs(x.p90), 10) + pad(fmtMs(x.max), 10) + pad(fmtMs(x.avg), 10)
        + pad(fmtPct((x.windowConsumed || {}).p50), 10) + pad(x.total, 7) + x.timeout);
    }
  }

  const kinds = Object.keys(rep.byKind);
  L.push('');
  L.push('按类型 (kind；inbox/notify 按 ref 去重):');
  if (!kinds.length) {
    L.push('  (无数据)');
  } else {
    L.push('  ' + pad('kind', 16) + pad('n', 5) + pad('min', 10) + pad('p50', 10)
      + pad('p90', 10) + pad('max', 10) + 'avg');
    for (const k of kinds) {
      const x = rep.byKind[k];
      L.push('  ' + pad(k, 16) + pad(x.n, 5) + pad(fmtMs(x.min), 10) + pad(fmtMs(x.p50), 10)
        + pad(fmtMs(x.p90), 10) + pad(fmtMs(x.max), 10) + fmtMs(x.avg));
    }
  }

  // ★ REQ-033 ③：timeout 单列（不入延迟分位）
  const to = rep.timeouts || {};
  L.push('');
  L.push('超时单列: total=' + (to.total || 0)
    + '  rate=' + ((to.rate || 0) * 100).toFixed(2) + '%');
  const toDays = Object.keys(to.byDay || {}).sort();
  const toKinds = Object.keys(to.byKind || {}).sort();
  if (!toDays.length && !toKinds.length) {
    L.push('  (无超时样本)');
  } else {
    if (toDays.length) L.push('  按日: ' + toDays.map((d) => d + '=' + to.byDay[d]).join(' · '));
    if (toKinds.length) L.push('  按类型: ' + toKinds.map((k) => k + '=' + to.byKind[k]).join(' · '));
  }
  return L.join('\n');
}

/** 比率 → 百分比文本（4 位小数 → 2 位百分比） */
function fmtPct(v) {
  return (v == null || !Number.isFinite(v)) ? '-' : (v * 100).toFixed(2) + '%';
}

function parseArgs(argv) {
  const o = { json: false, dir: __dirname, days: null, since: null, until: null };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--json') o.json = true;
    else if (a === '--days') { o.days = Number(argv[++i]); }
    else if (a === '--since') { o.since = String(argv[++i] || '').trim() || null; }
    else if (a === '--until') { o.until = String(argv[++i] || '').trim() || null; }
    else if (a === '--dir') { o.dir = String(argv[++i] || __dirname); }
    else if (a === '--help' || a === '-h') { o.help = true; }
  }
  return o;
}

function main() {
  // 不要用 '-h' 当帮助以外用途；支持 --help 输出口径
  const argv = process.argv.slice(2);
  const opts = parseArgs(argv);
  if (opts.help) {
    process.stdout.write(
      '用法: node tools/qqbot/latency-report.js [--days N] [--since YYYY-MM-DD] '
      + '[--until YYYY-MM-DD] [--json] [--dir <tools/qqbot目录>]\n'
    );
    return;
  }
  if (opts.days != null && (!Number.isFinite(opts.days) || opts.days <= 0)) {
    opts.days = null;
  }
  if (opts.days != null && !opts.since) {
    opts.since = formatDate(new Date(Date.now() - opts.days * DAY_MS));
  }
  // 规范化日期（非法格式忽略）
  if (opts.since && !parseDateOnly(opts.since)) opts.since = null;
  if (opts.until && !parseDateOnly(opts.until)) opts.until = null;

  const rep = collect(opts);
  if (opts.json) {
    process.stdout.write(JSON.stringify(rep, null, 2) + '\n');
  } else {
    process.stdout.write(renderText(rep) + '\n');
  }
}

if (require.main === module) main();

module.exports = { calcStats, parseServiceLog, collect, renderText };
