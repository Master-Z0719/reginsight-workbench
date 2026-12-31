"""仅解析上传的字节，不执行文档内容，不访问文件内的外部链接。"""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from .util import UserError, check, clean, day, now, uid

MAX_FILE = 8 * 1024 * 1024
MAX_TEXT = 120000
KINDS = ["现行", "草案", "已失效", "待核实"]
EXTS = {".txt", ".md", ".pdf", ".docx"}


def decode_text(data):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        choices = ["utf-16"]
    else:
        choices = ["utf-8-sig", "gb18030"]
    for enc in choices:
        try:
            t = data.decode(enc)
            check("\x00" not in t, "无法识别纯文本，请转成 UTF-8 编码。")
            return t
        except UnicodeError:
            pass
    raise UserError("文本编码无法识别。请另存为 UTF-8 或直接粘贴。")


def docx_text(data):
    tag = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    warnings = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        check(
            len(names) < 1500 and names.count("word/document.xml") == 1,
            "Word 文件缺少唯一正文或内容过多。",
        )
        check(
            sum(f.file_size for f in z.infolist()) <= 60 * 1024 * 1024,
            "Word 文件展开后过大，请按章节上传。",
        )
        check(
            z.getinfo("word/document.xml").file_size <= 10 * 1024 * 1024, "Word 正文过大，请按章节上传。"
        )
        xml = z.read("word/document.xml")
        check(not re.search(rb"<!\s*(?:DOCTYPE|ENTITY)", xml, re.I), "该文件包含不支持的 XML 声明。")
        root = ET.fromstring(xml)
        body = root.find(tag + "body")
        check(body is not None, "没有找到 Word 正文。")
        if any(root.find(".//" + tag + k) is not None for k in ("del", "ins", "moveFrom", "moveTo")):
            raise UserError("文档包含未接受的修订。请在副本中确认修订，或粘贴要分析的正文。")
        if root.find(".//" + tag + "drawing") is not None or root.find(".//" + tag + "pict") is not None:
            warnings.append("含图片或图形，图中文字未识别。")
        if root.find(".//" + tag + "numPr") is not None:
            warnings.append("自动列表编号可能未展开，请核对条号。")
        if root.find(".//" + tag + "tbl") is not None:
            warnings.append("表格按段落顺序读取，请核对行列关系。")
        if any(n in names for n in ("word/footnotes.xml", "word/endnotes.xml")):
            warnings.append("脚注和尾注未纳入正文。")
        lines = []

        def walk(e):
            if e.tag == tag + "p":
                pieces = []
                for n in e.iter():
                    if n.tag == tag + "t" and n.text:
                        pieces.append(n.text)
                    if n.tag in (tag + "tab", tag + "br", tag + "cr"):
                        pieces.append(" ")
                if "".join(pieces).strip():
                    lines.append("".join(pieces))
            else:
                for child in e:
                    walk(child)

        walk(body)
        return ["\n".join(lines)], warnings


def pdf_text(data):
    try:
        from pypdf import PdfReader
    except ImportError:
        raise UserError("此 Python 环境未安装 pypdf，可改用 DOCX 或粘贴文本。") from None
    pdf = PdfReader(io.BytesIO(data), strict=False)
    check(not pdf.is_encrypted, "请先提供未加密的 PDF，或直接粘贴可复制文字。")
    check(1 <= len(pdf.pages) <= 150, "PDF 只支持 1 至 150 页，请分批上传。")
    pages = []
    n = 0
    for page in pdf.pages:
        t = page.extract_text() or ""
        n += len(t)
        check(n <= MAX_TEXT, "已超过 12 万字，请按章节上传。")
        pages.append(t)
    empty = [str(i + 1) for i, p in enumerate(pages) if not p.strip()]
    check(len(empty) < len(pages), "PDF 中未读到文字。扫描件需先做文字识别，或直接粘贴正文。")
    warnings = ["仅提取文字层，图表、双栏排版及跨页句子请对照原件。"]
    if empty:
        warnings.append("以下页面没有读到文字，请核对第 " + "、".join(empty) + " 页。")
    return pages, warnings


