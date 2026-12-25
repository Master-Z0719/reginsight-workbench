"""在原句上找可核查的动作。每个提示都保留上级限定语和可回查引文。"""

from __future__ import annotations

import re

from .util import compact, source_quote

NUM = r"[0-9一二三四五六七八九十百千万亿零两〇]+(?:\.[0-9]+)?"
NEG = re.compile(r"不得|禁止|严禁|不应|不准|不可(?!抗力)|不能|不允许|不予|不低于|不超过|不高于|不多于")
MODAL = re.compile(
    r"应当|应予|不得|必须|严禁|禁止|不应|不准|对[^。；，]{2,20}负责$|不可(?!抗力)|不允许|不予|方可|只能|至少|有义务|需经|"
    r"(?<![适相对供响呼反顺照效感])应(?=[\u4e00-\u9fff])|(?<!无)须(?=[\u4e00-\u9fff])|"
    r"不(?:得)?(?:低于|超过|高于|少于|多于)|有责任|负责(?:建立|组织|制定|审批|制定|实施|执行|管理|监督|牵头)"
)
PERMIT = re.compile(
    r"可以|鼓励|可(?:以|由|向|在|按|自行|根据|采取|适当|简化|免|不再|提供|办理|开展|选择|通过|采用|参照)|允许|有权"
)
OUTLINE = re.compile(
    r"(?:[（(][一二三四五六七八九十百\d]{1,4}[）)]|[一二三四五六七八九十]+、|\d{1,2}[.、](?!\d))"
)
EXEMPT = re.compile(
    r"除外|另有规定|豁免|不适用|例外|免于|除[^。；\n]{1,70}外|除非|无需|可不|但(?:是)?[，,]?"
)
CONDITIONAL = re.compile(
    r"条件|情形|仅限|触发|发生|达到|符合|超过|以下|以上|不满|前提|如果|当.*?时|未通过|经.*?同意|如有"
)
TIME = re.compile(
    r"(?:每(?:个工作日|个交易日|工作日|个季度|季度|半年|年度|月末|星期|日|天|周|月|季|年)|及时|实时|立即|第一时间|当场|按时|按日|按周|按季度|"
    r"(?:受理|提交|交易|审核|签约|支付|发放|放款|审批|申请|报送|开户|办理|签署|签订|接收|作出决定|发生|到期|签收|发出|交付|完成|支付资金|贷款资金发放)(?:当日|当天|前|后(?![0-9一二三四五六七八九十]))|"
    r"当天|当日|定期|不定期|按月|按季|按年|"
    rf"(?:近|最近|连续|不少于|不得少于|不超过|最长|至少|最迟)?{NUM}(?:个工作日|个交易日|个自然日|工作日|个季度|个小时|个月|小时|分钟|日|天|周|月|年)(?:内|前|以上|以下|后|届满|期满)?)(?!号)"
)
MEASURE = re.compile(
    rf"(?:不得少于|不得超过|不得低于|不得高于|不低于|不超过|不高于|不多于|不少于|至少|超过|低于|高于|不满)?"
    rf"{NUM}(?:个工作日|个交易日|个自然日|工作日|个小时|小时|个月|分钟|日|天|周|月|年|万?元|%|％|倍|人次|人|笔|次|个|家)(?:内|以上|以下|前|后)?"
)
ACTORS = (
    "境内外托管银行",
    "境内托管银行",
    "境外托管银行",
    "托管银行",
    "托管机构",
    "基金托管人",
    "基金管理人",
    "资产管理人",
    "境外机构投资者",
    "境外投资者",
    "中国人民银行上海总部",
    "全国银行间同业拆借中心",
    "债券登记托管结算机构",
    "国家金融监督管理总局",
    "中国银行保险监督管理委员会",
    "中国人民银行",
    "商业银行",
    "银行保险机构",
    "商业银行总行",
    "银行业金融机构",
    "保险机构",
    "保险公司",
    "金融机构",
    "金融管理部门",
    "监管机构",
    "监管部门",
    "监管机关",
    "结算代理人",
    "贷款人",
    "借款人",
    "担保人",
    "代理部",
    "保管部",
    "董事会",
    "高级管理层",
    "监事会",
    "交易双方",
    "借贷双方",
    "债券登记结算机构",
    "资产管理产品管理人",
    "受托人",
    "委托人",
    "受益人",
    "经营机构",
    "存款人",
    "托管人",
    "合作机构",
    "银行",
    "客户",
    "消费者",
)
PERSON = re.compile("|".join(sorted(ACTORS, key=len, reverse=True)))
VERB = (
    r"核验|核对|核查|审查|审核|审定|审批|检查|验证|复核|评估|评价|分析|监督|落实|"
    r"指定|确定|明确|规范|设立|配备|确保|建立|健全|完善|制定|开展|实施|履行|维护|完成|"
    r"停止|禁止|取消|拒绝|限制|受理|签订|签署|约定|提供|支付|办理|保管|管理|控制|保留|"
    r"留存|归档|存档|保存|登记|记录|收集|采集|取得|识别|提示|告知|通知|披露|公示|公布|公布|"
    r"登记|报送|报备|递交|提交|报告|上报|备案|函告|通报|发送|反馈|介绍|说明|"
    r"协助|协同|配合|分离|分开|托管|保密|保护|监测|监控|调查|防止|防范|"
    r"承担|使用|逐笔|设置|加强|保证|要求|获得|采取|及时|实时|组织|清收|处理|纠正|整改|执行|"
    r"保存|留痕|调整|更新|审议|督促|遵守|遵循|发放|报告|排查|报批|告知|审计|追究"
)
NEW_ACT = re.compile(
    r"^(?:(?:并且|并|且|同时|还|以及|或者|然后|再|另|及|和)[，,]?)?"
    r"(?:(?:应当|不得|必须|应|须|禁止|按规定|定期|及时|实时|主动|充分|严格|认真|依法|持续|明确|分别|妥善|完整地|至少|如实|切实|向其|向客户|对其|向有关部门|依规)){0,5}"
    rf"(?:{VERB})"
)
NOT_RULE = re.compile(
    r"是指|所称|适用于|本(?:办法|规定)的适用|为了|为规范|依据.*?制定本|本.*?自.+起(?:执行|施行|实施)|负责解释|废止"
)
TAIL = re.compile(
    r"[^。；;\n]{0,110}?(?:除外|另有规定的除外|不适用本[^。；;，,\n]*|豁免[^。；;，,\n]*|免于[^。；;，,\n]*)"
)
WHITESPACE = re.compile(r"\s+")
NORMAL = str.maketrans("０１２３４５６７８９％（）", "0123456789%()")


