"""Cross-check the evidence and outputs of a comparison. Findings are challenges, never invented grades."""
from __future__ import annotations

from collections import defaultdict
import re

from . import bounds, obligations
from .util import compact


def status(row):
    return row.get("textStatus") or row["status"]


# An admission that a counterexample is possible is material even if the model calls it rare.
_CONCESSION = re.compile(
    r"无法(?:据此|直接)?(?:确认|证实|证明|判定|认定|保证|确保)|不能(?:据此|直接)?(?:确认|证明|认定|判定|确保)|"
    r"(?:不能|无法|不足以)(?:认定|证明)?(?:完全|全部|充分|完整|有效)(?:覆盖|满足|落实|对应)|"
    r"未(?:完全|全部|充分|完整)(?:覆盖|满足|落实)|不(?:符合|满足)(?:外规|要求|该项|规定)|"
    r"(?:会|仍|将|可能|导致|方才|已)(?:在.{0,6})?(?:晚于|迟于|超期|逾期|超出.{0,8}(?:时限|期限|上限))|"
    r"存在.{0,6}(?:超时|超期|逾期|不达标|未覆盖|不符合|违规|冲突)(?:情形|情况|问题|风险|可能)|"
    r"(?:需|有待)(?:再|要|进一步|另行|继续|结合其他材料)?(?:核实是否|查证|确认是否|核对是否|查看|补证|判断是否|补充证据)|"
    r"(?:隐含|隐性|暗含|可以推定|可推定|推测|可推知|间接推断|间接推定)|"
    r"(?:状态|进度|阶段)(?:持续|可以|足以|可|已)?(?:体现|代表|反映|表明|替代|等于|即为).{0,6}(?:期限|时限|到期日|截止日)|"
    r"(?:未明确|未要求|未规定|未列明|未写明|未涵盖|未直接|未体现|缺少|缺失)[^。；]{0,50}(?:但可推|可能通过|可能由|应该可以|亦属|等同于|可以视为)"
)
_DENIED = re.compile(r"(?:未(?:找到|定位到|发现|见到|检索到|获取)|没有(?:找到|发现|相关|对应|直接)|无(?:任何|直接|相关|对应)|缺乏直接).{0,20}(?:条文|条款|原文|制度|规定|依据|证据|一项|支撑)")
_DEADLINE = re.compile(r"(?:到期|届满|截止|期满|届止|届期)(?:日|之日|时间|时点)?(?:之)?前")
_LAST = re.compile(r"最后(?:一|1)(?:个)?(?:工作|自然|营业|交易)?日|届满日|到期日|期满日|截止日|截止当日|末日")
_LATER = re.compile(r"次(?:一|个|1)?(?:工作|自然|营业|交易)?日|下(?:一|个|1)(?:个)?(?:工作|自然|营业|交易)?日|翌日|次天|第二天|后首个工作日")
_WINDOW_WORDS = re.compile(r"时限|期限|间隔|上限|下限|逾期|超出|最长|短于|长于|更长|延后|过长|过短|小时|工作日|延迟|超过")
_FIELD = re.compile(r"(?:原始?|首次|初次|对应|原有|原)?[\u4e00-\u9fa5]{0,6}(?:编号|日期|时点|人员|期限|责任人|单号|识别码|流水号|状态|签名|姓名|账号|渠道|时间|名称|结果|依据|金额)")
_TRANSFER = re.compile(r"(?:依据?|按照?|参照|遵照|根据|见|适用)(?:本[^\W\d_]{1,10})?第[零〇一二两三四五六七八九十百千万\d]+条")
_WEAKER = re.compile(
    r"(?:内规|内部(?:制度|规定|标准)|本制度|现行规定|所引条款|执行口径|适用范围|实际要求|内部要求)"
    r"[^，。；]{0,16}?(?:更宽松|更加宽松|更宽泛|宽于(?:外规|监管)|较为宽松|放宽了|弱于|降低了(?:标准|要求)|不及外规)|"
    r"(?:边界值?|临界点?|临界值|等值|相等|等号|执行结果|强制要求|适用范围|实质|硬性条件|执行标准|处理结果)"
    r"[^。；，]{0,9}(?:不一致|相冲突|存在冲突|相悖|未覆盖|未落实|被排除|未纳入)|"
    r"(?:内规|内部规定|所引规定)(?:与外规|与监管要求)?(?:直接|明确|实质上?)?(?:冲突|相抵触|相悖|违反)|"
    r"(?:额外|另行|新增)(?:豁免|免除|放宽)(?:了|情形|范围|要求)")