def segment(pages, is_pdf=False):
    """保留页码和段号，避免长段在送入模型时被静默截断。"""
    result = []
    for n, page_text in enumerate(pages, 1):
        src = page_text.replace("\r\n", "\n").replace("\r", "\n").replace("\u3000", " ")
        src = re.sub(r"(?<=[。；])\s*(?=第[一二三四五六七八九十百零〇0-9]+条)", "\n", src)
        lines = [t.strip() for t in src.splitlines() if t.strip()]
        if is_pdf:
            joined = []
            for t in lines:
                if (
                    joined
                    and not re.search(r"[。；：！？!?]$", joined[-1])
                    and not re.match(r"^(第.{1,7}[条章节]|[（(]|[一二三四五六七八九十]+、)", t)
                ):
                    joined[-1] += t
                else:
                    joined.append(t)
            lines = joined
        for i, line in enumerate(lines, 1):
            label = (f"第{n}页 · " if is_pdf else "") + f"第{i}段"
            no = re.match(
                r"^(第[一二三四五六七八九十百零〇0-9]+条(?:之[一二三四五六七八九十]+)?|[一二三四五六七八九十]+、)",
                line,
            )
            if no:
                label += " · " + no[1]
            j = 0
            while line:
                pos = len(line)
                if pos > 560:
                    at = max(line.rfind(k, 100, 560) for k in "。；，！？")
                    pos = at + 1 if at >= 100 else 560
                j += 1
                part = line[:pos].strip()
                if part:
                    result.append(
                        {
                            "key": f"P{len(result) + 1:04}",
                            "loc": label + (f" / {j}" if j > 1 or len(line) > pos else ""),
                            "text": part,
                        }
                    )
                line = line[pos:].lstrip()
    check(0 < len(result) <= 3000, "没有有效段落，或超过 3,000 段。请核对正文或拆成多份。")
    return result


def parse(payload):
    file = payload.get("file")
    if file:
        name = clean(payload.get("filename"), "文件名", 220)
        check(not re.search(r'[\\/:*?"<>|\r\n]', name), "文件名包含异常符号。")
        ext = Path(name).suffix.lower()
        check(ext in EXTS, "支持 DOCX、文字版 PDF、TXT 和 Markdown。")
        try:
            data = base64.b64decode(file, validate=True)
        except (binascii.Error, ValueError, TypeError):
            raise UserError("文件读取出错，请重新选择。") from None
        check(0 < len(data) <= MAX_FILE, "单份文件最大 8 MB，且不能为空。")
    else:
        data = clean(payload.get("text"), "资料正文", MAX_TEXT).encode("utf8")
        ext = ".txt"
        name = "粘贴正文.txt"
    try:
        if ext == ".docx":
            pages, warnings = docx_text(data)
        elif ext == ".pdf":
            check(b"%PDF-" in data[:1024], "文件内容与 PDF 格式不符。")
            pages, warnings = pdf_text(data)
        else:
            pages, warnings = [decode_text(data)], []
    except UserError:
        raise
    except Exception:
        raise UserError("无法读取这份文件。请核对格式、密码或粘贴清晰的正文。") from None
    text = clean("\n".join(pages), "可读取的正文", MAX_TEXT)
    sections = segment(pages, ext == ".pdf")
    return dict(
        filename=name,
        kind=ext.lstrip(".").upper() if file else "文本",
        text=text,
        segments=sections,
        count=len(sections),
        length=len(text),
        warnings=warnings,
        digest=hashlib.sha256(data).hexdigest(),
    ), data


def policy_version(doc, fallback="导入版本"):
    """没有明示版本时，用内部标识区分原件，不将标识作为制度版本对外展示。"""
    value = doc.get("version", "")
    return fallback if re.fullmatch(r"导入-[0-9a-f]{8,}", value, re.I) else value


def make_document(payload, *, optional_policy=False):
    doc, data = parse(payload)
    check(doc["digest"] == payload.get("digest"), "文件内容已改变，请重新预览。")
    status = payload.get("status") or ("待核实" if optional_policy else "")
    check(status in KINDS, "请选择资料状态。")
    effective = day(payload.get("effective"), True)
    end = day(payload.get("until"), True)
    check(not effective or not end or end > effective, "失效日需晚于生效日。")
    title = clean(payload.get("title", ""), "资料名称", 160, optional_policy)
    version = clean(payload.get("version", ""), "版本", 50, optional_policy)
    doc.update(
        id=uid("D"),
        title=title or "未命名制度 · " + doc["digest"][:8],
        version=version or "导入-" + doc["digest"][:12],
        status=status,
        created=now(),
        effective=effective,
        until=end,
        sample=False,
    )
    return doc, data


def doc_summary(doc):
    return {
        k: v
        for k, v in doc.items()
        if k
        not in ("digest", "text", "segments", "facts", "references", "readout", "checkpoint", "edits", "themeAnalysis", "themeDraft")
    }


def eligibility(d, asof):
    if d["status"] != "现行":
        return d["status"]
    if d["effective"] and d["effective"] > asof:
        return "尚未生效"
    if d["until"] and d["until"] <= asof:
        return "评估日已失效"
    return "现行"
