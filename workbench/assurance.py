"""独立比对原文与候选动作。编号、检查点和人工确认是三个不同的口径。"""

from __future__ import annotations

import re
from hashlib import sha256
from difflib import SequenceMatcher

from .explain import background, reading
from .extract import group
from .signals import (
    MEASURE,
    MODAL,
    NEG,
    OUTLINE,
    PERMIT,
    PERSON,
    TIME,
    compact,
    exceptions,
    fingerprint,
    flipped_prohibition,
    normalize,
    related,
    scan,
    unique,
)
from .topics import annotate
from .util import UserError, check, clean, dumps, now, source_quote

ENGINE = "2.0"
INSTRUCTION = "外规逐项提炼 1.2"
UNITS = "原文规则线索"
SCOPE_HINT = re.compile(
    r"(?:不|未|没有|无|暂不|并不|暂未|不含|不涉及)(?:开展|办理|提供|从事|涉及|做|兼做|经营|承做|包括|含有)?(?:资产|资金|证券)?托管"
)
ROLE_ALIASES = {
    "甲行代理部": "代理部",
    "本行代理部": "代理部",
    "代理人": "结算代理人",
    "甲行保管部": "保管部",
}


def source_check(reg, day=""):
    """仅核对目录与头部的显式文号/落款，不从施行日推断发布年份。"""
    if reg.get("documents"):
        from .business import source_slice

        warnings = []
        ids = [p["sid"] for p in reg["parts"]]
        keys = [doc["docKey"] for doc in reg["documents"]]
        check(
            len(ids) == len(set(ids))
            and len(keys) == len(set(keys))
            and {p["docKey"] for p in reg["parts"]} == set(keys),
            "文件与条款的来源不完整或重复，请重新核对。",
            409,
        )
        for d in reg["documents"]:
            child = source_slice(reg, d)
            check(
                all(p["sid"] == d["docKey"] + "-" + p["origin"] for p in child["parts"]),
                "条款与来源不一致。",
            )
            warnings.extend(d["docKey"] + "　" + w for w in source_check(child, day))
        return warnings
    pub = str(reg.get("year") or "")
    number = reg.get("number") or ""
    head = (reg.get("prefix") or "")[:110]
    # 正文往往首先引用以前的发文，不能把引用文号当成本文件文号。
    head = re.split(
        r"第[零〇一二三四五六七八九十百千0-9]+[条章]|为(?:了|规范|加强|落实)|依据|根据|按照|参照|贯彻|依照|执行《",
        head,
        maxsplit=1,
    )[0]
    years = set()
    for s in [number, head]:
        m = re.search(
            r"(?:[〔［\[【（(]|令)\s*((?:19|20)\d{2})\s*[〕］\]】）)]?(?:年)?\s*第?\s*[\d一二三四五六七八九十]+\s*号",
            s,
        )
        if m:
            years.add(m[1])
    if pub and pub.isdigit():
        years.add(pub)
    # Only trust a standalone last line immediately below a publisher, never an effective date in the body.
    tail = [compact(s) for s in (reg.get("body") or "").splitlines() if s.strip()][-2:]
    if (
        len(tail) == 2
        and tail[0]
        and (
            tail[0] == compact(reg.get("issuer", ""))
            or re.fullmatch(r".{1,28}(?:银行|委员会|管理局|总局|交易所)", tail[0])
        )
    ):
        signed = re.fullmatch(r"((?:19|20)\d{2})年\d{1,2}月\d{1,2}日", tail[1])
        if signed:
            years.add(signed[1])
    if reg.get("signed_on"):
        years.add(str(reg["signed_on"])[:4])
    check(
        len(years) < 2, "目录年份、文件文号或落款不一致，请核对正式版本后再提炼。未自动改写文号。", 409
    )
    ids = [p["sid"] for p in reg["parts"]]
    check(
        ids and len(ids) == len(set(ids)) and all(isinstance(k, str) and k for k in ids),
        "发现空的或重复的原文编号，请重新读取外规。",
        409,
    )
    count = sum(p["kind"] == "条文" for p in reg["parts"])
    check(count == reg["count"], "实际读取的条文数量与目录不一致，请核对资料后重新提炼。", 409)
    issues = []
    if reg.get("source") == "外规中心" and reg.get("status") != "现行":
        issues.append("上传版本标注为" + reg["status"] + "，需先核对效力及适用日期。")
    if day and reg.get("until") and reg["until"] <= day:
        issues.append("所选版本已到标注的失效日期，需核对其他版本。")
    if day and reg.get("effective") and reg["effective"] > day:
        issues.append("所选评估日早于本版本施行日，需核对适用版本。")
    if reg.get("status") and ("修改" in reg["status"] or "废止" in reg["status"]):
        issues.append("来源已提示修订或废止，请先核对适用版本。")
    return issues


def expected_for(reg, role, p):
    # 普通原文没有标准答案。独立从原文取出分项和并列动词，比对当前呈现的结果。
    guesses = scan(p, role, reg)["items"]
    return UNITS, [(p["sid"] + f"·{i:02}", t) for i, t in enumerate(guesses, 1)]


