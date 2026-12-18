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
  append-steps --steps "id|name|status|mandatory[|reason];…"
                                            phase_steps **块末追加**（替代 phase-07 内联脚本；
                                            重复 id 即拒绝；status 缺省 pending / mandatory 缺省 true；
                                            第 5 段 reason 可选，提供即写 `reason:` 行 ——
                                            N/A 步骤（status=not_applicable）须带理由，见
                                            state-protocol §9.6）
                                            ★ M2b 批次 1（#110）：落盘前校验 id 存在于
                                            `engine/flow/phase-steps.md` 当前阶段表、mandatory 与
                                            `complexity-scoring.md` §二 一致（未登记回落强制列），
                                            不符即 rc=2 并提示正确值
  step-na --id <step-id> --reason "…"        把已存在的步骤置 `status=not_applicable` 并写入/覆盖
                                            理由行（`reason:`）；既有步骤无法重 append 时的修复通道
  rotate-team [--reason "…"]                 所有 in_progress 步骤回落 pending（会话/模型切换后接手）
  resume [--json]                            ★只读：返回下一步行动（不建锁/不备份/不写 state 与 ACTIVE）
  resume --assert [--ref <phase>/<step-id>] [--slow] [--json]
                                             ★只读：按 node-spec 求值；不写 state；
                                               unconfigured/stale/missing 与 skipped/not_run 分离
                                               默认 fast 层；`--slow` 追加 slow 层（cmd_exit / judge_json）
                                               ★ M2b 批次 1（#105）：state 步骤为 not_applicable ⇒
                                               全部判据记 not_applicable + n/a(reason)，**不求值**（slow 不执行）
  resume --pack [--ref <phase>/<step-id>] [--max-lines N] [--json]
                                             ★只读：输出最小上下文包（pack hash 确定性）
  baseline-set [--phase NN]                  M1：记 artifact_baseline（阶段**开始**时调用；记当前阶段
                                            目录下全部 md 的 sha256 前 16 位）
  artifact-check [--phase NN] [--require-baseline] [--json]
                                            ★只读：基线后「新增/变化/未变」分类；**未变** = 沿用旧文件⇒拒
  freeze-set [--phase NN] [--force] [--reanchor] [--repo <path>]
                                           F1：记 engine_baseline（5 根位 sha + commit）；一次性锚，
                                           重复执行恒幂等（ALREADY FROZEN，零写入）；退出码 0 / 2
  freeze-check [--phase NN] [--save] [--require-frozen] [--json]
                                           ★只读：变化/新增/消失/未变 四分类；默认恒 rc=0
                                           --require-frozen 且漂移 ⇒ rc=1
  freeze-restore [--dry-run]                ★只读：列出待还原文件，**不执行还原**；缺参 ⇒ rc=2
  set-block --file <json>                   块键整块写入（#29 唯一通道；详见 §4.2 契约）
  segment-complete --file <json>            P0.3：追加 segment_complete 事件 + metrics/segment-runs.csv
                                            （按 segment_run_id 幂等；重复输出 ALREADY COMPLETE）
  intervention-request --file <json>        P0.3：追加 intervention_requested 事件 + interventions.csv
                                            （按 intervention_id 幂等；scheduled_gate 缺省 false）
  intervention-resolve --file <json>        P0.3：回填 interventions.csv 的 resolved_at /
                                            human_minutes / resolution + intervention_resolved 事件
  activity-record --file <json>             P0.3：只追加 metrics/activity.jsonl（不建锁/不写 state/ACTIVE）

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
  canonical = **当前宿主侧**（CodeBuddy → .codebuddy；Claude Code → .claude；Codex → .codex；
  deepai-code → .agents），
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
import csv
import io
import os
import re
import shlex
import sys
import time
import json
import hashlib
import subprocess
import shutil
import socket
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

# P1-7（2026-12-13）：`auto-judge` 仅作为**05 内部**步骤的确认语义词收编；
#   跨阶段（含 04→05）一律不得使用，phase-advance 处显式拒绝。
ALLOWED_CONFIRM_BY = ('qq#', 'ide', 'handoff', 'bypass', 'auto-judge')
# P1-6（2026-12-13）：interventions.csv 的 type 受控词表（新增取值须先登记于此）
INTERVENTION_TYPES = ('scheduled_gate', 'scope-unclear', 'risk-accept', 'gate_open',
                      'engine_patch', 'human_repair', 'approval', 'other')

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
HOST_SIDES = ('codebuddy', 'claude', 'codex', 'agents')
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


# ── P1 预授权（by=policy）────────────────────────────────────
# 迭代 2026-12-17-007：`phase-advance --confirm-by policy --grant-ref ask#N`
# 7 条机械校验见 docs/iterations/2026-12-17-007-*/03-技术方案.md §1.2。
POLICY_STOP_ON = ('gate_fail', 'need_human_decision', 'design_changed',
                  'dangerous_op', 'self_heal_exhausted', 'context_budget_yellow')


def block_scalars(lines, key):
    """读顶层块内的直接子标量 → {k: v}；块缺失返回 None（只读）"""
    rx = re.compile(r'^' + re.escape(key) + r':\s*$')
    for i, ln in enumerate(lines):
        if not rx.match(ln):
            continue
        out = {}
        j = i + 1
        while j < len(lines):
            ln2 = lines[j]
            if ln2.strip() == '':
                j += 1
                continue
            if not ln2.startswith('  '):
                break
            m = re.match(r'^  ([A-Za-z_][A-Za-z0-9_]*):\s*"?([^"\n]*?)"?\s*$', ln2)
            if m:
                out[m.group(1)] = m.group(2).strip()
            j += 1
        return out
    return None


def verify_run_policy(lines, target, grant_ref):
    """`by=policy` 的 7 条校验。返回 (ok, reason, policy)。

    ① --grant-ref 必填且形如 ask#N；② run_policy 存在且 grant_ref 相同；
    ③ 目标 ≤ scope_until_phase；④ 目标 05 须 04/step-1-6-user-confirm completed；
    ⑤ 答案文件 allowed=true（consumedAt 缺失只记 NOTE）；⑥ 无 open 缺陷且 design_changed 全 false；
    ⑦ blockers 为空。
    """
    ref = (grant_ref or '').strip()
    if not ref:
        return False, '--grant-ref 必填（形如 ask#7）', {}
    if not re.fullmatch(r'ask#\d+', ref):
        return False, '--grant-ref 格式非法（须形如 ask#7）：' + ref, {}
    pol = block_scalars(lines, 'run_policy')
    if pol is None:
        return False, 'state 无 run_policy 块（未登记预授权）', {}
    if (pol.get('grant_ref') or '') != ref:
        return False, 'grant_ref 不匹配（state=%r 入参=%r）' % (pol.get('grant_ref'), ref), pol
    scope = pol.get('scope_until_phase') or ''
    if not re.fullmatch(r'0[1-7]', scope):
        return False, 'run_policy.scope_until_phase 非法：' + repr(scope), pol
    if target > scope:
        return False, '目标阶段 %s 超出预授权范围（scope_until_phase=%s）' % (target, scope), pol
    if target == '05':
        st = [x for x in parse_steps(lines) if x['id'] == 'step-1-6-user-confirm']
        if not st or st[0]['status'] != 'completed':
            return False, '推进到 05 前必须完成 04/step-1-6-user-confirm（人工批准任务清单）', pol
    ans_id = ref.split('#', 1)[1]
    p = answer_file(ans_id)
    if p is None:
        return False, '预授权答案文件不存在（%s 未登记/已清理）' % ref, pol
    try:
        j = json.loads(p.read_text(encoding='utf-8', errors='replace').lstrip('\ufeff'))
    except Exception as e:
        return False, '预授权答案文件无法解析：%s' % e, pol
    if not answer_allowed(j):
        return False, ('预授权答复无授权（answer=%r ⇒ allowed=false）'
                       % (j.get('answer') if isinstance(j, dict) else None)), pol
    if not (isinstance(j, dict) and j.get('consumedAt')):
        say('[NOTE] %s 答案无 consumedAt（ask.js --wait 不写该字段），按 allowed=true 放行' % ref)
    kind, _s, _e, items = list_span(lines, 'defects')
    if kind == 'block':
        for a, b, did in items:
            seg = '\n'.join(lines[a:b])
            m_st = re.search(r'status:\s*"?([A-Za-z_]+)"?', seg)
            m_dc = re.search(r'design_changed:\s*(true|false)', seg)
            if m_st and m_st.group(1) == 'open':
                return False, '存在 open 缺陷 %s，不得自动推进' % (did or '?'), pol
            if m_dc and m_dc.group(1) == 'true':
                return False, '缺陷 %s 标记 design_changed=true，须回 03 重评' % (did or '?'), pol
    kind2, _s2, _e2, bl = list_span(lines, 'blockers')
    if kind2 == 'block':
        ids = [x[2] for x in bl if x[2]]
        if ids:
            return False, '存在 blocker（%s），不得自动推进' % ','.join(ids), pol
    return True, '', pol


def rt(ide):
    return ROOT / ('.' + ide) / 'skills' / 'iteration-workflow' / 'runtime'


def norm_ide(v):
    """宿主侧名归一（白名单；未知值一律视为未解析）—— 与 gate-check.mjs normalizeHostIde 对称（R2/R27）"""
    s = (v or '').strip().lstrip('.').lower()
    if s in ('codex-cli', 'openai-codex'):
        return 'codex'
    # ★ 2026-12-08（方案 D）：deepai-code 宿主目录 = `.agents`
    if s in ('deepai-code', 'deepai'):
        return 'agents'
    return s if s in HOST_SIDES else ''


