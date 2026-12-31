"""完全离线的模型替身和本机 HTTP 测试，不依赖用户账号。"""

import json
import time
from contextlib import closing
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread

from workbench.server import Server
from workbench.studio import Studio
from workbench.tests.test_studio import ORG, POLICY, RULE, TITLE, Base, point
from workbench.util import UserError


def start_server(t, srv):
    worker = Thread(target=srv.serve_forever, kwargs=dict(poll_interval=0.03), daemon=True)
    worker.start()

    def finish():
        srv.shutdown()
        worker.join(2)
        srv.server_close()

    t.addCleanup(finish)


def response(payload, behavior):
    if "hello" in payload:
        return {"ok": True}
    if "question" in payload:
        docs = payload["evidence"]
        if not docs:
            return dict(answer="当前没有客户材料，只能解释如何操作。", citations=[], action="none")
        if behavior == "unsupported":
            return dict(answer="不应视为事实", citations=[], unsupported=True)
        s = docs[0]
        eid = s["eid"]
        quote = s["text"][:55]
        if behavior == "wrong":
            quote = "这段引文未来自所选文件。"
        if behavior == "tag":
            eid = "S999"
        return dict(
            answer="请复核原文 [" + eid + "]", citations=[dict(eid=eid, quote=quote)], action="none"
        )
    rows = []
    for i, r in enumerate(payload["rows"]):
        if "sid" in r:
            if behavior == "omit" and i == 1:
                continue
            q = r["text"]
            rows.append(
                dict(
                    sid=r["sid"],
                    scope="适用",
                    reason="示例要求",
                    items=[
                        dict(
                            subject="贷款人",
                            task=q,
                            quote=q,
                            tags=["业务"],
                            intent="核对业务风险",
                            operation="复核材料",
                            inspection="检查业务记录",
                            risk="缺少核对记录",
                        )
                    ],
                )
            )
        else:
            ev = next(iter(r["evidence"]), {})
            rows.append(
                dict(
                    rid=r["rid"],
                    status="待复核" if ev else "待补证",
                    eid=ev.get("eid", ""),
                    quote=ev.get("text", ""),
                    reason="请复查支持原文",
                    action="核实原文",
                )
            )
    return {"rows": rows}


class ModelStub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n))
        data = json.loads(body["messages"][1]["content"])
        self.server.calls.append((self.path, data))
        self.server.started.set()
        self.server.go.wait(4)
        if self.server.behavior == "plain":
            text = "请于明日完成登记。" if not data.get("history") else "Please register tomorrow."
        else:
            text = json.dumps(response(data, self.server.behavior), ensure_ascii=False)
        out = json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": text}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


