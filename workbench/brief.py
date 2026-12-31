"""单份外规的阅读目录。原章决定边界，模型决定章内哪些业务事项合起来讲。"""
from __future__ import annotations

import re
from collections import defaultdict

from .chapters import structure
from .anchors import reference_map
from .inference import SYSTEM, RecoverableReply, batches
from .util import UserError, check, clean, compact


LAYOUT = "priorities-v3"
_WINDOW = 72
_PROMPT = SYSTEM + """
请为一位需要快速读懂这份外规的银行业务经理编排解读目录。输入是同一文件的工作笔记。
先从整个文件的目录判断监管领域，再读当前章。先在心里回答：这章希望保护谁，重点防什么风险，
哪些要求共同实现同一个监管目的？以监管目的和被保护对象为依据，把分散的条文整理为少量监管重点。
每组代表一个能向业务人员解释清楚的监管问题。例如同一业务的发起、核对、异常处理及留痕应合并。
同为“报送”但事项、目的不同，不要硬并。先区分机构是否有资格开展业务，和客户或产品能否准入等不同问题。
同一条有几种不同的业务目的时允许分到不同重点。不要逐条列标题，不为个别材料、岗位或例外单列标题。
只为本次传入的 units 归纳，不要输出目录中的其他章节。无章节时按全篇的业务目的归并。
标题是客户扫读时能理解的业务对象或监管关注点，例如“托管财产独立性”。宜为 6 至 12 字，最多 20 字。
避免“夯实根基、强化管理、筑牢防线”等口号，不要把章中所有动作并排塞进一个标题。
不用法规全名、章节序号、占位词、整串事项堆叠，不能只抄章名。不同标题要能区分各自管的事。
units 每项是一个不可拆的临时单元。按章节和业务流程顺序返回 groups；每个 id 必须且只能用一次。
ids 只能引用 units 的 id，不可用条号，不可编造编号。返回 JSON 对象，仅含 groups 数组，
每项包含 title 字符串和 ids 字符串数组。不要返回解释或工作笔记。
"""


def document_sections(case):
    chapters, by_sid = structure(case)
    if chapters:
        refs, annex = reference_map(case)
        for sid in annex:
            by_sid[sid] = by_sid.get(refs.get(sid), "")
        positions = {p["sid"]: i for i, p in enumerate(case["reg"]["parts"])}
        first = positions[chapters[0]["sid"]]
        extras = [g["sid"] for g in case["coverage"] if g["items"] and not by_sid.get(g["sid"])]
        for before, label in ((True, "章前内容"), (False, "其他原文及附件")):
            outside = [sid for sid in extras if (positions[sid] < first) == before]
            if outside:
                by_sid.update(dict.fromkeys(outside, label))
                chapters.insert(0 if before else len(chapters), dict(title=label, sid=outside[0], refs=[]))
    chapter_of = {r["id"]: by_sid.get(g["sid"], "") for g in case["coverage"] for r in g["items"]}
    return chapters, chapter_of


def _limits(units, chapter):
    # 短章通常只需一个重点。较长章节保留区分业务目的的空间。
    n = sum(len(items) for _, items in units)
    if not chapter:
        return (2 if len(units) > 3 else 1, min(5 if n > 80 else 3, len(units)))
    if n <= 12:
        return 1, min(3, len(units))
    return (2 if len(units) >= 5 else 1, min(6, len(units)))


