"""对标缺口初筛。结论只反映所选材料，保留原文和待补证据。"""

from __future__ import annotations

import re

from .signals import NEG, TIME, normalize
from .topics import RULES
from .util import compact


def key_actions(text):
    return {k for k, rx, _ in RULES if rx.search(text)}


def title_snip(req):
    phrase = req["task"]
    after = re.split(r"(?:应当|必须)", phrase, maxsplit=1)[-1]
    if len(after) >= 4 and "不得" not in phrase and "严禁" not in phrase:
        phrase = after
    return phrase[:90] + ("…" if len(phrase) > 90 else "")


def baseline(req):
    what = title_snip(req)
    return f"先查阅配套规程、附件及未上传的制度。若确认缺失，建议在相关制度中补写“{what}”的执行主体、办理条件和留痕要求。确无相应制度时再考虑新订。"


def meaningful(req, s, tokenize):
    a = req["task"]
    if len(compact(a)) >= 6 and compact(a) in compact(s):
        return True
    core = re.split("应当|必须|应予|不得|应在|应向|应对|应按", a, maxsplit=1)[-1]
    intersection = tokenize(core) & tokenize(s)
    three = {w for w in intersection if len(w) >= 3}
    strong = key_actions(core) & key_actions(s)
    return bool(
        (len(three) >= 2 and len(intersection) >= 5)
        or (strong and (three or len(intersection) >= 2))
        or (len(core) <= 9 and len(intersection) >= 2)
    )


ACTION_GROUPS = [
    r"核验|验证|核实|审核|核对|审查|核查|查验",
    r"提示|告知|揭示|提醒",
    r"监测|监控|跟踪|跟进|预警",
    r"归档|存档|留痕|记录|保存|留存|保留",
    r"报送|报备|上报|报表|报告|备案|提交",
    r"分开|隔离|分离|分账",
    r"支付|划拨|划转|放款|发放",
    r"受理|放行|办理",
    r"批准|审批|审议|授权",
    r"调查|尽调",
    r"追究|追责|追偿",
    r"披露|公示|公告",
    r"签署|签订|订立",
    r"保管|托管",
    r"设立|建立|制定|完善",
    r"识别|评估|评价",
    r"泄露|泄漏|披露",
]


def verbs(text):
    return {n for n, g in enumerate(ACTION_GROUPS) if re.search(g, text)}


def draft_clause(req):
    body = req["task"].rstrip("。；")
    if len(body) > 300:
        return "参照所列原文逐项补写动作、期限和例外条件。"
    who = req["subject"]
    if who and who not in body and "待核" not in who:
        body = who + ("" if re.match("必须|不得|应|严禁|须|禁止", body) else "应") + body
    qualifiers = [s for s in [req.get("deadline"), req.get("condition")] if s and s not in body]
    note = " 同时核实适用限制和时限（" + "，".join(qualifiers)[:320] + "）。" if qualifiers else ""
    return "讨论稿为“" + body + "。”" + note


def select(scope, ev, keys, tokenize):
    prior = list(keys)
    exact = [k for k in prior if meaningful(scope, ev[k]["text"], tokenize)]
    exact.sort(
        key=lambda k: (
            ev[k]["eligible"] != "现行",
            -len(verbs(scope["task"]) & verbs(ev[k]["text"])),
            -len(key_actions(scope["task"]) & key_actions(ev[k]["text"])),
            -len(tokenize(scope["task"]) & tokenize(ev[k]["text"])),
        )
    )
    return exact


