"""HTTP server: the web app, a JSON snapshot and an action endpoint."""
from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
import threading
import time
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import actions, macos
from .auth import Auth, default_hosts, host_allowed
from .config import DATA_DIR, ROOT, WEB_DIR
from .util import log

COOKIE = "sidescreen"
_build = {"at": 0.0, "id": ""}


def web_build() -> str:
    """Changes whenever a file in web/ changes, so open screens know to reload."""
    if time.time() - _build["at"] > 3:
        parts = []
        for path in sorted(WEB_DIR.glob("*")):
            if path.is_file():
                st = path.stat()
                parts.append(f"{path.name}:{st.st_mtime_ns}:{st.st_size}")
        _build.update(at=time.time(), id=hashlib.sha1("|".join(parts).encode()).hexdigest()[:10])
    return _build["id"]

MAX_BODY = 8 * 1024
STATIC_TYPES = {".html", ".css", ".js", ".json", ".webmanifest", ".png", ".svg", ".ico"}

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; "
    "img-src 'self' data: https://i.scdn.co https://i.ytimg.com; connect-src 'self'; "
    "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


class Handler(BaseHTTPRequestHandler):
    server_version = "SideScreen"
    sys_version = ""

    # quieter logs, and never log query strings
    def log_message(self, fmt, *args):
        log.debug("%s %s", self.address_string(), fmt % args)

    @property
    def app(self) -> "SideScreen":
        return self.server.app  # type: ignore[attr-defined]

    # --- helpers -------------------------------------------------------
    def _headers(self, status: int, ctype: str, length: int, extra: dict = None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()

    def _json(self, status: int, data, extra: dict = None):
        body = json.dumps(data, separators=(",", ":")).encode()
        self._headers(status, "application/json", len(body), extra)
        self.wfile.write(body)

    def _token(self):
        raw = self.headers.get("Cookie")
        if not raw:
            return None
        jar = cookies.SimpleCookie()
        try:
            jar.load(raw)
        except cookies.CookieError:
            return None
        return jar[COOKIE].value if COOKIE in jar else None

    def _authed(self) -> bool:
        return self.app.auth.check(self._token())

    def _host_ok(self) -> bool:
        if host_allowed(self.headers.get("Host"), self.app.hosts):
            return True
        self._json(403, {"error": "host not allowed"})
        return False

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if length <= 0 or length > MAX_BODY:
            return None
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            return None
        try:
            return json.loads(self.rfile.read(length))
        except ValueError:
            return None

    # --- routes ----------------------------------------------------------
    def do_GET(self):
        if not self._host_ok():
            return
        path = urlparse(self.path).path
        if path == "/api/me":
            return self._json(200, {"paired": self._authed(), "build": web_build()})
        if path == "/api/state":
            if not self._authed():
                return self._json(401, {"error": "not paired"})
            snap = self.app.state.snapshot()
            snap["build"] = web_build()
            return self._json(200, snap)
        if path.startswith("/icon/"):
            if not self._authed():
                return self._json(401, {"error": "not paired"})
            return self._icon(unquote(path[len("/icon/"):]))
        return self._static(path)

    def do_POST(self):
        if not self._host_ok():
            return
        # A custom header can't be sent cross-site without a CORS preflight,
        # and we never answer preflights, so other sites can't post here.
        if self.headers.get("X-Side-Screen") != "1":
            return self._json(403, {"error": "missing header"})
        path = urlparse(self.path).path
        body = self._body()
        if body is None:
            return self._json(400, {"error": "bad request"})
        if path == "/api/pair":
            token = self.app.auth.pair(str(body.get("code", "")), label=self.headers.get("User-Agent", "screen"))
            if not token:
                status = 429 if self.app.auth.locked_out() else 403
                return self._json(status, {"error": "wrong or expired code"})
            cookie = f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000"
            log.info("paired a new screen")
            return self._json(200, {"paired": True}, {"Set-Cookie": cookie})
        if path == "/api/action":
            if not self._authed():
                return self._json(401, {"error": "not paired"})
            try:
                ok = actions.handle(self.app.state, body)
            except actions.ActionError as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(200 if ok else 500, {"ok": bool(ok)})
        return self._json(404, {"error": "not found"})

    def _static(self, path: str):
        if path in ("", "/"):
            path = "/index.html"
        target = (WEB_DIR / path.lstrip("/")).resolve()
        try:
            target.relative_to(WEB_DIR.resolve())
        except ValueError:
            return self._json(404, {"error": "not found"})
        if not target.is_file() or target.suffix not in STATIC_TYPES:
            return self._json(404, {"error": "not found"})
        body = target.read_bytes()
        ctype = "application/manifest+json" if target.suffix == ".webmanifest" else (mimetypes.guess_type(str(target))[0] or "application/octet-stream")
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self._headers(200, ctype, len(body))
        self.wfile.write(body)

    def _icon(self, name: str):
        if not re.fullmatch(r"[\w .+-]{1,60}", name) or name not in self.app.state.allowed_apps():
            return self._json(404, {"error": "not found"})
        icon = macos.app_icon(name, DATA_DIR / "icons")
        if not icon:
            return self._json(404, {"error": "no icon"})
        body = icon.read_bytes()
        self._headers(200, "image/png", len(body), {"Cache-Control": "max-age=86400"})
        self.wfile.write(body)


class SideScreen:
    def __init__(self, cfg: dict, state, auth: Auth):
        self.cfg = cfg
        self.state = state
        self.auth = auth
        self.hosts = default_hosts(cfg["port"]) | {h.lower() for h in cfg.get("allowed_hosts", [])}

    def serve(self, reload: bool = True):
        httpd = ThreadingHTTPServer((self.cfg["bind"], self.cfg["port"]), Handler)
        httpd.daemon_threads = True
        httpd.app = self  # type: ignore[attr-defined]
        if reload:
            threading.Thread(target=_watch_for_changes, daemon=True).start()
        flag = DATA_DIR / ".permissions-asked"
        if not flag.exists() and not getattr(self.state, "demo", False):
            def ask():
                macos.warm_up(self.cfg)
                flag.write_text("ok\n")
            threading.Thread(target=ask, daemon=True).start()
        log.info("serving on port %s", self.cfg["port"])
        httpd.serve_forever()


def _watch_for_changes():
    """Exit when code or config changes; launchd starts us again."""
    files = list((ROOT / "sidescreen").glob("*.py")) + [ROOT / "config.json"]

    def stamp():
        return {f: f.stat().st_mtime for f in files if f.exists()}

    before = stamp()
    while True:
        time.sleep(3)
        if stamp() != before:
            log.info("code or config changed, restarting")
            os._exit(75)
