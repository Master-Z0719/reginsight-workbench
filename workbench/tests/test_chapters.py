"""只用合成的段落检查原文目录与依据定位。"""

import copy
import unittest

from workbench.chapters import structure
from workbench.source import outline


def document(*lines):
    parts = outline(dict(segments=[dict(text=line, loc=str(i)) for i, line in enumerate(lines)]))
    return dict(reg=dict(parts=parts))


class Chapters(unittest.TestCase):
    def test_chapters_take_priority_over_subsections(self):
        case = document("文件说明", "第 一 章　总  则", "第一条 适用范围。", "第一节 定义",
                        "第二条 业务定义。", "第二章　管理要求", "第三条 应当记录。", "保留凭证。")
        before = copy.deepcopy(case)
        chapters, mapping = structure(case)
        self.assertEqual(chapters, [
            dict(title="第一章 总则", sid="C002", refs=["第一条", "第二条"]),
            dict(title="第二章 管理要求", sid="C006", refs=["第三条"]),
        ])
        self.assertEqual(mapping["C001"], "")
        self.assertEqual(mapping["C005"], "第一章 总则")
        self.assertEqual(mapping["C008"], "第二章 管理要求")
        self.assertEqual(case, before)

    def test_sections_only_and_missing_headings(self):
        case = document("第一节 业务范围", "第一条 说明。", "第二节 报告", "第二条 报送。")
        chapters, mapping = structure(case)
        self.assertEqual([c["title"] for c in chapters], ["第一节 业务范围", "第二节 报告"])
        self.assertEqual(mapping["C004"], "第二节 报告")
        case = document("第一条 应当报告。", "第二章第三条规定的材料应当保存。", "第二条 例外。")
        self.assertEqual(structure(case), ([], {"C001": "", "C002": "", "C003": ""}))
        self.assertEqual(structure({}), ([], {}))

    def test_pack_and_annex_keep_separate_source_locations(self):
        case = dict(reg=dict(parts=[
            dict(sid="N001", kind="章节标题", text="第一章 总 则", path="第一章 总则"),
            dict(sid="C001", text="第一条 介绍", chapter="第一章 总则", path="第一条"),
            dict(sid="C002", text="内容", chapter="第二章 要求", path="第二条之一"),
            dict(sid="C003", text="附加要求", chapter="第二章 要求", path="第二条之一 分段"),
            dict(sid="A1-001", kind="附件", text="第一章 附件", chapter="附件标题"),
        ]))
        chapters, by_sid = structure(case)
        self.assertEqual(chapters, [
            dict(title="第一章 总则", sid="N001", refs=["第一条"]),
            dict(title="第二章 要求", sid="C002", refs=["第二条之一"]),
        ])
        self.assertEqual(by_sid["A1-001"], "")
        self.assertEqual(len(by_sid), 5)

    def test_chapter_reference_does_not_switch_context(self):
        case = document("第一章 记录", "第一条 留存。", "第二章第三条规定的情形除外。", "第二条 核对。")
        chapters, by_sid = structure(case)
        self.assertEqual(chapters, [dict(title="第一章 记录", sid="C001", refs=["第一条", "第二条"])])
        self.assertEqual(by_sid["C004"], "第一章 记录")

    def test_documents_do_not_share_a_directory(self):
        case = dict(reg=dict(parts=[
            dict(sid="A", text="第一章 记录", docKey="A"),
            dict(sid="B", text="第一章 记录", docKey="B"),
        ]))
        self.assertEqual(structure(case), ([], {"A": "", "B": ""}))

    def test_table_of_contents_does_not_replace_body_links(self):
        case = document("第一章 总则", "第二章 监督", "第一章 总则", "第一条 内容。", "第二章 监督", "第二条 内容。")
        chapters, _ = structure(case)
        self.assertEqual([c["sid"] for c in chapters], ["C003", "C005"])
