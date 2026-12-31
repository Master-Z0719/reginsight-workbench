"""Direct responsibility, shared amendment targets and observable completion criteria."""
from __future__ import annotations

import re

from . import bounds
from .util import compact

_ORG = r"[\u4e00-\u9fa5A-Za-z]{2,16}?(?:管理委员会|办公室|中心|部门|处室|团队|部|处|科|组)"
_ACTOR = re.compile(
    r"(?:^|[。；;，,：:\n])(?:第[\d〇零一二两三四五六七八九十百千万]+[条款项])?"
    r"(?:该事项|本项工作|此项工作|相关工作|该项工作)?(?:由|交由|应由|须由|本行)?(?P<org>"+_ORG+r")"
    r"(?=应当|应|须|必须|负责|承担|牵头|组织|具体|负责|办理|在|逐|于|每|将|完成|最迟|管理|登记|收集|留存|核对|确认|保存|报送|编制|审核|统一|负责|执行|开展|依照|按照|及时|不得|可以|为.{0,6}(?:牵头|主管|责任|承办))")
_NOT_ACTOR = re.compile(r"^(?:上报|抄送|提示|报送|提交|告知|通知|报|向|至|发送|由其|经|对|在|从|与|按|记录|如果|对于|不得|可由|由|系统向|交付|委托)|及|或者|和|[的与]|(?:向|上报|移交|通知|提交|发送|提示|报送|交由).{2,}")
_GENERIC = {"相关部门","责任部门","有关部门","归口部门","本部门","其他部门","相关人员","业务小组","各部门","主管部门","内部","外部","全部"}
_ORG_TITLE = re.compile(r"^(?:本行|我行)?("+_ORG+r")$")


def primary_evidence(row):
    """A verified opposing sentence, not a shared paragraph number, determines the main proof."""
    proof=row.get("evidence",())
    conflict=compact(row.get("conflictQuote",""))
    if len(proof)>1 and len(conflict)>=6:
        matching=[e for e in proof if conflict in compact(e.get("quote",""))]
        if len(matching)==1:
            return matching
    return proof


def owners(batch, row):
    """An executing department named in a clause takes precedence over the document issuer."""
    direct, by_doc = [], []
    evidence=primary_evidence(row)
    for ref in evidence:
        for m in _ACTOR.finditer(compact(ref.get("quote", ""))):
            name = m["org"].removeprefix("本行")
            if name not in _GENERIC and not _NOT_ACTOR.search(name):
                direct.append(name)
    if direct:
        return list(dict.fromkeys(direct)), "条文职责"
    linked = {p.get("policy") for p in evidence} or set(row.get("policies", []))
    for p in batch.get("policies", []):
        if p["id"] not in linked:
            continue
        for name in re.split(r"[、,，/；;和与]",compact(p.get("department","") or "")):
            match = _ORG_TITLE.fullmatch(name)
            if match and name not in _GENERIC:
                by_doc.append(match[1])
    return list(dict.fromkeys(by_doc)), "制度归属" if by_doc else "职能建议"


def amendment_key(row):
    """Require the same specific internal paragraph and principal source; title/tag alone is insufficient."""
    facts = {(v.get("policy"),v.get("sid")) for v in row.get("evidence",())}
    clauses = {v.get("sid") for v in row.get("sourceRefs",()) if not v.get("appendix")}
    if len(facts)!=1 or len(clauses)!=1 or not all(next(iter(facts))) or not all(clauses):
        return None
    return (next(iter(facts)), next(iter(clauses)), row.get("domain",""),
            tuple(sorted(row.get("controlScope",{}).get("subject",[]))))