class Model(Base):
    def setUp(self):
        super().setUp()
        from unittest.mock import patch
        self.stub = ThreadingHTTPServer(("127.0.0.1", 0), ModelStub)
        # Use the real hosted provider validation and route only this test's
        # outbound requests to an isolated in-process test HTTP server.
        def sandbox_client(host, port, timeout):
            self.assertEqual(host, "api.deepseek.com")
            self.assertIn(port, (None, 443))
            return HTTPConnection("127.0.0.1", self.stub.server_port, timeout=timeout)
        client = patch("workbench.inference.HTTPSConnection", sandbox_client)
        client.start()
        self.addCleanup(client.stop)
        self.stub.calls = []
        self.stub.behavior = ""
        self.stub.started = Event()
        self.stub.go = Event()
        self.stub.go.set()
        start_server(self, self.stub)
        self.addCleanup(self.stub.go.set)
        self.cfg = self.api(
            "model",
            dict(
                base="https://api.deepseek.com/v1",
                model="test-model",
                key="test-only-no-value",
            ),
        )

    def plan(self, k="external", **kwargs):
        return self.api(
            "ask",
            dict(
                module=k,
                mode="ai",
                generation=self.cfg["generation"],
                question="这项需要如何核实",
                **kwargs,
            ),
        )

    def wait_for(self, job):
        end = time.monotonic() + 8
        while time.monotonic() < end:
            r = self.api("progress", {"job": job["job"]})
            if r["state"] != "running":
                return r
            time.sleep(0.01)
        self.fail("离线模型没有确认完毕")

    def sent(self, plan, status="done"):
        outcome = self.wait_for(self.api("run", dict(plan=plan["plan"], consent=True)))
        self.assertEqual(outcome["state"], status, outcome["message"])
        return outcome

    def test_cloud_model_destination_stays_restricted(self):
        for url in ("https://other.invalid", "http://localhost:1234", "http://api.deepseek.com"):
            with self.assertRaises(UserError):
                self.api("model",dict(base=url, model="test", key="test-only-no-value"))
        self.assertEqual(self.stub.calls, [])

    def test_no_key_echo_or_network_before_confirmation(self):
        a, b = self.files()
        self.assertFalse(self.stub.calls)
        q = self.plan(ids=[a["id"]])
        snippet = json.dumps([self.s.overview(), q], ensure_ascii=False)
        self.assertNotIn("test-only-no-value", snippet)
        self.assertNotIn("业务岗", json.dumps(q, ensure_ascii=False))
        self.assertNotIn("个人贷款管理办法", json.dumps(q, ensure_ascii=False))
        with self.assertRaises(UserError):
            self.api("run", dict(plan=q["plan"]))
        self.assertFalse(self.stub.calls)
        answer = self.api("answer", dict(id=self.sent(q)["id"]))
        self.assertEqual(answer["citations"][0]["ref"], a["id"])
        self.assertEqual(self.stub.calls, [("/v1/chat/completions", q["preview"][0]["input"])])
        with self.assertRaises(UserError):
            self.api("run", dict(plan=q["plan"], consent=True))
        self.assertFalse(Studio(self.path).config()["configured"])

    def test_all_six_grounded(self):
        for k in ("external", "internal", "penalty", "gaps", "tasks", "outputs"):
            d = self.add(k, TITLE + "测试", RULE)
            q = self.plan(k, ids=[d["id"]])
            a = self.api("answer", dict(id=self.sent(q)["id"]))
            self.assertEqual(a["citations"][0]["ref"], d["id"])
            self.assertEqual(a["module"], k)
            self.assertTrue(a["citations"][0]["quote"] in RULE)

    def test_general_consultation_sends_no_files(self):
        self.files()
        p = self.plan("home", general=True)
        self.assertEqual(p["amount"], 0)
        job = self.sent(p)
        old = self.api("answer", dict(id=job["id"]))
        self.assertNotIn(TITLE, json.dumps(self.stub.calls, ensure_ascii=False))
        self.assertFalse(old["citations"])
        with self.assertRaises(UserError):
            self.plan("home", general=True, ids=[self.s.store.docs()[0]["id"]])

    def test_non_json_free_discussion_and_translation_follow_up(self):
        self.files()
        self.stub.behavior = "plain"
        self.cfg = self.api("model", dict(base="https://api.deepseek.com/v1",
                                          model="test-model", key="test-only-no-value", json_mode=False))
        body = dict(module="home", general=True, mode="ai", generation=self.cfg["generation"])
        request = "把「明天去登记」改成正式通知"
        first = self.sent(self.api("ask", dict(body, question=request)))
        follow = dict(body, question="换成英语，短一点", parent=first["id"])
        second = self.sent(self.api("ask", follow))
        answer = self.api("answer", dict(id=second["id"]))
        self.assertEqual(answer["answer"], "Please register tomorrow.")
        self.assertEqual(self.stub.calls[0][1], dict(question=request, history=[]))
        self.assertEqual(self.stub.calls[1][1], dict(question=follow["question"], history=[
            dict(question=request, reply="请于明日完成登记。")]))
        self.assertFalse(answer["citations"])
        self.sent(self.plan(), "failed")  # No plain-text bypass for questions about records.

    def test_default_model_can_discuss_freely_while_document_questions_stay_verified(self):
        self.files()
        self.stub.behavior = "plain"
        request = "把「明天去登记」改成正式通知"
        args = dict(module="tasks",general=True,quickLookup=True,plainDiscussion=True,
                    mode="ai",generation=self.cfg["generation"])
        first = self.sent(self.api("ask",dict(args,question=request)))
        second = self.sent(self.api("ask",dict(args,question="换成英文",parent=first["id"])))
        self.assertEqual(self.api("answer",dict(id=second["id"]))["answer"],"Please register tomorrow.")
        self.assertEqual(self.stub.calls[0][1],dict(question=request,history=[]))
        self.assertEqual(self.stub.calls[1][1]["history"],[dict(question=request,reply="请于明日完成登记。")])
        self.sent(self.plan(plainDiscussion=True),"failed")
        self.assertIn("evidence",self.stub.calls[-1][1])

    def test_wrong_quote_or_citation_rejected(self):
        self.add("external", TITLE, RULE)
        for v in ("wrong", "tag"):
            self.stub.behavior = v
            self.sent(self.plan(), "failed")
            self.assertFalse(self.s.overview()["questions"])
        self.stub.behavior = "unsupported"
        q = self.sent(self.plan())
        a = self.api("answer", dict(id=q["id"]))
        self.assertIn("不足以支持", a["answer"])
        self.assertNotIn("不应视为事实", a["answer"])

    def test_plan_lifetime_and_ping(self):
        self.files()
        p = self.plan()
        with self.assertRaises(UserError):
            self.api("ping", dict(generation=self.cfg["generation"]))
        self.assertFalse(self.stub.calls)
        self.api("ping", dict(consent=True, generation=self.cfg["generation"]))
        self.assertEqual(self.stub.calls[0][1], {"hello": "test"})
        self.api("clear-model", {})
        with self.assertRaises(UserError):
            self.api("run", dict(consent=True, plan=p["plan"]))
        self.assertEqual(len(self.stub.calls), 1)

    def test_cancel_stops_remaining_batches(self):
        d = self.add(
            "internal", ORG, "\n".join("第" + str(i) + "条 受理岗应核对本人资料。" for i in range(1, 20))
        )
        p = self.plan("internal", deep=True, ids=[d["id"]])
        self.assertGreater(len(p["preview"]), 1)
        self.stub.go.clear()
        job = self.api("run", dict(plan=p["plan"], consent=True))
        self.assertTrue(self.stub.started.wait(3))
        self.api("cancel", dict(job=job["job"]))
        self.stub.go.set()
        self.assertEqual(self.wait_for(job)["state"], "failed")
        self.assertFalse(self.s.overview()["questions"])
        self.assertEqual(len(self.stub.calls), 1)

    def test_deep_review_and_retrieval_differ(self):
        d = self.add(
            "internal", ORG, "\n".join("第" + str(i) + "条 审核岗应核对客户资料。" for i in range(1, 20))
        )
        search = self.plan("internal")
        self.assertLessEqual(search["amount"], 14)
        p = self.plan("internal", deep=True, ids=[d["id"]])
        self.assertEqual(p["amount"], 19)
        self.assertEqual(sum(len(x["input"]["evidence"]) for x in p["preview"]), 19)
        a = self.api("answer", dict(id=self.sent(p)["id"]))
        self.assertEqual(len(self.stub.calls), 3)
        self.assertIn("19 段", a["notice"])

    def test_ai_compare_and_trace(self):
        a, b = self.files()
        p = self.api(
            "extract",
            dict(
                ticket=self.offer()["ticket"],
                mode="ai",
                generation=self.cfg["generation"],
                documents=[a["id"]],
            ),
        )
        self.assertEqual(p["amount"], 3)
        self.assertNotIn("业务岗", json.dumps(p, ensure_ascii=False))
        job = self.sent(p)
        c = self.api("case", dict(id=job["id"]))
        self.assertEqual(c["trace"]["extract"]["submitted"], 3)
        self.assertEqual(c["mode"], "ai")
        cmp = self.api(
            "compare", dict(point(c), mode="ai", generation=self.cfg["generation"], ids=[b["id"]])
        )
        self.assertEqual(cmp["amount"], c["audit"]["tasks"])
        d = self.api("case", dict(id=self.sent(cmp)["id"]))
        self.assertEqual(d["trace"]["compare"]["submitted"], len(d["matches"]))
        self.assertEqual(d["cmpmode"], "ai")

    def test_ai_omission_is_visible(self):
        a = self.add("external", TITLE, RULE)
        self.stub.behavior = "omit"
        p = self.api(
            "extract",
            dict(
                ticket=self.offer()["ticket"],
                mode="ai",
                generation=self.cfg["generation"],
                documents=[a["id"]],
            ),
        )
        c = self.api("case", dict(id=self.sent(p)["id"]))
        self.assertEqual(c["audit"]["failed"], 1)
        self.assertEqual(c["trace"]["extract"]["failed"], 1)
        self.assertEqual(len(c["coverage"]), 3)
        self.assertIn("失败", [g["status"] for g in c["coverage"]])


