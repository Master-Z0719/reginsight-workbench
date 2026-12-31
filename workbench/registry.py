"""外规清单、版本与人工核对统计。保留原件和分析时点，目录字段可独立校正。"""

from __future__ import annotations

import copy
import difflib
import re
from collections import Counter, OrderedDict
from datetime import date
from html import escape
from io import BytesIO
from urllib.parse import quote as urlquote
from zipfile import ZIP_DEFLATED, ZipFile

from .assurance import assess, source_check
from .business import LIMIT, brief, compose
from .documents import KINDS, doc_summary
from .source import outline
from .util import check, clean, compact, day, now, uid

METADATA = {
    "title": ("外规名称", 160),
    "issuer": ("发布机构", 130),
    "number": ("文号", 120),
    "topic": ("业务领域", 100),
    "version": ("版本名称", 50),
    "series": ("归档名称", 160),
}
FIELDS = (*METADATA, "date", "effective", "until", "status")
POLICY_FIELDS = frozenset(FIELDS) - {"series"}
POLICY_BASIS = frozenset({"title", "version", "status", "effective", "until"})


def needs_review(g):
    # 仅标题、无提示的参考段不强制签认。核过的段继续计入分母。
    return bool(
        g.get("items")
        or g.get("decision")
        or g.get("decisions")
        or g.get("audit", {}).get("notes")
        or g["status"] in ("未处理", "待确认", "失败", "适用")
    )


def review_counts(case):
    if not case:
        return None
    rows = [g for g in case["coverage"] if needs_review(g)]
    done = sum(g.get("decision") == "confirmed" and not g.get("audit", {}).get("open") for g in rows)
    checks = case.get("audit", {})
    statuses = Counter(m["status"] for m in case["matches"])
    return dict(
        total=len(rows),
        checked=done,
        remaining=len(rows) - done,
        missing=checks.get("missing", 0),
        needs=checks.get("needs", 0),
        blocked=checks.get("blocked", 0),
        deferred=sum(v.get("kind") == "later" for g in rows for v in g.get("decisions", {}).values()),
        gaps=statuses["部分覆盖"] + statuses["冲突"],
        proof=statuses["待补证"],
        reviewed=sum(bool(m["reviewed"]) for m in case["matches"]),
        compared=len(case["matches"]),
        pendingMatch=statuses["待复核"],
        rev=case["rev"],
    )


def edition(d):
    v = d.get("version", "")
    return (
        (d.get("readout") or {}).get("edition") or d.get("date") or d.get("created", "")[:10]
        if re.match(r"^导入-[a-f0-9]{8,}$", v)
        else v
    )


def series(d):
    if d.get("series"):
        return "手动/" + compact(d["series"]).casefold()
    name = re.sub(r"^(?:外规|虚拟外规|监管文件)[－\-—_ ]+", "", d["title"]).strip("《》 ")
    name = re.sub(
        r"[\s_－\-]*(?:[（(【\[]\s*(?:(?:19|20)\d\d年?(?:\d{1,2}月?)?)?(?:修订|修正|修订版|试行版|新修订|更新|版|新版本|旧版|新版|第?\d+版|[Vv]\d+(?:\.\d+)*)?\s*[）)】\]]|[Vv]\d+(?:\.\d+)*|(?:19|20)\d\d年?(?:修订|修正|版))$",
        "",
        name,
    )
    return "自动/" + compact(d.get("issuer", "")) + "/" + compact(name).strip("《》").casefold()


def effective_status(d, today):
    status = d.get("status") or "待核实"
    start = d.get("effective", "")
    end = d.get("until", "")
    if status == "草案":
        return "草案", None
    if status == "已失效" or (end and end <= today):
        return "已失效", None
    if start and start > today:
        days = (date.fromisoformat(start) - date.fromisoformat(today)).days
        return ("即将生效" if days <= 30 else "尚未生效"), days
    return ("现行有效" if status == "现行" else "待核实"), None


