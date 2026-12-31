"""Isolated browser sample. No provider calls, real institutions or real regulations."""
from base64 import b64encode
from datetime import date

from workbench import portfolio, remediation, thematic
from workbench.assurance import assess
from workbench.extract import group, item
from workbench.util import now, uid


MODEL = "内置演示（未调用模型）"
ROLE = "云岛试验区示范银行"
SCOPE = "云岛试验区内的客户委托业务"
EXTERNAL = """云岛试验区业务回执管理指引（虚构演示）
云岛试验区模拟管理局令〔2025〕第1号
2025年1月1日公布

第一章 受理与告知
第一条 本指引适用于云岛试验区内办理客户委托业务的示范银行。
第二条 示范银行应在受理委托当日向客户发送带有唯一编号的电子回执。回执应列明受理时间、业务种类和查询方式。
第三条 发送失败的，示范银行应在下一个工作日内重新发送，并记录失败原因和重发结果。

第二章 记录与检查
第四条 示范银行应将回执、发送记录及重发记录关联保存，保存期自业务办结之日起不少于五年。
第五条 示范银行应每季度抽查回执发送情况，对发现的问题记录整改责任人及完成日期。
第六条 本指引自2025年2月1日起施行。"""
INTERNAL = """星河示范银行委托业务回执操作办法（虚构演示）
星银规〔2025〕第2号
2025年1月20日发布，2025年2月1日起施行。正式版，现行有效。

第一条 本办法适用于本行云岛试验区全部委托业务，运营管理部负责实施。
第二条 业务受理岗应在受理当日向客户发送电子回执，回执载明唯一编号、受理时间、业务种类及查询方式。
第三条 发送失败时，业务受理岗应在下一个工作日内重新发送。
第四条 运营管理部应将电子回执、发送记录、重发记录按委托编号关联，自业务办结之日起保存三年。
第五条 运营管理部每季度抽查回执发送情况，将发现的问题登记入册，列明整改责任人和完成日期。"""


# Handwritten walkthrough for the two fictional documents above, never applied to uploads.
EXAMPLES = {
    "第二条": dict(
        title="受理当日发送电子回执", tags=["客户告知", "电子回执"], level="中",
        background="客户提交委托后，需要知道银行是否已经受理。",
        intent="让每笔受理记录都有一张可查询的回执。",
        risk="回执缺少编号或发送过晚，可能使客户重复提交委托。",
        outcome="客户可以按编号核实受理时间和业务种类。",
        action="生成并发送回执", deadline="受理委托当日",
        scenario="业务受理、回执通知",
        steps=["受理时生成唯一编号，写入受理时间、业务种类和查询方式。", "当日向客户发送回执，核对系统中的发送状态。"],
        control="回执编号是否唯一，是否当日发送并列齐必要信息。",
        red="多个委托使用同一编号，或回执缺少查询方式。",
        method="抽取当天的受理流水，逐笔比对回执字段和发送时间。",
        status="满足", reason="内规明确了发送岗位、当日时限和回执必填信息。",
        gap="", advice="保留受理流水与回执发送记录，便于抽查。",
    ),
    "第三条": dict(
        title="重发失败回执并记录处理结果", tags=["异常处置", "重发记录"], level="中",
        background="首次发送失败后，业务可能已经受理，客户却未收到通知。",
        intent="确保失败回执得到及时处理，并能还原处置过程。",
        risk="只重发、不记录结果，后续无法确认客户是否收到回执。",
        outcome="每笔异常都有原因、重发时间和处理结果可查。",
        action="重新发送并留痕", deadline="首次发送失败后的下一个工作日内",
        scenario="回执发送失败、异常补发",
        steps=["登记失败原因，将回执加入重发清单。", "在下一个工作日内重发，将结果记入原委托记录。"],
        control="重发是否及时，失败原因和重发结果是否齐全。",
        red="只有重发时间，没有失败原因或重发结果。",
        method="从失败日志反查重发记录，核对时限及异常处置字段。",
        status="部分满足", reason="内规规定了重发时限，未规定记录失败原因和重发结果。",
        gap="缺少异常原因及重发结果两项记录要求。", advice="在内规第三条补充失败原因、重发时间及重发结果的登记要求。",
    ),
    "第四条": dict(
        title="关联保存回执记录至少五年", tags=["记录保存", "档案管理"], level="高",
        background="同一委托可能经历多次发送，分散的日志不便追溯。",
        intent="确保在规定的保存期内，可以还原每笔业务的回执发送过程。",
        risk="记录过早删除，处理客户争议时可能无法还原事实。",
        outcome="按委托编号即可调取回执及完整发送记录。",
        action="关联归档", deadline="自业务办结之日起不少于五年",
        scenario="业务办结、日志归档、到期清理",
        steps=["以委托编号关联电子回执、发送记录和重发记录。", "以办结日计算保存期限，在到期清理前核验是否已满五年。"],
        control="保存起点是否为办结日，保存期限是否至少五年。",
        red="办结仅三年便自动清理发送记录。",
        method="检查系统清理规则，抽取即将达到最低保存期限的样本，验证能否调取关联记录。",
        status="未满足", reason="两份文件均从办结日起算，内规规定三年，低于示例外规的五年下限。",
        gap="记录保存期限相差两年。", advice="将内规第四条改为至少五年，同步调整系统清理周期，核查存量记录。",
    ),
    "第五条": dict(
        title="每季度抽查回执并跟进整改", tags=["定期检查", "问题整改"], level="低",
        background="持续抽查有助于发现批量漏发和重复发生的问题。",
        intent="通过定期检查及时识别回执异常，明确整改责任。",
        risk="没有责任人和完成日期，问题可能长期悬而未决。",
        outcome="每季度均有抽查记录，发现的问题能追溯到具体责任人。",
        action="抽查并登记整改情况", deadline="每季度",
        scenario="季度抽查、发现异常、整改跟踪",
        steps=["每季度抽取样本，核对回执、发送状态和时间。", "把异常登记入册，填写整改责任人和完成日期。"],
        control="是否每季度抽查，问题是否逐项登记。",
        red="季度抽查缺失，或整改记录未列责任人。",
        method="按季度查阅抽查记录，对照问题清单核验责任人和完成日期。",
        status="满足", reason="内规明确每季度抽查，并登记责任人和完成日期。",
        gap="", advice="按季度保存抽查记录及问题登记册。",
    ),
}


