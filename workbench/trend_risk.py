"""Risk is a property of the gap. Coverage, regulatory priority and task progress are independent."""

from __future__ import annotations
from copy import deepcopy
from datetime import date
from hashlib import sha256
from . import planning, reglens, remediation, risk_ai, risk_prompts, focus, row_context, obligations
from .util import check, dumps, now

LEVELS = risk_ai.LEVELS
BASE = {"高": 78, "中": 48, "低": 22}
DEFAULTS = dict(enabled=False, window=90, high=70, medium=40, taskFloor="低", rev=0)
RULE = "trend-v6"
SOURCE = "RegLens 本机模拟库 · 虚构演示"


def settings(st, area=""):
    return dict(
        dict(DEFAULTS, enabled=area in ("trend", "trend-preview", "practice")), **st.get("riskSettings", {})
    )


def validate(values):
    check(isinstance(values, dict), "缺少风险参数。")
    keys = set(DEFAULTS) - {"rev"}
    check(keys.issubset(values), "风险参数不完整。")
    check(type(values["enabled"]) is bool, "请选择是否引入模拟处罚。")
    check(
        all(type(values[k]) is int for k in ("medium", "high", "window"))
        and 1 <= values["medium"] < values["high"] <= 100,
        "分界分须为整数，满足 1 ≤ 中风险 < 高风险 ≤ 100。",
    )
    check(values["window"] in (30, 90, 180), "请选择 30、90 或 180 天。")
    check(values["taskFloor"] in LEVELS, "任务起始等级无效。")
    return {k: values[k] for k in DEFAULTS if k != "rev"}


def observation(asof, feed, window, requested=None):
    """An earlier publication cut-off is explicit. Never shift policy dates or use later disclosures."""
    end = requested or asof
    check(isinstance(end, str) and (end == asof or (
        not feed.error and end == feed.last and end < asof
    )), "处罚资料截止日已变化，请刷新后重新确认观察期。", 409)
    span = reglens.range_for(end, window)
    warning = feed.error
    if not warning and (span["previousStart"] < feed.first or end > feed.last):
        warning = f"模拟库仅覆盖 {feed.first} 至 {feed.last}，未覆盖两个完整观察期"
    if end != asof:
        check(not warning, "所选处罚期间不完整，请重新确认观察期。", 409)
    return span, warning, (date.fromisoformat(asof) - date.fromisoformat(end)).days


def fingerprint(options, feed, trend_end=None):
    # Display preferences do not affect model results.
    return (
        [
            RULE,
            risk_prompts.REVISION,
            feed.revision,
            trend_end,
            options["window"],
            options["high"],
            options["medium"],
            options["taskFloor"],
        ]
        if options.get("enabled")
        else []
    )


def components(trend, usable):
    n, b = trend["current"]["cases"], trend["previous"]["cases"]
    severe = trend["current"]["severe"]
    scale = 12 if n >= 6 else 8 if n >= 3 else 3 if n else 0
    growth = 0
    if n >= 3 and n - b >= 2:
        growth = 10 if not b else 12 if n >= 2 * b else 6
    severity = (8 if n >= 3 else 4) if severe else 0
    return (
        dict(frequency=scale, growth=growth, severity=severity)
        if usable
        else dict(frequency=0, growth=0, severity=0)
    )


def choice(impact, parts, config, usable=True):
    if impact not in BASE:
        return dict(base=None, score=None, level="待评估")
    base = BASE[impact]
    if not usable:
        return dict(base=base, score=None, level=impact)
    score = min(100, base + sum(parts.values()))
    return dict(
        base=base,
        score=score,
        level="高" if score >= config["high"] else "中" if score >= config["medium"] else "低",
    )


def above(level, floor):
    return level in LEVELS and LEVELS.index(level) <= LEVELS.index(floor)


def eligible(row):
    return (
        row.get("status") in remediation.GAPS
        and not row.get("unavailable")
        and not row.get("textStatus")
        and row.get("gap")
        and any(q.get("quote") for q in row.get("evidence", []))
    )


def counts(batch):
    rows = [
        r for r in batch["rows"] if r["status"] in remediation.GAPS and not r.get("focus", {}).get("parent")
    ]
    return {v: sum(r.get("level") == v for r in rows) for v in (*LEVELS, "待评估")}


