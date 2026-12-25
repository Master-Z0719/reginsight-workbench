"""用同一模型比对外规原文和原文依据。只传疑点所在外规片段，不传内规或复核意见。"""
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

from .assurance import article_context, assess, audit_signature, grounded, proven_note
from .inference import SYSTEM, RecoverableReply, batches, organized, parse_extracted
from .signals import fingerprint
from .util import UserError, check, clean, compact, source_quote


INSTRUCTION = SYSTEM + """
你负责外规解读的第二遍独立校验。每段 text 为原件，context 是同条的分页，items 是已有解读。
checks 只是机器发现的疑点，可能误报。逐个核实，按每个 check.key 恰好输出一次：
{"rows":[{"key":"A1","kind":"covered","ids":["C001.01"],"quote":"本段原文","support":"","reason":"依据和判断","scope":""}]}。
quote 必须是本段 text 的连续原句，尽量包含疑点对应的原词，至少4字，禁止省略号、拼接、改写。
support 可以补充另一处连续原句，取自 text 或同条 context。涉及时限、数值、禁止、列举时，务必引全总起句、相关限定和例外，尤其注意跨页继承。reason 简明说清判断依据，不超过80字。
疑似漏项只可选下列结论：
covered 已有一项或多项合起来完整表达该义务，ids 列出本段相关项。检查对象、条件、期限、强度、例外是否真的一致。不要因为词语不同漏掉同义表达。
列举式条款要同时看 items 的 quote、condition 和 task。若已有解读引用同一总起句，且 condition 逐字列出了当前完整分项，核实语义一致后返回 covered，quote 引用含序号的本分项，support 引用总起句。各分项可指向同一 id，不能重复补写。
excluded 无独立义务，仅当适用其他主体、目的说明、定义、断句残片或已被后文承接的引导语时可用。必须解释具体依据。不得掩盖本角色真正的义务。
added 存在尚未提取的独立义务。仅补缺口，不重复已有要求，不要把禁止改成许可。若旧分类误判为参考或不适用，明确核实本角色确有义务后填写 scope 为“适用”。另填 item 对象，只写 task、quote、subject、target、condition、deadline 字符串。item.quote 必须逐字来自本段，写明条件、主语、时限、例外，没有时限则留空。禁止把内部建议当原文义务。
其他类型的疑点：验证指定 rid 的已有解读，若原文确实支持且警告为误报，返回 verified，给出证据。
适用待确认、适用性冲突只判断该段涉及谁，不评价是否已合规或是否要新增条目。对此类 check 必须按以下格式返回：
{"key":"输入编号","kind":"verified","scope":"适用","quote":"当前段原句","support":"同条补充原句","reason":"责任主体及理由"}。
按完整条文判断 role 直接承担职责填“适用”，监管机构、其他主体的权责或仅受其影响时填“参考”，明确排除本角色才填“不适用”。旧标签有误的按原文给出修正后的 scope。不能仅因单页句子不完整就判不明确，先联读同条上下页。
遇分页时依据 article 联读，页码不是正文。quote 只填本段实际存在的部分，前后页另引到 support，绝不拼成一条引文。
对仅有前半句的适用待确认，若下页已有要求完整承接本段条件，按完整条文判断适用，support 必须引用下页承接的动作原句，reason 说明分页关系。
主体待核要区分明确履责人和动作对象。若原文明确“某主体应当”，quote 引出主语和谓语，另填 subject 为原文履责人。若仅写明哪些资料须保存而未指定保管人，不能推测保管人。对未明确的履责人返回 uncertain，quote 引用完整原句，并用 reason 说清哪项要求明确、哪个主体未明确。
禁止方向要区分“不能…的，应当…”的触发条件和禁止行为、处罚豁免和行为禁止。遇列举、跨页的提示，quote 尽量包含本段完整句及本段总起句，support 引用同条前后页的限定原句。
若 check 提供 evidenceId，代表本段 text 的完整原文。独立核对整段后，确认误报时可用 {"key":"本项key","kind":"verified","evidenceId":"本项evidenceId","reason":"具体理由"} 代替抄写本段。引用仍须对应本项，跨页另填 support。不要把这类提示答成 covered。
“不得低于…，且至少…”的两个下限各自约束不同指标。判定列举分项时，已有项的 target 若写明“禁止任职的情形”，task 描述禁止对象的完整范围即保留了禁止含义，不必在每个名词性分项再写一遍“不得”。仍要检查方向、数字和范围。
例外遗漏要检查例外修饰哪个分项，其他分项的例外不应套用到本项。如适用范围不同需引用对应分项并说明。引文截断要把前方的否定措辞也引出，区分限制性定语与禁止执行。
任何疑点如原文不全、证据不足、存在实质错误或无法确定，返回 uncertain，不能为了通过校验强行判定。quote 引用本段原句，reason 直接写哪些要求有依据、哪些要素原文未明示或结论超出了原文。不要建议人工复核、不要给用户布置确认任务。只返回 JSON。
"""

