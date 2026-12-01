#!/usr/bin/env node
// notify-log.js —— 推送台账「待核收尾 + 回读」CLI（REQ-009b / T3-4）
//
// 用法：
//   node notify-log.js --mark-verified <ref|message_id> --result delivered|not_delivered [--json]
//   node notify-log.js --list-pending [--json]
//   node notify-log.js --stats [--json]
//
// 口径：
//   - 只读台账 + 追加 phase=verify 行；绝不改写历史行（append-only）。
//   - 只允许 status=unknown 的组被回填（delivered/failed 拒绝，防事后改写）。
//   - verify 行复制原行 session/what；读侧 phase 优先级 verify>terminal>enqueue 由 ledger 保证。
//   - 读取面 = 活跃 runtime/notify-log.jsonl + runtime/archive/**/notify-log*.jsonl。
//   - 退出码：0 命中/成功 · 2 未命中或不可回填 · 1 参数错误。
'use strict';

let ledger;
try {
  ledger = require('./notify-ledger');
} catch (e) {
  console.error('E_MODULE notify-ledger.js 缺失或不可用：' + (e && e.message ? e.message : String(e)));
  process.exit(1);
}

const EXIT_OK = 0;
const EXIT_ARG = 1;
const EXIT_MISS = 2;
// --result → 台账 status（not_delivered 落盘为 failed，与 appendVerify 的映射一致）
const RESULT_STATUS = { delivered: 'delivered', not_delivered: 'failed' };

const USAGE = [
  'notify-log.js — 推送台账待核收尾与回读（只读台账 + 追加 verify 行，不改写历史行）',
  '',
  '用法：',
  '  node notify-log.js --mark-verified <ref|message_id> --result delivered|not_delivered [--json]',
  '  node notify-log.js --list-pending [--json]',
  '  node notify-log.js --stats [--json]',
  '',
  '选项：',
  '  --mark-verified <ref|message_id>  回填一条待核记录（仅 status=unknown 可回填）',
  '  --result delivered|not_delivered  人工核对结论（delivered→delivered，not_delivered→failed）',
  '  --list-pending                    列出 status=unknown 且未回填的组',
  '  --stats                           打印三态计数与坏行数',
  '  --json                            机读输出',
  '',
  '退出码：0 命中/成功 · 2 未命中或不可回填 · 1 参数错误',
  '读取面：runtime/notify-log.jsonl + runtime/archive/**/notify-log*.jsonl',
].join('\n');

function argError(msg) {
  console.error('E_USAGE ' + msg);
  console.error(USAGE);
  process.exit(EXIT_ARG);
}

/** 解析 argv：支持 `--opt value` 与 `--opt=value`；布尔开关不接受取值。 */
function parseArgs(argv) {
  const o = { mode: '', target: null, result: null, json: false };
  const setMode = (m) => {
    if (o.mode && o.mode !== m) argError('模式互斥：' + o.mode + ' 与 ' + m + ' 不可同时使用');
    o.mode = m;
  };
  for (let i = 0; i < argv.length; i++) {
    let a = argv[i];
    let inline = null;
    const eq = a.indexOf('=');
    if (a.slice(0, 2) === '--' && eq > 2) { inline = a.slice(eq + 1); a = a.slice(0, eq); }
    const takeValue = () => {
      if (inline !== null) return inline;
      const v = argv[++i];
      if (v === undefined) argError(a + ' 缺少取值');
      return v;
    };
    const rejectValue = () => { if (inline !== null) argError(a + ' 不接受取值'); };
    if (a === '--mark-verified') { setMode('mark'); o.target = String(takeValue()).trim(); }
    else if (a === '--result') { o.result = String(takeValue()).trim(); }
    else if (a === '--list-pending') { rejectValue(); setMode('pending'); }
    else if (a === '--stats') { rejectValue(); setMode('stats'); }
    else if (a === '--json') { rejectValue(); o.json = true; }
    else argError('未知参数：' + a);
  }
  if (!o.mode) argError('缺少模式参数（--mark-verified | --list-pending | --stats）');
  if (o.mode === 'mark') {
    if (!o.target) argError('--mark-verified 需要 ref 或 message_id');
    if (o.result === null) argError('--mark-verified 必须同时给出 --result delivered|not_delivered');
  } else if (o.result !== null) {
    argError('--result 只能与 --mark-verified 一起使用');
  }
  if (o.result !== null && !Object.prototype.hasOwnProperty.call(RESULT_STATUS, o.result)) {
    argError('--result 取值非法：' + o.result + '（只允许 delivered | not_delivered）');
  }
  return o;
}

