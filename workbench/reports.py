"""填入随附的 Excel 模板，或生成适合打印的独立 HTML。"""

from __future__ import annotations

import io
import math
import re
import unicodedata
import zipfile
from datetime import date
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET

from .compare import STATES
from .extract import requirements
from .util import now

TEMPLATE = Path(__file__).parent / "assets" / "assessment-template.xlsx"
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
ET.register_namespace("x", NS)


def tag(x):
    return "{" + NS + "}" + x


def tables(c, ev):
    reg = c["reg"]
    links = {r["id"]: r for r in c["matches"]}
    results = []
    actions = []
    sources = []
    for req in requirements(c):
        m = links.get(req["id"], {})
        seg = ev.get(m.get("evidence"), {})
        empty = "未纳入" if links else "未对标"
        reviewed = "已复核" if m.get("reviewed") else "未复核" if m else empty
        state = m.get("status", empty)
        label = (seg["title"] + " / " + seg["version"] + " / " + seg["eligible"]) if seg else ""
        results.append(
            [
                req["id"],
                state,
                reviewed,
                req["task"],
                m.get("reason", ""),
                m.get("action", ""),
                req["path"] + " " + req["loc"],
                req["quote"],
                label,
                seg.get("loc", ""),
                seg.get("text", ""),
                req["subject"],
                req["condition"],
                req["deadline"],
                m.get("reviewer", ""),
                m.get("note", ""),
                m.get("method", req["method"]),
                m.get("initial", ""),
                req["scopeStatus"],
                m.get("checked_at", "")[:19].replace("T", " "),
            ]
        )
        if m and state not in ("已覆盖", "不适用"):
            due = date.fromisoformat(m["due"]) if m["due"] else ""
            actions.append(
                [
                    req["id"],
                    state,
                    m["phase"],
                    m["owner"],
                    due,
                    m["action"],
                    m["reason"],
                    reviewed,
                    m["note"],
                    req["task"],
                ]
            )
    coverage = {g["sid"]: g for g in c["coverage"]}
    for p in reg["parts"]:
        g = coverage[p["sid"]]
        src = p.get("docUrl") or reg["url"]
        if p["kind"] == "附件":
            src = next(
                (
                    f["url"]
                    for f in reg["annexes"]
                    if f["name"] == p["chapter"] and f.get("docKey") == p.get("docKey")
                ),
                "",
            )
        sources.append(
            [
                p["sid"],
                (p.get("docKey", "") + " " + p["path"]).strip(),
                g["status"],
                len(g["items"]),
                g["reason"],
                p["text"],
                p["chapter"],
                p["loc"],
                g["method"],
                src,
            ]
        )
    info = [
        ["外规名称", reg["subject"] or reg["title"]],
        ["文号", reg["number"]],
        ["评估日", c["day"]],
        ["角色", c["role"]],
        ["业务范围", c["scope"] or "未限定"],
        ["来源及版本", reg["source"] + "  " + reg["version"]],
        ["效力核对", reg["status"] or "待核实"],
        ["发文机关", reg["issuer"]],
        ["编号条文数", reg["count"]],
        ["附件数", len(reg["annexes"])],
        ["外规提炼", c["model"] or "本地提炼"],
        ["内规对标", c["cmpmodel"] or ("本地对标" if links else "尚未对标")],
        ["记录编号", c["id"]],
        ["导出时间", now()[:19].replace("T", " ")],
        ["复核说明", "未复核内容均为候选。未定位到证据时，应补查现行内规。整改跟踪表记录导出时的事项。"],
        ["原件地址", reg["url"]],
        ["来源提示", reg["note"] or "使用前核对效力和附件。"],
    ]
    info.extend(review_info(c))
    for i, f in enumerate(c["internal"], 1):
        info.append(
            [
                f"内规 {i}",
                f["title"] + " / " + f["version"] + " / " + f["eligible"] + " / " + f["filename"],
            ]
        )
        if f["warnings"]:
            info.append([f"内规 {i} 解析提示", " ".join(f["warnings"])])
    for k, title in [("extract", "提炼"), ("compare", "对标")]:
        trace = c.get("trace", {}).get(k)
        if trace:
            info.append(["AI " + title + "调用记录", trace_summary(trace)])
            for b in trace["batches"]:
                info.append([title + f"第 {b['batch']} 批", batch_summary(b)])
    if links:
        last = len(results) + 5
        for st in (*STATES, "已复核"):
            col = "C" if st == "已复核" else "B"
            amount = sum(row[2 if col == "C" else 1] == st for row in results)
            info.append([st, (f"COUNTIFS('对标结果'!{col}6:{col}{last},\"{st}\")", amount)])
    results.sort(key=lambda row: row[1] == "未纳入")
    return [results, actions, sources, info]


