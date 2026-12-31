"""Source-preserving retries, risk decisions, task reuse and read-only task classification."""
import threading
import unittest
from copy import deepcopy

from workbench import obligations as checks, portfolio, remediation, risk_ai, trend_risk
from workbench.tests.test_reused_plans import build, next_batch, action


class Candidates(unittest.TestCase):
    def setUp(self):
        self.gap="设备维修后未记录检验结果。"
        self.case=dict(ref="F14",topic="设备维修",fact="设备维修后未记录检验结果。")
        self.primary=dict(id="repair",gap=self.gap,patterns=[self.case])
        self.other=dict(id="storage",gap="仓库内未实行分区管理。",patterns=[self.case])
        self.valid=dict(ref="F14",controlQuote=self.gap,factQuote=self.case["fact"])

    def exercise(self, answer):
        calls=[]
        class Local:
            def chat(self,request):
                calls.append(request["input"]["rows"])
                return dict(rows=[dict(id=r["id"],reason="无法对应。",links=[]) if len(calls)==1 else
                                  dict(id=r["id"],**answer) for r in calls[-1]])
        out=risk_ai.relate(Local(),threading.Event(),[self.primary,self.other],lambda _:None)
        self.assertEqual([[r["id"] for r in c] for c in calls],[["repair","storage"],["repair"]])
        self.assertIn("失效动作",str(calls[-1][0]["issues"]))
        self.assertFalse(out["storage"]["links"])
        return out.get("repair")

    def test_confirmed_excerpt_after_second_look(self):
        item=self.exercise(dict(reason="两份材料均为维修后未记录检验结果。",links=[self.valid]))
        self.assertEqual(item["links"][0]["fact"],self.case["fact"])

    def test_no_fabricated_link_on_persistent_empty_reply(self):
        item=self.exercise(dict(reason="与本项无关。",links=[]))
        self.assertTrue(item["exclusionPending"])
        self.assertFalse(item["links"])
        self.assertIn("排除理由",trend_risk.assessment_note(item))

    def test_preserve_specific_basis_of_rejection(self):
        reason="案例仅指维修后未记录检验结果，当前争议为设备维修前的初检。"
        item=self.exercise(dict(reason=reason,links=[]))
        self.assertEqual(item["reason"],reason)
        self.assertFalse(item["links"])
        self.assertTrue(item["reconsidered"])

    def test_invalid_case_id_does_not_count(self):
        self.assertIsNone(self.exercise(dict(reason="均为检验结果未留痕。",links=[dict(self.valid,ref="unknown")])))

    def test_unrelated_or_inverted_event_is_not_a_confirmed_match(self):
        self.assertFalse(list(risk_ai._close_failures(self.other)))
        bad=dict(self.primary,patterns=[dict(self.case,fact="库房未配置报警器。")])
        self.assertFalse(list(risk_ai._close_failures(bad)))


class Impact(unittest.TestCase):
    def setUp(self):
        self.req=dict(externalQuotes=["设备投运前须经独立人员复核，复核通过后方可运行。"],
                      policyQuotes=["小型设备免予独立复核，由操作员自行检查即可启动。"],
                      gap="小型设备免予独立复核，操作员自行检查即可启动。")
        self.req["reviewPath"]=checks.critical_path(self.req)

    def test_self_review_is_not_independent(self):
        self.assertIn("独立",self.req["reviewPath"])
        self.assertTrue(risk_ai.review_impact(self.req))
        self.assertTrue(checks.impact_issue(self.req,"中","操作员仍自行检查，已对设备进行了把关。"))
        self.assertTrue(checks.impact_issue(self.req,"低","仅限小型设备免予独立复核，适用数量少。"))
        self.assertTrue(checks.impact_issue(self.req,"中","观察期内没有同类案例。"))
        self.assertIn("绕过",trend_risk.assessment_note(dict(pathPending=True)))

    def test_permitted_reasoned_alternative_is_not_raised_automatically(self):
        self.req["policyQuotes"].append("所有设备启动前均由独立的安全员检查，异常会自动拦截。")
        good="虽由操作员自行检查，仍有独立的安全员检查，并对异常自动拦截，故影响有限。"
        self.assertFalse(checks.impact_issue(self.req,"中",good))
        self.assertFalse(checks.impact_issue(self.req,"高","操作员可能让故障设备未经复核直接运行，造成严重损失。"))
        self.assertTrue(checks.impact_issue(self.req,"高","这是非常重大的风险。"))

    def test_no_path_in_absence_of_evidence(self):
        self.assertFalse(checks.critical_path(dict(self.req,policyQuotes=[])))
        self.assertFalse(checks.critical_path(dict(self.req,policyQuotes=["所有设备须由独立人员检查。"])))
        self.assertFalse(checks.critical_path(dict(self.req,externalQuotes=["设备可以根据情况复核。"])))
        self.assertFalse(checks.critical_path(dict(self.req,policyQuotes=["不得免予独立复核。"])))

    def test_a_shared_exception_is_not_evidence_of_an_invented_safeguard(self):
        self.assertTrue(checks.impact_issue(self.req,"中","小型设备免予独立复核，但仍有门禁拦截保护。"))
        self.assertTrue(checks.impact_issue(self.req,"中","小型设备仍没有独立复核。"))

    def test_plan_rejects_last_day_in_acceptance_without_rejecting_valid_text(self):
        quote="确需延展时，应在原限期届满前通知货主新的日期。"
        req=dict(id="transport",requirement=quote,title="延展办理",status="未满足",gap="延展通知晚于原限期。",
                 externalQuotes=[quote],policyQuotes=["限期满次日通知。"],departments=["仓运部"])
        task=dict(title="修订延展通知条款",dimension="制度",covers=["transport"],owner="仓运部",days=8,
                  next="原限期届满前通知货主。",acceptance="生效制度明确在原限期届满前通知新日期。",
                  evidence="生效条文及发布记录。")
        item=dict(id="transport",advice="将延展通知前置到原限期内。",actions=[task])
        issues={}
        self.assertTrue(risk_ai._plan(req,item,issues),issues)
        task.update(acceptance="通知时间须早于原限期届满日。")
        self.assertIsNone(risk_ai._plan(req,item,issues))
        self.assertIn("截止时点",issues[req["id"]])