def entry(d, st, today):
    row = doc_summary(d)
    row.pop("edits", None)
    r = d.get("reading") or {}
    c = st["cases"].get(r.get("record"))
    from .thematic import available
    analysis = available(d, c)
    if analysis and analysis["total"]:
        row["themeCount"] = len(analysis["groups"])
        row["themeTotal"] = analysis["total"]
    status, days = effective_status(d, today)
    row.update(
        seriesKey=series(d),
        displayVersion=edition(d),
        effectStatus=status,
        daysUntil=days,
        metaRev=d.get("metaRev", 0),
        review=review_counts(c),
    )
    return row


def inventory(store):
    st = store.state
    today = date.today().isoformat()
    return [
        entry(d, st, today) if d["module"] == "external" else doc_summary(d)
        for d in reversed(list(st["files"].values()))
    ]


def external(st, ref):
    d = st["files"].get(ref) if isinstance(ref, str) else None
    check(d and d["module"] == "external", "找不到所选外规，请刷新清单。", 404)
    return d


def selection(st, ids, limit=LIMIT):
    check(
        isinstance(ids, list)
        and 1 <= len(ids) <= limit
        and all(isinstance(i, str) for i in ids)
        and len(set(ids)) == len(ids),
        f"请选择 1 至 {limit} 份不同的外规。",
    )
    return [external(st, k) for k in ids]


def update_metadata(store, b, *, internal=False):
    """只改目录字段。内规和外规各自检查所属中心，原件和历史结果保留。"""
    values = b.get("fields")
    allowed = POLICY_FIELDS if internal else set(FIELDS)
    check(isinstance(values, dict) and values and set(values) <= allowed, "请核对待修改字段。")
    with store.mutate() as st:
        if internal:
            ref = b.get("id")
            d = st["files"].get(ref) if isinstance(ref, str) else None
            check(d and d["module"] == "internal", "找不到这份制度，请刷新清单。", 404)
            check(not d.get("sample"), "教学示例的登记信息不可修改。")
        else:
            d = external(st, b.get("id"))
        check(d.get("metaRev", 0) == b.get("rev"), "目录信息已更新，请刷新后重试。", 409)
        check(
            (d.get("reading") or {}).get("state") not in ("queued", "running", "stopping"),
            "该文件正在解读，结束后可校正。",
            409,
        )
        before = {k: d.get(k, "") for k in FIELDS}
        for k, v in values.items():
            if k in METADATA:
                label, size = METADATA[k]
                if internal:
                    label = {"title": "制度名称", "issuer": "责任部门", "topic": "业务标签"}.get(k, label)
                d[k] = clean(v, label, size, k not in ("title", "version"))
                check("\n" not in d[k] and "\r" not in d[k], label + "不能包含换行。")
            elif k == "status":
                check(isinstance(v, str) and v in KINDS, "请选择资料状态。")
                d[k] = v
            else:
                d[k] = day(v, True)
        check(
            not d.get("until") or not d.get("effective") or d["effective"] < d["until"],
            "失效日期应晚于生效日期。",
        )
        check(
            not any(
                x["id"] != d["id"]
                and x["module"] == d["module"]
                and x["title"] == d["title"]
                and x["version"] == d["version"]
                for x in st["files"].values()
            ),
            "已有相同名称和版本，请核对版本名称。",
            409,
        )
        changes = {k: [before[k], d.get(k, "")] for k in FIELDS if d.get(k, "") != before[k]}
        if changes:
            basis_changed = internal and not POLICY_BASIS.isdisjoint(changes)
            check(not (basis_changed and d.get("verification")), "已核实的版本依据不可覆盖，请另行登记版本。")
            d["metaRev"] = d.get("metaRev", 0) + 1
            d.setdefault("edits", []).append(dict(at=now(), changes=changes))
            d["manualFields"] = sorted(set(d.get("manualFields", [])) | set(changes))
            from .source import classify_text

            d.update(classify_text(d))
            if internal:
                if basis_changed:
                    d["policyRev"] = d.get("policyRev", 0) + 1
                    st.get("policyProfiles", {}).pop(d["id"], None)
                return doc_summary(d)
            # 通知针对客户看过的那一版。只改目录也可能改变适用范围和生效日。
            for sub in st.get("watch", []):
                if d["id"] in sub.get("seen", ()):
                    sub["seen"].remove(d["id"])
            st["watchRev"] = st.get("watchRev", 0) + 1
        return doc_summary(d) if internal else entry(d, st, date.today().isoformat())


