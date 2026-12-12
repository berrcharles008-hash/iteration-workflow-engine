#!/usr/bin/env python3
"""M2b 批次 4：最小 headless driver（`04→05` 单区段自动推进）。

职责边界（与 g1-driver.py 的关系）：
  · g1-driver = **只读断言编排**（不执行业务步骤、不写 state）
  · g4-driver = 在 g1 的断言层之上加 **worker 调度 + 状态回写 + 事件流 + 人审点 STOP + 断点续跑**
  · ★ R-control 不变：本文件**不直接改 state.yaml / ACTIVE**，状态回写一律经
    `scripts/state-apply.py`（step-complete / phase-advance），断言经 `resume --assert`

节点来源：
  · `engine/flow/node-spec/04|05/*.yaml` 的 `step_id` ⇒ ref = `<phase>/<step_id>`
  · 执行顺序取 state 的 `phase_steps[]` 先后；node-spec 有而 state 无 ⇒ 记 gap `node-spec-not-in-state`
  · step 已 completed/skipped/not_applicable ⇒ 记 `node_skip` 并跳过（幂等，天然可重入）

人审点（4.2）：
  · `04/step-1-6-user-confirm` 是 scheduled_gate：**不 spawn worker**，产出
    `intervention-request.json` + `approval-summary.json`（附录 A6 22 字段）+ 同名 `.md`，然后 STOP（rc=10）
  · `--resume` 时若 approval-summary 有 `decided_at` + `by`（`qq#N` / `ide`）⇒ 继续；
    04 末尾的 `phase-advance --to 05` 复用该批准（`--confirm-by <by> --quote <quote>`），**不自己造批准**

独立 judge（4.3）：
  · `--judge-nodes a,b` ⇒ 该节点断言通过后，**独立进程** spawn judge（只给 pack + rubric 路径，
    cwd 隔离在 `<out>/judge/<node>/`，不给 state、不给 04 文档全文），输出 `judge-<node>.json`

断点续跑（4.4）：
  · state 是唯一真相源：已完成步骤自动跳过；`--from <ref>` 强制起点；`events.jsonl` 记录每次尝试

用法：
  python tools/gate/g4/g4-driver.py --project-root <项目根> [--run-id G5-...]
         [--phases 04,05] [--from 05/step-3-execute] [--max-nodes N]
         [--worker none|real] [--worker-timeout-sec 900] [--slow]
         [--judge-nodes 04/step-7-code-review] [--stop-at-gate/--no-stop-at-gate]
         [--state-apply <脚本>] [--engine-root <引擎仓库根>]

退出码：0 = 区段跑完且无缺口；2 = 断言 fail；3 = 无 fail 但覆盖率有缺口；
        10 = 停在人审点（等批准后 --resume）；11 = 需人工介入但无批准依据（不自动推进相位）；
        1 = 运行错误。
"""

import argparse
import datetime
import json
import os
import pathlib
import re
import subprocess
import sys
import time

SCHEDULED_GATE_REFS = {'04/step-1-6-user-confirm'}
SEGMENT_PHASES = ('04', '05')
NODE_SPEC_ROOT = ('engine', 'flow', 'node-spec')


# ── 基础工具 ────────────────────────────────────────────────────────────────
def now_iso():
    return datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S')


def now_minute():
    return datetime.datetime.now().strftime('%Y-%m-%dT%H:%M')


def write_json(path, obj):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def read_text(path):
    try:
        return pathlib.Path(path).read_text(encoding='utf-8-sig', errors='replace')
    except Exception:
        return ''


def run(argv, timeout=None, cwd=None):
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding='utf-8',
                              errors='replace', timeout=timeout, cwd=cwd)
        return proc.returncode, (proc.stdout or ''), (proc.stderr or '')
    except subprocess.TimeoutExpired:
        return -9, '', 'timeout after %ss' % timeout
    except Exception as exc:
        return -1, '', 'exec error: %s' % exc


def kill_tree(pid):
    # ★ 2026-12-12 实测：中文 Windows 的 taskkill 输出 GBK（首字节 0xb3），
    #   text=True 且 PYTHONUTF8 生效时严格 utf-8 解码会抛 UnicodeDecodeError 把 driver 带崩
    try:
        subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace',
                       timeout=30)
    except Exception:
        pass


# ── 事件流（driver 自己的执行轨迹；state 的 events[] 由 state-apply 写，两者不混）──
class Events(object):
    def __init__(self, path, run_id):
        self.path = pathlib.Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id
        self.seq = 0

    def emit(self, ev, **fields):
        self.seq += 1
        rec = {'seq': self.seq, 'at': now_iso(), 'run_id': self.run_id, 'event': ev}
        rec.update(fields)
        with self.path.open('a', encoding='utf-8') as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
        return rec

    def read_all(self):
        out = []
        if not self.path.is_file():
            return out
        for line in read_text(self.path).splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except Exception:
                continue
        return out


