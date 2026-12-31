"""外规只读接入点。当前只查询本机用户放进外规中心的文件。"""

from __future__ import annotations

import re
from typing import Protocol

from .signals import MODAL, OUTLINE, normalize
from .topics import RULES
from .util import check, clean, compact


class RegulationSource(Protocol):
    local: bool
    label: str
    base: str

    def catalog(self, q: str = "", page: int = 1, year: str = "") -> dict: ...
    def read(self, document_id: str, version_id: str, identity: str | None = None) -> dict: ...


NUMBER = r"[0-9〇零一二三四五六七八九十百千]+"
ARTICLE = re.compile(r"^(第" + NUMBER + r"条(?:之" + NUMBER + r")?|" + NUMBER + r"、)")
CHAPTER = re.compile(r"^第" + NUMBER + r"(?:章|节|编)")
LINK = re.compile(r"第(" + NUMBER + r"(?:、" + NUMBER + r")*)条")
DATE = re.compile(r"(?<!\d)((?:19|20)\d{2})[./\-年](\d{1,2})[./\-月](\d{1,2})日?")
CAUSE = re.compile(
    r"违法违规事实|违法行为|违法事实|未按|未履行|未落实|违反|违规|未经|不符合|不审慎|不足|不合规|不规范|不到位|不尽职|不实|缺失|遗漏|虚假|滥用|隐瞒|违规事由|主要事实|处罚事由|案由"
)
BASIS = re.compile(
    r"法律依据|处罚依据|违反了?《|根据《|依据《|依照《|第[零一二三四五六七八九十百千0-9]+条"
)
OUTCOME = re.compile(
    r"处罚决定内容|罚款|罚金|罚没|没收|没罚|责令|处罚结果|吊销|警告|禁入|取消.{0,10}资格|撤销.{0,10}资格|限制业务"
)
REFERENCE = re.compile(r"《([^《》\n]{2,120})》")


def outline(d):
    """保留原始段落。序号子项属于同一条时继承冒号前的限定词。"""
    if d.get("packKey"):
        # 资料包在导入前已逐段对齐原文。保留发布物的条号、章节和附件位置。
        return [{k: v for k, v in s.items() if k != "key"} for s in d["segments"]]
    parts = []
    chapter = ""
    top = ""
    for s in d["segments"]:
        text = s["text"]
        raw = compact(text)
        article = ARTICLE.match(raw)
        if CHAPTER.match(raw):
            chapter = text[:130]
            top = ""
        if article:
            top = article[1]
        last = parts[-1] if parts else None
        child = bool(OUTLINE.match(raw) and not article) or (
            bool(re.match(NUMBER + r"、", raw)) and last and last["text"].rstrip().endswith(("：", ":"))
        )
        continuation = (
            last
            and not article
            and not CHAPTER.match(raw)
            and (
                child
                or bool(re.match(r"^[（(][0-9一二三四五六七八九十]{1,4}[）)]", raw))
                or last["text"].rstrip().endswith(("：", ":", "，", ","))
                or (" / " in s["loc"])
            )
        )
        if (
            last
            and (continuation or child)
            and len(last["text"]) + len(text) < 4500
            and not CHAPTER.match(compact(last["text"])[:20])
        ):
            last["text"] += "\n" + text
            last["to"] = s["loc"]
            continue
        path = article[1] if article else (top + " 分段" if top else "段落 " + str(len(parts) + 1))
        heading = bool(CHAPTER.match(raw) and len(raw) < 100 and not MODAL.search(raw))
        parts.append(
            dict(
                sid=f"C{len(parts) + 1:03d}",
                path=path,
                text=text,
                loc=s["loc"],
                chapter=chapter,
                kind="章节标题" if heading else "条文",
                refs=[],
            )
        )
    by = {p["path"]: p["sid"] for p in parts}
    for p in parts:
        if p.get("to"):
            p["loc"] += " 至 " + p.pop("to")
        refs = []
        for ns in LINK.findall(compact(p["text"])):
            for n in ns.split("、"):
                key = by.get("第" + n + "条")
                if key and key != p["sid"] and key not in refs:
                    refs.append(key)
        p["refs"] = refs
    if not any(p["kind"] == "条文" for p in parts):
        for p in parts:
            p["kind"] = "条文"
    return parts


