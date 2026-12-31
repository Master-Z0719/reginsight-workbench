# Contract checks run in Node's real WebAssembly interpreter, without network.
import json,base64
from bridge import request
from workbench import VERSION
def send(action, payload=None):
    result=json.loads(request(action,json.dumps(payload or {})))
    assert result["status"]==200,(action,result.get('body'))
    return result.get("body",result)
overview = send("overview")
assert overview["release"] == VERSION == "3.5.0"
assert len(overview["files"]) == 2
assert sum(len(p["work"]) for p in overview["projects"]) == 4
assert overview["regLens"]["cases"] == 172
print("Start", VERSION, overview["regLens"])
def ask(text, last=None):
    return send("ask",dict(module="home", question=text, mode="local", multiTurn=True,
                           parent=last["id"] if last else "", quickLookup=True))
empty=ask("今天我上传了什么资料")
assert empty["inventory"]["count"] == 0 and "2 份内置示例" in empty["answer"], empty
examples=ask("那内置示例有哪些？",empty)
assert examples["inventory"]["count"] == 2, examples
rules=ask("其中哪些是外规？",examples)
assert rules["inventory"]["count"] == 1, rules
article=ask("它的第一条原文是什么？",rules)
assert "本指引适用于云岛" in article["answer"] and len(article["citations"]) == 1,article
print("PASS: empty personal catalog, switch to examples, filter by type, read article 1")
def demo_doc(module,name,content):
    blob=base64.b64encode(content.encode()).decode("ascii")
    src={"filename":name+".txt","file":blob}
    preview=send("parse",src)
    assert preview["text"]==content
    doc=dict(**src,title=name,status="待核实",version="虚构测试版",digest=preview["digest"])
    row,=send("intake",dict(module=module,files=[doc],confirm=True))
    assert send("download",dict(id=row["id"]))["base64"]==blob
    return row["id"]
a=demo_doc("external","云天回单指引（虚构）","第一条 业务受理岗应在当日出具回单，载明委托日期及回单号。")
b=demo_doc("internal","云天回单管理制度（虚构）","第一条 受理岗办理委托后出具回单，载明委托日期。")
own=ask("我今天导入了哪些文件")
assert set(own["inventory"]["refs"]) == {a,b},own
narrowed=ask("只看外规呢？",own)
assert narrowed["inventory"]["refs"] == [a],narrowed
assert "回单号" in ask("它的第一条原文是什么？",narrowed)["answer"]
assert ask("那昨天呢？",own)["inventory"]["count"] == 0
print("PASS: imports separate from seeded files, inherited type, date and document")
project=send("new-project",dict(title="云天回单（虚构）",business="回单",files=[a,b]))
assert sorted(send("project",dict(id=project["id"]))["linked"])==sorted([a,b])
fake_key="placeholder-anonymous-demo"
config=send("model",dict(base="https://api.deepseek.com",key=fake_key,model="deepseek-v4-pro"))
assert config["key_present"] and fake_key not in str(send("overview"))
assert json.loads(request("model",json.dumps(dict(base="https://fake.invalid/",key=fake_key,model="abc"))))["status"]>=400
# Use the complete request -> job -> Pyodide HTTP adapter -> history path.
# No browser key or network is used.
from types import SimpleNamespace
from unittest.mock import patch
import sys

calls = []
replies = ["原价 80 元。", "现在是 72 元。", "改为八折后是 64 元。"]
questions = ["记住一把伞原价是80元。", "打九折呢？", "改成八折呢？"]

def reply(url, key, body, timeout):
    assert url == "https://api.deepseek.com/chat/completions"
    assert key == fake_key
    payload = json.loads(body)
    assert payload["model"] == "deepseek-v4-pro"
    assert "thinking" not in payload and "response_format" not in payload
    calls.append(payload["messages"])
    choice = dict(message=dict(content=replies[len(calls)-1]),finish_reason="stop")
    return json.dumps(dict(status=200,text=json.dumps(dict(choices=[choice]))))

with patch.dict(sys.modules, {"js": SimpleNamespace(riPost=reply)}):
    last = ""
    log = []
    for index,text in enumerate(questions):
        plan = send("ask",dict(module="home",question=text,ids=[],general=True,mode="ai",
                    multiTurn=True,generation=config["generation"],parent=last,quickLookup=True))
        job = send("run",dict(plan=plan["plan"],consent=True))
        while bridge.has_pending():
            bridge.run_next()
        outcome = send("progress",dict(job=job["job"]))
        assert outcome["state"]=="done", outcome
        answer = outcome.get("temporary") or send("answer",dict(id=outcome["id"]))
        assert answer["answer"] == replies[index],answer
        last = answer["id"]
        log.append(dict(role="user", content=text))
        assert calls[-1][1:] == log
        assert "云天回单" not in str(calls[-1])
        log.append(dict(role="assistant",content=answer["answer"]))
assert len(calls) == 3
print("PASS: three-turn free discussion, chronological roles, no attached files, no forced quick mode")
assert not send("clear-model")["key_present"]
print("PASS: parse, intake, download, new project, model validation, clear")
import io, zipfile
from bridge import _studio
batch=next(iter(_studio.store.state["matrix"].values()))
details=send("matrix-detail",dict(id=batch["id"]))
assert len(details["rows"])==4
report=send("matrix-report",dict(id=batch["id"]))
assert report
out=send("export-external",dict(ids=[batch["external"]]))
with zipfile.ZipFile(io.BytesIO(base64.b64decode(out["base64"]))) as z:
    assert z.testzip() is None
    print("PASS: 4 matrix rows, report, external ZIP",len(z.namelist()))
