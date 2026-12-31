"""将正式差距、项目任务和验收材料关联。短编号仅用于显示，跳转和写入使用完整 ID。"""
from __future__ import annotations

from datetime import date, timedelta
from hashlib import sha256
import re

from .projects import apply_task, new_project, project_fields
from . import planning, obligations, row_context
from .util import UserError, check, clean, compact, dumps, now

GAPS = ("部分满足", "未满足")
FIELDS = ("id", "code", "title", "owner", "priority", "due", "status", "progress", "dimension",
          "origin", "verification", "next", "acceptance", "evidence", "legacyCode")


def links(st, batch_id, row_id):
    value = st.get("matrixTasks", {}).get(batch_id, {}).get(row_id, [])
    # 2.8 只存单个引用。读取或升级时保留原 task ID 和历史记录。
    return [value] if isinstance(value, dict) and value else value or []


def task_by_id(st, project, tid):
    return next((t for t in st["projects"].get(project, {}).get("work", []) if t["id"] == tid), None)


def summaries(st, batch_id, row_id, review_cache=None):
    result = []
    cache = review_cache if review_cache is not None else {}
    for link in links(st, batch_id, row_id):
        task = task_by_id(st, link["project"], link["id"])
        if task:
            pid = link["project"]
            value = dict({k: task[k] for k in FIELDS if k in task}, project=pid)
            if task.get("resolution"):
                from .resolutions import reviews
                if pid not in cache:
                    cache[pid] = reviews(st,st["projects"][pid])
                opt = cache[pid].get(task["id"],{})
                if opt.get("kind")=="closed":
                    value.update(taskReview=dict(kind="closed",label=opt["label"]),status=opt["label"],
                                 targetCode=task["resolution"].get("targetCode",""))
                elif opt.get("kind")=="review":
                    value["status"]="待核对"
            result.append(value)
    return result


def verified(t):
    return t["status"] == "已完成" and (t.get("verification") or {}).get("verdict") == "通过"


def stage(tasks):
    if not tasks:
        return "待生成"
    tasks = [t for t in tasks if (t.get("taskReview") or {}).get("kind")!="closed"]
    if not tasks:
        return "已处理"
    if all(map(verified, tasks)):
        return "已验证"
    if any(t["status"] in ("待复核", "已完成") and not verified(t) for t in tasks):
        return "待验证"
    if any(t["status"] != "待处理" or t["progress"] for t in tasks):
        return "整改中"
    return "待执行"


def source(batch, row):
    info = dict(batch=batch["id"], row=row["id"], code=row["code"], title=row["title"],
                external=batch["external"], regulation=batch["title"], version=batch["version"],
                requirement=row["requirement"], current=row["current"], gap=row["gap"],
                advice=row["advice"], level=row["level"], removed=False)
    if r := row.get("risk"):
        t=r["trend"]
        info["related"]=row.get("focus",{}).get("members",[])
        info["relatedChecks"]=[{k: v.get(k,"") for k in ("id","title","requirement","gap","level")}
                               for v in batch["rows"] if v["id"] in info["related"]]
        info["risk"]=dict(state=r["state"],usable=r["usable"],
                          period=t["period"],current=t["current"]["cases"],previous=t["previous"]["cases"],
                          source=r["source"],reason=r["trendReason"],planBy=r["planBy"],needsReview=r["needsReview"])
    return info


def _number(st):
    if "nextTaskNumber" not in st:
        existing = [int(t["code"][2:]) for p in st["projects"].values() for t in p["work"]
                    if re.fullmatch(r"T-\d+", t.get("code", ""))]
        st["nextTaskNumber"] = 1 + max(existing, default=0)
    n = st["nextTaskNumber"]
    st["nextTaskNumber"] += 1
    return f"T-{n:03d}"


def upgrade(st):
    """加载旧工作区时只补齐已有派发关系，不替用户批量新建或验证历史任务。"""
    from .portfolio import _batch
    for ref, grouped in st.get("matrixTasks", {}).items():
        batch = None
        for rid, link in grouped.items():
            if not isinstance(link, dict) or not link:
                continue
            t = task_by_id(st, link["project"], link["id"])
            if not t or t.get("source"):
                continue
            batch = batch or _batch(st, ref)
            row = next((r for r in (batch or {}).get("rows", []) if r["id"] == rid), None)
            if row:
                t.update(source=source(batch, row), origin="手动派发", dimension="整改",
                         acceptance=row["advice"] or row["requirement"], evidence="对应的整改记录或生效制度")
                if not re.fullmatch(r"T-\d+", t["code"]):
                    t.update(legacyCode=t["code"], code=_number(st))


