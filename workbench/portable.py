"""可离线查看和打印的解读报告。只使用相对链接，不加载脚本、字体或外部资源。"""

from __future__ import annotations

from html import escape
from urllib.parse import quote

CATALOG = "00-外规目录.html"
CSS = """
*{box-sizing:border-box}html{scroll-padding:14px;color:#192622;background:#fff}
body{margin:0 auto;padding:26px 32px 60px;max-width:1024px;font:15px/1.8 "Microsoft YaHei","PingFang SC",sans-serif;overflow-wrap:anywhere}
header{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:0 0 12px;border-bottom:2px solid #115f4b}
header b{font-size:18px;color:#115f4b;letter-spacing:-.4px}header span,small,.meta{font-size:13px;color:#5e6e67}
h1,h2,h3,h4{line-height:1.52;font-weight:600;break-after:avoid-page}h1{font-size:26px;margin:28px 0 8px}h2{font-size:19px;margin:0 0 6px}
h3{font-size:16px;margin:22px 0 12px}p{margin:6px 0 10px}a{color:#115f4b;text-decoration:underline;text-underline-offset:4px;text-decoration-color:#9cb9af;transition:background .17s ease}
a:hover{background:#e7f3ed}a:focus-visible{outline:2px solid #115f4b;outline-offset:4px}
section{border-top:1px solid #dfe7e2;padding:23px 0 17px;margin:10px 0 0;scroll-margin:12px}
section:target h2{border-left:3px solid #115f4b;padding-left:9px}
blockquote{font:17px/1.86 SimSun,"Songti SC",serif;white-space:pre-wrap;margin:12px 0 14px;border-left:3px solid #115f4b;background:#f5f8f6;padding:10px 16px}
dl{margin:0}dl div{display:grid;grid-template-columns:90px minmax(0,1fr);gap:12px;margin:7px 0;break-inside:avoid-page}
dt{color:#5b6e65}dd{margin:0;white-space:pre-wrap}article{padding:0 0 12px}article+article{border-top:1px dashed #e4e9e6}
h4{color:#115f4b;font-size:13px;margin:16px 0 4px}em{font-style:normal;color:#844811}
.meta,.main{margin:6px 0}.main{color:#173c31;font-weight:500}.issue{color:#784611;border-left:3px solid #d0a05b;padding:4px 13px;font-size:14px}
.dimension{border:1px solid #e0e8e3;border-radius:6px;padding:16px 20px;margin:14px 0}
.dimension h3{margin:0 0 12px;color:#144e3d}.dimension dl div{grid-template-columns:7em minmax(0,1fr);gap:14px}
.dimension dt{font-weight:600}.dimension dd{line-height:1.8}
@media(max-width:540px){.dimension{padding:12px}.dimension dl div{display:block;margin:12px 0}.dimension dt{font-size:13px}}
@media print{.dimension{break-inside:avoid-page;padding:10px 12px;margin:10px 0}}
.summary{padding:14px 0;margin:15px 0 12px;border-block:1px solid #e4e9e6}
.summary p:first-child{margin-top:0}.summary p:last-child{margin-bottom:0}
.jump,summary,.back{font-size:13px;line-height:1.7;color:#115f4b}summary{cursor:pointer;padding:5px 0}
.catalog.jump a{display:block;margin:5px 0;font-size:15px}
.sources{border-top:1px solid #dfe7e2;padding:14px 0;margin-top:18px}
.sources>summary{font-size:16px;font-weight:600}
.sources section h3{margin:0;font-size:15px}
.sources section:target{background:#f5f8f6}
.jump a{display:inline-block;margin:2px 16px 4px 0}section .back{float:right;padding:3px 0 5px 15px}footer{padding-top:18px;border-top:1px solid #e4e9e6}
@media(max-width:620px){body{padding:16px}h1{font-size:22px}dl div{grid-template-columns:70px 1fr;gap:8px}blockquote{font-size:16px}}
@media print{@page{size:A4;margin:17mm}body{padding:0;font-size:10.5pt}header b,h3{font-size:12pt}h1{font-size:17pt}h2{font-size:13pt}blockquote{font-size:11pt}
.back,details.jump,footer{display:none}section{margin:5px 0;padding:12px 0}a{color:inherit;text-decoration:none}
p{orphans:3;widows:3}h2+.meta{break-after:avoid-page}blockquote,article{break-inside:avoid-page}article{padding-bottom:5px}
article h3{margin-top:12px}dl div{margin:4px 0}}
@media(prefers-reduced-motion:reduce){a{transition:none}}
"""


