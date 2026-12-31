"""Turn an evidence matrix into distinct issues before recommendations or tasks are made."""

from __future__ import annotations
import re
from collections import defaultdict
from . import risk_ai, risk_prompts, reglens, planning

# Internal review policy. The customer sees the business decision and supporting facts only.
BRIEF_SIZE = 3
COSMETIC = re.compile(
    r"编号格式|统一(?:的)?检查表编号|表单序号|字段排列|称谓差异|排版|格式统一|格式不统一|字段名称|名称不统一|便于检索|编号样式|索引格式|命名规范|表单格式|唯一编号.{0,30}(?:编列|顺序|排列|编码规则)"
)
HARD = re.compile(
    r"逾期|失控|无法(?:追溯|还原|核验|执行|定位)|遗漏检查|缺少审批|超期|不得|禁止|低于|少于|未达到|泄露|未记录|未留存|保存期限|未核实|未按|处理期限|风险预警|跟进责任|复核意见|(?:客户|消费者)权益"
)
LIMIT = re.compile(
    r"[零〇一二三四五六七八九十百千万两\d]+个?(?:工作日|自然日|小时|分钟|天|日|月|周|年|季度|次|万元|元|%|％)|每(?:个工作日|周|月|半年|年|季度|季)|按(?:年|月|季|周)|当天|当日|次日|次月|至少|不得|仅限|不适用|除外|豁免|以内|起算"
)
# Anchor a comparison to the external scope even where the extraction left some structured fields blank.
SCOPE_WORDS = re.compile(
    r"个人(?:经营性?|住房|消费|汽车)?贷款|企业贷款|公司贷款|对公贷款|经营性贷款|流动资金贷款|固定资产贷款|住房按揭|信用卡|信用贷款|担保贷款|小微企业|高风险客户|一般客户|正常类|关注类|不良类|逾期贷款|贷前|贷中|贷后|总行|分行|支行|首次|定期|临时|产品[一二三四五六七八九十甲乙丙丁A-Za-z\d]+"
)
ARTIFACT = re.compile(
    r"检查表|审批记录|核查报告|系统日志|操作日志|会议纪要|纸质回执|电子回执|送达回执|合同原件|复核记录|签收记录|影像资料"
)
EXCEPTION = re.compile(r"(?:除非|但仅|仅限|除外|不适用|豁免|除[^，。；]{1,20}外)[^，。；]{0,25}")
PROCESS = re.compile(
    r"阈值|分界分|评分|权重|加[分权]|得分|综合分|打分|模型推理|筛选策略|候选编号|[0-9]+\s*分(?!钟|行)|SIM-\d"
)
KIND = {"action": "需处理", "watch": "建议关注", "merged": "已合并", "review": "待复核"}


def notice(row):
    text = reglens.deficiency(row["gap"])
    return (
        (row["level"] == "低" or row["level"] == "中" and COSMETIC.search(text))
        and row["status"] == "部分满足"
        and not HARD.search(text)
    )


def cosmetic(row):
    return bool(notice(row) and COSMETIC.search(reglens.deficiency(row["gap"])))


def _norm(s):
    return re.sub(r"[\s、，,。；：！《》“”]", "", re.sub(r"^第[一二三四五六七八九十百零\d]+条", "", s))


def _order(r):
    k = r["risk"]
    return (
        {"高": 0, "中": 1, "低": 2}.get(r["level"], 3),
        r.get("focus", {}).get("priority") != "优先",
        -(k.get("score") or k.get("base") or 0),
        r["id"],
    )


def _scope(row):
    anchors = row.get("controlScope", {})
    text = "。".join([row.get("title", ""), row["requirement"], *row.get("quotes", []), row["gap"]])
    return (
        tuple(sorted(row.get("policies", []))),
        tuple(tuple(sorted(anchors.get(k, []))) for k in ("subject", "condition", "deadline", "target")),
        tuple(tuple(sorted(set(p.findall(text)))) for p in (LIMIT, SCOPE_WORDS, ARTIFACT, EXCEPTION)),
        _norm(row.get("domain", "")),
        row["level"],
        row["status"],
    )


def _key(r):
    return (
        _scope(r),
        _norm(r["gap"]),
        _norm(r["requirement"]),
        _norm(r.get("current", "")),
        tuple(sorted((v.get("policy", ""), v.get("sid", ""), v.get("quote", "")) for v in r["evidence"])),
    )


