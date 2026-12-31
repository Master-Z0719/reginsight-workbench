"""Checks derived from the submitted clauses rather than a domain vocabulary.

These checks challenge a decision or an edit. They never award coverage by word overlap.
"""
from __future__ import annotations

import re
from . import bounds
from .util import compact

_MATERIAL = re.compile(r"(?:附录|附表|附件|附页)\s*([一二三四五六七八九十百零〇0-9A-Za-z]+)")
_MISSING = re.compile(r"(?:未|没有|不曾|无法|不能|尚待|缺少|缺失|待补|不全|不完整|不详|不明确|不足以|不可见|另需|需进一步)")
_ENUM = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]{2,40}(?:、[\u4e00-\u9fffA-Za-z0-9]{2,18})+(?:以及|和|与|及|并|、)?[\u4e00-\u9fffA-Za-z0-9]{0,18}")
_FIELD = re.compile(r"字段|指标|要素|明细|清单|项目|内容|列明|各项|齐全|同时|涵盖|一一|逐项")
_FIELD_VERB = re.compile(r"记录|报送|登记|填报|载明|列出|列示|包括|包含|覆盖|留存|保留|保存|提供|核验|核对|提交|披露|上传|采集|注明|填写|填列|检查|识别|核实")
_NONPOSITIVE = re.compile(r"无须|免予|豁免|无需|不再|不得|不必|禁止|未予|并非|未曾|不予|不含|未[予曾]?("+_FIELD_VERB.pattern+r")")
_DAY = r"(工作日|营业日|自然日|交易日|日历日)"
_ORDINAL = re.compile(r"(?:第([一二两三四五六七八九十百零〇0-9]+)|下(?:一|1)?|次(?:一|1)?|翌)(?:个)?"+_DAY+r"(?:的)?(?:结束|终了|届满)?(?:以前|之前|前|以内|内)")
_TRIGGER = re.compile(r"(确认|核实|收到|受理|发生|提交|办理|批准|生效|发现|完成|登记|签订|结束|届满|取得|接收|送达|出具|签收|交付|结算|移交|发出|通知|发布|开立|入账|通过)(?=[^，。；,;后]{0,10}(?:后|之日起|当日起|起))")
_REPLACES = re.compile(r"改为|调整为|改成|放宽至|改至|延长到|延长至|定为|修改为|修订为|延至|变更为|改用|替换为")
_LIMIT_ERROR = re.compile(r"更宽|放宽|延后|超时|逾期|超期|晚于|迟于|过长|较长|推迟|延长|超出|超限|宽于|不符合|截止时点|超[过出]|更晚")
_CUTOFF = re.compile(r"(?:期限|时限|期间|期满|到期|截止|限期|届满)(?:届满|期满|到期|时点|时间|之时|时刻)?(?:前|之前|以前)")
_BEFORE_DAY = re.compile(r"(?:早于|先于|必须在|须在|最迟在|不得迟于|提前至|在)(?:原|规定的|法定的)?[^。；，、]{0,14}?(?:届满|到期|截止|期满)(?:日期|当日|日)(?:之前|以前|前)?")
_BOUNDARY = re.compile(r"等于|恰(?:好)?[为达]|本数|等值|相等|临界|等号|含等|排除.{0,10}边界")
_REVERSED = re.compile(r"(?:不(?:再)?计入?|不包含|不包括|不纳入|剔除|排除|扣除)(?P<obj>[^，。；、,;]{2,24})")

def _num(s):
    return bounds._number(s) if re.fullmatch(r"[一二三四五六七八九十百零〇0-9]+",s) else s.casefold()


def supplied_annex(packet, facts, statement=""):
    """Resolve just the named annex of this principal. A different annex cannot substitute."""
    wanted={(f.get("principal") or f.get("sid"),_num(m[1]))
            for f in facts for m in _MATERIAL.finditer(f.get("quote",""))}
    named={_num(m[1]) for m in _MATERIAL.finditer(statement)}
    if named:
        wanted={p for p in wanted if p[1] in named}
    if not wanted:
        return []
    found=[]
    for source in packet.get("sources",()):
        if not source.get("appendix") or not source.get("principal"):
            continue
        raw=compact(source.get("text",""))
        if len(raw)<7:
            continue
        label=compact(source.get("path",""))+" "+raw[:26]
        nums={_num(m[1]) for m in _MATERIAL.finditer(label)}
        if m:=re.match(r"^[(（]?([一二三四五六七八九十百零〇0-9A-Za-z]+)[)）、.．]",raw):
            nums.add(_num(m[1]))
        if any((source["principal"],n) in wanted for n in nums):
            found.append(source['sid'])
    return found


