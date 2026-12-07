#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""validate-mandatory.py — P0.1 mandatory 唯一源校验（只读）。

用法（从项目根执行）:
  python scripts/validate-mandatory.py --root <skill-root> --state <state.yaml> [--json]

判据:
  · mandatory 值唯一源 = engine/flow/complexity-scoring.md §二
  · 阶段步骤清单 = engine/flow/phase-steps.md（仅用于确定当前阶段的步骤集合）
  · N/A 只表示 status=not_applicable，expected mandatory 仍为 true
  · 04/05 全步骤必须在 §二显式登记；其它阶段未登记按默认 true

退出码:
  0 = 无冲突
  1 = 有冲突 / 缺失 / 重复 / 未知步骤 / 04/05 表行缺失
  2 = 输入或解析错误
"""
import argparse
import json
import os
import pathlib
import re
import sys

os.environ.setdefault('PYTHONIOENCODING', 'utf-8')
try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

try:
    import yaml
except ImportError:
    yaml = None

SELF = pathlib.Path(__file__).resolve()
DEFAULT_ROOT = SELF.parents[1]
TABLE_ID_RE = re.compile(
    r'^\|\s*(step-(?:[0-9]+x?(?:\.[0-9]+)?|fix(?:-[0-9]+)?)(?:-[a-z0-9][a-z0-9.]*)+)\s*\|')
PHASE_HEAD_RE = re.compile(r'^##\s*阶段[^：:]*[：:]\s*(0[1-7])')
SUBSTEP_RE = re.compile(r'^step-[0-9]+\.[0-9]+$')
RUNTIME_SUFFIX_RE = re.compile(r'^(?P<base>.+)-\d{2}$')
STRICT_PHASES = {'04', '05', '07'}


class InputError(Exception):
    pass


def read_text(path):
    return pathlib.Path(path).read_text(encoding='utf-8-sig')


def norm_phase(value):
    if isinstance(value, bool):
        raise InputError('current_phase 不能是布尔值: %r' % value)
    if isinstance(value, int):
        text = str(value)
    else:
        text = str(value or '').strip()
    if not re.fullmatch(r'0?[1-7]', text):
        raise InputError('无法识别 current_phase: %r' % value)
    return text.zfill(2)


def norm_complexity(value):
    text = str(value or '').strip()
    low = text.lower()
    if '🟢' in text or '简单' in text or low in ('green', 'simple', 'easy'):
        return 'green'
    if '🟡' in text or '中等' in text or low in ('yellow', 'medium', 'normal'):
        return 'yellow'
    if '🔴' in text or '复杂' in text or low in ('red', 'complex', 'hard'):
        return 'red'
    raise InputError('无法识别 complexity: %r' % value)


def parse_phase_steps(root):
    path = root / 'engine' / 'flow' / 'phase-steps.md'
    if not path.is_file():
        raise InputError('phase-steps.md 不存在: %s' % path)
    phases = {}
    current = None
    for raw in read_text(path).splitlines():
        line = raw.strip()
        m = PHASE_HEAD_RE.match(line)
        if m:
            current = m.group(1)
            phases.setdefault(current, [])
            continue
        if re.match(r'^##\s', line):
            current = None
            continue
        if not current:
            continue
        m = TABLE_ID_RE.match(line)
        if m:
            sid = m.group(1)
            if sid not in phases[current]:
                phases[current].append(sid)
    if not phases:
        raise InputError('phase-steps.md 未解析出阶段步骤表')
    return phases


def parse_cell(cell):
    text = cell.strip()
    compact = text.replace(' ', '')
    if text.upper() == 'N/A' or 'N/A' in text.upper():
        return True, True
    if 'mandatory=true' in compact.lower() or text.lower() == 'true':
        return True, False
    if 'mandatory=false' in compact.lower() or text.lower() == 'false':
        return False, False
    raise InputError('无法解析 mandatory 单元格: %r' % cell)


def parse_mandatory_table(root):
    path = root / 'engine' / 'flow' / 'complexity-scoring.md'
    if not path.is_file():
        raise InputError('complexity-scoring.md 不存在: %s' % path)
    lines = read_text(path).splitlines()
    start = None
    for index, raw in enumerate(lines):
        if re.match(r'^##\s*二、', raw.strip()):
            start = index + 1
            break
    if start is None:
        raise InputError('complexity-scoring.md 未找到 §二')

    rows = {}
    for raw in lines[start:]:
        line = raw.strip()
        if re.match(r'^##\s', line):
            break
        if not line.startswith('|'):
            continue
        m = TABLE_ID_RE.match(line)
        if not m:
            continue
        sid = m.group(1)
        cells = [part.strip() for part in line.strip('|').split('|')]
        if len(cells) < 5:
            raise InputError('§二 表行列数不足: %s' % line)
        if sid in rows:
            raise InputError('§二 表重复步骤: %s' % sid)
        rows[sid] = {
            'name': cells[1],
            'green': parse_cell(cells[2]),
            'yellow': parse_cell(cells[3]),
            'red': parse_cell(cells[4]),
        }
    if not rows:
        raise InputError('§二 未解析出步骤行')
    return rows


def load_state(path):
    if yaml is None:
        raise InputError('PyYAML 不可用，无法解析 state')
    data = yaml.safe_load(read_text(path))
    if not isinstance(data, dict):
        raise InputError('state 不是映射: %s' % path)
    steps = data.get('phase_steps')
    if not isinstance(steps, list):
        raise InputError('state.phase_steps 缺失或不是列表')
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            raise InputError('phase_steps[%d] 不是映射' % index)
        sid = step.get('id')
        if not isinstance(sid, str) or not sid.strip():
            raise InputError('phase_steps[%d].id 缺失或非字符串' % index)
    return data


def bool_value(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in ('true', 'false'):
        return value.strip().lower() == 'true'
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='Validate phase_steps[].mandatory against complexity-scoring §二.')
    parser.add_argument('--root', default=str(DEFAULT_ROOT))
    parser.add_argument('--state', required=True)
    parser.add_argument('--json', action='store_true', dest='as_json')
    args = parser.parse_args(argv)

    try:
        root = pathlib.Path(args.root).resolve()
        state_path = pathlib.Path(args.state).resolve()
        if not state_path.is_file():
            raise InputError('state 文件不存在: %s' % state_path)

        phase_steps = parse_phase_steps(root)
        table = parse_mandatory_table(root)
        data = load_state(state_path)
        phase = norm_phase(data.get('current_phase'))
        complexity = norm_complexity(data.get('complexity'))
        if phase not in phase_steps:
            raise InputError('phase-steps.md 缺少阶段 %s' % phase)

        expected_ids = phase_steps[phase]
        current = {}
        for step in data['phase_steps']:
            current.setdefault(step['id'], []).append(step)

        known_ids = set(table)
        for ids in phase_steps.values():
            known_ids.update(ids)

        def _base_of(sid):
            m = RUNTIME_SUFFIX_RE.match(sid)
            return m.group('base') if m else None

        def _known(sid):
            return (sid in known_ids or bool(SUBSTEP_RE.match(sid))
                    or _base_of(sid) in known_ids)

        def entries_for(sid):
            """精确 id 优先；并列合并 `<sid>-NN` 运行时后缀条目（R2）。"""
            out = list(current.get(sid, []))
            out += [e for k, v in current.items()
                    if k != sid and _base_of(k) == sid for e in v]
            return out

        unknown_steps = sorted(sid for sid in current if not _known(sid))
        duplicate_steps = sorted(
            sid for sid in expected_ids if len(current.get(sid, [])) > 1)
        table_missing = [sid for sid in expected_ids if sid not in table]
        missing_table_rows = table_missing if phase in STRICT_PHASES else []

        conflicts = []
        missing_steps = []
        checked_steps = 0

        for sid in expected_ids:
            row = table.get(sid)
            checked_steps += 1
            if row is None:
                # 无表行 ⇒ 不比对 mandatory（不再兜底 true）；严格阶段已计入 missing_table_rows
                continue
            expected_mandatory, is_na = row[complexity]
            entries = entries_for(sid)
            if not entries:
                if expected_mandatory:
                    missing_steps.append(sid)
                continue

            step = entries[0]
            actual = bool_value(step.get('mandatory'))
            if actual is None:
                conflicts.append({
                    'type': 'mandatory_type',
                    'iteration_id': data.get('iteration_id'),
                    'phase': phase,
                    'step_id': sid,
                    'expected': expected_mandatory,
                    'actual': step.get('mandatory'),
                    'reason': 'mandatory 不是布尔值',
                })
            elif actual != expected_mandatory:
                conflicts.append({
                    'type': 'mandatory_conflict',
                    'iteration_id': data.get('iteration_id'),
                    'phase': phase,
                    'step_id': sid,
                    'expected': expected_mandatory,
                    'actual': actual,
                    'reason': 'mandatory 与 §二 不一致',
                })

            if is_na:
                status = step.get('status')
                if status != 'not_applicable':
                    conflicts.append({
                        'type': 'na_status_conflict',
                        'iteration_id': data.get('iteration_id'),
                        'phase': phase,
                        'step_id': sid,
                        'expected': 'not_applicable',
                        'actual': status,
                        'reason': 'N/A 步骤必须 status=not_applicable',
                    })
                reason = (step.get('reason') or step.get('skip_reason')
                          or step.get('not_applicable_reason'))
                if not isinstance(reason, str) or not reason.strip():
                    conflicts.append({
                        'type': 'na_reason_missing',
                        'iteration_id': data.get('iteration_id'),
                        'phase': phase,
                        'step_id': sid,
                        'expected': '非空 reason',
                        'actual': reason,
                        'reason': 'not_applicable 必须带 reason/skip_reason',
                    })

        ok = not (conflicts or missing_steps or duplicate_steps
                  or unknown_steps or missing_table_rows)
        result = {
            'ok': ok,
            'iteration_id': data.get('iteration_id'),
            'phase': phase,
            'complexity': data.get('complexity'),
            'checked_steps': checked_steps,
            'conflicts': conflicts,
            'missing_steps': missing_steps,
            'duplicate_steps': duplicate_steps,
            'unknown_steps': unknown_steps,
            'missing_table_rows': missing_table_rows,
            'table_missing_count': len(table_missing),
        }

        if args.as_json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print('RESULT: %s' % ('OK' if ok else 'BLOCK'))
            print('iteration_id: %s' % result['iteration_id'])
            print('phase: %s' % result['phase'])
            print('complexity: %s' % result['complexity'])
            print('checked_steps: %d' % result['checked_steps'])
            print('table_missing_count: %d' % result['table_missing_count'])
            for conflict in conflicts:
                print('MANDATORY_CONFLICT {step_id} expected={expected} actual={actual} ({reason})'.format(
                    **conflict))
            for sid in missing_steps:
                print('MISSING_STEP %s' % sid)
            for sid in duplicate_steps:
                print('DUPLICATE_STEP %s' % sid)
            for sid in unknown_steps:
                print('UNKNOWN_STEP %s' % sid)
            for sid in missing_table_rows:
                print('MISSING_TABLE_ROW %s' % sid)
        return 0 if ok else 1

    except InputError as exc:
        if args.as_json:
            print(json.dumps({'ok': False, 'errors': [str(exc)]},
                             ensure_ascii=False, indent=2))
        else:
            print('[ERR] ' + str(exc))
        return 2
    except Exception as exc:
        if args.as_json:
            print(json.dumps({'ok': False, 'errors': [repr(exc)]},
                             ensure_ascii=False, indent=2))
        else:
            print('[ERR] ' + repr(exc))
        return 2


if __name__ == '__main__':
    sys.exit(main())
