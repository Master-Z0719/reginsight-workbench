"""Independent non-lending fixtures exercise the comparison and evidence pipeline."""
from __future__ import annotations

from copy import deepcopy
import threading
import unittest

from workbench import anchors, bounds, control_review as review, controls, portfolio, reglens, risk_ai
from workbench.tests.test_policy_versions import document, check_row, evaluate


def sample_reg(entries):
    parts, items = [], []
    for i, (path, texts) in enumerate(entries, 1):
        sid = "A" + str(i)
        parts.append(dict(sid=sid, path=path, loc="第%d页" % i, text=path + " " + "".join(texts)))
        items.append(dict(sid=sid, items=[dict(id=f"{sid}.{j}", quote=text, task=text,
                                              subject="运维人员", target="设备", condition="", deadline="")
                                           for j, text in enumerate(texts, 1)]))
    case = dict(reg=dict(parts=parts), coverage=items)
    facts, sources = controls.index(case)
    # The suggested reading summary includes an unsupported obligation. It must not be sent as a requirement.
    g = dict(code="R-042", title="设备管理", requirement="必须购置新设备。", tags=["运维"], facts=list(facts.values()))
    return dict(id="E", title="运行规则", version="导入", record="R", sources=sources, groups=[g]), case


def policy(*texts, name="操作手册", key="p", status="现行"):
    return dict(id=key, title=name, status=status, version="一", effective="2021-01-01", until="",
                parts=[dict(sid=f"t{i}", loc=f"第{i}款", text=t) for i, t in enumerate(texts, 1)])


def answer(f, status="满足", sid="t1", **kwargs):
    gap = "设备校准记录缺少书面签名。" if status in ("部分满足", "未满足") else ""
    return {**dict(ids=[f["id"]], status=status, current="已有记录要求。", reason="依据所引原文。",
                   gap=gap, advice="补充签名。" if gap else "", level="中", basisQuote=f["quote"],
                   label="核对设备记录", evidence=[dict(policy="p",sid=sid)] if sid else []), **kwargs}


class Mock:
    def __init__(self, make):
        self.calls, self.make = [], make

    def chat(self, packet):
        self.calls.append(deepcopy(packet))
        data = packet["input"]
        return dict(rows=[dict(code=g["code"], checks=self.make(g, data)) for g in data["groups"]])


def run(doc, inputs, make, text=False):
    model = Mock(make)
    result = review.compare(model, inputs, doc, "2025-06-25", threading.Event(), lambda _:None,
                            text_only=text, trends=not text)
    return model, [portfolio._row(i, g, r, [p["id"] for p in inputs]) for i, (g, r) in enumerate(result,1)]


class Limits(unittest.TestCase):
    def test_directions_and_units(self):
        for a,b,direction in (
            ("申报后七个工作日内通知","申报后3个工作日内通知","更严"),
            ("检测记录至少保存十二年","检测记录至少保存十五年","更严"),
            ("备件数量不少于七十份","备件数量不少于六十九份","更宽"),
            ("每五十个自然日进行检查","每四十个自然日进行检查","更严"),
            ("日处理量不得超过3.5万元","日处理量不得超过三万五千元","相同"),
            ("可用率不低于百分之九十九","可用率不低于98.3%","更宽"),
            ("2031年3月31日前交接","2031-03-28前交接","更严"),
            ("运行满72小时","运行满96小时",""),
            ("累计达到三千人","累计达到两千人",""),
            ("每月第三个工作日","每月第二个工作日",""),
            ("两日内办结","两个交易日内办结",""),
            ("至少三年","不得超过四年",""),
        ):
            with self.subTest(a=a,b=b):
                self.assertEqual(bounds.relation(bounds.scan(a)[0],bounds.scan(b)[0]), direction)

    def test_numeric_directions_and_different_subjects(self):
        def issue(s,t,status="部分满足",advice=""):
            return bounds.inspect([dict(quote=s)],[dict(quote=t)],dict(status=status,gap=t,advice=advice))
        self.assertTrue(issue("收到后七个工作日内通知。","收到后3个工作日内通知。"))
        self.assertTrue(issue("第四条 记录保留至少九年。","第一条 记录保留至少六年。","满足"))
        self.assertTrue(issue("每八周检查一次。","每六周检查一次。"))
        self.assertTrue(issue("完成后四个工作日内备案。","完成后三个自然日内备案。","满足"))
        self.assertFalse(issue("记录保留至少九年。","记录保留至少六年。","未满足"))
        self.assertFalse(issue("首次登记后七日内通知。","材料齐备后四日内通知。"))
        self.assertFalse(issue("对普通设备每五周检查一次。","对危险设备每三周检查一次。"))
        self.assertFalse(issue("资料每六年清理一次。","资料每四年清理一次，但重点记录除外。"))

    def test_invalid_dates_do_not_supply_a_deadline(self):
        self.assertFalse(bounds.scan("截至2027年2月29日前"))
        self.assertTrue(bounds.hints("月底前2个工作日内复核。"))


