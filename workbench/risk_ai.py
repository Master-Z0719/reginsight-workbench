"""Separately validated JSON exchanges. Nothing in this module writes a workspace."""

from __future__ import annotations
import re
from . import bounds, risk_prompts as prompts, reglens, planning, row_context, obligations
from .inference import batches, organized
from .policy_ai import _active, _chat, normalize_actions
from .util import UserError, clean, compact, dumps, source_quote

LEVELS = ("高", "中", "低")
INTERNAL = re.compile(
    r"分界分|(?:风险|判级|筛选|内部|评分)阈值|风险评分|评分规则|权重|综合分|加权得分|加分|打分|模型推理|筛选策略|候选编号|[0-9]+\s*分(?!钟|行)|SIM-\d"
)
ROLES = (
    "业务主管部门",
    "制度管理部门",
    "信息科技部门",
    "合规管理部门",
    "风险管理部门",
    "运营管理部门",
    "档案管理部门",
)
_CORRECTION = {
    "trend-focus": "只合并候选范围内可用同一措施解决的问题。逐项核对编号，不得降低高风险或直接冲突的处理要求。",
    "trend-link": "每行只选本行提供的 ref。逐字核对 controlQuote 与 gap、factQuote 与 fact。没有同类失效时返回空 links。",
    "trend-rate": "只选择有依据的 impact，逐字复制该项 choices 的 level。只引用本期 sample 中的案例编号，趋势理由不列数字或等级。按本行反馈纠正。",
    "trend-plan": "逐项核实 covers 中的编号、部门、整数工期、验收标准与材料，每项工作恰好一个维度。不需要复述缺口原文。不要添加样例之外的字段。",
}


def _short(value, maximum):
    try:
        return clean(value, "回复", maximum)
    except UserError:
        return ""


def _quote(text, value):
    q = source_quote(text, _short(value, 300))
    return q if len(compact(q)) >= 4 else ""


def _exchange(provider, stop, stage, prompt, requests, validate, progress, *, failures=None):
    """Never retry a valid sibling or salvage a partial response as a valid decision."""
    if not requests or provider is None:
        return {}
    _active(stop)
    ids = [v["id"] for v in requests]
    if len(set(ids)) != len(ids):
        raise UserError("差异编号有重复，无法核定风险。")
    result = {}
    for group in batches(requests, {"trend-focus": 6, "trend-plan": 2}.get(stage, 3), 15500):
        pending = [r for r in group if len(dumps(r)) <= 46000]
        if failures is not None:
            for r in group:
                if r not in pending:
                    failures[r["id"]] = "需核对的条款过长，未发送不完整的依据。"
        for attempt in range(2):
            if not pending:
                break
            _active(stop)
            correction = "\n仅纠正本次返回的编号。" + _CORRECTION[stage] if attempt else ""
            try:
                payload = ([dict(r, issues=[failures[r["id"]]]) if r["id"] in failures else r
                            for r in pending] if failures is not None and attempt else pending)
                reply = _chat(provider, stop, prompt + correction, stage=stage, rows=payload)
            except UserError:
                _active(stop)
                if failures is not None:
                    for r in requests:
                        if r["id"] not in result:
                            failures.setdefault(r["id"], "未取得完整的模型回复，请检查连接后重试。")
                # Authentication/service failures must not trigger a retry storm.
                return result
            received = organized(reply, {r["id"] for r in pending}, "id")
            for request in pending:
                value = received.get(request["id"])
                if not value:
                    if failures is not None:
                        failures.setdefault(request["id"], "模型未返回对应编号的唯一完整结果。")
                    continue
                check_req = dict(request,secondLook=True) if attempt and stage=="trend-link" else request
                item = validate(check_req, value, failures) if failures is not None else validate(check_req, value)
                if item is not None:
                    result[request["id"]] = item
                    if failures is not None:
                        failures.pop(request["id"], None)
                elif failures is not None:
                    failures.setdefault(request["id"],"请核对字段、引用范围和本项对应的原文。")
            pending = [v for v in pending if v["id"] not in result]
            if pending and not attempt:
                progress(f"正在复核 {len(pending)} 项未通过引文或输出校验的差异")
    return result