NOTES = {"适用待确认", "适用性冲突", "许可边界", "强度变化", "时限无依据", "数值或单位",
         "主体待核", "禁止方向", "建议含新数值", "例外遗漏", "时限待核", "引文截断",
         "并列动作待查", "分项待查", "时限遗漏", "主体差异", "强制措辞"}
ITEM_KEYS = ("id", "task", "quote", "subject", "condition", "target", "deadline")


def _evidence_id(p, src):
    # 引用范围固定为本段，不能跨条；每个编号仅供同一提示使用。
    if src.get("kind") in ("禁止方向", "引文截断") and len(p["text"]) <= 1200:
        return f"{p['sid']}/{src['rid']}/{src['kind']}"
    return ""


def limitations(g):
    """有引文且仍对应当前疑点的 AI 说明。保留底层阻断，不将信息缺失判成已验证。"""
    return [row for row in g.get("aiAudit", {}).get("pending", [])
            if row["source"] in g.get("audit", {}).get("notes", []) and row.get("quote") and row.get("reason")]


def subject_for(g, item):
    """下游模型使用同项引文验证过的履责人。保留原始提取记录，缺失时不指定责任人。"""
    raw = item.get("subject", "")
    if raw != "主体待核":
        return raw
    if any(row["source"].get("rid") == item["id"] and row["source"].get("kind") == "主体待核"
           for row in limitations(g)):
        return "所引原文未明确履责人"
    for row in g.get("aiAudit", {}).get("rows", []):
        if (row.get("subject") and row.get("kind") == "verified"
                and row["source"].get("rid") == item["id"] and row["source"].get("kind") == "主体待核"
                and compact(item["quote"]) in compact(row["quote"])
                and compact(row["subject"]) in compact(item["quote"])):
            return row["subject"]
    return raw


def _plan(case, feedback=None):
    todo, lookup = [], {}
    parts = case["reg"]["parts"]
    index = {p["sid"]: i for i, p in enumerate(parts)}
    for g, p in zip(case["coverage"], case["reg"]["parts"]):
        if (g.get("decision") or g.get("decisions") or g.get("acknowledged")
                or g.get("reviewer") or g.get("status") in ("失败", "未处理")):
            continue
        checks = []
        audit = g["audit"]
        explained = [row["source"] for row in limitations(g)]
        for src in audit["lost"] + [n for n in audit["notes"] if n["kind"] in NOTES]:
            if src in explained:
                continue
            kind = src.get("kind", "疑似漏项")
            key = g["sid"] + "-" + str(len(checks) + 1)
            lookup[key] = (g, p, src)
            checks.append(dict(key=key, kind=kind, rid=src.get("rid", ""),
                               condition=src.get("condition", ""), level=src.get("level", ""),
                               task=src.get("task", src.get("message", "")) if kind != "适用待确认" else "核实本条责任主体",
                               quote=src.get("quote", src.get("evidence", ""))))
            link = _evidence_id(p, src)
            if link:
                checks[-1]["evidenceId"] = link
            problem = (feedback or {}).get((g["sid"], str(src)))
            if problem:
                checks[-1]["retry"] = problem
        if checks:
            part = dict(sid=p["sid"], path=p.get("path", ""), text=p["text"], scope=g["status"],
                        items=[{k: t.get(k, "") for k in ITEM_KEYS} for t in g["items"]], checks=checks)
            nearby = article_context(case, p)
            if nearby:
                order = sorted(nearby + [p], key=lambda q: index[q["sid"]])
                part["context"] = [dict(sid=q["sid"], text=q["text"]) for q in nearby]
                if not g["items"] and any(x["kind"] == "适用待确认" for x in checks):
                    for q in part["context"]:
                        q["items"] = [{k: t.get(k, "") for k in ITEM_KEYS}
                                      for t in case["coverage"][index[q["sid"]]]["items"]]
                part["article"] = "".join(re.sub(r"^\s*[-—–]\s*\d+\s*[-—–]\s*", "", q["text"]) for q in order)
            todo.append(part)
    return todo, lookup


