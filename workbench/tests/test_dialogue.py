"""Scripted dialogue tests with temporary workspaces and synthetic records only."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from workbench.assistant import conversation, request_scope, verify_answer
from workbench.dialogue import answer_limit, chain, history, task_focus
from workbench.assistant import reference_codes
from workbench.inference import RecoverableReply
from workbench.tests.test_studio import Base, RULE, POLICY
from workbench.util import UserError, dumps


class Dialogue(Base):
    def setUp(self):
        super().setUp()
        self.one = self.add("external", "虚构的代扣办法", "第一条 客户一次性扫码缴费及单位账户批量付款不适用。\n第二条 确认客户意愿。")
        self.two = self.add("external", "虚构的贷款办法", "第一条 适用于合作平台的经营贷款。\n第二条 以企业法人为借款人的流动资金贷款不适用。")
        self.other = self.add("internal", "不同范围的文件", POLICY)
        with self.s.store.mutate() as state:
            for hour, f in [(9,self.one), (7,self.two), (8,self.other)]:
                state["files"][f["id"]]["created"] = f"2026-10-04T{hour:02}:00:00"
        self.thread = []

    def question(self, text, **extra):
        body = dict(module="tasks", quickLookup=True, mode="ai",
                    parent=self.thread[-1]["id"] if self.thread else "", question=text)
        body.update(extra)
        q, docs, rows, hist = request_scope(self.s.store, body, self.thread)
        if "answer" not in q:
            q.update(answer="测试用回答", citations=rows[:1])
        self.thread.append(q)
        return q, rows, hist

    def test_elliptical_subject_switches_no_list_or_task_mixup(self):
        q, _, _ = self.question("我上传过哪些外规，按时间从晚到早列一下")
        self.assertEqual(q["inventory"]["refs"],[self.one["id"], self.two["id"]])
        for n,text in [(1,"第一份里，偶尔扫个码交水费也会被当成代扣吗？"),
                       (1,"那换成公司账户一次给一批员工缴呢？"),
                       (1,"这在明年一月会有不同吗？"), (1,"能不能换个更生活化的说法？"),
                       (2,"换成第二份。借款人是公司法人，适不适用？"),
                       (2,"改成老板本人就一定可以？还缺什么条件？"),
                       (2,"请你只改成两列的表，不要解释。"),
                       (1,"回到第一份的第二条，直接给原文。"),
                       (2,"另一份呢？")]:
            with self.subTest(text=text):
                q, rows, hist = self.question(text)
                target = self.one if n==1 else self.two
                self.assertEqual(q["readRefs"],[target["id"]])
                self.assertEqual({r["ref"] for r in rows},{target["id"]})
                self.assertEqual(q["scope"]["reading"][0]["position"],n)
                self.assertNotIn(self.other["title"],dumps([q,rows,hist]))
        self.assertGreater(len(hist),4)
        q,_,_ = self.question("先放下文件，切回当前任务，T-020 谁跟进？")
        self.assertNotIn("readRefs",q)

    def test_position_does_not_change_after_reordering_retrieval(self):
        self.question("最早上传的两份外规有哪些？")
        q, rows, _ = self.question("对比这两份的适用范围")
        self.assertEqual(q["readRefs"], [self.two["id"], self.one["id"]])
        q, _, _ = self.question("前者能不能用？")
        self.assertEqual(q["readRefs"],[self.two["id"]])
        q, _, _ = self.question("下一份呢？")
        self.assertEqual(q["readRefs"],[self.one["id"]])
        with self.assertRaises(UserError):
            self.question("下一份呢？")

    def test_retain_metadata_lookup_and_free_mode_boundaries(self):
        self.question("我上传过哪些外规")
        self.question("第二份主要讲什么？")
        q, rows, _ = self.question("它什么时候上传的？")
        self.assertEqual(q["inventory"]["refs"],[self.two["id"]])
        self.assertFalse(rows)
        with self.assertRaises(UserError):
            self.question("把它翻成英语", general=True)
        with self.assertRaises(UserError):
            self.question("这条任务", parent="",general=True,taskSelection=["fake"])

    def test_first_version_is_available_after_tangent(self):
        for text in ["今晚交样张","改成交报价","换成明天","标题用英语","算个数","请回到第一版"]:
            q, rows, hist = self.question(text,general=True)
        plan, = conversation(q,rows,hist,plain=True,source_text=True)
        self.assertEqual(plan["input"]["history"][0]["question"],"今晚交样张")
        self.assertEqual(len(hist),5)
        self.assertNotIn("evidence",plan["input"])
        self.assertNotIn(self.one["title"],dumps(plan))

    def test_deletion_changed_scope_and_cycle_break_the_chain(self):
        threads = [dict(id=str(i),parent=str(i-1) if i else "",question="话题",answer="样例",
                        module="tasks", ids=[]) for i in range(23)]
        body = dict(module="tasks",quickLookup=True,parent="22")
        self.assertEqual(len(chain(threads,body,None)),16)
        threads[20]["parent"]="22"
        self.assertEqual(len(chain(threads,body,None)),3)
        threads[20]["module"]="home"
        self.assertEqual(len(chain(threads,body,None)),2)
        threads.pop(21)
        self.assertEqual(len(chain(threads,body,None)),1)
        threads[-1]["parent"]="missing"
        self.assertEqual(len(history(chain(threads,body,None))[0]),1)

    def test_malformed_answer_shows_local_evidence_only_and_never_retries(self):
        self.question("我上传过哪些外规")
        q, rows, hist = self.question("第一份对居民约束了什么")
        q.pop("answer")
        batches=conversation(q,rows,hist,source_text=True)
        for failure in ({"sourceText":"伪造的结论 [S97]\n【依据】S97"}, RecoverableReply("模型没有返回文字。")):
            responder = Mock(side_effect=[failure])
            job = {"cancel":False}
            self.s.do_ask(job,dict(provider=SimpleNamespace(chat=responder, model="虚拟模型"),q=q,
                                  batches=batches,lookup={r["eid"]:r for r in rows}))
            self.assertEqual(job["state"],"done")
            card=job["temporary"]
            self.assertTrue(card["fallback"] and card["transient"])
            self.assertNotIn("伪造",dumps(card))
            self.assertIn("缴费",card["answer"])
            self.assertEqual(responder.call_count,1)
            self.assertFalse(self.s.overview()["questions"])


class Grounding(TestCase):
    def setUp(self):
        self.rows=[dict(eid="S1",text=RULE,ref="a",title="规则",loc="第一条"),
                   dict(eid="S2",text=POLICY,ref="b",title="制度",loc="第二条")]
        self.batch=dict(sourceText=True,input=dict(question="解释这条",scope={},evidence=self.rows))
        self.lookup={r["eid"]:r for r in self.rows}

    def answer(self, text):
        return verify_answer(dict(sourceText=text),self.batch,self.lookup)

    def test_multiline_no_json_and_trusted_source_text(self):
        content='第一列 | 第二列\n--- | ---\n“核验” | "风险提示" [S1，S2]'
        text, refs, action=self.answer(content+"\n【依据】S1、S2")
        self.assertIn('[S1][S2]',text)
        self.assertNotIn('【依据】',text)
        self.assertEqual([r["quote"] for r in refs],[RULE,POLICY])
        self.assertEqual(action,"none")

    def test_clean_draft_with_separate_sources(self):
        self.batch["input"]["question"]="帮我写条微信，别带引文，三十个字以内。"
        self.assertEqual(answer_limit(self.batch["input"]["question"]),30)
        text, refs, _=self.answer("请留好提示回执。[S1]\n【依据】S1")
        self.assertEqual(text,"请留好提示回执。")
        self.assertEqual(len(refs),1)

    def test_never_accept_unknown_sources_or_forged_exact_quote(self):
        for raw in ("结论[S8]\n【依据】S1","结论\n【依据】S99","原文是“原文没有说的内容”[S1]",
                    "带了引用[S2]\n【讨论】","单独结论","错误[S1-S9]\n【依据】S1"):
            with self.subTest(text=raw), self.assertRaises(UserError):
                self.answer(raw)

    def test_plain_unrelated_and_missing_information(self):
        self.assertEqual(self.answer("Hello!\n【讨论】")[:2],("Hello!",[]))
        self.assertEqual(self.answer("请补充签章页。\n【待补】")[:2],("请补充签章页。",[]))

    def test_no_text_mode_for_full_review(self):
        self.batch["input"]["scope"]["all"]=True
        with self.assertRaises(UserError):
            self.answer("结论[S1]")

    def test_relative_dates_are_checked_locally(self):
        tasks=[dict(code="T-020",id="x",due="2027-01-29",status="待处理"),
               dict(code="T-054",id="y",due="2027-01-21",status="待处理")]
        records=[dict(type="project",data=dict(work=tasks))]
        follow=[dict(question="T-020 和 T-054 分别到什么时候？")]
        def focus(q,prev,ids=None):
            return task_focus(q,records,prev,follow,ids,reference_codes)[0]
        self.assertEqual(focus("只管先到期那个",["T-020","T-054"]),["T-054"])
        self.assertEqual(focus("换后到期的",["T-054"]),["T-020"])
        self.assertEqual(focus("另一个呢",["T-054"]),["T-020"])
        self.assertEqual(focus("第一项呢",[],["y","x"]),["T-054"])
        with self.assertRaises(UserError):
            focus("它是什么",[],["out-of-scope"])


class SidebarV3(Base):
    def setUp(self):
        super().setUp()
        self.loan=self.add("external","模拟的经营贷款办法","第一条 由合作平台受理订单。\n第二条 改由柜面补录的，原适用范围不变。\n第三条 第三方不得代为作出授信决定。")
        self.water=self.add("external","模拟的水费办法","第一条 单位账户批量付款不适用。\n第二条 每次附上账单。")
        with self.s.store.mutate() as state:
            for hour, doc in [(8,self.loan),(10,self.water)]:
                state["files"][doc["id"]]["created"]=f"2026-11-10T{hour:02}:00:00"

    def ask(self,q,prev=None,**extra):
        body=dict(module="tasks",mode="ai",quickLookup=True,multiTurn=True,
                  parent=prev["id"] if prev else "",question=q)
        body.update(extra)
        return self.api("ask",body)

    def test_literal_natural_language_does_not_consume_a_paid_call(self):
        first=self.ask("告诉我最近上传的两份外规")
        second=self.ask("第二份的第一条原文是什么？",first)
        self.assertEqual(second["answer"],"第一条 由合作平台受理订单。")
        third=self.ask("再来第二条。不用加标题。",second)
        self.assertEqual(third["answer"],"第二条 改由柜面补录的，原适用范围不变。")
        self.assertTrue(third["transient"])
        self.assertEqual(third["readRefs"],[self.loan["id"]])
        missing=self.ask("你说的“贷款是线上发放”在第几条？我要能逐字找到的原句。若把标题当成条件了请更正。",third)
        self.assertIn("没有找到连续原句",missing["answer"])
        self.assertFalse(missing["citations"])
        match=self.ask("“原适用范围不变”能逐字找到吗？",missing)
        self.assertIn("柜面补录",match["answer"])
        self.assertFalse(self.s.overview()["questions"])

    def test_followup_after_lookup_or_date_keeps_correct_file_and_list_order(self):
        first=self.ask("最近上传的两份外规有哪些？")
        second=self.ask("第二份第一条原文",first)
        field=self.ask("它什么时候上传的？",second)
        self.assertIn("08:00",field["answer"])
        follow=self.ask("回到第一份，第二条的原文。",field)
        self.assertIn("附上账单",follow["answer"])
        self.assertEqual(follow["readRefs"],[self.water["id"]])

    def test_plural_conditions_are_not_plural_files(self):
        first=self.ask("最近上传的两份外规有哪些？")
        second=self.ask("第二份第一条原文",first)
        for text in ("这些条件怎么理解？","把第一条说给柜员听，别给标题。","这里的两项要求请换个说法。"):
            with self.subTest(text=text):
                q,_,rows,hist=request_scope(self.s.store,dict(
                    module="tasks",parent=second["id"],mode="ai",quickLookup=True,multiTurn=True,question=text),
                    self.s._local_lookups)
                self.assertEqual(q["readRefs"],[self.loan["id"]])
                self.assertEqual({r["ref"] for r in rows},{self.loan["id"]})
                self.assertNotIn("answer",q)
                self.assertIn("平台受理",hist[-1]["reply"])

    def test_saved_history_restoration_stops_at_missing_or_different_scope(self):
        first=self.ask("谁负责",mode="local")
        second=self.ask("还有什么",first,mode="local")
        third=self.ask("展开说说",second,mode="local")
        self.assertEqual([a["id"] for a in self.api("answer",dict(id=third["id"],withHistory=True))["trail"]],
                         [first["id"],second["id"]])
        self.assertNotIn("trail",self.api("answer",{"id":third["id"]}))
        self.api("forget",dict(id=second["id"],confirm=True))
        self.assertFalse(self.api("answer",dict(id=third["id"],withHistory=True))["trail"])

    def test_actual_outgoing_roles_latest_question_last_no_forced_fast_mode(self):
        from workbench.inference import Provider
        self.s.provider=Provider("https://api.deepseek.com/chat/completions","deepseek-v4-pro","placeholder")
        earlier=dict(module="tasks",ids=[],general=True,question="原数是 38，留 2 个。",answer="36",
                     action="none",id="A-test",mode="ai",parent="",citations=[])
        self.s.record(earlier)
        request="我说反了。保持原顺序，重新算。"
        preview=self.ask(request,earlier,general=True,plainDiscussion=True,generation=self.s.provider.eid)["preview"][0]
        self.assertFalse(preview.get("fast"))
        roles=Provider.messages(preview)
        self.assertEqual([m["role"] for m in roles],["system","user","assistant","user"])
        self.assertEqual([m["content"] for m in roles[1:]],[earlier["question"],"36",request])
        self.assertNotIn(self.loan["title"],dumps(roles))
        first=self.ask("最近上传的两份外规有哪些？")
        question="第一份适合企业账户吗？"
        batch=self.ask(question,first,generation=self.s.provider.eid)["preview"][0]
        self.assertFalse(batch.get("fast"))
        roles=Provider.messages(batch)
        self.assertTrue(roles[-1]["content"].endswith(question))
        self.assertNotIn(self.loan["title"],dumps(roles))
        self.assertIn(self.water["title"],roles[-1]["content"])
        self.assertNotIn(self.water["title"],dumps(roles[:-1]))


class DraftMode(TestCase):
    def test_one_identified_task_can_supply_the_draft_attribution(self):
        question="给负责人发条微信草稿，别带编号和引文，45 字以内。"
        rows=[dict(eid="S1",ref="p",title="任务",loc="T-040",text="请提交配置变更单和测试截图。")]
        q=dict(module="tasks",scope=dict(asof="2026-12-31",all=False),question=question)
        batch=conversation(q,rows,[],source_text=True)[0]
        self.assertTrue(batch["draftOnly"])
        text,refs,_=verify_answer(dict(sourceText="T-040 快验收了，记得备好配置变更单和测试截图。"),batch,{"S1":rows[0]})
        self.assertNotIn("T-040",text)
        self.assertIn("截图",text)
        self.assertEqual(refs[0]["quote"],rows[0]["text"])
        for bad in ("凭空编的结论[S9]","原文是“可以完全免交材料”","虚构\n【依据】S2"):
            with self.subTest(bad=bad),self.assertRaises(UserError):
                verify_answer(dict(sourceText=bad),batch,{"S1":rows[0]})

    def test_factual_or_multisource_answer_still_requires_real_identifiers(self):
        r=dict(eid="S1",ref="p",title="任务",loc="T-040",text="需提交配置变更单。")
        for rows,question in (([r],"这项可以验收吗？"),([r,dict(r,eid="S2")],"写成一条微信提醒。")):
            q=dict(module="tasks",scope=dict(asof="2026-12-31",all=False),question=question)
            batch=conversation(q,rows,[],source_text=True)[0]
            self.assertFalse(batch["draftOnly"])
            with self.assertRaises(UserError):
                verify_answer(dict(sourceText="可以。"),batch,{"S1":r})

    def test_revisit_first_version_across_more_than_sixteen_messages(self):
        turns=[dict(id=str(i),parent=str(i-1) if i else "",module="home",ids=[],general=True,
                    question=str(i),answer=str(i)) for i in range(25)]
        req=dict(question="回到最开始",parent="24",quickLookup=True,general=True)
        result=chain(turns,req,None)
        self.assertEqual(len(result),16)
        self.assertEqual(result[0]["id"],"0")
        self.assertEqual(result[-1]["id"],"24")
        turns[11]["general"]=False
        self.assertEqual(chain(turns,req,None)[0]["id"],"12")
