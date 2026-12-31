"""Independent control fixtures covering context, numeric provenance and retry boundaries."""
from copy import deepcopy
import unittest
from workbench import consistency,planning,reglens,risk_ai,row_context,trend_risk
from workbench.tests.test_control_review import answer,policy,run,sample_reg


class ClauseContext(unittest.TestCase):
    def setUp(self):
        self.line="确需延展的，应在原限期届满前通知货主新的日期。"
        self.article="第六条 堆场接收冷藏货物后应在七个工作日内安排检验。"+self.line+"延展仅限一次，最长两个工作日。其他收费标准为八元。"
        self.row=dict(id="transport",title="延展办理",domain="货物受理",requirement=self.line,
                      current="允许到期后再发出通知。",gap="延展期间未及时通知货主。",status="部分满足",
                      quotes=[self.line],sourceRefs=[dict(sid="clause")],evidence=[dict(quote="原限期届满后才发出通知。")])
        self.batch=dict(sourceIndex={"clause":self.article,"elsewhere":"设备维护后四个工作日内发送回访登记。"})
        self.fact="冷藏货物办理延展未履行通知义务。"
        def record(fact):
            return dict(topic="冷藏货物",published="2025-02-06",facts=fact,risks=["运输"],causes=["办理不当"],company="应隐藏")
        self.feed=reglens.Feed(tuple(map(record,[self.fact,"冷藏货物交付后未回访。"])),"2024-01-01","2026-01-01","transport")
        self.span=reglens.range_for("2025-02-21",30)

    def test_same_parent_recovers_context_but_not_another_control(self):
        rich=row_context.enrich(self.row,self.batch)
        self.assertNotIn("sourceContext",self.row)
        self.assertIn("冷藏货物",str(rich["sourceContext"]))
        self.assertNotIn("其他收费",str(rich["sourceContext"]))
        self.assertEqual(rich["linkedLimits"],["延展仅限一次，最长两个工作日"])
        self.assertFalse(reglens.candidates(self.feed,self.row,"",self.span,expand=True))
        found=reglens.candidates(self.feed,rich,"",self.span,expand=True)
        self.assertEqual([p["fact"]for p in found],[self.fact])
        self.assertNotIn("应隐藏",str(risk_ai.blind(rich,found)))

    def test_invalid_or_missing_anchor_cannot_promote_other_articles(self):
        for source in ("elsewhere","not-a-source"):
            r=row_context.enrich(dict(self.row,sourceRefs=[dict(sid=source)]),self.batch)
            self.assertNotIn("sourceContext",r)
        self.assertEqual(row_context.enrich(self.row,{}),self.row)
        article=self.line+"入库检验须在十个工作日内完成。"
        self.assertFalse(row_context.enrich(self.row,dict(sourceIndex={"clause":article}))["linkedLimits"])

    def test_comma_does_not_extend_a_limit_to_unrelated_duties(self):
        for extra,expected in (("延展仅限一次，最长两个工作日，其他工单七日内结转。",["延展仅限一次，最长两个工作日"]),
                               ("上述货款应在三个工作日内付清。",[]),
                               ("每次装卸不得超过五小时。",[]),
                               ("累计不得超过三个工作日。",["累计不得超过三个工作日"])):
            with self.subTest(extra=extra):
                r=row_context.enrich(self.row,dict(sourceIndex={"clause":self.line+extra}))
                self.assertEqual(r["linkedLimits"],expected)

    def test_retain_same_action_limit_and_single_verified_department(self):
        req=dict(risk_ai.context(row_context.enrich(self.row,self.batch)),
                 departments=["仓运部"],departmentSource="条文职责")
        action=dict(title="修订延展通知流程条款",dimension="制度",covers=["transport"],owner="业务主管部门",
                    days=12,next="原期限届满前通知货主，保留最长两个工作日的延展限制。",
                    acceptance="制度明确延展决定须在原限期内通知，通知内容包括新日期。",evidence="经批准的制度条文与发布凭证。")
        item=dict(id="transport",advice="将通知前置到原期限内。",actions=[action])
        for owner in ("本行仓运部","业务主管部门","仓运部门","","由系统绑定"):
            action["owner"]=owner
            result=risk_ai._plan(req,item)
            self.assertEqual(result["actions"][0]["owner"],"仓运部")
            self.assertEqual(action["owner"],owner)
        action["owner"]="陈某"
        self.assertIsNone(risk_ai._plan(req,item))
        action["owner"]="业务主管部门"
        self.assertIsNone(risk_ai._plan(dict(req,departments=["仓运部","物流部"]),item))
        self.assertIsNone(risk_ai._plan(dict(req,linkedLimits=[]),item))
        for invalid in ("七个工作日","二十个工作日","两个自然日"):
            trial=deepcopy(item)
            trial["actions"][0]["next"]=action["next"].replace("两个工作日",invalid)
            self.assertIsNone(risk_ai._plan(req,trial))

    def test_gap_quotes_use_literal_origin_before_clause_normalization(self):
        req=dict(id="entry",gap="设备交接清册遗漏签名；交接人员未签名。",patterns=[dict(ref="x",topic="设备交接",fact="设备交接时未签名。")])
        entry=dict(ref="x",controlQuote=req["gap"],factQuote="设备交接时未签名。")
        result=dict(id="entry",links=[entry],reason="两项均涉及交接人员未签名。")
        self.assertTrue(risk_ai._links(req,result))
        entry["controlQuote"]=req["gap"].replace("；","，")
        self.assertFalse(risk_ai._links(req,result))
        req["gap"]="设备交接已登记，签名缺失。"
        entry["controlQuote"]="设备交接已登记"
        self.assertFalse(risk_ai._links(req,result))