def canonical(text):
    text = normalize(text)
    for a, b in (
        ("代理部应", ""),
        ("应当", ""),
        ("投资者的", "投资者"),
        ("对客户", ""),
        ("向客户", ""),
        ("客户资质审核", "核验客户资质"),
        ("客户资质核验", "核验客户资质"),
        ("资质审核", "审核资质"),
        ("资质核查", "审核资质"),
        ("核验", "审核"),
        ("风险提示", "提示风险"),
        ("告知风险", "提示风险"),
        ("保存", "留存"),
        ("保留", "留存"),
        ("审核未通过", "未通过审核"),
        ("禁止", "不得"),
        ("不准", "不得"),
        ("严禁", "不得"),
    ):
        text = text.replace(a, b)
    return text


def strength(t, target):
    """先核引文重叠，再比动作文本。相同引文不能让同一动作命中两个检查点。"""
    a, b = canonical(t["task"]), canonical(target["task"])
    q, ref = compact(t["quote"]), compact(target["quote"])
    if not a or not b or not q or not ref:
        return 0
    if not (
        q in ref
        or ref in q
        or SequenceMatcher(None, q, ref, autojunk=False).find_longest_match().size
        >= min(len(q), len(ref), 10)
    ):
        return 0
    if a == b:
        return 1.0
    if (a in b or b in a) and min(len(a), len(b)) >= 4:
        return 0.89
    # 编号只用于定位，不参与匹配。短语匹配避免同一子项里的不同动作互相抵消。
    keypairs = (
        ("受理", "资质"),
        ("提示", "风险"),
        ("留存", "回执"),
        ("审核", "资质"),
        ("介绍", "市场"),
        ("分析", "监测"),
        ("报送", "上海总部"),
        ("监测", "账户"),
        ("报送", "资金"),
        ("分账", "资产"),
        ("备案", "递交"),
        ("培训", "人员"),
        ("制度", "流程"),
        ("人员", "分离"),
    )

    def concepts(s):
        return {(k, v) for k, v in keypairs if k in s and v in s}

    ca, cb = concepts(a), concepts(b)
    if cb and ca & cb:
        if "受理" in b and "受理" not in a:
            return 0
        return 0.88
    if cb and ca and not ca & cb:
        return 0
    ratio = SequenceMatcher(None, a, b, autojunk=False).ratio()
    return ratio if ratio >= 0.62 else 0


def problem(kind, message, rid="", level="核对", evidence=""):
    return dict(kind=kind, message=message, rid=rid, level=level, evidence=evidence)