def register_policy_version(store, b):
    """同一份内规原件另登记版本。保持历史证据、文件状态和原始字节不变。"""
    import hashlib

    check(isinstance(b.get("id"), str), "请选择要核实的内规。")
    check(b.get("confirm") is True, "请核对内规原件和版本依据后再登记。")
    version = clean(b.get("version"), "核实后的版本名称", 50)
    start = day(b.get("effective"))
    end = day(b.get("until"), True)
    check(not end or end > start, "失效日应晚于生效日。")
    reviewer = clean(b.get("reviewer"), "核实人或团队", 70)
    basis = clean(b.get("basis"), "版本依据", 400)
    with store.lock:
        doc = store.doc(b["id"])
        check(not doc.get("sample"), "教学内规不能登记为已核实版本。")
        check(doc["version"] != version, "请填写新的版本名称，旧版本将保留。")
        _, data = store.original(doc["id"])
        check(hashlib.sha256(data).hexdigest() == doc["digest"], "内规原件校验未通过，请重新导入。")
        stamp = now()
        verification = dict(fromVersion=doc["version"], reviewer=reviewer, basis=basis, at=stamp)
        # 新登记不代替用户将材料绑定到旧的项目或任务。
        doc.update(
            id=uid("D"),
            version=version,
            created=stamp,
            status="现行",
            effective=start,
            until=end,
            verification=verification,
            project="",
            linkedTask="",
            policyGroup=doc.get("policyGroup") or doc["id"],
        )
        return store.add(doc, data)


def articles(doc):
    mapping = OrderedDict()
    seen = Counter()
    last = None
    for part in outline(doc):
        label = part["path"].removesuffix(" 分段")
        if not re.match(r"^(?:第.+条|[0-9一二三四五六七八九十百千]+、)", label):
            label = "其他正文"
        current = (label, part.get("chapter", ""))
        if current != last:
            seen[label] += 1
            key = label if seen[label] == 1 else f"{label}（第 {seen[label]} 处）"
            last = current
        mapping.setdefault(key, []).append(part)
    return {
        k: dict(text="\n".join(r["text"] for r in rows), loc=rows[0]["loc"], sid=rows[0]["sid"])
        for k, rows in mapping.items()
    }


def diff_versions(store, b):
    st = store.state
    old, new = selection(st, [b.get("before"), b.get("after")])
    check(series(old) == series(new), "这两份文件未归在同一法规下，请先核对归档名称。")
    a, b = articles(old), articles(new)
    rows = []
    for key in dict.fromkeys([*a, *b]):
        left, right = a.get(key), b.get(key)
        state = (
            "新增"
            if not left
            else "删除"
            if not right
            else "未变"
            if compact(left["text"]) == compact(right["text"])
            else "修订"
        )
        spans = []
        if state == "修订" and max(len(left["text"]), len(right["text"])) <= 4500:
            l, r = left["text"], right["text"]
            for op, x, y, u, v in difflib.SequenceMatcher(a=l, b=r, autojunk=True).get_opcodes():
                spans.append([op, l[x:y], r[u:v]])
        rows.append(dict(label=key, before=left, after=right, state=state, spans=spans))
    return dict(
        rows=rows,
        summary=dict(Counter(row["state"] for row in rows)),
        metadata={
            k: [old.get(k, ""), new.get(k, "")] for k in FIELDS if old.get(k, "") != new.get(k, "")
        },
    )


def follows(rule, d):
    if rule["issuer"] and rule["issuer"] not in d.get("issuer", ""):
        return False
    return not rule["topic"] or any(
        rule["topic"].casefold() in d.get(k, "").casefold() for k in ("title", "topic", "summary")
    )