def admits_gap(reason):
    """Challenge a substantive exception, not a mere wording or benign directional difference."""
    for part in re.split(r"[。；;\n]",compact(reason)):
        value = re.sub(r"(?:没有|并未|未曾|并非|不存在|不构成|未|不)(?:导致|出现|引起|涉及)?"
                       r"(?:更宽松|放宽了?|不一致|弱于|相冲突|冲突|新增豁免|实质(?:性)?(?:差异|冲突|不一致))", "", part)
        if re.search(r"(?:外规|监管要求)(?:比|较|相比于?)(?:内规|内部制度)[^，。；]{0,4}(?:宽松|更宽)",value):
            continue
        if re.search(r"(?:内规|内部制度|内控|实际标准|内部要求)(?:比外规|较外规|要求|标准|实质上?)?(?:更严|更高|更短|更早)",value):
            if not re.search(r"放宽了|更宽松|未覆盖|漏掉|被排除|弱于|不及外规",value):
                continue
        if _WEAKER.search(value):
            return True
    return False


def _grams(text):
    t = re.sub(r"第[〇零一二两三四五六七八九十百\d]+条|[\s，。、；《》]", "", text)
    return {t[i:i+2] for i in range(len(t)-1)}


def _similar(left, right):
    a, b = _grams(left), _grams(right)
    return len(a & b) >= 4 and len(a & b) / max(1, min(len(a), len(b))) >= .36


_MISSING_INPUT = re.compile(
    r"(?:输入|本批|本次|材料|资料|附件|当前|此处|本项|系统)(?:中|里|内|给出的|提供的)?(?:只有|仅[含有]|仅包括|仅提供|只提供)(?:了)?(?:外规|外部规章|外部法规|监管原文|监管文件)|"
    r"(?:^|[。，；,;]|输入|本批|本次|材料|资料|附件|当前|此处|本项|系统)(?:中|里|内)?(?:无|没有|未|未能|没有提供|未提供|未上传|未收到|未输入|未包含|不含|未给出|未提交|未附)(?:了|任何|一份|银行|本行|相应的|可供比对的|可供对照的|可用的)*(?:内规|内部制度|内部规章)(?:$|[，。；;,]|原文|文本|材料|可供|供比对|供对照)"
)
_ROUTE = re.compile(r"转交|转入|转至|转介|转办|移交|交由|按.{0,15}(?:办理|处理|执行)|进入.{0,12}流程")
_EXPLICIT_CONFLICT = re.compile(r"即(?:清除|清理|删除|销毁)|免予|免于|豁免|无需|无须|不予(?:记录|保存|登记)|可不(?:经|再|作|进行)|不(?:留存|采集|记录|保存)")


def reference_issues(facts, row, packet, parts, missing, deferred):
    """Challenge contradictions against the sent scope, without deciding compliance by similarity."""
    if status(row) not in ("待补证","依据不足","未见相关条文") or missing or deferred or not parts:
        return []
    text = compact(row.get("current","")+"。"+row.get("reason",""))
    refs = [compact(q) for f in facts for q in (f["quote"],*f.get("qualifiers",())) if q]
    if _MISSING_INPUT.search(text):
        return ["本次已附内规正文。逐份查阅实际制度与可定位原句，核对范围、排除和同义表述。若仍缺证据，具体说明缺哪项材料，不可声称没有输入制度。"]
    if (packet.get("relatedIds") and any(_TRANSFER.search(q) for q in refs)
            and any(_ROUTE.search(compact(v["quote"])) for v in row.get("evidence",()))
            and re.search(r"已.{0,16}(?:转|衔接|覆盖|办理|处理)|时点|期限|时限|时效|流程已|转交|转介",text)):
        return ["已引用执行入口。仅核实本项触发后是否进入被引流程，后续步骤或时点另有独立判断。若入口本身仍不清楚，明确缺少的转入条件及依据。"]
    if not row.get("evidence") and _DENIED.search(text):
        if any(_similar(q,part["text"]) for q in refs for part in parts.values()):
            return ["已有相近的制度条款。请重新核对主体、动作和适用条件，说明为何可用或不可用，不得仅按字面相似判为满足。"]
    return []