def scope_label(c):
    if not c["matches"]:
        return "尚未开展内规对照"
    if c.get("comparison") == "focus":
        return f"按业务重点试对标 {len(c['matches'])} 项，其余要求未纳入。初筛仍需核对完整性。"
    if c.get("comparison") == "confirmed":
        return f"仅对标人工确认的 {len(c['matches'])} 项，其余候选未纳入。"
    if c.get("internal") and all(v.get("sample") for v in c["internal"]):
        return "教学案例试对标，内规和差异为演示材料。"
    return "草稿试对标，含未确认的外规候选。"


def extraction_tables(c):
    """逐个动作和逐个提示分别导出，保持稳定索引和处理依据。"""
    details = []
    flags = []
    parts = {p["sid"]: p for p in c["reg"]["parts"]}
    for caution in c.get("audit", {}).get("sourceWarnings", []):
        flags.append(
            [
                "全文",
                "待核对",
                "版本提示",
                c["reg"]["number"],
                caution,
                "",
                c["reg"]["title"],
                "",
                "",
                "",
            ]
        )
    for g in c["coverage"]:
        p = parts[g["sid"]]
        loc = " ".join(filter(None, [p.get("docKey"), p["path"], p["loc"]]))
        check = g.get("audit", {})
        related = "、".join(dict.fromkeys(x["sid"] + " " + x["kind"] for x in check.get("related", [])))
        for t in g["items"]:
            read = t.get("reading", {})
            labels = read.get("labels", [])
            basis = "，".join(
                f"{axis}用{labels[j]}"
                for j, axis in [(0, "意图"), (3, "操作"), (4, "检查")]
                if len(labels) > j
            )
            details.append(
                [
                    t["id"],
                    "已确认" if t.get("approved") else "待复核",
                    read.get("requirement", t["task"]),
                    read.get("audience", t["subject"]),
                    read.get("intent", ""),
                    read.get("operation", ""),
                    read.get("inspection", ""),
                    read.get("kind", ""),
                    t.get("deadline", ""),
                    t["quote"],
                    loc,
                    t.get("checkKey", ""),
                    g["status"],
                    basis,
                    g.get("reviewer", ""),
                    g.get("note", ""),
                    "\n".join(t.get("otherQuotes", [])),
                    related,
                    "、".join(read.get("tags", [])),
                    read.get("risk", ""),
                    read.get("riskSource", ""),
                    t.get("roleRelation", ""),
                    "是" if t.get("focused") else ("否" if c.get("project") else ""),
                    p.get("docTitle", c["reg"]["title"]),
                ]
            )
        for msg in check.get("notes", []):
            status = (
                "暂缓确认" if msg["level"] == "阻断" else ("待核对" if check.get("open") else "已说明")
            )
            flags.append(
                [
                    p["sid"],
                    status,
                    msg["kind"],
                    msg["rid"],
                    msg["message"],
                    msg.get("evidence") or "见外规覆盖表 " + p["sid"] + " 原文",
                    loc,
                    g.get("reviewer", ""),
                    g.get("note", ""),
                    g.get("checked", "")[:19].replace("T", " "),
                ]
            )
        for change in g.get("changes", []):
            before = change["before"].get("findings", [])
            detail = "、".join(dict.fromkeys(f["kind"] + " " + f["rid"] for f in before))
            flags.append(
                [
                    p["sid"],
                    "历史记录",
                    change["action"],
                    "",
                    "修改前的提示　" + detail if detail else "修改前未记录提示。",
                    "",
                    loc,
                    change["by"],
                    change["note"],
                    change["at"][:19].replace("T", " "),
                ]
            )
        for attempt in g.get("attempts", []):
            flags.append(
                [
                    p["sid"],
                    "历史记录",
                    "重提未采用",
                    "",
                    attempt["reason"],
                    "",
                    loc,
                    attempt["by"],
                    "本段保留此前结果。",
                    attempt["at"][:19].replace("T", " "),
                ]
            )
    return [details, flags]


