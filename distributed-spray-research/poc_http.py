"""55 localhost HTTP regression checks for the demo server."""
from __future__ import annotations

import http.client
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = 18765


class Client:
    def __init__(self):
        self.conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=5)

    def call(self, method, path, body=None, headers=None):
        hdrs = {"Content-Type": "application/json", **(headers or {})}
        raw_body = body if isinstance(body, bytes) else (json.dumps(body).encode() if body is not None else None)
        self.conn.request(method, path, raw_body, hdrs)
        response = self.conn.getresponse()
        raw = response.read()
        try:
            payload = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            payload = raw.decode("utf-8", "replace")
        return response.status, payload, response.getheaders()


def main() -> int:
    process = subprocess.Popen([sys.executable, "demo_server.py"], cwd=ROOT,
                               env={**__import__("os").environ, "PORT": str(PORT)},
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    client = Client()
    checks = []
    def check(name, predicate):
        try:
            value = predicate()
            checks.append({"name": name, "passed": bool(value), "observed": str(value)[:160]})
        except Exception as exc:
            checks.append({"name": name, "passed": False, "observed": f"{type(exc).__name__}: {exc}"})
    try:
        check("healthz", lambda: client.call("GET", "/healthz")[0] == 200)
        check("api healthz", lambda: client.call("GET", "/api/healthz")[0] == 200)
        check("index static", lambda: client.call("GET", "/")[0] == 200)
        check("javascript static", lambda: client.call("GET", "/app.js")[0] == 200)
        check("css static", lambda: client.call("GET", "/style.css")[0] == 200)
        check("spa fallback", lambda: client.call("GET", "/presenter")[0] == 200)
        check("path traversal", lambda: client.call("GET", "/%2e%2e/demo_server.py")[0] == 404)
        check("config", lambda: client.call("GET", "/api/config")[0] == 200)
        check("initial state", lambda: client.call("GET", "/api/state")[0] == 200)
        check("reset v1", lambda: client.call("POST", "/api/reset", {"mode": "v1"})[0] == 200)
        check("switch v2", lambda: client.call("POST", "/api/mode", {"mode": "v2"})[0] == 200)
        check("set label", lambda: client.call("POST", "/api/label", {"label": "regression"})[0] == 200)
        check("advance positive", lambda: client.call("POST", "/api/advance", {"seconds": 1})[0] == 200)
        check("prepare spray", lambda: client.call("POST", "/api/prepare", {"scenario": "spray"})[0] == 200)
        check("restore passwords", lambda: client.call("POST", "/api/prepare", {"scenario": "restore-passwords"})[0] == 200)
        check("invalid username", lambda: client.call("POST", "/api/login", {"username": "bad!", "password": "x"})[0] == 400)
        check("invalid credentials", lambda: client.call("POST", "/api/login", {"username": "user01", "password": "wrong"})[0] == 401)
        status, body, _ = client.call("POST", "/api/login", {"username": "user01", "password": "Summer2026!"})
        check("valid login", lambda status=status: status == 200)
        token = body.get("session_token", "")
        check("valid session", lambda: client.call("GET", "/api/me", headers={"Authorization": f"Bearer {token}"})[0] == 200)
        check("invalid session", lambda: client.call("GET", "/api/me", headers={"Authorization": "Bearer invalid"})[0] == 401)
        check("seed fingerprint", lambda: client.call("POST", "/api/login", {"username": "user02", "password": "Summer2026!", "ip": "10.80.0.1"})[0] == 401)
        status, body, _ = client.call("POST", "/api/login", {"username": "user01", "password": "Summer2026!", "ip": "10.80.0.2"})
        check("mfa required", lambda status=status: status == 202)
        challenge = body.get("challenge_id", "")
        check("wrong otp", lambda: client.call("POST", "/api/verify_otp", {"challenge_id": challenge, "code": "000000"})[0] == 401)
        status, body, _ = client.call("POST", "/api/verify_otp", {"challenge_id": challenge, "code": "246810"})
        check("correct otp", lambda status=status: status == 200)
        check("mfa session", lambda: client.call("GET", "/api/me", headers={"Authorization": f"Bearer {body.get('session_token', '')}"})[0] == 200)
        check("missing challenge", lambda: client.call("POST", "/api/verify_otp", {"challenge_id": "missing", "code": "246810"})[0] == 404)
        check("reset before throttle", lambda: client.call("POST", "/api/reset", {"mode": "v2"})[0] == 200)
        for i in range(5):
            check(f"throttle failure {i + 1}", lambda i=i: client.call("POST", "/api/login", {"username": "user01", "password": f"wrong-{i}", "ip": "10.81.0.1"})[0] == 401)
        check("IP throttle 429", lambda: client.call("POST", "/api/login", {"username": "user01", "password": "wrong-6", "ip": "10.81.0.1"})[0] == 429)
        check("cors options", lambda: client.call("OPTIONS", "/api/state")[0] == 204)
        check("unknown api", lambda: client.call("GET", "/api/nope")[0] == 404)
        check("malformed json", lambda: client.call("POST", "/api/login", b"not-json")[0] == 400)
        check("unknown scenario", lambda: client.call("POST", "/api/prepare", {"scenario": "nope"})[0] == 400)
        check("bad mode", lambda: client.call("POST", "/api/mode", {"mode": "nope"})[0] == 400)
        check("bad seconds", lambda: client.call("POST", "/api/advance", {"seconds": "nope"})[0] == 400)
        check("missing login fields", lambda: client.call("POST", "/api/login", {})[0] == 400)
        check("head static", lambda: client.call("HEAD", "/")[0] == 200)
        check("encoded traversal", lambda: client.call("GET", "/static/%2e%2e/%2e%2e/demo_server.py")[0] == 404)
        check("query state", lambda: client.call("GET", "/api/state?x=1")[0] == 200)
        check("prepare stuffing", lambda: client.call("POST", "/api/prepare", {"scenario": "stuff"})[0] == 200)
        check("stuffing login", lambda: client.call("POST", "/api/login", {"username": "user02", "password": "Leaked#2026"})[0] == 200)
        check("reset expiry", lambda: client.call("POST", "/api/reset", {"mode": "v2"})[0] == 200)
        check("switch v1", lambda: client.call("POST", "/api/mode", {"mode": "v1"})[0] == 200)
        check("v1 login", lambda: client.call("POST", "/api/login", {"username": "user01", "password": "Summer2026!"})[0] == 200)
        check("reset v2 final", lambda: client.call("POST", "/api/reset", {"mode": "v2"})[0] == 200)
        long_label = "x" * 200
        status, body, _ = client.call("POST", "/api/label", {"label": long_label})
        check("label truncation", lambda: status == 200 and len(body.get("label", "")) <= 120)
        check("negative advance", lambda: client.call("POST", "/api/advance", {"seconds": -10})[0] == 200)
        status, body, _ = client.call("POST", "/api/advance", {"seconds": 999999999})
        check("advance clamp", lambda: status == 200 and body.get("advanced") == 604800.0)
        check("config otp hint", lambda: "246810" in client.call("GET", "/api/config")[1].get("demo_otp_hint", ""))
        check("state signals", lambda: "signals" in client.call("GET", "/api/state")[1])
        check("cors header", lambda: any(k.lower() == "access-control-allow-origin" and v == "*" for k, v in client.call("GET", "/healthz")[2]))
        payload = {"total": len(checks), "passed": sum(c["passed"] for c in checks), "checks": checks}
        Path(__file__).with_name("poc_http_results.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"total": payload["total"], "passed": payload["passed"]}))
        return 0 if payload["passed"] == 55 else 1
    finally:
        process.terminate()
        process.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())

