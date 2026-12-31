"""Regression fixtures use unrelated operations. No workspace, model credentials or user data."""
from __future__ import annotations

from copy import deepcopy
import unittest

from workbench import bounds, consistency, controls, portfolio, synthesis
from workbench.tests.test_control_review import answer, policy, run, sample_reg
from workbench.util import UserError


class Boundaries(unittest.TestCase):
    def test_inclusive_amounts_across_units_and_different_scripts(self):
        for amount in ("肆仟陆佰元","四千六百元","4,600元","4600元","４６００元"):
            ext="同一库区内累计达到"+amount+"的，仓管须开启双人复点。"
            inner="按同批入库计。累计超过人民币4600元时启动双人复点。累计恰为4600元仍可直接入库。"
            self.assertTrue(bounds._lost_endpoint(ext,inner),amount)
        self.assertFalse(bounds._lost_endpoint(ext,inner.replace("4600元","4600美元")))
        self.assertFalse(bounds._lost_endpoint(ext,inner.replace("4600元","4601元")))

    def test_equal_separate_guarantee_and_incompatible_scopes(self):
        rule="装车达到七十箱时执行二次清点。"
        local="装车超过70箱时执行二次清点。"
        self.assertTrue(bounds._lost_endpoint(rule,local))
        self.assertFalse(bounds._lost_endpoint(rule,local,["装车恰好为70箱时也执行二次清点。"]))
        self.assertFalse(bounds._lost_endpoint(rule,"退货超过70箱时执行二次清点。退货恰为70箱时可直接入库。"))
        self.assertFalse(bounds._lost_endpoint(rule,"装车超过70箱时由调度安排卸货。"))
        self.assertTrue(bounds._lost_endpoint("余量≤18吨时触发停车保护。","余量小于十八吨时触发停车保护。"))

    def test_self_contradiction_challenged_without_hard_coding_a_decision(self):
        for phrase in ("内规较外规更宽松。","两者在临界值时不一致。","内部规定与外规直接冲突。"):
            self.assertTrue(consistency.admits_gap(phrase),phrase)
        for ok in ("叫法不一致，但实质相同。","原有标准并未放宽。","未见内规与外规不一致。",
                   "内规更严格，适用范围不一致。","外规较内规更宽松。","内规并未放宽了考核标准。"):
            self.assertFalse(consistency.admits_gap(ok),ok)
        rule="库存合计达到二十八件时，管理员应复点全部在库零件。"
        inner="库存合计超过28件时，管理员应复点全部在库零件。库存合计恰为28件时，按原结果直接放行。"
        d,_=sample_reg([("第一条",[rule])])
        def model(g,data):
            fact,=g["facts"]
            if not g.get("issues"):
                return [answer(fact,reason="临界值时不一致，内规较外规更宽松。")]
            return [answer(fact,"未满足",gap="刚好达到临界值时允许放行。",advice="将临界值纳入复点范围。",
                           conflictQuote=inner,reason="等值时允许跳过复点。")]
        m,rows=run(d,[policy(inner)],model)
        self.assertEqual(rows[0]["status"],"未满足")
        self.assertIn("临界", str(m.calls[1]["input"]["groups"][0]["issues"]))


