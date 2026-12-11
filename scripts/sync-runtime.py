#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sync-runtime —— 跨宿主侧 runtime 同步（★ FIX-49 v2.4 · R9 方案 B · 2026-10-15）

定位：跨侧对齐的**唯一显式通道**。state-apply 已改为「单写本侧」（写路径零跨侧触碰）⇒
      宿主接力 / 首次接入（α 态）/ 副本分叉时，跑本脚本收敛。

用法（从项目根执行）:
  python {IDE}/skills/iteration-workflow/scripts/sync-runtime.py [--from <ide>] [--to <ide>] [--apply] [--dry-run] [--text "<说明>"]

两种模式:
  ① 方向模式（给了 `--from`）：源侧 → 其余侧（或 `--to` 指定单侧），沿用旧语义，**默认写盘**。
     `--from X --to X` = 空跑 rc=0；`--to` 单独出现 = 用法错误 rc=2。
  ② 并集模式（无 `--from`）：四侧逐迭代 ID 并集合并，**默认只出计划**，`--apply` 才写盘。
     ACTIVE 永不改写，只输出四侧指针差异表。

并集模式规则:
  · 扫描每侧 `runtime/*.state.yaml` 与 `*.state.archived.yaml`，按文件名去后缀得迭代 ID 与形态
    （L=活跃 / A=归档）。
  · 同侧同 ID 双形态、组内 L/A 并存、行尾归一后内容 ≥2 种 ⇒ 冲突。
  · 任一冲突 ⇒ 整轮 state 与 ACTIVE 均不写，rc=2（`--apply` 时仅写冲突 ID 的备份与日志）。
  · 无冲突 ⇒ 对每个缺失侧从首个持有侧补齐；`--apply` 时逐字节复制 + 临时文件 os.replace + 写后核字节。

收敛判定（方向模式，"新者胜"规格迁移自 R37）:
  ① `--from <ide>` 显式指定源侧（方向模式唯一入口）；
  ② 源侧 ACTIVE 指向的 `<ACTIVE_ID>.state.yaml` 为目标；
  ③ 仅一侧有数据 ⇒ 该侧为源（α 态 / 首次接入引导场景）。

同步范围 = **镜像面白名单**（R6 语义保留）：`ACTIVE` + 当前迭代 `<ID>.state.yaml`。
     运行产物（gate-audit / write-claims / metrics / qq 通知 / 快照 / 迭代文档）与归档面**永不进载荷**。

写入行为：逐字节复制（二进制拷贝）；内容相同则跳过（**幂等**，可重跑、中断后重跑即收敛）；
      目标侧 runtime 目录不存在则创建（首次接入自举）。

留痕：每次**落盘**向各侧 `runtime/sync-runtime.log` 追加一行
      （方向模式：时间 / 源侧 / 版本从→到 / 文件数；并集模式：`from=union` + `merged=`/`conflicts=`）。
      并集模式未 `--apply` 时零写入（含日志）。