/** 读全量台账（活跃 + 归档）并按 phase 归并；写侧与读侧同一份 resolveLedger。 */
function loadLedger() {
  const got = ledger.readAll({ includeArchive: true });
  const rows = Array.isArray(got && got.rows) ? got.rows : [];
  const bad = Number(got && got.bad) || 0;
  return { rows: rows, bad: bad, groups: ledger.resolveLedger(rows) };
}

/** 单行化输出用：控制字符压成空格，超长截断。 */
function flat(v, max) {
  let s = v == null ? '' : String(v).replace(/[\r\n\t]+/g, ' ');
  if (max && s.length > max) s = s.slice(0, max - 3) + '...';
  return s;
}

/**
 * 定位待回填组：先按 ref 精确匹配，再按 message_id 匹配（按原始行取 ref 后回查归并结果，
 * 覆盖「verify 行覆盖后原行 message_id 不再出现在归并行」的情形）。
 * 返回 {hit, reason, refs, rows, bad, groups, via}；reason: not_found | no_ref | ambiguous
 */
function locate(target) {
  const loaded = loadLedger();
  const out = { hit: null, reason: '', refs: [], rows: loaded.rows, bad: loaded.bad, groups: loaded.groups, via: '' };
  loaded.groups.forEach((g) => {
    if (!out.hit && g.ref != null && String(g.ref) === target) { out.hit = g; out.via = 'ref'; }
  });
  if (out.hit) return out;

  let sawNoRef = false;
  for (let i = 0; i < loaded.rows.length; i++) {
    const r = loaded.rows[i] || {};
    if (r.message_id == null || String(r.message_id) === '' || String(r.message_id) !== target) continue;
    const ref = r.ref == null || String(r.ref) === '' ? null : String(r.ref);
    if (ref === null) { sawNoRef = true; continue; }
    if (out.refs.indexOf(ref) < 0) out.refs.push(ref);
  }
  if (out.refs.length === 0) { out.reason = sawNoRef ? 'no_ref' : 'not_found'; return out; }
  if (out.refs.length > 1 || sawNoRef) { out.reason = 'ambiguous'; return out; }
  const g = loaded.groups.get(out.refs[0]);
  if (!g) { out.reason = 'not_found'; return out; }
  out.hit = g;
  out.via = 'message_id';
  return out;
}

function miss(opt, code, msg, extra) {
  const o = Object.assign({ ok: false, code: code, target: opt.target, error: msg }, extra || {});
  if (opt.json) console.log(JSON.stringify(o));
  else console.log('REFUSED[' + code + '] ' + msg + ' (exit 2)');
  process.exit(EXIT_MISS);
}

