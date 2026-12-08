#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check-evidence.py — 证据 JSON 断言（M2b Gate 3 · #100 配套，2026-12-08）

为什么需要它：`json_has` 只校验指针存在、不校验取值 ⇒ `all_steps_pass=false` 也能通过。
本脚本按「键 = 值 / 键 >= N」断言证据文件的**取值**，供 node-spec 的 `cmd_zero` 使用。

用法:
  python scripts/check-evidence.py --file <json> --require all_steps_pass=true
  python scripts/check-evidence.py --file <json> --require steps_total>=2 --require reachable=true
  python scripts/check-evidence.py --file <json> --require restored=true --require baseline_match=true

语法:
  key=value        等值（布尔按 true/false 归一；数字按数值；其余按字符串）
  key>=N / >N / <=N / <N   数值比较
  key?             键存在
  key.sub=value    点号路径（限对象层级；数组请用 `a.0.b`）

退出码: 0 = 全部通过；1 = 断言失败；2 = 参数/文件/JSON 错误
"""
import argparse
import json
import os
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass


def json_get(data, path):
    cur = data
    for part in str(path).split('.'):
        if isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except Exception:
                return None, False
        elif isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None, False
    return cur, True


def norm(v):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if v is None:
        return 'null'
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def num(v):
    if isinstance(v, bool):
        return None
    try:
        return float(v)
    except Exception:
        return None


def check_one(data, expr):
    """→ (ok, detail)。expr 形如 key=value / key>=N / key? """
    s = str(expr or '').strip()
    if not s:
        return False, 'empty expression'
    if s.endswith('?'):
        key = s[:-1]
        val, found = json_get(data, key)
        return found, ('%s present=%s' % (key, found))
    for op in ('>=', '<=', '>', '<', '='):
        i = s.find(op)
        if i > 0:
            key, rhs = s[:i].strip(), s[i + len(op):].strip()
            break
    else:
        return False, 'bad expression: ' + s
    val, found = json_get(data, key)
    if not found:
        return False, ('%s missing' % key)
    if op == '=':
        ok = norm(val).lower() == rhs.lower()
        return ok, ('%s=%s expect %s' % (key, norm(val), rhs))
    a, b = num(val), num(rhs)
    if a is None or b is None:
        return False, ('%s not numeric: %s vs %s' % (key, norm(val), rhs))
    ok = {'>=': a >= b, '<=': a <= b, '>': a > b, '<': a < b}[op]
    return ok, ('%s=%s %s %s' % (key, norm(val), op, rhs))


def main(argv=None):
    ap = argparse.ArgumentParser(description='evidence JSON value assertions')
    ap.add_argument('--file', required=True, help='证据 JSON 路径')
    ap.add_argument('--allow-missing', action='store_true',
                    help='文件不存在时记 SKIP 并 exit 0（用于「仅写用例迭代才产出」的证据）')
    ap.add_argument('--require', action='append', default=[], help='断言表达式，可重复')
    args = ap.parse_args(argv)

    p = os.path.abspath(args.file)
    if not os.path.isfile(p):
        if args.allow_missing:
            print('[check-evidence] SKIP file not found: %s' % p)
            return 0
        print('[check-evidence] file not found: %s' % p)
        return 2
    try:
        with open(p, encoding='utf-8-sig') as f:
            data = json.load(f)
    except Exception as exc:
        print('[check-evidence] bad json: %s (%s)' % (p, exc))
        return 2
    if not args.require:
        print('[check-evidence] no --require given')
        return 2

    failed = 0
    for expr in args.require:
        ok, detail = check_one(data, expr)
        print('[check-evidence] %s %s' % ('PASS' if ok else 'FAIL', detail))
        if not ok:
            failed += 1
    print('[check-evidence] total=%d failed=%d' % (len(args.require), failed))
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
