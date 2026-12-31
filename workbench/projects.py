"""业务项目、阶段进度和任务分工分别记录。所有统计取自实际输入。"""

from __future__ import annotations

from collections import Counter
from datetime import date

from .util import check, clean, day, now, uid

PHASES = ["外规识别", "制度对标", "Gap 分析", "整改建议", "报告/报表输出"]
CATEGORIES = ["监管识别", "监管解读", "制度映射", "Gap 分析", "整改落地"]
STATES = ["待处理", "进行中", "待协同", "待复核", "可生成", "已完成"]
RANK = ["高", "中", "低"]
BLUEPRINT = [
    ("确认适用外规和范围", 0, 0, "核对适用角色、业务边界、文件版本和生效情况。"),
    ("拆解监管要求并核对漏项", 1, 0, "检查主体、动作、例外和时限，逐条核对原文。"),
    ("核对外规与内规的对应关系", 2, 1, "确认制度范围，查找内规和配套流程中的依据。"),
    ("复核差异和待补材料", 3, 2, "逐项查阅双方原文，标记优先核实的问题和证据。"),
    ("确认修订建议和责任分工", 4, 3, "安排责任人与协作方，核实拟补充条款和落实方式。"),
    ("生成并核对交付物", 4, 4, "生成报告和清单，核对版本、引用和待确认事项。"),
]


def task_fields(b):
    state = b.get("status", "待处理")
    priority = b.get("priority", "中")
    skill = b.get("skill")
    phase = b.get("phase")
    pct = b.get("progress", 0)
    check(skill in CATEGORIES and phase in PHASES, "请分别指定任务分类和项目步骤。")
    check(state in STATES and priority in RANK, "请选择任务状态和优先级。")
    check(type(pct) is int and 0 <= pct <= 100, "进度必须为 0 至 100 的整数。")
    if state == "已完成":
        pct = 100
    else:
        check(pct < 100, "进度为 100% 时请确认任务已完成。")
    result = dict(
        title=clean(b.get("title"), "任务名称", 120),
        skill=skill,
        phase=phase,
        status=state,
        priority=priority,
        progress=pct,
        due=day(b.get("due"), True),
    )
    for k, l, n in [
        ("owner", "负责人", 90),
        ("partners", "协作方", 160),
        ("next", "下一步", 500),
        ("note", "进展说明", 1000),
    ]:
        result[k] = clean(b.get(k, ""), l, n, True)
    if state == "已完成":
        check(result["note"], "完成时请记录实际成果或核对情况。")
    return result


def project_fields(b):
    return dict(
        title=clean(b.get("title"), "项目名称", 140),
        business=clean(b.get("business"), "业务领域", 100),
        role=clean(b.get("role", ""), "机构角色", 100, True),
        goal=clean(b.get("goal", ""), "交付目标", 600, True),
        owner=clean(b.get("owner", ""), "项目负责人", 90, True),
        boundary=clean(b.get("boundary", ""), "范围说明", 600, True),
    )


def new_project(fields, standard=True):
    time = now()
    p = dict(
        id=uid("P"),
        created=time,
        updated=time,
        rev=1,
        studies=[],
        current="",
        work=[],
        risks=[],
        files=[],
        **fields,
    )
    if standard:
        for i, (title, category, phase, action) in enumerate(BLUEPRINT, 1):
            p["work"].append(
                dict(
                    id=uid("T"),
                    code=f"TASK-{i:03d}",
                    created=time,
                    updated=time,
                    history=[],
                    **task_fields(
                        dict(title=title, skill=CATEGORIES[category], phase=PHASES[phase], next=action)
                    ),
                )
            )
    return p


def apply_task(p, b):
    task_id = b.get("task")
    values = task_fields(b)
    if task_id:
        t = next((x for x in p["work"] if x["id"] == task_id), None)
        check(t, "未找到对应任务。")
        if t.get("source"):
            from .remediation import verified, reset
            check(not verified(t), "已通过验收，请上传新的整改证明后重新验证。")
            check(values["status"] != "已完成", "请上传整改证明，通过验证后任务会自动完成。")
            if t.get("verification") and any(t.get(k) != values[k] for k in ("title", "next")):
                reset(t, "任务要求已修改，需重新验证。")
        if any(values[k] != t.get(k) for k in values):
            if t.get("source") and values.get("priority")!=t.get("priority"):
                t["priorityEdited"]=True
            t["history"].append({k: t.get(k, "") for k in ["updated", *values]})
            t.update(**values, updated=now())
    else:
        n = 1 + max([0] + [int(t["code"].split("-")[-1]) for t in p["work"]])
        t = dict(**values, id=uid("T"), code=f"TASK-{n:03d}", created=now(), updated=now(), history=[])
        p["work"].append(t)
    return t


def connect_study(state, c, previous=None):
    """提炼和对标结果只是项目材料，不能替人确认业务任务完成。"""
    projects = state["projects"]
    ref = c.get("initiative")
    if ref:
        check(ref in projects, "所属项目已变更，请重新选择。", 409)
        p = projects[ref]
    else:
        name = c.get("businessName") or c.get("scope") or c["reg"]["title"]
        title = name[:86] + " · 制度内化"
        p = new_project(
            project_fields(
                dict(
                    title=title,
                    business=name[:100],
                    role=c["role"],
                    goal="逐条对照、修改建议和待补材料清单",
                    boundary=c.get("scope", "")[:600],
                )
            ),
            standard=not c.get("automatic"),
        )
        projects[p["id"]] = p
        c["initiative"] = p["id"]
    if c["id"] not in p["studies"]:
        p["studies"].append(c["id"])
    if previous is None or not p["current"]:
        p["current"] = c["id"]
    p["updated"] = now()
    p["rev"] += 1


