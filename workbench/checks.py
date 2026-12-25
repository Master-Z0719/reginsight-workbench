"""逐段复核和证据核实。所有提交绑定分析记录与修订号，不改上传的原文。"""

from __future__ import annotations

from copy import deepcopy

from .assurance import assess, edit
from .compare import comparison_inputs, evidence, match, review
from .documents import doc_summary, eligibility
from .extract import item
from .guidance import decorate
from .registry import review_counts
from .signals import fingerprint
from .util import check, clean, compact, now, source_quote

OPERATIONS = {
    "add": "补入解读草稿",
    "omit": "无需提取",
    "later": "稍后核对",
    "confirm": "确认本段",
    "draft": "修改草稿",
    "undo": "撤销上次操作",
    "link": "补充内规依据",
}
HISTORY_LIMIT = 20


def compact_group(g):
    """保存可逆的原始字段。查看时计算的解读和提示由 assess 重新生成。"""
    result = {k: v for k, v in g.items() if k not in ("items", "audit")}
    result["items"] = [
        {k: v for k, v in t.items() if k not in ("reading", "otherSources", "checkKey", "approved")}
        for t in g["items"]
    ]
    return deepcopy(result)


def sid_rows(c, sid):
    return [m for m in c["matches"] if m["id"].startswith(sid + ".")]


def snapshot(c, g):
    return dict(
        group=compact_group(g),
        matches=deepcopy(sid_rows(c, g["sid"])),
        internal=[r["id"] for r in c["internal"]],
        cmpmode=c.get("cmpmode", ""),
        cmpmodel=c.get("cmpmodel", ""),
    )


def restore_matches(c, sid, rows, refresh=False):
    """调整顺序且只重建改动项。新增草稿不沿用其他要求的结论。"""
    other = {m["id"]: m for m in c["matches"] if not m["id"].startswith(sid + ".")}
    old = {m["id"]: m for m in rows}
    ordered = []
    for t in comparison_inputs(c):
        if not t["id"].startswith(sid + "."):
            if t["id"] in other:
                ordered.append(other[t["id"]])
            continue
        if t["id"] in old:
            ordered.append(old[t["id"]])
        elif refresh and c.get("internal") and c.get("cmpmode") != "manual":
            ordered.append(
                match(
                    t,
                    "待补证",
                    "",
                    "要求有新增或修订，原结论不适用。",
                    "请核实内规原文并补充对应依据。",
                    [],
                    "复核后待对照",
                )
            )
    c["matches"] = ordered
    decorate(c)


def find_proof(service, c, b):
    rid = b.get("rid")
    t = next((t for g in c["coverage"] for t in g["items"] if t["id"] == rid), None)
    check(t, "找不到要核对的要求。")
    m = next((m for m in c["matches"] if m["id"] == rid), {})
    key = b.get("doc")
    keys = list(dict.fromkeys(k for k in [m.get("evidence"), *m.get("choices", [])] if k))
    docs = service.originals(c)
    ev = evidence(docs, c["day"])
    payload = dict(candidates=[ev[k] for k in keys if k in ev], day=c["day"], rows=[], total=0)
    if key:
        d = service.store.doc(key)
        q = clean(b.get("query", ""), "搜索词", 100, True)
        skip = b.get("skip", 0)
        check(type(skip) is int and 0 <= skip < 200000, "页码不正确。")
        rows = [
            p
            for p in evidence([d], c["day"]).values()
            if compact(q).casefold() in compact(p["loc"] + p["text"]).casefold()
        ]
        payload.update(rows=rows[skip : skip + 35], total=len(rows))
    return payload


def save_proof(service, c, b, g):
    rid = b.get("rid")
    target = next((t for t in comparison_inputs(c) if t["id"] == rid and t["sid"] == g["sid"]), None)
    check(target, "当前要求不在本次对照范围内，请先在分析工作台调整范围。")
    docs = service.originals(c)
    key = b.get("evidence", "")
    check(isinstance(key, str), "请选择内规原文。")
    if key:
        ref = key.partition("/")[0]
        if not any(d["id"] == ref for d in docs):
            check(len(docs) < 12, "对照内规最多 12 份。")
            d = service.store.doc(ref)
            docs.append(d)
            c["internal"].append(dict(doc_summary(d), eligible=eligibility(d, c["day"])))
    check(docs, "请先在内部制度中心导入并选择一份内规。")
    m = next((m for m in c["matches"] if m["id"] == rid), None)
    if not m:
        check(key, "请先选择要补入的内规原文。")
        if not c["matches"]:
            c["cmpmode"] = "manual"
            c["cmpmodel"] = ""
        m = match(target, "待补证", "", "等待人工补充。", "", [], "人工补证")
        c["matches"].append(m)
        restore_matches(c, g["sid"], sid_rows(c, g["sid"]))
    if key:
        m["choices"] = list(dict.fromkeys([key, *m.get("choices", [])]))[:5]
    review(c, docs, b)


