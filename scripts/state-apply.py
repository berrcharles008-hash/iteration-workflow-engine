#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""state-apply —— 迭代状态文件「意图式写入」通道（PERF-1 正式版 · 2026-10-03）

解决问题：一次状态更新原需 2~4 个模型 step（读 state → 双副本写 → ACTIVE → 校验）。
本脚本把「读」的职责移入脚本，Agent 只发一条意图命令 ⇒ 简单更新 1 个 step 完成。

用法（从项目根执行）:
  python {IDE}/skills/iteration-workflow/scripts/state-apply.py <命令> [选项]

命令:
  summary --text "…"                        last_session_summary + last_updated
  step-complete --id <step-id>              phase_steps[].status = completed（幂等）
                                            （--id 含 user-confirm 时输出 QQ 门登记附注，仅提醒不改状态）
  step-skip --id <step-id> --reason "…"     status = skipped + skip_reason
  task-done [--id <task-id>]                tasks_completed+1，从 tasks_pending 移除
  phase-advance --to <NN> --confirm-by <by> [--quote "…"] [--quote-src <文件>]
                                           [--gate-result passed|conditionally_passed|rejected]
                                           旧阶段入 phase_history + current_phase 推进
                                           + phase_confirm（缺 confirm ⇒ 拒绝）
                                           ★ TOOL-ANSWERKIND：quote 真伪校验（见 verify_quote）
                                             --quote-src 给来源文件 ⇒ quote 必须逐字命中；
                                             quote 含 answer=/allowed= 等元数据 ⇒ 拒绝；
                                             quote 点名 ask#N 且该答案 allowed=false ⇒ 拒绝
  blocker-add --id <B-n> --desc "…" [--type <t>]
  blocker-rm  --id <B-n>
  defect-add  --id <D-n> --desc "…" [--severity P0|P1|P2] [--level L1|L2|L3]
                                     [--design-changed true|false] [--status open|deferred]
                                     ★ 缺 `defects:` 块时自建（2026-11-24 缺块自愈）
  defect-close --id <D-n> [--verified-by user|agent]
  patch [--allow-new] --file <json>         顶层标量覆盖（默认仅已存在键；--allow-new 允许白名单
                                            7 键新建；块/数组键永不接受）
  step-reset --step <id> [--force] [--reason "…"]
                                            单步回落 pending（completed 默认拒绝；--force 需 reason）
  phase-finish                              仅 current_phase=="07"：登记 07 completed +
                                            phase_status=completed（幂等，零写入；事件 phase_finished）
  self-heal --class <c> --attempt <1..3> --subject "<…>"
                                            限次自愈记账（事件 self_heal；不改状态字段；
                                            c ∈ compile|artifact|state，超限走 blocker-add）
  append-steps --steps "id|name|status|mandatory;…"
                                            phase_steps **块末追加**（替代 phase-07 内联脚本；
                                            重复 id 即拒绝；status 缺省 pending / mandatory 缺省 true）
  rotate-team [--reason "…"]                 所有 in_progress 步骤回落 pending（会话/模型切换后接手）
  resume [--json]                            ★只读：返回下一步行动（不建锁/不备份/不写 state 与 ACTIVE）
  baseline-set [--phase NN]                  M1：记 artifact_baseline（阶段**开始**时调用；记当前阶段
                                            目录下全部 md 的 sha256 前 16 位）
  artifact-check [--phase NN] [--require-baseline] [--json]
                                            ★只读：基线后「新增/变化/未变」分类；**未变** = 沿用旧文件⇒拒
  freeze-set [--phase NN] [--force] [--repo <path>]
                                           F1：记 engine_baseline（5 根位 sha + commit）；一次性锚，
                                           重复执行恒幂等（ALREADY FROZEN，零写入）；退出码 0 / 2
  freeze-check [--phase NN] [--save] [--require-frozen] [--json]
                                           ★只读：变化/新增/消失/未变 四分类；默认恒 rc=0
                                           --require-frozen 且漂移 ⇒ rc=1
  freeze-restore [--dry-run]                ★只读：列出待还原文件，**不执行还原**；缺参 ⇒ rc=2
  set-block --file <json>                   块键整块写入（#29 唯一通道；详见 §4.2 契约）

★ F1（2026-11-20）engine_baseline：引擎冻结快照（engine/、scripts/ 全量 + 3 个单文件根位 sha256
  前 16 位 + source.commit）。「一次性锚 + 四分类」= 07「八、引擎变更清单」唯一数据源。记 commit
  不只记 hash（hash 只证变了，commit 才答回到哪版）。freeze-check / freeze-restore 与 resume 同层只读。

★ M2（2026-11-19）events[]：每次**成功**写入会在 state.yaml 末尾 `events:` 块追加一条
  （at / event / version / detail），**只增不改、不允许 Agent 手写**。它是审计旁路与
  运行健康度评分的数据源，**不是**真相源（状态字段仍是唯一真相源，不由 events 重放推导）。
  历史 state 无该块属正常态（fail-open，不回溯补齐）。

★ M1（2026-11-19）artifact_baseline：`prepare` / `finish` 的等价物（本引擎原无阶段开始/结束双钩子）。
  为什么用内容 hash 而不是 mtime：要拦的正是「把旧迭代的产物复制过来 / 阶段开始时就有同名文件、
  结束没重写」——复制会刷新 mtime，内容不变，mtime 判不出来。
  位置为什么在 state.yaml 而不是 runtime/temp：M2 已把 state 写入统一进本脚本（version + 备份 +
  events + validate 四道关），放 temp 等于再开一条无审计旁路。
  分工：**内容合同**（章节存在/非空/非占位、跨迭代复用）由 `scripts/validate-artifacts.py` 判；
  本脚本只管**基线相对变化**。两者都不通过 ⇒ 不得推进/归档。

每次调用内部完成:
  加锁(§9 mkdir 原子锁+TLL 60s) → 读 canonical(**本宿主侧**，FIX-49) → 幂等检查 → 文本级改字段
  → version+1 / last_updated → 变更前重读比对(乐观锁) → 备份 → **单写本侧**
  → 本侧 ACTIVE Line2 同步(STATUS/PHASE/TASKS/BLOCKERS/UPDATED) → 单源校验(runpy validate-state.py)
  → 失败回滚(本侧 state + ACTIVE) → 自留痕(write-claims.jsonl + gate-audit.log STATE_APPLY) → 释放锁

★ FIX-49（2026-10-15 实施 · 四件套 v2.4 · 用户裁定 R1/R9）:
  canonical = **当前宿主侧**（CodeBuddy → .codebuddy；Claude Code → .claude；Codex → .codex），
  宿主身份四级解析
  （STATE_APPLY_SIDE[仅测试/演练] > GATE_HOST_IDE[shim 注入] > *_PROJECT_DIR env > 脚本自身位置）；
  解析失败 = **fail-closed（rc=2）**，不做"猜一侧"兜底（R1）。
  **单写本侧**：写路径零跨侧触碰（原「双副本写 + 回落护栏 + 强制镜像」随 R3/R37 一并作废）——
  跨侧一致性 = 显式同步（`scripts/sync-runtime.py`，按"新者胜"收敛）。

环境变量:
  STATE_FORCE_WRITE=1   跳过锁与版本比对（逃生口）
  STATE_APPLY_ROOT      演练/隔离根（默认 = 上溯 4 级项目根）
  STATE_APPLY_SIDE      测试/演练显式侧名（★ R44 加固：须与 GATE_TEST_SANDBOX=1 或 STATE_APPLY_ROOT 同现）
  STATE_APPLY_STATE     覆盖迭代 ID（默认读 ACTIVE）
  STATE_APPLY_SESSION   留痕用 session id（默认 pid-<pid>）