def unique(values, sep="、"):
    return sep.join(dict.fromkeys(x for x in values if x))


def normalize(s):
    return re.sub(r"[^\w\u4e00-\u9fff]+", "", compact(s).translate(NORMAL)).lower()


def fingerprint(t):
    return tuple(normalize(t.get(k, "")) for k in ("task", "subject", "target", "condition", "deadline"))


def flipped_prohibition(quote, task):
    """不把‘不符合条件的客户也可以…’中的第一个‘不’当作禁止。"""
    q, t = compact(quote), compact(task)
    if not re.search(r"不得|禁止|严禁|不应|不准|不可(?!抗力)|不允许|不予", q):
        return False
    if NEG.search(t) or re.search("拒绝|避免|停止|阻止|防止|杜绝|仅在|方可|才可|勿|不受理|不办理", t):
        return False
    # 独立分句的正向义务按本句处理。‘不应’中的‘应’不能截成一项义务。
    for sub in re.split("[。；;，,]", q):
        if t in sub and not NEG.search(sub) and (MODAL.search(sub) or PERMIT.search(sub)):
            return False
    banned = re.findall(r"(?:不得|禁止|严禁|不应|不准|不可(?!抗力)|不允许|不予)([^，,。；;]+)", q)
    polarity = re.search(r"可以|允许|准许|应当|必须|应予|有权|可以直接|可直接|须|应|可(?:先行)?", t)
    if not polarity:
        return False
    return any(v in t or any(k in t for k in re.findall(VERB, v) if len(k) > 1) for v in banned)


