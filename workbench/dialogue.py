"""Bounded, scope-checked context for the sidebar, and verified source references."""

from __future__ import annotations

import re
import unicodedata

from .util import UserError, check, clean, source_quote


TURN_GUIDE = """
同一对话按时间从旧到新排列。最后一条用户消息是当前任务。上轮回答可能有错，纠错时回到用户最初给的事实重新核对。
改口指向同一件事时，替换错误版本，不要把它当作又发生一次。没有明确撤销的限制、单位、顺序、对象与格式继续有效。
处理数字时分清总量、可用量、保留量和转移方向，核对前后总数、单位和时间。只输出用户需要的结果，不展示内部推理。
用户只要成稿、标题、两行、几个数字时，直接按指定形式给出。口语简短自然，翻译采用目标语言习惯表达，不要机械直译。
用户质疑时核对原始材料。错了指出具体错处并更正，正确则给出理由。缺信息时只追问真正缺少的关键条件。
"""
_WRITING = re.compile(r"微信|草稿|成稿|起草|改写|润色|写.{0,9}(?:邮件|短信|提醒|消息|通知|短句|标题|文案|话)|给.{0,10}发[条个封]|"
                      r"发给.{0,10}(?:同事|经理|领导|负责人)|语气.{0,6}(?:轻|软|正式|自然|随意|客气)|写给")
_NO_CODE = re.compile(r"(?:别|不|无需|去掉|省去|省略|删除|拿掉|隐藏|不用|不要).{0,8}(?:编号|代号|代码|任务号)")
_TASK_CODE = re.compile(r"(?<![A-Za-z0-9])(?:TASK|T)\s*[-‐‑–—]?\s*\d{1,6}(?![A-Za-z0-9])",re.I)


def is_single_task_draft(question, rows):
    # Only a single, identified task can be attached to a draft automatically.
    # Factual analysis, multi-document answers and quotations still require attribution.
    return bool(len(rows)==1 and _TASK_CODE.fullmatch(rows[0].get("loc", ""))
                and _WRITING.search(question)
                and not re.search(r"原文|引述|逐字|第.{1,5}条的规定|可否通过|能否通过|是否合规|能不能验收|是否可以|判断|分析原因", question))


def tidy_draft(value, question):
    if _NO_CODE.search(question):
        # Only remove work item identifiers specifically excluded by the user.
        # Never shorten a draft by clipping the date or a piece of evidence.
        value = re.sub(r"[（(]\s*(?:TASK|T)\s*[-‐‑–—]?\s*\d+\s*[)）]", "", value, flags=re.I)
        value = _TASK_CODE.sub("这项", value)
        value = re.sub(r"(?:这项(?:工作|任务)?\s*){2,}", "这项", value)
        value = re.sub(r"((?:先|后|较早|较晚)到期的)\s*这项", r"\1这项", value)
    return value.strip()


def draft_instruction(question):
    detail = " 不得出现内部任务编号、片段号或引文。" if _NO_CODE.search(question) else ""
    return """
你正在根据唯一选中的任务撰写草稿。工作台会自动在成稿下方附上该任务的准确原文供核对，不需要你输出依据行。
只输出用户可直接复制的正文，不要加标题、说明、编号标签或资料标记。不要声称消息已实际发送。
写验收提醒时要说清接收人需要准备的具体材料，按 taskCards.proof 提取，保留“及”和“或”的区别。
优先保留用户指定事项，删除客套话来满足长度。口气符合收件人和场景，不虚构称呼、日期、金额或已经完成的动作。
""" + detail + format_suffix(question)