def reg_record(d):
    parts = outline(d)
    info = d.get("packInfo") or {}
    count = sum(p["kind"] == "条文" for p in parts)
    return dict(
        id=d["id"],
        version=d["version"],
        identity=d["digest"],
        title=d["title"],
        subject="",
        number=d.get("number", ""),
        source="外规中心",
        issuer=d.get("issuer") or "发文机关待核",
        local=True,
        url=info.get("url", ""),
        note=(info.get("sourceNote", "") + "。" + info.get("note", ""))
        if info
        else "仅依据上传文本。请核对版本、发布机构、时效、附件及原始排版。",
        year=d.get("date", "")[:4] or info.get("year", ""),
        signed_on=info.get("signed", ""),
        date=d.get("date", ""),
        metaRev=d.get("metaRev", 0),
        status=d["status"],
        effective=d.get("effective", ""),
        until=d.get("until", ""),
        prefix=d["text"][:230],
        topic=d.get("topic", ""),
        unit="条或段",
        body=d["text"][: d.get("bodySize")],
        annexes=d.get("annexes", []),
        count=count,
        parts=parts,
    )


class LocalFiles:
    local = True
    base = "/#external"
    label = "外规中心 · 本机资料"

    def __init__(self, store):
        self.store = store

    def catalog(self, q="", page=1, year=""):
        check(type(page) is int and page >= 1, "请指定有效页码。")
        needle = compact(clean(q, "检索词", 150, True)).lower()
        rows = []
        for d in reversed(list(self.store.state["files"].values())):
            if d["module"] != "external":
                continue
            y = d.get("date", "")[:4] or d.get("packInfo", {}).get("year", "")
            if year and y != str(year):
                continue
            if needle and not any(
                needle in compact(d.get(k, "")).lower()
                for k in ("title", "topic", "text", "issuer", "number", "version")
            ):
                continue
            rows.append(
                dict(
                    document_id=d["id"],
                    version_id=d["version"],
                    identity=d["digest"],
                    title=d["title"],
                    subject="",
                    issuer=d.get("issuer") or "发文机关待核",
                    document_no=d.get("number", ""),
                    published_year=y,
                    clause_count=sum(p["kind"] == "条文" for p in outline(d)),
                    role=d.get("reading", {}).get("role", ""),
                    reading=d.get("reading"),
                    effective_date=d.get("effective", ""),
                    status=d["status"],
                )
            )
        return dict(items=rows[(page - 1) * 50 : page * 50], total=len(rows))

    def read(self, document_id, version_id, identity=None):
        d = self.store.file(document_id)
        check(
            d["module"] == "external"
            and version_id == d["version"]
            and (not identity or identity == d["digest"]),
            "找不到选定的外规版本，请重新选择。",
            409,
        )
        return reg_record(d)


def classify_text(d):
    tags = []
    if d.get("topic"):
        tags.append(d["topic"])
    text = d["text"]
    for name, pattern, _ in RULES:
        if pattern.search(text) and name not in tags:
            tags.append(name)
    names = list(dict.fromkeys(REFERENCE.findall(text)))
    return dict(tags=tags[:15], references=names[:80])


def reference_hits(d, state):
    links = []
    for v in state["files"].values():
        if v["module"] != "external" or v["id"] == d["id"]:
            continue
        for s in d["segments"]:
            words = [s for s in (v["title"].strip("《》"), v.get("number", "")) if len(compact(s)) >= 4]
            hit = next((w for w in words if normalize(w) in normalize(s["text"])), None)
            if hit:
                links.append(
                    dict(
                        id=v["id"],
                        title=v["title"],
                        version=v["version"],
                        excerpt=s["text"],
                        loc=s["loc"],
                        reason="原文提及" + hit,
                    )
                )
                break
    return links


def penalty_facts(d):
    def find(rx):
        hits = []
        for s in d["segments"]:
            if rx.search(s["text"]):
                hits.append(dict(key=s["key"], loc=s["loc"], text=s["text"]))
        return hits

    return dict(
        causes=find(CAUSE),
        basis=find(BASIS),
        outcomes=find(OUTCOME),
        referenced=list(dict.fromkeys(REFERENCE.findall(d["text"])))[:50],
    )


def penalty_stats(items, after="", before=""):
    from collections import Counter

    periods = Counter()
    tags = Counter()
    seen = []
    unknown = 0
    for d in items:
        if d["module"] != "penalty":
            continue
        date = d.get("date", "")
        if not date:
            unknown += 1
            if after or before:
                continue
        if (after and date < after) or (before and date > before):
            continue
        seen.append(d["id"])
        if date:
            periods[date[:4]] += 1
        tags.update(set(d.get("tags", [])))
    return dict(
        count=len(seen),
        unknown=unknown,
        ids=seen,
        years=dict(sorted(periods.items())),
        tags=sorted(tags.items(), key=lambda x: (-x[1], x[0]))[:10],
    )