class RatingProvenance(unittest.TestCase):
    def setUp(self):
        self.req=dict(id="inspection",gap="部分订单免于抽检",choices={"高":{"level":"高"},"中":{"level":"中"}},
                      policyQuotes=["小于三十七件的批次免于抽检。","非标准产品检验比例不得低于百分之八。"],
                      externalQuotes=["交货前必须抽检。"],trend=dict(sample=[dict(id="test")],change=-2))
        self.item=dict(id="inspection",impact="高",level="高",impactReason="小于37件可跳过抽检，无法排除不合格品。",
                       trendReason="本期同类披露减少，仍需防止未经抽检的产品放行。",caseRefs=["test"])
    def test_sourced_trigger_different_script_and_identical_direction(self):
        for msg in ("小于37件的批次免予抽检。","不足三十七件可跳过抽检。","检验比例不得低于8%。"):
            self.assertIsNotNone(risk_ai._rate(self.req,dict(self.item,impactReason=msg)),msg)
    def test_reject_flipped_bound_new_unit_unsupported_count_and_made_up_case(self):
        for msg in ("超过37件允许放行。","小于37笔可免检。","小于38件直接放行。","处罚不足37件。","本期共有三十七宗。","样本占比22%。","比例低于8%。","抽检比例不得超过8%。"):
            self.assertIsNone(risk_ai._rate(self.req,dict(self.item,impactReason=msg)),msg)
        for field,value in (("caseRefs",["fake"]),("trendReason","本期不足37件。"),("trendReason","本期处罚上升。")):
            self.assertIsNone(risk_ai._rate(self.req,dict(self.item,**{field:value})))
    def test_delay_needs_evidence_of_consequence(self):
        req=dict(self.req,gap="通知期限超过原定时限。",level="高")
        self.assertTrue(risk_ai.review_impact(req))
        failures={}
        self.assertIsNone(risk_ai._rate(req,dict(self.item,impactReason="通知期限放宽。"),failures))
        self.assertIn("后果",failures[req["id"]])
        self.assertTrue(risk_ai._rate(req,dict(self.item,impactReason="延迟期间仍可未经检查直接放行。")))
        self.assertTrue(risk_ai._rate(req,dict(self.item,level="中",impact="中",impactReason="已有检查，但结果通知过晚。")))

    def test_quoted_ordinal_is_not_an_enforcement_count(self):
        req=dict(self.req,policyQuotes=["第十九条 生产线温度超过十七度时关闭，到场后四十分钟内交接。"])
        for msg in ("第十九条对交接的40分钟要求未覆盖异地操作。","第19条要求40分钟内交接。"):
            self.assertTrue(risk_ai._condition_numbers(req,msg))
        for msg in ("第十八条要求40分钟内交接。","未复核十九条生产记录。","第19条要求四十天内交接。"):
            self.assertFalse(risk_ai._condition_numbers(req,msg))

    def test_percentage_with_explicit_denominator(self):
        req=dict(self.req,policyQuotes=["报损数量不超过当日入库总数的百分之七时可简化检查。"])
        self.assertTrue(risk_ai._condition_numbers(req,"7%以内可简化检查。"))
        self.assertFalse(risk_ai._condition_numbers(req,"超过7%可简化检查。"))
        self.assertFalse(risk_ai._condition_numbers(req,"超过百分之七可简化检查。"))
    def test_fallback_note_contains_no_score_or_model_payload(self):
        for use in (False,True):
            risk=dict(assessedBy="AI 回复未通过校验",usable=use,ratingIssue="raw_failure",score=77,choices={})
            public=trend_risk.display_batch(dict(riskConfig=dict(rule="a"),rows=[dict(risk=risk)]))["rows"][0]["risk"]
            self.assertIn("原条款",public["assessmentNote"])
            self.assertNotIn("raw_failure",str(public))
            self.assertNotIn("77",str(public))