def detach(st, batch):
    """删除分析仅断开关联，重跑过的任务可回退到仍存在的来源。"""
    grouped = st.get("matrixTasks", {}).pop(batch["id"], {})
    for refs in grouped.values():
        for link in ([refs] if isinstance(refs, dict) else refs):
            t = task_by_id(st, link["project"], link["id"])
            if not t or t.get("source", {}).get("batch") != batch["id"]:
                continue
            t["source"]["removed"] = True
            for other in reversed(list(st.get("matrix", {}).values())):
                row = next((r for r in other["rows"] if link in links(st, other["id"], r["id"])), None)
                if row:
                    t["source"] = source(other, row)
                    break
            p = st["projects"][link["project"]]
            p.update(updated=now(), rev=p["rev"]+1)


def _key(batch, row):
    # 相同外规版本、项目、内规范围和原文依据下的同一缺口才可跨批次复用。
    members = set(row.get("focus",{}).get("members",[]))
    checks = sorted((sorted(c.get("factIds",[])) or [c["code"]],c["requirement"],c["status"],
                     sorted((v["policy"],v["sid"]) for v in c["evidence"]))
                    for c in batch["rows"] if c["id"] in members)
    basis = [batch["external"], batch["version"], batch.get("project", ""),
                         sorted((p["id"], p["version"]) for p in batch["policies"]),
                         sorted(row.get("factIds", [])) or row["code"], row["requirement"], row["status"], sorted(row.get("quotes", [])),
                         sorted((q["policy"], q["sid"]) for q in row["evidence"])]
    if checks:
        basis.append(checks)
    return sha256(dumps(basis).encode()).hexdigest()


def allowed(batch):
    return not (batch.get("textOnly") or batch.get("outdated"))


def missing(st, batch, *, manual=False):
    if not allowed(batch):
        return []
    result=[]
    for r in batch["rows"]:
        risk=r.get("risk") or {}
        if r["status"] not in GAPS or r.get("focus",{}).get("parent"):
            continue
        if not manual and (risk.get("planIssue") or batch.get("riskConfig") and (not risk or risk.get("autoHeld"))):
            continue
        existing=summaries(st,batch["id"],r["id"])
        if not existing:
            result.append(r)
        elif not manual and risk.get("planBy")=="AI":
            required={a["dimension"] for a in r.get("actions",[]) if a.get("dimension")}
            if required - {t.get("dimension") for t in existing} and all(
                    task_by_id(st,t["project"],t["id"]).get("source",{}).get("batch")==batch["id"] for t in existing):
                result.append(r)
    return result


def supplement(provider, batch, rows, flag, progress):
    """只把缺少计划的行送去补生成，失败时保留已取得的 AI 差异建议。"""
    pending = [r for r in rows if not r.get("actions")]
    if not pending:
        return {}
    from .action_ai import plan
    progress(f"正在为 {len(pending)} 项差距补充整改步骤和验收标准")
    try:
        result = plan(provider, batch, pending, flag)
    except UserError:
        result = {}
    flag.guard()
    return result


def _project(st, batch):
    # 没有明确项目时先用原外规关联的项目，避免每条差异各建一个项目。
    ref = batch.get("project") or st["cases"].get(batch.get("record"), {}).get("initiative")
    if ref in st["projects"]:
        return st["projects"][ref]
    for p in st["projects"].values():
        if p.get("remediationFor") == batch["external"]:
            return p
    p = new_project(project_fields(dict(title=batch["title"][:90] + " · 监管内化",
                                        business=batch["title"][:100])), standard=False)
    p["remediationFor"] = batch["external"]
    st["projects"][p["id"]] = p
    return p


def _safe(value, limit):
    return re.sub(r"[\x00-\x1f\ud800-\udfff]", " ", value).strip()[:limit] if isinstance(value, str) else ""