def issue_rows(c):
    if not c:
        return []
    tasks = {t["id"]: t["task"] for g in c["coverage"] for t in g["items"]}
    return [
        dict(
            id=m["id"],
            code=f"GAP-{i:03d}",
            status=m["status"],
            reason=m["reason"],
            title=tasks.get(m["id"], ""),
            reviewed=m["reviewed"],
        )
        for i, m in enumerate(c["matches"], 1)
        if m["status"] not in ("已覆盖", "不适用")
    ]


def project_view(p, state):
    from .resolutions import reviews as task_reviews
    c = state["cases"].get(p["current"])
    work = p["work"]
    review=task_reviews(state,p) if any(t.get("source") for t in work) else {}
    current = [t for t in work if t["id"] not in review]
    stats = Counter(t["status"] for t in current)
    count = len(current)
    phases = []
    for i, label in enumerate(PHASES):
        rows = [t for t in current if t["phase"] == label]
        done = sum(t["status"] == "已完成" for t in rows)
        started = any(t["status"] != "待处理" or t["progress"] > 0 for t in rows)
        milestone = (
            "已完成"
            if rows and done == len(rows)
            else "进行中"
            if started
            else "待生成"
            if i == 4
            else "待处理"
        )
        phases.append(
            dict(name=label, done=done, total=len(rows), status=milestone if rows else "未安排")
        )
    reg = c["reg"] if c else {}
    batch_ids = {t["source"]["batch"] for t in work if t.get("source")}
    related = set()
    for ref in batch_ids:
        batch = state.get("matrix", {}).get(ref)
        if batch:
            related.add(batch["external"])
            related.update(v["id"] for v in batch["policies"])
    linked = [v for v in state["files"].values() if v.get("project") == p["id"]
              or v["id"] in p["files"] or v["id"] in related]
    inputs = [v["title"] for v in linked if v["module"] == "external"]
    docs = [v["title"] for v in linked if v["module"] == "internal"]
    rules = [d["title"] for d in reg.get("documents", [])] or ([reg["title"]] if reg else [])
    active_filter = lambda r: r["study"] == p["current"] and any(q["id"] == r["rid"] for q in available)
    available = issue_rows(c)
    active_risks = [r for r in p["risks"] if active_filter(r)]
    actual = {}
    def public_task(t):
        row = {k: v for k, v in t.items() if k not in ("history", "validationHistory", "autoKey")}
        row["historyCount"] = len(t["history"])
        if t.get("source"):
            from .portfolio import _batch, catalog_snapshot, is_current
            src = t["source"]
            ref = src["batch"]
            if ref not in actual:
                b = _batch(state, ref)
                actual[ref] = (not b, not b or not is_current(b, catalog_snapshot(state, b["external"]), state))
            removed, outdated = actual[ref]
            row["source"] = dict(src, removed=removed, outdated=outdated)
            if t["id"] in review:
                row["taskReview"]=review[t["id"]]
        return row
    return dict(
        **{k: v for k, v in p.items() if k != "work"},
        work=[public_task(t) for t in work],
        phases=phases,
        external=rules or inputs,
        internal=[d["title"] for d in c["internal"]] if c and c["matches"] else docs,
        linked=[v["id"] for v in linked],
        activeRisks=active_risks,
        currev=c["rev"] if c else None,
        metrics=dict(
            total=count,
            high=sum(t["priority"] == "高" for t in current),
            remaining=count - stats["已完成"],
            average=round(sum(t["progress"] for t in current) / count) if count else 0,
        ),
        artifacts=sum(v["module"] == "outputs" for v in linked),
        hasMatches=bool(c and c["matches"]),
    )


def ordered_tasks(projects):
    todo = [(p, t) for p in projects for t in p["work"] if t["status"] != "已完成" and not t.get("taskReview")]
    today = date.today().isoformat()
    return sorted(
        todo,
        key=lambda pair: (
            not bool(pair[1]["due"] and pair[1]["due"] < today),
            RANK.index(pair[1]["priority"]),
            pair[1]["due"] or "9999-12-31",
            not bool(pair[1]["partners"]),
            PHASES.index(pair[1]["phase"]),
            pair[1]["code"],
        ),
    )


def project_text(p):
    info = [
        p["title"] + "，业务为" + p["business"] + "，负责人" + (p["owner"] or "待分派"),
        "交付目标 " + (p["goal"] or "未填"),
        "外规 " + ("、".join(p["external"]) or "未选"),
        "内规 " + ("、".join(p["internal"]) or "未选"),
        "进度 "
        + "，".join(
            f"{v['name']} {v['status']}（已完成{v['done']}/{v['total']}项）" for v in p["phases"]
        ),
        "高风险差距 "
        + ("、".join(v["code"] + " " + v["title"] for v in p["activeRisks"]) or "暂无人工标记"),
    ]
    for t in p["work"]:
        trace = ""
        if t.get("source"):
            src = t["source"]
            trace = (f'{src["regulation"]}　{src["code"]} → {src["row"]} → {t["code"]}　'
                     f'{src["gap"]}　验收标准 {t["acceptance"]}　'
                     f'验证结果 {(t.get("verification") or {}).get("verdict", "尚未验证")}。')
        info.append(
            f"{trace}{t['code']} {t['title']}，{t['skill']}，{t['status']}，{t['progress']}%，{t['priority']}优先级。负责人 {t['owner'] or '待分派'}，协作方 {t['partners'] or '未填'}，截止 {t['due'] or '待定'}。进展 {t['note'] or '未填'}。下一步 {t['next'] or '待确认'}。"
        )
    return info
