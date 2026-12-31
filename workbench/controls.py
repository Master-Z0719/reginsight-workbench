"""A reading topic is a navigation aid. Compare separately traceable obligations underneath it."""
from __future__ import annotations

import re
from collections import defaultdict

from . import anchors
from .auto_audit import subject_for
from .util import check, compact

REVISION = "source-checks-5"


_DOC_ID = re.compile(r"(?<![A-Za-z0-9])(?:《(?P<book>D[0-9a-f]{20})》|(?P<plain>D[0-9a-f]{20}))(?![A-Za-z0-9])", re.I)
_PARA_ID = re.compile(r"(?<![A-Za-z0-9])P\d{4,}(?![A-Za-z0-9])", re.I)
_DUTY = re.compile(r"不得|禁止|必须|应当|至少|严禁|不应|(?:^|(?<![相响对供适反]))应(?!(?:用|急|答|收|付|届|聘|邀|诉|对))|(?<![无不])须(?:经|由|于|在|向|将|按|对|提交|报|留|记录|完成)|不低于|不超过")
_LIMIT_ONLY = re.compile(r"(?:不得|不应|不能|不可)?(?:低于|高于|大于|小于|少于|多于|超过)|至少|最多|至多|最低|最高|上限|下限|[≥≤]")


def readable(row, documents):
    """Format known workspace IDs only in generated prose. Quoted text and join keys stay verbatim."""
    titles = {p["id"].casefold(): "《" + p["title"].strip("《》") + "》"
              for p in documents if p.get("id") and p.get("title")}
    def replace(match):
        key = match["book"] or match["plain"]
        return titles.get(key.casefold(), match[0])
    locations = defaultdict(set)
    for e in row.get("evidence", ()):
        if e.get("loc") and e.get("sid"):
            locations[e["sid"].casefold()].add((e.get("policy"),e["loc"]))
    def paragraph(match):
        refs = locations.get(match[0].casefold(), ())
        if len(refs) == 1:
            loc = next(iter(refs))[1]
            return loc.split(" · ")[-1] if loc else "所引条款"
        return "所引条款" if refs else match[0]
    result = dict(row)
    for k in ("title", "current", "gap", "advice", "baseAdvice", "reason"):
        if isinstance(row.get(k), str):
            result[k] = _PARA_ID.sub(paragraph, _DOC_ID.sub(replace, row[k]))
    return result


def index(case):
    """Keep physical citations, logical owners and extraction hints separate."""
    links, annex = anchors.reference_map(case)
    sources, facts, numbered = {}, {}, defaultdict(list)
    parts = case.get("reg", {}).get("parts", ())
    for p in parts:
        sid = p["sid"]
        sources[sid] = dict(sid=sid, loc=p.get("loc", ""), path=p.get("path", ""),
                            text=p.get("text", ""), principal=links.get(sid, sid),
                            appendix=sid in annex)
        m = anchors._ARTICLE.match(compact(p.get("path") or "")) or anchors._ARTICLE.match(compact(p.get("text") or ""))
        if m and sid not in annex:
            numbered[(p.get("docKey"), anchors._key(m))].append(sid)
    for p in parts:
        line = compact(p.get("text") or "")
        related = []
        for m in anchors._ARTICLE.finditer(line):
            before = line[:m.start()]
            if not (anchors._SELF.search(before[-10:]) or re.search(r"(?:依照|按|依据|见|按照|适用|依|参照)$", before)):
                continue
            key = anchors._key(m)
            keys = [key]
            tail = re.match(r"(?:至|到|—|~|-)", line[m.end():])
            end = anchors._ARTICLE.match(line, m.end()+tail.end()) if tail else None
            if end:
                last = anchors._key(end)
                if not key[1] and not last[1] and key[0].isdigit() and last[0].isdigit() and int(key[0]) <= int(last[0]):
                    keys = sorted((k for doc, k in numbered if doc == p.get("docKey") and not k[1] and k[0].isdigit()
                                   and int(key[0]) <= int(k[0]) <= int(last[0])), key=lambda k:int(k[0]))
            for k in keys:
                matches = numbered.get((p.get("docKey"), k), ())
                if len(matches) == 1 and matches[0] != p["sid"] and matches[0] not in related:
                    related.append(matches[0])
        if related:
            sources[p["sid"]]["related"] = related
    for segment in case["coverage"]:
        sid = segment["sid"]
        for t in segment["items"]:
            facts[t["id"]] = dict({k: t.get(k, "") for k in ("id", "task", "target", "condition", "deadline", "quote")},
                                  subject=subject_for(segment, t), sid=sid, principal=links.get(sid, sid))
        # A reading summary may omit a hard requirement still present in the cited paragraph.
        # Only register verbatim, non-overlapping source checks. Never manufacture a duty from a hint.
        if segment["items"] and sid in sources:
            existing = [compact(t.get("quote", "")) for t in segment["items"]]
            for lost in (segment.get("audit") or {}).get("lost", ()):
                raw = lost.get("quote", "").strip()
                clause = compact(raw).strip("。；;")
                if (len(clause) < 7 or clause not in compact(sources[sid]["text"])
                        or any(clause in q or (q.strip("。；;") and q.strip("。；;") in clause) for q in existing)
                        or not _DUTY.search(clause)):
                    continue
                # Only attach a numeric qualification if one particular source fact already
                # carries this verbatim condition. An independent conditional duty stays distinct.
                owners = [facts[t["id"]] for t in segment["items"]
                          if any(clause in compact(t.get(k) or "") for k in ("condition","deadline"))]
                if len(owners) == 1:
                    owner = owners[0]
                    limit = _LIMIT_ONLY.search(clause)
                    if (limit and re.search(r"[〇零一二三四五六七八九十百千万亿两\d]",clause)
                            and not _DUTY.search(_LIMIT_ONLY.sub("",clause))):
                        owner.setdefault("qualifiers", []).append(raw)
                        existing.append(clause)
                        continue
                    # A duty embedded in a general fact's condition must not be reported twice.
                    if clause in compact(owner["condition"]):
                        condition = compact(owner["condition"])
                        items = re.split(r"[；;。]", condition)
                        if clause in items:
                            owner["condition"] = "；".join(x for x in items if x and x != clause)
                            sources[sid].setdefault("checkContext", {})[raw] = owner["id"]
                sources[sid].setdefault("additionalChecks", []).append(raw)
                existing.append(clause)
    return facts, sources


