"""问答回归只用内存中的虚构资料与模拟回复，不读本地工作区或调用模型。"""

import unittest
from types import SimpleNamespace

from workbench.assistant import (
    conversation,
    history_window,
    local_reply,
    reference_codes,
    request_scope,
    verify_answer,
)
from workbench.projects import new_project, project_fields
from workbench.util import UserError, dumps


class ChatScope(unittest.TestCase):
    def setUp(self):
        project = new_project(project_fields(dict(title="回执核查", business="模拟业务")))
        self.viewed = project["work"][5]
        self.viewed.update(title="核对签收人", owner="签收组")
        project["work"][0].update(
            code="T-054", legacyCode="TASK-001", title="核对回执期限", owner="档案组"
        )
        self.tasks = dict(module="tasks", project=project["id"])
        files = {
            key: dict(
                id=key, module="external", title=title, version="V1",
                segments=[dict(loc="第一条", text=text)],
            )
            for key, title, text in [
                ("a", "回执规则", "收到回执后应当登记。"),
                ("b", "另行规定", "无关材料专用字样，期限为三天。"),
            ]
        }
        projects = {project["id"]: project}
        self.store = SimpleNamespace(
            state=dict(projects=projects, files=files, cases={}, matrix={}, chats=[]),
            initiative=projects.__getitem__, history=lambda: [],
        )

    def ask_tasks(self, question, **kwargs):
        q, records, rows, _ = request_scope(self.store, dict(self.tasks, question=question, **kwargs))
        reply = local_reply(q, records, rows)
        self.store.state["chats"].append(reply)
        return reply, rows[0]["loc"]

    def test_normalized_identifiers_and_legacy_code(self):
        self.assertEqual(reference_codes("T-054、Ｔ－５４、task 6、Ｒ－３．４、G‑2"),
                         ["T-054", "TASK-006", "R-003.04", "G-002"])
        self.assertEqual(reference_codes("TEST-054 与 TASK-006abc"), [])
        for query, expected in [
            ("T-054", "T-054"), ("Ｔ－０５４", "T-054"), ("TASK-001", "T-054"),
            ("TASK-006", "TASK-006"), ("task－6", "TASK-006"),
        ]:
            with self.subTest(query=query):
                reply, first = self.ask_tasks(f"谁负责{query}？")
                self.assertEqual(first, expected)
                self.assertIn(expected, reply["answer"])
                self.assertEqual([c["loc"] for c in reply["citations"]], [expected])

    def test_explicit_code_wins_over_open_task(self):
        selected = dict(task=self.viewed["id"])
        reply, first = self.ask_tasks("这项谁负责？", **selected)
        self.assertEqual(first, "TASK-006")
        self.assertIn("签收组", reply["answer"])
        reply, first = self.ask_tasks("改查 T－054 的负责人", parent=reply["id"], **selected)
        self.assertEqual(reply["scope"]["viewingTask"], "TASK-006")
        self.assertEqual(first, "T-054")
        self.assertIn("档案组", reply["answer"])
        self.assertNotIn("签收组", reply["answer"])

    def test_follow_up_keeps_last_discussed_task_while_another_is_open(self):
        selected = dict(task=self.viewed["id"])
        reply, _ = self.ask_tasks("T-054 在做什么？", **selected)
        for question in ("下一步呢？", "那谁负责？"):
            reply, first = self.ask_tasks(question, parent=reply["id"], **selected)
            self.assertEqual(first, "T-054")
            self.assertIn("档案组", reply["answer"])
            self.assertNotIn("签收组", reply["answer"])
        reply, first = self.ask_tasks("切回本页任务，谁负责？", parent=reply["id"], **selected)
        self.assertEqual(first, "TASK-006")
        self.assertIn("签收组", reply["answer"])

    def test_shared_project_word_is_not_enough_to_cite_an_unrelated_task(self):
        project = self.store.state["projects"][self.tasks["project"]]
        project["title"] = "代扣项目"
        self.viewed["title"] = "代扣报表抽样"
        answer, _ = self.ask_tasks("代扣回执要存多久？")
        self.assertEqual([x["loc"] for x in answer["citations"]], ["T-054"])

    def test_topical_lookup_does_not_return_an_unrelated_schedule(self):
        answer, _ = self.ask_tasks("回执要存多久？")
        self.assertIn("T-054", answer["answer"])
        self.assertNotIn("未完成任务", answer["answer"])
        self.assertNotIn("签收组", answer["answer"])
        unrelated, _ = self.ask_tasks("帮我写首关于落叶的短诗")
        self.assertIn("连接 AI", unrelated["answer"])
        self.assertFalse(unrelated["citations"])

    def test_changing_subject_without_an_identifier_then_back_to_page(self):
        selected = dict(task=self.viewed["id"])
        reply, _ = self.ask_tasks("是谁负责处理这条？", **selected)
        reply, first = self.ask_tasks("回执期限该找谁？", parent=reply["id"], **selected)
        self.assertEqual(first, "T-054")
        self.assertNotIn("下一步", reply["answer"])
        reply, first = self.ask_tasks("那下一步呢？", parent=reply["id"], **selected)
        self.assertEqual(first, "T-054")
        reply, _ = self.ask_tasks("切回当前任务", parent=reply["id"], **selected)
        reply, first = self.ask_tasks("再告诉我谁负责", parent=reply["id"], **selected)
        self.assertEqual(first, "TASK-006")
        reply, _ = self.ask_tasks("整个项目还有多少项工作？", parent=reply["id"], **selected)
        self.assertNotIn("references", reply["scope"])
        self.assertIn("6 项当前工作", reply["answer"])

    def test_recent_four_turns_in_order_and_only_latest_anchors(self):
        chats = self.store.state["chats"]
        for i in range(6):
            chats.append(dict(
                id=f"a{i}", parent=f"a{i-1}" if i else "", module="external",
                ids=["a", "b"], question=f"问题{i}", answer=f"回答{i}",
                citations=[dict(ref="a", loc=f"位置{i}")],
            ))
        params = dict(module="external", ids=["b", "a"], parent="a5", question="帮我再解释一下")
        q, _, rows, history = request_scope(self.store, params)
        expected = [dict(question=f"问题{i}", reply=f"回答{i}") for i in range(2, 6)]
        self.assertEqual(history, expected)
        self.assertEqual(history_window(chats, params, None)[1], [("a", "位置5")])
        self.assertEqual(conversation(q, rows, history)[0]["input"]["history"], expected)
        chats[3]["ids"] = ["a"]
        self.assertEqual(history_window(chats, params, None)[0], expected[-2:])

    def test_no_reuse_across_changed_scopes_or_deleted_turns(self):
        params = dict(module="external", ids=["a"], parent="previous")
        chats = [dict(id="previous", module="external", ids=["a"], question="问题", answer="回答")]
        for change in (
            dict(module="home"), dict(ids=["b"]), dict(project="another"),
            dict(task="other"), dict(parent="deleted"), dict(general=True),
        ):
            with self.subTest(change=change), self.assertRaises(UserError):
                history_window(chats, dict(params, **change), None)
        with self.assertRaises(UserError):
            history_window(chats, params, dict(loc="第二条"))

    def test_single_file_preview_and_reply_exclude_other_material(self):
        for module, deep in [("home", False), ("external", True)]:
            with self.subTest(module=module):
                q, records, rows, follow = request_scope(
                    self.store, dict(module=module, question="期限为几天？", ids=["a"], deep=deep)
                )
                self.assertEqual([r["id"] for r in records], ["a"])
                self.assertEqual([r["ref"] for r in rows], ["a"])
                preview = conversation(q, rows, follow)
                self.assertIn("收到回执后应当登记", dumps(preview))
                self.assertNotIn("另行规定", dumps(preview))
                self.assertNotIn("无关材料专用字样", dumps(preview))
                self.assertNotIn("ref", preview[0]["input"]["evidence"][0])
                if not deep:
                    reply = local_reply(q, records, rows)
                    self.assertNotIn("无关材料专用字样", dumps(reply))
                    self.assertEqual([r["ref"] for r in reply["citations"]], ["a"])

    def test_free_question_preserved_without_attaching_local_material(self):
        params = dict(module="home", general=True, question="把「请明天登记」改写成英文邮件，限两句。")
        q, records, rows, follow = request_scope(self.store, params)
        self.assertFalse(records or rows)
        payload = conversation(q, rows, follow)[0]["input"]
        self.assertEqual(payload["question"], params["question"])
        self.assertEqual(payload["evidence"], [])
        self.assertNotIn("回执规则", dumps(payload))
        with self.assertRaises(UserError):
            request_scope(self.store, dict(params, ids=["a"]))