def _grams(s):
    text = _norm(s)
    return {text[i : i + 2] for i in range(len(text) - 1)}


def _near(row, other):
    # Shared penalty categories alone never establish duplicate controls.
    if _scope(row) != _scope(other):
        return False
    if {v.get("policy") for v in row["evidence"]} != {v.get("policy") for v in other["evidence"]}:
        return False
    a, b = reglens.deficiency(row["gap"]), reglens.deficiency(other["gap"])
    m, n = reglens.scope(row, row.get("domain", "")), reglens.scope(other, other.get("domain", ""))
    if m and n and not (m.keys() & n.keys()):
        return False

    def facets(text):
        return {
            (t, i)
            for t, options in reglens.FACETS.items()
            for i, (terms, _) in enumerate(options)
            if any(term in text for term in terms)
        }

    fa, fb = facets(a), facets(b)
    if fa != fb:
        return False
    if set(re.findall(r"\d+", a)) != set(re.findall(r"\d+", b)):
        return False
    ga, gb = _grams(a), _grams(b)
    return bool((fa or len(ga & gb) >= 3) and len(ga & gb) / max(1, min(len(ga), len(gb))) >= 0.38)


def _validate(req, item):
    if set(item)-{"targetQuote"} != {"id", "decision", "parent", "priority", "consequence", "suggestion"} or item["id"] != req["id"]:
        return
    if item["decision"] not in ("处理", "合并", "关注") or item["priority"] not in ("优先", "常规"):
        return
    quote = risk_ai._quote(req["gap"],item["targetQuote"]) if "targetQuote" in item else req["gap"]
    impact = risk_ai._short(item["consequence"], 80)
    if (
        not quote
        or not impact
        or PROCESS.search(impact)
        or re.search(r"\d+\s*(宗|件|万|%|％)|本行已被罚|已经受罚", impact)
    ):
        return
    if not isinstance(item["parent"], str) or not isinstance(item["suggestion"], str):
        return
    parent = item["parent"]
    if item["decision"] == "合并":
        if parent not in {v["id"] for v in req["peers"]}:
            return
    elif parent:
        return
    suggestion = risk_ai._short(item["suggestion"], 100)
    if item["decision"] == "关注":
        if not req["canWatch"] or not suggestion or PROCESS.search(suggestion) or item["priority"] == "优先":
            return
        if any(v not in req["requirement"] + req["gap"] for v in LIMIT.findall(suggestion)):
            return
    elif item["suggestion"]:
        return
    return dict(item, targetQuote=quote, consequence=impact, suggestion=suggestion)


def _request(r, peers, title):
    k = r["risk"]
    t = k["trend"]
    comparative = (
        dict(
            days=t["period"]["days"],
            current=t["current"]["cases"],
            previous=t["previous"]["cases"],
            serious=t["current"]["severe"],
            topics=t["topics"],
        )
        if k["usable"]
        else None
    )
    return dict(
        risk_ai.context(r, title),
        level=r["level"],
        impactReason=k["impactReason"],
        recent=comparative,
        canWatch=bool(notice(r)),
        peers=[{k: v[k] for k in ("id", "requirement", "current", "gap")} for v in peers],
    )