def _unit(i, chapter, title, items):
    actions = list(dict.fromkeys((t.get("task") or t["quote"])[:60] for t in items))
    refs = list(dict.fromkeys(t["article"].removesuffix(" 分段")[:28] for t in items))
    samples = actions if len(actions) <= 3 else [actions[0], actions[len(actions)//2], actions[-1]]
    return dict(id=str(i), chapter=chapter, topic=title, refs=refs[:6], actions=samples, count=len(items))


def _merge(rows, units, limits, titles):
    left = set(units)
    counts = defaultdict(int)
    merged = []
    taken = {compact(t) for t in titles}
    for row in rows:
        title = clean(row.get("title"), "重点标题", 20)
        key = compact(title).casefold().rstrip("。")
        check(len(key) >= 4 and key not in taken and not re.match(r"^第[一二三四五六七八九十百0-9]+[章条节]", key),
              "请为每个重点另拟简短明确、不重复的业务标题。", 502)
        taken.add(key)
        ids = row.get("ids")
        check(isinstance(ids, list) and ids, "每个重点都要列明对应的单元编号。", 502)
        selected = []
        for alias in ids:
            k = str(alias).strip()
            check(k in left, "请逐项核对，单元编号超出本批或重复。", 502)
            left.remove(k)
            selected.append(units[k])
        chapter = selected[0][0]
        check(all(c == chapter for c, _, _ in selected), "不同章节的单元不能合并到同一重点。", 502)
        counts[chapter] += 1
        items = [item for _, _, members in selected for item in members]
        merged.append((chapter, title, sorted(items, key=lambda r: int(r["id"]))))
    check(not left, "有单元遗漏，请核对本批所有编号。", 502)
    for ch, (lo, hi) in limits.items():
        check(lo <= counts[ch] <= hi,
              f"本次返回了 {counts[ch]} 组，请合并或拆分至 {lo} 至 {hi} 组。", 502)
    return merged


def consolidate(case, groups, origins, request, *, finished=None, save=None):
    chapters, chapter_of = document_sections(case)
    if not chapters and len(groups) <= 3 and all(len(t) <= 20 for t in groups):
        return groups
    parts = defaultdict(list)
    for title, items in groups.items():
        slices = defaultdict(list)
        for item in items:
            slices[chapter_of[origins[item["id"]]]].append(item)
        for ch, members in slices.items():
            parts[ch].append((title, members))
    order = [c["title"] for c in chapters] or [""]
    title = case["reg"].get("title", "")
    used = set()

    def reduce_batch(values, final):
        units = {str(i): v for i, v in enumerate(values, 1)}
        by_chapter = defaultdict(list)
        for ch, t, items in values:
            by_chapter[ch].append((t, items))
        limits = {ch: _limits(group, ch) for ch, group in by_chapter.items()}
        ch = values[0][0]
        lo, hi = limits[ch]
        payload = dict(stage="consolidate", title=title, chapter=ch, outline=order,
                       units=[_unit(i, *v) for i, v in units.items()])
        if final and used:
            payload["usedTitles"] = sorted(used)
        amount = ("只返回一个重点，用一个标题概括本章全部事项，所有编号写入这一个对象的 ids。"
                  if hi == 1 else f"必须合并为 {lo} 至 {hi} 个重点。每个重点合并一组相关事项。")
        instruction = (_PROMPT + "\n" + amount + "同一业务目的可以归纳，不同义务、不同适用对象或不同处理环节不能仅因同章就合并。明确指向正文条文的附件应与所指业务一起说明。"
                       + "允许的编号为 " + ",".join(units) + "，请检查每个编号出现且只出现一次。")
        note = ""
        for attempt in range(3):
            try:
                result = request(instruction + note, payload,
                                 "AI 正在核对目录与原文归属" if attempt else f"AI 正在提炼{ch or '全文'}的重点")
            except RecoverableReply as exc:
                if exc.delay or attempt == 2:
                    raise
                continue
            try:
                return _merge(result, units, limits, used if final else ())
            except UserError as exc:
                if attempt == 2:
                    raise
                note = "\n上一次目录需要修正。" + exc.message

    # 特长文件先让模型对同章各批归纳，再统一决定本章最终标题和归属。
    # 分批仅为限制上下文长度，任何一个中间批次都不直接充当最终目录。
    def windows(values):
        return list(batches([_unit(i, *v) for i, v in enumerate(values, 1)], _WINDOW, 22000))

    merged, completed = {}, dict(finished or {})
    for ch in order:
        values = [(ch, name, rows) for name, rows in parts[ch]]
        if not values:
            continue
        if ch in completed:
            lookup = {r["id"]: r for _, _, rows in values for r in rows}
            cached = completed[ch]
            aliases = [key for keys in cached.values() for key in keys]
            if len(aliases) == len(lookup) and set(aliases) == set(lookup):
                for name, ids in cached.items():
                    used.add(compact(name).casefold().rstrip("。"))
                    merged[name] = [lookup[key] for key in ids]
                continue
        while len(windows(values)) > 1:
            reduced = []
            for window in windows(values):
                block = [values[int(u["id"])-1] for u in window]
                reduced.extend(reduce_batch(block, False) if len(block) > 5 else block)
            check(len(reduced) < len(values), "请缩短章节标题后重新归纳。", 502)
            values = reduced
        completed[ch] = {}
        for _, name, items in reduce_batch(values, True):
            used.add(compact(name).casefold().rstrip("。"))
            merged[name] = items
            completed[ch][name] = [t["id"] for t in items]
        if save:
            save(dict(completed))
    return dict(sorted(merged.items(), key=lambda pair: int(pair[1][0]["id"])))