def context(row, regulation=""):
    return dict(
        id=row["id"],
        title=row["title"],
        domain=row.get("domain", ""),
        regulation=regulation,
        requirement=row["requirement"],
        sourceContext=row.get("sourceContext",[]),
        linkedLimits=row.get("linkedLimits",[]),
        coveredControls=row.get("coveredControls",[]),
        externalQuotes=list(dict.fromkeys([*row.get("quotes", []), *([row["basisQuote"]] if row.get("basisQuote") else [])])),
        status=row["status"],
        gap=row["gap"],
        current=row["current"],
        policyQuotes=[v["quote"] for v in row.get("evidence", []) if v.get("quote")],
    )


def blind(row, patterns, regulation=""):
    # Monetary data, names, dates and frequency are intentionally unavailable here.
    fields = ("ref", "topic", "fact", "tags", "causes")
    return dict(context(row, regulation), patterns=[{k: p[k] for k in fields} for p in patterns])


def _close_failures(req):
    """Identify strong negative decisions to challenge. A candidate is never included automatically."""
    gap=reglens.deficiency(req["gap"])
    actions=reglens.actions(gap)
    source="。".join([req.get("title",""),req.get("requirement",""), *req.get("externalQuotes",()),
                      *req.get("sourceContext",())])
    for pattern in req["patterns"]:
        fact=pattern["fact"]
        focus=reglens.affinity(gap,pattern)
        if focus==[] or reglens.action_mismatch(gap,fact):
            continue
        common=obligations._overlap(gap,fact)
        operation=actions & reglens.actions(fact)
        if ((focus and any(len(k)>=3 and k in fact for k in focus)) or len(common)>=2 or
                (operation and (common or obligations._overlap(source,fact)
                                or reglens._relevant_text(source,pattern.get("topic",""),fact)))):
            yield pattern


def _links(req, item, failures=None):
    if set(item) != {"id", "reason", "links"}:
        return
    options = {v["ref"]: v for v in req["patterns"]}
    reason, values = _short(item.get("reason"), 120), item.get("links")
    if not reason or not isinstance(values, list) or len(values) > len(options):
        return
    if INTERNAL.search(reason) or re.search(r"[万亿]元|\d+(?:起|宗|件)|[高低中]风险", reason):
        return
    links = []
    if not values and failures is not None and (similar:=list(_close_failures(req))):
        if not req.get("secondLook"):
            failures[req["id"]]="候选中有相近的失效动作。重新逐条比较对象、失效环节、记录字段和时点。复合案例可以只引用相符部分。若仍排除，请写明具体不相符之处，不要引用临时编号。"
            return
        if (len(reason)<12 or re.search(r"(?<![a-zA-Z0-9])F\d{2,}(?![\da-zA-Z])",reason,re.I)
                or not any(obligations._overlap(reason,pat["fact"]) or obligations._overlap(reason,req["gap"]) for pat in similar)):
            return dict(links=[],reason="复核后仍未给出具体排除依据，未纳入统计。",reconsidered=True,exclusionPending=True)
        return dict(links=[],reason=reason,reconsidered=True)
    controls = reglens.scope(req, req.get("regulation", ""))
    direct = {name for name, d in controls.items() if d["strength"] == 2}
    for v in values:
        if not isinstance(v, dict) or set(v) != {"ref", "controlQuote", "factQuote"}:
            return
        ref = _short(v.get("ref"), 18)
        pattern = options.pop(ref, None)
        if not pattern:
            return
        if direct and pattern["topic"] not in direct and (
                pattern["topic"] in reglens.LEXICON or not reglens._relevant_text(req["gap"],pattern["topic"],pattern["fact"])):
            return
        if reglens.affinity(req["gap"], pattern) == []:
            return
        control, fact = _quote(req["gap"], v.get("controlQuote")), _quote(pattern["fact"], v.get("factQuote"))
        if not control or not fact:
            if failures is not None:
                failures[req["id"]] = "请分别从本项差距和对应处罚事实连续摘录至少四个字，保留限定词和标点。"
            return
        if reglens.action_mismatch(req["gap"],fact):
            return
        if not reglens.gap_excerpt(req["gap"], control):
            return
        if reglens.affinity(control, pattern) == []:
            return
        links.append(
            dict(ref=ref, topic=pattern["topic"], fact=pattern["fact"], controlQuote=control, factQuote=fact)
        )
    return dict(links=links, reason=match_explanation(reason,links))


