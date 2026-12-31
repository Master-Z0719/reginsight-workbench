"""核对局部分句与否定词的归属。所有证据均为虚构，模型由本机替身代替。"""
from copy import deepcopy
from unittest import TestCase

from workbench.assurance import assess, proven_note
from workbench.auto_audit import _accept, _plan
from workbench.inference import parse_extracted
from workbench.util import UserError


def verify(text, task, quote, proof, *, kind="禁止方向", subject="公司", condition="", target=""):
    part = dict(sid="C1", path="第一条", text=text)
    item = dict(task=task, quote=quote, subject=subject, condition=condition, target=target)
    return proven_note(part, item, dict(kind=kind, level="阻断"), proof)


class ModalityTests(TestCase):
    def test_conditional_negative_does_not_negate_other_action(self):
        text = "系统不能正常运作的，公司应当披露原因。"
        args = (text, "披露原因", text)
        self.assertTrue(verify(*args, text, condition="系统不能正常运作"))
        self.assertFalse(verify(*args, "公司应当披露原因", condition="系统不能正常运作"))
        self.assertFalse(verify(*args, text, condition="其他条件"))
        self.assertFalse(verify(*args, text, condition="系统不能正常运作且未经批准"))
        self.assertTrue(verify(*args, "公司应当披露原因。系统不能正常运作的", condition="系统不能正常运作"))
        text = "公司应当亲自出席会议，因故不能亲自出席的，应当书面委托。"
        self.assertTrue(verify(text, "亲自出席会议", "公司应当亲自出席会议", text))
        self.assertFalse(verify(text, "允许不出席", text, text))

    def test_permission_can_apply_to_two_actions_but_not_reverse_prohibition(self):
        text = "平台不予处理的，公司可以直接申报，或者向有关机关报告。"
        for task in ("直接申报", "向有关机关报告"):
            self.assertTrue(verify(text, task, task, text, condition="平台不予处理"))
            self.assertFalse(verify(text, "必须" + task, task, text, condition="平台不予处理"))
        text = "平台不予处理的，公司不得直接申报，或者向有关机关报告。"
        self.assertFalse(verify(text, "向有关机关报告", text, text, condition="平台不予处理"))
        self.assertFalse(verify("公司不得直接申报。", "公司可以直接申报", "公司不得直接申报", "公司不得直接申报。"))

    def test_separate_minimum_needs_both_sides(self):
        p = "比例不得低于四分之一，且至少包括两名技术人员。"
        quote = "且至少包括两名技术人员"
        args = (p, quote[1:], quote)
        self.assertTrue(verify(*args, p, kind="引文截断"))
        self.assertFalse(verify(*args, quote, kind="引文截断"))
        self.assertFalse(verify(p, "至少包括三名技术人员", quote, p, kind="引文截断"))
        text = "未经批准不得直接申报。"
        self.assertFalse(verify(text, "直接申报", "直接申报", text, kind="引文截断"))

    def test_list_requires_lead_and_item_and_preserved_negative(self):
        lead = "下列人员不得担任审查员"
        item = "（一）在关联公司任职的人员"
        text = lead + "：" + item + "；（二）有利益冲突的人员。"
        args = (text, item[3:], item)
        meta = dict(subject="审查员", target="禁止任职的情形")
        for kind in ("引文截断", "禁止方向"):
            self.assertTrue(verify(*args, item + "。" + lead, kind=kind, **meta))
            self.assertFalse(verify(*args, item, kind=kind, **meta))
            self.assertFalse(verify(*args, lead, kind=kind, **meta))
            self.assertFalse(verify(*args, text, subject="审查员", kind=kind))
            self.assertFalse(verify(text, "可任职", item, text, kind=kind, **meta))

    def test_exemption_not_prohibition_and_no_arbitrary_cross_page_proof(self):
        text = "证明履行义务的，可以认定没有过错，依照规定不予行政处罚。"
        self.assertTrue(verify(text, "证明履行义务的，可以认定没有过错", text, text))
        self.assertFalse(verify(text, "可以给予行政处罚", text, text))
        first = dict(sid="C1", path="第一条", text="发现异常并向管理机")
        second = dict(sid="C2", path="第一条 分段", text="— 2 —关详细报告的，可以不予行政处罚。")
        item = dict(task="向管理机关详细报告", quote="关详细报告的，可以不予行政处罚。")
        note = dict(kind="禁止方向", level="阻断")
        case = dict(reg=dict(parts=[first, second]))
        proof = item["quote"] + "。" + first["text"]
        self.assertTrue(proven_note(second, item, note, proof, case))
        self.assertFalse(proven_note(second, item, note, item["quote"], case))
        first["docKey"] = "另一份文件"
        self.assertFalse(proven_note(second, item, note, proof, case))

    def test_verified_saved_note_rechecks_signature_and_cannot_be_replayed(self):
        text = "第一条 公司人员比例不得低于三分之一，且至少包括一名技术人员。"
        p = dict(sid="C001", text=text, kind="条文", path="第一条")
        reg = dict(id="DOC", title="测试制度", version="V1", parts=[p], count=1)
        items = [dict(task="公司人员比例不得低于三分之一", quote="公司人员比例不得低于三分之一", subject="公司"),
                 dict(task="至少包括一名技术人员", quote="且至少包括一名技术人员", subject="公司")]
        g = parse_extracted(p, dict(scope="适用", reason="直接适用", items=items))
        case = assess(dict(reg=reg, role="公司", day="2026-01-01", matches=[], coverage=[g]))
        _, index = _plan(case)
        key, target = next((k, v) for k, v in index.items() if v[2].get("kind") == "引文截断")
        reply = dict(key=key, kind="verified", quote=items[1]["quote"], reason="分别规定两项下限。")
        for extra in ("", "虚构前提"):
            with self.assertRaises(UserError):
                _accept(case, "stub", target, dict(reply, support=extra))
        _accept(case, "stub", target, dict(reply, support=items[0]["quote"]))
        for _ in range(2):
            assess(case)
            self.assertNotIn("引文截断", [n["kind"] for n in g["audit"]["notes"]])
        edited = deepcopy(case)
        edited["coverage"][0]["items"][1]["task"] = "至少包括十名技术人员"
        assess(edited)
        self.assertIn("引文截断", [n["kind"] for n in edited["coverage"][0]["audit"]["notes"]])
