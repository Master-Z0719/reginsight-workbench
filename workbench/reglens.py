"""Local RegLens adapter. Dates are publication dates, amounts are integer yuan.
The consumer never treats people, branch aliases or multiple tags as extra events.
"""

from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path
import re
import sys
import json

from .reglens_sample import DB_FILE, COLUMNS, LABEL
from .util import check, compact, day, dumps, UserError

# A single broad tag such as 信贷管理 is deliberately insufficient for a link.
# A future feed need only translate its identifiers, control taxonomy and dates here.
LEXICON = {
    "贷后异常跟进": (
        (
            "异常上报",
            "上报时间",
            "跟进责任人",
            "异常跟进",
            "跟进责任",
            "预警处置",
            "异常处理",
            "贷后异常",
            "异常处置",
            "登记接收人",
            "复核意见",
            "上报接收人",
        ),
        ("贷后", "贷款", "信贷", "预警", "借款"),
    ),
    "贷后检查频次": (
        (
            "贷后检查频次",
            "检查频率",
            "检查周期",
            "按季开展",
            "每季度开展",
            "按季检查",
            "检查节奏",
            "每季检查",
            "按月开展",
            "按期开展",
            "检查间隔",
        ),
        ("贷后", "贷款", "信贷"),
    ),
    "检查记录归档": (
        (
            "按编号归档",
            "贷款编号归档",
            "检查记录归档",
            "档案索引",
            "归档索引",
            "归档检查记录",
            "贷款编号进行归档",
            "检查资料归档",
        ),
        ("贷后", "贷款", "信贷"),
    ),
    "检查表编号": (("检查表编号", "检查表的编号", "表单编号", "表单序号", "检查单编号"), ("检查", "表单")),
    "回执保存期限": (
        (
            "保存期限",
            "留存期限",
            "至少保存",
            "保存期",
            "留存期",
            "提前清理",
            "保存年限",
            "保存不足",
            "清理策略",
            "提前删除",
        ),
        ("回执", "发送记录", "重发记录"),
    ),
    "回执重发登记": (
        ("回执重发", "重发登记", "重发时间", "重发结果", "重试登记", "发送失败", "失败原因", "重发流程"),
        ("回执", "发送记录", "重发登记"),
    ),
    "贷款资金用途": (
        ("资金流向", "资金用途", "受托支付", "借款用途", "贷款用途", "资金回流", "贷款挪用", "交易背景"),
        ("信贷", "贷款", "借款", "授信", "受托支付"),
    ),
    "客户身份识别": (
        ("身份识别", "身份核验", "身份资料", "尽职调查", "身份信息更新"),
        ("客户", "反洗钱", "开户"),
    ),
    "监管数据报送": (
        ("报表勾稽", "统计口径", "数据报送", "监管报表", "统计数据", "监管报送", "报送复核"),
        ("统计", "监管", "报表"),
    ),
    "投诉处理时限": (
        ("投诉处理", "投诉办理", "投诉超期", "投诉时限", "反馈期限", "投诉答复"),
        ("投诉", "消费者权益"),
    ),
}


@dataclass(frozen=True)
class Feed:
    rows: tuple
    first: str
    last: str
    revision: str
    error: str = ""

    @property
    def summary(self):
        return dict(
            source=LABEL,
            revision=self.revision,
            start=self.first,
            end=self.last,
            cases=len({r["case_id"] for r in self.rows}),
            decisions=len(self.rows),
            error=self.error,
        )

    def export_view(self):
        return dict(rows=list(self.rows), meta=self.summary)


def _feed_records(path):
    if sys.platform == "emscripten":
        # An offline snapshot of the synthetic feed, with its original revision.
        check(path == DB_FILE, "浏览器只支持随附的演示样本。")
        snapshot = json.loads(Path(__file__).with_name("reglens.json").read_text(encoding="utf-8"))
        return snapshot["metadata"], snapshot["records"]
    import sqlite3
    try:
        conn = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
        try:
            conn.row_factory = sqlite3.Row
            (metadata,) = conn.execute("SELECT source,start,end,revision FROM feed").fetchall()
            cols = ",".join(k for k, _ in COLUMNS)
            records = conn.execute(
                f"SELECT {cols} FROM decisions ORDER BY published DESC, case_id, record_id"
            ).fetchall()
        finally:
            conn.close()
        return metadata, records
    except sqlite3.Error as exc:
        raise OSError("无法读取模拟处罚库。") from exc


