"""读取本机样本库导出的文档包。不写回源文件，也不把目录查询、订阅或内规发往任何网址。"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from .documents import MAX_TEXT, parse
from .util import UserError, check, clean, compact, day, now, uid

SAMPLE = Path(__file__).resolve().parents[2] / "library" / "data" / "regwiki-documents.json"
CAP = 16 * 1024 * 1024
LABELS = {
    "chapter": "章节标题",
    "preface": "前言",
    "signature": "落款",
    "note": "附注",
    "closing": "附记",
    "attachment": "附件说明",
}


def original_link(value):
    if not isinstance(value, str) or len(value) > 2048 or re.search(r"[\x00-\x20\\]", value):
        return ""
    try:
        u = urlsplit(value)
        return (
            value
            if u.scheme == "https"
            and not u.username
            and not u.password
            and u.hostname
            and u.hostname.lower().endswith(".gov.cn")
            and u.port in (None, 443)
            else ""
        )
    except ValueError:
        return ""


def stamp(path):
    if not path:
        return ""
    try:
        s = path.stat()
        if path.is_file() and not path.is_symlink():
            return f"{s.st_mtime_ns}-{s.st_size}"
    except OSError:
        pass
    return ""


def edition_label(value):
    m = re.fullmatch(r"LOCAL-(\d{4})(\d{2})(\d{2})-V(\d+)", value)
    return f"样本 {m[1]}-{m[2]}-{m[3]} 第{m[4]}版" if m else value


def meta(raw):
    ext = raw["本地补充"]
    info = raw["资料详情"]
    idx = raw["本地索引"]
    clauses = raw["条款位置"]
    check(
        isinstance(clauses, list) and 1 <= len(clauses) <= 2500 and len(clauses) == ext["条款数"],
        "文档库条款数与目录不符，请核对来源。",
    )
    key = hashlib.sha256(
        json.dumps(
            raw, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()
    edition = clean(ext["版本标识"], "文档库版本", 50)
    year = str(info.get("发布年份") or "")
    check(not year or re.fullmatch(r"(?:19|20)\d{2}", year), "文档库的发布年份不正确。")
    start = day(ext.get("生效日期"), True)
    end = day(ext.get("失效日期"), True)
    check(not start or not end or start < end, "文档库的生效和失效日期冲突。")
    return dict(
        key=key,
        sourceId=clean(raw["资料标识"], "文档库编号", 120),
        version=edition_label(edition),
        edition=edition,
        title=clean(raw["标题"], "文件名", 160),
        issuer=clean(info.get("发文机关", ""), "发文机关", 130, True),
        number=clean(info.get("文号") or "", "文号", 160, True),
        year=year,
        date=day(ext.get("发布日期"), True),
        signed=day(ext.get("正文落款日期"), True),
        effective=start,
        until=end,
        topic=clean(idx.get("topic", ""), "业务", 100, True),
        sourceNote=clean(ext.get("效力状态") or "效力待核", "版本提示", 160),
        fetched=day(idx.get("fetched_on"), True),
        url=original_link(ext.get("来源依据")),
        count=len(clauses),
        attachments=len(idx.get("files", [])),
        summary=clean(idx.get("subject", ""), "业务主题", 200, True),
        note=clean(idx.get("note") or "", "资料备注", 1500, True),
    )


def load(path):
    check(stamp(path), "暂未找到本机文档库。请使用文件导入，或重新打开清单。")
    try:
        with path.open("rb") as io:
            data = io.read(CAP + 1)
        check(len(data) <= CAP, "本机样本包较大，请先分包。")
        items = json.loads(data.decode("utf-8-sig"))["文档列表"]
        check(isinstance(items, list) and len(items) <= 500, "文档包每次最多读取 500 个版本。")
        seen = set()
        out = []
        for raw in items:
            row = meta(raw)
            identity = (row["sourceId"], row["edition"])
            check(identity not in seen, "目录包含重复的文档版本，无法确定唯一原文。")
            seen.add(identity)
            out.append((row, raw))
        return out
    except UserError:
        raise
    except (RecursionError, TypeError, KeyError, AttributeError, ValueError, OSError) as exc:
        raise UserError("本机文档包格式不符或正在更新，请核对导出文件后再试。") from exc


def catalog(path, st):
    known = {d.get("packKey"): d["id"] for d in st["files"].values() if d.get("packKey")}
    lines = []
    for row, _ in load(path):
        lines.append(dict(row, imported=known.get(row["key"], "")))
    return lines


def ordered(raw, row):
    """以导出的条号、出处和关联关系为准。逐段对齐原文，防止丢段、串版或拼入其他文件。"""
    body = clean(raw["汇编原件与正文"], "文档库正文", MAX_TEXT)
    index = raw["本地索引"]
    clauses = raw["条款位置"]
    blocks = index["blocks"]
    check(isinstance(blocks, list) and 1 <= len(blocks) <= 3000, "请核对文档库原文的分段数量。")
    ids = {c["条款标识"] for c in clauses}
    check(
        len(ids) == len(clauses)
        and all(isinstance(k, str) and re.fullmatch(r"C\d{3,5}", k) for k in ids),
        "文档库条款编号冲突。",
    )
    offsets = [n for n, ch in enumerate(body) if not ch.isspace()]
    flat = compact(body)
    seq = []
    cursor = pos = 0
    for n, b in enumerate(blocks, 1):
        kind = b["kind"]
        loc = clean(b["locator"], "段落出处", 160)
        chapter = ""
        refs = []
        if kind == "clause":
            check(pos < len(clauses), "正文包含未登记的条款。")
            c = clauses[pos]
            pos += 1
            sid = c["条款标识"]
            check(
                sid == b["clause_id"] and c["顺序"] == pos and c["原文定位"] == loc,
                "目录中的条款顺序或出处与正文索引不一致。",
            )
            chapter = clean(b.get("chapter") or "", "章节", 130, True)
            title = clean(c["条号路径"], "条号", 100)
            what = title + clean(c["正文"], "条款原句", 4480)
            refs = c.get("关联", [])
            check(isinstance(refs, list) and all(r in ids for r in refs), "正文含无法定位的条款引用。")
            label = "条文"
        else:
            label = LABELS[kind]
            sid = f"N{n:03}"
            what = clean(b["text"], "原文段落", 4480)
            title = what[:72] if kind == "chapter" else label + " · " + str(n)
        sample = compact(what)
        end = cursor + len(sample)
        check(sample and flat.startswith(sample, cursor), "编排后的条款与文档库正文不符，请核对原文件。")
        text = body[offsets[cursor] : offsets[end - 1] + 1]
        check(len(text) <= 4500, "文档库单段内容过长，请先在资料源分段。")
        seq.append(dict(sid=sid, path=title, loc=loc, text=text, chapter=chapter, kind=label, refs=refs))
        cursor = end
    check(pos == len(clauses) and cursor == len(flat), "目录没有完整覆盖原文，请重新导出文档。")
    annexes = []
    full = [body]
    for n, f in enumerate(index.get("files", []), 1):
        name = clean(f["title"], "附件标题", 160)
        annexes.append(dict(name=name, url=original_link(f.get("source"))))
        check(isinstance(f.get("paragraphs"), list) and f["paragraphs"], "附件正文缺失，请核对原文。")
        last = 0
        for j, (number, value) in enumerate(f["paragraphs"], 1):
            check(type(number) is int and number > last, "附件段落序号不正确。")
            last = number
            text = clean(value, "附件段落", 4500)
            seq.append(
                dict(
                    sid=f"A{n}-{j:03}",
                    path=f"附件 {n} · 第{number}段",
                    loc=name + " · 第" + str(number) + "段",
                    text=text,
                    chapter=name,
                    kind="附件",
                    refs=[],
                )
            )
            full.append(text)
    check(len(seq) <= 3000, "请拆分文档包中的大型文件。")
    return body, "\n".join(full), seq, annexes


def prepare(raw, row):
    body, full, parts, annexes = ordered(raw, row)
    doc, data = parse({"text": full})
    doc["segments"] = [dict(key=f"P{i:04}", **p) for i, p in enumerate(parts, 1)]
    info = {
        k: row[k]
        for k in ("sourceId", "edition", "year", "signed", "sourceNote", "note", "url", "fetched")
    }
    doc.update(
        {
            k: row[k]
            for k in ("title", "version", "date", "issuer", "number", "topic", "effective", "until")
        }
    )
    doc.update(
        id=uid("D"),
        module="external",
        status="待核实",
        created=now(),
        sample=False,
        autoImported=False,
        packKey=row["key"],
        packInfo=info,
        bodySize=len(body),
        annexes=annexes,
        manualFields=["title", "issuer", "date", "number", "effective"],
        filename=re.sub(r'[\\/:*?"<>|\r\n]', "_", row["title"]) + ".txt",
        count=len(parts),
        kind="文本",
    )
    return doc, data


def selected(path, keys):
    check(
        isinstance(keys, list)
        and 1 <= len(keys) <= 12
        and all(isinstance(k, str) for k in keys)
        and len(keys) == len(set(keys)),
        "从文档库一次可导入 1 至 12 个不同版本。",
    )
    rows = {r["key"]: (r, raw) for r, raw in load(path)}
    check(all(k in rows for k in keys), "选中的版本发生变化，请重新打开文档库核对。", 409)
    try:
        return [prepare(rows[k][1], rows[k][0]) for k in keys]
    except UserError:
        raise
    except (AttributeError, KeyError, IndexError, TypeError, ValueError, RecursionError) as exc:
        raise UserError("条款或附件结构不完整，本次没有导入。") from exc
