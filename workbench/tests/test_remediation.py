"""Run alongside the desktop test fixtures, in isolated workspaces with no network."""
import unittest
from workbench import portfolio
from workbench.studio import Studio
from workbench.tests import test_portfolio as old
from workbench.util import UserError


def actions():
    return [dict(dimension="制度", title="补充归档范围", next="新增第三类归档要求",
                 acceptance="制度明确第三类归档", evidence="正式文件", days=3, owner="合规部"),
            dict(dimension="系统", title="配置归档范围", next="启用第三类归档",
                 acceptance="已启用第三类归档", evidence="上线记录", days=4, owner="技术部")]


class Automation(unittest.TestCase):
    wait = old.PortfolioFlow.wait
    upload = old.PortfolioFlow.upload
    job = old.PortfolioFlow.job
    match = old.PortfolioFlow.match

    def setUp(self):
        old.PortfolioFlow.setUp(self)
        self.pid = self.upload("一")
        self.with_actions = True
        self.bad_quote = False
        response = self.ai.response

        def answer(req):
            i = req["input"]
            if i.get("stage") == "task-verify":
                d = i["docs"][0]
                part = d["parts"][0]
                return dict(verdict="通过", docId=d["id"], sid=part["sid"], reason="已覆盖第三类",
                            quote="不存在的验收原文" if self.bad_quote else part["text"])
            if i.get("stage") == "task-plan":
                return dict(rows=[dict(id=r["id"], actions=actions()) for r in i["rows"]])
            r = response(req)
            if i.get("stage") == "policy-compare" and self.with_actions:
                for row in r["rows"]:
                    row["actions"] = actions() + [actions()[0], {}, None]
            return r

        self.ai.response = answer

    def detail(self, batch):
        return self.s.route("matrix-detail", dict(id=batch["id"]))

    def evidence(self, task, version, status="现行"):
        doc = dict(title="验收记录", version=version, status=status,
                   text="本制度正式发布，自即日起业务部应当归档第三类办理记录。第三类归档功能已启用并验证。")
        doc["digest"] = self.s.route("parse", doc)["digest"]
        response = self.s.route("intake", dict(module="tasks", project=task["project"], task=task["id"],
                                                files=[doc], verify=True, confirm=True, **self.auth))
        self.wait()
        self.assertEqual(self.s.route("progress", response["verifyJob"])["state"], "done")
        return response["docs"][0]["id"]

    def test_auto(self):
        from workbench.assistant import project_knowledge, selected_scope, matrix_knowledge
        batch = self.match([self.pid], autoTasks=True)
        row = batch["rows"][0]
        self.assertEqual([(t["code"],t["origin"]) for t in row["tasks"]], [("T-001","AI规划"),("T-002","AI规划")])
        self.assertEqual(len(self.ai.requests),2)
        self.assertEqual(self.match([self.pid], autoTasks=True)["id"], batch["id"])
        self.assertEqual(len(self.ai.requests),2)
        self.assertEqual(self.s.route("matrix-plan", batch)["created"],0)
        new = self.match([self.pid],redo=True,autoTasks=True)
        self.assertEqual([v["id"] for v in new["rows"][0]["tasks"]], [t["id"] for t in row["tasks"]])
        self.s.route("matrix-delete",dict(id=new["id"],rev=new["rev"],confirm=True))
        t = row["tasks"][0]
        project = self.s.route("project",dict(id=t["project"]))
        self.assertEqual(len(list(project_knowledge(project))),6 + len(project["work"]))
        selected=selected_scope(self.s.store,dict(module="gaps",ids=[batch["id"]]))[1]
        self.assertIn("T-001",str(list(matrix_knowledge(selected[0]["data"]))))
        stored = next(x for x in project["work"] if x["id"] == t["id"])
        self.assertEqual(stored["source"]["batch"],batch["id"])
        self.assertFalse(stored["source"]["removed"])
        self.assertEqual(stored["source"]["code"],row["code"])
        self.assertEqual(stored["source"]["row"],row["id"])
        with self.assertRaises(UserError):
            self.s.route("work-item", dict(stored, id=project["id"], rev=project["rev"],task=stored["id"],
                                            status="已完成",note="自行完成", progress=100))
        self.bad_quote = True
        self.evidence(t, "1")
        self.assertEqual(self.detail(batch)["rows"][0]["tasks"][0]["verification"]["verdict"],"依据不足")
        self.bad_quote = False
        self.evidence(t, "2", "草案")
        self.assertNotEqual(self.detail(batch)["rows"][0]["tasks"][0]["status"],"已完成")
        self.evidence(t, "3")
        self.assertEqual(self.detail(batch)["rows"][0]["tasks"][0]["status"],"已完成")
        self.assertNotEqual(self.detail(batch)["rows"][0]["remediation"],"已验证")
        ref = self.evidence(row["tasks"][1], "4")
        closed = self.detail(batch)
        self.assertEqual(closed["rows"][0]["remediation"],"已验证")
        self.assertEqual(closed["coverageRate"],batch["coverageRate"])
        report = self.s.route("matrix-report",dict(id=batch["id"]))
        self.assertIn("R-001 → G-001 → T-002",self.s.store.file(report["id"])["text"])
        self.s.route("delete",dict(type="file",id=ref,confirm=True))
        self.assertNotEqual(self.detail(batch)["rows"][0]["remediation"],"已验证")
        restored = Studio(self.tmp.name)
        self.assertEqual(restored.overview()["policies"]["batches"][0]["verifiedCount"],1)
        self.s.route("matrix-delete",dict(id=batch["id"],rev=batch["rev"],confirm=True))
        self.assertTrue(next(x for x in self.s.route("project",dict(id=t["project"]))["work"]
                             if x["id"]==t["id"])["source"]["removed"])

    def test_auto_queue(self):
        from threading import Event
        batch = self.match([self.pid],autoTasks=True)
        first,second = batch["rows"][0]["tasks"]
        sent, gate = Event(),Event()
        prior=self.ai.response
        def delayed(req):
            if req["input"]["stage"]=="task-verify":
                sent.set()
                gate.wait(4)
            return prior(req)
        self.ai.response=delayed
        def upload(t):
            d = dict(title="归档记录"+t["code"],version="1",status="现行",text="第三类业务归档功能正式启用，第三类记录按要求归档。")
            d["digest"]=self.s.route("parse",d)["digest"]
            return self.s.route("intake",dict(module="tasks",project=t["project"],task=t["id"],files=[d],
                                               verify=True,confirm=True,**self.auth))["verifyJob"]
        try:
            self.assertTrue(upload(first))
            self.assertTrue(sent.wait(2))
            self.assertTrue(upload(second))
        finally:
            gate.set()
        self.wait()
        self.assertEqual(self.detail(batch)["rows"][0]["remediation"],"已验证")

    def test_plan_and_scope(self):
        self.with_actions = False
        batch=self.match([self.pid], autoTasks=True)
        self.assertEqual(self.ai.requests[-1]["input"]["stage"],"task-plan")
        self.assertEqual(len(batch["rows"][0]["tasks"]),2)
        other = self.match([self.upload("二")], autoTasks=True)
        self.assertEqual(other["rows"][0]["tasks"][0]["code"],"T-003")
        with self.s.store.mutate() as st:
            del st["matrixTasks"][other["id"]]
            p=st["projects"][other["rows"][0]["tasks"][0]["project"]]
            p["work"]=[t for t in p["work"] if t.get("source",{}).get("batch")!=other["id"]]
        self.assertEqual(self.job(planBatch=other["id"])["created"],2)
        self.assertEqual(self.job(planBatch=other["id"])["created"],0)
        self.ai.status="满足"
        self.assertEqual(self.match([self.pid],redo=True, autoTasks=True)["rows"][0]["tasks"],[])
        self.ai.status="待补证"
        self.assertEqual(self.match([self.pid],redo=True, autoTasks=True)["rows"][0]["tasks"],[])
        text=self.match([self.upload("三","待核实")],autoTasks=True)
        self.assertFalse(text["rows"][0]["tasks"])
        with self.assertRaises(UserError):
            self.s.route("matrix-plan",text)

    def test_old_and_reorder(self):
        batch=self.match([self.pid])
        t=batch["rows"][0]["tasks"][0]
        with self.s.store.mutate() as st:
            st["matrixTasks"][batch["id"]]["G-001"] = dict(id=t["id"],project=t["project"])
            saved=next(x for x in st["projects"][t["project"]]["work"] if x["id"]==t["id"])
            saved.pop("source")
            saved["code"]="TASK-037"
        restored=Studio(self.tmp.name)
        project=restored.route("project",dict(id=t["project"]))
        upgraded=next(x for x in project["work"] if x["id"]==t["id"])
        self.assertEqual(upgraded["legacyCode"],"TASK-037")
        self.assertEqual(upgraded["source"]["row"],"G-001")
        g=dict(code="R-037",title="归档",tags=[],facts=[],requirement="保存")
        self.assertEqual(portfolio._row(2,g,{},[])["id"],"G-037")