def candidate_refs(facts, parts):
    """Small, non-authoritative pointers for recovering lost evidence on the single-item retry."""
    tokens=set().union(*(_grams(f.get("quote","")) for f in facts))
    matches=[]
    for key, part in parts.items():
        other=_grams(part["text"])
        n=len(tokens & other)
        if n>=3:
            matches.append((n/max(1,len(tokens|other)),n,key))
    return [dict(policy=k[0],sid=k[1]) for _,_,k in sorted(matches,reverse=True)[:4]]


def partial_conflict(facts,row):
    """Flag an admitted contradiction in a compound finding, without relabelling missing fields."""
    if status(row)!="部分满足" or not row.get("evidence"):
        return False
    gap = compact(row.get("gap",""))
    cited = [compact(e["quote"]) for e in row["evidence"]]
    sources=[q for f in facts for q in (f["quote"],*f.get("qualifiers",[])) if q]
    if obligations.endpoint(sources,cited):
        return True
    if _EXPLICIT_CONFLICT.search(gap+compact(row.get("reason",""))) and any(_EXPLICIT_CONFLICT.search(t) for t in cited):
        return True
    if any(_DEADLINE.search(f["quote"]) for f in facts) and re.search(r"晚于|逾期|届满后|超过|迟于",gap):
        return any(_LAST.search(t) and _LATER.search(t) for t in cited)
    if re.search(r"低于|超过|高于|少于|短于|更宽|更长|放宽|未达到",gap):
        in_gap={(v["unit"],v["value"]) for v in bounds.scan(gap)}
        for f in facts:
            for q in [f["quote"],*f.get("qualifiers",())]:
                for x in bounds.scan(q):
                    if x["op"] not in ("上限","下限") or (x["unit"],x["value"]) not in in_gap:
                        continue
                    if any(y["unit"]==x["unit"] and y["value"]!=x["value"] and (y["unit"],y["value"]) in in_gap
                           for t in cited for y in bounds.scan(t)):
                        return True
    return False


def _clock(quote, inner, marker):
    """Do not compare a trigger with a deadline. Challenge, but never replace, a nonliteral comparison."""
    def limits(s):
        scan = bounds.scan(s)
        return [t for t in scan if t["op"] in ("上限", "下限", "间隔")]
    # Compare the specific sentence, not the only parseable number elsewhere in a paragraph.
    units = [q for q in re.split(r"[。；;\n]", inner) if q and _similar(quote, q)]
    if len(units) != 1:
        return ""
    inner = units[0]
    a, b = limits(quote), limits(inner)
    if len(a) != 1 or len(b) != 1 or not _similar(quote, inner):
        return ""
    relation = bounds.relation(a[0], b[0])
    if not relation or not _WINDOW_WORDS.search(marker + quote):
        return ""
    return relation