def resolve_side():
    """★ FIX-49 v2.4：宿主侧解析（四级，与门禁三级 + 测试口对称）。失败返回 ''（调用方 fail-closed）。

    ① `STATE_APPLY_SIDE` —— 测试/演练显式口（★ R44 加固：须与 `GATE_TEST_SANDBOX=1` 或
       `STATE_APPLY_ROOT` 同现才生效；否则**忽略并告警**，防生产环境残留变量静默改写 canonical）
    ② `GATE_HOST_IDE` —— hook shim 注入（shim 位置 = 宿主位置）
    ③ 环境变量 `CODEBUDDY_PROJECT_DIR` > `CLAUDE_PROJECT_DIR` > `CODEX_PROJECT_DIR` > `AGENTS_PROJECT_DIR`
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
    # ★ 2026-12-08（方案 D）：`.agents` 侧（优先级最低，不改变既有三宿主判定顺序）
    if os.environ.get('AGENTS_PROJECT_DIR'):
        return 'agents'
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
    'step-na': 'step_na',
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
    'segment-complete': 'segment_complete',
    'intervention-request': 'intervention_requested',
    'intervention-resolve': 'intervention_resolved',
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


# ---------------- ★ P0.3（2026-12-06）：segment / interventions / activity
SEGMENT_RUN_COLUMNS = ('segment_run_id', 'iteration_id', 'segment_id', 'attempt',
                       'started_at', 'finished_at', 'result', 'terminal_reason',
                       'human_repair', 'engine_patch', 'rollback', 'reset_count')
INTERVENTION_COLUMNS = ('intervention_id', 'iteration_id', 'phase', 'step_id', 'origin',
                        'blocking', 'type', 'requested_at', 'resolved_at', 'human_minutes',
                        'resolution', 'channel', 'scheduled_gate')
ACTIVITY_FIELDS = ('ts', 'iteration_id', 'phase', 'step_id', 'kind', 'command_id',
                   'last_progress_at', 'detail')


def metrics_dir(canon):
    """P0.3 度量落点：`$RUNTIME_DIR/metrics/`（隔离根演练时自然落 TESTROOT）。"""
    return runtime_dir(canon) / 'metrics'


def _csv_bool(v, default=False):
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ('1', 'true', 'yes', 'y')


def _csv_cell(v):
    if v is None:
        return ''
    if isinstance(v, bool):
        return 'true' if v else 'false'
    return str(v)


def _read_csv_rows(path, columns):
    """读既有 CSV；不存在 → ([], False)。列头不一致 → ValueError（拒绝静默改写）。"""
    if not path.exists():
        return [], False
    with open(path, 'r', encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        header = [h.strip() for h in (reader.fieldnames or [])]
        if header != list(columns):
            raise ValueError('列不匹配: {} != {}'.format(header, list(columns)))
        return [{c: (r.get(c) or '') for c in columns} for r in reader], True


def _csv_bytes(columns, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(columns), lineterminator='\n')
    w.writeheader()
    for r in rows:
        w.writerow({c: _csv_cell(r.get(c)) for c in columns})
    return buf.getvalue().encode('utf-8')


def _atomic_write_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp-{}'.format(os.getpid()))
    try:
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(str(tmp), str(path))
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except Exception:
                pass


def _stage_file(path, data):
    """记录文件原始内容，便于 state 校验失败时与 state/ACTIVE 一并回滚。"""
    orig = path.read_bytes() if path.is_file() else None
    return {'path': path, 'data': data, 'orig': orig}


def _restore_staged(ops):
    for op in reversed(ops):
        p, orig = op['path'], op['orig']
        try:
            if orig is None:
                if p.exists():
                    p.unlink()
            else:
                _atomic_write_bytes(p, orig)
        except Exception:
            pass


def _load_json_payload(args):
    """统一读取 `--file <json>`；返回 (dict, err)。"""
    pf = opt(args, '--file', '')
    if not pf:
        return None, '需要 --file <json>'
    p = pathlib.Path(pf)
    if not p.exists():
        return None, '--file 不存在: ' + str(p)
    try:
        data = json.loads(read_text(p).lstrip('\ufeff'))
    except Exception as exc:  # noqa: BLE001
        return None, 'JSON 解析失败: ' + repr(exc)
    if not isinstance(data, dict):
        return None, 'JSON 顶层必须是对象'
    return data, ''


def _event_blocks(text):
    """按 `  - at:` 切 events[] 块（只读；用于跨 state/CSV 的幂等兜底）。"""
    parts = re.split(r'\n(?=  - at:)', text)
    return [p for p in parts if p.startswith('  - at:')]


def _has_event(text, etype, needle=''):
    for blk in _event_blocks(text):
        if 'event: "{}"'.format(etype) not in blk:
            continue
        if not needle:
            return True
        if re.search(r'(?<![0-9A-Za-z_])' + re.escape(str(needle)) + r'(?![0-9A-Za-z_])', blk):
            return True
    return False


def parse_steps(lines):
    """phase_steps → [{id,name,status,mandatory,reason}]（只读）

    ★ M2b 批次 1（#105）：补 `reason` / `skip_reason` 捕获 —— `resume --assert` 要把
      N/A 理由带进断言输出（`n/a(<reason>)`），否则 driver 无法区分「未跑」与「不适用」。
    """
    kind, s, e, items = list_span(lines, 'phase_steps')
    out = []
    if kind != 'block':
        return out
    cur = None
    for j in range(s + 1, e):
        m = re.search(r'-\s+id:\s*"([^"]+)"', lines[j])
        if m:
            cur = {'id': m.group(1), 'name': '', 'status': '', 'mandatory': '',
                   'node_spec_ref': '', 'node_spec_hash': '', 'reason': '', 'skip_reason': ''}
            out.append(cur)
            continue
        if cur is None:
            continue
        m2 = re.match(r'\s+(name|status|mandatory|node_spec_ref|node_spec_hash|reason|skip_reason):\s*"?([^"\n]*?)"?\s*$', lines[j])
        if m2:
            cur[m2.group(1)] = m2.group(2).strip()
    return out


def _waterline(lines, steps, phase):
    """P2 上下文水位（只读）：rounds_ref / steps_done / steps_total / phases_done / tier / hint。

    数据源与判据见 docs/iterations/2026-12-17-007-*/03-技术方案.md §1.3：
      · rounds_ref = `runtime/metrics/iterations.csv` 列 `rounds` 中「最近 10 个 >0 行」的 p50/p90；
        缺文件或样本 <5 ⇒ None（tier 不依赖它）。
      · steps_*    = **当前阶段**（复用 parse_phase_step_table 的 id 映射过滤），不是跨阶段累计。
      · phases_done = phase_history 中 status=completed 的条数。
      · tier = green(`phases_done<=2` 且 ratio<0.6) / yellow(`<=4` 且 <0.85) / red(其余)。
    """
    rounds = []
    for side in ('codebuddy', 'claude'):
        p = ROOT / ('.' + side) / 'skills' / 'iteration-workflow' / 'runtime' / 'metrics' / 'iterations.csv'
        if not p.is_file():
            continue
        try:
            rows = read_text(p).lstrip('\ufeff').splitlines()
            hdr = [c.strip() for c in rows[0].split(',')]
            if 'rounds' not in hdr:
                break
            idx = hdr.index('rounds')
            for ln in rows[1:]:
                cells = ln.split(',')
                if len(cells) <= idx:
                    continue
                try:
                    v = int(float(cells[idx] or 0))
                except ValueError:
                    continue
                if v > 0:
                    rounds.append(v)
        except Exception:                                     # noqa: BLE001
            rounds = []
        break
    rounds_ref = None
    if len(rounds) >= 5:
        sample = sorted(rounds)[-10:]

        def _pct(vals, q):
            return vals[int(round((len(vals) - 1) * q))]

        rounds_ref = {'p50': _pct(sample, 0.5), 'p90': _pct(sample, 0.9)}
    try:
        table = parse_phase_step_table() or {}
    except Exception:                                         # noqa: BLE001
        table = {}
    ids = set((table.get(phase) or {}).keys())
    done_set = ('completed', 'not_applicable', 'skipped')
    if ids:
        tot = len(ids)
        done = len([x for x in steps if x['id'] in ids and x['status'] in done_set])
    else:
        tot = len(steps)
        done = len([x for x in steps if x['status'] in done_set])
    ratio = (done / float(tot)) if tot else 0.0
    phases_done = 0
    kind, s, e, _items = list_span(lines, 'phase_history')
    if kind == 'block':
        for j in range(s + 1, e):
            if re.search(r'^\s+status:\s*"?completed"?\s*$', lines[j]):
                phases_done += 1
    if phases_done <= 2 and ratio < 0.6:
        tier = 'green'
    elif phases_done <= 4 and ratio < 0.85:
        tier = 'yellow'
    else:
        tier = 'red'
    hint = {
        'green': '正常推进（无需落盘）',
        'yellow': '先写接力卡 runtime/<迭代ID>.loop-checkpoint.md，再继续',
        'red': '停止新增读取：只做落盘与交接（接力卡 8 项）',
    }[tier]
    if rounds_ref is None:
        hint += '（历史样本不足，rounds_ref=null）'
    return {'rounds_ref': rounds_ref, 'steps_done': done, 'steps_total': tot,
            'phases_done': phases_done, 'tier': tier, 'hint': hint}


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
        'waterline': _waterline(lines, steps, phase),
    }
    if as_json:
        say(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    say('迭代 %s ｜ STATUS=%s ｜ PHASE=%s(%s)' % (iid, status or '?', phase or '?', pstat or '?'))
    say('下一步：' + nxt)
    w = out.get('waterline') or {}
    rr = w.get('rounds_ref')
    rr_s = ('p50=%d/p90=%d' % (rr['p50'], rr['p90'])) if rr else 'n/a'
    say('WATER  %s  steps %d/%d  phases %d  rounds_ref %s'
        % (w.get('tier', '?'), w.get('steps_done', 0), w.get('steps_total', 0),
           w.get('phases_done', 0), rr_s))
    if w.get('hint'):
        say('水位建议：' + w['hint'])
    if blockers:
        say('阻塞中：' + ','.join(blockers))
    if events:
        say('最近事件：')
        for ev in events[-3:]:
            say('  · %s %s %s' % (ev.get('at', ''), ev.get('event', ''), ev.get('detail', '')))
    say('（只读：未加锁 / 未备份 / 未写 state 与 ACTIVE）')
    return 0


# ---------------- ★ M1 pilot（2026-12-02）：resume --assert / --pack（只读 fast）

def _resolve_node_spec_dir():
    """Test/drill override: honored only with STATE_APPLY_ROOT or GATE_TEST_SANDBOX=1."""
    override = os.environ.get('STATE_APPLY_NODE_SPEC_DIR')
    if override and (os.environ.get('STATE_APPLY_ROOT') or os.environ.get('GATE_TEST_SANDBOX') == '1'):
        return pathlib.Path(override)
    return SELF.parents[1] / 'engine' / 'flow' / 'node-spec'


NODE_SPEC_DIR = _resolve_node_spec_dir()
NODE_SPEC_RE = re.compile(r'^(0[1-7])/([A-Za-z0-9][A-Za-z0-9._-]*)$')
FAST_CMD_SCRIPTS = (
    'doc_lint.py', 'validate-state.py', 'validate-artifacts.py',
    'check-03-page-tables.py', 'check-05-render-list.py', 'check-s1-anchors.py',
    # Gate 2（2026-12-08）：后端 .cs 是否全部登记进 .csproj（复用 cmd_zero 白名单机制）
    'check-csproj-include.py',
    # Gate 3（2026-12-08）：证据 JSON 取值断言（#100 两段式 / 写库回滚证据）
    'check-evidence.py',
    # M2b 批次 4（2026-12-12 · B-1）：任务清单 ADDED 路径落地断言（防 team-code manifest 假绿）
    'check-added-files.py',
)
RESUME_FLAGS = ('--json', '--assert', '--pack', '--slow', '--max-lines', '--ref')


def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def node_spec_hash(spec):
    return hashlib.sha256(canonical_json(spec).encode('utf-8')).hexdigest()[:8]


def engine_root():
    return SELF.parents[1]


def _load_node_spec(ref):
    m = NODE_SPEC_RE.match(ref or '')
    if not m:
        return None, '非法 node_spec_ref: %r（期望 <phase>/<step-id>）' % ref
    p = NODE_SPEC_DIR / m.group(1) / (m.group(2) + '.yaml')
    if not p.is_file():
        return None, '定义文件不存在: ' + str(p)
    try:
        import yaml
    except ImportError:
        return None, 'PyYAML 不可用，无法解析: ' + str(p)
    try:
        spec = yaml.safe_load(read_text(p).lstrip('\ufeff')) or {}
    except Exception as exc:
        return None, '定义解析失败: %s (%s)' % (p, exc)
    if not isinstance(spec, dict):
        return None, '定义不是映射: ' + str(p)
    if str(spec.get('step_id') or '') != m.group(2):
        return None, 'step_id 与文件名不一致: %s != %s' % (spec.get('step_id'), m.group(2))
    return spec, ''


def _expand_path(value, spec, iid, phase):
    s = str(value or '')
    eng = str(engine_root()).replace('\\', '/')
    s = s.replace('{iteration_id}', iid).replace('{phase}', phase).replace('{engine}', eng)
    artifact = str(spec.get('artifact') or '')
    artifact = artifact.replace('{iteration_id}', iid).replace('{phase}', phase).replace('{engine}', eng)
    s = s.replace('{artifact}', artifact)
    return s


def _resolve_path(value):
    p = pathlib.Path(value)
    if not p.is_absolute():
        p = ROOT / p
    return p


def _rel_for_hash(value):
    p = pathlib.Path(value).resolve()
    try:
        return p.relative_to(ROOT.resolve()).as_posix()
    except Exception:
        pass
    try:
        return '{engine}/' + p.relative_to(engine_root().resolve()).as_posix()
    except Exception:
        return p.as_posix()


def _uses_artifact(args):
    return any('{artifact}' in str(v) for v in (args or {}).values())


def _read_state_view(spath):
    text = read_text(spath).replace('\r\n', '\n')
    lines = text.split('\n')
    status = get_scalar(text, 'iteration_status', '')
    phase = get_scalar(text, 'current_phase', '')
    pstat = get_scalar(text, 'phase_status', '')
    steps = parse_steps(lines)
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
    return {'status': status, 'phase': phase, 'phase_status': pstat,
            'steps': steps, 'blockers': blockers, 'events': events}


def _select_step(view, explicit_ref):
    steps = view['steps']
    if explicit_ref:
        rid = explicit_ref.split('/')[-1]
        for x in steps:
            if x.get('node_spec_ref') == explicit_ref or x.get('id') == rid:
                return x
        return {'id': rid, 'name': '', 'status': 'pending', 'mandatory': '',
                'node_spec_ref': explicit_ref, 'node_spec_hash': ''}
    if view.get('status') == 'completed':
        return None
    running = [x for x in steps if x.get('status') == 'in_progress']
    must = [x for x in steps if x.get('status') == 'pending' and x.get('mandatory') == 'true']
    opt = [x for x in steps if x.get('status') == 'pending' and x.get('mandatory') != 'true']
    return (running or must or opt or [None])[0]


def _node_view(ref, pinned_hash, explicit):
    spec, why = _load_node_spec(ref)
    if spec is None:
        return {'ref': ref, 'hash': '', 'status': 'missing', 'version': None,
                'definition_source': 'none', 'error': why}, None
    cur = node_spec_hash(spec)
    if pinned_hash and pinned_hash != cur:
        status, source = 'stale', 'current'
    elif pinned_hash:
        status, source = 'configured', 'pinned'
    elif explicit:
        status, source = 'configured', 'current'
    else:
        status, source = 'stale', 'current'
    out = {'ref': ref, 'hash': cur, 'status': status,
           'version': spec.get('version'), 'definition_source': source}
    if status == 'stale':
        out['pinned_hash'] = pinned_hash or ''
        out['current_hash'] = cur
    if status == 'configured' and pinned_hash:
        out['pinned_hash'] = pinned_hash
    return out, spec


def _heading_found(lines, needle):
    needle = str(needle or '').strip()
    if not needle:
        return True
    bare = needle.lstrip('#').strip()
    for ln in lines:
        s = ln.strip()
        if s.startswith(needle):
            return True
        # ★ 2026-12-13：`AC-1` 这类判据实际写在标题里（`### AC-1 …`），
        #   原来只认「行首逐字」⇒ 合法报告被判 0/1（05/step-4-output 实跑）。
        m = re.match(r'^#{1,6}\s+(.*)$', s)
        if m and (m.group(1).strip().startswith(bare) or bare.startswith(m.group(1).strip())):
            return True
    return False


def _check_file_exists(args, spec, iid, phase):
    value = str((args or {}).get('path') or '')
    if not value:
        return None, 'skipped: path 缺省'
    if '{artifact}' in value and not str(spec.get('artifact') or ''):
        return None, 'skipped: {artifact} 缺省'
    p = _resolve_path(_expand_path(value, spec, iid, phase))
    if not p.is_file():
        return False, '不存在: ' + str(p)
    try:
        size = p.stat().st_size
    except OSError as exc:
        return None, 'skipped: 不可读 (%s)' % exc
    if size <= 0:
        return False, '空文件: ' + str(p)
    return True, 'size=%d' % size


def _check_has_headings(args, spec, iid, phase):
    value = str((args or {}).get('path') or '')
    if not value:
        return None, 'skipped: path 缺省'
    if '{artifact}' in value and not str(spec.get('artifact') or ''):
        return None, 'skipped: {artifact} 缺省'
    p = _resolve_path(_expand_path(value, spec, iid, phase))
    if not p.is_file():
        return None, 'skipped: 文件不存在: ' + str(p)
    try:
        lines = read_text(p).splitlines()
    except Exception as exc:
        return None, 'skipped: 不可读 (%s)' % exc
    headings = (args or {}).get('headings') or []
    if isinstance(headings, str):
        headings = [headings]
    mode = str((args or {}).get('mode') or 'all').lower()
    found = [h for h in headings if _heading_found(lines, h)]
    missing = [h for h in headings if h not in found]
    ok = bool(found) if mode == 'any' else not missing
    ev = '命中 %d/%d' % (len(found), len(headings))
    if missing:
        ev += ' | 缺失: ' + ', '.join(str(x) for x in missing)
    return ok, ev


def _check_cmd_zero(args, spec, iid, phase):
    cmd = str((args or {}).get('cmd') or '')
    if not cmd:
        return None, 'skipped: cmd 缺省'
    expanded = _expand_path(cmd, spec, iid, phase)
    try:
        argv = shlex.split(expanded, posix=False)
    except Exception as exc:
        return None, 'skipped: 命令解析失败 (%s)' % exc
    argv = [x.strip('"') for x in argv]
    if not argv:
        return None, 'skipped: 空命令'
    if os.path.basename(argv[0]).lower() not in ('python', 'python.exe', 'python3', 'python3.exe'):
        return None, 'skipped: 非白名单命令'
    if len(argv) < 2:
        return None, 'skipped: 白名单命令缺少脚本路径'
    script = pathlib.Path(argv[1])
    if not script.is_absolute():
        script = _resolve_path(script)
    try:
        script.resolve().relative_to((engine_root() / 'scripts').resolve())
    except Exception:
        return None, 'skipped: 脚本不在 engine/scripts'
    if script.name not in FAST_CMD_SCRIPTS:
        return None, 'skipped: 非白名单命令'
    try:
        timeout = int((args or {}).get('timeout_s') or 60)
    except Exception:
        timeout = 60
    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    # ★ 2026-12-13：原来把非选项参数一律改写成绝对路径，导致 doc_lint 无法按
    #   `docs/iterations/<iid>/04-*.md` 前缀识别文档类型 ⇒ 降级套通用规则 D8
    #   （要求「## 结论摘要」），对合法报告误报 ERROR。保持原样 + cwd=项目根。
    cmd_args = list(argv[2:])
    try:
        # ★ 2026-12-13：fast cmd_zero 原来用 cwd=engine_root()（skill 根），
        #   doc_lint 因此读不到项目 manifest（iterations-dir/module 判定降级）
        #   ⇒ 对合法报告误报 D8「缺 ## 结论摘要」。断言应在**项目根**执行。
        workdir = ROOT if ROOT.is_dir() else engine_root()
        proc = subprocess.run([sys.executable, str(script)] + cmd_args, cwd=str(workdir),
                              capture_output=True, text=True, encoding='utf-8',
                              errors='replace', timeout=timeout, env=env)
    except Exception as exc:
        return False, '执行失败: %s' % exc
    tail = (proc.stdout or '') + (proc.stderr or '')
    tail = '\n'.join([x for x in tail.splitlines() if x.strip()][-5:])
    return proc.returncode == 0, 'rc=%d | %s' % (proc.returncode, tail)


SLOW_CMD_PREFIX = ('npm', 'npm.cmd', 'powershell', 'powershell.exe', 'pwsh', 'pwsh.exe',
                   'dotnet', 'dotnet.exe', 'msbuild', 'msbuild.exe',
                   'python', 'python.exe')


def _check_cmd_exit(args, spec, iid, phase):
    """slow 层：执行构建/宿主类命令并要求 rc=0（首 token 限白名单，防 YAML 任意执行）。"""
    cmd = str((args or {}).get('cmd') or '')
    if not cmd:
        return None, 'skipped: cmd 缺省'
    expanded = _expand_path(cmd, spec, iid, phase)
    try:
        argv = shlex.split(expanded, posix=False)
    except Exception as exc:
        return None, 'skipped: 命令解析失败 (%s)' % exc
    argv = [x.strip('"') for x in argv]
    if not argv:
        return None, 'skipped: 空命令'
    head = os.path.basename(argv[0]).lower()
    if head not in SLOW_CMD_PREFIX:
        return None, 'skipped: 非 slow 白名单命令（%s）' % head
    cwd_arg = str((args or {}).get('cwd') or '')
    workdir = _resolve_path(_expand_path(cwd_arg, spec, iid, phase)) if cwd_arg else ROOT
    if not workdir.is_dir():
        return False, '工作目录不存在: ' + str(workdir)
    exe = shutil.which(argv[0]) or argv[0]
    run_argv = [exe] + argv[1:]
    if os.name == 'nt' and exe.lower().endswith(('.cmd', '.bat')):
        run_argv = [os.environ.get('COMSPEC', 'cmd.exe'), '/c', exe] + argv[1:]
    try:
        timeout = int((args or {}).get('timeout_s') or 300)
    except Exception:
        timeout = 300
    try:
        proc = subprocess.run(run_argv, cwd=str(workdir), capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=timeout)
    except Exception as exc:
        return False, '执行失败: %s' % exc
    raw = (proc.stdout or '') + (proc.stderr or '')
    tail = '\n'.join([x for x in raw.splitlines() if x.strip()][-5:])
    return proc.returncode == 0, 'rc=%d | %s' % (proc.returncode, tail)


def _check_judge_json(args, spec, iid, phase):
    """slow 层：软断言 —— 校验独立 judge 的 JSON 结论（verdict/critical）。"""
    value = str((args or {}).get('path') or '')
    if not value:
        return None, 'skipped: path 缺省'
    p = _resolve_path(_expand_path(value, spec, iid, phase))
    if not p.is_file():
        return None, 'skipped: judge 输出不存在: ' + str(p)
    try:
        data = json.loads(read_text(p).lstrip('\ufeff'))
    except Exception as exc:
        return False, 'judge 输出非法 JSON: %s' % exc
    if not isinstance(data, dict):
        return False, 'judge 输出不是对象'
    verdict = str(data.get('verdict') or '').lower()
    if verdict not in ('pass', 'fail'):
        return False, 'verdict 非法: %r' % data.get('verdict')
    critical = bool(data.get('critical'))
    reason = str(data.get('reason') or '')[:120]
    if verdict == 'fail' and critical:
        return False, 'critical fail: ' + reason
    if verdict == 'fail':
        return True, 'non-critical fail（登记不阻断）: ' + reason
    return True, 'pass'


def _check_yaml_field(args, spec, iid, phase):
    value = str((args or {}).get('path') or '')
    key = str((args or {}).get('key') or '')
    if not value or not key:
        return None, 'skipped: path/key 缺省'
    p = _resolve_path(_expand_path(value, spec, iid, phase))
    if not p.is_file():
        return None, 'skipped: 文件不存在: ' + str(p)
    try:
        import yaml
        data = yaml.safe_load(read_text(p).lstrip('\ufeff')) or {}
    except Exception as exc:
        return None, 'skipped: YAML 不可读 (%s)' % exc
    cur = data
    for part in key.split('.'):
        if not isinstance(cur, dict) or part not in cur:
            return False, '缺少字段: ' + key
        cur = cur[part]
    if 'equals' in (args or {}):
        want = args.get('equals')
        return str(cur) == str(want), '%s=%s (期望 %s)' % (key, cur, want)
    return True, '%s=%s' % (key, cur)


def _check_json_has(args, spec, iid, phase):
    value = str((args or {}).get('path') or '')
    pointer = str((args or {}).get('pointer') or '')
    if not value or not pointer:
        return None, 'skipped: path/pointer 缺省'
    p = _resolve_path(_expand_path(value, spec, iid, phase))
    if not p.is_file():
        return None, 'skipped: 文件不存在: ' + str(p)
    try:
        data = json.loads(read_text(p).lstrip('\ufeff'))
    except Exception as exc:
        return None, 'skipped: JSON 不可读 (%s)' % exc
    cur = data
    parts = [x.replace('~1', '/').replace('~0', '~') for x in pointer.strip('/').split('/') if x]
    for part in parts:
        if isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except Exception:
                return False, '指针不存在: ' + pointer
        elif isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return False, '指针不存在: ' + pointer
    return True, 'pointer ok'


def _step_na_reason(step):
    """state 步骤的 N/A 理由（`reason` 优先，回落 `skip_reason`）。"""
    if not isinstance(step, dict):
        return ''
    return str(step.get('reason') or step.get('skip_reason') or '').strip()


def _evaluate_criteria(spec, iid, phase, tiers, step=None):
    """求值 node-spec 的 exit_criteria。

    ★ M2b 批次 1（#105）：`step.status == 'not_applicable'` ⇒ 全部判据记
      `not_applicable` + `n/a(<reason>)`，**不执行任何检查器**。
      根因：N/A 节点（如零前端改动的 `05/step-0-frontend-build`）的 slow `cmd_exit`
      曾真跑 `npm run build` 并写 `dist/`（越界执行 + 副作用）。
    """
    artifact = _expand_path(spec.get('artifact'), spec, iid, phase) if spec.get('artifact') else ''
    na_reason = _step_na_reason(step)
    is_na = isinstance(step, dict) and str(step.get('status') or '') == 'not_applicable'
    checks = {
        'file_exists': _check_file_exists,
        'has_headings': _check_has_headings,
        'cmd_zero': _check_cmd_zero,
        'cmd_exit': _check_cmd_exit,
        'judge_json': _check_judge_json,
        'yaml_field': _check_yaml_field,
        'json_has': _check_json_has,
    }
    out = []
    for c in (spec.get('exit_criteria') or []):
        if not isinstance(c, dict):
            continue
        cid = str(c.get('id') or '')
        desc = str(c.get('desc') or '')
        check = str(c.get('check') or '')
        tier = str(c.get('tier') or ('slow' if check in ('cmd_zero', 'cmd_exit', 'judge_json') else 'fast')).lower()
        args = c.get('args') or {}
        item = {'id': cid, 'desc': desc, 'check': check, 'tier': tier, 'blocking': False}
        if is_na:
            item['result'] = 'not_applicable'
            item['evidence'] = 'n/a(%s)' % (na_reason or 'state=not_applicable 但理由缺失')
            out.append(item)
            continue
        if tier not in tiers:
            item['result'] = 'not_run'
            item['evidence'] = '需 --slow 未启用' if tier == 'slow' else '本层未启用'
            out.append(item)
            continue
        if _uses_artifact(args) and not artifact:
            item['result'] = 'skipped'
            item['evidence'] = 'skipped: {artifact} 缺省'
            out.append(item)
            continue
        fn = checks.get(check)
        if fn is None:
            item['result'] = 'skipped'
            item['evidence'] = 'skipped: 未知检查器 ' + check
            out.append(item)
            continue
        ok, ev = fn(args, spec, iid, phase)
        item['evidence'] = ev
        if ok is None:
            item['result'] = 'skipped'
        else:
            item['result'] = 'pass' if ok else 'fail'
        out.append(item)
    return out, artifact


def _criteria_summary(items):
    s = {'total': len(items), 'pass': 0, 'fail': 0, 'skipped': 0, 'not_run': 0,
         'not_applicable': 0}
    for x in items:
        r = x.get('result')
        if r in s:
            s[r] += 1
    return s


def _sha256_path(p):
    h = hashlib.sha256()
    with open(str(p), 'rb') as fh:
        for chunk in iter(lambda: fh.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def _control_plane_paths(rt_dir, iid):
    paths = [rt_dir / (iid + '.state.yaml'), rt_dir / 'ACTIVE',
             rt_dir / 'gate-audit.log', rt_dir / 'state-apply.log',
             rt_dir / 'write-claims.jsonl']
    snap_dir = rt_dir / 'snapshots'
    if snap_dir.is_dir():
        paths.extend(sorted(p for p in snap_dir.rglob('*') if p.is_file()))
    paths.extend(sorted(rt_dir.glob('*.lock')))
    return paths


def _control_plane_snapshot(rt_dir, iid):
    snap = {}
    for p in _control_plane_paths(rt_dir, iid):
        try:
            snap[str(p)] = _sha256_path(p) if p.is_file() else 'dir'
        except OSError as exc:
            snap[str(p)] = 'ERR:%s' % exc
    return snap


def _control_plane_diff(before, after):
    violations = []
    for k in sorted(set(before) | set(after)):
        if before.get(k) != after.get(k):
            violations.append({'path': k,
                               'change': 'added' if k not in before
                               else 'removed' if k not in after else 'modified'})
    return {'scanned': True, 'scope': 'control-plane', 'violations': violations}

def _assert_payload(view, iid, ref='', tiers=None):
    tiers = list(tiers or ['fast'])
    explicit = bool(ref)
    step = _select_step(view, ref)
    base = {'iteration_id': iid, 'iteration_status': view['status'],
            'current_phase': view['phase'], 'assert_scope': 'R-control',
            'assert_tiers': tiers, 'blockers': view['blockers'],
            'recent_events': view['events'][-3:]}
    if step is None:
        base['next'] = None
        base['reason'] = ('迭代已结案：nothing-to-do' if view.get('status') == 'completed'
                          else '无可执行步骤')
        return base
    target_ref = ref or str(step.get('node_spec_ref') or '')
    step_state = {'step_status': str(step.get('status') or ''),
                  'na_reason': _step_na_reason(step)}
    if not target_ref:
        node = {'ref': '', 'hash': '', 'status': 'unconfigured', 'version': None,
                'definition_source': 'none'}
        base['next'] = {'step_id': step.get('id', ''), 'name': step.get('name', ''),
                        'mandatory': step.get('mandatory') == 'true',
                        'node_spec': node,
                        'criteria_summary': {'total': 0, 'pass': 0, 'fail': 0,
                                             'skipped': 0, 'not_run': 0,
                                             'not_applicable': 0},
                        'write_guard': {'violations': [], 'scanned': False},
                        'exit_criteria': []}
        base['next'].update(step_state)
        return base
    pinned = str(step.get('node_spec_hash') or '')
    node, spec = _node_view(target_ref, pinned, explicit)
    items = []
    if spec is not None:
        items, _artifact = _evaluate_criteria(spec, iid, target_ref.split('/', 1)[0], tiers,
                                              step=step)
    base['next'] = {'step_id': step.get('id', ''),
                    'name': step.get('name', ''),
                    'mandatory': step.get('mandatory') == 'true',
                    'node_spec': node,
                    'criteria_summary': _criteria_summary(items),
                    'write_guard': {'violations': [], 'scanned': False},
                    'exit_criteria': items}
    base['next'].update(step_state)
    return base


def _render_assert_human(out):
    say('ITERATION  %s' % out.get('iteration_id', ''))
    say('STATUS     %s   PHASE %s' % (out.get('iteration_status') or '?',
                                      out.get('current_phase') or '?'))
    say('SCOPE      R-control (%s)' % '+'.join(out.get('assert_tiers') or ['fast']))
    nxt = out.get('next')
    if not nxt:
        say('NEXT       -   %s' % out.get('reason', '无可执行步骤'))
        return
    must = '（必须）' if nxt.get('mandatory') else ''
    say('NEXT       %s  %s%s' % (nxt.get('step_id', ''), nxt.get('name', ''), must))
    ns = nxt.get('node_spec') or {}
    status = ns.get('status', 'unconfigured')
    if status == 'unconfigured':
        say('           NODE_SPEC - · unconfigured（state 无 node_spec_ref）')
        say('CRITERIA   未配置（不计入判据覆盖率）')
    elif status == 'missing':
        say('           NODE_SPEC %s · missing：%s' % (ns.get('ref', ''), ns.get('error', '')))
        say('CRITERIA   未求值（定义缺失）')
    else:
        extra = ''
        if status == 'stale':
            extra = ' · pinned %s → current %s' % (ns.get('pinned_hash', ''),
                                                   ns.get('current_hash', ''))
        say('           NODE_SPEC %s v%s · %s · hash %s%s' % (
            ns.get('ref', ''), ns.get('version', '?'), status, ns.get('hash', ''), extra))
        cs = nxt.get('criteria_summary') or {}
        say('CRITERIA   本 node %d 条 · 过 %d · 未过 %d · 跳过 %d · 未运行 %d · N/A %d' % (
            cs.get('total', 0), cs.get('pass', 0), cs.get('fail', 0),
            cs.get('skipped', 0), cs.get('not_run', 0), cs.get('not_applicable', 0)))
        if nxt.get('step_status') == 'not_applicable':
            say('STEP_STATE not_applicable · 跳过全部判据（slow 不执行）· reason=%s' % (
                nxt.get('na_reason') or '（缺失）'))
        for c in nxt.get('exit_criteria') or []:
            mark = {'pass': '✅', 'fail': '❌', 'skipped': '⚠', 'not_run': '·',
                    'not_applicable': 'N/A'}.get(c.get('result'), '?')
            say('  %s %-12s %-16s %-5s %s' % (mark, c.get('id', ''), c.get('desc', ''),
                                              c.get('tier', ''), c.get('evidence', '')))
    guard = out.get('write_guard') or {}
    viol = guard.get('violations') or []
    if viol:
        say('WRITE_GUARD 控制面变化 %d 项' % len(viol))
        for v in viol:
            say('            %s %s' % (v.get('change'), v.get('path')))
    else:
        say('WRITE_GUARD 控制面未变（%s）' % (guard.get('scope') or 'control-plane'))
    say('BLOCKERS   %d' % len(out.get('blockers') or []))
    evs = out.get('recent_events') or []
    say('EVENTS     最近 %d 条%s' % (len(evs), '（略）' if evs else ''))


def cmd_resume_assert(spath, iid, ref='', as_json=False, slow=False):
    view = _read_state_view(spath)
    rt_dir = pathlib.Path(spath).parent
    before = _control_plane_snapshot(rt_dir, iid)
    tiers = ['fast', 'slow'] if slow else ['fast']
    out = _assert_payload(view, iid, ref, tiers=tiers)
    after = _control_plane_snapshot(rt_dir, iid)
    guard = _control_plane_diff(before, after)
    out['write_guard'] = guard
    if isinstance(out.get('next'), dict):
        out['next']['write_guard'] = guard
    if as_json:
        payload = {'ok': True}
        payload.update(out)
        say(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        _render_assert_human(out)
    return 0


def _template_path(phase):
    d = engine_root() / 'engine' / 'templates'
    cands = sorted(d.glob('phase-%s-*.md' % phase))
    if not cands:
        return None
    full = [p for p in cands if not p.name.endswith('-lite.md')]
    return full[0] if full else cands[0]


def _extract_segment(path, anchor, max_lines):
    p = _resolve_path(path)
    seg = {'path': str(p), 'anchor': anchor, 'start': None, 'end': None,
           'rel': _rel_for_hash(p), 'lines': [], 'truncated': False, 'missing': False}
    if not p.is_file():
        seg['missing'] = True
        seg['reason'] = '文件不存在'
        return seg
    try:
        lines = read_text(p).splitlines()
    except Exception as exc:
        seg['missing'] = True
        seg['reason'] = '不可读: %s' % exc
        return seg
    if anchor:
        start = None
        for i, ln in enumerate(lines):
            if ln.lstrip().startswith('#') and str(anchor) in ln:
                start = i
                break
        if start is None:
            for i, ln in enumerate(lines):
                if str(anchor) in ln:
                    start = i
                    break
        if start is None:
            seg['missing'] = True
            seg['reason'] = '锚点未命中: %s' % anchor
            return seg
        level = len(lines[start]) - len(lines[start].lstrip('#'))
        end = start + 1
        while end < len(lines):
            ln = lines[end]
            if ln.startswith('#'):
                lv = len(ln) - len(ln.lstrip('#'))
                if lv <= level:
                    break
            end += 1
    else:
        start, end = 0, len(lines)
    selected = lines[start:end]
    if max_lines is not None and max_lines >= 0 and len(selected) > max_lines:
        selected = selected[:max_lines]
        seg['truncated'] = True
    seg['start'] = start + 1 if lines else None
    seg['end'] = start + len(selected) if selected else None
    seg['lines'] = selected
    return seg


def _find_precedent(iid, artifact_rel):
    base = ROOT / 'docs' / 'iterations'
    if not base.is_dir():
        return None
    parts = pathlib.PurePosixPath(str(artifact_rel).replace('\\', '/')).parts
    if 'iterations' not in parts:
        return None
    idx = parts.index('iterations')
    if idx + 2 >= len(parts):
        return None
    suffix = pathlib.Path(*parts[idx + 2:])
    for d in sorted([x for x in base.iterdir() if x.is_dir() and x.name != iid], reverse=True):
        p = d / suffix
        if p.is_file():
            return p
    return None


def _pack_payload(view, iid, ref='', max_lines=500):
    explicit = bool(ref)
    step = _select_step(view, ref)
    if step is None:
        return {'ok': False, 'iteration_id': iid,
                'reason': ('迭代已结案：nothing-to-do' if view.get('status') == 'completed'
                           else '无可执行步骤')}
    target_ref = ref or str(step.get('node_spec_ref') or '')
    if not target_ref:
        return {'ok': False, 'iteration_id': iid, 'step_id': step.get('id', ''),
                'reason': 'state 无 node_spec_ref（unconfigured）'}
    pinned = str(step.get('node_spec_hash') or '')
    node, spec = _node_view(target_ref, pinned, explicit)
    if spec is None:
        return {'ok': False, 'iteration_id': iid, 'step_id': step.get('id', ''),
                'node_spec': node, 'reason': 'node-spec 不可用: ' + str(node.get('error', ''))}
    phase = target_ref.split('/', 1)[0]
    artifact = _expand_path(spec.get('artifact'), spec, iid, phase) if spec.get('artifact') else ''
    task = str(step.get('name') or spec.get('step_id') or '')
    if artifact:
        task += '（产物：%s）' % artifact
    criteria = [str(c.get('id')) for c in (spec.get('exit_criteria') or []) if isinstance(c, dict)]
    tpl = _template_path(phase)
    inputs = []
    for pi in (spec.get('pack_inputs') or []):
        if not isinstance(pi, dict):
            continue
        path = _expand_path(pi.get('path'), spec, iid, phase)
        seg = _extract_segment(path, pi.get('anchor'), pi.get('max_lines'))
        seg['max_lines'] = pi.get('max_lines')
        inputs.append(seg)
    precedent = None
    if artifact:
        pp = _find_precedent(iid, artifact)
        if pp is not None:
            precedent = _extract_segment(str(pp), '结论摘要', 3)
    template_text = []
    template_exists = False
    if tpl is not None and tpl.is_file():
        try:
            template_text = read_text(tpl).splitlines()
            template_exists = True
        except Exception:
            template_text = []
    allocated = 0

    def take(lines, limit=None):
        nonlocal allocated
        remain = max(0, max_lines - allocated)
        if limit is not None:
            remain = min(remain, max(0, limit))
        if remain <= 0 and lines:
            return [], True
        return lines[:remain], len(lines) > remain

    prec_lines = (precedent.get('lines') if precedent else []) or []
    prec_reserve = min(3, len(prec_lines))
    avail = max(0, max_lines - 2 - prec_reserve)
    input_want = 0
    for seg in inputs:
        n = len(seg.get('lines') or [])
        cap = seg.get('max_lines')
        input_want += n if cap is None else min(n, cap)
    tpl_want = len(template_text)
    tight = (input_want + tpl_want) > avail
    tpl_budget = max(0, avail - input_want) if tight else None

    t_task, trunc_task = take([task])
    allocated += len(t_task)
    t_crit, trunc_crit = take([' / '.join(criteria)])
    allocated += len(t_crit)
    t_tpl, trunc_tpl = take(template_text, tpl_budget)
    allocated += len(t_tpl)
    input_out = []
    for seg in inputs:
        lines = seg.get('lines') or []
        t, trunc = take(lines, seg.get('max_lines'))
        allocated += len(t)
        starved = bool(lines) and not t
        reason = seg.get('reason', '')
        if starved and not reason:
            reason = '预算不足(max_lines=%d)' % max_lines
        input_out.append({'path': seg.get('rel'), 'abs_path': seg.get('path'),
                          'anchor': seg.get('anchor'),
                          'start': seg.get('start'), 'end': seg.get('end'),
                          'text': t, 'missing': seg.get('missing'),
                          'reason': reason, 'starved': starved,
                          'truncated': bool(seg.get('truncated') or trunc)})
    t_prec, trunc_prec = take(prec_lines, 3)
    allocated += len(t_prec)
    segments = [
        {'kind': 'node_spec', 'ref': node.get('ref'), 'hash': node.get('hash')},
        {'kind': 'task', 'text': t_task},
        {'kind': 'criteria', 'ids': criteria},
        {'kind': 'template', 'path': _rel_for_hash(tpl) if tpl else '', 'text': t_tpl},
        {'kind': 'input', 'items': [{'path': x.get('rel'), 'anchor': x.get('anchor'),
                                     'text': x.get('text'), 'missing': x.get('missing'),
                                     'truncated': x.get('truncated')} for x in input_out]},
        {'kind': 'precedent', 'path': precedent.get('rel') if precedent else '',
         'text': t_prec},
        {'kind': 'budget', 'max_lines': max_lines},
    ]
    pack_hash = hashlib.sha256(canonical_json(segments).encode('utf-8')).hexdigest()[:8]
    return {
        'ok': True, 'iteration_id': iid, 'phase': phase,
        'step_id': step.get('id', ''), 'step_name': step.get('name', ''),
        'mandatory': step.get('mandatory') == 'true',
        'node_spec': node, 'pack_hash': pack_hash, 'task': task,
        'criteria': criteria,
        'template': {'path': _rel_for_hash(tpl) if tpl else '',
                     'abs_path': str(tpl) if tpl else '',
                     'exists': template_exists},
        'inputs': input_out,
        'precedent': {'path': precedent.get('rel') if precedent else '',
                      'abs_path': str(precedent.get('path')) if precedent else '',
                      'text': t_prec, 'truncated': bool(trunc_prec)},
        'deny': ['全文读取', '跨阶段预读（context-discipline）'],
        'budget': {'allocated': allocated, 'max_lines': max_lines},
        'segments': segments,
    }


def _render_pack_human(out):
    if not out.get('ok'):
        say('PACK -   %s' % out.get('reason', '不可用'))
        return
    ns = out.get('node_spec') or {}
    must = '（必须）' if out.get('mandatory') else ''
    say('PACK %s   %s   %s%s' % (out.get('pack_hash', ''), ns.get('ref', ''),
                                 out.get('step_name', ''), must))
    say('  TASK     %s' % out.get('task', ''))
    for i, seg in enumerate(out.get('inputs') or []):
        mark = '①' if i == 0 else ('②' if i == 1 else ('③' if i == 2 else '·'))
        loc = '[missing]' if seg.get('missing') else '[L%s-%s]' % (seg.get('start'), seg.get('end'))
        if seg.get('truncated'):
            loc += ' [truncated]'
        anchor = (' §' + seg['anchor']) if seg.get('anchor') else ''
        say('  INPUT    %s %s%s %s' % (mark, seg.get('path', ''), anchor, loc))
    tpl = out.get('template') or {}
    say('  TEMPLATE %s%s' % (tpl.get('path', ''), '' if tpl.get('exists') else ' [missing]'))
    say('  CRITERIA %s' % ' / '.join(out.get('criteria') or []))
    prec = out.get('precedent') or {}
    say('  PRECEDENT %s%s' % (prec.get('path') or '(无)',
                              '' if not prec.get('truncated') else ' [truncated]'))
    for ln in prec.get('text') or []:
        say('            ' + ln)
    say('  DENY     %s' % '、'.join(out.get('deny') or []))
    b = out.get('budget') or {}
    say('  BUDGET   已分配 %s / %s 行' % (b.get('allocated'), b.get('max_lines')))


def cmd_resume_pack(spath, iid, ref='', max_lines=500, as_json=False):
    view = _read_state_view(spath)
    out = _pack_payload(view, iid, ref, max_lines)
    if as_json:
        say(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        _render_pack_human(out)
    return 0


def _validate_resume_args(args):
    i = 0
    while i < len(args):
        a = args[i]
        if str(a).startswith('-'):
            if a not in RESUME_FLAGS:
                return '未知参数: ' + str(a)
            if a in ('--max-lines', '--ref'):
                if i + 1 >= len(args):
                    return a + ' 缺少值'
                i += 2
                continue
        i += 1
    return ''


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


# ---------------- ★ M2b 批次 1（#110）：append-steps 的 id/mandatory 校验
MANDATORY_HELPER = SELF.parent / 'validate-mandatory.py'
RUNTIME_SUFFIX_RE = re.compile(r'^(?P<base>.+)-\d{2}$')
# 03 六步定位漏斗子步骤（`step-1.1`~`step-1.6`）：validate-mandatory 视为「已知但非阶段步骤」
SUBSTEP_RE = re.compile(r'^step-[0-9]+\.[0-9]+$')
STEP_TABLE_RE = re.compile(
    r'^\|\s*(step-(?:[0-9]+x?(?:\.[0-9]+)?|fix(?:-[0-9]+)?)(?:-[a-z0-9][a-z0-9.]*)+)\s*\|')
PHASE_HEAD_RE = re.compile(r'^##\s*阶段[^：:]*[：:]\s*(0[1-7])')


def load_mandatory_helper():
    """按路径加载 validate-mandatory.py（文件名含连字符，无法按名字 import）。失败返回 None。"""
    if not MANDATORY_HELPER.exists():
        return None
    try:
        spec = importlib.util.spec_from_file_location('validate_mandatory', str(MANDATORY_HELPER))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception as exc:                                  # noqa: BLE001
        log('mandatory helper load failed: ' + repr(exc))
        return None


def parse_phase_step_table():
    """`engine/flow/phase-steps.md` → {phase: {step_id: mandatory_bool}}（强制列，仅作回落）。

    权威 mandatory 仍是 `complexity-scoring.md` §二（见 validate-mandatory.py 头注）；
    本表只负责「id 存在性」与「§二 未登记时的默认值」。
    """
    path = engine_root() / 'engine' / 'flow' / 'phase-steps.md'
    if not path.is_file():
        return {}
    out, phase = {}, ''
    for raw in read_text(path).splitlines():
        line = raw.strip()
        m = PHASE_HEAD_RE.match(line)
        if m:
            phase = m.group(1)
            out.setdefault(phase, {})
            continue
        if re.match(r'^##\s', line):
            phase = ''
            continue
        if not phase:
            continue
        m2 = STEP_TABLE_RE.match(line)
        if not m2:
            continue
        cells = [c.strip() for c in line.strip('|').split('|')]
        flag = cells[2] if len(cells) > 2 else ''
        out[phase][m2.group(1)] = '✅' in flag
    return out


def _validate_appended_steps(entries, phase, complexity):
    """落盘前校验 append-steps 的 id / mandatory（#110）。返回 (errors, notes)。"""
    helper = load_mandatory_helper()
    if helper is None:
        return ['append-steps 拒绝：validate-mandatory.py 不可用（无法校验 id/mandatory）'], []
    try:
        phase_tables = helper.parse_phase_steps(engine_root())
        mandatory_rows = helper.parse_mandatory_table(engine_root())
    except Exception as exc:                                  # noqa: BLE001
        return ['append-steps 拒绝：phase-steps/complexity-scoring 解析失败（%s）' % exc], []
    column_table = parse_phase_step_table()
    phase_ids = list(phase_tables.get(phase) or [])
    if not phase_ids:
        return ['append-steps 拒绝：phase-steps.md 缺少阶段 %s 的步骤表' % phase], []
    all_ids = set(mandatory_rows)
    for ids in phase_tables.values():
        all_ids.update(ids)
    try:
        comp = helper.norm_complexity(complexity)
    except Exception:                                          # noqa: BLE001
        comp = ''

    errors, notes = [], []

    def _base_of(sid):
        m = RUNTIME_SUFFIX_RE.match(sid)
        return m.group('base') if m else ''

    for sid, name, st, md, rs in entries:
        if SUBSTEP_RE.match(sid):
            notes.append('%s 为漏斗子步骤（step-N.N），跳过 id/mandatory 校验' % sid)
            continue
        base = sid if sid in phase_ids else _base_of(sid)
        if not base or base not in phase_ids:
            if sid in all_ids:
                other = [p for p, ids in phase_tables.items() if sid in ids]
                errors.append('step id 不属于当前阶段 %s：%s（属于阶段 %s；先 phase-advance 再 append）'
                              % (phase, sid, ','.join(other)))
            else:
                errors.append('未知 step id：%s（阶段 %s 的合法 id：%s）'
                              % (sid, phase, ', '.join(phase_ids)))
            continue
        want, source = None, ''
        row = mandatory_rows.get(base)
        if row and comp:
            value, is_na = row[comp]
            if is_na:
                notes.append('%s 在 §二 的 %s 档为 N/A，跳过 mandatory 校验' % (base, comp))
            else:
                want, source = value, 'complexity-scoring §二（%s）' % comp
        if want is None and base in (column_table.get(phase) or {}):
            want, source = column_table[phase][base], 'phase-steps.md 强制列'
        if want is None:
            notes.append('%s 未在 §二/强制列登记，按默认 true 处理' % base)
            continue
        if bool(md) != bool(want):
            errors.append('step %s 的 mandatory 应为 %s（依据 %s），实得 %s'
                          % (sid, 'true' if want else 'false', source, 'true' if md else 'false'))
    return errors, notes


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
        r = subprocess.run(['git', '-C', str(repo)] + list(args), capture_output=True,
                           text=True, encoding='utf-8', errors='replace', timeout=20)
    except Exception:
        return ''
    return (r.stdout or '').strip() if r.returncode == 0 else ''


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
        # 二进制批处理：blob 内容必须保留原始字节；路径入参显式 UTF-8。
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
    # ★ R-6（2026-12-08 · Gate 3）：只重锚 source.commit，不重算 files/sha（冻结面不动）。
    #   背景：engine_baseline 记 e3e5aa8，实际 Gate 2 改动在 54839ce/f749897/359a8a0；
    #   --force 会整块重冻（files 也变），无法只修 commit。重复 --reanchor 幂等（同 commit 零变化）。
    if old is not None and '--reanchor' in args:
        repo, commit, anchored = resolve_engine_repo(opt(args, '--repo', '') or old['source'].get('repo') or '', canon)
        if not commit:
            say('freeze-set --reanchor: 引擎版本解析失败（repo 不可达或非仓库）')
            return 2, ''
        if old['source'].get('commit') == commit:
            say('ALREADY ANCHORED commit=%s files=%d' % (commit, len(old['files'])))
            log('freeze-set ALREADY ANCHORED iter={} commit={}'.format(iid, commit))
            return 0, ''
        set_block(lines, ENGINE_KEY,
                  freeze_block(old['at'], old['phase'], repo, commit, anchored, old['files']),
                  anchor_after='last_session_summary')
        detail = ('engine_baseline reanchor: %s -> %s (files/shas unchanged, at=%s)'
                  % (old['source'].get('commit') or 'null', commit, old['at'] or '?'))
        say('BASELINE REANCHORED %s -> %s files=%d at=%s'
            % (old['source'].get('commit') or 'null', commit, len(old['files']), old['at'] or '?'))
        return 0, detail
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