def resolve(g, p, c, b, who, note, when):
    op = b["op"]
    v = next((v for v in g["audit"]["lost"] if v["key"] == b.get("key")), None)
    check(v, "该漏项已经处理或发生变化，请刷新。", 409)
    res = dict(kind=op, source=deepcopy(v), by=who, at=when, note=note)
    if op == "add":
        check(len(g["items"]) < 40, "该段已达到 40 项，请在草稿中合并相同要求。")
        quote = source_quote(p["text"], v["quote"])
        check(len(compact(quote)) >= 2, "该线索未能在原文中定位，请打开本段并手动校正引文。")
        t = item(v["task"], quote, v["subject"] or c["role"], v["condition"], v["deadline"], "人工补入")
        check(
            not any(fingerprint(t) == fingerprint(a) for a in g["items"]),
            "已有一致的解读。核实后可标为无需提取。",
        )
        t["id"] = f"{p['sid']}.{len(g['items']) + 1:02}"
        t["selected"] = False
        res.update(rid=t["id"], task=t["task"])
        g["items"].append(t)
        if g["status"] != "适用":
            g.update(status="待确认", reason="新增要求，适用范围待核实。")
    g.setdefault("decisions", {})[v["key"]] = res
    if op != "later":
        g.update(decision="draft", acknowledged=False, checked=when, note=note, reviewer=who)
    return v["task"]


def perform(service, action, b):
    with service.store.lock:
        c = service.get_case(b)
        ref = c["reg"].get("id")
        d = service.store.state["files"].get(ref)
        check(
            d and (d.get("reading") or {}).get("record") == c["id"],
            "已切换分析版本，请刷新解读页。",
            409,
        )
        check(d["reading"]["state"] == "done", "全文解读结束后才可复核。", 409)
        if action == "reading-proof":
            return find_proof(service, c, b)
        op = "link" if action == "link-proof" else b.get("op")
        check(
            isinstance(op, str) and op in OPERATIONS and (op != "link" or action == "link-proof"),
            "请选择复核操作。",
        )
        stack = c.get("undoReview", []) if c.get("undoRev") == c["rev"] else []
        undo = op == "undo"
        check(not undo or stack, "记录已有其他变动，无法继续撤销。", 409)
        sid = stack[-1]["group"]["sid"] if undo else b.get("sid")
        i = next((i for i, g in enumerate(c["coverage"]) if g["sid"] == sid), None)
        check(i is not None, "找不到该段，请重新进入。")
        p = c["reg"]["parts"][i]
        g = c["coverage"][i]
        before = snapshot(c, g)
        who = clean(b.get("reviewer", ""), "复核人", 70, op != "confirm") or "本机用户"
        note = clean(b.get("note", ""), "说明", 800 if op == "link" else 600, op != "confirm")
        title = ""
        when = now()
        fork = False
        if undo:
            previous = stack.pop()
            c["coverage"][i] = previous["group"]
            current = {d["id"]: d for d in c["internal"]}
            c.update(
                internal=[current[idx] for idx in previous["internal"]],
                cmpmode=previous["cmpmode"],
                cmpmodel=previous["cmpmodel"],
            )
            title = previous["label"]
            assess(c)
            restore_matches(c, sid, previous["matches"])
        elif op == "link":
            save_proof(service, c, b, g)
            title = next(t["task"] for t in g["items"] if t["id"] == b.get("rid"))
        else:
            if op in ("add", "omit", "later"):
                title = resolve(g, p, c, b, who, note, when)
                assess(c)
            else:
                # 用与分析工作台相同的原文、时限和适用范围校验，不能绕过阻断项。
                comparison = c["matches"]
                c["matches"] = []
                edit(c, dict(b, decision="confirmed" if op == "confirm" else "draft"))
                c["matches"] = comparison
                if op == "confirm":
                    check(not c["coverage"][i]["audit"]["lost"], "本段还有疑似漏项，请先处理。")
            new = c["coverage"][i]
            old_byid = {t["id"]: t for t in before["group"]["items"]}

            def same(t):
                old = old_byid.get(t["id"], {})
                return all(
                    t.get(k, "") == old.get(k, "")
                    for k in ("task", "quote", "subject", "condition", "deadline", "target")
                )

            keep = {
                t["id"] for t in new["items"] if same(t) and before["group"]["status"] == new["status"]
            }
            keep_rows = [m for m in before["matches"] if m["id"] in keep]
            if op != "later" and c["matches"]:
                restore_matches(c, sid, keep_rows, True)
                fork = before["matches"] != sid_rows(c, sid)
        if not undo:
            before["label"] = OPERATIONS[op] + (" · " + title if title else "")
            stack.append(before)
        if fork:
            c["parent"] = dict(id=c["id"], rev=c["rev"], reason="逐条复核修订")
        c["undoReview"] = stack[-HISTORY_LIMIT:]
        c["undoRev"] = 1 if fork else c["rev"] + 1
        c.setdefault("reviewLog", []).append(
            dict(
                op=op,
                label=OPERATIONS[op],
                by=who,
                at=when,
                note=note,
                sid=sid,
                path=p["path"],
                task=title,
                key=b.get("key", "") if op in ("add", "omit", "later") else "",
            )
        )
        saved = service.store.write(c, fork)
        return dict(
            rev=saved["rev"], record=saved["id"], review=review_counts(saved), sid=sid, undo=bool(stack)
        )
