"""Source-based comparison, followed by a separate challenge of the initial findings."""
from __future__ import annotations

import re
from collections import Counter

from . import bounds, consistency, controls, obligations, planning, policy_ai as ai
from .inference import SYSTEM, batches, organized
from .util import check, compact, dumps

_PROMPT = SYSTEM + """
你负责按原文核对制度。每个 groups.code 是一个取证范围，title 仅帮助定位，结论按能独立验证的义务生成。
先核验材料是否真实缺失。逐个对照 sources、context、关联正文、附录及内规原句，列举字段按含义逐个匹配。若字段齐全，不得仅以“内容待核实”要求补证。每项转引只判断入口或对象，不能据此声称被引流程的其他条件也满足。已有直接附录时，正文与附录中的同一缺口只列一次，入口和字段可分别核实。
涉及日期时先对齐起算事件和日历。同一起点和日历下，下一工作日等于第一个工作日，早于第二个工作日，不得把原有更早的截止改晚。到期时点前包含最后一天截止前。比较累计条件须保留原有计入及排除对象，逐一测试等值分支。若内规授权跳过强制核验或独立决策，说明可以生效的后果及有无同效的前置控制。
1. 以 sources 的正文和附录为依据，facts.id 定位本次需核的事实。subject、task、condition、target、deadline 是索引提示，须回读原文。context 是被引条文，仅供解释条件，不能在这里再开一条差异。不得用解读、处罚、标题、行业惯例或建议创造义务。义务仅见于定义、反例、非适用业务、其他主体、监管权限时说明边界。已届满的一次性安排与常设义务分别分析，不能用当前文本推断历史履行情况或建议改写已过期的时点。
2. 对齐主体、对象、场景、触发事件、起算、适用期、动作、例外和否定。区分常态与例外、初次与后续、义务与可选做法。不同责任人、可分别执行的动作、不同触发条件或结论分别给 check。同一控制的同义重复、正文和附件的补充释义只给一个判断。相同条件下对同一动作的多个要素可合并，一条修订能解决的同一缺口只报一次。不得把整个主题笼统判为部分满足，不能用一个已覆盖的动作证明另一个动作。每个输入 fact.id 必须恰好归入一个 check。
3. 联查给出的所有制度、相邻续句、其他章节、配套规定。逐项查找能推翻“未规定”的直接条文。名称相异但实质或程序等效视同覆盖，不为复刻标题、法律用语、条号或行文方式提出整改。其他制度已覆盖的要素必须从 gap/advice 删除。不同制度有未能消解的相反要求，应保留两处引用，说明边界。原文明确把决定性要素交由未提供的文件、台账或历史凭据决定时，deferredTo 写其名称，该要素待补证。未提供的材料不能推定为已覆盖或存在实质缺口。旁引其他材料不影响独立写明的义务。
4. 比数值前先识别约束方向。相同对象和起算点下，上限、最迟日期、最大间隔取更早或更短为更严，最低留存、最低比例、至少次数取更多或更长为更严。符合或更严即覆盖，不得建议将原有严格标准放宽。明确放宽强制标准、明确新增豁免或允许被禁止的行为属直接冲突。厘清大于和达到、等号、单位、首次与持续期限、起算与截止、节假日以及另有规定的例外。触发门槛、指定日期、固定值不按上限处理，不把不同计时单位或不同口径强行换算。数字提示仅供核对。
5. 每项 current 讲清已有规定，reason 简述可验证的依据。只有真实差异填 gap、advice。gap 只列未落实或冲突的动作及影响，advice 给最小修改，保留其他更严标准和例外，不得把建议新增的做法说成监管硬性要求。只依据给定范围，不推断实际违规。本轮 level 只描述条款缺口的固有影响，关键控制失效、硬性底线被突破且影响重大为高，流程有基础但缺关键执行要素为中，仅格式索引等轻微影响为低，覆盖和证据不足填待评估。禁止猜测同业处罚或生成 actions。
证据用输入 policies 里的 id 与该制度 parts 的 sid 定位，不能只凭段号跨制度引用。涉及跨段或跨文件的逐一列明。未满足必须另附 conflictQuote，逐字摘录内规中直接相反的完整原句，保留限制词。basisQuote 为本项所依外规原句，必须来自本项对应的 sources。label 用简短动宾词组写清控制对象。每字段不超过160字，仅返回 JSON，code 与 ids 原样复制。
"""
_PROMPT += """
判定前逐项完成以下自检。不输出思考过程，只保留一条能核验的判断理由。
· 对条件阈值核对刚好等于、相邻两侧与例外分支，区分计量对象、聚合范围、分母和取整规则。事件前的最短提前量与事件后的最长处理时长方向相反。若临界值被排除或条件被扩大，单独说明造成不同执行结果的情形。不得凭同一个数值判定等效。
· 只引用“按照某文件执行”不能证明被引要求的内容。若该文件已提供，还须引用其实际执行条款。只在另一事项旁引文件且本项已有独立规定，不妨碍本项判断。
· 用最不利的合法时点试算。允许在截止日审批、下一工作日才执行的，不能证明截止前完成。审批、发出、送达各有独立时点。收到后立即办理不能独自证明从另一事件起算的总时长，须联引上游时限。触发门槛与触发后时限分开判断。
· 逐一对照强制字段与责任层级。状态不能代替到期日，小组不能代替具名人员，记录自身的流水号不能证明绑定来源编号，除非原文给出明确关系。允许同义实现，必须能反查直接证据。列明了记录字段但少必填字段，通常是部分满足。决定性细节另引未提供手册才是待补证。同一份缺失材料不能反复派单。
· sources 与附录共同规定同一字段、时点或动作时将相应 ids 合为一项。用已指定的字段、触发条件和具体对象核对证据，不能仅因同段有相同词语判满足。涉及转引时只核对入口场景是否覆盖。linkedChecks 中可能有其他批次的初判，须回查原文，已在被引条文处理的缺口不得二次报告。
· 以本项义务为粒度。已有措施但写明更宽的强制时限、特定情形违反上限、规定明确排除必须覆盖的对象，时限或例外单项属于未满足。只欠一项必填字段且没有相反规定才考虑部分满足。满足必须经得起所有适用分支的检验，不能从可能、暗示或惯例推断。未找到证据时先查被引制度段及相关附件。不存在直接冲突时不可虚构 conflictQuote。
· 仅对未落实部分评估影响。对象、客户或业务的风险标签不能代替缺口等级。已有控制但执行偏迟、现有留痕缺少可追溯关联，需解释剩余控制，通常为中。关键操作可直接绕过或证据不可恢复才考虑高。已有唯一标识仅排列格式不统一可为低。正文不得输出系统文件 ID。
· 对每个触发条件把等值代回内外规，连读上下句、另段和附录中的排除、免办、默认处理及补充保障。相同口径下若存在一个必需执行而获准跳过的分支，不得填满足。也须核实更严格的替代保障。reason 必须与 status 相符，冲突须写明最小反例和直接相反的原句。
· facts 中的 qualifiers 是同一动作的原文限定，适用时与主句一并判断。已另列为独立事实的例外动作按其编号处理，切勿在一般规则下重复报告。正文只规定建档而附录列字段时，可分开核对建档与字段，不能在字段有缺口时笼统声称全部字段达标。
· 建议只补足原句能证明的缺口，保留最低限度、最高限度、例外终止条件和适用范围。不能把限期约束扩大成永久禁止，不能把可选权限改作强制步骤。正文用制度简称与原条号，内部文件、段落和事实编号只放在结构化引用字段。
· policies 已含本次送审的制度原文。查明适用范围时要对照业务对象、执行条件与排除条件，不能因为制度标题不同、按业务分册或未叫“适用范围”就声称没有提供内规。对照候选 evidenceHints 只作查找线索，须查阅原句。具体缺少的配套文件写入 deferredTo。
· 分离“进入所指流程”与“流程内每个动作”。入口有明确规定且被引流程可查，不得因为下游另有时限冲突就把入口写为待补证。分支中明示跳过强制动作、主动删除必留信息或设置更宽标准，应列出该分支的直接冲突原句。只有多个要素不可分拆且同时存在已覆盖和冲突要素时可保留部分满足，此时也要提供 conflictQuote。
· 若某项仅承接另一项的统一口径，假设主规则修正并检查是否还存在独立缺口。没有独立缺口时注明承接关系，不重复报告。不因正常期不足推定另有条件保护的情形也会失效。
"""
_FORMAL = """
只对本批评估日现行的内规作判断。status 仅用 满足、部分满足、未满足、待补证。满足表示共同覆盖全部适用要素。部分满足只用于同一控制有直接依据但仍缺部分必要要素。未满足只用于与明确要求直接冲突。三者均须提供直接 evidence。没有直接引文、适用条件或决定性材料不足、无法判断均填待补证，写明确切边界，不派工作。
"""
_TEXT = """
仅对照上传文本，忽略版本状态，不作正式合规判断。status 仅用 满足、部分满足、未满足、未见相关条文、依据不足。前两者分别指等效完整覆盖、同一控制仅有部分要素。未满足只用于内规与明确要求直接冲突。前三类均须直接 evidence。全范围无对应条文写未见相关条文。适用范围、配套材料或证据有疑问填依据不足。不要因为版本问题跳过文本比较。
"""
_SCHEMA = """
{"rows":[{"code":"输入编号","checks":[{"ids":["事实编号"],"label":"动作及对象","status":"判断","basisQuote":"外规原句","current":"已有安排或证据边界","gap":"","level":"待评估","reason":"依据","advice":"","deferredTo":"","conflictQuote":"","evidence":[{"policy":"制度id","sid":"段号"}]}]}]}
"""
_CHALLENGE = """
独立复核。draft 仅是可能错误的候选。先重新回读原句和所有给定内规，主动找反证，允许推翻已有结论、拆分或合并。对每项差异，确认其确由外规强制要求，并检查是否已有更严、等效、跨条款或附录证据。逐个核实证据能否证明每个“已覆盖”动作。对数字分别重算，明确变化方向、同一对象与起算点，不能以文字不同报缺口。检查尚未提供的转引材料、非适用情形以及重复报告。发现疑点时按原文重判，缺乏证据时保留不确定性。只给最终完整结果，不提初稿和复核过程。
"""
_RETRY = """
上次存在编号、引用、分组或结论问题。只重做本次给出的 code，逐一核对 ids，不省略事实。证据不够时明确说明，不能制造原句。检查 issues 中列出的疑点并按原文重新判断。
每个重试组只处理 facts 中的一个事实，仅返回一个 check。relatedDecisions 是同组已核实的其他判断，供核对范围，不得再返回其编号、重复报告或用其代替直接证据。只使用当前 code，连同后缀原样返回。
"""


