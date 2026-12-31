"""Exercise public routes using an ephemeral studio, never an external service or a persistent user file."""
from __future__ import annotations

from io import BytesIO
from zipfile import ZipFile
import unittest

from workbench.tests import test_portfolio as base
from workbench import portfolio, registry
from workbench.studio import Studio


class StructuredModel(base.PolicyModel):
    def response(self, packet):
        data=packet["input"]
        stage=data.get("stage","")
        if stage=="policy-compare":
            policies=data["policies"]
            p=policies[0]
            part=p["parts"][0]
            rows=[]
            for g in data["groups"]:
                checks=[]
                for f in g["facts"]:
                    idx=next(k for k in range(1,5) if f"第{k}类" in f["quote"])
                    judgement=["满足","部分满足","未满足","待补证"][idx-1]
                    draft=p["eligible"]!="现行"
                    if idx==4 and draft:
                        judgement="依据不足"
                    checks.append(dict(ids=[f["id"]],label=f"保管第{idx}类记录",status=judgement,
                                       current="按类型保管记录。",reason="覆盖范围取自登记规程。",
                                       gap=f"第{idx}类业务的办理记录缺少留存安排。" if idx in (2,3) else "",
                                       level="中",advice="按业务类型明确留存要求。" if idx in (2,3) else "",
                                       evidence=[dict(policy=p["id"],sid=part["sid"])] if idx!=4 else [],
                                       conflictQuote=part["text"] if idx==3 else "",basisQuote=f["quote"]))
                rows.append(dict(code=g["code"],checks=checks))
            return dict(rows=rows)
        if stage=="trend-plan" and not getattr(self,"omit_plans",False):
            return dict(rows=[dict(id=r["id"],advice="补录缺失的分类保管规则。",
                         actions=[dict(dimension="制度",title="修订分类保管规则",
                         owner=next(iter(r["departments"]),"业务主管部门"),days=7,
                         targetQuote=r["gap"],next="把分类留存要求纳入保管制度。",
                         acceptance="保存的每笔记录均可按业务类型检索并调阅。",
                         evidence="生效制度与按业务类型检索的调阅记录。")]) for r in data["rows"]])
        if stage.startswith("trend-"):
            return dict(rows=[])
        return super().response(packet)


def setup():
    fixture=base.PortfolioFlow()
    fixture.setUp()
    fixture.s.area="trend"
    fixture.ai=fixture.s.provider=StructuredModel()
    live=fixture.upload("分类","现行")
    draft=fixture.upload("另行","草案")
    return fixture,live,draft