def grounded(t, p, lead, attached):
    """可确定的引文、反向和数字错误阻止确认。其余不确定线索要求人工核对。"""
    rid = t["id"]
    quote, task = t["quote"], t["task"]
    notes = []

    def add(k, m, hard=False):
        notes.append(problem(k, m, rid, "阻断" if hard else "核对", quote))

    if not source_quote(p["text"], quote):
        add("引文错位", "当前条文找不到引文，请重新选取原文。", True)
        return notes
    if len(compact(quote)) < 4:
        add("引文过短", "请给出能够解释动作的连续原句。", True)
    # 一个引文可以含多个分句。只把方向清晰的反转作为硬错误。
    neg = re.search(r"不得|禁止|严禁|不应|不准|不可(?!抗力)|不允许|不予", quote)
    opposite = re.search(r"可以|允许|可直接|准许|必须|应当|有权", task)
    own_fragment = compact(task) in compact(quote) and bool(MODAL.search(task))
    if flipped_prohibition(quote, task):
        add("禁止方向", "原句禁止执行，归纳却允许或要求执行，请纠正。", True)
        return notes
    if (
        neg
        and not own_fragment
        and not re.search(
            r"不得|禁止|严禁|不能|不予|不应|不可|不准|不允许|拒绝|避免|停止|阻止|限制|防止|勿|杜绝|仅在|不超过|不低于|不少于",
            task,
        )
    ):
        simple = not re.search(r"并应|应当|[。；;].{2,}|，并(?:确保|保证|落实|加强|保护|留存)", quote)
        add("禁止方向", "引文含禁止性措辞，请核实动作是否反向。", simple or bool(opposite))
    if not neg and re.search(r"不得|禁止|严禁", task) and not NEG.search(lead + quote):
        add("强度变化", "原句未找到对应的禁止措辞，请核实是否自行加严。")
    if (
        "方可" in quote
        and "受理" in task
        and not re.search(
            r"方可|仅在|才能|才可|不得|限于|只有|仅可|通过后", task + t.get("condition", "")
        )
    ):
        add("前置条件", "保留“方可”及其前提，不能把有条件受理写成无条件受理。", True)
    if not MODAL.search(quote + lead) and PERMIT.search(quote):
        add("许可边界", "这句话可能只是授权或许可。核对是否被写成了强制动作。", bool(MODAL.search(task)))
    if task.startswith("结合前句核对方向"):
        add("动作方向待核", "前一句含否定，请对照原文明确本动作的方向。", True)
    if re.search(r"主体待核|^待核$|^待确认$|不明确|未明确", t["subject"]):
        add("主体待核", "先确定实际责任主体，再确认该要求。", True)
    actor = PERSON.search(compact(quote).lstrip("（一二三四五六七八九十）"))
    if actor and actor.start() == 0 and re.match(r"须|应|不得|禁止|必须", compact(quote)[actor.end() :]):
        if actor[0] not in t["subject"] and ROLE_ALIASES.get(t["subject"], t["subject"]) != actor[0]:
            add("主体差异", "引文的执行方是“" + actor[0] + "”，请核对填写的主体。")
    cond = t.get("condition", "")
    time = t.get("deadline", "")
    src = compact(quote + lead + attached)

    # 对比时间/金额/比例的完整标记，避免 3 天被 13 天的子串误匹配。
    def quantity_text(s):
        # 只在比较时合并“至少保存十年”和“至少十年”等同义写法，保留上下限和单位。
        number = r"[零〇一二三四五六七八九十百千万两\d]+"
        s = re.sub(r"((?:最近|近)" + number + r"(?:个月|日|天|年))内", r"\1", compact(s))
        return re.sub(r"至少(?:保存|保留|留存|存储|召开|举行|开展)(?=" + number +
                      r"(?:次|年|个月|天|日))", "至少", s)

    def amounts(s):
        return {x.replace("％", "%") for x in MEASURE.findall(quantity_text(s))}

    def clocks(s):
        text = quantity_text(s)
        return {m[0] for m in TIME.finditer(text)
                if not (m[0] == "定期" and m.start() and text[m.start()-1:m.end()+1] == "规定期限")}

    def bare(s):
        return re.sub(
            "^(?:不得少于|不得超过|不得低于|不得高于|不低于|不超过|不高于|不多于|不少于|至少|超过|低于|高于|不满)",
            "",
            s,
        )

    src_nums = amounts(src)
    invented = amounts("，".join([task, cond, time, t.get("target", "")])) - src_nums
    invented = {s for s in invented if not any(s == bare(v) for v in src_nums)}
    if invented:
        add(
            "数值或单位",
            "原文依据中未找到同样的数值或单位（" + "、".join(sorted(invented)) + "），请照原文核对。",
            True,
        )
    written_times = clocks(task + "，" + time)
    if written_times and written_times - clocks(src):
        add("时限无依据", "时限含引文及关联范围中未出现的时间，请核实。", True)
    elif time and not TIME.search(time) and compact(time) not in src:
        add("时限待核", "时限与原句不一致，请核对是否自行推定。")
    for msg in (t.get("operation", ""), t.get("inspection", ""), t.get("intent", "")):
        if msg and amounts(msg) - amounts(src):
            add("建议含新数值", "解读中有未见于原文的数值，请移除或改为明确的内部建议。")
            break
    # 检查引用是否只取了片段，以致主语、否定或条件被漏掉。
    flat = compact(p["text"])
    where = flat.find(compact(quote))
    if where >= 0:
        before = re.split(r"[。！？；;]", flat[:where])[-1]
        if (
            re.search(r"不得|不予|禁止|严禁|不准|不可|方可", before[-12:])
            and not NEG.search(quote)
            and not NEG.search(task)
        ):
            add("引文截断", "引文前方存在否定词或“方可”，请扩大引用范围。", True)
    return notes


def role_name(s):
    return ROLE_ALIASES.get(s, s)


def listed_subject(subject, role):
    """多主体概览中的逐项名称须完整匹配，不因局部文字相同而合并主体。"""
    names = {role_name(s.strip()) for s in re.split(r"[、，,；;]", role) if s.strip()}
    targets = {role_name(s.strip()) for s in re.split(r"[、，,；;]", subject) if s.strip()}
    return bool(targets and names and targets <= names)


def tally(expected, items):
    # 按相似程度分配唯一对应关系，先匹配整句相同的动作。
    edges = []
    for n, t in enumerate(items):
        for i, (_, ref) in enumerate(expected):
            value = strength(t, ref)
            if value:
                edges.append((-value, i, n))
    used = {}
    linked = set()
    for score, i, n in sorted(edges):
        if i in used or n in linked:
            continue
        used[i] = n
        linked.add(n)
    return used, linked


def article_context(c, p):
    """只使用同一文件、同一条在分页处断开的上下文。"""
    parts = c["reg"]["parts"]
    path = p.get("path", "").removesuffix(" 分段")
    if not path:
        return []
    i = next(i for i, part in enumerate(parts) if part["sid"] == p["sid"])
    return [q for q in parts[max(0, i-1):i+2] if q["sid"] != p["sid"]
            and q.get("path", "").removesuffix(" 分段") == path
            and q.get("docKey") == p.get("docKey")]


def audit_signature(c, p, g):
    keys = ("id", "task", "subject", "condition", "deadline", "quote", "target",
            "operation", "inspection", "intent")
    data = [c["reg"].get("id"), c["reg"].get("version"), c["role"], c.get("scope"),
            g["status"], g["sid"], p.get("path"), p["text"],
            [(q["sid"], q["text"]) for q in article_context(c, p)],
            [[t.get(k, "") for k in keys] for t in g["items"]]]
    return sha256(dumps(data).encode()).hexdigest()


