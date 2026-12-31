"""Check directions of comparable limits. Never order different clocks, triggers or entities."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
import re
import unicodedata

from .synthesis import _number
from .util import compact

_NUM = r"(?:[0-9]+(?:\.[0-9]+)?[十百千万亿]{0,2}|[零〇一二两三四五六七八九十百千万亿]+)"
_UNIT = r"个?(?:工作日|自然日|交易日|营业日|日历日|日|天|小时|分钟|秒|周|月|季度|年|次|人|户|份|笔|台|件|美元|港元|欧元|日元|元|%|倍|吨|千克|公斤|升|箱|批|辆|套|名|张|项)"
_DATE = r"(?<!\d)(?P<y>\d{4})[年./-](?P<m>\d{1,2})[月./-](?P<d>\d{1,2})(?!\d)日?"
_LIMIT = re.compile(rf"{_DATE}|(?P<n>{_NUM})(?P<u>{_UNIT})")
_AT_END = re.compile(r"(?:达到|达|超过|高于|多于|低于|少于|小于|大于|累计满|满|等于|为第|每满|自第)$")
_UP = re.compile(r"(?:不超过|不得超过|不得多于|不多于|不得高于|不高于|最高(?:为)?|(?:至多|最多)(?:可)?(?:延长|顺延|延迟|延展)?|最迟(?:于|为)?|不晚于|不得晚于|上限(?:为)?|≤|<=)$")
_DOWN = re.compile(r"(?:至少(?:为)?|不少于|不得少于|不得低于|不低于|不短于|最低(?:为)?|最少|下限(?:为)?|≥|>=)$")
_KEEP = re.compile(r"(?:留存|保存|保留|保管)(?:期|年限|时长|期限)?(?:为|是|满)?$")
_DURATION = {"日", "工作日", "自然日", "交易日", "营业日", "周", "月", "季度", "年", "小时", "分钟", "秒"}
_TRIGGER = re.compile(r"(?<!不)(?<!不得)(?<!未)(?<!并非)(?P<op>达到|超过|高于|大于|多于|小于|低于|少于|>=|<=|[≥≤<>])$")
_COMPARATOR = {"达到": "≥", ">=": "≥", "<=": "≤", "超过": ">", "高于": ">", "大于": ">",
               "多于": ">", "小于": "<", "低于": "<", "少于": "<"}
_LEADING = re.compile(r"^(?:第[0-9零〇一二两三四五六七八九十百千万]+[条项款](?:之[一二三四五六七八九十\d]+)?|[（(][一二三四五六七八九十\d]+[)）])")
_CAVEAT = re.compile(r"但|除外|另有|豁免|可以不|可免|尚未|无需|无须|或者|或经|特殊情况|如遇|不适用")
_REFERENCE = re.compile(r"(?:另(?:行)?(?:依|按|见)|依照|根据|参照|按照|详见|见|按|依|适用|遵照|遵循|执行|转引|援引)《([^《》\n]{2,80})》|《([^《》\n]{2,80})》(中|另行|规定|执行|办理|为准)")


def _text(s):
    text = compact(unicodedata.normalize("NFKC", s or ""))
    text = re.sub(r"[零壹贰貳叁參肆伍陆陸柒捌玖拾佰仟萬億]+(?=圆|元|美元|港元|欧元|日元|%|[个台份年天日次笔人])",
                  lambda m:m[0].translate(str.maketrans("壹贰貳叁參肆伍陆陸柒捌玖拾佰仟萬億","一二二三三四五六六七八九十百千万亿")),text)
    text = re.sub(rf"({_NUM})圆",r"\1元",text)
    text = re.sub(r"(?<=\d)[,，](?=\d{3}(?!\d))", "", text)
    # Working copy for comparison only. Preserve currencies and never convert between them.
    text = re.sub(rf"(?:人民币|CNY|RMB|¥)({_NUM})(?:元)?(?![0-9.零〇一二两三四五六七八九十百千万亿]|美元|欧元|港元|日元|英镑|USD|EUR|HKD|JPY)",r"\1元",text,flags=re.I)
    return re.sub(rf"百分之({_NUM})", r"\1%", text)


def scan(s):
    """Record comparator and source independently. An unlabeled number is never a hard limit."""
    line = _text(s)
    result = []
    for m in _LIMIT.finditer(line):
        before, after = line[:m.start()], line[m.end():]
        if m["y"]:
            try:
                value = date(int(m["y"]), int(m["m"]), int(m["d"])).isoformat()
            except ValueError:
                continue
            unit = "日期"
        else:
            unit = m["u"].removeprefix("个")
            unit = {"天": "日", "日历日": "自然日"}.get(unit, unit)
            if before.endswith("同") and m["n"]=="一" and unit in _DURATION:
                continue  # A scope qualifier is not an independent numerical deadline.
            value = _number(m["n"])
            if not re.fullmatch(r"\d+(?:\.\d+)?", value):
                continue
        trigger = _TRIGGER.search(before) if unit != "日期" else None
        if trigger and (re.match(r"^(?:时|者|的|则|后|即|起|须|应|,)",after)
                        or trigger["op"] in ("达到", "超过", "高于", "大于", "小于", "多于", "低于", "少于")):
            op = "触发或起算"
        elif before.endswith("第") or re.search(r"^(?:及以上|以上|以下|及以下)(?:时|的|者)", after):
            op = "触发或起算"
        elif _UP.search(before):
            op = "上限"
        elif _DOWN.search(before) or (
            unit == "%" and re.search(r"(?:不得低于|不低于|不少于|不得少于|至少为)[^,;。:的]{1,14}的$", before)
        ):
            op = "下限"
        elif unit in _DURATION and (before.endswith("提前") or (
            after.startswith(("以前","之前","前")) and not after.startswith(("前后","前往"))
            and before and not before.endswith(("后", "起", "至", "月", "年", "季度", "日", "号", "每"))
        )):
            # A minimum lead time before an event runs in the opposite direction to a delay after it.
            op = "下限"
        elif _AT_END.search(before) or after.startswith(("以上时", "及以上的", "及以上时", "以下的", "以下时", "及以下时", "后起", "起算", "起施行", "起生效")):
            op = "触发或起算"
        elif after.startswith(("以内", "之内", "内", "以前", "之前", "前", "为止")) or (unit == "日期" and re.search(r"(?:截至|截止(?:到|至|日期为)?)$", before)):
            op = "上限"
        elif after.startswith(("以上", "及以上")) or _KEEP.search(before):
            op = "下限"
        elif after.startswith(("以下", "及以下")):
            op = "上限"
        elif before.endswith("每") and unit in _DURATION:
            op = "间隔"
        else:
            op = "待定"
        result.append(dict(raw=m[0], value=value, unit=unit, op=op, start=m.start(), end=m.end()))
        if trigger and op == "触发或起算":
            result[-1].update(comparator=_COMPARATOR.get(trigger["op"],trigger["op"]), opStart=trigger.start())
        elif op=="触发或起算" and after.startswith(("及以上","以上","及以下","以下")):
            result[-1].update(comparator="≥" if "上" in after[:3] else "≤",opStart=m.start())
    return result


def hints(s):
    return [v["raw"] + "→" + v.get("comparator","") + v["value"] + ("" if v["unit"] == "日期" else v["unit"]) + "·" + v["op"]
            for v in scan(s) if v["op"] != "待定"]


def relation(ext, inner):
    """Order two values only after the caller has verified that they govern the same action."""
    if ext["unit"] != inner["unit"] or ext["op"] != inner["op"] or ext["op"] not in ("上限", "下限", "间隔"):
        return ""
    a, b = ext["value"], inner["value"]
    if ext["unit"] != "日期":
        a, b = Decimal(a), Decimal(b)
    if a == b:
        return "相同"
    return "更严" if (b < a) == (ext["op"] != "下限") else "更宽"


def _frame(s, marker):
    s = _text(s)
    return _LEADING.sub("", s[:marker["start"]] + "#" + s[marker["end"]:]).strip("。,.、;:")



_EQUAL = re.compile(r"(?:恰好?为|正好为?|恰好?|正好)?(?:等于|正值|恰为|刚好为|刚好达到|恰好为|正好为|刚好|正好|恰好|整为|恰逢|刚达|刚满)$")
_BYPASS = re.compile(r"(?:无需|无须|不必|免予|不需要|免除|免于|豁免|自动|直接|照常|按原|不再|可以不|可不|仍可|不触发|例外)")
_EXCEPTION = re.compile(r"(?:含本数|包含本数|不含本数|含等号|不包括|[（(](?:不?含|包括)|[（(](?:不?含)?本数)")


def _clause_pairs(text):
    """Extract trigger direction and equal-value clauses without assuming different scopes are comparable."""
    for sentence in re.split(r"[。；;！？\n]",_text(text)):
        sentence = _LEADING.sub("",sentence)
        if not sentence:
            continue
        for v in scan(sentence):
            prefix = sentence[:v["start"]]
            equality = _EQUAL.search(prefix)
            op = v.get("comparator") or ("=" if equality else "")
            if not op or _EXCEPTION.search(sentence) or (equality and prefix[:equality.start()].endswith("不")):
                continue
            left = prefix[:v["opStart"]] if "opStart" in v else prefix[:equality.start()]
            right = re.sub(r"^(?:及?以[上下])?(?:时|的|者|则|后|即|起|,)*","",sentence[v['end']:])
            yield (v["unit"],v["value"]), op, left, right


def _shared_action(a,b):
    """Require substantive common action wording, not just an amount, modal verb or date."""
    def tokens(s):
        s=re.sub(r"应当|规定|必须|时应|应由|应在|当日|需要|按照|进行|同时|以内|之内|工作日|自然日|交易日|同一|阈值"," ",s)
        return {z[i:i+2] for z in re.findall(r"[一-龥A-Za-z]{2,}",s) for i in range(len(z)-1)}
    words=tokens(a) & tokens(b)
    return len(words)>=2 or bool(words and min(len(a),len(b))<=5)


def _comparable_scope(a,b):
    def simplify(s):
        return re.sub(r"累计|累积|合计|总计|总量|总数|数量|金额|达到|当日|当月|总额|总和", "累计",s)
    a,b = map(simplify,(a.rsplit(",",1)[-1],b.rsplit(",",1)[-1]))
    if a == b or (a and b and (a.endswith(b) or b.endswith(a))):
        return True
    return False


def _lost_endpoint(s, t, other=()):
    """Flag a missing endpoint for review, allowing an explicit equal-value safeguard elsewhere."""
    guards=list(_clause_pairs(t))
    if not guards:
        return False
    for value,external,left,right in _clause_pairs(s):
        if external not in ("≥","≤") or not right or _CAVEAT.search(right):
            continue
        narrowed=">" if external=="≥" else "<"
        for number,op,subject,action in guards:
            if number!=value or op!=narrowed:
                continue
            equal=[(a,b) for q in (t,*other) for v,k,a,b in _clause_pairs(q)
                   if v==value and k in ("=",external)]
            if any(_shared_action(right,b) and not _BYPASS.search(b) and
                   (not a or _comparable_scope(subject,a) or _comparable_scope(left,a)) for a,b in equal):
                continue
            denied=any(_BYPASS.search(b) and not re.search(r"(?:不得|禁止|不可|不能)(?:自动|直接|免|按原)",b)
                       for a,b in equal if not a or not subject or _shared_action(subject,a) or a in subject or subject in a)
            if left==subject and right==action and len(left+right)>=5:
                return True
            if not _shared_action(right,action):
                continue
            same_subject=(left==subject or (left and subject and (left.endswith(subject) or subject.endswith(left))))
            if same_subject or (denied and _comparable_scope(left,subject) and (len(right)>=5 or len(action)>=5)):
                return True
    return False


def _name(s):
    return re.sub(r"^(?:[A-Za-z]+[0-9]+[._-]?|[《〈])|[》〉]$", "", compact(s))


def missing_references(proof, policies):
    """An explicit delegation to an absent instrument is an evidence boundary, not an inferred breach."""
    titles = {_name(p["title"]) for p in policies if p.get("title")}
    refs = set()
    for p in proof:
        for m in _REFERENCE.finditer(compact(p["quote"])):
            ref = m[1] or m[2]
            if _name(ref) not in titles:
                refs.add(ref)
    return sorted(refs)


def referral_only(proof):
    """A bare referral cannot prove the contents of another instrument, even if it was uploaded."""
    statements = [s for p in proof for s in re.split(r"[。；;\n]",compact(p["quote"])) if s]
    return bool(statements) and all(
        _REFERENCE.search(s)
        and re.search(r"》(?:另行)?(?:执行|办理|规定|操作|为准|处理|实施)?$", s)
        and not re.search(r"[，,]|(?:应当|必须|禁止|不得|须由|应由)[^《]{2,}", s)
        for s in statements
    )


_ABSENCE = re.compile(r"(?:未(?:曾|予以)?|没有|缺少|缺乏)(?:明确|规定|要求|提及|涵盖|体现|列明|写明|说明|约定|落实|包含|载明|设置|给出|留有|包括|相关|关于|对|将|须|应当|要|需|应|有)*(.*)")
_NEGATIVE = re.compile(r"未|不|缺|免|没有|无须|无需|无权|另行|不能|禁止|取消|暂缓|除外")


def contrary_text(gap, quotes):
    """Flag a *literal* omission claim contradicted by an affirmative sentence. Let review decide scope."""
    for part in re.split(r"[，,。；;：:\n]", compact(gap)):
        m = _ABSENCE.search(part)
        if not m:
            continue
        phrase = re.sub(r"的(?:具体|相关)?(?:规定|要求|内容|安排|条款|表述)$", "", m[1]).strip("“”‘’「」")
        if len(phrase) < 6 or _NEGATIVE.search(phrase):
            continue
        for t in quotes:
            for sentence in re.split(r"[。；;\n]", compact(t)):
                if phrase in sentence and not _NEGATIVE.search(sentence):
                    return "所引制度已出现“" + phrase[:60] + "”，请复核是否存在不同的适用范围或例外。"
    return ""


def inspect(facts, evidence, row):
    """Detect contradictions without fabricating a conclusion for loosely comparable sentences."""
    status = row.get("textStatus") or row["status"]
    if status not in ("满足", "部分满足", "未满足") or not evidence:
        return []
    ext = list(dict.fromkeys(q for f in facts for q in (f.get("quote"),*f.get("qualifiers",())) if q))
    inn = list(dict.fromkeys(e["quote"] for e in evidence))
    issues = []
    if status in ("部分满足", "未满足") and (wrong := contrary_text(row.get("gap",""),inn)):
        issues.append(wrong)
    for s in ext:
        left = [v for v in scan(s) if v["op"] not in ("待定","触发或起算")]
        for t in inn:
            if status == "满足" and _lost_endpoint(s,t,[z for z in inn if z!=t]):
                issues.append("内规触发条件排除了外规包含的等值临界点，请核对边界值是否另有同等约束。")
            right = [v for v in scan(t) if v["op"] not in ("待定","触发或起算")]
            if len(left) != 1 or len(right) != 1 or _CAVEAT.search(s+t):
                continue
            a, b = left[0], right[0]
            exact = (_frame(s, a) == _frame(t, b) and len(_frame(s, a)) >= 5 and len(ext) == len(inn) == 1)
            rel = relation(a, b)
            if not rel:
                if exact and a["unit"] != b["unit"] and {a["unit"], b["unit"]} <= {"日","工作日","交易日","自然日","营业日"}:
                    issues.append("两个计时口径不同，缺少可直接换算的依据。")
                continue
            if exact and rel in ("更严", "相同") and status != "满足":
                issues.append(f"同一要求的内规{b['raw']}与外规{a['raw']}相比{rel}，不能据此报缺口。")
            elif exact and rel == "更宽" and status != "未满足":
                issues.append(f"同一要求的内规{b['raw']}比外规{a['raw']}更宽，请核对直接冲突。")
            elif rel == "更严" and status in ("部分满足", "未满足"):
                advice = _text(row.get("advice", ""))
                # Only reject an explicit instruction to replace a stricter value by a looser one.
                if re.search(r"(?:改为|放宽至|延长至|放宽为|调整为|改成|缩短至|降低到|减至)(?:不超过|不得超过|最多|至少|不少于)?"
                             + re.escape(_text(a["raw"])), advice) and (
                             _text(b["raw"]) in advice or (_text(b["raw"]) in _text(row.get("gap", "")) and len(ext) == len(inn) == 1)):
                    issues.append("建议可能放宽已有控制。请核对适用对象与时限方向并保留更严格的安排。")
    return list(dict.fromkeys(issues))