def compact_text(s):
    """换页断行作空白处理，保留列项和段首分界。"""
    text = re.sub(r"(?<![。！？：:；;])\s*\n\s*(?![（(])", "", s)
    return re.sub(r"[^\S\n]+", "", text)


def actor_of(text, role, default=""):
    # 先看谓词前最近的显式主体，避免把承受动作的客户当作责任人。
    cue = MODAL.search(text)
    head = text[: cue.start()] if cue else text[:22]
    head = re.sub(r"^第[零一二三四五六七八九十百千0-9]+条(?:之[零一二三四五六七八九十0-9]+)?", "", head)
    head = OUTLINE.sub("", head).lstrip("（( ")
    names = list(PERSON.finditer(head))
    head = re.sub(r"[，,]?(?:还|亦|均|则|也|同时|均须)?$", "", head)
    tail = head.split("，")[-1].split(",")[-1]
    if role and "、" in head:
        nameset = [v[0] for v in names]
        if role in nameset or (role in ("境内托管银行", "境外托管银行") and "境内外托管银行" in nameset):
            return role
    if names and names[-1][0] == tail:
        return names[-1][0]
    if (
        role
        and (tail.endswith(role) or tail.startswith(role))
        and not (role == "银行" and head.endswith("人民银行"))
    ):
        return role
    if (
        names
        and names[0].start() == 0
        and head[len(names[0][0]) :].startswith(("对", "在", "向", "通过", "根据", "因", "按照"))
    ):
        return names[0][0]
    if names:
        last = names[-1]
        if head.endswith(last[0]) or (last.start() <= 3 and "，" not in head[: last.start()]):
            return last[0]
    if not default and role and head.startswith(role) and not (role == "银行" and "人民银行" in head):
        return role
    if (
        cue
        and re.fullmatch(
            r"[\u4e00-\u9fff]{2,14}(?:人员|经办人|负责人|业务岗|岗|小组|部门|团队|公司|机构|人|行|部)",
            tail,
        )
        and not re.search(r"^(?:未经|如|向|对|按|由|在|当|根据|通过|经|为|给)", tail)
    ):
        return tail
    if (
        cue
        and not re.search(
            r"^(?:并|且|还|同时|其中|应|须|不得|严禁|有关|上述|在|对|如|符合|未通过|不符合|按|前款|该|其|对于)",
            text,
        )
        and len(head) > 2
        and not re.search("时$|前$|的$|后$|^第", head)
    ):
        return ""
    return default


def who(role, subject):
    if subject == role:
        return "直接主体"
    if not subject or "待核" in subject:
        return "主体待核"
    regulators = (
        "中国人民银行",
        "国家外汇管理局",
        "中国证监会",
        "国家金融监督管理总局",
        "监管部门",
        "监管机构",
        "监督管理委员会",
    )
    if subject.startswith(regulators) and not role.startswith(regulators):
        return "其他主体"
    if role in ("境内托管银行", "境外托管银行", "托管银行", "托管人", "基金托管人"):
        if {role, subject} == {"境内托管银行", "境外托管银行"}:
            return "其他主体"
        if subject in ("境内外托管银行", "托管银行", "托管人", "托管机构"):
            return "相关主体"
        if subject in ("境外机构投资者", "境外投资者", "交易双方", "借款人", "资产管理产品管理人"):
            return "其他主体"
    if excluded(role, subject):
        return "其他主体"
    if role in (
        "商业银行",
        "贷款人",
        "银行保险机构",
        "境内托管银行",
        "境外托管银行",
        "托管银行",
        "银行",
    ) and subject in ("金融机构", "银行", "商业银行", "银行保险机构", "银行业金融机构"):
        return "相关主体"
    return "角色待核"


