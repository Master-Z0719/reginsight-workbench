"""Run the workbench within one browser worker. No network server or shared state."""
import base64
from collections import deque
from concurrent.futures import Future
import json

from workbench import (auto_audit, continuation, inference, policy_ai, portfolio,
                       reading, service, synthesis, thematic)
from workbench.compare import evidence
from workbench.reports import printable, xlsx
from workbench.studio import Studio
from workbench.util import UserError, check, dumps

_queue = deque()
_studio = None


class _Task:
    def __init__(self, *, target, args=(), kwargs=None, **options):
        self.target, self.args, self.kwargs = target, args, kwargs or {}

    def start(self):
        _queue.append(self)


class _Sequential:
    def __init__(self, **options):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def submit(self, fn, *args, **kwargs):
        future = Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except Exception as exc:
            future.set_exception(exc)
        return future


class _DeepSeek:
    def __init__(self, host, port, timeout):
        check(host == "api.deepseek.com" and port in (None, 443), "模型地址无效。")
        self.timeout = int(timeout * 1000)

    def request(self, method, path, *, body, headers):
        from js import riPost
        check(method == "POST" and path in ("/chat/completions", "/v1/chat/completions"),
              "仅支持 DeepSeek 官方接口。")
        token = headers["Authorization"].removeprefix("Bearer ")
        try:
            reply = json.loads(riPost("https://api.deepseek.com" + path, token,
                                      body.decode("utf-8"), self.timeout))
            self.status = int(reply["status"])
            self._after = str(reply.get("retryAfter") or "")
            self._body = reply.get("text", "").encode("utf-8")
        except Exception:
            raise UserError("浏览器未能连接 DeepSeek，请检查网络和浏览器设置。", 502) from None
        check(self.status > 0, "浏览器未能连接 DeepSeek，请检查网络和浏览器设置。", 502)

    def getresponse(self):
        return self

    def getheader(self, name):
        return self._after if name.lower() == "retry-after" else None

    def read(self, size):
        return self._body[:size]

    def close(self):
        self._body = b""


def start():
    global _studio
    _queue.clear()
    for mod in (portfolio, reading, service, thematic):
        mod.Thread = _Task
    for mod in (auto_audit, continuation, policy_ai, synthesis):
        mod.ThreadPoolExecutor = _Sequential
    inference.HTTPSConnection = inference.HTTPConnection = _DeepSeek
    _studio = Studio("/session/current", area="trend")
    from workbench.demo import seed
    seed(_studio)


def has_pending():
    return bool(_queue)


def run_next():
    if _queue:
        task = _queue.popleft()
        task.target(*task.args, **task.kwargs)
    return has_pending()


def _binary(name, data, mime="application/octet-stream"):
    return dict(status=200, filename=name, mime=mime, base64=base64.b64encode(data).decode("ascii"))


def _dispatch(method, b):
    app = _studio
    check(app is not None and not getattr(app, "shutting_down", False), "工作台已停止，请刷新页面。", 503)
    if method == "export-external":
        from workbench.registry import batch_export
        return _binary("外规解读与复核.zip", batch_export(app.store, b), "application/zip")
    if method == "download":
        return _binary(*app.store.download(b.get("id")))
    if method == "original":
        return _binary(*app.store.original(b.get("id")))
    if method == "export":
        case = app.get_case(b)
        ev = evidence(app.originals(case), case["day"])
        ext = b.get("format")
        check(ext in ("xlsx", "html", "json"), "无法识别导出格式。")
        if ext == "xlsx":
            data = xlsx(case, ev)
        elif ext == "html":
            data = printable(case, ev)
        else:
            refs = {m["evidence"] for m in case["matches"]}
            data = dumps(dict(analysis=case, evidence={k: v for k, v in ev.items() if k in refs})).encode("utf8")
        if b.get("archive") is True:
            app.archive(case, ext, data)
        return _binary("RegInsight-" + case["id"][-7:] + "." + ext, data)
    if method == "stop":
        check(b.get("confirm") is True and not app.busy(), "请等待当前任务结束后再退出。")
        app.shutting_down = True
        app.provider = None
        _queue.clear()
        return dict(status=200, body={"ok": True})
    return dict(status=200, body=app.route(method, b))


def request(method, payload_json_str):
    try:
        check(0 < len(payload_json_str.encode("utf-8")) <= 12 * 1024 * 1024, "请求过大或为空。", 413)
        b = json.loads(payload_json_str)
        check(isinstance(b, dict), "请求格式错误。")
        return dumps(_dispatch(method, b))
    except UserError as exc:
        status, message = exc.status, exc.message
    except KeyError:
        status, message = 502, "外规来源或版本核对失败，请检查所选文件。"
    except (TypeError, ValueError, UnicodeError):
        status, message = 400, "数据格式无法识别，请核对输入。"
    except OSError:
        status, message = 503, "无法读写浏览器工作区，请检查可用空间。"
    except Exception:
        status, message = 500, "操作未完成，请保留原件并核对资料格式。"
    return dumps(dict(status=status, body={"error": message}))