def _create(st, p, batch, row, action, origin, manual):
    priority = row["level"] if row["level"] in ("高", "中", "低") else "中"
    candidates,_ = planning.owners(batch,row)
    owner = candidates[0] if len(candidates)==1 else ""
    days = action.get("days")
    if type(days) is not int or not 1 <= days <= 365:
        days = {"高": 7, "中": 14, "低": 30}[priority]
    fallback = row["advice"] or row["gap"] or row["requirement"]
    if planning.edits_external(fallback,batch["title"],[q.get("title","") for q in batch["policies"]]):
        fallback = "核对并修订对应内规，消除以下差距。" + row["gap"]
    acceptance = action.get("acceptance")
    if not acceptance or planning.repeated([acceptance,action.get("next") or fallback]):
        acceptance = "核对生效内规和对应执行记录，逐项验证以下要求均已落实，并留存检验结果。" + row["requirement"]
    fields = dict(title=_safe(action.get("title"), 120) or (row["code"] + " " + row["title"])[:120],
                  owner=_safe(action.get("owner"), 90) or _safe(owner or p.get("owner"), 90),
                  due=(date.today()+timedelta(days=days)).isoformat(), priority=priority,
                  skill="整改落地", phase="整改建议", next=_safe(action.get("next") or fallback, 500))
    if manual:
        fields.update(owner=clean(manual.get("owner"), "责任部门", 90),
                      due=manual["due"], priority=manual["priority"])
        if row.get("risk",{}).get("planIssue"):
            fields["next"]=clean(manual.get("next"),"整改动作",500)
            acceptance=clean(manual.get("acceptance"),"验收标准",500)
            material=clean(manual.get("evidence"),"验收材料",500)
            check(not planning.repeated([fields["next"],acceptance,material]),"整改动作、验收标准和材料须分别填写。")
            check(not planning.edits_external(fields["next"],batch["title"],[x.get("title","") for x in batch["policies"]]),
                  "请指定待修订的内部制度或流程，不能修订外规。")
            action=dict(action,evidence=material)
    t = apply_task(p, fields)
    t.update(code=_number(st), source=source(batch, row), origin=origin, autoKey=_key(batch, row),
             dimension=_safe(action.get("dimension"), 12) or "整改",
             acceptance=_safe(acceptance, 600),
             evidence=_safe(action.get("evidence"), 500) or "能够证明该项差距已整改的制度原文或执行记录")
    if action.get("targetQuote"):t["targetQuote"]=action["targetQuote"]
    if action.get("covers"):t["covers"]=list(action["covers"])
    return t


def _scope_key(batch):
    return (batch["external"],batch["version"],batch.get("project",""),batch.get("day",""),
            tuple(sorted((p["id"],p.get("version","")) for p in batch["policies"])))


def _anchor(row):
    """A stable primary obligation survives regrouping. Never identify it by a row number alone."""
    facts=tuple(sorted(row.get("factIds",())))
    refs=tuple(sorted((e.get("policy"),e.get("sid"),compact(e.get("quote"))) for e in planning.primary_evidence(row)))
    quotes=tuple(sorted(compact(q) for q in row.get("quotes",()) if q))
    if not facts or not refs or not quotes or not all(all(x) for x in refs):
        return None
    return facts,refs,quotes,compact(row.get("requirement"))


def _same_branch(old,row):
    # Two different permissions may live in the very same paragraph.
    a,b=(compact(q.get("conflictQuote","")).strip("。；") for q in (old,row))
    if a and b and a not in b and b not in a:
        return False
    for key in ("subject","condition","target"):
        x,y=(set(q.get("controlScope",{}).get(key,())) for q in (old,row))
        if x and y and x!=y:
            return False
    return True


def _editable(st,t):
    return (t.get("origin") in ("AI规划","差异建议","示例计划") and t["status"]=="待处理"
            and not any(t.get(k) for k in ("progress","history","priorityEdited","verification","validationHistory","proofIds","note"))
            and not any(d.get("linkedTask")==t["id"] for d in st.get("files",{}).values()))


def _refresh(t,batch,row,editable):
    old=t.get("source",{})
    if (editable and row.get("risk") and t["priority"]==old.get("level")
            and row["level"] in ("高","中","低")):
        t["priority"]=row["level"]
    t["source"]=source(batch,row)


