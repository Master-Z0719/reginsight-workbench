"""只绑定回环地址，浏览器请求受同源校验和启动令牌保护。"""

from __future__ import annotations

import json
import os
import re
import secrets
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import quote

from . import VERSION
from .compare import evidence
from .reports import printable, xlsx
from .util import UserError, check, dumps

WEB = Path(__file__).parent / "web"
MIMES = {
    "assistant-ui.js": "text/javascript; charset=utf-8",
    "task-flow.js": "text/javascript; charset=utf-8",
    "workspace.css": "text/css; charset=utf-8",
    "themes.js": "text/javascript; charset=utf-8",
    "themes.css": "text/css; charset=utf-8",
    "library.js": "text/javascript; charset=utf-8",
    "reader.js": "text/javascript; charset=utf-8",
    "checks.js": "text/javascript; charset=utf-8",
    "source-view.js": "text/javascript; charset=utf-8",
    "motion.js": "text/javascript; charset=utf-8",
    "theme.css": "text/css; charset=utf-8",
    "reading.js": "text/javascript; charset=utf-8",
    "reading.css": "text/css; charset=utf-8",
    "policies.css": "text/css; charset=utf-8",
    "policies.js": "text/javascript; charset=utf-8",
    "policy-intake.js": "text/javascript; charset=utf-8",
    "matrix.css": "text/css; charset=utf-8",
    "matrix.js": "text/javascript; charset=utf-8",
    "matching.css": "text/css; charset=utf-8",
    "matching.js": "text/javascript; charset=utf-8",
    "trends.js": "text/javascript; charset=utf-8",
    "trends.css": "text/css; charset=utf-8",
    "studio.js": "text/javascript; charset=utf-8",
    "studio.css": "text/css; charset=utf-8",
    "mark.svg": "image/svg+xml",
}
POLICY = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; worker-src 'self'; font-src 'self' blob: data:; frame-ancestors 'none'; form-action 'none'; object-src 'none'; base-uri 'none'"


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, service, port=0):
        self.service = service
        self.csrf = secrets.token_urlsafe(32)
        super().__init__(("127.0.0.1", port), Handler)
        self.url = f"http://127.0.0.1:{self.server_port}"
        self.local_hosts = {f"127.0.0.1:{self.server_port}", f"localhost:{self.server_port}"}
        self.forward_host = None
        name = os.getenv("CODESPACE_NAME", "")
        domain = os.getenv("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN", "app.github.dev")
        if re.fullmatch(r"[a-z0-9][a-z0-9-]*", name) and re.fullmatch(r"(?:[a-z0-9-]+\.)+github\.dev", domain):
            self.forward_host = f"{name}-{self.server_port}.{domain}"

    def handle_error(self, *args):
        # 不向命令行输出文档、用户输入或模型响应
        return


