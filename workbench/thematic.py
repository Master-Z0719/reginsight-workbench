"""外规主题是原子要求之上的可重建视图。主题变化绝不改变原文、复核或内规对照。"""
from __future__ import annotations

from hashlib import sha256
from html import escape
from threading import Event, Thread

from .util import UserError, check, clean, dumps, now, uid
from .dimensions import blocks, complete, enrich
from .brief import LAYOUT, document_sections


def fingerprint(case):
    # 复核只改备注、内规或确认状态时，仍可复用。修改动作、条件、出处则必须刷新。
    fields = ("id", "quote", "task", "subject", "target", "condition", "deadline")
    value = [case["reg"].get("title"), case["reg"].get("version")]
    value.extend((p["sid"], p.get("path"), p.get("text")) for p in case["reg"]["parts"])
    value.extend((g["sid"], [t.get(k) or "" for k in fields])
                 for g in case["coverage"] for t in g["items"])
    return sha256(dumps(value).encode("utf8")).hexdigest()


def catalog_groups(groups, previous=()):
    """一份外规的一个监管重点对应一个编号，原文段号和模型临时编号仅用于定位。"""
    old = {frozenset(g["ids"]): g.get("code") or f"R-{i:03d}"
           for i, g in enumerate(previous, 1)}
    taken = set(old.values())
    n = 1
    numbered = []
    for group in groups:
        code = old.get(frozenset(group["ids"]))
        if not code:
            while f"R-{n:03d}" in taken:
                n += 1
            code = f"R-{n:03d}"
            taken.add(code)
        numbered.append(dict(group, code=code))
    return numbered


def build_analysis(case, groups, model, previous=()):
    expected = [t["id"] for g in case["coverage"] for t in g["items"]]
    seen = []
    titles = set()
    for group in groups:
        check(isinstance(group, dict) and isinstance(group.get("ids"), list) and group["ids"],
              "主题没有对应要求。")
        if "detail" in group:
            check(complete(group["detail"]), "主题的五维字段不完整或操作步骤重复。")
        seen.extend(group["ids"])
        name = clean(group.get("title"), "主题标题", 80)
        key = "".join(name.split())
        check(key not in titles, "存在重复的主题标题。")
        titles.add(key)
        check(group.get("level") in ("高", "中", "低", "待评估"), "风险级别无效。")
        check(isinstance(group.get("tags"), list) and 1 <= len(group["tags"]) <= 8, "主题标签缺失。")
        for tag in group["tags"]:
            clean(tag, "主题标签", 40)
        for k in ("intent", "requirement", "subject", "operation", "inspection", "risk"):
            clean(group.get(k), "主题解读", 1800)
    check(len(seen) == len(set(seen)) == len(expected) and set(seen) == set(expected),
          "归纳结果有重复或遗漏，已保留原解读。")
    return dict(source="ai", model=model, at=now(), signature=fingerprint(case),
                groups=catalog_groups(groups, previous),
                layout=LAYOUT)


def current(doc, case):
    saved = doc.get("themeAnalysis")
    if saved and case and saved.get("source") == "ai" and saved.get("signature") == fingerprint(case):
        return saved
    return None


def _partial_view(doc, case):
    """只显示本版原文对应、已完成校验的 AI 主题。按模型目录顺序还原临时编号。"""
    draft = doc.get("themeDraft") or {}
    data = dict(source="ai", model="", groups=[], partial=True, total=0, pending=0,
                stale=bool(doc.get("themeAnalysis")))
    if not draft or draft.get("signature") != fingerprint(case):
        data["stale"] |= bool(draft)
        return data
    plan, valid = draft.get("plan"), draft.get("valid")
    if not isinstance(plan, dict) or not plan or not draft.get("model") or not isinstance(valid, dict):
        return data
    # _records 按原文顺序编号。整张目录须一一覆盖当前要求后才能解析单组。
    ids = [t["id"] for g in case["coverage"] for t in g["items"]]
    origins = {str(i): rid for i, rid in enumerate(ids, 1)}
    if not all(isinstance(group, list) and group for group in plan.values()):
        return data
    aliases = [a for group in plan.values() for a in group]
    if len(aliases) != len(ids) or not all(isinstance(a, str) for a in aliases) or set(aliases) != set(origins):
        return data
    rows = []
    for i, (title, members) in enumerate(plan.items(), 1):
        analysis = valid.get(f"T{i}")
        if isinstance(analysis, dict) and complete(analysis.get("detail")):
            rows.append(dict(analysis, title=title, ids=[origins[a] for a in members], code=f"R-{i:03d}"))
    return dict(data, model=draft["model"], groups=rows, total=len(plan), pending=len(plan) - len(rows),
                layout=draft.get("layout"), stale=False)