def _adjacent_text(case, p, step):
    """仅允许同一文件同一条紧邻的分页；页眉不属于原句。"""
    if not case:
        return ""
    parts = case["reg"]["parts"]
    i = next(i for i, q in enumerate(parts) if q["sid"] == p["sid"]) + step
    if 0 <= i < len(parts) and parts[i] in article_context(case, p):
        return re.sub(r"^[—-]\d+[—-]", "", compact(parts[i]["text"]))
    return ""


def _direction_proven(p, t, kind, proof, case):
    """识别被整句否定词误伤的分句。须同时满足原文归属、明确的句法边界和 AI 补引。"""
    text, quote, task, proof = map(compact, (p["text"], t["quote"], t["task"], proof))
    if len(task) < 4 or not quote or text.count(quote) != 1 or flipped_prohibition(quote, task):
        return False
    before, _, after = text.partition(quote)
    subject = compact(t.get("subject", ""))
    # “下列人员不得担任……：（一）……”列出的是主体范围。单项须已明确标注禁止任职，
    # 总起句与本分项必须都有引文；不能据此前缀放行任何反向的行为陈述。
    mark = OUTLINE.match(quote)
    listed = re.fullmatch(r"(?:禁止任职|不得任职|禁止担任)的?(?:情形|人员|条件|范围|对象)?", compact(t.get("target", "")))
    if mark and "：" in before and subject and listed:
        head = before.rsplit("：", 1)[0]
        lead = re.search(r"下列人员(?:不得|禁止)担任" + re.escape(subject) + "$", head)
        item = quote[mark.end():].rstrip("。；;")
        if not after and task == item + "人员" and _adjacent_text(case, p, 1).startswith("人员"):
            item += "人员"
        return bool(lead and lead[0].removeprefix("下列人员") in proof and quote in proof and task == item
                    and not re.search(r"可以|应当|必须|有权|允许|方可", task))
    if kind == "引文截断":
        # “比例不得低于……，且至少包括……”两项要求分别由各自的量词限定。
        bound = re.search(r"不得(?:低于|少于|超过|高于)[零〇一二三四五六七八九十百千万两\d.分之%％名人个]+[，,]$", before)
        if bound and re.match(r"^(?:且|并且|并)至少", quote):
            return (quote in proof and bound[0][:-1] in proof
                    and task == re.sub(r"^(?:并且|且|并)", "", quote.rstrip("。；;")))
        # “制定禁止性规定，强化审查”里的禁止性是定语。若还有实际禁止词则不能自动放行。
        clause = re.split(r"[。！？；;]", before)[-1]
        return ("禁止性" in clause and clause.endswith(("，", "、", ","))
                and "禁止性" in proof and quote in proof
                and not NEG.search(clause.replace("禁止性", "")) and "方可" not in clause)
    if task.startswith("不") and task[1:] in quote:
        return any(word + task[1:] in text and word + task[1:] in proof for word in ("不得", "严禁", "禁止"))

    # “不能……的，应当……”或“不予……的，可以……或者……”前者为触发条件。
    # 只有条件、正向动作和支配它的情态词全能在原文、补引中对齐才可核实。
    condition = compact(t.get("condition", ""))
    if task in quote and task in proof and not NEG.search(task):
        for sentence in re.split(r"[。；;！？]", text):
            if task not in sentence:
                continue
            affirmative = subject + "应当" + task
            if (subject and sentence.startswith(affirmative)
                    and affirmative in quote and affirmative in proof
                    and re.match(r"[，,](?:因故)?不能[^，,]+的[，,]", sentence[len(affirmative):])):
                return True
            for clause in re.finditer(r"(?:^|[，,])([^，,]*(?:不能|不予)[^，,]+)的[，,]([^，,]*?)(应当|可以)", sentence):
                trigger, actor, modal = clause.groups()
                if actor not in ("", subject) or len(NEG.findall(trigger)) != 1:
                    continue
                head = clause[0].lstrip("，,")
                body = sentence[clause.end():]
                if not (trigger in proof and actor + modal in proof):
                    continue
                if (condition in (trigger, trigger + "的") and body.startswith(task)
                        and actor + modal + task in proof):
                    return True
                first, sep, second = body.partition("，或者")
                alternatives = (trigger, trigger + "的", trigger + "且不" + first.removeprefix("直接"))
                if (modal == "可以" and sep and second == task and not NEG.search(first)
                        and condition in alternatives and (head + body in proof
                            or head + first in proof and "或者" + second in proof)):
                    return True
        # 认定条件与免罚结论不同，不能把“不予行政处罚”反推为禁止证明或禁止报告。
        if ("可以认定" in task and task + "，" in quote and task in proof
                and re.search(re.escape(task) + r"，(?:依照|根据)[^，。；]*不予(?:行政)?处罚", quote)
                and re.search(r"不予(?:行政)?处罚", proof)):
            return True
    # 跨页时引文只含动作后半句，前半句须在同条紧邻上一页末尾和 AI 的补引中同时出现。
    suffix = re.search(r"^([^，。；]+)的[，,]可以不予(?:行政)?处罚", quote)
    if suffix and suffix[0] in proof and task.endswith(suffix[1]) and not NEG.search(task):
        prefix = task[:-len(suffix[1])]
        if prefix and re.sub(r"^[—-]\d+[—-]", "", text).startswith(quote):
            prior = _adjacent_text(case, p, -1)
            return (prior.endswith(prefix) and proof.rstrip("。").endswith(prefix)
                    and not NEG.search(re.split(r"[。；，]", prior)[-1]))
    return False


