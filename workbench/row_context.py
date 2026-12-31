"""Attach grounded context to a detached control without changing its source citations."""
from __future__ import annotations

import re
from . import bounds
from .util import compact

_SENTENCE = re.compile(r"[^。！？\n]+[。！？]?")
_BODY = re.compile(r"^第[零〇一二两三四五六七八九十百千\d]+[条项款]")
# Grammatical links, not business-specific topic names.
_LEAD = re.compile(r"^(?:但|且)?(?:上述|前述|该项|该次|此项|其(?:中)?|每次)?")
_CONTINUE = re.compile(r"^(?:期限|时限|次数|时长)?(?:合计|总计|累计)?(?:仅限|最长|最多|最迟|至少|最少|不得超过|不得少于|不超过|不少于|不得多于|不低于|不短于|限于|为期|为|限)?(?:为|达)?[0-9零〇一二两三四五六七八九十百千]")
_GENERIC = re.compile(r"本行|银行|公司|机构|规定|要求|期限|时限|日期|时间|进行|应当|必须|不得|可以|文件|本条|申请人|当事人|工作人员|相关|本办法|处理|完成|办理|工作日|自然日|营业日|当月|本月|客户")
_SWITCH = re.compile(r"^(?:另(?:一|有|对|行)|其他|不同|此外|作为例外|与此无关|其余|第二|第[三四五六七八九十])")


def _continuation(anchor, sentence):
    """An adjacent sentence may qualify a step. It cannot lend all numbers from the article."""
    sentence = _LEAD.sub("",sentence)
    if _SWITCH.search(sentence) or not bounds.scan(sentence):
        return False
    if _CONTINUE.search(sentence) and not re.match(r"^[0-9零〇一二两三四五六七八九十百千]",sentence):
        return True
    head = _GENERIC.sub(" ", sentence[:14]).strip()
    # Match the grammatical subject at the beginning of the adjacent sentence.
    match = re.match(r"[\u4e00-\u9fffA-Za-z]{2,}", head)
    if not match:
        return False
    phrase = re.split(r"仅|最多|不得|不超|应|须|至多|最长|最迟|每次|不得少于|限于|[一二两三四五六七八九十百]", match[0])[0]
    return len(phrase) >= 2 and phrase in anchor


def related_controls(row, batch):
    """Read-only, independently confirmed controls for the same article and policy."""
    parents={v.get("sid") for v in row.get("sourceRefs",()) if not v.get("appendix")} - {None,""}
    policies={v.get("policy") for v in row.get("evidence",())} - {None,""}
    result=[]
    if not parents or not policies:
        return result
    for other in batch.get("rows",()):
        if (other.get("id")==row.get("id") or other.get("unavailable") or
                (other.get("textStatus") or other.get("status"))!="满足" or
                not parents.intersection(v.get("sid") for v in other.get("sourceRefs",()))):
            continue
        proof=list(dict.fromkeys(e["quote"] for e in other.get("evidence",())
                                if e.get("policy") in policies and e.get("quote") and len(e["quote"])<=650))
        sources=[q for q in other.get("quotes",()) if q and len(q)<=400]
        if proof and sources:
            result.append(dict(required=sources[:2],present=proof[:2]))
        if len(result)>=5:
            break
    return result


def enrich(row, batch):
    """Use only this row's verified paragraphs. No other rows, case labels or findings are copied."""
    index = batch.get("sourceIndex") or {}
    if related:=related_controls(row,batch):
        row=dict(row,coveredControls=related)
    anchors = [compact(q).strip("。；") for q in [*row.get("quotes", ()), row.get("basisQuote","")]]
    anchors = [a for a in anchors if len(a) >= 4]
    if not anchors or not index:
        return row
    context, qualifiers = [], []
    budget = 1800
    for ref in row.get("sourceRefs", ()):
        source = index.get(ref.get("sid"))
        if not isinstance(source, str) or not source:
            continue
        sentences = [s.strip() for s in _SENTENCE.findall(source) if s.strip()]
        for i, line in enumerate(sentences):
            target = compact(line)
            if not any(a in target or (len(target) >= 6 and target in a) for a in anchors):
                continue
            # Keep a parent sentence on either side to identify the object and trigger.
            for j in (i, i-1, i+1):
                if j < 0 or j >= len(sentences):
                    continue
                text = sentences[j]
                if text in context or len(text) > budget:
                    continue
                context.append(text)
                budget -= len(text)
            if i+1 < len(sentences):
                extra = sentences[i+1]
                if extra in context:
                    # Stop at the first change of subject, even inside the same sentence.
                    end = 0
                    for phrase in re.finditer(r"[^，,；;。]+|[；;。]",extra):
                        if not _continuation(_BODY.sub("",target),compact(phrase[0])):
                            break
                        end = phrase.end()
                    if end:
                        qualifiers.append(extra[:end])
    if not context:
        return row
    return dict(row, sourceContext=context, linkedLimits=list(dict.fromkeys(qualifiers)))
