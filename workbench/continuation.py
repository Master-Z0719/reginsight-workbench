"""逐段解读的有界续读。按原始段号记账，不重发已通过的段落作为解读目标。"""
from __future__ import annotations

import re
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

from .extract import group
from .inference import SYSTEM, RecoverableReply, batches, extract_plan, organized, parse_extracted
from .signals import MODAL, NEG
from .util import UserError, check

WIDTH = 3
MAX_EXTRA = 8
ROUNDS = 2

ANCHOR_INSTRUCTION = SYSTEM + """
根据每段提供的原句重新判断监管要求。每个 sid 返回一次。不要抄写原文，使用同一 sid 中的原句编号 cite。
{"rows":[{"sid":"C001","scope":"适用","reason":"本段规范谁的什么行为","items":[{"cite":"S1","subject":"履责人","task":"受何种条件限制，必须或不得做什么","condition":"","deadline":"","target":""}]}]}
原句可包含多个要求，同一 cite 可用多次。不得删去否定词、时限或例外，主体没有明示时写“主体待核”。
只有标题、定义、落款或明确不涉及相关主体时，scope 可为“参考”或“不适用”，items 为空。保留原文中真实的义务。
"""


def recover_anchors(case, kept, provider, stop, save):
    """常规补读后只为失败段的原句编号。AI 决定义务，服务端按编号取回原文。"""
    parts = {p["sid"]: p for p in case["reg"]["parts"] if rejected(kept[p["sid"]])}
    inputs = []
    for sid, p in parts.items():
        sentences = [s.strip() for s in re.split(r"(?<=[。！？])", p["text"]) if s.strip()]
        inputs.append(dict(sid=sid, path=p.get("path", ""),
                           quotes={f"S{i}": s for i, s in enumerate(sentences, 1)}))
    for batch in batches(inputs, 4, 4500):
        if stop.is_set():
            return
        save({}, message="AI 正在按原句补全条款依据")
        try:
            reply = provider.chat(dict(fast=True, instruction=ANCHOR_INSTRUCTION,
                                       input=dict(stage="anchor-recovery", title=case["reg"]["title"],
                                                  role=case["role"], rows=batch)))
        except RecoverableReply:
            continue
        except UserError:
            return
        if stop.is_set():
            return
        rows = organized(reply, {p["sid"] for p in batch}, "sid") if isinstance(reply, dict) else {}
        updated = {}
        for p in batch:
            sid = p["sid"]
            row = rows.get(sid)
            if not isinstance(row, dict) or not isinstance(row.get("items"), list):
                continue
            try:
                items = [dict(t, quote=p["quotes"][t["cite"]]) for t in row["items"]]
                new = parse_extracted(parts[sid], dict(row, items=items))
            except (UserError, TypeError, ValueError, KeyError):
                continue
            if _accept(kept[sid], new, parts[sid]):
                updated[sid] = new
        kept.update(updated)
        save(updated, rejected=sum(map(rejected, kept.values())))


def rejected(g):
    return g["status"] == "失败" or any(x.get("level") == "阻断" for x in g.get("errors", []))


def _accept(old, new, part):
    if rejected(new):
        return False
    if new["items"]:
        return len(new["items"]) >= len(old["items"])
    # 漏回的标题、落款等可以没有动作。已识别到义务或引文错误时不能靠清空动作跳过校验。
    return (not old["items"] and not old.get("invalidEvidence")
            and not MODAL.search(part["text"]) and not NEG.search(part["text"])
            and new["status"] in ("参考", "不适用", "待确认"))


def _instructions(groups, step):
    # 不向模型回传出错的回复或人工备注，只提供与本次错误类型匹配的固定纠正提示。
    reasons = " ".join(g["reason"] + " ".join(e["message"] for e in g.get("errors", []))
                       for g in groups)
    tips = ["仅重新提取本次 rows，逐个核对 sid，不遗漏、不重复。上下文不作为本次提取对象。",
            "只含标题或落款且没有动作时返回参考和空 items，正文不得省略义务。"]
    if "禁止" in reasons or step == 2:
        tips.append("正向要求和禁止事项分别列出。引用中有“不得”时，禁止项 task 须明确写出“不得”。"
                    "若只提取正向动作，quote 应选与该动作及其条件直接相关的连续原文。")
    if "引文" in reasons or step == 2:
        tips.append("核对每项 quote 是当前 text 的连续子串，保留标点、限定语和否定词，不从相邻段落拼接。")
    if "截断" in reasons or step == 2:
        tips.append("精简每段 reason，优先保证引文、动作、主体、时限、例外完整。")
    return "\n" + "\n".join(tips)


