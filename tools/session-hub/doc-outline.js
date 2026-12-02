'use strict';
// ══════════════════════════════════════════════════════════════════════════
// doc-outline.js —— hub /doc Markdown 目录预生成（服务端，零依赖）
//
// 口径：
//   ① 只识别 ATX 标题（# ~ ######，最多 3 个前导空格）；
//   ② 跳过 fenced code / 缩进代码 / HTML 注释 / <pre>|<script>|<style>；
//   ③ 标题行注入 <a id="..."></a>，不改变正文 Markdown 语义；
//   ④ slug 按 GitHub 风格（小写、去标点、空白逐字符转 -、重复加 -1）；
//   ⑤ 已有「目录」/「Table of Contents」标题时，只补锚点，不再生成第二份目录。
// ══════════════════════════════════════════════════════════════════════════

const DEFAULT_MAX_LEVEL = 6;

/** Markdown 行内语法 → 纯文本（用于目录文字与 slug 计算） */
function stripInlineMarkdown(text) {
  let s = String(text == null ? '' : text);
  s = s.replace(/!\[([^\]]*)\]\([^)]*\)/g, '$1');           // 图片 → alt
  s = s.replace(/\[([^\]]*)\]\([^)]*\)/g, '$1');             // 链接 → 文字
  s = s.replace(/\[([^\]]*)\]\[[^\]]*\]/g, '$1');            // 引用式链接 → 文字
  s = s.replace(/`+([^`]*)`+/g, '$1');                       // 行内代码 → 内容
  s = s.replace(/<[^>]*>/g, '');                             // 行内 HTML → 移除
  s = s.replace(/(\*\*|__)(.*?)\1/g, '$2');                  // 粗体
  s = s.replace(/(\*|_)(.*?)\1/g, '$2');                     // 斜体
  s = s.replace(/\\([\\`*_{}\[\]()#+\-.!~>])/g, '$1');       // 反斜杠转义
  s = s.replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"').replace(/&#39;/g, "'");
  return s.trim();
}

/** GitHub 风格 slug：保留 Unicode 字母/数字/空格/-/_，空白逐字符转 - */
function slugify(text) {
  let s = String(text == null ? '' : text).toLowerCase();
  s = s.replace(/[\u2460-\u24FF\u2776-\u2793]/g, '');   // ①② / ❶ 等圈号不参与 slug
  s = s.replace(/[^\p{L}\p{N}\s_-]/gu, '');
  s = s.replace(/\s/g, '-');
  return s;
}

/** 同一文档内去重：foo → foo-1 → foo-2 */
function uniqueSlug(base, used) {
  let slug = base || 'section';
  if (!used.has(slug)) { used.add(slug); return slug; }
  let i = 1;
  while (used.has(slug + '-' + i)) i++;
  slug = slug + '-' + i;
  used.add(slug);
  return slug;
}

/**
 * 兼容历史手工目录的别名：
 *   - 去掉末尾括号补充（（🟡 强制）、（四件套 ②）等）
 *   - 去掉末尾 *必填
 *   - 折叠连续 -、去掉首尾 -
 * 只返回去重后的候选，实际 id 由调用方按 used 去重。
 */
function slugVariants(plain) {
  const bases = [String(plain == null ? '' : plain)];
  const removeParen = (s) => {
    let out = s;
    let prev;
    do {
      prev = out;
      out = out.replace(/\s*[（(][^（）()]*[）)]\s*$/g, '').trim();
    } while (out !== prev);
    return out;
  };
  const noRequired = (s) => s.replace(/\s*\*?必填\s*$/g, '').trim();
  const base = noRequired(removeParen(bases[0]));
  if (base && base !== bases[0]) bases.push(base);
  const noReq = noRequired(bases[0]);
  if (noReq && !bases.includes(noReq)) bases.push(noReq);

  const out = [];
  for (const b of bases) {
    const s = slugify(b);
    if (!s) continue;
    const trimmed = s.replace(/^-+|-+$/g, '');
    out.push(trimmed || s);          // 首选：去掉首尾 -（兼容历史手工锚点）
    out.push(s);                     // 保留原始形态作为别名
    out.push(s.replace(/-{2,}/g, '-'));
    out.push(s.replace(/-{2,}/g, '-').replace(/^-+|-+$/g, ''));
  }
  return [...new Set(out.filter(Boolean))];
}

