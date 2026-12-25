from __future__ import annotations

import json
import re
import secrets
from datetime import date, datetime


class UserError(Exception):
    def __init__(self, message, status=400):
        self.message = message
        self.status = status
        super().__init__(message)


def check(ok, msg, status=400):
    if not ok:
        raise UserError(msg, status)


def clean(value, label, maximum=120, optional=False):
    check(isinstance(value, str), f"请填写{label}。")
    text = value.strip()
    check(
        not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", text), f"{label}含无法处理的字符。"
    )
    check(text or optional, f"请填写{label}。")
    check(len(text) <= maximum, f"{label}请控制在 {maximum} 字以内。")
    return text


def day(value, optional=False):
    if optional and not value:
        return ""
    try:
        return date.fromisoformat(value).isoformat()
    except (ValueError, TypeError):
        raise UserError("请提供有效日期。") from None


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def uid(prefix=""):
    return prefix + secrets.token_hex(10)


def dumps(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def compact(s):
    return re.sub(r"\s+", "", s or "")


def source_quote(text, quote):
    """只允许空格和换行的差别。保存时还原来源中的原句。"""
    if not isinstance(quote, str) or not compact(quote):
        return ""
    if quote in text:
        return quote
    seek = compact(quote)
    chars = [i for i, c in enumerate(text) if not c.isspace()]
    at = "".join(text[i] for i in chars).find(seek)
    return "" if at < 0 else text[chars[at] : chars[at + len(seek) - 1] + 1]