def _direct(row, batch, patterns):
    """Conservative lexical demo, never infer matches from a regulatory title alone."""
    themes = reglens.scope(row, batch["title"])
    found = [p for p in patterns if themes.get(p["topic"], {}).get("strength") == 2]
    links = [
        dict(
            topic=p["topic"],
            fact=p["fact"],
            controlQuote=max(p["terms"], key=len),
            factQuote=p["fact"],
            ref=p["ref"],
        )
        for p in found
    ]
    terms = list(dict.fromkeys(e["controlQuote"] for e in links))
    return dict(
        links=links,
        reason=(
            "按差距原文中的“" + "、".join(terms) + "”匹配同一业务环节的模拟处罚。"
            if terms
            else "没有查到可直接对应的控制失效。"
        ),
    )


def _baseline(trend, usable, state):
    n = trend["current"]["cases"]
    b = trend["previous"]["cases"]
    if not usable:
        if state in ("未匹配到同类处罚", "观察期内没有同类候选事实"):
            return "观察期完整，本项未匹配到同类处罚，仅按制度差距判断。"
        if state == "关联未通过校验":
            return "同类关联未通过校验，不能据此认定没有相关处罚。本项暂按制度差距判断。"
        return "未取得可比的同类处罚，风险判断依据本项制度差距。"
    if n == 0:
        return "本期未匹配到该类披露，不能据此判定控制已经有效。"
    if n < 3:
        return "本期披露较少，不能据此判断行业趋势。"
    direction = (
        "本期新增同类案件"
        if not b
        else ("同类案件比前期增加" if n > b else "同类案件较前期减少" if n < b else "同类案件与前期持平")
    )
    message = direction + ("，且存在较重处罚" if trend["current"]["severe"] else "")
    return message + "，现有条款缺口仍需处理。" if n < b else message + "，需优先核对同一环节的执行情况。"


def _initial(row, batch, options, feed, span, patterns, provider, answer, prior, unavailable):
    if unavailable:
        matched = dict(links=[], reason=unavailable)
        actor = "不可用"
    elif provider:
        if answer:
            matched = answer
            actor = "AI"
        else:
            matched = dict(links=[], reason="未能核实与该差距直接相关的处罚事实，本次依据条款判断。")
            actor = "未通过校验"
    elif prior.get("matchedBy") == "AI" and prior.get("feedRevision") == feed.revision:
        # Local threshold/window adjustments must not silently replace the model's decisions.
        matched = dict(links=prior["links"], reason=prior["matchReason"],reconsidered=prior.get("reconsidered",False),
                       exclusionPending=prior.get("exclusionPending",False))
        actor = "AI"
    elif prior.get("matchedBy") == "未通过校验" and prior.get("feedRevision") == feed.revision:
        matched = dict(links=[], reason=prior["matchReason"])
        actor = "未通过校验"
    else:
        matched = _direct(row, batch, patterns)
        actor = "本机规则"
    selected = {(l["topic"], l["fact"]) for l in matched["links"]}
    chosen = [p for p in patterns if (p["topic"], p["fact"]) in selected]
    trend = reglens.summarize(chosen, span)
    state = unavailable or (
        "关联未通过校验" if actor == "未通过校验" else "未匹配到同类处罚" if not chosen else "已纳入处罚趋势"
    )
    usable = bool(chosen) and not unavailable
    parts = components(trend, usable)
    return dict(
        source=SOURCE,
        feedRevision=feed.revision,
        state=state,
        usable=usable,
        matchedBy=actor,
        reconsidered=bool(matched.get("reconsidered")),
        exclusionPending=bool(matched.get("exclusionPending")),
        matchReason=risk_ai.match_explanation(matched["reason"], matched["links"]),
        links=matched["links"],
        components=parts,
        trend=trend,
        trendReason=_baseline(trend, usable, state),
        caseRefs=[],
        choices={v: choice(v, parts, options, usable) for v in BASE},
    )


def _finish(row, risk, answer, options, prior, provider):
    if answer:
        risk.update(answer, assessedBy="AI")
    else:
        original = row["baseLevel"]
        if not provider and prior.get("assessedBy") == "AI":
            risk.update(impact=prior["impact"], impactReason=prior["impactReason"], assessedBy="AI")
            if prior["trend"] == risk["trend"] and prior["state"] == risk["state"]:
                risk.update(trendReason=prior["trendReason"], caseRefs=prior["caseRefs"])
        else:
            risk.update(
                impact=original,
                impactReason=row.get("reason") or "沿用原条款影响。",
                assessedBy="AI 回复未通过校验，按原条款影响复算" if provider else "本机规则",
            )
    risk.update(choice(risk["impact"], risk["components"], options, risk["usable"]))
    risk.pop("choices")
    risk["autoHeld"] = not above(risk["level"], options["taskFloor"])
    risk["adjusted"] = risk["level"] != risk["impact"]
    row.update(risk=risk, level=risk["level"])


