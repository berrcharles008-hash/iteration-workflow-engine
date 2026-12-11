#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check-sql-scripts.py — 04 SQL 三节点的证据校验器（M2b 批次 2 · 2.1，2026-12-11）

为什么需要它：`step-0-sql-gen/review/exec` 的证据是脚本清单 + 审查结论 + 执行/回滚两段，
`file_exists` 与 `json_has` 都只看「有没有」，无法区分「脚本生成了」与「脚本可回滚可重跑」。

用法:
  python scripts/check-sql-scripts.py --mode gen    --file <04-sql-gen.json>    --project-root .
  python scripts/check-sql-scripts.py --mode review --file <04-sql-review.json> --project-root .
  python scripts/check-sql-scripts.py --mode exec   --file <04-sql-exec.json>   --project-root .

证据 JSON 契约（由 04 Step 0 落盘，字段名固定）:

  gen   : {"generated": <int>, "scripts": [{"path": "sql/x.sql", "kind": "ddl|dml",
            "target_db": "<库名>", "idempotent": <bool>}]}
  review: {"items": [{"id": "R1", "result": "pass|warn|fail"}], "failed_count": <int>,
           "conclusion": "pass|fail"}
  exec  : {"executed": <int>, "failed": <int>,
           "idempotency": {"rerun_rc": <int>},
           "rollback": {"restored": <bool>, "rows_before": <int>, "rows_after": <int>}}

校验内容:
  gen    · 清单内脚本在项目根下真实存在且非空；`generated` 与清单条数一致
         · 每个脚本头 30 行内声明目标库（`-- 目标库` / `target_db`）
         · DML 脚本必须可重复执行（幂等标记：MERGE / WHEN NOT MATCHED / IF NOT EXISTS /
           ON DUPLICATE / DELETE…WHERE / UPDATE…WHERE）
  review · `failed_count` 与 items 中 fail 条数一致；`conclusion` 与 failed_count 自洽
         · 独立复扫脚本：DELETE/UPDATE 缺 WHERE ⇒ fail；无回滚段（`-- 回滚` / ROLLBACK）⇒ fail
         · 与 gen 清单比对：脚本集合不一致 ⇒ fail（防「审了另一批文件」）
  exec   · `executed >= 1`、`failed == 0`
         · **回滚段**：`rollback.restored == true` 且 `rows_before == rows_after`
         · **幂等段**：`idempotency.rerun_rc == 0`（同批脚本二次执行不报错）
         · `executed` 与 gen 中 DML 条数一致（防「跑了别的脚本」）

