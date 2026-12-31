"""只用离线测试模型，验证解读任务的自动续读与停机边界。"""
from collections import Counter
from threading import Event
import unittest

from workbench.continuation import MAX_EXTRA, collect
from workbench.inference import RecoverableReply
from workbench.reading import analyze_batch
from workbench.tests.test_reading import ExampleAI, sample
from workbench.tests.test_synthesis import FakeAI, example
from workbench.synthesis import synthesize
from workbench.util import UserError
from unittest.mock import patch


def make_case(n):
    reg = dict(title="练习", number="", version="初稿", issuer="", status="", prefix="",
               parts=[dict(sid=f"S{i}", text=text, path=f"第{i}条", kind="条款", refs=[])
                      for i, text in enumerate(sample(n).splitlines(), 1)])
    return dict(reg=reg, role="商业银行", scope="", day="2026-01-01", automatic=True, readAttempt=1)


class Continuation(unittest.TestCase):
    def setUp(self):
        self.ai = ExampleAI()
        self.stop = Event()
        self.progress, self.kept = [], {}
        self.calls = Counter()

    def run_case(self, case, change):
        def response(job):
            ids = [p["sid"] for p in job["input"]["rows"]]
            self.calls.update(ids)
            return change(job, ids)
        self.ai.chat = response
        return collect(case, self.kept, lambda b: analyze_batch(self.ai, b, self.stop),
                       self.stop, lambda _, **state: self.progress.append(state))

    def test_no_click_shrink_then_single_only_remaining(self):
        def change(job, ids):
            answer = self.ai.response(job)
            answer["rows"] = [r for r in answer["rows"] if
                              (r["sid"] not in ("S1", "S2", "S3", "S4", "S5")
                               or self.calls[r["sid"]] >= (3 if r["sid"] == "S2" else 2))]
            return answer
        logs = self.run_case(make_case(8), change)
        self.assertEqual([len(b["ids"]) for b in logs], [8, 5, 1])
        self.assertEqual(logs[-1]["ids"], ["S2"])
        self.assertEqual(self.progress[-1]["autoCalls"], 2)
        self.assertTrue(all(g["status"]=="适用" for g in self.kept.values()))
        self.assertEqual(self.calls["S6"], 1)

    def test_omitted_heading_can_have_zero_actions(self):
        case = make_case(1)
        case["reg"]["parts"][0]["text"] = "第一章 总则"
        def change(job, ids):
            if self.calls["S1"] == 1:
                return {"rows":[]}
            return {"rows":[dict(sid="S1",scope="参考",reason="仅标题",items=[])]}
        self.run_case(case, change)
        self.assertEqual(self.kept["S1"]["status"], "参考")
        self.assertFalse(self.kept["S1"]["items"])

    def test_malformed_batch_repaired_in_smaller_requests(self):
        def change(job, ids):
            if len(ids)>5:
                raise RecoverableReply("模型回复过长被截断。")
            return self.ai.response(job)
        self.run_case(make_case(7), change)
        self.assertEqual(self.progress[-1]["autoCalls"],2)
        self.assertEqual(len(self.kept),7)
        self.assertFalse(self.progress[-1]["rejected"])

    def test_do_not_erase_failed_duty(self):
        def change(job, ids):
            if self.calls["S1"] == 1:
                return {"rows":[]}
            return {"rows":[dict(sid="S1",scope="参考",reason="试图规避核验",items=[])]}
        self.run_case(make_case(1), change)
        self.assertEqual(self.kept["S1"]["status"],"失败")
        self.assertEqual(self.calls["S1"],3)

    def test_stop_during_recovery(self):
        def change(job, ids):
            if self.calls["S1"]==2:
                self.stop.set()
            return {"rows":[]}
        self.run_case(make_case(3), change)
        self.assertEqual(sum(self.calls.values()),4)

    def test_authentication_failure_has_no_retries(self):
        def change(*_):
            raise UserError("模型服务返回 401。")
        with self.assertRaisesRegex(UserError, "401"):
            self.run_case(make_case(1), change)
        self.assertEqual(self.calls["S1"], 1)

    def test_permanent_errors_have_a_total_budget(self):
        self.run_case(make_case(15), lambda *_: {"rows":[]})
        self.assertEqual(self.progress[-1]["autoCalls"],MAX_EXTRA)
        self.assertLessEqual(max(self.calls.values()),3)

    def test_reuse_validated_batches_without_sending_old_answers(self):
        draft = {}
        model = FakeAI()
        def unstable(job):
            if job["input"].get("stage")=="synthesis" and job["input"]["groups"][0]["key"]=="T2":
                raise UserError("中断")
            return FakeAI.chat(model,job)
        model.chat = unstable
        with patch("workbench.synthesis.PER_BATCH",1):
            with self.assertRaisesRegex(UserError, "中断"):
                synthesize(example(),model,self.stop,save=draft.update)
            self.assertEqual(list(draft["valid"]), ["T1"])
            resume=FakeAI()
            groups=synthesize(example(),resume,self.stop,draft=draft)
            self.assertEqual(len(groups),2)
            self.assertEqual(len(resume.requests),1)
            self.assertEqual(resume.requests[0]["input"]["groups"][0]["key"],"T2")
