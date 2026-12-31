"""Cross-domain action binding, evidence and trend specificity."""
from __future__ import annotations
import unittest
from copy import deepcopy

from workbench import action_ai, focus, planning, reglens, risk_ai, risk_prompts, trend_risk


class GroundedWork(unittest.TestCase):
    def setUp(self):
        self.rule="现场人员应对新到部件开展检测，检测比例不得低于该批总件数的百分之十二。"
        self.req=dict(id="quality",gap="入库部件检测比例偏低。",requirement=self.rule,externalQuotes=[self.rule],
                      status="未满足",departments=["品质部"],policyTitles=["入库检验办法"],policyQuotes=["检测比例为8%。"])
        self.task=dict(covers=["quality"],dimension="制度",title="修订部件检测标准",days=3,owner="品质部",
                       next="将入库部件检测的比例下限修改为12%。",acceptance="核对检验办法载明同批检测比例不低于12%。",
                       evidence="发布生效的检验办法及修订记录。")
        self.item=dict(id="quality",advice="明确入库部件的最低检测比例。",actions=[self.task])

    def test_id_binding_never_persists_a_model_quotation(self):
        for supplied in (None,"入库部件的检测比例不够高","完全无关的自拟句。"):
            if supplied is not None:
                self.task["targetQuote"]=supplied
            actual=risk_ai._plan(self.req,self.item)
            self.assertEqual(actual["actions"][0]["targetQuote"],self.req["gap"])
            self.assertEqual(actual["actions"][0]["covers"],["quality"])
        self.assertNotIn("targetQuote",risk_prompts.PLAN)
        self.assertNotIn("targetQuote",risk_prompts.FOCUS)

    def test_short_gap_and_unknown_or_duplicate_ids(self):
        self.req["gap"]="漏检"
        self.assertTrue(risk_ai._plan(self.req,self.item))
        for refs in ([],["quality","quality"],["wrong"],"quality",[None]):
            self.task["covers"]=refs
            self.assertIsNone(risk_ai._plan(self.req,self.item))
        self.task.pop("covers")
        self.assertIsNone(risk_ai._plan(self.req,self.item))
        self.task["targetQuote"]="伪造的旧式定位"
        self.assertIsNone(risk_ai._plan(self.req,self.item))

    def test_valid_reference_cannot_excuse_disconnected_content(self):
        self.task.update(title="印发放假通知",next="调整休假安排。",acceptance="全员均已收到通知并签字。")
        self.assertIsNone(risk_ai._plan(self.req,self.item))

    def test_combined_work_must_cover_every_affected_point(self):
        self.req["related"]=[dict(self.req,id="second",gap="缺少入库部件检测比例的控制要求。")]
        self.assertIsNone(risk_ai._plan(self.req,self.item))
        self.task["covers"].append("second")
        actual=risk_ai._plan(self.req,self.item)
        self.assertEqual(actual["actions"][0]["covers"],["quality","second"])

    def test_acceptance_preserves_minimum_and_maximum(self):
        for bad in ("制度检测比例表述为“百分之十二”。","核实检测比例调整为百分之十二。","检测比例不得超过百分之十二。"):
            self.task["acceptance"]=bad
            self.assertIsNone(risk_ai._plan(self.req,self.item),bad)
        for ok in ("核实最低检测比例为百分之十二。","修订文本须明确检测比例为百分之十二以上。"):
            self.task["acceptance"]=ok
            self.assertTrue(risk_ai._plan(self.req,self.item),ok)
        cap={"externalQuotes":["成品次品率不得高于2%。"]}
        self.assertTrue(planning.boundary_issue(cap,"次品率固定为2%。"))
        self.assertFalse(planning.boundary_issue(cap,"次品率最高为2%。"))

    def test_document_change_is_not_a_process_rollout(self):
        self.task["next"]+="并同步调整相关作业流程。"
        self.assertTrue(planning.action_issue(self.task))
        self.task.update(dimension="流程",next="落实部件检测新流程。",acceptance="抽查实际执行记录，检测比例不得低于12%。")
        self.assertIsNone(risk_ai._plan(self.req,self.item))
        self.task.update(evidence="新流程上线后的实际执行日志和抽检样本。")
        self.assertTrue(risk_ai._plan(self.req,self.item))

    def test_invalid_blanket_ban_does_not_discard_the_valid_sentence(self):
        rule="维护档案应至少保存九年。申诉未解决时不得处置。"
        advice="将维护档案保存期限改为至少九年，期满后不得自动销毁。"
        self.assertTrue(planning.scope_issue(rule,advice))
        fixed=planning.safe_advice(rule,advice)
        self.assertNotIn("不得自动销毁",fixed)
        self.assertIn("至少九年",fixed)
        self.assertFalse(planning.scope_issue(rule,"期满后申诉仍未解决期间不得自动销毁。"))
        self.assertFalse(planning.scope_issue(rule+"期满后不得自动销毁。",advice))
        self.item["advice"]="永久禁止处置抽检样本。"
        self.assertIsNone(risk_ai._plan(self.req,self.item))

    def test_implementation_cannot_be_verified_by_a_policy_revision_record(self):
        text="车间完成了本次作业规程的修订审批记录及发布凭证归档。"
        doc=dict(id="first",title="作业规程",heading="",version="一",status="现行",effective="",until="",
                 parts=[dict(sid="a",text=text)])
        reply=dict(verdict="通过",reason="规程已发布。",docId="first",sid="a",quote=text)
        for kind in ("流程","系统","控制点","制度"):
            task=dict(dimension=kind,next="修订作业规程，并同步更新操作流程。")
            checked=action_ai._decision(reply,[doc],"2025-03-04",task)
            self.assertEqual(checked["verdict"],"依据不足")

    def test_focus_uses_local_phrase_but_verifies_legacy_format(self):
        reply=dict(id=self.req["id"],decision="处理",parent="",priority="常规",
                   consequence="将导致部件漏检。",suggestion="")
        self.assertEqual(focus._validate(self.req,reply)["targetQuote"],self.req["gap"])
        self.assertFalse(focus._validate(self.req,dict(reply,id="other")))
        self.assertFalse(focus._validate(self.req,dict(reply,targetQuote="错误的目标")))