def _wire(packet):
    payload = {k: packet[k] for k in ("code", "title", "facts", "sources", "context")}
    nums = {f["id"]: h for f in packet["facts"] if (h := bounds.hints("\n".join(controls.quotes([f]))))}
    if nums:
        payload["numberHints"] = nums
    if packet.get("linkedChecks"):
        payload["linkedChecks"] = packet["linkedChecks"]
    return payload


def _held(code, msg, proof, text_only, *, unavailable=False):
    row = ai._waiting(code, msg, proof)
    row.update(current=msg, reviewState="需补证")
    if unavailable:
        row.update(unavailable=True, reviewState="复核未完成")
    if text_only:
        row.update(textStatus="依据不足", textLevel="待评估")
    return row


def _unresolved(group, text_only, message, draft=None, *, unavailable=True):
    if draft:
        return [dict(c, result=_held(group["code"], message, c["result"]["evidence"], text_only, unavailable=unavailable))
                for c in draft]
    return [dict(ids=[f["id"]], label=f.get("task","")[:50],
                 result=_held(group["code"], message, [], text_only, unavailable=unavailable)) for f in group["facts"]]


def _parse(raw, packet, policies, parts, valid, text_only):
    if not isinstance(raw, dict):
        return None, ["缺少对应结果或编号重复。"]
    facts = {f["id"]: f for f in packet["facts"]}
    values = raw.get("checks")
    simple = values is None and len(facts) == 1 and "status" in raw
    if simple:
        # Older providers may return the flat, single-obligation format.
        values = [dict(raw, ids=raw.get("ids", list(facts)))]
    if not isinstance(values, list) or not values or any(not isinstance(v, dict) for v in values):
        return None, ["每个 code 须提供 checks。"]
    ids = [v.get("ids") for v in values]
    if not all(isinstance(keys, list) and keys and all(isinstance(k, str) for k in keys) for keys in ids):
        return None, ["每个 check 须提供非空 ids。"]
    flat = [k for keys in ids for k in keys]
    if sorted(flat) != sorted(facts):
        return None, ["本组事实编号须完整、无重复。仅使用 " + "、".join(facts)]
    parsed, issues = [], []
    for v in values:
        keys = v["ids"]
        label = ai._text(v.get("label"), 50)
        def hold(msg):
            issues.append("、".join(keys) + " " + msg)
            parsed.append(dict(ids=keys, label=label,
                               result=_held(packet["code"], msg, [], text_only, unavailable=True)))
        selected = [facts[k] for k in keys]
        scope = {i for f in selected for i in (f["sid"], f["principal"])}
        status = ai._text(v.get("status"))
        refs = ai._references(v, parts, need_quote=True, full_part=True)
        if refs is None:
            hold("所引制度段号或内容未通过校验，暂不作判断。")
            continue
        # Always recover the full paragraph after checking any optional partial quotation.
        value = dict(v, evidence=[dict(policy=e["policy"], sid=e["sid"]) for e in refs])
        row = (ai._text_result(value, packet["code"], parts) if text_only
               else ai._read(value, packet["code"], parts, valid, anchored=True))
        if row is None:
            hold("本项的状态、判断理由或直接证据不完整。")
            continue
        row.pop("actions", None)
        problems = []
        basis = ai._text(v.get("basisQuote"), 800)
        originals = [s["text"] for s in packet["sources"] if s["sid"] in scope]
        if not originals:
            originals = [f["quote"] for f in selected]
        if basis and not any(ai._quote(t, basis) or compact(t) == compact(basis) for t in originals):
            problems.append("外规依据与所引原文不符。")
        elif basis and not any(compact(q) in compact(basis) or compact(basis) in compact(q)
                               for q in controls.quotes(selected)):
            problems.append("外规依据没有对应到本项动作的引文。")
        elif basis:
            row["basisQuote"] = basis
        if status in ("部分满足","未满足") and not simple and not basis:
            problems.append("差异缺少外规原句，请逐字提供 basisQuote。")
        if status == "未满足":
            conflict = ai._text(v.get("conflictQuote"), 700)
            if not conflict and simple and len(refs) == 1 and v["evidence"][0].get("quote"):
                conflict = refs[0]["quote"]
            if not conflict or not any(ai._quote(p["quote"], conflict) for p in row["evidence"]):
                problems.append("直接冲突缺乏可定位的相反内规原句。")
            else:
                row["conflictQuote"] = conflict
        if status in ("部分满足", "未满足") and not row.get("advice"):
            problems.append("差异缺少对应修改建议。")
        if status in ("满足", "部分满足", "未满足"):
            problems.extend(bounds.inspect(selected, row["evidence"], row))
        if status in ("部分满足", "未满足") and row.get("advice"):
            source = "\n".join(controls.quotes(selected))
            if issue := planning.scope_issue(source,row["advice"]):
                row["advice"] = planning.safe_advice(source,row["advice"])
                row["adviceNote"] = issue
        deferred = ai._text(v.get("deferredTo"), 130)
        missing = bounds.missing_references(row["evidence"], policies)
        problems.extend(obligations.evidence_issues(selected,row,packet,missing,deferred))
        if deferred and (name:=bounds._name(deferred)) and any(
                bounds._name(d.get("title",""))==name and any(p.get("text","").strip() for p in d.get("parts",()))
                for d in policies):
            problems.append("所指配套制度已随本批提供。请核查其中的相关段落。若仍缺少其他附件或版本，请写明具体缺少的材料。")
        problems.extend(consistency.reference_issues(selected,row,packet,parts,missing,deferred))
        if consistency.partial_conflict(selected,row):
            quote=ai._text(v.get("conflictQuote"),700)
            validated=next((q for p in row["evidence"] if (q:=ai._quote(p["quote"],quote))),"")
            if validated:
                row.update(conflictQuote=validated,branchConflict=True)
            elif not packet.get("checkBranch"):
                problems.append("引文提示存在直接冲突。核对同一对象、适用分支和数字方向。明确相反时填未满足并逐字摘录相反句。若多要素必须合并，请明确冲突分支并附相反原句。")
            else:
                # Do not erase a verified material gap just because the repeat call
                # cannot isolate an additional verbatim quote from a multi-part paragraph.
                row["branchReview"]=True
        problems.extend(consistency.concerns(selected, row, label, packet, missing))
        if status == "满足" and bounds.referral_only(row["evidence"]):
            problems.append("仅引述了转引关系，须一并引用配套制度中能证明本项的执行原句。若缺少配套制度，请保留证据不足的结论。")
        if status in ("满足", "部分满足", "未满足") and (
                deferred or (missing and status == "部分满足" and (
                    any(name in (row["gap"] + row["reason"]) for name in missing)
                    or re.search(r"未(?:提[供交]|随附|收录|上传|附|见).{0,12}(?:配套|另行|细则|规定|附件|规程|办法|文件|手册|材料)", row["reason"] + row["gap"])
                    or (len(row["evidence"]) == 1 and re.search(
                        r"(?:另行|具体|有关|依|按|详见|见)[^。；]{0,14}《[^》]+》(?:另行)?(?:办理|规定|执行|为准|处理|操作)",
                        compact(row["evidence"][0]["quote"])))))):
            problems.append("决定性内容转引其他材料，本批引文无法单独证明该项。")
        if status in ("待补证", "依据不足"):
            row.update(advice="", gap="", reviewState="需补证")
        if problems:
            issues.extend("、".join(keys) + " " + msg for msg in problems)
            row = _held(packet["code"], " ".join(problems), row["evidence"], text_only, unavailable=True)
        parsed.append(dict(ids=keys, label=label, result=row))
    for i, msg in consistency.group_issues(packet, parsed).items():
        item = parsed[i]
        issues.append("、".join(item["ids"]) + " " + msg)
        item["result"] = _held(packet["code"], msg, item["result"]["evidence"], text_only, unavailable=True)
    return parsed, issues


