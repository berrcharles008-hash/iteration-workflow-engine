#!/usr/bin/env python3
"""Validate node-spec definition files (M1).

Usage:
  python scripts/validate-node-spec.py [--root <skill-root>] [--json] [paths...]

Default scan: <skill-root>/engine/flow/node-spec/**/*.yaml
Exit: 0 = no errors, 1 = validation errors, 2 = usage/IO error.
"""

import argparse
import hashlib
import json
import pathlib
import re
import sys

try:
    import yaml
except ImportError:
    yaml = None

SELF = pathlib.Path(__file__).resolve()
DEFAULT_ROOT = SELF.parents[1]
NODE_SPEC_RE = re.compile(r'^(0[1-7])/([A-Za-z0-9][A-Za-z0-9._-]*)$')
CHECKS = ('file_exists', 'has_headings', 'cmd_zero', 'cmd_exit', 'judge_json', 'yaml_field', 'json_has')
FAST_CMD_SCRIPTS = (
    'doc_lint.py', 'validate-state.py', 'validate-artifacts.py',
    'check-03-page-tables.py', 'check-05-render-list.py', 'check-s1-anchors.py',
    # Gate 2（2026-12-08）：与 state-apply.py 的 FAST_CMD_SCRIPTS 保持同一清单
    'check-csproj-include.py',
    # Gate 3（2026-12-08）：证据 JSON 取值断言（#100 两段式 / 写库回滚证据）
    'check-evidence.py',
    # M2b 批次 4（2026-12-12 B-1 判据硬化）：state-apply 白名单已加、本清单漏加
    # ⇒ `04/step-3-team-code` 的 `ec-added-files` 被判「未命中白名单」（ERR 1，2026-12-13 实测）
    'check-added-files.py',
)
TOP_KEYS = ('step_id', 'version', 'artifact', 'exit_criteria', 'pack_inputs')


