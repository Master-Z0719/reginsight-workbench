"""历史主题、原文引用和解读报告的字段一致性。"""
import copy
import unittest

from workbench.dimensions import complete, enrich
from workbench.synthesis import _records
from workbench.thematic import exported, fingerprint
from workbench.tests.test_synthesis import analysis, example, ARCHIVE


class ReadingFields(unittest.TestCase):
    def setUp(self):
        self.case = example()
        self.group = dict(
            title="保管和报送档案", tags=["留档"], ids=["C001.01", "C002.01", "C003.01"],
            intent="保存证据", risk="难以还原记录", level="中", requirement="报送并留存",
            subject="合规及业务部门", operation="登记资料。留存凭证。", inspection="检查回执",
        )
        self.data = dict(source="ai", model="测试", signature=fingerprint(self.case), groups=[self.group])

    def test_legacy_ai_summary_is_shown_without_filling_from_tasks(self):
        before = copy.deepcopy(self.data)
        g = enrich(self.data, self.case)["groups"][0]
        self.assertEqual(g, before["groups"][0])
        self.assertNotIn("detail", g)
        html = exported(dict(themeAnalysis=self.data), self.case)
        self.assertEqual(html.count('class="dimension"'), 5)
        for key in ("intent", "risk", "requirement", "subject", "operation", "inspection"):
            self.assertIn(g[key], html)
        for invented in ("五个工作日", "两个工作日", "豁免对象", "步骤 1", "控制点"):
            self.assertNotIn(invented, html)
        self.assertEqual(self.data, before)

    def test_no_ai_themes_stays_empty_even_with_task_data(self):
        blank = dict(source="ai", groups=[])
        self.assertEqual(enrich(blank, self.case), blank)
        self.assertEqual(exported({}, self.case), "")

    def test_source_context_is_restricted_to_same_article(self):
        case = example([("达到前款标准时需重新认定。", "重认", "", "")])
        self.group["ids"] = ["C001.01"]
        case["reg"]["parts"][0]["path"] = "第七条 分段"
        first = dict(sid="start", path="第七条", text="本类累计达到资本的5%时属于重大交易。")
        case["reg"]["parts"].insert(0, first)
        row = _records(case)[0]["1"]
        self.assertEqual(row["priorQuote"], first["text"])
        self.assertEqual(enrich(self.data, case)["groups"][0]["standards"][0]["text"], first["text"])
        first["path"] = "第六条"
        self.assertNotIn("priorQuote", _records(case)[0]["1"])
        self.assertNotIn("standards", enrich(self.data, case)["groups"][0])

    def test_detail_validated_and_exported_safely(self):
        d = analysis(dict(title=ARCHIVE, key="T1"))["detail"]
        self.assertTrue(complete(d))
        self.assertFalse(complete(dict(d, steps=["收集", "收集。"])))
        self.assertFalse(complete(dict(d, method=" ")))
        d["method"] = "核查<img>材料"
        self.group["detail"] = d
        html = exported(dict(themeAnalysis=self.data), self.case)
        self.assertEqual(html.count('class="dimension"'), 5)
        for field in ["原文条号", "类型", "时限", "间接适用机构", "豁免对象", "步骤 2", "潜在违规表现", "检查方法"]:
            self.assertIn(f"<dt>{field}</dt>", html)
        self.assertIn("核查&lt;img&gt;材料", html)
        self.assertNotIn("核查<img>", html)
        self.assertNotIn("字段预览", html)