def subscriptions(st, feed_rows=()):
    out = []
    for rule in st.get("watch", []):
        hits = [
            d["id"]
            for d in st["files"].values()
            if d["module"] == "external" and d["id"] not in rule.get("seen", []) and follows(rule, d)
        ]
        alerts = []
        if rule.get("includePack"):
            seen = set(rule.get("seenPack", []))
            alerts = [
                {k: d[k] for k in ("key", "title", "version")}
                for d in feed_rows
                if not d["imported"] and d["key"] not in seen and follows(rule, d)
            ]
        out.append(
            {
                **{k: rule[k] for k in ("id", "issuer", "topic")},
                "hits": hits,
                "alerts": alerts,
                "includePack": bool(rule.get("includePack")),
            }
        )
    return out


def watch(store, b, pack_path=None):
    from .pack import catalog

    feed = []
    with store.mutate() as st:
        rules = st.setdefault("watch", [])
        op = b.get("op")
        if op == "subscribe":
            issuer = clean(b.get("issuer", ""), "机构", 130, True)
            topic = clean(b.get("topic", ""), "业务", 80, True)
            check(issuer or topic, "请填写机构或业务关键词。")
            check(
                len(rules) < 40
                and not any(r["issuer"] == issuer and r["topic"] == topic for r in rules),
                "订阅重复或超过 40 条。",
            )
            include = b.get("includePack") is True
            if include:
                feed = catalog(pack_path, st)
            rules.append(
                dict(id=uid("S"), issuer=issuer, topic=topic, seen=[], includePack=include, seenPack=[])
            )
        else:
            r = next((r for r in rules if r["id"] == b.get("id")), None)
            check(r and op in ("read", "delete"), "没有找到对应订阅。")
            if op == "read":
                if r.get("includePack"):
                    feed = catalog(pack_path, st)
                live = next(x for x in subscriptions(st, feed) if x["id"] == r["id"])
                alerts = [item["key"] for item in live["alerts"]]
                check(b.get("alertKeys", []) == alerts, "资料库版本已更新，请重新打开提醒。", 409)
                hits = live["hits"]
                check(
                    b.get("rev", st.get("watchRev", 0)) == st.get("watchRev", 0),
                    "订阅记录或文件已更新，请重新打开提醒。",
                    409,
                )
                check(b.get("hits") == hits, "提醒已更新，请重新查看。", 409)
                r["seen"] += hits
                if alerts:
                    r["seenPack"] = list(dict.fromkeys(r.get("seenPack", []) + alerts))[-2000:]
            else:
                rules.remove(r)
        st["watchRev"] = st.get("watchRev", 0) + 1
        return subscriptions(st, feed)