def _terms(text):
    text = re.sub(r"须在|应在|需要|应于|必须|完成|执行|落实|致使|进行|开展|办理|处理|操作|具体|仅限|范围|以内|以下|以上|按照|依据|不足|不同|重复|未按|相同|原因|明确|冲突|对应|环节|未能|主体|第一|第[一二三四五六七八九十百千万零\d]+|不得|超出", " ",text)
    stem = re.sub(r"第[一二三四五六七八九十百千万零\d]+条|[a-zA-Z]+\d+|外规|内规|规定|要求|制度|修改|调整|修订|改为|超过|不超过|上限|下限|自然日|工作日|交易日|营业日|适用|应当|不得|未明确|缺少|时间|时限|期限|条件|条款|标准|违反|例外|一致|记录|字段"," ",text)
    return {w[i:i+2] for w in re.findall(r"[\u4e00-\u9fa5]{2,}",stem)
            for i in range(len(w)-1) if not re.search(r"[一二三四五六七八九十百千万零]",w[i:i+2])}


def _limits(text):
    return {(v["unit"],v["value"]) for v in bounds.scan(text)
            if v["unit"] not in ("份","次","人","笔","户")}


def conflict_key(row):
    """Identify one quoted conflicting provision even when a second citation explains its application."""
    quote=compact(row.get("conflictQuote","")).strip("。；")
    clauses={s.get("sid") for s in row.get("sourceRefs",()) if not s.get("appendix")}
    if len(quote)<8 or len(clauses)!=1 or not all(clauses):
        return None
    refs={(v.get("policy"),v.get("sid")) for v in row.get("evidence",())
          if quote in compact(v.get("quote",""))}
    if len(refs)!=1 or not all(next(iter(refs))):
        return None
    return (next(iter(refs)),next(iter(clauses)),quote, row.get("domain",""))


_INHERITS = re.compile(r"(?:原(?:有|定|来)?|基本|通常|正常|基础|一般|上述|前述|既定|既有|常规|统一|该)(?:[\u4e00-\u9fff]{0,6})(?:期|时限|年限|标准|额度|上限|下限|比例|限额|间隔|要求|期限|门槛)")
_EXTRA_BREACH = re.compile(r"另有|另外|还(?:未|缺|存在)|同时(?:未|缺|存在)|亦未|未(?:明确|规定|记录|登记|执行|实施|保存|保留)|缺少|遗漏|未予|没有(?:要求|规定|明确)|重新起算|另行起算|擅自解除|直接清理|立即删除")


def inherited_limit(a,b):
    """Prove a common failing bound, never merge separate duties merely by number or topic."""
    key=conflict_key(a)
    if not key or key != conflict_key(b):
        return False
    ap,bp=(set(r.get("policies",())) for r in (a,b))
    if ap and bp and ap!=bp:
        return False
    roles=[set(r.get("controlScope",{}).get("subject",())) for r in (a,b)]
    if all(roles) and roles[0]!=roles[1]:
        return False
    wrong=_limits(key[2])
    if len(wrong)!=1:
        return False
    unit=next(iter(wrong))[0]
    for primary,dependent in ((a,b),(b,a)):
        wanted=_limits(primary["requirement"])
        if (len(wanted)!=1 or wanted==wrong or next(iter(wanted))[0]!=unit
                or _limits(dependent["requirement"]) or not _INHERITS.search(compact(dependent["requirement"]))):
            continue
        if any(_limits(r["gap"])!=wrong|wanted or _EXTRA_BREACH.search(r["gap"]) for r in (primary,dependent)):
            continue
        # The dependency must explicitly continue the same standard. A distinct
        # exception, waiver or shortened post-event limit needs its own review.
        refs=[compact(v.get("quote")) for v in dependent["evidence"]]
        if not any(_INHERITS.search(q) and re.search(r"仍|继续|依照|沿用|按照|按原|维持|不得缩短|不变|不低于|不超过",q)
                   and not re.search(r"免于|免予|豁免|无须|无需|重新计|不再|另行计算|可提前",q) for q in refs):
            continue
        if _terms(primary["gap"]) & _terms(dependent["gap"]) & _terms(key[2]+primary["requirement"]):
            return True
    return False


