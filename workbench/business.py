"""一项业务可选多份外规。查找范围、人工选择和适用判断分别留痕。"""

from __future__ import annotations

import hashlib
from collections import OrderedDict

from . import VERSION
from .signals import normalize
from .topics import matched, search_terms, snippet
from .util import UserError, check, clean, day, dumps, uid

LIMIT = 20


def stamp(reg):
    return hashlib.sha256(dumps([reg["identity"], reg["body"], reg["parts"]]).encode("utf8")).hexdigest()


def brief(reg, terms):
    title = reg["title"]
    label = reg["subject"]
    hits = matched(title + " " + label + " " + reg["number"] + " " + reg.get("topic", ""), terms)
    found = []
    words = []
    for p in reg["parts"]:
        partwords = matched(p["text"] + " " + p.get("chapter", ""), terms)
        if partwords:
            found.append((p, partwords))
            words.extend(partwords)
    other = matched(reg["prefix"], terms)
    literal = any(w in normalize(reg["body"]) for w in terms)
    reasons = []
    if hits:
        reasons.append("标题、业务或文号含“" + "、".join(hits) + "”")
    if found:
        reasons.append(f"{len(found)} 段原文相关")
    if other:
        reasons.append("前言提及")
    best = sorted(
        found, key=lambda hit: (-int("应" in hit[0]["text"] or "不得" in hit[0]["text"]), -len(hit[1]))
    )
    examples = [
        dict(sid=p["sid"], path=p["path"], loc=p["loc"], text=snippet(p["text"], w)) for p, w in best[:3]
    ]
    return dict(
        id=reg["id"],
        version=reg["version"],
        title=title,
        subject=label,
        year=reg.get("year", ""),
        date=reg.get("date", ""),
        until=reg.get("until", ""),
        metaRev=reg.get("metaRev", 0),
        issuer=reg["issuer"],
        number=reg["number"],
        status=reg["status"],
        count=reg["count"],
        url=reg["url"],
        effective=reg.get("effective") or "",
        hitTerms=list(dict.fromkeys(hits + words + other)),
        samples=examples,
        hitCount=len(found),
        relevance=" · ".join(reasons)
        or ("仅字面相邻，可能是不同词义" if literal else "未命中业务词，可人工补选"),
        literal=literal or bool(reasons),
        suggested=bool(reasons),
        identity=reg["identity"],
        digest=stamp(reg),
        titleHit=bool(hits),
    )


def discover(wiki, b):
    from .assurance import source_check

    topic = clean(b.get("topic"), "业务类型", 60)
    extra = clean(b.get("extra", ""), "补充关键词", 150, True)
    terms = search_terms(topic, extra)
    role = clean(b.get("role"), "机构角色", 100)
    when = day(b.get("day"))
    scope = clean(b.get("scope", ""), "业务边界", 240, True)
    # 只将业务检索词发送至指定网关，不发送内规、机构描述或分析内容。
    entries = OrderedDict()
    limited = False
    for query in [""] if wiki.local else terms:
        page = 1
        while True:
            catalog = wiki.catalog(query, page)
            for d in catalog["items"]:
                entries[(d["document_id"], d["version_id"])] = d
            if not catalog["items"] or page * 50 >= catalog["total"] or len(catalog["items"]) < 50:
                break
            if page >= 4 and not wiki.local:
                limited = True
                break
            page += 1
    # 对正式网关只读前一组文档，明确告知范围；没有把全部目录当成已逐一检查。
    collect = list(entries.values())
    limit = len(collect) if wiki.local else 40
    limited = limited or len(collect) > limit
    records = []
    rejected = []
    for d in collect[:limit]:
        try:
            reg = wiki.read(d["document_id"], d["version_id"], d["identity"])
            warnings = source_check(reg, when)
            hit = brief(reg, terms)
            hit["warnings"] = warnings
            records.append(hit)
        except (UserError, KeyError, ValueError) as e:
            rejected.append(
                dict(
                    id=d["document_id"],
                    title=d["title"],
                    reason=e.message if isinstance(e, UserError) else "资料不齐，需核对来源。",
                )
            )
    records.sort(key=lambda x: (not x["suggested"], not x["titleHit"], -x["hitCount"], x["title"]))
    return dict(
        topic=topic,
        role=role,
        scope=scope,
        day=when,
        terms=terms,
        extra=extra,
        rows=records,
        found=sum(r["suggested"] for r in records),
        literal=sum(r["literal"] for r in records),
        scanned=len(records),
        rejected=rejected,
        catalogCount=len(collect),
        partial=limited,
        source=wiki.label,
        basis="本机外规中心" if wiki.local and not limited else "按业务关键词检索的目录范围",
    )