def sources_and_actions(c, ev):
    """保留选规过程，并把有证据的修改建议和缺材料的待补清单分开。"""
    project = c.get("project")
    extra = []
    if project:
        for r in sorted(project["choices"], key=lambda r: not r["selected"]):
            extra.append(
                [
                    r["docKey"],
                    "已选" if r["selected"] else "未选",
                    r["title"],
                    r["number"],
                    r["issuer"],
                    r["version"],
                    r["status"],
                    r["relevance"],
                    "、".join(r["hitTerms"]),
                    r["url"],
                ]
            )
        for r in project["rejected"]:
            extra.append(["", "未读取", r["title"], "", "", "", "", r["reason"], "", ""])
    else:
        r = c["reg"]
        extra.append(
            [
                "单份",
                "已选",
                r["title"],
                r["number"],
                r["issuer"],
                r["version"],
                r["status"],
                "单份精读",
                "",
                r["url"],
            ]
        )
    suggestions = []
    missing = []
    by = {r["id"]: r for r in requirements(c)}
    for m in c["matches"]:
        req = by[m["id"]]
        seg = ev.get(m["evidence"], {})
        route = m.get("route")
        if not route:
            route = {"冲突": "修改建议", "部分覆盖": "修改建议", "待补证": "待补清单"}.get(
                m["status"], ""
            )
        if route not in ("修改建议", "待补清单"):
            continue
        loc = " ".join((seg.get("title", ""), seg.get("version", ""), seg.get("loc", ""))).strip()
        item = [
            m["id"],
            m["status"],
            "已复核" if m["reviewed"] else "待复核",
            req["task"],
            m["reason"],
            m["action"],
            req["path"] + " " + req["loc"],
            req["quote"],
            loc,
            seg.get("text", ""),
            req.get("reading", {}).get("risk", ""),
            "、".join(req.get("reading", {}).get("tags", [])),
            m["owner"],
            m["due"],
            m["note"],
        ]
        (suggestions if route == "修改建议" else missing).append(item)
    return [extra, suggestions, missing]


def printable_scope(c, data):
    def h(v):
        return escape(str(v))

    if not c.get("project"):
        return ""
    selected = [row for row in data[0] if row[1] == "已选"]
    names = "".join(
        f"<tr><td>{h(r[0])}</td><td>{h(r[6])}</td><td>{h(r[2])}<br>{h(r[3])}　{h(r[5])}<br><small>{h(r[9])}</small></td></tr>"
        for r in selected
    )
    notes = ""
    if c["matches"]:
        for name, rows in zip(("修改建议", "待补清单"), data[1:]):
            pointers = "".join(f'<a href="#item-{h(v[0])}">{h(v[0])}</a>　' for v in rows)
            notes += f"<h2>{name} · {len(rows)} 项</h2><p>{pointers or '当前范围内未列出该类条目。'}</p>"
        notes += "<p>可点编号查看理由与建议。待补事项先核实材料和适用性，不能直接判定制度缺失。</p>"
    return (
        "<h2>本次选取的监管文件</h2><table><thead><tr><th>文件号</th><th>版本核实</th><th>外规及原件</th></tr></thead><tbody>"
        + names
        + "</tbody></table>"
        + notes
    )