def common_repair(a, b):
    """Evidence of a common edit, even if separate checks have different grades or clocks.
    Scope compatibility is checked first. Numeric equality alone never implies a shared amendment.
    """
    key = amendment_key(a)
    if not key or key!=amendment_key(b):
        return False
    def material(r):
        return " ".join([r.get("title",""),r["requirement"],r["gap"],r.get("baseAdvice",r.get("advice",""))])
    x, y = material(a), material(b)
    for word in (r"(?:产品|设备|区域|型号|机构|渠道|分组|等级|类别|项目|车间|机组|厂区)[\dA-Za-z一二三四五六七八九十甲乙丙丁]+",r"[\u4e00-\u9fa5]{0,3}类(?:客户|产品|业务|账户|资产|贷款|设备|工单)"):
        left,right = set(re.findall(word,x)),set(re.findall(word,y))
        if left and right and left.isdisjoint(right):
            return False
    ar,br = a["requirement"], b["requirement"]
    ag,bg = a["gap"],b["gap"]
    aa,ba = a.get("baseAdvice",a.get("advice","")),b.get("baseAdvice",b.get("advice",""))
    # Same target limit and two independent mentions of a common incorrect value.
    shared = _limits(ar) & _limits(br)
    if (shared and _terms(ar) & _terms(br)
            and len(_limits(ag) & _limits(bg))>=2
            and (re.search(r"首[次笔期]|此后|后续|再次|转入|转为|变更为|变为|取早|较早",x+y)
                 or len(_terms(ag) & _terms(bg))>=2)):
        return True
    # Both proposals remove the same exemption or amend the same explicit omission.
    remove = r"删除|取消|撤销|去掉|废除|废止|移除"
    if (re.search(remove,aa) and re.search(remove,ba)
            and len(_terms(ag) & _terms(bg) & _terms(aa) & _terms(ba))>=2):
        return True
    return (len(_terms(aa) & _terms(ba) & _terms(ag) & _terms(bg))>=3
            and _limits(ag)==_limits(bg) and _limits(ar)==_limits(br))


def edits_external(text, regulation, internal_titles=()):
    if not text:
        return False
    # Mask verified internal titles to allow e.g. 《实施办法操作细则》 vs 《实施办法》.
    s = compact(text)
    names = {compact(n) for n in internal_titles if n}
    for n in sorted(names,key=len,reverse=True):
        if n != compact(regulation or ""):
            s = s.replace(n,"本行制度")
    names = ["外规","外部法规","监管法规","监管文件","监管规定","监管办法"]
    if regulation:
        names.append(compact(regulation).strip("《》"))
    obj = "(?:"+"|".join(re.escape(n) for n in names if n)+")"
    return bool(re.search(r"(?:修订|修改|改写|更改|变更|废止|调整|补充|删除|完善|新增|修正|重写)(?:现行|现有|该|上述|本次|相关|监管机构发布的|外部|原|《|“)*"+obj,s)
                or re.search(r"(?:将|在|对)《?"+obj+r"》?(?:中|的|第[\d一二三四五六七八九十]+条){0,3}(?:增加|新增|补充|修改|修订|改为|删除|进行修订)",s))


def repeated(texts):
    """Ignore punctuation and prefixes when an action is echoed back as its own acceptance test."""
    def norm(s):
        s = re.sub(r"[\W_]+","",s)
        return re.sub(r"^(?:整改后|验收标准|核查|检查|确认|已经|已完成|完成|已|应当|应|确保|验证)+","",s)
    values = [norm(v) for v in texts]
    return len(set(values))!=len(values)


_ELEMENTS = (
    (r"责任人|经办人|具体人员|具名人员|责任到人|经办人员|跟进人|落实到人", r"具体人员|责任人|经办人|跟进人|具名|到人|姓名|人员编号|员工号|经办岗人员|个人"),
    (r"处理期限|办理期限|办结时限|办结期限|截止日期|截止时间|处理时限|截止时点|完成期限|到期日", r"期限|时限|截止|办结日|到期|限时|最迟|截至|限期|完成日"),
    (r"(?:来源|原|初始|关联|原始|首次)[\u4e00-\u9fa5]{0,6}(?:编号|索引|标识|单号|流水号)", r"反查|回溯|追溯|关联|来源|初始|原始|首次|原.{0,6}(?:编号|标识|单号|流水号)"),
    (r"签字|签名|签章", r"签名|签字|签章|署名|签署|会签"),
)
_MISSING = re.compile(r"未(?:落实|列明|提供|写明|明确|要求|规定|填|登记|设置|记录|保存|保留|体现|关联|包含|报送|逐笔|指明|落实到)|缺(?:失|乏|少)|遗漏|不含|只有|仅有|未能|没有|无法")


