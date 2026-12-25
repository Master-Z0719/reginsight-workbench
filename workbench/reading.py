"""从外规清单提交的解读由工作区服务负责。浏览器只收状态，不持有执行权。"""

from __future__ import annotations

import re
from collections import deque
from datetime import date
from pathlib import Path
from threading import Event, Thread

from .assurance import INSTRUCTION, assess
from .documents import parse
from . import auto_audit, thematic
from .extract import group
from .continuation import collect, recover_anchors, rejected
from .inference import SYSTEM, RecoverableReply, organized, parse_extracted
from .profile_fields import optional, profile_fields
from .source import DATE, classify_text, outline
from .util import UserError, check, clean, compact, now, source_quote, uid

ACTIVE = {"queued", "running", "stopping"}
RESUMABLE = {"partial", "failed", "cancelled", "interrupted"}
PROFILE = (
    SYSTEM
    + """
这是外规导入时的首轮速读。只输出 JSON。读取提供的段落，可能是抽样，勿声称覆盖全文。
只返回一个扁平 JSON 对象。所有字段均为纯文本字符串，不能返回数组、子对象或 null。
先提取直接受监管的各类主体，再概括业务和范围。各字段独立作答，无法核对的字段填空字符串，其他字段仍须填写。
role 不超过100字，只列正文使用的主体统称，多个主体用顿号分隔。若原文写“本办法所称某类主体，是指……”，
只写“某类主体”，不要照抄定义中的机构清单、资格和例外。不要将发布机关或接收材料的机关误作责任人。保留其他独立责任方。
topic 是简洁的业务主题，不超过100字。scope 说明涉及的业务、适用条件和例外，不超过240字，不确定不补造。
summary 用一两句通俗中文说明谁办理什么、需满足什么要求，建议120字内，最多600字。department 是建议牵头部门，最多100字。
从正文提取本文件原名、原发文机构、原文号和版本，不抄引用文件。日期用 YYYY-MM-DD。date 只填明确的发布日期，
落款日期、会议审议通过日期不能直接当作发布日期。effective 只填有明确依据的具体施行日。“自发布之日起施行”且发布日期不明时留空。不要断言是否现行。
只提取文件信息及简明摘要，具体监管重点由后续全文归纳。不要单列条款或分析建议。
{"title":"","issuer":"","number":"","date":"","effective":"","edition":"","role":"","scope":"","topic":"","department":"","summary":""}
"""
)


def initial_input(doc, parts):
    # 速读只传有限正文，随后逐条任务遍历完整段落表。保留出处以核对每条引文。
    chosen, size = {}, 0
    for pos in (
        [0, 1, 2, -1, -2, 3, 4]
        + [int(i * len(parts) / 19) for i in range(1, 19)]
        + list(range(min(60, len(parts))))
    ):
        if not -len(parts) <= pos < len(parts):
            continue
        p = parts[pos]
        if p["sid"] in chosen or size >= 6500:
            continue
        text = p["text"][: min(940, 6600 - size)]
        size += len(text)
        chosen[p["sid"]] = dict(sid=p["sid"], path=p["path"], text=text)
    return dict(
        instruction=PROFILE,
        fast=True,
        input=dict(total=len(parts), excerpts=[chosen[p["sid"]] for p in parts if p["sid"] in chosen]),
    )