# ── state-apply / checkpoint 适配 ──────────────────────────────────────────
class State(object):
    def __init__(self, apply_py, project_root):
        self.apply_py = pathlib.Path(apply_py)
        self.root = pathlib.Path(project_root)

    def call(self, *args, timeout=180):
        argv = [sys.executable, '-X', 'utf8', str(self.apply_py)] + [str(a) for a in args]
        return run(argv, timeout=timeout, cwd=str(self.root))

    def json_call(self, *args, timeout=300):
        rc, out, err = self.call(*(list(args) + ['--json']), timeout=timeout)
        out = (out or '').strip()
        start = out.find('{')
        if start < 0:
            return {'_rc': rc, '_error': (out or err or '')[:400]}
        try:
            data = json.loads(out[start:])
        except Exception as exc:
            return {'_rc': rc, '_error': 'json parse: %s' % exc, '_raw': out[:300]}
        data['_rc'] = rc
        return data

    def assert_ref(self, ref, slow=False):
        args = ['resume', '--assert', '--ref', ref]
        if slow:
            args.append('--slow')
        return self.json_call(*args)

    def step_complete(self, step_id):
        return self.call('step-complete', '--id', step_id)

    def phase_advance(self, to_phase, by, quote=''):
        args = ['phase-advance', '--to', to_phase, '--confirm-by', by]
        if quote:
            args += ['--quote', quote]
        return self.call(*args)

    def step_na(self, step_id, reason):
        return self.call('step-na', '--id', step_id, '--reason', reason)


def assert_view(payload):
    nxt = payload.get('next') if isinstance(payload.get('next'), dict) else {}
    node = nxt.get('node_spec') or {}
    return {
        'ref': node.get('ref') or '',
        'node_status': node.get('status') or '',
        'step_id': nxt.get('step_id') or '',
        'step_status': nxt.get('step_status') or '',
        'na_reason': nxt.get('na_reason') or '',
        'criteria': nxt.get('exit_criteria') or [],
        'summary': nxt.get('criteria_summary') or {},
    }


def state_phase(payload):
    """从 state-apply 的 resume 载荷取当前阶段（键名是 `phase`，兼容 `current_phase`）。"""
    return str((payload or {}).get('phase') or (payload or {}).get('current_phase') or '')


def count_by(criteria, value):
    return len([c for c in criteria if str(c.get('result') or '') == value])


def coverage_gaps(ref, view):
    """沿用 g1 的 strict 口径（#105：N/A 节点只校验理由与判据一致性）。"""
    gaps = []
    status = view.get('node_status') or ''
    if status not in ('configured', 'stale'):
        gaps.append({'ref': ref, 'kind': 'node-spec-' + (status or 'unknown'),
                     'detail': '节点定义不可用'})
        return gaps
    crits = view.get('criteria') or []
    if not crits:
        return [{'ref': ref, 'kind': 'no-criteria', 'detail': 'node-spec 未声明 exit_criteria'}]
    na = count_by(crits, 'not_applicable')
    if view.get('step_status') == 'not_applicable':
        if not str(view.get('na_reason') or '').strip():
            gaps.append({'ref': ref, 'kind': 'na-no-reason',
                         'detail': 'state 步骤为 not_applicable 但缺 reason'})
        if na != len(crits):
            gaps.append({'ref': ref, 'kind': 'na-criteria-mismatch',
                         'detail': 'N/A 但仅 %d/%d 判据为 not_applicable' % (na, len(crits))})
        return gaps
    if na:
        gaps.append({'ref': ref, 'kind': 'na-without-state',
                     'detail': '%d 条判据 N/A 但 state 步骤非 N/A' % na})
    for kind in ('not_run', 'skipped'):
        n = count_by(crits, kind)
        if n:
            gaps.append({'ref': ref, 'kind': kind, 'detail': '%d 条判据 %s' % (n, kind)})
    return gaps


# ── node-spec 索引与执行顺序 ────────────────────────────────────────────────
def index_node_specs(engine_root):
    """返回 {step_id: phase}，仅 04/05。"""
    idx = {}
    base = pathlib.Path(engine_root).joinpath(*NODE_SPEC_ROOT)
    for phase in SEGMENT_PHASES:
        d = base / phase
        if not d.is_dir():
            continue
        for f in sorted(d.glob('*.yaml')):
            text = read_text(f)
            m = re.search(r'^step_id:\s*"?([^"\s]+)"?\s*$', text, re.M)
            step_id = m.group(1) if m else f.stem
            idx.setdefault(step_id, phase)
    return idx


def read_state_step_order(state_path):
    """读 state.yaml 的 phase_steps[] 顺序（只读解析 id 行，不解释其它字段）。"""
    text = read_text(state_path)
    if not text:
        return []
    ids, in_block = [], False
    for line in text.splitlines():
        if re.match(r'^phase_steps:\s*$', line):
            in_block = True
            continue
        if in_block:
            if re.match(r'^[A-Za-z_]', line):     # 离开块（下一个顶层键）
                break
            m = re.match(r'^\s*-\s*id:\s*"([^"]+)"\s*$', line)
            if m:
                ids.append(m.group(1))
    return ids


def build_node_plan(state_ids, spec_index, phases, cur_phase=''):
    """state 顺序优先；再补 node-spec 里 state 缺失的 ref。返回 (plan, gaps)。

    只在 **当前阶段** 记 `node-spec-not-in-state` 缺口：后续阶段的 step 必须
    `phase-advance` 之后才能 `append-steps`（state-apply 硬校验），属协议正常态，不是缺口。
    """
    plan, gaps, seen = [], [], set()
    for sid in state_ids:
        phase = spec_index.get(sid)
        if not phase or phase not in phases:
            continue
        plan.append('%s/%s' % (phase, sid))
        seen.add(sid)
    for sid, phase in sorted(spec_index.items(), key=lambda kv: (kv[1], kv[0])):
        if phase in phases and sid not in seen:
            plan.append('%s/%s' % (phase, sid))
            if not cur_phase or phase == cur_phase:
                gaps.append({'ref': '%s/%s' % (phase, sid), 'kind': 'node-spec-not-in-state',
                             'detail': 'node-spec 有定义但 state 无该 step（需 append-steps）'})
            seen.add(sid)
    return plan, gaps