def acceptance_issue(req, checks):
    """Check each expressly missing element against the combined tests of its assigned actions."""
    gap=compact(req.get("gap",""))
    omissions=[s for s in re.split(r"[。；;]",gap) if _MISSING.search(s)]
    for need,proof in _ELEMENTS:
        for s in omissions:
            start=_MISSING.search(s).start()
            missing=s[start:]
            if (m:=re.search(need,missing)) and re.search(need,req.get("requirement","")) and not re.search(proof,checks):
                return "验收标准尚未明确如何核实“"+m[0]+"”，须能从制度原文或实际记录逐项查验。"
    return ""


_HARD_STOP = re.compile(r"(?:永久|一律|绝对|任何情形下|始终|终身|到期后|届满后|期满后|到期时|期满时|期限结束后)(?:均|仍|也|一律|永久|再)?(?:不得|禁止|严禁|不允许|不可)(?:再|自行|自动|擅自)?([^，。；,、]{2,16})")
_CONDITIONAL = re.compile(r"除非|如有|若有|尚未|仍在|另有规定|未处理完|未完结|未结清|未解除|未完成|未获|未决|直至|在.{1,22}期间|仍需|未届满|完成前|解除前|处理完毕前")
_REMOVE_AUTO = re.compile(r"(?:取消|全面取消|关闭|停止|停用|移除|彻底删除|一律禁止|禁止|不得|无|不存在|不再(?:包含|保留|设置|允许)?)(?:全部|所有|任何|一切|系统|到期|期满后|相关|有关|的){0,4}自动(?P<act>清理|清除|删除|销毁|处置|覆盖|转出|注销|撤销|终止|失效|作废)")


def scope_issue(source, proposed):
    """Only flag a newly absolute prohibition, never infer rights about a silent case."""
    for part in re.split(r"[。；;\n]",compact(proposed)):
        for hit in _REMOVE_AUTO.finditer(part):
            if not any(v["op"]=="下限" for v in bounds.scan(source)):
                continue
            clause=re.split(r"[，,]",part[:hit.start()])[-1]
            if (_CONDITIONAL.search(part) or re.search(r"未满|到期前|届满前|期限内|期间|提前|(?:年|月|日|天)内",clause)
                    or re.search(r"不(?:得|应|必|需)|无需|并非|避免",clause[-4:])):
                continue
            if any(re.search(r"(?:禁止|不得|不允许|取消)(?:系统)?自动"+hit["act"],s) and not _CONDITIONAL.search(s)
                   for s in re.split(r"[。；;\n]",compact(source))):
                continue
            return "最低期限不能推导出取消全部自动处理。请限定适用时段，保留原文规定的例外与保护条件。"
        for hit in _HARD_STOP.finditer(part):
            if _CONDITIONAL.search(part) or re.search(r"删除|取消|去掉|撤销|避免|不得新增|不再规定",part[:hit.start()]):
                continue
            if any(not _CONDITIONAL.search(q) and re.search(r"(?:不得|严禁|禁止|不允许|不可)[^，。；]{0,8}"+re.escape(hit[1][:2]), q)
                   for q in re.split(r"[。；;\n]",compact(source))):
                continue
            return "建议扩大了禁止范围。请按原文保留适用期间、解除条件和例外，删除没有依据的绝对禁令。"
    return ""


