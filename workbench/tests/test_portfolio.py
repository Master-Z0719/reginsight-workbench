"""新制度清单与差异矩阵的端到端验收。只启用临时 Studio 和离线模型。"""
import tempfile
import time
import unittest

from workbench.studio import Studio
from workbench.tests.test_reading import sample
from workbench.tests.test_thematic import ThemeModel
from workbench.util import UserError


class PolicyModel(ThemeModel):
    def __init__(self):
        super().__init__()
        self.status = "部分满足"
        self.associate = True

    def response(self, batch):
        data = batch["input"]
        if data.get("stage") == "policy-identify":
            return dict(
                profiles=[dict(id=d["id"], department="业务部", topic="档案留存") for d in data["policies"]],
                links=[dict(policy=d["id"], external=e["id"], reason="同为业务归档")
                       for d in data["policies"] for e in data["externals"] if self.associate],
            )
        if data.get("stage") == "policy-compare":
            refs = []
            for p in data["policies"]:
                part = p["parts"][0]
                refs.append(dict(policy=p["id"], sid=part["sid"], quote=part["text"]))
            return dict(rows=[
                dict(code=g["code"], status=self.status, evidence=refs, current="业务部归档部分业务",
                     gap="第三类记录缺少保存规定", level="高", reason="第三类无法追溯",
                     advice="补充第三类记录的归档条款")
                for g in data["groups"]
            ])
        if data.get("stage") == "policy-revision":
            return dict(draft="业务部应当在办理后留存第三类业务的记录。")
        return super().response(batch)


class PortfolioFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s = Studio(self.tmp.name)
        self.ai = self.s.provider = PolicyModel()
        self.addCleanup(self.wait)
        self.auth = dict(consent=True, generation=self.ai.eid)
        self.ext = self.s.route("interpret", dict(self.auth, files=[dict(text=sample(4))],
                                                  synthesis=True, autoAudit=False))["ids"][0]
        self.wait()
        self.ai.requests.clear()

    def wait(self):
        limit = time.monotonic() + 5
        while self.s.busy() and time.monotonic() < limit:
            time.sleep(.01)
        self.assertFalse(self.s.busy())

    def upload(self, category, status="现行", version="V1"):
        text = "第一条 业务部应当保存第" + category + "类办理记录。"
        payload = dict(text=text, title=category + "类档案制度", version=version,
                       effective="2025-01-01", status=status)
        payload["digest"] = self.s.route("parse", payload)["digest"]
        row, = self.s.route("intake", dict(module="internal", confirm=True, files=[payload]))
        return row["id"]

    def job(self, **args):
        job = self.s.route("policy-match", dict(self.auth, **args))
        self.wait()
        stored = self.s.route("progress", dict(job=job["job"]))
        self.assertEqual(stored["state"], "done", stored["message"])
        return stored

    def match(self, ids, **options):
        job = self.job(ids=ids, externals=[self.ext], **dict(dict(day="2026-05-01", auto=True), **options))
        ref, = job["ids"]
        return self.s.route("matrix-detail", dict(id=ref))

    def test_optional_intake_skips_missing_metadata_without_assuming_validity(self):
        from workbench.documents import policy_version
        from workbench.policy_ai import _documents
        payload = dict(text="第一条 由经办人保留完整变更记录。")
        payload["digest"] = self.s.route("parse", payload)["digest"]
        row, = self.s.route("intake",dict(module="internal",confirm=True,files=[payload]))
        self.assertTrue(row["title"].startswith("未命名制度 · "))
        self.assertEqual(policy_version(row),"导入版本")
        self.assertEqual(row["status"],"待核实")
        self.assertFalse(row["effective"])
        self.assertEqual(_documents([self.s.store.doc(row["id"])])[0]["version"],"")
        self.assertFalse(self.ai.requests)
        with self.assertRaises(UserError):
            self.s.route("intake",dict(module="internal",confirm=True,files=[payload]))
        with self.assertRaises(UserError):
            self.s.route("intake",dict(module="tasks",confirm=True,files=[payload]))
        self.assertEqual(len(self.s.store.docs()),1)

    def test_metadata_edit_preserves_source_and_previous_matches(self):
        key = self.upload("一")
        original = self.s.store.original(key)[1]
        old = self.match([key])
        row = self.s.route("update-policy", dict(id=key, rev=0, fields={
            "issuer": "系统管理部", "number": "测试〔2030〕10号", "topic": "业务登记", "date": "2025-01-01"}))
        self.assertEqual(row["metaRev"], 1)
        self.assertIn("业务登记", row["tags"])
        self.assertEqual(self.s.store.original(key)[1], original)
        self.assertFalse(self.s.route("matrix-detail", dict(id=old["id"]))["outdated"])
        self.assertEqual(self.s.overview()["policies"]["rows"][0]["department"],"系统管理部")
        with self.assertRaises(UserError):
            self.s.route("update-policy", dict(id=key, rev=0, fields={"issuer":"冲突"}))
        self.assertEqual(Studio(self.tmp.name).store.doc(key)["issuer"],"系统管理部")
        self.assertEqual(self.s.store.doc(key)["edits"][0]["changes"]["issuer"], ["", "系统管理部"])

    def test_policy_version_edit_preserves_history_but_invalidates_cache(self):
        key = self.upload("一")
        old = self.match([key])
        self.ai.requests.clear()
        self.s.route("update-policy",dict(id=key,rev=0,fields=dict(version="新登记版",effective="2025-10-02")))
        historic = self.s.route("matrix-detail",dict(id=old["id"]))
        self.assertTrue(historic["outdated"])
        self.assertEqual(historic["policies"],old["policies"])
        self.assertEqual(historic["rows"],old["rows"])
        self.assertFalse(self.s.overview()["policies"]["rows"][0]["matched"])
        self.assertNotIn(key,self.s.store.state["policyProfiles"])
        fresh = self.match([key])
        self.assertTrue(self.ai.requests)
        self.assertFalse(fresh["outdated"])
        self.assertNotEqual(fresh["id"],old["id"])
        self.assertEqual(fresh["policies"][0]["version"],"新登记版")
        self.assertEqual(self.match([key])["id"],fresh["id"])

    def test_policy_metadata_guards_and_atomicity(self):
        key = self.upload("一")
        self.upload("一",version="V2")
        before = self.s.store.doc(key)
        for changes in [dict(version="V2"), dict(until="2024-01-01",issuer="不得写入"),
                        dict(status="默认"),dict(status=[]),dict(effective="2025-02-29"),dict(title=""),
                        dict(number="换\n行"),dict(series="不得写入"),dict(text="替换原文"),
                        dict(digest="123"),dict(sample=False),dict(verification={}),dict(issuer="甲"*131)]:
            with self.subTest(changes=changes),self.assertRaises(UserError):
                self.s.route("update-policy",dict(id=key,rev=0,fields=changes))
        with self.assertRaises(UserError):
            self.s.route("update-policy",dict(id=self.ext,rev=0,fields=dict(topic="不适用")))
        self.assertEqual(self.s.store.doc(key),before)
        confirmed=self.s.route("register-policy",dict(id=key,version="核实版",confirm=True,
            reviewer="模拟核实人", basis="测试签发记录",effective="2025-06-01"))
        with self.assertRaises(UserError):
            self.s.route("update-policy",dict(id=confirmed["id"],rev=0,fields=dict(effective="2025-01-01")))
        revised=self.s.route("update-policy",dict(id=confirmed["id"],rev=0,fields=dict(issuer="核算部")))
        self.assertEqual(revised["verification"],confirmed["verification"])

    def test_external_export_uses_latest_matrix_and_skips_outdated_rows(self):
        from io import BytesIO
        from zipfile import ZipFile
        from workbench.registry import batch_export

        def export():
            with ZipFile(BytesIO(batch_export(self.s.store, {"ids": [self.ext]}))) as z:
                return "".join(z.read(k).decode("utf8") for k in z.namelist())

        ids = [self.upload("一"), self.upload("二")]
        first = self.match(ids)
        page = export()
        self.assertIn("已识别差异 1 项", page)
        self.assertIn("G-001 · 部分满足", page)
        self.assertIn("二类档案制度", page)
        self.ai.status = "满足"
        second = self.match(ids, redo=True)
        page = export()
        self.assertIn("G-001 · 满足", page)
        self.assertNotIn(first["id"], page)
        with self.s.store.mutate() as st:
            st["matrix"][second["id"]]["rows"][0]["title"] = "另一个版本的目录"
        self.assertIn(first["id"], export())

    def test_many_policies_one_catalog_record_cache_and_reopen(self):
        ids = [self.upload("一"), self.upload("二")]
        batch = self.match(ids)
        row, = batch["rows"]
        self.assertEqual((row["code"], row["id"]), ("R-001", "G-001"))
        self.assertTrue(row["mapped"])
        self.assertEqual(row["policies"], ids)
        self.assertEqual(len(row["quotes"]), 4)
        self.assertEqual([e["policy"] for e in row["evidence"]], ids)
        for source in row["evidence"]:
            self.assertIn("第一条", source["loc"])
            raw = self.s.route("material", dict(id=source["policy"]))["text"]
            self.assertIn(source["quote"], raw)
        inventory = self.s.route("overview", {})["policies"]
        self.assertEqual(inventory["stats"]["matched"], 1)
        self.assertEqual(inventory["stats"]["high"], 1)
        self.assertEqual(sum(p["gaps"] for p in inventory["rows"]), 1)
        self.assertEqual([req["input"]["stage"] for req in self.ai.requests],
                         ["policy-identify", "policy-compare"])
        self.assertEqual(self.match(ids)["id"], batch["id"])
        self.assertEqual(len(self.ai.requests), 2)
        self.s = Studio(self.tmp.name)
        self.s.provider = self.ai
        self.assertEqual(self.match(ids)["id"], batch["id"])
        self.assertEqual(len(self.ai.requests), 2)
        self.ai.status = "满足"
        next_batch = self.match(ids, redo=True)
        self.assertNotEqual(next_batch["id"], batch["id"])
        stats = self.s.route("overview", {})["policies"]["stats"]
        self.assertEqual((stats["rate"], stats["high"]), (100, 0))
        self.assertEqual(self.s.route("matrix-detail", dict(id=batch["id"]))["rows"][0]["status"], "部分满足")

    def test_dispatch_report_and_revision_survive_restart(self):
        ref = self.match([self.upload("一")])["id"]
        args = dict(id=ref, row="G-001", due="2030-05-10", owner="业务部", priority="高")
        link = self.s.route("matrix-task", args)
        with self.assertRaises(UserError):
            self.s.route("matrix-task", args)
        output = self.s.route("matrix-report", dict(id=ref))
        job = self.job(revision=ref, row="G-001")
        self.assertEqual(self.ai.requests[-1]["input"]["stage"], "policy-revision")
        s = Studio(self.tmp.name)
        t = s.route("matrix-detail", dict(id=ref))["rows"][0]["task"]
        self.assertEqual(t["id"], link["id"])
        self.assertEqual(t["status"], "待处理")
        project = s.route("project", dict(id=link["project"]))
        task = next(w for w in project["work"] if w["id"] == link["id"])
        self.assertEqual(task["owner"], "业务部")
        self.assertIn("R-001", task["title"])
        report = s.route("material", dict(id=output["id"]))
        self.assertEqual(report["module"], "outputs")
        for text in (ref, "R-001", "G-001", "第一条", "第三类记录缺少保存规定"):
            self.assertIn(text, report["text"])
        draft = s.route("material", dict(id=job["output"]))
        self.assertEqual((draft["module"], draft["status"]), ("outputs", "草案"))
        self.assertIn("留存第三类业务的记录", draft["text"])

    def test_delete_one_batch_requires_confirmation_and_keeps_outputs_and_tasks(self):
        pid = self.upload("一")
        old = self.match([pid])
        self.ai.status = "满足"
        batch = self.match([pid], redo=True)
        self.assertEqual(self.s.overview()["policies"]["stats"]["rate"], 100)
        args = dict(id=old["id"], row="G-001", due="2030-05-10", owner="业务部", priority="高")
        task = self.s.route("matrix-task", args)
        report = self.s.route("matrix-report", dict(id=old["id"]))
        for target in [batch, old]:
            op = dict(id=target["id"], rev=target["rev"], confirm=True)
            for invalid in [dict(confirm=False), dict(rev=0), dict(id=pid)]:
                with self.assertRaises(UserError):
                    self.s.route("matrix-delete", {**op, **invalid})
            self.s.route("matrix-delete", op)
            with self.assertRaises(UserError):
                self.s.route("matrix-delete", op)
            if target is batch:
                self.assertEqual(self.s.overview()["policies"]["stats"]["rate"], 0)
                self.assertEqual(self.s.route("matrix-detail", dict(id=old["id"]))["rows"][0]["task"]["id"], task["id"])
        s = Studio(self.tmp.name)
        self.assertFalse(s.overview()["policies"]["batches"])
        self.assertIsNone(s.overview()["policies"]["stats"]["rate"])
        self.assertFalse(s.store.state.get("matrixTasks"))
        self.assertIn(task["id"], [t["id"] for t in s.route("project", dict(id=task["project"]))["work"]])
        output = s.route("material", dict(id=report["id"]))
        self.assertNotIn("matrixId", output)
        self.assertEqual(output["removedMatrix"], old["id"])
        self.assertIn(old["id"], output["text"])
        self.assertIn(pid, s.store.state["files"])

    def legacy_batch(self, pid):
        from workbench.compare import attach, comparison_inputs, match
        case = self.s.store.case(self.s.store.file(self.ext)["reading"]["record"])
        doc = self.s.store.doc(pid)
        evidence = pid + "/" + doc["segments"][0]["key"]
        rows = [match(t, "部分覆盖", evidence, "缺少留存条件", "补充要求", [], "AI")
                for t in comparison_inputs(case)]
        attach(case, [doc], rows, "ai", "离线测试")
        return self.s.store.write(case)

    def test_external_removal_blocked_by_matrix_until_separate_deletion(self):
        pid = self.upload("一")
        batch = self.match([pid])
        plan = self.s.route("removal-preview", dict(id=self.ext))
        self.assertEqual(plan["blockers"][0]["batch"], batch["id"])
        self.assertEqual(plan["reading"]["total"], 1)
        op = dict(type="file", id=self.ext, reading=plan["reading"], confirm=True)
        with self.assertRaises(UserError):
            self.s.route("delete", op)
        self.assertIn(self.ext, self.s.store.state["files"])
        self.s.route("matrix-delete", dict(id=batch["id"], rev=batch["rev"], confirm=True))
        self.s.route("delete", op)
        self.assertNotIn(self.ext, self.s.store.state["files"])
        self.assertIn(pid, self.s.store.state["files"])

    def test_legacy_delete_keeps_catalog_and_new_batch(self):
        pid = self.upload("一")
        case = self.legacy_batch(pid)
        catalog = self.s.store.file(self.ext)["themeAnalysis"]
        legacy, = self.s.overview()["policies"]["batches"]
        self.assertTrue(legacy["legacy"])
        batch = self.match([pid])
        op = dict(id=legacy["id"], rev=legacy["rev"], confirm=True)
        with self.assertRaises(UserError):
            self.s.route("matrix-delete", dict(op, rev=legacy["rev"]-1))
        self.s.route("matrix-delete", op)
        s = Studio(self.tmp.name)
        saved = s.store.case(case["id"])
        self.assertEqual(saved["coverage"], case["coverage"])
        self.assertEqual(saved["rev"], case["rev"]+1)
        self.assertFalse(saved["internal"] or saved["matches"])
        self.assertEqual(s.store.file(self.ext)["themeAnalysis"], catalog)
        self.assertEqual(s.store.file(self.ext)["reading"]["record"], case["id"])
        self.assertEqual([b["id"] for b in s.overview()["policies"]["batches"]], [batch["id"]])
        self.assertEqual(s.overview()["studies"][0]["results"], 0)
        self.assertEqual(s.route("matrix-detail", dict(id=batch["id"]))["id"], batch["id"])

    def test_text_comparison_survives_report_cache_and_does_not_create_formal_gap(self):
        pid = self.upload("一", "待核实")
        batch = self.match([pid])
        r = batch["rows"][0]
        self.assertTrue(batch["textOnly"])
        self.assertEqual((batch["textCompared"], batch["textGaps"]), (1, 1))
        self.assertEqual((r["textStatus"], r["textLevel"], r["status"]), ("部分满足", "高", "待补证"))
        self.assertTrue(r["evidence"] and r["current"] and r["gap"] and r["advice"])
        self.assertIn("上传", batch["versionNote"])
        self.ai.requests.clear()
        self.assertEqual(self.match([pid])["id"], batch["id"])
        self.assertEqual(len(self.ai.requests), 0)
        data = self.s.route("overview", {})["policies"]
        self.assertEqual((data["rows"][0]["textCompared"], data["rows"][0]["textGaps"]), (1, 1))
        self.assertEqual(data["batches"][0]["textCodes"], {"R-001": "部分满足"})
        self.assertEqual((data["stats"]["textCovered"], data["stats"]["textPartial"], data["stats"]["textTotal"]),
                         (0, 1, 1))
        self.assertEqual((batch["coverageRate"], batch["inclusiveRate"]), (0, 100))
        self.assertIsNone(data["stats"]["rate"])
        self.assertEqual((data["stats"]["revise"], data["stats"]["high"]), (0, 0))
        output = self.s.route("matrix-report", dict(id=batch["id"]))
        html = self.s.route("material", dict(id=output["id"]))["text"]
        for field in ("文本对照", "不计入正式覆盖率", "部分覆盖", r["current"], r["gap"], r["advice"]):
            self.assertIn(field, html)
        with self.assertRaises(UserError):
            self.s.route("matrix-task", dict(id=batch["id"], row=r["id"]))

    def test_ai_effective_version_counts_and_keeps_registration(self):
        payload = dict(text="第一条 本制度自2024年1月1日起施行。业务人员应当按规定保存记录。",
                       title="线上业务归档规范", status="待核实", version="2024")
        payload["digest"] = self.s.route("parse", payload)["digest"]
        pid = self.s.route("intake", dict(module="internal", confirm=True, files=[payload]))[0]["id"]
        original = self.ai.response

        def with_version(batch):
            answer = original(batch)
            data = batch["input"]
            if data.get("stage") == "policy-identify":
                p = data["policies"][0]
                answer["profiles"][0].update(versionCheck=dict(
                    state="现行", basis="直接施行", effective="2024-01-01",
                    reason="第一条明确生效日", sids=[p["parts"][0]["sid"]]))
            return answer

        self.ai.response = with_version
        self.ai.status = "满足"
        b = self.match([pid])
        self.assertFalse(b["textOnly"])
        self.assertEqual(b["policies"][0]["versionDecision"]["state"], "现行")
        self.assertEqual((b["coverageRate"], b["inclusiveRate"]), (100, 100))
        self.assertEqual(self.s.overview()["policies"]["stats"]["rate"], 100)
        self.assertEqual(self.s.store.state["files"][pid]["status"], "待核实")
        past = self.match([pid], day="2023-12-31")
        self.assertTrue(past["textOnly"])
        self.assertEqual(past["policies"][0]["versionDecision"]["state"], "未生效")
        self.assertEqual(self.match([pid])["id"], b["id"])
        self.assertEqual(self.s.overview()["policies"]["rows"][0]["versionDecision"]["day"], b["day"])

    def test_unresolved_row_is_rechecked_then_reused(self):
        pid = self.upload("二")
        self.ai.status = "待补证"
        original = self.ai.response

        def resolve(batch):
            reply = original(batch)
            data = batch["input"]
            if data["stage"] == "policy-compare" and data["groups"][0].get("draft"):
                reply["rows"][0]["status"] = "满足"
            return reply

        self.ai.response = resolve
        b = self.match([pid])
        self.assertTrue(b["scopeReviewed"])
        self.assertEqual(b["coverageRate"], 100)
        self.ai.requests.clear()
        self.assertEqual(self.match([pid])["id"], b["id"])
        self.assertFalse(self.ai.requests)

    def test_text_comparison_checks_draft_against_source_before_publishing(self):
        pid = self.upload("一", "待核实")
        original = self.ai.response

        def second_read(batch):
            answer = original(batch)
            data = batch["input"]
            if data.get("stage") == "policy-compare" and data["groups"][0].get("draft"):
                answer["rows"][0].update(status="满足", reason="第一条已明确留存要求",
                                         current="业务部应保存办理记录", level="待评估")
            return answer

        self.ai.response = second_read
        batch = self.match([pid])
        self.assertTrue(batch["textReviewed"])
        self.assertEqual(len(self.s.overview()["policies"]["batches"]), 1)
        r = batch["rows"][0]
        self.assertEqual((r["textStatus"], r["gap"], r["advice"]), ("满足", "", ""))
        self.assertEqual((batch["textGaps"], r["status"]), (0, "待补证"))
        self.assertTrue(r["evidence"])

    def test_unverified_and_before_effective_date_never_count_as_covered(self):
        self.ai.status = "满足"
        unverified = self.upload("一", "待核实")
        current = self.upload("二")
        for ids, asof in (([unverified], "2026-05-01"), ([current], "2024-12-31")):
            batch = self.match(ids, day=asof)
            self.assertEqual(batch["rows"][0]["status"], "待补证")
            with self.assertRaises(UserError):
                self.s.route("matrix-task", dict(id=batch["id"], row="G-001"))
            with self.assertRaises(UserError):
                self.s.route("policy-match", dict(self.auth, revision=batch["id"], row="G-001"))
        stats = self.s.route("overview", {})["policies"]["stats"]
        self.assertIsNone(stats["rate"])
        self.assertEqual((stats["revise"], stats["high"]), (0, 0))

    def test_unrelated_policies_no_fake_match_and_explicit_scope(self):
        self.ai.associate = False
        pid = self.upload("一")
        job = self.job(ids=[pid], externals=[self.ext], auto=True, day="2026-05-01")
        self.assertEqual(job["ids"], [])
        policies = self.s.route("overview", {})["policies"]
        self.assertEqual(policies["stats"]["matched"], 0)
        self.assertEqual(policies["rows"][0]["department"], "业务部")
        self.assertEqual(self.match([pid], auto=False)["external"], self.ext)

    def test_duplicate_versions_wrong_generation_or_missing_consent_never_send(self):
        ids = [self.upload("一"), self.upload("一", version="V2")]
        self.assertEqual(self.s.route("overview", {})["policies"]["stats"]["total"], 1)
        args = dict(self.auth, ids=ids[:1], day="2026-05-01", externals=[self.ext])
        for options in (dict(ids=ids), dict(generation="outdated"), dict(consent=False)):
            with self.assertRaises(UserError):
                self.s.route("policy-match", dict(args, **options))
        self.assertEqual(self.ai.requests, [])