def _reconcile(st,p,batch,row,tasks,actions):
    """Match by dimension, treating protected work as occupied, never deleting dropped dimensions."""
    available={t.get("dimension","整改"):t for t in tasks}
    added=0
    for a in actions[:4]:
        dimension=a.get("dimension","")
        if not dimension:
            continue
        t=available.pop(dimension,None)
        if not t and "整改" in available and _editable(st,available["整改"]):
            t=available.pop("整改")
        if not t:
            tasks.append(_create(st,p,batch,row,a,"AI规划",None))
            added+=1
            continue
        if t.get("resolution") or not _editable(st,t):
            continue
        updates={k:a[k] for k in ("title","dimension","next","evidence","targetQuote","acceptance") if a.get(k)}
        if a.get("owner"):
            updates["owner"]=a["owner"]
        updates.update(covers=list(a.get("covers",[row["id"]])),origin="AI规划",autoKey=_key(batch,row))
        # A rerun does not restart the clock on an open commitment.
        if any(t.get(k)!=v for k,v in updates.items()):
            t.update(updates,updated=now())
    return added


def sync_risk(st,batch,refresh_plans=False):
    """Apply fresh plans only to the current source. Never reset hand-edited or verified work."""
    changed=set()
    created=0
    for row in batch["rows"]:
        risk=row.get("risk")
        if not risk:
            continue
        refs=links(st,batch["id"],row["id"])
        tasks=[]
        for ref in refs:
            t=task_by_id(st,ref["project"],ref["id"])
            if not t or t.get("resolution") or t.get("source",{}).get("batch")!=batch["id"]:
                continue
            _refresh(t,batch,row,_editable(st,t))
            tasks.append(t)
            changed.add(ref["project"])
        if (not tasks or len(tasks)!=len(refs) or not refresh_plans or risk.get("planBy")!="AI"
                or risk.get("autoHeld") or row.get("focus",{}).get("parent")):
            continue
        p=st["projects"][refs[0]["project"]]
        created+=_reconcile(st,p,batch,row,tasks,row.get("actions",[]))
        st["matrixTasks"][batch["id"]][row["id"]]=[dict(project=p["id"],id=t["id"]) for t in tasks]
    for pid in changed:
        p=st["projects"][pid]
        p.update(updated=now(),rev=p["rev"]+1)
    return created


def _prior_work(st,batch,work):
    """Resolve saved references once per batch to handle a change in primary/member grouping."""
    index={}
    for task in work:
        src=task.get("source",{})
        bid=src.get("batch")
        if not bid or src.get("removed"):
            continue
        if bid not in index:
            old=st.get("matrix",{}).get(bid)
            if (not old or old.get("legacy") or not old.get("version")
                    or old.get("created","")>batch["created"] or _scope_key(old)!=_scope_key(batch)):
                index[bid]={}
            else:
                index[bid]={r["id"]:r for r in old["rows"]}
        row=index[bid].get(src["row"])
        if row:
            yield task, row


def review_action(batch,row,task):
    """Evaluate an old action against its own evidence without changing execution records."""
    sources=row.get("quotes") or [row.get("requirement","")]
    proof=[e["quote"] for e in row.get("evidence",()) if e.get("quote")]
    next_step=task.get("next","")
    text=next_step+"。"+task.get("acceptance","")
    req=dict(gap=row.get("gap",""),externalQuotes=sources,
             coveredControls=row_context.related_controls(row,batch))
    return (obligations.proposal_issue(sources,proof,text) or obligations.stricter_deadline(sources,proof,next_step)
            or obligations.stricter_deadline(sources,proof,task.get("acceptance",""),acceptance=True)
            or obligations.covered_issue(req,text) or "")