def safe_advice(source, advice):
    """Discard only the unsupported recommendation, preserving the evidence and finding."""
    if not scope_issue(source,advice):
        return advice
    kept = []
    for sentence in re.split(r"[。；;\n]",advice):
        if scope_issue(source,sentence):
            match = _HARD_STOP.search(sentence)
            before = sentence[:match.start()].rstrip("，, ") if match else ""
            if (len(before) >= 8 and re.search(r"至少|不少于|不低于|不超过|不得超过|最迟|下限|上限",before)
                    and not before.endswith(("并","同时","以及","且"))):
                kept.append(before)
        elif sentence.strip():
            kept.append(sentence.strip())
    return "。".join(kept) + "。" if kept else "按所引原文修订对应内规，保留适用条件、例外及已有更严格的安排。"


def boundary_issue(req, checks):
    """Acceptance must test the governing bound, not require one literal value."""
    external = [*(req.get("externalQuotes") or [req.get("requirement","")]), *req.get("linkedLimits",[])]
    rules = {(v["unit"], v["value"], v["op"]) for q in external for v in bounds.scan(q)
             if v["op"] in ("上限","下限")}
    if not rules:
        return ""
    for line in re.split(r"[。；;\n]",compact(checks)):
        normalized = bounds._text(line)
        for v in bounds.scan(line):
            directions = {d for u,n,d in rules if (v["unit"],v["value"]) == (u,n)}
            if len(directions) != 1:
                continue
            direction = next(iter(directions))
            if v["op"] in ("上限","下限") and direction != v["op"]:
                return "验收条件与外规的上限或下限方向相反。核对比较方向和具体对象。"
            prefix = normalized[:v["start"]].rstrip("“'「‘\"")
            before=re.split(r"[,;。]",prefix)[-1]
            suffix=normalized[v["end"]:].lstrip("”'」’\"")
            exact=re.search(r"(?:等于|定为|改为|调整为|表述为|必须为|恰为|正好为|只能为|比例为|占比为|固定为|限为|年限为|期限为|时长为|间隔为|保管期为|保存期为|留存期为|保留期为|保存为|仅为)$",before)
            if (exact and not re.search(r"最低|最高|至少|最多|下限|上限|不少于|不低于|不超过|不得少于|不得超过|不晚于|最短|最长",before[-20:])
                    and not re.match(r"以上|以下|以内|之内|及以上|及以下|或更(?:长|短|高|低)",suffix)):
                return "请沿用原文的"+direction+"方向验收，允许更严格的数值，不要限定为唯一数字或字面写法。"
    return ""


def document_only(proof):
    """A policy revision log documents a publication, not an observed operational event."""
    proof = compact(proof)
    document = re.search(r"文本|制度|草案|模板|方案|流程图|说明书|办法|规程|细则|修订|发布|印发|发文|签发|审议稿",proof)
    proof = re.sub(r"(?:修订|发布|印发|发文|签发|审批|生效|签署|评审|修编|修订审批|制度变更)(?:的)?(?:记录|日志|截图|清单|凭证|说明|台账)", "",proof)
    return bool(document and not re.search(
        r"日志|实际|已办|样本|流水|工单|截图|凭证|实例|测试结果|记录|回执|明细|清单|轨迹|台账|实测|部署结果|抽查结果|时间戳|已(?:执行|登记|处理|核对|复核|上报|验收|抽查)",proof))


def bundled_step(action):
    step = compact(action.get("next",""))
    return bool(action.get("dimension") == "制度" and re.search(
            r"(?:另行|同时|同步|一并|并|还需|另需|随后|配套|[，,；。])(?:完成|对)?(?:更新|改造|修改|调整|重构|部署|上线|设置|配置|重设|优化|变更)"
            r"(?:相关|现有|对应|业务|操作|作业|实际|配套|后台|内部|管理){0,3}(?:流程|系统|程序|模块|参数|校验规则|审批链路)(?!规定|条款|文本|文件|说明)",step))


def action_issue(action):
    """Reject bundled implementation work that an amended document cannot prove."""
    if bundled_step(action):
        return "制度修订中夹带了流程或系统改动。若确需执行，请拆成独立任务，分别说明验收结果和执行证据。"
    if action["dimension"] != "制度" and document_only(action["evidence"]):
        return "制度或方案无法证明实际执行，请补充脱敏样本、日志或其他可核实的执行材料。"
    return ""