def _lock_owner(lock):
    """读取 .lock/owner.json；缺失/损坏 → None（调用方按 TTL 兜底）。"""
    try:
        raw = (lock / 'owner.json').read_text(encoding='utf-8', errors='replace')
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _pid_alive(pid):
    """PID 是否仍存在；无法判定时按“存活”保守处理（避免误删活锁）。"""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    if os.name == 'nt':
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL('kernel32', use_last_error=True)
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k32.GetExitCodeProcess.restype = wintypes.BOOL
            k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            handle = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not handle:
                err = ctypes.get_last_error()
                # ERROR_INVALID_PARAMETER / ERROR_NOT_FOUND ⇒ 不存在；其余（如拒绝访问）按存活
                return err not in (87, 1168)
            try:
                code = wintypes.DWORD()
                if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return True
                return code.value == 259  # STILL_ACTIVE
            finally:
                k32.CloseHandle(handle)
        except Exception:
            return True
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _lock_holder_text(owner):
    if not owner:
        return 'pid=? host=? acquired_at=? command=?（owner.json 缺失或损坏）'
    return 'pid={} host={} acquired_at={} command={}'.format(
        owner.get('pid', '?'), owner.get('host', '?'),
        owner.get('acquired_at', '?'), owner.get('command', '?'))