class LocalWeb(Base):
    def test_workbench_pages_and_requests(self):
        srv = Server(self.s)
        start_server(self, srv)

        def call(method, path, b=None, token=False, source=None):
            with closing(HTTPConnection("127.0.0.1", srv.server_port, timeout=3)) as con:
                headers = {"Content-Type": "application/json"}
                if token:
                    headers["X-Workspace"] = srv.csrf
                if source:
                    headers["Origin"] = source
                con.request(
                    method, path, body=None if b is None else json.dumps(b).encode(), headers=headers
                )
                resp = con.getresponse()
                return resp.status, resp.read()

        self.assertEqual(srv.server_address[0], "127.0.0.1")
        self.assertIn(b"studio.js", call("GET", "/")[1])
        self.assertIn(b"studio.js", call("GET", "/analysis")[1])
        self.assertNotIn(b"workspace.js", call("GET", "/analysis")[1])
        self.assertEqual(call("GET", "/health")[0], 200)
        self.assertEqual(call("POST", "/api/overview", {})[0], 403)
        self.assertEqual(call("POST", "/api/overview", {}, True, "http://other.invalid")[0], 403)
        self.assertFalse(json.loads(call("POST", "/api/overview", {}, True, srv.url)[1])["files"])
        d = self.add("internal", ORG, POLICY)
        self.assertEqual(call("POST", "/api/download", dict(id=d["id"]), True)[1], POLICY.encode())