def _draft(items):
    rows = []
    for c in items:
        r = c["result"]
        info = {k: r[k] for k in ("current", "gap", "reason", "adviceNote") if r.get(k)}
        info.update(ids=c["ids"], status=r.get("textStatus") or r["status"],
                    references=[dict(policy=e["policy"], sid=e["sid"]) for e in r["evidence"]])
        rows.append(info)
    return rows


def _confirmed_siblings(raw, group, initial, policies, parts, valid, text_only):
    """A damaged review can confirm an unambiguous sibling only with its own checked evidence."""
    checks = raw.get("checks") if isinstance(raw,dict) else None
    if not initial or not isinstance(checks,list) or len(group["facts"]) < 2:
        return []
    occurrences = Counter()
    for v in checks:
        if not isinstance(v,dict) or not isinstance(v.get("ids"),list) or not all(isinstance(k,str) for k in v["ids"]):
            return []
        occurrences.update(v["ids"])
    def signature(row):
        return consistency.status(row), {(e["policy"],e["sid"]) for e in row["evidence"]}
    trusted = {frozenset(c["ids"]):signature(c["result"]) for c in initial
               if not c["result"].get("unavailable") and c["result"].get("evidence")}
    result = []
    for item in checks:
        keys = frozenset(item["ids"])
        if keys not in trusted or any(occurrences[k]!=1 for k in keys):
            continue
        part = dict(group,facts=[f for f in group["facts"] if f["id"] in keys])
        parsed,errors = _parse(dict(checks=[item]),part,policies,parts,valid,text_only)
        if parsed and not errors and signature(parsed[0]["result"])==trusted[keys]:
            result.append(parsed[0])  # Never copy an initial verdict into the review.
    failed = consistency.group_issues(group,result)
    return [item for n,item in enumerate(result) if n not in failed]


