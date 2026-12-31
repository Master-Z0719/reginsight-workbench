"""离线覆盖主题规划、输入边界、跨批归并、取消及模型回包校验。"""

import copy
import unittest
from threading import Event
from unittest.mock import patch

from workbench.inference import RecoverableReply
from workbench.synthesis import estimate, synthesize
from workbench.util import UserError


REPORT = "重大交易报送与取消补报"
ARCHIVE = "建立交易档案"
SECRET = "仅供本机复核的内部资料"
POINTS = [
    ("合规部门应当自批准之日起五个工作日内报送。", "报送", "批准后", "五个工作日内"),
    ("业务部门应当留存交易档案。", "保管档案", "", ""),
    ("交易取消后，合规部门应当在两个工作日内补报。", "补报", "取消后", "两个工作日内"),
]


def example(points=POINTS):
    parts, coverage = [], []
    for i, (quote, task, condition, deadline) in enumerate(points, 1):
        sid = f"C{i:03d}"
        parts.append(dict(path=f"第{i}条", sid=sid, text=quote, auditNote=SECRET))
        item = dict(
            id=sid + ".01", task=task, quote=quote, condition=condition, deadline=deadline,
            subject="合规部门" if task != "保管档案" else "业务部门",
            note=SECRET, risk=SECRET, tags=[SECRET], reading={"requirement": SECRET},
        )
        coverage.append(dict(sid=sid, items=[item], note=SECRET, reviewer=SECRET))
    return dict(
        reg=dict(title="虚构交易练习", parts=parts, source=SECRET),
        coverage=coverage, matches=[dict(quote=SECRET)], internal=[SECRET],
        project=SECRET, role=SECRET, scope=SECRET,
    )


def analysis(group):
    report = group["title"] == REPORT
    owner = "合规部门" if report else "业务部门"
    return dict(
        key=group["key"],
        title="不能覆盖已核对的目录",
        ids=["C999.01"],
        tags=["报送", "取消补报"] if report else ["档案", "留存"],
        risk="报送滞后可能妨碍识别交易风险" if report else "档案失管可能妨碍事后还原",
        level="高" if report else "中",
        intent="便于跟踪交易变化" if report else "确保记录可查",
        detail=dict(
            kind="义务", owner=owner, action="报送与补报" if report else "保管档案",
            content="合规部门负责报送与补报。" if report else "应当留存交易档案。",
            deadline="批准后五个工作日内报送，取消后两个工作日内补报。" if report else "所引条文未规定具体时限",
            direct=owner, indirect="所引条文未指明其他相关方",
            scenarios="重大交易批准或取消" if report else "交易档案保管",
            exemption="所引条文未列明豁免情形",
            steps=["登记批准日及取消日", "比对日期后分别报送"] if report else ["整理档案", "核对并留存"],
            control="处理时点与内容" if report else "档案完整性",
            redFlags="取消后未补报" if report else "记录无法查到",
            method="比对决议日期与回执" if report else "抽查档案能否还原办理过程",
            untrusted="不应保存",
        ),
        background="交易可能变更" if report else "交易需要查证",
        outcome="可回溯关键环节",
        untrusted="不应保存",
    )


class FakeAI:
    def __init__(self, transform=None):
        self.requests = []
        self.transform = transform

    def chat(self, batch):
        self.requests.append(copy.deepcopy(batch))
        data = batch["input"]
        if data["stage"] == "outline":
            rows = [
                dict(title=REPORT if "报" in r["task"] else ARCHIVE, ids=[r["id"]])
                for r in reversed(data["rows"])
            ]
        else:
            rows = [analysis(g) for g in reversed(data["groups"])]
        if self.transform:
            rows = self.transform(data["stage"], rows)
        return {"groups": rows}


def detail_model(**changes):
    def alter(stage, rows):
        if stage == "synthesis":
            rows[0]["detail"].update(changes)
        return rows
    return FakeAI(alter)


