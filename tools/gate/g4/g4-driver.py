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
         [--worker none|real] [--worker-timeout-sec 420]
         [--worker-model group/deepseek-v4.1-flash[1m]] [--worker-deny-tools ...]
         [--judge-nodes 04/step-7-code-review] [--judge-model group/glm-5.3[1m]]
         [--stop-at-gate/--no-stop-at-gate] [--slow]
         [--state-apply <脚本>] [--engine-root <引擎仓库根>]

退出码：0 = 区段跑完且无缺口；2 = 断言 fail；3 = 无 fail 但覆盖率有缺口；
        10 = 停在人审点（等批准后 --resume）；11 = 需人工介入但无批准依据（不自动推进相位）；
        1 = 运行错误。
"""

import argparse
import datetime
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
import time

SCHEDULED_GATE_REFS = {'04/step-1-6-user-confirm'}
SEGMENT_PHASES = ('04', '05')
NODE_SPEC_ROOT = ('engine', 'flow', 'node-spec')

# ★ 方案 A（2026-12-13 用户拍板）：收紧 worker 探索面 + 换模型。
#   `claude --help` 实测支持 --disallowedTools（逗号分隔）。
#   ★ 必须同时封 `PowerShell`：本机 claude 暴露 Windows 原生 PowerShell 工具，
#     只封 Bash 时 worker 会改用 PowerShell 照样跑命令（2026-12-13 负向对照实测：
#     目标文件被 `Set-Content` 创建成功）。封住后 ToolSearch 也取不到该工具。
#   ★ 05 保留 shell：`05/step-0-frontend-build` 要产出 `05-frontend-build.log`，
#     `cmd_exit npm run build` 只验退出码、日志文件无人代写；封死 shell 会让区段必挂 05。
WORKER_DENY_TOOLS_04 = 'Bash,PowerShell,Glob,Grep,WebFetch,Task'
WORKER_DENY_TOOLS_05 = 'Glob,Grep,WebFetch,Task'
# judge 只读 pack/rubric：连 Write/Edit 一并封，避免评审期改动产物
JUDGE_DENY_TOOLS = 'Bash,PowerShell,Glob,Grep,WebFetch,Task,Write,Edit'
# 原 CLI 默认 `crowllm/step-5-preview:free[1m]` 在长任务上不守「只输出 JSON」契约
# （`runs/G4-2026-12-12-003` 1270 s 输出工具轨迹；`-005` team-code 64 min 同症）。
DEFAULT_WORKER_MODEL = 'group/deepseek-v4.1-flash[1m]'
DEFAULT_JUDGE_MODEL = 'group/glm-5.3[1m]'
# 任务清单 ADDED 行（与 `scripts/check-added-files.py` 同口径）
ADDED_ROW = re.compile(r'\|\s*ADDED\s*\|\s*`([^`]+)`')
BASE_HINT = re.compile(r'相对\s*`([^`]*[/\\][^`]*)`')
TASK_LIST_REL = ('04-开发任务清单.md', '04-开发实现/04-开发任务清单.md')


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


# ── 闭环指标落账（2026-12-14 · P0.3 管道已存在；驱动只负责调用，全部 fail-open）──
def _human_minutes_between(start_minute, end_minute):
    """两个 `YYYY-MM-DDTHH:MM` 之间的整数分钟；解析失败 / 负值 / 跨日 >1440 ⇒ None。"""
    fmt = '%Y-%m-%dT%H:%M'
    try:
        a = datetime.datetime.strptime(str(start_minute or '').strip(), fmt)
        b = datetime.datetime.strptime(str(end_minute or '').strip(), fmt)
    except Exception:
        return None
    minutes = int(round((b - a).total_seconds() / 60.0))
    if minutes < 0 or minutes > 1440:
        return None
    return minutes


def emit_intervention_request(events, st, ctx, ref, run_id, at=''):
    """人审点 STOP 时登记一条 blocking 介入；失败只记事件，不改退出码。"""
    iid = str(ctx.get('iteration_id') or '')
    phase, _, step = str(ref).partition('/')
    asked = at or now_minute()
    data = {
        'intervention_id': 'INT-%s-%s-%s' % (iid, run_id, step or ref),
        'iteration_id': iid,
        'phase': phase,
        'step_id': step or ref,
        'origin': 'driver',
        'blocking': True,
        'type': 'approval',
        'requested_at': asked,
        'resolved_at': '',
        'human_minutes': '',
        'resolution': '',
        'channel': 'g4-driver',
        'scheduled_gate': True,
    }
    path = pathlib.Path(ctx['out_dir']) / 'intervention-request.metrics.json'
    try:
        write_json(path, data)
        rc, out, err = st.call('intervention-request', '--file', str(path))
    except Exception as exc:  # noqa: BLE001
        rc, out, err = 1, '', str(exc)
    if rc != 0:
        events.emit('intervention_failed', kind='request', rc=rc,
                    detail=((out or '') + (err or ''))[:200])
        return False
    if 'ALREADY REQUESTED' in ((out or '') + (err or '')):
        events.emit('intervention_already', intervention_id=data['intervention_id'])
        return True
    events.emit('intervention_requested', intervention_id=data['intervention_id'],
                requested_at=asked, text=(out or '').strip()[:160])
    return True


def emit_intervention_resolve(events, st, ctx, ref, run_id, by='', quote=''):
    """批准后用 request 的 `at` 算 human_minutes 并回填；算不出写 unknown（禁 0）。"""
    iid = str(ctx.get('iteration_id') or '')
    phase, _, step = str(ref).partition('/')
    asked = ''
    try:
        asked = str(json.loads(read_text(pathlib.Path(ctx['out_dir']) / 'intervention-request.json'))
                    .get('at') or '')
    except Exception:
        asked = ''
    resolved = now_minute()
    minutes = _human_minutes_between(asked, resolved)
    data = {
        'intervention_id': 'INT-%s-%s-%s' % (iid, run_id, step or ref),
        'iteration_id': iid,
        'resolved_at': resolved,
        'human_minutes': minutes if minutes is not None else 'unknown',
        'resolution': ('approved: %s' % (quote or by or 'ide')).strip(),
        'channel': 'g4-driver',
    }
    path = pathlib.Path(ctx['out_dir']) / 'intervention-resolve.metrics.json'
    try:
        write_json(path, data)
        rc, out, err = st.call('intervention-resolve', '--file', str(path))
    except Exception as exc:  # noqa: BLE001
        rc, out, err = 1, '', str(exc)
    if rc != 0:
        events.emit('intervention_failed', kind='resolve', rc=rc,
                    detail=((out or '') + (err or ''))[:200])
        return False
    events.emit('intervention_resolved', intervention_id=data['intervention_id'],
                human_minutes=data['human_minutes'], text=(out or '').strip()[:160])
    return True


class Heartbeat(object):
    """长任务活动心跳：每 interval 秒追加一条 activity；异常一律 fail-open。"""

    def __init__(self, events, st, ctx, ref, command_id, interval=60):
        self.events = events
        self.st = st
        self.ctx = ctx
        self.ref = ref
        self.command_id = command_id
        self.interval = interval
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        if self.interval <= 0:
            return
        self._thread = threading.Thread(target=self._loop, name='g4-heartbeat', daemon=True)
        self._thread.start()

    def stop(self, timeout=5):
        """停心跳并**等线程退出**。

        ★ 2026-12-15（迭代 2026-12-14-003 · D-1）：原实现只 `set()` 不 `join()` ⇒
          已在执行的那一拍 `beat()` 会在 `stop()` 返回后补写 1 条 activity
          （实测 spawn 返回时 6 条 → +1.2s 后 7 条），使 `segment-runs` 的 `stalled`
          判定被晚到一拍的心跳延后最多一个 interval。join 超时不致命（daemon 线程随进程退出）。
        """
        self._stop.set()
        t = self._thread
        if t is not None and t.is_alive():
            try:
                t.join(timeout)
            except Exception:  # noqa: BLE001
                pass

    def beat(self):
        phase, _, step = str(self.ref).partition('/')
        stamp = now_iso()
        data = {
            'ts': stamp,
            'iteration_id': str(self.ctx.get('iteration_id') or ''),
            'phase': phase,
            'step_id': step or self.ref,
            'kind': 'worker',
            'command_id': self.command_id,
            'last_progress_at': stamp,
            'detail': 'g4-driver worker running',
        }
        path = pathlib.Path(self.ctx['out_dir']) / 'activity.metrics.json'
        try:
            write_json(path, data)
            rc, out, err = self.st.call('activity-record', '--file', str(path))
        except Exception as exc:  # noqa: BLE001
            rc, out, err = 1, '', str(exc)
        if rc != 0:
            self.events.emit('activity_failed', rc=rc,
                             detail=((out or '') + (err or ''))[:200])
            return False
        return True

    def _loop(self):
        while not self._stop.wait(self.interval):
            self.beat()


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


def envelope_model(env):
    """从 claude 信封取模型名：优先 `modelUsage` 的 key（单模型时唯一且可靠）。"""
    usage = (env or {}).get('modelUsage')
    if isinstance(usage, dict) and usage:
        return ','.join(str(k) for k in usage.keys())
    m = re.search(r'"model"\s*:\s*"([^"]+)"', str((env or {}).get('result') or ''))
    return m.group(1) if m else ''


def sha256_pair(*paths):
    """pack + rubric 的 sha256（按文件字节顺序拼接，供 judge 凭证）。"""
    h = hashlib.sha256()
    for p in paths:
        h.update(pathlib.Path(p).read_bytes())
    return h.hexdigest()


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


def spawn_agent(claude_exe, prompt, cwd, log_path, timeout_sec, model='', deny_tools='',
                heartbeat=None):
    """spawn 一个非交互子 Agent；返回分类结果。

    ★ 2026-12-11 实测修正：原来用「日志 fd 直写 + exit 后读文件」会偶发读到不完整末尾
      （T9/T10 两次把已成功的 judge 判成 `no-result-envelope`，事后同文件可正常解析）
      ⇒ 改为 **PIPE + communicate**：父进程持有流，读到 EOF 即完整；同时仍把完整文本落日志。

    ★ 2026-12-13（方案 A）：`deny_tools` 追加 `--disallowedTools`。
      参数顺序有坑：该选项是**变参** `<tools...>`，若插在 prompt 之前会把 prompt 吞成工具名
      ⇒ 一律 **prompt 之后**追加，且整串用逗号形式单 token。
    """
    pathlib.Path(cwd).mkdir(parents=True, exist_ok=True)
    pathlib.Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    cmd = [claude_exe, '-p', '--output-format', 'json', '--permission-mode', 'acceptEdits']
    if model:
        cmd += ['--model', model]
    cmd.append(prompt)
    if deny_tools:
        cmd += ['--disallowedTools', deny_tools]
    started = datetime.datetime.now()
    try:
        proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                creationflags=0x08000000)  # CREATE_NO_WINDOW
    except Exception as exc:
        return {'class': 'spawn-error', 'detail': str(exc)[:240], 'duration_ms': 0}
    timed_out = False
    if heartbeat is not None:
        try:
            heartbeat.start()
        except Exception:
            pass
    try:
        out, _ = proc.communicate(timeout=timeout_sec)
    except subprocess.TimeoutExpired:
        timed_out = True
        kill_tree(proc.pid)
        try:
            out, _ = proc.communicate(timeout=30)
        except Exception:
            out = b''
    finally:
        if heartbeat is not None:
            try:
                heartbeat.stop()
            except Exception:
                pass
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
                'duration_ms': dur, 'session_id': env.get('session_id') or ''}
    return {'class': 'ok', 'detail': 'ok', 'duration_ms': dur, 'answer': answer,
            'cost_usd': env.get('total_cost_usd'),
            'session_id': env.get('session_id') or '',
            'model': envelope_model(env)}


# ── pack 构建 ──────────────────────────────────────────────────────────────
def node_spec_artifact(engine_root, ref):
    """从 node-spec 的 `artifact:` 行取主产物路径（缩小 worker 的探索面）。"""
    phase, _, step_id = ref.partition('/')
    p = pathlib.Path(engine_root).joinpath(*NODE_SPEC_ROOT) / phase / (step_id + '.yaml')
    if not p.is_file():
        return ''
    m = re.search(r'^artifact:\s*"?([^"\n]+)"?\s*$', read_text(p), re.M)
    return m.group(1).strip() if m else ''


def iteration_dir(ctx):
    return pathlib.Path(ctx['project_root']) / 'docs' / 'iterations' / ctx['iteration_id']


def task_list_path(ctx):
    """定位本迭代的 04 任务清单（两种目录版式）。"""
    for rel in TASK_LIST_REL:
        p = iteration_dir(ctx) / rel
        if p.is_file():
            return p
    return None


def resolve_spec_path(ctx, hint):
    """把 node-spec 的 `{engine}` / `{iteration_id}` 占位符解析成绝对路径。

    ★ `{engine}` = **已部署的 skill 根**（0003/.codebuddy/skills/iteration-workflow），
      不是引擎仓库根 —— 与 state-apply 的断言解析口径一致。
    """
    if not hint:
        return ''
    s = str(hint).replace('{iteration_id}', ctx['iteration_id'])
    s = s.replace('{engine}', str(ctx.get('skill_root') or ''))
    return '' if '{' in s else s


def parse_added_paths(ctx):
    """任务清单 `| ADDED | `path` |` 行，返回 [(绝对路径)]（与 check-added-files.py 同口径）。"""
    p = task_list_path(ctx)
    if not p:
        return []
    text = read_text(p)
    base = ''
    m = BASE_HINT.search(text)
    if m:
        base = m.group(1).strip().strip('/').strip('\\')
    out = []
    for m2 in ADDED_ROW.finditer(text):
        rel = m2.group(1).strip()
        if not rel or '..' in rel:
            continue
        if base and '/' in base and not rel.startswith(base):
            rel = base + '/' + rel
        out.append(str(pathlib.Path(ctx['project_root']) / rel))
    return out


def node_spec_criteria_args(engine_root, ref):
    """从 node-spec YAML 取每条判据的 `args`（至少 headings）。

    ★ 2026-12-13 实跑：`resume --assert` 的 JSON **不含 args** ⇒ pack 里 args 为空、
      「逐字标题」交底落空（worker 写「## 一、审查结论」）。判据的机械约束只能从
      node-spec 原文取。
    """
    phase, _, step_id = ref.partition('/')
    p = pathlib.Path(engine_root).joinpath(*NODE_SPEC_ROOT) / phase / (step_id + '.yaml')
    if not p.is_file():
        return {}
    out, cur, in_args, in_heads = {}, '', False, False
    for raw in read_text(p).splitlines():
        line = raw.rstrip()
        m_id = re.match(r'^\s*-\s*id:\s*"?([^"\s]+)"?', line)
        if m_id:
            cur = m_id.group(1)
            out[cur] = {}
            in_args = in_heads = False
            continue
        if not cur:
            continue
        if re.match(r'^\s*args:\s*$', line):
            in_args, in_heads = True, False
            continue
        if in_args:
            if re.match(r'^\s*[A-Za-z0-9_]+:\s*', line) and not line.lstrip().startswith('-'):
                in_heads = line.strip().startswith('headings:')
                continue
            m_item = re.match(r'^\s*-\s*"?([^"]+?)"?\s*$', line)
            if m_item and in_heads:
                out[cur].setdefault('headings', []).append(m_item.group(1).strip())
    return out


def build_pack_references(ctx, artifact_path, ref=''):
    """worker 的**参考文件白名单**（pack 自身另算），≤3 条，只给判定必需的。"""
    refs = []
    if artifact_path and pathlib.Path(artifact_path).is_file() and not is_control_plane(artifact_path):
        refs.append(artifact_path)
    if ref == COMPLEXITY_NODE:
        doc = pathlib.Path(ctx.get('engine_root') or '').joinpath(*COMPLEXITY_SCORING_DOC)
        if doc.is_file():
            refs.append(str(doc))
    base = iteration_dir(ctx)
    for rel in ('03-技术方案.md', '01-需求分析与设计/01-需求记录.md',
                '01-需求记录.md', '04-代码审查报告.md'):
        cand = base / rel
        if cand.is_file() and str(cand) not in refs:
            refs.append(str(cand))
        if len(refs) >= 3:
            break
    return refs[:3]


COMPLEXITY_NODE = '04/step-5-6-complexity-actual'
COMPLEXITY_LEVELS = ('🟢', '🟡', '🔴')
COMPLEXITY_SCORING_DOC = ('engine', 'flow', 'complexity-scoring.md')


def apply_complexity_actual(st, ctx, answer):
    """把 worker 判定的复杂度实际值写回 state（只经 state-apply patch）。

    ★ 2026-12-13：`04/step-5-6-complexity-actual` 的判据要求 state 里有
      `complexity_actual`，但 driver 原先没有回填能力 ⇒ 只能人工预置。
      现在由 worker 按 `complexity-scoring.md` 判 9 因素并回传取值，driver 校验后落盘。
    """
    val = str((answer or {}).get('complexity_actual') or '').strip()
    note = str((answer or {}).get('complexity_note') or '').strip()
    if not val:
        return 2, 'worker 未返回 complexity_actual'
    if val not in COMPLEXITY_LEVELS:
        return 2, '非法取值 %r（允许 %s）' % (val, '/'.join(COMPLEXITY_LEVELS))
    payload = {'complexity_actual': val}
    if note:
        payload['complexity_actual_note'] = note[:200]
    p = pathlib.Path(ctx['out_dir']) / 'complexity-actual.json'
    write_json(p, payload)
    rc, out, err = st.call('patch', '--allow-new', '--file', str(p))
    return rc, ((out or '') + (err or '')).strip()


def is_control_plane(path):
    """state.yaml / ACTIVE 一律不得交给 worker 写（实跑中 worker 直接改坏过 state）。"""
    p = str(path or '').replace('\\', '/').lower().rstrip('/')
    return p.endswith('.state.yaml') or p.endswith('/active') or p.endswith('.state.archived.yaml')


def build_pack(ctx, ref, view, mode):
    phase, step_id = ref.split('/', 1)
    artifact_path = resolve_spec_path(ctx, node_spec_artifact(ctx.get('engine_root', ''), ref))
    spec_args = node_spec_criteria_args(ctx.get('engine_root', ''), ref)
    pack = {
        'pack_version': 1,
        'mode': mode,
        'node_ref': ref,
        'phase': phase,
        'step_id': step_id,
        'iteration_id': ctx['iteration_id'],
        'project_root': str(ctx['project_root']),
        'artifact_hint': artifact_path or node_spec_artifact(ctx.get('engine_root', ''), ref),
        # ★ 方案 A：worker 的读/写白名单，写盘口径 = 主产物 + 任务清单 ADDED（不含其它）
        'references': [p for p in build_pack_references(ctx, artifact_path, ref) if not is_control_plane(p)],
        'write_allow': [p for p in (([artifact_path] if artifact_path else []) + parse_added_paths(ctx))
                        if not is_control_plane(p)],
        'exit_criteria': [
            {'id': c.get('id'), 'desc': c.get('desc'), 'tier': c.get('tier'),
             'result': c.get('result'), 'evidence': c.get('evidence'),
             # ★ 2026-12-13 首跑实证：只给 desc 时 worker 写「## 一、结论摘要」，
             #   而断言逐字要求 `## 结论摘要` ⇒ 机械约束（headings 等）必须原样交底。
             'args': c.get('args') or spec_args.get(c.get('id')) or {}}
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
        lines.append('主产物（绝对路径）：%s' % pack['artifact_hint'])
        if str(pack['artifact_hint']).lower().endswith('.json'):
            lines.append('  主产物是 JSON：至少写入 {"node":"%s","files":["<本次改动的相对路径>"]}'
                         % pack.get('node_ref'))
    refs = pack.get('references') or []
    lines.append('可读文件白名单（只有这些，禁止其它任何读取/检索）：')
    lines.append('  - pack 自身：%s' % pack_path)
    for r in refs:
        lines.append('  - %s' % r)
    allow = pack.get('write_allow') or []
    lines.append('可写文件白名单（只有这些，禁止创建/修改其它任何文件）：')
    if not allow:
        lines.append('  （本节点无需写文件：核对既有产物后直接输出 JSON，禁止改 state.yaml / ACTIVE）')
    for a in allow:
        lines.append('  - %s' % a)
    heads = []
    for c in (pack.get('exit_criteria') or []):
        for h in ((c.get('args') or {}).get('headings') or []):
            if h not in heads:
                heads.append(h)
    if heads:
        lines.append('判据要求以下字符串**逐字出现在某个 Markdown 标题行里**'
                     '（可加前后缀，如 `### AC-1 …`；写成正文不算）：')
        for h in heads:
            lines.append('  - %s' % h)
    # ★ 2026-12-13 实跑：任务清单缺 `| ADDED |` 行 ⇒ 下游 step-3-team-code 的
    #   ec-added-files 直接 rc=2（0 个 ADDED 视为配置错误），且写面只剩 manifest、worker 写不出文件。
    if str(pack.get('node_ref')) == '04/step-1-task-list':
        lines.append('本清单**必须**含变更清单表，每行写成：`| ADDED | `<相对项目根的路径>` |`'
                     '（或 `| MODIFIED | `<路径>` |`）；格式不符会让下游编码节点判失败。')
    lines += [
        '硬约束（违反即判失败，driver 会核文件时间戳与数量）：',
        '  1) 只准写上面「可写白名单」里的文件；写其它文件 = 越界，本轮判失败。',
        '  2) 只准读上面「可读白名单」里的文件；禁止 Glob/Grep/遍历/全仓检索。',
        '  3) **自检**：工具调用累计超过 3 次仍未开始写文件 ⇒ 立即停止探索，直接写主产物再输出 JSON。',
        '  4) 先写文件、再输出 JSON；不要边想边输出。',
        '目标：让 pack.exit_criteria 全部满足（判据由 driver 机械断言，不看你自述）。',
        '禁止改 state.yaml/ACTIVE、禁止版本库提交。',
    ]
    if pack.get('phase') != '05':
        lines.append('禁止跑构建（构建另有节点）。')
    lines += [
        '完成后**只输出一个 JSON**（不要 markdown 代码块、不要解释、不要工具调用记录）：',
    ]
    if pack.get('node_ref') == COMPLEXITY_NODE:
        lines += [
            '本节点必须额外判定复杂度实际值（按参考文档的分档规则，取值只能是 🟢 / 🟡 / 🔴）：',
            '{"node_ref":"%s","done":true,"artifacts":[],"commands":[],'
            '"complexity_actual":"🟢|🟡|🔴","complexity_note":"<≤100字>","notes":"<≤300字>"}'
            % pack['node_ref'],
        ]
    else:
        lines.append(
            '{"node_ref":"%s","done":true,"artifacts":["<相对路径>"],"commands":["<命令>"],"notes":"<≤300字>"}'
            % pack['node_ref'])
    return '\n'.join(lines)


def judge_prompt(pack_path, rubric_path, schema=None):
    lines = [
        '你是独立评审者（judge）。你只依据两个输入做判定，不读其它文档、不看历史对话：',
        '  1) pack：%s' % pack_path,
        '  2) rubric：%s' % rubric_path,
        '产物原文已拷进当前工作目录（见 pack.references / pack.artifact_local，均为相对路径）；',
        '只准读 pack、rubric 与这些相对路径文件：禁止 Read cwd 之外的绝对路径（会被拒）、禁止检索。',
        '工具调用总数 ≤ 6 次；读完输入后立即给结论。',
        '按 rubric 逐条判定 pack 中的产物是否达到要求，只输出一个 JSON（无 markdown 包裹）：',
    ]
    if isinstance(schema, dict) and schema:
        # ★ rubric JSON 自带 output_schema 时以它为准（verdict/critical/scores/reason/evidence）
        lines.append(json.dumps(schema, ensure_ascii=False))
    else:
        lines.append('{"verdict":"pass|fail","score":<0-100>,"findings":[{"id":"<rubric id>",'
                     '"pass":true,"reason":"<≤200字>"}]}')
    return '\n'.join(lines)


# ── 独立 judge（4.3）＋ node-spec 兼容落盘 ────────────────────────────────────
JUDGE_SPEC_RUN_ROOT = ('runtime', 'm2b-gate1', 'runs')


def spec_judge_path(ctx, ref):
    """node-spec `ec-soft-judge` 固定读取路径（与 node-spec 的 {engine} 口径一致）。"""
    return (pathlib.Path(ctx['skill_root']).joinpath(*JUDGE_SPEC_RUN_ROOT)
            / ctx['iteration_id'] / 'judge' / (ref.replace('/', '-') + '.json'))


def _rubric_file(ctx, ref):
    phase, _, step_id = ref.partition('/')
    p = (pathlib.Path(ctx['skill_root']) / 'engine' / 'flow' / 'node-spec' / 'rubrics'
         / ('%s-%s.json' % (phase, step_id)))
    return p if p.is_file() else None


def render_judge_rubric(ctx, ref, view):
    """judge 的 rubric.md：优先 rubric JSON（维度/权重/critical/verdict_rule/output_schema）。

    ★ 2026-12-13 补验：原来只把 exit_criteria 的 id/desc 给 judge ⇒ rubric 里的
      critical 维度与权重根本没进 judge 输入，`ec-soft-judge` 的「critical 判负即阻断」
      无从判定（judge 也不可能产出 critical）。缺 rubric 文件时退回旧口径。
    """
    p = _rubric_file(ctx, ref)
    if p:
        try:
            data = json.loads(read_text(p).lstrip('\ufeff'))
        except Exception:
            data = None
        if isinstance(data, dict) and isinstance(data.get('dimensions'), list):
            lines = ['# judge rubric · %s（%s）' % (ref, data.get('rubric_id') or ''),
                     '', '目的：%s' % (data.get('purpose') or ''), '',
                     '逐条判定（critical=true 的维度判负 ⇒ critical=true 且 verdict=fail）：', '']
            for d in data['dimensions']:
                if not isinstance(d, dict):
                    continue
                lines.append('- %s（weight=%s，critical=%s）：%s' % (
                    d.get('id'), d.get('weight'),
                    'true' if d.get('critical') else 'false', d.get('desc')))
            lines += ['', '判定规则：%s' % (data.get('verdict_rule') or ''), '',
                      '证据要求：evidence 每条写成 `file:section`，必须能在产物原文中核到。']
            schema = data.get('output_schema') if isinstance(data.get('output_schema'), dict) else {}
            if schema:
                lines += ['', '只输出一个 JSON（字段名与下面一致，无 markdown 包裹）：',
                          json.dumps(schema, ensure_ascii=False, indent=2)]
            return '\n'.join(lines), schema
    lines = ['# judge rubric · %s' % ref, '',
             '逐条判断 exit_criteria 是否真的达成（不只看文件存在）：'] + [
        '- %s：%s' % (c.get('id'), c.get('desc')) for c in view['criteria']]
    return '\n'.join(lines), {}


def spec_judge_payload(ref, iid, answer, creds):
    """把 judge 原始答案归一成 node-spec 口径（state-apply 只认顶层 verdict 字符串）。

    ★ 2026-12-13 补验：driver 原落盘是 {"verdict": {...}} 嵌套结构，原样拷到
      node-spec 路径会被 state-apply 判 `verdict 非法`。这里摊平并补齐四凭证。
    """
    ans = answer if isinstance(answer, dict) else {}
    findings = ans.get('findings') if isinstance(ans.get('findings'), list) else []
    verdict = str(ans.get('verdict') or '').lower()
    if verdict not in ('pass', 'fail'):
        verdict = 'fail'
    critical = ans.get('critical')
    if not isinstance(critical, bool):
        # 旧口径（findings 按 exit_criteria 逐条）：fail 一律按 critical 处理，不静默放行
        critical = (verdict == 'fail')
    scores = ans.get('scores') if isinstance(ans.get('scores'), dict) else {}
    if not scores and isinstance(ans.get('score'), (int, float)):
        scores = {'overall': ans.get('score')}
    evidence = ans.get('evidence') if isinstance(ans.get('evidence'), list) else []
    if not evidence:
        evidence = ['%s: %s' % (f.get('id'), str(f.get('reason'))[:200])
                    for f in findings if isinstance(f, dict)]
    reason = str(ans.get('reason') or '').strip()
    if not reason:
        bad = [f for f in findings if isinstance(f, dict) and not f.get('pass')]
        reason = '；'.join('%s: %s' % (f.get('id'), str(f.get('reason'))[:80]) for f in bad) \
            or ('judge verdict=%s' % verdict)
    payload = {
        'node': ref, 'iteration_id': iid,
        'verdict': verdict, 'critical': bool(critical),
        'reason': reason[:400], 'scores': scores, 'evidence': evidence[:12],
        'judge': 'independent-agent', 'at': now_minute(),
        'judged_at': creds.get('judged_at') or now_iso(),
        'session_id': creds.get('session_id') or '',
        'model': creds.get('model') or '',
        'inputs_hash': creds.get('inputs_hash') or '',
        'source': 'g4-driver/run_judge',
    }
    if findings:
        payload['findings'] = findings
    return payload


def write_spec_judge(ctx, ref, answer, creds):
    """driver 兼容落盘：归一化后写到 node-spec 固定路径（仅 --judge-nodes 命中时调用）。"""
    if os.environ.get('STATE_APPLY_ROOT'):
        # 隔离根下 node-spec 的 {engine} 仍指真实 skill 根 ⇒ 不写，避免污染真实 runtime
        return None
    p = spec_judge_path(ctx, ref)
    write_json(p, spec_judge_payload(ref, ctx['iteration_id'], answer, creds))
    return p


def run_judge(ctx, ref, view, claude_exe, args):
    """独立 judge：cwd 隔离 + 白名单输入；结论双落盘（driver 证据 + node-spec 固定路径）。"""
    pack_path, pack = build_pack(ctx, ref, view, 'judge')
    out_dir = pathlib.Path(ctx['out_dir'])
    judge_dir = out_dir / 'judge'
    judge_dir.mkdir(parents=True, exist_ok=True)
    rubric_text, schema = render_judge_rubric(ctx, ref, view)
    rubric_path = out_dir / 'packs' / (ref.replace('/', '-') + '-rubric.md')
    rubric_path.parent.mkdir(parents=True, exist_ok=True)
    rubric_path.write_text(rubric_text, encoding='utf-8')
    # 入参白名单 + 隔离：只把 pack / rubric 拷进 judge 自己的 cwd（相对路径读取），
    # 不给 state、不给 04 文档全文；judge 与 producer 是**两个独立进程**
    judge_cwd = judge_dir / ref.replace('/', '-')
    judge_cwd.mkdir(parents=True, exist_ok=True)
    jpack = judge_cwd / 'pack.json'
    jrubric = judge_cwd / 'rubric.md'
    # ★ 2026-12-13 补验实测：非交互 judge **无法 Read cwd 之外的文件**（permission_denials）
    #   ⇒ 把 pack.references 指向的产物/方案拷进 judge cwd，pack 内改写成相对路径。
    inputs_dir = judge_cwd / 'inputs'
    local_refs, local_artifact = [], ''
    hint = str(pack.get('artifact_hint') or '')
    for i, src in enumerate(pack.get('references') or []):
        sp = pathlib.Path(src)
        if not sp.is_file():
            continue
        rel = 'inputs/%02d-%s' % (i + 1, sp.name)
        inputs_dir.mkdir(parents=True, exist_ok=True)
        (judge_cwd / rel).write_bytes(sp.read_bytes())
        local_refs.append(rel)
        if hint and sp.resolve() == pathlib.Path(hint).resolve():
            local_artifact = rel
    if local_refs:
        pack['references'] = local_refs
    pack['artifact_local'] = local_artifact
    pack['judge_note'] = ('产物原文在 cwd 内的 artifact_local / references（相对路径）；'
                          'cwd 之外的绝对路径一律读不到。')
    write_json(jpack, pack)
    jrubric.write_text(read_text(rubric_path), encoding='utf-8')
    jres = spawn_agent(claude_exe, judge_prompt('pack.json', 'rubric.md', schema), str(judge_cwd),
                       judge_dir / (ref.replace('/', '-') + '.log'),
                       args.judge_timeout_sec, args.judge_model, JUDGE_DENY_TOOLS)
    verdict = jres.get('answer') if jres.get('class') == 'ok' else None
    # ★ 方案 A：judge 凭证四件（session_id / model / judged_at / inputs_hash）
    creds = {'session_id': jres.get('session_id') or '',
             'model': jres.get('model') or args.judge_model,
             'judged_at': now_iso(),
             'inputs_hash': sha256_pair(jpack, jrubric)}
    write_json(judge_dir / (ref.replace('/', '-') + '.json'),
               {'at': now_minute(), 'ref': ref, 'judged_at': creds['judged_at'],
                'session_id': creds['session_id'], 'model': creds['model'],
                'inputs_hash': creds['inputs_hash'],
                'spawn': {'class': jres.get('class'), 'duration_ms': jres.get('duration_ms'),
                          'deny_tools': JUDGE_DENY_TOOLS},
                'verdict': verdict})
    # ★ 2026-12-13 补验根因：node-spec 固定读 {engine}/runtime/m2b-gate1/runs/{iid}/judge/，
    #   而 driver 落 runtime/<run_root>/runs/<run_id>/judge/ ⇒ slow 断言恒 skipped。
    #   命中 --judge-nodes 时同一份结论归一化后再写一份到 node-spec 路径。
    spec_path = write_spec_judge(ctx, ref, verdict, creds) if isinstance(verdict, dict) else None
    return {'res': jres, 'verdict': verdict, 'spec_path': spec_path, 'creds': creds}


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


def apply_na_steps(st, na_spec, phase=''):
    """按 `--na-steps "05/step-0-frontend-build:理由;05/step-3-5-real-link:理由"` 标 n/a。

    用途：样本与某类节点无关（如纯文档迭代无前端构建 / 无真链路）时，
    让「不适用」也走 state-apply（R-control），而不是靠人工在窗口里补。
    返回 [(ref, rc)]。
    """
    out = []
    for item in (na_spec or '').split(';'):
        item = item.strip()
        if not item or ':' not in item:
            continue
        ref, reason = item.split(':', 1)
        ref = ref.strip()
        if phase and not ref.startswith(phase + '/'):
            continue
        rc, o, e = st.call('step-na', '--id', ref.split('/', 1)[1],
                           '--reason', reason.strip() or '本迭代不适用')
        out.append((ref, rc))
    return out


def parse_phase_steps_md(engine_root):
    """解析 `engine/flow/phase-steps.md` 的步骤表 ⇒ ({id: {name, mandatory}}, 行序)。

    用途：阶段边界自动 append 下一阶段 step（协议限制：只能 advance 之后 append）。
    """
    rows, order = {}, []
    p = pathlib.Path(engine_root) / 'engine' / 'flow' / 'phase-steps.md'
    if not p.is_file():
        return rows, order
    for line in read_text(p).splitlines():
        m = re.match(r'^\|\s*(step-[A-Za-z0-9_.\-]+)\s*\|\s*([^|]+?)\s*\|\s*(✅|—)\s*\|', line)
        if not m:
            continue
        sid, name, flag = m.group(1), m.group(2).strip(), m.group(3)
        rows[sid] = {'name': name, 'mandatory': flag == '✅'}
        order.append(sid)
    return rows, order


def append_phase_steps(st, engine_root, phase, spec_index):
    """把下一阶段「有 node-spec 的 step」按 phase-steps.md 行序 append 进 state。

    返回 (rc, 文本)。协议要求必须 `phase-advance` 之后才能 append（state-apply 硬校验）。
    """
    rows, order = parse_phase_steps_md(engine_root)
    ids = [sid for sid, ph in spec_index.items() if ph == phase]
    if not ids:
        return 1, 'node-spec 无该阶段步骤'
    ids.sort(key=lambda x: order.index(x) if x in order else 999)
    payload = ';'.join(
        '%s|%s|pending|%s' % (sid, rows.get(sid, {}).get('name', sid),
                              'true' if rows.get(sid, {}).get('mandatory', True) else 'false')
        for sid in ids)
    rc, out, err = st.call('append-steps', '--steps', payload)
    return rc, ((out or '') + (err or '')).strip()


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
    ap.add_argument('--worker-model', default=DEFAULT_WORKER_MODEL,
                    help='透传给 claude -p --model（默认 %s；原 CLI 默认 step-5-preview 不守 JSON 契约）'
                         % DEFAULT_WORKER_MODEL)
    ap.add_argument('--worker-deny-tools', default='',
                    help='覆盖 worker 工具黑名单（默认 04=%s / 05=%s）'
                         % (WORKER_DENY_TOOLS_04, WORKER_DENY_TOOLS_05))
    ap.add_argument('--worker-timeout-sec', type=int, default=420,
                    help='单节点 worker 上限（方案 A：21min 级失败要在 7min 内暴露）')
    ap.add_argument('--judge-model', default=DEFAULT_JUDGE_MODEL,
                    help='judge 模型（默认 %s；必须与 worker 模型不同）' % DEFAULT_JUDGE_MODEL)
    ap.add_argument('--na-steps', default='',
                    help='自动标 n/a：`05/step-x:理由;05/step-y:理由`（经 state-apply step-na）')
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

    # ★ 方案 A：judge 必须换模型（同模型 = 同上下文偏差，判定不独立）
    if args.judge_nodes and args.judge_model.strip() == args.worker_model.strip():
        print('[g4] judge 与 worker 不能是同一模型（当前均为 %s）' % args.judge_model)
        return 1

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
        emit_intervention_resolve(events, st,
                                  {'iteration_id': iid, 'out_dir': str(out_dir)},
                                  '04/step-1-6-user-confirm', run_id,
                                  by=args.approve_by, quote=args.approve_quote)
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
    # ★ P1-5：覆盖率缺口**前置**拦截（不是跑完再报告）
    if plan_gaps:
        summary['stopped_at'] = plan_gaps[0].get('ref') or ''
        summary['stop_kind'] = 'coverage-gap'
        events.emit('stop', ref=summary['stopped_at'], kind='coverage-gap',
                    gaps=len(plan_gaps))
        plan = []
        rc = 3
    claude_exe = resolve_claude_exe(args.worker_engine) if (args.worker == 'real'
                                                           or args.judge_nodes) else ''

    # 起跑即处理本阶段的「不适用」步骤（续跑停在 05 时同样生效）
    if args.na_steps:
        for r, na_rc in apply_na_steps(st, args.na_steps, state_phase(st.json_call('resume'))):
            events.emit('step_na', ref=r, rc=na_rc)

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
            # ★ M1 产物内容合同：进入新阶段后**立刻**记 artifact_baseline。
            #   缺这一步 ⇒ `05/step-0-baseline-05`（artifact=state.yaml + yaml_field）必挂。
            #   仍经 state-apply（R-control：driver 不直接写 state）。
            b_rc, b_out, b_err = st.call('baseline-set', '--phase', node_phase)
            events.emit('phase_baseline', phase=node_phase, rc=b_rc,
                        out=(b_out or b_err or '').strip()[:160])
            # 协议限制：下一阶段 step 只能在 advance 之后 append（state-apply 硬校验）
            # ⇒ driver 在边界自动补齐（否则 04→05 必停在 rc=12，无人值守不成立）
            pend2 = (st.json_call('resume').get('steps') or {}).get('pending_mandatory') or []
            if not pend2:
                a_rc, a_txt = append_phase_steps(st, engine_root, node_phase, spec_index)
                events.emit('phase_steps_append', phase=node_phase, rc=a_rc,
                            out=(a_txt or '').strip().splitlines()[0][:200] if a_txt else '')
                pend2 = (st.json_call('resume').get('steps') or {}).get('pending_mandatory') or []
            # 新阶段 append 后再处理该阶段的「不适用」步骤
            if args.na_steps:
                for r, na_rc in apply_na_steps(st, args.na_steps, node_phase):
                    events.emit('step_na', ref=r, rc=na_rc)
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

        # ★ 2026-12-13 夹具实测发现的假绿：node-spec 未加载时断言集为空（total=0）
        #   ⇒ 旧逻辑会「零判据通过」并 step-complete。判据缺失是配置错误，必须停。
        if not (view.get('criteria') or []):
            summary['failed'].append({'ref': ref, 'kind': 'no-criteria',
                                      'detail': '节点无可用判据（node-spec 未加载或缺失）'})
            summary['stopped_at'] = ref
            events.emit('stop', ref=ref, kind='no-criteria')
            rc = 2
            break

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
                emit_intervention_request(events, st, ctx, ref, run_id, at=now_minute())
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
            # ★ 2026-12-13 实跑：批准后只记 node_skip、不 step-complete ⇒ 该步永远 pending，
            #   05 边界 `pending_mandatory` 一直含它 ⇒ rc=3 phase-pending-steps。
            g_rc, g_out, g_err = st.step_complete(step_id)
            events.emit('step_complete', ref=ref, rc=g_rc,
                        out=(g_out or g_err or '').strip()[:160])
            if g_rc != 0:
                summary['failed'].append({'ref': ref, 'kind': 'gate-step-complete-failed',
                                          'detail': ((g_out or '') + (g_err or ''))[:200]})
                summary['stopped_at'] = ref
                rc = 2
                break
            completed.append(ref)
            continue

        # ── worker 执行（4.1）─────────────────────────────────────────────
        events.emit('node_start', ref=ref, step_id=step_id)
        if args.worker == 'real':
            pack_path, pack = build_pack(ctx, ref, view, 'real')
            log_path = out_dir / 'logs' / (ref.replace('/', '-') + '.log')
            deny = args.worker_deny_tools or (
                WORKER_DENY_TOOLS_04 if node_phase == '04' else WORKER_DENY_TOOLS_05)
            hb = Heartbeat(events, st, ctx, ref, command_id=run_id)
            res = spawn_agent(claude_exe, worker_prompt(pack_path, pack), str(root),
                              log_path, args.worker_timeout_sec, args.worker_model, deny,
                              heartbeat=hb)
            events.emit('worker_done', ref=ref, **{k: v for k, v in res.items() if k != 'answer'})
            summary['workers'].append({'ref': ref, 'result': res.get('class'),
                                       'duration_ms': res.get('duration_ms'),
                                       'cost_usd': res.get('cost_usd'),
                                       'model': res.get('model'),
                                       'session_id': res.get('session_id'),
                                       'deny_tools': deny})
            if res.get('class') != 'ok':
                summary['failed'].append({'ref': ref, 'kind': 'worker-' + str(res.get('class')),
                                          'detail': str(res.get('detail'))[:200]})
                summary['stopped_at'] = ref
                rc = 2
                break
            # ★ 复杂度实际值回填：worker 只回传取值，落盘仍经 state-apply（R-control 不变）
            if ref == COMPLEXITY_NODE:
                p_rc, p_txt = apply_complexity_actual(st, ctx, res.get('answer') or {})
                events.emit('complexity_patch', ref=ref, rc=p_rc, detail=(p_txt or '')[:160])
                if p_rc != 0:
                    summary['failed'].append({'ref': ref, 'kind': 'complexity-patch-failed',
                                              'detail': (p_txt or '')[:200]})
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
            jr = run_judge(ctx, ref, view, claude_exe, args)
            jres, verdict = jr['res'], jr['verdict']
            summary['judges'].append({'ref': ref, 'class': jres.get('class'),
                                      'verdict': (verdict or {}).get('verdict'),
                                      'spec_json': str(jr['spec_path'] or '')})
            summary['soft_assertions'][ref] = (verdict or {}).get('verdict') or 'unknown'
            events.emit('judge_done', ref=ref, klass=jres.get('class'),
                        verdict=(verdict or {}).get('verdict'),
                        spec_json=str(jr['spec_path'] or ''))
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
