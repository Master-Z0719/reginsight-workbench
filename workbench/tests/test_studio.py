"""只用临时文件夹和人工编写的例句。任何测试都不读实际工作区。"""

import base64
import io
import json
import unittest
import zipfile
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from workbench.assurance import source_check
from workbench.documents import parse
from workbench.inference import parse_extracted, parse_match
from workbench.projects import CATEGORIES, PHASES
from workbench.storage import MODULES
from workbench.studio import Studio
from workbench.util import UserError

RULE = (
    "第一条 贷款人应在受理前核验客户资质。\n"
    "第二条 贷款人应在受理当日向客户提示风险，并留存回执。\n"
    "第三条 贷款人不得向第三人泄露客户信息。"
)
POLICY = "第一条 本行应在受理前核验客户资质。\n第二条 业务岗应向客户提示风险。"
TOPIC = "个人贷款"
TITLE = TOPIC + "审批规则"
ORG = TOPIC + "管理办法"
DAY = "2026-12-23"


def point(c):
    return dict(id=c["id"], rev=c["rev"])


def upload(title, text, **kwargs):
    b = dict(text=text, title=title, status="现行", version="V1")
    b.update(kwargs)
    b["digest"] = parse(b)[0]["digest"]
    return b


def decision(c, idx=0):
    g = c["coverage"][idx]
    return dict(
        point(c),
        sid=g["sid"],
        status="适用",
        reason="已核对虚构业务和条款",
        items=[dict(t, selected=True) for t in g["items"]],
        decision="confirmed",
        reviewer="测试者",
        note="核对例句",
        acknowledge=True,
    )


