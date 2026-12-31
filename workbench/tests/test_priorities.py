"""单文件、按原章归纳的模型输入输出与断点测试。离线运行。"""
import copy
import unittest
from threading import Event

from workbench.brief import consolidate, document_sections, LAYOUT
from workbench.synthesis import _records, focus_titles, synthesize
from workbench.thematic import build_analysis, view, exported
from workbench.tests.test_synthesis import FakeAI, POINTS, SECRET, example
from workbench.util import UserError


def document(count=8):
    case = example([POINTS[1]] * count)
    for i, part in enumerate(case["reg"]["parts"]):
        part["chapter"] = "第一章 总则" if i < count // 2 else "第二章 日常职责"
    return case


class Model(FakeAI):
    def chat(self, batch):
        data = batch["input"]
        if data["stage"] == "consolidate":
            self.requests.append(copy.deepcopy(batch))
            title = "交易凭证完整性" if data["chapter"] == "第一章 总则" else "业务记录可追溯性"
            return dict(groups=[dict(title=title, ids=[u["id"] for u in data["units"]])])
        if data["stage"] == "priorities":
            self.requests.append(copy.deepcopy(batch))
            return dict(groups=[
                dict(key="T2", title="业务过程追溯", takeaway="缺少记录时很难核实办理经过，归档后可以查清每笔交易。"),
                dict(key="T1", title="凭证完整性", takeaway="交易缺少必要的凭证，就很难保护当事人的合法权益。"),
            ])
        return super().chat(batch)


class Priorities(unittest.TestCase):
    def test_group_by_real_source_chapter_then_rewrite_in_context(self):
        c, ai = document(), Model()
        groups = synthesize(c, ai, Event())
        self.assertEqual([len(g["ids"]) for g in groups], [4, 4])
        original = copy.deepcopy(groups)
        refined = focus_titles(c, groups, ai, Event(), None)
        self.assertEqual(groups, original)
        self.assertEqual([g["title"] for g in refined], ["凭证完整性", "业务过程追溯"])
        self.assertEqual([g["ids"] for g in refined], [g["ids"] for g in groups])
        self.assertNotIn(SECRET, str(ai.requests))
        self.assertNotIn("C001.01", str(ai.requests))
        doc = dict(themeAnalysis=build_analysis(c, refined, "测试"))
        data = view(doc, c)
        self.assertTrue(data["compact"])
        self.assertEqual([x["total"] for x in data["chapters"]], [1, 1])
        self.assertEqual(data["groups"][1]["chapter"], "第二章 日常职责")
        html = exported(doc, c)
        self.assertIn("第二章 日常职责", html)
        self.assertIn(refined[0]["takeaway"], html)
        self.assertEqual(html.count('class="dimension"'), 10)

    def test_partial_plan_previous_version_and_new_counts_do_not_mix(self):
        c, ai = document(), Model()
        draft = {}
        groups = synthesize(c, ai, Event(), save=draft.update)
        saved = build_analysis(c, groups, "测试")
        draft = dict(draft, layout=LAYOUT, signature=saved["signature"], model="测试")
        del draft["valid"]["T1"]
        doc = dict(themeDraft=draft)
        partial = view(doc, c)
        self.assertEqual((partial["pending"], partial["total"]), (1, 2))
        self.assertEqual(partial["groups"][0]["chapter"], "第二章 日常职责")
        self.assertEqual([ch["total"] for ch in partial["chapters"]], [1, 1])
        doc["themeAnalysis"] = saved
        self.assertEqual(view(doc, c)["reworking"]["completed"], 1)
        self.assertEqual(len(view(doc, c)["groups"]), 2)

    def test_retry_preserves_finished_chapters(self):
        c, ai = document(), Model()
        old = ai.chat
        draft = {}
        def interrupt(job):
            if job["input"].get("chapter") == "第二章 日常职责":
                raise UserError("网络中断")
            return old(job)
        ai.chat = interrupt
        with self.assertRaisesRegex(UserError, "网络中断"):
            synthesize(c, ai, Event(), save=draft.update)
        self.assertEqual(list(draft["sections"]), ["第一章 总则"])
        resumed = Model()
        groups = synthesize(c, resumed, Event(), draft=draft)
        self.assertEqual([q["input"]["stage"] for q in resumed.requests], ["consolidate", "synthesis"])
        self.assertEqual(sum(len(g["ids"]) for g in groups), 8)

    def test_model_must_resolve_every_unit_exactly_once(self):
        c = example([POINTS[1]] * 8)
        records, origins = _records(c)
        raw = {f"主题第{i}组": [row] for i, row in records.items()}
        calls = []
        def ask(prompt, payload, msg):
            calls.append(payload)
            if len(calls)==1:
                return [dict(title="缺项的分组", ids=["1","1"])]
            return [dict(title="归档凭证复核", ids=[1,3,5,7]), dict(title="档案移交责任", ids=[8,6,4,2])]
        out = consolidate(c, raw, origins, ask)
        self.assertEqual(len(calls), 2)
        self.assertEqual([r["id"] for r in out["档案移交责任"]], ["2","4","6","8"])
        bad = lambda *args: [dict(title="所有事项", ids=list(records))]
        with self.assertRaises(UserError):
            consolidate(c, raw, origins, bad)

    def test_one_article_can_have_multiple_points_and_one_point_can_cross_articles(self):
        c = document(40)
        c["reg"]["parts"][1]["path"] = c["reg"]["parts"][0]["path"]
        records, origins = _records(c)
        raw = {f"主题第{i}组": [row] for i, row in records.items()}
        def ask(prompt, payload, msg):
            prefix = payload["chapter"][-2:]
            ids = [u["id"] for u in payload["units"]]
            return [dict(title=prefix+"资料核对",ids=ids[::2]),dict(title=prefix+"凭证保存",ids=ids[1::2])]
        out = consolidate(c, raw, origins, ask)
        self.assertEqual(len(out), 4)
        self.assertEqual([rows[0]["article"] for rows in list(out.values())[:2]], ["第1条", "第1条"])
        self.assertEqual({r["id"] for rows in out.values() for r in rows},set(records))
        _, by_id = document_sections(c)
        for rows in out.values():
            self.assertEqual(len({by_id[origins[r["id"]]] for r in rows}),1)

    def test_bad_summary_field_does_not_remove_good_titles_or_five_dimensions(self):
        c, ai = document(), Model()
        groups = synthesize(c, ai, Event())
        ai.chat = lambda _: dict(groups=[dict(key="T1", title="交易证据留存", takeaway="必须在5个工作日内报送所有交易记录。")])
        refined = focus_titles(c, groups, ai, Event(), None)
        self.assertEqual(refined[0]["title"], "交易证据留存")
        self.assertNotIn("takeaway", refined[0])
        self.assertEqual(refined[0]["detail"], groups[0]["detail"])
        self.assertEqual(refined[1], groups[1])
