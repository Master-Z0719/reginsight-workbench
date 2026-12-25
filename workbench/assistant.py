"""问答只使用明确选择的板块和材料。先返回发送预览，通过确认后才能访问模型。"""

from __future__ import annotations

import re
import time
from collections import Counter
from datetime import date

from .compare import evidence, tokenize
from .extract import requirements
from .inference import SYSTEM, batches
from .projects import ordered_tasks, project_text, project_view
from .source import penalty_stats
from .storage import MODULES
from .util import UserError, check, clean, compact, dumps, now, source_quote, uid

ALL = {"home": "首页", **MODULES}
TIPS = {
    "home": "按需求查找相关的资料和分析记录。区分外规、制度、案例与本机工作记录，不推测未提供的事实。没有处罚材料时仍可说明对比思路。",
    "external": "按主体、动作、前提、例外、时限拆解。用通俗中文说明监管意图、具体要求、适用对象、操作要求和检查重点。说明风险和待查之处。",
    "internal": "识别业务、版本、职责、流程和条件。指出制度引用过哪些外规，不自行断定其效力。区分操作步骤和审批权限。",
    "penalty": "分开列出违法事由、涉及业务、原文列明的依据和结果。区分处罚决定和风险推测。统计只按给出的日期和范围，不以案例替代监管条文。",
    "gaps": "双向核对条件、动作、期限、例外及主体。指出双方证据，区分已确认与初筛。未见证据时说明还缺什么，禁止推断一定违规。",
    "tasks": "依据本次任务实际进度、责任分工、协作方、优先级和期限安排工作。列任务号、下一步与原因，区分待办和已完成。不要假称已执行。",
    "outputs": "根据指定报告或交付材料整理要点、比较版本、形成可讨论的草稿。待确认事项和定稿分开。禁止声称已经发布文件。",
}
GUIDE = {
    "home": "可以先在外规中心放入监管文件，再把本行制度放入内部制度中心。若要先安排人员，可直接新建项目。",
    "external": "上传或粘贴监管文本后，可以查看条款、逐条提炼并核对漏项。",
    "internal": "先添加制度或操作规程，再查询业务、岗位、流程和引用的法规。",
    "penalty": "添加处罚决定书并核对日期后，可按年份、事由和业务查看已收集的案例。",
    "gaps": "先在外规中心加入监管文件，打开差异分析逐条提炼，再选内部制度比较。也可上传已有对照资料。",
    "tasks": "新建项目，填写业务与交付目标。可以使用标准分工，也可只添加自己的任务。",
    "outputs": "先在此添加已有交付件，或者选择分析记录或项目生成报告、对照表和责任分工。",
}
ACTIONS = {
    "external": "打开外规中心",
    "internal": "打开内部制度中心",
    "penalty": "查看处罚材料",
    "tasks": "查看项目任务",
    "outputs": "整理交付物",
    "gaps": "查看差异分析",
    "analyse": "开始逐条分析",
    "project": "新建项目",
    "none": "",
}


def safe_action(q, where, has_data):
    if re.search("对照|对比|比对|对标|差距|差异|映射|缺口|查漏|影响|提炼|逐条|适用|修改建议", q):
        if re.search("报告|导出|交付|报表|汇报", q) and where in ("outputs", "gaps") and has_data:
            return "outputs"
        return "analyse" if has_data else "external"
    if re.search("报告|导出|交付|报表|汇报", q) and has_data:
        return "outputs"
    if re.search("新建项目|开个项目|创建项目", q):
        return "project"
    if re.search("任务|待办|进度|协同|协作|推进|负责|截止|优先", q):
        return "tasks" if has_data else "project"
    if re.search("拆成|拆解|关键要求|监管要求", q) and where in ("external", "home"):
        return "analyse" if has_data else "external"
    if re.search("处罚|被罚|罚款", q):
        return "penalty"
    if re.search("内规|内部制度|本行|我行", q):
        return "internal"
    if re.search("外规|监管文件", q):
        return "external"
    return where if where in ACTIONS else "none"


def project_knowledge(p):
    for i, line in enumerate(project_text(p)):
        label = "项目概况" if i < 6 else p["work"][i - 6]["code"]
        yield label, line


