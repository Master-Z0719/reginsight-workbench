"""对首轮速读的各字段单独核验。不能从缺失字段推断适用边界。"""
from __future__ import annotations

import re

from .util import UserError, clean, compact

# 长度与 Service.new / assign_project 的输入一致。详情单独保留，不把截断文本交给后续模型。
_FIELDS = {
    "role": ("适用主体", 100),
    "topic": ("业务主题", 100),
    "scope": ("业务范围", 240),
    "summary": ("概览", 600),
    "department": ("建议牵头部门", 100),
    "title": ("文件标题", 160),
    "issuer": ("发文机关", 130),
    "number": ("文号", 120),
    "edition": ("版本", 100),
}
_PLACEHOLDERS = {"-", "—", "无", "未知", "未明确", "未提及", "不详", "待核实", "未说明", "待确认",
                 "主体待核实", "null", "none", "n/a", "未识别", "不确定", "暂无", "无信息"}


def optional(value, size=120):
    if not isinstance(value, str) or value.strip().casefold() in _PLACEHOLDERS:
        return ""
    try:
        return clean(value, "解读", size, True)
    except UserError:
        return ""


def _defined_name(value, parts):
    """仅当长回答逐字对应同一条定义时才可用其原文统称，不按关键词缩窄机构范围。"""
    target = compact(value).strip("。")
    names = set()
    for part in parts:
        text = compact(part["text"])
        for match in re.finditer(
            r"本(?:公告|办法|规定|细则|通知|指引|规则|条例|意见)所称[“「]?([^，。；：、,]{2,45}?)[”」]?[，,]?(?:是指|指)([^。]+)", text
        ):
            if target in (match[2], match[0], text.strip("。")):
                names.add(match[1])
    return names.pop() if len(names) == 1 else ""


def profile_fields(doc, parts, answer):
    # 不盲目展开任意嵌套数据，仅读取明确的概览键。原发文元数据另由调用方对原文核实。
    nested = answer.get("profile")
    if isinstance(nested, dict):
        answer = {**nested, **answer}
    meta, warnings, usable = {}, [], False
    for key, (label, limit) in _FIELDS.items():
        raw = answer.get(key, answer.get(label))
        if isinstance(raw, list) and key in ("role", "topic", "scope", "summary", "department"):
            # 只合并内容完整的纯文本列表。不可无声丢掉其中一类主体或一项排除条件。
            values = [optional(v, 1800) for v in raw] if len(raw) <= 40 else []
            raw = ("\n" if key == "summary" else "、").join(dict.fromkeys(values)) if values and all(values) else None
        text = optional(raw, 1800)
        meta[key] = text if len(text) <= limit else ""
        if key not in ("role", "scope", "topic", "summary"):
            continue
        if text and (meta[key] or key != 'topic'):
            usable = True
        if meta[key]:
            continue
        issue = (f"超过 {limit} 字" if isinstance(raw, str) and len(raw.strip()) > limit
                 else "未提供有效文本")
        if text and key in ("role", "scope"):
            meta[key + "Full"] = text
        if key == "role":
            alias = _defined_name(text, parts) if text else ""
            meta["role"] = alias or "主体待核实"
            if alias:
                warnings.append(f"适用主体{issue}，已使用原文定义的统称，请核对具体范围。")
            else:
                warnings.append(f"适用主体{issue}，将按各段原文识别责任方，请核对适用范围。")
        elif key == "topic":
            meta[key] = optional(doc.get("topic"), limit)
            if meta[key]:
                warnings.append(f"业务主题{issue}，沿用文件登记的主题。")
            else:
                warnings.append(f"业务主题{issue}，请结合原文核实。")
        elif key == "scope":
            warnings.append(f"业务范围{issue}，请核对原文中的适用条件与例外。")
        elif key == "summary":
            if text:
                meta[key] = text  # 仅供阅读，保留完整语义，尤其是末尾的例外。
            else:
                warnings.append(f"概览{issue}，请查看条款目录。")
    meta["warnings"] = warnings
    return meta, answer, usable