class Recovery(unittest.TestCase):
    rules=["设备调试后录入序列号。","值班主管在开机前独立复核。","三班均须交接。"]
    local=["设备调试后入册序列号。","主管休假时可由操作员自行复核。","三班均须完成交接。"]

    def setUp(self):
        self.doc,_=sample_reg([("第五条",self.rules)])
        self.localpolicy=policy(*self.local)

    def test_scoped_retry_preserves_siblings_even_if_repair_is_dropped(self):
        def model(g,data):
            if g.get("issues"):
                self.assertEqual([f["quote"] for f in g["facts"]],[self.rules[1]])
                self.assertIn("三班",g["sources"][0]["text"])
                self.assertEqual(len(g["relatedDecisions"]),2)
                return []
            a,b,c=g["facts"]
            return [answer(a),answer(b,"未满足","t2",conflictQuote=self.local[1] if data["phase"]=="initial" else "无效证据"),
                    answer(c,sid="t3")]
        engine,rows=run(self.doc,[self.localpolicy],model)
        self.assertEqual(len(engine.calls),3)
        self.assertEqual([r["status"] for r in rows],["满足","待补证","满足"])
        self.assertEqual(rows[1]["reviewState"],"复核未完成")
        self.assertTrue(rows[1]["unavailable"])
        self.assertFalse(rows[1]["gap"] or rows[1]["advice"])
        self.assertEqual(rows[1]["evidence"][0]["sid"],"t2")
        summary=portfolio.execution(dict(files={}),dict(rows=rows,policies=[]),[])
        self.assertEqual((summary["held"],summary["failed"],summary["tasks"]),(0,1,0))

    def test_broken_partition_is_rebuilt_only_from_input(self):
        def model(g,data):
            facts=g["facts"]
            if data["phase"]=="initial":
                return [answer(f,sid=f"t{i+1}") for i,f in enumerate(facts)]
            if not g.get("issues"):
                return [answer(facts[0]),answer(facts[1],ids=["unknown"])]
            f,=facts
            self.assertEqual(g["draft"][0]["ids"], [f["id"]])
            if f["quote"]==self.rules[1]:
                return [answer(f,"未满足","t2",conflictQuote=self.local[1],gap="允许操作员自行复核。",
                               advice="独立复核，取消自核。")]
            return [answer(f,sid="t1" if f["quote"]==self.rules[0] else "t3")]
        engine,rows=run(self.doc,[self.localpolicy],model)
        retry=engine.calls[-1]["input"]["groups"]
        self.assertEqual(len(retry),2)
        self.assertEqual([g["facts"][0]["quote"] for g in retry],self.rules[1:])
        self.assertEqual([r["status"] for r in rows],["满足","未满足","满足"])
        self.assertFalse(any(r.get("unavailable") for r in rows))
        self.assertEqual(len({x for r in rows for x in r["factIds"]}),3)

    def test_unverifiable_reply_does_not_replace_real_evidence_boundary(self):
        def model(g,data):
            if g.get("issues"):
                return []
            a,b,c=g["facts"]
            return [answer(a),answer(b,sid="alien"),answer(c,"待补证",sid="",reason="缺少交接确认手册。")]
        _,rows=run(self.doc,[self.localpolicy],model)
        stats=portfolio.execution(dict(files={}),dict(rows=rows,policies=[]),[])
        self.assertEqual((stats["held"],stats["failed"]),(1,1))
        self.assertEqual([portfolio._display_state(r) for r in rows],["满足","复核未完成","待补证"])
        self.assertEqual([r["status"] for r in portfolio._catalog_results(dict(rows=rows))["R-042"]],
                         ["满足","复核未完成","待补证"])

    def test_lost_text_review_kept_out_of_missing_documents(self):
        _,rows=run(self.doc,[self.localpolicy],lambda g,d:[],True)
        self.assertEqual(len(rows),3)
        stats=portfolio._text_stats(dict(rows=rows,textOnly=True))
        self.assertEqual(stats["textCompared"],0)
        self.assertEqual(set(stats["textCodes"].values()),{"复核未完成"})