不覆盖（仍走人工/文件工具）: reopen 10 步协议、归档重命名、多 Story 全量重置、stories[] 深层。
"""
import io
import os
import re
import sys
import time
import json
import hashlib
import subprocess
import shutil
import runpy
import datetime
import pathlib
import importlib.util

os.environ.setdefault('PYTHONIOENCODING', 'utf-8')
try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

SELF = pathlib.Path(__file__).resolve()
VALIDATE = SELF.parent / 'validate-state.py'        # 单源校验脚本（同目录）
ROOT = pathlib.Path(os.environ.get('STATE_APPLY_ROOT') or SELF.parents[4])
# ★ 2026-11-19 修：日志与备份落点**不再**挂在脚本安装位置（原 `RUNTIME_SELF/snapshots`、
#   `RUNTIME_SELF/state-apply.log`）。原写法在隔离根（`run-state-tests.py` 的 TESTROOT 演练）里
#   仍写**真实项目**的 runtime ⇒ 实测一次回归往生产 `state-apply.log` 灌 26 行
#   `iter=TEST-STATE-APPLY`、往 `snapshots/` 留 41 个测试备份，把「写入次数」类基线永久污染。
#   现在统一走 `runtime_dir()`（= `ROOT/<IDE>/skills/iteration-workflow/runtime`，跟随 STATE_APPLY_ROOT）。
SESSION = os.environ.get('STATE_APPLY_SESSION') or ('pid-' + str(os.getpid()))

ALLOWED_CONFIRM_BY = ('qq#', 'ide', 'handoff', 'bypass')

# ★ TOOL-ANSWERKIND（2026-10-20 · 工单见 runtime/TOOL-ANSWERKIND-四件套.md §9）：phase_confirm.quote 真伪校验。
#   事故：用户 QQ 回选项 D「回 IDE 原会话拍板」，答案文件 answer=ide/defer-ide（allowed=false），
#   主 Agent 读成「IDE 已确认」，自撰 quote「用户 IDE 确认评审通过（ask#2 answer=ide @…）」，
#   旧实现只判「quote 非空」⇒ 通过，连续伪推进 01→02 / 02→03。
#   三条 fail-closed 规则（专治"把答复元数据当用户原话"）：
#     ① `--quote-src <文件>` ⇒ quote 必须逐字命中该文件（去空白后包含）；
#     ② quote 自身含 answer= / allowed= / answerKind 等元数据 ⇒ 拒绝（用户不会这么说）；
#     ③ quote 点名 ask#N / 答案#N / qq#N，而该答案文件 allowed=false ⇒ 拒绝（无授权答复不能充当确认来源）。
#   ★ 不收紧 ALLOWED_CONFIRM_BY：`by:"ide"` = 用户在本会话直接发言，是最主要的合法路径
#     （state-protocol §3.3；run-state-tests T6 断言其 rc=0），移除会逼出 bypass 滥用。
HOST_SIDES = ('codebuddy', 'claude', 'codex')
ANSWER_SIDES = HOST_SIDES
QUOTE_META_RE = re.compile(r'(answer[A-Za-z]*\s*=|\ballowed\s*=|answerKind)', re.I)
QUOTE_ASK_RE = re.compile(r'(?:ask\s*#|答案\s*#|qq\s*#)\s*(\d+)', re.I)


def _flat(s):
    """去空白归一（中文标点/换行/缩进不参与比对，防"逐字"过脆）"""
    return re.sub(r'\s+', '', str(s or ''))


def answer_file(ans_id):
    """答案文件解析（双侧探测；FIX-49 单写本侧下两侧都可能存在）"""
    for side in ANSWER_SIDES:
        p = ROOT / ('.' + side) / 'temp' / 'qq-answers' / (str(ans_id) + '.json')
        if p.exists():
            return p
    return None


def answer_allowed(j):
    """机器判据 = allowed（与 tools/qqbot 同口径）；旧答案文件按 answer 值回退"""
    if isinstance(j, dict) and isinstance(j.get('allowed'), bool):
        return j['allowed']
    return str((j or {}).get('answer') or '') in ('confirm', 'choice', 'text')


def verify_quote(quote, quote_src):
    """quote 真伪前置校验（见本节头注释）。返回 (ok, reason)。"""
    q = _flat(quote)
    if not q:
        return True, ''
    if QUOTE_META_RE.search(quote or ''):
        return False, ('quote 含答复元数据（answer= / allowed= / answerKind）⇒ 判定为自撰，'
                       '不是用户原话；请填用户在 IDE 里的**逐字原话**')
    if quote_src:
        p = pathlib.Path(quote_src) if os.path.isabs(quote_src) else (ROOT / quote_src)
        if not p.exists():
            return False, '--quote-src 指向的文件不存在: ' + str(quote_src)
        try:
            body = _flat(p.read_text(encoding='utf-8', errors='replace'))
        except Exception as e:
            return False, '--quote-src 读取失败: ' + str(e)
        if q not in body:
            return False, 'quote 未逐字出现于 --quote-src 指定文件（去空白后不包含）'
    for m in QUOTE_ASK_RE.findall(quote or ''):
        p = answer_file(m)
        if p is None:
            continue
        try:
            j = json.loads(p.read_text(encoding='utf-8', errors='replace').lstrip('\ufeff'))
        except Exception:
            return False, 'quote 引用的答案文件无法解析: ' + str(p)
        if not answer_allowed(j):
            return False, ('quote 引用了**无授权答复** ask#' + str(m) + '（answer=' + str(j.get('answer'))
                           + ' ⇒ allowed=false）—— 无授权答复不能作为 by:ide 的确认来源')
    return True, ''


def rt(ide):
    return ROOT / ('.' + ide) / 'skills' / 'iteration-workflow' / 'runtime'


def norm_ide(v):
    """宿主侧名归一（白名单；未知值一律视为未解析）—— 与 gate-check.mjs normalizeHostIde 对称（R2/R27）"""
    s = (v or '').strip().lstrip('.').lower()
    if s in ('codex-cli', 'openai-codex'):
        return 'codex'
    return s if s in HOST_SIDES else ''


def resolve_side():
    """★ FIX-49 v2.4：宿主侧解析（四级，与门禁三级 + 测试口对称）。失败返回 ''（调用方 fail-closed）。

    ① `STATE_APPLY_SIDE` —— 测试/演练显式口（★ R44 加固：须与 `GATE_TEST_SANDBOX=1` 或
       `STATE_APPLY_ROOT` 同现才生效；否则**忽略并告警**，防生产环境残留变量静默改写 canonical）
    ② `GATE_HOST_IDE` —— hook shim 注入（shim 位置 = 宿主位置）
    ③ 环境变量 `CODEBUDDY_PROJECT_DIR` > `CLAUDE_PROJECT_DIR` > `CODEX_PROJECT_DIR`
    ④ 脚本自身位置（…/<IDE>/skills/iteration-workflow/scripts/state-apply.py → parents[3]）
    """
    explicit = norm_ide(os.environ.get('STATE_APPLY_SIDE'))
    if explicit:
        if os.environ.get('GATE_TEST_SANDBOX') == '1' or os.environ.get('STATE_APPLY_ROOT'):
            return explicit
        sys.stderr.write('[state-apply][FIX-49] 忽略 STATE_APPLY_SIDE={}：该口仅限测试/演练'
                         '（须与 GATE_TEST_SANDBOX=1 或 STATE_APPLY_ROOT 同现）。\n'.format(explicit))
    inj = norm_ide(os.environ.get('GATE_HOST_IDE'))
    if inj:
        return inj
    if os.environ.get('CODEBUDDY_PROJECT_DIR'):
        return 'codebuddy'
    if os.environ.get('CLAUDE_PROJECT_DIR'):
        return 'claude'
    if os.environ.get('CODEX_PROJECT_DIR'):
        return 'codex'
    try:
        return norm_ide(SELF.parents[3].name)      # 片1 2a 已核：parents[3] = <IDE> 目录
    except Exception:
        return ''


def runtime_dir(ide=None):
    """本侧项目的 runtime 目录（跟随 `STATE_APPLY_ROOT`，**不**跟随脚本安装位置）。

    日志、备份、留痕一律落这里；隔离根演练时自然落进演练目录，不再污染真实项目 runtime。
    """
    return rt(ide or resolve_side() or 'codebuddy')


def say(msg=''):
    print(msg)


def log(msg):
    """写本侧 runtime 的 `state-apply.log`（见 runtime_dir 头注：不再跟随脚本安装位置）。"""
    try:
        p = runtime_dir() / 'state-apply.log'
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, 'a', encoding='utf-8') as f:
            f.write(datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S') + ' ' + msg + '\n')
    except Exception:
        pass


def trail(canon, iid, cmd, detail, v_from, v_to, spath):
    """自留痕：write-claims.jsonl（CONC 口径）+ gate-audit.log（STATE_APPLY tag）"""
    try:
        wc = rt(canon) / 'write-claims.jsonl'
        rec = {'k': 'w', 't': int(time.time() * 1000), 's': SESSION,
               'p': str(spath).replace('\\', '/'), 'tool': 'StateApply', 'cmd': cmd}
        with open(wc, 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception:
        pass
    try:
        ga = rt(canon) / 'gate-audit.log'
        line = '[{}] STATE_APPLY cmd={} iter={} v={}->{} detail={}\n'.format(
            datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S'), cmd, iid, v_from, v_to, detail)
        with open(ga, 'a', encoding='utf-8') as f:
            f.write(line)
    except Exception:
        pass


def read_text(p):
    with open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def write_text(p, s, crlf=False):
    with open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(s.replace('\n', '\r\n') if crlf else s)


def active_id(ide):
    p = rt(ide) / 'ACTIVE'
    if not p.exists():
        return 'none'
    lines = read_text(p).splitlines()
    return lines[0].strip() if lines else 'none'


# ---------------------------------------------------------------- YAML 文本工具

def get_scalar(text, key, default=None):
    m = re.search(r'^' + re.escape(key) + r':\s*(.*)$', text, re.M)
    if not m:
        return default
    v = m.group(1).strip()
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        v = v[1:-1]
    return v


def set_scalar(lines, key, value, quote=True):
    pat = re.compile(r'^' + re.escape(key) + r':\s*.*$')
    new = '{}: {}'.format(key, ('"' + value + '"') if quote else value)
    for i, ln in enumerate(lines):
        if pat.match(ln):
            lines[i] = new
            return True
    return False


def insert_scalar_after(lines, key, value, quote=True, anchor='last_updated'):
    """锚定 anchor 行之后插入一行 `key: value`（★ 仅新建键用；锚缺失返回 False ⇒ 调用方拒绝）。

    为什么插在锚后而非块尾：顶层顺序有语义（`version` 恒首、`events` 恒尾），
    `last_updated` 属 REQUIRED 字段且位置固定 ⇒ 唯一安全锚。
    多键新建必须由调用方**按白名单顺序批量调用**，否则各自插在锚后会顺序反转。
    """
    for i, ln in enumerate(lines):
        if re.match(r'^' + re.escape(anchor) + r':', ln):
            lines.insert(i + 1, '{}: {}'.format(key, ('"' + value + '"') if quote else value))
            return True
    return False


def is_non_scalar(lines, key):
    """块/数组键判定（patch 入口守卫）：值部分为空且有缩进子行，或 inline 数组 `[...]`。

    ★ 不能用 `block_span` 判：它对 `complexity: "x"` 也返回 (i, i+1)（只匹配行首 key:），
    会把普通标量误判成块 ⇒ 正常 patch 全被拒。判据必须看**值部分**。
    """
    rx = re.compile(r'^' + re.escape(key) + r':\s*(.*)$')
    for i, ln in enumerate(lines):
        m = rx.match(ln)
        if not m:
            continue
        rest = m.group(1).strip()
        if rest.startswith('['):
            return True
        if rest:
            return False
        return i + 1 < len(lines) and lines[i + 1].startswith(' ')
    return False


def block_span(lines, key):
    """顶层映射块（key: 及其缩进子行）"""
    for i, ln in enumerate(lines):
        if re.match(r'^' + re.escape(key) + r':', ln):
            j = i + 1
            while j < len(lines) and lines[j].startswith(' '):
                j += 1
            return (i, j)
    return None


def set_block(lines, key, block_lines, anchor_after=None):
    sp = block_span(lines, key)
    if sp:
        lines[sp[0]:sp[1]] = block_lines
        return True
    if anchor_after:
        for i, ln in enumerate(lines):
            if re.match(r'^' + re.escape(anchor_after) + r':', ln):
                lines[i + 1:i + 1] = block_lines
                return True
    lines.extend(block_lines)
    return True


def serialize_block(key, obj):
    """块键序列化：顶层 key: + 子行 2 空格缩进；str→双引号转义；list→内联 ["a","b"]；bool/int/float 原样。"""
    lines = [key + ':']
    def _val(v):
        if isinstance(v, str):
            return '"' + v.replace('\\', '\\\\').replace('"', '\\"') + '"'
        if isinstance(v, bool):
            return 'true' if v else 'false'
        if isinstance(v, (int, float)):
            return str(v)
        if isinstance(v, list):
            return '[' + ', '.join(_val(x) for x in v) + ']'
        raise ValueError('unsupported scalar type')
    for k, v in obj.items():
        lines.append('  ' + k + ': ' + _val(v))
    return lines


def _parse_val(s):
    """解析标量/内联数组（JSON 子集：字符串、布尔、数值、内联数组）。"""
    return json.loads(s)


def parse_block_subset(lines, key):
    """解析现有块为 dict（支持上述子集）；解析失败返回 None（退化为文本比对）。"""
    try:
        sp = block_span(lines, key)
        if not sp:
            return None
        items = lines[sp[0] + 1:sp[1]]
        result = {}
        for ln in items:
            ln = str(ln)
            m = re.match(r'^  ([A-Za-z_][A-Za-z0-9_]*): (.*)$', ln)
            if not m:
                return None
            result[m.group(1)] = _parse_val(m.group(2))
        return result
    except Exception:
        return None


def list_span(lines, key, indent=2):
    """顶层列表：('inline_empty', s, e, []) | ('block', s, e, [(s,e,id)…]) | ('missing',-1,-1,[])"""
    rx = re.compile(r'^' + re.escape(key) + r':\s*(.*)$')
    for i, ln in enumerate(lines):
        m = rx.match(ln)
        if not m:
            continue
        rest = m.group(1).strip()
        if rest.startswith('['):
            return ('inline_empty', i, i + 1, [])
        pad = ' ' * indent + '- '
        items, cur = [], None
        j = i + 1
        while j < len(lines):
            ln2 = lines[j]
            if ln2.startswith(pad):
                if cur:
                    items.append(cur)
                cur = [j, j + 1, None]
            elif ln2.strip() == '' or ln2.startswith(' '):
                if cur:
                    cur[1] = j + 1
            else:
                break
            j += 1
        if cur:
            items.append(cur)
        out = []
        for a, b, _ in items:
            m2 = re.search(r'-\s+id:\s*"([^"]+)"', lines[a])
            out.append((a, b, m2.group(1) if m2 else ''))
        return ('block', i, j, out)
    return ('missing', -1, -1, [])


def append_list(lines, key, item_lines):
    kind, s, e, items = list_span(lines, key)
    if kind == 'inline_empty':
        lines[s] = key + ':'
        lines[s + 1:s + 1] = item_lines
        return True
    if kind == 'block':
        lines[e:e] = item_lines
        return True
    # ★ 2026-11-24（缺块自愈 · 迭代 2026-11-24-002）：key 完全缺失时**自建块**再追加。
    #   原实现直接 return False ⇒ 手工建的最小 state（无 `blockers:` / `defects:`）永远登记不了
    #   缺陷与阻塞；而 `set-block` 又把这两键列入黑名单 ⇒ 唯一合法通道被自己堵死（2026-11-24 实测）。
    #   落点：`events:` 之前（events 恒为尾部块）；无 events ⇒ 追加到文件末并留一空行。
    at = None
    for i, ln in enumerate(lines):
        if re.match(r'^events:\s*$', ln):
            at = i
            break
    block = [key + ':'] + list(item_lines) + ['']
    if at is None:
        while lines and lines[-1].strip() == '':
            lines.pop()
        lines.extend([''] + block)
    else:
        lines[at:at] = block
    return True


def remove_list_item(lines, key, item_id):
    kind, s, e, items = list_span(lines, key)
    if kind != 'block':
        return False
    for a, b, iid in items:
        if iid == item_id:
            del lines[a:b]
            kind2, s2, e2, items2 = list_span(lines, key)
            if kind2 == 'block' and not items2:
                lines[s2] = key + ': []'
            return True
    return False


# ---------------- ★ REQ-008（2026-11-22）：patch --allow-new 白名单（仅真标量键）
#   ★ 块/数组键永不进白名单：`self_evolve` 是块（last_executed / patterns_written）、
#   `complexity_actual_factors` 是数组 ⇒ 强行走 set_scalar 会把块头换成标量、留缩进子行
#   ⇒ YAML 解析失败 ⇒ 写后校验回滚 rc=1（交叉审查 #3 实测）。块类写入另立 TODO（走 set_block）。
PATCH_ALLOW_NEW = ('complexity_actual', 'complexity_actual_note', 'estimate_net_h',
                   'estimate_lo', 'estimate_hi', 'estimate_stage', 'estimate_basis')


# ---------------- ★ M2（2026-11-19）：append-only events + 只读 resume
EVENT_OF = {
    'summary': 'session_summary',
    'step-complete': 'step_completed',
    'step-skip': 'step_skipped',
    'task-done': 'task_completed',
    'phase-advance': 'phase_advanced',
    'blocker-add': 'blocker_added',
    'blocker-rm': 'blocker_removed',
    'defect-add': 'defect_opened',
    'defect-close': 'defect_closed',
    'patch': 'state_patched',
    'append-steps': 'steps_appended',
    'rotate-team': 'workflow_team_rotated',
    'baseline-set': 'artifact_baseline_set',
    'freeze-set': 'engine_baseline_set',
    'step-reset': 'step_reset',
    'phase-finish': 'phase_finished',
    'self-heal': 'self_heal',
    'set-block': 'block_set',
}


def append_event(lines, etype, detail, stamp, ver_to):
    """块末追加一条事件；块不存在时在文件末尾建 `events:`（末尾插入 = 不打乱既有顶层顺序）。
    边界：只增不改 —— 本函数没有修改/删除路径；events 不参与状态推导（非事件溯源）。"""
    ev = ['  - at: "%s"' % stamp,
          '    event: "%s"' % etype,
          '    version: %d' % ver_to]
    if detail:
        # ★ 原「先转义后硬切」会把 `\"` 切开留孤立反斜杠 ⇒ YAML 串未闭合。改为先按原文切 300
        #   再转义，末尾残反斜杠 rstrip（第 300 字恰为 `\` 时同样吃掉闭合引号）。
        tail = str(detail)[:300].replace('"', '\\"').rstrip('\\')
        ev.append('    detail: "' + tail + '"')
    if not append_list(lines, 'events', ev):
        lines.append('events:')
        lines.extend(ev)
    return True


def parse_steps(lines):
    """phase_steps → [{id,name,status,mandatory}]（只读）"""
    kind, s, e, items = list_span(lines, 'phase_steps')
    out = []
    if kind != 'block':
        return out
    cur = None
    for j in range(s + 1, e):
        m = re.search(r'-\s+id:\s*"([^"]+)"', lines[j])
        if m:
            cur = {'id': m.group(1), 'name': '', 'status': '', 'mandatory': ''}
            out.append(cur)
            continue
        if cur is None:
            continue
        m2 = re.match(r'\s+(name|status|mandatory):\s*"?([^"\n]*?)"?\s*$', lines[j])
        if m2:
            cur[m2.group(1)] = m2.group(2).strip()
    return out


def cmd_resume(spath, iid, as_json=False):
    """★ 只读：返回「下一步做什么」。硬约束：不建锁、不备份、不写 state 与 ACTIVE（mtime 必须不变）。"""
    text = read_text(spath).replace('\r\n', '\n')
    lines = text.split('\n')
    status = get_scalar(text, 'iteration_status', '')
    phase = get_scalar(text, 'current_phase', '')
    pstat = get_scalar(text, 'phase_status', '')
    steps = parse_steps(lines)
    running = [x for x in steps if x['status'] == 'in_progress']
    must = [x for x in steps if x['status'] == 'pending' and x['mandatory'] == 'true']
    opt_steps = [x for x in steps if x['status'] == 'pending' and x['mandatory'] != 'true']
    blockers = []
    kind, _s, _e, items = list_span(lines, 'blockers')
    if kind == 'block':
        blockers = [x[2] for x in items if x[2]]
    events = []
    kind2, s2, e2, _ = list_span(lines, 'events')
    if kind2 == 'block':
        cur = None
        for j in range(s2 + 1, e2):
            m = re.search(r'-\s+at:\s*"([^"]+)"', lines[j])
            if m:
                cur = {'at': m.group(1)}
                events.append(cur)
                continue
            if cur is not None:
                m2 = re.match(r'\s+(event|detail):\s*"?(.*?)"?\s*$', lines[j])
                if m2:
                    cur[m2.group(1)] = m2.group(2)
    if status == 'completed':
        nxt, nkind = '迭代已结案：nothing-to-do（新工作请立项）', 'done'
    elif running:
        nxt, nkind = '继续 step %s（%s）' % (running[0]['id'], running[0]['name']), 'step'
    elif must:
        nxt, nkind = '执行 step %s（%s，mandatory）' % (must[0]['id'], must[0]['name']), 'step'
    elif opt_steps:
        nxt, nkind = '按需执行 step %s（%s）' % (opt_steps[0]['id'], opt_steps[0]['name']), 'step'
    elif phase and phase != '07' and pstat != 'completed':
        nxt, nkind = '阶段 %s 步骤已完 → phase-advance --to %02d（需用户确认）' % (phase, int(phase) + 1), 'advance'
    else:
        nxt, nkind = '阶段 %s 收尾（phase-07 归档动作）' % (phase or '?'), 'wrap'
    out = {
        'ok': True, 'iteration_id': iid, 'iteration_status': status,
        'phase': phase, 'phase_status': pstat, 'next': nxt, 'next_kind': nkind,
        'steps': {'total': len(steps),
                  'in_progress': [x['id'] for x in running],
                  'pending_mandatory': [x['id'] for x in must],
                  'pending_optional': [x['id'] for x in opt_steps]},
        'blockers': blockers, 'recent_events': events[-3:], 'readonly': True,
    }
    if as_json:
        say(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    say('迭代 %s ｜ STATUS=%s ｜ PHASE=%s(%s)' % (iid, status or '?', phase or '?', pstat or '?'))
    say('下一步：' + nxt)
    if blockers:
        say('阻塞中：' + ','.join(blockers))
    if events:
        say('最近事件：')
        for ev in events[-3:]:
            say('  · %s %s %s' % (ev.get('at', ''), ev.get('event', ''), ev.get('detail', '')))
    say('（只读：未加锁 / 未备份 / 未写 state 与 ACTIVE）')
    return 0


# ---------------- ★ M1（2026-11-19）：artifact_baseline（prepare）+ artifact-check（finish 判据）
ARTIFACT_HELPER = SELF.parent / 'validate-artifacts.py'
ARTIFACT_MANIFEST = SELF.parents[1] / 'engine' / 'templates' / 'manifest.json'
BASELINE_KEY = 'artifact_baseline'


def load_artifact_helper():
    """按路径加载 validate-artifacts.py（文件名含连字符，无法按名字 import）。失败返回 None。"""
    if not ARTIFACT_HELPER.exists():
        return None
    try:
        spec = importlib.util.spec_from_file_location('validate_artifacts', str(ARTIFACT_HELPER))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception as exc:                                  # noqa: BLE001
        log('artifact helper load failed: ' + repr(exc))
        return None


def norm_phase(v):
    s = str(v or '').strip().strip('"')
    if s.isdigit():
        s = s.zfill(2)
    return s


def scan_phase_artifacts(helper, iid, phase):
    """扫「当前迭代 · 该阶段目录」下全部 .md → ({相对项目根路径: sha16}, iter_dir, 错误说明)。

    ★ 用 `collect_phase_files`（阶段目录全量）而非合同 filenames：`04-代码审查报告.md` 这类
      合同外产物同样属阶段产出，漏记会让"未变"判定漏掉一批文件。
    """
    if not ARTIFACT_MANIFEST.exists():
        return {}, '', '内容合同缺失: ' + str(ARTIFACT_MANIFEST)
    try:
        manifest = helper.load_manifest(str(ARTIFACT_MANIFEST))
    except Exception as exc:                                  # noqa: BLE001
        return {}, '', '内容合同解析失败: ' + repr(exc)
    art = None
    for a in manifest.get('artifacts') or []:
        if str(a.get('phase') or '') == phase:
            art = a
            break
    if art is None:
        return {}, '', 'manifest 未声明阶段 ' + phase
    iterations_dir = str(manifest.get('docs_iterations_default') or 'docs/iterations').strip().strip('/')
    iter_dir = ROOT / iterations_dir / iid
    if not iter_dir.is_dir():
        return {}, str(iter_dir), '迭代目录不存在: ' + str(iter_dir)
    out = {}
    for p in helper.collect_phase_files(str(iter_dir), art):
        try:
            rel = pathlib.Path(p).resolve().relative_to(ROOT.resolve()).as_posix()
        except Exception:                                     # noqa: BLE001
            rel = pathlib.Path(p).name
        try:
            out[rel] = helper.sha256_of(p)[:16]
        except OSError:
            continue
    return out, str(iter_dir), ''


def baseline_block(phase, stamp, files):
    blk = [BASELINE_KEY + ':', '  phase: "%s"' % phase, '  set_at: "%s"' % stamp]
    if not files:
        blk.append('  files: []')
        return blk
    blk.append('  files:')
    for rel in sorted(files):
        blk += ['    - path: "%s"' % rel, '      sha: "%s"' % files[rel]]
    return blk


def parse_baseline(text):
    """解析 state 的 artifact_baseline 块；不存在返回 None（历史 state 无该块属正常态）。"""
    lines = text.replace('\r\n', '\n').split('\n')
    sp = block_span(lines, BASELINE_KEY)
    if not sp:
        return None
    out = {'phase': '', 'set_at': '', 'files': {}}
    cur = None
    for ln in lines[sp[0] + 1:sp[1]]:
        m = re.match(r'\s+phase:\s*"([^"]*)"', ln)
        if m:
            out['phase'] = m.group(1)
            continue
        m = re.match(r'\s+set_at:\s*"([^"]*)"', ln)
        if m:
            out['set_at'] = m.group(1)
            continue
        m = re.match(r'\s*-\s+path:\s*"([^"]*)"', ln)
        if m:
            cur = m.group(1)
            out['files'][cur] = ''
            continue
        m = re.match(r'\s+sha:\s*"([^"]*)"', ln)
        if m and cur:
            out['files'][cur] = m.group(1)
    return out


def cmd_artifact_check(spath, iid, phase_arg, require_baseline, as_json=False):
    """★ 只读：基线后「新增 / 变化 / 未变 / 消失」四分类。

    判据：**未变**（基线里有、内容 hash 相同）⇒ 该产物在阶段内没被重写 ⇒ 拒。
    硬约束与 resume 同：不建锁、不备份、不写 state 与 ACTIVE（mtime 必须不变）。
    """
    text = read_text(spath).replace('\r\n', '\n')
    phase = norm_phase(phase_arg or get_scalar(text, 'current_phase', ''))
    blk = parse_baseline(text)
    helper = load_artifact_helper()
    errors = []
    if helper is None:
        say('[SKIP] validate-artifacts.py 不可用（%s）⇒ 跳过基线比对' % ARTIFACT_HELPER)
        return 0
    now, iter_dir, why = scan_phase_artifacts(helper, iid, phase)
    if why:
        msg = '无法扫描阶段产物：' + why
        if require_baseline:
            errors.append(msg)
        else:
            say('[SKIP] ' + msg)
        now = {}
    new, changed, same, gone = [], [], [], []
    usable = False
    if blk is None:
        msg = '基线缺失（state 无 %s）' % BASELINE_KEY
        if require_baseline:
            errors.append(msg + ' ⇒ 阶段开始时应跑 baseline-set --phase ' + phase)
        else:
            say('[SKIP] ' + msg + '（--require-baseline 可强制）')
    elif blk['phase'] != phase:
        msg = '基线阶段 %s ≠ 当前阶段 %s（跨阶段复用无意义）' % (blk['phase'] or '?', phase)
        if require_baseline:
            errors.append(msg + ' ⇒ 重跑 baseline-set --phase ' + phase)
        else:
            say('[WARN] ' + msg)
    else:
        usable = True
        base = blk['files']
        for rel, sha in sorted(now.items()):
            if rel not in base:
                new.append(rel)
            elif base[rel] != sha:
                changed.append(rel)
            else:
                same.append(rel)
        gone = sorted(r for r in base if r not in now)
        for rel in same:
            errors.append('未变：%s（基线后内容未改动 ⇒ 该产物不是本阶段写的）' % rel)

    out = {'ok': not errors, 'iteration_id': iid, 'phase': phase,
           'baseline': None if blk is None else {'phase': blk['phase'], 'set_at': blk['set_at'],
                                                'files': len(blk['files'])},
           'iter_dir': iter_dir.replace('\\', '/'), 'new': new, 'changed': changed,
           'unchanged': same, 'gone': gone, 'errors': errors, 'readonly': True}
    if as_json:
        say(json.dumps(out, ensure_ascii=False, indent=2))
        return 1 if errors else 0
    say('阶段 %s ｜ 基线 %s ｜ 迭代 %s' % (
        phase,
        ('%s（%s，%d 文件）' % (blk['phase'], blk['set_at'], len(blk['files']))) if blk else '缺失',
        iid))
    if usable:
        say('新增 %d ｜ 变化 %d ｜ 未变 %d ｜ 消失 %d'
            % (len(new), len(changed), len(same), len(gone)))
        for rel in new:
            say('  + 新增 ' + rel)
        for rel in changed:
            say('  ~ 变化 ' + rel)
        for rel in same:
            say('  = 未变 ' + rel)
        for rel in gone:
            say('  - 消失 ' + rel)
    for e in errors:
        say('[ERROR] ' + e)
    if errors:
        say('基线比对未通过 ⇒ 不得归档/推进')
        return 1
    say('（只读：未加锁 / 未备份 / 未写 state 与 ACTIVE）')
    return 0


# ---------------- ★ F1（2026-11-20）：engine_baseline
ENGINE_KEY = 'engine_baseline'
ENGINE_ROOTS = ('engine/', 'scripts/', 'project/project.manifest.yaml',
                'hooks/gate-check.mjs', 'skill/SKILL.md', 'skill/SKILL.template.md')
ENGINE_EXCLUDE = ('__pycache__', '*.pyc', '*.pyo')


def skill_root_of(canon):
    """引擎 skill 根：跟随 ROOT 以便隔离根整体重定向；缺失时回落脚本自身位置（仓库布局）。"""
    cand = ROOT / ('.' + canon) / 'skills' / 'iteration-workflow'
    return cand if cand.is_dir() else SELF.parents[1]


def frozen_pairs(canon):
    """(逻辑键, 路径)：5 根位，排除构建产物（P1 裁定：.pyc 会被运行脚本重建）。"""
    sroot = skill_root_of(canon)
    for base, prefix in ((sroot / 'engine', 'engine/'), (sroot / 'scripts', 'scripts/')):
        if not base.is_dir():
            continue
        for p in sorted(base.rglob('*')):
            if p.is_file() and '__pycache__' not in p.parts and p.suffix not in ('.pyc', '.pyo'):
                yield prefix + p.relative_to(base).as_posix(), p
    yield 'project/project.manifest.yaml', sroot / 'project' / 'project.manifest.yaml'
    yield 'hooks/gate-check.mjs', ROOT / ('.' + canon) / 'hooks' / 'gate-check.mjs'
    for n in ('SKILL.md', 'SKILL.template.md'):
        yield 'skill/' + n, sroot / n


def scan_frozen_surface(canon):
    """→ ({逻辑键: sha16}, err)；err 非空 ⇒ 调用方拒绝（§4.2 规则 4，禁写空基线）。"""
    helper = load_artifact_helper()
    if helper is None:
        return {}, 'no validate-artifacts.py'
    out = {}
    for key, p in frozen_pairs(canon):
        if p.is_file():
            out[key] = str(helper.sha256_of(str(p)))[:16]
    return out, ''


def git_out(repo, *args):
    """只读 git；失败 → ''。"""
    try:
        r = subprocess.run(['git', '-C', str(repo)] + list(args), stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=20)
    except Exception:
        return ''
    return r.stdout.decode('utf-8', 'replace').strip() if r.returncode == 0 else ''


def resolve_engine_repo(explicit, canon=None):
    """→ (repo, commit, anchored)。

    --repo > IWF_ENGINE_SRC > skill_root；须 rev-parse --show-toplevel 成功且其下 engine/、
    scripts/ 均为目录，否则 (None, None, False)。
    ★ 不直接 rev-parse --short HEAD：会向上冒泡到无关仓库，取错 commit 比 null 更危险。
    """
    cands = [pathlib.Path(str(c)) for c in (explicit, os.environ.get('IWF_ENGINE_SRC')) if c]
    for cand in cands + [skill_root_of(canon or resolve_side() or 'codebuddy')]:
        top = git_out(cand, 'rev-parse', '--show-toplevel') if cand.is_dir() else ''
        if not top:
            continue
        top_p = pathlib.Path(top)
        if (top_p / 'engine').is_dir() and (top_p / 'scripts').is_dir():
            return top_p, (git_out(cand, 'rev-parse', '--short', 'HEAD') or None), True
    return None, None, False


def freeze_block(stamp, phase, repo, commit, anchored, files):
    """engine_baseline 块（§4.2）：锚在 last_session_summary 之后，与 artifact_baseline 同风格。"""
    blk = [ENGINE_KEY + ':', '  at: "%s"' % stamp, '  phase: "%s"' % phase, '  source:',
           '    repo: "%s"' % (str(repo).replace('\\', '/') if repo else ''),
           '    commit: %s' % (('"' + commit + '"') if commit else 'null'),
           '    anchored: %s' % ('true' if anchored else 'false'), '  scope:', '    roots:']
    blk += ['      - "%s"' % r for r in ENGINE_ROOTS]
    blk.append('    exclude: [%s]' % ', '.join('"%s"' % e for e in ENGINE_EXCLUDE))
    if not files:
        return blk + ['  files: []']
    return blk + ['  files:'] + ['    - path: "%s"\n      sha: "%s"' % (r, files[r])
                                 for r in sorted(files)]


def parse_engine_baseline(text):
    """engine_baseline 块 → dict（source/scope 两级手解）；无块 → None（历史 state 正常态）。"""
    lines = text.replace('\r\n', '\n').split('\n')
    sp = block_span(lines, ENGINE_KEY)
    if not sp:
        return None
    out = {'at': '', 'phase': '', 'source': {'repo': '', 'commit': None, 'anchored': False},
           'scope': {'roots': [], 'exclude': []}, 'files': {}}
    top, cur = '', None
    for ln in lines[sp[0] + 1:sp[1]]:
        if not ln.strip():
            continue
        ind, s = len(ln) - len(ln.lstrip(' ')), ln.strip()
        k, _, raw = s.lstrip('- ').partition(':')
        k, v = k.strip(), raw.strip().strip('"')
        if ind == 2:
            top, cur = k, None
            if k in ('at', 'phase'):
                out[k] = v
        elif s.startswith('- '):
            if top == 'scope':
                out['scope']['roots'].append(s[2:].strip().strip('"'))
            elif top == 'files':
                cur = v
                out['files'][cur] = ''
        elif ind == 6 and top == 'files' and cur:
            out['files'][cur] = v
        elif ind == 4:
            if top == 'scope' and k == 'exclude':
                out['scope']['exclude'] = [x.strip().strip('"')
                                           for x in raw.strip('[]').split(',') if x.strip()]
            elif top == 'source' and k == 'anchored':
                out['source']['anchored'] = (v == 'true')
            elif top == 'source' and k == 'commit':
                out['source']['commit'] = None if v in ('null', '~', '') else v
            elif top == 'source' and k == 'repo':
                out['source']['repo'] = v
    return out


def drift_of(base, now):
    """四分类（§4.3）：changed / added / missing / ok。"""
    return (sorted(p for p in now if p in base and base[p] != now[p]),
            sorted(p for p in now if p not in base),
            sorted(p for p in base if p not in now),
            sorted(p for p in now if p in base and base[p] == now[p]))


def cmd_freeze_check(spath, iid, phase_arg, save=False, require_frozen=False, as_json=False):
    """★ 只读：四分类。不建锁 / 不备份 / 不改 state 与 ACTIVE；默认恒 rc=0。"""
    blk = parse_engine_baseline(read_text(spath).replace('\r\n', '\n'))
    if blk is None:
        say('SKIP(no baseline)')
        if as_json:
            say(json.dumps({'ok': True, 'skipped': 'no baseline', 'changed': [], 'added': [],
                            'missing': [], 'unchanged': [], 'readonly': True}, ensure_ascii=False))
        return 0
    canon = resolve_side() or 'codebuddy'
    now, why = scan_frozen_surface(canon)
    if why:
        say('[WARN] ' + why)
    changed, added, missing, ok = drift_of(blk['files'], now)
    errors, warn = [], []
    if require_frozen and (changed or added or missing):
        errors.append('漂移 %d（c=%d a=%d m=%d）⇒ 07 §八 须登记'
                      % (len(changed) + len(added) + len(missing),
                         len(changed), len(added), len(missing)))
    ph = norm_phase(phase_arg) if phase_arg else ''
    if ph and ph != blk['phase']:
        say('[WARN] --phase %s ≠ 基线 %s' % (ph, blk['phase'] or '?'))
    elif not ph:
        say('[INFO] 基线建立于 phase=%s' % (blk['phase'] or '?'))
    ddir, sroot = runtime_dir(canon) / 'snapshots' / iid / 'engine-drift', skill_root_of(canon)
    for rel in (changed if save else []):
        head, _sep, tail = rel.partition('/')
        src = {'engine': sroot / 'engine' / tail, 'scripts': sroot / 'scripts' / tail,
               'skill': sroot / rel[6:], 'project': sroot / rel,
               'hooks': ROOT / ('.' + canon) / 'hooks' / tail}.get(head)
        try:
            (ddir / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(src), str(ddir / rel))
        except Exception as exc:
            warn.append('%s: %r' % (rel, exc))
    if save and missing:
        try:
            ddir.mkdir(parents=True, exist_ok=True)
            write_text(ddir / '_missing.txt', '\n'.join(missing) + '\n')
        except Exception as exc:
            warn.append('_missing.txt: %r' % (exc,))
    out = {'ok': not errors, 'iteration_id': iid, 'phase': blk['phase'], 'changed': changed,
           'added': added, 'missing': missing, 'unchanged': ok, 'warnings': warn,
           'errors': errors, 'readonly': True, 'commit': blk['source']['commit'],
           'baseline': {'at': blk['at'], 'files': len(blk['files'])}}
    if as_json:
        say(json.dumps(out, ensure_ascii=False))
        return 1 if errors else 0
    say('基线 at=%s phase=%s files=%d commit=%s'
        % (blk['at'] or '?', blk['phase'] or '?', len(blk['files']),
           blk['source']['commit'] or 'null'))
    say('变化 %d ｜ 新增 %d ｜ 消失 %d ｜ 未变 %d'
        % (len(changed), len(added), len(missing), len(ok)))
    for tag, rels in (('~', changed), ('+', added), ('-', missing)):
        if rels:
            say(''.join('  %s %s\n' % (tag, r) for r in rels).rstrip())
    for w in warn:
        say('[WARN] ' + w)
    for e in errors:
        say('[ERROR] ' + e)
    say('（只读：未加锁 / 未备份 / 未改 state 与 ACTIVE）')
    return 1 if errors else 0


def repo_blob_shas(repo, commit, paths):
    """单次 `git cat-file --batch` → ({path: sha16}, err)。

    ★ CRLF：blob 为 LF，实例 CRLF ⇒ sha 必不同（保守方向，安全）。
    repo 空 / commit=null / 失败 ⇒ (None, err)，调用方标 UNVERIFIED。
    """
    if not repo or not commit or not paths:
        return None, 'repo unreachable / commit=null'
    try:
        r = subprocess.run(['git', '-C', str(repo), 'cat-file', '--batch'],
                           input=''.join('%s:%s\n' % (commit, p) for p in paths).encode('utf-8'),
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60)
    except Exception as exc:
        return None, 'cat-file failed: ' + repr(exc)
    if r.returncode != 0:
        return None, 'cat-file rc=%d' % r.returncode
    out, buf, pos = {}, r.stdout, 0
    for p in paths:
        nl = buf.find(b'\n', pos)
        if nl < 0:
            break
        parts = buf[pos:nl].split()
        pos = nl + 1
        if len(parts) < 3:
            continue
        n = int(parts[2])
        out[p] = hashlib.sha256(buf[pos:pos + n]).hexdigest()[:16]
        pos += n + 1
    return out, ''


def cmd_freeze_restore(spath, iid, dry_run=False):
    """★ 只读：列清单不还原（§4.4）。

    未回流（D9）：仓库 `commit:<path>` 的 sha16 与实例比 —— 同 = 干净；异 = 未回流；
    仓库无该路径 = N/A (instance-only)；不可达 / null = UNVERIFIED。
    """
    if not dry_run:
        say('freeze-restore 缺 --dry-run ⇒ 拒绝（rc=2）')
        say('  ① 仓库侧回退：git -C <repo> checkout <commit> -- <path>')
        say('  ② 实例侧：install.ps1 重新分发（或 inject-template.py 重渲染）')
        return 2
    blk = parse_engine_baseline(read_text(spath).replace('\r\n', '\n'))
    if blk is None:
        say('SKIP(no baseline)')
        return 0
    canon = resolve_side() or 'codebuddy'
    now, why = scan_frozen_surface(canon)
    if why:
        say('[WARN] ' + why)
    changed, added, missing, _ok = drift_of(blk['files'], now)
    targets, commit = changed + missing, blk['source']['commit']
    repo_p = pathlib.Path(blk['source']['repo']) if blk['source']['repo'] else None
    if repo_p is None or not repo_p.is_dir():
        repo_p = resolve_engine_repo(None, canon)[0]
    shas, gerr = None, 'repo unreachable / commit=null'
    if repo_p is not None and commit and targets:
        shas, gerr = repo_blob_shas(repo_p, commit, targets)
    say('待还原 %d 个 ｜ 基线 at=%s phase=%s commit=%s repo=%s'
        % (len(targets), blk['at'] or '?', blk['phase'] or '?', commit or 'null',
           str(repo_p).replace('\\', '/') if repo_p else '-'))
    for rel in targets:
        ins = now.get(rel)
        ann = ('UNVERIFIED(repo unreachable)' if shas is None else
               'N/A (instance-only)' if rel not in shas else
               '⚠ 实例缺失 ⇒ 还原将恢复该文件' if ins is None else
               '⚠ 仓库该文件 ≠ 实例（未回流，还原将丢失该改动）' if shas[rel] != ins else '')
        say('  - ' + rel + (('   ' + ann) if ann else ''))
    if added:
        say('基线后新增 %d 个（还原后须手删）: %s' % (len(added), ', '.join(added)))
    if shas is None and gerr:
        say('[WARN] ' + gerr)
    say('（只读：未加锁 / 未备份 / 未改 state 与 ACTIVE）')
    return 0


def cmd_freeze_set(lines, canon, iid, args, stamp):
    """freeze-set（§4.2 规则 1~6）→ (rc, detail)。

    (0, '') = 幂等命中：**零写入**，调用方须在 append_event **之前** return 0，此时只调 log()。
    (0, detail) = 块已就地写进 lines，由 main 收尾落盘。(2, '') = 拒绝。
    """
    ph = norm_phase(opt(args, '--phase', '') or get_scalar('\n'.join(lines), 'current_phase', ''))
    if not re.fullmatch(r'0[1-7]', ph or ''):
        say('freeze-set: --phase <01..07> required')
        return 2, ''
    old = parse_engine_baseline('\n'.join(lines))
    if old is not None and '--force' not in args:
        at, n = old['at'] or '?', len(old['files'])
        say('ALREADY FROZEN at=%s phase=%s files=%d' % (at, old['phase'] or '?', n))
        log('freeze-set ALREADY FROZEN iter={} at={} files={}'.format(iid, at, n))
        return 0, ''
    repo, commit, anchored = resolve_engine_repo(opt(args, '--repo', ''), canon)
    files, why = scan_frozen_surface(canon)
    if why:
        say('freeze-set rejected: ' + why)
        return 2, ''
    if not commit:
        say('[WARN] 引擎版本未锚定（commit=null）')
    set_block(lines, ENGINE_KEY, freeze_block(stamp, ph, repo, commit, anchored, files),
              anchor_after='last_session_summary')
    detail = 'engine_baseline phase=%s files=%d commit=%s' % (ph, len(files), commit or 'null')
    if old is not None:
        ch, ad, mi = drift_of(old['files'], files)[:3]
        detail = ('engine_baseline refroze: old at=%s files=%d => c=%d a=%d m=%d; '
                  'phase=%s files=%d commit=%s'
                  % (old['at'] or '?', len(old['files']), len(ch), len(ad), len(mi),
                     ph, len(files), commit or 'null'))
    say('BASELINE SET at=%s phase=%s files=%d commit=%s repo=%s'
        % (stamp, ph, len(files), commit or 'null', str(repo).replace('\\', '/') if repo else '-'))
    return 0, detail


def find_step_status(lines, step_id):
    """定位 phase_steps 中某 step 的 status 行 → (行号, 当前值) 或 None"""
    for i, ln in enumerate(lines):
        if ln.strip() == '- id: "' + step_id + '"':
            for j in range(i + 1, min(i + 8, len(lines))):
                if re.match(r'\s*status:\s*"', lines[j]):
                    m = re.search(r'"([^"]*)"', lines[j])
                    return (j, m.group(1) if m else '?')
            return None
    return None


def step_entry(lines, step_id):
    """phase_steps 区间内定位某 step → (status 行号, 当前值) 或 None。

    ★ 只在 `list_span('phase_steps')` 限定区间内查找（P-012）：`find_step_status` 取全文
    首个同 id + 固定 7 行窗，遇同名步骤 / 邻居字段会误判。
    """
    kind, s, e, items = list_span(lines, 'phase_steps')
    if kind != 'block':
        return None
    for a, b, iid in items:
        if iid != step_id:
            continue
        for j in range(a + 1, b):
            m = re.match(r'\s*status:\s*"([^"]*)"', lines[j])
            if m:
                return (j, m.group(1))
        return None
    return None


def completed_steps(lines, exclude=None):
    """phase_steps 内 status=completed 的 step id 列表（排除 exclude）"""
    out = []
    kind, s, e, items = list_span(lines, 'phase_steps')
    if kind != 'block':
        return out
    for a, b, iid in items:
        if not iid or iid == exclude:
            continue
        for j in range(a + 1, b):
            if re.match(r'\s*status:\s*"completed"', lines[j]):
                out.append(iid)
                break
    return out


def phase_history_statuses(lines, phase):
    """phase_history 内指定 phase 的全部 status 值；块缺失返回 None。

    ★ 条目 id 恒为空（list_span 只从 `- id:` 抽取）⇒ 只能用返回区间**逐条**扫
    `phase:` + `status:`，禁用固定行窗 j±N（会被邻居条目 review_gate 字段污染）。
    """
    kind, s, e, items = list_span(lines, 'phase_history')
    if kind == 'missing':
        return None
    if kind == 'inline_empty':
        return []
    out = []
    for a, b, iid in items:
        ph, st = '', ''
        for j in range(a, b):
            # ★ 条目首行带列表前缀 `- `（`  - phase: "07"`）⇒ `\s*phase:` 匹配不到，
            #   必须容忍可选 `- `（2026-11-22 实测：漏了它 ⇒ 幂等检测恒空 ⇒ 重复调用白写一次）。
            m = re.match(r'\s*(?:-\s*)?phase:\s*"([^"]*)"', lines[j])
            if m:
                ph = m.group(1)
            m2 = re.match(r'\s*(?:-\s*)?status:\s*"([^"]*)"', lines[j])
            if m2:
                st = m2.group(1)
        if ph == phase:
            out.append(st)
    return out


def cmd_step_reset(lines, args, stamp):
    """step-reset --step <id> [--force] [--reason "…"] → (rc, event_detail)。

    rc=0 + detail='' ⇒ 幂等（调用方**必须在 append_event 前 return**，否则 version 白涨）。
    """
    sid = opt(args, '--step', '')
    if not sid:
        say('step-reset 需要 --step <step-id>')
        return 2, ''
    hit = step_entry(lines, sid)
    if hit is None:
        say('phase_steps 中未找到 step id: ' + sid)
        return 2, ''
    j, old = hit
    if old == 'pending':
        say('无需变更（幂等：step {} 已是 pending）'.format(sid))
        return 0, ''
    forced = '--force' in args
    reason = opt(args, '--reason', '')
    if old == 'completed' and not forced:
        say('step-reset 拒绝：{} 已 completed；如确需重置请加 --force --reason "…"'.format(sid))
        return 2, ''
    if forced and not reason:
        say('step-reset 拒绝：--force 必须配 --reason "…"（下游已完成步骤会失去依据）')
        return 2, ''
    downs = completed_steps(lines, exclude=sid) if old == 'completed' else []
    lines[j] = re.sub(r'"[^"]*"', '"pending"', lines[j])
    if downs:
        say('WARN: downstream completed=[{}] —— 重置会使其失去上游依据'.format(', '.join(downs)))
    return 0, 'step={} from={} reason={}'.format(sid, old, reason or '(none)')


def cmd_phase_finish(lines, stamp):
    """phase-finish → (rc, event_detail)。仅 current_phase=="07" 可执行；幂等零写入。"""
    ph = get_scalar('\n'.join(lines), 'current_phase', '')
    if ph != '07':
        say('phase-finish 拒绝：仅 current_phase=="07" 可执行（当前 {}）'.format(ph or '?'))
        return 2, ''
    sts = phase_history_statuses(lines, '07')
    if sts is None:
        say('未找到 phase_history 列表 → 拒绝（结构异常）')
        return 2, ''
    if 'completed' in sts:
        say('无需变更（幂等：phase_history 已有 07 completed）')
        return 0, ''
    hist = ['  - phase: "07"', '    status: "completed"',
            '    completed_at: "{}"'.format(stamp)]
    if not append_list(lines, 'phase_history', hist):
        say('未找到 phase_history 列表 → 拒绝（结构异常）')
        return 2, ''
    set_scalar(lines, 'phase_status', 'completed')
    it = get_scalar('\n'.join(lines), 'iteration_status', '')
    fixed = False
    if it != 'completed':
        set_scalar(lines, 'iteration_status', 'completed')
        fixed = True
    return 0, 'phase=07 status_fixed={}'.format('true' if fixed else 'false')


def cmd_self_heal(args):
    """self-heal --class <compile|artifact|state> --attempt <1..3> --subject "<…>" → (rc, detail)。

    ★ 为什么必须有这个命令：`self-heal-protocol.md` §3 要求每次自愈追加 `self_heal` 事件，
    而 M2 契约**禁止 Agent 手写 events**（绕过 version/备份/校验即失去可信度）⇒ 没有通道
    就等于记账契约无法落地。本命令只写事件、不改任何状态字段。
    """
    cls = opt(args, '--class', '')
    if cls not in ('compile', 'artifact', 'state'):
        say('self-heal 需要 --class compile|artifact|state（白名单三类，见 self-heal-protocol.md §1）')
        return 2, ''
    subj = opt(args, '--subject', '')
    if not subj:
        say('self-heal 需要 --subject "<文件名:行 或 步骤id>"')
        return 2, ''
    try:
        att = int(opt(args, '--attempt', '1'))
    except Exception:
        say('self-heal --attempt 必须是整数')
        return 2, ''
    if att < 1 or att > 3:
        say('self-heal 拒绝：attempt 仅 1~3；超限请用 blocker-add（detail 带 escalated_from=self_heal）')
        return 2, ''
    return 0, 'class={} attempt={}/3 subject={}'.format(cls, att, subj)


# ---------------------------------------------------------------- 主流程

def opt(args, name, default=None):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ('-h', '--help'):
        say(__doc__)
        return 0 if argv else 2
    cmd, args = argv[0], argv[1:]

    # ★ FIX-49 v2.4：恒 canon = **本宿主侧**（单写；无 OTHER / 无回落 / 无镜像）
    #   · 身份解析失败 ⇒ fail-closed（R1）：不做"猜一侧"兜底，暴露注入链/环境问题。
    #   · 本侧数据缺失两态语义：α 态（本侧 runtime 全空）⇒ 正常"无活跃迭代"路径，跨侧对齐由
    #     `scripts/sync-runtime.py` 显式执行；β 态（ACTIVE 有值但 state 缺失）⇒ 上层门禁拦截
    #     （gate ③-2b 提示跑 sync）。
    canon = resolve_side()
    if canon not in HOST_SIDES:
        msg = ('[state-apply][FIX-49] 宿主身份解析失败（STATE_APPLY_SIDE/GATE_HOST_IDE/'
               '*_PROJECT_DIR env/脚本自身位置四级均不可识别）——R1 裁定不做兜底，fail-closed（rc=2）；'
               '请排查运行环境而非"猜一侧"。\n')
        sys.stderr.write(msg)
        say(msg)
        return 2
    iid = os.environ.get('STATE_APPLY_STATE') or active_id(canon)
    if iid in ('', 'none'):
        say('无活跃迭代（ACTIVE=none/缺失）→ 拒绝')
        return 2
    spath = rt(canon) / (iid + '.state.yaml')
    if not spath.exists():
        say('canonical state 不存在: ' + str(spath))
        return 2

    # ★ M2：resume 是**只读**命令 —— 必须在 mkdir 锁之前返回，否则会留下 .lock 目录（改写文件系统）。
    if cmd == 'resume':
        return cmd_resume(spath, iid, as_json=('--json' in args))

    # ★ M1：artifact-check 同为只读（finish 判据）⇒ 同层提前返回
    if cmd == 'artifact-check':
        return cmd_artifact_check(spath, iid, opt(args, '--phase', ''),
                                  '--require-baseline' in args, as_json=('--json' in args))

    # ★ F1：两命令只读（§4.1 锁前返回）；漏则建 .lock + 备份 + version+1 ⇒ AC-8 破。
    if cmd == 'freeze-check':
        return cmd_freeze_check(spath, iid, opt(args, '--phase', ''),
                                save=('--save' in args),
                                require_frozen=('--require-frozen' in args),
                                as_json=('--json' in args))
    if cmd == 'freeze-restore':
        return cmd_freeze_restore(spath, iid, dry_run=('--dry-run' in args))

    force = os.environ.get('STATE_FORCE_WRITE') == '1'
    lock = rt(canon) / (iid + '.lock')
    if not force:
        try:
            lock.mkdir()
        except FileExistsError:
            try:
                age = time.time() - lock.stat().st_mtime
            except Exception:
                age = 0
            if age > 60:
                shutil.rmtree(lock, ignore_errors=True)
                lock.mkdir()
            else:
                say('🛑 state.yaml 被锁定（{}，{}s < 60s TTL）—— 若为残留锁请手动删除'.format(lock, int(age)))
                return 2
    try:
        raw = read_text(spath)
        crlf = '\r\n' in raw
        orig = raw.replace('\r\n', '\n')
        new = orig
        stamp = datetime.datetime.now().strftime('%Y-%m-%dT%H:%M')
        ver = int(get_scalar(new, 'version', '0') or 0)
        cur_sum = get_scalar(new, 'last_session_summary', '') or ''
        changed = []
        lines = new.split('\n')

        # ---------------- 命令分发
        if cmd == 'summary':
            txt = opt(args, '--text', '')
            if not txt:
                say('summary 需要 --text "…"')
                return 2
            if txt == cur_sum:
                say('无需变更（幂等：summary 与现值相同）')
                return 0
            esc = txt.replace('\\', '\\\\').replace('"', '\\"')
            new = re.sub(r'^last_session_summary:\s*".*"\s*$',
                         'last_session_summary: "' + esc + '"', new, flags=re.M)
            changed.append('last_session_summary')

        elif cmd in ('step-complete', 'step-skip'):
            sid = opt(args, '--id', '')
            if not sid:
                say('{} 需要 --id <step-id>'.format(cmd))
                return 2
            hit = find_step_status(lines, sid)
            if hit is None:
                say('未找到 step id: ' + sid)
                return 2
            j, old = hit
            if cmd == 'step-complete':
                if 'user-confirm' in sid:
                    say('⚠ 用户确认点：按 waiting-protocol §2 须先 ask.js 登记 QQ 门再进入等待（方案 A/D/B 三选一）')
                if old == 'completed':
                    say('无需变更（幂等：{} 已是 completed）'.format(sid))
                    return 0
                lines[j] = re.sub(r'"[^"]*"', '"completed"', lines[j])
                changed.append('phase_steps[{}] {} → completed'.format(sid, old))
            else:
                reason = opt(args, '--reason', '')
                if not reason:
                    say('step-skip 需要 --reason "…"')
                    return 2
                # ★ D-1（2026-11-20）：旧判据窗口 lines[j-6:j+8] 含**邻居步骤**的 skip_reason
                #   （向前含上一步、向后 8 行含下一步）⇒ 间歇性误判"已有"而漏插（实测 4 步丢失）。
                #   修正 = 精确当前块边界：status 起到下一个 `- id:` 为止。
                end = j + 1
                while end < len(lines) and end < j + 10 and not lines[end].strip().startswith('- id:'):
                    end += 1
                blk = '\n'.join(lines[j:end])
                has_reason = re.search(r'^\s*skip_reason:', blk, re.M) is not None
                if old == 'skipped' and has_reason:
                    say('无需变更（幂等：{} 已是 skipped）'.format(sid))
                    return 0
                lines[j] = re.sub(r'"[^"]*"', '"skipped"', lines[j])
                if not has_reason:
                    lines.insert(j + 1, '    skip_reason: "' + reason.replace('"', '\\"') + '"')
                changed.append('phase_steps[{}] {} → skipped'.format(sid, old))
            new = '\n'.join(lines)

        elif cmd == 'task-done':
            tid = opt(args, '--id', None)
            kind, s, e, items = list_span(lines, 'tasks_pending')
            done_inc = True
            if kind == 'block' and items:
                target = items[0]
                if tid:
                    target = None
                    for it in items:
                        if it[2] == tid:
                            target = it
                            break
                    if target is None:
                        say('tasks_pending 中未找到 id: ' + tid)
                        return 2
                del lines[target[0]:target[1]]
                kind2, s2, e2, items2 = list_span(lines, 'tasks_pending')
                if kind2 == 'block' and not items2:
                    lines[s2] = 'tasks_pending: []'
                changed.append('tasks_pending 移除 {}'.format(target[2] or '(无 id)'))
            elif kind == 'inline_empty':
                changed.append('tasks_pending 已空（仍 +1）')
            elif tid:
                say('tasks_pending 中未找到 id: ' + tid)
                return 2
            tc = int(get_scalar('\n'.join(lines), 'tasks_completed', '0') or 0)
            set_scalar(lines, 'tasks_completed', str(tc + 1), quote=False)
            tt = get_scalar('\n'.join(lines), 'tasks_total', '0')
            changed.append('tasks_completed {} → {} / {}'.format(tc, tc + 1, tt))
            new = '\n'.join(lines)

        elif cmd == 'phase-advance':
            to = opt(args, '--to', '')
            by = opt(args, '--confirm-by', '')
            quote = opt(args, '--quote', '')
            quote_src = opt(args, '--quote-src', '')
            gate = opt(args, '--gate-result', '')
            if not re.fullmatch(r'0[1-7]', to or ''):
                say('phase-advance 需要 --to <01..07>')
                return 2
            if not by or not any(by.startswith(p) or by == p for p in ALLOWED_CONFIRM_BY):
                say('phase-advance 拒绝：--confirm-by 缺失或非法（允许 qq#N / ide / handoff / bypass）')
                return 2
            if by == 'ide' and not quote:
                say('phase-advance 拒绝：by=ide 时 --quote 必填（用户通过语原文）')
                return 2
            # ★ TOOL-ANSWERKIND：quote 必须像"用户原话"，且不得引用无授权答复（详见 verify_quote 头注释）
            okq, whyq = verify_quote(quote, quote_src)
            if not okq:
                say('phase-advance 拒绝：' + whyq)
                return 2
            old = get_scalar(new, 'current_phase', '')
            if old == to:
                say('无需变更（幂等：current_phase 已是 {}）'.format(to))
                return 0
            hist = ['  - phase: "{}"'.format(old), '    status: "completed"',
                    '    completed_at: "{}"'.format(stamp)]
            if gate:
                hist += ['    review_gate:', '      result: "{}"'.format(gate),
                         '      assessed_at: "{}"'.format(opt(args, '--gate-assessed-at', stamp))]
            if not append_list(lines, 'phase_history', hist):
                say('未找到 phase_history 列表 → 拒绝（结构异常）')
                return 2
            set_scalar(lines, 'current_phase', to)
            set_scalar(lines, 'phase_status', 'in_progress')
            if to == '07':
                # ★ REQ-007 A1（2026-11-20）：进入 07 = 迭代内容完成 ⇒ iteration_status **随动**置
                #   completed。原口径只在 phase-07 §6.2 文字里说「保持为 completed」而无写入时机
                #   ⇒ 归档后 state 停在 in_progress，台账回写「已完成」被判看板「虚报」（2026-11-20-002 实测）。
                set_scalar(lines, 'iteration_status', 'completed')
                changed.append('iteration_status → completed（--to 07 随动）')
            conf = ['phase_confirm:', '  from: "{}"'.format(old), '  to: "{}"'.format(to),
                    '  by: "{}"'.format(by), '  at: "{}"'.format(stamp)]
            if quote:
                conf.append('  quote: "' + quote.replace('\\', '\\\\').replace('"', '\\"') + '"')
            set_block(lines, 'phase_confirm', conf, anchor_after='last_session_summary')
            new = '\n'.join(lines)
            changed.append('current_phase {} → {}（confirm by {}）'.format(old, to, by))
            changed.append('phase_history 追加 {} completed；phase_steps 未动（请按需初始化）'.format(old))

        elif cmd in ('blocker-add', 'blocker-rm'):
            bid = opt(args, '--id', '')
            if not bid:
                say('{} 需要 --id'.format(cmd))
                return 2
            if cmd == 'blocker-add':
                desc = opt(args, '--desc', '')
                if not desc:
                    say('blocker-add 需要 --desc "…"')
                    return 2
                item = ['  - id: "' + bid + '"', '    type: "' + opt(args, '--type', 'other') + '"',
                        '    desc: "' + desc.replace('"', '\\"') + '"',
                        '    created_at: "' + stamp + '"']
                if not append_list(lines, 'blockers', item):
                    say('未找到 blockers 列表 → 拒绝')
                    return 2
                new = '\n'.join(lines)
                changed.append('blockers 追加 ' + bid)
            else:
                if not remove_list_item(lines, 'blockers', bid):
                    say('blockers 中未找到 id: ' + bid)
                    return 2
                new = '\n'.join(lines)
                changed.append('blockers 移除 ' + bid)

        elif cmd in ('defect-add', 'defect-close'):
            did = opt(args, '--id', '')
            if not did:
                say('{} 需要 --id'.format(cmd))
                return 2
            if cmd == 'defect-add':
                desc = opt(args, '--desc', '')
                if not desc:
                    say('defect-add 需要 --desc "…"')
                    return 2
                sev = opt(args, '--severity', 'P2')
                lvl = opt(args, '--level', 'L1')
                dc = str(opt(args, '--design-changed', 'false')).lower()
                # ★ 2026-11-24：新增 --status —— 「已立项/转下个迭代」的缺陷应记 deferred 而非 open，
                #   否则 gate §三-C「存在 open 缺陷禁止推进 06」会把正常承接的缺陷变成阻塞项。
                st = opt(args, '--status', 'open')
                if sev not in ('P0', 'P1', 'P2') or lvl not in ('L1', 'L2', 'L3') or dc not in ('true', 'false'):
                    say('defect-add 参数非法（severity P0-P2 / level L1-L3 / design-changed true|false）')
                    return 2
                if st not in ('open', 'deferred'):
                    say('defect-add --status 仅支持 open|deferred（fixed 走 defect-close）')
                    return 2
                item = ['  - id: "' + did + '"', '    desc: "' + desc.replace('"', '\\"') + '"',
                        '    severity: "' + sev + '"', '    root_cause_level: "' + lvl + '"',
                        '    design_changed: ' + dc, '    status: "' + st + '"',
                        '    opened_at: "' + stamp + '"']
                if not append_list(lines, 'defects', item):
                    say('未找到 defects 列表 → 拒绝')
                    return 2
                new = '\n'.join(lines)
                changed.append('defects 追加 {}（{} / {}）'.format(did, sev, lvl))
            else:
                kind, s, e, items = list_span(lines, 'defects')
                if kind != 'block':
                    say('defects 列表缺失 → 拒绝')
                    return 2
                tgt = None
                for a, b, iid2 in items:
                    if iid2 == did:
                        tgt = (a, b)
                        break
                if tgt is None:
                    say('defects 中未找到 id: ' + did)
                    return 2
                a, b = tgt
                for j in range(a, b):
                    if re.match(r'\s*status:\s*"', lines[j]):
                        lines[j] = re.sub(r'"[^"]*"', '"fixed"', lines[j])
                        lines.insert(j + 1, '    fixed_at: "' + stamp + '"')
                        break
                if opt(args, '--verified-by'):
                    for j in range(a, b + 1):
                        if re.match(r'\s*fixed_at:', lines[j]):
                            lines.insert(j + 1, '    verified_by: "' + opt(args, '--verified-by') + '"')
                            break
                new = '\n'.join(lines)
                changed.append('defects[{}] → fixed'.format(did))

        elif cmd == 'patch':
            pf = opt(args, '--file', '')
            if not pf or not pathlib.Path(pf).exists():
                say('patch 需要 --file <json 路径>')
                return 2
            try:
                data = json.loads(read_text(pathlib.Path(pf)).lstrip('\ufeff'))
            except Exception as ex:
                say('patch JSON 解析失败: ' + repr(ex))
                return 2
            if not isinstance(data, dict):
                say('patch JSON 必须是对象（顶层标量键值）')
                return 2
            # ★ REQ-008（2026-11-22）：--allow-new 白名单新建 + 块/数组入口守卫
            allow_new = '--allow-new' in args
            fresh = set()
            for k, v in data.items():
                if is_non_scalar(lines, k):
                    say('patch 拒绝：{} 是块/数组键（永不接受；块类写入另走 set_block）'.format(k))
                    return 2
                if get_scalar('\n'.join(lines), k, None) is None:
                    if allow_new and k in PATCH_ALLOW_NEW:
                        fresh.add(k)
                        continue
                    say('patch 拒绝：键不存在且不在 --allow-new 白名单: ' + str(k))
                    return 2
                sv = str(v)
                if isinstance(v, bool):
                    sv = 'true' if v else 'false'
                set_scalar(lines, k, sv, quote=not isinstance(v, (int, float, bool)))
                changed.append('{} → {}'.format(k, sv))
            # 新键按白名单顺序**批量**插入（各自插在锚后会导致顺序反转）
            for k in PATCH_ALLOW_NEW:
                if k not in fresh:
                    continue
                v = data[k]
                if isinstance(v, bool):
                    sv, q = ('true' if v else 'false'), False
                else:
                    sv, q = str(v), not isinstance(v, (int, float))
                if not insert_scalar_after(lines, k, sv, quote=q):
                    say('patch 拒绝：锚 last_updated 缺失，无法插入新键: ' + k)
                    return 2
                changed.append('{} 新建 = {}'.format(k, sv))
            new = '\n'.join(lines)

        elif cmd == 'append-steps':
            spec = opt(args, '--steps', '')
            if not spec:
                say('append-steps 需要 --steps "id|name|status|mandatory;…"')
                return 2
            entries = []
            for chunk in spec.split(';'):
                chunk = chunk.strip()
                if not chunk:
                    continue
                parts = [p.strip() for p in chunk.split('|')]
                if len(parts) < 2 or not parts[0]:
                    say('append-steps 条目格式错误（至少 id|name）: ' + chunk)
                    return 2
                st = parts[2] if len(parts) > 2 and parts[2] else 'pending'
                md = (parts[3] if len(parts) > 3 and parts[3] else 'true').lower() in ('1', 'true', 'yes', 'y')
                if st not in ('pending', 'in_progress', 'completed', 'skipped', 'not_applicable'):
                    say('append-steps status 非法: ' + st)
                    return 2
                entries.append((parts[0], parts[1], st, md))
            if not entries:
                say('append-steps 无有效条目')
                return 2
            kind, s, e, items = list_span(lines, 'phase_steps')
            if kind == 'missing':
                say('未找到 phase_steps → 拒绝（结构异常）')
                return 2
            existing = set(x[2] for x in items if x[2])
            dup = [x[0] for x in entries if x[0] in existing]
            if dup:
                say('ABORT: step id 已存在: ' + ','.join(dup))
                return 2
            block = []
            for sid, name, st, md in entries:
                block += ['  - id: "' + sid + '"',
                          '    name: "' + name.replace('"', '\\"') + '"',
                          '    status: "' + st + '"',
                          '    mandatory: ' + ('true' if md else 'false')]
            if not append_list(lines, 'phase_steps', block):
                say('phase_steps 追加失败')
                return 2
            new = '\n'.join(lines)
            changed.append('phase_steps 块末追加 {} 条（total={}）'.format(len(entries), len(existing) + len(entries)))

        elif cmd == 'baseline-set':
            ph = norm_phase(opt(args, '--phase', '') or get_scalar(new, 'current_phase', ''))
            if not re.fullmatch(r'0[1-7]', ph or ''):
                say('baseline-set 需要 --phase <01..07>（state 无 current_phase 时必须显式给）')
                return 2
            helper = load_artifact_helper()
            if helper is None:
                say('baseline-set 拒绝：validate-artifacts.py 不可用（%s）' % ARTIFACT_HELPER)
                return 2
            files, iter_dir, why = scan_phase_artifacts(helper, iid, ph)
            if why:
                say('baseline-set 拒绝：' + why)
                return 2
            set_block(lines, BASELINE_KEY, baseline_block(ph, stamp, files),
                      anchor_after='last_session_summary')
            new = '\n'.join(lines)
            changed.append('artifact_baseline phase=%s files=%d（phase 内须有新增/变化才放行）'
                           % (ph, len(files)))

        elif cmd == 'rotate-team':
            reason = opt(args, '--reason', '')
            n = 0
            kind, s, e, items = list_span(lines, 'phase_steps')
            if kind == 'block':
                for j in range(s + 1, e):
                    if re.match(r'\s*status:\s*"in_progress"\s*$', lines[j]):
                        lines[j] = re.sub(r'"[^"]*"', '"pending"', lines[j])
                        n += 1
            new = '\n'.join(lines)
            changed.append('rotate-team: in_progress → pending（{} 条）{}'.format(
                n, ('；原因: ' + reason) if reason else ''))

        elif cmd == 'self-heal':
            # ★ REQ-008：只记事件、不改状态字段（`changed` 仅承载 detail + 人读说明）
            shc, shdetail = cmd_self_heal(args)
            if shc != 0:
                return shc
            new = '\n'.join(lines)
            changed.append(shdetail)

        elif cmd == 'step-reset':
            # ★ REQ-008：幂等命中须在 append_event 前 return（否则 version+1 破零写入）
            rrc, rdetail = cmd_step_reset(lines, args, stamp)
            if rrc != 0:
                return rrc
            if not rdetail:
                return 0
            new = '\n'.join(lines)
            changed.append(rdetail)
            changed.append('phase_steps[{}] → pending'.format(opt(args, '--step', '')))

        elif cmd == 'phase-finish':
            prc, pdetail = cmd_phase_finish(lines, stamp)
            if prc != 0:
                return prc
            if not pdetail:
                return 0
            new = '\n'.join(lines)
            changed.append(pdetail)
            changed.append('phase_history 追加 07 completed；phase_status → completed')

        elif cmd == 'freeze-set':
            # ★ F1：幂等命中须在 append_event 前 return（否则 version+1 破零写入）
            frc, fdetail = cmd_freeze_set(lines, canon, iid, args, stamp)
            if frc != 0:
                return frc
            if not fdetail:
                return 0
            new = '\n'.join(lines)
            changed.append(fdetail)

        elif cmd == 'set-block':
            import json as _json
            path = opt(args, '--file', '')
            if not path or not os.path.exists(path):
                say('set-block 需要 --file <json>（文件不存在或未提供）')
                return 2
            try:
                with io.open(path, encoding='utf-8') as _f:
                    _data = _json.load(_f)
            except Exception as _e:
                say('set-block JSON 非法: ' + str(_e))
                return 2
            if not isinstance(_data, dict) or len(_data) != 1:
                say('set-block 入参须恰好一个顶层键（dict）')
                return 2
            (_k, _v), = _data.items()
            if not isinstance(_v, dict):
                say('set-block 值必须是对象（dict）')
                return 2
            _blocked = ('artifact_baseline', 'engine_baseline', 'events', 'phase_steps',
                        'phase_history', 'defects', 'blockers')
            if _k in _blocked:
                say('set-block 命中黑名单: ' + _k + '（走 baseline-set / freeze-set / patch）')
                return 2
            _cur = parse_block_subset(lines, _k)
            if _cur == _v:
                say('无需变更（幂等）')
                return 0
            try:
                _blk = serialize_block(_k, _v)
            except ValueError as _e:
                say('set-block 拒绝：值仅支持标量/内联数组（发现不支持类型: ' + str(_e) + '）')
                return 2
            set_block(lines, _k, _blk, anchor_after='last_session_summary')
            changed.append(_k)
            new = '\n'.join(lines)
            say('set-block: ' + _k + ' 已写入（替换/新增）')

        else:
            say('未知命令: ' + cmd + '（-h 查看用法）')
            return 2

        # ---------------- ★ M2：append-only 事件（只增不改；version 记为目标版本 ver+1）
        lines = new.split('\n')
        append_event(lines, EVENT_OF.get(cmd, cmd), (changed[0] if changed else ''), stamp, ver + 1)
        new = '\n'.join(lines)

        # ---------------- 通用收尾：version / last_updated / 乐观锁 / 备份 / 双写 / ACTIVE / 校验
        lines = new.split('\n')
        set_scalar(lines, 'version', str(ver + 1), quote=False)
        set_scalar(lines, 'last_updated', stamp)
        new = '\n'.join(lines)
        changed.append('version {} → {}'.format(ver, ver + 1))
        changed.append('last_updated → ' + stamp)

        if not force:
            now_v = int(get_scalar(read_text(spath).replace('\r\n', '\n'), 'version', '0') or 0)
            if now_v != ver:
                say('🛑 并发冲突：version 已从 {} 变为 {}（拒绝写入，请重跑）'.format(ver, now_v))
                return 2

        # ★ M2 加固：parents=True —— 演练/新装实例的 runtime/ 可能整体不存在，
        #   原 `mkdir(exist_ok=True)` 在父目录缺失时抛 FileNotFoundError（生产因 runtime 恒存在未暴露）
        snapdir = runtime_dir(canon) / 'snapshots'
        snapdir.mkdir(parents=True, exist_ok=True)
        bak = snapdir / ('state-apply-{}-{}.state.yaml.bak'.format(
            datetime.datetime.now().strftime('%Y%m%d-%H%M%S'), iid))
        write_text(bak, orig, crlf)
        # ★ FIX-49 v2.4（R9 方案 B）：**单写本侧** —— 跨侧文件（mpath/他侧 ACTIVE）零触碰。
        apath_c = rt(canon) / 'ACTIVE'
        ab_c = None
        if apath_c.exists():
            with open(apath_c, 'rb') as f:
                ab_c = f.read()

        write_text(spath, new, crlf)
        sync_active_line2(canon, new, stamp)

        vrc, vbuf = 0, io.StringIO()
        o_argv, o_out = sys.argv, sys.stdout
        try:
            sys.argv = [str(VALIDATE), str(spath)]
            sys.stdout = vbuf
            runpy.run_path(str(VALIDATE), run_name='__main__')
        except SystemExit as e:
            vrc = int(e.code or 0)
        except Exception as e:                        # noqa: BLE001
            vrc = 3
            vbuf.write('EXCEPTION: ' + repr(e))
        finally:
            sys.argv, sys.stdout = o_argv, o_out

        if vrc != 0:
            write_text(spath, orig, crlf)
            if ab_c is not None:
                with open(apath_c, 'wb') as f:
                    f.write(ab_c)
            say('❌ validate-state.py 校验失败（rc={}），已回滚本侧 state + ACTIVE；输出：'.format(vrc))
            say(vbuf.getvalue()[-800:])
            return 1

        trail(canon, iid, cmd, ' | '.join(changed[:3]), ver, ver + 1, spath)
        say('✅ {} 完成（{}）'.format(cmd, iid))
        for c in changed:
            say('  · ' + c)
        say('  单写本侧: {}（canonical=本宿主侧，FIX-49）| 本侧 ACTIVE Line2 已同步 | validate exit 0 | 留痕: write-claims + STATE_APPLY | 备份: {}'.format(
            canon, bak.name))
        log('{} OK iter={} {}'.format(cmd, iid, '; '.join(changed)))
        return 0
    finally:
        if not force:
            shutil.rmtree(lock, ignore_errors=True)


def sync_active_line2(ide, st_text, stamp):
    a = rt(ide) / 'ACTIVE'
    if not a.exists():
        return False

    def g(pat, d=''):
        m = re.search(pat, st_text, re.M)
        return m.group(1) if m else d

    try:
        import yaml
        data = yaml.safe_load(st_text) or {}
    except Exception:
        data = {}
    line2 = 'STATUS={} PHASE={} TASKS={}/{} BLOCKERS={} UPDATED={}'.format(
        g(r'^iteration_status:\s*"([^"]+)"'), g(r'^current_phase:\s*"([^"]+)"'),
        g(r'^tasks_completed:\s*(\d+)', '0'), g(r'^tasks_total:\s*(\d+)', '0'),
        len(data.get('blockers') or []), stamp)
    raw = read_text(a)
    crlf = '\r\n' in raw
    lines = raw.splitlines()
    if len(lines) >= 2:
        lines[1] = line2
    else:
        lines.append(line2)
    write_text(a, '\n'.join(lines) + '\n', crlf)
    return True


if __name__ == '__main__':
    sys.exit(main())
