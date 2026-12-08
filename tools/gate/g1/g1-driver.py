#!/usr/bin/env python3
"""Gate 1 driver：13 个必检节点的只读断言编排 + 证据落盘。

职责边界（M2b Gate 1 §6）：
  · 只读：调用项目侧 `state-apply.py resume --assert --ref <phase>/<step> --json`
  · 不执行业务步骤、不写 state/ACTIVE、不修改业务源码
  · 任一节点出现 fail ⇒ 立即 STOP（rc=2），不继续后续节点

用法（从任意目录；`--project-root` 指向 0003 这类实例根）：
  python tools/gate/g1/g1-driver.py --project-root <项目根> [--run-id <ID>]
                                    [--node 04/step-1-task-list] [--phases 04,05]
                                    [--state-apply <脚本路径>]

产出：<项目根>/.codebuddy/skills/iteration-workflow/runtime/m2b-gate1/runs/<run-id>/
        asserts/<phase>-<step>.json   （逐节点原始断言载荷）
        driver-summary.json           （汇总：ok / nodes / failed）
退出码：0 = 全部 pass（含 skipped 判定为预期的项）；2 = 存在 fail；1 = 运行错误。
"""

import argparse
import datetime
import json
import os
import pathlib
import subprocess
import sys

NODES = [
    '04/step-1-task-list',
    '04/step-1-5-review',
    '04/step-1-6-user-confirm',
    '04/step-3-team-code',
    '04/step-5-6-complexity-actual',
    '04/step-7-code-review',
    '05/step-0-baseline-05',
    '05/step-0-frontend-build',
    '05/step-0-5',
    '05/step-1-generate-cases',
    '05/step-3-execute',
    '05/step-3-5-real-link',
    '05/step-4-output',
]


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def run_assert(state_apply, ref, slow=False):
    argv = [sys.executable, '-X', 'utf8', str(state_apply), 'resume', '--assert',
            '--ref', ref, '--json']
    if slow:
        argv.append('--slow')
    proc = subprocess.run(argv, capture_output=True, text=True, encoding='utf-8', errors='replace')
    raw = (proc.stdout or '').strip()
    if not raw:
        return {'ok': False, 'error': 'no stdout', 'stderr': (proc.stderr or '')[:500]}
    try:
        return json.loads(raw)
    except Exception as exc:
        return {'ok': False, 'error': 'json parse failed: %s' % exc, 'raw': raw[:500]}


def criteria_view(payload):
    nxt = payload.get('next') if isinstance(payload.get('next'), dict) else {}
    node = payload.get('node_spec') or nxt.get('node_spec') or {}
    crits = payload.get('criteria') or nxt.get('exit_criteria') or nxt.get('criteria') or []
    out = {'ref': node.get('ref') or '', 'hash': node.get('hash') or '',
           'status': node.get('status') or '', 'criteria': []}
    for c in crits:
        out['criteria'].append({'id': c.get('id'), 'result': c.get('result'),
                                'tier': c.get('tier'), 'evidence': c.get('evidence', '')})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description='Gate 1 13-node read-only assertion driver')
    ap.add_argument('--project-root', required=True)
    ap.add_argument('--run-id', default='')
    ap.add_argument('--node', default='')
    ap.add_argument('--phases', default='')
    ap.add_argument('--keep-going', action='store_true',
                    help='遇 fail 不 STOP（仅用于基线扫描，不作为 Gate 1 通过证据）')
    ap.add_argument('--slow', action='store_true',
                    help='追加 slow 层断言（构建 / judge_json；耗时较长）')
    ap.add_argument('--state-apply', default='')
    args = ap.parse_args(argv)

    root = pathlib.Path(args.project_root).resolve()
    if args.state_apply:
        state_apply = pathlib.Path(args.state_apply).resolve()
    else:
        state_apply = root / '.codebuddy' / 'skills' / 'iteration-workflow' / 'scripts' / 'state-apply.py'
    if not state_apply.is_file():
        print('[driver] state-apply 不存在: %s' % state_apply)
        return 1

    run_id = args.run_id or ('G1-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    out_dir = root / '.codebuddy' / 'skills' / 'iteration-workflow' / 'runtime' / 'm2b-gate1' / 'runs' / run_id
    nodes = [args.node] if args.node else list(NODES)
    if args.phases:
        keep = [p.strip() for p in args.phases.split(',') if p.strip()]
        nodes = [n for n in nodes if n.split('/')[0] in keep]
    if not nodes:
        print('[driver] 无待断言节点')
        return 1

    summary = {'run_id': run_id, 'started_at': datetime.datetime.now().strftime('%Y-%m-%dT%H:%M'),
               'project_root': str(root), 'nodes': [], 'failed': [], 'stopped_at': ''}
    rc = 0
    for ref in nodes:
        payload = run_assert(state_apply, ref, slow=args.slow)
        view = criteria_view(payload)
        fails = [c for c in view['criteria'] if c['result'] == 'fail']
        name = ref.replace('/', '-')
        write_json(out_dir / 'asserts' / (name + '.json'),
                   {'at': datetime.datetime.now().strftime('%Y-%m-%dT%H:%M'),
                    'ref': ref, 'payload': payload})
        summary['nodes'].append({'ref': ref, 'node_spec': view,
                                 'pass': len([c for c in view['criteria'] if c['result'] == 'pass']),
                                 'fail': len(fails),
                                 'skipped': len([c for c in view['criteria'] if c['result'] == 'skipped']),
                                 'not_run': len([c for c in view['criteria'] if c['result'] == 'not_run'])})
        print('[driver] %-34s pass=%d fail=%d skipped=%d not_run=%d' % (
            ref, len([c for c in view['criteria'] if c['result'] == 'pass']), len(fails),
            len([c for c in view['criteria'] if c['result'] == 'skipped']),
            len([c for c in view['criteria'] if c['result'] == 'not_run'])))
        if fails:
            summary['failed'].extend({'ref': ref, 'criterion': c['id'], 'evidence': c['evidence']}
                                     for c in fails)
            summary['stopped_at'] = ref
            rc = 2
            if not args.keep_going:
                break

    summary['finished_at'] = datetime.datetime.now().strftime('%Y-%m-%dT%H:%M')
    summary['ok'] = (rc == 0 and not summary['failed'])
    write_json(out_dir / 'driver-summary.json', summary)
    print('[driver] summary=%s ok=%s' % (out_dir / 'driver-summary.json', summary['ok']))
    return rc


if __name__ == '__main__':
    sys.exit(main())
