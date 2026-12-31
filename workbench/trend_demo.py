"""A hand-authored lending example. The risk engine queries the real local sample DB on each run."""

from . import portfolio, remediation, thematic, trend_risk
from .assurance import assess
from .demo import MODEL, _import
from .extract import group, item
from .util import now, uid

ROLE = "示范银行"
SCOPE = "云岛试验区内的个人经营贷款贷后检查"
TOPIC = "个人经营贷款贷后检查"
EXTERNAL = """个人经营贷款贷后检查指引（虚构演示）
云岛模拟规〔2025〕8 号
2025年1月5日公布，自2025年2月1日起施行。

第一条 本指引适用于云岛试验区内办理个人经营贷款的示范银行。
第二条 示范银行应逐笔记录贷后检查日期、检查人员和检查结论。
第三条 发现异常应于当日上报，记录上报时间、接收人，逐笔登记跟进责任人和处理期限，并在处理后记录复核意见。
第四条 正常类贷款应当至少每季度开展一次贷后检查。
第五条 贷后检查表应标明贷款编号，并按统一格式填写检查表编号，以便检索。
第六条 每次贷后检查完成后，应将检查记录和相关附件按贷款编号归档。
第七条 涉及联合授信的，应将该笔贷款的检查结论同步至牵头行。"""
INTERNAL = """个人经营贷款贷后检查操作细则（虚构演示）
星河示范银行信贷〔2025〕3 号
2025年1月20日发布，自2025年2月1日起施行。正式版，现行有效。

第一条 本细则适用于本行云岛试验区个人经营贷款，信贷管理部负责实施。
第二条 客户经理应按笔记录贷后检查日期、检查人员和检查结论。
第三条 客户经理发现异常应于当日向支行负责人上报并跟进处理。
第四条 对正常类贷款，客户经理每半年开展一次贷后检查。
第五条 客户经理应在贷后检查表上标明贷款编号，保存检查日期和检查人员信息。
第六条 每次完成检查后，客户经理应将检查记录和全部附件按贷款编号归档。"""

# The six observations apply exclusively to the two texts above.
EXAMPLES = [
    (
        "第二条",
        "检查记录的基本要素",
        "贷后检查",
        "满足",
        "低",
        "内规已明确逐笔记录检查日期、检查人员和检查结论。",
        "",
        "",
        "逐笔核对三个记录字段，检查结论能否回溯到经办人员。",
        "检查记录缺少关键字段，难以还原操作。",
        "每次检查时",
    ),
    (
        "第三条",
        "异常上报与跟进闭环",
        "异常管理",
        "部分满足",
        "中",
        "已要求当日上报，但缺少逐笔跟踪和事后复核记录，可能出现上报后无人跟进或处置逾期。",
        "内规未要求登记上报时间和接收人，未要求逐笔登记跟进责任人和处理期限，也未要求处理后记录复核意见。",
        "先查存量未结异常，为每笔补齐跟进责任人和期限。修订细则第三条，在异常台账登记上报时间与接收人，结案前核对并记录复核意见。",
        "从预警清单追溯上报、责任分配、处理期限和复核记录。",
        "异常已上报却没有人跟踪处理。",
        "发现异常当日上报，处理后复核",
    ),
    (
        "第四条",
        "正常类贷款的检查频次",
        "检查频次",
        "未满足",
        "中",
        "内规安排了定期检查，但半年一次的检查周期长于按季检查的要求，可能延后发现异常。",
        "正常类贷款的贷后检查频次为每半年一次，未达到至少每季度一次。",
        "将细则第四条改为至少每季度一次。按借款人清单核对当季检查安排，列出缺漏和补查结果。",
        "将检查台账与正常类贷款清单按季度交叉核对。",
        "半年检查安排造成整季无人检查。",
        "至少每季度一次",
    ),
    (
        "第五条",
        "统一检查表编号",
        "记录管理",
        "部分满足",
        "低",
        "贷款编号和检查记录已经留存，缺少统一检索格式主要影响查找效率。",
        "已登记贷款编号，缺少统一的检查表编号格式。",
        "在检查表上补充统一编号栏和填写示例，保留现有贷款编号。用一份已填写的检查表验证能否按编号检索。",
        "从检查表编号反查贷款编号和对应检查记录。",
        "不同表单用不同编号格式，检索不便。",
        "填表时",
    ),
    (
        "第六条",
        "检查记录及附件归档",
        "档案管理",
        "满足",
        "低",
        "内规明确检查结束即按贷款编号归档检查记录与附件。",
        "",
        "",
        "按贷款编号抽查记录和附件是否齐全。",
        "附件与对应贷款无法关联。",
        "每次检查完成后",
    ),
    (
        "第七条",
        "联合授信的检查结论共享",
        "联合授信",
        "待补证",
        "中",
        "在本次上传的细则中没有找到直接条文，尚不能判断联合授信是否适用。",
        "未取得适用范围和向牵头行同步结论的直接依据。",
        "",
        "核对联合授信适用范围与信息共享约定。",
        "检查结论未在参与行之间及时共享。",
        "涉及联合授信时",
    ),
]


