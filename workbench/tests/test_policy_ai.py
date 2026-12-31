"""虚构内外规和模型回包，不接触工作区或真实模型。"""
from copy import deepcopy
from threading import Barrier, Event
from unittest import TestCase
from unittest.mock import patch

from workbench.inference import RecoverableReply
from workbench.policy_ai import compare_groups, identify
from workbench.util import UserError


ASOF = "2026-05-01"


def policy(pid, text="系统操作日志至少保留五年。", **attrs):
    doc = dict(id=pid, title="日志管理制度", version="V1", issuer="运营部", effective="2026-01-01",
               until="", status="现行", segments=[dict(key="P0001", loc="第一条", text=text)])
    doc.update(attrs)
    return doc


def rule(count=1):
    return dict(id="X1", version="1", title="示例外规",
                groups=[dict(code=f"R-{n+1:03d}", title="日志留存",
                             requirement="记录并保存日志", tags=["日志"],
                             facts=[dict(task="保存", quote="留存系统日志至少十年", deadline="十年")])
                        for n in range(count)])


def answer(code="R-001", **updates):
    result = dict(code=code, current="保存期五年", status="部分满足", reason="期限较短", level="高风险",
                  advice="提高最低期限", gap="最低期限不足", policies=["不可信的关联"],
                  evidence=[dict(policy="A", sid="P0001", loc="虚构条文", quote="系统操作日志至少保留五年。")])
    result.update(updates)
    return result


class Fake:
    def __init__(self, *replies):
        self.calls = []
        self.replies = iter(replies)

    def chat(self, batch):
        self.calls.append(batch["input"])
        result = next(self.replies)
        if isinstance(result, Exception):
            raise result
        return result


def run(provider, docs=None, count=1, stop=None):
    return compare_groups(provider, docs or [policy("A")], rule(count), ASOF, stop or Event(), None)