def task_reviews(st,project):
    """Derive a view of older open work. No archival writes, automatic completion or deletion."""
    by_scope,index,newest={},{},{}
    for batch in st.get("matrix",{}).values():
        if (not batch.get("controlReview") or batch.get("legacy") or not batch.get("version")
                or batch.get("textOnly") or not batch.get("created") or batch.get("outdated")
                or batch.get("project")!=project["id"]):
            continue
        observed={r["id"]:r for r in batch["rows"]}
        index[batch["id"]]=(batch,observed)
        # A failed/partial review never cancels a prior task. Only definitive facts
        # count, and the latest revision of each fact is used rather than the display id.
        scope=_scope_key(batch)
        if scope not in newest or batch["created"]>=newest[scope]["created"]:
            newest[scope]=batch
        by_fact=by_scope.setdefault(scope,{})
        for r in observed.values():
            if r.get("unavailable") or r.get("status") not in (*GAPS,"满足"):
                continue
            if r["status"] in GAPS and (r.get("risk",{}).get("needsReview") or r.get("risk",{}).get("planIssue")):
                continue
            for f in r.get("factIds",()):
                if f not in by_fact or batch["created"]>=by_fact[f][0]["created"]:
                    by_fact[f]=(batch,r)
    result={}
    for task in project.get("work",()):
        src=task.get("source") or {}
        if src.get("removed") or src.get("batch") not in index or task.get("status")=="已完成":
            continue
        original,rr=index[src["batch"]]
        row=rr.get(src.get("row"))
        if not row:
            continue
        notes=[]
        automatic=_editable(st,task)
        if automatic and (issue:=review_action(original,row,task)):
            notes.append(issue)
        latest=original
        scope=_scope_key(original)
        by_fact=by_scope[scope]
        current=[by_fact.get(k) for k in row.get("factIds",())]
        history=False
        recent=newest[scope]
        # A split or re-grouped fact cannot be resolved by its display number.
        # Keep the task visible for review unless its entire source is confirmed.
        if recent["created"]>original["created"] and (not current or not all(
                v and v[0]["id"]==recent["id"] for v in current)):
            quotes={compact(q) for q in row.get("quotes",()) if q}
            evidence={(e["policy"],e["sid"]) for e in planning.primary_evidence(row)}
            same=[r for r in recent["rows"] if quotes and quotes.issubset({compact(q) for q in r.get("quotes",())})
                  and evidence.intersection((e["policy"],e["sid"]) for e in r.get("evidence",()))]
            if (len(same)==1 and same[0].get("status") in GAPS and not same[0].get("unavailable")
                    and not same[0].get("risk",{}).get("needsReview") and links(st,recent["id"],same[0]["id"])):
                current=[(recent,same[0])]
            elif same:
                latest=recent
                notes.append("较新批次对同一依据尚未形成完整结论。保留原任务，请先核对原文和分工。")
                current=[]
        if current and all(current) and len({q[0]["id"] for q in current})==1:
            latest=current[0][0]
            if latest["created"]>original["created"] and not any(
                    ref["id"]==task["id"] for _,v in current for ref in links(st,latest["id"],v["id"])):
                cited={compact(q) for _,v in current for q in v.get("quotes",()) if q}
                history=automatic and bool(row.get("quotes")) and all(compact(q) in cited for q in row["quotes"]) and all(
                    v["status"]=="满足" or links(st,latest["id"],v["id"]) for _,v in current)
                if all(v.get("status")=="满足" for _,v in current):
                    notes.append("相同评估日和制度版本的新批次已判该要求满足。先核查结论，不要按旧建议放宽已有控制。")
                else:
                    notes.append("同一依据已有较新判断。请核对本次工作分工和验收条件，避免重复执行。")
        planned={a.get("dimension") for a in row.get("actions",())}
        if (not history and automatic and row.get("risk",{}).get("planBy")=="AI"
                and planned and task.get("dimension") and task["dimension"] not in planned):
            notes.append("本次计划未列出原任务的工作维度，请核对是否仍需执行。")
        if notes:
            result[task["id"]]=dict(kind="history" if history else "review",message="".join(notes),latest=latest["id"])
    return result