退出码：0 = 计划 / 已一致 / 落盘完成；2 = 拒绝（冲突 / 参数或环境错误 / 核对失败）。
"""
import argparse
import datetime
import hashlib
import os
import pathlib
import re
import shutil
import sys

os.environ.setdefault('PYTHONIOENCODING', 'utf-8')
try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

SELF = pathlib.Path(__file__).resolve()
REL = pathlib.Path('skills') / 'iteration-workflow' / 'runtime'
# 演练/隔离根：与 state-apply.py 同口径（默认 = 上溯 4 级项目根；STATE_APPLY_ROOT 覆盖）
ROOT = pathlib.Path(os.environ.get('STATE_APPLY_ROOT') or SELF.parents[4])
DISCOVER_SKIP = {'worktrees'}          # .codebuddy/worktrees 之类非宿主侧目录（保留位）
STATE_SUFFIXES = (('.state.archived.yaml', 'A'), ('.state.yaml', 'L'))


def side_runtime(ide):
    return ROOT / ('.' + ide) / REL


def discover_sides():
    """按目录约定发现全部宿主侧：`<ROOT>/.{a-z}+/skills/iteration-workflow/` 存在即认。

    ★ 为何以 **skill 目录**（而非 `runtime/`）为判据：首次接入（α 态）时目标侧 skill 已安装但
      `runtime/` 尚未建 ⇒ 若要求 runtime 存在则目标侧不被发现，自举无从发生
      （本脚本对目标侧 `runtime/` 会自动 mkdir —— ③-3b「目标侧 runtime 不存在则创建」）。
    """
    out = []
    try:
        for p in sorted(ROOT.iterdir()):
            if not p.is_dir():
                continue
            name = p.name
            if not name.startswith('.') or len(name) < 2:
                continue
            ide = name[1:]
            if not ide.isalpha() or not ide.islower() or ide in DISCOVER_SKIP:
                continue
            if (p / 'skills' / 'iteration-workflow').is_dir():
                out.append((ide, p / REL))
    except Exception:
        pass
    return out


def read_text(p):
    with open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def norm_text(p):
    """行尾归一（去 CR）—— 仅用于"内容是否等价"比较；拷贝仍走二进制"""
    return read_text(p).replace('\r\n', '\n')


def md5_of(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def read_active_id(rt):
    p = rt / 'ACTIVE'
    if not p.exists():
        return ''
    try:
        lines = read_text(p).splitlines()
    except Exception:
        return ''
    return lines[0].strip() if lines else ''


def state_info(rt, iid):
    """返回 (exists, version, last_updated, path)"""
    p = rt / (iid + '.state.yaml')
    if not iid or iid == 'none' or not p.exists():
        return (False, -1, '', p)
    try:
        t = norm_text(p)
    except Exception:
        return (False, -1, '', p)
    ver, upd = -1, ''
    for ln in t.split('\n'):
        if ln.startswith('version:'):
            try:
                ver = int(ln.split(':', 1)[1].strip() or -1)
            except Exception:
                ver = -1
        elif ln.startswith('last_updated:'):
            upd = ln.split(':', 1)[1].strip().strip('"')
    return (True, ver, upd, p)


# ────────────────────────── 并集模式：扫描 / 判定 / 计划 ──────────────────────────

def form_of(name):
    """文件名 → (形态 L|A, 迭代 ID)；不匹配返回 (None, None)。"""
    for suf, form in STATE_SUFFIXES:
        if name.endswith(suf):
            iid = name[:-len(suf)]
            if iid:
                return form, iid
    return None, None


def _blocks(text):
    """顶层 key → 该 key 起始的整块行（到下一个顶层 key 为止）。"""
    out = {}
    cur = None
    for ln in text.replace('\r\n', '\n').split('\n'):
        m = re.match(r'^([A-Za-z_][A-Za-z0-9_]*):', ln)
        if m:
            cur = m.group(1)
            out[cur] = [ln]
        elif cur is not None:
            out[cur].append(ln)
    return out


def diff_keys(a_text, b_text, limit=5):
    """行尾归一后比较顶层 key 块，返回差异键名（字典序，不含值）。"""
    ba, bb = _blocks(a_text), _blocks(b_text)
    keys = sorted(k for k in set(ba) | set(bb) if ba.get(k) != bb.get(k))
    return keys[:limit]


def scan_state_ids(sides):
    """{iid: {side: {'form': 'L'|'A'|'*', 'name': 文件名, 'path': Path}}}；同侧双形态记 '*'。"""
    out = {}
    for ide, rt in sides:
        if not rt.is_dir():
            continue
        for p in sorted(rt.iterdir()):
            if not p.is_file():
                continue
            form, iid = form_of(p.name)
            if not iid:
                continue
            slot = out.setdefault(iid, {})
            cur = slot.get(ide)
            if cur is None:
                slot[ide] = {'form': form, 'name': p.name, 'path': p}
            elif cur['form'] != form:
                cur['form'] = '*'
    return out


def plan_union(sides):
    """返回 (copies, conflicts, stats)；copies 按迭代 ID 字典序生成，源 = 首个持有侧。"""
    groups = scan_state_ids(sides)
    copies, conflicts = [], []
    holders = 0
    for iid in sorted(groups):
        slots = groups[iid]
        forms = set(v['form'] for v in slots.values())
        if '*' in forms or len(forms) > 1:
            conflicts.append({
                'id': iid, 'kind': 'form', 'sides': sorted(slots), 'keys': [],
                'files': ['.{}/{}'.format(s, slots[s]['name']) for s in sorted(slots)],
            })
            continue
        texts, bad = {}, []
        for ide in sorted(slots):
            try:
                texts[ide] = norm_text(slots[ide]['path'])
            except Exception:
                bad.append(ide)
        if bad:
            conflicts.append({
                'id': iid, 'kind': 'read', 'sides': bad, 'keys': [],
                'files': ['.{}/{}'.format(s, slots[s]['name']) for s in bad],
            })
            continue
        if len(set(texts.values())) > 1:
            ids = sorted(texts)
            keys = []
            for i in ids[1:]:
                for k in diff_keys(texts[ids[0]], texts[i]):
                    if k not in keys:
                        keys.append(k)
            conflicts.append({
                'id': iid, 'kind': 'content', 'sides': ids, 'keys': sorted(keys)[:5],
                'files': ['.{}/{}'.format(s, slots[s]['name']) for s in ids],
            })
            continue
        holders += len(slots)
        src = next(ide for ide, _ in sides if ide in slots)
        for ide, _ in sides:
            if ide not in slots:
                copies.append({
                    'id': iid, 'src': src, 'dst': ide,
                    'form': slots[src]['form'], 'name': slots[src]['name'],
                })
    skip = holders - len(groups) if groups else 0
    return copies, conflicts, {'ids': len(groups), 'skip': skip}


def print_conflicts(conflicts):
    print('REFUSE union: conflicts {}'.format(len(conflicts)))
    for c in conflicts:
        print('  Conflicts: {} | {} | {} | keys={}'.format(
            c['id'], c['kind'], ','.join(c['files']) or '-',
            ','.join(c['keys']) if c['keys'] else '-'))


def print_plan(copies, sides, stats):
    print('PLAN union: copy {}, skip {}, sides {}'.format(len(copies), stats['skip'], len(sides)))
    for c in copies:
        tail = ' (archived)' if c['form'] == 'A' else ''
        print('  + .{}/{}{}'.format(c['dst'], c['name'], tail))


def print_active_diff(sides):
    print('ACTIVE 指针（并集模式不改写）:')
    for ide, rt in sides:
        p = rt / 'ACTIVE'
        first, status = '(缺失)', ''
        if p.exists():
            try:
                ls = read_text(p).splitlines()
            except Exception:
                ls = []
            first = ls[0].strip() if ls else '(空)'
            status = ls[1].strip() if len(ls) > 1 else ''
        print('  .{}: {}{}'.format(ide, first or '(空)', (' | ' + status) if status else ''))


class UnionVerifyError(Exception):
    pass


def backup_conflicts(conflicts, sides):
    """并集冲突备份：按 `snapshots/conflict-<ts>-<ID>/` 逐侧落，返回备份路径清单。"""
    ts = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    out = []
    for c in conflicts:
        for ide, rt in sides:
            for suf, _form in STATE_SUFFIXES:
                p = rt / (c['id'] + suf)
                if not p.exists():
                    continue
                d = rt / 'snapshots' / ('conflict-{}-{}'.format(ts, c['id']))
                try:
                    d.mkdir(parents=True, exist_ok=True)
                    dst = d / p.name
                    shutil.copyfile(str(p), str(dst))
                    out.append(str(dst))
                except Exception as ex:                   # noqa: BLE001
                    out.append('备份失败: {} ({})'.format(p, ex))
    return out


def apply_union(copies, sides):
    """逐字节复制 + 临时文件 os.replace + 写后核字节；失败抛 UnionVerifyError。"""
    mapping = dict(sides)
    for c in copies:                       # 先校验源可读，避免半程落盘
        src = mapping[c['src']] / c['name']
        if not src.is_file():
            raise UnionVerifyError('源不可读: {}'.format(src))
    wrote = []
    for c in copies:
        src = mapping[c['src']] / c['name']
        dst_dir = mapping[c['dst']]
        try:
            dst_dir.mkdir(parents=True, exist_ok=True)
        except Exception as ex:            # noqa: BLE001
            raise UnionVerifyError('目标目录不可建: {} ({})'.format(dst_dir, ex))
        dst = dst_dir / c['name']
        tmp = dst_dir / (c['name'] + '.tmp-{}'.format(os.getpid()))
        try:
            shutil.copyfile(str(src), str(tmp))
            os.replace(str(tmp), str(dst))
        except Exception as ex:            # noqa: BLE001
            raise UnionVerifyError('写入失败: {} ({})'.format(dst, ex))
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except Exception:
                    pass
        try:
            same = open(src, 'rb').read() == open(dst, 'rb').read()
        except Exception as ex:            # noqa: BLE001
            raise UnionVerifyError('核对失败: {} ({})'.format(dst, ex))
        if not same:
            raise UnionVerifyError('核对失败: {}'.format(dst))
        wrote.append(dst)
    return wrote


def union_log_line(merged, conflicts, text, applied, refused=False):
    return '{} SYNC from=union iid=* v=0->0 files={} dry_run={} text={} merged={} conflicts={}{}'.format(
        datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S'), merged, not applied, text,
        merged, conflicts, ' REFUSE' if refused else '')


def union_mode(sides, args):
    copies, conflicts, stats = plan_union(sides)
    if conflicts:
        print_conflicts(conflicts)
        if args.apply:
            for b in backup_conflicts(conflicts, sides):
                print('   备份: ' + b)
            append_log(sides, union_log_line(0, len(conflicts), args.text, True, True))
        return 2
    if not copies:
        print('OK union: nothing to do')
        print_active_diff(sides)
        return 0
    if not args.apply:
        print_plan(copies, sides, stats)
        print_active_diff(sides)
        return 0
    try:
        wrote = apply_union(copies, sides)
    except UnionVerifyError as ex:
        sys.stderr.write('🛑 并集落盘失败: {}\n'.format(ex))
        return 2
    print('OK union applied: copy {}, verified'.format(len(wrote)))
    print_active_diff(sides)
    append_log(sides, union_log_line(len(wrote), 0, args.text, True, False))
    return 0


# ────────────────────────── 方向模式（旧语义） ──────────────────────────

def backup_pair(a_path, b_path, tag):
    """并列冲突 ⇒ 强制双侧备份（各自落本侧 snapshots/ 下），返回备份路径清单。

    ★ 并集模式改用 `backup_conflicts`（命名 `conflict-<ts>-<ID>`）；本函数保留给方向模式
      历史 tie 分支与旧副本调用，行为不变。
    """
    out = []
    ts = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    for p in (a_path, b_path):
        if not p or not p.exists():
            continue
        d = p.parent / 'snapshots' / ('sync-runtime-{}-{}'.format(tag, ts))
        try:
            d.mkdir(parents=True, exist_ok=True)
            dst = d / p.name
            shutil.copyfile(str(p), str(dst))
            out.append(str(dst))
        except Exception as ex:                       # noqa: BLE001
            out.append('备份失败: {} ({})'.format(p, ex))
    return out


def append_log(sides, line):
    for _ide, rt in sides:
        try:
            rt.mkdir(parents=True, exist_ok=True)
            with open(rt / 'sync-runtime.log', 'a', encoding='utf-8', newline='') as f:
                f.write(line + '\n')
        except Exception:
            pass


def sync_file(src, dst_dir, name, dry_run):
    """逐字节复制（内容相同返回 'same'；复制返回 'copied'）"""
    src_p = src / name
    if not src_p.exists():
        return 'absent'
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst_p = dst_dir / name
    if dst_p.exists():
        try:
            if open(src_p, 'rb').read() == open(dst_p, 'rb').read():
                return 'same'
        except Exception:
            pass
    if dry_run:
        return 'would-copy'
    shutil.copyfile(str(src_p), str(dst_p))
    return 'copied'


def direction_mode(sides, names, args):
    src = args.src
    if src not in names:
        sys.stderr.write('--from 指定的侧不在发现列表内: {}（发现: {}）\n'.format(src, ', '.join(names)))
        return 2
    if args.dst and args.dst not in names:
        sys.stderr.write('--to 指定的侧不在发现列表内: {}（发现: {}）\n'.format(args.dst, ', '.join(names)))
        return 2
    if args.dst and args.dst == src:
        print('OK: 源与目标相同，无需动作（.{}）'.format(src))
        return 0

    cand = {}      # ide -> (ver, upd, iid, state_path, exists)
    for ide, rt in sides:
        iid = read_active_id(rt)
        ex, ver, upd, spath = state_info(rt, iid)
        cand[ide] = (ver, upd, iid, spath, ex)

    iid = cand[src][2]
    ver_src, upd_src = cand[src][0], cand[src][1]
    print('源侧 = .{}（ACTIVE_ID={} version={} last_updated={}）'.format(src, iid or 'none', ver_src, upd_src))
    if not cand[src][4] and iid not in ('', 'none'):
        print('⚠ 源侧 ACTIVE={} 但 state 缺失（β 态）——仅同步 ACTIVE 指针'.format(iid))

    if args.dst:
        targets = [(args.dst, dict(sides)[args.dst])]
    else:
        targets = [(ide, rt) for ide, rt in sides if ide != src]
    if not targets:
        print('仅一个宿主侧 ⇒ 无需同步（幂等空跑）')
        return 0

    total_copied = 0
    src_rt = dict(sides)[src]
    for ide, rt in targets:
        other_id = cand[ide][2]
        if other_id and other_id != iid:
            print('⚠ 非源侧 .{} 的 ACTIVE 为 {}（≠ 源侧 {}）—— 跨宿主并发/接力场景，请人工确认后再继续'
                  .format(ide, other_id, iid or 'none'))
        r1 = sync_file(src_rt, rt, 'ACTIVE', args.dry_run)
        r2 = 'absent'
        if iid and iid != 'none':
            r2 = sync_file(src_rt, rt, iid + '.state.yaml', args.dry_run)
        print('  .{}: ACTIVE={} {}={}'.format(ide, r1, (iid + '.state.yaml') if iid else '(无 state)', r2))
        total_copied += len([x for x in (r1, r2) if x in ('copied', 'would-copy')])

    line = '{} SYNC from={} iid={} v={}->{} files={} dry_run={} text={} merged=0 conflicts=0'.format(
        datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S'), src, iid or 'none', ver_src,
        ','.join('{}.{}'.format(i, cand[i][0]) for i, _ in targets), total_copied, args.dry_run, args.text)
    if not args.dry_run:
        append_log(sides, line)
        # 同步后核对（镜像面逐文件 byte 相等）
        bad = []
        for ide, rt in targets:
            for nm in ['ACTIVE'] + ([iid + '.state.yaml'] if iid and iid != 'none' else []):
                a, b = dict(sides)[src] / nm, rt / nm
                if a.exists() and (not b.exists() or open(a, 'rb').read() != open(b, 'rb').read()):
                    bad.append('.{}/{}'.format(ide, nm))
        if bad:
            sys.stderr.write('🛑 同步后核对失败: {}\n'.format(', '.join(bad)))
            return 2
        print('✅ 同步完成（源=.{}，文件动作 {} 项）—— 镜像面逐文件 byte 相等已核对'.format(src, total_copied))
    else:
        print('（--dry-run：未写盘；文件动作 {} 项）'.format(total_copied))
    return 0


def main():
    ap = argparse.ArgumentParser(add_help=True, description='FIX-49 跨宿主侧 runtime 同步（镜像面白名单 + 并集合并）')
    ap.add_argument('--from', dest='src', default='', help='显式指定源侧（如 codebuddy / claude）；缺省 = 并集模式')
    ap.add_argument('--to', dest='dst', default='', help='方向模式下的单侧目标（须与 --from 同用）')
    ap.add_argument('--apply', action='store_true', help='并集模式落盘（缺省只出计划）')
    ap.add_argument('--dry-run', action='store_true', help='方向模式只报告将要做的动作，不写盘')
    ap.add_argument('--text', default='', help='留痕说明（写入各侧 sync-runtime.log）')
    args = ap.parse_args()

    if args.apply and args.dry_run:
        print('REFUSE: --apply 与 --dry-run 互斥')
        return 2
    if args.dst and not args.src:
        print('REFUSE: --to requires --from')
        return 2

    sides = discover_sides()
    if not sides:
        print('未发现任何宿主侧（<ROOT>/.{ide}/skills/iteration-workflow/runtime/）: ' + str(ROOT))
        return 2
    names = [s[0] for s in sides]
    if not args.src:
        return union_mode(sides, args)
    print('发现宿主侧: ' + ', '.join('.' + n for n in names) + '   （root={}）'.format(ROOT))
    return direction_mode(sides, names, args)


if __name__ == '__main__':
    sys.exit(main())
