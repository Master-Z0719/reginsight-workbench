"""独立、可回查的交付版本。源记录后续变动不影响已归档的原件。"""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
from html import escape

from .compare import evidence
from .documents import segment
from .extract import requirements
from .guidance import draft_clause
from .projects import project_view
from .reports import printable, xlsx
from .util import check, clean, dumps, now, uid

FORMATS = {
    "html": "差异分析报告",
    "xlsx": "对照与整改工作簿",
    "json": "结构化分析记录",
    "actions": "整改与补证清单",
    "responsibility": "责任分工表",
    "revision": "制度修订草案",
    "brief": "管理层简报",
    "response": "问答纪要",
}


def article(title, lead, sections):
    def h(value):
        return escape(str(value))

    def display(table):
        return (
            "<table>"
            + "".join("<tr><th>" + h(k) + "</th><td>" + h(v) + "</td></tr>" for k, v in table if v)
            + "</table>"
        )

    parts = "".join(
        "<section><h2>" + h(heading) + "</h2>" + display(rows) + "</section>"
        for heading, rows in sections
    )
    return (
        """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none'"><title>"""
        + h(title)
        + """</title>
    <style>*{box-sizing:border-box}body{margin:0;background:#f3f6f4;color:#16302a;font:15px/1.8 'Microsoft YaHei',sans-serif}main{max-width:950px;margin:auto;padding:26px}
    header{padding:28px;background:#123e34;color:white;border-radius:16px}header b{letter-spacing:.04em;color:#d4f7a4}h1,h2,p{margin:0}h1{font-size:27px;margin:10px 0}
    h2{font-size:17px;margin-bottom:10px}section{padding:22px;margin:14px 0;background:white;border:1px solid #d9e6df;border-radius:15px;break-inside:avoid}th,td{vertical-align:top;padding:9px 8px;border-top:1px solid #deebe5;white-space:pre-wrap}th{color:#20634f;text-align:left;width:19%;font-weight:500}table{width:100%;border-collapse:collapse;table-layout:fixed}
    main{overflow-wrap:anywhere}footer{font-size:13px;color:#465e55}@media(max-width:520px){main{padding:10px}header,section{padding:15px}th{width:26%}}@media print{body{font-size:10pt;background:white}main{padding:0}header,header b{color:#18362e;background:white}header{padding:12px}section{padding:13px;border-radius:0}}</style></head>
    <body><main><header><b>RegInsight.　/　工作底稿</b><h1>"""
        + h(title)
        + "</h1><p>"
        + h(lead)
        + "</p></header>"
        + parts
        + "<footer>仅依据本次所选资料。归档时间 "
        + h(now())
        + "。结论、版本、适用性和落实情况均需人工复核，原始资料未改动。</footer></main></body></html>"
    ).encode("utf8")