def evaluate(batch, options, feed, provider=None, flag=None, progress=lambda _: None, *, trend_end=None):
    """Mutate only the detached copy. Commit through portfolio._compare or update()."""
    if not options.get("enabled") or not remediation.allowed(batch) or batch.get("legacy"):
        return
    params = validate(options)
    previous = batch.get("riskConfig") or {}
    if trend_end is None and previous.get("revision") == feed.revision:
        trend_end = previous.get("period", {}).get("end")
    span, unavailable, lag = observation(batch["day"], feed, params["window"], trend_end)
    rows = [r for r in batch["rows"] if eligible(r)]
    check(len({r["id"] for r in rows}) == len(rows), "同一分析批次的差异编号不可重复。")
    progress((unavailable + "，仅核对条款影响") if unavailable else
             f"正在按业务环节筛查截至 {span['end']} 的同类处罚事实")
    all_options = {}
    contextual = {r["id"]: row_context.enrich(r,batch) for r in rows}
    requests = []
    notes = {}
    for r in rows:
        rid = r["id"]
        r.setdefault("baseLevel", r["level"])
        r.setdefault("baseAdvice", r.get("advice", ""))
        r["baseAdvice"] = planning.safe_advice("\n".join(r.get("quotes") or [r["requirement"]]), r["baseAdvice"])
        ctx = risk_ai.context(contextual[rid])
        outer, inner = ctx["externalQuotes"] or [r["requirement"]], ctx["policyQuotes"]
        suggestion = r["baseAdvice"]
        if (obligations.covered_issue(ctx, suggestion) or obligations.proposal_issue(outer, inner, suggestion)
                or obligations.stricter_deadline(outer, inner, suggestion)):
            r["baseAdvice"] = "请保留已核实的控制和更严格的条件，仅修订有直接依据的缺口，具体措施待复核。"
            if r.get("advice") == suggestion:
                r["advice"] = r["baseAdvice"]
        patterns = (
            []
            if unavailable
            else reglens.candidates(
                feed,
                contextual[rid],
                batch["title"],
                span,
                expand=bool(provider or r.get("risk", {}).get("matchedBy") == "AI"),
            )
        )
        all_options[rid] = patterns
        if not patterns:
            notes[rid] = unavailable or "观察期内没有同类候选事实"
        elif provider:
            requests.append(risk_ai.blind(contextual[rid], patterns, batch["title"]))
    if requests:
        progress(f"AI 正在核对 {len(requests)} 项差距与处罚事实的关联")
    link_issues, rate_issues = {}, {}
    answers = risk_ai.relate(provider, flag, requests, progress, failures=link_issues)
    risks = {}
    requests = []
    for r in rows:
        rid = r["id"]
        risk = risks[rid] = _initial(
            r,
            batch,
            params,
            feed,
            span,
            all_options[rid],
            provider,
            answers.get(rid),
            r.get("risk", {}),
            notes.get(rid, ""),
        )
        if rid in link_issues:
            risk["linkIssue"]=link_issues[rid]
        if provider and (risk["usable"] or r["baseLevel"] not in BASE or risk_ai.review_impact(r)):
            requests.append(
                dict(
                    risk_ai.context(contextual[rid], batch["title"]),
                    reviewPath=obligations.critical_path(r),
                    trend=risk_ai.public_trend(risk),
                    choices=risk["choices"],
                )
            )
    if requests:
        progress("AI 正在结合条款影响、近期同类案件变化与处罚力度评定差异风险")
    review_ids = {v["id"] for v in requests}
    ratings = risk_ai.rate(provider, flag, requests, progress, failures=rate_issues)
    for r in rows:
        rid = r["id"]
        prior = r.get("risk", {})
        risk = risks[rid]
        skip = not risk["usable"] and r["baseLevel"] in BASE and rid not in review_ids
        if rid in rate_issues:
            risk["ratingIssue"] = rate_issues[rid]
        if provider and rid in review_ids and rid not in ratings and obligations.critical_path(r):
            risk["pathPending"] = True
        if not risk["usable"] and rid in ratings:
            # Without comparable cases, the model may only reassess the clause impact.
            ratings[rid]["trendReason"] = risk["trendReason"]
        _finish(r, risk, ratings.get(rid), params, prior, None if skip else provider)
        if skip and risk["assessedBy"] == "本机规则":
            risk["assessedBy"] = "沿用原条款影响"
        risk = r["risk"]
        risk["planBy"] = prior.get("planBy") or ("示例计划" if batch.get("demo") else "原差异建议")
        risk["planLevel"] = prior.get("planLevel", r["level"])
        risk["planWindow"] = prior.get("planWindow", params["window"])
        risk["needsReview"] = (risk["planLevel"] != r["level"] or risk["planWindow"] != params["window"]
                               or bool(prior.get("planIssue")))
        if prior.get("planIssue"):
            risk.update(planIssue=prior["planIssue"], autoHeld=True)
    actionable = focus.prioritize(batch, rows, provider, flag, progress)
    if provider and actionable:
        progress("AI 正在按综合等级规划整改步骤、责任部门和验收材料")
        failures = {}
        plans = risk_ai.plan(provider, flag, batch, actionable, progress, failures=failures)
        for r in actionable:
            risk = r["risk"]
            if r["id"] in plans:
                r.update(plans[r["id"]])
                risk.pop("planIssue", None)
                risk.update(planBy="AI", planLevel=r["level"], planWindow=params["window"], needsReview=False,
                            autoHeld=not above(r["level"],params["taskFloor"]))
            else:
                r.pop("actions",None)
                r["advice"] = r["baseAdvice"]
                risk.update(planBy="保留原建议 · AI 计划未通过校验", needsReview=True, autoHeld=True,
                            planIssue=failures.get(r["id"],"未取得可验收的完整计划。"))
    focus.finish(batch)
    if flag:
        flag.guard()
    batch["riskConfig"] = dict(
        params,
        period=span,
        lagDays=lag,
        source=SOURCE,
        revision=feed.revision,
        rule=RULE,
        prompt=risk_prompts.REVISION,
        assessed=now(),
        model=provider.model if provider else previous.get("model", ""),
        warning=unavailable,
    )