def _action(dim, title, days, step, acceptance, evidence, target):
    return dict(
        dimension=dim,
        title=title,
        owner="信贷管理部",
        days=days,
        next=step,
        acceptance=acceptance,
        evidence=evidence,
        targetQuote=target,
    )


PLANS = {
    "第三条": [
        _action(
            "控制点",
            "排查存量未结异常",
            3,
            "将预警清单与台账逐笔勾稽，补登记责任人和期限，把逾期事项交支行负责人跟踪。",
            "未结预警均能对应到责任人和处理期限，逾期事项有跟踪记录。",
            "脱敏预警清单、异常台账及逾期跟踪记录",
            "跟进责任人和处理期限",
        ),
        _action(
            "制度",
            "补齐异常上报和复核要求",
            7,
            "修订细则第三条，保留当日上报要求，明确登记时间、接收人、责任人、处理期限和复核意见。",
            "生效条文保留当日上报要求，并明确五项登记内容与处理后复核。",
            "正式发布的细则第三条及生效记录",
            "上报时间和接收人",
        ),
        _action(
            "流程",
            "落实异常结案复核",
            10,
            "建立异常登记和复核步骤。上报后逐笔分配责任人及期限，处理完成后由复核岗记录意见再结案。",
            "可从一笔已结异常追溯上报时间、接收人、责任人、期限及处理后的复核意见。",
            "一笔脱敏的已结异常台账与对应复核记录",
            "处理后记录复核意见",
        ),
    ],
    "第四条": [
        _action(
            "制度",
            "将正常类贷款检查调整为按季开展",
            14,
            "修订细则第四条，明确正常类贷款至少每季度检查一次。",
            "生效细则同一适用范围的检查频次已调整为至少每季度一次。",
            "正式发布的检查细则及生效记录",
            "贷后检查频次",
        ),
        _action(
            "控制点",
            "核对当季贷后检查覆盖情况",
            14,
            "按季将正常类贷款清单与检查台账逐笔比对，记录漏查及补查情况。",
            "当季每笔正常类贷款有检查记录，漏查项均记录补查结果。",
            "脱敏的季度检查对照表与补查记录",
            "至少每季度一次",
        ),
    ],
    "第五条": [
        _action(
            "流程",
            "统一检查表编号并验证检索",
            30,
            "调整检查表编号栏及填写指引，录入样本并按新编号回查。",
            "已填写样本符合统一格式，可按检查表编号检索到原始记录及贷款编号。",
            "带统一编号的脱敏样本及对应检索记录",
            "检查表编号格式",
        )
    ],
}


def _catalog(case):
    groups = []
    specs = {v[0]: v for v in EXAMPLES}
    for part in case["reg"]["parts"]:
        if part["path"] not in specs:
            case["coverage"].append(group(part["sid"], "参考", "示例适用范围或文件信息。", [], MODEL))
            continue
        _, title, tag, _, impact, _, _, _, method, risk, deadline = specs[part["path"]]
        text = part["text"].partition(" ")[2]
        tags = ["贷后检查", tag] if tag != "贷后检查" else [tag, "记录管理"]
        fact = item(text, part["text"], ROLE, SCOPE, deadline, MODEL)
        fact.update(
            tags=tags,
            target="个人经营贷款",
            intent="确保" + title + "有据可查。",
            operation=text,
            inspection=method,
            risk=risk,
        )
        case["coverage"].append(group(part["sid"], "适用", SCOPE, [fact], MODEL))
        detail = dict(
            kind="强制性",
            owner=ROLE,
            action=title,
            content=text,
            deadline=deadline,
            direct=ROLE,
            indirect="示例细则由信贷管理部负责实施。",
            scenarios=TOPIC,
            exemption="示例条文未列明豁免。",
            steps=[text, method],
            control=method,
            redFlags=risk,
            method=method,
        )
        groups.append(
            dict(
                title=title,
                tags=tags,
                level=impact,
                intent=fact["intent"],
                background="开展" + TOPIC + "时需核实相关记录。",
                risk=risk,
                outcome="可按贷款编号追溯相应检查事实。",
                ids=[fact["id"]],
                requirement=text,
                subject=ROLE,
                operation=text,
                inspection=method,
                detail=detail,
            )
        )
    assess(case)
    return dict(thematic.build_analysis(case, groups, MODEL), demo=True)