def report_sections(kind, p, c, ev):
    taskrows = [t for t in p["work"] if not t.get("taskReview")]
    matches = c["matches"] if c else []
    lookup = {t["id"]: t for t in requirements(c)} if c else {}
    rules = (
        [r["title"] + "（" + r["version"] + "）" for r in c["reg"].get("documents", [c["reg"]])]
        if c
        else p["external"]
    )
    inside = [v["title"] + "（" + v["version"] + "）" for v in c["internal"]] if c else p["internal"]
    items = [
        (
            "本次范围",
            [
                ("项目", p["title"]),
                ("业务", p["business"]),
                ("角色", c["role"] if c else p["role"]),
                ("评估日", c["day"] if c else ""),
                ("外部依据", "、".join(rules) or "待选择"),
                ("内部制度", "、".join(inside) or "待选择"),
                ("交付目标", p["goal"] or "待确认"),
                (
                    "来源记录",
                    ("尾号 " + c["id"][-7:] + " · 第 " + str(c["rev"]) + " 版") if c else "项目记录",
                ),
                (
                    "状态",
                    "已人工复核 "
                    + str(sum(bool(r["reviewed"]) for r in matches))
                    + " / "
                    + str(len(matches))
                    + " 条对照结果。"
                    if c
                    else "未关联分析结果",
                ),
            ],
        )
    ]
    if kind == "responsibility":
        for t in taskrows:
            items.append(
                (
                    t["code"] + "　" + t["title"],
                    [
                        ("项目步骤", t["phase"]),
                        ("工作类别", t["skill"]),
                        ("负责", t["owner"] or "待分派"),
                        ("协作方", t["partners"] or "待确认"),
                        ("计划截止", t["due"] or "待定"),
                        ("优先级", t["priority"]),
                        ("进度", str(t["progress"]) + "% · " + t["status"]),
                        ("进展", t["note"]),
                        ("下一步", t["next"]),
                    ],
                )
            )
        for t in p["work"]:
            info = t.get("taskReview")
            if info:
                items.append((t["code"]+"　"+t["title"],[
                    ("分组",info.get("label") or ("历史待办" if info["kind"]=="history" else "待核对")),
                    ("说明",info["message"]),("核对依据",(t.get("resolution") or {}).get("reason","待确认"))]))
        if not p["work"]:
            items.append(("项目分工", [("当前情况", "尚无任务分工，请补充具体工作与责任人。")]))
    elif kind == "brief":
        stats = p["metrics"]
        items.append(
            (
                "进度与决策事项",
                [
                    (
                        "工作进度",
                        f"共 {stats['total']} 项，其中 {stats['remaining']} 项未完成。各项平均进度 {stats['average']}%。"
                        if stats["total"]
                        else "尚未安排任务。",
                    ),
                    (
                        "分析结果",
                        "，".join(
                            f"{k} {v} 项" for k, v in Counter(r["status"] for r in matches).items()
                        )
                        or "尚未进行条款对照。",
                    ),
                    (
                        "人工标记高风险",
                        "、".join(
                            r["code"] + " " + r["title"]
                            for r in p["activeRisks"]
                            if c and r["study"] == c["id"]
                        )
                        or "当前没有人工标记，请复核其余结果。",
                    ),
                    (
                        "待协作",
                        "\n".join(
                            t["title"]
                            + " · "
                            + (t["owner"] or "未分派")
                            + " / "
                            + (t["partners"] or "待确认")
                            for t in taskrows
                            if t["status"] != "已完成" and (t["partners"] or t["status"] == "待协同")
                        )
                        or "暂无协作标注。",
                    ),
                    (
                        "后续工作",
                        "\n".join(
                            t["title"]
                            + " · "
                            + (t["next"] or "请确认下一步")
                            + " · "
                            + (t["due"] or "日期待定")
                            for t in taskrows
                            if t["status"] != "已完成"
                        )
                        or "暂无待处理工作。",
                    ),
                ],
            )
        )
    else:
        for i, m in enumerate(matches, 1):
            if m["status"] in ("不适用", "已覆盖"):
                continue
            t = lookup[m["id"]]
            v = ev.get(m["evidence"], {})
            heading = f"GAP-{i:03d}　{m['status']}　·　" + ("已复核" if m["reviewed"] else "待复核")
            detail = [
                ("监管要求", t["task"]),
                ("外规位置", m["id"] + " · " + t["path"] + " " + t["loc"]),
                ("外规原文", t["quote"]),
                ("内规位置", v["title"] + " · " + v["loc"] if v else "现有证据不足"),
                ("内规原句", v.get("text")),
                ("理由", m["reason"]),
                ("建议与补证", m["action"]),
            ]
            if kind == "revision":
                if m["status"] in ("冲突", "部分覆盖") and v:
                    detail.append(("拟修改内容", draft_clause(t)))
                else:
                    detail.append(("修订前提", "先确认适用性并补齐依据。未核实前保留原制度。"))
            detail.extend(
                [
                    ("责任部门", m["owner"] or "待明确"),
                    ("计划日", m["due"] or "待定"),
                    ("跟进", m["phase"]),
                    ("复核说明", m["note"]),
                ]
            )
            items.append((heading, detail))
        if len(items) == 1:
            items.append(
                (
                    "当前状态",
                    [("核对情况", "本次对照没有列出待修改或待补证项目，请复核分析范围和未纳入要求。")],
                )
            )
    return items


def as_text(sections):
    return "\n".join(
        header + "\n" + "\n".join(k + "　" + str(v) for k, v in rows if v) for header, rows in sections
    )