class Sources(unittest.TestCase):
    def test_numeric_qualifier_one_owner_one_citation(self):
        clause="抽检量不得低于入库总数的百分之十二，余数进一。"
        base="库管应检查当周到货部件。"
        doc,c=sample_reg([("第七条",[base])])
        c["reg"]["parts"][0]["text"]+=clause
        seg=c["coverage"][0]
        seg["items"][0].update(condition=clause.rstrip("。"),subject="库管")
        seg["audit"]=dict(lost=[dict(quote=clause),dict(quote=clause)])
        original=deepcopy(c)
        facts,doc["sources"]=controls.index(c)
        doc["groups"][0]["facts"]=list(facts.values())
        group,=controls.prepare(doc)
        self.assertEqual(len(group["facts"]),1)
        self.assertEqual(controls.quotes(group["facts"]),[base,clause])
        self.assertEqual(c,original)
        inner="抽检量为到货总数的百分之七。"
        _,rows=run(doc,[policy(inner)],lambda g,d:[answer(g["facts"][0],"未满足",
                   basisQuote=clause,conflictQuote=inner,gap="抽检比例不足。",advice="抽检比例至少为百分之十二。")])
        self.assertEqual(rows[0]["quotes"],[base,clause])
        self.assertEqual(rows[0]["status"],"未满足")
        self.assertEqual(rows[0]["controlScope"]["subject"],["库管"])

    def test_recover_distinct_condition_duties_only_when_literal(self):
        for lost in ("需调整班次的，须经车间负责人批准。","无人到岗的，应提交说明。"):
            doc,c=sample_reg([("第二条",["应在上岗前签到。"])])
            c["reg"]["parts"][0]["text"]+=lost
            seg=c["coverage"][0]
            seg["items"][0].update(condition=lost.rstrip("。"))
            seg["audit"]=dict(lost=[dict(quote=lost),dict(quote=lost),dict(quote="必须接收其他工厂的资料。")])
            facts,doc["sources"]=controls.index(c)
            doc["groups"][0]["facts"]=list(facts.values())
            p,=controls.prepare(doc)
            self.assertEqual(len(p["facts"]),2)
            self.assertEqual(p["facts"][1]["quote"],lost)
            self.assertNotIn(lost[:4], p["facts"][0]["condition"])

    def test_record_exists_does_not_prove_every_annex_field(self):
        g=dict(facts=[dict(id="a",principal="s",sid="s",quote="签署后按附表登记。"),
                      dict(id="b",principal="s",sid="t",quote="登记施工人员证书及证书期限。")])
        proof=[dict(policy="manual",sid="block")]
        values=[dict(ids=["a"],label="登记",result=dict(status="满足",reason="已包括所有字段。",evidence=proof)),
                dict(ids=["b"],label="证书期限",result=dict(status="部分满足",reason="少一项",gap="期限字段缺失。",evidence=proof))]
        self.assertIn(0,consistency.group_issues(g,values))
        values[0]["result"]["reason"]="已完成登记动作，字段另核。"
        self.assertFalse(consistency.group_issues(g,values))

    def test_prose_resolves_paragraphs_without_mutating_evidence(self):
        key="D"+"a"*20
        ref=dict(policy=key,sid="P0097",loc="第97段 · 第六条",quote="P0097 是设备型号。")
        row=dict(reason=key+"的P0097已有记录。",evidence=[ref])
        before=deepcopy(row)
        public=controls.readable(row,[dict(id=key,title="仓储规章")])
        self.assertEqual(public["reason"],"《仓储规章》的第六条已有记录。")
        self.assertEqual(public["evidence"],before["evidence"])
        self.assertEqual(row,before)


class Reading(unittest.TestCase):
    def test_permission_and_prohibition_are_not_a_waiver(self):
        facts=[dict(quote="值班人员最多可补录一次。"),dict(quote="档案锁定后不得补录。")]
        with self.assertRaisesRegex(UserError,"有限许可"):
            synthesis._check_meaning(dict(exemption="锁定后豁免补录义务。"),facts)
        synthesis._check_meaning(dict(exemption="锁定后禁止补录。"),facts)
        synthesis._check_meaning(dict(exemption="停工期间可免于补录。"),facts+[dict(quote="停工期间免于补录。")])

    def test_sample_period_not_deadline(self):
        facts=[dict(quote="仓储人员须从本季新入库部件选取样本检查。")]
        with self.assertRaisesRegex(UserError,"所属期间"):
            synthesis._check_meaning(dict(deadline="检查须在本季内完成。"),facts)
        synthesis._check_meaning(dict(deadline="未规定具体时限。"),facts)
        synthesis._check_meaning(dict(deadline="应在本季内完成。"),facts+[dict(quote="检查应在本季内完成。")])

    def test_absent_events_do_not_imply_recordkeeping(self):
        facts=[dict(quote="当周无到货的，无需检验。")]
        with self.assertRaisesRegex(UserError,"免办情形"):
            synthesis._check_meaning(dict(redFlags="当周无到货但未记录。"),facts)
        synthesis._check_meaning(dict(redFlags="当周无到货但未记录。"),
                                 [dict(quote="当周无到货的，无需检验，但应记录零到货。")])
        synthesis._check_meaning(dict(redFlags="入库后未记录数量。"),facts)