def _import(studio, module, body, issuer, published,topic="委托业务回执"):
    title, number = body.splitlines()[:2]
    data = dict(filename=title + ".txt", file=b64encode(body.encode()).decode("ascii"))
    parsed = studio.route("parse", data)
    row = dict(data, digest=parsed["digest"], title=title, number=number, issuer=issuer,
               status="现行", version="虚构演示版", date=published, effective="2025-02-01", topic=topic)
    saved, = studio.route("intake", dict(module=module, files=[row], confirm=True))
    return studio.store.file(saved["id"])


def _catalog(case):
    groups = []
    for part in case["reg"]["parts"]:
        spec = EXAMPLES.get(part["path"])
        if not spec:
            case["coverage"].append(group(part["sid"], "参考", "示例文件信息、适用范围或施行日期。", [], MODEL))
            continue
        text = part["text"].partition(" ")[2]
        separator = {"第二条": "。", "第三条": "，并", "第四条": "，"}.get(part["path"])
        duties = text.rstrip("。").split(separator, 1) if separator else [text]
        facts = []
        for duty in duties:
            fact = item(duty, part["text"], ROLE, SCOPE, spec["deadline"], MODEL)
            fact.update(tags=spec["tags"], target="委托业务回执", intent=spec["intent"],
                        operation=spec["steps"][0], inspection=spec["method"], risk=spec["risk"])
            facts.append(fact)
        case["coverage"].append(group(part["sid"], "适用", SCOPE, facts, MODEL))
        detail = dict(kind="强制性", owner=ROLE, action=spec["action"], content=text, deadline=spec["deadline"],
                      direct=ROLE, indirect="示例内规由运营管理部负责实施。", scenarios=spec["scenario"],
                      exemption="示例条文未列明豁免。", steps=spec["steps"], control=spec["control"],
                      redFlags=spec["red"], method=spec["method"])
        fields = {k: spec[k] for k in ("title", "tags", "level", "intent", "background", "risk", "outcome")}
        groups.append(dict(fields, ids=[f["id"] for f in facts], requirement=text, subject=ROLE,
                           operation="".join(spec["steps"]), inspection=spec["method"], detail=detail))
    assess(case)
    return dict(thematic.build_analysis(case, groups, MODEL), demo=True)


