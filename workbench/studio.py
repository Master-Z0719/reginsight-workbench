"""六个中心共享同一受控的私有工作区。浏览和下载不会发起模型调用。"""

from __future__ import annotations

from datetime import date

from . import VERSION, pack, registry, portfolio
from .assistant import Conversation, project_rows
from .deliver import Publications
from .documents import make_document
from .projects import (
    CATEGORIES,
    PHASES,
    RANK,
    STATES,
    apply_task,
    issue_rows,
    new_project,
    project_fields,
    project_view,
)
from .reading import ReadingEngine
from .service import Service
from .source import LocalFiles, penalty_facts, penalty_stats, reference_hits
from .storage import MODULES, Store, file_removal
from .util import UserError, check, clean, day, now


class Studio(ReadingEngine, Conversation, Publications, Service):
    def __init__(self, folder=None, source=None, area="isolated", pack_path=None):
        self.area = area
        self.pack_path = pack_path if source is None else None
        store = Store(folder)
        super().__init__(source if source is not None else LocalFiles(store), store)
        self.init_reading()

    def overview(self):
        with self.store.lock:
            projects = sorted(
                reversed(project_rows(self.store)), key=lambda r: r["updated"], reverse=True
            )
            feed_hash = pack.stamp(self.pack_path)
            feed_rows, feed_issue = [], ""
            if any(r.get("includePack") for r in self.store.state.get("watch", [])):
                try:
                    feed_rows = pack.catalog(self.pack_path, self.store.state)
                except UserError as exc:
                    feed_issue = str(exc)
            return dict(
                release=VERSION,
                packStamp=feed_hash,
                packIssue=feed_issue,
                area=self.area,
                externalLocal=self.wiki.local,
                sourceLabel=self.wiki.label,
                today=date.today().isoformat(),
                model=self.config(),
                dir=str(self.store.folder),
                files=registry.inventory(self.store),
                policies=portfolio.inventory(self.store.state),
                subscriptions=registry.subscriptions(self.store.state, feed_rows),
                watchRev=self.store.state.get("watchRev", 0),
                projects=projects,
                studies=self.store.history(),
                questions=[
                    {
                        k: v
                        for k, v in a.items()
                        if k
                        in (
                            "id",
                            "module",
                            "question",
                            "project",
                            "created",
                            "model",
                            "mode",
                            "ids",
                            "parent",
                            "general",
                            "clause",
                        )
                    }
                    for a in reversed(self.store.state["chats"])
                ],
                labels=dict(phases=PHASES, skills=CATEGORIES, states=STATES, priorities=RANK),
                active=next(
                    (dict(j) for j in list(self.jobs.values()) if j["state"] == "running"), None
                ),
            )

    def answer_by_id(self, aid):
        item = next((x for x in self.store.state["chats"] if x["id"] == aid), None)
        check(item, "找不到问答，请刷新后再试。")
        return item

    def intake(self, b):
        center = b.get("module")
        check(center in MODULES, "请选择要加入的板块。")
        rows = b.get("files")
        check(
            b.get("confirm") is True
            and isinstance(rows, list)
            and 1 <= len(rows) <= 12
            and all(isinstance(a, dict) for a in rows),
            "请先确认本批文件内容、所属板块和版本。",
        )
        files = []
        for a in rows:
            d, raw = make_document(a)
            d.update(
                module=center,
                issuer=clean(a.get("issuer", ""), "机关或部门", 130, True),
                number=clean(a.get("number", ""), "文号", 120, True),
                date=day(a.get("date"), True),
                topic=clean(a.get("topic", ""), "业务标签", 100, True),
                project=clean(b.get("project", ""), "项目编号", 50, True),
                linkedTask=clean(b.get("task", ""), "任务编号", 50, True),
            )
            files.append((d, raw))
        check(sum(len(x[1]) for x in files) <= 8 * 1024 * 1024, "本批文件合计不能超过 8 MB。")
        return self.store.add_batch(files)

    def project_update(self, action, b):
        with self.store.mutate() as st:
            if action == "new-project":
                p = new_project(project_fields(b), b.get("standard", True) is True)
                st["projects"][p["id"]] = p
            else:
                p = st["projects"].get(b.get("id"))
                check(p and p["rev"] == b.get("rev"), "项目已更新，请刷新后再操作。", 409)
                if action == "edit-project":
                    p.update(project_fields(b))
                    if "current" in b:
                        check(
                            b["current"] in p["studies"] or (not p["studies"] and not b["current"]),
                            "请选择当前项目中的分析记录。",
                        )
                        p["current"] = b["current"]
                elif action == "work-item":
                    apply_task(p, b)
                elif action == "risks":
                    check(
                        p["current"] and p["current"] == b.get("study"),
                        "当前分析已变化，请重新核对。",
                        409,
                    )
                    opts = {x["id"]: x for x in issue_rows(st["cases"][p["current"]])}
                    items = b.get("selected")
                    check(
                        isinstance(items, list)
                        and all(isinstance(v, str) and v in opts for v in items)
                        and len(set(items)) == len(items),
                        "请选择当前待核对的问题。",
                    )
                    p["risks"] = [v for v in p["risks"] if v["study"] != p["current"]] + [
                        dict(study=p["current"], rid=k, code=opts[k]["code"], title=opts[k]["title"])
                        for k in items
                    ]
                p.update(rev=p["rev"] + 1, updated=now())
            if action in ("new-project", "edit-project"):
                items = b.get("files", [])
                check(
                    isinstance(items, list)
                    and all(
                        isinstance(i, str)
                        and i in st["files"]
                        and (not st["files"][i].get("project") or st["files"][i]["project"] == p["id"])
                        for i in items
                    ),
                    "部分文件已移除或仅属于其他项目。",
                )
                p["files"] = list(dict.fromkeys(items))
            out = project_view(p, st)
        return out

    def route(self, action, b):
        check(isinstance(b, dict), "请求格式不正确。")
        if action in ("interpret", "reading-status", "reading-detail", "stop-reading", "read-notice"):
            return self.reading_action(action, b)
        if action == "auto-audit":
            return self.start_auto_audit(b)
        if action == "generate-themes":
            return self.start_themes(b)
        if action == "cancel-themes":
            return self.stop_themes(b)
        if action == "update-external":
            return registry.update_metadata(self.store, b)
        if action == "register-policy":
            return registry.register_policy_version(self.store, b)
        if action == "version-compare":
            return registry.diff_versions(self.store, b)
        if action == "pack-catalog":
            return dict(items=pack.catalog(self.pack_path, self.store.state))
        if action == "watch-external":
            return registry.watch(self.store, b, self.pack_path)
        if action == "external-initiative":
            return registry.special_analysis(self, b)
        if action == "external-impact":
            return registry.impact(self.store, b)
        if action in ("check-reading", "reading-proof", "link-proof"):
            from .checks import perform

            return perform(self, action, b)
        if action == "overview":
            return self.overview()
        if action == "intake":
            return self.intake(b)
        if action == "matrix-detail":
            return portfolio.detail(self.store.state, clean(b.get("id"), "批次", 50))
        if action == "matrix-delete":
            return portfolio.delete_batch(self, b)
        if action == "policy-match":
            return portfolio.start(self, b)
        if action == "matrix-task":
            return portfolio.dispatch_task(self.store, b)
        if action == "matrix-report":
            with self.store.lock:
                return portfolio.report(self.store, b)
        if action == "removal-preview":
            with self.store.lock:
                return file_removal(self.store.state, clean(b.get("id"), "资料编号", 50))
        if action == "material":
            d = self.store.file(b.get("id"))
            d.pop("digest", None)
            if d["module"] == "penalty":
                d["facts"] = penalty_facts(d)
            if d["module"] in ("internal", "penalty", "external"):
                d["links"] = reference_hits(d, self.store.state)
            return d
        if action == "penalties":
            after = day(b.get("after"), True)
            before = day(b.get("before"), True)
            check(not after or not before or before >= after, "结束日不能早于开始日。")
            return penalty_stats(self.store.state["files"].values(), after, before)
        if action == "ask":
            return self.ask(b)
        if action == "answer":
            return self.answer_by_id(b.get("id"))
        if action == "forget":
            check(b.get("confirm") is True, "请先确认移除这条问答。")
            with self.store.mutate() as st:
                a = self.answer_by_id(b.get("id"))
                st["chats"] = [v for v in st["chats"] if v["id"] != a["id"]]
            return {"ok": True}
        if action in ("new-project", "edit-project", "work-item", "risks"):
            return self.project_update(action, b)
        if action == "project":
            p = self.store.initiative(b.get("id"))
            v = project_view(p, self.store.state)
            v.update(issues=issue_rows(self.store.case(p["current"]) if p["current"] else None))
            return v
        if action == "task-log":
            p = self.store.initiative(b.get("id"))
            t = next((x for x in p["work"] if x["id"] == b.get("task")), None)
            check(t, "找不到这项任务。")
            return t["history"]
        if action == "publish":
            return self.publish(b)
        if action == "start":
            info = super().route(action, b)
            info["area"] = self.area
            info["initiatives"] = [
                dict(
                    id=p["id"],
                    title=p["title"],
                    updated=p.get("updated", ""),
                    business=p["business"],
                    role=p["role"],
                    boundary=p["boundary"],
                    files=p["linked"],
                )
                for p in project_rows(self.store)
            ]
            return info
        return super().route(action, b)