def profile_for(d, parts, answer, request):
    check(isinstance(answer, dict), "模型未返回可用的文件概览。")
    meta, answer, usable = profile_fields(d, parts, answer)
    doc = compact(d["text"])
    for k in ("title", "issuer", "number", "edition"):
        if compact(meta[k]).strip("《》") not in doc:
            meta[k] = ""
    dates, adopted, published, commencement = set(), set(), set(), set()
    for m in DATE.finditer(doc):
        try:
            value = date(*map(int, m.groups())).isoformat()
        except ValueError:
            continue
        dates.add(value)
        tail = doc[m.end():m.end()+60]
        if re.match(r"^[^，。；）\d]{0,50}(?:审议通过|会议通过)", tail) or re.match(
                r"^[^，。；）]{0,50}会议审议通过", tail):
            adopted.add(value)
        if re.match(r"^(?:正式|予以)?(?:公布|发布)", tail):
            published.add(value)
        if (re.search(r"本(?:办法|条例|规定|指引|规则)自$", doc[:m.start()])
                and re.match(r"^起(?:施行|实施|生效)", tail)):
            commencement.add(value)
    for k in ("date", "effective"):
        v = optional(answer.get(k), 10)
        meta[k] = v if v in dates else ""
    if meta["date"] in adopted - published:
        meta["date"] = ""
    if len(commencement) == 1 and not meta["effective"]:
        meta["effective"] = next(iter(commencement))
    # 原件上的单列落款日不等于发布日期。保留文档库已登记的日期及其待核状态。
    signed = (d.get("packInfo") or {}).get("signed")
    if signed and not d.get("date") and meta["date"] == signed:
        meta["date"] = ""
    if (signed and not d.get("effective") and meta["effective"] == signed
            and re.search(r"自(?:发布|公布)之日起施行", doc)):
        meta["effective"] = ""
    year = re.search(r"((?:19|20)\d{2})", meta["number"] or d.get("number", ""))
    if year and meta["date"] and year[1] != meta["date"][:4]:
        meta["date"] = ""
    sent = {p["sid"]: p for p in request["input"]["excerpts"]}
    by_id = {p["sid"]: p for p in parts}
    highlights = []
    for row in (answer.get("highlights") if isinstance(answer.get("highlights"), list) else [])[:3]:
        try:
            check(
                isinstance(row, dict) and isinstance(row.get("sid"), str) and row["sid"] in sent,
                "速读段落不正确。",
            )
            p = by_id[row["sid"]]
            check(source_quote(sent[row["sid"]]["text"], row.get("quote")), "速读引文无法核对。")
            x = parse_extracted(p, dict(scope="适用", reason="重点速读", items=[row]))["items"][0]
            if not all(x.get(k) for k in ("subject", "intent", "inspection", "operation")):
                continue
            x.update(
                sid=p["sid"],
                loc=p["loc"],
                path=p["path"],
                id=f"Q{len(highlights) + 1:02}",
                title=optional(row.get("title"), 80) or x["task"][:40],
            )
            highlights.append(x)
        except (UserError, TypeError, ValueError, IndexError):
            continue
    # 单个概览字段无效并不影响后续逐段核对。整份回复均不可用时才停止，避免继续空耗调用。
    check(usable or highlights, "模型未返回可用的概览字段或有效引文，尚未开始逐段解读。请检查模型输出格式后重试。")
    meta.update(highlights=highlights, sample=len(sent))
    return meta


def legacy_preview(st, ref):
    """只读兼容旧版有逐字引证的五维速读问答，绝不据此创建全文分析或完成通知。"""
    for a in reversed(st["chats"]):
        if not (
            a.get("module") == "external"
            and a.get("mode") == "ai"
            and a.get("ids") == [ref]
            and a.get("question", "").startswith("外规五维速读｜")
        ):
            continue
        about, rows = {}, []
        for line in a["answer"].splitlines():
            fields = [optional(v, 1200) for v in line.split("|")]
            if fields[0] == "概览" and len(fields) == 12:
                about = dict(
                    zip(
                        (
                            "title",
                            "issuer",
                            "number",
                            "edition",
                            "date",
                            "effective",
                            "role",
                            "topic",
                            "scope",
                            "department",
                            "summary",
                        ),
                        fields[1:],
                    )
                )
            if fields[0] != "要点" or len(fields) != 13:
                continue
            cite = next(
                (c for c in a["citations"] if c["ref"] == ref and c["eid"] == fields[1].strip("[]")),
                None,
            )
            if not cite or not source_quote(cite["text"], cite.get("quote")):
                continue
            row = dict(
                zip(
                    (
                        "title",
                        "action",
                        "intent",
                        "task",
                        "subject",
                        "operation",
                        "inspection",
                        "risk",
                        "priority",
                        "deadline",
                        "condition",
                    ),
                    fields[2:],
                )
            )
            rows.append(
                dict(
                    row,
                    id=f"Q{len(rows) + 1:02}",
                    quote=cite["quote"],
                    loc=cite["loc"],
                    excerpt=cite["text"],
                    sid=cite["eid"],
                )
            )
        if about and rows:
            return dict(about, highlights=rows, model=a["model"], legacy=True)
    return {}


