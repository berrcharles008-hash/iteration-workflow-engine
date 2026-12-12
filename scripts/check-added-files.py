#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check-added-files.py — 任务清单 ADDED 路径落地断言（M2b 批次 4 · B-1 配套，2026-12-12）

为什么需要它：`04/step-3-team-code` 的既有判据只看 checkpoint manifest
（`ec-checkpoint` / `ec-checkpoint-node` / `ec-lint`），**没有一条验代码文件是否存在**。
实测后果：worker 只写一份 manifest、三条判据全过，磁盘上 0 个代码文件（CR-1 假绿）。
本脚本把「任务清单登记的 ADDED 路径必须真实存在」变成 rc 断言，供 node-spec 的 `cmd_zero` 使用。

为什么不读 manifest：manifest 的 `change_set` 实测是 `svn`，`changed_files` / `added_files`
取自**整个工作副本**的 SVN 状态（含其它迭代的历史未提交改动），与本节点产出无关，不可作判据。

用法:
  python scripts/check-added-files.py <docs/iterations/<iid>/04-开发任务清单.md>
  python scripts/check-added-files.py <tasklist.md> --root <项目根>   # 缺省从 tasklist 反推

解析规则:
  表格行中 `| <任意列> | ADDED | `<反引号路径>` |` ⇒ 提取该路径（相对项目根）。
  只认 ADDED；MODIFIED / ADDED-WITH-NOTE 等不计（避免把既有文件算作本节点产出）。

退出码: 0 = 全部存在；1 = 有缺失；2 = 参数/解析错误（0 个 ADDED 视为配置错误，不静默通过）
"""
import argparse
import pathlib
import re
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# `| ... | ADDED | `path` | ...` —— 允许 ADDED 前后有空白与任意前置列
ADDED_ROW = re.compile(r'\|\s*ADDED\s*\|\s*`([^`]+)`')


def infer_root(tasklist):
    """docs/iterations/<iid>/04-xxx.md ⇒ 上溯 3 级 = 项目根。"""
    p = pathlib.Path(tasklist).resolve()
    # p.parents[0]=<iid> [1]=iterations [2]=docs [3]=项目根
    if len(p.parents) >= 4:
        return p.parents[3]
    return pathlib.Path.cwd()


# 清单里声明的相对基准：`（相对 `front-end/xxx/`）`
BASE_HINT = re.compile(r'相对\s*`([^`]*[/\\][^`]*)`')

# 探测基准目录时跳过的目录（构建产物/依赖/版本库，命中它们既慢又无意义）
SKIP_DIRS = {'node_modules', '.git', '.svn', 'dist', 'obj', 'bin', 'temp', 'runtime',
             '.codebuddy', '.claude', '.cursor', '.codex', '.agents', 'coverage'}


def infer_base(text, default_base):
    """从清单首个「相对 `<目录>/`」声明取基准；没有则返回 default_base。"""
    m = BASE_HINT.search(text)
    if not m:
        return default_base
    rel = m.group(1).strip().strip('/').strip('\\')
    if not rel or '..' in rel:
        return default_base
    return default_base / rel


def probe_base(added, project_root):
    """清单未声明基准时自动探测：在项目根下找命中最多的目录作为基准。

    典型场景：清单路径相对某个前端/后端工程根（如 `front-end/xxx/`），
    而清单本身不声明基准；此时按「哪个目录能让最多 ADDED 命中」反推。
    """
    best, best_hits = project_root, 0
    candidates = [project_root]
    for d1 in sorted(project_root.iterdir()) if project_root.is_dir() else []:
        if not d1.is_dir() or d1.name.lower() in SKIP_DIRS:
            continue
        candidates.append(d1)
        try:
            for d2 in sorted(d1.iterdir()):
                if d2.is_dir() and d2.name.lower() not in SKIP_DIRS:
                    candidates.append(d2)
        except OSError:
            continue

    for cand in candidates:
        hits = sum(1 for rel in added if (cand / rel).is_file())
        if hits > best_hits:
            best, best_hits = cand, hits
    return best


def resolve_one(rel, base, project_root):
    """先按基准解析；不存在再回退项目根。"""
    for root in (base, project_root):
        cand = pathlib.Path(rel)
        if not cand.is_absolute():
            cand = root / rel
        if cand.is_file():
            return cand
    return None


def collect_added(text):
    """按出现顺序去重收集 ADDED 路径。"""
    out, seen = [], set()
    for m in ADDED_ROW.finditer(text):
        raw = m.group(1).strip()
        if not raw or raw in seen:
            continue
        seen.add(raw)
        out.append(raw)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('tasklist', help='04-开发任务清单.md 路径')
    ap.add_argument('--root', default='', help='项目根（缺省从 tasklist 反推）')
    ap.add_argument('--base', default='', help='清单路径的基准目录（缺省自动探测）')
    args = ap.parse_args()

    tl = pathlib.Path(args.tasklist)
    if not tl.is_absolute():
        tl = pathlib.Path.cwd() / tl
    if not tl.is_file():
        print('[ERROR] 任务清单不存在: %s' % tl)
        return 2

    try:
        text = tl.read_text(encoding='utf-8', errors='replace')
    except Exception as exc:
        print('[ERROR] 读取失败: %s' % exc)
        return 2

    root = pathlib.Path(args.root).resolve() if args.root else infer_root(tl)
    added = collect_added(text)
    if not added:
        print('[ERROR] 未解析到任何 `| ADDED | ``path`` |` 行（配置错误，请核对清单表头）')
        return 2

    if args.base:
        base = pathlib.Path(args.base)
        if not base.is_absolute():
            base = root / base
    else:
        declared = infer_base(text, root)
        base = declared if declared != root else probe_base(added, root)

    missing = []
    for rel in added:
        if resolve_one(rel, base, root):
            print('OK   %s' % rel)
        else:
            print('MISS %s' % rel)
            missing.append(rel)

    print('--- root=%s | base=%s | ADDED=%d | missing=%d' % (root, base, len(added), len(missing)))
    if missing:
        print('[FAIL] %d 个 ADDED 路径未落地：%s' % (len(missing), ', '.join(missing[:5])))
        return 1
    print('[PASS] %d 个 ADDED 路径全部存在' % len(added))
    return 0


if __name__ == '__main__':
    sys.exit(main())