def review_info(c):
    a = c.get("audit", {})
    info = [["对标范围", scope_label(c)]]
    project = c.get("project")
    if project:
        info.extend(
            [
                ["业务类型", project["topic"]],
                ["检索词", "、".join(project["terms"])],
                [
                    "外规查找",
                    f"{project['basis']}，查看 {project['scanned']} 份，推荐 {project['found']} 份，选用 {project['selected']} 份。候选不等于适用。",
                ],
                ["业务重点", f"按关键词和角色初筛 {a['focused']} 项，仅作复核提示。"],
            ]
        )
        if project["partial"] or project["rejected"]:
            info.append(["检索范围提示", "有未读取的文件或目录结果。请补查正式资料。"])
        if c.get("screening"):
            s = c["screening"]
            info.append(
                [
                    "内规筛选",
                    f"筛查 {s['total']} 份，建议核对 {s['found']} 份，选择 {len(s['chosen'])} 份。",
                ]
            )
            for d in s["chosen"]:
                info.append(["选入的内规", d["title"] + "，" + d["reason"]])
    if c.get("internal") and all(f.get("sample") for f in c["internal"]):
        info.append(["演示说明", "内规为虚构练习材料，对标结果不得用于真实业务。"])
    if a:
        kind = (
            "教学清单按原句和动作逐项核对，不能据此计算模型准确率。"
            if a["reference"]
            else "普通文件按原文线索检查，未列出疑点不表示提炼完整。"
        )
        info.extend(
            [
                ["检查依据", a["standard"] + "。" + kind],
                [
                    "原文处理",
                    f"共 {a['total']} 段，登记 {a['registered']} 段，失败 {a['failed']} 段，未处理 {a['unprocessed']} 段。",
                ],
                [
                    "外规确认",
                    f"共 {a['tasks']} 项候选，已确认 {a['approved']} 项，另有 {a['needs']} 段提示需核对。",
                ],
                [
                    "核对进度",
                    f"已对应 {a['matched']} 个线索，未对应 {a['missing']} 个，重复 {a['duplicates']} 个。处理说明见检查明细。",
                ],
            ]
        )
    for index, trace in enumerate(c.get("retries", []), 1):
        info.append([f"第 {index} 次 AI 重提", trace_summary(trace)])
        for b in trace["batches"]:
            info.append([f"重提 {index} 第 {b['batch']} 批", batch_summary(b)])
    if c.get("parent"):
        info.append(["源记录", c["parent"]["id"] + " / " + c["parent"]["reason"]])
    return info


def printable_flags(flags):
    if not flags:
        return "<p>本次规则检查未列出疑点。仍需核实适用范围和原文。</p>"
    rows = []
    for sid, state, kind, key, msg, excerpt, loc, by, note, at in flags:
        origin = " · ".join(filter(None, (str(sid), str(key))))
        desc = " · ".join(filter(None, (by, note, at)))
        rows.append(
            f"<tr><td>{escape(origin)}</td><td>{escape(state)}<br>{escape(kind)}</td>"
            f"<td>{escape(msg)}<br><small>{escape(desc)}</small></td></tr>"
        )
    return (
        "<table><thead><tr><th>位置</th><th>检查项</th><th>说明</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )


def printable_reading(row):
    if not row:
        return ""
    labels = ("监管要求", "适用对象", "监管意图", "操作要求", "检查重点")
    body = "".join(f"<p><b>{lb}</b>　{escape(v)}</p>" for lb, v in zip(labels, row[2:7]))
    note = "　".join(filter(None, [row[14], row[15]]))
    extra = "<p><b>补充引文</b>　" + escape(row[16]) + "</p>" if row[16] else ""
    if len(row) > 19:
        body += (
            "<p><b>业务标签</b>　"
            + escape(row[18])
            + "</p><p><b>风险点</b>　"
            + escape(row[19])
            + "　"
            + escape(row[20])
            + "</p>"
        )
    return (
        f"<section><b>五维解读 · 外规{escape(row[1])}</b>　{escape(note)}{body}{extra}"
        f"<small>{escape(row[13])}</small></section>"
    )


def trace_summary(trace):
    return (
        f"模型 {trace['model']}，{len(trace['batches'])} 次调用，共提交 {trace['submitted']} 条，"
        f"{trace['validated']} 条通过格式与引文检查，{trace['failed']} 条待人工处理。"
    )


def batch_summary(b):
    raw = "、".join(b["ids"])
    if b["evidence"]:
        raw += f"，候选证据 {b['evidence']} 段次"
    if b["rejected"]:
        raw += "，未通过检查 " + "、".join(b["rejected"])
    return raw


def lines(v, width):
    def chars(t):
        return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in t)

    return sum(max(1, math.ceil(chars(s) / max(width * 0.82 - 2, 4))) for s in str(v).split("\n"))