def enumerated(quote, proof):
    """All named items must be present in one affirmative sentence of the quoted material."""
    for match in _ENUM.finditer(compact(quote)):
        names=re.split(r"、|以及|和|与|及",match[0])
        names[0]=_FIELD_VERB.split(names[0])[-1]
        if len(names)<2 or any(len(n)<2 or len(n)>20 for n in names):
            continue
        for text in proof:
            for sentence in re.split(r"[。；;\n]",compact(text)):
                if _NONPOSITIVE.search(sentence) or not _FIELD_VERB.search(sentence):
                    continue
                if all(n in sentence for n in names):
                    return names
    return []


def evidence_issues(facts, row, packet, missing, deferred):
    verdict=row.get('textStatus') or row['status']
    if verdict not in ('待补证','依据不足','未见相关条文'):
        return []
    statement=compact("。".join([row.get("current",""),row.get("reason",""),deferred or ""]))
    annex=supplied_annex(packet,facts,deferred or statement)
    if annex and _MATERIAL.search(statement) and _MISSING.search(statement):
        if re.search(r"另行发布|配套的?附件|另附|所引附件之外|与本附录不同|附件版本|独立表样",statement):
            return []
        if deferred and not _MATERIAL.search(deferred):
            return []
        return ["本项引用的附录内容已随正文提供，见 "+"、".join(annex)+"。核对已给字段和实际执行。若仅有字段分支缺口，请在对应核对项列一次。确缺另一文件时写出具体名称。"]
    if missing or deferred or not _FIELD.search(statement) or not _MISSING.search(statement):
        return []
    proof=[e["quote"] for e in row.get("evidence",[])]
    for fact in facts:
        if names:=enumerated(fact["quote"],proof):
            return ["所引内规同一句列有“"+"、".join(names)+"”。请逐一核对并排除主体、统计口径和触发条件差别。若仍待补证，明确指出哪项口径、版本或范围无法确认。"]
    return []


def deadlines(text):
    for line in re.split(r"[。；;\n]",compact(text)):
        for m in _ORDINAL.finditer(line):
            if re.search(r"不得早于|不少于|至少|提前|最早|不早于",line[:m.start()][-9:]):
                continue
            start=_TRIGGER.findall(line[:m.start()])
            value=_num(m[1]) if m[1] else "1"
            if start and str(value).isdigit() and len(str(value))<=8:
                yield (start[-1],m[2]),int(value),line,m


def _event_object(line, deadline):
    prefix=line[:deadline.start()]
    event=list(_TRIGGER.finditer(prefix))[-1]
    obj=re.split(r"之后|后|之日起|当日起|起",prefix[event.end():],maxsplit=1)[0]
    return obj.strip("的 ")


def stricter_deadline(sources,proof,proposal,*,acceptance=False):
    """Ask for a fresh comparison only when trigger, calendar and operative clause agree."""
    for src in sources:
        for trigger,n,s,m in deadlines(src):
            for quoted in proof:
                for key,v,t,p in deadlines(quoted):
                    if key!=trigger or v>=n or re.search(r"除外|豁免|顺延|另行",t):
                        continue
                    if not bounds._shared_action(s,t):
                        continue
                    left,right = _event_object(s,m),_event_object(t,p)
                    if left and right and left not in right and right not in left:
                        continue
                    # Independent events sharing a date do not identify the same control.
                    a=s[m.end():].split("，")[0].strip("。；，")
                    b=t[p.end():].split("，")[0].strip("。；，")
                    if a and b and not bounds._shared_action(a,b):
                        continue
                    for part in re.split(r"[。；;\n]",compact(proposal)):
                        if not any(k in part for k in (p[0],m[0])) and not _ORDINAL.search(part):
                            continue
                        if re.search(r"保持|保留|继续执行|无需修改|更早|更严|未放宽|未超期|并未延[后长]",part) and not _REPLACES.search(part):
                            continue
                        if (_LIMIT_ERROR.search(part) or _REPLACES.search(part)
                                or acceptance and m[0] in part and p[0] not in part and bounds._shared_action(s,part)):
                            return "同一起点和日历口径下，内规的“"+p[0]+"”早于“"+m[0]+"”。不要把更早的截止判为超期或放宽时限。若起点不同须分别说明。"
    return ""


def endpoint(sources,proof):
    return any(bounds._lost_endpoint(s,t,[v for v in proof if v!=t]) for s in sources for t in proof)