def case_knowledge(c, store):
    yield (
        "分析范围",
        f"{c['scope'] or c['reg']['title']}，角色 {c['role']}，评估日 {c['day']}，本次提炼 {c['audit']['tasks']} 项，对照 {len(c['matches'])} 项。",
    )
    ev = evidence([store.doc(d["id"]) for d in c["internal"]], c["day"])
    matches = {m["id"]: m for m in c["matches"]}
    source = {p["sid"]: p for p in c["reg"]["parts"]}
    for r in requirements(c):
        m = matches.get(r["id"])
        x = source[r["sid"]]
        title = x.get("docTitle") or c["reg"]["title"]
        label = r["id"] + " · " + r["path"]
        lines = [title + " " + x["loc"], "原文 " + r["quote"], "提炼 " + r["task"]]
        if m:
            v = ev.get(m["evidence"])
            if v:
                lines.append(v["title"] + " " + v["loc"] + " " + v["text"])
            lines.append(
                ("已复核" if m["reviewed"] else "初筛")
                + " "
                + m["status"]
                + "。"
                + m["reason"]
                + "。"
                + m["action"]
            )
        else:
            lines.append("未对标。" + r["scopeStatus"] + " " + r["reading"].get("risk", ""))
        yield label, "　".join(lines)


def matrix_knowledge(batch):
    from .portfolio import TEXT_LABELS

    names = {p["id"]: p["title"] + " " + p["version"] for p in batch["policies"]}
    for row in batch["rows"]:
        location = row["id"] + " · " + row["code"]
        if batch.get("textOnly"):
            status = TEXT_LABELS.get(row.get("textStatus"), "依据不足")
            location += " · 文本对照 · " + status
            fields = ["文本结论 " + status, "文本差异风险 " + (row.get("textLevel") or "待评估"),
                      "现行制度覆盖待补证，不计入正式覆盖率"]
        else:
            fields = [row["status"], "风险 " + row["level"]]
        fields.extend(["外规要求 " + row["requirement"], "内规原文概述 " + row["current"]])
        for name, label in (("gap", "差异"), ("reason", "判断依据"), ("advice", "建议")):
            if row.get(name):
                fields.append(label + " " + row[name])
        fields.extend(names[t["policy"]] + " " + t["loc"] + " " + t["quote"] for t in row["evidence"])
        yield location, "　".join([row["title"], *fields])


def project_rows(store):
    return [project_view(p, store.state) for p in store.state["projects"].values()]


def selected_scope(store, b):
    where = b.get("module", "home")
    check(where in ALL, "请选择问答范围。")
    ids = b.get("ids", [])
    check(
        isinstance(ids, list)
        and len(ids) <= 60
        and all(isinstance(k, str) for k in ids)
        and len(set(ids)) == len(ids),
        "资料范围无效。",
    )
    module_filter = set(MODULES) if where == "home" else {where}
    within = clean(b.get("project", ""), "项目标识", 50, True)
    p = project_view(store.initiative(within), store.state) if within else None
    included = set(p["linked"] + p["studies"] + [within]) if p else set()
    if p:
        if where == "tasks" and ids:
            module_filter = set(MODULES)
        for c in store.history():
            if c["initiative"] == within:
                included.update(c["refs"] + c["used"])

    def chosen(k):
        return (not within or k in included) and (not ids or k in ids)

    records = []
    for d in reversed(list(store.state["files"].values())):
        if d["module"] in module_filter and chosen(d["id"]):
            records.append(
                dict(
                    id=d["id"],
                    module=d["module"],
                    title=d["title"] + " · " + d["version"],
                    type="file",
                    data=d,
                )
            )
    if "gaps" in module_filter:
        for m in reversed(list(store.state.get("matrix", {}).values())):
            if (not within or m["project"] == within) and (not ids or m["id"] in ids):
                mode = "文本对照（现行制度覆盖待补证）" if m.get("textOnly") else "对照"
                records.append(dict(id=m["id"], module="gaps", type="matrix", data=m,
                                    title=m["title"] + " · " + mode + " " + m["day"]))
    if "gaps" in module_filter or "external" in module_filter:
        for c in reversed(list(store.state["cases"].values())):
            if chosen(c["id"]) and ("gaps" in module_filter or (not c["matches"] and c["id"] in ids)):
                records.append(
                    dict(
                        id=c["id"],
                        module="gaps" if "gaps" in module_filter else "external",
                        title=c["reg"]["title"] + " · 分析 " + c["id"][-5:],
                        type="case",
                        data=c,
                    )
                )
    if "tasks" in module_filter:
        for project in project_rows(store):
            if chosen(project["id"]):
                records.append(
                    dict(
                        id=project["id"],
                        module="tasks",
                        title=project["title"],
                        type="project",
                        data=project,
                    )
                )
    check(
        not ids or set(ids) == {r["id"] for r in records},
        "有选中记录不在当前可用范围，请重新选择。",
        409,
    )
    return where, records


