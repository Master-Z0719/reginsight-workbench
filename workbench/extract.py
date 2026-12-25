"""原文逐项建账。本地分句只生成待复核线索，教学案例另有人工拆分答案。"""

from __future__ import annotations

from .signals import TIME, fingerprint, scan
from .topics import custom_tags
from .util import check, clean, compact, source_quote

SCOPE = ("适用", "参考", "不适用", "待确认")


def item(task, quote, subject, condition="", deadline="", method="本地规则"):
    return dict(
        task=task,
        quote=quote,
        subject=subject,
        condition=condition,
        deadline=deadline or "、".join(dict.fromkeys(TIME.findall(quote))),
        method=method,
    )


def group(sid, status, reason, items, method):
    for n, t in enumerate(items, 1):
        t["id"] = f"{sid}.{n:02}"
    return dict(sid=sid, status=status, reason=reason, items=items, method=method)


def infer(p, role, reg=None):
    return scan(p, role, reg)


def local_coverage(reg, role):
    return [infer(p, role, reg) for p in reg["parts"]]


def review_scope(case, body):
    check(not case["matches"], "已有对标结果。请复制为新的提炼草稿后修改。", 409)
    sid = body.get("sid")
    p = next((p for p in case["reg"]["parts"] if p["sid"] == sid), None)
    check(p, "没有找到对应的外规段落。")
    status = body.get("status")
    check(status in SCOPE, "请判断适用性。")
    reason = clean(body.get("reason"), "标注理由", 600)
    items = []
    rows = body.get("items", [])
    check(isinstance(rows, list) and len(rows) <= 40, "每条最多添加 40 项要求，请分别处理。")
    for r in rows:
        check(isinstance(r, dict), "要求格式无效。")
        quote = source_quote(p["text"], r.get("quote"))
        check(len(compact(quote)) >= 2, "引文未在当前条文中找到，请从原文复制连续文字。")
        title = clean(r.get("task"), "要求", 1200)
        items.append(
            item(
                title,
                quote,
                clean(r.get("subject"), "主体", 120),
                clean(r.get("condition", ""), "条件", 600, True),
                clean(r.get("deadline", ""), "时限", 120, True),
                "人工标注",
            )
        )
        t = items[-1]
        t["deadline"] = clean(r.get("deadline", ""), "时限", 120, True)
        for name, label, size in (
            ("target", "业务对象", 180),
            ("intent", "监管意图", 400),
            ("operation", "操作建议", 600),
            ("inspection", "检查建议", 600),
        ):
            t[name] = clean(r.get(name, ""), label, size, True)
        check(
            not any(fingerprint(other) == fingerprint(t) for other in items[:-1]),
            "请合并相同的要求，或注明各自不同的对象和条件。",
        )
        t["selected"] = r.get("selected") is True
        t["risk"] = clean(r.get("risk", ""), "风险点", 400, True)
        t["tags"] = custom_tags(r.get("tags", []))
    check(status != "适用" or items, "适用条款需至少一项要求。")
    check(status not in ("不适用", "参考") or not items, "参考和不适用的条款不应带有待对标要求。")
    pos = next(i for i, g in enumerate(case["coverage"]) if g["sid"] == sid)
    case["coverage"][pos] = group(sid, status, reason, items, "人工标注")
    return case


def requirements(case):
    lookup = {p["sid"]: p for p in case["reg"]["parts"]}
    return [
        dict(
            **t,
            sid=g["sid"],
            scopeStatus=g["status"],
            path=(lookup[g["sid"]].get("docKey", "") + " " + lookup[g["sid"]]["path"]).strip(),
            loc=lookup[g["sid"]]["loc"],
        )
        for g in case["coverage"]
        for t in g["items"]
    ]
