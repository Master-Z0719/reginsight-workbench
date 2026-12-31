"""No uploaded materials, case IDs, real model or live workspace. Generic controls under varied wording."""
import copy
import unittest
from datetime import date, timedelta

from workbench import consistency, controls, focus, planning, reglens, risk_ai, trend_risk, remediation
from workbench.tests.test_control_review import sample_reg, run, policy, answer
from workbench.tests.test_trend_risk import FLAG, OPTIONS, batch_for, mock_gap
from workbench.util import UserError


class Periods(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.feed = reglens.load()
        cls.earlier = cls.feed.last
        cls.now = (date.fromisoformat(cls.earlier)+timedelta(days=13)).isoformat()

    def test_use_explicit_last_covered_day_and_keep_asof(self):
        for days in (30,90,180):
            b = batch_for(mock_gap("未规定跟进责任人和处理期限"),day=self.now)
            trend_risk.evaluate(b,dict(OPTIONS,window=days),self.feed,trend_end=self.earlier)
            self.assertEqual(b["day"],self.now)
            self.assertEqual(b["riskConfig"]["lagDays"],13)
            self.assertEqual(b["riskConfig"]["period"],reglens.range_for(self.earlier,days))
            self.assertFalse(b["riskConfig"]["warning"])
            self.assertTrue(b["rows"][0]["risk"]["usable"])
            self.assertEqual(b["rows"][0]["risk"]["trend"]["period"]["end"],self.earlier)
            self.assertNotEqual(trend_risk.fingerprint(OPTIONS,self.feed,self.now),
                                trend_risk.fingerprint(OPTIONS,self.feed,self.earlier))

    def test_no_future_leakage_or_implicit_rollback(self):
        future = self.now
        past = (date.fromisoformat(self.earlier)-timedelta(days=17)).isoformat()
        for asof, end in ((past,self.earlier),(past,future),(future,past),(future,"bad")):
            with self.assertRaises(UserError):
                trend_risk.observation(asof,self.feed,90,end)
        self.assertTrue(trend_risk.observation(future,self.feed,90)[1])
        self.assertTrue(trend_risk.observation(self.feed.first,self.feed,90)[1])
        self.assertFalse(trend_risk.observation(past,self.feed,90)[1])
        self.assertEqual(trend_risk.observation(past,self.feed,90)[0]["end"],past)

    def test_unavailable_distinct_from_no_candidates(self):
        first=batch_for(mock_gap("零件未更换",title="挂锁",domain="车间",requirement="更换零件",current="车间挂锁"),title="车间")
        second=copy.deepcopy(first)
        second["day"]=self.now
        for b in (first,second):
            trend_risk.evaluate(b,OPTIONS,self.feed)
        self.assertFalse(first["riskConfig"]["warning"])
        self.assertTrue(second["riskConfig"]["warning"])
        self.assertNotEqual(first["rows"][0]["risk"]["trendReason"],second["rows"][0]["risk"]["trendReason"])


class Findings(unittest.TestCase):
    def test_last_day_counterexample_is_retried_and_corrected(self):
        rule="应在维护许可到期前将变更安排告知值班员。"
        inner="维护许可最后一日才获批的，下一营业日告知值班员。"
        d,_=sample_reg([("第三条",[rule])])
        def model(g,data):
            f=g["facts"][0]
            if g.get("issues") or data["phase"]=="review":
                return [answer(f,"未满足",gap="最后一日批准将延迟通知。",advice="要求到期前完成通知。",
                               reason="最晚批准时会过期。",conflictQuote=inner)]
            return [answer(f,reason="最晚批准的将晚于期限，仍视为满足。")]
        engine,result=run(d,[policy(inner)],model)
        self.assertTrue(any(g.get("issues") for c in engine.calls for g in c["input"]["groups"]))
        self.assertEqual(result[0]["status"],"未满足")
        self.assertEqual(result[0]["conflictQuote"],inner)

    def test_misleading_positive_and_persistently_unproven_are_not_accepted(self):
        for reason in ("归档状态隐含明确办理期限。","尚不能认定完全覆盖。","可能导致超期。"):
            d,_=sample_reg([("第二条",["台账应记录工单截止时间。"])])
            _,rows=run(d,[policy("只记录工单状态。")],lambda g,data:[answer(g["facts"][0],reason=reason)])
            self.assertEqual((rows[0]["status"],rows[0]["level"]),("待补证","待评估"))
            self.assertTrue(rows[0]["unavailable"])
            self.assertFalse(rows[0]["gap"])

    def test_unrelated_dates_and_negation_do_not_trigger(self):
        d,_=sample_reg([("第五条",["延期最多七个工作日。"])])
        _,rows=run(d,[policy("初次办理期限为二十个工作日。延期最多五个工作日。")],
                   lambda g,data:[answer(g["facts"][0],reason="延期更短，不会超期。")])
        self.assertEqual(rows[0]["status"],"满足")

    def test_upper_limit_or_minimum_without_subject_assumptions(self):
        for rule,local in [("设备报警后六小时内通知驻场工程师。","设备报警后九小时内通知驻场工程师。"),
                           ("原始校准档案应保存至少十年。","原始校准档案应保存三年。")]:
            d,_=sample_reg([("第七条",[rule])])
            _,rows=run(d,[policy(local)],lambda g,data:[answer(g["facts"][0],"部分满足",
                      label="设备管理时限",gap="内规期限较宽。",reason="期限有差异。")])
            self.assertNotEqual(rows[0]["status"],"部分满足")
            self.assertTrue(rows[0]["unavailable"])

    def test_no_evidence_claim_with_direct_quote_returns_for_recheck(self):
        d,_=sample_reg([("第六条",["开机后四小时内执行设备校准。"])])
        _,rows=run(d,[policy("开机后三小时内执行设备校准。")],lambda g,data:[
            answer(g["facts"][0],"待补证",reason="未发现相关制度原文。")])
        self.assertIn("所引内规",rows[0]["reason"])

    def test_different_start_points_need_upstream_evidence(self):
        d,_=sample_reg([("第九条",["检测完成后六小时内提交检验数据并入库。"])])
        one=policy("检测中心收到检验数据后立即入库。")
        two=policy("检测完成后五小时内提交数据。",key="aux")
        def model(g,data):
            return [answer(g["facts"][0],evidence=[dict(policy="p",sid="t1")]+
                ([dict(policy="aux",sid="t1")] if g.get("issues") or data["phase"]=="review" else []))]
        engine,rows=run(d,[one,two],model)
        self.assertEqual(rows[0]["status"],"满足")
        self.assertEqual(len(rows[0]["evidence"]),2)
        self.assertTrue(any("上游" in str(r["input"]["groups"]) for r in engine.calls))

    def test_annex_and_base_field_cannot_be_silently_contradictory(self):
        g={"facts":[dict(id="A",principal="A",sid="A",quote="登记设备编号和操作人员姓名"),
                    dict(id="B",principal="A",sid="B",quote="设备编号填写制造商编号")]}
        data=[dict(label="登记设备编号",ids=["A"],result=dict(status="部分满足",gap="未登记设备编号",
                   reason="缺少对应字段",evidence=[dict(policy="p",sid="a")])),
              dict(label="设备编号填写",ids=["B"],result=dict(status="待补证",reason="待补充",evidence=[]))]
        self.assertIn(1,consistency.group_issues(g,data))

    def test_referenced_source_gets_read_only_sibling_judgments(self):
        d,_=sample_reg([("第一条",["发现异常时，按第二条处理。"]),("第二条",["检修岗立即停止设备运行。"])])
        model,rows=run(d,[policy("发现异常后检修岗立即停止设备运行。")],
                       lambda g,data:[answer(g["facts"][0])])
        review=[i["input"] for i in model.calls if i["input"]["phase"]=="review"][0]
        self.assertIn("linkedChecks",review["groups"][0])
        self.assertEqual(len(rows),2)

    def test_omitted_source_rules_recovered_only_verbatim(self):
        d,c=sample_reg([("第七条",["设备台账应保存。"])])
        extra="保管期限不得少于四年。"
        c["reg"]["parts"][0]["text"]+=extra
        c["coverage"][0]["audit"]=dict(lost=[dict(quote=q) for q in (extra,extra,"必须额外安装定位装置。")])
        _,d["sources"]=controls.index(c)
        results=controls.prepare(d)
        self.assertEqual([f["quote"] for f in results[0]["facts"]],["设备台账应保存。",extra])
        self.assertEqual(len(d["groups"][0]["facts"]),1)
