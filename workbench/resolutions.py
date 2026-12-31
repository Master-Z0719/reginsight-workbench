"""Reversible review outcomes for superseded tasks. A disposition is never a verification."""
from __future__ import annotations

from . import remediation as rm
from .util import check, clean, compact, now

LABELS = {"merge":"已归并", "archive":"已归档", "resume":"独立办理", "defer":"待补依据", "undo":"已撤销"}


def _candidates(state, work, reviews):
    from .portfolio import catalog_snapshot, is_current
    batches = {}
    snapshots = {}
    for bid, batch in state.get("matrix",{}).items():
        ext = batch["external"]
        if batch.get("outdated"):
            continue
        if batch.get("record") and ext in state["files"]:
            if ext not in snapshots:
                snapshots[ext] = catalog_snapshot(state,ext)
            if not is_current(batch,snapshots[ext],state):
                continue
        batches[bid] = batch
    row_at = {(b["id"],r["id"]):r for b in batches.values() for r in b.get("rows",())}
    def basis(t):
        source = t.get("source") or {}
        bid = source.get("batch")
        return batches.get(bid), row_at.get((bid,source.get("row")))
    current = [(t,*basis(t)) for t in work if t.get("source") and t["id"] not in reviews
               and not t.get("resolution") and not t["source"].get("removed")]
    for t in work:
        review = reviews.get(t["id"])
        if not review:
            continue
        old, row = basis(t)
        review["targets"] = []
        if not old or not row or old.get("outdated"):
            continue
        strong = []
        anchor = rm._anchor(row)
        quotes = {compact(q) for q in row.get("quotes",()) if q}
        facts = set(row.get("factIds",()))
        for target,batch,other in current:
            if not batch or not other or batch.get("outdated") or batch.get("textOnly"):
                continue
            if (target["id"] == t["id"] or batch["id"]!=review.get("latest") or
                    rm._scope_key(batch)!=rm._scope_key(old) or not rm._same_branch(row,other)):
                continue
            if (other.get("unavailable") or other.get("status") not in rm.GAPS or
                other.get("risk",{}).get("needsReview") or other.get("risk",{}).get("planIssue")):
                continue
            # A display code may be reused for unrelated obligations.
            if not (facts.intersection(other.get("factIds",())) or
                    quotes.intersection(compact(q) for q in other.get("quotes",()))):
                continue
            review["targets"].append(target["id"])
            if (review["kind"]=="history" and anchor and anchor==rm._anchor(other)
                and t.get("owner") and t["owner"]==target.get("owner")
                and t.get("dimension") and t["dimension"]==target.get("dimension")
                and not rm.verified(target) and rm._editable(state,t)):
                strong.append(target["id"])
        if len(strong)==1:
            review["suggestion"] = strong[0]


def reviews(state, project):
    result = rm.task_reviews(state, project)
    work = project["work"]
    if result:
        _candidates(state,work,result)
    for t in work:
        d = t.get("resolution")
        if not d or rm.verified(t):
            continue
        key = t["id"]
        base = result.get(key)
        # Once resumed, editing a task can make the original warning disappear.
        if not base and d["kind"]=="resume":
            continue
        if (not base or d["latest"]!=base.get("latest") or
            d["batch"]!=t.get("source",{}).get("batch") or
            (d["kind"]=="merge" and d["target"] not in base.get("targets",()))):
            message = "上次核对后，批次或接手任务已变化，请重新核对。"
            if not base:
                base = result[key] = dict(targets=[],latest="",message="")
            if not d["latest"] and d["kind"]=="archive" and not base.get("latest"):
                base.update(kind="closed",label="已归档",message="已归档，原资料和历史记录保留。")
                continue
            base.update(kind="review",stale=True,message=message + base.get("message",""))
            base.pop("suggestion",None)
        elif d["kind"]=="resume":
            del result[key]
        elif d["kind"] in ("merge","archive"):
            action = "已归并到 "+d["targetCode"] if d["kind"]=="merge" else "已归档"
            result[key] = dict(kind="closed",label=LABELS[d["kind"]],latest=d["latest"],
                               message=action+"。原进展和证明已保留，不计为通过验收。")
        else:
            base.update(kind="review",message="已暂缓，等待补充依据。"+base["message"])
            base.pop("suggestion",None)
    return result


def ensure_open(st,p,t):
    if t and t.get("resolution"):
        check(reviews(st,p).get(t["id"],{}).get("kind")!="closed",
              "该任务已归并或归档。请到接手任务办理，或先撤销核对结论。",409)


def resolve(store, b):
    pid = clean(b.get("project"),"项目编号",50)
    rows = b.get("decisions")
    check(b.get("confirm") is True and isinstance(rows,list) and 1<=len(rows)<=100 and
          all(isinstance(x,dict) for x in rows), "请确认本次核对的任务，最多 100 条。")
    ids = [clean(x.get("task"),"任务编号",50) for x in rows]
    check(len(ids)==len(set(ids)), "同一任务不能重复核对。")
    with store.mutate() as st:
        p = st["projects"].get(pid)
        check(p and type(b.get("rev")) is int and p["rev"]==b["rev"], "项目已更新，请刷新后重新核对。",409)
        opts = reviews(st,p)
        tasks = {t["id"]:t for t in p["work"]}
        stamp = now()
        staged = []
        for tid, choice in zip(ids,rows):
            t = tasks.get(tid)
            kind = choice.get("kind")
            check(t and t.get("source") and isinstance(kind,str) and kind in LABELS,"找不到任务或核对结论无效。")
            if kind=="undo":
                check(t.get("resolution"),"该结论已撤销，请刷新。",409)
                staged.append((t,dict(kind=kind,at=stamp,label=LABELS[kind],previous=t["resolution"]["label"])))
                continue
            opt = opts.get(tid)
            check(opt and opt["kind"] in ("history","review") and not rm.verified(t),
                  "当前没有待核对的分工，或已经处理。",409)
            reviewer = clean(choice.get("reviewer"),"核对人或部门",60)
            reason = clean(choice.get("reason"),"核对依据与安排",400)
            target = clean(choice.get("target",""),"接手任务",50,True)
            check((kind=="merge" and target and target in opt.get("targets",()) and target not in ids)
                  or (kind!="merge" and not target), "接手任务已变化，或不属于同项目、同一依据的当前任务。",409)
            if len(rows)>1 or b.get("suggested"):
                check(kind=="merge" and opt.get("suggestion")==target, "只能批量确认唯一匹配的归并建议。",409)
            staged.append((t,dict(kind=kind,label=LABELS[kind],target=target,
                                  targetCode=tasks[target]["code"] if target else "",at=stamp,
                                  batch=t["source"]["batch"],latest=opt.get("latest",""),
                                  reviewer=reviewer,reason=reason)))
        for t, decision in staged:
            t.setdefault("resolutionLog",[]).append(decision)
            if decision["kind"]=="undo":
                t.pop("resolution")
            else:
                t["resolution"] = decision
        p.update(rev=p["rev"]+1,updated=stamp)
        return dict(count=len(rows),rev=p["rev"])