def match_explanation(reason, links):
    """A temporary candidate alias has no meaning after the comparison request expires."""
    if not re.search(r"(?<![a-zA-Z0-9])F\d{2,}(?![\da-zA-Z])",reason,re.I):
        return reason
    if not links:
        return "本期候选事实未能直接证明同一控制失效，未纳入趋势。"
    basis = list(dict.fromkeys(l["fact"] for l in links))
    return "本次研判引用了以下处罚事实。“"+"”“".join(f.rstrip("。") for f in basis[:2])+"”。"


def relate(provider, flag, requests, progress, *, failures=None):
    return _exchange(provider, flag, "trend-link", prompts.LINK, requests, _links, progress,
                     failures=failures if failures is not None else {})


def public_trend(risk):
    trend = risk["trend"]
    # Only 3 cases cross the provider boundary, full matching lists stay on this computer.
    subset = {k: trend[k] for k in ("period", "change", "direction", "rate", "topics", "sample", "facts")}
    for k in ("current", "previous"):
        subset[k] = {name: v for name, v in trend[k].items() if name != "caseIds"}
    subset.update(
        source=risk["source"],
        state=risk["state"],
        usable=risk["usable"],
        components=risk["components"],
        linkReason=risk["matchReason"],
    )
    if not risk["usable"]:
        subset.update(current=None, previous=None, rate=None, change=None, direction="不作统计")
    return subset


_STAT_NUMBER = re.compile(r"[\d%％]|[万亿]元|[零〇一二两三四五六七八九十百千万亿]+[件宗笔条家倍起例案]")
_STAT_SOURCE = re.compile(r"罚款|处罚|罚单|案例|案件|披露|同比|环比|增幅|案量|前期|本期|罚没|合计被罚")
_ARTICLE_NUMBER = re.compile(r"第([零〇一二两三四五六七八九十百千万\d]+)([条款章节项])")
_OPERATOR = re.compile(r"(?:不足|少于|小于|低于|不到|超过|高于|大于|多于|不超过|不低于|不少于|达到|至多|至少|≤|≥|[<>]=?)$")


def _condition_numbers(req, reason):
    """Only threshold quantities traceable to primary evidence may appear in impact prose."""
    if not _STAT_NUMBER.search(bounds._text(reason)):
        return True
    if _STAT_SOURCE.search(reason):
        return False
    def signature(text, v):
        prefix = _OPERATOR.search(text[:v["start"]])
        op = prefix[0] if prefix else ""
        op = {"不足":"<","少于":"<","低于":"<","小于":"<","不到":"<","高于":">",
              "超过":">","大于":">","多于":">","不少于":"≥","不低于":"≥","至少":"≥",
              "达到":"≥","不超过":"≤","至多":"≤",">=":"≥","<=":"≤"}.get(op,op)
        # Use the full expression first. E.g. 不得低于 and 低于 have opposite meanings.
        op = {"下限":"≥","上限":"≤"}.get(v["op"],v.get("comparator",op))
        if v["unit"]=="%" and not op:
            before=text[:v["start"]]
            if re.search(r"(?:不超过|不得高于|不得超过|不高于)[^,;。%]{1,12}$",before):
                op="≤"
            elif re.search(r"(?:不少于|不得低于|不低于|不得少于)[^,;。%]{1,12}$",before):
                op="≥"
        return v["unit"],v["value"],op
    sources = [*req.get("externalQuotes",[]),*req.get("policyQuotes",[]),*req.get("linkedLimits",[])]
    if not sources:
        return False
    allowed = {signature(bounds._text(q),v) for q in sources for v in bounds.scan(q)}
    # A verified article ordinal is a citation, not a case count. Do not simply
    # strip all ordinals: an invented cross-reference must still be rejected.
    cited={(bounds._number(m[1]),m[2]) for q in sources for m in _ARTICLE_NUMBER.finditer(compact(q))}
    def citation(m):
        return "本条" if (bounds._number(m[1]),m[2]) in cited else m[0]
    reason = _ARTICLE_NUMBER.sub(citation,compact(reason))
    if _ARTICLE_NUMBER.search(reason):
        return False
    normalized = bounds._text(reason)
    residue = normalized
    for v in reversed(bounds.scan(reason)):
        unit,value,op=signature(normalized,v)
        if (unit,value,op) not in allowed:
            if op or not any(u==unit and n==value for u,n,_ in allowed):
                return False
        residue = residue[:v["start"]] + " " + residue[v["end"]:]
    return not _STAT_NUMBER.search(residue)


