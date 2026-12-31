"""界面、文档库和分析引擎之间的边界。AI 计划单次有效，授权后才会执行。"""

from __future__ import annotations

import time
from datetime import date
from threading import RLock, Thread

from . import VERSION
from .assurance import (
    INSTRUCTION,
    assess,
    edit,
    reset_comparison,
    retry_groups,
    source_check,
)
from .business import compose, discover, doc_screen
from .compare import attach, candidates, evidence, local_compare, match, review
from .documents import make_document, parse
from .extract import group, infer, local_coverage
from .inference import (
    DEFAULT_BASE,
    DEFAULT_MODEL,
    Provider,
    compare_plan,
    extract_plan,
    organized,
    parse_extracted,
    parse_match,
)
from .storage import Store
from .util import UserError, check, clean, day, dumps, uid


class Service:
    def __init__(self, wiki, store=None):
        self.wiki = wiki
        self.store = store or Store()
        self.provider = None
        # 上传证明和安排验收需在同一个临界区内完成，后者复用标准作业入口。
        self.lock = RLock()
        self.plans = {}
        self.jobs = {}
        self.offers = {}

    def config(self):
        return (
            self.provider.view()
            if self.provider
            else dict(
                configured=False,
                endpoint=DEFAULT_BASE,
                model=DEFAULT_MODEL,
                json_mode=True,
                key_present=False,
                generation="",
            )
        )

    def get_case(self, b):
        case = assess(self.store.case(b.get("id")))
        check(case["rev"] == b.get("rev"), "分析记录已更新，请刷新后再操作。", 409)
        return case

    def chosen(self, b):
        ids = b.get("ids")
        check(
            isinstance(ids, list)
            and 1 <= len(ids) <= (12 if b.get("package") else 6)
            and all(isinstance(i, str) for i in ids)
            and len(set(ids)) == len(ids),
            "请选取 1 至 12 份不同的内规。" if b.get("package") else "请选取 1 至 6 份不同的内规。",
        )
        return [self.store.doc(i) for i in ids]

    def originals(self, case):
        return [self.store.doc(d["id"]) for d in case["internal"]]

    def new(self, b):
        if b.get("ticket"):
            offer = self.offer(b)
            c = compose(self.wiki, offer, b.get("documents"))
            self.assign_project(c, b)
            return c
        doc = self.wiki.read(
            clean(b.get("document_id"), "文档编号", 140),
            clean(b.get("version_id"), "版本号", 140),
            b.get("identity"),
        )
        source_check(doc, day(b.get("day")))
        c = dict(
            role=clean(b.get("role"), "机构或业务角色", 100),
            scope=clean(b.get("scope", ""), "业务范围", 240, True),
            day=day(b.get("day")),
            reg=doc,
            internal=[],
            coverage=[],
            matches=[],
            mode="local",
            model="",
            cmpmode="",
            cmpmodel="",
            version=VERSION,
        )

        self.assign_project(c, b)
        return c

    def assign_project(self, c, b):
        # 来源类型仅由服务端适配器指定。远程原文作为本次分析快照保存，不要求客户重复上传。
        c["externalSnapshot"] = not self.wiki.local
        ref = clean(b.get("initiative", ""), "项目标识", 48, True)
        if ref:
            self.store.initiative(ref)
            c["initiative"] = ref
        pending = b.get("pendingInternal", [])
        if pending:
            check(
                c.get("project")
                and isinstance(pending, list)
                and len(pending) <= 12
                and all(isinstance(k, str) for k in pending)
                and len(set(pending)) == len(pending),
                "请先核对预选内规。",
            )
            for k in pending:
                self.store.doc(k)
            c["pendingInternal"] = pending
        c["businessName"] = (
            clean(b.get("businessName", ""), "业务名称", 100, True)
            or c.get("project", {}).get("topic")
            or c["scope"][:80]
            or c["reg"]["title"][:80]
        )

    def offer(self, b):
        with self.lock:
            self._clear()
            proposal = self.offers.get(b.get("ticket"))
            check(proposal, "检索结果已过期，请按业务重新检索。", 409)
            return proposal

    def screen(self, case, source, selected=None):
        check(case.get("project"), "请先按业务检索并提炼外规。")
        check(source == "local", "请指定内规来源。")
        ids = [d["id"] for d in self.store.docs()]
        if selected is not None:
            check(set(selected) <= set(ids), "内规来源或选中范围已变化，请重新筛选。")
        rows = []
        for ref in ids:
            row = doc_screen(self.store.doc(ref), case["project"], case["day"])
            row["selected"] = ref in selected if selected is not None else False
            rows.append(row)
        rows.sort(
            key=lambda item: (
                not item["relevant"],
                item["eligible"] != "现行",
                -item["hits"],
                item["title"],
            )
        )
        return dict(source=source, rows=rows, total=len(rows), found=sum(d["relevant"] for d in rows))

    def prepare(self, provider, kind, case, docs, only=None):
        check(provider, "请先在模型设置里配置接口。")
        plan = dict(kind=kind, case=case, docs=docs, expires=time.monotonic() + 600, provider=provider)
        if kind == "extract":
            batch = extract_plan(case, only)
            plan["only"] = only
        else:
            inputs, ev, links = candidates(case, docs)
            batch = compare_plan(case, inputs, ev, links)
            plan.update(inputs=inputs, ev=ev, links=links)
        check(0 < len(batch) <= 120 and len(dumps(batch)) <= 2_000_000, "发送计划过大，请缩小分析范围。")
        pid = uid("plan")
        plan["batches"] = batch
        with self.lock:
            self._clear()
            check(self.provider is provider, "模型配置已变化，请重试。")
            while len(self.plans) >= 6:
                self.plans.pop(next(iter(self.plans)))
            self.plans[pid] = plan
        return dict(
            plan=pid,
            preview=batch,
            retry=bool(only),
            model=provider.model,
            endpoint=provider.endpoint,
            files=[d["title"] for d in docs],
            kind=kind,
            amount=sum(len(b["input"]["rows"]) for b in batch),
        )

    def _clear(self):
        for d in (self.plans, self.jobs, self.offers):
            for k in list(d):
                if d[k].get("expires", float("inf")) < time.monotonic():
                    d.pop(k)

    def busy(self):
        return any(j["state"] == "running" for j in self.jobs.values())

    def start(self, b):
        check(b.get("consent") is True, "请先查看即将发出的资料并确认。", 403)
        with self.lock:
            self._clear()
            check(
                not any(j["state"] == "running" for j in self.jobs.values()),
                "已有模型任务正在执行，请稍后再试。",
                409,
            )
            plan = self.plans.pop(b.get("plan"), None)
            check(
                plan and self.provider and plan["provider"] is self.provider,
                "确认已过期或模型设置已变化，请重新生成预览。",
                409,
            )
            if plan["kind"] == "compare" or plan.get("only"):
                self.get_case(plan["case"])
            key = uid("J")
            job = dict(
                job=key,
                state="running",
                count=len(plan["batches"]),
                completed=0,
                errors=0,
                cancel=False,
                kind=plan["kind"],
                message="正在读取模型结果。",
            )
            self.jobs[key] = job
            Thread(target=self._execute, args=(job, plan), daemon=True).start()
            return dict(job)

    def _execute(self, job, plan):
        if plan["kind"] == "ask":
            return self.do_ask(job, plan)
        try:
            c = plan["case"]
            result = []
            errors = []
            log = []
            failures = 0
            extract = plan["kind"] == "extract"
            lookup = {} if extract else {r["id"]: r for r in plan["inputs"]}
            k = "sid" if extract else "rid"
            for n, batch in enumerate(plan["batches"], 1):
                if job["cancel"]:
                    raise UserError("任务已取消。")
                entries = batch["input"]["rows"]
                try:
                    response = plan["provider"].chat(batch)
                except UserError as e:
                    raise UserError(f"第 {n} 批调用失败。" + e.message + " 原有记录已保留。") from e
                rows = organized(response, {r[k] for r in entries}, k)
                valid = 0
                missed = []
                for original in entries:
                    rid = original[k]
                    try:
                        if extract:
                            r = parse_extracted(original, rows.get(rid))
                        else:
                            r = parse_match(lookup[rid], rows.get(rid), plan["links"][rid], plan["ev"])
                        valid += 1
                        if extract and r.get("errors"):
                            missed.append(rid)
                            errors.extend(rid + " " + e["message"] for e in r["errors"])
                    except UserError as e:
                        errors.append(rid + " " + e.message)
                        missed.append(rid)
                        if extract:
                            r = group(rid, "失败", e.message, [], "AI 校验未通过")
                        else:
                            r = match(
                                lookup[rid],
                                "待复核",
                                "",
                                e.message,
                                "请人工核对引用或重新对标。",
                                plan["links"][rid],
                                "AI 校验未通过",
                            )
                    result.append(r)
                log.append(
                    dict(
                        batch=n,
                        ids=[e[k] for e in entries],
                        rejected=missed,
                        evidence=sum(len(e.get("evidence", [])) for e in entries),
                    )
                )
                failures = 0 if valid else failures + 1
                if failures >= 2:
                    raise UserError("连续两批未通过格式或引文校验，已暂停后续请求。" + errors[0])
                with self.lock:
                    job.update(completed=n, errors=len(errors))
            check(
                any(g["status"] != "失败" and g["method"] != "AI 校验未通过" for g in result),
                "本次返回均未通过格式或引用校验。" + (errors[0] if errors else ""),
            )
            trace = dict(
                model=plan["provider"].model,
                batches=log,
                failed=sum(len(b["rejected"]) for b in log),
                submitted=sum(len(z["ids"]) for z in log),
                validated=len(result) - sum(len(b["rejected"]) for b in log),
                instruction=INSTRUCTION if extract else "内规对标 1.0",
                details=errors,
                retry=bool(plan.get("only")),
            )
            if extract:
                if plan.get("only"):
                    self.get_case(c)
                    retry_groups(c, result, plan["provider"].model)
                    c.setdefault("retries", []).append(trace)
                    fork = True
                else:
                    c.update(coverage=result, mode="ai", model=plan["provider"].model)
                    c.setdefault("trace", {})["extract"] = trace
                    assess(c)
                    fork = False
            else:
                c.setdefault("trace", {})["compare"] = trace
                fork = bool(c["matches"])
                self.get_case(c)
                attach(c, plan["docs"], result, "ai", plan["provider"].model)
            with self.lock:
                if job["cancel"]:
                    raise UserError("任务已取消。")
                stored = self.store.write(c, fork=fork)
                job.update(
                    state="done",
                    id=stored["id"],
                    message="分析已保存。",
                    expires=time.monotonic() + 1800,
                )
        except Exception as e:
            with self.lock:
                msg = (
                    e.message
                    if isinstance(e, UserError)
                    else "任务失败，未替换原有结果。请检查配置后重试。"
                )
                job.update(
                    state="failed",
                    message="任务已取消。之前已发出的批次无法撤回。" if job["cancel"] else msg,
                    expires=time.monotonic() + 1800,
                )

    def route(self, action, b):
        check(isinstance(b, dict), "参数格式不正确。")
        if action == "start":
            with self.lock:
                self._clear()
            return dict(
                today=date.today().isoformat(),
                version=VERSION,
                practice=False,
                source=self.wiki.label,
                local=False,
                home=self.wiki.base,
                model=self.config(),
                docs=self.store.docs(),
                history=self.store.history(),
                directory=str(self.store.folder),
                active=next(
                    (dict(j) for j in list(self.jobs.values()) if j["state"] == "running"), None
                ),
            )
        if action == "discover":
            offer = discover(self.wiki, b)
            ticket = uid("Q")
            with self.lock:
                self._clear()
                while len(self.offers) >= 8:
                    self.offers.pop(next(iter(self.offers)))
                self.offers[ticket] = dict(offer, expires=time.monotonic() + 1800)
            return dict(offer, ticket=ticket)
        if action == "screen":
            return self.screen(self.get_case(b), b.get("source", "local"))
        if action == "add-batch":
            rows = b.get("files")
            check(
                b.get("confirm") is True
                and isinstance(rows, list)
                and 1 <= len(rows) <= 12
                and all(isinstance(d, dict) for d in rows),
                "请先核对本批文件及版本，再确认保存。",
            )
            return self.store.add_batch([make_document(d) for d in rows])
        if action == "catalog":
            return self.wiki.catalog(
                clean(b.get("q", ""), "搜索内容", 110, True), b.get("page", 1), b.get("year", "")
            )
        if action == "reg":
            return self.wiki.read(
                clean(b.get("document_id"), "文档编号", 140),
                clean(b.get("version_id"), "版本", 140),
                b.get("identity"),
            )
        if action == "retry":
            c = self.get_case(b)
            ids = b.get("sids", [])
            check(
                isinstance(ids, list)
                and all(isinstance(s, str) for s in ids)
                and ids
                and len(ids) == len(set(ids))
                and set(ids) <= {p["sid"] for p in c["reg"]["parts"]},
                "请选择要重提的原文段落。",
            )
            check(b.get("mode") in ("ai", "local"), "请确认重提方式。")
            if b["mode"] == "ai":
                provider = self.provider
                check(provider and provider.eid == b.get("generation"), "请先确认模型配置。")
                return self.prepare(provider, "extract", c, [], set(ids))
            reg = c["reg"]
            rows = [infer(p, c["role"], reg) for p in reg["parts"] if p["sid"] in ids]
            return self.store.write(retry_groups(c, rows, "本地重提"), True)
        if action == "parse":
            return parse(b)[0]
        if action == "add":
            check(b.get("confirm") is True, "请核对解析后的内规。")
            return self.store.add(*make_document(b))
        if action == "doc":
            doc = self.store.doc(b.get("id"))
            return {k: v for k, v in doc.items() if k != "digest"}
        if action == "delete":
            check(b.get("confirm") is True, "请确认移除。")
            with self.lock:
                check(not self.busy(), "分析期间请先保留资料。")
                self.store.remove(b.get("type"), b.get("id"), b.get("rev"), reading=b.get("reading"))
                self.plans.clear()
            return {"ok": True}
        if action == "case":
            return assess(self.store.case(b.get("id")))
        if action == "evidence":
            c = self.get_case(b)
            return evidence(self.originals(c), c["day"])
        if action == "clone":
            c = self.get_case(b)
            reset_comparison(c, "复制提炼草稿")
            return self.store.write(c, True)
        if action == "scope":
            return self.store.write(edit(self.get_case(b), b))
        if action == "review":
            case = self.get_case(b)
            return self.store.write(review(case, self.originals(case), b))
        if action in ("extract", "compare"):
            c = self.new(b) if action == "extract" else self.get_case(b)
            docs = [] if action == "extract" else self.chosen(dict(b, package=bool(c.get("project"))))
            if action == "compare":
                c.pop("pendingInternal", None)
                c["comparison"] = b.get("selection", "trial")
                if c.get("project"):
                    source = b.get("source", "local")
                    screening = self.screen(c, source, b["ids"])
                    # 只保留统计和已选文件的依据，未选文件不作为本次报告的证据。
                    c["screening"] = dict(
                        source=source,
                        found=screening["found"],
                        total=screening["total"],
                        chosen=[
                            {k: d[k] for k in ("id", "title", "hits", "reason", "eligible", "relevant")}
                            for d in screening["rows"]
                            if d["selected"]
                        ],
                    )
                    if c["comparison"] == "focus":
                        check(c["audit"]["focused"] > 0, "业务关键词未命中候选动作，请回到提炼页核实。")
                check(
                    c["comparison"]
                    in (("trial", "confirmed", "focus") if c.get("project") else ("trial", "confirmed")),
                    "请指定本次对标使用哪些外规要求。",
                )
                if c["comparison"] == "confirmed":
                    check(c["audit"]["approved"] > 0, "尚无已确认的适用要求，请先在提炼结果复核。")
            check(b.get("mode") in ("ai", "local"), "请选择分析方式。")
            if b["mode"] == "ai":
                provider = self.provider
                if "generation" in b:
                    check(
                        provider and b["generation"] == provider.eid,
                        "模型已变化，请重新确认模型设置。",
                        409,
                    )
                return self.prepare(provider, action, c, docs)
            if action == "extract":
                c["coverage"] = local_coverage(c["reg"], c["role"])
                return self.store.write(assess(c))
            fork = bool(c["matches"])
            c.get("trace", {}).pop("compare", None)
            return self.store.write(attach(c, docs, local_compare(c, docs), "local"), fork)
        if action in ("model", "clear-model"):
            p = Provider.load(b) if action == "model" else None
            with self.lock:
                check(not self.busy(), "分析期间不能更换模型。")
                self.provider = p
                self.plans.clear()
                return self.config()
        if action == "ping":
            p = self.provider
            check(
                p and p.eid == b.get("generation") and b.get("consent") is True,
                "请确认当前模型和本次测试。",
            )
            p.ping()
            return {"ok": True}
        if action == "discard":
            with self.lock:
                self.plans.pop(b.get("plan"), None)
            return {"ok": True}
        if action == "run":
            return self.start(b)
        if action in ("progress", "cancel"):
            with self.lock:
                job = self.jobs.get(b.get("job"))
                check(job, "任务不存在或已过期，请到分析记录中查看。", 404)
                if action == "cancel":
                    job["cancel"] = True
                return dict(job)
        raise UserError("未找到对应功能。", 404)