def _round(provider, stop, header, day, policies, groups, text_only, draft):
    """One bounded retry. A valid sibling never depends on a later, malformed retry."""
    final = draft is not None
    parts = ai._parts(policies)
    valid = {d["id"] for d in policies if d["eligible"] == "现行"}
    prompt = _PROMPT + (_TEXT if text_only else _FORMAL) + (_CHALLENGE if final else "") + _SCHEMA

    def send(packets, retry=False):
        reply = ai._chat(provider, stop, prompt + (_RETRY if retry else ""), stage="policy-compare",
                         phase="review" if final else "initial", day=day, external=header, groups=packets, policies=policies)
        return organized(reply, {p["code"] for p in packets}, "code")

    original = {}
    for group in groups:
        code = group["code"]
        original[code] = _wire(group)
        if final:
            original[code]["draft"] = _draft(draft[code])
    replies = send(list(original.values()))
    result, retries = {}, []
    for g in groups:
        code = g["code"]
        parsed, errors = _parse(replies.get(code), g, policies, parts, valid, text_only)
        if final and parsed is None:
            parsed = _confirmed_siblings(replies.get(code),g,draft[code],policies,parts,valid,text_only)
        result[code] = [c for c in parsed or () if not c["result"].get("unavailable")]
        if not errors:
            continue
        # Rebuild disputed or missing checks exclusively from input IDs. Retain original context.
        done = {k for c in result[code] for k in c["ids"]}
        pending = [f for f in g["facts"] if f["id"] not in done]
        for n, f in enumerate(pending, 1):
            key = f["id"]
            unit = dict(g, code=code if len(g["facts"]) == 1 else f"{code}~{n}", facts=[f],checkBranch=True)
            packet = _wire(unit)
            if hints:=consistency.candidate_refs([f],parts):
                packet["evidenceHints"]=hints
            packet["issues"] = [m for m in errors if key in m.split(" ",1)[0].split("、")] or (
                errors if not parsed and len(g["facts"]) == 1 else ["请按本次唯一的事实编号复查，其他条款仅供参考。"])
            previous = [c for c in (draft or {}).get(code, ()) if key in c["ids"]]
            if final:
                packet["draft"] = [dict(d, ids=[key]) for d in _draft(previous)]
            if done:
                packet["relatedDecisions"] = _draft(result[code])
            checked = next((c for c in parsed or () if key in c["ids"]), None)
            refs = (checked or {}).get("result", {}).get("evidence") or (
                previous[0]["result"]["evidence"] if previous else [])
            msg = (checked or {}).get("result",{}).get("reason") or "回复未能完整对应原文，暂不作判断。"
            failed = dict(ids=[key], label=(checked or {}).get("label") or f.get("task","")[:50],
                          result=_held(code, msg, refs, text_only, unavailable=True))
            retries.append((code, unit, packet, failed))

    # Bound both output size and the growth from re-sending full source paragraphs.
    capacity = ai.REQUEST_LIMIT - len(dumps(policies))
    by_code = {packet["code"]:(code,unit,failed) for code,unit,packet,failed in retries}
    for block in batches([packet for _,_,packet,_ in retries], 6, max(1, min(13500, capacity-8))):
        packets = [packet for packet in block if len(dumps([packet])) <= capacity]
        repaired = send(packets, retry=True) if packets else {}
        for packet in block:
            code, unit, failed = by_code[packet["code"]]
            answer, issues = _parse(repaired.get(unit["code"]), unit, policies, parts, valid, text_only)
            if not answer:
                result[code].append(failed)
                continue
            item, = answer
            if issues and not item["result"]["evidence"] and failed["result"]["evidence"]:
                item["result"] = _held(code, item["result"]["reason"], failed["result"]["evidence"],
                                       text_only, unavailable=True)
            item["result"]["code"] = code
            result[code].append(item)
    # Cross-check again after reassembly. Initial drafts are never substituted for a final verdict.
    for g in groups:
        code = g["code"]
        for i, msg in consistency.group_issues(g, result[code]).items():
            item = result[code][i]
            item["result"] = _held(code, msg, item["result"]["evidence"], text_only, unavailable=True)
    return result


