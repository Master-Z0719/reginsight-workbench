from copy import deepcopy
import base64
from unittest.mock import patch

from workbench import remediation as rm, resolutions
from workbench.studio import Studio
from workbench.tests.test_studio import Base, upload
from workbench.tests.test_reused_plans import build, next_batch
from workbench.util import UserError
from workbench.ocr import recognize, _ordered_text


class Actions(Base):
    def setUp(self):
        super().setUp()
        st,b,p = build()
        st["cases"] = {}
        rm.attach(st,b)
        t = p["work"][0]
        # Two distinct saved tasks for a single obligation in successive reviews.
        b2 = next_batch(st,b)
        fresh = rm._create(st,p,b2,b2["rows"][0],b2["rows"][0]["actions"][0],"AI规划",None)
        st["matrixTasks"][b2["id"]] = {"row1":[dict(project=p["id"],id=fresh["id"])]}
        self.pid,self.old,self.target = p["id"],t["id"],fresh["id"]
        with self.s.store.mutate() as state:
            state.update(st)

    def project(self):
        return self.api("project",dict(id=self.pid))

    def resolve(self,kind,**opts):
        row = dict(task=self.old,kind=kind,reviewer="核对岗",reason="核对相同义务和材料")
        if kind=="merge":
            row["target"] = self.target
        body = dict(project=self.pid,rev=self.project()["rev"],confirm=True,decisions=[row])
        return self.api("resolve-tasks",dict(body,**opts))

    def test_proposal_never_writes_and_acceptance_is_reversible(self):
        before = deepcopy(self.s.store.state)
        original = self.project()["work"][0]
        self.assertEqual(original["taskReview"]["suggestion"],self.target)
        self.assertEqual(before,self.s.store.state)
        self.resolve("merge",suggested=True)
        p = self.project()
        closed = p["work"][0]
        self.assertEqual(closed["taskReview"]["kind"],"closed")
        self.assertEqual(p["metrics"]["total"],1)
        self.assertEqual(p["metrics"]["remaining"],1)
        self.assertFalse(rm.verified(closed))
        self.assertEqual(closed["status"],original["status"])
        self.assertEqual(closed["source"],original["source"])
        self.assertEqual(closed["resolution"]["target"],self.target)
        linked = rm.summaries(self.s.store.state,"b1","row1")
        self.assertEqual(linked[0]["status"],"已归并")
        self.assertEqual(linked[0]["targetCode"],p["work"][1]["code"])
        self.assertEqual(rm.stage(linked),"已处理")
        self.assertEqual(rm.stage(linked+rm.summaries(self.s.store.state,"b2","row1")),"待执行")
        self.assertEqual(self.s.store.state["projects"][self.pid]["work"][1],before["projects"][self.pid]["work"][1])
        self.assertEqual(Studio(self.path).route("project",dict(id=self.pid))["work"][0]["taskReview"]["kind"],"closed")
        with self.assertRaises(UserError):
            self.proof("不能写入")
        self.resolve("undo")
        old = self.project()["work"][0]
        self.assertEqual(old["taskReview"]["kind"],"history")
        self.assertNotIn("resolution",old)
        self.assertEqual(rm.summaries(self.s.store.state,"b1","row1")[0]["status"],original["status"])
        self.assertEqual([a["kind"] for a in old["resolutionLog"]],["merge","undo"])

    def test_held_archived_and_resumed_groups(self):
        self.resolve("defer")
        self.assertEqual(self.project()["work"][0]["taskReview"]["kind"],"review")
        self.resolve("archive")
        self.assertEqual(self.project()["work"][0]["taskReview"]["kind"],"closed")
        self.resolve("undo")
        self.resolve("resume")
        self.assertEqual(self.project()["metrics"]["total"],2)
        self.assertNotIn("taskReview",self.project()["work"][0])

    def test_changed_basis_reopens_for_review(self):
        self.resolve("merge")
        with self.s.store.mutate() as st:
            st["matrix"]["b2"]["rows"][0]["unavailable"]=True
        result = self.project()["work"][0]["taskReview"]
        self.assertTrue(result["stale"])
        self.assertEqual(rm.summaries(self.s.store.state,"b1","row1")[0]["status"],"待核对")
        self.assertEqual(result["kind"],"review")

    def test_refuse_unrelated_and_stale_confirmation(self):
        with self.assertRaises(UserError):
            self.resolve("merge",confirm=False)
        with self.assertRaises(UserError):
            self.resolve("merge",rev=0)
        with self.s.store.mutate() as st:
            st["projects"][self.pid]["work"][1]["dimension"]="系统"
        self.assertNotIn("suggestion",self.project()["work"][0]["taskReview"])
        with self.assertRaises(UserError):
            self.resolve("merge",suggested=True)
        with self.s.store.mutate() as st:
            st["matrix"]["b2"]["rows"][0].update(factIds=["else"],quotes=["另一要求"])
        with self.assertRaises(UserError):
            self.resolve("merge")

    def test_batch_is_atomic(self):
        row = dict(kind="merge",task=self.old,target=self.target,reason="核对",reviewer="核查")
        for rows in ([row,row], [row,dict(row,task="missing")]):
            original = deepcopy(self.s.store.state)
            with self.assertRaises(UserError):
                self.resolve("merge",decisions=rows)
            self.assertEqual(original,self.s.store.state)

    def proof(self,title,task=None,**options):
        return self.api("intake",dict(module="tasks",project=self.pid,task=task or self.old,
                          files=[upload(title,"本次记录仅用于独立测试，已完成参数核对。")],confirm=True,**options))[0]["id"]

    def test_proof_selection_is_scoped_and_not_automatic(self):
        first = self.proof("原记录")
        second = self.proof("补充证明")
        self.assertEqual(self.project()["work"][0]["proofIds"],[second])
        third = self.proof("第二份附件",carryProofs=[first],proofRev=self.project()["rev"])
        self.assertEqual(self.project()["work"][0]["proofIds"],[first,third])
        actual, docs = rm.verification_input(self.s.store.state,self.pid,self.old)
        self.assertEqual([d["id"] for d in docs],[first,third])
        other = self.proof("另一项的记录",task=self.target)
        before = deepcopy(self.s.store.state)
        for kwargs in (dict(carryProofs=[other],proofRev=self.project()["rev"]),
                       dict(carryProofs=[first],proofRev=0),dict(carryProofs=[first,first],proofRev=self.project()["rev"])):
            with self.assertRaises(UserError):
                self.proof("越界",**kwargs)
        self.assertEqual(before,self.s.store.state)

    def test_ocr_preview_orders_columns_and_does_not_persist(self):
        data=base64.b64encode(b"\x89PNG\r\n\x1a\n"+"预览".encode()).decode()
        payload=dict(lines=[dict(text="第 二 行",x=0,mid=40,height=12),dict(text="06-01",x=170,mid=13,height=12),
                            dict(text="第 一 行",x=2,mid=14,height=12)],language="zh-Hans-CN")
        with patch("workbench.ocr._decode",return_value=payload):
            response=self.api("recognize-proof",dict(file=data))
            self.assertEqual(response["text"],"第一行　06-01\n第二行")
            self.assertFalse(self.s.store.state["files"])
        for file in ("", "bad",base64.b64encode(b"plain text").decode()):
            with self.assertRaises(UserError):
                recognize(dict(file=file))