def page(title, body, index=False):
    nav = (
        "外规中心　/　报告目录" if index else f'<a class="back" href="{quote(CATALOG)}">返回报告目录</a>'
    )
    foot = "" if index else '<footer><a href="#top">返回文首</a></footer>'
    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="referrer" content="no-referrer"><title>' + escape(title) + "</title>"
        "<style>"
        + CSS
        + '</style></head><body id="top"><header><b>RegInsight.</b><span>'
        + nav
        + "</span></header><main><h1>"
        + escape(title)
        + "</h1>"
        + body
        + "</main>"
        + foot
        + "</body></html>"
    )


def line(label, value):
    return "<div><dt>" + escape(label) + "</dt><dd>" + escape(str(value or "未注明")) + "</dd></div>"


def overview(v, audit=None):
    if not v:
        if audit and audit.get("state") == "running":
            return '<p class="main">AI 正在核对，以下仅提供收录原文。</p>'
        return '<p class="main">尚未完成解读，以下仅提供收录原文。</p>'
    if audit:
        state = {
            "running": "AI 正在核对",
            "done": "AI 自动核对完成",
            "partial": "AI 核对未完成",
            "failed": "AI 自动核对中断",
        }.get(audit.get("state"), "AI 核对进度")
        total, checked = audit.get("total", 0), audit.get("checked", 0)
        progress = [state]
        if total:
            progress.append(f"已核对疑似漏项 {checked}/{total} 项")
        elif v["missing"] and audit.get("state") == "failed":
            progress.append(f"已保存的解读仍有疑似漏项 {v['missing']} 项")
        elif audit.get("state") == "done":
            progress.append("未发现疑似漏项")
        complete_batch = audit.get("state") != "running"
        if complete_batch and total:
            progress.extend(
                f"{label} {audit.get(field, 0)} 项"
                for field, label in (
                    ("added", "补充要求"), ("covered", "已有要求涵盖"), ("excluded", "无需单列")
                )
            )
        if complete_batch and audit.get("unresolved"):
            progress.append(f"仍有疑问 {audit['unresolved']} 项")
        if complete_batch and audit.get("limitations"):
            progress.append(f"原文未明确的内容已单独说明，共 {audit['limitations']} 处")
        if complete_batch and audit.get("incompleteParts"):
            progress.append(f"{audit['incompleteParts']} 段未形成可靠结论，已保留原文")
        if complete_batch and audit.get("verified") and audit.get("state") != "done":
            progress.append(f"其他校验提示已核实 {audit['verified']} 条")
        if complete_batch and audit.get("issues"):
            progress.append(f"未解决的其他校验提示 {audit['issues']} 条")
        progress = "　·　".join(progress)
    else:
        progress = "暂无 AI 自动核对记录"
        if v["missing"]:
            progress += f"　·　疑似漏项 {v['missing']} 项"
    if v["checked"]:
        progress += f"　·　历史人工确认 {v['checked']} 段"
    if v.get("textOnly"):
        status = (f'文本对照 {v["textCompared"]} / {v["compared"]} 项　·　文本差异 {v["textGaps"]} 项'
                  f'　·　依据不足 {v["compared"] - v["textCompared"] - v.get("failed",0)} 项。现行制度覆盖待补证，不计入正式覆盖率。')
    elif not v["compared"]:
        status = "尚未对照内规，无法判断覆盖情况。"
    else:
        status = "已对照 {compared} 项　·　待补证 {proof} 项　·　结论未定 {pendingMatch} 项".format(
            **dict(v,compared=v["compared"]-v.get("failed",0))
        )
        if v["reviewed"]:
            status += f"　·　人工确认 {v['reviewed']} 项"
        if v["gaps"]:
            status += "　·　已识别差异 " + str(v["gaps"]) + " 项"
        elif not v["proof"] and not v["pendingMatch"] and v["reviewed"] == v["compared"]:
            status += "　·　已确认的对照项未发现差异"
    if v.get("failed"):
        status += f'　·　复核未完成 {v["failed"]} 项'
    return f'<p class="main">{escape(progress)}</p><p>{escape(status)}</p>'