def prepare_document(payload):
    d, raw = parse(payload)
    title = Path(d["filename"]).stem
    if not payload.get("file"):
        title = d["text"].splitlines()[0][:60] or "粘贴的外规"
    d.update(
        id=uid("D"),
        module="external",
        title=title[:160],
        version="导入-" + d["digest"][:10],
        status="待核实",
        created=now(),
        effective="",
        until="",
        sample=False,
        autoImported=True,
    )
    return d, raw


def analyze_batch(provider, batch, stop):
    if stop.is_set():
        return []
    response = provider.chat(batch)
    entries = batch["input"]["rows"]
    rows = organized(response, {r["sid"] for r in entries}, "sid")
    results = []
    for original in entries:
        rid = original["sid"]
        try:
            result = parse_extracted(original, rows.get(rid))
            if batch.get("evidenceOnly"):
                results.append(result)
                continue
            for item in result["items"]:
                missing = [name for k, name in (("intent", "监管意图"), ("operation", "操作建议"),
                                              ("inspection", "检查建议")) if not item.get(k)]
                if missing:
                    result.setdefault("errors", []).append(
                        dict(
                            kind="解读不完整",
                            level="核对",
                            rid=item["id"],
                            message="、".join(missing) + "待补充，已保留原文和经核对的动作。",
                            evidence=item["quote"],
                        )
                    )
        except (UserError, TypeError, ValueError) as exc:
            message = exc.message if isinstance(exc, UserError) else "模型返回字段类型不正确。"
            result = group(rid, "失败", message, [], "AI 校验未通过")
            invalid = rows.get(rid)
            if isinstance(invalid, dict) and (invalid.get("items") or invalid.get("scope") == "适用"):
                result["invalidEvidence"] = True
        results.append(result)
    return results