def proven_note(p, t, note, proof, case=None, subject=""):
    """AI 不能凭一句“无误”解除硬错误。补引后按原校验器重新验证。"""
    if note["level"] != "阻断":
        return True
    if not t:
        return False
    kind = note["kind"]
    if kind == "主体待核" and case and subject:
        # 只接受直接引出的履责人。不能将被保存的材料、材料提供人推断成保管人。
        quote = compact(t["quote"])
        return bool(t.get("subject") == "主体待核" and listed_subject(subject, case["role"])
                    and quote in compact(p["text"]) and quote in compact(proof)
                    and re.match(r"^(?:第[一二三四五六七八九十百\d]+条)?" + re.escape(subject)
                                 + r"(?:应当|必须|不得|须)", quote))
    if kind in ("数值或单位", "时限无依据"):
        # 只在校验副本中等价处理原句中的下界，不修改解读或原始引文。
        def units(s):
            return re.sub(r"不少于(\d+(?:年|个月|日|天))", r"\1以上", compact(s))
        test = dict(t, condition=units(t.get("condition", "")))
        checks = grounded(test, p, "", "。" + proof)
        return not any(n["kind"] == kind for n in checks)
    if kind in ("禁止方向", "引文截断"):
        return _direction_proven(p, t, kind, proof, case)
    return False


def apply_audit(c, p, g, notes, lost):
    audit = g.get("aiAudit")
    if not audit:
        return
    if audit.get("signature") != audit_signature(c, p, g):
        g.pop("aiAudit", None)
        return
    by_id = {t["id"]: t for t in g["items"]}
    for row in audit["rows"]:
        src = row["source"]
        if row["kind"] in ("covered", "added", "excluded") and src in lost:
            if row["kind"] != "excluded" and (not row["ids"] or not set(row["ids"]) <= by_id.keys()):
                continue
            lost.remove(src)
            notes[:] = [n for n in notes if n["kind"] != "疑似漏项" or n["rid"] != src["key"]]
        elif row["kind"] == "verified" and src in notes:
            proof = row["quote"] + "。" + row.get("support", "")
            if proven_note(p, by_id.get(src["rid"]), src, proof, c, row.get("subject", "")):
                notes.remove(src)


