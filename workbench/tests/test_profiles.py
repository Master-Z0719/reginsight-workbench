"""首轮概览字段异常不丢弃同一份文件的有效解读。仅使用虚构文本。"""
import unittest

from workbench.reading import profile_for, initial_input
from workbench.util import UserError


class Profiles(unittest.TestCase):
    def setUp(self):
        self.definition = "依法登记并开展业务的" + "各类机构、" * 20 + "公益组织"
        txt = "本公告所称参与机构，是指" + self.definition + "。"
        self.parts = [dict(sid="T1", path="第一条", text=txt, loc="第一页")]
        self.doc = dict(text=txt, topic="测试业务")
        self.answer = dict(role="参与机构", topic="登记", scope="办理登记", summary="参与机构办理登记。")
        self.request = initial_input(self.doc, self.parts)

    def parse(self, **fields):
        return profile_for(self.doc, self.parts, {**self.answer, **fields}, self.request)

    def test_meeting_is_not_publication_and_explicit_commencement_is_recoverable(self):
        self.doc["text"] += "（2024年6月2日示例机构第5次会议审议通过）本办法自2024年7月1日起施行。"
        profile = self.parse(date="2024-06-02")
        self.assertEqual(profile["date"], "")
        self.assertEqual(profile["effective"], "2024-07-01")
        self.doc["text"] += "本办法自2024年8月1日起施行。"
        self.assertEqual(self.parse()["effective"], "")

    def test_profile_instructions_and_exact_long_definition(self):
        for limit in ("100字", "240字", "600字"):
            self.assertIn(limit, self.request["instruction"])
        g = self.parse(role=self.definition)
        self.assertEqual(g["role"], "参与机构")
        self.assertEqual(g["roleFull"], self.definition)
        self.assertIn("100 字", g["warnings"][0])
        self.assertEqual(self.parse(role="甲"*100)["role"], "甲"*100)

    def test_no_implicit_narrowing_or_silent_truncation(self):
        for raw in (None, ["机构", 2], self.definition+"和自然人", "甲"*101, {}, "未提及", "\x01"):
            with self.subTest(raw=raw):
                g = self.parse(role=raw)
                self.assertEqual(g["role"], "主体待核实")
                self.assertEqual(g["topic"], "登记")
                self.assertTrue(g["warnings"])
        long_scope = "业务"*120 + "除外"
        g = self.parse(scope=long_scope, summary="文"*600 + "除外。")
        self.assertEqual(g["scopeFull"], long_scope)
        self.assertFalse(g["scope"])
        self.assertTrue(g["summary"].endswith("除外。"))

    def test_mixed_types_and_fallback(self):
        g = self.parse(role=["主体甲", "主体乙","主体甲"], topic=None, summary={})
        self.assertEqual(g["role"], "主体甲、主体乙")
        self.assertEqual(g["topic"], "测试业务")
        self.assertEqual(g["summary"], "")
        self.assertEqual(len(g["warnings"]), 2)
        self.assertFalse(self.parse()["warnings"])
        nested = profile_for(self.doc, self.parts, {"profile": self.answer}, self.request)
        self.assertEqual(nested["role"], self.answer["role"])

    def test_unusable_response_does_not_trigger_more_calls(self):
        for value in (None, {}, {"title":"空"}, {"role": "未知", "summary": {}}):
            with self.subTest(raw=value), self.assertRaises(UserError):
                profile_for(self.doc, self.parts, value, self.request)

    def test_signature_is_not_a_publication_date(self):
        self.doc.update(text=self.doc["text"]+"自发布之日起施行。\n2022年3月8日", packInfo={"signed":"2022-03-08"})
        g = self.parse(date="2022-03-08", effective="2022-03-08")
        self.assertFalse(g["date"] or g["effective"])