def collect(case, kept, analyze, stop, save):
    """保留成功检查点。首批可并行，补读按小批、单段依次进行，所有补读共享请求上限。"""
    parts = {p["sid"]: p for p in case["reg"]["parts"]}
    logs = [dict(batch=0, ids=list(kept), rejected=[], evidence=0)] if kept else []
    batches = iter(extract_plan(case, set(parts) - kept.keys()))
    extra = 0
    delay = 0

    def record(groups, step=0):
        updated = {}
        for g in groups:
            sid = g["sid"]
            if not step or _accept(kept[sid], g, parts[sid]):
                updated[sid] = g
        kept.update(updated)
        ids = [g["sid"] for g in groups]
        bad = [k for k in ids if rejected(kept[k])]
        logs.append(dict(batch=logs[-1]["batch"] + 1 if logs else 1, ids=ids, rejected=bad,
                         evidence=0, repair=bool(step), round=step))
        save(updated, completed=len(kept), rejected=sum(map(rejected, kept.values())))
        return len(bad)

    def correct():
        nonlocal extra, delay
        for step in range(1, ROUNDS + 1):
            todo = {k for k in kept if rejected(kept[k])}
            if not todo or extra >= MAX_EXTRA or stop.is_set():
                return
            attempt = 4 if step == 2 or len(todo) <= 3 else min(case["readAttempt"] + 1, 3)
            jobs = extract_plan(dict(case, readAttempt=attempt), todo)
            for index, job in enumerate(jobs, 1):
                if stop.is_set() or extra >= MAX_EXTRA:
                    return
                ids = [p["sid"] for p in job["input"]["rows"]]
                message = f"第 {step} 轮自动补读，剩余 {len(todo)} 段（本轮 {index}/{len(jobs)} 批）"
                save({}, autoRound=step, autoCalls=extra, message=message)
                if delay and stop.wait(delay):
                    return
                delay = 0
                job["instruction"] += _instructions([kept[k] for k in ids], step)
                if stop.is_set():
                    return
                extra += 1
                try:
                    result = analyze(job)
                except RecoverableReply as err:
                    delay = err.delay
                    result = [group(k, "失败", err.message, [], "回复异常") for k in ids]
                if stop.is_set():
                    return
                record(result, step)
                todo.difference_update(k for k in ids if not rejected(kept[k]))
                save({}, autoCalls=extra)

    # 连续整批无效时先暂停新请求并尝试救回这几批，避免文档其余部分继续产生无效调用。
    pending = {}
    ended = False
    with ThreadPoolExecutor(max_workers=WIDTH, thread_name_prefix="ai-reading") as pool:
        while not ended and not stop.is_set():
            fatal = None
            pause = False
            consecutive = 0
            while not stop.is_set():
                while not (pause or fatal or ended or stop.is_set()) and len(pending) < WIDTH:
                    job = next(batches, None)
                    if job is None:
                        ended = True
                        break
                    pending[pool.submit(analyze, job)] = job
                if not pending:
                    break
                ready, _ = wait(pending, return_when=FIRST_COMPLETED)
                for future in ready:
                    job = pending.pop(future)
                    try:
                        result = future.result()
                    except RecoverableReply as err:
                        delay = max(delay, err.delay)
                        pause = pause or bool(delay)
                        result = [group(p["sid"], "失败", err.message, [], "回复异常")
                                  for p in job["input"]["rows"]]
                    except UserError as exc:
                        fatal = exc
                        continue
                    if stop.is_set() or not result:
                        continue
                    bad = record(result)
                    consecutive = consecutive + 1 if bad == len(result) else 0
                    pause = pause or consecutive >= 2
            if stop.is_set():
                return logs
            if fatal:
                raise fatal
            correct()
            if stop.is_set():
                return logs
            failed = sum(map(rejected, kept.values()))
            save({}, autoRound=0, autoCalls=extra, rejected=failed, message="AI 正在整理条款依据")
            if len(kept) == len(parts):
                break
            if not ended and not (case.get("catalogOnly") and failed < len(kept)):
                check(not failed, "自动补读后仍有段落未通过，已保留进度。可继续解读。")
    return logs