def audit_group(c, p, g):
    reg, role = c["reg"], c["role"]
    standard, expected = expected_for(reg, role, p)
    guided = standard != UNITS
    notes = list(g.get("errors", []))
    links = related(reg, p)
    attached = "".join(x["text"] for x in links if x["kind"] == "适用例外")
    rows = g["items"]
    if g["status"] == "失败":
        notes.append(problem("提炼失败", g["reason"], p["sid"], "阻断"))
    if g["status"] == "待确认":
        notes.append(problem("适用待确认", g["reason"], p["sid"]))
    if g["status"] == "未处理":
        notes.append(problem("原文未处理", "这一段未返回，请单独提炼或人工核对。", p["sid"], "阻断"))
    if "提供资产托管服务" in p["text"] and SCOPE_HINT.search(c.get("scope", "")):
        if g["status"] not in ("不适用", "参考"):
            notes.append(
                problem(
                    "范围不符",
                    "业务范围写明不做托管。这一段针对托管，请核实后排除或调整范围。",
                    p["sid"],
                )
            )
    if not guided and not expected and not rows and g["status"] == "参考" and MODAL.search(p["text"]):
        notes.append(problem("强制措辞", "原文有义务措辞但标成了参考，请复查执行对象与条件。", p["sid"]))
    found = set()
    for t in rows:
        t.pop("checkKey", None)
        t["reading"] = reading(t, g, p)
        annotate(c, g, p, t)
        key = fingerprint(t)
        if key in found:
            notes.append(
                problem(
                    "重复动作", "出现相同的动作，请合并或说明各自条件。", t["id"], "阻断", t["quote"]
                )
            )
        found.add(key)
        lead = ""
        if OUTLINE.match(t["quote"]) and "：" in p["text"]:
            lead = p["text"].split("：")[0]
        notes.extend(grounded(t, p, lead, attached))
        if (
            g["status"] == "适用"
            and not listed_subject(t["subject"], role)
            and role not in t["subject"]
        ):
            notes.append(problem("主体待核", "候选主体与所选角色不一致，请说明适用关系。", t["id"]))
    # 明确的反向、错引不计作命中。其余文字相似只作定位，不能当作审定。
    invalid = {
        k["rid"]
        for k in notes
        if k["level"] == "阻断" and k.get("kind") not in ("重复动作", "引文拒收", "格式拒收")
    }
    pool = [
        t
        for t in rows
        if t["id"] not in invalid
        or (
            not guided
            and any(v["kind"] == "主体待核" and v["rid"] == t["id"] for v in notes)
            and not any(
                v["level"] == "阻断" and v["rid"] == t["id"] and v["kind"] != "主体待核" for v in notes
            )
        )
    ]
    paired, assigned = tally(expected, pool)
    hits = []
    lost = []
    for i, (code, ref) in enumerate(expected):
        if i not in paired:
            lost.append(
                dict(
                    key=code,
                    **{k: ref.get(k, "") for k in ("task", "subject", "condition", "deadline", "quote")},
                )
            )
            notes.append(problem("疑似漏项", ref["task"], code, "核对", ref["quote"]))
            continue
        t = pool[paired[i]]
        t["checkKey"] = code
        hits.append(dict(key=code, rid=t["id"], task=ref["task"]))
        explicit = t["task"] + "，" + t.get("condition", "") + "，" + t.get("deadline", "")
        if ref.get("deadline") and any(k not in explicit for k in ref["deadline"].split("、")):
            notes.append(
                problem(
                    "时限遗漏", "复查原文时限“" + ref["deadline"] + "”。", t["id"], "核对", ref["quote"]
                )
            )
        required_ex = exceptions(ref.get("condition", ""))
        if required_ex and any(normalize(e) not in normalize(explicit) for e in required_ex):
            notes.append(
                problem(
                    "例外遗漏",
                    "动作中可能缺少“" + unique(required_ex) + "”。",
                    t["id"],
                    "核对",
                    ref["quote"],
                )
            )
        if (
            NEG.search(ref["task"])
            and not NEG.search(t["task"])
            and not re.search("拒绝|避免|仅在|阻止|防止", t["task"])
        ):
            notes.append(problem("禁止方向", "核对原文是否禁止该动作。", t["id"], "阻断", ref["quote"]))
        if guided and not source_quote(p["text"], t["quote"]):
            notes.append(problem("引文错位", "引文不能在当前版本中定位。", t["id"], "阻断"))
    # 不依赖提炼分句器，另查原文中单独出现的并列动作和方向。
    if not guided and rows and g["status"] in ("适用", "待确认"):
        all_tasks = "。".join(t["task"] for t in rows)
        verbs = r"报送|告知|告诫|提示|留存|保存|记录|签署|核对|核验|审核|审批|归档|备案|上报|披露|监测|追究|登记|报告|公示|通知|复核|报备|评估|调查|核查|整改|保管|分开|核实|审查"
        for sentence in re.split(r"[。；\n]", p["text"]):
            for cue in re.finditer(
                r"(?:，并|并且|同时|还应|且应|以及|不得|必须|应当)(?:应当|应|向客户|及时|定期|妥善|如实|分别|完整|逐笔|严格){0,3}("
                + verbs
                + r")",
                sentence,
            ):
                verb = cue[1]
                if verb not in all_tasks and not any(verb in x["task"] for x in lost):
                    notes.append(
                        problem(
                            "并列动作待查",
                            "原文出现“" + cue[0] + "”，请核实这一动作是否需要单列。",
                            p["sid"],
                            "核对",
                            sentence[:480],
                        )
                    )
        for value in exceptions(p["text"]):
            if len(value) > 3 and not any(
                normalize(value) in normalize(t.get("condition", "") + t["task"]) for t in rows
            ):
                if not any(x["kind"] == "例外遗漏" for x in notes):
                    notes.append(
                        problem(
                            "例外遗漏",
                            "请核对是否保留原文例外“" + value + "”。",
                            p["sid"],
                            "核对",
                            value,
                        )
                    )
    # 条款中的长列举可能只摘取了第一项，额外检查独立子项。
    if not guided and g["status"] in ("适用", "待确认") and (rows or MODAL.search(p["text"])):
        for line in p["text"].splitlines():
            if not OUTLINE.match(line) or len(line) < 6:
                continue
            body = compact(line).rstrip("。．.;；")
            if any(q and body and (q in body or body in q)
                   for q in (compact(t["quote"]).rstrip("。．.;；") for t in rows)):
                continue
            if not any(
                compact(a["quote"]) in compact(line) or compact(line) in compact(a["quote"])
                for a in lost
            ):
                notes.append(
                    problem(
                        "分项待查", "本分项没有直接引文，请核对是否需要单列。", p["sid"], "核对", line
                    )
                )
    extra = [t for j, t in enumerate(pool) if j not in assigned]
    if guided:
        for t in extra:
            notes.append(
                problem(
                    "基准外动作",
                    "与教学标注未直接对应，请核实是否误提或只是表述不同。",
                    t["id"],
                    "核对",
                    t["quote"],
                )
            )
    if any(re.search(r"另查|另行规定", t["task"]) for t in rows):
        notes.append(
            problem("需查关联文件", "本段含其他条件或另行规定，当前资料不足以确定其具体内容。", p["sid"])
        )
    if p["kind"] == "附件" and g["status"] not in ("待确认", "失败"):
        notes.append(problem("附件复查", "当前依据为附件文字，表格、公式和脚注请回查原件。", p["sid"]))
    if p["kind"] in ("修订说明", "附记") and g["status"] == "适用":
        notes.append(problem("版本待核", "请核对修订说明、附记涉及的版本和生效日期。", p["sid"]))
    # 只有与本次疑似漏项完全相同的线索才沿用人工处置。稍后核对仍计入待办。
    handled = set()
    for v in lost:
        res = g.get("decisions", {}).get(v["key"], {})
        if res.get("source") != v:
            continue
        if res.get("kind") == "omit" or (
            res.get("kind") == "add"
            and any(
                t.get("id") == res.get("rid")
                and t["task"] == res.get("task")
                and compact(t["quote"]) == compact(v["quote"])
                for t in rows
            )
        ):
            handled.add(v["key"])
    if handled:
        lost = [v for v in lost if v["key"] not in handled]
        notes = [v for v in notes if v["kind"] != "疑似漏项" or v["rid"] not in handled]
    apply_audit(c, p, g, notes, lost)
    invalid.intersection_update(n["rid"] for n in notes if n["level"] == "阻断")
    if g.get("decision") == "confirmed":
        approved = [t["id"] for t in rows if t.get("selected") and g["status"] == "适用"]
    else:
        approved = []
    blocked = any(v["level"] == "阻断" for v in notes)
    if blocked or (notes and not g.get("acknowledged")):
        approved = []
    for t in rows:
        t["approved"] = t["id"] in approved
        if t["id"] in invalid:
            t["focused"] = False
    g["audit"] = dict(
        expected=len(expected),
        matched=len(hits),
        hits=hits,
        lost=lost,
        notes=notes,
        blocked=blocked,
        approved=len(approved),
        extra=len(extra) if guided else 0,
        duplicates=sum(x["kind"] == "重复动作" for x in notes),
        related=links,
        background=background(g, p, role) if not rows else None,
    )
    return standard


