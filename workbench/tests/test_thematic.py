"""保存、复核、导出、取消和断线均只针对临时工作区。"""
import io
import tempfile
import threading
import time
import unittest
import zipfile
from unittest.mock import patch

from workbench.registry import batch_export
from workbench.studio import Studio
from workbench.thematic import exported, fingerprint, view
from workbench.tests.test_reading import ExampleAI, sample
from workbench.util import UserError


class ThemeModel(ExampleAI):
    def __init__(self):
        super().__init__()
        self.bad = False
        self.enter = threading.Event()
        self.block = threading.Event()
        self.block.set()

    def response(self, batch):
        data = batch["input"]
        if data.get("stage") == "outline":
            self.enter.set()
            self.block.wait(5)
            return {"groups": [dict(title="汇总业务记录并留档",
                                    ids=[] if self.bad else [r["id"] for r in data["rows"]])]}
        if data.get("stage") == "synthesis":
            return {"groups": [dict(key=r["key"], tags=["档案留存", "操作记录"], level="中",
                                    risk="缺少归档将导致记录无法追溯", intent="确保办理过程可追溯",
                                    outcome="事后可复核办理过程",
                                    detail=dict(
                                        kind="强制性义务", owner="商业银行", action="留存办理记录",
                                        content="商业银行应当留存业务办理记录。",
                                        deadline="所引条文未规定具体时限", direct="商业银行",
                                        indirect="所引条文未指明其他相关方", scenarios="不同类型业务办结",
                                        exemption="所引条文未列明豁免情形",
                                        steps=["按业务类型整理办理记录", "核对清单后归档"],
                                        control="档案完整且可以检索", redFlags="已办结的业务找不到记录",
                                        method="抽取已办结业务，按业务编号反查对应档案",
                                    ),
                                    background="<script>test</script>") for r in data["groups"]]}
        return super().response(batch)


