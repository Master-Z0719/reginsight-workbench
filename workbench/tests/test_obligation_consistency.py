"""Adversarial replies for unrelated domains. All text and model responses are in memory."""
import threading
import unittest
from copy import deepcopy
from workbench import (consistency, obligations as checks, portfolio, projects, remediation, planning,
                       risk_ai, row_context, trend_risk)
from workbench.tests.test_control_review import answer, policy, run, sample_reg
from workbench.tests.test_reused_plans import build, next_batch, action


class Evidence(unittest.TestCase):
    def test_named_annex_number_and_parent(self):
        facts=[dict(sid="x",principal="x",quote="按附表二登记。")]
        src=dict(appendix=True,sid="form",principal="x",path="附表2",text="入库登记要素包括批号和数量。")
        for change, expected in (({},["form"]),({"principal":"y"},[]),({"appendix":False},[]),
                                 ({"path":"附表一"},[]),({"text":"空"},[])):
            found=checks.supplied_annex(dict(sources=[dict(src,**change)]),facts)
            self.assertEqual(found,expected)
        packet=dict(sources=[src])
        row=dict(status="待补证",reason="未提供附表二，无法核对字段。")
        self.assertTrue(checks.evidence_issues(facts,row,packet,[],""))
        self.assertFalse(checks.evidence_issues(facts,row,packet,[],"附表三"))
        self.assertFalse(checks.evidence_issues(facts,row,packet,[],"《入库操作手册》"))
        self.assertFalse(checks.evidence_issues(facts,dict(row,reason="另行发布的附表二版本未确定。"),packet,[],""))

    def test_positive_complete_enumeration(self):
        quote="每月结束后应报送仓库名称、库存件数及超期件数。"
        proof="管理人按月报送当月仓库名称、库存件数和超期件数。"
        self.assertEqual(checks.enumerated(quote,[proof]),["仓库名称","库存件数","超期件数"])
        for other in ("应报送库存件数和超期件数。","应报送仓库名称、库存件数。不得报送超期件数。",
                      "报送仓库名称、库存件数，不含超期件数。","无需报送仓库名称、库存件数及超期件数。"):
            self.assertFalse(checks.enumerated(quote,[other]))
        row=dict(status="待补证",evidence=[dict(quote=proof)],reason="字段不完整，需进一步确认。")
        self.assertTrue(checks.evidence_issues([dict(quote=quote)],row,{},[],""))
        self.assertFalse(checks.evidence_issues([dict(quote=quote)],row,{},["业务范围表"],""))

    def test_only_disputed_field_check_retried_and_confirmed(self):
        field="设备管理人应登记机台编号、检验日期和检验人员。"
        other="检验人员应在记录上签字。"
        doc,_=sample_reg([("第五条",[field,other])])
        seen=[]
        def model(g,data):
            if g.get("issues"):
                seen.append([f["quote"] for f in g["facts"]])
            return [answer(f,"待补证",reason="字段未完整列明，需进一步核实。")
                    if f["quote"]==field and not g.get("issues") else
                    answer(f,label=f["task"]) for f in g["facts"]]
        _,rows=run(doc,[policy(field+other)],model)
        self.assertTrue(seen)
        self.assertTrue(all(v==[field] for v in seen))
        self.assertEqual([v["status"] for v in rows],["满足","满足"])

    def test_repeated_unsupported_claim_not_upgraded_by_program(self):
        quote="承运人应记录车辆编号、装车时间和到场时间。"
        doc,_=sample_reg([("第三条",[quote])])
        _,rows=run(doc,[policy(quote)],lambda g,data:[answer(g["facts"][0],"待补证",reason="无法确认字段是否齐全。")])
        self.assertTrue(rows[0].get("unavailable"))
        self.assertNotEqual(rows[0]["status"],"满足")

    def test_handoff_and_extension_are_separate_even_in_different_groups(self):
        route="出现损坏，按第二条办理。"
        req="仓管员应在两小时内提交损坏报告。"
        opposed="仓管员在五小时内提交损坏报告。"
        doc,_=sample_reg([("第一条",[route]),("第二条",[req])])
        def model(g,data):
            fact=g["facts"][0]
            if fact["quote"]==route:
                return [answer(fact,label="转入损坏流程",reason="已经转入流程，报告时限也完全一致。")]
            return [answer(fact,"未满足","t2",label="损坏报告时限",gap="五小时超过两小时。",
                           advice="将损坏报告时限调整为两小时内。",conflictQuote=opposed)]
        _,rows=run(doc,[policy("出现损坏，转交仓管员处理。",opposed)],model)
        self.assertEqual([r["status"] for r in rows],["满足","未满足"])
        self.assertIn("只核实转入",rows[0]["reason"])
        self.assertIn("损坏报告时限",rows[0]["reason"])
        self.assertNotIn("完全一致",rows[0]["reason"])

    def test_nonrouting_duty_not_narrowed(self):
        group=dict(title="办理时限",facts=[dict(sid="x",principal="x",quote="须在五小时内按第二条处理。")])
        other=dict(title="核准",facts=[dict(sid="y",principal="y",quote="应经核准。")])
        row=dict(reason="按原时限办理。",status="满足",evidence=[dict(quote="转交主管。")])
        consistency.scope_referrals([(group,row),(other,dict(status="待补证"))],[dict(relatedIds={"x":["y"]})])
        self.assertEqual(row["reason"],"按原时限办理。")