def assess(c):
    """幂等。重新读取旧稿时只补充展示字段，不自动写分析库。"""
    reg = c["reg"]
    cautions = source_check(reg, c["day"])
    saved = c["coverage"]
    ids = [g["sid"] for g in saved]
    check(len(ids) == len(set(ids)), "提炼记录中有重复的原文编号，请复制并核实。")
    lookup = {g["sid"]: g for g in saved}
    check(set(ids).issubset({p["sid"] for p in reg["parts"]}), "提炼记录引用了当前版本不存在的条文。")
    coverage = []
    standard = UNITS
    for p in reg["parts"]:
        g = lookup.get(p["sid"]) or group(p["sid"], "未处理", "该段缺少处理记录。", [], "待补录")
        standard = audit_group(c, p, g)
        coverage.append(g)
    c["coverage"] = coverage
    evidence = {}
    for g in coverage:
        for t in g["items"]:
            fingerprint = (
                normalize(t["task"]),
                normalize(t["subject"]),
                normalize(t["condition"]),
                normalize(t["deadline"]),
            )
            evidence.setdefault(fingerprint, []).append(t["id"])
    for g in coverage:
        for t in g["items"]:
            same = evidence[
                (
                    normalize(t["task"]),
                    normalize(t["subject"]),
                    normalize(t["condition"]),
                    normalize(t["deadline"]),
                )
            ]
            t["otherSources"] = [s for s in same if s != t["id"]]

    def total(k):
        return sum(g["audit"][k] for g in coverage)

    def n(status):
        return sum(g["status"] == status for g in coverage)

    def outstanding(g):
        return bool(g["audit"]["notes"]) and not (
            g.get("acknowledged") and not g["audit"]["blocked"] and g.get("decision") == "confirmed"
        )

    for g in coverage:
        g["audit"]["open"] = outstanding(g)
    c["audit"] = dict(
        engine=ENGINE,
        standard=standard,
        reference=standard != UNITS,
        sourceWarnings=cautions,
        registered=len(coverage) - n("未处理"),
        total=len(coverage),
        unprocessed=n("未处理"),
        failed=n("失败"),
        applicable=n("适用"),
        pending=n("待确认"),
        excluded=n("不适用"),
        referenceOnly=n("参考"),
        expected=total("expected"),
        matched=total("matched"),
        missing=sum(len(g["audit"]["lost"]) for g in coverage),
        needs=sum(g["audit"]["open"] for g in coverage),
        blocked=total("blocked"),
        extra=total("extra"),
        duplicates=total("duplicates"),
        sameSources=[v for v in evidence.values() if len(v) > 1],
        rejected=sum(
            sum(x["kind"] in ("引文拒收", "格式拒收") for x in g.get("errors", [])) for g in coverage
        ),
        focused=sum(bool(t.get("focused")) for g in coverage for t in g["items"]),
        approved=total("approved"),
        tasks=sum(len(g["items"]) for g in coverage),
        checked=sum(g.get("decision") == "confirmed" for g in coverage),
    )
    return c


def snapshot(g):
    # 可读的修改前后内容，不带其他版本的嵌套历史。
    return dict(
        status=g["status"],
        reason=g["reason"],
        method=g["method"],
        items=[
            {
                k: t.get(k, "")
                for k in (
                    "id",
                    "subject",
                    "target",
                    "task",
                    "quote",
                    "condition",
                    "deadline",
                    "intent",
                    "operation",
                    "inspection",
                    "risk",
                    "tags",
                    "approved",
                    "reading",
                    "otherQuotes",
                )
            }
            for t in g["items"]
        ],
        findings=g.get("audit", {}).get("notes", []),
    )