def events(records, q):
    result = []
    for r in records:
        if r["type"] != "project":
            continue
        result.append(r["data"])
    waiting = ordered_tasks(result)
    if re.search("协同|协作|共同|跨部门|一起", q):
        waiting = [(p, t) for p, t in waiting if t["partners"] or t["status"] == "待协同"]
    return result, waiting


def recent_years(q):
    m = re.search(r"近([一二三四五六七八九十\d])年", q)
    if not m:
        return None
    n = int(m[1]) if m[1].isascii() else "〇一二三四五六七八九十".index(m[1])
    today = date.today()
    try:
        start = today.replace(year=today.year - n)
    except ValueError:
        start = today.replace(year=today.year - n, day=28)
    return start.isoformat(), today.isoformat()


def retrieve(store, records, q, where, deep):
    words = tokenize(q)
    signals = sorted(
        {
            v
            for v in re.findall(
                "审批|贷款|托管|报送|义务|风险|记[录账]|留痕|授权|支付|存款|保密|消费者|监测|泄露|期限|合作|预警|信息|处罚|整改|违规|职责|凭证|缺口|代理",
                q,
            )
        }
    )
    date_filter = recent_years(q)
    all_rows = []
    titles = {}
    for r in records:
        d = r["data"]
        if (
            r["module"] == "penalty"
            and date_filter
            and not date_filter[0] <= d.get("date", "") <= date_filter[1]
        ):
            continue
        if r["type"] == "file":
            fragments = ((v["loc"], v["text"]) for v in d["segments"])
        elif r["type"] == "matrix":
            fragments = matrix_knowledge(d)
        elif r["type"] == "case":
            fragments = case_knowledge(d, store)
        else:
            fragments = project_knowledge(d)
        heading = r["title"]
        titles[r["id"]] = heading
        boost = 3 * len(tokenize(heading) & words) + sum(6 for k in signals if k in heading)
        for n, (loc, body) in enumerate(fragments):
            for start in range(0, len(body), 1200):
                text = body[start : start + 1200]
                score = 0
                if not deep:
                    score = boost + sum(3 if len(v) > 2 else 1 for v in tokenize(text) & words)
                    score += sum(5 for k in signals if k in text)
                    if re.search(r"时限|期限|多久|例外|时间", q) and re.search(
                        r"当日|及时|立即|前|之后|期限|另有规定|除外|除非|但|例外|[个日天月年时]内|小时|工作日",
                        text,
                    ):
                        score += 12
                    if (
                        r["type"] == "project"
                        and re.search(r"\bTASK-\d+\b", q, re.I)
                        and loc.upper() in q.upper()
                    ):
                        score += 90
                    if r["type"] == "project" and n >= 6:
                        t = d["work"][n - 6]
                        if t["status"] != "已完成":
                            score += 6 if t["priority"] == "高" else 3
                            if t["partners"] and re.search("协作|协同|共同|跨部门", q):
                                score += 13
                            if t["due"] and t["due"] <= date.today().isoformat():
                                score += 6
                all_rows.append(
                    (
                        score,
                        dict(
                            ref=r["id"], center=MODULES[r["module"]], title=heading, loc=loc, text=text
                        ),
                    )
                )
    if deep:
        check(
            len(all_rows) <= 480 and sum(len(r[1]["text"]) for r in all_rows) < 300000,
            "通读材料过大，请拆小文件或减小范围。单次最多 480 段、30 万字。",
        )
        chosen = all_rows
    else:
        ranked = sorted(all_rows, key=lambda v: -v[0])
        # 给每个相关板块留一段证据，再按相关度加入其余段落。
        first = {}
        for pair in ranked:
            first.setdefault(pair[1]["center"], pair)
        chosen = list(first.values())[:14]
        done = {id(item) for item in chosen}
        costs = sum(len(row[1]["text"]) for row in chosen)
        seen = Counter(a["ref"] for _, a in chosen)
        for item in ranked:
            if len(chosen) >= 14:
                break
            score, row = item
            if id(item) in done or len(row["text"]) + costs > 11000:
                continue
            if len(titles) > 2 and seen[row["ref"]] >= 6:
                continue
            chosen.append(item)
            costs += len(row["text"])
            seen[row["ref"]] += 1
    rows = [dict(r, eid=f"S{i}") for i, (_, r) in enumerate(chosen, 1)]
    meta = dict(
        total=len(all_rows),
        count=len(rows),
        files=len(titles),
        used=len(set(a["ref"] for a in rows)),
        all=deep,
        basis="逐段分析" if deep else "按问题检索片段",
        asof=date.today().isoformat(),
    )
    if where == "penalty" or (where == "home" and re.search("处罚|罚款|被罚", q)):
        ps = penalty_stats(
            (r["data"] for r in records if r["type"] == "file"), *(date_filter or ("", ""))
        )
        ps.pop("ids")
        meta["penalty"] = ps
        if date_filter:
            meta["period"] = " 至 ".join(date_filter)
    if where == "tasks" or (where == "home" and re.search("任务|待办|协作|优先|进度", q)):
        ps, waiting = events(records, q)
        meta["tasks"] = dict(
            projects=len(ps),
            count=sum(p["metrics"]["total"] for p in ps),
            remaining=sum(p["metrics"]["remaining"] for p in ps),
            selectedOpen=len(waiting),
        )
    meta["modules"] = dict(Counter(MODULES[r["module"]] for r in records))
    return rows, meta


