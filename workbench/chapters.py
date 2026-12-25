"""从同一份原文中提取章次及条号。这里只定位原文，不推断业务分类。"""

from __future__ import annotations

import re

from .util import compact


_NUM = r"[0-9０-９〇零一二三四五六七八九十百千]+"
_HEADING = re.compile(rf"^(第{_NUM}([章节编]))(.*)$")
_ARTICLE = re.compile(rf"^(第{_NUM}条(?:之{_NUM})?|{_NUM}、)")
_REFERENCE = re.compile(rf"第{_NUM}[章节编条]|[。；：！？!?;]|[.·…]{{2,}}|^(?:所称|所列|规定的|中的|适用于)")


def _heading(value):
    """只接受独立标题。避免把“第二章第三条规定的…”等正文当成章节。"""
    raw = (value or "").strip()
    if not raw:
        return None
    line = raw.splitlines()[0]
    match = _HEADING.fullmatch(compact(line))
    if not match:
        return None
    serial, level, name = match.groups()
    if len(name) > 80 or _REFERENCE.search(name):
        return None
    return level, (serial + " " + name).strip()


def structure(case):
    """按原文顺序返回章节目录与逐段归属。含有小节时仍以章为上级。"""
    parts = case.get("reg", {}).get("parts", [])
    by_sid = {p["sid"]: "" for p in parts}
    if len({p.get("docKey") for p in parts}) > 1:
        # 不把多份文件中的同号章节混成一章。
        return [], by_sid
    headings = {}
    for part in parts:
        if part.get("kind") in ("附件", "附件说明"):
            continue
        title = _heading(part.get("text")) or _heading(part.get("chapter"))
        if not title and part.get("kind") == "章节标题":
            title = _heading(part.get("path"))
        if title:
            headings[part["sid"]] = title
    levels = {level for level, _ in headings.values()}
    if not levels:
        return [], by_sid
    level = next(k for k in ("章", "编", "节") if k in levels)
    directory = {}
    current = ""
    for part in parts:
        sid = part["sid"]
        if part.get("kind") in ("附件", "附件说明"):
            current = ""
            continue
        kind, title = headings.get(sid, ("", ""))
        if kind == level:
            # 目录页有时会先列出整套章名，命中正文的同名章时优先定位到正文。
            if title not in directory or (current != title and not directory[title]["refs"]):
                directory[title] = dict(title=title, sid=sid, refs=[])
            current = title
        elif kind == "编" and level == "章":
            current = ""
        by_sid[sid] = current
        if not current:
            continue
        article = _ARTICLE.match(compact(part.get("path", ""))) or _ARTICLE.match(compact(part.get("text", "")))
        refs = directory[current]["refs"]
        if article and article[1] not in refs:
            refs.append(article[1])
    return list(directory.values()), by_sid
