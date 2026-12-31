"""Catalog queries are answered from the selected local records, never by a provider."""
from datetime import date, datetime, time, timedelta, timezone

from workbench.activity import plan, time_window
from workbench.assistant import request_scope
from workbench.tests.test_studio import Base, RULE, POLICY
from workbench.util import UserError, dumps


class CatalogAnswers(Base):
    def setUp(self):
        super().setUp()
        self.today = date.today()
        self.yesterday = self.today-timedelta(days=1)
        self.reg = self.add("external","甲号外规",RULE)
        self.policy = self.add("internal","乙号内规",POLICY)
        with self.s.store.mutate() as state:
            for hour, f in [(8,self.reg),(17,self.policy)]:
                item = state["files"][f["id"]]
                # The document's issue day is deliberately NOT the intake day.
                item["date"] = self.today.isoformat()
                item["created"] = datetime.combine(self.yesterday,time(hour,30)).astimezone().isoformat()

    def query(self,q,**options):
        return self.api("ask",dict(module=options.pop("module","home"),question=q,mode="ai",**options))

    def test_screenshot_today_no_uploads_no_model_needed(self):
        result = self.query("今天我上传了什么资料")
        self.assertIn("0 份",result["answer"])
        self.assertIn(self.today.isoformat(),result["answer"])
        self.assertIn(self.yesterday.isoformat(),result["answer"])
        self.assertIn("外规 1 份、内规 1 份",result["answer"])
        self.assertEqual(result["model"],"本机记录")
        self.assertEqual(result["citations"],[])
        self.assertFalse(self.s.config()["configured"])
        self.assertNotIn("plan",result)

    def test_date_filter_and_changing_category_in_a_thread(self):
        start = self.query("今天入库的东西有多少？")
        yesterday = self.query("那昨天呢？",parent=start["id"])
        self.assertEqual(yesterday["inventory"]["count"],2)
        self.assertEqual(yesterday["citations"][0]["ref"],self.policy["id"])
        self.assertIn("17:30",yesterday["answer"])
        narrowed = self.query("其中哪些是外规？",parent=yesterday["id"])
        self.assertEqual(narrowed["inventory"]["count"],1)
        self.assertNotIn(self.policy["title"],dumps(narrowed))
        self.assertIn(self.reg["title"],narrowed["answer"])
        self.assertNotIn(RULE,dumps(narrowed))

    def test_uses_local_timestamp_including_offset(self):
        with self.s.store.mutate() as state:
            stamp = datetime.combine(self.today,time(0,5)).astimezone()
            state["files"][self.reg["id"]]["created"] = stamp.astimezone(timezone.utc).isoformat()
        ans = self.query("今天上午我传了哪些资料",module="tasks")
        self.assertIn("00:05",ans["answer"])
        self.assertEqual(ans["inventory"]["refs"],[self.reg["id"]])
        self.assertEqual(self.query("今天下午我上传了啥")["inventory"]["count"],0)

    def test_unscoped_activity_is_local_and_scoped_activity_is_restricted(self):
        all_files = self.query("我都导入过什么？",module="tasks")
        self.assertEqual(all_files["inventory"]["count"],2)
        only = self.query("我上传的文件有哪些",ids=[self.reg["id"]])
        self.assertEqual(only["inventory"]["refs"],[self.reg["id"]])
        self.assertNotIn(self.policy["title"],dumps(only))
        empty = self.query("昨天传了什么外规？",ids=[self.policy["id"]])
        self.assertEqual(empty["inventory"]["refs"],[])
        self.assertNotIn(self.reg["title"],dumps(empty))
        with self.assertRaises(UserError):
            self.query("昨天传了什么？",ids=[self.reg["id"]],parent=all_files["id"])

    def test_no_implicit_workspace_read_in_free_discussion(self):
        q, r, rows, _ = request_scope(self.s.store,dict(module="home",general=True,question="今天我上传了什么资料"))
        self.assertNotIn("inventory",q)
        self.assertFalse(r or rows)
        self.assertNotIn(self.reg["title"],dumps(q))

    def test_ordinal_followup_retrieves_only_that_file_and_does_not_forward_catalog(self):
        last = self.query("昨天我传了什么？")
        req = dict(module="home",question="第二份文件讲了什么？",parent=last["id"],mode="ai")
        q, records, rows, hist = request_scope(self.s.store,req)
        self.assertNotIn("answer",q)
        self.assertEqual([r["id"] for r in records],[self.reg["id"]])
        self.assertTrue(all(r.get("uploadedAt") for r in rows))
        self.assertNotIn(self.policy["title"],dumps(hist))
        with self.assertRaises(UserError):
            request_scope(self.s.store,dict(req,question="第三份讲的是什么？"))

    def test_writing_and_new_subjects_do_not_get_a_list_instead(self):
        old = self.query("昨天我上传了什么？")
        for text in ("什么是电子回执？","怎么上传材料？","写一封邮件提醒大家上传文件","解释一下什么是银行", "今天有哪些任务？"):
            with self.subTest(text=text):
                result = request_scope(self.s.store,dict(module="home",question=text,parent=old["id"]))[0]
                self.assertNotIn("answer",result)
        q,records,_,_ = request_scope(self.s.store,dict(module="home",question="帮我概括昨天上传的外规"))
        self.assertNotIn("answer",q)
        self.assertEqual([r["id"] for r in records],[self.reg["id"]])

    def test_calendar_variants_and_no_invented_dates(self):
        d = date(2027,1,1)
        for text, expected in [("昨天",("2026-12-31","2026-12-31")),("前天",("2026-12-30","2026-12-30")),
                ("最近三天",("2026-12-30","2027-01-01")),("上个月",("2026-12-01","2026-12-31")),
                ("2026年12月30日上传",("2026-12-30","2026-12-30")),
                ("2026-12-25至2026-12-31",("2026-12-25","2026-12-31"))]:
            with self.subTest(text=text):
                self.assertEqual(time_window(text,d),expected)
        with self.assertRaises(UserError):
            time_window("2026-02-30",d)
        self.assertIn(self.today.isoformat(),self.query("今天是几号？")["answer"])
        self.assertTrue(plan("现在几点？")["clock"])

    def test_generated_exports_and_newly_registered_versions_are_not_uploads(self):
        with self.s.store.mutate() as state:
            state["files"][self.reg["id"]]["format"]="response"
            state["files"][self.policy["id"]]["verification"]={"fromVersion":"V1"}
        self.assertEqual(self.query("昨天上传的资料有哪些？")["inventory"]["count"],0)

    def test_transient_catalog_across_modules_and_no_model_call(self):
        for text in ("昨天我给你发了啥","昨天我都放了啥进来","What did I upload yesterday?",
                     "我昨天导的东西呢","昨天的入库记录","帮我列一下昨天传的清单"):
            with self.subTest(text=text):
                item = self.query(text, module="tasks",quickLookup=True)
                self.assertEqual(item["inventory"]["count"],2)
                self.assertTrue(item["transient"])
                self.assertFalse(self.s.overview()["questions"])
        next_q = dict(module="tasks",question="第二份的主要内容是什么",mode="ai",parent=item["id"])
        q, records, rows, history = request_scope(self.s.store,next_q,self.s._local_lookups)
        self.assertNotIn("answer",q)
        self.assertEqual([d["id"] for d in records],[self.reg["id"]])
        self.assertEqual(set(r["ref"] for r in rows),{self.reg["id"]})
        self.assertNotIn(self.policy["title"],dumps([q,rows,history]))
        self.assertEqual(q["scope"]["uploads"]["count"],1)
        self.assertNotIn("tasks",q["scope"])

    def test_no_workspace_leak_in_free_mode_and_action_to_look_up(self):
        result=self.query("今天我上传了什么资料",general=True,quickLookup=True)
        self.assertTrue(result["offerLookup"])
        self.assertNotIn("inventory",result)
        self.assertNotIn(self.policy["title"],dumps(result))
        self.assertFalse(self.s.overview()["questions"])
        self.assertIn(self.today.isoformat(),self.query("今天几号",general=True,quickLookup=True)["answer"])

    def test_count_only_blank_and_subject_filters(self):
        q=self.query("我昨天上传的文件有多少份，不要列文件名")
        self.assertEqual(q["inventory"]["count"],2)
        self.assertNotIn("甲号",q["answer"])
        self.assertFalse(q["citations"])
        self.assertIn("甲号外规",self.query("分别叫什么",parent=q["id"])["answer"])
        self.assertEqual(self.query("我上传过哪些跟甲号有关的资料")["inventory"]["refs"],[self.reg["id"]])
        self.assertEqual(self.query("我传了几个PDF")["inventory"]["count"],0)
        self.assertEqual(self.query("我上传过哪些关于甲号的？")["inventory"]["count"],1)
        self.assertEqual(self.query("我传过贷款的材料吗？")["inventory"]["count"],0)
        self.assertEqual(self.query("我上传过哪些文件")["inventory"]["count"],2)

    def test_content_and_assistance_do_not_fall_back_to_record_listing(self):
        for text in ("昨天上传的文件哪些包含个人信息","我昨天上传的资料分成三组并分别说明",
                     "What did I upload yesterday? Summarize the contents.",
                     "帮我总结昨天传的文件并改写成英文"):
            with self.subTest(text=text):
                q,records,rows,_=request_scope(self.s.store,dict(module="home",question=text))
                self.assertNotIn("answer",q)
                self.assertTrue(rows)
                self.assertEqual(q["scope"]["uploads"]["count"],2)
                self.assertEqual(len(records),2)
        for text in ("什么叫上传文件","怎么上传啊","我今天为什么上传失败了？","给我写一个上传说明",
                     "为什么我上传不了","Where can I upload a PDF?"):
            with self.subTest(text=text):
                self.assertIsNone(plan(text))

    def test_empty_prior_result_never_resolves_to_unrelated_files(self):
        first=self.query("今天传了什么文件")
        next_q=self.query("这些文件有什么内容？",parent=first["id"])
        self.assertEqual(next_q["inventory"]["count"],0)
        self.assertFalse(next_q["citations"])

    def test_big_day_offset_and_date_like_document_title(self):
        self.assertEqual(time_window("大前天",date(2027,1,2)),("2026-12-30","2026-12-30"))
        self.assertEqual(plan("查找我上传过的《V3.1办法》")["start"],"")

    def test_unrelated_greetings_and_writing_requests_do_not_print_random_excerpts(self):
        for prompt in ("你好！","你能干什么","我为什么传不了图片","帮我写一段话提醒同事明天完成"):
            result = self.api("ask",dict(module="home",question=prompt,quickLookup=True,mode="local"))
            self.assertNotIn(self.policy["title"],result["answer"])
            self.assertNotIn("检索到以下",result["answer"])
            self.assertFalse(result["citations"])
            self.assertTrue(result["transient"])
        self.assertTrue(result["offerModel"])

    def test_alternative_phrasing_for_latest_one_and_numbers(self):
        first=self.query("我上传过什么")
        one=self.query("最近那一份是什么？",parent=first["id"])
        self.assertEqual(one["inventory"]["refs"],[self.policy["id"]])
        count=self.query("昨天我上传了多少份？只给数字")
        self.assertEqual(count["answer"],"2")

    def test_complete_question_resets_category_but_a_follow_up_keeps_it(self):
        previous=self.query("昨天我上传了哪些外规？")
        follow=self.query("那今天呢？",parent=previous["id"])
        self.assertEqual(follow["inventory"]["kinds"],["external"])
        current=self.query("今天我上传了什么资料",parent=follow["id"])
        self.assertEqual(current["inventory"]["kinds"],[])
        self.assertIn("当天共 2 份",current["answer"])
        new=self.query("昨天上传的有哪些",parent=previous["id"])
        self.assertEqual(new["inventory"]["count"],2)

    def test_on_another_page_content_needs_a_visible_selection_before_sending(self):
        question="请介绍一下我昨天上传的外规内容"
        body=dict(module="tasks",quickLookup=True,mode="ai",question=question)
        result=self.api("ask",body)
        self.assertTrue(result["inventory"]["confirmScope"])
        self.assertNotIn(RULE,dumps(result))
        q,records,rows,history=request_scope(self.s.store,dict(body,parent=result["id"],question="请根据上面列出的文件总结内容"),self.s._local_lookups)
        self.assertEqual([r["id"] for r in records],[self.reg["id"]])
        self.assertTrue(rows)
        self.assertNotIn("answer",q)
        self.assertNotIn(POLICY,dumps([q,records,rows,history]))
        local=self.api("ask",dict(body,mode="local"))
        self.assertEqual(local["model"],"本机原文摘录")
        self.assertEqual(local["citations"][0]["ref"],self.reg["id"])
        self.assertFalse(self.s.overview()["questions"])

    def test_focused_reading_retains_original_numbering_and_article(self):
        def ask(text,prev=None):
            return self.api("ask",dict(module="tasks",question=text,mode="local",quickLookup=True,
                                       parent=prev["id"] if prev else ""))
        catalog=ask("昨天都传过什么？")
        second=ask("第二份讲了什么",catalog)
        self.assertEqual(second["citations"][0]["ref"],self.reg["id"])
        first=ask("那第一份呢",second)
        self.assertEqual(first["citations"][0]["ref"],self.policy["id"])
        detail=ask("它的第2条说了什么",first)
        self.assertIn("第二条 业务岗",detail["answer"])
        self.assertNotIn("第一条",detail["answer"])
        missing=ask("那它的第九条呢",detail)
        self.assertIn("未定位到",missing["answer"])
        self.assertNotIn("第一条",missing["answer"])
        self.assertFalse(self.s.overview()["questions"])

    def test_specific_list_order_and_multiple_positions(self):
        extra=self.add("internal","新内规","第一条 出具电子回执。")
        newest=self.query("告诉我最近上传的两份文件")
        self.assertEqual(newest["inventory"]["refs"],[extra["id"],self.policy["id"]])
        first=self.query("最早上传的两份资料有哪些")
        self.assertEqual(first["inventory"]["refs"],[self.reg["id"],self.policy["id"]])
        all_three=self.query("我上传过什么文件，按板块列出")
        self.assertEqual(all_three["citations"][0]["center"],"外规")
        result=self.api("ask",dict(
            question="其中第一份和第三份分别讲了什么",module="home",parent=all_three["id"],quickLookup=True,mode="local"))
        self.assertEqual([row["ref"] for row in result["citations"]],[self.reg["id"],self.policy["id"]])
        self.assertNotIn(extra["title"],result["answer"])
        self.assertIn("星期",self.query("今天几号星期几？",parent=newest["id"])["answer"])

    def test_recent_day_link_keeps_type_in_filtered_conversation(self):
        empty=self.query("今天上传了什么外规？")
        self.assertFalse(empty["inventory"]["count"])
        prev=self.query("查看 "+empty["inventory"]["lastDay"]+" 的清单",parent=empty["id"])
        self.assertEqual(prev["inventory"]["refs"],[self.reg["id"]])

    def test_file_ordinal_and_clause_number_are_independent(self):
        first=self.query("昨天上传的资料",module="tasks",quickLookup=True)
        body=dict(module="tasks",parent=first["id"],quickLookup=True)
        for text in ("第一份的第二条说了什么", "请讲讲第1份的第2条","第一份的第二条"):
            with self.subTest(text=text):
                reply=self.api("ask",dict(body,question=text,mode="local"))
                self.assertEqual([r["ref"] for r in reply["citations"]],[self.policy["id"]])
                self.assertIn("第二条 业务岗",reply["answer"])
                self.assertNotIn(self.reg["title"],reply["answer"])
                q,records,rows,_=request_scope(self.s.store,dict(body,question=text,mode="ai"),self.s._local_lookups)
                self.assertEqual([item["id"] for item in records],[self.policy["id"]])
                self.assertIn("第二条 业务岗",rows[0]["text"])
                self.assertNotIn("answer",q)

    def test_a_record_field_followup_uses_the_file_just_read(self):
        first=self.query("昨天传了什么资料",module="tasks",quickLookup=True)
        doc=self.api("ask",dict(module="tasks",mode="local",quickLookup=True,question="第二份讲了什么",parent=first["id"]))
        for text in ("这份文件的入库日期是什么时间", "它什么时候上传的？", "这份资料属于哪个板块"):
            with self.subTest(text=text):
                result=self.query(text,module="tasks",quickLookup=True,parent=doc["id"])
                self.assertEqual(result["inventory"]["refs"],[self.reg["id"]])
                self.assertIn("08:30",result["answer"])
                self.assertNotIn("第一条",result["answer"])
