'use strict';
/**
 * basis-check.js — QQ 确认卡「拍板依据」内容级校验（REQ-035 / 2026-12-18-001）
 *
 * 单一判据：ask.js / request-confirm.js（客户端前置）与 qqbot-service.js（服务端二次校验）共用。
 * 判据顺序：① 空值（仅 decision 且无 docPath 才拒）② <8 字 ③ 纯泛词 ④ 纯指针式 ⑤ >1200 字。
 * 返回：{ ok, code, reason, hint }；code ∈ EMPTY|TOO_SHORT|VAGUE|POINTER|TOO_LONG|SKIP|OK
 */
const LIMITS = { minLen: 8, maxLen: 1200 };

// 泛词：整句等于该类词 = 无信息量（与 notify.qqbot.js FIX-22 的 tooVague 同源词表）
const VAGUE_RE = /^(?:迭代|阶段|项目|任务|全部|整体|系统|功能|优化|修复|完成|布局|对齐)$/;
// 泛词拼盘：去掉泛词与标点后为空 ⇒ 同样无信息量（如「布局 对齐」「这个阶段的项目」）
const VAGUE_WORD_RE = /迭代|阶段|项目|任务|全部|整体|系统|功能|优化|修复|完成|布局|对齐/g;
// 纯指针式：文档名可选 + 只有 §N（含 §2/§1、§2、§ 3）
const POINTER_RE = /^(?:见|详见|参见)?\s*(?:[^\s§]{1,40}\s*)?§\s*\d+(?:\s*[/、,，]\s*§?\s*\d+)*$/i;
// 纯指针式（章节写法）：第 3 章 / 第 2 节
const POINTER_CHAPTER_RE = /^(?:见|详见|参见)?\s*第\s*\d+\s*[章节]\s*$/;

function norm(v) {
  return String(v == null ? '' : v).trim();
}

function fail(code, reason, hint) {
  return { ok: false, code, reason, hint: hint || '' };
}

/**
 * @param {string} basis   --basis 内联文本
 * @param {string} kind    ask | decision | gate | idle | …
 * @param {string} docPath --docPath（相对 docs/iterations）
 * @returns {{ok:boolean, code:string, reason:string, hint:string}}
 */
function verifyBasis(basis, kind, docPath) {
  const b = norm(basis);
  const k = String(kind || '').toLowerCase();
  if (!b) {
    if (k === 'decision' && !norm(docPath)) {
      return fail('EMPTY',
        'decision 卡缺 --basis 且缺 --docPath（用户拿不到决策材料 = 盲签）',
        '补 --basis "具体依据（文件/参数/后果）"，或 --docPath 指向依据文档');
    }
    return { ok: true, code: 'SKIP', reason: '', hint: '' };
  }
  if (VAGUE_RE.test(b) || !b.replace(VAGUE_WORD_RE, '').replace(/[\s，。、；;,.!！?？]/g, '')) {
    return fail('VAGUE',
      '依据只有泛词（迭代/阶段/项目/布局/对齐…）',
      '落到具体文件、参数或后果，例：--basis "registerRequest 只截 1200 字，不校验质量"');
  }
  if (b.length < LIMITS.minLen) {
    return fail('TOO_SHORT',
      '依据过短（' + b.length + ' 字 < ' + LIMITS.minLen + '）',
      '写清「改什么 / 为什么 / 影响什么」，例：--basis "ask.js:218 仅透传，服务端无校验"');
  }
  if (POINTER_RE.test(b) || POINTER_CHAPTER_RE.test(b)) {
    return fail('POINTER',
      '依据是纯指针（只有 §N / 第 N 章，手机端无法点开也无内容）',
      '把章节里的结论直接写进 --basis，或先落 docs/iterations/_adhoc/ 再用 --docPath');
  }
  if (b.length > LIMITS.maxLen) {
    return fail('TOO_LONG',
      '依据过长（' + b.length + ' 字 > ' + LIMITS.maxLen + '，服务端会截断）',
      '长依据请落 docs/iterations/_adhoc/<date>-<slug>.md（6 段骨架）后用 --docPath 指向');
  }
  return { ok: true, code: 'OK', reason: '', hint: '' };
}

module.exports = { verifyBasis, LIMITS };
