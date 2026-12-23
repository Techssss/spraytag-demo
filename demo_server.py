"""SprayTag demo server - stdlib only, Render-ready.

Run locally:
    python demo_server.py
    # open http://127.0.0.1:8000

Render:
    start command: python demo_server.py
    PORT is provided by Render automatically.
"""
from __future__ import annotations

import json
import os
import posixpath
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from demo_lab import DemoLab, SOURCE_RE

ROOT = Path(__file__).resolve().parent
WEBROOT = ROOT / "web"
MAX_BODY = 16 * 1024
ALLOW_SOURCE_HEADER = os.environ.get("DEMO_ALLOW_SOURCE_HEADER", "1") != "0"

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
    ".woff2": "font/woff2",
}


class DemoHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler, lab: DemoLab):
        self.lab = lab
        super().__init__(address, handler)

    def handle_error(self, request, client_address) -> None:
        # Browsers/urllib routinely drop keep-alive sockets; that is not an error.
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server_version = "SprayTagDemo/1.0"
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------------ plumbing
    def log_message(self, fmt, *args):  # keep Render logs readable
        if os.environ.get("DEMO_VERBOSE", "0") == "1":
            sys.stderr.write("[demo] " + (fmt % args) + "\n")

    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header(
            "Access-Control-Allow-Headers",
            "Content-Type, Authorization, X-Demo-IP, X-Demo-Source",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")

    def _send_bytes(self, body: bytes, status: int = 200, ctype: str = "application/octet-stream",
                    cache: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self._cors()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(self, payload, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send_bytes(body, status, "application/json; charset=utf-8")

    def _error(self, status: int, message: str, **extra) -> None:
        self._send_json({"status": "error", "detail": message, **extra}, status)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        if length > MAX_BODY:
            self.close_connection = True  # do not try to parse leftover bytes as a request
            raise ValueError("request body too large")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("invalid JSON body") from exc
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object")
        return data

    def _client_ip(self, body: dict) -> tuple[str, bool]:
        # `source` remains an input alias for old clients. New clients should
        # use the explicit `ip` field and X-Demo-IP header.
        candidate = body.get("ip") or body.get("source")
        if not candidate and ALLOW_SOURCE_HEADER:
            candidate = self.headers.get("X-Demo-IP") or self.headers.get("X-Demo-Source")
        candidate = str(candidate).strip() if candidate else ""
        if candidate and SOURCE_RE.match(candidate):
            return candidate, True
        return self.client_address[0], False

    # ------------------------------------------------------------------ verbs
    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def do_GET(self) -> None:  # noqa: N802
        path = urllib.parse.urlparse(self.path).path
        if path in ("/healthz", "/api/healthz"):
            self._send_json({"status": "ok", "mode": self.server.lab.mode})
            return
        if path == "/api/state":
            self._send_json(self.server.lab.state())
            return
        if path == "/api/me":
            auth = self.headers.get("Authorization", "")
            token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
            status, payload = self.server.lab.me(token)
            self._send_json(payload, status)
            return
        if path == "/api/config":
            state = self.server.lab.state()
            self._send_json(
                {
                    "target": state["config"]["target"],
                    "users": state["config"]["users"],
                    "mode": state["mode"],
                    "demo_otp_hint": state["config"]["demo_otp_hint"],
                }
            )
            return
        if path.startswith("/api/"):
            self._error(404, "unknown API endpoint")
            return
        self._serve_static(path)

    def do_POST(self) -> None:  # noqa: N802
        path = urllib.parse.urlparse(self.path).path
        try:
            body = self._read_json()
        except ValueError as exc:
            self._error(400, str(exc))
            return

        lab: DemoLab = self.server.lab
        try:
            if path == "/api/login":
                source, simulated = self._client_ip(body)
                status, payload = lab.login(
                    source,
                    str(body.get("surface", "api")),
                    str(body.get("username", "")),
                    str(body.get("password", "")),
                    simulated_source=simulated,
                )
                self._send_json(payload, status)
                return
            if path == "/api/verify_otp":
                status, payload = lab.verify_otp(
                    str(body.get("challenge_id", "")), str(body.get("code", ""))
                )
                self._send_json(payload, status)
                return
            if path == "/api/reset":
                mode = str(body.get("mode", "v2"))
                self._send_json(lab.reset(mode))
                return
            if path == "/api/mode":
                mode = str(body.get("mode", "v2"))
                if mode not in ("v1", "v2"):
                    self._error(400, "mode must be v1 or v2")
                    return
                self._send_json(lab.set_mode(mode))
                return
            if path == "/api/advance":
                try:
                    seconds = float(body.get("seconds", 0))
                except (TypeError, ValueError):
                    self._error(400, "seconds must be a number")
                    return
                self._send_json(lab.advance(seconds))
                return
            if path == "/api/label":
                self._send_json(lab.set_label(str(body.get("label", ""))))
                return
            if path == "/api/prepare":
                scenario = str(body.get("scenario", ""))
                self._send_json(lab.prepare(scenario))
                return
            self._error(404, "unknown API endpoint")
        except ValueError as exc:
            self._error(400, str(exc))
        except Exception as exc:  # keep the demo alive, but show the error
            sys.stderr.write(f"[demo] unhandled error: {exc!r}\n")
            self._error(500, "internal demo error")

    # ------------------------------------------------------------------ static
    def _serve_static(self, url_path: str) -> None:
        if url_path in ("", "/"):
            rel = "index.html"
        else:
            rel = urllib.parse.unquote(url_path).lstrip("/")
            if rel.startswith("static/"):
                rel = rel[len("static/"):]
        rel = posixpath.normpath(rel)
        if rel.startswith("..") or rel.startswith("/"):
            self._error(404, "not found")
            return
        candidate = (WEBROOT / rel).resolve()
        try:
            candidate.relative_to(WEBROOT.resolve())
        except ValueError:
            self._error(404, "not found")
            return
        if not candidate.is_file():
            # Single-page fallback for unknown non-API routes.
            candidate = WEBROOT / "index.html"
            if not candidate.is_file():
                self._error(404, "not found")
                return
        ctype = MIME.get(candidate.suffix.lower(), "application/octet-stream")
        cache = "no-cache" if candidate.suffix.lower() == ".html" else "public, max-age=60"
        self._send_bytes(candidate.read_bytes(), 200, ctype, cache)


def main() -> None:
    host = os.environ.get("HOST", "0.0.0.0")
    try:
        port = int(os.environ.get("PORT", "8000"))
    except ValueError:
        port = 8000
    mode = os.environ.get("DEMO_MODE", "v2")
    lab = DemoLab(mode=mode)
    server = DemoHTTPServer((host, port), Handler, lab)
    display_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    print("=" * 68)
    print("  SPRAYTAG // DISTRIBUTED SPRAY LAB")
    print("  fake accounts only - authorized simulation")
    print("=" * 68)
    print(f"  bind : http://{host}:{port}")
    print(f"  open : http://{display_host}:{port}")
    print(f"  mode : {mode}")
    print(f"  OTP  : 246810 (demo legitimate-user path)")
    print("=" * 68, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