class SeparateWorkspaces(Base):
    def test_two_sessions_do_not_share_model_files_or_history(self):
        from contextlib import ExitStack
        from tempfile import TemporaryDirectory

        def running(port, expected_area):
            with closing(HTTPConnection("127.0.0.1",port,timeout=3)) as conn:
                conn.request("GET", "/health")
                health=json.loads(conn.getresponse().read())
                return health["app"]=="RegInsight-Studio" and health["area"]==expected_area

        with ExitStack() as cleaners:
            path = cleaners.enter_context(TemporaryDirectory())
            self.s.area = "personal"
            other = Studio(path, area="practice")
            first = Server(self.s)
            second = Server(other)
            for server in [first, second]:
                thread = Thread(
                    target=server.serve_forever, kwargs=dict(poll_interval=0.025), daemon=True
                )
                thread.start()
                cleaners.callback(server.server_close)
                cleaners.callback(server.shutdown)
            self.assertTrue(running(first.server_port, "personal"))
            self.assertTrue(running(second.server_port, "practice"))
            self.assertFalse(running(first.server_port, "practice"))
            self.assertFalse(running(second.server_port, "personal"))
            self.files()
            self.ask("home", "操作顺序")
            self.api("model", {"model": "local-testing", "base": "https://api.deepseek.com", "key":"isolated-test"})
            self.assertFalse(other.overview()["model"]["configured"])
            self.assertFalse(other.overview()["files"])
            self.assertFalse(other.overview()["questions"])
            self.assertEqual(other.overview()["area"], "practice")
            self.assertEqual(other.route("start", {})["area"], "practice")
