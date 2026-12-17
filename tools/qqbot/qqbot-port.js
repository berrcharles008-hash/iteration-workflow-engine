#!/usr/bin/env node
/**
 * qqbot-port.js —— 端口解析 + 归属校验（唯一实现，5 处脚本共用）
 *
 * 背景（REQ-031 / TOOLING-TODO #122）：
 *   2026-12-15 实测事故 —— 0003 的确认卡被登记到 0010（18765）并由 0010 执行开闸。
 *   根因：5 处脚本均为「读 __dirname/daemon.config.json 失败 ⇒ 静默回退 18765」。
 *   而引擎仓库副本只有 daemon.config.example.json（无 daemon.config.json）
 *   ⇒ 从引擎仓库目录执行必串台，且全程无告警（judgment=success + 真实 messageId）。
 *
 * 设计（三层，按调用点能力裁剪）：
 *   [层1 配置存在性]  daemon.config.json 必须存在且有 listenPort —— 同步，5 处全做
 *   [层2 端口归属]    GET /health 比对 project.id —— 异步，仅 async 调用点做
 *   [层3 显式覆盖]    --port 显式给出 ⇒ 跳过层1/2，但打 WARN 留痕
 *
 * ★ 为什么层2 不统一做：ask.js:251 的 --probe 分支是同步顶层代码（以 return; 结束），
 *   notify-enqueue.js 顶层零 async/await，Node 无同步 HTTP ⇒ 这些位置无法 await。
 *   03 技术方案 §3.2/§3.3 已就此向用户确认收窄（组 A 全做 / 组 B 只做层1）。
 *
 * 退出码（5 个脚本统一）：
 *   5 = 端口归属校验失败（服务在，但不是本项目的；或本项目配置缺失）
 */

'use strict';

const fs = require('fs');
const path = require('path');
const http = require('http');

/** 端口归属校验失败的统一退出码（5 在 5 个脚本中均未占用，见 03 方案 §2.2 事实 1） */
const EXIT_PORT_OWNER = 5;

/** 端口归属校验失败异常 —— reason 供程序判、hint 供人读 */
class PortOwnerError extends Error {
  constructor(reason, message, hint) {
    super(message || reason);
    this.name = 'PortOwnerError';
    this.reason = reason;
    this.hint = hint || '';
  }
}

/**
 * 同步解析端口（层1 + 层3）
 * @param {Object} opts
 * @param {number} [opts.explicitPort]  --port 显式值（有则跳过层1/2）
 * @param {string} [opts.cfgDir]        配置文件所在目录（默认 __dirname，与 5 处脚本同目录语义一致）
 * @returns {{port:number, source:'config'|'explicit', projectId:string|null}}
 * @throws {PortOwnerError}
 */
function resolvePortSync(opts) {
  const o = opts || {};
  const cfgDir = o.cfgDir || __dirname;

  // 层3：显式 --port 优先 —— 这是用户明确意图，跳过校验但留痕
  if (o.explicitPort) {
    const p = Number(o.explicitPort);
    if (!isValidPort(p)) {
      throw new PortOwnerError('BAD_EXPLICIT_PORT',
        '--port 值非法：' + o.explicitPort,
        '请给 1~65535 之间的整数，例如 --port 18875');
    }
    console.error('[WARN] 已用 --port ' + p + ' 跳过端口归属校验（归属由调用方自行保证）');
    return { port: p, source: 'explicit', projectId: null };
  }

  // 层1：配置必须存在（不再静默回退 18765）
  const cfgPath = path.join(cfgDir, 'daemon.config.json');
  let raw;
  try {
    raw = fs.readFileSync(cfgPath, 'utf8');
  } catch (e) {
    throw new PortOwnerError('NO_CONFIG',
      '未找到 ' + cfgPath,
      '请在项目目录执行（如 <项目根>），或显式指定 --port <本项目端口>（如 --port 18875）');
  }

  let cfg;
  try {
    cfg = JSON.parse(raw);
  } catch (e) {
    throw new PortOwnerError('NO_CONFIG',
      '配置文件 JSON 解析失败：' + cfgPath + '（' + (e && e.message ? e.message : e) + '）',
      '请检查 daemon.config.json 语法，或显式指定 --port <本项目端口>');
  }

  const listenPort = Number(cfg && cfg.listenPort);
  if (!isValidPort(listenPort)) {
    throw new PortOwnerError('NO_LISTEN_PORT',
      '配置缺少合法 listenPort：' + cfgPath,
      '请在 daemon.config.json 补 "listenPort": <本项目端口>（0003=18875 / 0010=18765）');
  }

  // docLink.projectId 供层2 比对；可缺省（其他项目分发场景）
  const projectId = (cfg && cfg.docLink && cfg.docLink.projectId)
    ? String(cfg.docLink.projectId)
    : null;

  return { port: listenPort, source: 'config', projectId };
}

