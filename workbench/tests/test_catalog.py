"""仅用虚构原文和本机模型替身验证条款目录、续做和事实提取。"""
import unittest
from copy import deepcopy
from threading import Event
from unittest.mock import Mock

from workbench.inference import Provider, extract_plan
from workbench.reading import analyze_batch
from workbench.synthesis import synthesize
from workbench.thematic import build_analysis, exported, fingerprint, view
from workbench.util import UserError
from workbench.tests.test_synthesis import ARCHIVE, POINTS, REPORT, FakeAI, example


class CatalogTests(unittest.TestCase):
    def test_failed_parallel_batch_does_not_discard_inflight_success(self):
        class BusyModel(FakeAI):
            fast_reading = True

            def chat(self, batch):
                data = batch["input"]
                if data["stage"] == "synthesis" and data["groups"][0]["key"] == "T1":
                    raise UserError("模型暂不可用", 503)
                return super().chat(batch)

        draft = {}
        with self.assertRaisesRegex(UserError, "模型暂不可用"):
            synthesize(example(), BusyModel(), Event(), save=draft.update)
        self.assertEqual(list(draft["valid"]), ["T2"])
        retry = FakeAI()
        result = synthesize(example(), retry, Event(), draft=draft)
        self.assertEqual(len(result), 2)
        self.assertEqual(len(retry.requests), 1)
        self.assertEqual([g["key"] for g in retry.requests[0]["input"]["groups"]], ["T1"])

    def test_original_order_and_read_only_legacy_numbering(self):
        case = example()
        # 替身将提纲和五维结果都逆序返回；首条与第三条是同一业务重点。
        rows = synthesize(case, FakeAI(), Event())
        saved = build_analysis(case, rows, "test")
        legacy = dict(saved, groups=[{k: v for k, v in g.items() if k != "code"} for g in rows])
        before = deepcopy(legacy)
        for record in (saved, legacy):
            groups = view(dict(themeAnalysis=record), case)["groups"]
            self.assertEqual([(g["code"], g["title"], g["ids"]) for g in groups], [
                ("R-001", REPORT, ["C001.01", "C003.01"]),
                ("R-002", ARCHIVE, ["C002.01"]),
            ])
            self.assertEqual([g["code"] for g in groups if g["level"] == "中"], ["R-002"])
        self.assertEqual(legacy, before)

    def test_renamed_groups_keep_codes_when_reordered(self):
        case = example()
        rows = synthesize(case, FakeAI(), Event())
        old = build_analysis(case, rows, "test")["groups"]
        reordered = [dict(rows[1], title="交易档案留存"),
                     dict(rows[0], title="交易变更报送", ids=list(reversed(rows[0]["ids"])))]
        new = build_analysis(case, reordered, "test", previous=old)
        self.assertEqual([g["code"] for g in new["groups"]], ["R-002", "R-001"])
        html = exported(dict(themeAnalysis=new), case)
        self.assertIn("R-002　交易档案留存", html)
        self.assertIn("R-001　交易变更报送", html)

    def test_parallel_out_of_order_checkpoint_and_resume(self):
        case, ready, partial = example(), Event(), {}

        class ParallelModel(FakeAI):
            fast_reading = Provider("https://api.deepseek.com/chat/completions", "deepseek-v4-pro", "").fast_reading

            def chat(self, batch):
                data = batch["input"]
                if data["stage"] == "synthesis" and data["groups"][0]["key"] == "T1":
                    if not ready.wait(3):
                        raise AssertionError("第二条应能独立完成并保存")
                return super().chat(batch)

        def save(draft):
            if set(draft.get("valid", {})) == {"T2"}:
                partial.update(deepcopy(draft), signature=fingerprint(case), model="test")
                ready.set()

        final = synthesize(case, ParallelModel(), Event(), save=save)
        doc = dict(themeDraft=partial)
        preview = view(doc, case)
        self.assertEqual((preview["pending"], preview["total"]), (1, 2))
        self.assertEqual([g["code"] for g in preview["groups"]], ["R-002"])
        self.assertNotIn("R-001", exported(doc, case))
        retry = FakeAI()
        resumed = synthesize(case, retry, Event(), draft=partial)
        self.assertEqual(len(retry.requests), 1)
        self.assertEqual([g["key"] for g in retry.requests[0]["input"]["groups"]], ["T1"])
        self.assertEqual(resumed, final)
        self.assertEqual([g["title"] for g in final], [REPORT, ARCHIVE])
        self.assertEqual([g["code"] for g in build_analysis(case, resumed, "test")["groups"]],
                         ["R-001", "R-002"])

    def test_catalog_evidence_needs_facts_and_quote_but_no_per_action_interpretation(self):
        case = example(POINTS[:1])
        case.update(day="2026-01-01", automatic=True, catalogOnly=True)
        case["reg"].update(number="", issuer="", version="1", status="现行", prefix="")
        case["reg"]["parts"][0].update(kind="条文", refs=[])
        batch, = extract_plan(case)
        self.assertTrue(batch["evidenceOnly"])
        for field in ("intent", "operation", "inspection", "risk", "tags"):
            self.assertNotIn(field, batch["instruction"])
        quote, task, condition, deadline = POINTS[0]
        facts = dict(quote=quote, task=task, subject="合规部门", condition=condition, deadline=deadline)
        provider = Mock()
        provider.chat.return_value = dict(rows=[dict(sid="C001", scope="适用", reason="直接适用", items=[facts])])
        group, = analyze_batch(provider, batch, Event())
        self.assertFalse(group.get("errors"))
        self.assertEqual(group["items"][0]["deadline"], deadline)
        facts["quote"] = "虚构引文不应通过"
        rejected, = analyze_batch(provider, batch, Event())
        self.assertEqual(rejected["status"], "失败")