def concerns(facts, row, label, packet, missing):
    state, reason = status(row), compact(row.get("reason", ""))
    ev = row.get("evidence", [])
    quotes = [compact(e["quote"]) for e in ev]
    refs = [compact(q) for f in facts for q in (f.get("quote"),*f.get("qualifiers",())) if q]
    gap = compact(row.get("gap", ""))
    issues = []
    if state in ("未满足","部分满足"):
        if issue:=obligations.stricter_deadline(refs,quotes,gap+row.get("advice","")):
            issues.append(issue)
        if issue:=obligations.proposal_issue(refs,quotes,row.get("advice","")):
            issues.append(issue)
    if state == "满足":
        # A condition quoted in the negative is not a positive admission, e.g. “不会超期”.
        cleaned = re.sub(r"(?:不会|不可能|并非|避免|防止|不存在|不致|不应|不得)(?:导致|出现|有|发生)?(?:迟于|晚于|超期|逾期|超时|违规|冲突|超出)", "", reason)
        if _CONCESSION.search(cleaned) or admits_gap(reason):
            issues.append("结论为满足，理由却含未证实的推断、未覆盖要素或可能反例。逐项引用能排除反例的原句，否则重判。")
        for q in refs:
            if (re.search(r"(?:完成|结束|发生|生成|成立|触发|发现|签署|受理|确认)(?:之日|当日)?后", q)
                    and any(v["op"] == "上限" for v in bounds.scan(q))
                    and any(re.search(r"(?:收到|接收|收悉|接到|送达)[^。；]{0,26}(?:即时|立即|当即|马上|实时)", t) for t in quotes)
                    and not any(any(v["op"] == "上限" for v in bounds.scan(t)) for t in quotes)):
                issues.append("起算事件不同。收到后立即处理不能单独证明从上游事件起到处理完成的总时限。请同时引用上游提交或传递时限。")
            if _DEADLINE.search(q):
                if any(re.search(r"(?:" + _LAST.pattern + r")[^。；]{0,32}(?:" + _LATER.pattern + r")", t)
                       and not re.search(r"不得|不可|严禁|不能|不应|禁止|无需",t)
                       for t in quotes):
                    issues.append("核验最晚允许时点。内规同时出现末日和后续日期，检查最晚一日触发能否仍在外规截止前完成。")
            if re.search(r"不得.{0,16}(?:代为|代办|替代|委托|代理)", q) and any(
                    re.search(r"代办|代为|代替|替代|代理", t) for t in quotes) and not any(_similar(q,t) for t in quotes):
                subject = re.search(r"不得(?:要求|指示|强制|委托|让)([^，。；]{2,12}?)(?:将|交由|委托|通过|由)", q)
                if subject and not any(subject[1] in t for t in quotes):
                    issues.append("代为操作的委托主体或事项可能不同。请证明禁止代理的是本项同一对象和同一行为，不可将其他授权边界外推。")
    if state in ("待补证", "依据不足", "未见相关条文") and ev and not missing:
        if _DENIED.search(reason) and (len(ev) == 1 or any(_similar(q,t) for q in refs for t in quotes)):
            issues.append("同时引用了内规却称没有直接条文。回读引文，区分已覆盖、明示相反和确实缺失的决定性材料。")
    if state in ("满足", "部分满足", "待补证", "依据不足", "未见相关条文"):
        for q in refs:
            for t in quotes:
                rel = _clock(q, t, label + reason + gap)
                if rel == "更宽" and (state == "满足" or _WINDOW_WORDS.search(gap + reason)):
                    issues.append("存在同类数值更宽的迹象。若义务对象、动作和起算一致，时限单项应判未满足并引用冲突句。不同起算或不同分支须解释。")
                elif rel in ("相同", "更严") and state in ("待补证", "依据不足", "未见相关条文") and _DENIED.search(reason):
                    issues.append("所引内规含相同或更严数值。核对对象、起算、动作与单位，不要遗漏更严安排。")
    if state in ("未满足", "部分满足") and any(_TRANSFER.search(q) for q in refs):
        if packet.get("relatedIds") and re.search(r"(?:全部|所有|完整|未涵盖|未覆盖|未规定|未体现|未落实|未明确).{0,20}(?:条|流程|要求|规定|处理)", gap):
            issues.append("此项转引其他条文。只判断本项触发情形能否进入被引流程。被引条文自身的缺口仅在对应条文报告，勿重复要求已落实的措施。")
    return list(dict.fromkeys(issues))


def _same_field(first, other):
    # Use literal co-occurrence only to solicit review. Different evidence or complementary
    # subcontrols may legitimately support different decisions.
    key = (first["label"] + " " + first["text"])
    otherkey = other["label"] + " " + other["text"]
    gap = other["row"].get("gap", "")
    return any(w in otherkey and w in gap for w in _field_names(key))


def _field_names(s):
    for part in re.split(r"[\s、，。或及与和]", s):
        for m in _FIELD.finditer(part):
            value = re.sub(r"^(?:应|须|应当|负责|必须|逐笔|登记|记录|填列|填写|保存|列明|包括|载明|跟进|核实|填写的)+", "", m[0])
            for i in range(min(4, len(value)-2)):
                yield value[i:]