def _add(case, g, p, item, reason, scope):
    check(not case.get("matches") and (g["status"] in ("适用", "待确认") or scope == "适用")
          and not any(t.get("approved") or t.get("selected") for t in g["items"]),
          "已有对照或原有处置，保留原记录。")
    parsed = parse_extracted(p, dict(scope="适用", reason=reason, items=[item]))
    t = parsed["items"][0]
    check(len(compact(t["task"])) >= 4 and len(g["items"]) < 40, "补入要求过短或本段要求过多。")
    check(not any(n["level"] == "阻断" for n in grounded(t, p, "", "")), "补入内容缺少原文支持。")
    check(not any(fingerprint(t) == fingerprint(x) or
                  all(compact(t.get(k)) == compact(x.get(k)) for k in ("task", "subject", "condition"))
                  for x in g["items"]), "已存在相同动作，请返回覆盖关系。")
    used = {x["id"] for x in g["items"]}
    n = len(used) + 1
    while f"{p['sid']}.{n:02}" in used:
        n += 1
    t.update(id=f"{p['sid']}.{n:02}", method="AI 补充", selected=False)
    if g["status"] in ("参考", "不适用"):
        g.update(status="适用", reason=reason)
    g["items"].append(t)
    return t["id"]


def _overlap(text, left, right):
    """按原文位置核对证据，防止拿同段另一句作答。"""
    text, left, right = map(compact, (text, left, right))
    if not left or not right or left not in text or right not in text:
        return False
    if left in right or right in left:
        return True
    a, b = text.index(left), text.index(right)
    return min(a + len(left), b + len(right)) - max(a, b) >= 4


def _listed_coverage(p, src, item):
    """AI 指向同一总起句的既有要求时，逐字核实列在条件中的完整分项。"""
    head, line = compact(src.get("condition")), compact(src["quote"])
    part = re.fullmatch(r"[（(][一二三四五六七八九十百\d]+[）)](.{4,}?)[。；;]?", line)
    if not part or not head.endswith(("：", ":")) or head != compact(item["quote"]):
        return False
    text = compact(p["text"])
    if line not in text or head not in text[:text.index(line)]:
        return False
    fields = re.split(r"[；;（）()：:]", compact(item.get("condition")))
    return any(part[1] == f.rstrip("。") for f in fields)