def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def node_spec_hash(spec):
    return hashlib.sha256(canonical_json(spec).encode('utf-8')).hexdigest()[:8]


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def validate_one(root, path):
    errors = []
    info = {'path': str(path), 'step_id': '', 'hash': '', 'criteria': 0, 'inputs': 0}
    rel = path.relative_to(root / 'engine' / 'flow' / 'node-spec').as_posix()
    m = NODE_SPEC_RE.match(rel[:-5] if rel.endswith('.yaml') else rel)
    if not m:
        errors.append('路径不符合 <phase>/<step-id>.yaml: ' + rel)
        return info, errors
    phase, stem = m.group(1), m.group(2)
    try:
        text = path.read_text(encoding='utf-8').lstrip('\ufeff')
        spec = yaml.safe_load(text) if yaml else None
    except Exception as exc:
        errors.append('解析失败: %s (%s)' % (path, exc))
        return info, errors
    if not isinstance(spec, dict):
        errors.append('定义不是映射: ' + str(path))
        return info, errors
    info['hash'] = node_spec_hash(spec)
    for key in spec:
        if key not in TOP_KEYS:
            errors.append('未知顶层键: ' + str(key))
    step_id = spec.get('step_id')
    if not isinstance(step_id, str) or not step_id:
        errors.append('step_id 缺失或非字符串')
    else:
        info['step_id'] = step_id
        if step_id != stem:
            errors.append('step_id 与文件名不一致: %s != %s' % (step_id, stem))
        phase_doc = root / 'engine' / 'flow' / ('phase-%s.md' % phase)
        if not phase_doc.is_file():
            errors.append('阶段文档不存在: ' + str(phase_doc))
        else:
            body = phase_doc.read_text(encoding='utf-8')
            if not re.search(r'(?<![A-Za-z0-9_.-])' + re.escape(step_id) + r'(?![A-Za-z0-9_.-])', body):
                errors.append('step_id 未出现在 %s: %s' % (phase_doc.name, step_id))
    version = spec.get('version')
    if not is_int(version) or version < 1:
        errors.append('version 必须是 >=1 的整数')
    artifact = spec.get('artifact')
    if artifact is not None and (not isinstance(artifact, str) or not artifact.strip()):
        errors.append('artifact 必须是非空字符串')
    criteria = spec.get('exit_criteria')
    if criteria is not None:
        if not isinstance(criteria, list):
            errors.append('exit_criteria 必须是列表')
        else:
            info['criteria'] = len(criteria)
            seen = set()
            for idx, item in enumerate(criteria):
                where = 'exit_criteria[%d]' % idx
                if not isinstance(item, dict):
                    errors.append(where + ' 不是映射')
                    continue
                cid = item.get('id')
                if not isinstance(cid, str) or not cid:
                    errors.append(where + '.id 缺失或非字符串')
                elif cid in seen:
                    errors.append(where + '.id 重复: ' + cid)
                else:
                    seen.add(cid)
                desc = item.get('desc')
                if not isinstance(desc, str) or not desc.strip():
                    errors.append(where + '.desc 缺失或为空')
                check = item.get('check')
                if check not in CHECKS:
                    errors.append(where + '.check 不在白名单: ' + str(check))
                tier = item.get('tier')
                if tier is not None and tier not in ('fast', 'slow'):
                    errors.append(where + '.tier 必须是 fast/slow')
                args = item.get('args')
                if args is not None and not isinstance(args, dict):
                    errors.append(where + '.args 必须是映射')
                eff_tier = tier or ('slow' if check == 'cmd_zero' else 'fast')
                if check == 'cmd_zero' and eff_tier == 'fast':
                    cmd = str((args or {}).get('cmd') or '')
                    hit = [s for s in FAST_CMD_SCRIPTS if s in cmd]
                    if not hit:
                        errors.append(where + ' fast cmd_zero 未命中脚本白名单')
    packs = spec.get('pack_inputs')
    if packs is not None:
        if not isinstance(packs, list):
            errors.append('pack_inputs 必须是列表')
        else:
            info['inputs'] = len(packs)
            for idx, item in enumerate(packs):
                where = 'pack_inputs[%d]' % idx
                if not isinstance(item, dict):
                    errors.append(where + ' 不是映射')
                    continue
                p = item.get('path')
                if not isinstance(p, str) or not p.strip():
                    errors.append(where + '.path 缺失或为空')
                anchor = item.get('anchor')
                if anchor is not None and not isinstance(anchor, str):
                    errors.append(where + '.anchor 必须是字符串或 null')
                ml = item.get('max_lines')
                if ml is not None and (not is_int(ml) or ml < 0):
                    errors.append(where + '.max_lines 必须是非负整数')
    return info, errors


def main(argv=None):
    ap = argparse.ArgumentParser(description='Validate node-spec YAML files.')
    ap.add_argument('--root', default=str(DEFAULT_ROOT))
    ap.add_argument('--json', action='store_true', dest='as_json')
    ap.add_argument('paths', nargs='*')
    args = ap.parse_args(argv)
    if yaml is None:
        print('PyYAML 不可用，无法校验')
        return 2
    root = pathlib.Path(args.root).resolve()
    base = root / 'engine' / 'flow' / 'node-spec'
    if args.paths:
        paths = [pathlib.Path(p).resolve() for p in args.paths]
    elif base.is_dir():
        paths = sorted(base.rglob('*.yaml'))
    else:
        print('node-spec 目录不存在: ' + str(base))
        return 1
    if not paths:
        print('未找到 node-spec 文件: ' + str(base))
        return 1
    results = []
    total_err = 0
    for path in paths:
        info, errors = validate_one(root, path)
        total_err += len(errors)
        results.append({'file': info, 'errors': errors})
        if not args.as_json:
            tag = 'OK ' if not errors else 'ERR'
            print('%s %s  hash=%s  criteria=%d  inputs=%d' % (
                tag, info['path'], info['hash'] or '-', info['criteria'], info['inputs']))
            for e in errors:
                print('    - ' + e)
    if args.as_json:
        print(json.dumps({'ok': total_err == 0, 'errors': total_err,
                          'files': results}, ensure_ascii=False, indent=2))
    else:
        print('RESULT: %d file(s), %d error(s)' % (len(paths), total_err))
    return 0 if total_err == 0 else 1


if __name__ == '__main__':
    sys.exit(main())