def source_slice(reg, doc):
    """仅拿同一文件的原文、附件、引用和文号。保留带来源的全局段落编号。"""
    return dict(doc, parts=[p for p in reg["parts"] if p["docKey"] == doc["docKey"]])


def compose(wiki, offer, ids):
    from .assurance import source_check

    check(
        isinstance(ids, list)
        and 1 <= len(ids) <= LIMIT
        and all(isinstance(i, str) for i in ids)
        and len(ids) == len(set(ids)),
        f"请明确勾选 1 至 {LIMIT} 份外规，每份只选一个版本。",
    )
    rows = [r for r in offer["rows"] if r["id"] in ids]
    check(len(rows) == len(ids), "所选文件未出现在本次检索中，或同一文件有多个版本，请重新确认。")
    documents = []
    parts = []
    annexes = []
    for n, row in enumerate(rows, 1):
        r = wiki.read(row["id"], row["version"], row["identity"])
        source_check(r, offer["day"])
        check(stamp(r) == row["digest"], "检索后原文内容发生变化，请重新检索核实。", 409)
        key = f"W{n:02}"
        doc = dict(r, docKey=key)
        del doc["parts"]
        documents.append(doc)
        for f in doc["annexes"]:
            annexes.append(dict(f, docKey=key))
        for p in r["parts"]:
            # 例如 W02-C013.01 在整个项目内唯一。同号条文、跨文引用不串行。
            parts.append(
                dict(
                    p,
                    sid=key + "-" + p["sid"],
                    origin=p["sid"],
                    docKey=key,
                    docTitle=r["title"],
                    docVersion=r["version"],
                    docTopic=r.get("topic", ""),
                    docNumber=r["number"],
                    docUrl=r["url"],
                    refs=[key + "-" + k for k in p.get("refs", [])],
                )
            )
    check(parts, "没有能够登记的正文。")
    check(len(parts) <= 2500, "本次条文过多，请按子业务分批选择，每次不超过 2,500 段。")
    topic = offer["topic"]
    title = topic + " · " + str(len(documents)) + " 份外规"
    project = {k: v for k, v in offer.items() if k not in ("rows", "ticket", "expires")}
    byid = {d["id"]: d["docKey"] for d in documents}
    project["choices"] = [
        dict(r, selected=r["id"] in ids, docKey=byid.get(r["id"], "")) for r in offer["rows"]
    ]
    project["selected"] = len(documents)
    reg = dict(
        id=uid("B"),
        version="业务分析快照",
        identity="",
        title=title,
        subject="",
        source=wiki.label,
        local=wiki.local,
        number="按文件分别记录",
        status="请逐份核实适用和效力",
        effective="",
        year="",
        issuer="、".join(dict.fromkeys(d["issuer"] for d in documents)),
        url="",
        body="",
        prefix="",
        note="仅覆盖本次选取的文件，不能据此断言已找全适用外规。",
        topic=topic,
        count=sum(d["count"] for d in documents),
        annexes=annexes,
        parts=parts,
        documents=documents,
        unit="条",
    )
    return dict(
        role=offer["role"],
        scope=topic + (" · " + offer["scope"] if offer["scope"] else ""),
        day=offer["day"],
        reg=reg,
        project=project,
        internal=[],
        coverage=[],
        matches=[],
        mode="local",
        model="",
        cmpmode="",
        cmpmodel="",
        version=VERSION,
    )


def doc_screen(doc, project, asof):
    from .documents import doc_summary, eligibility

    terms = project["terms"]
    heading = matched(doc["title"] + " " + doc.get("topic", ""), terms)
    segments = []
    for p in doc["segments"]:
        w = matched(p["text"], terms)
        if w:
            segments.append(dict(key=p["key"], loc=p["loc"], text=snippet(p["text"], w), terms=w))
    references = []
    for choice in project["choices"]:
        if not choice["selected"]:
            continue
        for p in doc["segments"]:
            if any(
                normalize(v) in normalize(p["text"])
                for v in [choice["title"], choice["number"]]
                if len(normalize(v)) >= 6
            ):
                references.append(dict(docKey=choice["docKey"], title=choice["title"], loc=p["loc"]))
                break
    why = []
    if heading:
        why.append("标题或业务含“" + "、".join(heading) + "”")
    if segments:
        why.append(f"{len(segments)} 段命中")
    if references:
        why.append("引用所选外规 " + "、".join(i["docKey"] for i in references))
    return dict(
        doc_summary(doc),
        eligible=eligibility(doc, asof),
        samples=segments[:3],
        hits=len(segments),
        refs=references,
        relevant=bool(why),
        reason=" · ".join(why) if why else "未找到业务词或所选外规的直接引用",
    )