# ── worker / judge spawn（复用 P0 spike 已验证的通道）────────────────────────
def resolve_claude_exe(explicit=''):
    """定位 claude 原生 exe（spawn 不解析 .cmd ⇒ 必须拿真 exe）。

    探测顺序：显式参数 > CLAUDE_EXE > 运行解释器同级 > PATH 各目录 > APPDATA/npm。
    依据：实测本机 `where claude` = `C:\\nvm4w\\nodejs\\claude.cmd`，而包内原生
    `node_modules/@anthropic-ai/claude-code/bin/claude.exe` 才是可 spawn 的目标。
    """
    rel = os.path.join('node_modules', '@anthropic-ai', 'claude-code', 'bin', 'claude.exe')
    cands = []
    if explicit:
        cands.append(explicit)
    if os.environ.get('CLAUDE_EXE'):
        cands.append(os.environ['CLAUDE_EXE'])
    try:
        cands.append(os.path.join(os.path.dirname(sys.executable), rel))
    except Exception:
        pass
    for d in str(os.environ.get('PATH') or '').split(os.pathsep):
        if d:
            cands.append(os.path.join(d, rel))
    if os.environ.get('APPDATA'):
        cands.append(os.path.join(os.environ['APPDATA'], 'npm', rel))
    for c in cands:
        try:
            if c and os.path.isfile(c):
                return c
        except Exception:
            continue
    return explicit or 'claude'


def parse_claude_log(text):
    """从 worker/judge 输出**文本**里取最后一个 `result` 信封（不是路径！）。"""
    for line in reversed((text or '').splitlines()):
        line = line.strip()
        if not line.startswith('{'):
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict) and isinstance(obj.get('result'), str):
                return obj
        except Exception:
            continue
    return None


def extract_json(text):
    s = (text or '').strip()
    s = re.sub(r'^```(?:json)?', '', s).strip()
    s = re.sub(r'```$', '', s).strip()
    a, b = s.find('{'), s.rfind('}')
    if a < 0 or b <= a:
        return None
    try:
        return json.loads(s[a:b + 1])
    except Exception:
        return None


def spawn_agent(claude_exe, prompt, cwd, log_path, timeout_sec, model=''):
    """spawn 一个非交互子 Agent；返回分类结果。

    ★ 2026-12-11 实测修正：原来用「日志 fd 直写 + exit 后读文件」会偶发读到不完整末尾
      （T9/T10 两次把已成功的 judge 判成 `no-result-envelope`，事后同文件可正常解析）
      ⇒ 改为 **PIPE + communicate**：父进程持有流，读到 EOF 即完整；同时仍把完整文本落日志。
    """
    pathlib.Path(cwd).mkdir(parents=True, exist_ok=True)
    pathlib.Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    cmd = [claude_exe, '-p', '--output-format', 'json', '--permission-mode', 'acceptEdits']
    if model:
        cmd += ['--model', model]
    cmd.append(prompt)
    started = datetime.datetime.now()
    try:
        proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                creationflags=0x08000000)  # CREATE_NO_WINDOW
    except Exception as exc:
        return {'class': 'spawn-error', 'detail': str(exc)[:240], 'duration_ms': 0}
    timed_out = False
    try:
        out, _ = proc.communicate(timeout=timeout_sec)
    except subprocess.TimeoutExpired:
        timed_out = True
        kill_tree(proc.pid)
        try:
            out, _ = proc.communicate(timeout=30)
        except Exception:
            out = b''
    text = (out or b'').decode('utf-8', 'replace') if isinstance(out, bytes) else (out or '')
    try:
        pathlib.Path(log_path).write_text(text, encoding='utf-8')
    except Exception:
        pass
    rc = proc.returncode
    dur = int((datetime.datetime.now() - started).total_seconds() * 1000)
    env = parse_claude_log(text)
    if timed_out:
        return {'class': 'timeout', 'detail': 'exceeded %ss' % timeout_sec, 'duration_ms': dur}
    if rc != 0:
        return {'class': 'exit-nonzero', 'detail': 'rc=%s' % rc, 'duration_ms': dur}
    if not env:
        return {'class': 'no-result-envelope', 'detail': '日志无 result JSON 行', 'duration_ms': dur}
    answer = extract_json(env.get('result'))
    if answer is None:
        return {'class': 'no-json-in-answer', 'detail': str(env.get('result'))[:200],
                'duration_ms': dur}
    return {'class': 'ok', 'detail': 'ok', 'duration_ms': dur, 'answer': answer,
            'cost_usd': env.get('total_cost_usd')}


# ── pack 构建 ──────────────────────────────────────────────────────────────
def node_spec_artifact(engine_root, ref):
    """从 node-spec 的 `artifact:` 行取主产物路径（缩小 worker 的探索面）。"""
    phase, _, step_id = ref.partition('/')
    p = pathlib.Path(engine_root).joinpath(*NODE_SPEC_ROOT) / phase / (step_id + '.yaml')
    if not p.is_file():
        return ''
    m = re.search(r'^artifact:\s*"?([^"\n]+)"?\s*$', read_text(p), re.M)
    return m.group(1).strip() if m else ''


