"""外规中心回归。只使用临时工作区和虚构模型回包，不读取个人资料。"""

import copy
import io
import re
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree
from zipfile import ZipFile

from workbench.assistant import request_scope
from workbench.documents import parse
from workbench.registry import batch_export, effective_status, public_text, series
from workbench.reports import printable, xlsx
from workbench.studio import Studio
from workbench.tests.test_reading import ExampleAI, sample
from workbench.util import UserError

MISSED = "第一条 商业银行应当保存客户资料，并应当向监管机构报告处理情况。"


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = Studio(self.temp.name)
        self.model = ExampleAI()
        self.app.provider = self.model
        self.api = self.app.route
        self.addCleanup(self.wait)

    def wait(self):
        self.model.go.set()
        timeout = time.monotonic() + 8
        while self.app.busy() and time.monotonic() < timeout:
            time.sleep(0.01)
        self.assertFalse(self.app.busy())

    def add(self, body=None):
        data = self.api(
            "interpret",
            dict(files=[dict(text=body or sample())], generation=self.model.eid, consent=True),
        )
        self.wait()
        self.doc = data["ids"][0]
        self.assertTrue(self.details()["record"])
        return self.doc

    def details(self):
        return self.api("reading-detail", dict(id=self.doc))

    def entry(self):
        return next(d for d in self.app.overview()["files"] if d["id"] == self.doc)

    def change(self, op, **kw):
        d = self.details()
        body = dict(id=d["record"], rev=d["rev"], op=op, **kw)
        result = self.api("check-reading", body)
        self.assertEqual(result["review"], self.entry()["review"])
        self.assertEqual(result["review"], self.details()["review"])
        return result

    def internal(self, status="现行", title="客户资料管理细则", body=None):
        data = dict(
            text=body or "第一条 本行应当保存业务办理记录。\n第二条 业务部门每季逐笔核实并报告。"
        )
        f, _ = parse(data)
        record = dict(data, digest=f["digest"], title=title, version="业务审核版", status=status)
        self.api("intake", dict(module="internal", confirm=True, files=[record]))
        return next(d["id"] for d in self.app.overview()["files"] if d["title"] == title)

    def proof(self, policy, q="", skip=0):
        d = self.details()
        g = d["coverage"][0]
        b = dict(id=d["record"], rev=d["rev"], sid=g["sid"], rid=g["items"][0]["id"])
        hit = self.api("reading-proof", dict(b, query=q, skip=skip, doc=policy))
        if hit["rows"]:
            b["evidence"] = hit["rows"][0]["key"]
        return b, hit

    def test_claims_in_one_segment_can_be_resolved_individually_and_undone(self):
        self.add(MISSED)
        d = self.details()
        g = d["coverage"][0]
        self.assertEqual((d["review"]["missing"], d["review"]["needs"]), (2, 1))
        v1, v2 = g["audit"]["lost"]
        self.change("later", sid=g["sid"], key=v1["key"])
        self.assertEqual(self.entry()["review"]["deferred"], 1)
        self.change("omit", sid=g["sid"], key=v2["key"], note="本段已表达相同要求")
        self.assertEqual(self.entry()["review"]["missing"], 1)
        self.change("add", sid=g["sid"], key=v1["key"])
        updated = self.details()
        self.assertEqual(updated["review"]["missing"], 0)
        self.assertEqual(len(updated["coverage"][0]["items"]), 2)
        self.assertEqual(updated["coverage"][0]["decision"], "draft")
        self.assertEqual(updated["review"]["checked"], 0)
        # 重新打开后仍可以撤销上次保存的决定。
        self.app = Studio(self.temp.name)
        self.api = self.app.route
        for n in [1, 2, 2]:
            self.change("undo")
            self.assertEqual(self.entry()["review"]["missing"], n)
        self.assertFalse(self.details()["undoAvailable"])
        with self.assertRaises(UserError):
            self.change("undo")

    def test_stale_tabs_cannot_overwrite_and_repeated_click_does_not_duplicate(self):
        self.add(MISSED)
        d = self.details()
        g = d["coverage"][0]
        args = dict(sid=g["sid"], key=g["audit"]["lost"][0]["key"])
        self.change("omit", **args)
        with self.assertRaises(UserError):
            self.api("check-reading", dict(id=d["record"], rev=d["rev"], op="add", **args))
        with self.assertRaises(UserError):
            self.change("add", **args)
        self.assertEqual(self.entry()["review"]["missing"], 1)
        self.assertEqual(len(self.details()["timeline"]), 1)

    def test_confirm_requires_traceable_text_and_review_information(self):
        self.add()
        g = self.details()["coverage"][0]
        opts = dict(
            sid=g["sid"],
            status=g["status"],
            items=[dict(x, selected=True) for x in g["items"]],
            reason="逐字核对",
        )
        with self.assertRaises(UserError):
            self.change("confirm", **opts)
        opts.update(acknowledge=True, reviewer="复核甲", note="已检查原文与适用性")
        forged = copy.deepcopy(opts)
        forged["items"][0]["quote"] = "这句话与已收录原文不相符"
        with self.assertRaises(UserError):
            self.change("confirm", **forged)
        self.assertEqual(self.entry()["review"]["checked"], 0)
        self.change("confirm", **opts)
        self.assertEqual(self.entry()["review"]["checked"], 1)
        self.assertTrue(self.details()["coverage"][0]["items"][0]["approved"])
        self.change("undo")
        self.assertEqual(self.entry()["review"]["checked"], 0)

    def test_unresolved_is_not_confirmation(self):
        self.add(MISSED)
        g = self.details()["coverage"][0]
        with self.assertRaises(UserError):
            self.change(
                "confirm",
                sid=g["sid"],
                status=g["status"],
                items=[dict(x, selected=True) for x in g["items"]],
                reason="待核",
                note="尚有疑似漏项",
                reviewer="甲",
                acknowledge=True,
            )
        self.assertEqual(self.entry()["review"]["checked"], 0)

    def test_missing_evidence_independent_from_confirmed_difference(self):
        self.add()
        policy = self.internal(status="待核实")
        b, results = self.proof(policy, "第一条")
        self.assertEqual(results["total"], 1)
        b.update(status="已覆盖", reason="待确认", phase="待分派")
        with self.assertRaises(UserError):
            self.api("link-proof", b)
        self.assertFalse(self.details()["matches"])
        b.update(status="待补证")
        self.api("link-proof", b)
        review = self.entry()["review"]
        self.assertEqual((review["gaps"], review["proof"], review["reviewed"]), (0, 1, 0))
        self.assertEqual(self.details()["proofs"][b["evidence"]]["eligible"], "待核实")
        self.change("undo")
        self.assertFalse(self.details()["matches"])
        self.assertFalse(self.details()["internal"])

    def test_policy_version_is_new_evidence_not_retroactive(self):
        self.add()
        first = self.internal("待核实")
        b, hit = self.proof(first, "保存")
        self.api("link-proof", dict(b, status="待补证", reason="待确认版本", phase="待分派"))
        before = self.details()
        source = self.app.store.doc(first)
        version = dict(
            id=first,
            version="核对版",
            effective="2015-04-28",
            until="",
            reviewer="示例合规组",
            basis="模拟签发清单",
            confirm=True,
        )
        new = self.api("register-policy", version)
        self.assertNotEqual(new["id"], first)
        self.assertEqual(new["policyGroup"], first)
        self.assertEqual(self.app.store.doc(first), source)
        self.assertEqual(self.app.store.original(first), self.app.store.original(new["id"]))
        self.assertEqual(self.details()["review"], before["review"])
        self.assertEqual(self.details()["matches"], before["matches"])
        self.assertEqual(self.details()["proofs"][b["evidence"]]["eligible"], "待核实")
        updated, newhit = self.proof(new["id"], hit["rows"][0]["loc"])
        self.assertEqual(newhit["rows"][0]["eligible"], "现行")
        self.api(
            "link-proof",
            dict(
                updated,
                status="已覆盖",
                reason="按模拟材料已核实",
                phase="无需整改",
                reviewed=True,
                note="已核实",
                reviewer="复核组",
            ),
        )
        self.assertEqual(self.details()["review"]["proof"], 0)
        self.assertEqual(self.details()["review"]["reviewed"], 1)
        self.change("undo")
        self.assertEqual(self.details()["matches"][0]["status"], "待补证")
        self.assertEqual(self.details()["proofs"][b["evidence"]]["eligible"], "待核实")
        self.assertEqual(self.app.store.doc(new["id"])["verification"]["basis"], "模拟签发清单")

    def test_policy_version_requires_basis_and_valid_dates(self):
        other = self.add()
        first = self.internal("待核实")
        b = dict(
            id=first,
            version="核对版",
            effective="2010-01-01",
            until="",
            reviewer="测试",
            basis="签发记录",
            confirm=True,
        )
        for bad in [
            dict(id=other),
            dict(id="bad"),
            dict(confirm=False),
            dict(effective=""),
            dict(until="2010-01-01"),
            dict(basis=" "),
            dict(reviewer=""),
            dict(version="业务审核版"),
        ]:
            with self.subTest(args=bad), self.assertRaises(UserError):
                self.api("register-policy", dict(b, **bad))
        self.assertEqual(len(self.app.store.docs()), 1)
        old = self.api("register-policy", dict(b, until="2012-04-03"))
        _, past = self.proof(old["id"], "保存")
        self.assertEqual(past["rows"][0]["eligible"], "评估日已失效")
        with self.assertRaises(UserError):
            self.api("register-policy", b)
        future = self.api("register-policy", dict(b, version="未来版", effective="2099-12-31"))
        _, later = self.proof(future["id"], "业务")
        self.assertEqual(later["rows"][0]["eligible"], "尚未生效")

    def test_manual_proof_conflict_and_revision(self):
        self.add()
        policy = self.internal()
        b, results = self.proof(policy, "业务")
        b.update(
            status="部分覆盖",
            reason="未规定保存期限",
            phase="待分派",
            reviewed=True,
            note="已核",
            reviewer="审核员",
            action="补写保存期限",
        )
        self.api("link-proof", b)
        review = self.entry()["review"]
        self.assertEqual((review["gaps"], review["proof"], review["reviewed"]), (1, 0, 1))
        g = self.details()["coverage"][0]
        original = self.details()["record"]
        self.change(
            "draft",
            sid=g["sid"],
            status=g["status"],
            items=[dict(t, task="按事项分类留存业务记录") for t in g["items"]],
            reason="修改措辞",
        )
        self.assertNotEqual(original, self.details()["record"])
        self.assertFalse(self.details()["matches"])
        self.assertTrue(self.app.store.case(original)["matches"][0]["reviewed"])
        self.change("undo")
        self.assertEqual(self.details()["matches"][0]["status"], "部分覆盖")

    def test_proof_paging_and_unsupported_origin(self):
        self.add()
        ref = self.internal(body="\n".join(f"第{i}条 经办岗应当记录业务标识{i}。" for i in range(1, 45)))
        b, h = self.proof(ref, "经办岗")
        n = h["total"]
        self.assertGreater(n, 35)
        self.assertEqual(len(h["rows"]), 35)
        self.assertEqual(len(self.proof(ref, "经办岗", 35)[1]["rows"]), n - 35)
        with self.assertRaises(UserError):
            self.proof(self.doc)
        with self.assertRaises(UserError):
            self.api(
                "link-proof",
                dict(b, status="已覆盖", evidence=ref + "/不存在", phase="待分派", reason="不应保存"),
            )

    def test_clause_chat_has_one_source_and_rejects_unrelated_text(self):
        self.add()
        g = self.details()["coverage"][0]
        b = dict(
            module="external",
            ids=[self.doc],
            question="这条如何落实？",
            clause=dict(sid=g["sid"], quote=g["items"][0]["quote"]),
        )
        q, docs, rows, h = request_scope(self.app.store, b)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["sid"], g["sid"])
        self.assertEqual(q["scope"]["focus"], g["items"][0]["quote"])
        other = self.add(sample(3))
        for extra in [
            dict(deep=True),
            dict(ids=b["ids"] + [other]),
            dict(ids=[]),
            dict(clause=dict(sid=g["sid"], quote="凭空捏造的原文")),
        ]:
            with self.assertRaises(UserError):
                request_scope(self.app.store, {**b, **extra})

    def test_attachments_with_restarted_numbering_never_enter_clause_chat(self):
        self.add(
            "第一条 商业银行应当留存第1类业务办理记录。\n第二条 商业银行应当留存第2类业务办理记录。\n第一条 商业银行应当留存第3类业务办理记录。"
        )
        g = self.details()["coverage"][-1]
        _, _, rows, _ = request_scope(
            self.app.store,
            dict(module="external", ids=[self.doc], question="这条说了什么", clause=dict(sid=g["sid"])),
        )
        self.assertEqual(len(rows), 1)
        self.assertIn("第3类", rows[0]["text"])
        self.assertNotIn("第1类", rows[0]["text"])

    def test_edit_and_subscription_are_persistent_without_changing_source(self):
        self.add()
        before = self.app.store.download(self.doc)
        rule = self.api("watch-external", dict(op="subscribe", topic="记录管理", issuer="演练局"))[0]
        self.assertEqual(rule["hits"], [])
        patch = dict(
            id=self.doc,
            rev=0,
            fields=dict(
                title="业务记录管理办法",
                date="2025-02-02",
                issuer="演练局",
                effective="2025-03-01",
                status="现行",
                version="修订版",
            ),
        )
        row = self.api("update-external", patch)
        self.assertEqual(row["metaRev"], 1)
        self.assertEqual(self.app.store.download(self.doc)[1], before[1])
        self.assertNotEqual(self.details()["snapshot"]["version"], row["version"])
        with self.assertRaises(UserError):
            self.api("update-external", patch)
        with self.assertRaises(UserError):
            self.api("update-external", dict(id=self.doc, rev=1, fields={"until": "2024-01-01"}))
        with self.assertRaises(UserError):
            self.api("watch-external", dict(op="read", id=rule["id"], hits=[]))
        self.assertEqual(
            self.api("watch-external", dict(op="read", id=rule["id"], hits=[self.doc]))[0]["hits"], []
        )
        self.assertEqual(self.api("watch-external", dict(op="delete", id=rule["id"])), [])

    def test_watch_reminds_on_correction_and_old_tab_cannot_ack_again(self):
        self.add()
        rule = self.api("watch-external", dict(op="subscribe", issuer="演练局"))[0]

        def rev():
            o = self.api("overview", {})
            v = self.api("reading-status", {})
            self.assertEqual(v["today"], o["today"])
            self.assertEqual(v["watchRev"], o["watchRev"])
            return v["watchRev"]

        def patch(n, **fields):
            self.api("update-external", dict(id=self.doc, rev=n, fields=fields))

        def ack(r):
            return self.api("watch-external", dict(op="read", id=rule["id"], hits=[self.doc], rev=r))[0][
                "hits"
            ]

        patch(0, issuer="演练局")
        stale = rev()
        self.assertEqual(ack(stale), [])
        patch(1, number="试行〔2026〕2号")
        self.assertEqual(self.api("overview", {})["subscriptions"][0]["hits"], [self.doc])
        with self.assertRaises(UserError):
            ack(stale)
        self.assertEqual(ack(rev()), [])
        latest = rev()
        patch(2, number="试行〔2026〕2号")
        self.assertEqual(rev(), latest)
        self.assertEqual(self.api("overview", {})["subscriptions"][0]["hits"], [])

    def test_versions_do_not_mix_and_diff_is_anchored(self):
        one = self.add()
        two = self.add(sample(3).replace("第2类", "第二类"))
        for ref, version in [(one, "2024"), (two, "2026")]:
            self.api(
                "update-external",
                dict(id=ref, rev=0, fields=dict(series="业务记录规定", version=version)),
            )
        d = self.api("version-compare", dict(before=one, after=two))
        self.assertEqual(d["summary"], {"未变": 1, "修订": 1, "新增": 1})
        self.assertTrue(next(r for r in d["rows"] if r["state"] == "修订")["spans"])
        with self.assertRaises(UserError):
            self.api("external-initiative", dict(ids=[one, two], topic="留存", role="商业银行"))
        self.assertEqual(self.api("version-compare", dict(before=two, after=one))["summary"]["删除"], 1)

    def test_batch_reuse_preserves_scope_preselected_internal_and_report(self):
        a = self.add()
        b = self.add(sample(3))
        for title, ref in [("留存管理办法", a), ("档案管理细则", b)]:
            self.api("update-external", dict(id=ref, rev=0, fields=dict(title=title)))
        policy = self.internal()
        offer = self.api(
            "discover",
            dict(topic="留存", role="商业银行", day=date.today().isoformat(), scope="个人业务"),
        )
        count = len(self.model.requests)
        self.app.provider = None
        c = self.api(
            "external-initiative", dict(ids=[a, b], ticket=offer["ticket"], pendingInternal=[policy])
        )
        self.assertEqual(len(self.model.requests), count)
        self.assertEqual(c["pendingInternal"], [policy])
        self.assertIn("个人业务", c["scope"])
        self.assertEqual(len(c["coverage"]), 5)
        self.assertEqual(c["audit"]["tasks"], 5)
        self.assertEqual(len({t["id"] for g in c["coverage"] for t in g["items"]}), 5)
        self.assertFalse(c["matches"])
        self.assertIn("留存", printable(c, {}).decode("utf8"))
        with ZipFile(io.BytesIO(xlsx(c, {}))) as z:
            self.assertIsNone(z.testzip())
            for path in z.namelist():
                if path.endswith(".xml"):
                    ElementTree.fromstring(z.read(path))
        self.api("update-external", dict(id=b, rev=1, fields={"number": "演练文号"}))
        with self.assertRaises(UserError):
            self.api("external-initiative", dict(ids=[a, b], ticket=offer["ticket"]))
        self.assertTrue(self.api("external-impact", dict(id=a))["areas"])

    def test_related_studies_count_only_requirements_from_that_file(self):
        a = self.add()
        b = self.add(sample(3))
        self.api("update-external", dict(id=b, rev=0, fields=dict(title="留存细则")))
        impact = lambda ref: self.api("external-impact", dict(id=ref))["studies"]
        self.assertEqual(impact(a), [])
        c = self.api("external-initiative", dict(ids=[a, b], topic="留存", role="商业银行"))
        self.assertEqual((impact(a)[0]["tasks"], impact(b)[0]["tasks"]), (2, 3))
        bykey = {d["docKey"]: d["id"] for d in c["reg"]["documents"]}
        members = {p["sid"]: bykey[p["docKey"]] for p in c["reg"]["parts"]}
        with self.app.store.lock:
            self.app.store.state["cases"][c["id"]]["matches"] = [
                {"id": t["id"], "status": "待补证" if members[g["sid"]] == a else "冲突"}
                for g in c["coverage"]
                for t in g["items"]
            ]
        self.assertEqual(
            [(x["compared"], x["proof"], x["gaps"]) for x in (impact(a)[0], impact(b)[0])],
            [(2, 2, 0), (3, 0, 3)],
        )
        self.assertEqual(self.details()["review"]["compared"], 0)
        self.assertEqual(
            public_text("参照D0123456789abcdefabcd/P123相关要求W01-C012.01与E3"),
            "参照内规原文相关要求对应条款与候选依据 3",
        )

    def test_batch_export_is_clickable_and_does_not_leak_tracking_ids(self):
        self.add()
        self.api("update-external", dict(id=self.doc, rev=0, fields=dict(title="专项#50%<演练>")))
        out = batch_export(self.app.store, dict(ids=[self.doc]))
        with ZipFile(io.BytesIO(out)) as z:
            self.assertIsNone(z.testzip())
            index = z.read("00-外规目录.html").decode()
            target = unquote(re.search(r'href="([^"]+)"', index)[1])
            text = z.read(target).decode()
            self.assertIn("&lt;演练&gt;", text)
            self.assertIn("适用对象", text)
            self.assertNotRegex(text, r"导入-[a-f0-9]{8}")
            self.assertNotIn(self.doc, text)
        self.assertNotIn("E2", public_text("E2 显示 D01234567891234567890/P115 没有规定 C005"))
        with self.assertRaises(UserError):
            batch_export(self.app.store, dict(ids=[]))

    def test_effect_and_edition_boundaries(self):
        d = dict(status="现行", effective="2027-01-31", until="2027-02-10")
        self.assertEqual(effective_status(d, "2026-12-31"), ("尚未生效", 31))
        self.assertEqual(effective_status(d, "2027-01-01"), ("即将生效", 30))
        self.assertEqual(effective_status(d, "2027-01-31")[0], "现行有效")
        self.assertEqual(effective_status(d, "2027-02-10")[0], "已失效")
        self.assertEqual(effective_status({**d, "status": "草案"}, "2027-01-01")[0], "草案")
        a = dict(issuer="甲", title="外规-交易管理办法（2025年修正）")
        self.assertEqual(series(a), series(dict(a, title="交易管理办法")))
        self.assertNotEqual(series(a), series(dict(a, issuer="乙")))

    def test_local_pdf_reader_includes_worker_and_cmaps(self):
        bundle = Path(__file__).resolve().parents[1] / "assets" / "pdfjs.zip"
        with ZipFile(bundle) as z:
            self.assertIsNone(z.testzip())
            for entry in ["build/pdf.min.mjs", "build/pdf.worker.min.mjs", "cmaps/Adobe-GB1-UCS2.bcmap"]:
                self.assertIn(entry, z.namelist())


if __name__ == "__main__":
    unittest.main()