class SynthesisTests(unittest.TestCase):
    def test_nonadjacent_shared_titles_with_distinct_triggers(self):
        case, provider, messages = example(), FakeAI(), []
        before = copy.deepcopy(case)
        result = synthesize(case, provider, Event(), messages.append)
        self.assertEqual(estimate(case), 2)
        self.assertEqual(case, before)
        self.assertEqual(len(messages), 2)
        self.assertEqual([g["title"] for g in result], [REPORT, ARCHIVE])
        self.assertEqual(result[0]["ids"], ["C001.01", "C003.01"])
        self.assertEqual(result[1]["ids"], ["C002.01"])
        self.assertEqual(result[0]["tags"], ["报送", "取消补报"])
        self.assertEqual(result[0]["level"], "高")
        self.assertIn("取消后两个工作日", result[0]["requirement"])
        self.assertEqual(result[0]["detail"]["steps"], ["登记批准日及取消日", "比对日期后分别报送"])
        self.assertEqual(result[0]["operation"], "登记批准日及取消日。比对日期后分别报送。")
        self.assertIn("比对决议日期与回执", result[0]["inspection"])
        self.assertIn("所引条文未规定具体时限", result[1]["detail"]["deadline"])
        self.assertNotIn("untrusted", result[0]["detail"])
        self.assertNotIn("untrusted", result[0])
        second = provider.requests[1]["input"]["groups"][0]["items"]
        self.assertEqual([r["condition"] for r in second], ["批准后", "取消后"])
        self.assertEqual([r["deadline"] for r in second], ["五个工作日内", "两个工作日内"])
        self.assertNotIn(SECRET, str(provider.requests))
        self.assertNotIn("C001.01", str(provider.requests))

    def test_across_outline_windows_and_detail_batches(self):
        provider = FakeAI()
        with patch("workbench.synthesis.OUTLINE_COUNT", 2), patch("workbench.synthesis.PER_BATCH", 1):
            result = synthesize(example(), provider, Event())
        self.assertEqual(len(provider.requests), 4)
        self.assertIn(REPORT, provider.requests[1]["input"]["previous"])
        self.assertEqual(result[0]["ids"], ["C001.01", "C003.01"])
        self.assertEqual(result[1]["level"], "中")

    def test_long_document_uses_bounded_windows_with_one_global_title(self):
        case = example([POINTS[1]] * 194)
        ai = FakeAI()
        result = synthesize(case, ai, Event())
        windows = [b["input"] for b in ai.requests if b["input"]["stage"] == "outline"]
        self.assertEqual([len(b["rows"]) for b in windows], [48, 48, 48, 48, 2])
        self.assertEqual(windows[-1]["previous"], [ARCHIVE])
        self.assertEqual(len(result), 1)
        self.assertEqual(len(set(result[0]["ids"])), 194)

    def test_each_structured_field_required_and_nonempty(self):
        keys = {"kind", "owner", "action", "content", "deadline", "direct", "indirect",
                "scenarios", "exemption", "steps", "control", "redFlags", "method"}
        case = example([POINTS[1]])
        group = synthesize(case, FakeAI(), Event())[0]
        self.assertEqual(set(group["detail"]), keys)
        for k in sorted(keys):
            with self.subTest(k=k), self.assertRaises(UserError):
                synthesize(case, detail_model(**{k: " "}), Event())
        for value in (None, [], {}, "无", "—"):
            with self.subTest(value=value), self.assertRaises(UserError):
                synthesize(case, detail_model(exemption=value), Event())

    def test_sequence_bounds_and_duplicate_normalization(self):
        case = example([POINTS[1]])
        for steps in (
            ["归档"], "登记、归档", ["整理", 4], ["1. 整理", "2. 整理。"],
            ["核对单号", "建议核对单号"], ["归档", "（二）"], list("整理复核归档"),
        ):
            with self.subTest(steps=steps), self.assertRaises(UserError):
                synthesize(case, detail_model(steps=steps), Event())
        steps = ["（一）提取交易记录", "2. 核验内容", "步骤三：归档"]
        result = synthesize(case, detail_model(steps=steps), Event())[0]
        self.assertEqual(result["detail"]["steps"], ["提取交易记录", "核验内容", "归档"])

    def test_unfounded_schedules_and_sample_counts_not_allowed_in_advice(self):
        for value in (
            {"method": "抽查10笔交易并查看档案。"},
            {"deadline": "每月核对档案。"},
            {"control": "时限控制在30天内。"},
            {"steps": ["确认记录", "三个工作日内归档。"]},
        ):
            with self.subTest(value=value), self.assertRaises(UserError):
                synthesize(example([POINTS[1]]), detail_model(**value), Event())

    def test_permit_exception_and_recipient_boundaries(self):
        case = example([("业务部门可以保管档案。", "可以保管档案", "", "")])
        with self.assertRaisesRegex(UserError, "许可"):
            synthesize(case, FakeAI(), Event())
        case = example([("业务部门应当保管档案，试办交易除外。", "保管档案", "试办交易除外", "")])
        with self.assertRaisesRegex(UserError, "豁免条件"):
            synthesize(case, FakeAI(), Event())
        case = example([("业务部门应当向档案中心提交业务留存记录。", "保管档案", "", "")])
        case["coverage"][0]["items"][0]["target"] = "档案中心"
        with self.assertRaisesRegex(UserError, "接收方"):
            synthesize(case, detail_model(owner="档案中心"), Event())

    def test_legacy_summaries_derived_only_from_details(self):
        def misleading(stage, rows):
            if stage == "synthesis":
                for row in rows:
                    row.update(requirement="旧版要求", subject="旧版主体", operation="旧版步骤", inspection="旧版检查")
            return rows
        group = synthesize(example(), FakeAI(misleading), Event())[0]
        self.assertNotIn("旧版", str(group))
        for key, source in (("requirement", "content"), ("subject", "direct"), ("inspection", "method")):
            self.assertIn(group["detail"][source], group[key])

    def test_large_single_theme_recomposed_without_dropping_tail(self):
        provider = FakeAI()
        quote = "业务部门应当留存交易档案。" + "保管。" * 1000
        case = example([(quote, "保管档案", "", "")] * 11)
        result = synthesize(case, provider, Event())
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["ids"], [f"C{i:03d}.01" for i in range(1, 12)])
        self.assertIn("sections", provider.requests[-1]["input"]["groups"][0])
        received = [
            item["id"] for req in provider.requests[1:-1] for item in req["input"]["groups"][0]["items"]
        ]
        self.assertEqual(received, [str(i) for i in range(1, 12)])

    def test_intermediate_summaries_need_only_their_own_deadlines(self):
        class MultiplePasses(FakeAI):
            def chat(self, batch):
                answer = super().chat(batch)
                data = batch["input"]
                if data["stage"] == "synthesis":
                    job = data["groups"][0]
                    rows = job.get("items") or job["sections"]
                    sources = "".join(r.get("quote") or r["deadline"] for r in rows)
                    deadlines = [t for t in ("五天", "十天") if t in sources]
                    answer["groups"][0]["detail"]["deadline"] = "分别保存" + "、".join(deadlines)
                return answer

        points = [
            ("档案保存" + t + "。" + "原文" * 360, "保管档案", "", t)
            for t in (["五天"] * 6 + ["十天"] * 6)
        ]
        ai = MultiplePasses()
        with patch("workbench.synthesis.DETAIL_SIZE", 1100):
            result = synthesize(example(points), ai, Event())
        self.assertEqual(result[0]["detail"]["deadline"], "分别保存五天、十天")
        self.assertGreater(sum("sections" in b["input"].get("groups", [{}])[0] for b in ai.requests), 1)

    def test_equivalent_amounts_without_weakening_scale_or_unit(self):
        def amount_answer(text):
            def alter(stage, rows):
                if stage == "synthesis":
                    rows[0]["detail"]["content"] = text
                return rows
            return FakeAI(alter)

        case = example([("单笔一千万元或累计三千万元时保管档案。", "保管档案", "", "")])
        for value in ("1000万元", "1,000万元", "10000000元", "0.1亿元"):
            text = f"单笔{value}或累计3000万元时保管档案。"
            self.assertEqual(synthesize(case, amount_answer(text), Event())[0]["detail"]["content"], text)
        for text in ("单笔1000元", "单笔一千亿元", "单笔三千万倍", "单笔1.1千万元"):
            with self.subTest(text=text), self.assertRaises(UserError):
                synthesize(case, amount_answer(text), Event())

    def test_no_unnecessary_calls_or_partial_results(self):
        provider = FakeAI()
        self.assertEqual(estimate(example([])), 0)
        self.assertEqual(synthesize(example([]), provider, Event()), [])
        case = example()
        case["coverage"][0]["items"][0]["quote"] = "不在外规中的材料"
        with self.assertRaises(UserError):
            synthesize(case, provider, Event())
        case = example()
        case["coverage"][0]["items"][0]["id"] = "C002.01"
        with self.assertRaises(UserError):
            synthesize(case, provider, Event())
        self.assertEqual(provider.requests, [])

    def test_outline_134_items_resends_only_omissions_across_windows(self):
        def omit(stage, rows):
            if stage == "outline" and len(rows) > 3:
                return [r for r in rows if r["ids"][0] not in ("7", "66", "134")]
            return rows

        case, ai = example([POINTS[1]] * 134), FakeAI(omit)
        groups = synthesize(case, ai, Event())
        windows = [b["input"] for b in ai.requests if b["input"]["stage"] == "outline"]
        self.assertEqual([len(w["rows"]) for w in windows], [48, 48, 38, 3])
        originals = {r["id"]: r for w in windows[:-1] for r in w["rows"]}
        self.assertEqual(windows[-1]["rows"], [originals[k] for k in ("7", "66", "134")])
        self.assertEqual(windows[-1]["previous"], [ARCHIVE])
        self.assertNotIn(SECRET, str(ai.requests))
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["ids"], [f"C{i:03d}.01" for i in range(1, 135)])

    def test_conflict_requires_an_independent_assignment_and_no_echo(self):
        def conflict(stage, rows):
            if stage == "outline" and len(rows) == 3:
                return rows + [dict(title="不可信的冲突标题", ids=[1])]
            return rows

        ai = FakeAI(conflict)
        result = synthesize(example(), ai, Event())
        self.assertEqual([r["id"] for r in ai.requests[1]["input"]["rows"]], ["1"])
        self.assertNotIn("不可信的冲突标题", str(ai.requests[1:]))
        self.assertEqual(result[0]["ids"], ["C001.01", "C003.01"])

    def test_outline_two_retries_per_document_and_no_bad_fallback(self):
        def duplicate(stage, rows):
            return rows + [rows[-1]]

        ai = FakeAI(duplicate)
        with patch("workbench.synthesis.OUTLINE_COUNT", 2), self.assertRaisesRegex(UserError, "冲突"):
            synthesize(example(), ai, Event())
        self.assertEqual([[r["id"] for r in b["input"]["rows"]] for b in ai.requests],
                         [["1", "2"], ["3"], ["1", "3"], ["1"]])

    def test_outline_repair_can_be_cancelled_before_dispatch(self):
        ai, stop = FakeAI(lambda stage, rows: rows[1:]), Event()

        def cancel(message):
            if "补齐" in message:
                stop.set()

        with self.assertRaisesRegex(UserError, "停止"):
            synthesize(example(), ai, stop, cancel)
        self.assertEqual(len(ai.requests), 1)

    def test_unknown_alias_and_title_rejected(self):
        for ids, title in (
            (["1", "2", "3", "4"], REPORT),
            (["1", "2", "3"], "第十条"), (["1", "2", "3"], "R-001"), ([{}, "2", "3"], REPORT),
        ):
            with self.subTest(ids=ids, title=title):
                provider = FakeAI(lambda stage, rows: [dict(title=title, ids=ids)])
                with self.assertRaises(UserError):
                    synthesize(example(), provider, Event())
                # 标题和编号都先由模型自动补正两次，持续无效仍须拒收，不能回退到本地分类。
                self.assertEqual(len(provider.requests), 3)
                self.assertTrue(all(b["input"]["stage"] == "outline" for b in provider.requests))

    def test_out_of_window_group_is_fully_rechecked(self):
        def once(stage, rows):
            if stage == "outline" and len(rows) == 3:
                rows[0]["ids"].append("450")
            return rows
        ai = FakeAI(once)
        data = synthesize(example(), ai, Event())
        self.assertEqual([r["id"] for r in ai.requests[1]["input"]["rows"]], ["3"])
        self.assertEqual(data[0]["ids"], ["C001.01", "C003.01"])

    def test_outline_repair_cannot_change_already_validated_rows(self):
        ai = FakeAI(lambda stage, rows: [dict(title=REPORT, ids=["1", "2"])])
        with self.assertRaisesRegex(UserError, "本批以外"):
            synthesize(example(), ai, Event())
        self.assertEqual(len(ai.requests), 3)
        for req in ai.requests[1:]:
            self.assertEqual([r["id"] for r in req["input"]["rows"]], ["3"])

    def test_invalid_risk_has_no_unsupported_grade(self):
        for fields in ({"level": "最高"}, {"level": []}, {"level": None}, {"risk": None}, {"risk": "无"}):
            def alter(stage, rows):
                if stage == "synthesis":
                    rows[0].update(fields)
                return rows

            ai = FakeAI(alter)
            group = synthesize(example([POINTS[1]]), ai, Event())[0]
            self.assertEqual(group["level"], "待评估")
            self.assertTrue(group["risk"])
            self.assertEqual(len(ai.requests), 2)
            if "risk" in fields:
                self.assertIn("复核", group["risk"])

    def test_text_arrays_step_lines_and_partial_tags(self):
        def alternate(stage, rows):
            if stage == "synthesis":
                r = rows[0]
                r.update(level=["高风险"], tags="报送、补报", risk=["迟报", "漏报"])
                r["detail"].update(
                    deadline=["批准后五个工作日内报送", "取消后两个工作日内补报"],
                    scenarios=["重大交易获批", "已批交易取消"],
                    steps="步骤1：登记批准日；步骤2：检查报送时点\n3. 留存回执",
                )
                rows[1]["tags"] = [None, "留存", "留存", "过长" * 80, "档案"]
            return rows

        ai = FakeAI(alternate)
        archive, report = synthesize(example([POINTS[1], POINTS[0], POINTS[2]]), ai, Event())
        self.assertEqual(len(ai.requests), 2)
        self.assertEqual(archive["tags"], ["留存", "档案"])
        self.assertEqual(report["tags"], ["报送", "补报"])
        self.assertEqual(report["risk"], "迟报；漏报")
        self.assertEqual(report["level"], "高")
        d = report["detail"]
        self.assertEqual(d["scenarios"], "重大交易获批；已批交易取消")
        self.assertEqual(d["steps"], ["登记批准日", "检查报送时点", "留存回执"])
        self.assertIn("\n取消后两个工作日", d["deadline"])
        with self.assertRaisesRegex(UserError, "未核实"):
            synthesize(example([POINTS[1]]), detail_model(content=["应留存", "满五年"]), Event())

    def test_repair_only_one_invalid_group_without_echoing_raw_output(self):
        marker = "不能转发本字段"
        def once(stage, rows):
            if stage == "synthesis" and len(rows) > 1:
                rows[-1]["detail"]["deadline"] = marker + "七天"
                rows[0]["risk"] = "原有合格主题的风险理由"
            return rows
        ai = FakeAI(once)
        result = synthesize(example(), ai, Event())
        self.assertEqual(len(ai.requests), 3)
        repair = ai.requests[-1]
        self.assertEqual(repair["input"]["groups"], [ai.requests[1]["input"]["groups"][0]])
        self.assertNotIn(marker, str(repair))
        self.assertNotIn(SECRET, str(repair))
        self.assertIn("数值或时限", repair["instruction"])
        self.assertIn("取消后两个工作日", result[0]["detail"]["deadline"])
        self.assertEqual(result[1]["risk"], "原有合格主题的风险理由")

    def test_repeat_failure_and_correction_budget(self):
        ai = detail_model(content="虚构时限五天")
        with self.assertRaisesRegex(UserError, "未核实"):
            synthesize(example([POINTS[1]]), ai, Event())
        self.assertEqual(len(ai.requests), 3)
        def bad_batch(stage, rows):
            if stage == "synthesis" and len(rows) > 1:
                for row in rows:
                    row["detail"]["owner"] = ""
            return rows
        ai = FakeAI(bad_batch)
        with patch("workbench.synthesis.MAX_REPAIRS", 1), self.assertRaisesRegex(UserError, "责任主体"):
            synthesize(example(), ai, Event())
        self.assertEqual(len(ai.requests), 3)

    def test_statutory_carveout_retained_even_if_rest_has_no_exception(self):
        point = ("业务部门保管档案，法律另有规定的除外。", "保管档案", "法律另有规定的除外（C037）", "")
        for text in ("保管档案时法律另有规定的除外，其余事项未列明豁免。",
                     "除法律另有规定外，所引条文未规定其他例外。"):
            ai = detail_model(exemption=text)
            result = synthesize(example([point]), ai, Event())
            self.assertEqual(result[0]["detail"]["exemption"], text)
            self.assertEqual(len(ai.requests), 2)
            self.assertIn("T1 的 1 含例外", ai.requests[-1]["instruction"])
            self.assertNotIn("C037", ai.requests[-1]["instruction"])
        for condition in (point[2], ""):
            case = example([(point[0], point[1], condition, "")])
            with self.assertRaisesRegex(UserError, "法律另有规定的除外"):
                synthesize(case, FakeAI(), Event())
        # “无豁免”不应被识别为一项豁免。
        point = ("业务部门保管档案，无豁免。", "保管档案", "无豁免", "")
        self.assertEqual(len(synthesize(example([point]), FakeAI(), Event())), 1)

    def test_bad_theme_preserves_siblings_and_later_batches_and_resumes_only_it(self):
        case = example([POINTS[1]] * 4)
        draft = dict(plan={f"业务主题{i}": [str(i)] for i in range(1, 5)}, valid={})

        def break_first(stage, rows):
            for row in rows:
                if row["key"] == "T1":
                    row["detail"]["method"] = "抽取9笔"
            return rows

        ai = FakeAI(break_first)
        with self.assertRaisesRegex(UserError, "3/4.*业务主题1.*抽样数量"):
            synthesize(case, ai, Event(), draft=draft, save=draft.update)
        self.assertEqual(list(draft["valid"]), ["T2", "T3", "T4"])
        self.assertEqual([[g["key"] for g in b["input"]["groups"]] for b in ai.requests],
                         [["T1", "T2", "T3"], ["T1"], ["T4"]])
        resume = FakeAI()
        result = synthesize(case, resume, Event(), draft=draft)
        self.assertEqual([r["title"] for r in result], list(draft["plan"]))
        self.assertEqual(len(resume.requests), 1)
        self.assertEqual([g["key"] for g in resume.requests[0]["input"]["groups"]], ["T1"])

    def test_bad_repair_does_not_lose_valid_result_before_service_failure(self):
        for error in (UserError("鉴权失败", 502), RecoverableReply("限流", 2)):
            draft = {}

            def unstable(stage, rows):
                if stage == "synthesis":
                    if len(rows) == 1:
                        raise error
                    # 格式异常的记录和不存在的主题编号都不能丢弃相邻有效结果。
                    return [rows[0], None, dict(key="T888")]
                return rows

            ai = FakeAI(unstable)
            with self.assertRaisesRegex(UserError, error.message):
                synthesize(example(), ai, Event(), save=draft.update)
            self.assertEqual(list(draft["valid"]), ["T2"])
            self.assertEqual(len(ai.requests), 3)

    def test_cancel_before_repair_keeps_already_verified_siblings(self):
        draft, stop = {}, Event()

        def omit(stage, rows):
            return rows[:1] if stage == "synthesis" else rows

        def cancel(message):
            if "补正" in message:
                stop.set()

        ai = FakeAI(omit)
        with self.assertRaisesRegex(UserError, "停止"):
            synthesize(example(), ai, stop, cancel, save=draft.update)
        self.assertEqual(list(draft["valid"]), ["T2"])
        self.assertEqual(len(ai.requests), 2)

    def test_bad_long_theme_never_publishes_partial_or_blocks_next(self):
        point = ("业务部门应当留存交易档案。" + "保管。" * 1000, "保管档案", "", "")
        case = example([point] * 10 + [POINTS[0], POINTS[2]])

        for empty in (False, True):
            draft = {}

            def bad_long(stage, rows):
                if stage == "synthesis" and rows[0]["key"] == "T1":
                    if empty:
                        return []
                    rows[0]["detail"]["owner"] = ""
                return rows

            ai = FakeAI(bad_long)
            with self.assertRaisesRegex(UserError, "1/2"):
                synthesize(case, ai, Event(), save=draft.update)
            self.assertEqual(list(draft["valid"]), ["T2"])
            self.assertEqual(len(ai.requests), 4)

    def test_repeated_unreadable_replies_stop_early(self):
        draft = dict(plan={f"业务主题{i}": [str(i)] for i in range(1, 16)}, valid={})
        ai = FakeAI(lambda stage, rows: [])
        with self.assertRaisesRegex(UserError, "有效的业务主题列表"):
            synthesize(example([POINTS[1]] * 15), ai, Event(), draft=draft)
        self.assertEqual(len(ai.requests), 4)

    def test_invalid_analysis_not_applied(self):
        for changes in (
            {"tags": []}, {"outcome": " "}, {"key": "T404"}, {"key": "T1"}, {"detail": None},
        ):
            def alter(stage, rows):
                if stage == "synthesis":
                    rows[0].update(changes)
                return rows

            with self.subTest(changes=changes), self.assertRaises(UserError):
                synthesize(example(), FakeAI(alter), Event())

    def test_missing_or_substituted_clock_rejected(self):
        def replace_requirement(text):
            def alter(stage, rows):
                if stage == "synthesis":
                    rows[-1]["detail"]["deadline"] = text
                return rows
            return FakeAI(alter)

        for text in ("批准后五个工作日内报送，取消后及时补报。", "批准后五天内报送，取消后两个工作日内补报。"):
            with self.subTest(text=text), self.assertRaises(UserError):
                synthesize(example(), replace_requirement(text), Event())
        text = "批准后5个工作日内报送，取消后2个工作日内补报。"
        self.assertEqual(synthesize(example(), replace_requirement(text), Event())[0]["detail"]["deadline"], text)

    def test_prohibition_cannot_be_reversed(self):
        case = example([("业务部门不得保管档案。", "不得保管档案", "", "")])
        def flip(stage, rows):
            if stage == "synthesis":
                rows[0]["detail"]["content"] = "业务部门应当保管档案。"
            return rows
        with self.assertRaises(UserError):
            synthesize(case, FakeAI(flip), Event())

    def test_cancel_before_and_after_request(self):
        stop, provider = Event(), FakeAI()
        with self.assertRaises(UserError):
            synthesize(example(), provider, stop, lambda msg: stop.set())
        self.assertFalse(provider.requests)
        stop.clear()

        def interrupt(stage, rows):
            stop.set()
            return rows

        provider = FakeAI(interrupt)
        with self.assertRaises(UserError):
            synthesize(example(), provider, stop)
        self.assertEqual(len(provider.requests), 1)


if __name__ == "__main__":
    unittest.main()