/**
 * @param {string} markdown
 * @param {{maxLevel?: number}} [opts]
 * @returns {{md: string, items: Array<{level:number,text:string,slug:string}>, hasManualToc: boolean}}
 */
function buildDocOutline(markdown, opts) {
  const options = opts || {};
  const maxLevel = Math.min(6, Math.max(1, Number(options.maxLevel) || DEFAULT_MAX_LEVEL));
  const lines = String(markdown == null ? '' : markdown).replace(/^\uFEFF/, '').split(/\r?\n/);
  const out = [];
  const items = [];
  const used = new Set();
  let hasManualToc = false;
  let fence = null;          // { ch: '`'|'~', len: number }
  let inComment = false;
  let rawTag = '';           // pre | script | style

  for (const line of lines) {
    if (inComment) {
      out.push(line);
      if (line.indexOf('-->') !== -1) inComment = false;
      continue;
    }

    if (rawTag) {
      out.push(line);
      if (new RegExp('</' + rawTag + '\\s*>', 'i').test(line)) rawTag = '';
      continue;
    }

    if (fence) {
      out.push(line);
      const close = line.match(/^ {0,3}(`{3,}|~{3,})[ \t]*$/);
      if (close && close[1][0] === fence.ch && close[1].length >= fence.len) fence = null;
      continue;
    }

    // 缩进代码块（4 空格或 Tab）不参与标题识别
    if (/^(?: {4}|\t)/.test(line)) { out.push(line); continue; }

    const openFence = line.match(/^ {0,3}(`{3,}|~{3,})(.*)$/);
    if (openFence) {
      fence = { ch: openFence[1][0], len: openFence[1].length };
      out.push(line);
      continue;
    }

    if (/^ {0,3}<!--/.test(line)) {
      out.push(line);
      if (line.indexOf('-->') === -1) inComment = true;
      continue;
    }

    const openRaw = line.match(/^ {0,3}<(pre|script|style)(?:\s|>)/i);
    if (openRaw) {
      const tag = openRaw[1].toLowerCase();
      out.push(line);
      if (!new RegExp('</' + tag + '\\s*>', 'i').test(line)) rawTag = tag;
      continue;
    }

    const heading = line.match(/^( {0,3})(#{1,6})[ \t]+(.*)$/);
    if (!heading) { out.push(line); continue; }

    const level = heading[2].length;
    // 只有「空白 + # 序列」才是 ATX 关闭符；## C# 这种 C# 标题不能被截断
    const text = heading[3].replace(/[ \t]+#+[ \t]*$/, '').trim();
    if (!text) { out.push(line); continue; }

    const plain = stripInlineMarkdown(text) || text;
    if (/^目\s*录(?:\s|（|\(|$)/i.test(plain) || /^table of contents(?:\s|\(|$)/i.test(plain)) hasManualToc = true;

    const variants = slugVariants(plain);
    const slug = uniqueSlug(variants[0] || slugify(plain) || 'section', used);
    const aliases = [];
    for (const v of variants.slice(1)) {
      if (v === slug || used.has(v)) continue;
      used.add(v);
      aliases.push(v);
    }
    const anchors = '<a id="' + slug + '"></a>'
      + aliases.map((a) => '<a id="' + a + '"></a>').join('');
    out.push(heading[1] + heading[2] + ' ' + anchors + text);
    if (level <= maxLevel) items.push({ level: level, text: plain, slug: slug });
  }

  return { md: out.join('\n'), items: items, hasManualToc: hasManualToc };
}

module.exports = { buildDocOutline, stripInlineMarkdown, slugify };