def excluded(role, other):
    # 只对确定互斥的角色做本地排除。其他机构上下位、兼任关系留待人工核实。
    return any(
        {role, other} == pair
        for pair in ({"代理部", "保管部"}, {"贷款人", "借款人"}, {"结算代理人", "境外机构投资者"})
    )


def exceptions(text):
    result = []
    for s in re.split(r"[。；;\n]", compact(text)):
        if not EXEMPT.search(s):
            continue
        for m in re.findall(
            r"除[^，,；。]{1,70}外|[^，,；。]{1,65}(?:除外|另有规定)|(?:但(?:是)?|除非|[^，,。]{0,20}不适用|免于|可不|无需)[^。；]{1,125}",
            s,
        ):
            result.append(m.strip("，,"))
    return list(dict.fromkeys(result))


def related(reg, p):
    """保留可追溯的同文引用及限定范围。不会把所有例外套到全文。"""
    ret = []
    here = p["sid"]
    path = p["path"].strip()
    for x in reg["parts"]:
        if x["sid"] == here or x.get("docKey") != p.get("docKey"):
            continue
        direct = x["sid"] in p.get("refs", [])
        reverse = here in x.get("refs", [])
        scope = False
        if path.startswith("第") and path.endswith("条") and EXEMPT.search(x["text"]):
            n = path[1:-1]
            scope = any(
                n in re.split(r"[、,，和及]", y)
                for y in re.findall(r"第([一二三四五六七八九十百零0-9、,，和及]+)条", compact(x["text"]))
            )
            scope = scope or (
                "本办法" in x["text"] and "不适用本办法" in x["text"] and "第" not in x["text"]
            )
        if scope or direct or (reverse and EXEMPT.search(x["text"])):
            ret.append(
                {
                    "sid": x["sid"],
                    "path": x["path"],
                    "text": x["text"],
                    "loc": x["loc"],
                    "kind": "适用例外"
                    if scope or (reverse and EXEMPT.search(x["text"]))
                    else "同文引用",
                }
            )
    return ret


def indirect_exception(reg, p):
    return unique(
        (
            e + "（见 " + x["sid"] + "）"
            for x in related(reg, p)
            if x["kind"] == "适用例外"
            for e in exceptions(x["text"])
        ),
        "，",
    )


def segments(text):
    # 序号列举即使没有重复“应当”，也归入引导句。分号可能是同一段的独立要求。
    text = compact_text(text)
    for line in text.splitlines():
        for sent in re.findall(r"[^。！？；;]+[。！？；;]?", line):
            if not sent:
                continue
            # 不把“本条第（一）项”或英文缩写当成一个新条件。
            for part in re.split(r"(?<=[：:])(?=[（(][一二三四五六七八九十0-9]+[）)])", sent):
                if part:
                    yield part


def brief_condition(s):
    clauses = re.split(r"[，,]", s.strip("。；;"))
    if len(clauses) > 1 and re.search(
        r"(?:的|时|后|前|情况下|情形下|情形之一|期间|以上|以下|条件下)$", clauses[0]
    ):
        return clauses[0][:180]
    if "方可" in s and len(clauses) > 1:
        return "，".join(clauses[:-1])[-180:]
    return ""


