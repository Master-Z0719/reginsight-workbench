"""Business-level regression tests for private issue filtering and grouping."""

from __future__ import annotations
from copy import deepcopy
import tempfile
import unittest

from workbench import focus, portfolio, reglens, remediation, risk_ai, trend_risk as risk
from workbench.tests import test_trend_risk as fixture
from workbench.util import UserError, dumps


class TriageModel:
    model = "local-contract"

    def __init__(self, force=""):
        self.force = force
        self.requests = []

    def chat(self, request):
        stage = request["input"]["stage"]
        self.requests.append(deepcopy(request))
        result = []
        for row in request["input"]["rows"]:
            if stage != "trend-focus":
                continue
            merge = bool(row["peers"]) or self.force == "wrong"
            watch = self.force == "watch"
            result.append(
                dict(
                    id=row["id"],
                    decision="关注" if watch else "合并" if merge else "处理",
                    parent=""
                    if watch
                    else "G-X"
                    if self.force == "wrong"
                    else row["peers"][0]["id"]
                    if merge
                    else "",
                    priority="常规",
                    targetQuote=row["gap"] if self.force != "quote" else "编造的缺口",
                    consequence="评分权重为八成" if self.force == "internal" else "异常可能无人跟踪。",
                    suggestion="在台账中统一编号样式。" if watch else "",
                )
            )
        return dict(rows=result)


class FocusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.feed = reglens.load()

    def evaluate(self, *rows):
        batch = fixture.batch_for(*rows)
        risk.evaluate(batch, fixture.OPTIONS, self.feed)
        return batch

    def pair(self):
        a = fixture.mock_gap("未明确异常跟进责任人", id="G-001", code="R-001")
        b = fixture.mock_gap("未规定异常跟进责任人", requirement="应在异常台账注明责任人")
        return a, b

    def prioritize(self, b, m):
        return focus.prioritize(b, b["rows"], m, fixture.FLAG(), lambda _: None)

    def test_bulk_duplicates_do_not_multiply_plans(self):
        rows = []
        for i in range(48):
            r = fixture.mock_gap(
                "未规定异常跟进责任人和处理期限",
                title="贷后跟进记录",
                id=f"G-{i + 1:03d}",
                code=f"R-{i + 1:03d}",
            )
            if i < 12:
                r.update(
                    requirement=f"产品{i}需记录跟进责任人",
                    current=f"适用产品{i}",
                    level="高",
                    policies=[f"P{i}"],
                )
            rows.append(r)
        b = self.evaluate(*rows)
        m = TriageModel()
        selected = self.prioritize(b, m)
        f = b["focusSummary"]
        self.assertEqual((f["actionCount"], f["watchCount"], f["mergedCount"]), (13, 0, 35))
        self.assertEqual(f["featured"], f["ordered"][:3])
        self.assertEqual(len(f["featured"]), 3)
        self.assertEqual(risk.counts(b)["高"], 13)
        self.assertEqual(len(selected), 13)
        self.assertEqual(sum(len(v["input"]["rows"]) for v in m.requests), 13)
        self.assertEqual(len(remediation.missing({"matrixTasks": {}}, b)), 13)
        self.assertEqual(len(b["rows"][12]["focus"]["members"]), 35)
        self.assertTrue(all(r["risk"]["autoHeld"] for r in rows[13:]))
        risk_ai.plan(m, fixture.FLAG(), b, selected, lambda _: None)
        plans = {
            row["id"]: row
            for req in m.requests
            if req["input"]["stage"] == "trend-plan"
            for row in req["input"]["rows"]
        }
        self.assertEqual(set(plans), set(f["ordered"]))
        self.assertEqual(plans["G-013"]["related"], [])
        self.assertNotIn("score", dumps(plans))

    def test_semantic_merge_needs_both_peer_and_ai(self):
        a, b = self.pair()
        batch = self.evaluate(a, b)
        self.assertEqual(batch["focusSummary"]["actionCount"], 2)
        m = TriageModel()
        selected = self.prioritize(batch, m)
        focus.finish(batch)
        self.assertEqual([r["id"] for r in selected], ["G-001"])
        self.assertEqual(b["focus"]["parent"], a["id"])
        self.assertIn(b["id"], a["focus"]["members"])
        self.assertIn(a["id"], b["advice"])
        self.assertTrue(b["risk"]["autoHeld"])
        self.assertFalse(a["risk"]["autoHeld"])
        risk_ai.plan(m, fixture.FLAG(), batch, selected, lambda _: None)
        self.assertEqual(m.requests[-1]["input"]["rows"][0]["related"][0]["id"], b["id"])
        self.assertEqual(batch["focusSummary"]["mergedCount"], 1)

    def test_different_object_limit_material_and_exceptions_stay_separate(self):
        for field, value in (
            ("title", "个人住房贷款贷后异常跟进"),
            ("title", "对公贷款贷后异常跟进"),
            ("quotes", ["次日内追踪并登记。"]),
            ("requirement", "每季度核对责任人"),
            ("requirement", "仅限高风险客户"),
            ("requirement", "跟进后提供签收记录"),
            ("requirement", "以系统日志为证"),
            ("domain", "催收"),
            ("policies", ["Q"]),
            ("gap", "未规定异常跟进责任人和接收人"),
            ("controlScope", {"subject": ["分行"]}),
            ("controlScope", {"deadline": ["发现之日起三日内"]}),
            ("controlScope", {"condition": ["仅适用于存量客户"]}),
        ):
            with self.subTest(field=field, value=value):
                a, b = self.pair()
                b[field] = value
                self.assertFalse(focus._near(a, b))
                batch = self.evaluate(a, b)
                self.assertEqual(len(self.prioritize(batch, TriageModel())), 2)
                self.assertEqual(batch["focusSummary"]["mergedCount"], 0)

    def test_identical_summary_with_distinct_evidence_is_not_an_exact_duplicate(self):
        a, b = self.pair()
        for delta in (
            dict(current="已规定支行上报及复核"),
            dict(evidence=[{"quote": "请立即上报。"}]),
            dict(quotes=["仅限个人经营贷款。"]),
            dict(title="企业贷款贷后异常跟进"),
        ):
            with self.subTest(delta=delta):
                b = dict(a, id=b["id"], code=b["code"], **delta)
                self.assertNotEqual(focus._key(a), focus._key(b))

    def test_high_cannot_be_dismissed_and_bad_model_outputs_are_rejected(self):
        for failure in ("watch", "wrong", "quote", "internal"):
            with self.subTest(failure=failure):
                batch = self.evaluate(*self.pair())
                m = TriageModel(failure)
                selected = self.prioritize(batch, m)
                self.assertEqual(len(selected), 2)
                self.assertEqual(len(m.requests), 2)
                self.assertTrue(all(r["focus"]["origin"] == "本机" and r["level"] == "高" for r in selected))
                self.assertNotIn("评分权重", dumps(batch["rows"]))

    def test_format_only_does_not_trigger_plan_or_hide_critical_control(self):
        item = fixture.mock_gap("检查表编号格式不统一", level="低")
        b = self.evaluate(item)
        self.assertEqual(b["focusSummary"]["watchCount"], 1)
        self.assertEqual(b["focusSummary"]["actionCount"], 0)
        self.assertFalse(remediation.missing({"matrixTasks": {}}, b))
        self.assertEqual(b["focusSummary"]["featured"], [item["id"]])
        for gap in ("检查表编号格式不统一，无法追溯执行记录", "编号格式不同且未留存复核意见"):
            r = fixture.mock_gap(gap, level="低")
            b = self.evaluate(r)
            self.assertEqual(b["focusSummary"]["actionCount"], 1)
            self.assertFalse(focus.notice(r))

    def test_no_open_issues_is_legitimate(self):
        b = self.evaluate(fixture.mock_gap("", status="待补证", evidence=[]))
        self.assertEqual(b["focusSummary"]["featured"], [])
        self.assertEqual(b["focusSummary"]["ordered"], [])
        self.assertEqual(b["focusSummary"]["actionCount"], 0)

    def test_public_contract_has_only_operational_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = fixture.Studio(tmp, area="trend-preview")
            ref = fixture.demo.seed(s)
            detail = s.route("matrix-detail", dict(id=ref))
            public = dumps([s.overview(), detail])
            for field in (
                "score",
                "baseLevel",
                "components",
                "autoHeld",
                "riskHistory",
                "riskSettings",
                "minimum",
                "taskFloor",
                "choices",
                "impact",
                "controlScope",
                "adjusted",
                "prompt",
                "riskPrompts",
            ):
                self.assertNotIn('"' + field + '":', public)
            # Portfolio counts of high-risk issues are public, grading boundaries are not.
            for cfg in [detail["riskConfig"], s.overview()["policies"]["batches"][0]["riskConfig"]]:
                self.assertEqual(set(cfg), {"source", "period", "model", "warning"})
            for cmd in ("risk-settings", "risk-prompts"):
                with self.assertRaises(UserError):
                    s.route(cmd, {})
            report = s.store.file(s.route("matrix-report", dict(id=ref))["id"])["text"]
            self.assertNotRegex(
                public + report, r"分界分|综合分|风险阈值|判级阈值|风险评分|评级权重|提示词|\d+ *分(?!钟|行)"
            )
            self.assertEqual(detail["focusSummary"]["featured"], ["G-002", "G-003"])
            self.assertIn("需处理 2 项，建议关注 1 项", report)
            self.assertEqual(sum(len(r["tasks"]) for r in detail["rows"]), 5)
            self.assertEqual(detail["rows"][3]["tasks"], [])
            self.assertEqual(len(portfolio.detail(s.store.state, ref)["rows"]), 6)
            self.assertIn("score", s.store.state["matrix"][ref]["rows"][1]["risk"])