class PolicyAITest(TestCase):
    def test_large_policy_packets_allow_parallel_discovery_and_scan(self):
        barrier = Barrier(2, timeout=3)

        class Parallel:
            fast_reading = True

            def chat(self, batch):
                data = batch["input"]
                if data["stage"] == "policy-compare":
                    return dict(rows=[answer()])
                pid = data["policies"][0]["id"]
                barrier.wait()
                if data["stage"] == "policy-identify":
                    return dict(profiles=[dict(id=pid)],
                                links=[dict(policy=pid, external="X1", reason="相同业务")])
                return dict(rows=[dict(code="R-001", evidence=[dict(policy=pid, sid="P0001")])])

        docs = [policy("A"), policy("B")]
        with patch("workbench.policy_ai.POLICY_WINDOW", 120):
            discovery = identify(Parallel(), docs, [rule()], Event())
            result, = run(Parallel(), docs)
        self.assertEqual([p["policy"] for p in discovery["links"]], ["A", "B"])
        self.assertEqual(result["status"], "部分满足")

    def test_identify_preserves_sources_and_limits_links_to_given_docs(self):
        text = "日志管理制度由风险部负责。本制度2026年3月1日施行。"
        docs = [policy("A", text=text, notes="无关信息"), policy("B")]
        before = deepcopy(docs)
        profile = dict(id="A", title="日志管理制度", department="风险部", effective="2026-03-01",
                       version="虚构版本", topic="系统留痕")
        pair = dict(policy="A", external="X1", reason="日志管理")
        ai = Fake(dict(profiles=[profile], links=[pair, dict(pair, external="X2"), pair]),
                  dict(profiles=[dict(id="B", department="不存在的部门", effective="2099-05-01")], links=[]))
        result = identify(ai, docs, [rule()], Event())
        self.assertEqual(result["links"], [pair])
        a, b = result["profiles"]
        self.assertEqual(a["department"], "风险部")
        self.assertEqual(a["version"], "V1")
        self.assertEqual(a["effective"], "2026-03-01")
        self.assertEqual(b["department"], "运营部")
        self.assertEqual(b["effective"], "2026-01-01")
        self.assertEqual(len(ai.calls[1]["policies"]), 1)
        self.assertNotIn("无关信息", repr(ai.calls))
        self.assertEqual(docs, before)

    def test_no_keyword_match_or_stale_claim_when_identity_fails(self):
        self.assertFalse(identify(Fake(dict(profiles=[dict(id="A")], links=[])),
                                  [policy("A")], [rule()], Event())["links"])
        with self.assertRaises(UserError):
            identify(Fake({}, {}), [policy("A")], [rule()], Event())

    def test_multi_policy_requires_actual_evidence_and_local_position(self):
        text = "系统日志不得擅自修改"
        docs = [policy("A"), policy("B", text="系统日志不得 擅自修改")]
        before = deepcopy(docs)
        row = answer()
        row["evidence"].append(dict(policy="B", sid="P0001", loc="错误位置", quote=text))
        ai = Fake(dict(rows=[row]))
        result, = run(ai, docs)
        self.assertEqual(result["policies"], ["A", "B"])
        self.assertEqual([x["loc"] for x in result["evidence"]], ["第一条", "第一条"])
        self.assertEqual(result["evidence"][-1]["quote"], "系统日志不得 擅自修改")
        self.assertEqual((result["status"], result["level"]), ("部分满足", "高"))
        self.assertEqual(docs, before)
        self.assertEqual(ai.calls[0]["groups"][0]["facts"][0]["deadline"], "十年")

    def test_non_current_can_never_decide(self):
        for attrs in (dict(status="待核实"), dict(effective="2026-05-02"), dict(until=ASOF),
                      dict(status="草案"), dict(status="已失效")):
            with self.subTest(attrs=attrs):
                row, = run(Fake(dict(rows=[answer(status="满足")])), [policy("A", **attrs)])
                self.assertEqual(row["status"], "待补证")
                self.assertEqual(row["textStatus"], "满足")
                self.assertEqual(row["current"], "保存期五年")
                self.assertEqual(row["policies"], ["A"])
                self.assertFalse(row["gap"])
                self.assertFalse(row["advice"])

    def test_text_only_validates_anchors_and_retries_only_the_bad_one(self):
        chosen = dict(policy="A", sid="P0001")
        provider = Fake(dict(rows=[answer(evidence=[chosen]),
                                   answer(code="R-002", evidence=[dict(chosen, sid="P0099")])]),
                        dict(rows=[answer(code="R-002", evidence=[chosen])]))
        rows = run(provider, [policy("A", status="待核实")], 2)
        self.assertEqual([g["code"] for g in provider.calls[-1]["groups"]], ["R-002"])
        for r in rows:
            self.assertEqual((r["textStatus"], r["textLevel"]), ("部分满足", "高"))
            self.assertEqual((r["status"], r["level"]), ("待补证", "待评估"))
            self.assertEqual(r["evidence"][0]["quote"], "系统操作日志至少保留五年。")
            self.assertEqual(r["gap"], "最低期限不足")
            self.assertEqual(r["advice"], "提高最低期限")

    def test_text_only_does_not_use_an_invalid_quote_or_invent_a_conflict(self):
        docs = [policy("A", status="待核实")]
        bad = dict(rows=[answer(evidence=[dict(policy="A", sid="P0001", quote="保存一年")])])
        row, = run(Fake(bad, bad), docs)
        self.assertEqual(row["textStatus"], "依据不足")
        self.assertFalse(row["evidence"])
        row, = run(Fake(dict(rows=[answer(status="未见相关条文", current="未找到日志要求",
                                          evidence=[], reason="所给制度未提及日志", gap="") ])), docs)
        self.assertEqual(row["textStatus"], "未见相关条文")
        self.assertEqual(row["gap"], "所给制度未提及日志")
        self.assertFalse(row["evidence"])

    def test_fragment_cannot_reverse_prohibition_or_truncate_number(self):
        for text, quote in (("不得删除历史记录", "删除历史记录"), ("十五日内完成归档", "五日内完成归档")):
            row = answer(status="满足", evidence=[dict(policy="A", sid="P0001", quote=quote)])
            reply = dict(rows=[row])
            result, = run(Fake(reply, reply), [policy("A", text)])
            self.assertEqual(result["status"], "待补证")
            self.assertEqual(result["evidence"], [])

    def test_issuer_date_never_automatically_promoted_to_effective_date(self):
        document = policy("A", "发布日期：2027年1月1日。", effective="")
        profile = dict(id="A", effective="2027-01-01")
        ai = Fake(dict(profiles=[profile], links=[]))
        self.assertEqual(identify(ai, [document], [], Event())["profiles"][0]["effective"], "")

    def test_missing_item_or_invalid_quote_retries_only_that_row(self):
        ai = Fake(dict(rows=[answer("R-002"), answer(evidence=[dict(policy="A", sid="P0001", quote="至少留存十年")])]),
                  dict(rows=[answer(status="满足")]))
        rows = run(ai, count=2)
        self.assertEqual([r["status"] for r in rows], ["满足", "部分满足"])
        self.assertEqual([g["code"] for g in ai.calls[1]["groups"]], ["R-001"])
        self.assertEqual(rows[0]["gap"], "")
        self.assertEqual(rows[0]["advice"], "")

    def test_never_accept_missing_evidence_or_bad_shape(self):
        for item in (answer(evidence=[]), answer(evidence=["x"]), answer(evidence=[dict(policy="B", sid="P0001")]),
                     answer(evidence=[dict(policy=["A"], sid="P0001", quote={"x": 1})]), answer(status=None)):
            with self.subTest(item=item):
                row, = run(Fake(RecoverableReply("超时"), dict(rows=[item])))
                self.assertEqual(row["status"], "待补证")
                self.assertFalse(row["policies"])
        rows = run(Fake(dict(rows=[answer(), answer()]), {}))
        self.assertEqual(rows[0]["status"], "待补证")

    def test_large_input_merges_all_windows_before_deciding(self):
        docs = [policy("A"), policy("B")]
        first = dict(code="R-001", evidence=[dict(policy="A", sid="P0001")])
        second = dict(code="R-001", evidence=[dict(policy="B", sid="P0001")])
        row = answer()
        row["evidence"].append(dict(row["evidence"][0], policy="B"))
        ai = Fake(dict(rows=[first]), dict(rows=[second]), dict(rows=[row]))
        with patch("workbench.policy_ai.POLICY_WINDOW", 120):
            result, = run(ai, docs)
        self.assertEqual(result["policies"], ["A", "B"])
        self.assertEqual([c["stage"] for c in ai.calls], ["policy-select", "policy-select", "policy-compare"])

    def test_unfinished_scan_cannot_turn_into_complete_coverage(self):
        first = dict(code="R-001", evidence=[dict(policy="A", sid="P0001")])
        ai = Fake(dict(rows=[first]), {}, {})
        with patch("workbench.policy_ai.POLICY_WINDOW", 120):
            row, = run(ai, [policy("A"), policy("B")])
        self.assertEqual(row["status"], "待补证")

    def test_cancel_auth_and_large_batch(self):
        stop = Event()
        stop.set()
        ai = Fake()
        with self.assertRaises(UserError):
            run(ai, stop=stop)
        self.assertEqual(ai.calls, [])
        with self.assertRaisesRegex(UserError, "鉴权"):
            run(Fake(UserError("鉴权失败", 502)))
        with patch("workbench.policy_ai.REQUEST_LIMIT", 42):
            row, = run(ai)
        self.assertIn("过长", row["reason"])
        self.assertEqual(row["status"], "待补证")
