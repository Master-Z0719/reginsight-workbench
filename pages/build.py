"""Rebuild the existing gh-pages checkout from tracked application sources."""
import argparse
from datetime import date
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import zipfile

PAGES = Path(__file__).resolve().parent
ROOT = PAGES.parent
APP = ROOT / "workbench"
sys.path.insert(0, str(ROOT))
from workbench import VERSION, reglens, reglens_sample  # noqa: E402

POLICY = """<meta http-equiv="Content-Security-Policy" content="default-src 'self'; base-uri 'none'; form-action 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self' https://api.deepseek.com; style-src 'self' 'unsafe-inline'; worker-src 'self' blob:; img-src 'self' data: blob:; font-src 'self' data: blob:; object-src 'none'">"""
BOOT = """<div class="ri-boot" role="status"><div class="ri-boot-mark"><img src="./mark.svg" width="46" height="46" alt="">RegInsight<span>.</span></div>
    <h1>正在打开监管内化工作台</h1><p id="ri-boot-status">正在加载浏览器运行环境…</p><progress aria-label="加载进度" id="ri-load" max="100"></progress>
    <p>首次打开需下载约 8 MB。资料与模型设置只在当前标签页保留，刷新或关闭会清空。</p></div>"""


def source(path):
    return path.read_text(encoding="utf-8")


def synthetic_feed():
    # Never use a database, document or credential from a user's work area.
    with tempfile.TemporaryDirectory() as folder:
        day = date(2026, 12, 25)
        reglens_sample.write(day, Path(folder))
        path = Path(folder) / reglens_sample.DB_FILE.name
        reglens.load(path)
        metadata, records = reglens._feed_records(path)
        data = {"metadata": dict(metadata), "records": [dict(r) for r in records]}
        return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()


def pack():
    import pypdf

    if pypdf.__version__ != "7.4.2":
        raise ValueError("Use the pypdf release pinned in requirements.txt.")
    package = Path(pypdf.__file__).resolve().parent
    content = {
        "bridge.py": source(PAGES / "bridge.py").encode(),
        "workbench/workspace_backend.py": source(PAGES / "session_backend.py").encode(),
        "workbench/assets/assessment-template.xlsx": (APP / "assets/assessment-template.xlsx").read_bytes(),
        "workbench/reglens.json": synthetic_feed(),
        "pypdf/LICENSE": (package.parent / "pypdf-7.4.2.dist-info/licenses/LICENSE").read_bytes(),
    }
    for f in APP.glob("*.py"):
        if f.name not in {"__main__.py", "server.py", "workspace_backend.py"}:
            content["workbench/" + f.name] = source(f).encode()
    for f in package.rglob("*.py"):
        content[f.relative_to(package.parent).as_posix()] = source(f).encode()
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        for name, body in sorted(content.items()):
            if name.endswith(".py"):
                compile(body, name, "exec")
            z.writestr(zipfile.ZipInfo(name), body, compress_type=zipfile.ZIP_DEFLATED, compresslevel=8)
    return raw.getvalue()


def build(site):
    # The pinned Pyodide and PDF.js vendor files already live in the pages branch.
    for asset in (".nojekyll", "runtime/pyodide.js", "runtime/python.wasm.gz",
                  "runtime/python_stdlib.zip", "runtime/pyodide.asm.js",
                  "pdfjs/build/pdf.min.mjs", "pdfjs/build/pdf.worker.min.mjs", "pdfjs/resources.json"):
        if not (site / asset).is_file():
            raise ValueError(f"Expected gh-pages checkout with {asset}")
    files = {"app.zip": pack()}

    def url(name):
        digest = hashlib.sha256(files[name]).hexdigest()[:12]
        return f"./{name}?v={digest}"

    for f in (APP / "web").iterdir():
        if f.suffix not in {".css", ".js", ".svg"}:
            continue
        s = source(f).replace('href="/"', 'href="./"')
        if f.name == "source-view.js":
            s = s.replace('"/pdfjs/', '"./pdfjs/')
            s, count = re.subn(r'cMapUrl: [^\n]*\n\s*cMapPacked: true,\n\s*standardFontDataUrl: [^\n]*',
                               "useWorkerFetch: false,\n      CMapReaderFactory: window.RiCMapReader,\n"
                               "      StandardFontDataFactory: window.RiFontReader,", s)
            if count != 1:
                raise ValueError("PDF.js adapter requires an update.")
        if f.name in {"library.js", "reader.js"}:
            s = s.replace("sessionStorage.", "window.riViewState.")
        files[f.name] = s.encode()

    files["engine.js"] = source(PAGES / "engine.js").replace("./app.zip", url("app.zip")).encode()
    files["session.js"] = source(PAGES / "session.js").replace("./engine.js", url("engine.js")).encode()
    files["session.css"] = source(PAGES / "session.css").encode()
    html = source(APP / "web/studio.html").replace('src="/', 'src="./').replace('href="/', 'href="./')
    html = html.replace("@@TOKEN@@", "browser-session")
    html = html.replace("<title>", POLICY + f'\n    <meta name="version" content="{VERSION}">\n    <title>')
    html = html.replace('<script src="./motion.js"', '<script src="./session.js" defer></script>\n    <script src="./motion.js"')
    html = html.replace("</head>", '<link rel="stylesheet" href="./session.css" />\n  </head>')
    html = re.sub(r'<div class="loading">[^<]*</div>', BOOT, html)
    html = re.sub(r'(?<=")\./([\w.-]+\.(?:js|css|svg))(?=")', lambda m: url(m[1]), html)
    if "ri-boot-status" not in html or "session.js?v=" not in html or 'src="/' in html:
        raise ValueError("Unexpected studio template.")
    files["index.html"] = html.encode()
    for name, body in files.items():
        (site / name).write_bytes(body)
    print(f"RegInsight {VERSION}: {len(files)} files, app.zip {len(files['app.zip'])} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", required=True, type=Path, help="local gh-pages checkout")
    build(parser.parse_args().site.resolve())
