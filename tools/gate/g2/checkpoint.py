#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""checkpoint.py —— M2b Gate 2 节点级 checkpoint 与恢复演练（driver 侧，不改 state-apply 核心）

Gate 1 残留 3 的真实缺口（2026-12-08 实测修正）：
  · `checkpoints/02-04-step-3-team-code/manifest.json` 只有 sha，**没有 state 副本**
  · 13 个必检节点只覆盖 1 个
  · 没有任何 `restore` 通道
本脚本补齐三件事：可还原副本、每节点覆盖、`restore --dry-run` 演练。

命令：
  snapshot --project-root <root> --iteration <iid> --node <phase>/<step>
           [--run-root m2b-gate1] [--run-id G2-...] [--scan <path>]
  restore  --project-root <root> --iteration <iid> --node <phase>/<step>
           [--run-root m2b-gate1] --dry-run
  list     --project-root <root> [--run-root m2b-gate1] [--run-id ...]

约定：
  · checkpoint 目录 = `<skill>/runtime/<run-root>/runs/<run-id>/checkpoints/<phase>-<step>/`
    （**不带序号**，node-spec 可稳定引用；Gate 1 的 `02-04-...` 命名保留不冲突）
  · **缺省 run-id = 迭代 ID**（#104①）：node-spec 的 artifact 写作
    `runs/{iteration_id}/checkpoints/<phase>-<step>/manifest.json` ⇒ 直跑 snapshot 即命中，
    不再需要手工镜像目录；需保留多次运行证据时显式 `--run-id`
  · `manifest.json` = sha + 副本指针 + 变更集；`state.yaml.copy` / `ACTIVE.copy` = 可还原副本
    ★ #104②：变更集含 `changed_files`(M/R) / `added_files`(A) / `untracked_files`(?) /
      `change_set_all`(三者并集)；首行打印 `untracked=N added=N changed=N`
  · `restore` 缺 `--dry-run` 一律 rc=2 拒绝（只读纪律，与 `freeze-restore` 同口径）