def fill(xml, rows, index):
    ws = ET.fromstring(xml)
    grid = ws.find(tag("sheetData"))
    samples = grid.findall(tag("row"))[-2:]
    styles = [[c.get("s", "0") for c in tr] for tr in samples]
    widths = [
        float(c.get("width"))
        for c in ws.find(tag("cols"))
        for _ in range(int(c.get("min")), int(c.get("max")) + 1)
    ]
    for sample in samples:
        grid.remove(sample)
    for i, values in enumerate(rows, 6):
        height = max(30, min(409, max(lines(x, w) for x, w in zip(values, widths)) * 16 + 12))
        if len(values) != len(widths):
            raise ValueError("导出模板列数与数据不符，请核对报表版本。")
        tr = ET.SubElement(grid, tag("row"), r=str(i), ht=str(height), customHeight="1")
        for j, v in enumerate(values):
            cell = ET.SubElement(tr, tag("c"), r=chr(65 + j) + str(i), s=styles[i % 2][j])
            if isinstance(v, date):
                v = (v - date(1899, 12, 30)).days
            if isinstance(v, tuple):
                ET.SubElement(cell, tag("f")).text = v[0]
                ET.SubElement(cell, tag("v")).text = str(v[1])
            elif isinstance(v, (float, int)):
                ET.SubElement(cell, tag("v")).text = str(v)
            elif v:
                cell.set("t", "inlineStr")
                value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", str(v))
                t = ET.SubElement(ET.SubElement(cell, tag("is")), tag("t"))
                t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                t.text = value
    end = len(rows) + 5
    if index != 3 and rows:
        ws.insert(
            list(ws).index(grid) + 1,
            ET.Element(tag("autoFilter"), ref=f"A5:{chr(64 + len(widths))}{end}"),
        )
        for pane in ws.iter(tag("pane")):
            pane.set("xSplit", "1")
            pane.set("activePane", "bottomRight")
            pane.set("topLeftCell", "B6")
    for cond in ws.findall(tag("conditionalFormatting")):
        if not rows:
            ws.remove(cond)
            continue
        letter = "C" if index == 2 else "B"
        cond.set("sqref", f"{letter}6:{letter}{end}")
        for rule in cond:
            if rule.get("text") and rule.find(tag("formula")) is None:
                ET.SubElement(
                    rule, tag("formula")
                ).text = f'NOT(ISERROR(SEARCH("{rule.get("text")}",{letter}6)))'
    return ET.tostring(ws, encoding="utf-8", xml_declaration=True)


def xlsx(c, ev):
    data = tables(c, ev) + extraction_tables(c) + sources_and_actions(c, ev)
    out = io.BytesIO()
    with zipfile.ZipFile(TEMPLATE) as original, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dest:
        for path in original.namelist():
            blob = original.read(path)
            found = re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", path)
            if found:
                n = int(found[1]) - 1
                blob = fill(blob, data[n], n)
            dest.writestr(path, blob)
    return out.getvalue()


