#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check-csproj-include —— 校验后端 .cs 是否全部登记进 .csproj（Gate 2 / 04-step-4-csproj）

背景：本项目后端是 .NET Framework WebForms，新增 .cs 若漏写 `<Compile Include>`，
本机可以编译通过（文件不被编译），部署后才 500。Gate 2 把它做成机器判据。

判据口径（两种作用域）：
  · `changed`（默认，配合 checkpoint manifest 用）：只查本次变更集里的 .cs
  · `all`：扫描 --sln-dir 下全部 *.cs（实测 2026-12-08 已有 7 个历史孤儿文件，
    故 Gate 2 判据用 `changed`，避免把存量问题算成本轮失败）
  · 收集全部 *.csproj 的 `<Compile Include="...">`，按 csproj 所在目录解析为绝对路径
  · 未被任何 csproj 引用的 .cs ⇒ missing；missing 为空才 rc=0
  · 例外：--ignore 提供正则（逗号分隔），命中相对路径即豁免（须写明原因到 note）

用法：
  # 按 checkpoint manifest（changed_files + added_files）查变更集
  python scripts/check-csproj-include.py --sln-dir back-end/EmergencyCriticalIllnessCenter \
      --manifest <runs/{iter}/checkpoints/04-step-3-team-code/manifest.json> \
      --project-root <项目根> [--json-out <file>]
  # 全树（存量审计用）
  python scripts/check-csproj-include.py --sln-dir <dir> --scope all [--ignore ...]

退出码：0 = 全部登记；1 = 存在未登记 .cs；2 = 参数/路径错误。
"""

import argparse
import datetime
import json
import pathlib
import re
import sys

SKIP_DIRS = {'obj', 'bin', 'packages', '.svn', '.git', 'node_modules', 'TestResults'}
COMPILE_RE = re.compile(r'<Compile\s+Include\s*=\s*"([^"]+)"', re.IGNORECASE)


def iter_cs_files(sln_dir):
    for p in sln_dir.rglob('*.cs'):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        yield p


def collect_includes(sln_dir):
    """返回 (被引用的绝对路径集合, csproj 个数)。"""
    included = set()
    n_proj = 0
    for proj in sln_dir.rglob('*.csproj'):
        if any(part in SKIP_DIRS for part in proj.parts):
            continue
        n_proj += 1
        try:
            text = proj.read_text(encoding='utf-8-sig', errors='replace')
        except OSError:
            continue
        for rel in COMPILE_RE.findall(text):
            rel_path = rel.replace('\\', '/').strip()
            if not rel_path:
                continue
            cand = (proj.parent / rel_path).resolve()
            included.add(str(cand).lower())
    return included, n_proj


def main(argv=None):
    ap = argparse.ArgumentParser(description='verify every .cs is registered in a .csproj')
    ap.add_argument('--sln-dir', required=True)
    ap.add_argument('--scope', choices=('changed', 'all'), default='changed')
    ap.add_argument('--manifest', default='',
                    help='checkpoint manifest（读 changed_files / added_files）')
    ap.add_argument('--files', default='', help='逗号分隔的 .cs 相对路径（覆盖 manifest）')
    ap.add_argument('--project-root', default='', help='manifest 路径的解析基准，缺省=当前目录')
    ap.add_argument('--json-out', default='')
    ap.add_argument('--ignore', default='', help='逗号分隔的正则，命中相对路径即豁免')
    ap.add_argument('--quiet', action='store_true')
    args = ap.parse_args(argv)

    sln_dir = pathlib.Path(args.sln_dir).resolve()
    if not sln_dir.is_dir():
        print('[csproj] 目录不存在: %s' % sln_dir)
        return 2

    ignores = [re.compile(x.strip()) for x in args.ignore.split(',') if x.strip()]
    included, n_proj = collect_includes(sln_dir)

    base = pathlib.Path(args.project_root).resolve() if args.project_root else pathlib.Path.cwd()
    targets = []
    if args.files:
        targets = [x.strip() for x in args.files.split(',') if x.strip()]
        scope = 'changed'
    elif args.manifest:
        mpath = pathlib.Path(args.manifest)
        if not mpath.is_file():
            print('[csproj] manifest 不存在: %s' % mpath)
            return 2
        data = json.loads(mpath.read_text(encoding='utf-8-sig'))
        targets = list(data.get('changed_files') or []) + list(data.get('added_files') or [])
        scope = 'changed'
    elif args.scope == 'all':
        targets = [p.relative_to(base).as_posix() if p.is_relative_to(base) else str(p)
                   for p in iter_cs_files(sln_dir)]
        scope = 'all'
    else:
        print('[csproj] scope=changed 需要 --manifest 或 --files')
        return 2

    cs_files = []
    for rel in targets:
        rel_norm = str(rel).replace('\\', '/').strip()
        if not rel_norm.lower().endswith('.cs'):
            continue
        cand = pathlib.Path(rel_norm)
        if not cand.is_absolute():
            cand = base / rel_norm
        if not cand.is_file():
            continue
        cs_files.append(cand.resolve())
    cs_files = sorted(set(cs_files))

    missing = []
    ignored = []
    for p in cs_files:
        try:
            rel = p.relative_to(sln_dir).as_posix()
        except ValueError:
            rel = str(p)
        if str(p).lower() in included:
            continue
        hit = next((rx for rx in ignores if rx.search(rel)), None)
        if hit is not None:
            ignored.append(rel)
            continue
        missing.append(rel)

    result = {
        'sln_dir': str(sln_dir),
        'scope': scope,
        'checked_at': datetime.datetime.now().strftime('%Y-%m-%dT%H:%M'),
        'scanned_csproj': n_proj,
        'cs_total': len(cs_files),
        'covered': len(cs_files) - len(missing) - len(ignored),
        'ignored_count': len(ignored),
        'ignored': ignored,
        'missing_count': len(missing),
        'missing': missing,
        'rc': 0 if not missing else 1,
    }
    if args.json_out:
        out = pathlib.Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if not args.quiet:
        print('[csproj] scope=%s csproj=%d cs=%d covered=%d ignored=%d missing=%d' % (
            scope, n_proj, len(cs_files), result['covered'], len(ignored), len(missing)))
        for m in missing[:20]:
            print('[csproj] MISSING %s' % m)
    return result['rc']


if __name__ == '__main__':
    sys.exit(main())
