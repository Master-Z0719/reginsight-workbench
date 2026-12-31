"""在临时工作区用虚构数据验证外规自动核对报告。"""

import unittest
from copy import deepcopy
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

from workbench.portable import CATALOG, overview
from workbench.registry import batch_export
from workbench.tests import test_review, test_thematic


class AutoAuditExportTest(unittest.TestCase):
    def test_report_preserves_evidence_and_open_issues(self):
        fixture = test_review.ReviewTest()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        doc_id = fixture.add()
        store = SimpleNamespace(state=deepcopy(fixture.app.store.state))
        reading = store.state["files"][doc_id]["reading"]
        group = store.state["cases"][reading["record"]]["coverage"][0]
        item = group["items"][0]
        item["task"] = "原子动作占位"
        item["reading"] = dict(operation="底层操作步骤占位")
        group["aiAudit"] = dict(rows=[
            dict(
                kind="covered", source=dict(task="保存材料"), ids=[item["id"]],
                quote="演练原句", reason="已有要求包含 <材料>", model="离线模型",
            ),
            dict(
                kind="verified", source=dict(message="适用范围不完整"),
                ids=[], reason="原句明确列出例外", support="关联原句", model="离线模型",
            ),
        ])
        group["audit"].update(open=True, lost=[dict(task="说明办理时间", quote="未确认的时限")])
        group["audit"]["notes"].append(
            dict(kind="时限待核", message="时限与原句不一致", evidence="另有约定的情形除外")
        )
        reading["autoAudit"] = dict(
            state="partial", total=2, checked=1, covered=1, added=0, excluded=0,
            unresolved=1, verified=1, issues=3, message="核对未完成 <script>",
        )
        with ZipFile(BytesIO(batch_export(store, dict(ids=[doc_id])))) as archive:
            index = archive.read(CATALOG).decode()
            html = archive.read(next(name for name in archive.namelist() if name != CATALOG)).decode()
        for output in (index, html):
            self.assertIn("已核对疑似漏项 1/2 项", output)
            self.assertIn("未解决的其他校验提示 3 条", output)
            self.assertIn("其他校验提示已核实 1 条", output)
            self.assertIn("仍有疑问 1 项", output)
            self.assertNotIn("人工确认", output)
            self.assertNotIn("AI 自动核对完成", output)
        for expected in (
            "核对未完成 &lt;script&gt;", "已有要求包含 &lt;材料&gt;", "演练原句",
            "条款目录尚未生成", "离线模型", "说明办理时间", "未确认的时限",
            "适用范围不完整", "关联原句", "原句明确列出例外", "另有约定的情形除外",
        ):
            self.assertIn(expected, html)
        self.assertNotIn(item["id"], html)
        self.assertNotIn("<script>", html)
        for text in ("原子动作占位", "底层操作步骤占位", "逐条解读", "逐条依据", "逐项解读", 'id="catalog"'):
            self.assertNotIn(text, html)

    def test_single_catalog_for_multiple_source_requirements(self):
        fixture = test_thematic.Flow()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        detail = fixture.read()
        store = SimpleNamespace(state=deepcopy(fixture.s.store.state))
        case = store.state["cases"][detail["record"]]
        for group in case["coverage"]:
            for item in group["items"]:
                item["reading"] = dict(operation="底层建议不另行展示")
        with ZipFile(BytesIO(batch_export(store, dict(ids=[fixture.ref])))) as archive:
            html = archive.read(next(name for name in archive.namelist() if name != CATALOG)).decode()
            self.assertIn("条款目录已生成 1 条", archive.read(CATALOG).decode())
        self.assertEqual(html.count('id="catalog"'), 1)
        self.assertEqual(html.count('href="#theme-'), 1)
        self.assertEqual(html.count('class="dimension"'), 5)
        self.assertIn("R-001　汇总业务记录并留档", html)
        self.assertIn('<details class="sources">', html)
        for i in range(1, 5):
            self.assertIn(f'href="#part-{i}"', html)
            self.assertIn(f'id="part-{i}"', html)
        for text in ("R-002", "底层建议不另行展示", "逐条依据", "按原文位置跳转", "4 项要求"):
            self.assertNotIn(text, html)

    def test_legacy_records_do_not_imply_success(self):
        values = dict(checked=0, compared=0, missing=3)
        self.assertIn("暂无 AI 自动核对记录", overview(values))
        self.assertIn("疑似漏项 3 项", overview(values))
        self.assertNotIn("人工确认", overview(values))
        self.assertIn("历史人工确认 1 段", overview(dict(values, checked=1)))
        self.assertIn("AI 正在核对", overview(None, dict(state="running")))
        self.assertIn("疑似漏项 3 项", overview(values, dict(state="failed")))
        text = overview(values, dict(state="running", checked=2, total=3, unresolved=3))
        self.assertIn("已核对疑似漏项 2/3 项", text)
        self.assertNotIn("仍有疑问 3 项", text)
        for state in ("running", "failed", "partial"):
            text = overview(values, dict(state=state))
            self.assertNotIn("AI 自动核对完成", text)
            self.assertNotIn("未发现疑似漏项", text)
        text = overview(dict(values, missing=0), dict(state="done", total=0))
        self.assertIn("AI 自动核对完成", text)
        self.assertIn("未发现疑似漏项", text)
