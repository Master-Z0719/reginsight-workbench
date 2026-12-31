"""No uploaded materials, case IDs, real model or live workspace. Generic controls under varied wording."""
import copy
import unittest
from datetime import date, timedelta

from workbench import consistency, controls, focus, planning, reglens, risk_ai, trend_risk, remediation
from workbench.tests.test_control_review import sample_reg, run, policy, answer
from workbench.tests.test_trend_risk import FLAG, OPTIONS, batch_for, mock_gap
from workbench.util import UserError



class PlanningTests(unittest.TestCase):
    def setUp(self):
        self.official = "固定设施操作管理要求"
        self.rule = "开机前确认维护责任人和办理期限。"
        self.gap = "工单未明确维护责任人和办理期限。"
        self.quoted = "第七条　设备管理部负责填报工单并转交运行岗，维修小组接收后处置。"
        self.row = mock_gap(self.gap,title="工单处置",domain="设备运维",requirement=self.rule,
                        current=self.quoted,evidence=[dict(policy="P",sid="H77",quote=self.quoted)],
                        quotes=[self.rule],sourceRefs=[dict(sid="old",appendix=False)])
        self.batch = batch_for(self.row, title=self.official, external="E",version="V1",
                            policies=[dict(id="P",title="设备工单办法",department="财务部",version="V1")])
        self.req = dict(risk_ai.context(self.row,self.official),departments=["设备管理部"],
                        policyTitles=["设备工单办法"],related=[])
        self.action = dict(dimension="制度",title="完善设备工单办法",owner="设备管理部",days=9,
                           targetQuote="未明确维护责任人和办理期限",next="增加工单经办人及处理期限登记。",
                           acceptance="抽查工单可查到每笔维护责任人和办理期限。",evidence="生效后的工单办法及已办结的工单样本")
        self.item = dict(id=self.row["id"],advice="新增两项登记内容。",actions=[self.action])

    def test_responsible_department_takes_precedence_and_recipient_is_not_owner(self):
        self.assertEqual(planning.owners(self.batch,self.row),(["设备管理部"],"条文职责"))
        other=copy.deepcopy(self.row)
        other["evidence"][0]["quote"]="故障发生时，向资产管理部提交报告。"
        self.assertEqual(planning.owners(self.batch,other),(["财务部"],"制度归属"))
        self.assertTrue(risk_ai._plan(self.req,self.item))
        self.action["owner"]="财务部"
        self.assertIsNone(risk_ai._plan(self.req,self.item))

    def test_foreign_target_copy_and_missing_acceptance_guard(self):
        for change in (dict(title="修订《固定设施操作管理要求》"),
                       dict(next="修改外规，补齐内容。"),
                       dict(acceptance="检查"+self.action["next"]),
                       dict(acceptance="确认每笔工单写明维修责任人。"),
                       dict(acceptance="全部整改完成。"),
                       dict(evidence=self.action["acceptance"]),
                       dict(covers=["not-a-real-member"])):
            errors={}
            value=dict(self.item,actions=[dict(self.action,**change)])
            self.assertIsNone(risk_ai._plan(self.req,value,errors),change)
            self.assertTrue(errors[self.row["id"]])

    def test_retry_only_invalid_plan_with_exact_feedback(self):
        case=self
        class Reply:
            def __init__(self):self.calls=[]
            def chat(self,packet):
                requests=packet["input"]["rows"]
                self.calls.append(copy.deepcopy(requests))
                data=[]
                for req in requests:
                    value=copy.deepcopy(case.item)
                    value["id"]=req["id"]
                    if req["id"]==case.req["id"] and len(self.calls)==1:
                        value["actions"][0]["owner"]="外部单位"
                    data.append(value)
                return dict(rows=data)
        m=Reply()
        values=risk_ai._exchange(m,FLAG(),"trend-plan","", [self.req,dict(self.req,id="B")],
                                 risk_ai._plan,lambda _:None,failures={})
        self.assertEqual(set(values),{self.row["id"],"B"})
        self.assertEqual(len(m.calls[1]),1)
        self.assertIn("责任部门",m.calls[1][0]["issues"][0])
        self.assertNotIn("issues",self.req)

    def test_amendments_preserve_distinct_work_and_block_cross_scope(self):
        a=dict(self.row,level="中",requirement="首次校准须在七个工作日内完成。",
               gap="首次校准要求七个工作日，内规允许九个工作日。",
               advice="缩短首次校准时间。")
        b=dict(a,id="B",code="R-300",level="高",status="未满足",
               requirement="再次校准不得超过七个工作日。",
               gap="再次校准为九个工作日，超过七个工作日。",advice="缩短再次校准时间。")
        self.assertTrue(planning.common_repair(a,b))
        for change in (dict(domain="不同业务"),dict(evidence=[dict(policy="P2",sid="H77",quote=self.quoted)]),
                       dict(sourceRefs=[dict(sid="other")]),dict(controlScope=dict(subject=["另一主体"])),
                       dict(requirement="再次复核应在八个工作日内完成。",gap="超过八个工作日。"),
                       dict(requirement="复印工单须在七个工作日内完成。",gap="复印工单由七个工作日延至九个工作日。")):
            self.assertFalse(planning.common_repair(a,dict(b,**change)),change)
        batch=dict(self.batch,rows=[a,b])
        trend_risk.evaluate(batch,OPTIONS,reglens.load())
        self.assertEqual(batch["focusSummary"]["mergedCount"],1)
        self.assertEqual(a["focus"]["parent"],"B")
        self.assertEqual(b["level"],"高")
        self.assertEqual(len(remediation.missing({"matrixTasks":{}},batch)),1)
        self.assertEqual(remediation.source(batch,b)["relatedChecks"][0]["id"],a["id"])
        self.assertNotEqual(remediation._key(batch,b),remediation._key(batch,dict(b,focus={})))

    def test_each_amendment_must_cover_related_checks(self):
        self.req["related"]=[dict(self.req,id="other")]
        self.assertFalse(risk_ai._plan(self.req,self.item))
        self.action["covers"]=[self.req["id"],"other"]
        self.assertTrue(risk_ai._plan(self.req,self.item))

    def test_unknown_control_is_not_graded_from_a_shared_topic(self):
        r=dict(self.row,domain="设备维护",title="开机管理",gap="每日设备预热时长不足。")
        self.assertFalse(reglens.candidates(reglens.load(),r,"设备管理",reglens.range_for(self.batch["day"],90),expand=True))