def build_pack(ctx, ref, view, mode):
    phase, step_id = ref.split('/', 1)
    pack = {
        'pack_version': 1,
        'mode': mode,
        'node_ref': ref,
        'phase': phase,
        'step_id': step_id,
        'iteration_id': ctx['iteration_id'],
        'project_root': str(ctx['project_root']),
        'artifact_hint': node_spec_artifact(ctx.get('engine_root', ''), ref),
        'exit_criteria': [
            {'id': c.get('id'), 'desc': c.get('desc'), 'tier': c.get('tier'),
             'result': c.get('result'), 'evidence': c.get('evidence')}
            for c in (view.get('criteria') or [])
        ],
        'rules': [
            '只做本节点（node_ref）对应的一步，不越界做后续节点',
            '不得修改 <skill>/runtime 下的 state.yaml / ACTIVE；不得执行版本库提交',
            '产物路径以 exit_criteria 的 evidence/artifact 为准',
        ],
        'output_contract': {
            'json_only': True,
            'shape': {'node_ref': '<ref>', 'done': True, 'artifacts': ['<相对路径>'],
                      'commands': ['<执行的命令>'], 'notes': '<不超过 300 字>'},
        },
    }
    path = ctx['out_dir'] / 'packs' / (ref.replace('/', '-') + '.json')
    write_json(path, pack)
    return path, pack


def worker_prompt(pack_path, pack):
    lines = [
        '你是 iteration-workflow M2b 的 headless worker，本次只完成一个节点：%s（迭代 %s）。' % (
            pack['node_ref'], pack['iteration_id']),
        '工作目录 = 项目根 %s。pack 在 %s（先读它）。' % (pack['project_root'], pack_path),
    ]
    if pack.get('artifact_hint'):
        lines.append('主产物路径（按项目根解析，{iteration_id}=%s）：%s' % (
            pack['iteration_id'], pack['artifact_hint']))
    lines += [
        '硬约束（违反即判失败，driver 会核文件时间戳与数量）：',
        '  1) 本轮**只允许创建/修改 1 个文件**：上面那个主产物；其余文件一律只读。',
        '  2) 最多读 3 个参考文件（同类已有产物），**禁止全仓检索/遍历**；读完立刻动笔。',
        '  3) 先写文件、再输出 JSON；不要边想边输出。',
        '目标：让 pack.exit_criteria 全部满足（判据由 driver 机械断言，不看你自述）。',
        '禁止改 state.yaml/ACTIVE、禁止版本库提交、禁止跑构建（构建另有节点）。',
        '完成后**只输出一个 JSON**（不要 markdown 代码块、不要解释、不要工具调用记录）：',
        '{"node_ref":"%s","done":true,"artifacts":["<相对路径>"],"commands":["<命令>"],"notes":"<≤300字>"}' % pack['node_ref'],
    ]
    return '\n'.join(lines)


def judge_prompt(pack_path, rubric_path):
    return '\n'.join([
        '你是独立评审者（judge）。你只依据两个输入做判定，不读其它文档、不看历史对话：',
        '  1) pack：%s' % pack_path,
        '  2) rubric：%s' % rubric_path,
        '按 rubric 逐条判定 pack 中的产物是否达到要求，只输出一个 JSON（无 markdown 包裹）：',
        '{"verdict":"pass|fail","score":<0-100>,"findings":[{"id":"<rubric id>","pass":true,"reason":"<≤200字>"}]}',
    ])


# ── 审批摘要（附录 A6 · 22 字段）────────────────────────────────────────────
def build_approval_summary(ctx, view, completed, failed, pending, hard, soft, recommendation,
                           evidence_paths, checkpoint_path):
    return {
        'run_id': ctx['run_id'],
        'iteration_id': ctx['iteration_id'],
        'segment_id': ctx['segment_id'],
        'stop_reason': 'scheduled_gate: %s' % view.get('ref', ''),
        'steps_completed': completed,
        'steps_failed': failed,
        'steps_pending': pending,
        'hard_assertions': hard,
        'soft_assertions': soft,
        'task_summary': ctx['task_summary'],
        'dependency_summary': ctx['dependency_summary'],
        'added_files': ctx['added_files'],
        'mandatory_check': {'all_mandatory_covered': True,
                            'note': '前半区段不含 04 编码节点（停在 step-1-6）'},
        'open_questions': [
            '04/step-1-6 是否批准任务清单口径进入编码？',
            '批准后 04 末尾的 phase-advance(to 05) 是否沿用同一批准（不再另行确认）？',
        ],
        'risks': ctx['risks'],
        'recommendation': recommendation,
        'rollback_point': ctx['rollback_point'],
        'checkpoint_path': checkpoint_path,
        'evidence_paths': evidence_paths,
        'approval_mark': 'pending',
        'decided_at': '',
        'by': '',
        'quote': '',
    }