def review_impact(row):
    """Ask for a second impact judgement when a strong grade has no consequence, or a bypass is understated."""
    if obligations.critical_path(row):
        return True
    gap = row.get("gap","")
    level = row.get("baseLevel",row.get("level"))
    if level == "高":
        return not re.search(r"绕过|绕开|丧失|不可逆|无法恢复|损失|流失|未经.{0,8}(?:执行|确认|授权)|免于|免予|无须|无需|泄露|无法追溯",gap+row.get("reason",""))
    return bool(re.search(r"免予|豁免|免于|自行.{0,10}(?:通过|报送|放行)|可不经|无需.{0,10}即可",gap))


def _rate(req, item, failures=None):
    def reject(reason):
        if failures is not None:
            failures[req["id"]] = reason
        return None
    if set(item) != {"id", "impact", "level", "impactReason", "trendReason", "caseRefs"}:
        return
    impact = item.get("impact")
    if impact not in LEVELS or item.get("level") != req["choices"][impact]["level"]:
        return reject("综合等级须等于本项条款影响对应的可选等级。")
    reasons = [_short(item.get(k), 120) for k in ("impactReason", "trendReason")]
    if not all(reasons) or reasons[0] == reasons[1] or any(INTERNAL.search(s) for s in reasons):
        return
    if issue:=obligations.impact_issue(req,impact,reasons[0]):
        return reject(issue)
    if any(re.search(r"[高中低]风险",s) for s in reasons):
        return reject("理由只写影响、控制和趋势依据，不重复等级。")
    if _STAT_NUMBER.search(bounds._text(reasons[1])) or not _condition_numbers(req,reasons[0]):
        return reject("业务门槛须与直接引文的数值、方向和单位一致。若无法逐字核对，用文字说明条件。趋势理由不写数字或案号。")
    if impact=="高" and re.search(r"时限|超时|延迟|逾期|期限|晚于|迟于",req.get("gap","")) and not re.search(
            r"绕[开过]|尚可|仍可|未经|错误|丧失|来不及|无法|不能再|不可|失效|损失|流失|损害|得不到|脱离|断档|中断|危害|泄露|灭失|未经|失去|未获|缺失|暴露|事后",reasons[0]):
        return reject("仅复述时限差不足以支持高影响。请说明延迟期间具体可发生的后果、已有保护为何不足，或重新评估影响。")
    refs = item.get("caseRefs")
    allowed = {c["id"] for c in req["trend"]["sample"]}
    if (
        not isinstance(refs, list)
        or bool(allowed) != bool(refs)
        or any(not isinstance(v, str) or v not in allowed for v in refs)
    ):
        return reject("仅引用本项本期样例中的案号。有本期样例时至少引用一案，其他情况返回空数组。")
    if len(set(refs)) != len(refs):
        return
    delta = req["trend"]["change"]
    up = re.search(r"增加|新增|上升|上行|升温|增多|走高|翻倍|上扬|增长", reasons[1])
    down = re.search(r"减少|下降|下行|降温|走低|回落|缩减", reasons[1])
    if up and (delta is None or delta <= 0) or down and (delta is None or delta >= 0):
        return reject("案例变化方向与本机统计不符。请按本行的本期与前期数据核对。")
    if "持平" in reasons[1] and delta != 0:
        return
    return dict(impact=impact, impactReason=reasons[0], trendReason=reasons[1], caseRefs=refs)


def rate(provider, flag, requests, progress, *, failures=None):
    return _exchange(provider, flag, "trend-rate", prompts.RATE, requests, _rate, progress, failures=failures)