def chain(chats, body, clause):
    """Follow the actual parent links. Never jump a deletion, a cycle or a scope change."""
    by_id = {x["id"]: x for x in chats}
    key = body.get("parent", "")
    seen, turns = set(), []
    extended = body.get("quickLookup") is True
    revisit = extended and body.get("general") is True and re.search("最初|第一版|最开始|第一个版本|一开始|第一轮|开头|最早那", str(body.get("question","")))
    limit = 96 if revisit else 16 if extended else 4
    check(isinstance(key, str), "请选择一条有效的问答。")
    while key and key not in seen and len(turns) < limit:
        a = by_id.get(key)
        valid = (a and a["module"] == body.get("module", "home")
                 and a.get("clause") == clause
                 and a.get("project", "") == body.get("project", "")
                 and a.get("task", "") == body.get("task", "")
                 and sorted(a["ids"]) == sorted(body.get("ids", []))
                 and a.get("general", False) == (body.get("general") is True))
        if not valid:
            check(turns, "范围已变动，请新开一次提问。")
            break
        turns.append(a)
        seen.add(key)
        key = a.get("parent", "")
    return ([turns[-1]] + turns[:15][::-1]) if revisit and len(turns)>16 else turns[::-1]


def excerpt(text, chars):
    if len(text) <= chars:
        return text
    return text[:chars * 2 // 3] + " …〔已节选〕… " + text[-chars // 3:]


def history(turns, reading=None, *, entering=False):
    """The first turn, constraints and latest turns fit a predictable budget.

    A local list may contain titles from other modules. No list, unselected
    document response or stale evidence number may become new model evidence.
    """
    result = []
    for i, turn in enumerate(turns):
        question = turn["question"]
        refs = set(turn.get("readRefs", []))
        if turn.get("inventory"):
            answer = "已在本机查阅入库记录。"
        elif refs and reading is not None and not refs.issubset(reading):
            answer = "已切换资料，原回答略。"
        elif entering and reading and not refs:
            answer = "已切换到文件正文。"
        else:
            answer = re.sub(r"[\[【]S\d+[\]】]", "", turn["answer"])
        # Keep full user wording when recent, short, or at the start of the dialogue.
        distance = len(turns) - i
        room = 1800 if distance <= 2 else 650 if distance <= 4 or i == 0 else 240
        result.append(dict(question=excerpt(question, 1600 if distance <= 2 or i == 0 else 320),
                           reply=excerpt(answer, room)))
    anchors = [(c["ref"], c["loc"]) for c in turns[-1].get("citations", [])[:6]] if turns else []
    return result, anchors


def with_catalog(turns):
    """Keep the displayed numbering distinct from the subset currently being read."""
    if not turns:
        return None
    parent = turns[-1]
    if not parent.get("readRefs") or parent.get("inventory") and not parent.get("metadataOnly"):
        return parent
    for turn in reversed(turns[:-1]):
        if turn.get("inventory") and not turn.get("metadataOnly"):
            return dict(parent, inventory=turn["inventory"])
        if not turn.get("readRefs"):
            break
    return parent


def task_focus(question, records, previous, follow, selection, codes):
    """Resolve relative task references only against scoped rows and unambiguous pairs."""
    selected = [t for r in records if r["type"] == "project" for t in r["data"]["work"]]
    if selection is not None:
        check(isinstance(selection, list) and 0 < len(selection) <= 120
              and all(isinstance(i, str) for i in selection) and len(set(selection)) == len(selection),
              "任务选择无效，请重新查询。")
        indexed = {t["id"]: t for t in selected if not t.get("taskReview") and t["status"] != "已完成"}
        check(all(i in indexed for i in selection), "表格中的任务或状态已变化，请重新查询。")
        previous = [indexed[i]["code"] for i in selection]
    if codes(question) or re.search(r"先放下|先不管|重新统计|各个?部门|所有项目|两个项目|所有任务|当前任务|换个话题|回到本页", question):
        return [], []
    group = [] if selection else next((items for item in reversed(follow)
              if len(items := [s for s in codes(item["question"]) if s.startswith(("T-", "TASK-"))]) >= 2), [])
    candidates = previous if previous and len(previous) > 1 else group
    if not candidates or len(candidates) < 2:
        return previous, []
    if selection:
        from .activity import number
        order = re.search(r"(倒数)?第([一二两三四五六七八九十百零\d]+)(?:行|个|项)|最后(?:的一|一)?(?:行|个|项)|末行",question)
        if order:
            place = number(order[2]) if order[2] else 1
            check(1 <= place <= len(candidates), "表格中没有这一行，请按显示的顺序选择。")
            index = -place if order[1] or not order[2] else place-1
            return [candidates[index]], candidates
    which = re.search(r"前者|后者|(?:第一|第二)[项个]|另(?:一|外)(?:项|个|那|一)|(?:最|较)?(?:先|早|后|晚)(?:到期|截止|交付|完成)|(?:到期|截止|交付).{0,4}(?:早|先|晚|后)", question)
    if not which:
        return previous, []
    phrase = which[0]
    target = None
    if (phrase in ("前者", "后者") and len(candidates) == 2) or phrase.startswith("第"):
        target = candidates[int(phrase == "后者" or phrase.startswith("第二"))]
    elif phrase.startswith("另") and len(candidates) == 2 and len(previous or []) == 1 and previous[0] in candidates:
        target = next(c for c in candidates if c != previous[0])
    elif not phrase.startswith("另"):
        dates = [(t.get("due"), t["code"]) for t in selected if not t.get("taskReview") and t["code"] in candidates]
        if len(dates) == len(candidates) and all(d for d, _ in dates):
            chosen = (max if re.search("晚|后", phrase) else min)(d for d, _ in dates)
            targets = [code for d, code in dates if d == chosen]
            if len(targets) == 1:
                target = targets[0]
    return ([target], candidates) if target else (previous, [])


def answer_limit(question):
    from .activity import number
    match = re.search(r"([零一二三四五六七八九十百两\d]{1,5})\s*(?:个)?字(?:以内|之内|左右|内)?", question)
    if match:
        n = number(match[1])
        if n and 0 < n <= 12000:
            return n
    return None


def plain_body(question):
    return bool(answer_limit(question) or re.search(
        r"(?:别|不要|不带|不用|去掉|无需|不要带|不要加).{0,9}(?:引用|引文|出处|标记|编号|脚注)|"
        r"只(?:回答|给|要|输出|回复).{0,8}(?:结果|成稿|正文|数字|标题|结论|答案)|草稿|改写|发条|起草|表格|翻译|微信", question))


def format_suffix(question):
    limit = answer_limit(question)
    text = ""
    if limit:
        text += f" 正文上限为 {limit} 个字符，标点也算，先确保关键信息准确，再压缩至字数以内。"
    if re.search("两句|一句|一句话|两行|一行|一条", question):
        text += " 只给指定句数或行数，每句简短，不要把长段落用逗号拼成一句。"
    return text


# Do not ask the model to serialize natural-language prose, markdown tables,
# quotation marks and verbatim evidence into JSON. It only selects identifiers.
# Both the text and the location shown as evidence are taken from the local batch.
SOURCE_INSTRUCTION = """
直接输出答复正文，用自然语言，允许 Markdown 表格。不要返回 JSON、分析过程或协议说明。
涉及本机事实时，只能使用本轮 evidence 与 scope。先确定本轮讨论对象，核对主体、场景、例外和时限。
借助 history 理解“那换成”“上一份”“刚才那项”等指代，改口时只改变指定条件。旧回答不能证明新事实。
在正文后另起最后一行，写【依据】S1,S3。只填本轮实际用到的片段编号，用逗号分隔，工作台会从原文取出对应依据。
正文可在事实后标 [S1]，不要显示文件路径或把片段号当条款号。即使用户不要引文，末行仍填依据，工作台会将它与正文分开。
只有完全无关本机事实的独立创作、通用知识或纯语言加工，才将末行改为【讨论】。
确实缺少资料且没有任何可答事实时，正文只写一个关键缺口或一个必要的澄清问题，末行写【待补】。
部分有依据就先回答有依据的部分，标明仍欠缺什么。不要虚构用户没有提供的任务、条款、金额、网页入口和办理结果。
"""


def instruction(question, *, draft=False):
    if draft:
        return draft_instruction(question)
    rule = SOURCE_INSTRUCTION + format_suffix(question)
    rule += (" 区分条款适用范围与实际办理、审批要求。文件名和章节标题不能推出额外条件。"
             " 严格保留业务类型、条件和限定词，不把特定情形的排除扩大到所有同类情形。"
             " scope.taskCards 中 proof 表示要交的具体证明，acceptance 表示验收标准，不用其中一个替代另一个。"
             " 问交什么时按 proof 说清每样材料，保留“及”与“或”的区别。suggested 为真时明确是建议安排。"
             " 用户只问一种情形时不要扩充其他场景。核对条款需指明条号，避免重复解释。")
    if plain_body(question):
        rule += " 正文不插入任何 [S1] 之类标记，也不加引言、落款或总结。依据只放末行。"
    return rule


_TAG = re.compile(r"[\[【]\s*[Ss]\s*(\d+)\s*[\]】]")
_TAIL = re.compile(r"(?:^|\n)[ \t]*\**(?:【|\[)(依据|讨论|待补)(?:】|\])\**[ \t]*[：:]?[ \t]*([^\n]*)\s*$")
_BAD_TAG = re.compile(r"(?:【|\[)\s*[sS]\s*\d[^\]】\n]*(?:】|\])")


def decode(text, batch, lookup):
    """Validate identifiers against this batch only. Reject invented quotations."""
    value = clean(text, "回答", 14000)
    supplied = {r["eid"] for r in batch["input"]["evidence"]}
    question = batch["input"]["question"]
    tag, suffix = "", ""
    if m := _TAIL.search(value):
        tag = m[1]
        suffix = m[2].strip().strip("。.")
        value = value[:m.start()].strip()
    check(value and not _TAIL.search(value), "未能核对本次回答的格式。")
    draft = bool(batch.get("draftOnly") and is_single_task_draft(question,batch["input"]["evidence"]))
    if draft and tag == "讨论" and not suffix:
        tag = ""
    if tag in ("讨论", "待补"):
        check(not suffix and not _BAD_TAG.search(value), "说明中含有无法核对的引用。")
        if tag == "待补":
            return dict(unsupported=True, clarification=value, citations=[])
        return dict(kind="general", answer=value, citations=[])
    # Accept a compact list such as [S1, S2] but never drop a bad identifier.
    def expand(m):
        return "".join("[" + v.upper() + "]" for v in re.findall(r"[sS]\d+", m[0]))
    value = re.sub(r"[\[【]\s*[sS]\d+(?:\s*[,，、]\s*[sS]\d+)+\s*[\]】]", expand, value)
    value = _TAG.sub(lambda m: "[S" + m[1] + "]", value)
    check(not _BAD_TAG.search(_TAG.sub("", value)), "回答里有无法核对的引用。")
    check(re.fullmatch(r"(?:[sS]\d+|[\[\]【】,，、;；\s])*", suffix), "依据编号格式无法核对。")
    inline = ["S" + x for x in _TAG.findall(value)]
    refs = list(dict.fromkeys(inline + re.findall(r"S\d+", suffix.upper())))
    if draft and not refs and not tag:
        check(not re.search(r"【依据|\[依据|\[S\d|【S\d|(?:原文|原句)(?:是|为)",value),
              "草稿含未核对的引述。")
        refs = list(supplied)
    check(refs and set(refs) <= supplied, "没有找到对应的本轮依据。")
    for quote in re.findall(r"(?:原文(?:是|为|写道|规定|明确)?|原句(?:是|为)?)\s*[:：]?\s*[「“\"]([^」”\"\n]{4,})[」”\"]", value):
        check(any(source_quote(lookup[eid]["text"], quote) for eid in refs), "引述的原句未能在本轮依据中定位。")
    if draft or plain_body(question):
        value = re.sub(r"[ \t]*[\[【]S\d+[\]】]", "", value).strip()
    if draft:
        value = tidy_draft(value, question)
    # The model does not provide the text of a citation. Selecting an unknown
    # source or inventing a quote cannot create a link into another batch.
    citations = [dict(eid=eid, quote=lookup[eid]["text"]) for eid in refs]
    return dict(kind="grounded", answer=value, citations=citations)