class SimilarAction(unittest.TestCase):
    def test_different_acts_in_one_business_line(self):
        for gap,ok,bad in [
            ("停运时未及时告知住户。","停运期间未通知相关人员。","停运处理逾期，回访不全。"),
            ("工单逾期未复查。","维护工单复核遗漏。","维护工单未履行审批手续。"),
            ("工段未按时完成交接。","未进行现场移交。","未完成现场巡检。"),
            ("首次通知已落实，但未按约回访。","维修完毕却未回拨电话。","维修延期未告知业主。")]:
            self.assertEqual(reglens.affinity(gap,dict(topic="园区运营",fact=bad)),[],gap)
            self.assertNotEqual(reglens.affinity(gap,dict(topic="园区运营",fact=ok)),[],gap)

    def test_known_broad_label_cannot_link_wrong_operational_step(self):
        gap="检修延期未告知住户。"
        row=dict(id="id",gap=gap,patterns=[dict(ref="F91",topic="园区维修",fact="检修延期，回访记录缺失。")])
        value=dict(id="id",reason="均在检修环节。",links=[dict(ref="F91",controlQuote=gap,factQuote="回访记录缺失")])
        self.assertFalse(risk_ai._links(row,value))

    def test_public_reasons_keep_evidence_without_temporary_aliases(self):
        data=dict(planIssue="缺少 targetQuote",matchReason="F83 与 F84 接近。",
                  links=[dict(fact="检查后未及时交接。")])
        saved=deepcopy(data)
        actual=trend_risk.describe(data)
        self.assertIn("未及时交接",actual["matchReason"])
        self.assertNotIn("F83",actual["matchReason"])
        self.assertNotIn("targetQuote",actual["planIssue"])
        self.assertEqual(data,saved)