def group_issues(packet, parsed):
    """Review repeated representations of a field in the main provision and its annex as one unit."""
    if len(parsed) < 2:
        return {}
    facts = {f["id"]:f for f in packet["facts"]}
    items = []
    for i, c in enumerate(parsed):
        row = c["result"]
        if row.get("unavailable"):
            continue
        selected = [facts[v] for v in c["ids"]]
        items.append(dict(i=i, label=c["label"], row=row, state=status(row),
                          text=" ".join(f["quote"] for f in selected),
                          ids=set(c["ids"]), annex=any(f["principal"]!=f["sid"] for f in selected),
                          principals={f["principal"] for f in selected},
                          proof={(e["policy"], e["sid"]) for e in row["evidence"]}))
    issues = {}
    for a in items:
        if a["state"] not in ("满足","待补证","依据不足","未见相关条文"):
            continue
        for b in items:
            if a is b or b["state"] not in ("未满足","部分满足"):
                continue
            shared = a["proof"] & b["proof"]
            if not shared and a["proof"]:
                continue
            if (a["state"] == "满足" and shared and (a["annex"] or b["annex"])
                    and a["principals"] & b["principals"]
                    and re.search(r"(?:所需|全部|所有|各项|规定的|完整的?|要求的|必填)(?:记录)?(?:字段|要素|项目|信息)|(?:字段|要素)(?:均|全部|齐全|完整)",a["row"]["reason"])
                    and re.search(r"字段|要素|未记|不采集|未采集|缺失|缺少|未保留|未登记|未列明|未填|未留存",b["row"]["gap"])):
                issues[a["i"]] = "同一事项的附录或正文尚有字段缺口。若仅证明建立记录，限定结论范围并删除全部字段齐全的表述。"
                break
            if ((a["text"] == b["text"] and (a["label"] == b["label"] or _same_field(a,b))) or ((a["annex"] or b["annex"]) and _same_field(a,b)
                  and (a["state"] != "满足" or re.search(r"未明确|缺失|隐含|不确定|需进一步|未直接|未体现", a["row"]["reason"])))):
                issues[a["i"]] = "同组原文或附录的同一要素在 " + "、".join(sorted(b["ids"])) + " 被报告为缺口。请合并重复要求或提供不同适用范围及直接证据。"
                break
    return issues


def linked_drafts(packets, draft, make_draft):
    """Supply only decisions for principal/explicitly referenced sources, independent of request partitioning."""
    index = defaultdict(list)
    for g in packets:
        code = g["code"]
        for c in draft.get(code, ()):
            wanted = set(c["ids"])
            record = make_draft([c])[0]
            for sid in dict.fromkeys(f["principal"] for f in g["facts"] if f["id"] in wanted):
                index[sid].append((code, record))
    for g in packets:
        refs = dict.fromkeys([sid for s in g["sources"] for sid in s.get("related", [])] +
                             [s.get("principal",s["sid"]) for s in g["sources"]])
        linked = [dict(code=code, **rec) for sid in refs for code,rec in index.get(sid,[]) if code != g["code"]]
        if linked:
            g["linkedChecks"] = linked


def scope_referrals(items, packets):
    """Limit a pure hand-off conclusion to its own evidence after all review windows finish."""
    related = {k: v for p in packets for k, v in p.get("relatedIds", {}).items()}
    if not related:
        return
    unresolved = defaultdict(list)
    for group, row in items:
        if row.get("unavailable") or status(row) != "满足":
            for fact in group["facts"]:
                unresolved[fact["principal"]].append(group["title"])
    for group, row in items:
        if row.get("unavailable") or status(row) != "满足" or len(group["facts"]) != 1:
            continue
        fact = group["facts"][0]
        quote = compact(fact["quote"]).rstrip("。；;")
        ref = _TRANSFER.search(quote)
        if not ref or not re.fullmatch(r"(?:的?规定)?(?:另行|予以|进行)?(?:办理|处理|执行|操作|处置|履行)",quote[ref.end():]):
            continue
        # A time limit, extra duty or prerequisite is not a pure routing fact.
        if re.search(r"期限|时限|之前|之后|以内|日内|小时|分钟|同时|并且|还应|还须|不得|禁止|除外|[；;。]",quote[:ref.start()]):
            continue
        others = list(dict.fromkeys(label for sid in related.get(fact["sid"],())
                                    for label in unresolved.get(sid,()) if label != group["title"]))
        if others and any(_ROUTE.search(compact(e["quote"])) for e in row.get("evidence",())):
            row["current"] = "内规列明了转入相应流程的办理方式。"
            row["reason"] = ("本项只核实转入流程的要求。被引条文中的“" +
                             "”、“".join(others[:3]) + "”尚未确认全部满足，详见对应核对项。")