退出码: 0 = 通过；1 = 校验失败；2 = 参数 / 文件 / JSON 错误。
"""
import argparse
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

HEADER_LINES = 30
IDEMPOTENT_RE = re.compile(
    r'(MERGE\s+INTO|WHEN\s+NOT\s+MATCHED|IF\s+NOT\s+EXISTS|ON\s+DUPLICATE\s+KEY|'
    r'DELETE\s+.*\s+WHERE|UPDATE\s+.*\s+WHERE)', re.I | re.S)
ROLLBACK_RE = re.compile(r'(--\s*回滚|ROLLBACK|回滚脚本|回滚语句)', re.I)
DB_MARK_RE = re.compile(r'(--\s*目标库|目标库\s*[:：]|target_db)', re.I)
NO_WHERE_RE = re.compile(r'^\s*(DELETE\s+FROM|UPDATE)\b(?![^;]*\bWHERE\b)', re.I | re.M)


def load_json(path):
    with open(path, 'r', encoding='utf-8-sig') as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError('证据 JSON 顶层必须是对象')
    return data


def read_text(path, limit_lines=0):
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        if limit_lines:
            return ''.join([next(f, '') for _ in range(limit_lines)])
        return f.read()


def fail(reasons, msg):
    reasons.append(msg)


def check_scripts(reasons, project_root, scripts, generated=None):
    """公共：脚本存在 / 非空 / 目标库声明 / DML 幂等；返回 DML 路径清单。"""
    if not isinstance(scripts, list) or not scripts:
        fail(reasons, 'scripts 为空或非列表')
        return []
    if generated is not None and generated != len(scripts):
        fail(reasons, 'generated=%s 与清单条数 %d 不一致' % (generated, len(scripts)))
    dml = []
    seen = set()
    for i, item in enumerate(scripts):
        if not isinstance(item, dict):
            fail(reasons, 'scripts[%d] 不是对象' % i)
            continue
        rel = str(item.get('path') or '').replace('\\', '/')
        if not rel:
            fail(reasons, 'scripts[%d].path 缺失' % i)
            continue
        if rel in seen:
            fail(reasons, 'scripts 重复登记: ' + rel)
        seen.add(rel)
        kind = str(item.get('kind') or '').lower()
        if kind not in ('ddl', 'dml'):
            fail(reasons, '%s: kind 必须是 ddl/dml（实际 %r）' % (rel, item.get('kind')))
        p = os.path.join(project_root, rel)
        if not os.path.isfile(p):
            fail(reasons, '脚本不存在: ' + rel)
            continue
        if os.path.getsize(p) == 0:
            fail(reasons, '脚本为空: ' + rel)
            continue
        head = read_text(p, HEADER_LINES)
        if not DB_MARK_RE.search(head):
            fail(reasons, '%s: 头 %d 行内无目标库声明' % (rel, HEADER_LINES))
        if kind == 'dml':
            dml.append(rel)
            if not IDEMPOTENT_RE.search(read_text(p)):
                fail(reasons, '%s: DML 无幂等标记（MERGE / IF NOT EXISTS / …WHERE）' % rel)
    return dml


def mode_gen(data, project_root):
    reasons = []
    scripts = data.get('scripts')
    dml = check_scripts(reasons, project_root, scripts, data.get('generated'))
    return reasons, {'mode': 'gen', 'scripts': len(scripts or []), 'dml': len(dml)}


def mode_review(data, project_root, gen_path):
    reasons = []
    items = data.get('items')
    if not isinstance(items, list) or not items:
        fail(reasons, 'items 为空或非列表')
        n_fail = 0
    else:
        n_fail = len([x for x in items if str((x or {}).get('result') or '').lower() == 'fail'])
        for i, item in enumerate(items):
            r = str((item or {}).get('result') or '').lower()
            if r not in ('pass', 'warn', 'fail'):
                fail(reasons, 'items[%d].result 只能是 pass/warn/fail（实际 %r）' % (i, r))
            if not str((item or {}).get('id') or '').strip():
                fail(reasons, 'items[%d].id 缺失' % i)
    declared = data.get('failed_count')
    if declared != n_fail:
        fail(reasons, 'failed_count=%s 与 items 中 fail 条数 %d 不一致' % (declared, n_fail))
    concl = str(data.get('conclusion') or '').lower()
    if concl not in ('pass', 'fail'):
        fail(reasons, 'conclusion 只能是 pass/fail（实际 %r）' % concl)
    elif (concl == 'pass') != (n_fail == 0):
        fail(reasons, 'conclusion=%s 与 failed_count=%s 不自洽' % (concl, n_fail))

    # 独立复扫：脚本集合一致 + 危险 DML + 回滚段
    reviewed = data.get('scripts')
    gen_scripts = []
    if gen_path and os.path.isfile(gen_path):
        try:
            gen_scripts = [str((s or {}).get('path') or '').replace('\\', '/')
                           for s in (load_json(gen_path).get('scripts') or [])]
        except Exception as ex:                        # noqa: BLE001
            fail(reasons, 'gen 证据不可读: %s (%s)' % (gen_path, ex))
    if reviewed is None:
        if not gen_scripts:
            fail(reasons, 'review 未提供 scripts，且 gen 证据不可读/为空 ⇒ 无法复核脚本内容')
            reviewed = []
        else:
            reviewed = [{'path': p, 'kind': 'dml'} for p in gen_scripts]
    dml = check_scripts(reasons, project_root, reviewed)
    if gen_scripts:
        want = set(gen_scripts)
        got = set(str((s or {}).get('path') or '').replace('\\', '/') for s in reviewed)
        if want != got:
            fail(reasons, '审查集合与 gen 清单不一致（差 %d 项）' % len(want ^ got))
    for rel in dml:
        p = os.path.join(project_root, rel)
        if not os.path.isfile(p):
            continue
        body = read_text(p)
        if NO_WHERE_RE.search(body):
            fail(reasons, '%s: DELETE/UPDATE 缺 WHERE（全表写风险）' % rel)
        if not ROLLBACK_RE.search(body):
            fail(reasons, '%s: 无回滚段（-- 回滚 / ROLLBACK）' % rel)
    return reasons, {'mode': 'review', 'items': len(items or []), 'failed': n_fail, 'scripts': len(dml)}


def mode_exec(data, project_root, gen_path):
    reasons = []
    executed = data.get('executed')
    failed = data.get('failed')
    if not isinstance(executed, int) or executed < 1:
        fail(reasons, 'executed 必须是 >=1 的整数（实际 %r）' % (executed,))
    if failed != 0:
        fail(reasons, 'failed 必须为 0（实际 %r）' % (failed,))
    rb = data.get('rollback') or {}
    idem = data.get('idempotency') or {}
    if rb.get('restored') is not True:
        fail(reasons, 'rollback.restored 必须为 true（实际 %r）' % (rb.get('restored'),))
    if rb.get('rows_before') != rb.get('rows_after'):
        fail(reasons, 'rollback 行数未回基线（before=%r after=%r）'
             % (rb.get('rows_before'), rb.get('rows_after')))
    if idem.get('rerun_rc') != 0:
        fail(reasons, 'idempotency.rerun_rc 必须为 0（实际 %r）' % (idem.get('rerun_rc'),))
    if gen_path and os.path.isfile(gen_path):
        try:
            scripts = load_json(gen_path).get('scripts') or []
            dml = [s for s in scripts if str((s or {}).get('kind') or '').lower() == 'dml']
            if isinstance(executed, int) and executed != len(dml):
                fail(reasons, 'executed=%d 与 gen 中 DML 条数 %d 不一致' % (executed, len(dml)))
        except Exception as ex:                        # noqa: BLE001
            fail(reasons, 'gen 证据不可读: %s (%s)' % (gen_path, ex))
    return reasons, {'mode': 'exec', 'executed': executed, 'restored': rb.get('restored'),
                     'rerun_rc': idem.get('rerun_rc')}


def main(argv=None):
    ap = argparse.ArgumentParser(description='04 SQL 三节点证据校验')
    ap.add_argument('--mode', required=True, choices=('gen', 'review', 'exec'))
    ap.add_argument('--file', required=True, help='证据 JSON 路径')
    ap.add_argument('--project-root', default='.', help='脚本路径的解析基准（默认当前目录）')
    ap.add_argument('--gen', default='', help='review/exec 模式下用于交叉核对的 gen 证据 JSON')
    ap.add_argument('--json-out', default='', help='校验摘要落盘路径（可选）')
    args = ap.parse_args(argv)

    try:
        data = load_json(args.file)
    except FileNotFoundError:
        print('[sql-check] 证据文件不存在: ' + args.file)
        return 2
    except Exception as ex:                            # noqa: BLE001
        print('[sql-check] 证据 JSON 不可解析: %s (%s)' % (args.file, ex))
        return 2

    root = os.path.abspath(args.project_root)
    gen_path = args.gen
    if not gen_path and args.mode in ('review', 'exec'):
        gen_path = os.path.join(os.path.dirname(os.path.abspath(args.file)), '04-sql-gen.json')

    runner = {'gen': lambda: mode_gen(data, root),
              'review': lambda: mode_review(data, root, gen_path),
              'exec': lambda: mode_exec(data, root, gen_path)}[args.mode]
    reasons, info = runner()
    ok = not reasons
    summary = {'ok': ok, 'file': args.file, 'project_root': root}
    summary.update(info)
    summary['reasons'] = reasons[:20]
    if args.json_out:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(args.json_out)), exist_ok=True)
            with open(args.json_out, 'w', encoding='utf-8', newline='\n') as f:
                json.dump(summary, f, ensure_ascii=False, indent=2)
        except Exception as ex:                        # noqa: BLE001
            print('[sql-check] 摘要落盘失败: %s (%s)' % (args.json_out, ex))
    if ok:
        print('OK sql-check %s: %s' % (args.mode, ', '.join('%s=%s' % (k, v)
                                                          for k, v in info.items() if k != 'mode')))
        return 0
    print('FAIL sql-check %s: %d reason(s)' % (args.mode, len(reasons)))
    for r in reasons[:20]:
        print('  - ' + r)
    return 1


if __name__ == '__main__':
    sys.exit(main())