def clause_scope(records, where, b, clause):
    """按外规原文重新定位，不接受浏览器自报的条文或提示。"""
    from .source import outline

    check(
        where == "external"
        and len(b.get("ids", [])) == len(records) == 1
        and not b.get("deep")
        and isinstance(clause, dict),
        "请先选择一份外规中的一条要求。",
    )
    d = records[0]["data"]
    check(d.get("module") == "external" and d.get("segments"), "请选择一份有原文的外规。")
    parts = outline(d)
    p = next((p for p in parts if p["sid"] == clause.get("sid")), None)
    check(p, "找不到这条原文，请重新选择。")
    label = p["path"].removesuffix(" 分段")
    article = [p]
    anchor = ""
    if clause.get("quote"):
        check(isinstance(clause["quote"], str), "引文格式错误。")
        anchor = source_quote(p["text"], clause["quote"])
        check(anchor and len(anchor) <= 4000, "引文无法在当前条款核实，请重新选择。")
    # 同一份文件的正文、附件可能重新从第一条编号，只取选中位置前后的连续分段。
    if label and re.match(r"^(第.+条|[一二三四五六七八九十百千万0-9]+、)", label):

        def continues(part):
            return part["path"].removesuffix(" 分段") == label and part.get("chapter") == p.get(
                "chapter"
            )

        i = parts.index(p)
        start, end = i, i + 1
        while start and continues(parts[start - 1]):
            start -= 1
        while end < len(parts) and continues(parts[end]):
            end += 1
        article = parts[start:end]
    check(
        len(article) <= 60 and sum(len(r["text"]) for r in article) <= 25000,
        "本条原文较长，请用整份文件的逐段分析。",
    )
    rows = [
        dict(
            ref=d["id"],
            sid=r["sid"],
            center=MODULES[where],
            title=d["title"],
            loc=r["path"] + " · " + r["loc"],
            eid="S" + str(i + 1),
            text=r["text"],
        )
        for i, r in enumerate(article)
    ]
    return (
        rows,
        dict(
            basis="当前条款 · " + label,
            focus=anchor,
            files=1,
            used=1,
            count=len(rows),
            total=len(rows),
            all=False,
            asof=date.today().isoformat(),
            modules={MODULES[where]: 1},
        ),
        dict(sid=p["sid"], quote=anchor),
    )