def proposal_issue(sources,proof,proposal):
    """Guard execution steps as well as acceptance checks. Do not rewrite a stricter existing rule."""
    src="。".join(compact(q) for q in sources)
    text=compact(proposal)
    if _CUTOFF.search(src) and not _BEFORE_DAY.search(src):
        for m in _BEFORE_DAY.finditer(text):
            if re.search(r"并非|不可|不得|无需|无须|不必|不得要求|不是|不$|不能$",text[:m.start()][-6:]):
                continue
            if m[0].startswith(("早于","先于","提前至")) or m[0].endswith("前"):
                if not re.match(r"(?:当天|当日)?(?:的)?(?:\d|[一二三四五六七八九十]|结束|届满|截止|时点|规定时间)",text[m.end():]):
                    return "截止时点不能改成必须早于截止日期。核对最后一天在规定时点前完成的样本，按原文时刻验收。"
    for sentence in re.split(r"[；;。]",text):
        for m in _REVERSED.finditer(sentence):
            if re.search(r"取消|删除|不得|不应|禁止|不能|废止|计入之前|计入原本|计入原来|原先|此前|原为",sentence[:m.start()][-9:]):
                continue
            obj=re.split(r"的方式|的口径|的规则|的规定|的要求|时|后|并|且|进行|计算|改为",m['obj'])[0]
            obj=obj.split("的",1)[0]
            if len(obj)<2 or len(obj)>14:
                continue
            if re.search(r"(?:不计入|不包括|不含|排除|扣除|不纳入)"+re.escape(obj),src):
                continue
            if any(re.search(r"(?<!不)(?:计入|纳入|包含|包括)"+re.escape(obj),compact(q)) for q in proof):
                return "措施把已纳入的计算对象改为排除。请核对起算、分母和纳入范围，仅调整原文冲突的条件。"
    return ""


_REINTRODUCE = re.compile(r"新增|增加|补充|补建|新设|另设|增设|新建|缺少|缺失|没有|尚无|未设置|未建立|未要求|未规定|未实施|未明确|未提供|不具备|未采取")
_KEEP = re.compile(r"保持|保留|沿用|继续|衔接既有|引用|遵守|不影响|已规定|不得改变|已有|仍按|无需|不必|不再|无需重复")


def _fragments(text):
    """Keep lexical sequences but ignore punctuation and generic modal modifiers."""
    value=re.sub(r"应当|必须|应|须|存在|发生|相关|全部|期间|要求|规定|进行|完全|落实|规则|条款","",compact(text))
    return {m[0] for m in re.finditer(r"[\u4e00-\u9fffA-Za-z]{2,}",value)}


def _overlap(a,b):
    def grams(s,n):
        return {v[i:i+n] for v in _fragments(s) for i in range(len(v)-n+1)}
    return grams(a,3)&grams(b,3)


def covered_issue(req,text):
    """Look for a claim of absence or an instruction to add a verified sibling protection."""
    covered=req.get("coveredControls",())
    if not covered or not _REINTRODUCE.search(text):
        return ""
    own=" ".join([req.get("gap",""),*req.get("externalQuotes",[])])
    for clause in re.split(r"[。；;，,\n]",compact(text)):
        m=_REINTRODUCE.search(clause)
        if not m or _KEEP.search(clause[:m.end()+4]):
            continue
        fragment=clause[m.end():]
        if not fragment:
            continue
        for other in covered:
            required=" ".join(other["required"])
            present=" ".join(other["present"])
            common=_overlap(fragment,required) - _overlap(fragment,own)
            direct=_overlap(fragment,present) - _overlap(fragment,own)
            if len(common)>=2 and direct and any(k in present for k in common):
                return "同一条款的其他已核实措施已覆盖该要求。请保留现有控制，仅描述和修订当前未落实的部分。"
    return ""