def task_notes(st,batch,review_cache=None):
    """Surface possible overlap, missing dimensions and preserved work. Never change history on read."""
    if not batch.get("controlReview") or not batch.get("version") or batch.get("textOnly"):
        return {}
    notes={}
    pid=batch.get("project")
    project=st.get("projects",{}).get(pid,{})
    rows={r["id"]:r for r in batch["rows"]}
    linked={l["id"] for r in rows for l in links(st,batch["id"],r)}
    historic={}
    cache = review_cache if review_cache is not None else {}
    if pid not in cache and any(t.get("resolution") for t in project.get("work",())):
        from .resolutions import reviews
        cache[pid] = reviews(st,project)
    closed = {k for k, v in cache.get(pid,{}).items() if v["kind"]=="closed"}
    for t,r in _prior_work(st,batch,project.get("work",())):
        if t["id"] in linked or t["id"] in closed or t.get("status")=="已完成":
            continue
        for e in r["evidence"]:
            historic.setdefault((e["policy"],e["sid"]),[]).append((t,r))
    for key,row in rows.items():
        if row["status"] not in GAPS or row.get("focus",{}).get("parent"):
            continue
        missing=[]
        actual=[t for t in summaries(st,batch["id"],key,cache) if t["id"] not in closed]
        planned={a["dimension"]:a for a in row.get("actions",[]) if a.get("dimension")}
        if actual and planned:
            gaps=sorted(planned.keys()-{t.get("dimension") for t in actual})
            if gaps:
                missing.append("已有任务尚未覆盖计划中的"+ "、".join(gaps)+"工作。")
            retained=[t["code"] for t in actual if t.get("dimension") and t["dimension"] not in planned]
            if retained:
                missing.append("任务 "+ "、".join(retained)+" 的工作维度已不在本批计划中，保留原记录，请核对是否仍需执行。")
            outdated=[t["code"] for t in actual if t.get("dimension") in planned and
                      any(planned[t["dimension"]].get(k) and t.get(k)!=planned[t["dimension"]][k]
                          for k in ("owner","acceptance","next"))]
            if outdated:
                missing.append("任务 "+ "、".join(outdated)+" 的现有安排与本批计划不同，已保留执行记录，请核对。")
        for t in actual:
            task=task_by_id(st,t["project"],t["id"])
            if (task and task.get("source",{}).get("batch")==batch["id"] and _editable(st,task)
                    and (issue:=review_action(batch,row,task))):
                missing.append("任务 "+t["code"]+" 请先核对。"+issue)
        overlaps=set()
        for member in [key,*row.get("focus",{}).get("members",[])]:
            r=rows.get(member)
            if not r:
                continue
            for e in r.get("evidence",[]):
                for t,old in historic.get((e["policy"],e["sid"]),()):
                    if (set(old.get("quotes",())) & set(r.get("quotes",())) and
                            (set(old.get("factIds",())) & set(r.get("factIds",()))
                             or (planning._limits(old["gap"]) and planning._limits(old["gap"])==planning._limits(r["gap"])))):
                        overlaps.add(t["code"])
        if overlaps:
            missing.append("历史待办 "+ "、".join(sorted(overlaps))+" 可能涉及同一整改，请在执行前核对分工。")
        if missing:
            notes[key]="".join(missing)
    return notes


def attach(st, batch, plans=None, manual=None):
    """与批次在同一事务中写入。已有执行状态和人工编辑的字段绝不由重跑覆盖。"""
    created = 0
    rows = missing(st, batch, manual=bool(manual))
    if manual:
        rows = [row for row in rows if row["id"] == manual.get("row")]
    if not rows:
        return 0
    p = _project(st, batch)
    grouped = st.setdefault("matrixTasks", {}).setdefault(batch["id"], {})
    existing,anchors,origins={},{},{}
    for task,oldrow in _prior_work(st,batch,p["work"]):
        if task.get("resolution") or not task.get("autoKey") or task["source"]["batch"]==batch["id"]:
            continue
        location=(task["source"]["batch"],task["source"]["row"])
        origins[location]=oldrow
        existing.setdefault(task["autoKey"],{}).setdefault(location,[]).append(task)
        if (key:=_anchor(oldrow)) and _editable(st,task):
            anchors.setdefault(key,{}).setdefault(location,[]).append(task)
    claimed={t["id"] for r in grouped for t in links(st,batch["id"],r)}
    for row in rows:
        actions = [] if manual else row.get("actions") or (plans or {}).get(row["id"], [])
        tasks = [t for ref in links(st,batch["id"],row["id"])
                 if (t:=task_by_id(st,ref["project"],ref["id"]))]
        if not tasks and not manual:
            groups=dict(anchors.get(_anchor(row),{})) if actions and (row.get("risk") or {}).get("planBy")=="AI" else {}
            exact=existing.get(_key(batch,row),{})
            groups.update(exact)
            groups={location:items for location,items in groups.items()
                    if _same_branch(origins[location],row) and any(t["id"] not in claimed for t in items)}
            if groups:
                newest=max(groups,key=lambda k:(st["matrix"][k[0]]["created"],k in exact))
                tasks=[t for t in groups[newest] if t["id"] not in claimed]
                # An unstarted task omitted by the new plan remains in its original batch.
                # A matching dimension from another compatible source can fill a hole.
                if actions and row.get("risk",{}).get("planBy")=="AI":
                    wanted={a["dimension"] for a in actions if a.get("dimension")}
                    if wanted:
                        tasks=[t for t in tasks if t.get("dimension") in wanted|{"整改"} or not _editable(st,t)]
                        for location in sorted(groups,key=lambda k:st["matrix"][k[0]]["created"],reverse=True):
                            for t in groups[location]:
                                if (t["id"] not in claimed and t.get("dimension") in wanted and _editable(st,t)
                                        and not any(v.get("dimension")==t["dimension"] for v in tasks)):
                                    tasks.append(t)
        if any(verified(t) and (compact(t["source"]["gap"]) != compact(row["gap"])
               or any(a.get("dimension")==t.get("dimension") and a.get("acceptance") and
                       compact(a["acceptance"])!=compact(t.get("acceptance")) for a in actions)) for t in tasks):
            # 不能把上次通过的验收自动套在重新判出的差距上。
            tasks = []
        if tasks:
            for t in tasks:
                if not t.get("resolution"):
                    _refresh(t,batch,row,_editable(st,t))
            if actions and (row.get("risk") or {}).get("planBy")=="AI":
                created+=_reconcile(st,p,batch,row,tasks,actions)
        else:
            origin = ("手动派发" if manual else "AI规划" if (row.get("risk") or {}).get("planBy")=="AI"
                      else "示例计划" if batch.get("demo")
                      else "AI规划" if actions else "差异建议")
            tasks = [_create(st, p, batch, row, a, origin, manual) for a in (actions[:4] or [{}])]
            created += len(tasks)
        claimed.update(t["id"] for t in tasks)
        grouped[row["id"]] = [dict(project=p["id"], id=t["id"]) for t in tasks]
    p.update(updated=now(), rev=p["rev"]+1)
    return created