def pieces(sentence):
    """独立动作分开。条件、修饰语、对象的并列一般保持在同一条。"""
    base = OUTLINE.sub("", sentence, 1) if OUTLINE.match(sentence) else sentence
    base = base.strip("。；;！ ")
    dec = []
    start = 0
    for match in re.finditer(
        r"[，,]|(?<![，,])并(?:且)?(?=(?:应当|应|不得|须)?(?:" + VERB + r"))", base
    ):
        left = base[start : match.start()]
        right = base[match.end() :]
        if match[0].startswith("并") and (
            re.search(
                r"(?:建立|记录|核验|签订|签署|核实|核对|审核|收集|制定|保存|实施|审议|提供|开展|明确|确定|修改|完善|提交|编制|识别|审查|评估)$",
                left,
            )
            or len(right.split("，")[0]) <= 2
        ):
            continue
        if re.search(
            r"(?:按照|根据|结合|基于|按照其|依照)[^。；，]{1,45}(?:需要|规定|要求|标准|办法|职责|原则|程序|情况)$",
            left,
        ):
            continue
        if (
            not left
            or not right
            or left.endswith(("的", "前", "情况下", "方可", "在", "日内", "届满后"))
        ):
            continue
        if right.startswith(
            ("但", "除外", "其中", "以及其他", "且不超过", "即", "包括", "例如", "或者", "或")
        ):
            continue
        # 不把“为客户提供…服务的银行，应当…”拆成主语和动作两条。
        if not MODAL.search(left) and (MODAL.match(right) or re.match(r"(?:还|均|亦|也)应", right)):
            continue
        if re.search(
            r"(?:根据|根据其|按照|依据|依照|按照其|遵照)[^，。]{1,35}(?:职责|要求|规定|规则|原则|办法|程序|规定执行)$",
            left,
        ) and not re.search(r"遵循|执行|遵守", left):
            continue
        if PERMIT.match(right) and not MODAL.search(right):
            continue
        if not re.search(VERB, left) and not re.search(r"不得|禁止|须|应当|应", left):
            continue
        if re.search(r"(?:及时|准确|完整|全面|充分|实时|合理|审慎|真实|严格|公正|公平|依法)$", left):
            continue
        if (
            NEW_ACT.match(right)
            or MODAL.match(right)
            or (
                MODAL.search(left)
                and re.match(
                    r"(?:将|对|向)[^。；]{2,60}(?:严格分开|分账托管|足额支付|报送|备案|递交|分开保管)",
                    right,
                )
            )
            or (
                re.match(r"将[^。；]{2,50}(?:严格分开|足额支付|分开保管)", right)
                and re.search(VERB, left)
            )
            or re.match(r"对[^。；，]{2,32}分账托管", right)
            or re.match(r"(?:并|同时|且|再|还).{1,25}?(?:" + VERB + ")", right.split("，")[0])
            or (MODAL.search(right.split("，")[0]) and ("应" in left or "不得" in left))
        ):
            dec.append(left)
            start = match.end()
    dec.append(base[start:])
    return [re.sub(r"^(?:并且|并|且|同时|还|然后|再)(?!非)", "", x).strip("，,") for x in dec if x]


def kind_of(task, quote="", prior=""):
    if NEG.search(task):
        return "禁止" if not re.search(r"不(?:得)?(?:低于|高于|少于|超过|多于)", task) else "限值"
    if re.search(r"方可|才能|仅在.+时|符合.+才", task):
        return "前置条件"
    if PERMIT.search(task) and not MODAL.search(task):
        return "许可"
    if not MODAL.search(task) and NEG.search(prior) and prior.endswith(("：", ":")):
        return "禁止"
    if re.search(r"符合以下条件|具备下列|具备以下|应当符合|应符合", prior):
        return "条件"
    return "义务"