def prioritize(batch, rows, provider, flag, progress):
    """Group confirmed duplicates before planning. Uncertain matches stay separate and auditable."""
    canonical = {}
    exact = {}
    amendments = defaultdict(list)
    common_bounds = defaultdict(list)
    same_edit = {}
    pool = defaultdict(list)
    requests = []
    by_id = {v["id"]: v for v in rows}
    for r in rows:
        r.pop("focus", None)
    ordered = sorted(rows, key=_order)
    for r in ordered:
        key = _key(r)
        if key in canonical:
            exact[r["id"]] = canonical[key]
            continue
        canonical[key] = r["id"]
        conflict=planning.conflict_key(r)
        if conflict and r["level"] in risk_ai.LEVELS and not cosmetic(r):
            same=next((p for p in common_bounds[conflict] if planning.inherited_limit(r,p)
                       and planning.owners(batch,r)[0]==planning.owners(batch,p)[0]),None)
            if same:
                same_edit[r["id"]]=same["id"]
                continue
        edit = planning.amendment_key(r)
        if edit and r["level"] in risk_ai.LEVELS and not cosmetic(r):
            same = next((p for p in amendments[edit] if planning.common_repair(r,p)), None)
            if same:
                same_edit[r["id"]] = same["id"]
                continue
            amendments[edit].append(r)
        if conflict and r["level"] in risk_ai.LEVELS and not cosmetic(r):
            common_bounds[conflict].append(r)
        if not provider or r["level"] not in risk_ai.LEVELS:
            continue
        candidates = pool[_scope(r)]
        nearby = []
        for peer in candidates:
            if _near(r, peer):
                nearby.append(peer)
            if len(nearby) == 4:
                break
        requests.append(_request(r, nearby, batch["title"]))
        candidates.append(r)
    if requests:
        progress("AI 正在筛选重要问题，归并可由同一次整改解决的差异")
    decisions = risk_ai._exchange(
        provider, flag, "trend-focus", risk_prompts.FOCUS, requests, _validate, progress
    )
    roots = []
    locked_roots = set(same_edit.values())
    for r in ordered:
        k = r["risk"]
        rid = r["id"]
        d = decisions.get(rid, {})
        chosen = d.get("decision")
        parent = exact.get(rid) or same_edit.get(rid) or d.get("parent") or ""
        if rid in locked_roots:
            parent = ""
            chosen = "处理"
        if parent and by_id[parent]["focus"]["parent"]:
            # Identical records can follow their canonical one. Never merge by transitive similarity.
            parent = by_id[parent]["focus"]["parent"] if rid in exact else ""
        if parent and by_id[parent]["focus"]["kind"] == "watch" and not notice(r):
            parent = ""
        if parent:
            kind = "merged"
            by_id[parent]["focus"]["members"].append(rid)
        elif r["level"] not in risk_ai.LEVELS:
            kind = "review"
        elif chosen == "关注" or (not d and cosmetic(r)):
            kind = "watch"
        else:
            kind = "action"
        fallback = "优先" if r["level"] == "高" or r["status"] == "未满足" else "常规"
        r["focus"] = dict(
            kind=kind,
            label=KIND[kind],
            parent=parent,
            members=[],
            priority=d.get("priority", fallback),
            consequence=d.get("consequence") or k["impactReason"],
            origin="AI" if d else "同文归并" if rid in exact else "同项修订" if rid in same_edit else "本机",
        )
        if kind != "action":
            k["autoHeld"] = True
            r.pop("actions", None)
            if kind == "watch" and d.get("suggestion"):
                r["advice"] = d["suggestion"]
                k.update(planBy="AI", needsReview=False)
        if not parent:
            roots.append(r)
    actions = sorted((r for r in roots if r["focus"]["kind"] == "action"), key=_order)
    watch = sorted((r for r in roots if r["focus"]["kind"] == "watch"), key=_order)
    review = [r for r in roots if r["focus"]["kind"] == "review"]

    def ids(items):
        return [r["id"] for r in items]

    picked = [r for r in actions if r["level"] == "高" or r["focus"]["priority"] == "优先"]
    if not picked:
        picked = actions or watch or review
    batch["focusSummary"] = dict(
        featured=ids(picked[:BRIEF_SIZE]),
        ordered=ids(actions + watch + review),
        actionCount=len(actions),
        watchCount=len(watch),
        reviewCount=len(review),
        mergedCount=len(rows) - len(roots),
    )
    return actions


def finish(batch):
    by_id = {r["id"]: r for r in batch["rows"]}
    for r in batch["rows"]:
        root = r.get("focus", {}).get("parent")
        if root:
            r["advice"] = "与 " + root + " 一并处理。" + by_id[root]["advice"]
            r["risk"]["planBy"] = by_id[root]["risk"]["planBy"]
            r["risk"]["needsReview"] = by_id[root]["risk"]["needsReview"]
            if by_id[root]["risk"].get("planIssue"):
                r["risk"]["planIssue"] = by_id[root]["risk"]["planIssue"]
    f = batch["focusSummary"]
    roots = [by_id[k] for k in f["ordered"]]
    for r in roots:
        if r.get("risk",{}).get("planIssue") and r["focus"]["kind"] == "action":
            r["focus"].update(kind="review",label="计划待复核")
    f.update(actionCount=sum(r["focus"]["kind"]=="action" for r in roots),
             reviewCount=sum(r["focus"]["kind"]=="review" for r in roots))