def _matrix(st, ext, policy, day):
    reg = portfolio._regulation(st, ext["id"])
    rows = []
    for i, (article, spec) in enumerate(EXAMPLES.items(), 1):
        segment = next(p for p in policy["segments"] if p["text"].startswith(article + " "))
        proof = dict(policy=policy["id"], sid=segment["key"], loc=segment["loc"], quote=segment["text"])
        result = {k: spec[k] for k in ("status", "reason", "gap", "level", "advice")}
        result.update(evidence=[proof], current=segment["text"], policies=[policy["id"]])
        rows.append(portfolio._row(i, reg["groups"][i-1], result, result["policies"]))
    ref = uid("B")
    st.setdefault("matrix", {})[ref] = dict(
        id=ref, created=now(), day=day, title=reg["title"], external=ext["id"], record=reg["record"],
        version=reg["version"], project="", model=MODEL, signature="fictional-sample", demo=True,
        textOnly=False, versionStates=["现行"], textReviewed=False, scopeReviewed=True,
        policies=[portfolio._details(policy, {})], rows=rows)
    rows[1]["actions"] = [
        dict(dimension="流程", title="补齐回执重发登记流程", owner="运营管理部", days=14,
             next="在操作办法第三条加入失败原因、重发时间和重发结果的登记步骤，并用一笔失败回执走完流程。",
             acceptance="从原委托编号能追溯一次失败原因、重发时间和最终结果。", evidence="生效的重发流程及一笔脱敏的重发登记记录"),
    ]
    rows[2]["actions"] = [
        dict(dimension="制度", title="修订回执保存期限", owner="运营管理部", days=7,
             next="将第四条的三年修订为自业务办结之日起至少五年，范围包括回执、发送记录及重发记录。",
             acceptance="生效版本明确三类记录、办结日起算和至少五年的保存期限。", evidence="修订后的正式制度及生效记录"),
        dict(dimension="系统", title="调整归档清理策略", owner="信息科技部", days=7,
             next="按业务办结日计算清理日期，验证三类记录在未满五年时均不会被清理。",
             acceptance="生产环境已采用新策略，边界测试证明保存不足五年的记录不会被清理。", evidence="策略变更记录、上线记录及边界验证结果"),
        dict(dimension="控制点", title="排查存量回执的提前清理风险", owner="运营管理部", days=10,
             next="抽取办结满三年未满五年的委托，按编号核验回执、发送记录和重发记录，记录缺失项的处理结果。",
             acceptance="抽检记录能按委托编号追踪三类数据，发现的缺失项均有处理结论。", evidence="脱敏抽查清单和异常处理记录"),
    ]
    remediation.attach(st, st["matrix"][ref])


def seed(studio):
    """Initialize only an untouched browser session. Never repopulate deleted examples."""
    st = studio.store.state
    if st.get("demoSeeded") or studio.provider or any(st.get(k) for k in ("files", "cases", "projects", "chats", "matrix")):
        return
    ext = _import(studio, "external", EXTERNAL, "云岛试验区模拟管理局", "2025-01-01")
    policy = _import(studio, "internal", INTERNAL, "运营管理部", "2025-01-20")
    day = date.today().isoformat()
    case = studio.new(dict(document_id=ext["id"], version_id=ext["version"], identity=ext["digest"],
                           day=day, role=ROLE, scope=SCOPE, businessName=ext["topic"]))
    case.update(automatic=True, mode="demo", model=MODEL, catalogOnly=True, readAttempt=1)
    catalog = _catalog(case)
    count = len(case["coverage"])
    with studio.store.mutate() as state:
        doc = state["files"][ext["id"]]
        doc["demo"] = state["files"][policy["id"]]["demo"] = True
        doc["readout"] = dict(role=ROLE, scope=SCOPE, topic=ext["topic"], department="运营管理部",
                              summary="虚构示例覆盖回执发送、失败重发、记录保存和季度抽查。内规需补充重发记录，保存期限需由三年延至至少五年。",
                              model=MODEL, highlights=[], sample=0, warnings=[])
        doc["reading"] = dict(job=uid("B"), model=MODEL, synthesis=True, auditEnabled=False, role=ROLE,
                             attempt=1, created=now(), day=day, count=count, completed=count,
                             preview=True, rejected=0, initiative="", demo=True)
    studio.store.write(case, reading_ref=ext["id"], themes=catalog)
    with studio.store.mutate() as state:
        state["files"][ext["id"]]["reading"].update(unread=False, message="虚构演示 · 4 项监管重点，未调用模型。")
        _matrix(state, ext, policy, day)
        state["demoSeeded"] = True