def request_scope(store, b):
    text = clean(b.get("question"), "问题", 1600)
    where, records = selected_scope(store, b)
    if b.get("general") is True:
        check(not b.get("ids"), "一般咨询不能同时选取资料。")
        records = []
    deep = b.get("deep") is True
    if deep:
        check(records, "请先上传并选定需要通读的材料。")
    follow = []
    clause = None
    if b.get("clause") is not None:
        rows, meta, clause = clause_scope(records, where, b, b["clause"])
    parent = b.get("parent", "")
    if parent:
        before = next((x for x in store.state["chats"] if x["id"] == parent), None)
        check(
            before
            and before["module"] == where
            and before.get("clause") == clause
            and before.get("project", "") == b.get("project", "")
            and sorted(before["ids"]) == sorted(b.get("ids", []))
            and before.get("general", False) == (b.get("general") is True),
            "范围已变动，请新开一次提问。",
        )
        follow = [dict(question=before["question"], reply=before["answer"][:1400])]
    if clause is None:
        rows, meta = retrieve(
            store, records, text + (" " + follow[-1]["question"] if follow else ""), where, deep
        )
    q = dict(
        module=where,
        question=text,
        scope=meta,
        clause=clause,
        project=b.get("project", ""),
        ids=b.get("ids", []),
        parent=parent,
        general=b.get("general") is True,
        mode=b.get("mode", "local"),
        action=safe_action(text, where, bool(rows)),
        id=uid("A"),
        created=now(),
    )
    if q["action"] == "analyse" and where == "home":
        if not meta["modules"].get("外规中心") and not meta["modules"].get("差异分析"):
            q["action"] = "external"
        elif re.search("报告|导出|交付|报表", text) and meta["modules"].get("差异分析"):
            q["action"] = "outputs"
    return q, records, rows, follow


def local_reply(q, records, rows):
    loc = q["module"]
    question = q["question"]
    meta = q["scope"]
    answer = []
    chosen = rows[:5]
    if not rows:
        if meta.get("period"):
            answer.append("指定期间未找到有明确日期的处罚材料。未标日期的文件不会计入期间统计。")
        elif q["general"]:
            answer.append("一般咨询需要先连接 AI 模型。")
        else:
            answer.append("这个范围内暂时没有可引用的资料。" + GUIDE[loc])
    if "tasks" in meta and meta["tasks"]["projects"]:
        projects, pending = events(records, question)
        taskmeta = meta["tasks"]
        answer.append(
            f"共 {len(projects)} 个项目，{taskmeta['count']} 项工作，{taskmeta['remaining']} 项未完成。"
        )
        task_codes = set(re.findall(r"TASK-\d+", question.upper()))
        if task_codes:
            pairs = [(p, t) for p in projects for t in p["work"] if t["code"] in task_codes]
            chosen = []
            for p, t in pairs[:10]:
                answer.append(
                    f"· {p['title']} / {t['code']} {t['title']}，{t['status']}，进度 {t['progress']}%。负责人 {t['owner'] or '待分派'}，协作方 {t['partners'] or '未填'}。下一步 {t['next'] or '待确认'}。"
                )
                a = next((x for x in rows if x["ref"] == p["id"] and x["loc"] == t["code"]), None)
                if a:
                    chosen.append(a)
            if not pairs:
                answer.append("未找到所问的任务编号，请核对项目。")
        elif pending:
            answer.append("按是否逾期、优先级和截止日排列，建议先看以下任务。")
            chosen = []
            for p, t in pending[:5]:
                owner = t["owner"] or "待分派"
                if t["partners"]:
                    owner += "，协作方 " + t["partners"]
                answer.append(
                    f"· {p['title']} / {t['code']} {t['title']}（{t['priority']}优先级，{owner}，{t['due'] or '期限待定'}）。下一步 {t['next'] or '请明确下一步'}"
                )
                a = next((x for x in rows if x["ref"] == p["id"] and x["loc"] == t["code"]), None)
                if a:
                    chosen.append(a)
        elif re.search("协同|协作|共同|跨部门", question):
            answer.append("未找到标记为待协同或已填协作方的未完成任务。")
    if "penalty" in meta:
        k = meta["penalty"]
        answer.append(
            "现有处罚资料按文件计数，"
            + (meta.get("period") or "当前所选范围")
            + "共 "
            + str(k["count"])
            + " 份。"
            + (
                "、".join(str(y) + " 年 " + str(n) + " 份" for y, n in k["years"].items())
                or "暂无可按年归类的材料"
            )
            + "。另有日期待核 "
            + str(k["unknown"])
            + " 份，未加入年度统计。"
        )
    if rows and not answer:
        answer.append(f"在 {meta['files']} 份材料或记录中检索到以下候选段落。请对照原文核实。")
        for v in chosen[:3]:
            location = v["loc"]
            prefix, sep, number = location.rpartition(" · ")
            if sep and v["text"].startswith(number):
                location = prefix
            answer.append(
                f"· {v['title']} / {location}　"
                + v["text"][:145]
                + ("…" if len(v["text"]) > 145 else "")
            )
    if where_missing := missing(q["module"], question, meta):
        answer.append(where_missing)
    return dict(
        q,
        answer="\n".join(answer),
        citations=[dict(x, quote=x["text"]) for x in chosen],
        model="本机检索",
        notice="按原文和任务字段整理，未调用 AI。",
    )