class EvidenceReview(unittest.TestCase):
    def test_provided_handbook_must_be_read_but_no_assumption_about_unseen_appendix(self):
        text="库管员应在装箱前复核温度记录。"
        doc,_=sample_reg([("第八条",[text])])
        def model(g,d):
            if g.get("issues"):
                return [answer(g["facts"][0],reason="手册已明确核温要求。")]
            return [answer(g["facts"][0],"待补证",sid="",deferredTo="《库房操作手册》",reason="缺少配套的库房操作手册。")]
        inputs=[policy(text,name="库房操作手册")]
        _,rows=run(doc,inputs,model)
        self.assertEqual(rows[0]["status"],"满足")
        def appendix(g,d):
            return [answer(g["facts"][0],"待补证",sid="",deferredTo="库房操作手册附件一",reason="缺少附件一。")]
        _,rows=run(doc,inputs,appendix)
        self.assertEqual(rows[0]["status"],"待补证")
        self.assertFalse(rows[0].get("unavailable"))

    def test_disputed_scope_locates_material_without_assuming_coverage(self):
        text="本办法适用于外包仓库的冷藏箱交接。"
        doc,_=sample_reg([("第三条",[text])])
        def model(g,data):
            f,=g["facts"]
            if not g.get("issues"):
                return [answer(f,"待补证",sid="",current="输入无内部制度。",reason="材料仅有外规。")]
            self.assertEqual(g["evidenceHints"][0],dict(policy="p",sid="t1"))
            return [answer(f,reason="本项适用范围一致。")]
        m,rows=run(doc,[policy("外包仓库的冷藏箱交接适用本规程。")],model)
        self.assertEqual(rows[0]["status"],"满足")
        self.assertEqual(len(m.calls),4)
        def false_missing(g,d):
            return [answer(g["facts"][0],"待补证",sid="",reason="未提供银行内部制度。")]
        _,rows=run(doc,[policy(text)],false_missing)
        self.assertTrue(rows[0]["unavailable"])

    def test_referral_is_distinct_from_compliance_of_referred_procedure(self):
        fact=dict(quote="仓库发现温度异常，按本办法第七条办理。")
        row=dict(status="待补证",reason="已转交质控部，但后续时限有冲突。",
                 evidence=[dict(quote="仓库发现温度异常时转交质控部。")])
        p=dict(relatedIds={"a":["z"]})
        self.assertTrue(consistency.reference_issues([fact],row,p,{"id":{}},[],""))
        self.assertFalse(consistency.reference_issues([fact],row,p,{"id":{}},["运输手册"],"运输手册"))
        self.assertFalse(consistency.reference_issues([dict(quote="异常应登记。")],row,p,{"id":{"text":"原文"}},[],""))

    def test_explicit_waiver_may_override_partial_on_review(self):
        text="值班人员在每次开机前须独立复核温度。"
        local="夜班免予独立复核。"
        doc,_=sample_reg([("第二条",[text])])
        def model(g,data):
            return [answer(g["facts"][0],"未满足" if g.get("issues") else "部分满足",
                           gap="夜班免予复核，存在绕行。",reason="夜班可绕过独立复核。",conflictQuote=local if g.get("issues") else "")]
        _,rows=run(doc,[policy(local)],model)
        self.assertEqual(rows[0]["status"],"未满足")
        self.assertEqual(rows[0]["conflictQuote"],local)
    def test_retention_is_a_lower_bound_not_a_permanent_embargo(self):
        req=dict(externalQuotes=["校准数据至少保存九个月。"])
        self.assertTrue(planning.boundary_issue(req,"保存期限为九个月。"))
        self.assertFalse(planning.boundary_issue(req,"最低保存期限为九个月。"))
        self.assertFalse(planning.boundary_issue(req,"保存期限为九个月以上。"))
        for msg in ("取消全部自动删除。","验收时应无自动清理条款。","不再保留自动销毁功能。"):
            self.assertTrue(planning.scope_issue(req["externalQuotes"][0],msg),msg)
        self.assertFalse(planning.scope_issue(req["externalQuotes"][0],"保存期限内禁止自动删除。"))
        self.assertFalse(planning.scope_issue("校准数据至少保存九个月，禁止自动删除。","禁止自动删除。"))