/**
 * 异步校验端口归属（层2）—— 仅 async 调用点可用（request-confirm.js / notify.qqbot.js）
 *
 * 判定：
 *   - localProjectId 为空            ⇒ 放行（本地没配 projectId，无从比对）
 *   - 连不上 / 超时                  ⇒ 拒绝 HEALTH_UNREACHABLE（该端口不是本项目的活服务）
 *   - 非 200 / 非 JSON               ⇒ 拒绝 HEALTH_BAD_RESPONSE
 *   - json.project == null           ⇒ 放行 + WARN（服务端未升级，兼容期；03 §3.5）
 *   - json.project.id !== localId    ⇒ 拒绝 PROJECT_MISMATCH（核心判据）
 *   - 相等                           ⇒ 放行 OK
 *
 * @param {number} port
 * @param {string|null} localProjectId
 * @param {number} [timeoutMs=1500]
 * @returns {Promise<{ok:boolean, reason:string, remote?:string}>}
 */
function verifyHealthOwner(port, localProjectId, timeoutMs) {
  return new Promise((resolve) => {
    if (!localProjectId) {
      return resolve({ ok: true, reason: 'NO_LOCAL_ID' });
    }
    const limit = Number(timeoutMs) > 0 ? Number(timeoutMs) : 1500;
    let settled = false;
    const done = (r) => { if (!settled) { settled = true; resolve(r); } };

    let req;
    try {
      req = http.request({
        host: '127.0.0.1', port, path: '/health', method: 'GET', timeout: limit
      }, (res) => {
        let d = '';
        res.on('data', (c) => d += c);
        res.on('end', () => {
          if (res.statusCode !== 200) {
            return done({ ok: false, reason: 'HEALTH_BAD_RESPONSE' });
          }
          let j = null;
          try { j = JSON.parse(d); } catch (e) { j = null; }
          if (!j) return done({ ok: false, reason: 'HEALTH_BAD_RESPONSE' });
          // 兼容期：服务端未升级（无 project 字段）⇒ 放行但告警
          if (j.project == null) {
            console.error('[WARN] 目标服务 /health 未提供 project 字段（服务端未升级）⇒ 跳过归属比对');
            return done({ ok: true, reason: 'SERVER_NOT_UPGRADED' });
          }
          const remote = String(j.project.id || '');
          if (remote !== String(localProjectId)) {
            return done({ ok: false, reason: 'PROJECT_MISMATCH', remote });
          }
          return done({ ok: true, reason: 'OK' });
        });
      });
    } catch (e) {
      return done({ ok: false, reason: 'HEALTH_UNREACHABLE' });
    }

    req.on('timeout', () => { try { req.destroy(); } catch (e) { /* noop */ } done({ ok: false, reason: 'HEALTH_UNREACHABLE' }); });
    req.on('error', () => done({ ok: false, reason: 'HEALTH_UNREACHABLE' }));
    req.end();
  });
}

function isValidPort(p) {
  return Number.isInteger(p) && p > 0 && p <= 65535;
}

/** 把校验失败翻译成可直接打印的中文提示（调用方 catch 后一行打印） */
function describeFailure(err, portInfo) {
  const p = portInfo || {};
  const where = p.port ? ('端口 ' + p.port) : '目标端口';
  switch (err && err.reason) {
    case 'NO_CONFIG':
    case 'NO_LISTEN_PORT':
      return '未找到本项目配置 ⇒ 拒绝登记（防止串到其他项目的服务）';
    case 'PROJECT_MISMATCH':
      return where + ' 属于其他项目（远端 project.id=' + (err.remote || '?')
        + '，本项目=' + (p.projectId || '?') + '）';
    case 'HEALTH_UNREACHABLE':
      return where + ' 无可达服务（服务未启动，或该端口不是本项目的）';
    case 'HEALTH_BAD_RESPONSE':
      return where + ' 的 /health 响应异常（非 200 或非 JSON）';
    default:
      return String((err && err.message) || '未知原因');
  }
}

/**
 * 项目标识前缀：`[项目ID 项目名]`（缺省项省略；两者皆空返回空串）
 * @param {string|number} id    项目 ID（如 docLink.projectId）
 * @param {string} name         项目名（daemon.config.json → projectName）
 * @returns {string}
 */
function formatProjectLabel(id, name) {
  const i = String(id || '').trim();
  const n = String(name || '').trim();
  if (!i && !n) return '';
  return '[' + [i, n].filter(Boolean).join(' ') + ']';
}

/**
 * 读取 cfgDir 的 daemon.config.json 并返回项目标识前缀；读/解析失败返回空串
 * @param {string} [cfgDir] 配置文件目录（默认 __dirname）
 * @returns {string}
 */
function projectLabel(cfgDir) {
  try {
    const cfg = JSON.parse(fs.readFileSync(path.join(cfgDir || __dirname, 'daemon.config.json'), 'utf8'));
    return formatProjectLabel(cfg && cfg.docLink && cfg.docLink.projectId, cfg && cfg.projectName);
  } catch (e) { return ''; }
}

module.exports = {
  resolvePortSync,
  verifyHealthOwner,
  describeFailure,
  PortOwnerError,
  EXIT_PORT_OWNER,
  formatProjectLabel,
  projectLabel
};
