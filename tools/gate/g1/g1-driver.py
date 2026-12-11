#!/usr/bin/env python3
"""M2b gate driver：必检节点的只读断言编排 + 覆盖率硬断言 + 证据落盘。

职责边界（M2b Gate 1 §6 / Gate 2 §6.2）：
  · 只读：调用项目侧 `state-apply.py resume --assert --ref <phase>/<step> --json`
  · 不执行业务步骤、不写 state/ACTIVE、不修改业务源码
  · 任一节点出现 fail ⇒ 立即 STOP（rc=2），不继续后续节点
  · `--strict`（默认开）：除 fail 外，还要求每个节点
      status=configured / criteria>0 / not_run=0 / skipped=0；
    任一不满足 ⇒ 记 `coverage_gaps[]` 并以 rc=3 退出
    （Gate 1 教训：`ok` 只看 fail，`not_run`/`skipped` 会被静默放行）

Gate 2 变更（design/m2b-gate2-brief.md §6.2 / §6.3）：
  · `--run-root`：证据根参数化（默认 `m2b-gate1`，沿用口径；run_id 用 `G2-` 前缀区分）
  · `--nodes` / `--required`：节点集不再硬编码 13 个
      - `--nodes` 逗号分隔的 `<phase>/<step>` 列表
      - `--required <json>` 读 `{"nodes": ["04/step-1-task-list", ...]}` 清单
      - 两者都缺 ⇒ 回退 Gate 1 的 13 节点，并记 `nodes_source=fallback`（strict 下判缺口）
      ★ 实施偏差：brief §6.2 曾设想「从 state 的 phase_steps[mandatory=true] 取」，
        实测 2026-12-07-004 的 `phase_steps[]` 无 `node_spec_ref` 也无 `phase` 字段
        （62 条跨 01~07 平铺），无法可靠还原 `<phase>/<step>`，故改走显式清单。
  · `--iteration-id`：缺省读 `<skill>/runtime/ACTIVE` 首行
  · `--checkpoint`（默认开）：每节点断言前调 `tools/gate/g2/checkpoint.py snapshot`
  · summary 增 `assert_tiers` / `nodes_source` / `coverage_gaps` / `slow_*` / `checkpoints`

M2b 批次 1 变更（2026-12-11 · #105 / #104②）：
  · `#105`：state 步骤为 `not_applicable` ⇒ state-apply 全部判据记 `not_applicable`
      + `n/a(reason)`（slow 不执行）。driver 不再把该节点记 `skipped` 缺口，
      改为校验「理由非空」+「判据全 n/a」，并在 summary 落 `na_nodes[]` / `slow_na`。
  · `#104②`：checkpoint 成功后读 manifest，按生效变更集（`change_set_all`，缺省回落
      `changed_files`）判缺口：
        - `added_files` 非空且未进入生效变更集 ⇒ `change-set-added-not-changed`
        - `untracked_files` 含代码后缀（.cs/.csproj/.sln/.sql）⇒ `change-set-untracked-code`
      （未 `svn add` 的新 .cs 对 `04/step-4-csproj` 不可见 = 假绿）

用法（从任意目录；`--project-root` 指向 0003 这类实例根）：
  python tools/gate/g1/g1-driver.py --project-root <项目根> [--run-id G2-...]
                                    [--nodes 04/step-1-task-list,...] [--required <json>]
                                    [--phases 04,05] [--slow] [--no-strict]
                                    [--run-root m2b-gate1] [--state-apply <脚本路径>]

产出：<项目根>/.codebuddy/skills/iteration-workflow/runtime/<run-root>/runs/<run-id>/
        asserts/<phase>-<step>.json   （逐节点原始断言载荷）
        driver-summary.json           （汇总：ok / nodes / failed / coverage_gaps）
退出码：0 = 全部 pass 且无缺口；2 = 存在 fail；3 = 无 fail 但 strict 判定有缺口；1 = 运行错误。
"""

import argparse
import datetime
import json
import pathlib
import subprocess
import sys

# Gate 1 子集（仅 fallback；Gate 2 及以后用 --nodes / --required 显式声明）
DEFAULT_NODES = [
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


def now_minute():
    return datetime.datetime.now().strftime('%Y-%m-%dT%H:%M')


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


def run_checkpoint(checkpoint_py, root, iid, ref, run_root, run_id):
    argv = [sys.executable, '-X', 'utf8', str(checkpoint_py), 'snapshot',
            '--project-root', str(root), '--iteration', iid, '--node', ref,
            '--run-root', run_root, '--run-id', run_id]
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding='utf-8',
                              errors='replace', timeout=120)
    except Exception as exc:
        return {'ok': False, 'rc': -1, 'detail': '执行失败: %s' % exc}
    out = ((proc.stdout or '') + (proc.stderr or '')).strip().splitlines()
    return {'ok': proc.returncode == 0, 'rc': proc.returncode,
            'detail': (out[-1] if out else '')[:200]}


