'use strict';
/**
 * test-basis-check.js — basis-check.js 的可重复自测（REQ-037 / 2026-12-19-001）
 * 14 条用例覆盖 空值 / 泛词 / 过短 / 纯指针 / 过长 / 通过 / 常量边界 六类判据，
 * 判据顺序：空值 → 泛词 → 过短 → 指针 → 过长（'§6' 因长度优先落 TOO_SHORT）。
 * 用法：node tools/qqbot/test-basis-check.js；任一失败退出码 1，全过 0。
 */
const { verifyBasis, LIMITS } = require('./basis-check.js');

const CASES = [
  { name: '01 空 basis + ask → 跳过', basis: '', kind: 'ask', docPath: '', expectOk: true, expectCode: 'SKIP' },
  { name: '02 空 basis + decision 无 docPath → 空值拒', basis: '', kind: 'decision', docPath: '', expectOk: false, expectCode: 'EMPTY' },
  { name: '03 空 basis + decision 有 docPath → 跳过', basis: '', kind: 'decision', docPath: 'docs/iterations/x.md', expectOk: true, expectCode: 'SKIP' },
  { name: '04 单泛词 迭代 → 泛词拒', basis: '迭代', kind: 'ask', docPath: '', expectOk: false, expectCode: 'VAGUE' },
  { name: '05 泛词拼盘 布局 对齐 → 泛词拒', basis: '布局 对齐', kind: 'ask', docPath: '', expectOk: false, expectCode: 'VAGUE' },
  { name: '06 改好了 3 字 → 过短拒', basis: '改好了', kind: 'ask', docPath: '', expectOk: false, expectCode: 'TOO_SHORT' },
  { name: '07 文档名 + §6 纯指针 → 指针拒', basis: '01-需求记录 §6', kind: 'ask', docPath: '', expectOk: false, expectCode: 'POINTER' },
  { name: '08 详见 + 多节指针 §2/§1 → 指针拒', basis: '详见 02-需求评审 §2/§1', kind: 'ask', docPath: '', expectOk: false, expectCode: 'POINTER' },
  { name: '09 详见第 12 章 → 指针拒', basis: '详见第 12 章', kind: 'ask', docPath: '', expectOk: false, expectCode: 'POINTER' },
  { name: '10 1300 字 → 过长拒', basis: 'x'.repeat(1300), kind: 'ask', docPath: '', expectOk: false, expectCode: 'TOO_LONG' },
  { name: '11 具体依据 + ask → 通过', basis: 'registerRequest 只截 1200 字', kind: 'ask', docPath: '', expectOk: true, expectCode: 'OK' },
  { name: '12 具体依据 + decision → 通过', basis: 'registerRequest 只截 1200 字', kind: 'decision', docPath: '', expectOk: true, expectCode: 'OK' },
  { name: '13 §6 仅 2 字 → 过短优先于指针', basis: '§6', kind: 'ask', docPath: '', expectOk: false, expectCode: 'TOO_SHORT' },
  // 第 14 条不跑 verifyBasis，直接断言常量边界与实现约定一致
  { name: '14 LIMITS 边界 = 8 / 1200', check: () => LIMITS.minLen === 8 && LIMITS.maxLen === 1200, expectOk: true, expectCode: 'LIMITS' },
];

function runCase(c) {
  if (typeof c.check === 'function') {
    return { ok: c.check() === true, code: 'LIMITS' };
  }
  return verifyBasis(c.basis, c.kind, c.docPath || '');
}

let passed = 0;
for (const c of CASES) {
  const r = runCase(c);
  if (r.ok === c.expectOk && r.code === c.expectCode) {
    passed += 1;
    console.log('PASS ' + c.name + ' -> ' + r.code);
  } else {
    console.log('FAIL ' + c.name + ' -> ok=' + r.ok + ' code=' + r.code +
      ' (expect ok=' + c.expectOk + ' code=' + c.expectCode + ')');
  }
}
console.log('summary: ' + passed + '/' + CASES.length);
process.exit(passed === CASES.length ? 0 : 1);