def special_analysis(service, b):
    """把已完成解读的条款按来源复制到新专项。只拼接相同版本的真实内容，不重跑模型。"""
    from .extract import group
    from .signals import normalize
    from .topics import search_terms

    check(service.wiki.local, "此入口用于外规中心已导入的本机资料。")
    picked = service.offer(b) if b.get("ticket") else None
    with service.store.lock:
        st = service.store.state
        docs = selection(st, b.get("ids"))
        check(
            len({series(d) for d in docs}) == len(docs),
            "每部法规请选择一个版本，历次版本请用版本对比。",
        )
        info = picked or b
        topic = clean(info.get("topic"), "专项名称", 60)
        role = clean(info.get("role"), "适用主体", 100)
        as_of = day(info.get("day") or date.today().isoformat())
        initiative = clean(b.get("initiative", ""), "项目", 48, True)
        if initiative:
            service.store.initiative(initiative)
        sources = {}
        rows = []
        terms = search_terms(topic) or [normalize(topic)]
        for d in docs:
            c = st["cases"].get((d.get("reading") or {}).get("record"))
            check(
                c and c["reg"]["id"] == d["id"] and c["reg"].get("identity") == d["digest"],
                "请先完成所选外规的解读，再加入专项。",
            )
            sources[d["id"]] = c
            record = service.wiki.read(d["id"], d["version"], d["digest"])
            rows.append(dict(brief(record, terms), warnings=source_check(record, as_of)))
        if picked:
            selected = {r["id"]: r for r in picked["rows"]}
            for r in rows:
                prior = selected.get(r["id"])
                check(
                    prior
                    and all(
                        prior.get(k) == r.get(k)
                        for k in (
                            "version",
                            "digest",
                            "title",
                            "issuer",
                            "number",
                            "status",
                            "effective",
                            "date",
                            "until",
                            "metaRev",
                        )
                    ),
                    "外规目录或原文已变化，请重新按业务检索。",
                    409,
                )
            offer = {k: v for k, v in picked.items() if k != "expires"}
        else:
            offer = dict(
                topic=topic,
                role=role,
                scope="",
                day=as_of,
                rows=rows,
                terms=terms,
                extra="",
                found=sum(r["suggested"] for r in rows),
                literal=sum(r["literal"] for r in rows),
                scanned=len(rows),
                rejected=[],
                catalogCount=len(rows),
                partial=False,
                source=service.wiki.label,
                basis="外规清单勾选",
            )
        c = compose(service.wiki, offer, b["ids"])
        service.assign_project(
            c,
            dict(
                initiative=initiative, businessName=topic, pendingInternal=b.get("pendingInternal", [])
            ),
        )
        bykey = {r["docKey"]: r["id"] for r in c["reg"]["documents"]}
        previous = {key: {g["sid"]: g for g in old["coverage"]} for key, old in sources.items()}
        originals = {key: {p["sid"]: p for p in old["reg"]["parts"]} for key, old in sources.items()}
        for p in c["reg"]["parts"]:
            key = bykey[p["docKey"]]
            g = previous[key].get(p["origin"])
            check(
                g and originals[key][p["origin"]]["text"] == p["text"],
                "原文结构已更新，请重新核对版本。",
                409,
            )
            items = copy.deepcopy(g["items"])
            for t in items:
                for name in ("approved", "selected", "otherSources", "checkKey", "focused", "reading"):
                    t.pop(name, None)
            row = group(p["sid"], g["status"], g["reason"], items, g["method"])
            if g.get("errors"):
                row["errors"] = copy.deepcopy(g["errors"])
            c["coverage"].append(row)
        c.update(
            mode="ai" if all(x["mode"] == "ai" for x in sources.values()) else "local",
            model="复用已有解读",
            reuseNote="沿用各文件已保存的要求与原文。业务范围和版本以本次项目为准，需重新确认适用性与对照结论。",
            inputsUsed=[{"id": x["id"], "rev": x["rev"]} for x in sources.values()],
        )
        return service.store.write(assess(c))


def related_studies(st, d):
    """同一外规的其他分析。专项中只统计来源确实属于这份文件的要求。"""
    current = (d.get("reading") or {}).get("record")
    rows = []
    for c in reversed(list(st["cases"].values())):
        if c["id"] == current or c.get("externalSnapshot"):
            continue
        reg = c["reg"]
        documents = reg.get("documents", [reg])
        source = next((x for x in documents if x["id"] == d["id"]), None)
        if not source:
            continue
        sids = {p["sid"] for p in reg["parts"] if p.get("docKey") == source.get("docKey")}
        items = {item["id"] for g in c["coverage"] if g["sid"] in sids for item in g["items"]}
        statuses = Counter(m["status"] for m in c["matches"] if m["id"] in items)
        rows.append(
            dict(
                id=c["id"],
                title=reg["title"],
                business=c.get("businessName", ""),
                role=c["role"],
                day=c["day"],
                updated=c["updated"],
                documents=len(documents),
                tasks=len(items),
                compared=sum(statuses.values()),
                proof=statuses["待补证"],
                gaps=statuses["部分覆盖"] + statuses["冲突"],
                pending=statuses["待复核"],
            )
        )
    return sorted(rows, key=lambda row: row["updated"], reverse=True)