class Flow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Studio(self.tmp.name)
        self.ai = self.s.provider = ThemeModel()
        self.addCleanup(self.wait)
        self.addCleanup(self.ai.block.set)

    def wait(self):
        until = time.monotonic() + 8
        while self.s.busy() and time.monotonic() < until:
            time.sleep(0.01)
        self.assertFalse(self.s.busy())

    def read(self, use=True):
        self.ref = self.s.route("interpret", dict(files=[dict(text=sample(4))], consent=True,
                                 generation=self.ai.eid, synthesis=use))["ids"][0]
        self.wait()
        d = self.detail()
        self.args = dict(id=self.ref, consent=True, generation=self.ai.eid, record=d["record"], rev=d["rev"])
        return d

    def detail(self):
        return self.s.route("reading-detail", {"id": self.ref})

    def test_catalog_recovers_failed_quote_by_index_without_a_second_click(self):
        original = self.ai.response
        self.ai.skip = "C002"
        self.ai.incomplete_profile = True
        targets = []

        def reply(batch):
            data = batch["input"]
            if data.get("stage") == "anchor-recovery":
                targets.extend(row["sid"] for row in data["rows"])
                return dict(rows=[dict(sid="C002", scope="适用", reason="须留存记录", items=[
                    dict(cite="S1", task="留存业务办理记录", subject="商业银行")])])
            if data.get("stage") == "auto-audit":
                return {"rows": []}
            return original(batch)

        self.ai.response = reply
        d = self.read()
        self.assertEqual(targets, ["C002"])
        self.assertEqual(d["reading"]["state"], "done")
        self.assertEqual(d["coverage"][1]["items"][0]["quote"], d["parts"][1]["text"])
        self.assertEqual(len(d["themes"]["groups"][0]["ids"]), 4)
        self.assertFalse(d["review"]["checked"])

    def test_bad_anchor_is_not_invented_or_allowed_to_block_other_topics(self):
        original = self.ai.response
        self.ai.skip = "C002"

        def reply(batch):
            data = batch["input"]
            if data.get("stage") == "anchor-recovery":
                return dict(rows=[dict(sid="C002", scope="适用", reason="错误", items=[
                    dict(cite="S9", task="伪造引文", subject="商业银行")])])
            return original(batch)

        self.ai.response = reply
        d = self.read()
        self.assertTrue(d["coverage"][1]["extractionIncomplete"])
        self.assertEqual(d["reading"]["autoAudit"]["incompleteParts"], 1)
        self.assertFalse(d["coverage"][1]["items"])
        self.assertEqual(len(d["themes"]["groups"][0]["ids"]), 3)

    def test_bad_heading_retries_only_the_missing_assignment(self):
        original = self.ai.response
        calls = []

        def reply(batch):
            data = batch["input"]
            if data.get("stage") == "outline":
                calls.append([r["id"] for r in data["rows"]])
                name = "汇总业务记录并留档"
                if len(calls) == 1:
                    return dict(groups=[dict(title=name, ids=["1", "2", "3"]), dict(title="", ids=["4"])])
                return dict(groups=[dict(title=name, ids=["4"])])
            return original(batch)

        self.ai.response = reply
        d = self.read()
        self.assertEqual(calls, [["1", "2", "3", "4"], ["4"]])
        self.assertEqual(len(d["themes"]["groups"][0]["ids"]), 4)

    def test_incomplete_dimension_automatically_resumes_only_failed_group(self):
        original = self.ai.response
        calls = []

        def reply(batch):
            data = batch["input"]
            if data.get("stage") == "outline":
                return dict(groups=[dict(title="保管跨条档案", ids=["1", "3"]),
                                    dict(title="核对交接回执", ids=["2", "4"])])
            result = original(batch)
            if data.get("stage") == "synthesis":
                calls.append([g["key"] for g in data["groups"]])
                if len(calls) < 3:
                    result["groups"] = [g for g in result["groups"] if g["key"] != "T2"] or [dict(key="T2")]
            return result

        self.ai.response = reply
        d = self.read()
        self.assertEqual(calls, [["T1", "T2"], ["T2"], ["T2"]])
        self.assertEqual(len(d["themes"]["groups"]), 2)
        self.assertFalse(d["themes"]["partial"])

    def test_default_flow_persistence_portable(self):
        d = self.read()
        self.assertEqual(d["themes"]["source"], "ai")
        self.assertEqual(len(d["themes"]["groups"][0]["ids"]), 4)
        group = d["themes"]["groups"][0]
        self.assertEqual(group["detail"]["steps"], ["按业务类型整理办理记录", "核对清单后归档"])
        self.assertIn(group["detail"]["method"], group["inspection"])
        self.assertIn(group["detail"]["content"], group["requirement"])
        new = Studio(self.tmp.name)
        self.assertEqual(new.route("reading-detail", {"id": self.ref})["themes"], d["themes"])
        self.assertNotIn("themeAnalysis", new.overview()["files"][0])
        buf = batch_export(new.store, {"ids": [self.ref]})
        with zipfile.ZipFile(io.BytesIO(buf)) as z:
            page = "".join(z.read(k).decode("utf8") for k in z.namelist())
            for word in ("汇总业务记录并留档", "中风险", "办理过程可追溯", 'href="#part-1"', "操作要求", "检查重点"):
                self.assertIn(word, page)
            self.assertNotIn("<script>", page)

    def test_stale_only_on_content_edits(self):
        d = self.read()
        with self.s.store.mutate() as st:
            st["cases"][d["record"]]["coverage"][0]["note"] = "仅改变复核意见"
        self.assertEqual(self.detail()["themes"]["source"], "ai")
        with self.s.store.mutate() as st:
            st["cases"][d["record"]]["coverage"][0]["items"][0]["condition"] = "新增适用条件"
        self.assertTrue(self.detail()["themes"]["stale"])
        self.assertEqual(self.detail()["themes"]["groups"], [])
        self.assertFalse(self.s.overview()["files"][0].get("themeCount"))

    def test_failure_and_independent_regeneration(self):
        self.ai.bad = True
        d = self.read()
        self.assertEqual(d["reading"]["state"], "done")
        self.assertEqual(d["themes"]["groups"], [])
        self.assertNotIn("本地", d["reading"]["message"])
        self.ai.bad = False
        self.ai.requests.clear()
        self.s.route("generate-themes", self.args)
        self.wait()
        final = self.detail()
        self.assertEqual(final["themes"]["source"], "ai")
        self.assertEqual(d["coverage"], final["coverage"])
        self.assertEqual([x["input"]["stage"] for x in self.ai.requests], ["outline", "synthesis"])
        with self.assertRaises(UserError):
            self.s.route("generate-themes", self.args)
        self.ai.bad = True
        self.s.route("generate-themes", {**self.args, "previous": final["reading"]["themeJob"]["id"]})
        self.wait()
        self.assertEqual(final["themes"], self.detail()["themes"])

    def test_cancel_and_reject_bad_tokens(self):
        d = self.read(False)
        self.assertFalse(self.ai.enter.is_set())
        self.assertEqual(d["themes"]["groups"], [])
        for kwargs in (dict(consent=False), dict(generation="old"), dict(rev=-1), dict(record="wrong")):
            with self.assertRaises(UserError):
                self.s.route("generate-themes", {**self.args, **kwargs})
        self.ai.block.clear()
        job = self.s.route("generate-themes", self.args)
        self.assertTrue(self.ai.enter.wait(2))
        with self.assertRaises(UserError):
            self.s.route("generate-themes", self.args)
        self.s.route("cancel-themes", dict(id=self.ref, job=job["job"], confirm=True))
        self.ai.block.set()
        self.wait()
        self.assertEqual(self.detail()["reading"]["themeJob"]["state"], "cancelled")
        self.assertEqual(self.detail()["themes"], d["themes"])

    def test_changes_during_generation(self):
        self.read(False)
        self.ai.block.clear()
        self.s.route("generate-themes", self.args)
        self.assertTrue(self.ai.enter.wait(2))
        with self.s.store.mutate() as st:
            st["cases"][self.args["record"]]["coverage"][0]["items"][0]["task"] = "留存修改后的记录"
        self.ai.block.set()
        self.wait()
        self.assertEqual(self.detail()["reading"]["themeJob"]["state"], "failed")
        self.assertEqual(self.detail()["themes"]["groups"], [])

    def test_only_resolved_model_groups_visible_during_first_read_and_resume(self):
        first_saved = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)
        original = self.ai.response

        def split(batch):
            data = batch["input"]
            if data.get("stage") == "outline":
                return dict(groups=[dict(title="保管跨条档案", ids=["1", "3"]),
                                    dict(title="核对交接回执", ids=["2", "4"])])
            if data.get("stage") == "synthesis" and data["groups"][0]["key"] == "T2":
                first_saved.set()
                release.wait(5)
                raise UserError("服务暂时不可用")
            return original(batch)

        self.ai.response = split
        with patch("workbench.synthesis.PER_BATCH", 1):
            self.ref = self.s.route("interpret", dict(files=[dict(text=sample(4))], consent=True,
                                    generation=self.ai.eid, synthesis=True))["ids"][0]
            self.assertTrue(first_saved.wait(5))
            during = self.detail()
            self.assertFalse(during["record"])
            self.assertEqual(during["reading"]["themeCompleted"], 1)
            self.assertEqual(during["themes"]["groups"][0]["title"], "保管跨条档案")
            release.set()
            self.wait()

        d = self.detail()
        self.assertEqual(d["reading"]["themeJob"]["state"], "failed")
        self.assertTrue(d["themes"]["partial"])
        self.assertEqual((d["themes"]["total"], d["themes"]["pending"]), (2, 1))
        self.assertEqual(d["themes"]["groups"], during["themes"]["groups"])
        group, = d["themes"]["groups"]
        self.assertEqual(group["ids"], [d["coverage"][i]["items"][0]["id"] for i in (0, 2)])
        summary = self.s.overview()["files"][0]
        self.assertEqual((summary["themeCount"], summary["themeTotal"]), (1, 2))
        self.assertNotIn("themeDraft", summary)
        with zipfile.ZipFile(io.BytesIO(batch_export(self.s.store, dict(ids=[self.ref])))) as z:
            html = "".join(z.read(k).decode("utf8") for k in z.namelist())
        self.assertIn("1 / 2", html)
        self.assertIn("保管跨条档案", html)
        self.assertNotIn("核对交接回执", html)
        self.ai.response = original
        self.ai.requests.clear()
        self.s.route("generate-themes", dict(id=self.ref, consent=True, generation=self.ai.eid,
                                            record=d["record"], rev=d["rev"]))
        self.wait()
        finished = self.detail()
        self.assertEqual(len(self.ai.requests), 1)
        self.assertEqual([g["key"] for g in self.ai.requests[0]["input"]["groups"]], ["T2"])
        self.assertEqual(finished["themes"]["groups"][0], group)
        self.assertEqual(finished["themes"]["pending"], 0)
        self.assertFalse(finished["themes"]["partial"])
        self.assertEqual(finished["coverage"], d["coverage"])

    def test_never_render_keyword_or_stale_groups(self):
        d = self.read(False)
        c = self.s.store.state["cases"][d["record"]]
        doc = dict(themeAnalysis=dict(source="local", signature=fingerprint(c),
                                      groups=[dict(title="本地示例")]))
        self.assertEqual(view(doc, c)["groups"], [])
        self.assertEqual(exported(doc, c), "")
        doc["themeDraft"] = dict(model="旧版模型", signature="old", plan={"过期": ["1"]},
                                 valid={"T1": {"title": "过期"}})
        self.assertTrue(view(doc, c)["stale"])
        self.assertEqual(view(doc, c)["groups"], [])
        self.assertEqual(exported(doc, c), "")

    def test_legacy_failure_message_preserves_reason_without_obsolete_status(self):
        d = self.read(False)
        old = "逐项解读完成，AI 归纳未通过。时限待核。已按本地规则归类，可单独重试归纳。"
        with self.s.store.mutate() as state:
            r = state["files"][self.ref]["reading"]
            r.update(message=old, themeJob=dict(state="failed", message=old))
        reopened = Studio(self.tmp.name).route("reading-detail", {"id": self.ref})
        for status in (reopened["reading"], reopened["reading"]["themeJob"]):
            self.assertNotIn("本地", status["message"])
            self.assertIn("时限待核", status["message"])
        self.assertEqual(reopened["themes"]["groups"], [])
        self.assertEqual(d["coverage"], reopened["coverage"])
