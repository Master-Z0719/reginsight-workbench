"""Offline contracts for the RegLens feed, prompts and end-to-end work queue. All data fictional."""

from __future__ import annotations
import copy
import csv
from datetime import date
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from workbench import (
    portfolio,
    reglens,
    reglens_sample,
    remediation,
    risk_ai,
    trend_demo as demo,
    trend_risk as risk,
)
from workbench.studio import Studio
from workbench.tests import test_portfolio as existing
from workbench.tests.test_reading import ExampleAI
from workbench.util import UserError, dumps

DAY = "2026-12-25"
OPTIONS = dict(risk.DEFAULTS, enabled=True)
SPAN = reglens.range_for(DAY, 90)
FLAG = lambda: portfolio.Cancelled({"cancel": False})


def mock_gap(gap, title="贷后异常跟进", **kw):
    test = dict(
        id="G-002",
        code="R-002",
        title=title,
        domain="贷后检查",
        requirement="贷款检查后及时记录",
        current="客户经理上报支行",
        status="部分满足",
        gap=gap,
        quotes=["发现异常应及时上报并逐笔跟进。"],
        evidence=[dict(quote="发现异常应当报告支行。")],
        reason="有上报安排，跟进信息不完整。",
        level="中",
        advice="补充登记。",
        policies=["P"],
    )
    return dict(test, **kw)


def batch_for(*rows, **kw):
    return dict(
        dict(
            title="个人贷款贷后检查",
            rows=list(rows),
            day=DAY,
            id="X",
            policies=[dict(id="P", department="信贷管理部")],
        ),
        **kw,
    )


class FeedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = reglens.load()

    def test_matching_db_and_csv(self):
        db = self.source
        self.assertFalse(db.error)
        self.assertEqual((db.summary["decisions"], db.summary["cases"]), (258, 172))
        self.assertEqual(len({r["record_id"] for r in db.rows}), 258)
        self.assertTrue(all(r["source"] == "虚构演示" for r in db.rows))
        self.assertEqual(len({r["topic"] for r in db.rows}), 10)
        with reglens_sample.CSV_FILE.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            self.assertEqual(next(reader), [title for _, title in reglens_sample.COLUMNS])
            self.assertEqual({r[1] for r in reader}, {r["record_id"] for r in db.rows})
        self.assertIn("SIM-", db.rows[0]["case_id"])
        self.assertEqual(db.last, DAY)

    def test_reproducible_missing_malformed_future(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            src = folder / reglens_sample.DB_FILE.name
            self.assertTrue(reglens.load(src).error)
            self.assertFalse(src.exists())
            reglens_sample.write(date.fromisoformat(DAY), folder)
            self.assertEqual(reglens.load(src).revision, self.source.revision)
            db = sqlite3.connect(src)
            with db:
                db.execute("UPDATE decisions SET published='2030-01-01' WHERE case_id='SIM-2026-0001'")
            db.close()
            self.assertTrue(reglens.load(src).error)

    def test_nonoverlap_exact_days(self):
        self.assertEqual(
            SPAN,
            dict(start="2026-09-27", end=DAY, previousStart="2026-06-29", previousEnd="2026-09-26", days=90),
        )
        self.assertEqual(reglens.range_for("2024-03-01", 30)["start"], "2024-02-01")
        for days in (30, 90, 180):
            span = reglens.range_for("2026-12-20", days)
            selected = reglens.candidates(
                self.source, mock_gap("未规定异常上报及跟进责任人、接收人"), "贷后检查", span
            )
            trend = reglens.summarize(selected, span)
            self.assertTrue(set(trend["current"]["caseIds"]).isdisjoint(trend["previous"]["caseIds"]))
            self.assertTrue(all(r["published"] <= "2026-12-20" for g in selected for r in g["records"]))
        with self.assertRaises(UserError):
            reglens.range_for(DAY, 7)

    def test_dedup_empty_prior_and_unknown_fines(self):
        rows = [
            dict(
                self.source.rows[0],
                case_id="x",
                record_id="x1",
                target="机构",
                sanctions=["罚款"],
                fine_yuan=None,
            ),
            dict(
                self.source.rows[1],
                case_id="x",
                record_id="x2",
                target="个人",
                sanctions=["禁止从业"],
                fine_yuan=None,
            ),
        ]
        test = dict(topic="异常处置", fact="样本", records=rows * 3)
        t = reglens.summarize([test, test], SPAN)
        self.assertEqual(
            [t["current"][k] for k in ("cases", "decisions", "unknownFines", "severe")], [1, 2, 1, 1]
        )
        self.assertIsNone(t["sample"][0]["fineYuan"])
        self.assertIsNone(t["rate"])
        self.assertEqual(t["direction"], "新增 1 宗")
        self.assertEqual(risk.components(t, True), dict(frequency=3, growth=0, severity=4))

    def test_only_relevant_control(self):
        def facts(gap):
            return [v["fact"] for v in reglens.candidates(self.source, mock_gap(gap), "贷款", SPAN)]

        self.assertEqual(len(facts("未登记接收人和复核意见")), 1)
        self.assertNotIn("超期", "".join(facts("已明确处理期限，但未记录复核意见")))
        self.assertNotIn("上报留痕", "".join(facts("已明确上报接收人，未逐笔登记跟进责任人和处理期限")))
        self.assertEqual(len(facts("已明确上报接收人，未逐笔登记跟进责任人和处理期限")), 2)
        self.assertIn("受托支付", "".join(facts("资金用途已覆盖，但未核对受托支付交易背景")))
        self.assertNotIn("用途偏离", "".join(facts("资金用途已覆盖，但未核对受托支付交易背景")))
        self.assertEqual(len(facts("未明确检查表编号")), 1)
        self.assertFalse(
            reglens.candidates(self.source, mock_gap("信贷管理不到位", title="信贷管理"), "贷款", SPAN)
        )
        r = mock_gap("电子回执缺少保存期限", title="业务回执")
        self.assertEqual(
            {p["topic"] for p in reglens.candidates(self.source, r, "委托回执", SPAN)}, {"回执保存期限"}
        )

    def test_small_rising_flat_and_caps(self):
        def count(n, b, severe=0):
            return risk.components(dict(current=dict(cases=n, severe=severe), previous=dict(cases=b)), True)

        self.assertEqual(count(3, 0)["growth"], 10)
        self.assertEqual(count(2, 0)["growth"], 0)
        self.assertEqual(count(4, 3)["growth"], 0)
        self.assertEqual(count(6, 4)["growth"], 6)
        self.assertEqual(count(4, 2)["growth"], 12)
        self.assertEqual(count(0, 10)["growth"], 0)
        self.assertEqual(risk.choice("高", count(20, 3, 4), OPTIONS)["score"], 100)
        self.assertEqual(risk.choice("中", count(13, 4, 3), OPTIONS)["level"], "高")
        self.assertEqual(risk.choice("中", count(13, 4, 3), dict(OPTIONS, high=80))["level"], "高")
        self.assertEqual(risk.choice("中", count(13, 4, 3), dict(OPTIONS, high=81))["level"], "中")
        self.assertEqual(risk.choice("待评估", count(13, 4, 3), OPTIONS)["level"], "待评估")

    def test_unavailable_feed_no_false_downgrade(self):
        for day, feed in (
            (DAY, reglens.Feed((), "", "", "X", "资料缺失")),
            ("2026-12-26", self.source),
            ("2025-08-18", self.source),
        ):
            b = batch_for(mock_gap("缺少跟进责任人", level="高"), day=day)
            risk.evaluate(b, dict(OPTIONS, high=95), feed)
            r = b["rows"][0]
            self.assertEqual(r["level"], "高")
            self.assertFalse(r["risk"]["usable"])
            self.assertIsNone(r["risk"]["score"])
            self.assertIsNone(risk_ai.public_trend(r["risk"])["current"])
            self.assertTrue(b["riskConfig"]["warning"])
        b = batch_for(mock_gap("需要补充内部交接复审", title="交接", level="中"))
        risk.evaluate(b, OPTIONS, self.source)
        self.assertEqual(b["rows"][0]["level"], "中")
        self.assertFalse(b["rows"][0]["risk"]["usable"])


class LoanModel(ExampleAI):
    """Strict test double. No model endpoint, user documents or network access."""

    def __init__(self, corrupt=""):
        super().__init__()
        self.corrupt = corrupt
        self.calls = []
        self.plan_levels = {}

    def chat(self, request, test=False):
        self.calls.append(copy.deepcopy(request))
        return self.response(request)

    def response(self, request):
        data = request["input"]
        stage = data.get("stage")
        if stage == "policy-identify":
            return dict(
                profiles=[
                    dict(id=d["id"], department="信贷管理部", topic="贷后检查") for d in data["policies"]
                ],
                links=[
                    dict(policy=d["id"], external=e["id"], reason="贷后检查同主题")
                    for e in data["externals"]
                    for d in data["policies"]
                ],
            )
        if stage == "policy-compare":
            rows = []
            policy = data["policies"][0]
            for g in data["groups"]:
                spec = demo.EXAMPLES[int(g["code"][2:]) - 1]
                article, _, _, status, level, reason, gap, advice, *_ = spec
                seg = next((p for p in policy["parts"] if p["text"].startswith(article + " ")), None)
                evidence = [dict(policy=policy["id"], sid=seg["sid"], quote=seg["text"])] if seg else []
                rows.append(
                    dict(
                        code=g["code"],
                        status=status,
                        current=seg["text"] if seg else "适用范围无法确认。",
                        evidence=evidence,
                        gap=gap,
                        reason=reason,
                        level=level,
                        advice=advice,
                        actions=[dict(dimension="系统", title="不应被保留")],
                    )
                )
            return dict(rows=rows)
        if stage == "task-verify":
            doc = data["docs"][0]
            part = doc["parts"][0]
            return dict(
                verdict="通过", quote=part["text"], reason="有执行记录。", sid=part["sid"], docId=doc["id"]
            )
        results = []
        for r in data["rows"]:
            rid = r["id"]
            code = int(rid[2:])
            bad = code == 2 and self.corrupt
            if bad == "outage":
                raise UserError("测试模拟断线")
            if stage == "trend-link":
                topic = {2: "贷后异常跟进", 3: "贷后检查频次", 4: "检查表编号"}[code]
                if bad == "wrongtopic":
                    topic = "贷款资金用途"
                matches = [v for v in r["patterns"] if v["topic"] == topic]
                value = dict(
                    id=rid,
                    reason="缺失的记录与该环节的控制失效相符。",
                    links=[dict(ref=m["ref"], controlQuote=r["gap"], factQuote=m["fact"]) for m in matches],
                )
                if bad == "fakequote":
                    value["links"][0]["factQuote"] = "凭空编写的罚单事实"
                if bad == "empty":
                    value.update(links=[], reason="案由相似，环节不同。")
                if bad == "wrongid":
                    value.update(id="G-003")
            elif stage == "trend-rate":
                impact = "低" if code == 4 else "中"
                refs = [v["id"] for v in r["trend"]["sample"]][:1]
                if bad == "fakecase":
                    refs = ["SIM-2026-9999"]
                value = dict(
                    id=rid,
                    impact=impact,
                    level=r["choices"][impact]["level"],
                    impactReason="影响检查或复核证据的完整性。",
                    trendReason="本期同类记录增加，需关注跟进失效。"
                    if code == 2
                    else "同类披露较少，仍需关注既有缺口。",
                    caseRefs=refs,
                )
                if bad == "grade":
                    value.update(level="低")
                if bad == "reverse":
                    value.update(trendReason="同类处罚正在下降。")
                if bad == "counts":
                    value.update(trendReason="本期共计八百宗。")
                if bad == "extra":
                    value.update(status="满足")
                if bad == "duplicate":
                    results.append(value)
            elif stage == "trend-focus":
                value = dict(
                    id=rid,
                    decision="关注" if code == 4 else "处理",
                    priority="常规" if code == 4 else "优先",
                    targetQuote=r["gap"],
                    parent="",
                    consequence="缺少统一检索格式。" if code == 4 else "已有安排不足以完整追溯执行情况。",
                    suggestion="在下次更新表单时统一编号格式。" if code == 4 else "",
                )
            elif stage == "trend-plan":
                self.plan_levels[rid] = r["risk"]["level"]
                article = demo.EXAMPLES[code - 1][0]
                actions = copy.deepcopy(demo.PLANS[article])
                value = dict(id=rid, advice="依照所引制度明确记录内容，核实执行结果。", actions=actions)
                if bad == "owner":
                    actions[0]["owner"] = "编造一个人员"
                if bad == "mismatch":
                    actions[0]["targetQuote"] = "另一条差异的目标"
                if bad == "timeline":
                    value["advice"] = "监管要求七日内完成处置。"
                if bad == "dupedim":
                    actions.append(copy.deepcopy(actions[0]))
                if bad == "close":
                    actions[0]["status"] = "已完成"
                if bad == "days":
                    actions[0]["days"] = True
                if bad == "work":
                    actions[0]["acceptance"] = actions[0]["next"]
            else:
                raise AssertionError("Unexpected stage " + str(stage))
            results.append(value)
        return dict(rows=results)


class ModelStages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.feed = reglens.load()
        with tempfile.TemporaryDirectory() as tmp:
            s = Studio(tmp)
            ref = demo.seed(s)
            b = copy.deepcopy(s.store.state["matrix"][ref])
            b.pop("riskConfig")
            b.pop("demo")
            for row in b["rows"]:
                row["level"] = row.get("baseLevel", row["level"])
                for k in ("risk", "actions", "baseLevel", "baseAdvice"):
                    row.pop(k, None)
            cls.batch = b

    def exercise(self, problem="", opts=OPTIONS):
        b = copy.deepcopy(self.batch)
        m = LoanModel(problem)
        risk.evaluate(b, opts, self.feed, m, FLAG())
        return m, b["rows"]

    def test_blind_match_rate_consolidate_then_plan(self):
        m, rows = self.exercise()
        self.assertEqual([r["status"] for r in rows], [r["status"] for r in self.batch["rows"]])
        self.assertEqual(
            [(v["level"], v["risk"]["score"]) for v in rows if v.get("risk")],
            [("高", 80), ("中", 56), ("低", 25)],
        )
        self.assertEqual(m.plan_levels, {"G-002": "高", "G-003": "中"})
        self.assertTrue(all(v["risk"]["planBy"] == "AI" for v in rows if v.get("risk")))
        self.assertEqual([len(v.get("actions", ())) for v in rows], [0, 3, 2, 0, 0, 0])
        self.assertEqual(
            [v["input"]["stage"] for v in m.calls], ["trend-link", "trend-rate", "trend-focus", "trend-plan"]
        )
        for v in m.calls:
            d = v["input"]
            self.assertIn("不跨行", v["instruction"])
            ids = {r["id"] for r in d["rows"]}
            self.assertFalse(ids & {"G-001", "G-005", "G-006"})
            data = dumps(d)
            for text in (
                "云岛示范银行",
                "示例人员",
                "caseIds",
                "record_id",
                "document_no",
                "agency",
                "company",
            ):
                self.assertNotIn(text, data)
            if d["stage"] == "trend-link":
                for text in (
                    "罚款",
                    "金额",
                    "fineYuan",
                    "cases",
                    "decisions",
                    "SIM-",
                    "published",
                    "severe",
                    "choices",
                    "level",
                ):
                    self.assertNotIn(text, data)
                self.assertIn("贷款资金用途", data)
            if d["stage"] == "trend-rate":
                for r in d["rows"]:
                    self.assertLessEqual(len(r["trend"]["sample"]), 3)
                    self.assertNotIn("actions", r)
                    self.assertNotIn("advice", r)
        self.assertEqual(rows[1]["risk"]["trend"]["current"]["cases"], 13)
        self.assertEqual(rows[1]["risk"]["trend"]["previous"]["cases"], 4)
        self.assertEqual(rows[1]["risk"]["trend"]["current"]["severe"], 3)
        self.assertEqual(len(rows[1]["risk"]["caseRefs"]), 1)
        m2, alt = self.exercise(opts=dict(OPTIONS, window=30))
        self.assertEqual((alt[1]["level"], m2.plan_levels["G-002"]), ("中", "中"))

    def test_invalid_matches_not_counted(self):
        for val in ("wrongtopic", "empty", "fakequote", "wrongid", "outage"):
            with self.subTest(val=val):
                m, rows = self.exercise(val)
                self.assertFalse(rows[1]["risk"]["usable"])
                self.assertEqual(rows[1]["level"], "中")
                self.assertIsNone(rows[1]["risk"]["score"])
                self.assertEqual(rows[1]["risk"]["caseRefs"], [])
                if val == "empty":
                    self.assertEqual(rows[1]["risk"]["matchedBy"], "AI")
                if val in ("fakequote", "wrongtopic"):
                    second = [v for v in m.calls if v["input"]["stage"] == "trend-link"][1]
                    self.assertEqual([r["id"] for r in second["input"]["rows"]], ["G-002"])

    def test_invalid_rating_cannot_override_reference_evidence(self):
        for val in ("fakecase", "grade", "reverse", "counts", "extra", "duplicate"):
            with self.subTest(val=val):
                m, rows = self.exercise(val)
                k = rows[1]["risk"]
                self.assertEqual((k["level"], k["score"]), ("高", 80))
                self.assertIn("未通过", k["assessedBy"])
                self.assertFalse(k["caseRefs"])
                self.assertEqual(rows[2]["risk"]["assessedBy"], "AI")
                self.assertEqual(
                    [v["input"]["rows"][0]["id"] for v in m.calls if v["input"]["stage"] == "trend-rate"],
                    ["G-002", "G-002"],
                )

    def test_bad_plan_does_not_write_invented_tasks(self):
        for val in ("owner", "mismatch", "timeline", "dupedim", "close", "days", "work"):
            with self.subTest(val=val):
                m, rows = self.exercise(val)
                r = rows[1]
                self.assertIn("未通过", r["risk"]["planBy"])
                self.assertEqual(r["advice"], r["baseAdvice"])
                self.assertNotIn("actions", r)
                self.assertEqual(r["level"], "高")
                self.assertEqual(rows[2]["risk"]["planBy"], "AI")

    def test_disabled_text_history_and_cancel(self):
        m = LoanModel()
        for b in (
            dict(self.batch, textOnly=True),
            dict(self.batch, legacy=True),
            dict(self.batch, outdated=True),
        ):
            risk.evaluate(b, OPTIONS, self.feed, m, FLAG())
            self.assertNotIn("riskConfig", b)
        self.assertEqual(m.calls, [])
        risk.evaluate(self.batch, dict(OPTIONS, enabled=False), self.feed, m, FLAG())
        self.assertNotIn("riskConfig", self.batch)
        with self.assertRaises(UserError):
            risk.evaluate(
                copy.deepcopy(self.batch), OPTIONS, self.feed, m, portfolio.Cancelled({"cancel": True})
            )
        self.assertEqual(m.calls, [])

    def test_no_invalid_evidence_as_new_risk(self):
        b = batch_for(mock_gap("未明确贷后检查频率", evidence=[]))
        risk.evaluate(b, OPTIONS, self.feed, LoanModel(), FLAG())
        self.assertFalse(b["rows"][0].get("risk"))
        self.assertEqual(remediation.missing({}, b), [])


class WholeWorkflow(unittest.TestCase):
    wait = existing.PortfolioFlow.wait
    job = existing.PortfolioFlow.job

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Studio(self.tmp.name, area="trend-preview")
        self.ref = demo.seed(self.s)
        self.ai = self.s.provider = LoanModel()
        self.addCleanup(self.wait)
        self.auth = dict(consent=True, generation=self.ai.eid)
        b = self.detail()
        self.scope = dict(
            ids=[b["policies"][0]["id"]],
            externals=[b["external"]],
            project=b["project"],
            autoTasks=True,
            auto=True,
            day=DAY,
        )

    def detail(self, ref=None):
        return portfolio.detail(self.s.store.state, ref or self.ref)

    def save(self, ref=None, **values):
        current = risk.settings(self.s.store.state, self.s.area)
        return risk.apply(
            self.s,
            dict(
                id=ref,
                batchRev=self.detail(ref)["rev"] if ref else None,
                settings=dict(current, **values),
                rev=current["rev"],
            ),
        )

    def review(self):
        return self.job(
            riskBatch=self.ref,
            rev=self.detail()["rev"],
            riskRev=risk.settings(self.s.store.state, self.s.area)["rev"],
        )

    def test_new_comparison_not_just_priority(self):
        # Fresh comparison after the example, but without any prior tasks to borrow.
        with self.s.store.mutate() as st:
            st["matrixTasks"] = {}
            st["matrix"] = {}
            for p in st["projects"].values():
                p["work"] = []
        job = self.job(**self.scope)
        self.assertEqual(job["created"], 5)
        b = self.detail(job["ids"][0])
        r = b["rows"][1]
        self.assertEqual((r["baseLevel"], r["level"], r["status"]), ("中", "高", "部分满足"))
        self.assertEqual(b["coverageRate"], 33.3)
        self.assertTrue(
            all(t["origin"] == "AI规划" and t["priority"] == "高" and t["evidence"] for t in r["tasks"])
        )
        self.assertEqual((len(b["rows"][0]["tasks"]), len(b["rows"][-1]["tasks"])), (0, 0))
        stages = [v["input"]["stage"] for v in self.ai.calls]
        self.assertIn("policy-compare", stages)
        self.assertEqual(stages[-4:], ["trend-link", "trend-rate", "trend-focus", "trend-plan"])
        self.assertNotIn("task-plan", stages)
        self.assertTrue(
            all(
                "本轮 level 只描述条款" in v["instruction"]
                for v in self.ai.calls
                if v["input"]["stage"] == "policy-compare"
            )
        )
        self.assertEqual(self.job(**self.scope)["ids"], job["ids"])
        self.assertEqual(len(self.ai.calls), len(stages))
        self.assertEqual(self.s.overview()["policies"]["stats"]["high"], 1)
        self.assertEqual(
            self.s.overview()["policies"]["batches"][0]["riskCounts"], {"高": 1, "中": 1, "低": 1, "待评估": 0}
        )
        self.save(window=30)
        newer = self.job(**self.scope, riskRev=1)
        self.assertNotEqual(newer["ids"], job["ids"])
        self.assertEqual(self.detail(newer["ids"][0])["rows"][1]["level"], "中")
        self.assertEqual(self.detail(job["ids"][0])["rows"][1]["level"], "高")
        self.assertEqual(newer["created"], 0)
        self.assertEqual(len(self.s.overview()["projects"][0]["work"]), 5)

    def test_new_ai_review_does_not_trigger_document_or_task_approval(self):
        initial = self.detail()
        result = self.review()
        self.assertEqual(result["created"], 0)
        rows = self.detail()["rows"]
        self.assertEqual([r["status"] for r in rows], [r["status"] for r in initial["rows"]])
        self.assertEqual(
            [t["id"] for r in rows for t in r["tasks"]], [t["id"] for r in initial["rows"] for t in r["tasks"]]
        )
        self.assertTrue(
            all(t["origin"] == "AI规划" and t["status"] == "待处理" for r in rows for t in r["tasks"])
        )
        self.assertEqual(self.s.overview()["policies"]["batches"][0]["verifiedCount"], 0)
        self.assertEqual(self.detail()["riskConfig"]["model"], self.ai.model)
        self.assertEqual(len(self.detail()["riskHistory"]), 1)
        self.assertEqual(self.detail()["rows"][1]["risk"]["matchedBy"], "AI")
        self.assertEqual(self.detail()["rows"][1]["risk"]["assessedBy"], "AI")
        self.assertTrue(all(v["input"]["stage"].startswith("trend-") for v in self.ai.calls))
        self.ai.calls.clear()
        self.save(self.ref, window=30)
        new = self.detail()["rows"][1]
        self.assertFalse(self.ai.calls)
        self.assertEqual(new["level"], "中")
        self.assertEqual(new["risk"]["matchedBy"], "AI")
        self.assertTrue(new["risk"]["needsReview"])

    def test_internal_task_floor_does_not_remove_existing_tasks(self):
        with self.s.store.mutate() as st:
            st["matrixTasks"] = {}
            for p in st["projects"].values():
                p["work"] = []
        res = self.save(self.ref, taskFloor="高")
        self.assertEqual(res["created"], 3)
        b = self.detail()
        self.assertEqual([len(r["tasks"]) for r in b["rows"]], [0, 3, 0, 0, 0, 0])
        self.assertEqual(b["rows"][2]["remediation"], "需处理")
        self.assertEqual(self.s.route("matrix-plan", dict(id=b["id"], rev=b["rev"]))["created"], 0)
        res = self.save(self.ref, taskFloor="低")
        self.assertEqual(res["created"], 2)
        self.assertEqual(sum(len(r["tasks"]) for r in self.detail()["rows"]), 5)
        res = self.save(self.ref, taskFloor="高")
        self.assertEqual(res["created"], 0)
        self.assertEqual(sum(len(r["tasks"]) for r in self.detail()["rows"]), 5)
        self.assertEqual(self.detail()["coverageRate"], 33.3)

    def test_custom_thresholds_persist_manual_ownership_and_approval(self):
        row = self.detail()["rows"][1]
        a, b, c = row["tasks"]
        with self.s.store.mutate() as st:
            ta, tb, tc = (remediation.task_by_id(st, t["project"], t["id"]) for t in (a, b, c))
            ta.update(
                priority="低",
                priorityEdited=True,
                owner="人工指定部门",
                status="进行中",
                progress=37,
                history=[{"progress": 0}],
            )
            tb.update(
                status="已完成",
                progress=100,
                verification=dict(verdict="通过", reason="模拟验收", at="2026-12-25"),
            )
        self.save(self.ref, high=85)
        current = self.detail()
        self.assertEqual(current["rows"][1]["level"], "中")
        tasks = current["rows"][1]["tasks"]
        self.assertEqual([v["priority"] for v in tasks], ["低", "高", "中"])
        self.assertEqual([v["progress"] for v in tasks], [37, 100, 0])
        self.assertEqual(tasks[0]["owner"], "人工指定部门")
        self.assertEqual(current["riskHistory"][0]["rows"][0]["level"], "高")
        self.review()
        self.assertEqual(self.detail()["rows"][1]["tasks"][0]["owner"], "人工指定部门")
        reopened = Studio(self.tmp.name, area="trend-preview")
        self.assertEqual(risk.settings(reopened.store.state, reopened.area)["high"], 85)
        self.assertEqual(reopened.overview()["policies"]["batches"][0]["verifiedCount"], 1)
        again = portfolio.detail(reopened.store.state, self.ref)
        self.assertEqual(again["coverageRate"], 33.3)
        self.assertEqual(again["rows"][1]["level"], "中")
        self.assertEqual(len(again["riskHistory"]), 2)
        self.assertIsNone(demo.seed(reopened))

    def test_report_and_assistant_use_same_grade(self):
        from workbench.assistant import matrix_knowledge

        ref = self.s.route("matrix-report", dict(id=self.ref))
        report = self.s.store.file(ref["id"])["text"]
        for value in ("重点摘要", "部分满足", "风险 高", "SIM-2026-0001", "13 宗", "4 宗", "虚构演示"):
            self.assertIn(value, report)
        knowledge = " ".join(v for _, v in matrix_knowledge(self.detail()))
        self.assertIn("风险 高", knowledge)
        self.assertNotIn("综合 80 分", knowledge + report)
        self.assertNotIn("检查表编号", report)
        self.assertIn("虚构演示", knowledge)
        self.assertNotIn("SIM-2026-0001", knowledge)
        self.assertEqual(len(self.s.route("reglens-query", {})["rows"]), 258)
        self.assertEqual(self.ai.calls, [])

    def test_invalid_options_conflict_and_consent(self):
        for kwargs in (
            dict(high=40),
            dict(high=101),
            dict(medium=0),
            dict(window=120),
            dict(high=True),
            dict(taskFloor="所有"),
            dict(enabled=1),
        ):
            with self.assertRaises(UserError):
                self.save(**kwargs)
        with self.assertRaises(UserError):
            self.s.route("policy-match", dict(riskBatch=self.ref, riskRev=0, rev=1))
        self.save(self.ref, window=30)
        with self.assertRaises(UserError):
            self.job(riskBatch=self.ref, riskRev=1, rev=1)
        with self.assertRaises(UserError):
            self.job(riskBatch=self.ref, riskRev=0, rev=2)
        with self.assertRaises(UserError):
            self.s.route("risk-settings", dict(settings=OPTIONS, rev=0))
        with self.assertRaises(UserError):
            self.job(**self.scope, riskRev=0)
        self.assertFalse(self.ai.calls)
        self.save(self.ref, enabled=False)
        self.assertEqual(self.detail()["rows"][1]["level"], "中")
        with self.assertRaises(UserError):
            self.review()

    def test_no_grade_on_changed_catalog(self):
        with self.s.store.mutate() as st:
            st["matrix"][self.ref]["rows"][0]["title"] = "更新后的目录"
        with self.assertRaises(UserError):
            self.save(self.ref, high=80)
        with self.assertRaises(UserError):
            self.review()
        self.assertFalse(self.ai.calls)
        self.assertEqual(risk.settings(self.s.store.state, self.s.area)["high"], 70)

    def test_job_cannot_be_cancelled_into_partial_write(self):
        config = self.detail()["riskConfig"]

        def intercept(*args, **kwargs):
            args[1].job["cancel"] = True
            return {}

        with patch("workbench.risk_ai.relate", intercept):
            result = self.s.route("policy-match", dict(self.auth, riskBatch=self.ref, rev=1, riskRev=0))
            self.wait()
            self.assertEqual(self.s.route("progress", result)["state"], "failed")
        self.assertEqual(self.detail()["riskConfig"], config)
        self.assertEqual(self.detail()["rev"], 1)

    def test_insufficient_proof_followup_and_reverification(self):
        task = self.detail()["rows"][1]["tasks"][0]

        def submit(text, serial):
            doc = dict(title="控制点执行记录", version="V" + str(serial), status="现行", text=text)
            doc["digest"] = self.s.route("parse", doc)["digest"]
            result = self.s.route(
                "intake",
                dict(
                    self.auth,
                    module="tasks",
                    task=task["id"],
                    project=task["project"],
                    files=[doc],
                    verify=True,
                    confirm=True,
                ),
            )
            self.wait()
            self.assertEqual(self.s.route("progress", result["verifyJob"])["state"], "done")
            return self.detail()["rows"][1]["tasks"][0]

        for i, text in enumerate(
            (
                "本次整改已全部完成。",
                "这只是一份空白模板，尚未实施。",
                "客户经理应当逐笔落实责任人并登记办理时限。",
            )
        ):
            t = submit(text, i)
            self.assertEqual(t["verification"]["verdict"], "依据不足")
            self.assertTrue(t["verification"]["nextAction"])
            self.assertNotEqual(t["status"], "已完成")
        t = submit(
            "已抽查全部未结预警，逐笔登记处理期限和跟进责任人。逾期事项均由支行负责人跟踪，处理结果已记入台账。",
            4,
        )
        self.assertEqual(t["verification"]["verdict"], "通过")
        self.assertEqual(t["status"], "已完成")
        self.assertEqual(self.detail()["rows"][1]["status"], "部分满足")
        self.assertEqual(self.detail()["rows"][1]["level"], "高")
        self.assertNotEqual(self.detail()["rows"][1]["remediation"], "已验证")
        for req in self.ai.calls:
            if req["input"].get("stage") == "task-verify":
                self.assertTrue("处罚趋势或风险降级不能作为整改完成的证据" in req["instruction"])
                self.assertNotIn("caseIds", dumps(req["input"]))

    def test_risk_settings_do_not_modify_other_batches(self):
        job = self.job(**self.scope)
        other = job["ids"][0]
        self.save(other, window=30)
        self.assertEqual(self.detail()["rows"][1]["level"], "高")
        self.assertEqual(self.detail(other)["rows"][1]["level"], "中")
        before = self.detail(other)["rev"]
        self.save(other, window=30)
        self.assertEqual(before, self.detail(other)["rev"])
        self.assertEqual(risk.settings(self.s.store.state, self.s.area)["window"], 30)
