"""AI 主题字段校验、原文定位与报告展示。"""
from __future__ import annotations

import re
from .util import compact

FIELDS = (
    "kind", "owner", "action", "content", "deadline",
    "direct", "indirect", "scenarios", "exemption",
    "control", "redFlags", "method",
)


def preceding_standards(case):
    """仅补充明确回指、在同一条内紧邻的前款标准。保留原段标识供报告定位。"""
    result = {}
    parts = case["reg"]["parts"]
    for prev, part in zip(parts, parts[1:]):
        label = part.get("path", "").removesuffix(" 分段").strip()
        if not re.search(r"第[零〇一二三四五六七八九十百千万0-9]+条$", label):
            continue
        if label != prev.get("path", "").removesuffix(" 分段").strip():
            continue
        text = prev["text"].strip()
        if ("前款标准" in part["text"] and 0 < len(text) <= 800
                and re.search(r"达到|超过|不少于|低于", text)):
            result[part["sid"]] = {"sid": prev["sid"], "label": label, "text": text}
    return result


def complete(detail):
    if not isinstance(detail, dict):
        return False
    if not all(isinstance(detail.get(k), str) and detail[k].strip() for k in FIELDS):
        return False
    steps = detail.get("steps")
    return (
        isinstance(steps, list) and 2 <= len(steps) <= 5
        and all(isinstance(v, str) and v.strip() for v in steps)
        and len({compact(v).rstrip("。") for v in steps}) == len(steps)
    )


def enrich(data, case):
    """只给已有 AI 主题附上同条前款引用。旧版摘要保持原样。"""
    groups = []
    standards = preceding_standards(case)
    context = {t["id"]: standards[g["sid"]] for g in case["coverage"] if g["sid"] in standards
               for t in g["items"] if "前款标准" in t.get("quote", "")}
    for group in data["groups"]:
        row = dict(group)
        cited = {context[k]["sid"]: context[k] for k in group["ids"] if k in context}
        if cited:
            row["standards"] = list(cited.values())
        groups.append(row)
    return {**data, "groups": groups}


def blocks(group, refs):
    intent = ("监管意图", [("业务背景", group.get("background")), ("监管目标", group["intent"]),
                          ("风险关切", group["risk"]), ("预期效果", group.get("outcome"))])
    d = group.get("detail")
    if not d:
        # 历史 AI 只返回各维的整段解读，避免从逐项结果推断责任人、时限及例外。
        return [
            intent,
            ("监管要求", [("原文条号", refs), ("内容", group["requirement"])]),
            ("适用对象", [("适用范围", group["subject"])]),
            ("操作要求 · 落实建议", [("操作建议", group["operation"])]),
            ("检查重点 · 供复核", [("检查建议", group["inspection"])]),
        ]
    return [
        intent,
        ("监管要求", [("原文条号", refs), ("类型", d["kind"]), ("主体", d["owner"]),
                      ("动作", d["action"]), ("内容", d["content"]), ("时限", d["deadline"])]),
        ("适用对象", [("直接适用机构", d["direct"]), ("间接适用机构", d["indirect"]),
                      ("重点场景", d["scenarios"]), ("豁免对象", d["exemption"])]),
        ("操作要求 · 落实建议", [(f"步骤 {n}", v) for n, v in enumerate(d["steps"], 1)]),
        ("检查重点 · 供复核", [("控制点", d["control"]), ("潜在违规表现", d["redFlags"]),
                            ("检查方法", d["method"])]),
    ]

