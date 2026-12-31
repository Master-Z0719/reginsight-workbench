"""Resolve intra-document definitions and annex cross-references without changing source locations."""

from __future__ import annotations

import re
from collections import defaultdict
from .util import compact


_CNUM = "0123456789零〇一二两三四五六七八九十百千"
_ARTICLE = re.compile(rf"第([{_CNUM}]+)条(?:之([{_CNUM}]+))?")
_HEAD = re.compile(r"^(?:附件|附录|附表|附页)(?:$|[一二三四五六七八九十\d：:、.（(\s])")
_NUMBERED = re.compile(rf"^(?:[{_CNUM}]+[、.．]|[（(][{_CNUM}]+[）)])")
_SELF = re.compile(r"本(?:办法|条例|规定|通知|规程|准则|细则|制度|指引|标准|规则|文件|规范|章程|通告|指令)")
_DEF = re.compile(r"^(?:所称|中(?:的)?|规定的|所列|所指|所述|要求的|项下|所涉)")
_D = str.maketrans("零〇一二两三四五六七八九", "001223456789")


def _num(n):
    if not n:
        return ""
    x = n.translate(_D)
    if len(x) > 12:
        return x
    if x.isdigit():
        return str(int(x))
    total, pending = 0, ""
    for ch in x:
        if ch.isdigit():
            pending += ch
        else:
            total += int(pending or "1") * {"十": 10, "百": 100, "千": 1000}[ch]
            pending = ""
    return str(total + int(pending or "0"))


def _key(m):
    return _num(m[1]), _num(m[2])


def _references(s):
    """An ambiguous range or a reference to another instrument must never reparent text."""
    if re.search(r"《[^》]+》(?:中|的)?第|第[^。；，]{1,15}条(?:至|到|[-—~、和及])", s):
        return set(), True
    values = set()
    for m in _ARTICLE.finditer(s):
        before, after = s[:m.start()], s[m.end():]
        if _SELF.search(before[-10:]) or _DEF.match(after) or re.search(r"(?:依据|依照|按|依|根据|对应|见|参照)$", before):
            values.add(_key(m))
        else:
            return set(), True
    return values, len(values) > 1


def reference_map(case):
    """Compute physical source sid → logical principal sid. Only unambiguous local links are moved."""
    parts = case.get("reg", {}).get("parts", [])
    active = {c["sid"] for c in case.get("coverage", []) if c["items"]}
    base = defaultdict(list)
    links, appendix = {}, set()
    in_annex = False
    pending = []
    doc = object()
    for part in parts:
        sid, raw = part["sid"], part.get("text", "").strip()
        if doc != part.get("docKey"):
            doc, in_annex = part.get("docKey"), False
        s = compact(raw)
        path = str(part.get("path") or "").strip()
        heading = bool((_HEAD.match(path) and raw.startswith(path)) or
                       (_HEAD.match(raw) and len(s) < 100 and not re.search(r"[；。]", s)))
        if heading or part.get("kind") in ("附件", "附件说明"):
            in_annex = True
        if in_annex:
            appendix.add(sid)
            pending.append((doc, sid, s, heading))
            continue
        m = _ARTICLE.match(compact(part.get("path"))) or _ARTICLE.match(s)
        if m and sid in active:
            base[(doc, _key(m))].append(sid)

    last_doc = previous = None
    for doc, sid, s, heading in pending:
        if doc != last_doc or heading or _NUMBERED.match(s):
            previous = None
        last_doc = doc
        refs, ambiguous = _references(s)
        if refs or ambiguous:
            previous = None
            if len(refs) == 1 and not ambiguous:
                candidates = base.get((doc, next(iter(refs))), [])
                if len(candidates) == 1:
                    previous = candidates[0]
        if previous and sid in active:
            links[sid] = previous
    return links, appendix


def by_item(case):
    links, _ = reference_map(case)
    return {item["id"]: links.get(group["sid"], group["sid"])
            for group in case["coverage"] for item in group["items"]}


def align_outline(case, groups, origins):
    """The chapter summary is a view only. Bind explicit annex references before generating the briefs."""
    links, _ = reference_map(case)
    if not links:
        return groups
    source = {t["id"]: g["sid"] for g in case["coverage"] for t in g["items"]}
    owner = defaultdict(set)
    for title, rows in groups.items():
        for r in rows:
            owner[source[origins[r["id"]]]].add(title)
    out = defaultdict(list)
    for title, rows in groups.items():
        for r in rows:
            dest = owner.get(links.get(source[origins[r["id"]]]), ())
            out[next(iter(dest)) if len(dest) == 1 else title].append(r)
    return {k: sorted(v, key=lambda r: int(r["id"]))
            for k,v in sorted(out.items(), key=lambda it: min(int(r["id"]) for r in it[1]))}
