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
 *   - 超时率单列 = timeout / total（total = service.log 中已配对结案的 ASK 数）；
 *   - 数据源（缺文件不报错，视为空）：
 *       1) service.log：`YYYY-MM-DD HH:MM:SS [ASK #N] ...` 与 `[ANSWER #N] <reason>`
 *          按 #id 用栈配对最近未配对的 ASK（处理重启后 id 复用）；
 *          `reason === 'timeout'` 记 null，其余 latencyMs = answerTs - askTs (ms)；
 *          记录 date（ASK 日期）与 reason。--since/--until/--days 按 ASK 日期过滤。
 *       2) inbox.jsonl：带数字 `latencyMs` 的行按 `result` 归入 byKind；
 *          `latencyMs: null` 计入无回复样本。
 *       3) runtime/notify-log.jsonl：`phase === 'answer'` 行，数字 `latency_ms` 按 `kind`
 *          归入 byKind；`latency_ms: null` 计入无回复样本。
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

/** 统计工具：对非 null 延迟数组计算 n/min/p50/p90/max/avg（最近秩法） */
function calcStats(arr) {
  const a = (arr || []).filter((x) => typeof x === 'number' && Number.isFinite(x));
  if (!a.length) {
    return { n: 0, min: null, p50: null, p90: null, max: null, avg: null };
  }
  const s = a.slice().sort((x, y) => x - y);
  const pick = (p) => s[Math.min(s.length - 1, Math.max(0, Math.ceil(p * s.length) - 1))];
  const sum = s.reduce((acc, v) => acc + v, 0);
  const r = (v) => Math.round(v * 10) / 10;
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
      stacks.get(id).push({ ts, date });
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
      out.push({ id, date: ask.date, ts: ask.ts, reason, latencyMs });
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

  // 1) service.log（按 ASK 日期过滤）
  const pairs = parseServiceLog(readText(path.join(dir, 'service.log')))
    .filter((r) => inRange(r.date, o.since, o.until));

  const dayNums = {};          // date -> number[]
  const dayMeta = {};          // date -> {total, timeout}
  const logNums = [];
  let timeout = 0;
  for (const r of pairs) {
    if (!dayMeta[r.date]) dayMeta[r.date] = { total: 0, timeout: 0 };
    dayMeta[r.date].total++;
    if (r.latencyMs == null) {
      timeout++;
      dayMeta[r.date].timeout++;
    } else {
      logNums.push(r.latencyMs);
      (dayNums[r.date] = dayNums[r.date] || []).push(r.latencyMs);
    }
  }

  // 2) inbox.jsonl（新字段：result / createdAt / latencyMs）
  const inboxNums = {};
  let inboxNoReply = 0;
  eachJsonl(path.join(dir, 'inbox.jsonl'), (row) => {
    if (!Object.prototype.hasOwnProperty.call(row, 'latencyMs')) return;
    if (typeof row.latencyMs === 'number' && Number.isFinite(row.latencyMs)) {
      const k = String(row.result || 'unknown');
      (inboxNums[k] = inboxNums[k] || []).push(row.latencyMs);
    } else {
      inboxNoReply++; // latencyMs: null（或非法值）计入无回复样本
    }
  });

  // 3) runtime/notify-log.jsonl（新字段：phase='answer' + created_at / latency_ms）
  const notifyNums = {};
  let notifyNoReply = 0;
  eachJsonl(path.join(dir, 'runtime', 'notify-log.jsonl'), (row) => {
    if (row.phase !== 'answer') return;
    if (typeof row.latency_ms === 'number' && Number.isFinite(row.latency_ms)) {
      const k = String(row.kind || 'unknown');
      (notifyNums[k] = notifyNums[k] || []).push(row.latency_ms);
    } else {
      notifyNoReply++;
    }
  });

  // 汇总
  const byDay = {};
  for (const d of Object.keys(dayNums).sort()) {
    byDay[d] = Object.assign({}, calcStats(dayNums[d]), {
      total: dayMeta[d].total,
      timeout: dayMeta[d].timeout
    });
  }
  // 仅含无回复/超时的日期也保留
  for (const d of Object.keys(dayMeta).sort()) {
    if (!byDay[d]) {
      byDay[d] = Object.assign({}, calcStats([]), {
        total: dayMeta[d].total,
        timeout: dayMeta[d].timeout
      });
    }
  }

  const byKind = {};
  const kindKeys = new Set([].concat(Object.keys(inboxNums), Object.keys(notifyNums)));
  for (const k of Array.from(kindKeys).sort()) {
    const arr = [].concat(inboxNums[k] || [], notifyNums[k] || []);
    byKind[k] = calcStats(arr);
  }

  const allNums = [].concat(
    logNums,
    ...Object.keys(inboxNums).map((k) => inboxNums[k]),
    ...Object.keys(notifyNums).map((k) => notifyNums[k])
  );
  const total = pairs.length;
  const timeoutRate = total > 0 ? Math.round((timeout / total) * 10000) / 10000 : 0;

  const overall = Object.assign({}, calcStats(allNums), {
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

  const days = Object.keys(rep.byDay);
  L.push('');
  L.push('按日 (service.log，按 ASK 日期):');
  if (!days.length) {
    L.push('  (无数据)');
  } else {
    L.push('  ' + pad('date', 12) + pad('n', 5) + pad('min', 10) + pad('p50', 10)
      + pad('p90', 10) + pad('max', 10) + pad('avg', 10) + pad('total', 7) + 'timeout');
    for (const d of days) {
      const x = rep.byDay[d];
      L.push('  ' + pad(d, 12) + pad(x.n, 5) + pad(fmtMs(x.min), 10) + pad(fmtMs(x.p50), 10)
        + pad(fmtMs(x.p90), 10) + pad(fmtMs(x.max), 10) + pad(fmtMs(x.avg), 10)
        + pad(x.total, 7) + x.timeout);
    }
  }

  const kinds = Object.keys(rep.byKind);
  L.push('');
  L.push('按类型 (inbox.result / notify-log.kind):');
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
  return L.join('\n');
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