def evidence_for(st, task):
    docs = [d for d in st["files"].values() if d.get("linkedTask") == task["id"] and d["module"] == "tasks"]
    ids = task.get("proofIds")
    return [d for d in docs if d["id"] in ids] if ids is not None else docs[-12:]


def update_evidence(st, p, task, ids):
    if not task.get("source"):
        return
    task["proofIds"] = ids
    reset(task, "已收到新材料，等待 AI 验证。" if ids else "验收材料已移除，请补充证明。")
    p.update(updated=now(), rev=p["rev"]+1)


def reset(task, reason):
    if task.get("verification"):
        task.setdefault("validationHistory", []).append(task["verification"])
    task.update(status="待复核" if task.get("proofIds") else "进行中",
                progress=min(90, task["progress"]), updated=now(),
                verification=dict(verdict="等待验证", reason=reason, at=now()))


def verification_input(st, project, task_id):
    t = task_by_id(st, project, task_id)
    check(t and t.get("source"), "未找到关联差异的内化任务。", 404)
    from .resolutions import ensure_open
    ensure_open(st,st["projects"][project],t)
    docs = evidence_for(st, t)
    check(docs, "请先上传对应的整改证明。")
    return t, docs


def finish_verification(store, data, result):
    with store.mutate() as st:
        t, docs = verification_input(st, data["project"], data["verifyTask"])
        check([d["id"] for d in data["docs"]] == [d["id"] for d in docs]
              and t == data["task"], "任务或材料已更新，已忽略本次验证结果。", 409)
        p = st["projects"][data["project"]]
        t["history"].append({k: t.get(k, "") for k in ("updated", "title", "status", "progress", "owner",
                                                        "due", "priority", "note", "next", "skill", "phase", "partners")})
        if t.get("verification"):
            t.setdefault("validationHistory", []).append(t["verification"])
        t["verification"] = dict(result, at=now())
        if result["verdict"]!="通过" and not result.get("nextAction"):
            prompt="纠正未达标项后重新提交" if result["verdict"]=="未通过" else "补充可验证的材料" if result["verdict"]=="依据不足" else "保留原证明，恢复模型连接后重新验证"
            proof="。建议提供"+t["evidence"] if t.get("evidence") and result["verdict"] in ("未通过","依据不足") else ""
            t["verification"]["nextAction"]=prompt+proof
        if result["verdict"] == "通过":
            t.update(status="已完成", progress=100)
        elif result["verdict"] == "未通过":
            t.update(status="进行中", progress=min(90, t["progress"]))
        else:
            t.update(status="待复核", progress=min(90, t["progress"]))
        t["updated"] = now()
        p.update(updated=now(), rev=p["rev"]+1)
