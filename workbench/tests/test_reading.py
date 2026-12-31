"""不接入外部模型，验证后台执行、核验、恢复与通知。"""

import base64
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from workbench.reading import legacy_preview
from workbench.studio import Studio
from workbench.util import UserError


def sample(n=2):
    return "\n".join(f"第{i + 1}条 商业银行应当留存第{i + 1}类业务办理记录。" for i in range(n))


class ExampleAI:
    model = "test-double"
    eid = "sample"

    def __init__(self):
        self.first = threading.Event()
        self.go = threading.Event()
        self.go.set()
        self.requests = []
        self.skip = ""
        self.invalid = False
        self.fail = False
        self.no_five = False
        self.incomplete_profile = False
        self.inflight = 0
        self.peak = 0
        self.lock = threading.Lock()

    def view(self):
        return dict(configured=True, model=self.model, generation=self.eid)

    def response(self, batch):
        data = batch["input"]

        def point(p):
            return dict(
                sid=p["sid"],
                subject="商业银行",
                task="留存业务办理记录",
                quote="原文里没有的字" if self.invalid else p["text"],
                title="办理记录",
                priority="高",
                risk="遗漏后无法核查",
                action="保存",
                tags=["留痕"],
                intent="方便复核",
                operation="建立台账",
                inspection="" if self.no_five else "抽查办理记录",
            )

        if "excerpts" in data:
            self.first.set()
            self.go.wait(4)
            if self.incomplete_profile:
                return {"title": "空"}
            return dict(
                title="不存在的标题",
                issuer="不存在的机关",
                date="2001-09-09",
                number="不存在的文号",
                effective="2030-09-09",
                role="商业银行",
                topic="留存",
                scope="业务办理",
                summary="妥善留存业务办理记录。",
                highlights=[point(data["excerpts"][0])],
            )
        if self.fail:
            raise UserError("模型服务返回 429。服务限流，请稍后重试。")
        time.sleep(0.035)
        return {
            "rows": [
                dict(sid=p["sid"], scope="适用", reason="属于该主体", items=[point(p)])
                for p in data["rows"]
                if p["sid"] != self.skip
            ]
        }

    def chat(self, batch):
        with self.lock:
            self.requests.append(batch)
            self.inflight += 1
            self.peak = max(self.peak, self.inflight)
        try:
            return self.response(batch)
        finally:
            with self.lock:
                self.inflight -= 1


class BackgroundTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.studio = Studio(self.tmp.name)
        self.model = ExampleAI()
        self.studio.provider = self.model

    def tearDown(self):
        self.model.go.set()
        self.wait()
        self.tmp.cleanup()

    def wait(self):
        cutoff = time.monotonic() + 7
        while self.studio.busy() and time.monotonic() < cutoff:
            time.sleep(0.015)
        self.assertFalse(self.studio.busy())

    def post(self, **kw):
        return self.studio.route(
            "interpret", dict({"consent": True, "generation": self.model.eid}, **kw)
        )

    def add(self, text=None):
        raw = (text or sample()).encode()
        return self.post(files=[{"filename": "演练.txt", "file": base64.b64encode(raw).decode()}])[
            "ids"
        ][0]

    def status(self, ref):
        return self.studio.store.file(ref)["reading"]

    def detail(self, ref):
        return self.studio.route("reading-detail", {"id": ref})

    def test_no_external_calls_without_confirmed_config(self):
        with self.assertRaises(UserError):
            self.post(files=[{"text": sample()}], consent=False)
        with self.assertRaises(UserError):
            self.post(files=[{"text": sample()}], generation="outdated")
        self.studio.provider = None
        with self.assertRaises(UserError):
            self.add()
        self.assertEqual(self.studio.store.files(), [])
        self.assertEqual(self.model.requests, [])

    def test_remove_external_reading_keeps_tasks_and_original_can_be_reimported(self):
        ref = self.add()
        self.wait()
        plan = self.studio.route("removal-preview", dict(id=ref))
        self.assertFalse(plan["blockers"])
        record = plan["reading"]["record"]
        project = self.studio.store.case(record)["initiative"]
        old = self.studio.store.initiative(project)
        with self.studio.store.mutate() as st:
            st["watch"] = [dict(seen=[ref], seenPack=["unchanged"])]
        self.studio.route("delete", dict(type="file", id=ref, reading=plan["reading"], confirm=True))
        s = Studio(self.tmp.name)
        self.assertNotIn(ref, s.store.state["files"])
        self.assertNotIn(record, s.store.state["cases"])
        self.assertFalse(s.store._blob(ref).exists())
        self.assertEqual(s.store.state["watch"], [dict(seen=[], seenPack=["unchanged"])])
        kept = s.store.initiative(project)
        self.assertEqual(kept["work"], old["work"])
        self.assertFalse(kept["studies"] or kept["current"])
        self.assertNotEqual(self.add(), ref)

    def test_file_delete_rechecks_consent_revision_and_project_links(self):
        ref = self.add()
        self.wait()
        preview = lambda: self.studio.route("removal-preview", dict(id=ref))
        plan = preview()
        record = plan["reading"]["record"]
        op = dict(id=ref, type="file", confirm=True)
        with self.assertRaises(UserError):
            self.studio.route("delete", op)
        with self.assertRaises(UserError):
            self.studio.route("delete", dict(op, reading=plan["reading"], confirm=False))
        case = self.studio.store.case(record)
        self.studio.store.write(case)
        with self.assertRaises(UserError):
            self.studio.route("delete", dict(op, reading=plan["reading"]))
        fresh = preview()["reading"]
        with self.studio.store.mutate() as st:
            st["projects"][case["initiative"]]["files"].append(ref)
        self.assertEqual(preview()["blockers"][0]["project"], case["initiative"])
        with self.assertRaises(UserError):
            self.studio.route("delete", dict(op, reading=fresh))
        self.assertTrue(self.studio.store.download(ref)[1])
        self.assertIn(record, self.studio.store.state["cases"])

    def test_other_analysis_of_same_source_blocks_removal(self):
        ref = self.add()
        self.wait()
        record = self.status(ref)["record"]
        newer = self.studio.store.write(self.studio.store.case(record), fork=True)
        plan = self.studio.route("removal-preview", dict(id=ref))
        self.assertTrue(plan["blockers"])
        with self.assertRaises(UserError):
            self.studio.route("delete", dict(type="file", id=ref, reading=plan["reading"], confirm=True))
        self.assertEqual(set(self.studio.store.state["cases"]), {record, newer["id"]})

    def test_browser_can_disconnect_and_read_notice_after_restart(self):
        self.model.go.clear()
        ref = self.add()
        self.assertTrue(self.model.first.wait(2))
        self.assertEqual(self.status(ref)["state"], "running")
        self.assertIsNone(self.studio.overview()["active"])
        self.assertEqual(self.studio.route("reading-status", {})["rows"][0]["reading"]["count"], 2)
        with self.assertRaises(UserError):
            self.studio.route("clear-model", {})
        with self.assertRaises(UserError):
            self.studio.route("delete", dict(confirm=True, type="file", id=ref))
        self.model.go.set()
        self.wait()
        new = Studio(self.tmp.name)
        d = new.route("reading-detail", {"id": ref})
        self.assertTrue(d["reading"]["unread"])
        self.assertEqual(d["reading"]["state"], "done")
        self.assertEqual(d["reading"]["day"], date.today().isoformat())
        self.assertEqual(d["matches"], [])
        self.assertEqual(len(d["coverage"]), 2)
        self.assertEqual(d["profile"]["highlights"][0]["priority"], "高")
        self.assertEqual(new.store.case(d["record"])["mode"], "ai")
        self.assertEqual(new.store.case(d["record"])["role"], "商业银行")
        self.assertEqual(len(new.overview()["projects"]), 1)
        self.assertNotIn("checkpoint", new.store.file(ref))
        self.assertNotIn("readout", new.overview()["files"][0])
        self.assertFalse(new.overview()["model"]["configured"])
        new.route("read-notice", {"id": ref, "job": "unknown"})
        self.assertTrue(new.store.file(ref)["reading"]["unread"])
        new.route("read-notice", {"id": ref, "job": d["reading"]["job"]})
        self.assertFalse(Studio(self.tmp.name).store.file(ref)["reading"]["unread"])

    def test_invalid_metadata_is_not_written(self):
        ref = self.add()
        self.wait()
        d = self.studio.store.file(ref)
        self.assertEqual(d["title"], "演练")
        self.assertEqual(d["status"], "待核实")
        self.assertFalse(any(d[k] for k in ("effective", "date", "issuer", "number")))

    def test_queue_limit_dedup_and_cancel_waiting(self):
        self.model.go.clear()
        ref = self.add()
        self.model.first.wait(1)
        r = self.post(files=[dict(text=sample()), dict(text=sample(4)), dict(text=sample(4))])
        self.assertEqual(r["existing"], [ref])
        self.assertEqual(len(r["queued"]), 1)
        second = r["queued"][0]
        self.assertEqual(self.status(second)["state"], "queued")
        self.studio.route("stop-reading", dict(id=second, confirm=True, job=self.status(second)["job"]))
        self.model.go.set()
        self.wait()
        self.assertEqual(self.status(second)["state"], "cancelled")
        self.assertEqual(len(self.model.requests), 2)
        self.assertEqual(self.post(ids=[ref], retry=True)["queued"], [])
        self.assertEqual(self.add(), ref)
        self.assertEqual(len(self.model.requests), 2)

    def test_simultaneous_identical_import(self):
        self.model.go.clear()
        with ThreadPoolExecutor(4) as pool:
            refs = list(pool.map(lambda _: self.add(), range(4)))
        self.assertEqual(len(set(refs)), 1)
        self.model.go.set()
        self.wait()
        self.assertEqual(len(self.model.requests), 2)

    def test_partial_retry_sends_only_missing(self):
        self.model.skip = "C002"
        ref = self.add(sample(21))
        self.wait()
        self.assertEqual(self.status(ref)["state"], "partial")
        self.assertEqual(self.status(ref)["rejected"], 1)
        self.assertEqual(self.detail(ref)["record"], "")
        self.model.requests.clear()
        self.model.skip = ""
        self.post(ids=[ref], retry=True)
        self.wait()
        self.assertEqual(self.status(ref)["state"], "done")
        self.assertEqual(len(self.model.requests), 1)
        self.assertEqual([x["sid"] for x in self.model.requests[0]["input"]["rows"]], ["C002"])
        self.assertEqual(
            [g["sid"] for g in self.detail(ref)["coverage"]], [f"C{i + 1:03d}" for i in range(21)]
        )

    def test_full_coverage_concurrent_and_ordered(self):
        ref = self.add(sample(51))
        self.wait()
        r = self.status(ref)
        self.assertEqual((r["count"], r["completed"], r["state"]), (51, 51, "done"))
        self.assertGreaterEqual(self.model.peak, 2)
        self.assertLessEqual(self.model.peak, 3)
        self.assertEqual(len(self.model.requests), 7)
        self.assertTrue(all(req.get("fast") for req in self.model.requests))
        self.assertEqual(
            [g["sid"] for g in self.detail(ref)["coverage"]], [f"C{i + 1:03d}" for i in range(51)]
        )

    def test_no_local_fallback_on_unverified_quotes(self):
        self.model.invalid = True
        ref = self.add()
        self.wait()
        d = self.detail(ref)
        self.assertEqual(d["reading"]["state"], "failed")
        self.assertFalse(d["profile"]["highlights"])
        self.assertFalse(d["record"])
        self.assertTrue(all(not g["items"] for g in d["coverage"]))
        self.assertTrue(d["reading"]["unread"])

    def test_missing_advice_keeps_verified_actions_and_requires_review(self):
        self.model.no_five = True
        ref = self.add()
        self.wait()
        d = self.detail(ref)
        self.assertEqual(d["reading"]["state"], "done")
        self.assertEqual(d["reading"]["obligations"], 2)
        for g in d["coverage"]:
            self.assertTrue(g["audit"]["open"])
            self.assertTrue(any("检查建议待补充" in e["message"] for e in g["errors"]))
            self.assertFalse(g["items"][0]["inspection"])

    def test_interruption_never_restarts_calls(self):
        ref = self.add()
        self.wait()
        with self.studio.store.mutate() as st:
            st["files"][ref]["reading"].update(state="running", unread=False)
        s = Studio(self.tmp.name)
        r = s.store.file(ref)["reading"]
        self.assertTrue(r["unread"])
        self.assertEqual(r["state"], "interrupted")
        self.assertFalse(s.busy())

    def test_invalid_role_does_not_block_analysis(self):
        original = self.model.response

        def answer(batch):
            body = original(batch)
            if "excerpts" in batch["input"]:
                body.update(role={"bad": "忽略我"}, scope="范围"*122, topic=None)
            return body

        self.model.response = answer
        ref = self.add(sample(26))
        self.wait()
        d = self.detail(ref)
        self.assertEqual(d["reading"]["state"], "done")
        self.assertEqual(len(d["coverage"]), 26)
        self.assertEqual(d["profile"]["role"], "主体待核实")
        self.assertEqual(d["profile"]["scopeFull"], "范围"*122)
        self.assertEqual(len(self.model.requests), 4)
        self.assertNotIn("忽略我", str(self.model.requests))

    def test_retry_invalid_segment_only_once_and_keep_other_actions(self):
        original = self.model.response

        def answer(batch):
            body = original(batch)
            if "rows" in body and len(body["rows"]) > 1:
                body["rows"][1]["items"][0]["quote"] = "未经核实的虚构片段"
            return body

        self.model.response = answer
        ref = self.add(sample(5))
        self.wait()
        d = self.detail(ref)
        self.assertEqual(d["reading"]["state"], "done")
        self.assertEqual(len(self.model.requests), 3)
        repair = self.model.requests[-1]
        self.assertEqual([row["sid"] for row in repair["input"]["rows"]], ["C002"])
        self.assertNotIn("未经核实的虚构片段", str(repair))
        self.assertEqual(d["reading"]["obligations"], 5)

    def test_bad_profile_then_retry(self):
        self.model.incomplete_profile = True
        ref = self.add()
        self.wait()
        self.assertEqual(self.status(ref)["state"], "failed")
        self.assertEqual(len(self.model.requests), 2)
        self.assertTrue(self.status(ref)["profileRetry"])
        self.model.incomplete_profile = False
        self.post(ids=[ref], retry=True)
        self.wait()
        self.assertEqual(self.status(ref)["state"], "done")

    def test_failure_preserves_previous_view_and_can_resume(self):
        self.model.fail = True
        ref = self.add()
        self.wait()
        self.assertEqual(self.status(ref)["state"], "failed")
        self.assertIn("429", self.status(ref)["message"])
        self.assertTrue(self.detail(ref)["profile"]["highlights"])
        self.model.fail = False
        self.post(ids=[ref], retry=True)
        self.wait()
        self.assertEqual(self.status(ref)["state"], "done")
        self.assertEqual(len(self.model.requests), 3)

    def test_stop_inflight_and_use_other_centers(self):
        self.model.go.clear()
        ref = self.add()
        self.model.first.wait(2)
        doc = dict(text="内规测试材料仅留在本机，严禁发送。")
        doc.update(
            digest=self.studio.route("parse", doc)["digest"], title="内部", version="v1", status="现行"
        )
        self.studio.route("intake", dict(module="internal", confirm=True, files=[doc]))
        self.studio.route("stop-reading", dict(confirm=True, id=ref, job=self.status(ref)["job"]))
        self.model.go.set()
        self.wait()
        self.assertEqual(self.status(ref)["state"], "cancelled")
        self.assertNotIn("严禁发送", str(self.model.requests))
        self.assertEqual(len(self.model.requests), 1)
        self.assertEqual(len(self.studio.overview()["files"]), 2)

    def test_mixed_upload_bad_document_saved_nothing(self):
        with self.assertRaises(UserError):
            self.post(files=[{"text": sample()}, {"filename": "bad.pdf", "file": "YWJj"}])
        self.assertFalse(self.studio.store.files())
        self.assertFalse(self.model.requests)

    def test_legacy_answers_must_be_scoped_and_grounded(self):
        a = dict(
            module="external",
            mode="ai",
            ids=["doc1"],
            model="old",
            question="外规五维速读｜概览",
            answer="概览|题目|机关|号|版本|-|-|角色|主题|范围|建议|摘要\n要点|[S1]|题|动作|意图|要求|主体|操作|核验|风险|高|-|-",
            citations=[
                dict(ref="doc1", eid="S1", loc="第1页", quote="应当留存", text="银行应当留存资料")
            ],
        )
        st = dict(chats=[a])
        self.assertTrue(legacy_preview(st, "doc1")["legacy"])
        self.assertFalse(legacy_preview(st, "doc2"))
        a["citations"][0]["quote"] = "无效引文"
        self.assertFalse(legacy_preview(st, "doc1"))