def _plan(req, item, failures=None):
    """Describe the exact failed constraint for a single repair. Never expose raw model responses."""
    def reject(message):
        if failures is not None:
            failures[req["id"]] = message
        return None

    if not isinstance(item, dict) or set(item) != {"id", "advice", "actions"} or item["id"] != req["id"]:
        return reject("计划须对应当前差异，且只包含编号、修订建议和工作安排。")
    advice = _short(item.get("advice"), 180)
    values = item.get("actions")
    if not advice or not isinstance(values, list) or not 1 <= len(values) <= 4:
        return reject("请提供 180 字以内的修改建议，以及一至四项可独立验收的工作。")
    # Ownership is supplied locally when there is exactly one verified department.
    # Never silently replace another specific department or a named individual.
    allowed = req["departments"] or ROLES
    if len(req["departments"]) == 1 and req.get("departmentSource") in ("条文职责","制度归属"):
        owner = allowed[0]
        bound = []
        for v in values:
            if not isinstance(v,dict):
                return reject("请按任务逐项提供完整的执行字段。")
            proposed = v.get("owner","")
            if isinstance(proposed,str) and "covers" in v:
                name=compact(proposed).removeprefix("本行")
                if (name in ("","按制度归属","条文职责","归口部门","主责部门","责任部门","由系统绑定","按条文职责")
                        or name in ROLES or name.removesuffix("门")==owner.removesuffix("门")):
                    v = dict(v,owner=owner)
            bound.append(v)
        values = bound
    actions = normalize_actions(values)
    if len(actions) != len(values):
        return reject("同一维度只保留一项工作，补齐标题、动作、验收标准和证明材料。")
    requirements = {r["id"]:r for r in [req,*req.get("related",[])]}
    covered = set()
    def grounded(r):
        direct = [*r.get("externalQuotes",[]), *r.get("policyQuotes",[]), *r.get("linkedLimits",[])]
        return "\n".join(direct or [r["requirement"]])
    def periods(s):
        return {(v["unit"],v["value"]) for v in bounds.scan(s)
                if v["unit"] not in ("次","份","人","笔","户")
                and not (v["unit"] in ("项","名","张","件","套","批") and v["op"]=="待定")}
    expected = {"dimension", "title", "owner", "days", "next", "acceptance", "evidence"}
    for action, v in zip(actions, values, strict=True):
        if set(v)-{"covers","targetQuote"} != expected:
            return reject("任务字段不完整或存在额外字段，请逐一核对返回格式。")
        if type(v.get("days")) is not int or not action["days"]:
            return reject("建议工期只填 1 到 365 的整数，不带单位。")
        if any(not isinstance(v[k],str) for k in expected-{"days"}):
            return reject("执行步骤、验收标准和证据等字段须使用文本。")
        if action["owner"] not in allowed:
            return reject("责任部门请从本项提供的部门中选取，优先依据条文明确的执行职责。")
        ids = v.get("covers", [req["id"]])
        if (not isinstance(ids,list) or not ids or not all(isinstance(i,str) and i in requirements for i in ids)
                or len(set(ids)) != len(ids) or any(not compact(requirements[i]["gap"]) for i in ids)):
            return reject("任务归属只能使用当前主项及关联项的编号。")
        if "covers" not in v:
            # Legacy format without a bound reference must still substantiate its quotation.
            if not _quote(req["gap"],v.get("targetQuote")):
                return reject("任务缺少可验证的差异归属，请列出这项工作实际覆盖的输入编号。")
        elif "targetQuote" in v and not isinstance(v["targetQuote"],str):
            return reject("任务引用格式有误，仅需列出覆盖的输入编号。")
        # A valid local reference is authoritative. Never persist a model-supplied quotation.
        target = requirements[ids[0]]["gap"]
        if problem := planning.action_issue(action):
            return reject(problem)
        if planning.repeated([action[k] for k in ("next", "acceptance", "evidence")]):
            return reject("整改动作、验收标准和证明材料重复。验收须说明从何种证据观察到何种结果才算通过。")
        if len(compact(action["acceptance"])) < 7 or re.fullmatch(
                r"(?:已|全部|确认|应当|均|符合|按要求|落实|通过|完成|相关|验收|监管|整改|制度|执行|要求|标准|规定|合格|无误|。|，)+",
                compact(action["acceptance"])):
            return reject("验收过于笼统，请写清可抽查的字段、时点或可观察结果。")
        if planning.edits_external("。".join([action["title"],action["next"],action["acceptance"],advice]),
                                    req.get("regulation",""),req.get("policyTitles",())):
            return reject("不得修改外部监管文件。请指明已提供的内部制度、操作流程或系统控制。")
        action["targetQuote"] = target
        detail = "。".join(action[k] for k in ("next", "acceptance", "title", "evidence"))
        text = advice + "。" + detail
        if INTERNAL.search(text):
            return reject("请去掉内部参数、打分信息或案件编号，仅保留可执行的措施。")
        if (periods(detail)-periods("\n".join(grounded(requirements[i]) for i in ids))
                or periods(advice)-periods("\n".join(grounded(r) for r in requirements.values()))):
            return reject("措施中有未提供的数值或时间单位。请沿用所引原文的单位和计时口径，建议工期单独填写。")
        for i in ids:
            r = requirements[i]
            outer=r.get("externalQuotes") or [r["requirement"]]
            inner=r.get("policyQuotes",[])
            if problem:=obligations.covered_issue(r,text) or obligations.proposal_issue(outer,inner,text):
                return reject(problem)
            if problem:=obligations.stricter_deadline(outer,inner,text):
                return reject(problem)
            if problem:=obligations.stricter_deadline(outer,inner,action["acceptance"],acceptance=True):
                return reject(problem)
            if problem := planning.scope_issue("\n".join([*(r.get("externalQuotes") or [r["requirement"]]),
                                                         *r.get("linkedLimits", [])]),text):
                return reject(problem)
            if "covers" in v:
                # IDs bind sources, not the semantics of an unrelated instruction.
                topic = planning._terms(r["gap"] + " " + r["requirement"] + " " + r.get("title",""))
                if topic and not topic & planning._terms(" ".join(action[k] for k in ("title","next","acceptance"))):
                    return reject("工作内容与所选差异无法对应。请在步骤或验收条件中写清具体对象及措施。")
            if bounds.inspect([dict(quote=q) for q in [*r.get("externalQuotes",[]),*r.get("linkedLimits",[])]],
                              [dict(quote=q) for q in r.get("policyQuotes",[])],
                              dict(status=r.get("status",req["status"]), gap=r["gap"], advice=text)):
                return reject("修订与原文时限、条款方向或现有证据冲突，请保留更严要求并核准例外。")
        if re.search(r"已验收通过|已完成整改|本行已被罚|本行被处罚|SIM-\d", text):
            return reject("不得编造处罚事实、执行结果或验收结论。")
        covered.update(ids)
        action["covers"]=list(ids)
    if set(requirements)-covered:
        return reject("关联项尚未全部覆盖，请列出各项工作覆盖的编号。")
    for i, req_row in requirements.items():
        assigned = [a for a in actions if i in a.get("covers",[req["id"]])]
        if problem := obligations.implementation_issue(req_row,assigned):
            return reject(problem)
        checks = "。".join(a["acceptance"] for a in assigned)
        if problem := planning.acceptance_issue(req_row, checks):
            return reject(problem)
        if problem := planning.boundary_issue(req_row, checks):
            return reject(problem)
    return dict(advice=advice, actions=actions)


def plan(provider, flag, batch, rows, progress, *, failures=None):
    items = []
    for row in rows:
        risk = row["risk"]
        if risk["level"] not in LEVELS:
            continue
        owners, owner_source = planning.owners(batch,row)
        titles = [p["title"] for p in batch["policies"] if p.get("title") and p["id"] in row.get("policies",[])]
        brief = {k: risk[k] for k in ("level", "impactReason", "trendReason", "caseRefs")}
        evidence = public_trend(risk)
        evidence.pop("components", None)
        linked = set(row.get("focus", {}).get("members", []))
        seen = {(compact(row["requirement"]), compact(row["gap"]))}
        related = []
        for x in batch["rows"]:
            if x["id"] not in linked:
                continue
            key = (compact(x["requirement"]), compact(x["gap"]))
            if key not in seen:
                seen.add(key)
                related.append(context(row_context.enrich(x, batch)))
        items.append(dict(context(row_context.enrich(row, batch), batch["title"]), departments=owners, departmentSource=owner_source,
                          policyTitles=titles, related=related, risk=dict(brief, trend=evidence)))
    return _exchange(provider, flag, "trend-plan", prompts.PLAN, items, _plan, progress,
                     failures=failures if failures is not None else {})