def _lock_path_ok(lock, runtime_root, iid):
    """删除前校验：只允许 <runtime_root>/<iid>.lock，且不是重解析点。"""
    try:
        lock_abs = os.path.normcase(os.path.abspath(str(lock)))
        root_abs = os.path.normcase(os.path.abspath(str(runtime_root)))
        expected = os.path.normcase(os.path.abspath(str(pathlib.Path(runtime_root) / (iid + '.lock'))))
        if lock_abs != expected:
            return False
        if os.path.commonpath([lock_abs, root_abs]) != root_abs:
            return False
        if not lock.is_dir() or lock.is_symlink():
            return False
        if os.name == 'nt':
            attrs = getattr(lock.stat(), 'st_file_attributes', 0)
            if attrs & 0x400:  # FILE_ATTRIBUTE_REPARSE_POINT
                return False
        return True
    except Exception:
        return False


def _acquire_lock(lock, runtime_root, iid):
    """获取 state 写锁；成功 0，占用/失败 2。仅删除本 iteration 的 .lock 目录。"""
    owner = {
        'pid': os.getpid(),
        'host': socket.gethostname(),
        'acquired_at': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
        'command': ' '.join(sys.argv),
    }

    def _write_owner():
        try:
            (lock / 'owner.json').write_text(
                json.dumps(owner, ensure_ascii=False), encoding='utf-8')
        except Exception as exc:  # noqa: BLE001
            say('[WARN] 写锁 owner.json 失败：{}（锁仍有效，按 TTL 回收）'.format(exc))

    def _try_mkdir():
        try:
            lock.mkdir()
            return 'ok'
        except FileExistsError:
            return 'exists'
        except Exception as exc:  # noqa: BLE001
            return 'error:' + repr(exc)

    first = _try_mkdir()
    if first == 'ok':
        _write_owner()
        return 0
    if first != 'exists':
        say('🛑 无法创建 state 锁：{}'.format(first))
        say('  lock: {}'.format(lock))
        return 2

    existing = _lock_owner(lock)
    try:
        age = time.time() - lock.stat().st_mtime
    except Exception:
        age = None

    reclaim, why = False, ''
    if existing is not None:
        ehost = str(existing.get('host') or '').strip().lower()
        epid = existing.get('pid')
        same_host = ehost == socket.gethostname().strip().lower()
        if same_host and isinstance(epid, int) and not isinstance(epid, bool):
            if epid <= 0 or not _pid_alive(epid):
                reclaim, why = True, 'dead-pid'
    if not reclaim and age is not None and age > 60:
        reclaim, why = True, 'ttl'
    if reclaim:
        if not _lock_path_ok(lock, runtime_root, iid):
            say('🛑 state.yaml 被锁定（{}；锁路径校验失败，拒绝回收）'.format(
                _lock_holder_text(existing)))
            say('  lock: {}'.format(lock))
            return 2
        shutil.rmtree(lock, ignore_errors=True)
        if lock.exists():
            say('🛑 state.yaml 被锁定（{}；回收失败）'.format(_lock_holder_text(existing)))
            say('  lock: {}'.format(lock))
            return 2
        second = _try_mkdir()
        if second == 'ok':
            _write_owner()
            return 0
        say('🛑 state.yaml 被锁定（回收原因={}；重试一次仍失败：{}）'.format(
            why, _lock_holder_text(_lock_owner(lock))))
        say('  lock: {}'.format(lock))
        return 2

    say('🛑 state.yaml 被锁定（{}，{}s < 60s TTL）'.format(
        _lock_holder_text(existing), int(age) if age is not None else 0))
    say('  lock: {}'.format(lock))
    return 2


