"""内规候选检索、示例答案与逐项人工复核。弱匹配不自动给出合规结论。"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

from .documents import doc_summary, eligibility
from .extract import requirements
from .guidance import decorate, initial
from .util import check, clean, compact, day, now

STATES = ("已覆盖", "部分覆盖", "冲突", "待补证", "待复核", "不适用")
PHASES = ("待分派", "整改中", "待验收", "已关闭", "无需整改")


def evidence(docs, asof):
    result = {}
    for d in docs:
        for p in d["segments"]:
            key = d["id"] + "/" + p["key"]
            result[key] = dict(
                key=key,
                title=d["title"],
                version=d["version"],
                doc=d["id"],
                loc=p["loc"],
                text=p["text"],
                eligible=eligibility(d, asof),
                sample=d["sample"],
            )
    return result


def tokenize(text):
    tokens = set()
    for seg in re.findall(r"[一-鿿]{2,}|[a-zA-Z0-9]{2,}", text.lower()):
        for n in (2, 3):
            tokens.update(seg[i : i + n] for i in range(len(seg) + 1 - n))
    return tokens - {
        "应当",
        "符合",
        "根据",
        "业务",
        "规定",
        "制度",
        "相关",
        "机构",
        "管理",
        "银行",
        "本行",
        "可以",
        "情况",
        "进行",
        "要求",
        "人员",
        "按照",
        "有关",
        "客户",
        "投资",
        "包括",
        "境外",
        "市场",
        "贷款",
        "办法",
        "不得",
    }


class Index:
    def __init__(self, ev):
        self.ev = ev
        self.by_token = defaultdict(list)
        self.length = {}
        for key, p in ev.items():
            tokens = tokenize(p["text"])
            self.length[key] = len(tokens)
            for t in tokens:
                self.by_token[t].append(key)

    def query(self, r):
        direct = tokenize(r["task"])
        # 条件可能只出现在款首。例如“仅在提供托管时”不能从分项独立推知。
        conditions = tokenize(r.get("condition", "")) if r.get("scopeStatus") == "待确认" else set()
        words = direct | tokenize(r["quote"]) | conditions
        scores = Counter()
        count = Counter()
        for term in sorted(words):
            matches = self.by_token.get(term, [])
            weight = (1 + math.log((1 + len(self.ev)) / (1 + len(matches)))) * (
                2.3 if term in direct else 1
            )
            for key in matches:
                scores[key] += weight
                count[key] += 1
        ranked = []
        for key, v in scores.items():
            p = self.ev[key]
            if count[key] < 2:
                continue
            score = v / math.sqrt((self.length[key] + 10) * (len(words) + 10))
            # 对可能只共享动作的条款多保留一个候选名额，不据此决定覆盖。
            if any(
                term in direct and term in p["text"]
                for term in ("报送", "报告", "留存", "备案", "复核", "核验", "披露", "审批", "通知")
            ):
                score += 0.45
            if (
                r.get("scopeStatus") == "待确认"
                and conditions
                and re.search(
                    r"不(?:再|开展|提供|涉及|适用|办理|为)|未(?:开展|提供)|仅适用|除外", p["text"]
                )
            ):
                if len(conditions & tokenize(p["text"])) >= 3:
                    score += 0.7
            if p["eligible"] != "现行":
                score *= 0.74
            if len(compact(r["quote"])) > 6 and compact(r["quote"]) in compact(p["text"]):
                score += 4
            ranked.append((score, key))
        return [k for score, k in sorted(ranked, key=lambda x: (-x[0], x[1])) if score > 0.18][:3]


def comparison_inputs(case):
    mode = case.get("comparison", "trial")
    return [
        r
        for r in requirements(case)
        if (mode == "confirmed" and r.get("approved"))
        or (mode == "focus" and r.get("focused"))
        or mode == "trial"
    ]


def candidates(case, docs):
    ev = evidence(docs, case["day"])
    index = Index(ev)
    inputs = comparison_inputs(case)
    check(inputs, "还没有可对标的要求。请先核对条款并添加要求。")
    return inputs, ev, {r["id"]: index.query(r) for r in inputs}


def match(req, status, key, reason, action, choices, method):
    return dict(
        id=req["id"],
        status=status,
        evidence=key,
        reason=reason,
        action=action,
        choices=list(dict.fromkeys(([key] if key else []) + list(choices)))[:4],
        method=method,
        note="",
        owner="",
        due="",
        phase="无需整改" if status in ("已覆盖", "不适用") else "待分派",
        reviewed=False,
        checked_at="",
        initial=status,
        reviewer="",
    )


def local_compare(case, docs):
    inputs, ev, links = candidates(case, docs)
    return [initial(r, ev, links[r["id"]], match, tokenize) for r in inputs]


def attach(case, docs, matches, mode, model=""):
    keys = [t["id"] for t in comparison_inputs(case)]
    check(keys == [m["id"] for m in matches], "对标结果有遗漏或顺序异常，请重新检查。")
    case.update(
        internal=[dict(doc_summary(d), eligible=eligibility(d, case["day"])) for d in docs],
        matches=matches,
        cmpmode=mode,
        cmpmodel=model,
    )
    return decorate(case)


def review(case, docs, body):
    row = next((r for r in case["matches"] if r["id"] == body.get("rid")), None)
    check(row, "未找到这项结果，请重新打开分析记录。")
    status = body.get("status")
    check(status in STATES, "请选择对标结论。")
    ev = evidence(docs, case["day"])
    key = body.get("evidence", "")
    check(isinstance(key, str) and (not key or key in ev), "请选择本次分析所用的内规段落。")
    if status in ("已覆盖", "部分覆盖", "冲突"):
        check(key and ev[key]["eligible"] == "现行", "该判断需要一条评估日可用的现行内规证据。")
    reason = clean(body.get("reason"), "判断理由", 1200)
    action = clean(body.get("action", ""), "整改或跟进建议", 1200, True)
    note = clean(body.get("note", ""), "复核说明", 800, True)
    reviewer = clean(body.get("reviewer", ""), "复核人", 70, True)
    owner = clean(body.get("owner", ""), "责任部门", 90, True)
    due = day(body.get("due"), True)
    phase = body.get("phase")
    check(phase in PHASES, "请选择跟进状态。")
    reviewed = body.get("reviewed") is True
    if reviewed:
        check(status != "待复核", "请先给出明确的复核判断，或保留待复核状态。")
        check(note, "请记录本次复核说明。")
        check(reviewer, "请填写复核人或团队简称。")
        if status in ("部分覆盖", "冲突", "待补证"):
            check(action, "请填写整改或补证建议。")
    if status in ("不适用", "已覆盖"):
        phase = "无需整改"
    else:
        check(phase != "无需整改", "待处理事项不能标记为无需整改。")
    if phase == "已关闭":
        check(
            reviewed and owner and due and note and status != "待补证",
            "关闭前请落实复核、责任部门、日期和验收说明，并完成补证。",
        )
    if phase in ("整改中", "待验收"):
        check(owner and due, "进入整改或验收时，请填写责任部门和计划日期。")
    if "original" not in row:
        row["original"] = {k: row[k] for k in ("status", "reason", "action", "evidence", "method")}
    row.update(
        status=status,
        evidence=key,
        reason=reason,
        action=action,
        owner=owner,
        due=due,
        phase=phase,
        reviewed=reviewed,
        reviewer=reviewer,
        note=note,
        checked_at=now(),
    )
    return decorate(case)