def available(doc, case):
    if not case or not any(g["items"] for g in case["coverage"]):
        return None
    saved = current(doc, case)
    if saved:
        # 旧记录在读取时补目录编号，原文件、已保存结果和 AI 调用均不受影响。
        groups = [dict(g, code=g.get("code") or f"R-{i:03d}") for i, g in enumerate(saved["groups"], 1)]
        return dict(saved, groups=groups, partial=False, total=len(groups), pending=0, stale=False)
    return _partial_view(doc, case)


def view(doc, case):
    from .synthesis import estimate
    saved = available(doc, case)
    if saved is None:
        return None
    data = {**enrich(saved, case), "estimate": estimate(case),
            "compact": saved.get("layout") in (LAYOUT, "priorities-v2", "priorities-v1", "chapters-v1"), "chapters": []}
    if not data["partial"] and doc.get("themeDraft"):
        newer = _partial_view(doc, case)
        if newer.get("layout") == LAYOUT and newer["total"]:
            data["reworking"] = dict(total=newer["total"], pending=newer["pending"],
                                     completed=len(newer["groups"]), model=newer["model"])
    if data["compact"]:
        chapters, chapter_of = document_sections(case)
        for group in data["groups"]:
            group["chapter"] = chapter_of[group["ids"][0]]
        if data["partial"]:
            ids = [t["id"] for g in case["coverage"] for t in g["items"]]
            first_ids = [ids[int(members[0]) - 1] for members in doc["themeDraft"]["plan"].values()]
        else:
            first_ids = [g["ids"][0] for g in data["groups"]]
        for chapter in chapters:
            chapter["total"] = sum(chapter_of[rid] == chapter["title"] for rid in first_ids)
        data["chapters"] = chapters
    return data


