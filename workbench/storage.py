"""单用户工作区资料库。只把随机编号、关系和更新时间留在明文字段。"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from threading import RLock

from .documents import doc_summary
from .projects import connect_study
from .util import UserError, check, dumps, now, uid


from .workspace_backend import WorkspaceBackend, private_dir


def summary(c):
    return dict(
        id=c["id"],
        rev=c["rev"],
        title=c["reg"]["title"],
        role=c["role"],
        day=c["day"],
        created=c["created"],
        updated=c["updated"],
        mode=c["mode"],
        cmpmode=c.get("cmpmode", ""),
        total=sum(len(row["items"]) for row in c["coverage"]),
        results=len(c["matches"]),
        reviewed=sum(bool(r["reviewed"]) for r in c["matches"]),
        internal=[d["title"] for d in c["internal"]],
        sample=bool(c["internal"] and all(f.get("sample") for f in c["internal"])),
        issues=sum(r["status"] in ("部分覆盖", "冲突") for r in c["matches"]),
        version=c["reg"]["version"],
        automatic=bool(c.get("automatic")),
        scope=c["scope"],
        approved=c.get("audit", {}).get("approved", 0),
        missing=c.get("audit", {}).get("missing", 0),
        exercise=c.get("exercise", ""),
        comparison=c.get("comparison", "trial"),
        parent=c.get("parent", {}),
    )


import re
from contextlib import contextmanager

MODULES = {
    "external": "外规中心",
    "internal": "内部制度中心",
    "penalty": "监管处罚",
    "gaps": "差异分析",
    "tasks": "监管内化任务",
    "outputs": "报告与草案",
}


def file_removal(st, ref):
    """识别文件自带的解读，另列出不能随文件一起删除的引用。"""
    doc = st["files"].get(ref)
    check(doc, "资料已移除，请刷新列表。", 404)
    reading = doc.get("reading") or {}
    record = reading.get("record")
    own, blockers = None, []
    for batch in st.get("matrix", {}).values():
        if (batch["external"] == ref or any(p["id"] == ref for p in batch["policies"])
                or (record and batch.get("record") == record)):
            blockers.append(dict(batch=batch["id"], message=(
                f'差异分析《{batch["title"]}》仍引用这份资料。请先处理 {batch["created"][:16].replace("T", " ")} 的批次。')))
    for c in st["cases"].values():
        reg = c["reg"]
        direct = not c.get("externalSnapshot") and reg.get("id") == ref and not reg.get("documents")
        used = (direct or any(r["id"] == ref for r in c["internal"]) or
                (not c.get("externalSnapshot") and any(d["id"] == ref for d in reg.get("documents", []))))
        if not used:
            continue
        if (doc["module"] == "external" and direct and record == c["id"] and c.get("automatic")
                and not c["internal"] and not c["matches"]):
            own = dict(record=record, rev=c["rev"], metaRev=doc.get("metaRev", 0),
                       updated=reading.get("updated", ""),
                       total=len((doc.get("themeAnalysis") or {}).get("groups", [])))
        elif c["matches"] and any((d.get("reading") or {}).get("record") == c["id"]
                                  and d.get("themeAnalysis") for d in st["files"].values()):
            blockers.append(dict(batch=c["id"], message=(
                f'历史对照《{reg["title"]}》仍引用这份资料。请先在差异分析中删除对应批次。')))
        else:
            blockers.append(dict(message=f'分析《{reg["title"]}》（{c["id"]}）仍在使用这份资料，已保留原件。'))
    if own:
        for other in st["files"].values():
            if other.get("study") == record or (other["id"] != ref and (other.get("reading") or {}).get("record") == record):
                blockers.append(dict(message=f'《{other["title"]}》仍引用这次解读。请先核对关联资料。'))
        for c in st["cases"].values():
            if c["id"] != record and (c.get("parent") or {}).get("id") == record:
                blockers.append(dict(message=f'《{c["reg"]["title"]}》的另一版分析仍引用这次解读。'))
    for p in st["projects"].values():
        if ref in p["files"]:
            blockers.append(dict(project=p["id"], message=f'项目「{p["title"]}」仍选用了这份资料。请先在项目中取消关联。'))
        if own and any(r["study"] == record for r in p["risks"]):
            blockers.append(dict(project=p["id"], message=f'项目「{p["title"]}」仍有风险标记引用这次解读。'))
    return dict(id=ref, title=doc["title"], reading=own, blockers=blockers)


def _detach_study(st, case):
    p = st["projects"][case["initiative"]]
    p["studies"].remove(case["id"])
    if p["current"] == case["id"]:
        p["current"] = p["studies"][-1] if p["studies"] else ""
    p.update(rev=p["rev"] + 1, updated=now())
    del st["cases"][case["id"]]


class Store(WorkspaceBackend):
    """独立工作区。元数据和正文采用一个原子快照，存储由对应运行环境提供。"""

    def __init__(self, folder=None):
        self.folder = Path(folder or private_dir()).resolve()
        self.folder.mkdir(exist_ok=True, parents=True)
        self._init_backend()
        self.path = self.folder / "workspace.ri"
        self.lock = RLock()
        self.state = (
            json.loads(self._unseal(self.path.read_bytes()))
            if self.path.exists()
            else dict(schema=2, files={}, projects={}, cases={}, chats=[])
        )
        check(self.state.get("schema") == 2, "本机工作区格式不支持，已停止读取。")
        self.stamp = self._stat()
        from .remediation import upgrade
        upgrade(self.state)

    def _stat(self):
        st = self.path.stat() if self.path.exists() else None
        return (st.st_mtime_ns, st.st_size) if st else None

    @contextmanager
    def mutate(self):
        with self.lock:
            check(self.stamp == self._stat(), "其他服务已更改工作区，请关闭重复实例后重开。", 409)
            changes = copy.deepcopy(self.state)
            yield changes
            data = self._seal(dumps(changes).encode("utf8"))
            self._save(self.path, data)
            self.state = changes
            self.stamp = self._stat()

    def _save(self, path, data):
        tmp = self.folder / (uid("temp") + ".tmp")
        try:
            with tmp.open("xb") as f:
                f.write(data)
                f.flush()
                self._sync_file(f)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)

    def _blob(self, ref):
        check(isinstance(ref, str) and re.fullmatch(r"[A-Za-z][0-9a-f]{20}", ref), "资料标识不正确。")
        return self.folder / (ref + ".source")

    def files(self, module=None):
        return [
            doc_summary(r)
            for r in reversed(list(self.state["files"].values()))
            if not module or r["module"] == module
        ]

    def docs(self):
        return self.files("internal")

    def add(self, doc, raw):
        return self.add_batch([(doc, raw)])[0]

    def add_batch(self, files, *, keep_proofs=(), project_rev=None):
        check(1 <= len(files) <= 12, "一次添加 1 至 12 份资料。")
        created = []
        result = []
        try:
            with self.mutate() as st:
                already = {(d["module"], d["title"], d["version"]) for d in st["files"].values()}
                proofs = {}
                if project_rev is not None or keep_proofs:
                    from .remediation import task_by_id
                    pid, tid = files[0][0].get("project"), files[0][0].get("linkedTask")
                    task = task_by_id(st,pid,tid)
                    check(task and task.get("source") and st["projects"][pid]["rev"]==project_rev,
                          "项目或证明已变动，请刷新后重新核对送验清单。",409)
                    check(all(f.get("linkedTask")==tid and f.get("project")==pid and f["module"]=="tasks"
                              for f,_ in files), "一批只能用于同一项任务。")
                    check(len(keep_proofs)+len(files)<=12 and len(set(keep_proofs))==len(keep_proofs),
                          "本次送验最多 12 份，不能重复选择。")
                    for key in keep_proofs:
                        old = st["files"].get(key)
                        check(old and old.get("linkedTask")==tid and old.get("project")==pid and old["module"]=="tasks",
                              "所选历史证明已不可用，或不属于本任务。",409)
                for f, raw in files:
                    d = dict(f)
                    from .source import classify_text

                    d.setdefault("module", "internal")
                    d.update(classify_text(d))
                    d.setdefault("project", "")
                    d.setdefault("topic", "")
                    d.setdefault("date", "")
                    d.setdefault("issuer", "")
                    d.setdefault("number", "")
                    d.setdefault("linkedTask", "")
                    check(d["module"] in MODULES, "请选择资料所属中心。")
                    if d["project"]:
                        p = st["projects"].get(d["project"])
                        check(p, "关联的项目已变化，请重新选择。")
                        if d["linkedTask"]:
                            from .resolutions import ensure_open
                            linked = next((t for t in p["work"] if t["id"]==d["linkedTask"]),None)
                            ensure_open(st,p,linked)
                            check(
                                linked,
                                "所选任务与项目不对应。",
                            )
                        p["updated"] = now()
                        p["rev"] += 1
                    else:
                        check(not d["linkedTask"], "请先选择任务所属项目。")
                    key = d["module"], d["title"], d["version"]
                    check(
                        key not in already,
                        "《" + d["title"] + "》的同一版本已存在。请更换版本号，本批尚未保存。",
                        409,
                    )
                    already.add(key)
                    path = self._blob(d["id"])
                    check(
                        not path.exists() and d["id"] not in st["files"], "资料编号重复，请重试。", 409
                    )
                    self._save(path, self._seal(raw))
                    created.append(path)
                    st["files"][d["id"]] = d
                    if d["module"] == "tasks" and d["linkedTask"]:
                        proofs.setdefault((d["project"], d["linkedTask"]), []).append(d["id"])
                    result.append(doc_summary(d))
                if proofs:
                    from .remediation import task_by_id, update_evidence
                    for (pid, tid), ids in proofs.items():
                        update_evidence(st, st["projects"][pid], task_by_id(st, pid, tid), [*keep_proofs, *ids])
        except BaseException:
            for item in created:
                item.unlink(missing_ok=True)
            raise
        return result

    def file(self, ref):
        item = self.state["files"].get(ref)
        check(item, "找不到这份资料，请刷新。", 404)
        return copy.deepcopy(item)

    def doc(self, ref):
        doc = self.file(ref)
        check(doc["module"] == "internal", "只能选择内部制度中心的文件作为内规。")
        return doc

    def original(self, ref):
        self.doc(ref)
        return self.download(ref)

    def download(self, ref):
        with self.lock:
            d = self.file(ref)
            return d["filename"], self._unseal(self._blob(ref).read_bytes())

    def case(self, ref):
        value = self.state["cases"].get(ref)
        check(value, "分析记录不存在或已移除。", 404)
        return copy.deepcopy(value)

    def initiative(self, ref):
        p = self.state["projects"].get(ref)
        check(p, "项目不存在，请重新选择。", 404)
        return copy.deepcopy(p)

    def history(self):
        return [
            dict(
                summary(c),
                initiative=c["initiative"],
                businessName=c["businessName"],
                refs=[]
                if c.get("externalSnapshot")
                else [d["id"] for d in c["reg"].get("documents", [c["reg"]])],
                used=[d["id"] for d in c["internal"]],
            )
            for c in sorted(
                reversed(list(self.state["cases"].values())), key=lambda v: v["updated"], reverse=True
            )
        ]

    def write(self, case, fork=False, reading_ref=None, themes=None, auto_audit=None):
        c = copy.deepcopy(case)
        source_id = c.get("id")
        new = fork or not c.get("id")
        at = now()
        if new:
            if c.get("id") and not c.get("parent"):
                c["parent"] = dict(id=c["id"], rev=c["rev"], reason="新分析版本")
            c.update(id=uid("R"), created=at, rev=0)
        with self.mutate() as st:
            previous = st["cases"].get(c["id"])
            if not new:
                check(previous and previous["rev"] == c["rev"], "分析记录已更新，请刷新后再操作。", 409)
            c.update(updated=at, rev=c["rev"] + 1)
            required = c["internal"] + (
                [] if c.get("externalSnapshot") else c["reg"].get("documents", [c["reg"]])
            )
            for doc in required:
                check(doc["id"] in st["files"], "使用的原始资料已变化，请重新选取。", 409)
            connect_study(st, c, previous)
            st["cases"][c["id"]] = c
            # 对同一份外规继续分析时，让阅读页跟随当前版本。单独打开的历史记录不覆盖后来版本。
            reading = st["files"].get(c["reg"].get("id"), {}).get("reading") or {}
            if source_id and reading.get("record") == source_id:
                reading.update(record=c["id"], obligations=sum(len(g["items"]) for g in c["coverage"]))
                if auto_audit is None and reading.get("autoAudit") and previous:
                    from .thematic import fingerprint
                    if (fingerprint(previous) != fingerprint(c)
                            or (previous["role"], previous.get("scope")) != (c["role"], c.get("scope"))
                            or [g.get("aiAudit") for g in previous["coverage"]]
                            != [g.get("aiAudit") for g in c["coverage"]]):
                        reading.pop("autoAudit", None)
            # 记录与完成通知一次提交，避免断电后重复调用模型。
            if reading_ref:
                d = st["files"][reading_ref]
                if auto_audit is not None:
                    check(new or d["reading"].get("record") == source_id, "解读记录已变化。", 409)
                    d["reading"]["autoAudit"] = auto_audit
                d["reading"].update(
                    state="done",
                    record=c["id"],
                    unread=True,
                    updated=at,
                    message="全文解读完成",
                    obligations=sum(len(g["items"]) for g in c["coverage"]),
                )
                if themes:
                    d["themeAnalysis"] = themes
                    d["reading"].pop("themeJob", None)
                    d.pop("themeDraft", None)
                    d["reading"]["message"] = f"解读完成，条款目录共 {len(themes['groups'])} 条"
                elif themes is False:
                    issue = d["reading"].pop("themeIssue", "")
                    note = "原文依据已整理，条款目录尚未完成。" + issue + "可继续归纳，已生成的条款会保留。"
                    d["reading"].update(message=note, themeJob=dict(state="failed", message=note))
                d["reading"].pop("themeCompleted", None)
                d["reading"].pop("themeTotal", None)
                d.pop("checkpoint", None)
        return copy.deepcopy(c)

    def remove(self, what, ref, rev=None, *, reading=None):
        with self.lock:
            with self.mutate() as st:
                if what == "case":
                    c = st["cases"].get(ref)
                    check(c and c["rev"] == rev, "记录已更新，请刷新后操作。", 409)
                    check(
                        not any(d.get("study") == ref for d in st["files"].values()),
                        "交付物仍引用本次分析。",
                    )
                    p = st["projects"][c["initiative"]]
                    check(
                        not any(x["study"] == ref for x in p["risks"]),
                        "项目仍有高风险标注引用这份分析。",
                    )
                    _detach_study(st, c)
                    for d in st["files"].values():
                        if d.get("reading", {}).get("record") == ref:
                            original = st["cases"].get((c.get("parent") or {}).get("id"))
                            if original and original["reg"]["id"] == d["id"]:
                                d["reading"].update(
                                    record=original["id"],
                                    obligations=sum(len(g["items"]) for g in original["coverage"]),
                                )
                            else:
                                d.pop("reading", None)
                                d.pop("readout", None)
                elif what in ("doc", "file"):
                    d = st["files"].get(ref)
                    check(d and (what != "doc" or d["module"] == "internal"), "资料不存在。")
                    plan = file_removal(st, ref)
                    if plan["blockers"]:
                        raise UserError(plan["blockers"][0]["message"], 409)
                    check(reading == plan["reading"], "请重新打开资料，确认同时移除当前版本的解读。", 409)
                    if reading:
                        _detach_study(st, st["cases"][reading["record"]])
                    for rule in st.get("watch", []):
                        if ref in rule.get("seen", []):
                            rule["seen"].remove(ref)
                            st["watchRev"] = st.get("watchRev", 0) + 1
                    st.get("policyProfiles", {}).pop(ref, None)
                    del st["files"][ref]
                    if d.get("project"):
                        p = st["projects"][d["project"]]
                        if d.get("linkedTask") and d["module"] == "tasks":
                            from .remediation import task_by_id, update_evidence
                            t = task_by_id(st, p["id"], d["linkedTask"])
                            if t and ref in t.get("proofIds", []):
                                update_evidence(st, p, t, [i for i in t["proofIds"] if i != ref])
                        p.update(rev=p["rev"] + 1, updated=now())
                else:
                    raise UserError("类型不存在。")
            if what != "case":
                self._blob(ref).unlink(missing_ok=True)