def missing(where, question, meta):
    need = []
    if (
        where == "home"
        and re.search("差异|对照|对比|比对|对标|对我行|差距|修改建议|查漏|影响", question)
        and not meta["modules"].get("差异分析")
    ):
        need.extend(k for k in ("外规中心", "内部制度中心") if not meta["modules"].get(k))
    if where == "home" and re.search("处罚|罚款|被罚", question) and not meta["modules"].get("监管处罚"):
        need.append("监管处罚")
    return "当前范围没有" + "、".join(need) + "的材料，相关判断还需要补充资料。" if need else ""


def conversation(q, rows, follow):
    loc = q["module"]
    grounded = bool(rows)
    instr = SYSTEM + " 面向刚接触监管业务的用户，短句分点，解释术语。" + TIPS[loc]
    if grounded:
        if any("文本对照" in r.get("title", "") for r in rows):
            instr += (" 文本对照仅反映所选版本的条文差异，须注明版本限制，现行制度覆盖仍待补证。"
                      "分开说明文本结果与正式对照，不将文本结果计入正式覆盖率或整改任务，不把未见相关条文当作违规。")
        instr += " evidence 是唯一可作为本次事实依据的资料。history 用于理解追问，不能当作独立依据。说明材料范围，不能把部分检索片段讲成全文。缺少材料时明确写出。重要结论请在 answer 中用 [S1] 等标明原句编号，并在 citations 中给出同一编号和连续原文，至少一条；没有相关证据时 answer 只写还需什么，unsupported=true，citations 为空。"
    else:
        instr += " 当前未提供可引用材料，只能作一般概念与操作指导，明确没有当前客户数据。不得声称检索了资料、确认了合规、存在某条罚单或已执行更改。citations 返回空数组。"
    if q["scope"]["all"]:
        instr += (
            " 当前任务为逐段拆解。逐项对应各段并标号，只有属于 this request 的证据可用，不得擅自跳过。"
        )
    instr += ' 建议的下一步 action 只能从 external、internal、penalty、gaps、tasks、outputs、analyse、project、none 选一个。不要执行任何更改。返回 JSON 对象 {"answer":"简要结论和待查事项","citations":[{"eid":"S1","quote":"连续原文"}],"action":"none","unsupported":false}。'
    if q.get("clause"):
        instr += " 仅根据当前条款作答。以 scope.focus 标出的连续原句为重点，区分条文明示的义务和你的推演，缺乏依据时明确说明。"
    groups = list(batches(rows, 7, 5000)) if q["scope"]["all"] else [rows]
    return [
        dict(
            instruction=instr,
            input=dict(
                center=ALL[loc],
                question=q["question"],
                history=follow,
                scope=q["scope"],
                batch=i,
                totalBatches=len(groups),
                evidence=[{k: v for k, v in row.items() if k != "ref"} for row in g],
            ),
        )
        for i, g in enumerate(groups, 1)
    ]


