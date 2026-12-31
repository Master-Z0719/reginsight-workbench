"""只用虚构原文和模型回包，走真实的漏项识别与复算流程。"""
import tempfile
import time
import unittest
from threading import Barrier, Event

from workbench.assurance import assess
from workbench.auto_audit import run, _audit_replies
from workbench.inference import parse_extracted
from workbench.studio import Studio
from workbench.tests.test_thematic import ThemeModel
from workbench.util import UserError


TEXT = "第一条 商业银行应当保存客户资料，并应当向监管机构报告处理情况。"
REPORT = "向监管机构报告处理情况"


def example(merged=False):
    part = dict(sid="C001", text=TEXT, kind="条文", path="第一条")
    reg = dict(id="D001", title="样例办法", version="V1", parts=[part], count=1)
    item = dict(task="保存客户资料", quote="商业银行应当保存客户资料", subject="商业银行")
    if merged:
        item.update(task="保存客户资料并" + REPORT, quote=TEXT)
    group = parse_extracted(part, dict(scope="适用", reason="直接适用于商业银行", items=[item]))
    return assess(dict(reg=reg, role="商业银行", day="2026-06-30", matches=[], coverage=[group]))


def addition(quote=REPORT):
    return dict(kind="added", ids=[], reason="原有要求仅写明保存资料，未提及报告处理情况。",
                quote=quote, item=dict(task=REPORT, quote=quote, subject="商业银行", target="处理情况",
                                       action="报告", intent="使监管机构了解处理结果", risk="信息缺失",
                                       operation="整理处理情况并报告", inspection="核实报告记录",
                                       tags=["监管报告"], priority="一般"))


class Model:
    model = "test-double"

    def __init__(self, answer):
        self.answer = answer
        self.calls = 0

    def chat(self, batch):
        self.calls += 1
        if self.answer is None:
            raise UserError("模型服务暂不可用。")
        return dict(rows=[dict(self.answer, key=check["key"]) for part in batch["input"]["rows"]
                          for check in part["checks"]])


class AutoAuditTest(unittest.TestCase):
    def test_parallel_audit_keeps_completed_batches_and_stops_on_failure(self):
        gate = Barrier(3, timeout=3)
        calls = []

        class Concurrent:
            fast_reading = True

            def chat(self, batch):
                i = batch["input"]["rows"][0]
                calls.append(i)
                gate.wait()
                if i == 1:
                    raise UserError("暂不可用", 503)
                return dict(rows=[i])

        results = list(_audit_replies(example(), Concurrent(), Event(),
                                      [[1], [2], [3], [4]], 0, lambda n: None))
        self.assertEqual(sorted(calls), [1, 2, 3])
        self.assertEqual(sorted(r["rows"][0] for _, r in results[:-1]), [2, 3])
        self.assertIsInstance(results[-1][1], UserError)

    def test_add_missing_once_without_signing_for_a_person(self):
        case, ai = example(), Model(addition())
        self.assertEqual(case["audit"]["missing"], 1)
        summary = run(case, ai, Event(), lambda _: None)
        self.assertEqual((summary["total"], summary["added"], summary["unresolved"]), (1, 1, 0))
        assess(case)
        calls = ai.calls
        run(case, ai, Event(), lambda _: None)
        self.assertEqual(ai.calls, calls)
        group = case["coverage"][0]
        self.assertEqual([t["task"] for t in group["items"]], ["保存客户资料", REPORT])
        self.assertEqual(len({t["id"] for t in group["items"]}), 2)
        self.assertEqual((case["audit"]["missing"], case["audit"]["approved"], case["audit"]["checked"]),
                         (0, 0, 0))
        self.assertNotEqual(group.get("decision"), "confirmed")
        self.assertFalse(group.get("reviewer"))
        self.assertFalse(group.get("acknowledged"))

    def test_combined_requirement_is_covered_until_edited(self):
        case = example(merged=True)
        self.assertEqual(case["audit"]["missing"], 1)
        ai = Model(dict(kind="covered", quote=TEXT, ids=["C001.01"],
                        reason="已在同一项中同时明确资料保存和报告处理情况两项动作。"))
        summary = run(case, ai, Event(), lambda _: None)
        self.assertEqual(summary["covered"], 1)
        assess(case)
        self.assertEqual((case["audit"]["missing"], case["audit"]["tasks"]), (0, 1))
        case["coverage"][0]["items"][0]["task"] = REPORT
        assess(case)
        self.assertEqual(case["audit"]["missing"], 1)

    def test_partial_reply_retries_only_unresolved_checks(self):
        case = example()
        case["reg"]["parts"][0]["text"] += "商业银行应当记录客户投诉。"
        requests = []

        class Partial(Model):
            def chat(self, batch):
                checks = batch["input"]["rows"][0]["checks"]
                requests.append([check["task"] for check in checks])
                return dict(rows=[dict(addition(), key=check["key"]) for check in checks
                                  if REPORT in check["task"]])

        result = run(case, Partial(None), Event(), lambda _: None)
        self.assertEqual(len(requests[0]), 2)
        self.assertGreater(len(requests), 1)
        for retry in requests[1:]:
            self.assertEqual(len(retry), 1)
            self.assertIn("记录客户投诉", retry[0])
        self.assertEqual((result["state"], result["added"], result["unresolved"]), ("partial", 1, 1))

    def test_existing_human_decisions_are_preserved(self):
        case, ai = example(), Model(addition())
        group = case["coverage"][0]
        group.update(decision="confirmed", reviewer="甲", acknowledged=True)
        group["items"][0]["selected"] = True
        run(case, ai, Event(), lambda _: None)
        self.assertEqual(ai.calls, 0)
        self.assertEqual((group["reviewer"], group["decision"]), ("甲", "confirmed"))
        self.assertEqual((case["audit"]["tasks"], case["audit"]["approved"]), (1, 1))

    def test_invalid_or_inconclusive_reply_leaves_gap_visible(self):
        for answer in (addition("限五日内向监管机构报告处理情况"),
                       dict(kind="covered", quote=TEXT, ids=["C999.01"], reason="已在另一项中说明。"),
                       dict(kind="uncertain", quote=TEXT, ids=[], reason="尚不能确认是否已经报告。"),
                       None):
            with self.subTest(answer=answer):
                case = example()
                run(case, Model(answer), Event(), lambda _: None)
                assess(case)
                self.assertEqual((case["audit"]["missing"], case["audit"]["tasks"]), (1, 1))

    def test_model_verdict_alone_cannot_clear_unsupported_deadline(self):
        case = example()
        case["coverage"][0]["items"][0]["deadline"] = "30天内"
        assess(case)
        self.assertTrue(case["audit"]["blocked"])
        ai = Model(dict(kind="verified", quote=TEXT, reason="已核对时限，无需更改。", ids=["C001.01"]))
        run(case, ai, Event(), lambda _: None)
        assess(case)
        self.assertTrue(case["audit"]["blocked"])