退出码：0 成功；2 参数/只读拒绝；3 checkpoint 缺失或不可读。
"""

import argparse
import datetime
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def skill_root_of(root):
    return pathlib.Path(root) / '.codebuddy' / 'skills' / 'iteration-workflow'


def run_dir(skill_root, run_root, run_id):
    return skill_root / 'runtime' / run_root / 'runs' / run_id


def latest_run_id(skill_root, run_root):
    base = skill_root / 'runtime' / run_root / 'runs'
    if not base.is_dir():
        return ''
    cands = sorted([d.name for d in base.iterdir() if d.is_dir()])
    return cands[-1] if cands else ''


# ★ M2b 批次 1（#104②）：未纳管（svn `?`）条目噪声过滤 —— 这些目录下的 `?` 与变更集无关
NOISE_PARTS = {'.codebuddy', '.codex', '.claude', '.cursor', '.agents', '.git', '.svn',
               '.vs', 'node_modules', 'obj', 'bin', 'packages', 'dist', '__pycache__',
               'testresults', 'temp'}


def _is_noise(path):
    parts = [p.lower() for p in pathlib.PurePath(str(path).replace('\\', '/')).parts]
    return any(p in NOISE_PARTS for p in parts)


def change_set(root, scan_paths):
    """用 svn status --xml 取变更集；不可用时返回 (None, [], [], [], [], note)。

    ★ M2b 批次 1（#104②）：补收 `unversioned`（`?`）——
      未 `svn add` 的新文件此前被整体丢弃 ⇒ 变更集不含它，`04/step-4-csproj`
      的登记校验会把它当"不存在"而假绿（0003 实测 2 个未纳管 .cs）。
    """
    if not shutil.which('svn'):
        return None, [], [], [], [], 'svn 不可用'
    changed, added, untracked_files, untracked_dirs = [], [], [], []
    for target in scan_paths:
        try:
            proc = subprocess.run(['svn', 'status', '--xml', str(target)], capture_output=True,
                                  text=True, encoding='utf-8', errors='replace', timeout=180)
        except Exception as exc:
            return None, [], [], [], [], 'svn 调用失败: %s' % exc
        if proc.returncode != 0:
            return None, [], [], [], [], 'svn rc=%d' % proc.returncode
        try:
            tree = ET.fromstring(proc.stdout)
        except Exception as exc:
            return None, [], [], [], [], 'svn xml 解析失败: %s' % exc
        for entry in tree.iter('entry'):
            status = entry.find('wc-status')
            if status is None:
                continue
            item = str(status.get('item') or '')
            path = str(entry.get('path') or '').replace('\\', '/')
            if item in ('modified', 'replaced'):
                changed.append(path)
            elif item == 'added':
                added.append(path)
            elif item == 'unversioned':
                if _is_noise(path):
                    continue
                (untracked_dirs if pathlib.Path(path).is_dir() else untracked_files).append(path)
    return (True, sorted(set(changed)), sorted(set(added)),
            sorted(set(untracked_files)), sorted(set(untracked_dirs)), '')


def cmd_snapshot(args):
    root = pathlib.Path(args.project_root).resolve()
    skill = skill_root_of(root)
    run_root = args.run_root
    # ★ M2b 批次 1（#104①）：缺省 run-id = 迭代 ID。
    #   node-spec 的 artifact 写作 `runs/{iteration_id}/checkpoints/<phase>-<step>/manifest.json`
    #   ⇒ 直跑 checkpoint 即落在 node-spec 引用路径，不再需要手工镜像目录；
    #   需要保留多次运行的证据时显式传 `--run-id`。
    run_id = args.run_id or args.iteration
    state = skill / 'runtime' / ('%s.state.yaml' % args.iteration)
    active = skill / 'runtime' / 'ACTIVE'
    if not state.is_file():
        print('[checkpoint] state 不存在: %s' % state)
        return 3

    phase, _, step = args.node.partition('/')
    node_dir = run_dir(skill, run_root, run_id) / 'checkpoints' / ('%s-%s' % (phase, step))
    node_dir.mkdir(parents=True, exist_ok=True)

    shutil.copy2(state, node_dir / 'state.yaml.copy')
    active_copy = None
    if active.is_file():
        shutil.copy2(active, node_dir / 'ACTIVE.copy')
        active_copy = 'ACTIVE.copy'

    tasklist = root / 'docs' / 'iterations' / args.iteration / '04-开发任务清单.md'
    scan = args.scan.split(',') if args.scan else [str(root)]
    cs_ok, changed, added, untracked_files, untracked_dirs, cs_note = change_set(
        root, [s.strip() for s in scan if s.strip()])

    manifest = {
        'gate': 'M2b-Gate2',
        'run_id': run_id,
        'node': args.node,
        'node_dir': '%s-%s' % (phase, step),
        'iteration_id': args.iteration,
        'state_file': str(state),
        'state_sha256': sha256_file(state),
        'state_copy': 'state.yaml.copy',
        'active_sha256': sha256_file(active) if active.is_file() else '',
        'active_copy': active_copy,
        'tasklist_path': str(tasklist) if tasklist.is_file() else '',
        'tasklist_sha256': sha256_file(tasklist) if tasklist.is_file() else '',
        'change_set': 'svn' if cs_ok else 'unavailable',
        'change_set_note': cs_note,
        'changed_files': changed,
        'added_files': added,
        'untracked_files': untracked_files,
        'untracked_dirs': untracked_dirs,
        'untracked_count': len(untracked_files),
        'change_set_all': sorted(set(changed) | set(added) | set(untracked_files)),
        'at': datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
    }
    (node_dir / 'manifest.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    index_path = run_dir(skill, run_root, run_id) / 'checkpoints' / 'index.json'
    index = {'run_id': run_id, 'iteration_id': args.iteration, 'nodes': {}}
    if index_path.is_file():
        try:
            index = json.loads(index_path.read_text(encoding='utf-8-sig'))
        except Exception:
            pass
    index.setdefault('nodes', {})[args.node] = {
        'dir': '%s-%s' % (phase, step),
        'state_sha256': manifest['state_sha256'],
        'at': manifest['at'],
        'changed_count': len(changed),
        'added_count': len(added),
        'untracked_count': len(untracked_files),
    }
    index['updated_at'] = manifest['at']
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    # ★ #104②：首行强制输出「未纳管新增文件数」（消费方据此判断变更集是否可信）
    print('[checkpoint] untracked=%d added=%d changed=%d' % (
        len(untracked_files), len(added), len(changed)))
    print('[checkpoint] %s -> %s (change_set=%s)' % (
        args.node, node_dir, manifest['change_set']))
    return 0


def cmd_restore(args):
    if not args.dry_run:
        print('[checkpoint] 缺 --dry-run ⇒ 拒绝（只读纪律，同 freeze-restore）')
        return 2
    root = pathlib.Path(args.project_root).resolve()
    skill = skill_root_of(root)
    run_root = args.run_root
    run_id = args.run_id or args.iteration
    if not run_id:
        print('[checkpoint] 无可用 run（%s/runs 为空）' % run_root)
        return 3
    phase, _, step = args.node.partition('/')
    node_dir = run_dir(skill, run_root, run_id) / 'checkpoints' / ('%s-%s' % (phase, step))
    manifest_p = node_dir / 'manifest.json'
    if not manifest_p.is_file():
        print('[checkpoint] checkpoint 不存在: %s' % manifest_p)
        return 3
    manifest = json.loads(manifest_p.read_text(encoding='utf-8-sig'))

    report = {'run_id': run_id, 'node': args.node, 'dry_run': True, 'items': []}
    for label, cur, want, copy_name in (
            ('state', pathlib.Path(manifest['state_file']), manifest['state_sha256'],
             manifest.get('state_copy') or ''),
            ('ACTIVE', skill / 'runtime' / 'ACTIVE', manifest.get('active_sha256') or '',
             manifest.get('active_copy') or '')):
        cur_sha = sha256_file(cur) if cur.is_file() else ''
        if not cur.is_file():
            kind = 'missing'
        elif cur_sha == want:
            kind = 'unchanged'
        else:
            kind = 'changed'
        report['items'].append({'target': label, 'path': str(cur), 'kind': kind,
                                'current_sha256': cur_sha[:16], 'checkpoint_sha256': want[:16],
                                'restore_from': str(node_dir / copy_name) if copy_name else ''})

    snaps = sorted((skill / 'runtime' / 'snapshots').glob('state-apply-*%s*.bak' % args.iteration))
    report['fallback_snapshot'] = str(snaps[-1]) if snaps else ''

    print('[checkpoint] dry-run run=%s node=%s' % (run_id, args.node))
    for it in report['items']:
        print('  %-7s %-9s cur=%s ckpt=%s src=%s' % (
            it['target'], it['kind'], it['current_sha256'] or '-',
            it['checkpoint_sha256'] or '-', it['restore_from'] or '-'))
    print('  fallback snapshot: %s' % (report['fallback_snapshot'] or '-'))
    out = node_dir / 'restore-dry-run.json'
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return 0


def cmd_list(args):
    root = pathlib.Path(args.project_root).resolve()
    skill = skill_root_of(root)
    run_id = args.run_id or latest_run_id(skill, args.run_root)
    idx = run_dir(skill, args.run_root, run_id) / 'checkpoints' / 'index.json'
    if not idx.is_file():
        print('[checkpoint] 无 index: %s' % idx)
        return 3
    data = json.loads(idx.read_text(encoding='utf-8-sig'))
    nodes = data.get('nodes') or {}
    print('[checkpoint] run=%s nodes=%d' % (run_id, len(nodes)))
    for k in sorted(nodes):
        print('  %-32s %s' % (k, nodes[k].get('at')))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description='M2b gate node checkpoint (snapshot / restore --dry-run)')
    sub = ap.add_subparsers(dest='cmd', required=True)

    s = sub.add_parser('snapshot')
    s.add_argument('--project-root', required=True)
    s.add_argument('--iteration', required=True)
    s.add_argument('--node', required=True)
    s.add_argument('--run-root', default='m2b-gate1')
    s.add_argument('--run-id', default='')
    s.add_argument('--scan', default='')
    s.set_defaults(func=cmd_snapshot)

    r = sub.add_parser('restore')
    r.add_argument('--project-root', required=True)
    r.add_argument('--iteration', required=True)
    r.add_argument('--node', required=True)
    r.add_argument('--run-root', default='m2b-gate1')
    r.add_argument('--run-id', default='')
    r.add_argument('--dry-run', dest='dry_run', action='store_true', default=False)
    r.set_defaults(func=cmd_restore)

    l = sub.add_parser('list')
    l.add_argument('--project-root', required=True)
    l.add_argument('--run-root', default='m2b-gate1')
    l.add_argument('--run-id', default='')
    l.set_defaults(func=cmd_list)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
