"""Reconcile open work between assessments without overriding evidence or manual edits."""
import unittest
from copy import deepcopy
from workbench import planning,remediation,focus,projects,portfolio


def control():
    text="维修工单从验收日起保管五个月。"
    quote="维修工单自验收日起至少保管八个月。"
    risk=dict(usable=True,state="已纳入处罚趋势",source="离线用例",trendReason="个案",
              impactReason="工单缺失影响维修责任复查。",planBy="AI",needsReview=False,autoHeld=False,
              trend=dict(period={},current=dict(cases=1),previous=dict(cases=2)))
    row=dict(id="row1",title="维修工单保管",domain="车辆维保",code="source1",status="未满足",
             controlScope=dict(subject=["承运人"]),factIds=["warranty"],quotes=[quote],
             sourceRefs=[dict(sid="A")],policies=["P"],evidence=[dict(policy="P",sid="a",quote=text)],conflictQuote=text,
             gap="工单保管期五个月，低于八个月。",current=text,requirement=quote,advice="工单至少保管八个月。",
             level="高",risk=risk,actions=[action("制度")])
    return row


def action(d):
    return dict(title="更新维修工单"+d,owner="保障部",dimension=d,days=12,covers=["row1"],
                next="调整"+d+"中的工单保管期。",acceptance=d+"显示工单至少保管八个月。",evidence="核对工单与试运行记录。")


def dependent(a):
    b=deepcopy(a)
    quote="保修中止不得缩短原定保管期。"
    b.update(id="row2",title="保修中止",quotes=[quote],factIds=["suspension"],requirement=quote,
             gap="中止后按原定五个月工单保管期执行，仍低于八个月。")
    b["evidence"].append(dict(policy="P",sid="b",quote="保修中止仍须保管至正常保管期届满。"))
    return b


def build():
    project=projects.new_project(projects.project_fields(dict(title="检修",business="运输")),standard=False)
    batch=dict(id="b1",title="运输保障约定",created="2025-01-15",external="ext",version="1",
               project=project["id"],rows=[control()],policies=[dict(id="P",version="1",department="保障部")],
               controlReview="test",riskConfig=dict(model="offline"))
    st=dict(files={},projects={project["id"]:project},matrixTasks={},matrix={"b1":batch})
    return st,batch,project


def next_batch(st,batch):
    fresh=deepcopy(batch)
    fresh.update(id="b2",created="2025-01-16")
    fresh["rows"][0]["actions"][0].update(next="修订维修工单对应段落并注明起算日。",acceptance="验收起工单保管期不少于八个月。")
    fresh["rows"][0]["actions"].append(action("流程"))
    st["matrix"][fresh["id"]]=fresh
    return fresh


class SharedRoot(unittest.TestCase):
    def test_summary_counts_independent_work_and_distinct_cases(self):
        st,b,_=build()
        b["rows"].append(dependent(b["rows"][0]))
        for row,ids in zip(b["rows"],(["c1","c2"],["c2"])):
            row["risk"]["trend"]["current"].update(cases=len(ids),caseIds=ids)
        focus.prioritize(b,b["rows"],None,None,lambda _:None)
        info=portfolio.execution(st,b,[])
        self.assertEqual((info["checks"],info["reviewed"],info["matched"],info["distinctCurrentCases"]),(2,1,1,2))

    def test_referenced_standard_gives_one_parent_with_both_citations(self):
        st,b,p=build()
        a=b["rows"][0]
        sub=dependent(a)
        self.assertTrue(planning.inherited_limit(a,sub))
        self.assertTrue(planning.inherited_limit(sub,a))
        b["rows"]=[sub,a]
        chosen=focus.prioritize(b,b["rows"],None,None,lambda _:None)
        self.assertEqual([x["id"] for x in chosen],["row1"])
        self.assertEqual(b["focusSummary"]["mergedCount"],1)
        self.assertEqual(a["focus"]["members"],["row2"])
        self.assertEqual(len(sub["evidence"]),2)
        self.assertEqual(remediation.attach(st,b),1)
        self.assertEqual(p["work"][0]["source"]["related"],["row2"])

    def test_distinct_controls_never_merge_by_penalty_or_value_alone(self):
        a=control()
        for edit in (dict(sourceRefs=[dict(sid="other")]),dict(policies=["Q"]),
                     dict(requirement="保修中止后应另外保管八个月。"),
                     dict(gap="保管期五个月，低于八个月，另外缺少交接记录。"),
                     dict(controlScope=dict(subject=["监管人"])),
                     dict(conflictQuote="另一项不同工单约定也为五个月。")):
            with self.subTest(fields=list(edit)):
                self.assertFalse(planning.inherited_limit(a,dict(dependent(a),**edit)))
        other=dependent(a)
        other["evidence"][-1]["quote"]="保修中止后可以立即删除维修工单。"
        self.assertFalse(planning.inherited_limit(a,other))

    def test_unchanged_primary_can_be_reused_after_adding_secondary_confirmation(self):
        st,b,p=build()
        self.assertEqual(remediation.attach(st,b),1)
        b2=next_batch(st,b)
        b2["rows"].append(dependent(b2["rows"][0]))
        focus.prioritize(b2,b2["rows"],None,None,lambda _:None)
        self.assertEqual(remediation.attach(st,b2),1)
        self.assertEqual(len(p["work"]),2)
        self.assertEqual(p["work"][0]["source"]["related"],["row2"])
        self.assertEqual(remediation.attach(st,b2),0)