class PipelineModel(ThemeModel):
    def response(self, batch):
        data = batch["input"]
        if data.get("stage") == "auto-audit":
            return dict(rows=[dict(addition(), key=check["key"]) for part in data["rows"]
                              for check in part["checks"] if check["kind"] == "疑似漏项"])
        if data.get("stage") in ("outline", "synthesis") or "excerpts" in data:
            return super().response(batch)
        return dict(rows=[dict(sid=p["sid"], scope="适用", reason="直接适用",
                               items=[dict(subject="商业银行", task="保存客户资料",
                                           quote="商业银行应当保存客户资料")])
                          for p in data["rows"]])


class AuditFlow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.studio = Studio(tmp.name)
        self.model = self.studio.provider = PipelineModel()

    def wait(self):
        end = time.monotonic() + 6
        while self.studio.busy() and time.monotonic() < end:
            time.sleep(0.01)
        self.assertFalse(self.studio.busy())
        return self.studio.route("reading-detail", dict(id=self.ref))

    def read(self, enable):
        self.ref = self.studio.route("interpret", dict(files=[dict(text=TEXT)], consent=True,
                                     generation=self.model.eid, synthesis=True, autoAudit=enable))["ids"][0]
        return self.wait()

    def test_import_audits_before_synthesis(self):
        d = self.read(True)
        stages = [b["input"].get("stage") for b in self.model.requests]
        self.assertLess(stages.index("auto-audit"), stages.index("outline"))
        self.assertEqual(d["reading"]["autoAudit"]["added"], 1)
        self.assertEqual(len(d["themes"]["groups"][0]["ids"]), 2)
        self.assertEqual(d["review"]["checked"], 0)

    def test_existing_document_only_and_stale_request_rejected(self):
        d = self.read(False)
        args = dict(id=self.ref, consent=True, generation=self.model.eid, record=d["record"], rev=d["rev"])
        self.model.requests.clear()
        for change in (dict(consent=False), dict(generation="expired"), dict(record="other"), dict(rev=0)):
            with self.assertRaises(UserError):
                self.studio.route("auto-audit", dict(args, **change))
        self.assertEqual(self.model.requests, [])
        self.studio.route("auto-audit", args)
        updated = self.wait()
        self.assertEqual(updated["reading"]["autoAudit"]["added"], 1)
        self.assertEqual(updated["reading"]["obligations"], 2)
        self.assertEqual(len(updated["themes"]["groups"][0]["ids"]), 2)
        self.assertEqual(self.model.requests[0]["input"]["stage"], "auto-audit")
        with self.assertRaises(UserError):
            self.studio.route("auto-audit", args)
