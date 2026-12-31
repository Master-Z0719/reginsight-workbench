"""已保存的上传文本比较不能在解读导出或问答中变成正式覆盖结论。"""

import unittest
from copy import deepcopy
from io import BytesIO
from zipfile import ZipFile

from workbench import assistant, registry
from workbench.portable import CATALOG
from workbench.tests import test_portfolio


class TextComparisonExports(unittest.TestCase):
    def setUp(self):
        fx = test_portfolio.PortfolioFlow()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        self.store, self.ext = fx.s.store, fx.ext
        self.batch = fx.match([fx.upload("一", "待核实")])

    def test_newer_empty_batch_does_not_hide_text_comparison(self):
        matrix = self.store.state["matrix"]
        empty = deepcopy(matrix[self.batch["id"]])
        empty.update(id="oldEmpty", created="2099-01-01", textOnly=False)
        for row in empty["rows"]:
            row.pop("textStatus")
            row.pop("textLevel")
            row.update(status="待补证", current="", gap="", reason="", advice="", evidence=[])
        matrix[empty["id"]] = empty
        with ZipFile(BytesIO(registry.batch_export(self.store, {"ids": [self.ext]}))) as z:
            index = z.read(CATALOG).decode()
            html = z.read(next(k for k in z.namelist() if k != CATALOG)).decode()
        for output in (index, html):
            self.assertIn("文本差异 1 项", output)
            self.assertIn("不计入正式覆盖率", output)
            self.assertNotIn("已识别差异", output)
        self.assertIn(self.batch["id"], html)
        self.assertNotIn("oldEmpty", html)
        row = self.batch["rows"][0]
        for field in ("部分覆盖", "文本差异风险", "高", row["current"], row["gap"], row["reason"],
                      row["advice"], row["evidence"][0]["quote"]):
            self.assertIn(field, html)

    def test_chat_keeps_text_evidence_separate(self):
        q, records, rows, follow = assistant.request_scope(self.store, dict(
            module="gaps", ids=[self.batch["id"]], question="这批制度有哪些差异？"))
        result = assistant.local_reply(q, records, rows)
        self.assertIn("文本对照", result["answer"])
        self.assertIn("现行制度覆盖待补证", result["answer"])
        request, = assistant.conversation(q, rows, follow)
        self.assertIn("不将文本结果计入正式覆盖率", request["instruction"])
        evidence, = request["input"]["evidence"]
        self.assertIn("部分覆盖", evidence["loc"])
        self.assertIn("文本差异风险 高", evidence["text"])
        self.assertIn(self.batch["rows"][0]["evidence"][0]["quote"], evidence["text"])