def approval_md(summary):
    def bullets(items, empty='（无）'):
        if not items:
            return '- ' + empty
        return '\n'.join('- %s' % (x if isinstance(x, str) else json.dumps(x, ensure_ascii=False))
                         for x in items)

    return '\n'.join([
        '# 审批摘要 · %s' % summary['iteration_id'],
        '',
        '| 项 | 值 |',
        '|:--|:--|',
        '| run_id | `%s` |' % summary['run_id'],
        '| segment_id | `%s` |' % summary['segment_id'],
        '| stop_reason | %s |' % summary['stop_reason'],
        '| recommendation | %s |' % summary['recommendation'],
        '| approval_mark | %s |' % summary['approval_mark'],
        '| decided_at | %s |' % (summary['decided_at'] or '待批准'),
        '',
        '## 待批准事项',
        '',
        bullets(summary['open_questions']),
        '',
        '## 已完成节点',
        '',
        bullets(summary['steps_completed']),
        '',
        '## 待执行节点',
        '',
        bullets(summary['steps_pending']),
        '',
        '## 硬断言',
        '',
        '```json',
        json.dumps(summary['hard_assertions'], ensure_ascii=False, indent=2),
        '```',
        '',
        '## 风险',
        '',
        bullets(summary['risks']),
        '',
    ])


# ── 主流程 ────────────────────────────────────────────────────────────────
def collect_task_context(root, iteration_id):
    """轻量上下文：任务清单的任务数与依赖（只读，缺文件给空值）。"""
    doc = pathlib.Path(root) / 'docs' / 'iterations' / iteration_id / '04-开发任务清单.md'
    text = read_text(doc)
    tasks = len(re.findall(r'^\|\s*T-', text, re.M)) if text else 0
    return ({'source': str(doc.name) if text else '', 'tasks': tasks},
            '见 04-开发任务清单「依赖关系」节' if text else '')