class History(unittest.TestCase):
    def setUp(self):
        self.st,self.b,self.p=build()
        self.b["day"]="2025-01-01"
        self.assertEqual(remediation.attach(self.st,self.b),1)
        self.old=self.p["work"][0]
        self.next=next_batch(self.st,self.b)

    def test_same_control_different_assessment_date(self):
        self.next["day"]="2025-01-02"
        self.assertEqual(remediation.attach(self.st,self.next),2)
        self.assertFalse(remediation.task_reviews(self.st,self.p))
        self.assertEqual(self.old["source"]["batch"],self.b["id"])

    def test_reuse_same_primary_source_despite_different_supplement(self):
        new=self.next["rows"][0]
        new["evidence"].append(dict(policy="P",sid="aux",quote="设备报废时移交档案。"))
        new["status"]="部分满足"
        new["code"]="renumbered"
        self.assertEqual(remediation.attach(self.st,self.next),1)
        self.assertEqual(remediation.attach(self.st,self.next),0)
        self.assertEqual(self.old["source"]["batch"],self.next["id"])
        self.assertEqual(len(self.p["work"]),2)

    def test_separate_permissions_in_one_paragraph(self):
        self.next["rows"][0].update(conflictQuote="在保修期外仅保留两个月。")
        self.assertEqual(remediation.attach(self.st,self.next),2)
        self.assertEqual(self.old["source"]["batch"],self.b["id"])

    def test_confirmed_replacement_only_in_view(self):
        self.next["rows"][0].update(status="满足",risk={},actions=[])
        before=deepcopy(self.st)
        result=remediation.task_reviews(self.st,self.p)
        self.assertEqual(result[self.old["id"]]["kind"],"history")
        self.assertEqual(result[self.old["id"]]["latest"],self.next["id"])
        self.assertEqual(self.st,before)
        self.assertFalse(self.old.get("taskReview"))

    def test_unverified_and_progressed_tasks_are_never_archived(self):
        row=self.next["rows"][0]
        for flag in ({"unavailable":True},{"status":"待补证"},{"risk":{"needsReview":True}}):
            with self.subTest(flag=flag):
                self.next["rows"]=[dict(row,**flag)]
                outcome=remediation.task_reviews(self.st,self.p).get(self.old["id"],{})
                self.assertNotEqual(outcome.get("kind"),"history")
        self.next["rows"]=[dict(row,status="满足",actions=[],risk={})]
        self.old.update(progress=60,status="进行中",proofIds=["sample"])
        before=deepcopy(self.st)
        self.assertEqual(remediation.task_reviews(self.st,self.p)[self.old["id"]]["kind"],"review")
        self.assertEqual(self.st,before)

    def test_replaced_dimension_does_not_leak_into_current_plan(self):
        self.next["rows"][0]["actions"]=[action("流程")]
        self.assertEqual(remediation.attach(self.st,self.next),1)
        self.assertEqual(self.old["source"]["batch"],self.b["id"])
        links=remediation.links(self.st,self.next["id"],self.next["rows"][0]["id"])
        self.assertNotIn(self.old["id"],[t["id"] for t in links])
        self.assertEqual(remediation.task_reviews(self.st,self.p)[self.old["id"]]["kind"],"history")

    def test_weighted_coverage_requires_complete_nonoverlapping_fact_ids(self):
        batch=dict(factsCount=4,rows=[dict(status="满足",factIds=["a","b"]),dict(status="部分满足",factIds=["c"]),
                                          dict(status="待补证",factIds=["d"])])
        self.assertEqual(portfolio.coverage_rates(batch)["coverageRate"],33.3)
        self.assertEqual(portfolio.fact_coverage(batch),dict(factFull=2,factPartial=1,factRate=50.0))
        batch["rows"][0]["unavailable"]=True
        self.assertEqual(portfolio.fact_coverage(batch)["factFull"],0)
        batch["rows"][0].update(factIds=["a","d"])
        self.assertFalse(portfolio.fact_coverage(batch))
        batch.update(factsCount=3)
        self.assertFalse(portfolio.fact_coverage(batch))

    def test_text_and_formal_denominators_remain_separate(self):
        batch=dict(textOnly=True,factsCount=2,rows=[dict(status="待补证",textStatus="满足",factIds=["a","b"])])
        self.assertEqual(portfolio.fact_coverage(batch)["factRate"],100)
        self.assertEqual(portfolio.fact_coverage(dict(batch,textOnly=False))["factRate"],0)