class VersionEvents(unittest.TestCase):
    def test_type_contradiction_is_recoverable_only_with_a_matching_explicit_date(self):
        for label in ("发布施行","通过施行","直接施行"):
            doc = document("2019年11月3日印发。本办法自2020年1月1日起施行。")
            actual = evaluate(doc,check_row(basis=label))
            self.assertEqual((actual["state"],actual["basis"]),("现行","直接施行"))
            self.assertNotEqual(evaluate(doc,check_row(basis=label,effective="2019-11-03"))["state"],"现行")

    def test_referenced_documents_and_conditions_do_not_activate_the_current_policy(self):
        for text in ("原办法自2020年1月1日起施行。","依据《登记规则》自2020年1月1日起施行。",
                     "本规定第九条自2020年1月1日起执行。","本制度拟自2020年1月1日起实施。",
                     "本制度自2020年1月1日起施行，暂定有效期另行通知。生效日期另行通知。",
                     "本制度自2020年1月1日起施行。本制度自2021年7月2日起执行。"):
            with self.subTest(text=text):
                self.assertNotEqual(evaluate(document(text),check_row(basis="发布施行"))["state"],"现行")


class Anchors(unittest.TestCase):
    def test_annex_principal_retains_both_locations_and_no_echo_in_later_chapter(self):
        d,case=sample_reg([("第一条",["确认事故起始时点。"]),("第二条",["培训证书归档。"]),
                           ("附录 事件定义",["一、按本规则第一条认定起始。"])])
        links, annex = anchors.reference_map(case)
        self.assertEqual(links,{"A3":"A1"})
        self.assertEqual(annex,{"A3"})
        # Simulate an old reading outline whose final topic had accidentally inherited the definition.
        g=d["groups"][0]
        d["groups"]=[dict(g,facts=g["facts"][:1]),dict(g,code="R-087",facts=g["facts"][1:])]
        a,b=controls.prepare(d)
        self.assertEqual([s["sid"] for s in a["sources"]],["A1","A3"])
        self.assertEqual([s["sid"] for s in b["sources"]],["A2"])
        self.assertEqual(a["sources"][1]["loc"],"第3页")

    def test_ambiguous_reference_stays_separate(self):
        for line in ("一、见第一条及第二条。","一、见《其他规范》第一条。","其他事项见说明。"):
            d,case=sample_reg([("第一条",["启动。"]),("第二条",["交接。"]),("附表 一", [line])])
            self.assertFalse(anchors.reference_map(case)[0])
            self.assertEqual(len(controls.prepare(d)),3)

    def test_article_range_is_numeric_and_does_not_add_duties(self):
        d,case=sample_reg([("第二条",["验收。"]),("第八条",["办结。"]),("第九条",["登记。"]),
                           ("第十条",["回访。"]),("第二十五条",["特殊事项依本规则第八条至第十条办理。"])])
        self.assertEqual(d["sources"]["A5"]["related"],["A2","A3","A4"])
        self.assertEqual(len(controls.prepare(d)[-1]["facts"]),1)