function cmdMark(opt) {
  const loc = locate(opt.target);
  if (!loc.hit) {
    if (loc.reason === 'not_found') miss(opt, 'not_found', '台账中无匹配 ref/message_id：' + opt.target);
    if (loc.reason === 'no_ref') miss(opt, 'no_ref', 'message_id=' + opt.target + ' 的原行无 ref，verify 行无法归并（不可回填）');
    miss(opt, 'ambiguous', 'message_id=' + opt.target + ' 命中多个 ref：' + loc.refs.join(', ') + '，请改用 ref 回填');
  }
  const g = loc.hit;
  const row = g.row || {};
  if (g.status !== 'unknown') {
    miss(opt, 'already_terminal',
      'ref=' + (g.ref || '-') + ' 当前 status=' + g.status + (g.verified ? '（已回填）' : '') + '，仅 unknown 可回填（防事后改写）',
      { ref: g.ref, status: g.status });
  }
  if (g.ref == null) {
    miss(opt, 'no_ref', '命中组无 ref（旧行），verify 行无法归并（不可回填）');
  }
  // 追加 verify 行：只追加，不改写；复制原行 session/what 供人读
  const res = ledger.appendVerify({
    kind: 'verify', ref: g.ref, result: opt.result, session: row.session, what: row.what
  });
  if (!res || res.ok !== true) {
    miss(opt, 'write_failed', 'ref=' + g.ref + ' 追加 verify 行失败：' + (res && res.error ? res.error : 'unknown error'), { ref: g.ref });
  }
  const status = RESULT_STATUS[opt.result];
  if (opt.json) {
    console.log(JSON.stringify({
      ok: true, ref: g.ref, result: opt.result, status: status, via: loc.via,
      row: {
        ts: row.ts || null, kind: row.kind || '', session: row.session || '', what: row.what || '',
        via: row.via || '', status: 'unknown', message_id: row.message_id == null ? null : row.message_id,
      },
    }));
  } else {
    console.log('ROW ref=' + (g.ref || '-') + ' ts=' + (row.ts || '-') + ' kind=' + (row.kind || '-')
      + ' via=' + (row.via || '-') + ' status=unknown'
      + (row.message_id == null ? '' : ' message_id=' + row.message_id));
    console.log('  what: ' + flat(row.what, 120));
    console.log('VERIFIED ref=' + g.ref + ' status=' + status);
  }
  process.exit(EXIT_OK);
}

function cmdPending(opt) {
  const loaded = loadLedger();
  const items = [];
  loaded.groups.forEach((g) => {
    if (g.status !== 'unknown' || g.verified === true) return;
    const row = g.row || {};
    items.push({ ref: g.ref, ts: row.ts || null, kind: row.kind || '', what: row.what || '', session: row.session || '' });
  });
  items.sort((a, b) => String(a.ts || '').localeCompare(String(b.ts || '')));
  if (opt.json) {
    console.log(JSON.stringify({ pending: items.length, items: items }));
    process.exit(EXIT_OK);
  }
  for (let i = 0; i < items.length; i++) {
    const it = items[i];
    console.log((it.ref || '(noref)') + ' | ' + (it.ts || '-') + ' | ' + (it.kind || '-') + ' | ' + flat(it.what, 120));
  }
  console.log('PENDING ' + items.length);
  process.exit(EXIT_OK);
}

function cmdStats(opt) {
  const loaded = loadLedger();
  let delivered = 0;
  let failed = 0;
  loaded.groups.forEach((g) => {
    if (g.status === 'delivered') delivered++;
    else if (g.status === 'failed') failed++;
  });
  const total = loaded.groups.size;
  const unknown = total - delivered - failed;   // 未知/异常 status 一并计入 UNKNOWN，保证四项相加等于 TOTAL
  if (opt.json) {
    console.log(JSON.stringify({ total: total, delivered: delivered, failed: failed, unknown: unknown, bad: loaded.bad }));
    process.exit(EXIT_OK);
  }
  console.log('TOTAL=' + total + ' DELIVERED=' + delivered + ' FAILED=' + failed + ' UNKNOWN=' + unknown + ' BAD=' + loaded.bad);
  process.exit(EXIT_OK);
}

function main() {
  const argv = process.argv.slice(2);
  if (argv.length === 0) { console.log(USAGE); process.exit(EXIT_ARG); }
  const opt = parseArgs(argv);
  if (opt.mode === 'mark') return cmdMark(opt);
  if (opt.mode === 'pending') return cmdPending(opt);
  return cmdStats(opt);
}

try {
  main();
} catch (e) {
  console.error('E_INTERNAL ' + (e && e.stack ? e.stack : String(e)));
  process.exit(EXIT_ARG);
}