def impact(store, b):
    """以可复查的正文引用、实际对照和业务标签区分直接影响与候选关联。"""
    from .source import reference_hits

    st = store.state
    d = external(st, b.get("id"))
    case = st["cases"].get((d.get("reading") or {}).get("record"))
    byref = {}
    direct = reference_hits(d, st)
    for r in direct:
        byref[r["id"]] = dict(r, kind="本文件引用")
    for other in st["files"].values():
        if other["module"] != "external" or d["id"] == other["id"]:
            continue
        if series(d) == series(other):
            continue
        link = next(iter(reference_hits(other, dict(files={d["id"]: d}))), None)
        common = sorted(set(d.get("tags", [])) & set(other.get("tags", [])))
        if link:
            byref[other["id"]] = dict(link, id=other["id"], title=other["title"], kind="被其他文件引用")
        elif common and other["id"] not in byref:
            byref[other["id"]] = dict(
                id=other["id"], title=other["title"], kind="同主题线索", reason="、".join(common)
            )
    internal = []
    for other in st["files"].values():
        if other["module"] != "internal":
            continue
        link = next(iter(reference_hits(other, dict(files={d["id"]: d}))), None)
        matches = [
            m
            for m in (case or {}).get("matches", [])
            if (m.get("evidence") or "").startswith(other["id"] + "/")
        ]
        common = sorted(set(d.get("tags", [])) & set(other.get("tags", [])))
        if matches or link or common:
            internal.append(
                dict(
                    title=other["title"],
                    id=other["id"],
                    kind="已对照依据" if matches else "内规提及" if link else "同主题线索",
                    reason=(
                        "关联 " + str(len(matches)) + " 项要求"
                        if matches
                        else (link or {}).get("reason") or "、".join(common)
                    ),
                    loc=(link or {}).get("loc", ""),
                    excerpt=(link or {}).get("excerpt", ""),
                )
            )
    areas = {}
    if case:
        matched = {m["id"]: m for m in case["matches"]}
        for g in case["coverage"]:
            for t in g["items"]:
                m = matched.get(t["id"], {})
                area = t.get("subject") or t.get("reading", {}).get("audience") or "主体待核实"
                areas.setdefault(area, []).append(
                    dict(id=t["id"], title=t["task"], status=m.get("status", "未对标"), sid=g["sid"])
                )
    return dict(
        links=list(byref.values()),
        studies=related_studies(st, d),
        internal=internal,
        areas=[dict(name=k, items=v) for k, v in areas.items()],
    )


def public_text(s):
    t = re.sub(r"(?<![A-Za-z0-9])D[a-f0-9]{12,}(?:/P\d+)?(?![A-Za-z0-9])", "内规原文", str(s or ""))
    t = re.sub(r"(?<![A-Za-z0-9])E(\d{1,4})(?![A-Za-z0-9])", r"候选依据 \1", t)
    return re.sub(
        r"(?<![A-Za-z0-9])(?:W\d+-)?(?:[CPRN]\d{3,}|A\d+-\d{3,})(?:\.\d+)?(?![A-Za-z0-9])", "对应条款", t
    )


def _audit_details(group):
    """按原文段保留核对证据，不重列底层动作。"""
    from .portable import line
    from .auto_audit import limitations

    rows = (group.get("aiAudit") or {}).get("rows") or []
    limits = limitations(group)
    if not rows and not limits:
        return ""
    labels = {
        "added": "补充要求", "covered": "已有要求涵盖", "excluded": "无需单列",
        "verified": "原文支持", "corrected": "已修正",
    }
    result = ['<details><summary>AI 解读依据</summary>']
    for limit in limits:
        result.append("<article><h4>原文说明</h4><dl>" + line("依据原句", limit["quote"])
                      + line("解读", public_text(limit["reason"])) + "</dl></article>")
    for row in rows:
        source = row.get("source") or {}
        if row.get("kind") == "verified" and source.get("kind") == "主体待核" and not row.get("subject"):
            if (any(v["source"].get("rid") == source.get("rid") for v in limits)
                    or any(r.get("subject") and r["source"].get("rid") == source.get("rid") for r in rows)):
                continue
        kind = labels.get(row.get("kind"), "未定")
        message = source.get("task") or source.get("kind") or source.get("message")
        quote = row.get("quote") or source.get("quote")
        result.append(f"<article><h4>{kind}</h4><dl>")
        if message:
            result.append(line("分析项", public_text(message)))
        if row.get("subject"):
            result.append(line("原文明确的责任主体", row["subject"]))
        if quote:
            result.append(line("依据原句", quote))
        if row.get("support") and row["support"] != quote:
            result.append(line("补充依据", row["support"]))
        if row.get("reason"):
            result.append(line("核对理由", public_text(row["reason"])))
        if row.get("model"):
            result.append(line("核对模型", row["model"]))
        result.append("</dl></article>")
    return "".join(result) + "</details>"