class Direction(unittest.TestCase):
    def test_same_trigger_ordinal_date(self):
        outside=["完成验收后第二个营业日结束前发放工具包。"]
        inside=["完成验收后下一个营业日结束前发放工具包。"]
        change="将工具包发放时限延长至第二个营业日结束前。"
        self.assertTrue(checks.stricter_deadline(outside,inside,change))
        self.assertFalse(checks.stricter_deadline(outside,inside,"保留更严的下一个营业日结束前发放工具包。"))
        for previous in ("提交申请后下一个营业日结束前发放工具包。","完成验收后下一个自然日结束前发放工具包。",
                         "完成验收后第三个营业日结束前发放工具包。","完成验收后下一个营业日结束前回收门禁卡。"):
            self.assertFalse(checks.stricter_deadline(outside,[previous],change),previous)

    def test_last_day_still_admissible(self):
        source=["应在原限期届满前通知委托人。"]
        for wrong in ("发送时间早于原限期届满日。","在截止日之前完成发送。","送达必须早于截止日期。"):
            self.assertTrue(checks.proposal_issue(source,[],wrong),wrong)
        for good in ("须在原限期届满前发送。","截止日当天在规定时点前发送。","早于截止日当天16时送达。",
                     "不得要求早于原限期届满日。","在截止日当天下午送达。"):
            self.assertFalse(checks.proposal_issue(source,[],good),good)
        self.assertFalse(checks.proposal_issue(["须在截止日之前送达。"],[],"早于截止日。"))

    def test_same_verb_different_trigger_object(self):
        outside=["收到原件后第三个工作日结束前发放通行证。"]
        inside=["收到副本后次一工作日结束前发放通行证。"]
        self.assertFalse(checks.stricter_deadline(outside,inside,"改为第三个工作日结束前发放通行证。"))

    def test_participant_set_preservation(self):
        proof=["累计量计入本次运单，退单不计。"]
        bad="计算时改为不计入本次运单。"
        self.assertTrue(checks.proposal_issue(["应按累计量执行。"],proof,bad))
        self.assertFalse(checks.proposal_issue(["累计量不计入本次运单。"],proof,bad))
        self.assertFalse(checks.proposal_issue([],proof,"不得排除本次运单。"))
        self.assertFalse(checks.proposal_issue([],proof,"删除不计入本次运单的规定。"))

    def test_threshold_exception_and_equality_safeguard(self):
        source="设备当月使用时长达到八十小时的，必须检验制动装置。"
        narrow="设备当月使用时长超过八十小时的，必须检验制动装置。"
        req=dict(externalQuotes=[source],policyQuotes=[narrow],gap="恰好达到八十小时时未检验制动装置。")
        self.assertTrue(checks.critical_path(req))
        req["policyQuotes"].append("设备当月使用时长等于八十小时的，必须检验制动装置。")
        self.assertFalse(checks.critical_path(req))

    def test_primary_duty_uses_direct_contradiction_only(self):
        st,b,_=build()
        row=b["rows"][0]
        b["policies"].append(dict(id="aux",version="1",department="研发部"))
        row["evidence"].append(dict(policy="aux",sid="alt",quote="研发部应在工单登记后接收副本。"))
        self.assertEqual(planning.owners(b,row)[0],["保障部"])
        row["evidence"][1]["quote"]=row["conflictQuote"]
        self.assertEqual(len(planning.primary_evidence(row)),2)

    def test_satisfied_side_condition_within_same_scope(self):
        _,b,_=build()
        row=b["rows"][0]
        other=deepcopy(row)
        other.update(id="other",status="满足",quotes=["存在争议时，应锁定维修记录至争议完结。"],
                     evidence=[dict(policy="P",quote="争议发生时锁定维修记录直至争议完结。")])
        b["rows"].append(other)
        req=risk_ai.context(row_context.enrich(row,b))
        self.assertTrue(checks.covered_issue(req,"新增锁定维修记录至争议完结的控制。"))
        self.assertFalse(checks.covered_issue(req,"保留锁定维修记录至争议完结的安排。"))
        self.assertFalse(checks.covered_issue(req,"新增锁定审批人员登记的控制。"))
        other["evidence"][0]["policy"]="another"
        self.assertFalse(row_context.related_controls(row,b))
        other["evidence"][0]["policy"]="P"
        other["status"]="待补证"
        self.assertFalse(row_context.related_controls(row,b))

    def test_operational_change_requires_verification_if_clearly_automated(self):
        req=dict(gap="工单保存三年，低于最低年限。",policyQuotes=["工单留存三年，期满由系统自动删除。"])
        self.assertTrue(checks.implementation_issue(req,[action("制度")]))
        self.assertFalse(checks.implementation_issue(req,[action("制度"),action("控制点")]))
        req["policyQuotes"]=["工单留存三年。系统自动打印作业编号。"]
        self.assertFalse(checks.implementation_issue(req,[action("制度")]))
