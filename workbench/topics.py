"""业务检索、行动标签和风险线索。标签只辅助检索，不能决定适用性。"""

from __future__ import annotations

import re

from .signals import normalize, who
from .util import check, clean, compact

# 业务名由用户输入。主题用命中词和原文动作推断，未预置的领域仍可搜索和匹配。
GENERIC = {
    "业务",
    "制度",
    "文件",
    "监管",
    "规定",
    "办法",
    "条款",
    "银行",
    "机构",
    "金融",
    "管理",
    "审核",
    "流程",
    "公司",
    "内规",
    "外规",
}
MARKERS = [
    (
        "资产隔离",
        r"分账|分开保管|严格分开|分开管理|独立托管|自有资产|固有财产|资产隔离|完全分离",
        "不同客户或自有资金混用，无法区分资产归属。",
    ),
    ("协议与授权", r"签订|签署|协议|授权书|合同约定|各方责任", "权责边界不清，事后难以确认授权内容。"),
    ("付息兑付", r"本息|兑付|付息|本金|足额支付", "收款对象、到账金额或时间错误，可能损害客户权益。"),
    (
        "资金支付",
        r"支付|划拨|划转|出账|拨付|发放贷款|放款",
        "款项可能被错付、挪用或在条件不具备时支付。",
    ),
    ("信息报送", r"报送|上报|报备|备案|递交|报表", "信息可能迟报、漏报，或报送对象、内容有误。"),
    (
        "风险提示",
        r"提示风险|风险提示|风险揭示|提示.*?风险|告知|披露",
        "相关对象可能在未充分知情的情况下办理业务。",
    ),
    ("核验准入", r"审核|核验|签约前|受理|准入|资质|身份识别|资格", "不符合条件的业务可能被受理或授权。"),
    (
        "贷前调查",
        r"贷前|贷款调查|还款能力|借款人.*?调查|尽职调查|贷款用途",
        "调查材料不完整，可能误判借款人风险或资金用途。",
    ),
    ("审批与决策", r"授信|审批|审查|审贷分离|表决", "审批依据或权限不清，可能越权办理。"),
    (
        "持续监测",
        r"监测|监控|预警|贷后|跟踪|风险分类|风险评估|异常",
        "异常业务或风险变化可能未被及时识别。",
    ),
    ("留痕归档", r"留存|保留|记录|保存|回执|档案|归档|留痕", "办理过程缺少凭据，事后无法还原操作。"),
    ("信息保护", r"个人信息|隐私|数据安全|保密|泄露|敏感信息", "资料可能泄露、越权获取或被不当使用。"),
    ("核对与处理", r"复核|检查|对账|核对|异常处理|纠正|整改", "差异可能长期未发现，或发现后未跟进。"),
    (
        "岗位职责",
        r"职责|岗位|专门|培训|分工|责任人|人员|部门",
        "分工不清或岗位条件不足，关键步骤可能无人负责。",
    ),
    (
        "客户权益",
        r"消费者|投诉|收费|公示|公平|客户权益|销售行为",
        "客户权益可能受损，收费或办理过程难以解释。",
    ),
    ("限额与期限", r"低于|高于|超过|少于|限额|期限|比例|额度", "额度、时限或计算口径可能与原文不一致。"),
]
RULES = [(name, re.compile(pattern), risk) for name, pattern, risk in MARKERS]


def search_terms(topic, extra=""):
    topic = clean(topic, "业务类型", 60)
    more = clean(extra, "补充关键词", 150, True)
    words = []
    for phrase in re.split(r"[、，,；;／/\s|]+", topic + " " + more):
        word = normalize(phrase)
        core = re.sub(r"(业务管理|业务|管理办法|管理制度|操作规程|制度|领域|管理)$", "", word)
        for w in (core, word):
            if len(w) >= 2 and w not in GENERIC and w not in words:
                words.append(w)
    check(words, "请填写具体业务，例如个人贷款，或补充至少两个字的业务关键词。")
    check(len(words) <= 18, "关键词过多，请保留最相关的业务词。")
    return words


def matched(text, terms):
    normalized = normalize(text)
    # “受托管理责任”包含相邻的“托管”两字，不能仅据此当作资产托管业务。
    return [
        s
        for s in terms
        if s in (re.sub("受托管理|委托管理", "", normalized) if s == "托管" else normalized)
    ]


def snippet(text, terms, limit=152):
    text = compact(text)
    offsets = [text.lower().find(w.lower()) for w in terms]
    start = max(0, min((p for p in offsets if p >= 0), default=0) - 32)
    return (
        ("…" if start else "") + text[start : start + limit] + ("…" if start + limit < len(text) else "")
    )


def classify(t):
    flags = []
    for name, pattern, risk in RULES:
        if pattern.search(t["task"]):
            flags.append((name, risk))
    tags = t.get("tags", []) or [name for name, _ in flags[:3]]
    if not tags:
        tags = ["其他要求"]
    reason = flags[0][1] if flags else "原文中的执行条件或动作可能没有写入制度，需要核实。"
    risk = t.get("risk") or reason
    return tags, risk


def annotate(c, g, p, t):
    idea = t["reading"]
    tags, risk = classify(t)
    project = c.get("project") or {}
    words = project.get("terms", [])
    direct = matched(t["task"] + " " + t.get("condition", "") + " " + t.get("target", ""), words)
    origin = matched(p["text"] + " " + p.get("chapter", ""), words)
    title = matched(p.get("docTitle", "") + " " + p.get("docTopic", ""), words)
    basis = direct or origin or title
    identity = who(c["role"], t["subject"])
    t["roleRelation"] = identity
    matches = g["status"] in ("适用", "待确认") and bool(basis) and identity in ("直接主体", "相关主体")
    t["focused"] = bool(matches)
    t["relevance"] = "、".join(basis) if project else ""
    idea.update(
        tags=tags,
        risk=risk,
        riskSource=("模型建议" if t["method"] == "AI 提炼" else "人工意见")
        if t.get("risk")
        else "本地建议",
        tagSource=("模型标签" if t["method"] == "AI 提炼" else "人工标签")
        if t.get("tags")
        else "本地标签",
    )


def custom_tags(raw):
    if not raw:
        return []
    if isinstance(raw, str):
        raw = [s for s in re.split(r"[、,，；;|\s]+", raw) if s]
    check(isinstance(raw, list) and len(raw) <= 6, "每项最多填写 6 个标签。")
    return list(dict.fromkeys(clean(k, "标签", 24) for k in raw))