def _accept(case, model, target, reply):
    g, p, src = target
    check(isinstance(reply, dict), "请按编号仅回答一次。")
    kind = reply.get("kind")
    check(kind != "uncertain", "请按本疑点重新独立判断；若证据仍不足保留 uncertain。")
    if reply.get("evidenceId"):
        check(kind == "verified" and reply["evidenceId"] == _evidence_id(p, src),
              "请引用当前提示提供的 evidenceId，或逐字引用对应原文。")
        quote = p["text"]
    else:
        quote = source_quote(p["text"], reply.get("quote"))
    fragment = kind == "excluded" and len(compact(src.get("quote"))) < 4
    check(quote and (fragment or len(compact(quote)) >= min(4, len(compact(p["text"])))),
          "请逐字引用当前 text，跨页后半句或前半句只写入 support。")
    reason = clean(reply.get("reason"), "核对依据", 360)
    support = ""
    for part in [p, *article_context(case, p)]:
        support = source_quote(part["text"], reply.get("support"))
        if support:
            break
    by_id = {t["id"]: t for t in g["items"]}
    ids = []
    subject = ""
    if "key" in src:
        check(kind in ("covered", "excluded", "added"), "请重新核对漏项线索。")
        check(_overlap(p["text"], src["quote"], quote), "请引用疑点所在原句。")
        if kind == "covered":
            ids = reply.get("ids")
            check(isinstance(ids, list) and ids and all(isinstance(i, str) and i in by_id for i in ids),
                  "请引用本段已有要求编号。")
            check(any(_overlap(p["text"], src["quote"], by_id[i]["quote"])
                      or _listed_coverage(p, src, by_id[i]) for i in ids),
                  "请确认所选解读直接引用本分项，或引用同一总起句且适用条件完整列出本分项。")
        elif kind == "added":
            item = reply.get("item")
            check(isinstance(item, dict) and _overlap(p["text"], src["quote"],
                  source_quote(p["text"], item.get("quote"))), "补写内容未引用疑点原句。")
            ids = [_add(case, g, p, item, reason, reply.get("scope"))]
    else:
        rid = src["rid"]
        if src["kind"] == "主体待核" and src["level"] == "阻断":
            subject = compact(reply["subject"]) if isinstance(reply.get("subject"), str) else ""
            check(subject, "请在 subject 中写明引文直接指明的履责人，未明示请保留 uncertain。")
        check(kind == "verified" and proven_note(p, by_id.get(rid), src, quote + "。" + support, case, subject),
              "请返回 verified 并用本项 evidenceId 引用完整本段，补引跨页限定。若证据不足仍应返回 uncertain。"
              if _evidence_id(p, src) else "依据不足，请在 support 中补足限定条件或总起句。")
        if rid in by_id:
            ids = [rid]
        evidence = src.get("evidence")
        if evidence and src["level"] != "阻断":
            check(any(_overlap(p["text"], evidence, s) for s in (quote, support)),
                  "请引用该提示对应的原文。")
        if src["kind"] in ("适用待确认", "适用性冲突"):
            scope = reply.get("scope")
            check(scope in ("适用", "参考", "不适用"), "请按主体和已有动作核实适用范围。")
            if scope == "适用" and not g["items"]:
                check(_continued_in_next(case, p, quote, support),
                      "本段没有独立要求。若下页已承接此条件，请引用本段完整条件及下页对应动作原句。")
            check(g["status"] in ("待确认", scope), "适用性判断不一致。")
            g.update(status=scope, reason=reason)
    row = dict(key=src.get("key", reply["key"]), kind=kind, quote=quote, support=support,
               reason=reason, model=model, source=src, ids=ids)
    if subject:
        row["subject"] = subject
    if src.get("kind") in ("适用待确认", "适用性冲突"):
        row["scope"] = g["status"]
    audit = g.setdefault("aiAudit", dict(rows=[]))
    if "pending" in audit:
        audit["pending"] = [r for r in audit["pending"] if r["source"] != src]
    audit["rows"].append(row)
    audit["signature"] = audit_signature(case, p, g)


def _continued_in_next(case, p, quote, support):
    """仅允许同条下一页已有要求完整承接本段条件，且 AI 双向引证。"""
    parts = case["reg"]["parts"]
    i = parts.index(p) + 1
    if i >= len(parts) or parts[i] not in article_context(case, p):
        return False
    following = case["coverage"][i]
    prefix = re.sub(r"^第[一二三四五六七八九十百\d]+条", "", compact(p["text"]))
    if (len(prefix) < 4 or prefix not in compact(quote) or following["status"] != "适用"
            or not support or not source_quote(parts[i]["text"], support)):
        return False
    return any(compact(t.get("condition")) == prefix and len(compact(t["quote"])) >= 4
               and compact(t["quote"]).rstrip("。") in compact(support) for t in following["items"])


def summary(case, error=False):
    outcomes = Counter(row["kind"] for g in case["coverage"] for row in g.get("aiAudit", {}).get("rows", []))
    checked = sum(outcomes[k] for k in ("added", "covered", "excluded"))
    unresolved = case["audit"]["missing"]
    limits = sum(len(limitations(g)) for g in case["coverage"])
    incomplete = [g["sid"] for g in case["coverage"] if g.get("extractionIncomplete")
                  or g["audit"]["lost"] or any(n["level"] == "阻断" and
                  not any(v["source"] == n for v in limitations(g)) for n in g["audit"]["notes"])]
    issues = sum(len(g["audit"]["notes"]) - len(g["audit"]["lost"]) for g in case["coverage"]) - limits
    state = "partial" if unresolved or issues else "done"
    message = "AI 已完成分析，原文未明确的内容已单独说明。" if limits else "AI 已完成分析。"
    if state == "partial":
        message = "已输出有原文依据的解读，证据不足的内容单独标明。"
        if error:
            message = "模型本次未能完成核对，已保留解读和通过校验的结果。"
            if not checked and not outcomes["verified"]:
                state = "failed"
    return dict(state=state, checked=checked, total=checked + unresolved, added=outcomes["added"],
                covered=outcomes["covered"], excluded=outcomes["excluded"], unresolved=unresolved,
                issues=issues, limitations=limits, incompleteParts=len(incomplete), incompleteIds=incomplete,
                verified=outcomes["verified"], message=message)