def exported(doc, case, *, comparisons=None, matrix=None):
    from .portable import line
    from .portfolio import TEXT_LABELS, _display_state, review_view
    data = view(doc, case)
    if not data or not data["groups"]:
        return ""
    origin = "AI 归纳 · " + data["model"]
    if data["partial"]:
        origin += f' · 已生成 {len(data["groups"])} / {data["total"]} 条，目录尚未完整'
    parts = {p["sid"]: (n, p["path"]) for n, p in enumerate(case["reg"]["parts"], 1)}
    index = {t["id"]: parts[g["sid"]] for g in case["coverage"] for t in g["items"]}
    rows = data["groups"]
    labels = [escape((g.get("code") or f"R-{n:03d}") + "　" + g["title"]) for n, g in enumerate(rows, 1)]
    out = [f'<h2 id="catalog">条款目录 · {len(rows)} 条</h2><small>{escape(origin)}。条款固有风险为未落实要求时的潜在影响，供参考。完整条件与时限以原文为准。</small>',
           '<nav class="catalog jump" aria-label="条款目录">']
    chapter = None
    for i, g in enumerate(rows):
        if g.get("chapter") and g["chapter"] != chapter:
            chapter = g["chapter"]
            out.append(f'<h3>{escape(chapter)}</h3>')
        out.append(f'<a href="#theme-{i}">{labels[i]}</a>')
    out.append("</nav>")
    for i, g in enumerate(rows):
        paths = dict.fromkeys(index[k] for k in g["ids"])
        for standard in g.get("standards", []):
            paths[parts[standard["sid"]]] = None
        links = "　".join(f'<a href="#part-{n}">{escape(label)}</a>' for n, label in paths)
        level = g["level"] + "风险" if g["level"] != "待评估" else "风险待评估"
        section = f'<small>{escape(g["chapter"])}</small>' if g.get("chapter") else ""
        out.append(f'<section id="theme-{i}"><a class="back" href="#catalog">返回条款目录 ↑</a>{section}<h2>{labels[i]}</h2>'
                   f'<p>{escape(" · ".join(g["tags"]))}　条款固有风险 · {escape(level)}</p>')
        if g.get("takeaway"):
            out.append(f'<blockquote><strong>监管意图　</strong>{escape(g["takeaway"])}</blockquote>')
        refs = "、".join(dict.fromkeys(label.removesuffix(" 分段") for _, label in paths))
        for n, (title, fields) in enumerate(blocks(g, refs), 1):
            out.append(f'<div class="dimension"><h3>{n:02}　{escape(title)}</h3><dl>')
            out.extend(line(label, value) for label, value in fields if value)
            out.append("</dl></div>")
        if matrix:
            related = [r for r in matrix["rows"] if r.get("catalogCode", r.get("code")) == g["code"]]
            for row in related:
                row = review_view(matrix,row)
                text_only = matrix.get("textOnly")
                label = "制度文本对照" if text_only else "制度对照"
                state = _display_state(row,text=text_only)
                status = TEXT_LABELS.get(state,state) if text_only else state
                out.append(f'<details><summary>{label}　' + escape(row["id"] + " · " + status) + '</summary><dl>')
                if text_only:
                    out.append(line("现行制度覆盖", "待补证"))
                    out.append(line("文本差异风险", row.get("textLevel") or "待评估"))
                elif row.get("level") in ("高", "中", "低"):
                    out.append(line("差异风险", row["level"]))
                    if risk := row.get("risk"):
                        out.append(line("处罚依据", risk["state"] + " · " + risk["trendReason"]))
                if row.get("catalogCode"):
                    out.append(line("核对项", row["title"]))
                    out.append(line("外规原文", row["requirement"]))
                if row.get("current"):
                    out.append(line("内规文本" if text_only else "制度现状", row["current"]))
                policies = {p["id"]: p for p in matrix["policies"]}
                for e in row["evidence"]:
                    policy = policies[e["policy"]]
                    out.append(line("内规依据", f'《{policy["title"]}》 {policy["version"]} · {e["loc"]}　{e["quote"]}'))
                for label, key in (("差异说明", "gap"), ("判断依据", "reason"), ("修订建议" if text_only else "整改建议", "advice")):
                    if row.get(key):
                        out.append(line(label, row[key]))
                out.append("</dl></details>")
        elif comparisons:
            matched = [comparisons.get(key, ("未对标", "")) for key in g["ids"]]
            statuses = "、".join(dict.fromkeys(status for status, _ in matched))
            proofs = dict.fromkeys(proof for _, proof in matched if proof)
            if proofs:
                out.append('<details><summary>制度对照　' + escape(statuses) + '</summary><dl>')
                out.extend(line("内规依据", proof) for proof in proofs)
                out.append("</dl></details>")
            else:
                out.append('<p class="meta">制度对照　' + escape(statuses) + '</p>')
        out.append('<div class="jump">对应原文　' + links + "</div></section>")
    return "".join(out)