class Publications:
    def save_publication(
        self, name, raw, narrative, project="", study=None, ext="html", kind="", answer=""
    ):
        # 归档的是生成时的副本，跟后面修改中的项目分开。
        with self.store.lock:
            versions = [
                v
                for v in self.store.state["files"].values()
                if v["module"] == "outputs" and v["title"] == name
            ]
            count = 1 + len(versions)
            while any(v["version"] == f"V{count}" for v in versions):
                count += 1
            label = f"V{count}"
            notes = []
            excerpt = narrative
            if len(excerpt) > 110000:
                notes.append("交付文件内容较多，仅前 11 万字可用于检索，完整内容请下载原件。")
                excerpt = excerpt[:110000]
            if excerpt.count("\n") > 2100:
                notes.append("为便于检索，已将报告中的换行合并。")
                excerpt = excerpt.replace("\n", "　")
            segments = segment([excerpt])
            ident = uid("F")
            doc = dict(
                module="outputs",
                kind=ext.upper(),
                id=ident,
                filename="RegInsight-"
                + (FORMATS.get(kind, "交付件"))
                + "-"
                + label
                + "-"
                + ident[-6:]
                + "."
                + ext,
                title=name,
                version=label,
                status="草案",
                text=excerpt,
                segments=segments,
                count=len(segments),
                length=len(excerpt),
                created=now(),
                date=now()[:10],
                sample=False,
                effective="",
                until="",
                project=project,
                digest=sha256(raw).hexdigest(),
                study=study["id"] if study else "",
                revision=study["rev"] if study else 0,
                response=answer,
                format=kind,
                warnings=notes,
            )
            return self.store.add(doc, raw)

    def archive(self, c, ext, raw):
        from .assistant import case_knowledge

        text = "\n".join(k + "　" + v for k, v in case_knowledge(c, self.store))
        return self.save_publication(
            c["reg"]["title"] + " · " + FORMATS[ext], raw, text, c["initiative"], c, ext, ext
        )

    def publish(self, b):
        fmt = b.get("format")
        check(fmt in FORMATS, "请选择交付类型。")
        if fmt == "response":
            a = self.answer_by_id(b.get("answer"))
            project = b.get("project") or a.get("project", "")
            if project:
                self.store.initiative(project)
            check(not a.get("project") or project == a["project"], "该回答已关联其他项目。")
            title = clean(b.get("title") or a["question"][:56] + " · 问答纪要", "交付名称", 180)
            sections = [
                (
                    "本次讨论",
                    [
                        ("问题", a["question"]),
                        ("回答", a["answer"]),
                        ("来源", a["model"]),
                        ("提示", a["notice"]),
                    ],
                )
            ]
            sections.extend(
                (r["eid"] + "　" + r["title"], [("位置", r["loc"]), ("引用", r["quote"])])
                for r in a["citations"]
            )
            return self.save_publication(
                title,
                article(title, "根据所选问答整理，供复核。", sections),
                as_text(sections),
                project,
                kind=fmt,
                answer=a["id"],
            )
        p = project_view(self.store.initiative(b.get("project")), self.store.state)
        check(p["rev"] == b.get("rev"), "项目内容已变化，请刷新后再生成。", 409)
        selected = b.get("study", p["current"])
        check(not selected or selected in p["studies"], "所选分析属于其他项目。")
        c = self.store.case(selected) if selected else None
        if fmt in ("html", "xlsx", "json", "actions", "revision"):
            check(c, "先为这个项目选择一份分析记录。")
        if fmt in ("actions", "revision"):
            check(c["matches"], "先完成外规和内规对照，再生成整改或修订建议。")
        ev = evidence(self.originals(c), c["day"]) if c else {}
        if fmt in ("html", "xlsx", "json"):
            if fmt == "html":
                raw = printable(c, ev)
            elif fmt == "xlsx":
                raw = xlsx(c, ev)
            else:
                raw = dumps(
                    dict(
                        analysis=c,
                        evidence={
                            k: v for k, v in ev.items() if k in {m["evidence"] for m in c["matches"]}
                        },
                    )
                ).encode("utf-8")
            return self.archive(c, fmt, raw)
        name = p["title"] + " · " + FORMATS[fmt]
        parts = report_sections(fmt, p, c, ev)
        return self.save_publication(
            name,
            article(name, "内容按当前项目范围整理，供团队复核。", parts),
            as_text(parts),
            p["id"],
            c,
            kind=fmt,
        )