def criteria_view(payload):
    nxt = payload.get('next') if isinstance(payload.get('next'), dict) else {}
    node = payload.get('node_spec') or nxt.get('node_spec') or {}
    crits = payload.get('criteria') or nxt.get('exit_criteria') or nxt.get('criteria') or []
    out = {'ref': node.get('ref') or '', 'hash': node.get('hash') or '',
           'status': node.get('status') or '',
           'step_status': nxt.get('step_status') or '',
           'na_reason': nxt.get('na_reason') or '',
           'criteria': []}
    for c in crits:
        out['criteria'].append({'id': c.get('id'), 'result': c.get('result'),
                                'tier': c.get('tier'), 'evidence': c.get('evidence', '')})
    return out


def count_by(criteria, field, value):
    return len([c for c in criteria if str(c.get(field) or '') == value])


def gaps_for(ref, view):
    """覆盖率缺口：这些情况 Gate 1 会静默放行，Gate 2 必须记缺口。

    ★ M2b 批次 1（#105）：state 步骤为 `not_applicable` 时，判据全为 `not_applicable`
      （state-apply 不求值、不执行 slow 命令）。此时只校验「理由非空」与「判据一致」，
      不再把 `skipped` 记缺口 —— 否则零前端改动的 clean 样本恒 rc=3。
    """
    gaps = []
    status = view.get('status') or ''
    if status != 'configured':
        gaps.append({'ref': ref, 'kind': 'node-spec-' + (status or 'unknown'),
                     'detail': '节点定义不可用（configured 才是可用态）'})
        return gaps
    if not view['criteria']:
        gaps.append({'ref': ref, 'kind': 'no-criteria',
                     'detail': 'node-spec 未声明任何 exit_criteria'})
    na = count_by(view['criteria'], 'result', 'not_applicable')
    if str(view.get('step_status') or '') == 'not_applicable':
        if not str(view.get('na_reason') or '').strip():
            gaps.append({'ref': ref, 'kind': 'na-no-reason',
                         'detail': 'state 步骤为 not_applicable 但缺 reason（N/A 必须带理由）'})
        if na != len(view['criteria']):
            gaps.append({'ref': ref, 'kind': 'na-criteria-mismatch',
                         'detail': 'state=N/A 但仅 %d/%d 条判据记 not_applicable'
                                   % (na, len(view['criteria']))})
        return gaps
    if na:
        gaps.append({'ref': ref, 'kind': 'na-without-state',
                     'detail': '%d 条判据记 not_applicable，但 state 步骤非 not_applicable' % na})
    n_not_run = count_by(view['criteria'], 'result', 'not_run')
    n_skip = count_by(view['criteria'], 'result', 'skipped')
    if n_not_run:
        gaps.append({'ref': ref, 'kind': 'not_run',
                     'detail': '%d 条判据未在本层求值' % n_not_run})
    if n_skip:
        gaps.append({'ref': ref, 'kind': 'skipped',
                     'detail': '%d 条判据被跳过（多为证据文件缺失）' % n_skip})
    return gaps


# #104②：未纳管新增文件若属代码面，变更集不可信（04/step-4-csproj 会假绿）
CODE_SUFFIXES = ('.cs', '.csproj', '.sln', '.sql')


def checkpoint_manifest_path(skill_root, run_root, run_id, ref):
    phase, _, step = ref.partition('/')
    return (pathlib.Path(skill_root) / 'runtime' / run_root / 'runs' / run_id
            / 'checkpoints' / ('%s-%s' % (phase, step)) / 'manifest.json')


def change_set_gaps(ref, manifest_path):
    """按 checkpoint manifest 判「变更集是否可信」（#104②）。

    · `added_files` 非空且未进入生效变更集（`change_set_all`，缺该字段回落 `changed_files`）
      ⇒ gap `change-set-added-not-changed`（对应 #104 的「added>0 且 changed 不含」判据）
    · `untracked_files` 含代码后缀 ⇒ gap `change-set-untracked-code`
      （未 `svn add` 的新 .cs 对 csproj 登记校验不可见 = 假绿）
    """
    gaps, info = [], {}
    p = pathlib.Path(manifest_path)
    if not p.is_file():
        return gaps, info
    try:
        data = json.loads(p.read_text(encoding='utf-8-sig'))
    except Exception as exc:
        return [{'ref': ref, 'kind': 'checkpoint-manifest-unreadable',
                 'detail': str(exc)[:160]}], info
    norm = lambda xs: [str(x).replace('\\', '/') for x in (xs or [])]
    changed = norm(data.get('changed_files'))
    added = norm(data.get('added_files'))
    untracked = norm(data.get('untracked_files'))
    effective = norm(data.get('change_set_all')) or changed
    eff = set(effective)
    added_only = [x for x in added if x not in eff]
    if added_only:
        gaps.append({'ref': ref, 'kind': 'change-set-added-not-changed',
                     'detail': 'added=%d 未进入生效变更集（样本: %s）'
                               % (len(added_only), ', '.join(added_only[:3]))})
    code_untracked = [x for x in untracked if x.lower().endswith(CODE_SUFFIXES)]
    if code_untracked:
        gaps.append({'ref': ref, 'kind': 'change-set-untracked-code',
                     'detail': '未纳管代码文件 %d 个（样本: %s）'
                               % (len(code_untracked), ', '.join(code_untracked[:3]))})
    info = {'changed': len(changed), 'added': len(added), 'untracked': len(untracked),
            'change_set': len(effective), 'untracked_code': len(code_untracked)}
    return gaps, info