def load(path=DB_FILE):
    """The shipped file is read-only. A missing or invalid feed cannot yield a zero-case trend."""
    try:
        metadata, records = _feed_records(path)
        check(records and metadata["source"] == LABEL, "仅支持随附的模拟库。")
        start, end = day(metadata["start"]), day(metadata["end"])
        rows = []
        events = {}
        seen = set()
        for rec in records:
            r = dict(rec)
            check(r["source"] == LABEL and start <= day(r["published"]) <= end, "资料来源或日期有误。")
            check(
                r["target"] in ("机构", "个人")
                and r["record_id"]
                and r["case_id"]
                and r["record_id"] not in seen,
                "记录编号有误。",
            )
            seen.add(r["record_id"])
            check(isinstance(r["topic"],str) and compact(r["topic"]) and isinstance(r["facts"],str)
                  and compact(r["facts"]), "缺少监管主题或处罚事实。")
            check(
                r["fine_yuan"] is None or (type(r["fine_yuan"]) is int and r["fine_yuan"] >= 0),
                "金额必须为元。",
            )
            key = (r["published"], r["topic"], r["company"], r["facts"])
            check(events.setdefault(r["case_id"], key) == key, "同一案件的主体、发布日期或事实不一致。")
            for k in ("individuals", "risks", "causes", "sanctions"):
                r[k] = [w.strip() for w in r[k].split("｜") if w.strip()]
            rows.append(r)
        stamp = sha256(dumps([start, end, rows]).encode()).hexdigest()[:12]
        return Feed(tuple(rows), start, end, metadata["revision"] + "-" + stamp)
    except (OSError, UserError, ValueError, TypeError, KeyError, AttributeError):
        return Feed((), "", "", "unavailable", "模拟处罚库不可用，未使用处罚趋势。请核对模拟资料库目录。")


def range_for(asof, window):
    end = date.fromisoformat(day(asof))
    check(window in (30, 90, 180), "请选择 30、90 或 180 天。")
    try:
        start = end - timedelta(days=window - 1)
        before = start - timedelta(days=window)
    except OverflowError as exc:
        raise UserError("评估日超出统计范围。") from exc
    return dict(
        start=start.isoformat(),
        end=end.isoformat(),
        previousStart=before.isoformat(),
        previousEnd=(start - timedelta(days=1)).isoformat(),
        days=window,
    )


def _matches(where, keywords):
    return [s for s in keywords if s in where]


def deficiency(gap):
    """Drop explicitly covered clauses when the gap contrasts an existing and a missing action."""
    parts = re.split(r"[，。；]|但是|但|不过|然而", compact(gap))
    missing = re.compile(r"未|无|不|缺|少于|漏|不足|仅有|仅为|只有|低于|相悖|不符|不一致")
    positive = re.compile(
        r"已经|已有|已要求|已明确|已规定|已登记|已覆盖|已满足|已落实|已保留|已做到|可以追溯|符合要求"
    )
    return "，".join(x for x in parts if x and (missing.search(x) or not positive.search(x)))


def gap_excerpt(gap, quote):
    """Compare only after the caller located a continuous quote in the raw gap.

    A sentence separator cannot invalidate two consecutive deficiencies. Conversely,
    an excerpt describing only the already-satisfied part is never enough.
    """
    needle = deficiency(quote).strip("，。；,;")
    return bool(needle and needle in deficiency(gap))


# A topic can contain several controls. A clear mismatch cannot be rescued by a shared tag.
FACETS = {
    "贷后异常跟进": (
        (("上报时间", "上报接收人", "上报留痕", "接收人", "上报记录"), ("上报留痕", "接收人")),
        (("复核意见", "复核结论", "复核结果", "结案复核"), ("复核",)),
        (
            ("跟进责任人", "跟进责任", "跟踪责任人", "责任到人", "无人跟进", "逐笔跟进", "跟踪处理"),
            ("跟进责任人", "逐笔跟进"),
        ),
        (("处理期限", "处理时限", "处置期限", "跟进期限", "处置超期"), ("处置超期", "处理时限")),
    ),
    "贷款资金用途": (
        (("资金回流", "交易背景", "受托支付"), ("资金回流", "受托支付")),
        (("资金用途", "借款用途", "贷款用途", "贷款挪用"), ("资金用途", "借款用途")),
    ),
    "回执重发登记": (
        (("原委托编号", "关联编号"), ("原委托编号",)),
        (("重发结果", "发送结果", "重发状态"), ("重发结果",)),
    ),
    "客户身份识别": (
        (("身份信息更新", "更新身份", "身份资料过期", "资料更新"), ("更新",)),
        (("核验结果", "身份核验记录"), ("核验结果",)),
    ),
    "监管数据报送": (
        (("统计口径", "口径变更"), ("统计口径",)),
        (("报表勾稽", "报送复核"), ("报表勾稽", "报送复核")),
    ),
}