def lines(row):
    risk = row.get("risk")
    if not risk:
        return []
    t = risk["trend"]
    period = t["period"]
    result = [
        f"处罚依据　{risk['source']}　{risk['state']}",
        "业务影响　" + row.get("focus", {}).get("consequence", risk["impactReason"]),
    ]
    if risk.get("reconsidered") and risk.get("matchReason"):
        result.append("案例复核　"+risk["matchReason"])
    if risk["usable"]:
        result += [
            f"本期 {period['start']} 至 {period['end']}　{t['current']['cases']} 宗，其中较重 {t['current']['severe']} 宗",
            f"前期 {period['previousStart']} 至 {period['previousEnd']}　{t['previous']['cases']} 宗",
            "本期案例　" + ("、".join(t["current"]["caseIds"][:3]) or "无"),
        ]
    result += ["处罚趋势　" + risk["trendReason"], "建议来源　" + risk["planBy"]]
    if notice := assessment_note(risk):
        result.append("评级说明　" + notice)
    if risk.get("planIssue"):
        result.append("计划待复核　"+risk["planIssue"]+" 未自动派发新任务。")
    elif risk["needsReview"]:
        result.append("本次保留原计划，建议重新研判。")
    return result


def display_config(batch):
    config = batch.get("riskConfig")
    if not config:
        return None
    return {k: config.get(k) for k in ("source", "period", "model", "warning")}


def assessment_note(risk):
    notes=[]
    if "未通过" in risk.get("assessedBy",""):
        notes.append("评级回复未通过校验，本次使用原条款影响" +
                     ("结合可核实的处罚趋势复算。" if risk.get("usable") else "，未使用处罚趋势。"))
    if risk.get("matchedBy")=="未通过校验":
        notes.append("同类关联未通过校验，本次未计入处罚趋势。仍需核对相关案例。")
    if risk.get("exclusionPending"):
        notes.append("有相似案例但排除理由不充分，请核对案例与缺失的具体动作。")
    if risk.get("pathPending"):
        notes.append("存在绕过前置控制的情形，仍需核对该情形的后果和替代措施。")
    return "".join(notes)