def edit(c, b):
    from .extract import review_scope

    check(not c["matches"], "已有对标结果。请复制为新草稿后修改。", 409)
    sid = b.get("sid")
    previous = next((g for g in c["coverage"] if g["sid"] == sid), None)
    check(previous, "没有找到对应的外规段落。")
    operation = b.get("decision", "draft")
    check(operation in ("draft", "confirmed"), "请选择保存或复核。")
    reviewer = clean(b.get("reviewer", ""), "复核人", 70, operation == "draft")
    note = clean(b.get("note", ""), "复核说明", 600, operation == "draft")
    review_scope(c, b)
    current = next(g for g in c["coverage"] if g["sid"] == sid)
    if previous.get("decisions"):
        current["decisions"] = previous["decisions"]
    confirmed = operation == "confirmed"
    # 保留未变动作的来源，不把模型建议标成自己的判断。
    for t in current["items"]:
        original = next(
            (a for a in previous["items"] if a["task"] == t["task"] and a["quote"] == t["quote"]), None
        )
        if original:
            if original.get("otherQuotes"):
                t["otherQuotes"] = original["otherQuotes"]
            if all(
                original.get(k, "") == t.get(k, "")
                for k in (
                    "subject",
                    "target",
                    "condition",
                    "deadline",
                    "intent",
                    "operation",
                    "inspection",
                    "risk",
                )
            ) and original.get("tags", []) == t.get("tags", []):
                t["method"] = original["method"]
                if original.get("kind"):
                    t["kind"] = original["kind"]
    # An unaltered, rejected response cannot silently become a successful extraction after Save.
    if (
        previous.get("errors")
        and previous["status"] == current["status"]
        and (
            [(fingerprint(t), t["quote"]) for t in previous["items"]]
            == [(fingerprint(t), t["quote"]) for t in current["items"]]
        )
    ):
        current["errors"] = [
            dict(e, level="核对", message=e["message"] + " 核实已拒收或重复的内容后再确认。")
            for e in previous["errors"]
        ]
    if confirmed:
        check(current["status"] != "待确认", "请先明确本条适用性，再确认。")
        if current["status"] == "适用":
            check(any(t.get("selected") for t in current["items"]), "至少勾选一个已核对原文的动作。")
    current.update(
        decision=operation,
        reviewer=reviewer,
        note=note,
        checked=now(),
        acknowledged=confirmed and b.get("acknowledge") is True,
    )
    assess(c)
    if confirmed:
        flags = current["audit"]["notes"]
        hard = next((f for f in flags if f["level"] == "阻断"), None)
        if hard:
            raise UserError(hard["rid"] + "　" + hard["message"] + " 可先保存草稿。")
        if flags:
            check(
                current["acknowledged"],
                flags[0]["message"] + " 请先处理提示，或勾选已逐一核实并说明理由。",
            )
        check(
            not (
                c["audit"]["sourceWarnings"]
                and current["status"] == "适用"
                and not current["acknowledged"]
            ),
            "有版本提示，请核实后勾选已确认提示并说明理由。",
        )
    current["changes"] = [
        *previous.get("changes", []),
        dict(
            action="复核确认" if confirmed else "保存草稿",
            at=current["checked"],
            by=reviewer or "本机用户",
            note=note or current["reason"],
            before=snapshot(previous),
            after=snapshot(current),
        ),
    ]
    c["version"] = "2.0.0"
    return c


def reset_comparison(c, reason):
    c.pop("screening", None)
    if c.get("id"):
        c["parent"] = dict(id=c["id"], rev=c["rev"], reason=reason)
    c.update(matches=[], internal=[], cmpmode="", cmpmodel="", comparison="trial")
    c.get("trace", {}).pop("compare", None)
    return c


def retry_groups(c, replacements, label):
    """仅替换本次选定且校验有结果的段落。重试永远保存为独立草稿。"""
    previous = {g["sid"]: g for g in c["coverage"]}
    count = 0
    reset_comparison(c, "单独重提")
    for g in replacements:
        old = previous[g["sid"]]
        if g["status"] == "失败" and old["status"] not in ("失败", "未处理"):
            old.setdefault("attempts", []).append(dict(by=label, at=now(), reason=g["reason"]))
            continue
        previous[g["sid"]] = g
        count += 1
        g["changes"] = [
            *old.get("changes", []),
            dict(
                action="单独重提",
                at=now(),
                by=label,
                note="仅本段重新提炼，原版本保留。",
                before=snapshot(old),
                after=snapshot(g),
            ),
        ]
    check(count, "未得到有效的新结果，原始记录保持不变。")
    c["coverage"] = list(previous.values())
    if label != "本地重提" or c.get("mode") in ("ai", "mixed"):
        c["mode"] = "mixed"
        c["model"] = "分段重提 · 见处理明细"
    return assess(c)