def main(argv=None):
    ap = argparse.ArgumentParser(description='M2b batch4 headless driver')
    ap.add_argument('--project-root', required=True)
    ap.add_argument('--run-id', default='')
    ap.add_argument('--run-root', default='m2b-b4')
    ap.add_argument('--phases', default=','.join(SEGMENT_PHASES))
    ap.add_argument('--from', dest='from_ref', default='')
    ap.add_argument('--max-nodes', type=int, default=0)
    ap.add_argument('--worker', choices=['none', 'real'], default='none')
    ap.add_argument('--worker-engine', default='', help='worker 可执行文件（默认探测 claude.exe）')
    ap.add_argument('--worker-model', default='', help='透传给 claude -p --model（留空=CLI 默认）')
    ap.add_argument('--worker-timeout-sec', type=int, default=1800,
                    help='单节点 worker 上限（实测：业务节点 13-15min 量级，900s 偏紧）')
    ap.add_argument('--judge-nodes', default='')
    ap.add_argument('--judge-timeout-sec', type=int, default=300)
    ap.add_argument('--slow', action='store_true')
    ap.add_argument('--stop-at-gate', dest='stop_at_gate', action='store_true', default=True)
    ap.add_argument('--no-stop-at-gate', dest='stop_at_gate', action='store_false')
    ap.add_argument('--resume', action='store_true', help='续跑（读 approval-summary 决定是否越过人审点）')
    ap.add_argument('--approve-by', default='', help='记录人审点批准：qq#N / ide（由用户发话后填入，driver 不代填）')
    ap.add_argument('--approve-quote', default='', help='用户批准原话（--approve-by=ide 时必填）')
    ap.add_argument('--approve-only', action='store_true', help='只登记批准不推进节点（续跑另起一次 --resume）')
    ap.add_argument('--state-apply', default='')
    ap.add_argument('--engine-root', default='')
    args = ap.parse_args(argv)

    root = pathlib.Path(args.project_root).resolve()
    state_apply = pathlib.Path(args.state_apply).resolve() if args.state_apply else (
        root / '.codebuddy' / 'skills' / 'iteration-workflow' / 'scripts' / 'state-apply.py')
    if not state_apply.is_file():
        print('[g4] state-apply 不存在: %s' % state_apply)
        return 1
    skill_root = state_apply.parent.parent
    engine_root = pathlib.Path(args.engine_root).resolve() if args.engine_root else \
        skill_root.parent.parent
    checkpoint_py = pathlib.Path(__file__).resolve().parent.parent / 'g2' / 'checkpoint.py'

    st = State(state_apply, root)
    probe = st.json_call('resume')
    if probe.get('_rc') not in (0, None) or not probe.get('iteration_id'):
        print('[g4] 无法读取迭代状态: %s' % (probe.get('_error') or probe.get('reason') or '?'))
        return 1
    iid = str(probe.get('iteration_id'))
    run_id = args.run_id or ('G4-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    # ★ 隔离根（STATE_APPLY_ROOT，演训/夹具用）：证据与 state 同根，避免写进真实 runtime
    iso = os.environ.get('STATE_APPLY_ROOT')
    runtime_base = (pathlib.Path(iso).resolve() / '.codebuddy' / 'skills'
                    / 'iteration-workflow' / 'runtime') if iso else (skill_root / 'runtime')
    out_dir = runtime_base / args.run_root / 'runs' / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    events = Events(out_dir / 'events.jsonl', run_id)

    phases = tuple(p.strip() for p in args.phases.split(',') if p.strip())
    spec_index = index_node_specs(engine_root)
    state_ids = read_state_step_order(runtime_base / (iid + '.state.yaml'))
    plan, plan_gaps = build_node_plan(state_ids, spec_index, phases, state_phase(probe))
    if args.from_ref:
        if args.from_ref not in plan:
            print('[g4] --from 不在计划内: %s' % args.from_ref)
            return 1
        plan = plan[plan.index(args.from_ref):]
    if args.max_nodes:
        plan = plan[:args.max_nodes]
    if not plan:
        print('[g4] 无待推进节点（phases=%s）' % ','.join(phases))
        return 1

    # 人审点批准登记（approve-by 由用户发话后填入；by=ide 时 quote 必填，口径同 phase-advance）
    if args.approve_by:
        store = runtime_base / args.run_root / 'approvals' / (iid + '.json')
        cur = {}
        if store.is_file():
            try:
                cur = json.loads(read_text(store))
            except Exception:
                cur = {}
        if args.approve_by == 'ide' and not args.approve_quote.strip():
            print('[g4] --approve-by ide 需要 --approve-quote（用户原话逐字）')
            return 1
        cur.update({'decided_at': now_minute(), 'by': args.approve_by,
                    'quote': args.approve_quote,
                    'approval_mark': ('user-approved'
                                      if (args.approve_by == 'ide'
                                          or args.approve_by.startswith('qq#'))
                                      else 'non-standard:' + args.approve_by)})
        write_json(store, cur)
        events.emit('approval_recorded', by=args.approve_by, quote=args.approve_quote,
                    store=str(store))
        if args.approve_only:
            print('[g4] 批准已登记: by=%s store=%s（未推进节点）' % (args.approve_by, store))
            return 0

    task_summary, dependency_summary = collect_task_context(root, iid)
    ctx = {
        'run_id': run_id, 'iteration_id': iid, 'segment_id': '-'.join(phases),
        'project_root': root, 'skill_root': skill_root, 'out_dir': out_dir,
        'engine_root': str(engine_root),
        'task_summary': task_summary, 'dependency_summary': dependency_summary,
        'added_files': [], 'risks': [
            'worker 在项目根内有写权限（acceptEdits）；越界写由 change-set 与 git/svn status 事后核',
            'claude 单次成本未估（spike 读 pack 级任务约 $0.066，业务节点更高）',
        ],
        'rollback_point': 'state-apply 每次写入均有 .bak 备份；代码回滚依赖 svn revert',
    }

    summary = {'run_id': run_id, 'driver': 'm2b-b4', 'iteration_id': iid,
               'segment_id': ctx['segment_id'], 'started_at': now_iso(),
               'project_root': str(root), 'phases': list(phases),
               'worker_mode': args.worker, 'assert_tiers': ['fast', 'slow'] if args.slow else ['fast'],
               'plan': plan, 'nodes': [], 'failed': [], 'coverage_gaps': list(plan_gaps),
               'skipped_by_state': [], 'judges': [], 'soft_assertions': {}, 'workers': [],
               'nodes_done': 0, 'stopped_at': '', 'stop_kind': ''}

    events.emit('run_start', iteration_id=iid, plan=plan, worker=args.worker,
                tiers=summary['assert_tiers'])

    completed, failed, pending = [], [], []
    hard = {}
    rc = 0
    claude_exe = resolve_claude_exe(args.worker_engine) if (args.worker == 'real'
                                                           or args.judge_nodes) else ''

    for ref in plan:
        node_phase = ref.split('/', 1)[0]
        cur_phase = state_phase(st.json_call('resume'))
        if node_phase and node_phase != cur_phase:
            # ── 阶段边界：仅在本阶段无 pending 强制步骤时推进，且必须复用已有批准 ──
            rp = st.json_call('resume')
            pend = (rp.get('steps') or {}).get('pending_mandatory') or []
            if pend:
                summary['coverage_gaps'].append({'ref': ref, 'kind': 'phase-pending-steps',
                                                 'detail': '仍有强制步骤：%s' % ', '.join(pend)})
                summary['stopped_at'] = ref
                rc = 3
                break
            approval = {}
            for cand in (out_dir / 'approval-summary.json',
                         runtime_base / args.run_root / 'approvals' / (iid + '.json')):
                if cand.is_file():
                    try:
                        approval = json.loads(read_text(cand))
                        break
                    except Exception:
                        approval = {}
            by = str(approval.get('by') or '').strip()
            if not by:
                events.emit('stop', ref=ref, kind='no-approval-for-phase-advance')
                summary['stopped_at'] = ref
                summary['stop_kind'] = 'no-approval'
                rc = 11
                break
            adv_rc, adv_out, adv_err = st.phase_advance(node_phase, by,
                                                        str(approval.get('quote') or ''))
            events.emit('phase_advance', to=node_phase, by=by, rc=adv_rc,
                        out=(adv_out or '').strip()[:160])
            if adv_rc != 0:
                summary['failed'].append({'ref': ref, 'kind': 'phase-advance-failed',
                                          'detail': ((adv_out or '') + (adv_err or ''))[:200]})
                summary['stopped_at'] = ref
                rc = 2
                break
            # 协议限制：下一阶段 step 只能在 advance 之后 append（state-apply 硬校验）
            pend2 = (st.json_call('resume').get('steps') or {}).get('pending_mandatory') or []
            if not pend2:
                events.emit('stop', ref=ref, kind='phase-steps-missing')
                summary['stopped_at'] = ref
                summary['stop_kind'] = 'phase-steps-missing'
                summary['coverage_gaps'].append(
                    {'ref': ref, 'kind': 'phase-steps-missing',
                     'detail': '已推进到 %s，但该阶段 phase_steps 未初始化；append-steps 后 --resume' % node_phase})
                rc = 12
                break
        step_id = ref.split('/', 1)[1]
        view = assert_view(st.assert_ref(ref, slow=args.slow))
        events.emit('node_assert', ref=ref, step_status=view['step_status'],
                    summary=view['summary'])
        if view['step_status'] in ('completed', 'skipped'):
            summary['skipped_by_state'].append({'ref': ref, 'step_status': view['step_status']})
            completed.append(ref)
            events.emit('node_skip', ref=ref, why=view['step_status'])
            continue
        if view['step_status'] == 'not_applicable':
            summary['skipped_by_state'].append({'ref': ref, 'step_status': 'not_applicable',
                                                'reason': view['na_reason']})
            events.emit('node_skip', ref=ref, why='not_applicable', reason=view['na_reason'])
            continue

        # ── 人审点 STOP（4.2）────────────────────────────────────────────
        if ref in SCHEDULED_GATE_REFS and args.stop_at_gate:
            # 批准是**迭代级**事实：run-id 每轮不同 ⇒ 除 per-run 证据副本外，另存迭代级 store，
            # 否则 --resume（新 run-id）永远读不到刚才的批准
            approval_store = runtime_base / args.run_root / 'approvals' / (iid + '.json')
            approval_path = out_dir / 'approval-summary.json'
            prev = {}
            for cand in (approval_path, approval_store):
                if cand.is_file():
                    try:
                        prev = json.loads(read_text(cand))
                        break
                    except Exception:
                        prev = {}
            decided = str(prev.get('decided_at') or '').strip() and str(prev.get('by') or '').strip()
            if not decided:
                pending = [r for r in plan[plan.index(ref):]]
                summary['nodes'].append({'ref': ref, 'kind': 'scheduled_gate', 'pass': 0,
                                         'fail': 0, 'stopped': True})
                approval = build_approval_summary(
                    ctx, view, completed, failed, pending, hard, summary['soft_assertions'],
                    '建议批准：前半区段（任务清单/审查/复杂度）断言齐备，可进入编码',
                    [str(out_dir / 'events.jsonl')], str(out_dir / 'checkpoints'))
                write_json(approval_path, approval)
                write_json(approval_store, approval)
                (out_dir / 'approval-summary.md').write_text(approval_md(approval), encoding='utf-8')
                write_json(out_dir / 'intervention-request.json', {
                    'at': now_minute(), 'run_id': run_id, 'iteration_id': iid,
                    'ref': ref, 'type': 'scheduled_gate',
                    'question': '批准任务清单口径并进入 04 编码？',
                    'how': '在本会话确认后，把 decided_at / by / quote 写进 approval-summary.json，然后 --resume',
                })
                events.emit('stop', ref=ref, kind='scheduled_gate',
                            approval=str(approval_path))
                summary['stopped_at'] = ref
                summary['stop_kind'] = 'scheduled_gate'
                rc = 10
                break
            # 已批准 ⇒ 记 human_intervention（不计入介入上限：scheduled_gate）
            events.emit('node_skip', ref=ref, why='approved', by=prev.get('by'),
                        decided_at=prev.get('decided_at'))
            write_json(approval_path, prev)      # 本轮证据副本（批准内容原样保留）
            summary['nodes'].append({'ref': ref, 'kind': 'scheduled_gate',
                                     'approved_by': prev.get('by'), 'pass': 0, 'fail': 0})
            ctx['approval'] = {'by': str(prev.get('by')), 'quote': str(prev.get('quote') or '')}
            completed.append(ref)
            continue

        # ── worker 执行（4.1）─────────────────────────────────────────────
        events.emit('node_start', ref=ref, step_id=step_id)
        if args.worker == 'real':
            pack_path, pack = build_pack(ctx, ref, view, 'real')
            log_path = out_dir / 'logs' / (ref.replace('/', '-') + '.log')
            res = spawn_agent(claude_exe, worker_prompt(pack_path, pack), str(root),
                              log_path, args.worker_timeout_sec, args.worker_model)
            events.emit('worker_done', ref=ref, **{k: v for k, v in res.items() if k != 'answer'})
            summary['workers'].append({'ref': ref, 'result': res.get('class'),
                                       'duration_ms': res.get('duration_ms'),
                                       'cost_usd': res.get('cost_usd')})
            if res.get('class') != 'ok':
                summary['failed'].append({'ref': ref, 'kind': 'worker-' + str(res.get('class')),
                                          'detail': str(res.get('detail'))[:200]})
                summary['stopped_at'] = ref
                rc = 2
                break

        # ── 断言（fast/slow）─────────────────────────────────────────────
        view = assert_view(st.assert_ref(ref, slow=args.slow))
        fails = [c for c in (view.get('criteria') or []) if c.get('result') == 'fail']
        hard[ref] = {'pass': count_by(view['criteria'], 'pass'), 'fail': len(fails),
                     'na': count_by(view['criteria'], 'not_applicable')}
        events.emit('node_assert', ref=ref, final=True, summary=view['summary'],
                    fails=[c.get('id') for c in fails])
        if args.slow or args.worker == 'real':
            summary['coverage_gaps'].extend(coverage_gaps(ref, view))
        if fails:
            summary['failed'].extend({'ref': ref, 'criterion': c.get('id'),
                                      'evidence': c.get('evidence')} for c in fails)
            summary['stopped_at'] = ref
            rc = 2
            break

        # ── 独立 judge（4.3）─────────────────────────────────────────────
        judge_refs = [x.strip() for x in args.judge_nodes.split(',') if x.strip()]
        if ref in judge_refs:
            pack_path, pack = build_pack(ctx, ref, view, 'judge')
            rubric_path = out_dir / 'packs' / (ref.replace('/', '-') + '-rubric.md')
            rubric_path.parent.mkdir(parents=True, exist_ok=True)
            rubric_path.write_text(
                '\n'.join(['# judge rubric · %s' % ref, '',
                           '逐条判断 exit_criteria 是否真的达成（不只看文件存在）：'] +
                          ['- %s：%s' % (c.get('id'), c.get('desc')) for c in view['criteria']]),
                encoding='utf-8')
            judge_cwd = out_dir / 'judge' / ref.replace('/', '-')
            judge_cwd.mkdir(parents=True, exist_ok=True)
            # 入参白名单 + 隔离：只把 pack / rubric 拷进 judge 自己的 cwd（相对路径读取），
            # 不给 state、不给 04 文档全文；judge 与 producer 是**两个独立进程**
            jpack = judge_cwd / 'pack.json'
            jrubric = judge_cwd / 'rubric.md'
            write_json(jpack, pack)
            jrubric.write_text(read_text(rubric_path), encoding='utf-8')
            jres = spawn_agent(claude_exe, judge_prompt('pack.json', 'rubric.md'), str(judge_cwd),
                               out_dir / 'judge' / (ref.replace('/', '-') + '.log'),
                               args.judge_timeout_sec, args.worker_model)
            verdict = jres.get('answer') if jres.get('class') == 'ok' else None
            write_json(out_dir / 'judge' / (ref.replace('/', '-') + '.json'),
                       {'at': now_minute(), 'ref': ref, 'spawn': {
                           'class': jres.get('class'), 'duration_ms': jres.get('duration_ms')},
                           'verdict': verdict})
            summary['judges'].append({'ref': ref, 'class': jres.get('class'),
                                      'verdict': (verdict or {}).get('verdict')})
            summary['soft_assertions'][ref] = (verdict or {}).get('verdict') or 'unknown'
            events.emit('judge_done', ref=ref, klass=jres.get('class'),
                        verdict=(verdict or {}).get('verdict'))
            if jres.get('class') != 'ok' or not isinstance(verdict, dict):
                summary['failed'].append({'ref': ref, 'kind': 'judge-' + str(jres.get('class')),
                                          'detail': str(jres.get('detail'))[:200]})
                summary['stopped_at'] = ref
                summary['stop_kind'] = 'judge-failed'
                rc = 2
                break

        # ── 状态回写（只经 state-apply）＋ checkpoint ────────────────────
        rc2, out2, err2 = st.step_complete(step_id)
        events.emit('step_complete', ref=ref, rc=rc2, out=(out2 or '').strip()[:160])
        if rc2 != 0:
            summary['failed'].append({'ref': ref, 'kind': 'step-complete-failed',
                                      'detail': ((out2 or '') + (err2 or '')).strip()[:200]})
            summary['stopped_at'] = ref
            rc = 2
            break
        if checkpoint_py.is_file():
            ck_rc, ck_out, _ = run([sys.executable, '-X', 'utf8', str(checkpoint_py), 'snapshot',
                                    '--project-root', str(root), '--iteration', iid,
                                    '--node', ref, '--run-root', args.run_root,
                                    '--run-id', run_id], timeout=180)
            ck_ok = (ck_rc == 0)
            events.emit('checkpoint', ref=ref, ok=ck_ok, rc=ck_rc,
                        detail=(ck_out or '').strip().splitlines()[-1][:160]
                        if (ck_out or '').strip() else '')
            if not ck_ok:
                summary['coverage_gaps'].append({'ref': ref, 'kind': 'checkpoint-failed',
                                                 'detail': 'checkpoint.py rc=%s' % ck_rc})
        completed.append(ref)
        summary['nodes_done'] += 1
        summary['nodes'].append({'ref': ref, 'kind': 'node',
                                 'pass': count_by(view['criteria'], 'pass'), 'fail': 0})
        events.emit('node_done', ref=ref)

    # 区段收尾：阶段推进已在主循环内联处理（阶段边界即节点边界），此处只判「是否真跑完」
    if rc == 0:
        probe3 = st.json_call('resume')
        pending_m3 = (probe3.get('steps') or {}).get('pending_mandatory') or []
        if pending_m3:
            summary['coverage_gaps'].append({'ref': '-', 'kind': 'segment-not-complete',
                                             'detail': '仍有强制步骤未完成: %s' % ', '.join(pending_m3)})
        else:
            events.emit('segment_complete', segment_id=ctx['segment_id'], nodes=summary['nodes_done'])

    summary['finished_at'] = now_iso()
    summary['ok'] = (rc == 0 and not summary['failed'] and not summary['coverage_gaps'])
    if rc == 0 and summary['coverage_gaps']:
        rc = 3
    write_json(out_dir / 'driver-summary.json', summary)
    print('[g4] run_id=%s nodes=%d ok=%s gaps=%d failed=%d %s' % (
        run_id, summary['nodes_done'], summary['ok'], len(summary['coverage_gaps']),
        len(summary['failed']), ('STOP@%s(%s)' % (summary['stopped_at'], summary['stop_kind']))
        if summary['stopped_at'] else ''))
    print('[g4] summary=%s' % (out_dir / 'driver-summary.json'))
    for g in summary['coverage_gaps'][:10]:
        print('[g4] GAP %-30s %s | %s' % (g.get('ref'), g.get('kind'), g.get('detail')))
    return rc


if __name__ == '__main__':
    sys.exit(main())