class Handler(BaseHTTPRequestHandler):
    server_version = "RegInsight/1"
    sys_version = ""

    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(40)

    def send(self, value, status=200, mime="application/json; charset=utf-8", filename=None):
        raw = value if isinstance(value, bytes) else dumps(value).encode("utf8")
        self.send_response(status)
        for k, v in {
            "Cache-Control": "no-store",
            "Content-Type": mime,
            "Content-Length": str(len(raw)),
            "Content-Security-Policy": POLICY,
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Cross-Origin-Resource-Policy": "same-origin",
            "X-Content-Type-Options": "nosniff",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            "Connection": "close",
        }.items():
            self.send_header(k, v)
        if filename:
            self.send_header(
                "Content-Disposition", "attachment; filename*=UTF-8''" + quote(filename, safe="")
            )
        self.end_headers()
        self.close_connection = True
        if self.command != "HEAD":
            self.wfile.write(raw)

    def validate(self, write=False):
        host = self.headers.get("Host", "")
        cloud = self.server.forward_host
        local = host in self.server.local_hosts
        check(local or (cloud and host == cloud), "请使用当前工作区地址。", 403)
        origin = self.headers.get("Origin")
        # GitHub 可将 Host 重写为回环地址，浏览器的 Origin 仍指向该 Codespace。
        check(origin is None or (local and origin == "http://" + host)
              or (cloud and origin == "https://" + cloud), "请通过工作台本页操作。", 403)
        if write:
            check(
                self.headers.get("Content-Type", "").split(";")[0].strip() == "application/json",
                "请求格式无效。",
                415,
            )
            check(
                secrets.compare_digest(self.headers.get("X-Workspace", ""), self.server.csrf),
                "工作区服务已重新启动，请刷新后再操作。",
                403,
            )

    def dispatch(self):
        post = self.command == "POST"
        self.validate(post)
        path = self.path.split("?")[0]
        if not post:
            if path in ("/", "/index.html", "/analysis"):
                return self.send(
                    (WEB / "studio.html").read_bytes().replace(b"@@TOKEN@@", self.server.csrf.encode()),
                    mime="text/html; charset=utf-8",
                )
            if path.startswith("/pdfjs/"):
                name = path[7:]
                # 无文件系统路径拼接。仅从内置归档按原名取同源的查看器资源。
                with zipfile.ZipFile(WEB.parent / "assets" / "pdfjs.zip") as z:
                    check(name in z.namelist(), "找不到阅读器组件。", 404)
                    data = z.read(name)
                return self.send(
                    data, mime="text/javascript" if name.endswith(".mjs") else "application/octet-stream"
                )
            if path[1:] in MIMES:
                return self.send((WEB / path[1:]).read_bytes(), mime=MIMES[path[1:]])
            if path == "/health":
                return self.send(
                    {"app": "RegInsight-Studio", "release": VERSION, "area": self.server.service.area}
                )
            return self.send({"error": "页面不存在。"}, 404)
        check(path.startswith("/api/"), "接口不存在。", 404)
        length = int(self.headers.get("Content-Length", "0"))
        check(
            0 < length <= 12 * 1024 * 1024 and not self.headers.get("Transfer-Encoding"),
            "请求过大或为空。",
            413,
        )
        b = json.loads(self.rfile.read(length).decode("utf-8"))
        check(isinstance(b, dict), "请求格式错误。")
        service = self.server.service
        method = path[5:]
        if method == "export-external":
            from .registry import batch_export

            return self.send(
                batch_export(service.store, b), mime="application/zip", filename="外规解读与复核.zip"
            )
        if method == "download":
            name, data = service.store.download(b.get("id"))
            return self.send(data, mime="application/octet-stream", filename=name)
        if method == "original":
            filename, data = service.store.original(b.get("id"))
            return self.send(data, mime="application/octet-stream", filename=filename)
        if method == "export":
            case = service.get_case(b)
            ev = evidence(service.originals(case), case["day"])
            ext = b.get("format")
            check(ext in ("xlsx", "html", "json"), "无法识别导出格式。")
            if ext == "xlsx":
                data = xlsx(case, ev)
            elif ext == "html":
                data = printable(case, ev)
            else:
                refs = {m["evidence"] for m in case["matches"]}
                data = dumps(
                    dict(analysis=case, evidence={k: v for k, v in ev.items() if k in refs})
                ).encode("utf8")
            if b.get("archive") is True:
                service.archive(case, ext, data)
            return self.send(
                data,
                mime="application/octet-stream",
                filename="RegInsight-" + case["id"][-7:] + "." + ext,
            )
        if method == "stop":
            with service.lock:
                check(b.get("confirm") is True and not service.busy(), "请等待当前任务结束后再退出。")
                service.shutting_down = True
            self.send({"ok": True})
            Thread(target=self.server.shutdown, daemon=True).start()
            return
        return self.send(service.route(method, b))

    def do_GET(self):
        try:
            self.dispatch()
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return
        except UserError as e:
            self.send({"error": e.message}, e.status)
        except KeyError:
            self.send({"error": "外规来源或版本核对失败，请核对所选文件和本机接口。"}, 502)
        except (TypeError, ValueError, UnicodeError):
            self.send({"error": "数据格式无法识别，请核对输入。"}, 400)
        except OSError:
            self.send({"error": "读取或保存失败。请检查工作区资料库权限及磁盘空间。"}, 503)
        except Exception:
            self.send({"error": "操作未完成。请保留原件，核对资料格式并重试。"}, 500)

    do_POST = do_HEAD = do_GET

    def reject(self):
        self.send({"error": "操作不受支持。"}, 405)

    do_OPTIONS = do_DELETE = do_PATCH = do_PUT = reject
