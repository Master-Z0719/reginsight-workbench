"""用临时样本验证可选的本机文档库。测试不需要桌面资料，也不访问模型服务。"""

from __future__ import annotations

import io
import json
import re
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile

from workbench import pack
from workbench.registry import batch_export
from workbench.source import reg_record
from workbench.studio import Studio
from workbench.tests.test_reading import ExampleAI
from workbench.util import UserError, compact


def example(version="LOCAL-20261024-V1", years="五年"):
    title = "示例银行业务记录管理办法"
    text = "商业银行应当保存业务办理记录" + years + "。"
    return {
        "资料标识": "REG-FICTION-9",
        "标题": title,
        "资料详情": {"文号": "虚构〔2026〕9号", "发布年份": 2026, "发文机关": "演练局"},
        "汇编原件与正文": "第一章 业务记录\n第一条　" + text,
        "本地补充": {
            "版本标识": version,
            "正文落款日期": "2026-01-13",
            "效力状态": "效力待核",
            "条款数": 1,
            "来源依据": "https://example.org/never-fetch",
            "生效日期": "2026-12-01",
        },
        "条款位置": [
            {
                "条款标识": "C001",
                "条号路径": "第一条",
                "正文": text,
                "顺序": 1,
                "原文定位": "第12页",
                "关联": [],
            }
        ],
        "本地索引": {
            "topic": "记录",
            "subject": "记录留存",
            "blocks": [
                {"kind": "chapter", "text": "第一章 业务记录", "locator": "第12页"},
                {
                    "kind": "clause",
                    "clause_id": "C001",
                    "locator": "第12页",
                    "chapter": "第一章 业务记录",
                },
            ],
            "files": [
                {
                    "title": "示例档案清单",
                    "paragraphs": [[3, "业务资料需要分档保存。"], [7, "请保存申请人签字记录。"]],
                }
            ],
        },
    }