_OPERATIONS = (
    r"告知|通知(?!书编号)|知会|通告|送达(?:通知|告知书)|告送|提醒|告诫",
    r"回访|回电|回拨|追访",
    r"复核|复查|勾稽|复验|复检|二次审核|交叉核对|独立核对",
    r"审批|批准|核准|核批|签批|审签",
    r"答复(?!期限|时限|截止|日期)|回复(?!期限|时限|截止|日期)|回应",
    r"归档|保存期限|留存期限|保管期限|提前清理|提前删除|销毁",
    r"重发|重送|重新发送|再次发送|补发",
    r"抽检|抽查|抽样|抽取样本",
    r"巡检|巡查|巡逻",
    r"培训|考核|训练",
    r"交接|移交|交割",
    r"跟进|跟踪|追踪办理|督办",
    r"登记|录入|填报|填列|填写",
)
_ACTIONS = tuple(re.compile(x) for x in _OPERATIONS)
_FAILED = re.compile(r"未(?!来)|缺[失少]|没有|不予|遗漏|免于|免予|不再|无需|超期|晚于|迟于|逾期|过后|不足|不全|届满后|之后才|日才")


def actions(text):
    """Look for specific failed operations, not a domain tag, a covered step or a deadline's name."""
    parts = [p for p in re.split(r"[，,；;。]", deficiency(text)) if p]
    specific, all_terms = set(), set()
    for part in parts:
        # A decision can trigger the next action without being the failed action.
        part = re.sub(r"(?:获批|批准|审批|签批|复核|答复|回复)(?:后|通过后|之日|时|期限|时限|日期|截止日)", "", part)
        found = {i for i,regex in enumerate(_ACTIONS) if regex.search(part)}
        all_terms.update(found)
        if _FAILED.search(part):
            specific.update(found)
    return specific or all_terms


def action_mismatch(gap, fact):
    required = actions(gap)
    if len(required) != 1:
        return False  # Ambiguous or compound claims still need semantic review.
    known = actions(fact)
    return bool(known and not required & known)


def affinity(gap, pattern):
    text = deficiency(gap)
    facets = FACETS.get(pattern["topic"], ())
    hit = [(word, failures) for focus, failures in facets for word in focus if word in text]
    if not hit:
        if action_mismatch(text,pattern["fact"]):
            return []
        return None  # More general gaps can still be considered by the model.
    return [word for word, failures in hit if _matches(pattern["fact"], failures)]


def scope(row, regulation):
    # Only the actual missing control decides relevance. Context can establish a product,
    # but can't promote controls explicitly covered elsewhere in the same regulation.
    gap = deficiency(row.get("gap"))
    label = compact(row.get("title")) + " " + compact(row.get("domain"))
    broad = " ".join(
        [gap, label, compact(row.get("requirement")), compact(row.get("current")), compact(regulation),
         *map(compact,row.get("sourceContext",()))]
    )
    matches = {}
    for term, (keywords, product) in LEXICON.items():
        if not _matches(broad, product):
            continue
        direct = _matches(gap, keywords) + [w for focus, _ in FACETS.get(term, ()) for w in focus if w in gap]
        context = _matches(label, keywords)
        if direct or context:
            matches[term] = dict(
                topic=term, terms=list(dict.fromkeys(direct or context)), strength=2 if direct else 1
            )
    if any(v["strength"] == 2 for v in matches.values()):
        matches = {k: v for k, v in matches.items() if v["strength"] == 2}
    return matches


def _relevant_text(gap, topic, fact):
    """Retrieve possible matches outside the built-in taxonomy. This never assigns a grade or a link."""
    def terms(text):
        phrases = re.split(r"[^\u4e00-\u9fffA-Za-z]+|未按规定|存在|要求|管理不当|管理不到位|未能|未对|没有|相关|缺少|缺失|不足|本行|公司|银行|未明确|规定|管理|业务|应当|进行|及时|未按|没有",
                           compact(text).lower())
        return {p[i:i+n] for p in phrases for n in (2,3,4) for i in range(len(p)-n+1)}
    x = terms(deficiency(gap))
    overlap = x & terms(fact)
    return bool(any(len(t) >= 4 for t in overlap) or (len(overlap) >= 2 and x & terms(topic)))