def scan(p, role, reg=None):
    """每一项都是候选，不通过词频推定法律适用性。"""
    from .extract import group, item

    text = p["text"]
    sid = p["sid"]
    out = lambda status, reason, xs=None: group(sid, status, reason, xs or [], "本地规则")
    if p["kind"] in ("修订说明", "附记"):
        return out("待确认", "请核对补充说明中的生效、修订、废止或适用边界。")
    notes = indirect_exception(reg, p) if reg else ""
    lead = ""
    person = ""
    pending = p["kind"] == "附件"
    other = []
    tasks = []
    sentences = list(segments(text))
    for i, raw in enumerate(sentences):
        s = re.sub(
            r"^第[零一二三四五六七八九十百千0-9]+条(?:之[零一二三四五六七八九十0-9]+)?", "", raw.strip()
        )
        label = OUTLINE.match(s)
        if not label and lead and not s.endswith(("：", ":")):
            lead = ""
        carries = bool(lead and label and MODAL.search(lead))
        if not carries or MODAL.search(s):
            person = actor_of(s, role, person)
        if s.endswith(("：", ":")):
            lead = s
            # “应报送报告，内容包括”中报送本身也需列出。
            if not re.search(
                r"(?:提交|报送|出具|提供|形成|建立|制定|执行|报备|编制|签订).{0,60}(?:包括|如下|下列)", s
            ):
                continue
        if not (MODAL.search(s) or carries):
            continue
        if PERMIT.search(s) and not MODAL.search(s):
            continue
        if (
            not s.endswith(("：", ":"))
            and NOT_RULE.search(s)
            and not carries
            and not re.search(r"不得|必须|严禁|禁止|应当|应在|应向|应按照|须经|方可", s)
        ):
            continue
        if excluded(role, person):
            other.append(person)
            continue
        quote = source_quote(text, raw)
        if not quote:
            continue
        exception = exceptions(s)
        if i + 1 < len(sentences) and re.match(
            r"^(?:但是?|除非|另有规定|.*?另有规定的除外)", sentences[i + 1]
        ):
            exception.extend(exceptions(sentences[i + 1]))
        context = unique([lead if carries else "", brief_condition(s), *exception, notes], "，")
        # 不裁掉限定语。过长时仅给出原文定位，交由人工复核。
        if len(context) > 600:
            context = "限定语较长，请核对本段全文及关联条文。"
            pending = True
        clauses = pieces(s)
        prior = lead if carries else ""
        history_time = ""
        for k, phrase in enumerate(clauses):
            if k and PERMIT.search(phrase) and not MODAL.search(phrase):
                continue
            subject = actor_of(phrase, role, person) if MODAL.search(phrase) else person
            if excluded(role, subject):
                other.append(subject)
                continue
            if who(role, subject) != "直接主体":
                pending = True
            kind = kind_of(phrase, s, prior)
            task = phrase.rstrip("：:")
            if kind == "禁止" and not NEG.search(task):
                task = "不得" + task
            # “不得转交，并泄露”的后半句不能被自动改成肯定指令。
            if (
                k
                and NEG.search(prior)
                and not MODAL.search(task)
                and not phrase.startswith(("在风险", "在报告", "在合同"))
            ):
                pending = True
                # 例如“不得损害客户权益，并确保风险可控”。不能把前一分句的禁止套到后一分句。
                if not re.match(r"确保|保证|防止|落实|保护|加强|遵守|维护|保留|保管|留存", phrase):
                    task = "结合前句核对方向：" + phrase
            times = unique(TIME.findall(phrase))
            if k == 0:
                history_time = times
            if not times and not MODAL.search(phrase):
                times = history_time or unique(TIME.findall(lead))
            condition = context
            if k and not MODAL.search(phrase) and clauses[0].endswith(("前", "时", "后", "的")):
                condition = unique([clauses[0], context], "，")
            if not task or len(task) > 1200 or len(times) > 120:
                pending = True
                continue
            t = item(task, quote, subject or "主体待核", condition)
            t["deadline"] = times
            t["kind"] = kind_of(task, quote, prior)
            if not any(fingerprint(t) == fingerprint(v) for v in tasks):
                tasks.append(t)
            else:
                prior_row = next(v for v in tasks if fingerprint(t) == fingerprint(v))
                if quote != prior_row["quote"] and quote not in prior_row.get("otherQuotes", []):
                    prior_row.setdefault("otherQuotes", []).append(quote)
            prior = phrase
    if not tasks:
        if other:
            return out(
                "不适用", "该段直接约束" + unique(other) + "，与所选角色不同。变更角色需重新提炼。"
            )
        if p["kind"] == "附件":
            return out("待确认", "附件需核对公式、示例、口径及引用它的条文。")
        if (NOT_RULE.search(text) or PERMIT.search(text)) and not MODAL.search(text):
            return out("参考", "保留定义、范围、许可或生效信息，供其他条款引用。")
        return out("待确认", "未识别出独立动作，请检查引导语、隐含要求和相邻条款。")
    if pending:
        return out("待确认", "已提取候选动作，请复核执行主体、业务条件或附件用途。", tasks)
    return out("适用", "原文主体与所选角色相符，请核对业务条件和例外。", tasks)
