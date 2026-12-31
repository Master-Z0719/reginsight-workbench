"""Check control semantics without a model, customer materials or product-specific IDs."""
import copy
import unittest

from workbench import bounds, controls, planning
from workbench.tests.test_control_review import answer, policy, run, sample_reg


class DecisionEdges(unittest.TestCase):
    def test_lead_time_and_delay_have_opposite_directions(self):
        for left, right, direction in (
            ("开机三小时前完成准备", "开机四小时前完成准备", "更严"),
            ("至少提前两个工作日排班", "提前一个工作日排班", "更宽"),
            ("开机后三小时内上传记录", "开机后四小时内上传记录", "更宽"),
            ("每月15日前报送", "每月十日前报送", "更严"),
            ("抽检占比≥7.5%", "抽检占比不低于10%", "更严"),
            ("不得低于实际到货总量的百分之六", "不低于实际到货总量的3%", "更宽"),
            ("上限7日", "至少提前7日", ""),
        ):
            with self.subTest(left=left,right=right):
                self.assertEqual(bounds.relation(bounds.scan(left)[0],bounds.scan(right)[0]), direction)

    def test_trigger_boundaries_keep_action_scope_and_inclusion(self):
        for a,b,issue in (
            ("参会人数达到一百人时须登记。","参会人数超过100人时须登记。",True),
            ("报废比例≥7%时复核。","报废比例>7%时复核。",True),
            ("剩余备件≤6件时申请补充。","剩余备件低于六件时申请补充。",True),
            ("接收量达到二百台时抽检。","接收量达到200台时抽检。",False),
            ("接收量超过二百台时抽检。","接收量达到200台时抽检。",False),
            ("接收量达到二百台时抽检。","发货量超过200台时抽检。",False),
            ("参会人数达到一百人时须登记。","参会人数超过100人时须登记。等于100人时也登记。",False),
        ):
            with self.subTest(a=a,b=b):
                values=bounds.inspect([dict(quote=a)],[dict(quote=b)],dict(status="满足"))
                self.assertEqual(any("临界点" in v for v in values),issue)

    def test_unfounded_success_is_rechecked_and_can_be_corrected(self):
        ext="扫码人数达到五十人时通知管理员。"
        inner="扫码人数超过50人时通知管理员。"
        d,_=sample_reg([("第九条",[ext])])
        def review(g,data):
            f=g["facts"][0]
            return [answer(f,"未满足",gap="未覆盖恰好五十人的情形。",advice="触发条件应包含等号。",
                           conflictQuote=inner) if g.get("issues") else answer(f)]
        ai,rows=run(d,[policy(inner)],review)
        self.assertEqual(rows[0]["status"],"未满足")
        self.assertTrue(any("临界点" in str(x["input"]) for x in ai.calls))

    def test_bare_reference_needs_proof_from_the_other_document(self):
        requirement="入库验收记录应当由质检员签名。"
        d,_=sample_reg([("第一条",[requirement])])
        direct=policy("入库验收依《验收细则》执行。")
        manual=policy(requirement,key="aux",name="验收细则")
        for policies in ([direct],[direct,manual]):
            _,rows=run(d,policies,lambda g,data:[answer(g["facts"][0])])
            self.assertEqual(rows[0]["status"],"待补证")
            self.assertIn("配套制度",rows[0]["reason"])
        _,rows=run(d,[direct,manual],lambda g,data:[answer(g["facts"][0],evidence=[
            dict(policy="p",sid="t1"),dict(policy="aux",sid="t1")])])
        self.assertEqual(rows[0]["status"],"满足")
        self.assertFalse(bounds.referral_only([dict(quote="质检员签名后，归档依《档案管理规程》执行。")]))

    def test_generated_prose_uses_known_document_titles_only(self):
        doc="D"+"a5"*10
        other="D"+"79"*10
        docdef=dict(id=doc,title="《工程审查细则》")
        row=dict(id=doc,gap=f"内规{doc}第四条不够清晰。",current=f"《{doc}》本周修正。",advice=f"复核{other}。",
                 evidence=[dict(policy=doc,quote=doc)],basisQuote=doc, conflictQuote=doc, policies=[doc])
        old=copy.deepcopy(row)
        value=controls.readable(row,[docdef])
        self.assertEqual(row,old)
        self.assertEqual(value["gap"],"内规《工程审查细则》第四条不够清晰。")
        self.assertEqual(value["current"],"《工程审查细则》本周修正。")
        for k in ("id","evidence","advice","basisQuote","conflictQuote","policies"):
            self.assertEqual(value[k],old[k])
        inputs=[policy("同意存档。",key=doc,name="工程审查细则")]
        external,_=sample_reg([("第七条",["同意存档。"])])
        _,rows=run(external,inputs,lambda g,x:[answer(g["facts"][0],current=f"参见{doc}第一款。",
                                         evidence=[dict(policy=doc,sid="t1")])])
        self.assertEqual(rows[0]["current"],"参见《工程审查细则》第一款。")
        self.assertEqual(rows[0]["policies"],[doc])

    def test_jointly_issued_document_does_not_override_the_local_actor(self):
        b=dict(policies=[dict(id="one",department="物业管理部与资产管理部")])
        def who(q):return planning.owners(b,dict(evidence=[dict(policy="one",quote=q)]))
        self.assertEqual(who("第四条　物资保障部每周核对入库件数。"),(["物资保障部"],"条文职责"))
        self.assertEqual(who("第五条　由质量管理部负责留存检验证明。"),(["质量管理部"],"条文职责"))
        self.assertEqual(who("第六条　向厂务部提交计划。"),(["物业管理部","资产管理部"],"制度归属"))