def initial(req, ev, choices, match, tokenize):
    usable = select(req, ev, choices, tokenize)
    p = ev[usable[0]] if usable else None
    exact = title_snip(req)
    extra = ""
    if req["scopeStatus"] != "适用":
        extra = "先核实适用条件。"
    if req.get("roleRelation") in ("其他主体", "主体待核", "角色待核"):
        return match(
            req,
            "待复核",
            "",
            "执行方与本次角色不完全对应。",
            "先核实该义务是否由本机构承担，暂不据此要求补制度。",
            choices,
            "本地初筛",
        )
    if not p:
        return match(
            req,
            "待补证",
            "",
            extra + "已选制度中未找到能说明“" + exact + "”的直接条款。",
            extra + baseline(req),
            choices,
            "本地初筛",
        )
    if p["eligible"] != "现行":
        return match(
            req,
            "待补证",
            p["key"],
            extra + "相关依据仅来自" + p["eligible"] + "版本，需验证现行版本。",
            "补充评估日可用的制度或有效版本证明，再核对“" + exact + "”。",
            choices,
            "本地初筛",
        )
    body = p["text"]
    t = req["task"]
    deadline = req["deadline"]
    points = []
    another = []
    status = "待复核"
    reason = "检索到相关表述。"
    if deadline and not all(normalize(k) in normalize(body) for k in deadline.split("、")):
        observed = "、".join(dict.fromkeys(TIME.findall(body)))
        points.append(
            "时间或频率为“"
            + deadline
            + "”"
            + ("，该内规写有“" + observed + "”" if observed else "，该段未见相同时限")
        )
    risk = re.search(
        r"(?:可先|可直接|允许|可以|准予)(?:先行|直接|提前)?(受理|放行|办理|发放|泄露|转让|代办)", body
    )
    reversal = NEG.search(t) and risk and risk[1] in t and not NEG.search(body)
    if reversal:
        reason = "外规有禁止措辞，候选条款出现“" + risk[0] + "”。需要核实适用前提是否相同。"
        status = "冲突" if req["scopeStatus"] == "适用" else "待复核"
        action = "核对例外依据与办理条件。若无例外依据，删除相反表述，并按原文补入禁止条件。"
    else:
        for phrase in (
            "实时",
            "及时",
            "足额",
            "按时",
            "完整",
            "准确",
            "分别",
            "固有财产",
            "各类财产",
            "严格分开",
            "留存",
            "复核",
            "逐笔",
            "签订协议",
            "独立审批",
            "各方责任",
            "受理前",
            "风险提示",
            "回执",
            "报送",
            "授权范围",
            "贷款用途",
            "跨境人民币资金收支信息",
        ):
            if phrase == "签订协议" and re.search("签[署订].{0,10}协议", body):
                continue
            if phrase in t and phrase not in body and phrase not in deadline:
                points.append("“" + phrase + "”")
        if points:
            desc = "、".join(points[:5])
            reason += "这段文字未明确或需复查的内容包括" + desc + "。"
            tokens = [v.strip("“”") for v in points if v.startswith("“")] + [
                v for v in deadline.split("、") if v
            ]
            another = [
                ev[k]
                for k in usable[1:]
                if ev[k]["eligible"] == "现行"
                and any(v in ev[k]["text"] and v not in body for v in tokens)
            ]
            shared = verbs(t) & verbs(body)
            if another:
                peer = another[0]
                return match(
                    req,
                    "待复核",
                    p["key"],
                    extra + reason + "其他条款可能另有说明。",
                    "请合并核对《"
                    + peer["title"]
                    + "》"
                    + peer["loc"]
                    + "和所选依据，确认是否由多条制度共同落实。",
                    choices,
                    "本地初筛",
                )
            if not shared or (
                not any(len(w) >= 3 for w in tokenize(t) & tokenize(body))
                and len(tokenize(t) & tokenize(body)) < 3
            ):
                return match(
                    req,
                    "待复核",
                    p["key"],
                    extra + "条款有相近用词，尚无法确定是否为同一操作。",
                    "请先核对操作对象与背景，再判断是否要补写“" + exact + "”。",
                    choices,
                    "本地初筛",
                )
            action = (
                "先核实配套规程。若确有缺口，建议修订《"
                + p["title"]
                + "》"
                + p["loc"]
                + "。"
                + draft_clause(req)
            )
            if req["scopeStatus"] == "适用":
                status = "部分覆盖"
        elif normalize(t) and normalize(t) in normalize(body):
            reason = "在该段找到相同的动作表述。需再核对对象、条件、时限及例外。"
            action = "核对上下文和制度版本，确认要求是否完整落实，抽取相应业务记录验证。"
        else:
            reason += "文字相近无法证明完整覆盖，请核实“" + exact + "”的对象、条件及实际操作。"
            action = (
                req["reading"]["inspection"]
                + " 未覆盖的部分可参考以下建议补写。"
                + req["reading"]["operation"]
            )
    return match(req, status, p["key"], extra + reason, extra + action[:1120], choices, "本地初筛")


def decorate(case):
    from .extract import requirements

    by = {r["id"]: r for r in requirements(case)}
    for m in case["matches"]:
        req = by[m["id"]]
        if m["status"] in ("已覆盖", "不适用"):
            route = "无待补项"
        elif m["method"] == "AI 校验未通过" and not m["reviewed"]:
            route = "重新核验"
        elif m["status"] in ("冲突", "部分覆盖"):
            route = "修改建议"
        elif m["status"] == "待补证" or (
            not m["evidence"] and req.get("roleRelation") in ("直接主体", "相关主体")
        ):
            route = "待补清单"
        else:
            route = "人工核对"
        m["route"] = route
        if route == "待补清单" and not m.get("action"):
            m["action"] = baseline(req)
    return case