def critical_path(row):
    """Identify an evidenced path around a prerequisite. This is never a grade by itself."""
    gap=compact(row.get("gap",""))
    source="。".join([*(row.get("externalQuotes") or row.get("quotes") or [row.get("requirement","")]),
                     row.get("basisQuote","")])
    proof=row.get("policyQuotes") or [e["quote"] for e in row.get("evidence",[]) if e.get("quote")]
    if not proof or not re.search(r"须|应|不得|方可|必须|禁止|一律|仅可|只有|才可",source):
        return ""
    action=r"核验|核准|检查|审批|同意|确认|签字|授权|审核|复查|核查|复核|验收|许可|签署|批准|验证|签发|检验|检测|见证|把关|校验|审查|核对|认证|审计"
    if not re.search(action,source):
        return ""
    def permission(text,pattern):
        return any(not re.search(r"(?:不得|不能|不可|无需|禁止|不许|不准|严禁|并非|不允许|取消|杜绝|防止|避免|从未)(?:再|直接|擅自|自行|以.{0,6}名义)?$",text[:m.start()])
                   for m in re.finditer(pattern,text))
    explicit=permission(gap,r"免(?:予|于|除)?(?:.{0,10})?(?:"+action+r")|豁免|绕[过开]|跳过|无需|无须|不需要|不经|可不|可自行|自行.{0,12}即可")
    if _BOUNDARY.search(gap) and endpoint([source],proof):
        return "等值分支可能绕过强制前置控制"
    if not explicit or not any(permission(q,r"豁免|免[予除于]|免(?=.{0,8}(?:"+action+r"))|跳过|无[需须]|不需要|不经|不必|可不|自行|直接生效") for q in proof):
        return ""
    if re.search("独立|分离|另由|双人|不同人员|不得兼任|交叉|分别由",source):
        return "独立把关可能被同一人员代替"
    return "特定对象或条件可免除强制前置控制"


def impact_issue(req,impact,explanation):
    if problem:=covered_issue(req,explanation):
        return problem
    if not req.get("reviewPath"):
        return ""
    if impact=="高":
        if not re.search(r"未经|未获|无权|错误|漏|无法|失效|损失|泄露|滥用|不可逆|丧失|擅自|不知情|不受控|未能|缺失|直接|失去|不能|误[操作报发用放]|偏差|不实|受损|失控|错[报付放]|暴露|被篡改|不当|造成|导致|使得",explanation):
            return "请说明发生绕行后的实际影响，不要只复述控制名称或阈值。"
        return ""
    if "独立" in req["reviewPath"] and re.search(r"自查|自行|自核|自己|本人|原经办|同一人|原操作人",explanation) and not re.search(
            r"另有|另一|其他独立|独立于|双人|交叉|事前拦截|另行|自动拦截",explanation):
        return "同一人自查不能证明独立把关仍有效。请验证有无另一项独立措施能在行为发生前阻止同一后果，说明实际影响。"
    proof="。".join([*req.get("policyQuotes",[]),*[p for s in req.get("coveredControls") or () for p in s["present"]]])
    protected=re.compile(r"仍|另|通过|补救|恢复|事前|可逆|拦截|替代|补偿|弥补|阻止|防止|保障|保护|可撤|不影响|兜底|复原|阻断|复查|可以撤|可追回")
    clauses=re.split(r"[。；;，,]|但是|但|然而|不过|同时",compact(explanation))
    if not any(protected.search(s) and _overlap(s,proof) and not re.search(
            r"无法|不能|无从|并未|未能|缺少|没有|未设置|不具备|尚未|不存在",s) for s in clauses):
        return "该分支可绕过前置控制。请用引文说明同一分支仍有效的保护、影响为何有限或可补救。不能以缺少同类处罚或适用面小单独降级。"
    return ""


def implementation_issue(req, actions):
    """Require operational verification when evidence couples the gap directly to an automatic action."""
    if any(a.get("dimension") in ("系统","控制点","流程") for a in actions):
        return ""
    gap = compact(req.get("gap",""))
    auto = re.compile(r"(?:系统|平台|程序|设备|引擎|模块|脚本|网关|后台|接口|应用|终端).{0,6}自动|自动(?:执行|清理|删除|放行|拦截|触发|切换|关闭|过期|失效|生效|发送|批准|归档|同步|终止)")
    for proof in req.get("policyQuotes",()):
        for line in re.split(r"[。；;]",compact(proof)):
            m = auto.search(line)
            if not m or re.search(r"禁止|不得|不能|不再|未启用|不执行|未设置|尚未|不可",line[:m.start()][-6:]):
                continue
            nearby = re.split(r"[，,]",line[:m.start()])[-1]
            shared = _overlap(gap, line[m.start():]) or _overlap(gap,nearby)
            durations = {v["unit"]+str(v["value"]) for v in bounds.scan(line)
                         if v["unit"] in ("年","个月","周","日","天","工作日","自然日","小时","分钟","秒")}
            timed = (re.search(r"期满|届满|到期|逾期|超过|达到|结束后|到达|时限",nearby)
                     and any(v["unit"]+str(v["value"]) in durations for v in bounds.scan(gap)))
            if shared or timed:
                return "所引条文明确由系统自动执行该条件。请另列实际执行的调整与验证，使用运行记录或测试样本确认规则生效。"
    return ""