def describe(risk):
    """Present earlier analysis records without rewriting their saved findings."""
    out = dict(risk)
    if note := assessment_note(risk):
        out["assessmentNote"] = note
    if "matchReason" in risk:
        out["matchReason"] = risk_ai.match_explanation(risk["matchReason"],risk.get("links",[]))
    if any(tag in risk.get("planIssue","") for tag in ("targetQuote", "covers", "gap ")):
        out["planIssue"] = "计划未能准确对应本项差异的原文。请复核计划归属并重新研判。"
    return out


def display_batch(batch):
    """The browser has no need for thresholds, weights or model prompts."""
    if not batch.get("riskConfig"):
        return batch
    view = {k: v for k, v in batch.items() if k not in ("riskHistory", "signature")}
    view["riskConfig"] = display_config(batch)
    view["rows"] = []
    for raw in batch["rows"]:
        r = {k: v for k, v in raw.items() if k not in ("baseLevel", "baseAdvice", "controlScope", "actions")}
        if raw.get("risk"):
            r["risk"] = {
                k: raw["risk"][k]
                for k in (
                    "source",
                    "usable",
                    "state",
                    "trend",
                    "feedRevision",
                    "impactReason",
                    "matchReason",
                    "trendReason",
                    "caseRefs",
                    "planBy",
                    "needsReview",
                    "planIssue",
                )
                if k in raw["risk"]
            }
            if note := assessment_note(raw["risk"]):
                r["risk"]["assessmentNote"] = note
        if raw.get("focus"):
            r["focus"] = {k: raw["focus"][k] for k in ("kind", "label", "consequence", "parent", "members")}
        view["rows"].append(r)
    return view


def snapshot(st, ref, rev):
    from .portfolio import detail

    current = detail(st, ref)
    check(
        remediation.allowed(current) and not current.get("legacy"),
        "仅可评估目录仍有效、有现行制度依据的正式批次。",
    )
    check(current["rev"] == rev, "分析批次已更新，请刷新页面后重试。", 409)
    return deepcopy(st["matrix"][ref])


def commit(st, batch, expected_rev, *, refresh_plans=False):
    from .portfolio import detail

    old = detail(st, batch["id"])
    check(old["rev"] == expected_rev and remediation.allowed(old), "分析范围已变化，请刷新后重试。", 409)
    # Keep prior grades and evidence so an edited threshold never erases the previous basis.
    previous = dict(
        at=now(),
        config=old.get("riskConfig"),
        rows=[
            {k: r.get(k) for k in ("id", "level", "risk", "advice", "actions")}
            for r in old["rows"]
            if r["status"] in remediation.GAPS
        ],
    )
    batch.setdefault("riskHistory", []).append(previous)
    batch["rev"] = expected_rev + 1
    batch["signature"] = (
        "reviewed-" + sha256(dumps([batch["id"], batch["rev"], batch["riskConfig"]]).encode()).hexdigest()
    )
    st["matrix"][batch["id"]] = batch
    synced = remediation.sync_risk(st, batch, refresh_plans)
    added = remediation.attach(st, batch)
    return dict(id=batch["id"], rev=batch["rev"], created=added + synced, counts=counts(batch))


def apply(service, b):
    """An explicit setting save affects future matches and at most the named batch. No provider calls."""
    with service.lock, service.store.lock:
        check(not service.busy(), "分析进行中，请稍后修改风险参数。", 409)
        prior = settings(service.store.state, service.area)
        check(b.get("rev") == prior["rev"], "风险设置已更新，请刷新页面后重试。", 409)
        opts = dict(validate(b.get("settings")), rev=prior["rev"] + 1)
        ref = b.get("id")
        target = None
        if ref and opts["enabled"]:
            target = snapshot(service.store.state, ref, b.get("batchRev"))
            config = target.get("riskConfig", {})
            if all(config.get(k) == opts[k] for k in ("enabled", "window", "medium", "high", "taskFloor")) and (
                config.get("revision") == service.reglens.revision and config.get("rule") == RULE
            ):
                target = None
            else:
                evaluate(target, opts, service.reglens)
        with service.store.mutate() as st:
            st["riskSettings"] = opts
            response = commit(st, target, b["batchRev"]) if target else {}
        return dict(response, settings=opts)