def verify_answer(resp, batch, lookup):
    a = clean(resp.get("answer"), "回答", 12000)
    provided = {e["eid"] for e in batch["input"]["evidence"]}
    refs = resp.get("citations", [])
    check(isinstance(refs, list) and len(refs) <= 60, "引用格式不正确，已停止采用本批结果。")
    citations = []
    for val in refs:
        check(
            isinstance(val, dict) and isinstance(val.get("eid"), str) and val["eid"] in provided,
            "引用编号不属于本批资料，本次回答未采用。",
        )
        src = lookup[val["eid"]]
        exact = source_quote(src["text"], val.get("quote"))
        check(
            len(compact(exact)) >= min(4, len(compact(src["text"]))),
            "引用未能在所选原文中定位，已停止采用。",
        )
        citations.append(dict(src, quote=exact))
    ids = set(re.findall(r"\[(S\d+)\]", a))
    check(ids <= {c["eid"] for c in citations}, "回答引用了未经核对的片段，已停止采用。")
    if provided and not citations:
        check(resp.get("unsupported") is True, "回答没有提供有效原文，已停止采用。")
        a = "所给片段不足以支持本项判断，请补充更直接的制度依据或缩小提问范围。"
    action = resp.get("action", "none")
    if not isinstance(action, str) or action not in ACTIONS:
        action = "none"
    return a, citations, action


class Conversation:
    def record(self, message):
        message["nextLabel"] = ACTIONS.get(message["action"], "")
        with self.store.mutate() as state:
            message["created"] = now()
            state["chats"].append(message)
        return message

    def ask(self, b):
        check(b.get("mode") in ("local", "ai"), "请选择问答方式。")
        with self.store.lock:
            q, records, rows, follow = request_scope(self.store, b)
        if q["mode"] == "local":
            check(not q["scope"]["all"], "逐段 AI 分析需要先配置模型。")
            return self.record(local_reply(q, records, rows))
        model = self.provider
        check(model and model.eid == b.get("generation"), "请先配置或重新确认模型。")
        prepared = conversation(q, rows, follow)
        check(
            0 < len(prepared) <= 120 and len(dumps(prepared)) <= 2_000_000,
            "本次内容较多，请拆分后再试。",
        )
        pid = uid("Q")
        with self.lock:
            self._clear()
            check(self.provider is model, "模型配置已变更，请重新预览。")
            while len(self.plans) >= 6:
                self.plans.pop(next(iter(self.plans)))
            self.plans[pid] = dict(
                kind="ask",
                q=q,
                provider=model,
                batches=prepared,
                expires=time.monotonic() + 600,
                lookup={x["eid"]: x for x in rows},
            )
        return dict(
            plan=pid,
            kind="ask",
            scope=q["scope"],
            preview=prepared,
            model=model.model,
            endpoint=model.endpoint,
            amount=len(rows),
        )

    def do_ask(self, job, plan):
        try:
            entries = []
            citations = []
            q = plan["q"]
            next_step = q["action"]
            for i, b in enumerate(plan["batches"], 1):
                if job["cancel"]:
                    raise UserError("已停止后续批次。")
                reply = plan["provider"].chat(b)
                answer, sources, action = verify_answer(reply, b, plan["lookup"])
                entries.append((f"第 {i} 批\n" if len(plan["batches"]) > 1 else "") + answer)
                citations.extend(sources)
                if action != "none":
                    next_step = action
                with self.lock:
                    job["completed"] = i
            with self.lock:
                check(not job["cancel"], "已停止后续批次。")
                if msg := missing(q["module"], q["question"], q["scope"]):
                    entries.append(msg)
                extra = ""
                if q["scope"]["all"]:
                    quoted = len(set(s["eid"] for s in citations))
                    extra = f"共发送 {q['scope']['count']} 段，本次明确引用 {quoted} 段。未引述的内容仍需核对。"
                if not plan["lookup"]:
                    extra = "未提供资料，仅供一般讨论。"
                else:
                    extra += " 已核对引用位置，内容理解需人工复核。"
                saved = self.record(
                    dict(
                        q,
                        answer="\n\n".join(entries),
                        citations=citations,
                        action=next_step,
                        model=plan["provider"].model,
                        notice=extra,
                    )
                )
                job.update(
                    state="done", id=saved["id"], message="已保存问答。", expires=time.monotonic() + 1800
                )
        except Exception as ex:
            with self.lock:
                msg = ex.message if isinstance(ex, UserError) else "未能完成问答，原有记录保留。"
                job.update(
                    state="failed",
                    message="已停止，发出的批次无法撤回。" if job["cancel"] else msg,
                    expires=time.monotonic() + 1800,
                )