class PackTest(unittest.TestCase):
    def setUp(self):
        f = tempfile.TemporaryDirectory()
        self.addCleanup(f.cleanup)
        self.path = Path(f.name) / "示例.json"
        self.s = Studio(Path(f.name) / "私有区", pack_path=self.path)
        self.addCleanup(self.idle)
        self.model = ExampleAI()
        self.s.provider = self.model
        self.api = self.s.route
        self.save(example())

    def save(self, *rows):
        self.path.write_text(json.dumps({"文档列表": list(rows)}, ensure_ascii=False), encoding="utf8")

    def idle(self):
        end = time.monotonic() + 8
        while self.s.busy() and time.monotonic() < end:
            time.sleep(0.01)
        self.assertFalse(self.s.busy())

    def select(self):
        return [r["key"] for r in self.api("pack-catalog", {})["items"]]

    def run_batch(self, keys):
        out = self.api("interpret", dict(pack=keys, consent=True, generation=self.model.eid))
        self.idle()
        return out

    def test_catalog_is_read_only_and_no_network_or_model_needed(self):
        self.s.provider = None
        prev = self.path.read_bytes()
        rows = self.api("pack-catalog", {})["items"]
        self.assertEqual(rows[0]["url"], "")
        self.assertNotIn("text", rows[0])
        self.assertEqual(rows[0]["attachments"], 1)
        self.assertEqual(rows[0]["year"], "2026")
        self.assertEqual(rows[0]["date"], "")
        with self.assertRaises(UserError):
            self.run_batch(self.select())
        self.assertEqual(self.path.read_bytes(), prev)
        self.assertEqual(self.s.overview()["files"], [])
        self.assertFalse(self.model.requests)

    def test_only_explicit_selection_is_read_and_source_is_preserved(self):
        new = example("LOCAL-20261224-V2", "七年")
        self.save(example(), new)
        keys = self.select()
        out = self.run_batch(keys[1:])
        self.assertEqual(len(out["queued"]), 1)
        doc = self.s.store.file(out["ids"][0])
        self.assertEqual(doc["date"], "")
        self.assertEqual(doc["title"], new["标题"])
        self.assertEqual(doc["packInfo"]["signed"], "2026-01-13")
        self.assertEqual(doc["status"], "待核实")
        reg = reg_record(doc)
        self.assertEqual(reg["year"], "2026")
        self.assertEqual(reg["count"], 1)
        self.assertEqual(reg["body"], new["汇编原件与正文"])
        self.assertEqual(reg["parts"][1]["loc"], "第12页")
        self.assertEqual(reg["parts"][-1]["path"], "附件 1 · 第7段")
        self.assertEqual(compact(doc["text"]), compact("".join(p["text"] for p in reg["parts"])))
        self.assertEqual(doc["reading"]["state"], "done")
        calls = len(self.model.requests)
        self.assertEqual(self.run_batch(keys[1:])["queued"], [])
        self.assertEqual(len(self.model.requests), calls)
        self.assertEqual(len(self.s.overview()["files"]), 1)
        other = self.run_batch(keys[:1])["ids"][0]
        diff = self.api("version-compare", dict(before=other, after=doc["id"]))
        self.assertEqual(diff["summary"]["修订"], 1)

    def test_alerts_only_when_enabled_and_stale_read_cannot_hide_new_versions(self):
        rule = self.api("watch-external", dict(op="subscribe", topic="记录"))[0]
        self.assertEqual(rule["alerts"], [])
        rule = self.api(
            "watch-external", dict(op="subscribe", issuer="演练局", topic="记录", includePack=True)
        )[1]
        keys = self.select()
        self.assertEqual([d["key"] for d in rule["alerts"]], keys)
        old = self.s.overview()
        ack = dict(op="read", id=rule["id"], rev=old["watchRev"], hits=[], alertKeys=keys)
        self.save(example(), example("次版", "三年"))
        self.assertNotEqual(self.api("reading-status", {})["packStamp"], old["packStamp"])
        with self.assertRaises(UserError):
            self.api("watch-external", ack)
        ack["alertKeys"] = self.select()
        self.assertEqual(self.api("watch-external", ack)[1]["alerts"], [])
        self.assertFalse(self.model.requests)
        self.assertFalse(self.s.overview()["files"])
        self.save(example(), example("次版", "三年"), example("第三版", "四年"))
        self.assertEqual(len(self.s.overview()["subscriptions"][1]["alerts"]), 1)

    def test_partial_or_changed_package_cannot_import_any_documents(self):
        old = self.select()
        self.save(example(years="一年"))
        with self.assertRaises(UserError):
            self.run_batch(old)
        bad = example("次版", "七年")
        bad["汇编原件与正文"] += "\n第二条 这段没有登记。"
        self.save(example(), bad)
        with self.assertRaises(UserError):
            self.run_batch(self.select())
        self.save(example(), example())
        with self.assertRaises(UserError):
            self.select()
        self.assertEqual(self.s.overview()["files"], [])
        self.assertFalse(self.model.requests)

    def test_new_content_must_have_new_version(self):
        out = self.run_batch(self.select())
        before = len(self.model.requests)
        self.save(example(years="七年"))
        with self.assertRaises(UserError):
            self.run_batch(self.select())
        self.assertEqual(len(self.model.requests), before)
        self.assertEqual(len(self.s.overview()["files"]), 1)
        self.assertIn("五年", self.s.store.file(out["ids"][0])["text"])

    def test_disconnected_source_leaves_previous_reading_available(self):
        self.api("watch-external", dict(op="subscribe", topic="记录", includePack=True))
        out = self.run_batch(self.select())
        old = self.s.overview()["subscriptions"][0]
        self.assertEqual(old["hits"], out["ids"])
        self.assertFalse(old["alerts"])
        self.path.write_text("非正常文档包", encoding="utf8")
        self.assertTrue(self.s.overview()["packIssue"])
        self.assertTrue(self.api("reading-detail", dict(id=out["ids"][0]))["record"])
        self.assertEqual(self.api("watch-external", dict(op="delete", id=old["id"])), [])

    def test_archive_has_working_links_and_never_reports_zero_unassessed_differences(self):
        out = self.run_batch(self.select())
        data = batch_export(self.s.store, out)
        with ZipFile(io.BytesIO(data)) as z:
            for name in z.namelist():
                s = z.read(name).decode("utf8")
                self.assertIn("尚未对照内规", s)
                self.assertNotIn("差异 0 项", s)
                self.assertNotIn("<script", s)
                for target in re.findall(r'href="([^"]+)"', s):
                    if target.startswith("#"):
                        self.assertIn('id="' + target[1:] + '"', s)
                    else:
                        self.assertIn(unquote(target), z.namelist())

    def test_offline_source_rejects_untrusted_links_and_mismatched_clauses(self):
        self.assertEqual(
            pack.original_link("https://www.test.gov.cn/a.pdf"), "https://www.test.gov.cn/a.pdf"
        )
        for url in [
            "javascript:alert(0)",
            "https://a.gov.cn.example.com/",
            "https://abc@a.gov.cn/",
            "https://a.gov.cn:8998/",
        ]:
            self.assertEqual(pack.original_link(url), "")
        for field, val in [("条款标识", "C002"), ("顺序", 2), ("原文定位", "错页"), ("关联", ["C100"])]:
            data = example()
            data["条款位置"][0][field] = val
            self.save(data)
            with self.assertRaises(UserError):
                self.run_batch(self.select())
        self.assertFalse(self.s.overview()["files"])
        self.assertFalse(self.model.requests)