class AnswerVerification(unittest.TestCase):
    def setUp(self):
        row = dict(eid="S1", text="收到回执后应当登记。", ref="a", loc="第一条")
        self.lookup = {"S1": row, "S2": dict(row, eid="S2", ref="b")}
        self.batch = dict(input=dict(scope=dict(all=False), evidence=[row]))

    def test_general_advice_with_available_evidence_is_labelled(self):
        suggestion = "可以用表格记录移交日期。"
        answer, citations, _ = verify_answer(
            dict(answer=suggestion, kind="general", citations=[]), self.batch, self.lookup
        )
        self.assertIn("一般讨论", answer)
        self.assertIn(suggestion, answer)
        self.assertEqual(citations, [])

    def test_no_local_facts_in_free_discussion(self):
        batch = dict(input=dict(scope=dict(all=False), evidence=[]))
        valid = dict(kind="general", answer="Please register tomorrow.", citations=[])
        answer, citations, _ = verify_answer(valid, batch, {})
        self.assertIn(valid["answer"], answer)
        self.assertEqual(citations, [])
        with self.assertRaises(UserError):
            verify_answer(dict(kind="grounded", answer="本机构已登记。"), batch, {})

    def test_full_reading_and_clause_analysis_require_local_evidence(self):
        for scope in (dict(all=True), dict(focus="第一条")):
            batch = dict(input=dict(self.batch["input"], scope=scope))
            with self.subTest(scope=scope), self.assertRaises(UserError):
                verify_answer(dict(kind="general", answer="可考虑登记。"), batch, self.lookup)

    def test_unsupported_replaces_claim_and_preserves_helpful_fields(self):
        response = dict(
            answer="本机构已完成登记。", unsupported=True, citations=[],
            guidance="可查询登记簿。", clarification="请问是哪一天的回执？",
        )
        answer, citations, _ = verify_answer(response, self.batch, self.lookup)
        self.assertNotIn(response["answer"], answer)
        self.assertIn(response["guidance"], answer)
        self.assertIn(response["clarification"], answer)
        self.assertEqual(citations, [])
        with self.assertRaises(UserError):
            verify_answer(dict(response, guidance="参见【S2】"), self.batch, self.lookup)

    def test_facts_require_verifiable_quotes_from_current_batch(self):
        quote = dict(eid="S1", quote="收到回执后应当登记")
        valid = dict(kind="grounded", answer="应当登记 [S1]。", citations=[quote])
        _, citations, _ = verify_answer(valid, self.batch, self.lookup)
        self.assertEqual(citations[0]["ref"], "a")
        for invalid in [
            dict(kind="grounded", answer="已完成登记", citations=[]),
            dict(answer="已完成登记", citations=[]),
            dict(valid, citations=[dict(quote, quote="必须当日登记")]),
            dict(valid, answer="应当登记 [S2]。", citations=[dict(quote, eid="S2")]),
            dict(kind="general", answer="已完成登记【S1】", citations=[]),
        ]:
            with self.subTest(response=invalid), self.assertRaises(UserError):
                verify_answer(invalid, self.batch, self.lookup)