def _report_comparisons(case, files):
    """返回用于在条款内汇总的对照状态与内规出处。"""
    from .compare import evidence

    if not case["matches"]:
        return {}
    ev = evidence([files[x["id"]] for x in case["internal"]], case["day"])
    comparisons = {}
    for match in case["matches"]:
        status = match.get("status", "未对标")
        if match.get("reviewed"):
            status += " · 人工已确认"
        proof = ev.get(match.get("evidence"))
        source = ""
        if proof:
            source = (f'《{proof["title"]}》 {proof["loc"]} · {edition(proof) or "导入版本"}'
                      f' · {proof["eligible"]}　{proof["text"]}')
        comparisons[match["id"]] = (status, source)
    return comparisons


def batch_export(store, b):
    """便携包无脚本，目录与每份报告共用导出时的核对进度。"""
    from .portfolio import batches, catalog_snapshot, is_current, GAPS, _text_stats, _display_state, INCOMPLETE
    from .thematic import exported

    st = store.state
    docs = selection(st, b.get("ids"), limit=100)
    snapshots = {d["id"]: catalog_snapshot(st, d["id"]) for d in docs}
    latest, unresolved = {}, {}
    for batch in batches(st):
        key = batch["external"]
        if key not in snapshots or key in latest or not is_current(batch, snapshots[key], st):
            continue
        usable = (_text_stats(batch)["textCompared"] if batch.get("textOnly")
                  else any(r["status"] != "待补证" for r in batch["rows"]))
        if usable:
            latest[key] = batch
        else:
            unresolved.setdefault(key, batch)
    buf = BytesIO()
    from .portable import CATALOG, overview, page

    listing = [
        "<p>导出于 " + escape(now()) + " · 共 " + str(len(docs)) + " 份。请解压后打开本目录。</p>"
    ]
    with ZipFile(buf, "w", ZIP_DEFLATED) as z:
        for i, d in enumerate(docs, 1):
            base = f"{i:02}-" + re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", d["title"])[:48].rstrip(". ")
            path = base + ".html"
            row = entry(d, st, date.today().isoformat())
            c = st["cases"].get((d.get("reading") or {}).get("record"))
            values = row["review"]
            matrix = latest.get(d["id"]) or unresolved.get(d["id"])
            if matrix and values:
                states = [_display_state(r) for r in matrix["rows"]]
                values = dict(values, compared=len(states), proof=states.count("待补证"), failed=states.count(INCOMPLETE),
                              gaps=sum(s in GAPS for s in states), pendingMatch=0, reviewed=0,
                              **_text_stats(matrix))
            audit = (d.get("reading") or {}).get("autoAudit")
            count, total = row.get("themeCount", 0), row.get("themeTotal", 0)
            progress = f"{count} / {total}" if count < total else str(count)
            summary = f"条款目录已生成 {progress} 条" if count else "条款目录尚未生成"
            status = overview(values, audit)
            listing.append(
                f'<section><h2><a href="{urlquote(path)}">{escape(d["title"])}</a></h2>'
                + f'<p class="main">{summary}</p>'
                + status
                + "</section>"
            )
            details = [
                "<p>"
                + escape(
                    "　·　".join(
                        v
                        for v in [
                            d.get("issuer"),
                            d.get("number"),
                            row["displayVersion"],
                            row["effectStatus"],
                        ]
                        if v
                    )
                )
                + "</p>",
                "<p>发布日 "
                + escape(d.get("date") or "待核实")
                + "　生效日 "
                + escape(d.get("effective") or "待核实")
                + "</p>",
                '<div class="summary">'
                + ('' if count else '<p class="main">条款目录尚未生成</p>')
                + status
                + "</div><small>本报告反映导出时这份外规的解读。自动核对仅检查提取结果，制度覆盖与实际执行情况另行判断。</small>",
            ]
            if c:
                if audit and audit.get("state") == "running":
                    details.append('<p class="issue">核对仍在进行，下方仅列出已经保存的解读和依据。</p>')
                elif audit and audit.get("state") in ("partial", "failed") and audit.get("message"):
                    details.append('<p class="issue">' + escape(public_text(audit["message"])) + "</p>")
                details.append(
                    "<p>分析时版本 "
                    + escape(edition(c["reg"]) or "导入版本")
                    + " · 评估日 "
                    + escape(c["day"])
                    + " · 适用对象 "
                    + escape(c["role"])
                    + "</p>"
                )
                for issue in (d.get("readout") or {}).get("warnings", []):
                    details.append("<p>概览待核实　" + escape(issue) + "</p>")
                if matrix:
                    label = "文本对照批次 " if matrix.get("textOnly") else "差异分析批次 "
                    details.append("<p>" + label + escape(matrix["id"]) + " · 评估日 " + escape(matrix["day"]) + "</p>")
                    if matrix.get("textOnly"):
                        versions = "、".join(matrix.get("versionStates") or ["现行效力未核实"])
                        scope = "、".join(f'《{p["title"]}》 {p["version"]}' for p in matrix["policies"])
                        details.append("<p>对照文本　" + escape(scope) + " · 评估日版本状态　" + escape(versions) + "</p>")
                catalog = exported(d, c, matrix=matrix, comparisons=None if matrix else _report_comparisons(c, st["files"]))
                details.append(catalog)
                back = ('<a class="back" href="#catalog">返回条款目录 ↑</a>' if catalog
                        else '<a class="back" href="#top">回到文首 ↑</a>')
                details.append('<details class="sources"' + ('' if catalog else ' open') +
                               '><summary>监管原文与核对依据</summary>')
                for n, (p, g) in enumerate(zip(c["reg"]["parts"], c["coverage"]), 1):
                    details.append(
                        f'<section id="part-{n}">{back}<h3>'
                        + escape(p["loc"] if p["path"] in p["loc"] else p["path"] + " · " + p["loc"])
                        + "</h3><blockquote>"
                        + escape(p["text"])
                        + "</blockquote>"
                    )
                    details.append(_audit_details(g))
                    for candidate in g["audit"].get("lost", []):
                        cue = public_text(candidate.get("task") or candidate.get("quote"))
                        if candidate.get("task") and candidate.get("quote") and candidate["quote"] != cue:
                            cue += "　原句为“" + candidate["quote"] + "”"
                        details.append(
                            '<p class="issue">尚未排除的疑似漏项　'
                            + escape(cue)
                            + "</p>"
                        )
                    limits = [r["source"] for r in g.get("aiAudit", {}).get("pending", [])]
                    for v in g["audit"]["notes"]:
                        if v in limits:
                            continue
                        if g["audit"]["open"] and (
                            v["kind"] != "疑似漏项" or not g["audit"].get("lost")
                        ):
                            message = public_text(v["message"])
                            if v["kind"] == "原文未处理":
                                message = "模型尚未返回本段解读。"
                            if v.get("evidence") and v["evidence"] not in message:
                                message += "　相关片段为“" + v["evidence"] + "”"
                            details.append(
                                '<p class="issue">'
                                + escape(v["kind"] + " · " + message)
                                + "</p>"
                            )
                    details.append("</section>")
                details.append("</details>")
                if c.get("reviewLog"):
                    details.append('<details id="history"><summary>历史操作记录</summary>')
                    for zrow in c["reviewLog"]:
                        details.append(
                            "<p>"
                            + escape(
                                " · ".join(
                                    v
                                    for v in (
                                        zrow["at"],
                                        zrow["path"],
                                        zrow["label"],
                                        zrow["by"],
                                        zrow["note"],
                                        zrow.get("task"),
                                    )
                                    if v
                                )
                            )
                            + "</p>"
                        )
                    details.append("</details>")
            else:
                details.append("<blockquote>" + escape(d["text"]) + "</blockquote>")
            z.writestr(path, page(d["title"], "".join(details)))
        z.writestr(CATALOG, page("外规解读与自动核对", "".join(listing), index=True))
    return buf.getvalue()