def resolve_nodes(args):
    """返回 (nodes, nodes_source)。"""
    if args.nodes:
        return [n.strip() for n in args.nodes.split(',') if n.strip()], 'cli'
    if args.required:
        data = json.loads(pathlib.Path(args.required).read_text(encoding='utf-8-sig'))
        nodes = data.get('nodes') if isinstance(data, dict) else data
        return [str(n).strip() for n in (nodes or []) if str(n).strip()], 'required-file'
    return list(DEFAULT_NODES), 'fallback'


def read_active_iid(skill_root):
    p = skill_root / 'runtime' / 'ACTIVE'
    if not p.is_file():
        return ''
    lines = [x.strip() for x in p.read_text(encoding='utf-8', errors='replace').splitlines()]
    iid = lines[0] if lines else ''
    return '' if iid in ('', 'none') else iid


def main(argv=None):
    ap = argparse.ArgumentParser(description='M2b gate read-only assertion driver')
    ap.add_argument('--project-root', required=True)
    ap.add_argument('--run-id', default='')
    ap.add_argument('--run-root', default='m2b-gate1',
                    help='证据根目录名（相对 <skill>/runtime/；默认 m2b-gate1，Gate 2 沿用）')
    ap.add_argument('--nodes', default='', help='逗号分隔的 <phase>/<step> 列表')
    ap.add_argument('--required', default='', help='必检节点清单 JSON（{"nodes": [...]})')
    ap.add_argument('--expect-nodes', type=int, default=0,
                    help='期望节点数；实际数不符即记 nodes-count-mismatch 缺口')
    ap.add_argument('--phases', default='')
    ap.add_argument('--iteration-id', default='', help='默认读 <skill>/runtime/ACTIVE 首行')
    ap.add_argument('--keep-going', action='store_true',
                    help='遇 fail 不 STOP（仅用于基线扫描，不作为通过证据）')
    ap.add_argument('--slow', action='store_true',
                    help='追加 slow 层断言（构建 / 真链路 / judge_json；耗时较长）')
    ap.add_argument('--strict', dest='strict', action='store_true', default=True,
                    help='覆盖率硬断言（默认开）')
    ap.add_argument('--no-strict', dest='strict', action='store_false',
                    help='关闭覆盖率硬断言（仅诊断用，不得作为通过证据）')
    ap.add_argument('--checkpoint', dest='checkpoint', action='store_true', default=True,
                    help='每节点断言前落 checkpoint（默认开）')
    ap.add_argument('--no-checkpoint', dest='checkpoint', action='store_false')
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

    skill_root = state_apply.parent.parent
    checkpoint_py = pathlib.Path(__file__).resolve().parent.parent / 'g2' / 'checkpoint.py'
    iid = args.iteration_id or read_active_iid(skill_root)

    # ★ #104①：缺省 run-id = 迭代 ID（与 node-spec 的 `{iteration_id}` 路径口径一致；
    #   需要保留多次运行的证据时显式传 --run-id）
    run_id = args.run_id or iid or ('G2-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    out_dir = skill_root / 'runtime' / args.run_root / 'runs' / run_id
    nodes, nodes_source = resolve_nodes(args)
    if args.phases:
        keep = [p.strip() for p in args.phases.split(',') if p.strip()]
        nodes = [n for n in nodes if n.split('/')[0] in keep]
    if not nodes:
        print('[driver] 无待断言节点')
        return 1

    summary = {'run_id': run_id, 'gate': 'M2b-Gate2', 'started_at': now_minute(),
               'project_root': str(root), 'iteration_id': iid, 'run_root': args.run_root,
               'nodes_source': nodes_source, 'strict': args.strict,
               'slow': args.slow, 'assert_tiers': ['fast', 'slow'] if args.slow else ['fast'],
               'nodes': [], 'failed': [], 'coverage_gaps': [], 'checkpoints': [],
               'change_sets': [], 'na_nodes': [],
               'slow_pass': 0, 'slow_not_run': 0, 'slow_skipped': 0, 'slow_na': 0,
               'stopped_at': ''}

    if args.strict and nodes_source == 'fallback':
        summary['coverage_gaps'].append({'ref': '-', 'kind': 'nodes-source-fallback',
                                         'detail': '未提供 --nodes/--required，回退 Gate 1 的 13 节点'})
    if args.expect_nodes and args.expect_nodes != len(nodes):
        summary['coverage_gaps'].append({'ref': '-', 'kind': 'nodes-count-mismatch',
                                         'detail': '期望 %d，实际 %d' % (args.expect_nodes, len(nodes))})

    rc = 0
    for ref in nodes:
        if args.checkpoint:
            if checkpoint_py.is_file():
                ck = run_checkpoint(checkpoint_py, root, iid, ref, args.run_root, run_id)
            else:
                ck = {'ok': None, 'rc': None, 'detail': 'checkpoint.py 不存在（WBS4 前为预期）'}
            ck['node'] = ref
            summary['checkpoints'].append(ck)
            if ck.get('ok') is False:
                summary['coverage_gaps'].append({'ref': ref, 'kind': 'checkpoint-failed',
                                                 'detail': str(ck.get('detail'))[:160]})
            elif ck.get('ok') is True:
                mpath = checkpoint_manifest_path(skill_root, args.run_root, run_id, ref)
                cgaps, cinfo = change_set_gaps(ref, mpath)
                ck['change_set'] = cinfo
                summary['change_sets'].append({'ref': ref, 'manifest': str(mpath), **cinfo})
                if args.strict:
                    summary['coverage_gaps'].extend(cgaps)
                if cinfo:
                    print('[driver] %-34s changed=%d added=%d untracked=%d (untracked_code=%d)' % (
                        ref, cinfo.get('changed', 0), cinfo.get('added', 0),
                        cinfo.get('untracked', 0), cinfo.get('untracked_code', 0)))

        payload = run_assert(state_apply, ref, slow=args.slow)
        view = criteria_view(payload)
        fails = [c for c in view['criteria'] if c['result'] == 'fail']
        name = ref.replace('/', '-')
        write_json(out_dir / 'asserts' / (name + '.json'),
                   {'at': now_minute(), 'ref': ref, 'payload': payload})

        summary['nodes'].append({'ref': ref, 'node_spec': view,
                                 'step_status': view.get('step_status') or '',
                                 'pass': count_by(view['criteria'], 'result', 'pass'),
                                 'fail': len(fails),
                                 'skipped': count_by(view['criteria'], 'result', 'skipped'),
                                 'not_run': count_by(view['criteria'], 'result', 'not_run'),
                                 'na': count_by(view['criteria'], 'result', 'not_applicable')})
        if str(view.get('step_status') or '') == 'not_applicable':
            summary['na_nodes'].append({'ref': ref, 'reason': view.get('na_reason') or ''})
        for c in view['criteria']:
            if str(c.get('tier') or '') != 'slow':
                continue
            if c['result'] == 'pass':
                summary['slow_pass'] += 1
            elif c['result'] == 'not_run':
                summary['slow_not_run'] += 1
            elif c['result'] == 'skipped':
                summary['slow_skipped'] += 1
            elif c['result'] == 'not_applicable':
                summary['slow_na'] += 1

        print('[driver] %-34s pass=%d fail=%d skipped=%d not_run=%d na=%d' % (
            ref, count_by(view['criteria'], 'result', 'pass'), len(fails),
            count_by(view['criteria'], 'result', 'skipped'),
            count_by(view['criteria'], 'result', 'not_run'),
            count_by(view['criteria'], 'result', 'not_applicable')))

        if args.strict:
            summary['coverage_gaps'].extend(gaps_for(ref, view))

        if fails:
            summary['failed'].extend({'ref': ref, 'criterion': c['id'], 'evidence': c['evidence']}
                                     for c in fails)
            summary['stopped_at'] = ref
            rc = 2
            if not args.keep_going:
                break

    summary['finished_at'] = now_minute()
    summary['gaps_count'] = len(summary['coverage_gaps'])
    summary['ok'] = (rc == 0 and not summary['failed'] and not summary['coverage_gaps'])
    if rc == 0 and summary['coverage_gaps']:
        rc = 3
    write_json(out_dir / 'driver-summary.json', summary)
    print('[driver] summary=%s ok=%s gaps=%d' % (out_dir / 'driver-summary.json',
                                                 summary['ok'], summary['gaps_count']))
    for g in summary['coverage_gaps'][:10]:
        print('[driver] GAP %-28s %s | %s' % (g.get('ref'), g.get('kind'), g.get('detail')))
    return rc


if __name__ == '__main__':
    sys.exit(main())
