"""Optional on-device OCR. Only reviewed text may enter the evidence store."""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import subprocess
import threading
from pathlib import Path

from .documents import MAX_FILE, MAX_TEXT
from .util import UserError, check, clean

_GATE = threading.BoundedSemaphore(2)
_SCRIPT = Path(__file__).resolve().with_name("ocr.ps1")
_ERRORS = {
    "language": "Windows 没有可用的文字识别语言。可以粘贴已转写的文字。",
    "size": "截图分辨率过高，请将图片分成较小的截图后再试。",
    "decode": "无法读取截图，请重新保存成 PNG 或 JPG 再试。",
    "bitmap": "该图片无法解码，请使用普通 PNG 或 JPG 截图。",
    "recognition": "未能识别截图，请使用清晰、正向的图片或手动粘贴文字。",
}
_UNAVAILABLE = "本机暂时无法使用 Windows 文字识别。可以改为粘贴文字。"


def _decode(data):
    exe = Path(os.environ.get("SystemRoot",r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    check(exe.is_file() and _SCRIPT.is_file(), _UNAVAILABLE)
    check(_GATE.acquire(blocking=False), "本机正在识别其他截图，请稍后再试。", 409)
    try:
        proc = subprocess.run([str(exe), "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(_SCRIPT)],
                              input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=28,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0), check=False)
        result = json.loads(proc.stdout.decode("utf-8-sig"))
        check(isinstance(result,dict), _UNAVAILABLE)
        check(not proc.returncode and "error" not in result, _ERRORS.get(result.get("error"),_UNAVAILABLE))
        return result
    except subprocess.TimeoutExpired:
        raise UserError("识别超时，请裁小截图后再试。") from None
    except (OSError, ValueError, UnicodeError):
        raise UserError(_UNAVAILABLE) from None
    finally:
        _GATE.release()


def _ordered_text(lines):
    spans = sorted((s for s in lines if isinstance(s,dict) and s.get("text","").strip()),
                   key=lambda a:(a["mid"], a["x"]))
    groups = []
    for span in spans:
        if not groups or span["mid"]-groups[-1][0]["mid"] > .55*max(groups[-1][0]["height"],span["height"]):
            groups.append([])
        groups[-1].append(span)
    text = "\n".join("　".join(s["text"].strip() for s in sorted(g,key=lambda a:a["x"])) for g in groups)
    text = re.sub(r"(?<=[\u3400-\u9fff（《“]) +(?=[\u3400-\u9fff])", "", text)
    return re.sub(r" +([。；，、？！：）》”])", r"\1", text)


def recognize(payload):
    src = payload.get("file")
    check(isinstance(src,str) and 0 < len(src) <= 4*((MAX_FILE+2)//3), "请提供小于 8 MB 的截图。")
    try:
        data = base64.b64decode(src,validate=True)
    except (ValueError,binascii.Error):
        raise UserError("无法读取图片，请重新选择。") from None
    check(len(data) <= MAX_FILE, "单张截图不能超过 8 MB。")
    check(data.startswith((b"\x89PNG\r\n\x1a\n",b"\xff\xd8\xff")), "仅支持 PNG、JPG 和 JPEG 截图。")
    result = _decode(data)
    language = result.get("language","")
    # Windows separates CJK glyphs with spaces. Preserve word and number boundaries elsewhere.
    text = _ordered_text(result.get("lines",()))
    check(text, "没识别到文字。请换一张清晰的截图，或直接粘贴文字。")
    return dict(text=clean(text,"识别文字",MAX_TEXT), language=language)
