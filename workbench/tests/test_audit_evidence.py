"""分项、时限、责任主体和分页核验的正反例。"""
import unittest

from workbench.assurance import grounded, proven_note
from workbench.auto_audit import _accept, _continued_in_next, _evidence_id, _source_limit, _plan, summary
from workbench.util import UserError


class AuditEvidenceTests(unittest.TestCase):
    def test_condition_list_needs_matching_lead_complete_item_and_ai_citation(self):
        head = "公司应当审查下列事项："
        line = "（二）需要披露的交易；"
        p = dict(sid="C1", text=head + "\n（一）重要合同；\n" + line)
        t = dict(id="C1.01", quote=head, condition="所列事项（重要合同；需要披露的交易）")
        g = dict(sid="C1", status="适用", items=[t])
        c = dict(reg=dict(parts=[p]), role="公司", coverage=[g])
        src = dict(key="C1·02", condition=head, quote=line)
        reply = dict(key="A2", kind="covered", ids=["C1.01"], quote=line, reason="相同的审查事项")
        for changed in [dict(condition="不需要披露的交易"), dict(condition="需要披露的交易除外"),
                        dict(quote="公司应当审查"), dict(condition="需要披露")]:
            with self.assertRaises(UserError):
                _accept(c, "test", (dict(g, items=[dict(t, **changed)]), p, src), reply)
        for changed in [dict(ids=["C2.01"]), dict(quote="重要合同")]:
            with self.assertRaises(UserError):
                _accept(c, "test", (g, p, src), dict(reply, **changed))
        _accept(c, "test", (g, p, src), reply)
        self.assertEqual(g["aiAudit"]["rows"][0]["quote"], line)
        self.assertEqual(len(g["items"]), 1)

    def test_full_evidence_must_match_and_must_prove_the_item(self):
        text = "出席人数不得低于三人，且至少包括一名专家。"
        p = dict(sid="C1", text=text)
        t = dict(id="C1.02", quote="且至少包括一名专家", task="至少包括一名专家")
        g = dict(sid="C1", status="适用", items=[t])
        c = dict(reg=dict(parts=[p]), role="公司", coverage=[g])
        src = dict(kind="引文截断", level="阻断", rid=t["id"])
        reply = dict(key="C1-1", kind="verified", evidenceId=_evidence_id(p, src), reason="两个独立的下限")
        with self.assertRaises(UserError):
            _accept(c, "test", (g, p, src), dict(reply, evidenceId="C2"))
        with self.assertRaises(UserError):
            _accept(c, "test", (dict(g, items=[dict(t, task="不得有专家")]), p, src), reply)
        _accept(c, "test", (g, p, src), reply)
        self.assertEqual(g["aiAudit"]["rows"][0]["quote"], text)

    def test_ambiguous_actor_stays_unresolved(self):
        p = dict(sid="C1", text="资料应当保存十年。")
        g = dict(sid="C1", status="适用", items=[])
        c = dict(reg=dict(parts=[p]), role="公司", coverage=[g])
        target = (g, p, dict(kind="主体待核", level="阻断", rid="C1.01", evidence=p["text"]))
        reply = dict(kind="uncertain", quote=p["text"], reason="未指定保管人。")
        self.assertFalse(_source_limit(c, target, dict(reply, quote="无依据")))
        self.assertFalse(_source_limit(c, target, dict(reply, reason="请人工复核")))
        self.assertTrue(_source_limit(c, target, reply))
        self.assertEqual(g["aiAudit"]["rows"], [])
        self.assertEqual(g["aiAudit"]["pending"][0]["reason"], reply["reason"])
        g["audit"] = dict(notes=[target[2]], lost=[], blocked=True)
        c["audit"] = dict(missing=0)
        result = summary(c)
        self.assertEqual((result["state"], result["limitations"], result["verified"]), ("done", 1, 0))
        self.assertEqual(_plan(c), ([], {}))
        self.assertTrue(g["audit"]["blocked"])

    def test_periods_and_bounds(self):
        def errors(q, task, time):
            t = dict(id="C1.01", task=task, subject="公司", quote=q, deadline=time)
            return {n["kind"] for n in grounded(t, {"text": q}, "", "")}
        kinds = {"数值或单位", "时限无依据"}
        for q, task, time in [
                ("材料应当至少保存十年。", "保存材料至少十年", "至少十年"),
                ("每季度至少召开一次会议", "每季度至少召开一次会议", "每季度至少一次"),
                ("最近十二个月内出现问题", "最近十二个月内出现问题", "最近十二个月"),
                ("按规定提供资料", "不迟于规定期限提供资料", "")]:
            self.assertFalse(errors(q, task, time) & kinds)
        for time in ("至少一年", "至少十个月", "不超过十年"):
            self.assertTrue(errors("材料应当至少保存十年。", "保存材料", time) & kinds)
        self.assertIn("时限无依据", errors("提供资料", "定期提供资料", ""))

    def test_named_subject_requires_explicit_actor(self):
        def matches(text, who):
            t = dict(subject="主体待核", quote=text)
            return proven_note(dict(text=text), t, dict(kind="主体待核", level="阻断"),
                               text, dict(role="公司、董事"), who)
        self.assertTrue(matches("公司应当披露交易。", "公司"))
        self.assertFalse(matches("公司应当披露交易。", "董事"))
        self.assertFalse(matches("公司提供的资料，应当保存。", "公司"))

    def test_continuation_requires_same_article_condition_and_action(self):
        a = dict(sid="C1", path="第二条", text="第二条 董事投反对票")
        b = dict(sid="C2", path="第二条 分段", text="— 8 —的，应当说明理由。")
        item = dict(condition="董事投反对票", quote="的，应当说明理由。")
        case = dict(reg=dict(parts=[a, b]), coverage=[{}, dict(status="适用", items=[item])])
        self.assertTrue(_continued_in_next(case, a, a["text"], item["quote"]))
        self.assertFalse(_continued_in_next(case, a, a["text"], "应当说明"))
        self.assertFalse(_continued_in_next(case, a, "董事投", item["quote"]))
        b["path"] = "第三条"
        self.assertFalse(_continued_in_next(case, a, a["text"], item["quote"]))