def cmd_activity_record(canon, iid, spath, args):
    """只追加 `metrics/activity.jsonl`：不建锁、不写 state/ACTIVE/events[]、不 bump version。"""
    data, err = _load_json_payload(args)
    if err:
        say('activity-record 拒绝：' + err)
        return 2
    kind = str(data.get('kind') or '').strip()
    if not kind:
        say('activity-record 拒绝：payload 缺 kind')
        return 2
    text = read_text(spath).replace('\r\n', '\n')
    rec = {
        'ts': str(data.get('ts') or datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S')),
        'iteration_id': str(data.get('iteration_id') or iid),
        'phase': str(data.get('phase') or get_scalar(text, 'current_phase', '') or ''),
        'step_id': str(data.get('step_id') or ''),
        'kind': kind,
        'command_id': str(data.get('command_id') or ''),
        'last_progress_at': str(data.get('last_progress_at') or ''),
        'detail': str(data.get('detail') or ''),
    }
    path = metrics_dir(canon) / 'activity.jsonl'
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'a', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception as exc:  # noqa: BLE001
        say('activity-record 失败：' + repr(exc))
        return 1
    say('✅ activity-record 已追加：{}'.format(path))
    return 0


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
        bad = _validate_resume_args(args)
        if bad:
            say('resume 拒绝：' + bad)
            return 2
        as_json = '--json' in args
        if '--slow' in args and '--assert' not in args:
            say('resume --slow 仅与 --assert 同用（只读求值）；已拒绝')
            return 2
        if '--assert' in args and '--pack' in args:
            say('resume 拒绝：--assert 与 --pack 不能同时使用')
            return 2
        if '--max-lines' in args and '--pack' not in args:
            say('resume 拒绝：--max-lines 仅用于 --pack')
            return 2
        if '--assert' in args:
            return cmd_resume_assert(spath, iid, ref=opt(args, '--ref', ''),
                                     as_json=as_json, slow=('--slow' in args))
        if '--pack' in args:
            try:
                max_lines = int(opt(args, '--max-lines', '500'))
            except Exception:
                say('resume --pack 拒绝：--max-lines 必须是整数')
                return 2
            if max_lines < 1:
                say('resume --pack 拒绝：--max-lines 必须 > 0')
                return 2
            return cmd_resume_pack(spath, iid, ref=opt(args, '--ref', ''),
                                   max_lines=max_lines, as_json=as_json)
        return cmd_resume(spath, iid, as_json=as_json)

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

    # ★ P0.3：activity-record 只 append metrics/activity.jsonl —— 同 resume/artifact-check 在锁前返回
    if cmd == 'activity-record':
        return cmd_activity_record(canon, iid, spath, args)

    force = os.environ.get('STATE_FORCE_WRITE') == '1'
    lock = rt(canon) / (iid + '.lock')
    if not force:
        rc = _acquire_lock(lock, rt(canon), iid)
        if rc != 0:
            return rc
    try:
        raw = read_text(spath)
        crlf = '\r\n' in raw
        orig = raw.replace('\r\n', '\n')
        new = orig
        stamp = datetime.datetime.now().strftime('%Y-%m-%dT%H:%M')
        ver = int(get_scalar(new, 'version', '0') or 0)
        cur_sum = get_scalar(new, 'last_session_summary', '') or ''
        changed = []
        csv_ops = []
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

        elif cmd == 'step-na':
            sid = opt(args, '--id', '')
            reason = opt(args, '--reason', '')
            if not sid:
                say('step-na 需要 --id <step-id>')
                return 2
            if not reason:
                say('step-na 需要 --reason "…"（N/A 步骤必须带理由，见 state-protocol §9.6）')
                return 2
            hit = step_entry(lines, sid)
            if hit is None:
                say('未找到 step id: ' + sid)
                return 2
            j, old = hit
            end = j + 1
            while end < len(lines) and end < j + 12 and not lines[end].strip().startswith('- id:'):
                end += 1
            esc = reason.replace('\\', '\\\\').replace('"', '\\"')
            if old == 'not_applicable':
                m = re.search(r'^\s*reason:\s*"(.*)"\s*$', '\n'.join(lines[j:end]), re.M)
                if m and m.group(1) == esc:
                    say('无需变更（幂等：{} 已是 not_applicable 且理由相同）'.format(sid))
                    return 0
            lines[j] = re.sub(r'"[^"]*"', '"not_applicable"', lines[j])
            reason_line = '    reason: "' + esc + '"'
            replaced = False
            for k in range(j + 1, end):
                if re.match(r'\s*(reason|skip_reason|not_applicable_reason):', lines[k]):
                    lines[k] = reason_line
                    replaced = True
                    break
            if not replaced:
                lines.insert(j + 1, reason_line)
            changed.append('phase_steps[{}] {} → not_applicable（reason 已写）'.format(sid, old))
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
            grant_ref = opt(args, '--grant-ref', '')
            gate = opt(args, '--gate-result', '')
            if not re.fullmatch(r'0[1-7]', to or ''):
                say('phase-advance 需要 --to <01..07>')
                return 2
            # ★ policy 走**精确匹配**（不入 startswith 前缀组，防 policyXxx 顺带放行）
            if not by or not (by == 'policy' or any(by.startswith(p) or by == p for p in ALLOWED_CONFIRM_BY)):
                say('phase-advance 拒绝：--confirm-by 缺失或非法'
                    '（允许 qq#N / ide / handoff / bypass / policy）')
                return 2
            if by == 'auto-judge':
                say('phase-advance 拒绝：auto-judge 仅限 05 内部步骤，不得用于阶段推进'
                    '（04→05 必须 04/step-1-6 人工批准）')
                return 2
            if by == 'policy':
                okp, whyp, pol = verify_run_policy(lines, to, grant_ref)
                if not okp:
                    say('phase-advance 拒绝：' + whyp)
                    return 2
                if not quote:
                    quote = 'grant_ref=%s（预授权至 %s）' % (
                        grant_ref, pol.get('scope_until_phase') or '05')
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
                rs = parts[4] if len(parts) > 4 and parts[4] else ''
                if st not in ('pending', 'in_progress', 'completed', 'skipped', 'not_applicable'):
                    say('append-steps status 非法: ' + st)
                    return 2
                entries.append((parts[0], parts[1], st, md, rs))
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
            # ★ #110：落盘前校验 id / mandatory（对照 phase-steps.md + complexity-scoring §二）
            phase = norm_phase(get_scalar('\n'.join(lines), 'current_phase', ''))
            complexity = get_scalar('\n'.join(lines), 'complexity', '')
            verrs, vnotes = _validate_appended_steps(entries, phase, complexity)
            for n in vnotes:
                say('[append-steps] ' + n)
            if verrs:
                for e in verrs:
                    say('[append-steps] ' + e)
                say('append-steps 拒绝：id/mandatory 与 phase-steps.md / complexity-scoring §二 不符（未写入）')
                return 2
            block = []
            for sid, name, st, md, rs in entries:
                block += ['  - id: "' + sid + '"',
                          '    name: "' + name.replace('"', '\\"') + '"',
                          '    status: "' + st + '"',
                          '    mandatory: ' + ('true' if md else 'false')]
                if rs:
                    block.append('    reason: "' + rs.replace('\\', '\\\\').replace('"', '\\"') + '"')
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

        elif cmd == 'segment-complete':
            data, err = _load_json_payload(args)
            if err:
                say('segment-complete 拒绝：' + err)
                return 2
            srid = str(data.get('segment_run_id') or '').strip()
            segid = str(data.get('segment_id') or '').strip()
            result = str(data.get('result') or '').strip()
            if not srid or not segid or not result:
                say('segment-complete 拒绝：segment_run_id / segment_id / result 必填')
                return 2
            path = metrics_dir(canon) / 'segment-runs.csv'
            try:
                rows, _ = _read_csv_rows(path, SEGMENT_RUN_COLUMNS)
            except Exception as exc:  # noqa: BLE001
                say('segment-complete 拒绝：segment-runs.csv 读取失败（{}）'.format(exc))
                return 2
            if any(r['segment_run_id'] == srid for r in rows) or _has_event(orig, 'segment_complete', srid):
                say('ALREADY COMPLETE: {}（零写入）'.format(srid))
                return 0
            rows.append({
                'segment_run_id': srid,
                'iteration_id': str(data.get('iteration_id') or iid),
                'segment_id': segid,
                'attempt': data.get('attempt', 1),
                'started_at': str(data.get('started_at') or ''),
                'finished_at': str(data.get('finished_at') or stamp),
                'result': result,
                'terminal_reason': str(data.get('terminal_reason') or ''),
                'human_repair': _csv_bool(data.get('human_repair'), False),
                'engine_patch': _csv_bool(data.get('engine_patch'), False),
                'rollback': _csv_bool(data.get('rollback'), False),
                'reset_count': data.get('reset_count', 0),
            })
            csv_ops.append(_stage_file(path, _csv_bytes(SEGMENT_RUN_COLUMNS, rows)))
            changed.append('segment_complete {} segment={} result={}'.format(srid, segid, result))

        elif cmd == 'intervention-request':
            data, err = _load_json_payload(args)
            if err:
                say('intervention-request 拒绝：' + err)
                return 2
            rid = str(data.get('intervention_id') or '').strip()
            if not rid:
                say('intervention-request 拒绝：intervention_id 必填')
                return 2
            path = metrics_dir(canon) / 'interventions.csv'
            try:
                rows, _ = _read_csv_rows(path, INTERVENTION_COLUMNS)
            except Exception as exc:  # noqa: BLE001
                say('intervention-request 拒绝：interventions.csv 读取失败（{}）'.format(exc))
                return 2
            if any(r['intervention_id'] == rid for r in rows) or _has_event(orig, 'intervention_requested', rid):
                say('ALREADY REQUESTED: {}（零写入）'.format(rid))
                return 0
            itype = str(data.get('type') or '').strip()
            if itype and itype not in INTERVENTION_TYPES:
                say('intervention-request 拒绝：type 非法（{}）；允许 {}'.format(
                    itype, ' / '.join(INTERVENTION_TYPES)))
                return 2
            gate = _csv_bool(data.get('scheduled_gate'), False)
            rows.append({
                'intervention_id': rid,
                'iteration_id': str(data.get('iteration_id') or iid),
                'phase': str(data.get('phase') or get_scalar(new, 'current_phase', '') or ''),
                'step_id': str(data.get('step_id') or ''),
                'origin': str(data.get('origin') or ''),
                'blocking': _csv_bool(data.get('blocking'), False),
                'type': str(data.get('type') or ''),
                'requested_at': str(data.get('requested_at') or stamp),
                'resolved_at': str(data.get('resolved_at') or ''),
                'human_minutes': data.get('human_minutes', ''),
                'resolution': str(data.get('resolution') or ''),
                'channel': str(data.get('channel') or ''),
                'scheduled_gate': gate,
            })
            csv_ops.append(_stage_file(path, _csv_bytes(INTERVENTION_COLUMNS, rows)))
            changed.append('intervention_requested {} scheduled_gate={} blocking={} type={}'.format(
                rid, 'true' if gate else 'false', 'true' if rows[-1]['blocking'] else 'false',
                rows[-1]['type']))

        elif cmd == 'intervention-resolve':
            data, err = _load_json_payload(args)
            if err:
                say('intervention-resolve 拒绝：' + err)
                return 2
            rid = str(data.get('intervention_id') or '').strip()
            if not rid:
                say('intervention-resolve 拒绝：intervention_id 必填')
                return 2
            path = metrics_dir(canon) / 'interventions.csv'
            try:
                rows, _ = _read_csv_rows(path, INTERVENTION_COLUMNS)
            except Exception as exc:  # noqa: BLE001
                say('intervention-resolve 拒绝：interventions.csv 读取失败（{}）'.format(exc))
                return 2
            hit = next((r for r in rows if r['intervention_id'] == rid), None)
            if hit is None:
                say('intervention-resolve 未找到 intervention_id: ' + rid)
                return 2
            resolved_at = str(data.get('resolved_at') or stamp)
            minutes = data.get('human_minutes', '')
            resolution = str(data.get('resolution') or '')
            if hit.get('resolved_at'):
                same = (str(hit.get('resolved_at')) == resolved_at
                        and str(hit.get('human_minutes') or '') == str(minutes or '')
                        and str(hit.get('resolution') or '') == resolution)
                if same:
                    say('无需变更（幂等：{} 已解决）'.format(rid))
                    return 0
                say('intervention-resolve 拒绝：{} 已解决（{}），不可覆盖'.format(
                    rid, hit.get('resolved_at')))
                return 2
            hit['resolved_at'] = resolved_at
            hit['human_minutes'] = minutes
            hit['resolution'] = resolution
            csv_ops.append(_stage_file(path, _csv_bytes(INTERVENTION_COLUMNS, rows)))
            changed.append('intervention_resolved {} human_minutes={} resolution={}'.format(
                rid, minutes, resolution))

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

        # ★ P0.3：CSV 与 state 同一事务 —— 先落 CSV；失败时 state 尚未写，直接 rc=1。
        written_csv = []
        for op in csv_ops:
            try:
                _atomic_write_bytes(op['path'], op['data'])
                written_csv.append(op)
            except Exception as exc:  # noqa: BLE001
                _restore_staged(written_csv)
                say('❌ CSV 写入失败，state 未写入（rc=1）：{}'.format(exc))
                return 1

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
            _restore_staged(written_csv)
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
        if not force and _lock_path_ok(lock, rt(canon), iid):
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