def _matrix(st, ext, policy, day, feed):
    reg = portfolio._regulation(st, ext["id"])
    rows = []
    for i, spec in enumerate(EXAMPLES, 1):
        article, _, _, status, impact, reason, gap, advice, *_ = spec
        seg = next((s for s in policy["segments"] if s["text"].startswith(article + " ")), None)
        proof = [dict(policy=policy["id"], sid=seg["key"], loc=seg["loc"], quote=seg["text"])] if seg else []
        result = dict(
            status=status,
            reason=reason,
            gap=gap,
            level=impact if status in remediation.GAPS else "待评估",
            advice=advice,
            evidence=proof,
            current=seg["text"] if seg else "",
            policies=[policy["id"]],
        )
        if article in PLANS:
            result["actions"] = [dict(v) for v in PLANS[article]]
        rows.append(portfolio._row(i, reg["groups"][i - 1], result, result["policies"]))
    ref = uid("B")
    batch = dict(
        id=ref,
        created=now(),
        day=day,
        title=reg["title"],
        external=ext["id"],
        record=reg["record"],
        version=reg["version"],
        project=reg["project"],
        model=MODEL,
        signature="example-loan-300",
        demo=True,
        textOnly=False,
        versionStates=["现行"],
        textReviewed=False,
        scopeReviewed=True,
        policies=[portfolio._details(policy, {})],
        rows=rows,
    )
    st["riskSettings"] = dict(trend_risk.DEFAULTS, enabled=True)
    trend_risk.evaluate(batch, st["riskSettings"], feed)
    st.setdefault("matrix", {})[ref] = batch
    remediation.attach(st, batch)
    return ref


def seed(studio):
    st = studio.store.state
    if (
        st.get("demoSeeded")
        or studio.provider
        or any(st.get(k) for k in ("files", "cases", "projects", "chats", "matrix"))
    ):
        return
    ext = _import(studio, "external", EXTERNAL, "云岛模拟金融监管局", "2025-01-05", TOPIC)
    policy = _import(studio, "internal", INTERNAL, "信贷管理部", "2025-01-20", TOPIC)
    day = studio.reglens.last or "2026-12-25"
    case = studio.new(
        dict(
            document_id=ext["id"],
            version_id=ext["version"],
            identity=ext["digest"],
            day=day,
            role=ROLE,
            scope=SCOPE,
            businessName=TOPIC,
        )
    )
    case.update(automatic=True, mode="demo", model=MODEL, catalogOnly=True, readAttempt=1)
    catalog = _catalog(case)
    count = len(case["coverage"])
    with studio.store.mutate() as state:
        doc = state["files"][ext["id"]]
        doc["demo"] = state["files"][policy["id"]]["demo"] = True
        doc["readout"] = dict(
            role=ROLE,
            scope=SCOPE,
            topic=TOPIC,
            department="信贷管理部",
            summary="演示贷后检查记录、异常上报、检查频次、表单编号、归档与联合授信要求。",
            model=MODEL,
            highlights=[],
            sample=0,
            warnings=[],
        )
        doc["reading"] = dict(
            job=uid("B"),
            model=MODEL,
            synthesis=True,
            auditEnabled=False,
            role=ROLE,
            attempt=1,
            created=now(),
            day=day,
            count=count,
            completed=count,
            preview=True,
            rejected=0,
            initiative="",
            demo=True,
        )
    studio.store.write(case, reading_ref=ext["id"], themes=catalog)
    with studio.store.mutate() as state:
        state["files"][ext["id"]]["reading"].update(
            unread=False, message="虚构演示 · 6 项监管重点，未调用模型。"
        )
        ref = _matrix(state, ext, policy, day, studio.reglens)
        state["demoSeeded"] = True
    return ref