class IndependentResults(unittest.TestCase):
    def test_multi_duty_split_and_second_pass_reversal(self):
        x="接到报障后十六小时内答复。"
        y="事故材料应当保存至少七年。"
        z="故障关闭须由复核岗签字。"
        d,_=sample_reg([("第三条",[x,y]),("第五条",[z])])
        short="接到报障后十二小时内答复。"
        wrong="事故材料应当保存至少四年。"
        p=policy(short,wrong)
        supplement=policy("每次故障关闭均由复核岗签字。",name="复核细则",key="aux")
        stale=policy("任何人无需签字。",name="草案",key="stale",status="草案")
        def model(g,data):
            self.assertNotIn("必须购置新设备",str(data))
            self.assertNotIn("任何人无需签字",str(data))
            self.assertEqual({d["id"] for d in data["policies"]},{"p","aux"})
            if data["phase"]=="review":
                self.assertTrue(g["draft"])
            if len(g["facts"])==1:
                f,=g["facts"]
                return [answer(f,"部分满足",gap="缺少签字。") if data["phase"]=="initial" else
                        answer(f,evidence=[dict(policy="aux",sid="t1")])]
            a,b=g["facts"]
            return [answer(b,"未满足","t2",gap="留存期不足。",advice="至少留存七年。",conflictQuote=wrong),
                    answer(a)]
        ai,rows=run(d,[p,supplement,stale],model)
        self.assertEqual(len(ai.calls),2)
        self.assertEqual([r["id"] for r in rows],["G-042.01.01","G-042.01.02","G-042.02"])
        self.assertEqual([r["status"] for r in rows],["满足","未满足","满足"])
        self.assertEqual([r["policies"] for r in rows],[["p"],["p"],["aux"]])
        self.assertTrue(all(r["catalogCode"]=="R-042" for r in rows))
        self.assertEqual(rows[-1]["gap"],"")
        self.assertEqual(rows[1]["quotes"],[y])

    def test_partial_missing_or_duplicate_ids_never_confirm_coverage(self):
        d,_=sample_reg([("第二条",["确认姓名。","确认岗位。"])])
        for kind in ("missing","wrong","duplicate","unknown"):
            def model(g,data):
                if len(g["facts"])==1:
                    f,=g["facts"]
                    self.assertTrue(g.get("issues"))
                    return {"missing":[],"wrong":[answer(f,ids=["not-in-input"])],
                            "duplicate":[answer(f),answer(f)],"unknown":[answer(f,sid="bad")]}[kind]
                a,b=g["facts"]
                return {"missing":[answer(a)],"wrong":[answer(a),answer(b,ids=["not-in-input"])],
                        "duplicate":[answer(a),answer(a)],"unknown":[answer(a,sid="bad"),answer(b)]}[kind]
            ai,rows=run(d,[policy("设备登记应确认岗位姓名。")],model)
            self.assertEqual(len(ai.calls),4)
            if kind=="unknown":
                self.assertEqual(rows[1]["status"],"满足")
                self.assertFalse(rows[1].get("unavailable"))
            self.assertEqual(rows[0]["status"],"待补证")
            self.assertEqual(rows[0]["level"],"待评估")
            self.assertFalse(rows[0]["gap"])
            self.assertTrue(rows[0]["unavailable"])

    def test_quoted_counterevidence_and_wrong_action_force_individual_recheck(self):
        s="验收时应记录校准设备编号。"
        t="同时记录校准人员姓名。"
        d,_=sample_reg([("第七条",[s,t])])
        p=policy(s+t)
        def conflict(group,data):
            return [answer(f,"部分满足",gap="未规定记录校准设备编号。") if f["quote"]==s
                    else answer(f,"部分满足",basisQuote=s) for f in group["facts"]]
        ai,rows=run(d,[p],conflict)
        self.assertEqual([r["status"] for r in rows],["待补证","待补证"])
        self.assertIn("已出现",rows[0]["reason"])
        self.assertIn("本项动作",rows[1]["reason"])
        self.assertFalse(bounds.contrary_text("未规定记录校准设备编号。",["无需记录校准设备编号。"]))
        self.assertFalse(bounds.contrary_text("未要求记录校准设备编号和使用地点。",[s]))

    def test_missing_cross_reference_is_held_but_unrelated_reference_is_not(self):
        d,_=sample_reg([("第十一条",["年检阈值由专岗签批。"])])
        p=policy("审批程序依《工厂签批细则》执行。")
        def model(g,data):
            return [answer(g["facts"][0],"部分满足",gap="签批细则未见。")]
        _,rows=run(d,[p],model)
        self.assertEqual(rows[0]["status"],"待补证")
        self.assertFalse(rows[0]["advice"])
        q=policy("年检阈值由专岗签批。人员休假参照《休假办法》。")
        _,rows=run(d,[q],lambda g,data:[answer(g["facts"][0])])
        self.assertEqual(rows[0]["status"],"满足")

    def test_fake_conflicts_and_invented_external_quotes_cannot_create_tasks(self):
        d,_=sample_reg([("第六条",["完成后六小时内登记。"])])
        p=policy("完成后八小时内登记。")
        for overrides in (dict(conflictQuote="根本没有这句话。"),
                          dict(basisQuote="必须办理现场签字。",conflictQuote=p["parts"][0]["text"])):
            _,rows=run(d,[p],lambda g,data:[answer(g["facts"][0],"未满足",**overrides)])
            self.assertEqual(rows[0]["status"],"待补证")
            self.assertFalse(rows[0]["gap"])

    def test_numeric_recheck_failure_cannot_weaken_an_existing_control(self):
        d,_=sample_reg([("第六条",["收到后十二小时内响应。"])])
        p=policy("收到后九小时内响应。")
        _,rows=run(d,[p],lambda g,data:[answer(g["facts"][0],"部分满足",gap="内规九小时。",advice="改为十二小时。")])
        self.assertEqual(rows[0]["status"],"待补证")
        self.assertEqual(rows[0]["advice"],"")

    def test_text_comparison_never_releases_formal_risk(self):
        d,_=sample_reg([("第六条",["故障记录须由专岗复核。"])])
        p=policy("故障记录仅需登记。", status="草案")
        _,rows=run(d,[p],lambda g,data:[answer(g["facts"][0],"部分满足")],True)
        self.assertEqual((rows[0]["status"],rows[0]["level"]),("待补证","待评估"))
        self.assertEqual(rows[0]["textStatus"],"部分满足")

    def test_a_lost_review_does_not_promote_the_initial_gap(self):
        d,_=sample_reg([("第六条",["完成后六小时内登记。"])])
        p=policy("完成后八小时内登记。")
        _,rows=run(d,[p],lambda g,data:[] if data["phase"]=="review" else
                     [answer(g["facts"][0],"未满足",conflictQuote=p["parts"][0]["text"])])
        self.assertTrue(rows[0]["unavailable"])
        self.assertEqual(rows[0]["status"],"待补证")
        self.assertTrue(rows[0]["evidence"])


class DynamicCases(unittest.TestCase):
    def test_unseen_topics_can_supply_candidates_without_lexicon_or_names(self):
        row=dict(id="G-901",title="设备校准",requirement="年度校准",status="部分满足",
                 gap="未落实设备校准复核。",current="有初次检查。")
        feed=reglens.Feed((dict(topic="设备校准",published="2025-02-05",facts="未落实设备校准复核。",
                                risks=["操作"],causes=["校准"],company="虚构厂商"),),
                          "2024-01-01","2026-01-01","test")
        span=reglens.range_for("2025-02-20",30)
        self.assertFalse(reglens.candidates(feed,row,"设备管理",span))
        candidates=reglens.candidates(feed,row,"设备管理",span,expand=True)
        self.assertEqual(len(candidates),1)
        request=risk_ai.blind(row,candidates)
        self.assertNotIn("虚构厂商",str(request))
        item=dict(id="G-901",reason="设备校准复核环节一致。",links=[
            dict(ref="F01",controlQuote="未落实设备校准复核",factQuote="未落实设备校准复核")])
        self.assertTrue(risk_ai._links(request,item))
        item["links"][0]["controlQuote"]="供应商安全审查"
        self.assertFalse(risk_ai._links(request,item))