class ReadingEngine(thematic.ThemeJobs):
    def init_reading(self):
        self.theme_flags = {}
        self.read_queue = deque()
        self.read_flags = {}
        self.read_worker = False
        # 旧版本在状态消息中保留了已弃用的归类提示，升级后保留实际原因。
        old_hint = "已按本地规则归类，可单独重试归纳。"
        if any(d.get("reading", {}).get("state") in ACTIVE or
               old_hint in d.get("reading", {}).get("message", "") or
               d.get("reading", {}).get("autoAudit", {}).get("state") == "running" or
               d.get("reading", {}).get("themeJob", {}).get("state") == "running"
               for d in self.store.state["files"].values()):
            with self.store.mutate() as st:
                for d in st["files"].values():
                    r = d.get("reading", {})
                    for status in (r, r.get("themeJob", {})):
                        if old_hint in status.get("message", ""):
                            status["message"] = status["message"].replace(old_hint, "可继续 AI 归纳。")
                    if r.get("themeJob", {}).get("state") == "running":
                        r["message"] = "AI 归纳曾中断，已保留通过校验的条款，可继续归纳。"
                        r["themeJob"].update(state="failed", message=r["message"])
                    if r.get("autoAudit", {}).get("state") == "running":
                        r["autoAudit"].update(state="failed", message="AI 核对中断，已保留原解读。")
                    if r.get("state") in ACTIVE:
                        r.update(
                            state="interrupted",
                            message="服务已重启。重新配置模型后可继续解读。",
                            unread=True,
                            updated=now(),
                        )

    def busy(self):
        return bool(self.theme_flags or self.read_flags) or super().busy()

    def start_auto_audit(self, b):
        ref = clean(b.get("id"), "外规编号", 48)
        with self.lock, self.store.lock:
            check(b.get("consent") is True, "请确认使用模型核对该份文件。", 403)
            provider = self.provider
            check(provider and provider.eid == b.get("generation"), "模型配置已变化。", 409)
            check(not getattr(self, "shutting_down", False) and not self.busy(),
                  "有任务正在处理，请稍后再试。", 409)
            doc = self.store.state["files"].get(ref, {})
            r = doc.get("reading", {})
            check(doc.get("module") == "external" and r.get("state") == "done"
                  and r.get("record") and r["record"] == b.get("record"), "解读已变化。", 409)
            case = self.store.case(r["record"])
            check(case["rev"] == b.get("rev") and case["reg"].get("id") == ref
                  and not case.get("externalSnapshot"), "解读版本已变化，请刷新。", 409)
            job = uid("A")
            with self.store.mutate() as st:
                st["files"][ref]["reading"]["autoAudit"] = dict(
                    id=job, state="running", message="AI 正在核对解读与原文")
            flag = self.theme_flags[ref] = Event()
            Thread(target=self._audit_saved, args=(ref, case, provider, flag, job),
                   name="reginsight-audit", daemon=True).start()
            return dict(job=job)

    def _audit_progress(self, ref, job, info):
        with self.store.mutate() as st:
            r = st["files"][ref]["reading"]
            r.update(autoAudit=dict(info, id=job), updated=now())
            if r["state"] == "running":
                r["message"] = info["message"]

    def _audit_saved(self, ref, case, provider, flag, job):
        try:
            before = thematic.fingerprint(case)
            result = auto_audit.run(case, provider, flag,
                                    lambda info: self._audit_progress(ref, job, info))
            themes = None
            with self.store.lock:
                original = self.store.state["files"][ref]
                need_catalog = (case.get("catalogOnly") and any(g["items"] for g in case["coverage"])
                                and not thematic.current(original, case))
            if not flag.is_set() and (before != thematic.fingerprint(case) or need_catalog):
                def report(message):
                    self._audit_progress(ref, job, dict(result, state="running", message=message))

                try:
                    report("AI 正在更新条款目录")
                    themes = self._synthesize_document(ref, case, provider, flag, report)
                except Exception:
                    # 更新目录失败时保留已有逐项结果及 AI 补入的原文依据。
                    themes = False
            with self.lock:
                check(not flag.is_set(), "核对已停止。")
                self.store.write(case, reading_ref=ref, themes=themes, auto_audit=dict(result, id=job))
        except Exception:
            with self.store.mutate() as st:
                r = st["files"].get(ref, {}).get("reading", {})
                if r.get("autoAudit", {}).get("id") == job:
                    r.update(autoAudit=dict(id=job, state="failed", message="核对未完成，已保留原解读。"),
                             updated=now())
        finally:
            with self.lock:
                self.theme_flags.pop(ref, None)

    def reading_action(self, action, b):
        if action == "reading-status":
            from .pack import stamp

            st = self.store.state
            docs = st["files"].values()
            return {
                "today": date.today().isoformat(),
                "packStamp": stamp(self.pack_path),
                "watchRev": st.get("watchRev", 0),
                "rows": [
                    {
                        "id": d["id"],
                        "title": d["title"],
                        "reading": d.get("reading"),
                        "metaRev": d.get("metaRev", 0),
                        "rev": st["cases"].get((d.get("reading") or {}).get("record"), {}).get("rev", 0),
                    }
                    for d in docs
                    if d["module"] == "external"
                ],
                "configured": bool(self.provider),
                "generation": self.provider.eid if self.provider else "",
            }
        if action == "reading-detail":
            ref = clean(b.get("id"), "资料编号", 48)
            st = self.store.state
            d = st["files"].get(ref)
            check(d and d["module"] == "external", "没有找到该外规。")
            r = d.get("reading", {})
            meta = d.get("readout") or legacy_preview(st, ref)
            log = d.get("checkpoint", {})
            case = st["cases"].get(r.get("record"))
            parts = case["reg"]["parts"] if case else outline(d)
            coverage = case["coverage"] if case else [log[p["sid"]] for p in parts if p["sid"] in log]
            # 首轮阅读尚未落成分析记录时，仅为主题视图提供同版的有序要求。
            # 复核、对照和导出仍须等待正式记录。
            theme_case = case
            if not case and r.get("state") == "running" and r.get("themeTotal") and len(coverage) == len(parts):
                theme_case = dict(reg=dict(title=d["title"], version=d["version"], parts=parts), coverage=coverage)
            from .compare import evidence
            from .registry import review_counts

            # 同一候选段只返回一次。完整内规仅在主动补证时分页查询。
            proofs = {}
            if case and case["internal"]:
                keys = {
                    k for m in case["matches"] for k in [m.get("evidence"), *m.get("choices", [])] if k
                }
                for k, v in evidence(
                    [st["files"][r["id"]] for r in case["internal"]], case["day"]
                ).items():
                    if k in keys:
                        proofs[k] = v

            return dict(
                rev=case["rev"] if case else 0,
                review=review_counts(case),
                themes=thematic.view(d, theme_case),
                proofs=proofs,
                edits=d.get("edits", []),
                timeline=case.get("reviewLog", []) if case else [],
                undoAvailable=bool(
                    case and case.get("undoReview") and case.get("undoRev") == case["rev"]
                ),
                snapshot=(
                    {
                        k: case["reg"].get(k, "")
                        for k in (
                            "date",
                            "title",
                            "version",
                            "status",
                            "number",
                            "effective",
                            "until",
                            "issuer",
                        )
                        if k in case["reg"]
                    }
                    if case
                    else {}
                ),
                profile=meta,
                reading=r,
                parts=parts,
                coverage=coverage,
                record=case["id"] if case else "",
                audit=case.get("audit", {}) if case else {},
                matches=case["matches"] if case else [],
                internal=case["internal"] if case else [],
                warnings=d["warnings"],
            )
        if action == "read-notice":
            with self.store.mutate() as st:
                r = st["files"].get(b.get("id"), {}).get("reading")
                if r and r["job"] == b.get("job"):
                    r["unread"] = False
            return {"ok": True}
        if action == "stop-reading":
            with self.lock:
                ref = b.get("id")
                flag = self.read_flags.get(ref)
                check(flag and b.get("confirm") is True, "任务已经结束或未确认停止。", 409)
                with self.store.mutate() as st:
                    r = st["files"][ref]["reading"]
                    check(r["job"] == b.get("job"), "任务已变化，请刷新后再试。", 409)
                    if r["state"] == "queued":
                        r.update(
                            state="cancelled",
                            message="已取消排队，未发起模型请求。",
                            updated=now(),
                            unread=False,
                        )
                        self.read_flags.pop(ref)
                        self.read_queue = deque(x for x in self.read_queue if x[0] != ref)
                    else:
                        r.update(
                            state="stopping",
                            message="正在停止。已发出的请求可能仍会计费。",
                            updated=now(),
                        )
                    flag.set()
            return {"ok": True}
        return self.enqueue_reading(b)

    def enqueue_reading(self, b):
        check(self.wiki.local, "当前连接的是共享资料源，请从外规中心选择可用的私有工作区。")
        check(b.get("consent") is True, "请先确认使用已配置的模型解读外规。", 403)
        p = self.provider
        check(p and p.eid == b.get("generation"), "请先配置或确认模型。", 409)
        files, ids = b.get("files", []), b.get("ids", [])
        pick = b.get("pack", [])
        check(
            isinstance(files, list)
            and isinstance(ids, list)
            and isinstance(pick, list)
            and sum(map(bool, (files, ids, pick))) == 1
            and 1 <= len(files or ids or pick) <= 12
            and all(isinstance(x, dict) for x in files)
            and all(isinstance(x, str) for x in ids),
            "请选 1 至 12 份外规。",
        )
        from .pack import selected

        original = selected(self.pack_path, pick) if pick else [prepare_document(f) for f in files]
        check(sum(len(raw) for _, raw in original) <= 8 * 1024 * 1024, "本批文件合计不能超过 8 MB。")
        queued, refs = [], list(dict.fromkeys(ids))
        with self.lock, self.store.lock:
            check(not getattr(self, "shutting_down", False), "工作台正在停止，请重启后再导入。", 409)
            check(self.provider is p, "模型设置已更换，请重新确认。", 409)
            st = self.store.state
            identity = "packKey" if pick else "digest"
            known = {
                d[identity]: d["id"]
                for d in st["files"].values()
                if d["module"] == "external" and d.get(identity)
            }
            if pick:
                # 同版已在清单，直接定位。若来源覆写同版，禁止与旧解读混用。
                previous = {
                    (i["sourceId"], i["edition"]): d["packKey"]
                    for d in st["files"].values()
                    if (i := d.get("packInfo"))
                }
                for d, _ in original:
                    info = d["packInfo"]
                    check(
                        previous.get((info["sourceId"], info["edition"]), d["packKey"]) == d["packKey"],
                        "文档库同一版内容已变化，请用新版本标识重新导出。原有解读未改动。",
                        409,
                    )
            fresh = []
            for d, raw in original:
                if d[identity] not in known:
                    known[d[identity]] = d["id"]
                    fresh.append((d, raw))
                if known[d[identity]] not in refs:
                    refs.append(known[d[identity]])
            initiative = clean(b.get("initiative", ""), "项目", 48, True)
            if initiative:
                self.store.initiative(initiative)
            for ref in ids:
                check(st["files"].get(ref, {}).get("module") == "external", "所选外规不存在，请刷新。")
            if fresh:
                self.store.add_batch(fresh)
            with self.store.mutate() as st:
                for ref in refs:
                    d = st["files"][ref]
                    old = d.get("reading", {})
                    # 重复导入默认只定位原记录，避免重复计费。仅明确点击重试时续跑。
                    if ref in self.read_flags or old.get("state") in ACTIVE:
                        continue
                    if old and not (ids and b.get("retry") is True and old.get("state") in RESUMABLE):
                        continue
                    if old and old.get("model") != p.model:
                        d.pop("checkpoint", None)
                        d.pop("readout", None)
                    prev = d.get("checkpoint", {})
                    kept = {k: v for k, v in prev.items() if not rejected(v)}
                    d["checkpoint"] = kept
                    d["reading"] = dict(
                        job=uid("B"),
                        model=p.model,
                        state="queued",
                        synthesis=b.get("synthesis") is True,
                        auditEnabled=b.get("autoAudit", b.get("synthesis")) is True,
                        attempt=min(4, old.get("attempt", 0) + 1),
                        updated=now(),
                        created=now(),
                        day=(old.get("day") if old.get("model") == p.model else None)
                        or date.today().isoformat(),
                        unread=False,
                        message="正在排队",
                        completed=len(kept),
                        count=old.get("count") or len(outline(d)),
                        preview=bool(d.get("readout")),
                        rejected=0,
                        initiative=initiative or old.get("initiative") or d.get("project", ""),
                    )
                    queued.append(ref)
            for ref in queued:
                flag = Event()
                self.read_flags[ref] = flag
                self.read_queue.append((ref, p, flag))
            if self.read_queue and not self.read_worker:
                self.read_worker = True
                Thread(target=self._drain, daemon=True, name="reginsight-reading").start()
        return dict(queued=queued, ids=refs, existing=[i for i in refs if i not in queued])

    def _drain(self):
        while True:
            with self.lock:
                if not self.read_queue:
                    self.read_worker = False
                    return
                ref, provider, flag = self.read_queue.popleft()
            error = ""
            try:
                self._read_one(ref, provider, flag)
            except UserError as exc:
                error = exc.message
            except Exception:  # noqa: BLE001 - 任务边界不回显异常中的模型响应，也不阻塞后续文件。
                error = "处理未完成，原文件已保留。请重试或检查文件格式。"
            finally:
                with self.lock:
                    try:
                        r = self.store.state["files"][ref]["reading"]
                        if r["state"] in ACTIVE:
                            with self.store.mutate() as st:
                                d = st["files"][ref]
                                r = d["reading"]
                                if r.get("autoAudit", {}).get("state") == "running":
                                    r["autoAudit"].update(state="failed", message="自动核对已中断。")
                                if flag.is_set():
                                    r.update(
                                        state="cancelled",
                                        message="已停止。已完成的进度已保存，可继续解读。",
                                        unread=False,
                                        updated=now(),
                                    )
                                else:
                                    r.update(
                                        state="failed",
                                        message=error or "解读中断，可继续解读。",
                                        unread=True,
                                        updated=now(),
                                    )
                    except (OSError, UserError):
                        # 存储不可用时不再发出新请求，重启后由 init_reading 统一标记中断。
                        for queued_ref, _, future_stop in self.read_queue:
                            future_stop.set()
                            self.read_flags.pop(queued_ref, None)
                        self.read_queue.clear()
                    finally:
                        self.read_flags.pop(ref, None)

    def _read_one(self, ref, provider, flag):
        if flag.is_set():
            return
        doc = self.store.file(ref)
        parts = outline(doc)
        with self.store.mutate() as st:
            r = st["files"][ref]["reading"]
            if flag.is_set():
                return
            r.update(
                state="running", count=len(parts), message="AI 正在识别文件和重点要求", updated=now()
            )
        profile = doc.get("readout")
        if not profile:
            batch = initial_input(doc, parts)
            if flag.is_set():
                return
            for attempt in range(2):
                if flag.is_set():
                    return
                try:
                    answer = provider.chat(batch)
                except RecoverableReply as exc:
                    if attempt:
                        raise
                    if flag.wait(exc.delay):
                        return
                else:
                    try:
                        profile = profile_for(doc, parts, answer, batch)
                        break
                    except UserError:
                        if attempt and r.get("synthesis"):
                            # 概览的非必填字段不能卡住全文。只用中性占位，继续由模型读取原文。
                            profile = profile_fields(doc, parts, {})[0]
                            profile.update(highlights=[], sample=0, warnings=[],
                                           summary="概览信息不足，以下解读以各条原文为依据。")
                            break
                        if attempt:
                            raise
                with self.store.mutate() as st:
                    st["files"][ref]["reading"].update(
                        message="AI 正在自动补充文件概览", profileRetry=True, updated=now())
                batch = dict(batch, instruction=batch["instruction"] +
                             "\n请先核实 role、topic、scope、summary 四个字段，采用原文统称。"
                             "优先返回概览，highlights 可为空，避免回复过长。")
            profile["model"] = provider.model
        if flag.is_set():
            return
        with self.store.mutate() as st:
            d = st["files"][ref]
            if flag.is_set():
                return
            d["readout"] = profile
            for k in ("issuer", "date", "number", "effective", "topic"):
                if k not in d.get("manualFields", []) and not d.get(k) and profile.get(k):
                    d[k] = profile[k]
            if (
                profile.get("title")
                and d.get("autoImported")
                and "title" not in d.get("manualFields", [])
            ):
                d["title"] = profile["title"]
            if profile.get("topic"):
                d.update(classify_text(d))
            r = d["reading"]
            r.update(preview=True, role=profile["role"], message="AI 正在整理条款依据", updated=now())
        c = self.new(
            dict(
                document_id=ref,
                version_id=doc["version"],
                identity=doc["digest"],
                day=r["day"],
                role=profile["role"],
                scope=profile["scope"],
                businessName=profile["topic"],
                initiative=r["initiative"],
            )
        )
        c.update(automatic=True, mode="ai", model=provider.model, readAttempt=r["attempt"],
                 catalogOnly=bool(r.get("synthesis")))
        kept = doc.get("checkpoint", {})

        def save(changes, **fields):
            if flag.is_set():
                return
            with self.store.mutate() as st:
                pending = st["files"][ref]
                pending["checkpoint"].update(changes)
                pending["reading"].update(updated=now(), **fields)

        logs = collect(c, kept, lambda job: analyze_batch(provider, job, flag), flag, save)
        if flag.is_set():
            return
        check(len(kept) == len(parts), "有原文尚未处理，请继续解读。")
        if c["catalogOnly"] and any(map(rejected, kept.values())):
            recover_anchors(c, kept, provider, flag, save)
            if flag.is_set():
                return
        detail = []
        for sid, g in kept.items():
            if g["status"] == "失败":
                detail.append(sid + " " + g["reason"])
            detail.extend(sid + " " + p["message"] for p in g.get("errors", []))
        c["coverage"] = [kept[p["sid"]] for p in parts]
        rejected_count = sum(rejected(g) for g in c["coverage"])
        has_catalog_evidence = c["catalogOnly"] and any(g["items"] for g in c["coverage"])
        check(rejected_count < len(parts) or has_catalog_evidence,
              "本次模型结果均未通过核对。" + (detail[0] if detail else ""))
        c["trace"] = dict(
            extract=dict(
                model=provider.model,
                batches=sorted(logs, key=lambda z: z["batch"]),
                failed=rejected_count,
                submitted=len(parts),
                validated=len(parts) - rejected_count,
                instruction="条款目录原文依据 2.7" if c.get("catalogOnly") else INSTRUCTION,
                details=detail,
                retry=any(b["batch"] == 0 or b.get("repair") for b in logs),
            )
        )
        if rejected_count and has_catalog_evidence:
            # 拒收的引文不参与归纳。只有通过原文校验的内容可进入目录，未覆盖段仍明确保留。
            for g in c["coverage"]:
                if rejected(g):
                    g["extractionIncomplete"] = True
            save({}, message="AI 正在整合有原文依据的监管重点", incompleteParts=rejected_count)
        elif rejected_count:
            with self.store.mutate() as st:
                r = st["files"][ref]["reading"]
                if not flag.is_set():
                    r.update(
                        state="partial",
                        unread=True,
                        updated=now(),
                        message=f"自动补读后仍有 {rejected_count} 段待核，已保留其余结果。",
                    )
            return
        assess(c)
        result = None
        if r.get("auditEnabled") and not flag.is_set():
            from copy import deepcopy

            candidate = deepcopy(c)
            job = uid("A")
            try:
                result = auto_audit.run(candidate, provider, flag,
                                        lambda info: self._audit_progress(ref, job, info))
                c = candidate
            except Exception:
                # 不能让核对故障覆盖已完成的原文依据。
                result = auto_audit.summary(c, True)
            result["id"] = job
            self._audit_progress(ref, job, result)
        themes = None
        if r.get("synthesis") and any(g["items"] for g in c["coverage"]) and not flag.is_set():
            def report(message):
                with self.store.mutate() as st:
                    st["files"][ref]["reading"].update(message=message, updated=now())

            try:
                report("AI 正在生成条款目录")
                themes = self._synthesize_document(ref, c, provider, flag, report)
            except UserError as exc:
                # 只反馈本机校验说明，不保留模型回复或配置。
                with self.store.mutate() as st:
                    st["files"][ref]["reading"]["themeIssue"] = exc.message
                themes = False
            except Exception:
                # 主题不完整不应抹除已通过校验的原文依据。只补主题时不重跑提炼。
                themes = False
        with self.lock:
            if not flag.is_set():
                self.store.write(c, reading_ref=ref, themes=themes, auto_audit=result)