class ThemeJobs:
    def _synthesize_document(self, ref, case, provider, flag, progress):
        from .synthesis import focus_titles, synthesize
        from .inference import RecoverableReply

        signature = fingerprint(case)
        with self.store.lock:
            original = self.store.state["files"][ref]
            draft = original.get("themeDraft") or {}
            previous = current(original, case)
        if draft.get("signature") != signature or draft.get("model") != provider.model:
            draft = {}
        # 旧版目录只作为已核对的细项归属。新目录和所有五维需重新由模型生成。
        # 旧版 T1 与新版 T1 含义不同，不能沿用旧的五维草稿。
        if draft.get("layout") != LAYOUT:
            if previous and previous["model"] == provider.model and previous.get("layout") != LAYOUT:
                titles = {rid: g["title"] for g in previous["groups"] for rid in g["ids"]}
                ids = [t["id"] for g in case["coverage"] for t in g["items"]]
                draft = dict(assigned={str(i): titles[rid] for i, rid in enumerate(ids, 1)})
            elif draft.get("plan"):
                draft = dict(assigned={a: t for t, aliases in draft["plan"].items() for a in aliases})

        def save(data):
            with self.store.mutate() as st:
                doc = st["files"][ref]
                doc["themeDraft"] = dict(data, signature=signature, model=provider.model, layout=LAYOUT)
                if data.get("plan"):
                    done, total = len(data.get("valid", {})), len(data["plan"])
                    r = doc["reading"]
                    task = r.get("themeJob", {})
                    if task.get("state") == "running":
                        task.update(completed=done, total=total, updated=now())
                    elif r["state"] == "running":
                        r.update(themeCompleted=done, themeTotal=total, updated=now())

        if previous and previous.get("layout") in ("priorities-v1", "chapters-v1") and previous["model"] == provider.model:
            # 已按原章核对过的结果只补提监管意图，沿用全部归属和五维。
            completed = previous["groups"]
        else:
            try:
                completed = synthesize(case, provider, flag, progress, draft=draft, save=save)
            except RecoverableReply as exc:
                # 自动解读只续做未完成的目录或五维，不重读原件，不重发已通过的条款。
                if not case.get("catalogOnly") or flag.is_set():
                    raise
                with self.store.lock:
                    checkpoint = self.store.state["files"][ref].get("themeDraft") or {}
                if (not checkpoint or checkpoint.get("signature") != signature
                        or checkpoint.get("model") != provider.model or checkpoint.get("layout") != LAYOUT):
                    raise
                if flag.wait(getattr(exc, "delay", 0)):
                    raise
                if progress:
                    progress("AI 正在补全剩余条款，已保留生成结果")
                completed = synthesize(case, provider, flag, progress, draft=checkpoint, save=save)
        completed = focus_titles(case, completed, provider, flag, progress)
        return build_analysis(case, completed, provider.model,
                              previous["groups"] if previous and previous.get("layout") == LAYOUT else ())

    def start_themes(self, b):
        ref = clean(b.get("id"), "外规编号", 48)
        with self.lock, self.store.lock:
            check(b.get("consent") is True, "请先确认使用模型归纳。", 403)
            provider = self.provider
            check(provider and provider.eid == b.get("generation"), "模型配置已变化，请重新确认。", 409)
            check(not getattr(self, "shutting_down", False) and not self.busy(),
                  "有任务正在处理，请稍后归纳。", 409)
            doc = self.store.state["files"].get(ref, {})
            r = doc.get("reading", {})
            case = self.store.state["cases"].get(r.get("record"))
            check(doc.get("module") == "external" and r.get("state") == "done" and case
                  and case["id"] == b.get("record") and case["rev"] == b.get("rev")
                  and any(g["items"] for g in case["coverage"]), "解读记录已变化，请刷新。", 409)
            old = r.get("themeJob", {})
            check(old.get("id", "") == b.get("previous", ""), "已有新任务，请刷新。", 409)
            job = dict(id=uid("T"), state="running", message="正在生成条款目录", updated=now())
            with self.store.mutate() as st:
                st["files"][ref]["reading"]["themeJob"] = job
            flag = self.theme_flags[ref] = Event()
            Thread(target=self._generate_themes, args=(ref, case, provider, flag, job["id"]),
                   daemon=True, name="reginsight-themes").start()
            return {"job": job["id"]}

    def stop_themes(self, b):
        ref = clean(b.get("id"), "外规编号", 48)
        with self.lock:
            task = self.store.state["files"].get(ref, {}).get("reading", {}).get("themeJob", {})
            check(ref in self.theme_flags and task.get("id") == b.get("job") and b.get("confirm") is True,
                  "任务已结束或变更。", 409)
            self.theme_flags[ref].set()
        return {"ok": True}

    def _generate_themes(self, ref, case, provider, flag, job_id):
        def update(message):
            with self.store.mutate() as st:
                st["files"][ref]["reading"]["themeJob"].update(message=message, updated=now())

        output, error = None, "归纳中断，原有结果已保留。"
        try:
            output = self._synthesize_document(ref, case, provider, flag, update)
        except UserError as exc:
            error = exc.message
        except Exception:
            # 不记录模型响应、文档或服务凭据。
            pass
        try:
            with self.lock, self.store.mutate() as st:
                doc = st["files"][ref]
                r = doc["reading"]
                task = r["themeJob"]
                if task["id"] != job_id:
                    return
                live = st["cases"].get(r["record"])
                if flag.is_set():
                    task.update(state="cancelled", message="已停止归纳，保留原有解读。")
                elif output is None:
                    task.update(state="failed", message=error)
                elif not live or fingerprint(live) != output["signature"]:
                    task.update(state="failed", message="期间要求发生变化，请重新归纳。")
                else:
                    doc["themeAnalysis"] = output
                    doc.pop("themeDraft", None)
                    count = len(output["groups"])
                    task.update(state="done", message=f"AI 已归纳出 {count} 项监管重点",
                                completed=count, total=count)
                task.update(updated=now())
                r.update(unread=True, message=task["message"], updated=now())
        finally:
            with self.lock:
                self.theme_flags.pop(ref, None)

