"""虚构制度、版本和模型字段。仅检查纯函数，不启动工作台。"""

from copy import deepcopy
import unittest

from workbench.policy_versions import assess, extract, resolve


START = "2020-01-01"
DAY = "2024-01-01"
RULE = "本办法自2020年1月1日起施行。"
APPROVAL = "本制度自董事会决议通过之日起施行。"


def document(*texts, title="业务档案管理办法", **fields):
    parts = [dict(sid=f"P{i}", loc=f"第{i}段", text=t) for i, t in enumerate(texts, 1)]
    base = dict(id="A", digest="d1", status="待核实", version="V1", title=title,
                text="\n".join(texts), parts=parts, effective="", until="")
    return {**base, **fields}


def check_row(**fields):
    base = dict(state="现行", effective=START, basis="直接施行", sids=["P1"], reason="条文列明施行日期")
    return {"versionCheck": {**base, **fields}}


def evaluate(doc, *answers, asof=DAY):
    checks = [item for row in answers for item in extract(row)]
    return assess(doc, {"versionChecks": checks}, asof)


class VersionEvidence(unittest.TestCase):
    def test_explicit_start_boundaries_and_original_evidence(self):
        doc = document("办公室负责归档。", "本办法自2020 年 01 月 01 日起实施。")
        original = deepcopy(doc)
        reply = check_row(sids=["P2", "P2"])
        self.assertEqual(evaluate(doc, reply, asof="2019-12-31")["state"], "未生效")
        at_start = evaluate(doc, reply, asof=START)
        self.assertEqual((at_start["state"], at_start["effective"]), ("现行", START))
        self.assertEqual(at_start["evidence"], [{"source": "第2段", "quote": doc["parts"][1]["text"]}])
        self.assertNotEqual(evaluate(doc, reply, asof="9999-12-31")["state"], "现行")
        self.assertEqual(doc, original)

    def test_approval_requires_both_condition_and_resolution(self):
        reply = check_row(basis="通过施行", sids=["P1", "P2"])
        for event in ("经董事会审议通过", "董事会审议通过", "由董事会审议通过"):
            with self.subTest(event=event):
                doc = document("本制度于2020年1月1日" + event + "。", APPROVAL, title="关联交易管理制度")
                self.assertEqual(evaluate(doc, reply)["state"], "现行")
                for ref in ("P1", "P2"):
                    result = evaluate(doc, check_row(basis="通过施行", sids=[ref]))
                    self.assertEqual(result["state"], "依据不足")

    def test_bound_external_resolution_cannot_be_replaced_by_disclosure(self):
        src = dict(event="approval", date=START, quote="董事会审议通过修订议案。", source="决议第六项",
                   url="https://example.org/resolution.pdf")
        doc = document(APPROVAL, title="风险委员会工作规则", sources=[src])
        reply = check_row(basis="通过施行")
        result = evaluate(doc, reply)
        self.assertEqual(result["state"], "现行")
        self.assertEqual(result["evidence"][-1]["url"], src["url"])
        for sources in ([], [dict(src, event="publication")], [dict(src, date="2020-01-03")]):
            self.assertEqual(evaluate(dict(doc, sources=sources), reply)["state"], "依据不足")

    def test_approval_date_cannot_cross_another_event_or_ignore_negation(self):
        reply = check_row(basis="通过施行", sids=["P1", "P2"])
        for text in ("2020年1月1日董事会未审议通过。", "2020年1月1日召开会议但该议案未获批准。",
                     "本制度于2020年1月1日发布，2020年1月5日董事会审议通过。"):
            with self.subTest(text=text):
                self.assertNotEqual(evaluate(document(text, APPROVAL), reply)["state"], "现行")

    def test_publication_and_effective_date(self):
        release = "本规程于2019年12月20日发布。"
        doc = document(release, RULE, title="资金清算操作规程")
        reply = check_row(effective="2019-12-20", basis="发布施行", sids=["P1", "P2"])
        self.assertEqual(evaluate(doc, reply)["state"], "依据不足")
        self.assertEqual(evaluate(doc, check_row(sids=["P2"]))["effective"], START)
        same = document(release, "本规程自发布之日起实施。", title=doc["title"])
        self.assertEqual(evaluate(same, reply)["effective"], "2019-12-20")

    def test_unusable_ai_fields_do_not_elevate_version(self):
        doc = document("2020年1月1日修订", RULE)
        for row in ({}, {"versionCheck": []}, {"versionCheck": {}}, check_row(sids=None),
                    check_row(sids="P2"), check_row(sids=[{}]), check_row(sids=["P2", "unknown"]),
                    check_row(sids=["P1"]), check_row(sids=["P2"], effective="2020-02-30"),
                    check_row(sids=["P2"], state=""), check_row(sids=["P2"], basis=""),
                    check_row(sids=["P2"], until="未知")):
            with self.subTest(row=row):
                self.assertEqual(evaluate(doc, row)["state"], "依据不足")

    def test_conflicting_dates_do_not_override_registration(self):
        self.assertEqual(evaluate(document(RULE, effective="2019-01-01"), check_row())["state"], "依据不足")
        doc = document(RULE, "施行日期为2021-01-01。")
        second = check_row(sids=["P2"], effective="2021-01-01")
        self.assertEqual(evaluate(doc, check_row(), second)["state"], "依据不足")

    def test_draft_and_conditional_language(self):
        for tag in ("征求意见稿", "草案", "送审稿", "讨论稿"):
            doc = document(RULE, title=f"理财销售管理办法（{tag}）")
            self.assertEqual(evaluate(doc, check_row())["state"], "草案")
        self.assertEqual(evaluate(document(RULE), check_row(state="草案"))["state"], "草案")
        administrative = document("经办人员在每年初拟定业务执行计划。备案人员应负责草案拟定。", RULE)
        self.assertEqual(evaluate(administrative, check_row(sids=["P2"]))["state"], "现行")
        for text in ("本办法拟自2020年1月1日起施行。", "本办法自2020年1月1日起施行，待上级审批后方可生效。"):
            with self.subTest(text=text):
                self.assertNotEqual(evaluate(document(text), check_row())["state"], "现行")

    def test_expiry_is_exclusive_and_must_be_supported(self):
        doc = document(RULE, "本办法自2024年1月1日起废止。")
        reply = check_row(until=DAY, sids=["P1", "P2"])
        self.assertEqual(evaluate(doc, reply, asof="2023-12-31")["state"], "现行")
        self.assertEqual(evaluate(doc, reply)["state"], "已失效")
        self.assertEqual(evaluate(doc, check_row(until=DAY))["state"], "依据不足")
        self.assertNotEqual(evaluate(doc, check_row())["state"], "现行")
        self.assertEqual(evaluate(document(RULE, until=DAY))["state"], "已失效")
        old = document(RULE, "原《业务档案管理办法》同时废止。")
        self.assertEqual(evaluate(old, check_row())["state"], "现行")

    def test_relative_expiry_must_apply_to_the_policy(self):
        for limit in ("有效期三年。", "本制度有效期为2年。", "试行两年。"):
            with self.subTest(limit=limit):
                self.assertNotEqual(evaluate(document(RULE, limit), check_row())["state"], "现行")
        doc = document(RULE, "客户授权书有效期为一年。", title="客户授权管理办法")
        self.assertEqual(evaluate(doc, check_row())["state"], "现行")

    def test_old_version_dates_do_not_establish_current_effect(self):
        for text in ("原办法自2020年1月1日起施行。修订版实施日期另行通知。",
                     RULE + "自2023年3月1日起被新版办法替代。"):
            with self.subTest(text=text):
                self.assertNotEqual(evaluate(document(text), check_row())["state"], "现行")


class VersionSuccessors(unittest.TestCase):
    def setUp(self):
        self.doc = document(RULE)
        self.decision = evaluate(self.doc, check_row())
        self.new = dict(self.doc, id="B", digest="d2", status="现行", version="V2", effective="2022-06-01")

    def resolve(self, **changes):
        other = dict(self.new, **changes)
        return resolve(self.doc, self.decision, [self.doc, other], DAY)["state"]

    def test_eligible_successor_and_unconfirmed_competitor(self):
        self.assertEqual(self.resolve(), "已被替代")
        self.assertEqual(self.resolve(status="待核实"), "依据不足")
        self.assertEqual(self.resolve(effective=START), "依据不足")
        self.assertEqual(self.decision["state"], "现行")

    def test_ignore_duplicates_drafts_older_and_future_versions(self):
        for fields in (dict(digest="d1"), dict(status="草案"), dict(effective="2018-05-01"),
                       dict(effective="2024-01-02")):
            with self.subTest(fields=fields):
                self.assertEqual(self.resolve(**fields), "现行")

    def test_expired_successor_does_not_revive_superseded_version(self):
        self.assertNotEqual(self.resolve(until="2023-12-01"), "现行")