class Base(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"workspace"
        self.s = Studio(self.path)
        self.api = self.s.route

    def add(self, k, title, text, **props):
        project = props.pop("project", "")
        return self.api(
            "intake", dict(module=k, confirm=True, project=project, files=[upload(title, text, **props)])
        )[0]

    def offer(self):
        return self.api("discover", dict(topic=TOPIC, day=DAY, role="贷款人"))

    def files(self):
        return (
            self.add("external", TITLE, RULE, topic=TOPIC),
            self.add("internal", ORG, POLICY, topic=TOPIC),
        )

    def start_study(self):
        a, b = self.files()
        c = self.api(
            "extract",
            dict(
                ticket=self.offer()["ticket"],
                documents=[a["id"]],
                mode="local",
                pendingInternal=[b["id"]],
            ),
        )
        return c, b

    def compare(self, c, b, **options):
        params = dict(point(c), ids=[b["id"]], mode="local", selection="trial")
        params.update(options)
        return self.api("compare", params)

    def study(self):
        return self.compare(*self.start_study())

    def project(self, c):
        return self.api("project", dict(id=c["initiative"]))

    def publish(self, c, k):
        p = self.project(c)
        d = self.api("publish", dict(project=p["id"], rev=p["rev"], format=k, study=c["id"]))
        return d, self.s.store.download(d["id"])[1]

    def ask(self, module, q, **options):
        return self.api("ask", dict(module=module, question=q, mode="local", **options))


class Intake(Base):
    def test_empty_all_six(self):
        self.assertEqual(set(MODULES), {"external", "internal", "penalty", "gaps", "tasks", "outputs"})
        boot = self.s.overview()
        self.assertFalse(any(boot[k] for k in ("projects", "files", "studies", "questions")))
        self.assertFalse(boot["model"]["configured"])
        self.assertEqual(self.api("catalog", {})["total"], 0)
        for k in MODULES:
            a = self.ask(k, "给我列出本次结果")
            self.assertEqual(a["scope"]["count"], 0)
            self.assertEqual(a["citations"], [])

    def test_all_six_admit_and_scope(self):
        for i, k in enumerate(MODULES):
            d = self.add(k, "资料" + str(i), "练习文件，序号 " + str(i) + "，审核人员应核对签名。")
            a = self.ask(k, "审核人员做什么")
            self.assertEqual(a["scope"]["files"], 1)
            self.assertEqual(a["citations"][0]["ref"], d["id"])
        self.assertEqual(len(self.ask("home", "请出示审核依据")["scope"]["modules"]), 6)
        self.assertEqual(len(self.s.store.docs()), 1)
        self.assertEqual(len(self.api("catalog", {})["items"]), 1)

    def test_encrypted_storage_roundtrip(self):
        d = self.add("internal", ORG, POLICY)
        self.assertTrue(self.s.store.path.exists())
        for path in self.path.iterdir():
            if path.is_file():
                self.assertNotIn("业务岗".encode(), path.read_bytes())
        other = Studio(self.path)
        self.assertEqual(other.store.download(d["id"])[1].decode(), POLICY)
        self.assertNotIn("digest", other.route("material", {"id": d["id"]}))
        self.assertFalse(other.config()["configured"])

    def test_preview_and_batch_rollback(self):
        a = upload(ORG, POLICY)
        self.assertFalse(self.s.store.files())
        for files, confirm in [
            ([a], False),
            ([a, a], True),
            ([dict(a, text=RULE)], True),
            ([a] * 13, True),
        ]:
            with self.assertRaises(UserError):
                self.api("intake", dict(module="internal", confirm=confirm, files=files))
            self.assertFalse(self.s.store.files())
            self.assertFalse(list(self.path.glob("*.source")))
        docs = self.api(
            "intake", dict(module="internal", confirm=True, files=[a, dict(a, version="V2")])
        )
        self.assertEqual(len(docs), 2)
        self.assertEqual(len(list(self.path.glob("*.source"))), 2)

    def test_uploaded_bytes_and_invalid_format(self):
        p = upload(ORG, POLICY, filename="公司审批.md", file=base64.b64encode(POLICY.encode()).decode())
        d = self.api("intake", dict(module="internal", files=[p], confirm=True))[0]
        self.assertEqual(self.s.store.download(d["id"]), ("公司审批.md", POLICY.encode()))
        for name in ("错误.xlsx", "文件.exe", "错误.docx"):
            with self.assertRaises(UserError):
                parse(dict(p, filename=name))

    def test_internal_reference_and_versions(self):
        a = self.add("external", TITLE, RULE, number="练习〔2026〕1号")
        b = self.add("internal", ORG, "第一条 根据《" + TITLE + "》制定本办法。\n" + POLICY)
        self.assertEqual(self.api("material", dict(id=b["id"]))["links"][0]["id"], a["id"])
        first = self.api("catalog", dict(q="审批"))["items"][0]
        with self.assertRaises(UserError):
            self.api("reg", dict(first, identity="changed"))
        self.assertEqual(self.api("reg", first)["body"], RULE)

    def test_penalty_period(self):
        words = "违法违规事实　未按规定留存客户回执。\n处罚依据　依据《练习办法》第三条。\n处罚结果　责令改正并警告。"
        d = self.add("penalty", "虚构案例一", words, date="2025-12-01")
        self.add("penalty", "虚构案例二", words, date="2021-12-01")
        self.add("penalty", "无日期", words)
        facts = self.api("material", dict(id=d["id"]))["facts"]
        self.assertTrue(all(facts[k] for k in ["causes", "basis", "outcomes"]))
        self.assertEqual(facts["referenced"], ["练习办法"])
        stats = self.api("penalties", dict(after="2024-01-01", before=DAY))
        self.assertEqual((stats["years"], stats["unknown"]), ({"2025": 1}, 1))
        self.add("penalty", "当期练习", words, date=date.today().isoformat())
        ans = self.ask("penalty", "近三年处罚趋势")
        self.assertEqual(ans["scope"]["penalty"]["unknown"], 1)
        self.assertNotIn("无日期", [r["title"].split(" · ")[0] for r in ans["citations"]])

    def test_sources_by_version(self):
        a = self.add(
            "external",
            TITLE,
            "第一条 根据《某办法》练习〔2019〕1号制定。\n第二条 贷款人应检查资料。",
            date="2026-04-01",
            number="练习〔2026〕2号",
        )
        d = self.s.wiki.read(a["id"], a["version"])
        source_check(d, DAY)
        with self.assertRaises(UserError):
            source_check(dict(d, year="2006"), DAY)

    def test_unrelated_inputs_excluded(self):
        c, b = self.start_study()
        self.add("internal", "食堂用餐办法", "第一条 食堂应定期清洁厨房。")
        rows = self.api("screen", point(c))["rows"]
        self.assertEqual([x["id"] for x in rows if x["relevant"]], [b["id"]])
        self.assertEqual(c["pendingInternal"], [b["id"]])
        self.assertEqual(c["internal"], [])
        with self.assertRaises(UserError):
            self.api("compare", dict(point(c), mode="local", ids=[c["reg"]["documents"][0]["id"]]))


class Analysis(Base):
    def test_five_dimensions_and_coverage(self):
        c, b = self.start_study()
        self.assertEqual((c["audit"]["registered"], c["audit"]["tasks"]), (3, 4))
        self.assertEqual(c["audit"]["unprocessed"], 0)
        self.assertEqual([len(g["items"]) for g in c["coverage"]], [1, 2, 1])
        for g in c["coverage"]:
            p = next(p for p in c["reg"]["parts"] if p["sid"] == g["sid"])
            for t in g["items"]:
                self.assertIn(t["quote"], p["text"])
                r = t["reading"]
                self.assertTrue(
                    all(
                        r[k]
                        for k in ("intent", "requirement", "audience", "operation", "inspection", "risk")
                    )
                )
        self.assertEqual(c["audit"]["approved"], 0)

    def test_multiple_external_and_internal(self):
        a, b = self.files()
        z = self.add("external", "个人贷款档案管理", "第一条 贷款人应妥善保管贷款档案。")
        w = self.add("internal", "贷后档案办法", "第一条 经办人应当保管贷款档案。")
        offer = self.offer()
        self.assertEqual(offer["found"], 2)
        c = self.api("extract", dict(ticket=offer["ticket"], documents=[z["id"], a["id"]], mode="local"))
        ids = [d["sid"] for d in c["reg"]["parts"]]
        self.assertEqual(len(set(ids)), 4)
        r = self.compare(c, b, ids=[b["id"], w["id"]])
        self.assertEqual(len(r["reg"]["documents"]), 2)
        self.assertEqual(len(r["internal"]), 2)
        self.assertEqual(len(r["matches"]), r["audit"]["tasks"])

    def test_distinct_prohibition_and_omission(self):
        c = self.study()
        outcomes = {
            d["task"]: m
            for group in c["coverage"]
            for d in group["items"]
            for m in c["matches"]
            if d["id"] == m["id"]
        }
        self.assertIn("当日", next(m["reason"] for title, m in outcomes.items() if "提示风险" in title))
        self.assertEqual(
            next(m["status"] for title, m in outcomes.items() if "留存回执" in title), "待补证"
        )
        self.assertTrue(any("不得" in title for title in outcomes))
        self.assertNotIn("已覆盖", [m["status"] for m in c["matches"]])
        with self.assertRaises(UserError):
            self.api("scope", decision(c))
        with self.assertRaises(UserError):
            self.api("delete", dict(type="file", id=c["internal"][0]["id"], confirm=True))

    def test_wrong_evidence_rejected_and_approved_only(self):
        c, b = self.start_study()
        with self.assertRaises(UserError):
            self.compare(c, b, selection="confirmed")
        bad = decision(c)
        bad["items"][0]["quote"] = "申请人需冻结账户。"
        with self.assertRaises(UserError):
            self.api("scope", bad)
        v = self.api("scope", decision(c))
        self.assertEqual(v["audit"]["approved"], 1)
        self.assertEqual(len(v["coverage"][0]["changes"]), 1)
        with self.assertRaises(UserError):
            self.api("scope", decision(c))
        d = self.compare(v, b, selection="confirmed")
        self.assertEqual(len(d["matches"]), 1)
        self.assertEqual(d["matches"][0]["id"], c["coverage"][0]["items"][0]["id"])

    def test_omitted_action_detected(self):
        c, b = self.start_study()
        edit = decision(c, 1)
        edit.update(items=edit["items"][:1], decision="draft")
        v = self.api("scope", edit)
        self.assertGreater(v["audit"]["missing"], 0)
        self.assertEqual(v["audit"]["approved"], 0)

    def test_wrong_ai_direction_or_evidence(self):
        p = dict(sid="C001", text="贷款人不得泄露客户信息。")
        row = dict(scope="适用", reason="范围符合")
        with self.assertRaises(UserError):
            parse_extracted(
                p,
                dict(
                    row, items=[dict(subject="贷款人", task="贷款人可以泄露客户信息。", quote=p["text"])]
                ),
            )
        with self.assertRaises(UserError):
            parse_match(
                {"scopeStatus": "适用"},
                dict(status="已覆盖", eid="E1", quote="应当监督保管"),
                ["k"],
                {"k": dict(text="应当监督保管", eligible="草案")},
            )

    def test_fork_and_history(self):
        c, b = self.start_study()
        original = self.compare(c, b)
        fork = self.compare(original, b)
        self.assertNotEqual(fork["id"], original["id"])
        self.assertEqual(fork["initiative"], original["initiative"])
        self.assertEqual(self.project(fork)["current"], fork["id"])
        self.assertEqual(self.s.store.case(original["id"]), original)
        clone = self.api("clone", point(fork))
        self.assertFalse(clone["matches"])
        self.assertEqual(len(self.s.overview()["studies"]), 3)


class Workflow(Base):
    def test_projects_are_live_not_analysis_log(self):
        d = self.study()
        p = self.project(d)
        self.assertEqual([x["name"] for x in p["phases"]], PHASES)
        self.assertEqual(set(x["skill"] for x in p["work"]), set(CATEGORIES))
        self.assertEqual(p["metrics"], dict(total=6, average=0, high=0, remaining=6))
        self.assertEqual(p["internal"], [ORG])
        self.assertEqual(p["external"], [TITLE])
        self.assertTrue(p["hasMatches"])
        t = p["work"][0]
        params = dict(
            **point(p),
            task=t["id"],
            skill=t["skill"],
            title=t["title"],
            phase=t["phase"],
            status="待协同",
            priority="高",
            owner="小组甲",
            partners="业务复核岗",
            progress=42,
            next="核对回执",
            due=DAY,
        )
        updated = self.api("work-item", params)
        self.assertEqual(updated["metrics"], dict(total=6, average=7, high=1, remaining=6))
        with self.assertRaises(UserError):
            self.api("work-item", params)
        self.assertEqual(len(self.api("task-log", dict(id=p["id"], task=t["id"]))), 1)
        ans = self.ask("tasks", "哪些工作需要协作？", project=p["id"])
        self.assertIn("业务复核岗", ans["answer"])
        self.assertNotIn("TASK-002", ans["answer"])
        self.assertIn(
            "TASK-006", self.ask("tasks", "TASK-006 下一步是什么？", project=p["id"])["answer"]
        )
        with self.assertRaises(UserError):
            self.api("work-item", dict(params, rev=updated["rev"], status="已完成"))
        u = self.api("work-item", dict(params, rev=updated["rev"], status="已完成", note="已核对例句"))
        self.assertEqual(
            (u["work"][0]["progress"], u["phases"][0]["done"], u["phases"][0]["total"]), (100, 1, 2)
        )
        self.assertIn("已完成", self.ask("tasks", "TASK-001 是否结束", project=p["id"])["answer"])

    def test_manual_custom_projects(self):
        p = self.api("new-project", dict(title="任意业务测试", business="企业现金管理", standard=False))
        self.assertFalse(p["work"])
        for i in range(3):
            p = self.api(
                "work-item",
                dict(point(p), skill=CATEGORIES[3], phase=PHASES[2], title="测试动作" + str(i)),
            )
        self.assertEqual(p["phases"][2]["total"], 3)
        self.assertEqual(len(p["work"]), 3)
        self.assertEqual(p["phases"][0]["status"], "未安排")
        with self.assertRaises(UserError):
            self.api(
                "work-item",
                dict(point(p), title="错误进度", phase=PHASES[0], skill=CATEGORIES[0], progress=120),
            )
        d = self.add("tasks", "分工计划", "第一步，检查审批凭证。", project=p["id"])
        self.assertIn(d["id"], self.api("project", point(p))["linked"])

    def test_project_scope_and_history(self):
        c = self.study()
        p = self.project(c)
        b = self.add("internal", "无关资料", "本文件与其他项目无关。")
        fid = c["internal"][0]["id"]
        v = self.ask("tasks", "找出风险", project=p["id"], ids=[fid])
        self.assertEqual(v["scope"]["files"], 1)
        with self.assertRaises(UserError):
            self.ask("tasks", "查另一份", project=p["id"], ids=[b["id"]])
        with self.assertRaises(UserError):
            self.ask("tasks", "继续", project=p["id"], ids=[], parent=v["id"])
        with self.assertRaises(UserError):
            self.ask("internal", "找风险", ids=[p["id"]])
        self.assertEqual(
            self.ask("tasks", "继续", project=p["id"], ids=[fid], parent=v["id"])["parent"], v["id"]
        )
        self.assertEqual(Studio(self.path).route("answer", {"id": v["id"]}), v)

    def test_risk_links_point_to_same_study(self):
        c = self.study()
        p = self.project(c)
        self.assertFalse(p["activeRisks"])
        rid = p["issues"][1]["id"]
        with self.assertRaises(UserError):
            self.api("risks", dict(point(p), study=c["id"], selected=["unknown"]))
        v = self.api("risks", dict(point(p), study=c["id"], selected=[rid]))
        self.assertEqual(v["activeRisks"][0]["code"], "GAP-002")
        self.assertEqual(v["activeRisks"][0]["rid"], rid)
        fresh = self.api("clone", point(c))
        self.assertEqual(self.project(fresh)["activeRisks"], [])
        with self.assertRaises(UserError):
            self.api("delete", dict(point(c), type="case", confirm=True))

    def test_home_action_and_gap_answers(self):
        a, b = self.files()
        one = self.ask("home", "对照内外规，给出修改建议", ids=[a["id"]])
        self.assertEqual(one["action"], "analyse")
        self.assertIn("内部制度中心", one["answer"])
        together = self.ask("home", "对照内外规，给出修改建议", ids=[a["id"], b["id"]])
        self.assertEqual({v["ref"] for v in together["citations"]}, {a["id"], b["id"]})
        c = self.api("extract", dict(ticket=self.offer()["ticket"], documents=[a["id"]], mode="local"))
        d = self.compare(c, b)
        answer = self.ask("gaps", "需要补什么资料", ids=[d["id"]])
        self.assertTrue(any("待补证" in x["quote"] for x in answer["citations"]))

    def test_snapshot_report_versions(self):
        c = self.study()
        p = self.project(c)
        before, raw = self.publish(c, "html")
        after, other = self.publish(c, "html")
        self.assertEqual((before["version"], after["version"]), ("V1", "V2"))
        self.assertNotEqual(before["id"], after["id"])
        self.assertEqual(self.s.store.download(before["id"])[1], raw)
        self.assertIn("贷款", other.decode("utf-8"))
        self.assertEqual(self.project(c)["artifacts"], 2)
        with self.assertRaises(UserError):
            self.api("publish", dict(project=p["id"], rev=p["rev"], format="html"))
        with self.assertRaises(UserError):
            self.api("delete", dict(point(c), type="case", confirm=True))

    def test_all_exports_and_reopen(self):
        c = self.study()
        for k in ("html", "json", "xlsx", "brief", "responsibility", "actions", "revision"):
            d, raw = self.publish(c, k)
            self.assertEqual(d["project"], c["initiative"])
            self.assertEqual(d["study"], c["id"])
            self.assertEqual(d["module"], "outputs")
            if k == "json":
                self.assertEqual(json.loads(raw)["analysis"]["id"], c["id"])
            elif k == "xlsx":
                z = zipfile.ZipFile(io.BytesIO(raw))
                self.assertIsNone(z.testzip())
                sheets = [
                    t.get("name")
                    for t in ET.fromstring(z.read("xl/workbook.xml")).iter()
                    if t.tag.endswith("}sheet")
                ]
                self.assertEqual(
                    sheets,
                    [
                        "对标结果",
                        "整改跟踪",
                        "外规覆盖",
                        "分析信息",
                        "五维解读",
                        "检查明细",
                        "选规范围",
                        "修改建议",
                        "待补清单",
                    ],
                )
                for i in range(1, 10):
                    root = ET.fromstring(z.read("xl/worksheets/sheet" + str(i) + ".xml"))
                    formulas = [v.text for v in root.iter() if v.tag.endswith("}f")]
                    if i == 4:
                        self.assertEqual(len(formulas), 7)
                        for f in formulas:
                            self.assertRegex(f, r"""^COUNTIFS\('对标结果'![BC]6:[BC]9,"[一-龥]+"\)$""")
                    else:
                        self.assertFalse(formulas)
            else:
                self.assertIn("贷款", raw.decode("utf8"))
        a = self.ask("tasks", "今天优先做什么？", project=c["initiative"])
        d = self.api("publish", {"answer": a["id"], "format": "response"})
        newer = Studio(self.path)
        self.assertEqual(newer.route("project", dict(id=c["initiative"]))["artifacts"], 8)
        self.assertEqual(d["response"], a["id"])
        self.assertIn("TASK-001", newer.store.download(d["id"])[1].decode("utf8"))

    def test_labels_are_text(self):
        p = self.api("new-project", dict(business="客户服务", title="例句 <mark>文本</mark>"))
        d = self.api("publish", dict(project=p["id"], rev=p["rev"], format="brief"))
        body = self.s.store.download(d["id"])[1].decode()
        self.assertNotIn("<mark>文本</mark>", body)
        self.assertIn("&lt;mark&gt;", body)


class Scenarios(Base):
    def test_custody_example_and_other_business(self):
        a = self.add(
            "external",
            "资产托管业务操作要求（虚构练习）",
            "第一条 托管银行应将自有资产与受托资产分开管理。\n第二条 托管银行应在每个工作日核对托管账户余额，并保存对账记录。\n第三条 托管银行发现账实不符时，应当立即向业务负责人报告。",
        )
        b = self.add(
            "internal",
            "乙行托管业务管理办法（虚构练习）",
            "第一条 本行应将自有资产与受托资产分开管理。\n第二条 托管岗应核对托管账户余额。",
        )
        self.files()
        self.add("internal", "园区环境管理办法", "第一条 后勤人员应定期清扫园区。")
        f = self.api("discover", dict(topic="托管业务", day=DAY, role="托管银行"))
        self.assertEqual([r["id"] for r in f["rows"] if r["suggested"]], [a["id"]])
        c = self.api("extract", dict(ticket=f["ticket"], documents=[a["id"]], mode="local"))
        self.assertEqual(c["audit"]["tasks"], 4)
        self.assertEqual(c["coverage"][2]["items"][0]["deadline"], "立即")
        self.assertEqual(
            [v["id"] for v in self.api("screen", point(c))["rows"] if v["relevant"]], [b["id"]]
        )
        d = self.compare(c, b, selection="focus")
        self.assertEqual([m["status"] for m in d["matches"]], ["待复核", "部分覆盖", "待补证", "待补证"])
        self.assertIn("每个工作日", d["matches"][1]["reason"])

    def test_unlisted_business_type_and_articles(self):
        a = self.add(
            "external",
            "电子凭证交接要求",
            "第一章 总则\n第一条 交接岗应当核对电子凭证。\n第二条 交接岗应记录以下信息：\n（一）交接时间；\n（二）电子凭证的编号。\n第三条 交接岗应遵守本办法第一条。",
        )
        f = self.api("discover", dict(topic="电子凭证交接", role="交接岗", day=DAY))
        self.assertEqual(f["found"], 1)
        c = self.api("extract", dict(ticket=f["ticket"], documents=[a["id"]], mode="local"))
        parts = c["reg"]["parts"]
        self.assertIn("电子凭证的编号", parts[2]["text"])
        self.assertIn(parts[1]["sid"], parts[3]["refs"])
        self.assertEqual(c["audit"]["unprocessed"], 0)

    def test_replace_source_readonly(self):
        # 另一个临时工作区模拟上游。它只收到目录查询、文档编号及版本。
        a = self.add("external", TITLE, RULE, topic=TOPIC)
        parent = self.s.wiki

        class ReadOnly:
            local = False
            label = "离线接口替身"
            base = "/#external"
            queries = []

            def catalog(self, q="", page=1, year=""):
                self.queries.append(q)
                return parent.catalog(q, page, year)

            def read(self, document_id, version_id, identity=None):
                return dict(parent.read(document_id, version_id, identity), local=False)

        with TemporaryDirectory() as tmp:
            service = Studio(tmp, source=ReadOnly())
            api = service.route
            f = api(
                "discover", dict(topic=TOPIC, day=DAY, role="贷款人", scope="不得传给目录的机构信息")
            )
            self.assertEqual(f["found"], 1)
            self.assertNotIn("机构信息", "".join(ReadOnly.queries))
            c = api("extract", dict(ticket=f["ticket"], mode="local", documents=[a["id"]]))
            self.assertTrue(c["externalSnapshot"])
            self.assertFalse(service.store.files("external"))
            b = api("intake", dict(confirm=True, module="internal", files=[upload(ORG, POLICY)]))[0]
            d = api("compare", dict(point(c), mode="local", ids=[b["id"]]))
            restored = Studio(tmp).route("case", point(d))
            self.assertEqual(restored["reg"]["documents"][0]["body"], RULE)
            self.assertEqual(len(restored["matches"]), 4)
            self.assertEqual(len(self.s.store.files()), 1)
            self.assertFalse(self.s.store.history())

    def test_original_change_between_catalog_and_read(self):
        a, b = self.files()
        f = self.offer()
        with self.s.store.mutate() as st:
            st["files"][a["id"]]["text"] += "\n正文修订"
        with self.assertRaises(UserError):
            self.api("extract", dict(ticket=f["ticket"], documents=[a["id"]], mode="local"))
        self.assertFalse(self.s.store.history())

    def test_word_text_and_number_warning(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr(
                "word/document.xml",
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:pPr><w:numPr/></w:pPr><w:r><w:t>第一条 本行应核实审批材料。</w:t></w:r></w:p></w:body></w:document>',
            )
        p, _ = parse(dict(filename="练习.docx", file=base64.b64encode(buf.getvalue()).decode()))
        self.assertIn("核实审批材料", p["text"])
        self.assertIn("编号", "".join(p["warnings"]))

    def test_failed_embedded_docs_do_not_become_covered(self):
        a = self.add("external", TITLE, RULE)
        docs = [
            self.add("internal", ORG + str(n), POLICY, **kw)
            for n, kw in enumerate(
                [
                    dict(status="草案"),
                    dict(status="已失效"),
                    dict(effective="2027-12-31"),
                    dict(until="2020-11-30"),
                ]
            )
        ]
        c = self.api("extract", dict(ticket=self.offer()["ticket"], documents=[a["id"]], mode="local"))
        d = self.compare(c, docs[0], ids=[v["id"] for v in docs])
        for m in d["matches"]:
            self.assertNotIn(m["status"], ["已覆盖", "部分覆盖", "冲突"])


class HumanReview(Base):
    def test_review_requires_live_evidence_and_keeps_prior_version(self):
        c = self.study()
        m = next(x for x in c["matches"] if x["status"] == "部分覆盖")
        params = dict(
            point(c),
            rid=m["id"],
            evidence=m["evidence"],
            reason="材料中没有同日办理的时限。",
            action="核对操作细则后补充时限。",
            note="复查第一版例句",
            reviewer="练习复核岗",
            status="部分覆盖",
            phase="整改中",
            owner="项目组",
            due=DAY,
            reviewed=True,
        )
        for override in (
            dict(evidence=""),
            dict(owner=""),
            dict(reviewer=""),
            dict(note=""),
            dict(due=""),
        ):
            with self.assertRaises(UserError):
                self.api("review", dict(params, **override))
        d = self.api("review", params)
        reviewed = next(x for x in d["matches"] if x["id"] == m["id"])
        self.assertEqual((reviewed["phase"], reviewed["reviewer"]), ("整改中", "练习复核岗"))
        self.assertEqual(reviewed["original"]["reason"], m["reason"])
        self.assertEqual(self.s.store.history()[0]["reviewed"], 1)
        self.assertEqual(self.project(d)["metrics"]["average"], 0)

    def test_unresolved_cannot_close(self):
        c = self.study()
        issue = next(x for x in c["matches"] if x["status"] == "待补证")
        with self.assertRaises(UserError):
            self.api(
                "review",
                dict(
                    point(c),
                    rid=issue["id"],
                    status="待补证",
                    phase="已关闭",
                    reviewer="测试",
                    reviewed=True,
                    reason="没有依据",
                    action="请补制度",
                    note="无附件",
                    owner="小组",
                    due=DAY,
                ),
            )

    def test_only_text_from_same_worksheet_is_used(self):
        c = self.study()
        p = self.project(c)
        other = self.api("new-project", dict(business="业务乙", title="其他项目"))
        with self.assertRaises(UserError):
            self.api(
                "publish", dict(project=other["id"], rev=other["rev"], study=c["id"], format="html")
            )
        with self.assertRaises(UserError):
            self.ask("tasks", "询问内容", project=other["id"], ids=[c["id"]])
        with self.assertRaises(UserError):
            self.ask("tasks", "询问内容", project=other["id"], ids=[p["id"]])
        self.assertEqual(self.project(c)["artifacts"], 0)

    def test_false_deadline_cannot_be_approved(self):
        c, _ = self.start_study()
        bad = decision(c, 0)
        bad["items"][0].update(deadline="九百天内")
        with self.assertRaises(UserError):
            self.api("scope", bad)
        self.assertEqual(self.s.store.case(c["id"])["audit"]["approved"], 0)