class Reconciliation(unittest.TestCase):
    def test_dimension_removed_by_new_plan_is_kept_with_explanation(self):
        st,b,p=build()
        b["rows"][0]["actions"].append(action("流程"))
        self.assertEqual(remediation.attach(st,b),2)
        b["rows"][0]["actions"].pop()
        saved=deepcopy(st)
        self.assertIn(p["work"][1]["code"],remediation.task_notes(st,b)["row1"])
        self.assertEqual(st,saved)

    def test_new_dimension_keeps_identifier_and_original_due_date(self):
        st,b,p=build()
        self.assertEqual(remediation.attach(st,b),1)
        old=p["work"][0]
        old["due"]="2025-01-18"
        before=deepcopy(old)
        b2=next_batch(st,b)
        self.assertEqual(remediation.attach(st,b2),1)
        self.assertEqual(remediation.attach(st,b2),0)
        self.assertEqual([t["dimension"] for t in p["work"]],["制度","流程"])
        for k in ("due","id","code"):
            self.assertEqual(old[k],before[k])
        self.assertNotEqual(old["acceptance"],before["acceptance"])
        self.assertEqual(len(remediation.summaries(st,"b1","row1")),1)
        self.assertEqual(len(remediation.summaries(st,"b2","row1")),2)
        self.assertFalse(remediation.task_notes(st,b2))
        remediation.detach(st,b2)
        self.assertEqual(old["source"]["batch"],"b1")
        self.assertTrue(p["work"][1]["source"]["removed"])

    def test_evidence_and_manual_changes_are_protected_individually(self):
        for case in ({"proofIds":["d"]},{"history":[{"progress":0}]},{"status":"进行中","progress":40},
                     {"priorityEdited":True},{"origin":"手动派发"},{"validationHistory":[{}]},{"verification":{"verdict":"依据不足"}},{"note":"人工说明"}):
            with self.subTest(case=case):
                st,b,p=build()
                remediation.attach(st,b)
                old=p["work"][0]
                old.update(case)
                before=deepcopy(old)
                fresh=next_batch(st,b)
                self.assertEqual(remediation.attach(st,fresh),1)
                for k in before.keys()-{"source"}:
                    self.assertEqual(old[k],before[k])
                self.assertIn(old["code"],remediation.task_notes(st,fresh)["row1"])
                self.assertEqual(remediation.attach(st,fresh),0)

    def test_earlier_verified_result_cannot_validate_a_changed_acceptance(self):
        st,b,p=build()
        remediation.attach(st,b)
        t=p["work"][0]
        t.update(status="已完成",progress=100,verification=dict(verdict="通过"))
        previous=deepcopy(t)
        b2=next_batch(st,b)
        self.assertEqual(remediation.attach(st,b2),2)
        self.assertEqual(previous,t)
        self.assertFalse(any(remediation.verified(x) for x in remediation.summaries(st,"b2","row1")))

    def test_same_batch_repair_is_idempotent_and_respects_existing_edit(self):
        st,b,p=build()
        remediation.attach(st,b)
        p["work"][0].update(history=[{}],owner="人工指定")
        a=b["rows"][0]
        a["actions"].append(action("流程"))
        self.assertIn("流程",remediation.task_notes(st,b)["row1"])
        self.assertEqual(remediation.attach(st,b),1)
        self.assertEqual(remediation.attach(st,b),0)
        a["actions"].append(action("系统"))
        self.assertEqual(remediation.sync_risk(st,b,True),1)
        self.assertEqual(remediation.sync_risk(st,b,True),0)
        self.assertEqual(len(p["work"]),3)
        self.assertEqual(p["work"][0]["owner"],"人工指定")
        self.assertEqual(len(remediation.summaries(st,b["id"],"row1")),3)

    def test_versions_separate_and_history_overlap_is_a_read_only_notice(self):
        st,b,p=build()
        remediation.attach(st,b)
        other=next_batch(st,b)
        other["rows"][0]["factIds"]=["repartition"]
        self.assertEqual(remediation.attach(st,other),2)
        before=deepcopy(st)
        self.assertIn("T-001",remediation.task_notes(st,other)["row1"])
        self.assertEqual(before,st)
        other["version"]="2"
        self.assertFalse(remediation.task_notes(st,other))
