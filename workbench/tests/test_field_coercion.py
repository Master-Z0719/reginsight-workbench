"""逐项提炼的建议字段可单独恢复，事实字段仍需核对原文。"""

import unittest

from workbench.assurance import grounded, listed_subject
from workbench.inference import parse_extracted
from workbench.util import UserError


PART = dict(sid="C003", text="经办人应在三个工作日内保管记录。")


def point(**overrides):
    return {
        "quote": PART["text"], "task": "保管记录", "subject": "经办人",
        "deadline": "三个工作日内", "target": "记录", "condition": "",
        "tags": ["档案保管"], "risk": "资料无法追溯", "action": "保管",
        "operation": "按编号归档", "inspection": "核对登记时间", "intent": "便于追查",
        **overrides,
    }


def parse(*rows, reason="属于该业务"):
    return parse_extracted(PART, dict(scope="适用", reason=reason, items=list(rows)))


class ReadingFields(unittest.TestCase):
    def test_text_arrays_join_in_order(self):
        g = parse(point(action=["保管"], intent=["便于追查"], operation=["整理凭证", "按编号归档"],
                        inspection=["核对登记时间"], risk=["资料无法追溯"], tags="归档、保管"),
                  reason=["适用该主体", "属于该业务"])
        t = g["items"][0]
        self.assertEqual(t["action"], "保管")
        self.assertEqual(t["intent"], "便于追查")
        self.assertEqual(t["operation"], "整理凭证；按编号归档")
        self.assertEqual(t["inspection"], "核对登记时间")
        self.assertEqual(t["tags"], ["归档", "保管"])
        self.assertEqual(t["risk"], "资料无法追溯")
        self.assertEqual(g["reason"], "适用该主体；属于该业务")
        self.assertNotIn("errors", g)

    def test_bad_optional_fields_do_not_discard_others(self):
        for key, raw in (
            ("action", {"wrong": "仅供测试"}), ("intent", "长" * 401), ("operation", 1),
            ("inspection", ["核对记录", False]), ("risk", "含\x00控制符"),
            ("priority", ["高"]), ("tags", {"wrong": "仅供测试"}),
        ):
            with self.subTest(key=key):
                g = parse(point(**{key: raw}))
                t = g["items"][0]
                self.assertEqual(t[key], [] if key == "tags" else "")
                for field, normal in point().items():
                    if field != key:
                        self.assertEqual(t[field], normal)
                self.assertEqual(g["errors"][0]["rid"], t["id"])
                self.assertEqual(g["errors"][0]["level"], "核对")
                self.assertNotIn("仅供测试", str(g))

    def test_invalid_reason_keeps_actions_and_does_not_clear_unsupported_exclusions(self):
        g = parse(point(), reason={"错误": "不可采信"})
        self.assertEqual(g["items"][0]["task"], "保管记录")
        self.assertEqual(g["errors"][0]["kind"], "适用理由待核")
        excluded = parse_extracted(PART, dict(scope="不适用", items=[]))
        self.assertEqual(excluded["status"], "待确认")

    def test_conflicting_scope_keeps_only_grounded_items_under_review(self):
        for status in ["参考", "不适用", "", None, ["适用"]]:
            with self.subTest(scope=status):
                row = dict(scope=status, reason="其他参与方", items=[point()])
                g = parse_extracted(PART, row)
                self.assertEqual(g["status"], "待确认")
                self.assertEqual(g["items"][0]["quote"], PART["text"])
                self.assertEqual(g["errors"][0]["kind"], "适用性冲突")
                with self.assertRaises(UserError):
                    parse_extracted(PART, dict(row, items=[point(quote="虚构的内容。")]))
        with self.assertRaises(UserError):
            parse_extracted(PART, dict(scope="适用", items=[]))

    def test_exact_role_membership(self):
        roles = "甲机构、乙中心、登记机构"
        self.assertTrue(listed_subject("乙中心", roles))
        self.assertTrue(listed_subject("甲机构、登记机构", roles))
        self.assertFalse(listed_subject("乙中心、丙公司", roles))
        self.assertFalse(listed_subject("机构", roles))

    def test_invalid_facts_still_block_and_missing_evidence_is_not_reconstructed(self):
        for bad in [dict(task=["保管记录"]), dict(quote="虚构的原句"), dict(subject=["经办人"]),
                    dict(deadline=0), dict(condition={}), dict(quote=[PART["text"]])]:
            with self.subTest(bad=bad), self.assertRaises(UserError):
                parse(point(**bad))
        g = parse(point(quote="错误引文"), point(intent={}))
        self.assertEqual([e["level"] for e in g["errors"]], ["阻断", "核对"])
        self.assertEqual(g["errors"][1]["rid"], g["items"][0]["id"])
        item = parse(point(deadline="五个工作日内", operation=["核对日期"]))["items"][0]
        self.assertTrue(any(e["level"] == "阻断" for e in grounded(item, PART, "", "")))