def _neighbors(docs, selected):
    refs = set(selected)
    for d in docs:
        for i, part in enumerate(d["parts"]):
            if (d["id"], part["sid"]) in refs:
                selected.update((d["id"], p["sid"]) for p in d["parts"][max(0, i-1):i+2])
    return selected


def compare(provider, policies, external, day, stop, progress, *, text_only, trends):
    """No final decisions from a dropped window, incomplete set of fact ids or failed review."""
    ai._active(stop)
    packets = controls.prepare(external)
    header = {k: external.get(k, "") for k in ("id", "title", "topic", "version", "effective")}
    header.update(deferActions=True, trendAssessment=trends)
    docs = ai._documents(policies, day)
    for d, p in zip(docs, policies, strict=True):
        for part in d["parts"]:
            if hints := bounds.hints(part["text"]):
                part["numberHints"] = hints
        if p.get("versionDecision", {}).get("state") == "现行":
            d["关联说明"] = [s["quote"] for s in p.get("sources", ()) if s.get("event") == "context"]
    if not text_only:
        docs = [d for d in docs if d["eligible"] == "现行"]
    check(docs, "没有可用的内规。")
    windows = ai._windows(docs)
    selected = None
    if len(windows) > 1:
        selected = ai._gather(provider, stop, windows, packets, header, progress)
    initial, final, active = {}, {}, []
    for g in packets:
        code = g["code"]
        if selected is not None and not selected.get(code):
            msg = ("部分内规未完成取证，暂不判断。" if code not in selected else
                   "在本批内规中没有定位到可直接判定该项的条文。")
            final[code] = _unresolved(g, text_only, msg, unavailable=code not in selected)
        else:
            active.append(g)

    def schedule(items, queue, draft):
        if not items:
            return
        scope = None if selected is None else set().union(*(selected[g["code"]] for g in items))
        if scope is not None:
            _neighbors(docs, scope)
        candidates = ai._scope(docs, scope)
        cost = len(dumps(candidates)) + len(dumps([_wire(g) for g in items]))
        if draft is not None:
            cost += sum(len(dumps(_draft(draft[g["code"]]))) for g in items)
        if cost > ai.REQUEST_LIMIT:
            if len(items) > 1:
                middle = len(items) // 2
                schedule(items[:middle], queue, draft)
                schedule(items[middle:], queue, draft)
            else:
                g = items[0]
                final[g["code"]] = _unresolved(g, text_only, "单项的完整依据超过可核对范围，暂不作判断。")
            return
        queue.append((provider, stop, header, day, candidates, items, text_only, draft))

    for draft, result, action in ((None, initial, "分项核对原文"), (initial, final, "跨制度反向查证")):
        jobs = []
        todo = [g for g in active if g["code"] not in final]
        if draft is not None:
            consistency.linked_drafts(todo, draft, _draft)
        for group in batches(todo, 4, 13500):
            schedule(group, jobs, draft)
        progress(f"AI 正在{action}（0/{len(jobs)} 批）")
        for i, answers in enumerate(ai._parallel(provider, stop, _round, jobs), 1):
            result.update(answers)
            progress(f"AI 正在{action}（{i}/{len(jobs)} 批）")
    ai._active(stop)
    items = [pair for g in packets for pair in controls.split(g, final[g["code"]])]
    consistency.scope_referrals(items, packets)
    expected = [f["id"] for g in packets for f in g["facts"]]
    check(sorted(k for _, r in items for k in r["factIds"]) == sorted(expected)
          and len(items) == len({g["code"] for g, _ in items}), "分项依据归属异常，本次结果未保存。")
    docs = [header, *docs]
    return [(controls.readable(g, docs), controls.readable(r, docs)) for g, r in items]