class StudioChecks(unittest.TestCase):
    def setUp(self):
        self.fixture,self.live,self.draft=setup()
        self.addCleanup(self.fixture.doCleanups)

    def test_local_binding_is_persisted_and_unfinished_rows_agree_across_exports(self):
        from workbench.assistant import matrix_knowledge
        f=self.fixture
        original=f.ai.response
        def simulate(packet):
            reply=original(packet)
            data=packet["input"]
            if data["stage"]=="trend-plan":
                for value in reply["rows"]:
                    for action in value["actions"]:
                        action.pop("targetQuote",None)
                        action.update(covers=[value["id"]])
            if data["stage"]=="policy-compare" and data["phase"]=="review":
                for row in reply["rows"]:
                    row["checks"]=[c for c in row["checks"] if c["status"]!="满足"]
            return reply
        f.ai.response=simulate
        view=f.match([self.live])
        self.assertEqual((view["execution"]["held"],view["execution"]["failed"],view["execution"]["tasks"]),(1,1,2))
        reopened=Studio(f.tmp.name,area="trend")
        saved=reopened.store.state["matrix"][view["id"]]
        for r in saved["rows"]:
            if r["status"] in portfolio.GAPS:
                self.assertEqual(r["actions"][0]["targetQuote"],r["gap"])
                self.assertEqual(r["actions"][0]["covers"],[r["id"]])
        self.assertEqual(portfolio.inventory(reopened.store.state)["batches"][0]["pending"],1)
        context=list(matrix_knowledge(view))
        self.assertEqual(sum("复核未完成" in text for _,text in context),1)
        with ZipFile(BytesIO(registry.batch_export(reopened.store, {"ids":[f.ext]}))) as z:
            html="".join(z.read(k).decode("utf8") for k in z.namelist())
        self.assertIn("复核未完成 1 项",html)
        self.assertIn("待补证 1 项",html)
        self.assertNotIn("targetQuote",html)

    def test_whole_flow_catalog_export_reopen_and_reuse(self):
        f=self.fixture
        batch=f.match([self.live,self.draft])
        self.assertFalse(batch["outdated"])
        self.assertTrue(batch["controlReview"])
        self.assertEqual(len(batch["rows"]),4)
        self.assertEqual(batch["coverageRate"],25.0)
        self.assertEqual(batch["inclusiveRate"],50.0)
        self.assertEqual(batch["execution"]["current"],1)
        self.assertEqual(batch["execution"]["held"],1)
        self.assertEqual(batch["execution"]["reviewed"],2)
        self.assertEqual(batch["execution"]["matched"],0)
        self.assertEqual(batch["execution"]["tasks"],2)
        self.assertEqual(len(batch["sourceIndex"]),4)
        self.assertTrue(all(b["sid"] in batch["sourceIndex"] for r in batch["rows"] for b in r["sourceRefs"]))
        self.assertFalse(batch["rows"][-1]["tasks"])
        self.assertFalse(batch["rows"][0]["tasks"])
        for item in f.ai.requests:
            data=item["input"]
            if data["stage"]=="policy-compare":
                self.assertEqual([d["id"] for d in data["policies"]],[self.live])
            if data["stage"].startswith("trend-"):
                self.assertTrue(all(d["id"] in {batch["rows"][i]["id"] for i in (1,2)} for d in data["rows"]))
        count=len(f.ai.requests)
        self.assertEqual(f.match([self.live,self.draft])["id"], batch["id"])
        self.assertEqual(len(f.ai.requests),count)
        cat=batch["catalog"][0]["code"]
        self.assertEqual(len(batch["catalogResults"][cat]),4)
        with ZipFile(BytesIO(registry.batch_export(f.s.store, {"ids":[f.ext]}))) as z:
            html="".join(z.read(k).decode("utf8") for k in z.namelist())
        for r in batch["rows"]:
            self.assertIn(r["id"],html)
        new=f.match([self.live,self.draft],redo=True)
        self.assertNotEqual(new["id"],batch["id"])
        self.assertEqual([[t["id"] for t in r["tasks"]] for r in new["rows"]],
                         [[t["id"] for t in r["tasks"]] for r in batch["rows"]])
        reopened=Studio(f.tmp.name,area="trend")
        self.assertFalse(portfolio.detail(reopened.store.state,batch["id"])["outdated"])
        inventory=portfolio.inventory(reopened.store.state)
        self.assertEqual(inventory["stats"]["rate"],batch["coverageRate"])
        self.assertEqual(inventory["stats"]["inclusiveRate"],batch["inclusiveRate"])
        self.assertEqual(inventory["batches"][0]["execution"]["checks"],4)
        self.assertEqual(next(p for p in inventory["rows"] if p["id"]==self.draft)["matched"],0)

    def test_invalid_plans_are_held_without_losing_the_underlying_gaps(self):
        f=self.fixture
        f.ai.omit_plans=True
        b=f.match([self.live,self.draft])
        self.assertEqual(b["execution"]["reviewed"],2)
        self.assertEqual(b["execution"]["tasks"],0)
        self.assertEqual(b["execution"]["planPending"],2)
        self.assertEqual(b["focusSummary"]["reviewCount"],2)
        for row in b["rows"][1:3]:
            self.assertTrue(row["risk"]["planIssue"])
            self.assertTrue(row["advice"])
            self.assertEqual(row["focus"]["kind"],"review")
        self.assertEqual(f.s.route("matrix-plan",dict(id=b["id"],rev=b["rev"]))["created"],0)

    def test_no_eligible_versions_keep_text_boundaries(self):
        f=self.fixture
        b=f.match([self.draft])
        self.assertTrue(b["textOnly"])
        self.assertFalse(b.get("riskConfig"))
        self.assertEqual(b["execution"]["mode"],"仅文本对照")
        self.assertIn("未执行处罚研判",b["execution"]["risk"])
        self.assertEqual(b["execution"]["tasks"],0)
        self.assertFalse(any(p["input"]["stage"].startswith("trend-") for p in f.ai.requests))
        self.assertEqual(b["textGaps"],2)
        self.assertEqual(portfolio.inventory(f.s.store.state)["stats"]["textTotal"],4)
        self.assertEqual(len(b["catalogResults"][b["catalog"][0]["code"]]),4)
