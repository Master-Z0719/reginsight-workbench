"""离线核对条款目录的时限、频率及旧数据中的其他数字。"""

import unittest
from threading import Event

from workbench.synthesis import _analysis, synthesize
from workbench.tests.test_synthesis import ARCHIVE, FakeAI, analysis, example
from workbench.util import UserError


def read(items, **detail):
    row = analysis(dict(key="T1", title=ARCHIVE))
    row["detail"].update(detail)
    return _analysis(row, items)


class CatalogLimitTests(unittest.TestCase):
    def test_product_term_and_measurement_period_are_not_execution_deadlines(self):
        for fact in ("对期限一年以内的贷款，按规定审核展期",
                     "可按每年的连续生产时段作为计算周期估算贷款需求"):
            result = read([dict(quote=fact, task=fact)], content=fact)
            self.assertIn("未规定", result["detail"]["deadline"])

    def test_single_omission_recovers_only_verbatim_evidence(self):
        for task, deadline, expected in (
            ("保存档案", "每月", "每月"),
            ("五日内保存档案", "", "五日内保存档案"),
            ("按季度保存档案", "", "按季度保存档案"),
        ):
            with self.subTest(task=task):
                point = ("业务部门应当" + deadline + task + "。", task, "", deadline)
                ai = FakeAI()
                result = synthesize(example([point]), ai, Event())[0]
                self.assertEqual(result["detail"]["deadline"], expected)
                self.assertIn(expected, result["requirement"])
                self.assertEqual(len(ai.requests), 2)
        # 原句中的“十五日”不能用后半段凑成“五日”。
        with self.assertRaisesRegex(UserError, "原有时限"):
            read([dict(quote="十五日内保存档案", task="保存档案", deadline="五日内")])

    def test_missing_frequency_repair_only_resends_one_catalog_entry(self):
        points = [
            ("合规部门应当自批准之日起五个工作日内报送。", "报送", "", "五个工作日内"),
            ("业务部门每月保存档案。", "保存档案", "", "每月"),
            ("交易取消后，合规部门应当在两个工作日内补报。", "补报", "", "两个工作日内"),
            ("业务部门每季度核查一次档案。", "核查档案", "", "每季度"),
        ]

        def update(stage, rows):
            if stage == "synthesis":
                rows[0]["detail"]["deadline"] = "按月保存，按季核查" if len(rows) == 1 else "按月保存"
            return rows

        ai = FakeAI(update)
        result = synthesize(example(points), ai, Event())
        self.assertEqual(result[1]["detail"]["deadline"], "按月保存，按季核查")
        self.assertEqual(len(ai.requests), 3)
        self.assertIn("原有频率", ai.requests[-1]["instruction"])
        self.assertEqual([g["key"] for g in ai.requests[-1]["input"]["groups"]], ["T2"])

    def test_task_only_deadlines_require_item_specific_evidence(self):
        items = [dict(quote="业务部门应当五个工作日内保存档案。", task="五个工作日内保存档案")]
        self.assertEqual(read(items, deadline="5工作日内")["detail"]["deadline"], "5工作日内")
        for value in ("五个自然日内", "五日内", "及时保存"):
            with self.subTest(value=value), self.assertRaisesRegex(UserError, "时限"):
                read(items, deadline=value)
        dated = "二〇二六年二月一日前保存档案"
        read([dict(quote=dated, task=dated)], deadline="2026年2月1日前")
        with self.assertRaisesRegex(UserError, "时限"):
            read([dict(quote=dated, task=dated)], deadline="1日前")
        # 一个任务自行增加的时间不能从另一事项的引文中借用。
        group = [dict(quote="应当保存档案", task="五日内保存档案"),
                 dict(quote="近五日内发生的交易", task="核查近五日内的交易")]
        self.assertIn("未规定", read(group)["detail"]["deadline"])

    def test_citation_amount_and_sample_count_do_not_create_deadlines(self):
        facts = "依据总局令2025年第9号，超过一千万元或百分之十五时抽取三笔交易。"
        items = [dict(quote=facts, task=facts, deadline="总局令2025年第9号，一千万元或百分之十五")]
        content = "超过0.1亿元或15％时抽取3笔交易。"
        self.assertIn("未规定", read(items, content=content)["detail"]["deadline"])
        report = "保存2025年度报表及3月份原始凭证"
        self.assertIn("未规定", read([dict(quote=report, task=report)])["detail"]["deadline"])
        with self.assertRaisesRegex(UserError, "触发门槛"):
            read(items, content="超过一千万元时抽取三笔交易。")
        with self.assertRaisesRegex(UserError, "抽样数量"):
            read(items, content=content.replace("3笔", "4笔"))
