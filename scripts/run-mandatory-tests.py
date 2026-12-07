#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run-mandatory-tests.py — validate-mandatory.py 的隔离回归（P0.1）。

用法（从项目根执行）:
  python scripts/run-mandatory-tests.py

机制:
  · 在 <skill>/runtime/mandatory-tests/ 下重建 state 夹具；
  · 对 scripts/validate-mandatory.py 逐用例跑 --json；
  · 不触碰真实 state/ACTIVE。

退出码: 0 = 全部通过；1 = 存在失败。
"""
import copy
import json
import os
import pathlib
import shutil
import subprocess
import sys

import yaml

os.environ.setdefault('PYTHONIOENCODING', 'utf-8')
try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

SELF = pathlib.Path(__file__).resolve()
SKILL = SELF.parents[1]
VALIDATOR = SKILL / 'scripts' / 'validate-mandatory.py'
TESTROOT = SKILL / 'runtime' / 'mandatory-tests'
IID = 'TEST-MANDATORY'

STEPS_04 = [
    'step-0-sql-gen',
    'step-0-sql-review',
    'step-0-sql-exec',
    'step-1-task-list',
    'step-1-5-review',
    'step-1-5x-cross-review',
    'step-1-6-user-confirm',
    'step-3-team-code',
    'step-4-csproj',
    'step-5-build',
    'step-5-6-complexity-actual',
    'step-6-spec',
    'step-7-code-review',
    'step-fix-1-register',
    'step-fix-1-5-handoff',
    'step-fix-2-code',
    'step-fix-3-build',
    'step-fix-4-regress',
    'step-fix-5-reclose',
]
FIX_04 = {
    'step-fix-1-register',
    'step-fix-1-5-handoff',
    'step-fix-2-code',
    'step-fix-3-build',
    'step-fix-4-regress',
    'step-fix-5-reclose',
}
NA_GREEN_04 = {
    'step-0-sql-gen',
    'step-0-sql-review',
    'step-0-sql-exec',
    'step-1-5x-cross-review',
}

STEPS_05 = [
    'step-0-baseline-05',
    'step-0-frontend-build',
    'step-0-5',
    'step-0-6-backend-sql-smoke',
    'step-1-generate-cases',
    'step-2-user-review',
    'step-3-execute',
    'step-3-5-real-link',
    'step-4-output',
    'step-fix-05-1-register',
    'step-fix-05-2-code',
    'step-fix-05-3-regress',
    'step-fix-05-4-reclose',
]
FIX_05 = {
    'step-fix-05-1-register',
    'step-fix-05-2-code',
    'step-fix-05-3-regress',
    'step-fix-05-4-reclose',
}

RESULTS = []


def say(message=''):
    print(message)


def check(name, condition, detail=''):
    RESULTS.append((name, bool(condition), detail))
    say('  {} {}  {}'.format('PASS' if condition else 'FAIL', name,
                             detail if not condition else ''))


def step(sid, mandatory, status='completed', reason=None, skip_reason=None):
    item = {
        'id': sid,
        'name': sid,
        'mandatory': mandatory,
        'status': status,
    }
    if reason is not None:
        item['reason'] = reason
    if skip_reason is not None:
        item['skip_reason'] = skip_reason
    return item


def state_text(phase, complexity, steps):
    data = {
        'version': 1,
        'iteration_id': IID,
        'iteration_status': 'in_progress',
        'complexity': complexity,
        'current_phase': phase,
        'phase_status': 'in_progress',
        'last_updated': '2026-12-06T12:00',
        'phase_steps': steps,
    }
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


def clean_04(complexity='🟡'):
    steps = []
    for sid in STEPS_04:
        if sid in FIX_04:
            steps.append(step(sid, False, 'skipped', skip_reason='未触发'))
        elif complexity == '🟢' and sid in NA_GREEN_04:
            steps.append(step(sid, True, 'not_applicable', reason='本轮无 SQL 变更'))
        elif sid in {'step-0-sql-gen', 'step-0-sql-review', 'step-0-sql-exec',
                     'step-4-csproj', 'step-5-build', 'step-6-spec'}:
            steps.append(step(sid, True, 'not_applicable', reason='本轮不适用'))
        else:
            steps.append(step(sid, True, 'completed'))
    return state_text('04', complexity, steps)


def clean_05():
    steps = []
    for sid in STEPS_05:
        if sid in FIX_05:
            steps.append(step(sid, False, 'skipped', skip_reason='未触发'))
        elif sid == 'step-2-user-review':
            steps.append(step(sid, False, 'skipped', skip_reason='用户未逐条审核'))
        else:
            steps.append(step(sid, True, 'completed'))
    return state_text('05', '🟡', steps)


def mutate(text, fn):
    data = yaml.safe_load(text)
    fn(data['phase_steps'])
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


def find(steps, sid):
    return next(item for item in steps if item['id'] == sid)


def run_case(name, text, expect_rc, predicate):
    TESTROOT.mkdir(parents=True, exist_ok=True)
    path = TESTROOT / (name.replace(' ', '-').replace('/', '-') + '.yaml')
    path.write_text(text, encoding='utf-8', newline='')
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR), '--root', str(SKILL),
         '--state', str(path), '--json'],
        capture_output=True, text=True, encoding='utf-8', cwd=str(SKILL))
    try:
        data = json.loads(proc.stdout)
    except Exception:
        data = {}
    ok = proc.returncode == expect_rc and predicate(data)
    detail = 'rc={} expected={} data={} stderr={}'.format(
        proc.returncode, expect_rc,
        json.dumps(data, ensure_ascii=False),
        (proc.stderr or '').strip()[:300])
    check(name, ok, detail)


def is_ok(data):
    return (data.get('ok') is True
            and not data.get('conflicts')
            and not data.get('missing_steps')
            and not data.get('duplicate_steps')
            and not data.get('unknown_steps')
            and not data.get('missing_table_rows'))


def has_conflict(sid, kind=None):
    def predicate(data):
        if data.get('ok') is not False:
            return False
        return any(item.get('step_id') == sid
                   and (kind is None or item.get('type') == kind)
                   for item in data.get('conflicts', []))
    return predicate


def has_missing(sid):
    return lambda data: sid in (data.get('missing_steps') or [])


def has_duplicate(sid):
    return lambda data: sid in (data.get('duplicate_steps') or [])


def has_unknown(sid):
    return lambda data: sid in (data.get('unknown_steps') or [])


def main():
    if TESTROOT.exists():
        shutil.rmtree(TESTROOT, ignore_errors=True)
    TESTROOT.mkdir(parents=True, exist_ok=True)

    base_04 = clean_04('🟡')
    base_04_green = clean_04('🟢')
    base_05 = clean_05()

    run_case('04 clean yellow', base_04, 0, is_ok)
    run_case('05 clean yellow', base_05, 0, is_ok)
    run_case('04 clean green N/A', base_04_green, 0, is_ok)

    def add_cumulative(steps):
        steps.append(step('step-1.1', True, 'completed'))
        steps.extend(yaml.safe_load(base_05)['phase_steps'])
    run_case('04 cumulative known steps', mutate(
        base_04, add_cumulative), 0, is_ok)

    run_case('04 step-1-6 mandatory false', mutate(
        base_04, lambda steps: find(steps, 'step-1-6-user-confirm').update(
            {'mandatory': False})), 1, has_conflict(
                'step-1-6-user-confirm', 'mandatory_conflict'))

    run_case('04 step-3-team-code mandatory false', mutate(
        base_04, lambda steps: find(steps, 'step-3-team-code').update(
            {'mandatory': False})), 1, has_conflict(
                'step-3-team-code', 'mandatory_conflict'))

    run_case('05 step-2-user-review mandatory true', mutate(
        base_05, lambda steps: find(steps, 'step-2-user-review').update(
            {'mandatory': True})), 1, has_conflict(
                'step-2-user-review', 'mandatory_conflict'))

    run_case('04 step-fix-2-code mandatory true', mutate(
        base_04, lambda steps: find(steps, 'step-fix-2-code').update(
            {'mandatory': True})), 1, has_conflict(
                'step-fix-2-code', 'mandatory_conflict'))

    run_case('04 missing step-5-build', mutate(
        base_04, lambda steps: steps.remove(find(steps, 'step-5-build'))),
        1, has_missing('step-5-build'))

    def duplicate_task_list(steps):
        steps.append(copy.deepcopy(find(steps, 'step-1-task-list')))
    run_case('04 duplicate step-1-task-list', mutate(
        base_04, duplicate_task_list), 1, has_duplicate('step-1-task-list'))

    def add_unknown(steps):
        steps.append(step('step-9-unknown', True, 'completed'))
    run_case('04 unknown step', mutate(base_04, add_unknown),
             1, has_unknown('step-9-unknown'))

    def drop_na_reason(steps):
        item = find(steps, 'step-0-sql-gen')
        item.pop('reason', None)
        item.pop('skip_reason', None)
    run_case('04 N/A missing reason', mutate(
        base_04_green, drop_na_reason), 1, has_conflict(
            'step-0-sql-gen', 'na_reason_missing'))

    def wrong_na_status(steps):
        find(steps, 'step-0-sql-gen')['status'] = 'pending'
    run_case('04 N/A wrong status', mutate(
        base_04_green, wrong_na_status), 1, has_conflict(
            'step-0-sql-gen', 'na_status_conflict'))

    def suffix_only(steps):
        find(steps, 'step-3-team-code')['id'] = 'step-3-team-code-02'
    run_case('04 运行时后缀替代 canonical id', mutate(
        base_04, suffix_only), 0, is_ok)

    def base_plus_suffix(steps):
        item = copy.deepcopy(find(steps, 'step-3-team-code'))
        item['id'] = 'step-3-team-code-02'
        steps.append(item)
    run_case('04 base+后缀共存不误报重复', mutate(
        base_04, base_plus_suffix), 0, is_ok)

    p01 = state_text('01', '🟡', [
        step('step-1.6-dir-diff', False, 'skipped', skip_reason='不适用'),
        step('step-2-7-estimate', True, 'completed'),
    ])
    run_case('01 缺表行不再兜底 true', p01, 0,
             lambda d: (d.get('ok') is True
                        and (d.get('table_missing_count') or 0) > 0
                        and not d.get('conflicts')))

    failures = [item for item in RESULTS if not item[1]]
    say('')
    say('RESULT: {} passed / {} failed (of {})'.format(
        len(RESULTS) - len(failures), len(failures), len(RESULTS)))
    for name, _, detail in failures:
        say('  FAILED: {}  {}'.format(name, detail))
    return 1 if failures else 0


if __name__ == '__main__':
    try:
        rc = main()
    finally:
        shutil.rmtree(TESTROOT, ignore_errors=True)
    sys.exit(rc)
