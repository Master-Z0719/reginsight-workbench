"""内规识别、相关外规遴选和条款级证据联查。只处理调度方指定的快照，不读写工作区。"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

from .documents import eligibility, policy_version
from . import policy_versions
from .inference import SYSTEM, RecoverableReply, batches, organized
from .util import UserError, check, clean, compact, day as parse_day, dumps, source_quote


IDENTIFY = SYSTEM + """
通读本批 policies 的正文，逐份辨认所管理的业务、对象和责任分工，并和 externals 中的监管重点核对。
每个 policy.id 在 profiles 中只出现一次。title 为制度原名，department 只填有明文依据的归口部门，topic 为简短业务名称，
version、effective 仅在正文明确标注版本和施行日期时填报，日期写成 YYYY-MM-DD。未见依据的元数据留空。
links 仅列出本批确实涉及同一业务和控制目标的内外规对，每对一次，reason 用一句话解释具体联系。
名称相似、提及同一术语或仅仅被引用不能直接认定有关。此处只识别适用关系，不能推断已满足。
长文件可能按段分批，只判断收到的段落。无匹配返回空列表。所有 id 原样复制。仅输出 JSON：
{"profiles":[{"id":"内规id","title":"","department":"","topic":"","version":"","effective":""}],
"links":[{"policy":"内规id","external":"外规id","reason":"具体业务联系"}]}
"""

SELECT = SYSTEM + """
为本批监管重点 groups 从多份内规 policies 的正文 parts 中选择核对所需的所有直接证据。
对照主体、范围、动作和业务场景，含例外、条件、时限、否定、交叉参照、不同制度的补充和冲突文字。
按完整语义筛选，不凭个别词。每个 code 都要返回，无关的返回空 evidence。
仅引用输入中实际存在的 policy.id 与段号 sid，不编造 id 或合并段号。仅输出 JSON：
{"rows":[{"code":"R-001","evidence":[{"policy":"内规id","sid":"段号"}]}]}
"""

ACTION_GUIDE = """
仅对已确认的“部分满足”和“未满足”输出 actions。只针对实际缺口设计 1 至 4 项可独立验收的工作，其他状态返回空数组。
dimension 从制度、流程、系统、控制点中按需选取，每类至多一项。同一目标合并，不为凑数生成整改，不重复已有措施。
制度写明修订的条文和要素，流程说明触发条件和办理步骤，系统说明配置或记录要求，控制点说明如何检查和处理异常。
title 用动宾短语点明改什么，next 用一句话描述具体动作。acceptance 写可由证据验证的完成条件，保留原文的范围、数字、例外。
evidence 在每个动作内是建议留存的具体材料名称，必须为字符串，不能与外层的内规引文数组混用。
owner 只提建议牵头部门或职能，优先沿用相关内规明示的主管部门，禁止编造人名。days 是建议工期（1 至 365 的整数天），不代表监管期限。
每项仅输出这七个字段，不生成任务编号、状态、审批结果或新的监管义务。动作各字段精简，不输出套话。
"""

_COMPARE_RULES = SYSTEM + """
你正在进行一次制度覆盖检查。groups 中每个 code 是同一份外规的一个监管重点，facts 为该重点下的原文依据。
通读每个重点的全部事实，再对照 policies 各版本的原文 parts。只给每个输入 code 一个结论，不能细拆或合并编号。
以原文为准，检查责任人、动作、范围、期限、频率、数字、否定和例外，并综合多份内规相互补充或冲突的规定。
current 简洁概述已有制度安排。每个关键结论附足够的 evidence，policy 取内规的 id，sid 取该内规内的段号。
quote 至少四字，必须为该段 text 中逐字连续的原句，保留限制条件和否定词。禁止拼接、改写或加省略号。
只有 eligible=现行 的原文可作确定判断的依据。其他版本仅可作为待补证线索。不得用无关段落凑数。
status 只能是以下四类：
满足：有现行证据共同覆盖所有适用要求，且无冲突。gap、advice 均留空。
部分满足：现行证据仅覆盖其中部分，明确指出缺口。在其他内规中查到补足要求时不得再报该缺口。
未满足：仅限有现行条文与外规明确相悖，如内规约定的最低留存年限不足。缺少条文或没有照抄外规不能判未满足。
待补证：没有直接证据、仅有未核实版本、适用范围不清或无法判定。缺少引文不等于未满足，不凭推测确认缺口。只写该范围能支持的结论与限制，不要求任何人再核查、确认、提供或补交材料，不派发人工工作。
gap 说明现状和要求的具体差别，advice 写可执行的修改建议；如依据不足，则说明本次适用范围，不虚构部门、罚款或监管案例。
level 表示该差距的影响程度，仅填高、中、低、待评估。满足和待补证填待评估。reason 简述判断依据及风险理由。
每个文字字段不超过160字，保留必要的数值和例外。所有编号原样复制。只输出 JSON 对象。
"""
_COMPARE_ROW = dict(code="R-001", status="部分满足", evidence=[dict(policy="内规id", sid="段号", quote="完整原句")],
                    current="", gap="", level="中", reason="", advice="")
ACTION_EXAMPLE = dict(dimension="制度", title="", owner="", next="", acceptance="", evidence="", days=14)
COMPARE_CORE = _COMPARE_RULES + dumps(dict(rows=[_COMPARE_ROW]))
COMPARE_BEFORE_TREND = _COMPARE_RULES.replace("advice 写可执行的修改建议","advice 只写可直接补齐条文缺口的简短备选建议") + """
这是引文核对，后续会独立关联 RegLens 处罚事实、评估综合风险并生成整改计划。
本轮 level 只描述条款缺口的固有影响。关键业务失控、明确硬性底线被突破或关键证据不可恢复为高。
已有控制但缺跟进、复核或执行要素为中。仅格式、索引或检索便利性受影响为低。依据不足填待评估。
禁止引用罚款、猜测处罚趋势或生成 actions。gap 明确指出未被现行条文覆盖的具体动作，保留业务对象和限制条件。
""" + dumps(dict(rows=[_COMPARE_ROW]))
COMPARE = _COMPARE_RULES + ACTION_GUIDE + dumps(dict(rows=[dict(_COMPARE_ROW, actions=[ACTION_EXAMPLE])]))

TEXT_COMPARE = SYSTEM + """
这是上传文本之间的内容比较。版本效力由系统另行标识，不作现行性或实际合规判断。无论 eligible 如何，必须逐项阅读 policies 的 parts，按所给条文本身分析。不要因为版本状态省略内容、返回待补证或要求用户核实版本。
每个 groups.code 只输出一行。按该重点全部 facts 对照内规条文，核实适用主体、动作、时限、门槛、例外和否定。不要将监管机关的职责误作内规应照搬的义务。不要凭相似标题判断。
current 概括制度具体怎么规定，保留关键数字。reason 简述哪些原文支持判断。gap 写准确的差别，advice 说明具体可修改的条款内容。所有字段都仅描述文本，不虚构执行情况。
status 选择：满足（文本覆盖全部适用要点，gap、advice 留空），部分满足（有对应条文但缺少具体要素），未满足（两方条文明确冲突），未见相关条文（所给范围内找不到直接对应规定，说明查找范围及未找到的内容），依据不足（原文残缺或无法判定，说明具体原因）。找不到条文不等于违规。level 为文本差异可能影响的程度，填高、中、低或待评估。原文只对其他主体作规定时，说明适用边界，不编造银行义务。
证据用输入 policy 的 id 与该文件的 sid 直接定位。满足、部分满足、未满足必须给出直接支持判断的原句编号。跨段分别列举，优先选最有代表性的1至4段。无对应证据时 evidence 留空。不用抄写原文，系统会按编号提取整段。严禁引用不相关的段号。文字字段各不超过160字，只返回 JSON。
{"rows":[{"code":"R-001","status":"部分满足","current":"已有规定","gap":"具体差别","reason":"依据","level":"中","advice":"修改建议","evidence":[{"policy":"输入的内规id","sid":"P0001"}]}]}
"""


REVIEW_TEXT = """
本轮是反向查证，draft 是可能出错的初稿，绝不直接照抄。输出完整的最终结果，不要提及初稿或核对过程。
先把每条拟报的缺口拆成具体断言，逐一在 policies 的全文（包括该主题初稿未引用的其他段、分项、转页续句）寻找能推翻“未规定”的原句。页码插入词语中间时联读，引用时各自给出 sid。逐项核实比例、人员构成、时限、会议事项、审批与披露等是否已被其他表述覆盖。
已有的要求写进 current 并引原文，必须从 gap 和 advice 删除。不得把“表述不同”直接写成“未规定”。部分已写时指出还缺的具体要素，不能概括为全部缺失。引用要覆盖判断中最重要的事实，不要截断，最多八段。
仅约束监管机关、自律组织的权力及处罚裁量，不是公司必须写入制度的条款。历史过渡安排不等于常设制度必须重复抄写的义务。若仅有此类内容，status 用“依据不足”，明确说明为什么不直接评价，level 待评估，不提出照抄建议。仅有原文可证的实质缺口才建议修改。每个字段不得互相矛盾。
"""

# 短制度直接联查。较大的制度集分窗口做语义取证，最后统一裁定，避免把单个窗口的缺失当成最终差距。
POLICY_WINDOW = 26000
CATALOG_WINDOW = 11000
REQUEST_LIMIT = 58000


def _text(v, limit=600):
    if isinstance(v, list) and all(isinstance(x, str) for x in v):
        v = "、".join(v)
    try:
        return clean(v, "分析内容", limit, True)
    except UserError:
        return ""


def _active(stop):
    check(not stop.is_set(), "已停止制度匹配。", 409)


def _chat(provider, stop, instruction, **payload):
    _active(stop)
    try:
        answer = provider.chat(dict(input=payload, instruction=instruction, fast=True))
    except RecoverableReply as exc:
        if exc.delay:
            stop.wait(exc.delay)
        answer = {}
    _active(stop)
    return answer if isinstance(answer, dict) else {}


def _documents(policies, asof=None):
    result = []
    for doc in policies:
        parts = [dict(sid=p.get("sid") or p.get("key"), loc=p["loc"], text=p["text"])
                 for p in (doc.get("parts") or doc.get("segments") or ())]
        check(parts and all(p["sid"] for p in parts), "制度缺少可定位的正文。")
        result.append(dict(id=doc["id"], title=doc["title"], issuer=doc.get("issuer", ""),
                           version=policy_version(doc, ""), parts=parts))
        if not asof and doc.get("assessmentDay"):
            result[-1].update(assessmentDay=doc["assessmentDay"], sources=doc.get("sources", []))
        if asof:
            version = dict(status=doc.get("status", "待核实"), effective=doc.get("effective", ""),
                           until=doc.get("until", ""))
            result[-1]["eligible"] = eligibility(version, asof)
    return result


def _windows(documents):
    windows = []
    short = []
    for d in documents:
        if len(dumps(d)) <= POLICY_WINDOW:
            short.append(d)
            continue
        # 同一文件的多个片段不能合入同一请求，否则模型收到的 id 不再唯一。
        windows.extend([dict(d, parts=parts)] for parts in batches(d["parts"], 500, POLICY_WINDOW - 900))
    return windows + list(batches(short, 12, POLICY_WINDOW))


def _brief(g):
    if g.get("catalogCode"):
        return dict(code=g["code"], title=g["title"], tags=g.get("tags", []),
                    requirement=g["requirement"], qualifiers=[{k:f[k] for k in ("subject","condition","deadline","target")
                                                               if f.get(k)} for f in g["facts"]])
    return dict(code=g["code"], title=g["title"], tags=g.get("tags", []),
                requirement=(g.get("requirement") or "")[:240])


def _catalogs(externals):
    rows = []
    for e in externals:
        record = dict(id=e["id"], title=e["title"], version=e.get("version", ""), topic=e.get("topic", ""))
        groups = [_brief(g) for g in e.get("groups", [])]
        rows.extend(dict(record, groups=gs) for gs in batches(groups, 40, CATALOG_WINDOW - 800))
        if not groups:
            rows.append(dict(record, groups=[]))
    return list(batches(rows, 30, CATALOG_WINDOW)) or [[]]


def _profile(d, row):
    text = "\n".join(p["text"] for p in d["parts"])
    fields = {}
    for name, length in (("title", 160), ("department", 130), ("version", 50)):
        value = _text(row.get(name), length)
        fields[name] = value if source_quote(text, value) else ""
    fields["topic"] = _text(row.get("topic"), 100)
    effective = _text(row.get("effective"), 10)
    try:
        year, month, date = map(int, parse_day(effective).split("-"))
        when = rf"{year}[-./年]0?{month}[-./月]0?{date}(?!\d)日?"
        if not re.search(rf"(?:生效|施行|实施)(?:时间|日期)?[为:：]?{when}|{when}(?:起|开始)?(?:生效|施行|实施)",
                         compact(text)):
            effective = ""
    except UserError:
        effective = ""
    return dict(fields, effective=effective)


def _parallel(provider, stop, func, jobs):
    """只并行独立请求。每组最多三个，按输入顺序接收结果，进度和写入留在调用线程。"""
    if len(jobs) < 2 or not getattr(provider, "fast_reading", False):
        for args in jobs:
            _active(stop)
            yield func(*args)
        return
    with ThreadPoolExecutor(max_workers=3, thread_name_prefix="policy") as pool:
        for start in range(0, len(jobs), 3):
            _active(stop)
            pending = [pool.submit(func, *args) for args in jobs[start:start + 3]]
            for f in pending:
                _active(stop)
                yield f.result()


def _identify_window(provider, stop, window, catalog):
    profiles, links = {}, {}
    available = {d["id"] for d in catalog}
    pending = window
    for _ in range(2):
        prompt = IDENTIFY + (policy_versions.INSTRUCTION if any(p.get("assessmentDay") for p in pending) else "")
        reply = _chat(provider, stop, prompt, stage="policy-identify",
                      policies=pending, externals=catalog)
        requested = {d["id"] for d in pending}
        rows = organized({"rows": reply.get("profiles")}, requested, "id")
        pairs = reply.get("links")
        if not isinstance(pairs, list):
            continue
        for d in pending:
            pid = d["id"]
            row = rows.get(pid)
            if not row:
                continue
            profile = profiles.setdefault(pid, dict(id=pid))
            if d.get("assessmentDay"):
                profile["versionChecks"] = policy_versions.extract(row)
            for key, val in _profile(d, row).items():
                if val and not profile.get(key):
                    profile[key] = val
        for pair in pairs:
            if not isinstance(pair, dict):
                continue
            pid, ext = _text(pair.get("policy")), _text(pair.get("external"))
            why = _text(pair.get("reason"))
            if rows.get(pid) and ext in available and why:
                links[pid, ext] = dict(policy=pid, external=ext, reason=why)
        pending = [d for d in pending if not rows.get(d["id"])]
        if not pending:
            break
    check(not pending, "模型未能识别所选制度，未生成新的匹配关系。请稍后重试。", 502)
    return profiles, links


def identify(provider, policies, externals, stop):
    """匹配关系和施行依据由模型提取，版本判断交由调用方按评估日校验。"""
    _active(stop)
    profiles, links = {}, {}
    catalogs = _catalogs(externals)
    jobs = [(provider, stop, window, catalog)
            for window in _windows(_documents(policies)) for catalog in catalogs]
    for found, pairs in _parallel(provider, stop, _identify_window, jobs):
        for pid, values in found.items():
            profile = profiles.setdefault(pid, {})
            for k, value in values.items():
                if k == "versionChecks":
                    profile.setdefault(k, []).extend(v for v in value if v not in profile[k])
                elif value and not profile.get(k):
                    profile[k] = value
        links.update(pairs)
    result = []
    for d in policies:
        p = profiles[d["id"]]
        for key in ("department", "topic", "title", "version", "effective"):
            if not p.get(key):
                p[key] = d.get("issuer" if key == "department" else key) or ""
        result.append(p)
    return dict(profiles=result, links=list(links.values()))


def _waiting(code, reason, proof=()):
    return dict(code=code, status="待补证", policies=list(dict.fromkeys(x["policy"] for x in proof)),
                evidence=list(proof), current="", gap="", level="待评估", reason=reason, advice="")


def _parts(policies):
    return {(d["id"], p["sid"]): p for d in policies for p in d["parts"]}


def _quote(text, value):
    """还原空格，并防止从“十五日”截出“五日”或从“不得”中删掉否定词。"""
    quote = source_quote(text, _text(value, 700))
    short = compact(quote)
    if len(short) < 4:
        return ""
    src = compact(text)
    at = src.index(short)
    before = src[:at]
    if before.endswith(("不", "未", "禁止", "不得", "严禁", "不能", "不可", "不应", "无需", "无须")):
        return ""
    digits = "0123456789零〇一二三四五六七八九十百千万亿两"
    if before and before[-1] in digits and short[0] in digits:
        return ""
    return quote


def _references(row, parts, *, need_quote, full_part=False):
    """版本和定位取自输入，忽略模型自报的条号、版本和位置。"""
    if not isinstance(row, dict) or not isinstance(row.get("evidence"), list):
        return None
    refs = []
    for e in row["evidence"]:
        if not isinstance(e, dict):
            return None
        pid, sid = _text(e.get("policy")), _text(e.get("sid"))
        part = parts.get((pid, sid))
        if not part:
            return None
        if not need_quote:
            refs.append((pid, sid))
            continue
        if full_part and "quote" not in e:
            quote = part["text"] if len(compact(part["text"])) >= 4 else ""
        else:
            quote = _quote(part["text"], e.get("quote"))
        if not quote:
            return None
        ref = dict(policy=pid, sid=sid, loc=part["loc"], quote=quote)
        if ref not in refs:
            refs.append(ref)
    return refs


def normalize_actions(values):
    """任务的结构错误不能连带丢弃差异结论、引文或其他有效任务。"""
    if isinstance(values, dict):
        values = [values]
    actions, used, instructions = [], set(), set()
    for v in values if isinstance(values, list) else ():
        if not isinstance(v, dict):
            continue
        dim = _text(v.get("dimension"), 10)
        if dim not in ("制度", "流程", "系统", "控制点") or dim in used:
            continue
        fields = {k: _text(v.get(k), n) for k, n in
                  (("title", 120), ("next", 500), ("acceptance", 500), ("evidence", 500))}
        key = compact(fields["next"])
        if not all(fields.values()) or key in instructions:
            continue
        value = v.get("days")
        raw = re.fullmatch(r"([0-9]{1,3})\s*[天日]?", str(value).strip()) if type(value) in (int, str) else None
        days = int(raw[1]) if raw else 0
        actions.append(dict(fields, dimension=dim, owner=_text(v.get("owner"), 90),
                            days=days if 1 <= days <= 365 else 0))
        used.add(dim)
        instructions.add(key)
    return actions


def _read(row, code, parts, current, *, anchored=False):
    proof = _references(row, parts, need_quote=True, full_part=anchored)
    if proof is None:
        return None
    status = _text(row.get("status"))
    if status not in ("满足", "部分满足", "未满足", "待补证"):
        return None
    r = _waiting(code, "", proof)
    if any(pid not in current for pid in r["policies"]):
        return dict(r, reason="所引制度有未经核实或评估日不可用的版本，需补充现行依据。")
    if status != "待补证" and not proof:
        return None
    reason, summary = _text(row.get("reason")), _text(row.get("current"))
    if not reason or (status != "待补证" and not summary):
        return None
    r.update(status=status, reason=reason, current=summary)
    if status != "满足":
        r["advice"] = _text(row.get("advice"))
    if status == "待补证":
        r["current"] = summary or reason
        r["gap"] = _text(row.get("gap")) or reason
    if status in ("未满足", "部分满足"):
        gap = _text(row.get("gap"))
        if not gap:
            return None
        level = _text(row.get("level")).removesuffix("风险")
        r.update(gap=gap, level=level if level in ("高", "中", "低") else "待评估")
        actions = normalize_actions(row.get("actions"))
        if actions:
            r["actions"] = actions
    return r


def _text_result(row, code, parts):
    """按上传版本判断文本差异，正式状态独立，不能据此确认覆盖或派发整改。"""
    proof = _references(row, parts, need_quote=True, full_part=True)
    if proof is None:
        return None
    status = _text(row.get("status"))
    if status not in ("满足", "部分满足", "未满足", "未见相关条文", "依据不足"):
        return None
    if status in ("满足", "部分满足", "未满足") and not proof:
        return None
    current, reason = _text(row.get("current")), _text(row.get("reason"))
    gap, advice = _text(row.get("gap")), _text(row.get("advice"))
    level = _text(row.get("level")).removesuffix("风险")
    if not reason or not current:
        return None
    if status in ("部分满足", "未满足") and (not gap or not advice):
        return None
    if status == "未见相关条文" and not gap:
        gap = reason
    if status == "满足":
        gap = advice = ""
    if status in ("满足", "依据不足") or level not in ("高", "中", "低"):
        level = "待评估"
    return dict(_waiting(code, reason, proof), current=current, gap=gap, advice=advice,
                textStatus=status, textLevel=level)


def _select(provider, stop, policies, external, pending):
    parts, selected = _parts(policies), {}
    for _ in range(2):
        if not pending:
            break
        reply = _chat(provider, stop, SELECT, stage="policy-select",
                      external=external, policies=policies, groups=pending)
        rows = organized(reply, {g["code"] for g in pending}, "code")
        for g in pending:
            code = g["code"]
            selected[code] = _references(rows.get(code), parts, need_quote=False)
        pending = [g for g in pending if selected[g["code"]] is None]
    return selected


def _gather(provider, stop, windows, groups, external, progress):
    """扫描所有窗口，合并内规段号。丢失任何窗口时，不把其余片段误当作全部依据。"""
    selected = {g["code"]: set() for g in groups}
    briefs = list(batches([_brief(g) for g in groups], 20, CATALOG_WINDOW))
    jobs = [(provider, stop, ps, external, gs) for ps in windows for gs in briefs]
    progress(f"AI 正在定位内规依据（0/{len(jobs)} 批）")
    for n, found in enumerate(_parallel(provider, stop, _select, jobs), 1):
        for code, refs in found.items():
            if refs is None:
                selected.pop(code, None)
            elif code in selected:
                selected[code].update(refs)
        progress(f"AI 正在定位内规依据（{n}/{len(jobs)} 批）")
    return selected


def _scope(policies, sources):
    if sources is None:
        return policies
    result = []
    for d in policies:
        parts = [p for p in d["parts"] if (d["id"], p["sid"]) in sources]
        if parts:
            result.append(dict(d, parts=parts))
    return result


def _compare(provider, stop, policies, external, asof, groups, text_only=False):
    pending = groups
    parts = _parts(policies)
    valid = {p["id"] for p in policies if p["eligible"] == "现行"}
    result = {}
    anchored = not text_only and any(d.get("aiVerified") for d in policies)
    for attempt in range(2):
        # 若长回复被截断，重试只取对照结论。缺少的任务会由单独的规划请求补齐。
        prompt = TEXT_COMPARE if text_only else (COMPARE_CORE if attempt else COMPARE)
        if external.get("deferActions") and not text_only:
            prompt = COMPARE_BEFORE_TREND
        if not text_only:
            prompt += ("\n结合 external.effective（所选外规版本的生效日期）与评估日判断时间范围。"
                       "过渡期已过且缺少当时实施记录，应说明无法判断，禁止建议新增已届满的过渡条款。"
                       "监管机关认定责任、处罚裁量、免责权限不等于制度要重复规定，内规不能赋予法定免责。"
                       "仅有上述情形填待补证，讲明适用边界，无需新增制度条款。不能把历史差异当成当前违规。")
        if anchored:
            prompt = prompt.replace("quote 至少四字，必须为该段 text 中逐字连续的原句，保留限制条件和否定词。禁止拼接、改写或加省略号。",
                                    "证据只填写 policy 和 sid，不输出 quote，程序会自动提取所指的完整原文。").replace(',"quote":"完整原句"', '')
            prompt += ("\n本轮按已确认适用于评估日的版本核对。根据原文逐个查找能推翻缺口的规定，检查其他条款及跨页续句。"
                       "如有 draft，仅作待核对的初稿，使用全部输入证据独立给出正式判断。"
                       "判未满足时，额外输出 conflictQuote，必须是 evidence 中与监管要求明确相悖的内规原句，不能摘用无关句。无直接矛盾时不要判未满足。"
                       "待补证也须具体写明 current、gap、reason，说明是否仅约束监管机构，禁止用空白代替。"
                       "如附有关联说明，注意后续条款调整，不将原文与后续信息混同，不能以说明代替内规原文。"
                       "关联说明中的变更日起适用新安排，不是原文件到期日。不可据此否定与变更无关的条款。")
        if not text_only and any(g.get("draft", {}).get("status") == "待补证" for g in pending):
            prompt += ("\n对不确定项做最终独立判断。忽略初稿里的补证请求。只评价本批现行制度，"
                       "不要假设其他文件是否有规定。有可引用条文明确覆盖部分同一要求，仍有缺口就判部分满足。"
                       "仅涉及主管机关裁量、历史实施记录或者无直接依据，保持待补证，说明证据边界。"
                       "所有字段直接给出结论，不使用请提供、待核实、建议核查、需补证等要求用户处理的措辞。")
        if text_only and any("draft" in g for g in pending):
            prompt += REVIEW_TEXT
        if attempt:
            prompt += ("\n仅重做传入的编号。逐项给出 current、reason，差异要给 gap 和 advice。仅用本次提供的 policy 和 sid 定位内规，勿重复抄写引文。"
                       if text_only else "\n仅重做本次传入的编号，核对编号、归属和原句。没有直接证据时，填写待补证和空 evidence。")
        reply = _chat(provider, stop, prompt, stage="policy-compare", day=asof, external=external,
                      groups=pending, policies=policies)
        rows = organized(reply, {g["code"] for g in pending}, "code")
        for g in pending:
            code = g["code"]
            row = (_text_result(rows.get(code), code, parts) if text_only
                   else _read(rows.get(code), code, parts, valid, anchored=anchored))
            if anchored and row and row["status"] == "未满足" and not any(
                    _quote(e["quote"], rows[code].get("conflictQuote")) for e in row["evidence"]):
                if not attempt:
                    continue
                row.pop("actions", None)
                row.update(status="待补证", level="待评估", reason="对照中未找到足以确认直接冲突的内规原句。",
                           advice="仅记录文本差异，暂不作为整改依据。")
            if row:
                if external.get("deferActions"):
                    row.pop("actions", None)
                result[code] = row
        pending = [g for g in pending if g["code"] not in result]
        if not pending:
            break
    for g in pending:
        code = g["code"]
        result[code] = _waiting(code, "模型回复缺失或内规引文未通过校验，尚不能判断满足度。")
    return result


def _group(g):
    # 仅发送目录、监管事实与原句，不发送历史对照、内部备注、修订草稿和审批信息。
    return dict(code=g["code"], title=g["title"], requirement=g.get("requirement", ""),
                tags=g.get("tags", []),
                facts=[{k: f[k] for k in ("task", "quote", "subject", "target", "condition", "deadline") if f.get(k)}
                       for f in g.get("facts", [])])


def compare_groups(provider, policies, external, day, stop, progress, *, draft=None):
    """同一批次同一 R 只产生一条记录。仅独立的模型调用并行，进度与结果在主线程汇总。"""
    _active(stop)
    asof = parse_day(day)
    progress = progress or (lambda _: None)
    groups = [_group(g) for g in external["groups"]]
    check(len({g["code"] for g in groups}) == len(groups), "条款目录存在重复编号，请重新归纳。")
    if not groups:
        return []
    header = {k: external.get(k, "") for k in ("id", "title", "version", "topic", "effective")}
    if external.get("deferActions"):
        header["deferActions"] = True
    documents = _documents(policies, asof)
    for doc, policy in zip(documents, policies, strict=True):
        if policy.get("versionDecision", {}).get("state") == "现行":
            doc["aiVerified"] = True
            doc["关联说明"] = [s["quote"] for s in policy.get("sources", []) if s.get("event") == "context"]
    text_only = not any(d["eligible"] == "现行" for d in documents)
    if draft:
        initial = {r["code"]: r for r in draft}
        for g in groups:
            r = initial[g["code"]]
            g["draft"] = {k: r.get(k, "") for k in ("current", "gap", "advice", "textStatus")}
            if not r.get("textStatus"):
                g["draft"]["status"] = r.get("status", "")
            g["draft"]["references"] = [dict(policy=e["policy"], sid=e["sid"]) for e in r["evidence"]]
    if not documents:
        return [_waiting(g["code"], "尚未选定内部制度。") for g in groups]
    windows = _windows(documents)
    selected = None
    if len(windows) > 1:
        selected = _gather(provider, stop, windows, groups, header, progress)
    result, jobs = {}, []
    for batch in batches(groups, 2 if draft else 4, 17000):
        scope = None if selected is None else set()
        usable = []
        for g in batch:
            code = g["code"]
            if selected is not None:
                if code not in selected:
                    result[code] = _waiting(code, "部分制度未能完成取证，需补全依据后再判断。")
                    continue
                if not selected[code]:
                    result[code] = _waiting(code, "在本批内规中未找到可核实的直接依据。")
                    continue
                scope.update(selected[code])
            usable.append(g)
        if not usable:
            continue
        candidates = _scope(documents, scope)
        if len(dumps(candidates)) + len(dumps(usable)) <= REQUEST_LIMIT:
            jobs.append((candidates, usable))
            continue
        # 合批过长拆成单条；单条仍超限时不能静默截掉事实、期限、例外或其他制度。
        for g in usable:
            code = g["code"]
            candidates = _scope(documents, selected[code] if selected is not None else None)
            if len(dumps(candidates)) + len(dumps(g)) <= REQUEST_LIMIT:
                jobs.append((candidates, [g]))
            else:
                result[code] = _waiting(code, "单条关联原文过长，未截取片段代替整体判断。请调整本批范围。")
    todo = [(provider, stop, docs, header, asof, gs, text_only) for docs, gs in jobs]
    if todo:
        progress(("AI 正在全文查证差异" if draft else "AI 正在对照内外规") + f"，已处理 {len(result)} / {len(groups)} 条")
    for rows in _parallel(provider, stop, _compare, todo):
        result.update(rows)
        progress(("AI 正在全文查证差异" if draft else "AI 正在对照内外规") + f"，已处理 {len(result)} / {len(groups)} 条")
    _active(stop)
    if text_only:
        for row in result.values():
            if "textStatus" not in row:
                row.update(textStatus="依据不足", textLevel="待评估", current=row["reason"], unavailable=True)
    return [result[g["code"]] for g in groups]