def candidates(feed, row, regulation, span, *, expand=False):
    """Stable factual patterns, with no count, fine, institution or name in the relevance prompt."""
    themes = scope(row, regulation)
    if expand:
        # The model sees neighbouring controls too. It must find support in the gap
        # and the exact failure described by the pattern before any amount is shown.
        text = (
            " ".join(compact(row.get(k)) for k in ("gap", "title", "domain", "current", "requirement"))
            + " "
            + compact(regulation)
            + " " + " ".join(map(compact,row.get("sourceContext",())))
        )
        for topic, (_, product) in LEXICON.items():
            if _matches(text, product):
                themes.setdefault(topic, dict(terms=[], strength=0))
    if not themes and not expand:
        return []
    grouped = defaultdict(list)
    recall = {}
    for rec in feed.rows:
        if not span["previousStart"] <= rec["published"] <= span["end"]:
            continue
        key = (rec["topic"], rec["facts"])
        if expand and key not in recall and rec["topic"] not in themes:
            # For unfamiliar subjects, a strong overlap on the object may come from
            # the parent, but at least one failed action must be shared with this child.
            recall[key] = _relevant_text(row.get("gap"), *key) or (
                bool(actions(row.get("gap")) & actions(rec["facts"])) and
                any(_relevant_text(t,*key) for t in row.get("sourceContext",())))
        if rec["topic"] in themes or recall.get(key):
            grouped[key].append(rec)
    options = []
    for i, ((topic, fact), records) in enumerate(sorted(grouped.items()), 1):
        pattern = dict(
            ref=f"F{i:02}",
            topic=topic,
            fact=fact,
            tags=records[0]["risks"],
            causes=records[0]["causes"],
            terms=themes.get(topic, {}).get("terms", []),
            records=records,
        )
        matched = affinity(row.get("gap"), pattern)
        if matched == []:
            continue
        if matched:
            pattern["terms"] = matched
        options.append(pattern)
    # A less specific candidate cannot borrow an operation from the other cases in its topic.
    need = actions(row.get("gap"))
    if len(need)==1:
        exact = {p["topic"] for p in options if need & actions(p["fact"]) and p["topic"] not in FACETS}
        options = [p for p in options if p["topic"] not in exact or need & actions(p["fact"])]
        # A broad product name can admit unrelated neighbouring topics. Once
        # an unambiguous operation is matched, retain direct sub-control hits
        # and action matches, not candidates admitted only by a parent noun.
        if expand and any(need & actions(p["fact"]) for p in options):
            options = [p for p in options if (need & actions(p["fact"]) or p["terms"]
                                              or themes.get(p["topic"],{}).get("strength",0)>0)]
    return options


def _count(rows):
    ids = set()
    severe = set()
    unknown = 0
    amount = 0
    heavy = 0
    orders = set()
    for r in rows:
        if r["record_id"] in orders:
            continue
        orders.add(r["record_id"])
        key = r["case_id"]
        ids.add(key)
        money = r["fine_yuan"]
        if money is not None:
            amount += money
        elif "罚款" in r["sanctions"]:
            unknown += 1
        serious = any(x in r["sanctions"] for x in ("禁止从业", "吊销许可证", "取消任职资格", "停业整顿"))
        if serious:
            severe.add(key)
        if r["target"] == "机构" and (money or 0) >= 1000000:
            heavy += 1
            severe.add(key)
    return dict(
        cases=len(ids),
        decisions=len(orders),
        fineYuan=amount,
        unknownFines=unknown,
        severe=len(severe),
        largeInstitutionFines=heavy,
        caseIds=sorted(ids),
    )


def summarize(patterns, span):
    rows = {r["record_id"]: r for g in patterns for r in g["records"]}
    ordered = sorted(rows.values(), key=lambda r: (r["published"], r["case_id"]), reverse=True)
    now = [r for r in ordered if span["start"] <= r["published"] <= span["end"]]
    prev = [r for r in ordered if span["previousStart"] <= r["published"] <= span["previousEnd"]]
    current, prior = _count(now), _count(prev)
    n, b = current["cases"], prior["cases"]
    rate = round(100 * (n - b) / b, 1) if b else None
    description = (
        f"新增 {n} 宗"
        if not b and n
        else ("持平" if n == b else ("增加" if n > b else "减少") + f" {abs(n - b)} 宗")
    )
    # The user can inspect every matched case. Send only de-identified local references to the AI.
    refs = []
    for r in now:
        if any(e["id"] == r["case_id"] for e in refs):
            continue
        same = [d for d in now if d["case_id"] == r["case_id"]]
        refs.append(
            dict(
                id=r["case_id"],
                published=r["published"],
                fact=r["facts"],
                sanctions=sorted({v for item in same for v in item["sanctions"]}),
                fineYuan=sum(item["fine_yuan"] or 0 for item in same)
                if all(item["fine_yuan"] is not None or "罚款" not in item["sanctions"] for item in same)
                else None,
            )
        )
        if len(refs) == 3:
            break
    return dict(
        period=span,
        current=current,
        previous=prior,
        change=n - b,
        rate=rate,
        direction=description,
        sample=refs,
        topics=sorted({g["topic"] for g in patterns}),
        facts=[g["fact"] for g in patterns],
    )