def _audit_replies(case, provider, flag, groups, attempt, notify):
    """只并行同一轮中互不重叠的原文批次。核验、写入和下一轮补核始终按顺序执行。"""
    extra = "\n上次核对未能验证。逐字核对数字、例外、否定和跨页总起句，补全 support。" if attempt else ""

    def query(group):
        if flag.is_set():
            return None
        data = dict(stage="auto-audit", title=case["reg"]["title"], role=case["role"], rows=group)
        try:
            return provider.chat(dict(input=data, instruction=INSTRUCTION + extra, fast=True))
        except UserError as exc:
            return exc

    if attempt or len(groups) < 2 or not getattr(provider, "fast_reading", False):
        for n, group in enumerate(groups, 1):
            if flag.is_set():
                return
            notify(n)
            yield group, query(group)
        return
    with ThreadPoolExecutor(max_workers=3, thread_name_prefix="audit") as pool:
        for start in range(0, len(groups), 3):
            if flag.is_set():
                break
            notify(start + 1)
            pending = {pool.submit(query, group): group for group in groups[start:start + 3]}
            fatal = None
            for n, f in enumerate(as_completed(pending), start + 1):
                if flag.is_set():
                    return
                result = f.result()
                if isinstance(result, UserError) and not isinstance(result, RecoverableReply):
                    fatal = result
                else:
                    if n > start + 1:
                        notify(n)
                    yield pending[f], result
            if fatal:
                yield [], fatal
                return


def _source_limit(case, target, reply):
    """信息不足也是有效的 AI 结论。不得以此跳过真漏项或消除原始风险。"""
    g, p, src = target
    if (src.get("kind") not in NOTES or not isinstance(reply, dict)
            or reply.get("kind") != "uncertain"):
        return False
    quote = source_quote(p["text"], reply.get("quote"))
    reason = reply.get("reason")
    evidence = src.get("evidence") or p["text"]
    if (not quote or len(compact(quote)) < min(4, len(compact(p["text"])))
            or compact(evidence).rstrip("。；;") not in compact(quote)
            or not isinstance(reason, str) or not 4 <= len(reason.strip()) <= 360
            or re.search(r"需人工|人工复核|请核对|请确认|请复查", reason)):
        return False
    audit = g.setdefault("aiAudit", dict(rows=[]))
    audit["signature"] = audit_signature(case, p, g)
    audit["pending"] = [r for r in audit.get("pending", []) if r["source"] != src]
    audit["pending"].append(dict(source=src, quote=quote, reason=reason.strip()))
    return True


def run(case, provider, flag, progress):
    """在工作副本上执行，只重发未决疑点。补核无进展时停止。"""
    assess(case)
    error = False
    feedback = {}
    for attempt in range(3):
        todo, lookup = _plan(case, feedback)
        if not todo or flag.is_set():
            break
        batches_left = list(batches(todo, (10, 3, 2)[attempt], 8500 if attempt else 13000))
        info = summary(case)
        previous = info["checked"] + info["verified"]
        def notify(n):
            message = ("AI 正在补核剩余疑点" if attempt else "AI 正在对照原文核对解读")
            progress(dict(info, state="running", message=f"{message}（{n}/{len(batches_left)} 批）"))

        for group, reply in _audit_replies(case, provider, flag, batches_left, attempt, notify):
            if flag.is_set():
                break
            if isinstance(reply, RecoverableReply):
                error = True
                flag.wait(reply.delay)
                continue
            if isinstance(reply, UserError):
                assess(case)
                return summary(case, True)
            keys = [r["key"] for part in group for r in part["checks"]]
            rows = organized(reply, set(keys), "key") if isinstance(reply, dict) else {}
            for k in keys:
                try:
                    _accept(case, provider.model, lookup[k], rows.get(k))
                except UserError as exc:
                    g, _, src = lookup[k]
                    if not _source_limit(case, lookup[k], rows.get(k)):
                        feedback[g["sid"], str(src)] = exc.message
                    continue
                if "key" in lookup[k][2]:
                    info["checked"] += 1
                    info["unresolved"] -= 1
                    info[rows[k]["kind"]] += 1
                else:
                    info["verified"] += 1
                    info["issues"] -= 1
        assess(case)
        if attempt and info["checked"] + info["verified"] == previous:
            break
    return summary(case, error)