def printable(c, ev):
    h = escape
    r = c["reg"]
    d = tables(c, ev)
    details, flags = extraction_tables(c)
    readings = {row[0]: row for row in details}
    cards = []
    severity = {"冲突": 0, "部分覆盖": 1, "待补证": 2, "待复核": 3}
    scope = printable_scope(c, sources_and_actions(c, ev))
    for row in sorted(d[0], key=lambda x: severity.get(x[1], 4)):
        if row[1] == "未纳入":
            continue
        (
            rid,
            state,
            review,
            task,
            reason,
            action,
            loc,
            quote,
            label,
            position,
            excerpt,
            subject,
            condition,
            due,
            reviewer,
            note,
            method,
            initial,
            app,
            stamp,
        ) = [h(str(v)) for v in row]
        m = next((x for x in c["matches"] if x["id"] == rid), None)
        owner = "　".join(h(x) for x in (m["phase"], m["owner"], m["due"]) if x) if m else ""
        cards.append(f"""<article id="item-{rid}"><small>{rid}　{loc}　{method}　{review}</small>
        <h2><span>{state}</span>{task}</h2><p>{subject}　{app}　{condition}　{due}</p>
        <blockquote><b>外规原句</b>　{quote}</blockquote>
        {printable_reading(readings.get(rid))}
        <blockquote><b>内规依据</b>　{label} {position}<br>{excerpt or "暂无已选证据"}</blockquote>
        <p><b>判断理由</b>　{reason or "尚未对标"}</p>
        <p><b>建议措施</b>　{action or "待补充"}　{owner}</p>
        <p><b>复核记录</b>　{reviewer}　{note or "暂无"}　{stamp}</p></article>""")
    counts = "　".join(f"{v} {sum(x[1] == v for x in d[0])}" for v in STATES)
    source = "".join(
        f"<tr><td>{h(p[0])}　{h(p[1])}</td><td>{h(p[2])}</td><td>{p[3]}</td><td>{h(p[4])}</td></tr>"
        for p in d[2]
    )
    files = (
        "、".join(h(f["title"] + " / " + f["version"] + " / " + f["eligible"]) for f in c["internal"])
        or "尚未选择内规"
    )
    failed = sum(p[2] == "失败" for p in d[2])
    activity = "".join(
        f"<p>AI {label}　{h(trace_summary(c['trace'][key]))}</p>"
        for key, label in [("extract", "提炼"), ("compare", "对标")]
        if key in c.get("trace", {})
    )
    summary = "".join("<p><b>" + h(k) + "</b>　" + h(v) + "</p>" for k, v in review_info(c))
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none'">
    <title>外规内化分析记录</title><style>
    body{{font:15px/1.8 'Microsoft YaHei',sans-serif;color:#172e2b;max-width:920px;margin:28px auto;padding:0 20px;overflow-wrap:anywhere}}
    header{{border-top:5px solid #125b4d;padding:20px 0}}h1{{font-size:26px;line-height:1.5;margin:10px 0}}small{{color:#47655e}}
    h2{{font-size:18px;line-height:1.6;margin:8px 0}}span{{background:#ebf1e7;color:#125648;padding:3px 8px;margin-right:10px}}
    article{{padding:20px 0;border-top:1px solid #becdc6;break-inside:avoid}}p{{margin:6px 0}}blockquote{{background:#f3f6f3;padding:10px 14px;margin:7px 0;white-space:pre-wrap}}
    a{{color:#075943}}article:target{{outline:2px solid #72a69a}}section{{background:#f2f6f9;padding:9px 14px;margin:7px 0}} th:first-child{{width:19%}}th:nth-child(2){{width:20%}}
    table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #ccc;padding:6px;text-align:left}}tr{{break-inside:avoid}}
    @media print{{@page{{size:A4;margin:1.5cm}}body{{font-size:10pt;padding:0;margin:0}}h2{{font-size:12pt}}}}
    </style><header><b>RegInsight　/　外规内化分析记录</b><h1>{h(r["subject"] or r["title"])}</h1><p>{h(r["number"] or "")}</p>
    <p>{h(r["issuer"])}　{h(r["version"])}　{h(r["status"] or "效力待核")}</p><p>分析角色　{h(c["role"])}　{h(c["scope"])}　评估日　{c["day"]}</p>
    <p>选用内规　{files}</p><p>{r["count"]} 个一级编号，{len(d[2])} 段已登记，{failed} 段失败，{len(d[0])} 项候选要求，{sum(x[2] == "已复核" for x in d[0])} 项已复核</p>
    <p><b>{counts if c["matches"] else "尚未开展内规对照"}</b></p><p>提炼方式　{h(c["model"] or "本地提炼")}　对标方式　{h(c["cmpmodel"] or ("本地对标" if c["matches"] else "未对标"))}</p>
    {activity}<p>待核事项和引文须回查原件。缺少证据不能直接推断违规。{h(r["note"])}</p><small>原文　{h(r["url"] or "请查阅所选文件或演练原文")}<br>记录　{c["id"]}　导出于 {h(now()[:19].replace("T", " "))}</small></header>
    {summary}{scope}
    <h2>逐项依据与五维解读</h2><p>监管要求是归纳。意图、操作建议和检查重点仅供复核，不能替代原文。</p>
    {"".join(cards)}<h2>检查明细</h2>{printable_flags(flags)}<h2>外规逐条处理情况</h2><table><thead><tr><th>编号及位置</th><th>适用性</th><th>要求数</th><th>依据</th></tr></thead><tbody>{source}</tbody></table></html>""".encode(
        "utf8"
    )