def quotes(facts):
    return list(dict.fromkeys(q for f in facts for q in (f.get("quote"), *f.get("qualifiers", ())) if q))


def _raw(facts):
    return "\n".join(quotes(facts))


def prepare(external):
    """Bound each packet by its primary article. Never move a fact on topic similarity alone."""
    groups = external["groups"]
    sources = external["sources"]
    owner = defaultdict(set)
    for g in groups:
        for f in g["facts"]:
            if f["sid"] == f["principal"]:
                owner[f["sid"]].add(g["code"])
    buckets = defaultdict(lambda: defaultdict(list))
    for g in groups:
        for f in g["facts"]:
            candidates = owner.get(f["principal"], ())
            key = next(iter(candidates)) if len(candidates) == 1 else g["code"]
            buckets[key][f["principal"]].append(f)
    result, supplemented = [], set()
    for g in groups:
        for i, (principal, facts) in enumerate(buckets[g["code"]].items(), 1):
            for sid in dict.fromkeys(f["sid"] for f in facts):
                if sid in supplemented:
                    continue
                supplemented.add(sid)
                for j, raw in enumerate(sources.get(sid, {}).get("additionalChecks", ()), 1):
                    related = sources[sid].get("checkContext", {}).get(raw)
                    facts.append(dict(id=f"{sid}.check{j}", sid=sid, principal=principal, quote=raw,
                                      task=raw, target="", condition="", subject="", deadline="",
                                      relatedFact=related or ""))
            code = g["code"] + (f".{i:02d}" if len(buckets[g["code"]]) > 1 else "")
            direct = list(dict.fromkeys([principal] + [f["sid"] for f in facts]))
            context = list(dict.fromkeys(s for sid in direct for s in sources.get(sid, {}).get("related", []) if s not in direct))
            # Neighbouring obligations can define an inherited subject or condition. They remain read-only context.
            neighbours = list(buckets[g["code"]])
            for neighbor in neighbours[max(0, i - 2):i + 1]:
                if neighbor not in direct and neighbor not in context:
                    context.append(neighbor)
            packet = dict(code=code, catalogCode=g["code"], title=g["title"], tags=g["tags"],
                          facts=facts, requirement=_raw(facts),
                          sources=[sources[s] for s in direct if s in sources],
                          context=[sources[s] for s in context if s in sources])
            result.append(packet)
    ids = [f["id"] for g in result for f in g["facts"]]
    check(ids and len(ids) == len(set(ids)) and len(set(g["code"] for g in result)) == len(result),
          "目录含重复编号或缺少监管依据，请重新归纳。")
    # Include referenced controls even when their final comparison will be in another model window.
    for p in result:
        links = {v for s in p["sources"] for v in s.get("related", ())}
        if links:
            p["relatedIds"] = {s["sid"]: s["related"] for s in p["sources"] if s.get("related")}
    return result


def split(packet, checks):
    """Use source order, not model return order, for stable display and task references."""
    order = {f["id"]: i for i, f in enumerate(packet["facts"])}
    checks = sorted(checks, key=lambda c: min(order[k] for k in c["ids"]))
    for n, item in enumerate(checks, 1):
        facts = [f for f in packet["facts"] if f["id"] in item["ids"]]
        sids = {v for f in facts for v in (f["sid"], f["principal"])}
        code = packet["code"] + (f".{n:02d}" if len(checks) > 1 else "")
        refs = [{k: s[k] for k in ("sid", "loc", "path", "appendix")} for s in packet["sources"] if s["sid"] in sids]
        label = item.get("label") or packet["title"]
        group = dict(code=code, catalogCode=packet["catalogCode"], catalogTitle=packet["title"],
                     tags=packet["tags"], facts=facts, requirement=_raw(facts), title=label,
                     sourceRefs=refs)
        result = dict(item["result"], code=code, factIds=[f["id"] for f in facts])
        yield group, result
