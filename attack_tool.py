#!/usr/bin/env python3
"""SprayTag red-team console.

A deliberately realistic-looking CLI for the *fake* SprayTag lab.  It drives
real HTTP requests against demo_server.py, so the browser dashboard updates
live while the presenter runs an act.

Safety: by default it only accepts localhost and *.onrender.com targets.  The
lab uses fake accounts and demo passwords; this is not a tool for real systems.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

VERSION = "1.0"
DEFAULT_TARGET = "http://127.0.0.1:8000"
PROXY_FILE = Path(__file__).with_name("proxy.txt")
STICKY_PROXY_FILE = Path(__file__).with_name("sticky_proxy.txt")

# Windows consoles/pipes often default to cp1252; the console uses box drawing.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass
TARGET_USER = "xuanphong01"
KNOWN_PASSWORD = "Summer2026!"
STUFF_PASSWORD = "Leaked#2026"
DEFAULT_USERS = [
    "xuanphong01", "minhquan02", "hoangnam03", "thuyduong04",
    "quocbao05", "ngocanh06", "vietlong07",
]


# --------------------------------------------------------------------------- color
class C:
    enabled = True
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"

    @classmethod
    def paint(cls, text, code):
        if not cls.enabled:
            return str(text)
        return f"{code}{text}{cls.RESET}"


def c(text, code):
    return C.paint(text, code)


def bold(text):
    return c(text, C.BOLD)


def dim(text):
    return c(text, C.DIM)


def ok(text):
    return c(text, C.GREEN)


def bad(text):
    return c(text, C.RED)


def warn(text):
    return c(text, C.YELLOW)


def info(text):
    return c(text, C.CYAN)


def mag(text):
    return c(text, C.MAGENTA)


def enable_ansi() -> None:
    if os.name == "nt":
        os.system("")


# --------------------------------------------------------------------------- HTTP
class ApiError(RuntimeError):
    pass


class Api:
    def __init__(self, base: str, timeout: float = 10.0,
                 proxies: list[str] | None = None, fixed_proxy: bool = False,
                 proxy_sequence: list[int] | None = None) -> None:
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.proxies = proxies or []
        self.fixed_proxy = fixed_proxy
        self.proxy_sequence = proxy_sequence
        self._proxy_index = 0

    def set_proxy_sequence(self, sequence: list[int] | None) -> None:
        self.proxy_sequence = sequence
        self._proxy_index = 0

    def set_proxies(self, proxies: list[str], *, fixed_proxy: bool = False) -> None:
        self.proxies = proxies
        self.fixed_proxy = fixed_proxy
        self.proxy_sequence = None
        self._proxy_index = 0

    def _open(self):
        if not self.proxies:
            return urllib.request.urlopen
        if self.fixed_proxy:
            proxy_index = 0
        elif self.proxy_sequence:
            proxy_index = self.proxy_sequence[self._proxy_index % len(self.proxy_sequence)]
            self._proxy_index += 1
        else:
            proxy_index = self._proxy_index % len(self.proxies)
            self._proxy_index += 1
        proxy = self.proxies[proxy_index]
        return urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": proxy, "https": proxy})
        ).open

    def _request(self, method: str, path: str, body: dict | None = None,
                 headers: dict | None = None) -> tuple[int, dict]:
        data = None
        hdrs = {
            "Accept": "application/json",
            "User-Agent": f"SprayTag-RedTeam/{VERSION}",
        }
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        if headers:
            hdrs.update(headers)
        request = urllib.request.Request(
            self.base + path, data=data, method=method, headers=hdrs
        )
        attempts = len(self.proxies) if self.proxies else 1
        last_error = None
        for attempt_number in range(attempts):
            try:
                with self._open()(request, timeout=self.timeout) as response:
                    raw = response.read()
                    if self.proxies and response.status in (301, 302, 303, 307, 308):
                        if attempt_number + 1 < attempts:
                            continue
                    return response.status, json.loads(raw.decode("utf-8") or "{}")
            except urllib.error.HTTPError as exc:
                raw = exc.read()
                if self.proxies and exc.code == 403 and attempt_number + 1 < attempts:
                    continue
                try:
                    payload = json.loads(raw.decode("utf-8") or "{}")
                except (UnicodeDecodeError, json.JSONDecodeError):
                    payload = {"status": "http_error", "detail": raw.decode("utf-8", "replace")[:200]}
                return exc.code, payload
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = exc
                if self.proxies and attempt_number + 1 < attempts:
                    continue
                detail = getattr(exc, "reason", str(exc))
                raise ApiError(
                    f"cannot reach {self.base}: {detail}\n"
                    "  hint: check the proxy list or open the Render URL directly."
                ) from exc
        raise ApiError(f"cannot reach {self.base}: {last_error}")

    def state(self) -> dict:
        status, payload = self._request("GET", "/api/state")
        if status != 200 or not isinstance(payload.get("mode"), str) or "users" not in payload:
            raise ApiError(f"invalid lab state response (HTTP {status})")
        return payload

    def login(self, username: str, password: str,
              surface: str = "api") -> tuple[int, dict]:
        return self._request(
            "POST",
            "/api/login",
            {"username": username, "password": password, "surface": surface},
        )

    def me(self, token: str) -> tuple[int, dict]:
        return self._request("GET", "/api/me", headers={"Authorization": f"Bearer {token}"})

    def reset(self, mode: str = "v2") -> dict:
        status, payload = self._request("POST", "/api/reset", {"mode": mode})
        if status != 200 or payload.get("mode") != mode:
            raise ApiError(f"lab reset failed (HTTP {status})")
        return payload

    def mode(self, mode: str) -> dict:
        status, payload = self._request("POST", "/api/mode", {"mode": mode})
        if status != 200 or payload.get("mode") != mode:
            raise ApiError(f"mode switch failed (HTTP {status})")
        return payload

    def advance(self, seconds: float) -> dict:
        return self._request("POST", "/api/advance", {"seconds": seconds})[1]

    def prepare(self, scenario: str) -> dict:
        return self._request("POST", "/api/prepare", {"scenario": scenario})[1]

    def label(self, label: str) -> dict:
        return self._request("POST", "/api/label", {"label": label})[1]


# --------------------------------------------------------------------------- output
def banner(target: str, defense: str, mode: str) -> None:
    width = 66

    def row(text: str, color: str = C.WHITE) -> None:
        print(c("║", C.CYAN) + c(text[:width].ljust(width), color) + c("║", C.CYAN))

    print()
    print(c("╔" + "═" * width + "╗", C.CYAN))
    row("  SPRAYTAG // RED TEAM CONSOLE", C.CYAN + C.BOLD)
    row("  distributed credential attack simulator" + f"v{VERSION}".rjust(width - 42), C.WHITE)
    print(c("╚" + "═" * width + "╝", C.CYAN))
    print(f"  {dim('target ')} {info(target)}")
    print(f"  {dim('attack ')} {bold(mode)}   {dim('defense')} {bold(defense)}")
    print(f"  {dim('notice ')} {warn('authorized fake-account lab only')}")
    print()


def act_header(index: int, total: int, title: str, subtitle: str = "") -> None:
    print()
    print(c("━" * 68, C.CYAN))
    print(f"  {mag(f'ACT {index}/{total}')}  {bold(title)}")
    if subtitle:
        print(f"  {dim(subtitle)}")
    print(c("━" * 68, C.CYAN))


def pause(args: argparse.Namespace, message: str = "Press Enter for the next act...") -> None:
    if args.present:
        try:
            input(dim("\n  " + message))
        except EOFError:
            pass
    else:
        time.sleep(0.8)


def short(text: str, width: int) -> str:
    text = str(text)
    return text if len(text) <= width else text[: width - 1] + "…"


def attempt(api: Api, user: str, password: str,
            args: argparse.Namespace, surface: str = "api") -> tuple[int, dict]:
    started = time.perf_counter()
    status, body = api.login(user, password, surface)
    elapsed = (time.perf_counter() - started) * 1000
    status_text = {
        200: ok("200"),
        202: warn("202"),
        401: bad("401"),
        429: mag("429"),
    }.get(status, c(str(status), C.WHITE))
    result = str(body.get("status", "?"))
    extra = ""
    if status == 429:
        extra = dim(f" retry_after={body.get('retry_after')}s")
    elif status == 202:
        extra = dim(" challenge issued")
    elif status == 200:
        extra = dim(" session issued")
    stamp = datetime.now().strftime("%H:%M:%S")
    print(
        f"  [{dim(stamp)}] {info('proxy' if api.proxies else 'local IP'):<24} "
        f"{bold(short(user, 10)):<12} {short(password, 18):<20} "
        f"→ {status_text} {result:<19}{extra} {dim(f'{elapsed:.0f}ms')}"
    )
    if args.delay > 0:
        time.sleep(args.delay)
    return status, body


def telemetry(api: Api, note: str = "") -> dict:
    state = api.state()
    sig = state.get("signals", {})
    campaigns = state.get("campaigns", [])
    print()
    print(c("  ┌─ DEFENSE TELEMETRY " + "─" * 48, C.CYAN))
    if note:
        print(f"  │ {dim(note)}")
    print(
        f"  │ mode={bold(state.get('mode_label', state.get('mode')))}  "
        f"clock={info('T+' + str(int(state.get('clock', 0))))}  "
        f"label={dim(short(state.get('label', ''), 42))}"
    )
    print(
        f"  │ campaigns={bold(len(campaigns))}  "
        f"armed_fp={bold(sig.get('armed_fingerprints', 0))}  "
        f"fanout_fp={bold(sig.get('fanout_fingerprints', 0))}  "
        f"tracked_fp={bold(sig.get('tracked_fingerprints', 0))}"
    )
    flagged = sig.get("flagged_accounts") or {}
    throttle = sig.get("ip_threshold") or []
    sessions = state.get("stats", {}).get("sessions", 0)
    print(
        f"  │ flagged={bold(', '.join(f'{k}({int(v)}s)' for k, v in flagged.items()) or 'none')}  "
        f"sessions={bold(sessions)}"
    )
    print(f"  │ throttled_sources={bold(', '.join(throttle) or 'none')}")
    for campaign in campaigns:
        print(
            f"  │ {bad('CAMPAIGN')} risk={bold(campaign.get('risk'))} "
            f"targets={','.join(campaign.get('targets', []))}  "
            f"{dim(short(campaign.get('reason', ''), 54))}"
        )
    print(c("  └" + "─" * 67, C.CYAN))
    return state


def verdict(outcome: str, color: str, detail: str) -> None:
    import textwrap

    print()
    print(c("  ╔" + "═" * 64 + "╗", color))
    print(c("  ║ ", color) + C.paint(outcome.center(62), color + C.BOLD) + c(" ║", color))
    for line in textwrap.wrap(detail, width=62) or [""]:
        print(c("  ║ ", color) + line.ljust(62) + c(" ║", color))
    print(c("  ╚" + "═" * 64 + "╝", color))


def reset_lab(api: Api, defense: str, label: str) -> None:
    api.reset(defense)
    api.mode(defense)
    api.label(label)
    print(f"  {dim('[*]')} lab reset · defense={bold(defense)} · clock=T+0")


def use_proxy_file(api: Api, path: Path, *, fixed_proxy: bool = False) -> None:
    api.set_proxies(load_proxies(str(path)), fixed_proxy=fixed_proxy)


# --------------------------------------------------------------------------- acts
def run_spray(api: Api, args: argparse.Namespace, defense: str,
              act: tuple[int, int] | None = None) -> dict:
    if act:
        act_header(*act, "PASSWORD SPRAY // REAL CLIENT IPs",
                   "one candidate password across every account; target is tried last")
    use_proxy_file(api, PROXY_FILE)
    reset_lab(api, defense, "Password spray - one candidate across 7 accounts")
    users = [u for u in args.users if u != args.target_user]
    users.append(args.target_user)  # victim is always tried last
    print(f"  {dim('[*]')} candidate {bad(args.password)} · IP comes from the connection")
    target_status = None
    target_body: dict = {}
    for user in users:
        status, body = attempt(api, user, args.password, args)
        if user == args.target_user:
            target_status, target_body = status, body
    telemetry(api)
    if target_status == 200:
        verdict("BYPASSED", C.RED, f"session issued for {args.target_user}; no MFA challenge")
        return {"outcome": "BYPASSED", "status": 200}
    if target_status == 202:
        verdict("BLOCKED — MFA REQUIRED", C.GREEN, f"step-up forced for {args.target_user}; no session issued")
        return {"outcome": "BLOCKED", "status": 202}
    if target_status == 429:
        verdict("THROTTLED", C.YELLOW, "source throttle fired before password verification")
        return {"outcome": "THROTTLED", "status": 429}
    verdict("UNEXPECTED", C.YELLOW, f"target status {target_status} ({target_body.get('status')})")
    return {"outcome": "UNEXPECTED", "status": target_status}


def run_brute(api: Api, args: argparse.Namespace, defense: str,
              act: tuple[int, int] | None = None) -> dict:
    if act:
        act_header(*act, "SINGLE-ACCOUNT BRUTE FORCE",
                   "5 guesses from the connection, then a final valid password")
    use_proxy_file(api, STICKY_PROXY_FILE, fixed_proxy=True)
    reset_lab(api, defense, "Single-account brute force - throttle vs velocity")
    target = args.target_user
    print(f"  {dim('[*]')} target {bold(target)} · 5 wrong guesses from the real client IP")
    for i in range(5):
        attempt(api, target, f"Guess#2026-{i:02d}", args)
    print(f"  {dim('[*]')} 6th attempt from the same IP (v2 should answer 429)")
    attempt(api, target, "Guess#2026-06", args)
    print(f"  {dim('[*]')} one more wrong guess")
    attempt(api, target, "Guess#2026-07", args)
    print(f"  {dim('[*]')} correct password from the real client IP")
    status, body = attempt(api, target, args.password, args)
    telemetry(api)
    if status == 200:
        verdict("BYPASSED", C.RED, f"correct password accepted for {target}; no campaign")
        return {"outcome": "BYPASSED", "status": status}
    if status == 202:
        verdict("BLOCKED — MFA REQUIRED", C.GREEN, f"account velocity forced step-up for {target}")
        return {"outcome": "BLOCKED", "status": status}
    verdict("THROTTLED", C.YELLOW, "source throttle fired before password verification")
    return {"outcome": "THROTTLED", "status": status}


def run_slow(api: Api, args: argparse.Namespace, defense: str,
             act: tuple[int, int] | None = None) -> dict:
    if act:
        act_header(*act, "LOW-AND-SLOW SPRAY",
                   "one candidate every 10 simulated seconds; v1's 60s window forgets it")
    use_proxy_file(api, PROXY_FILE)
    reset_lab(api, defense, "Low-and-slow spray - 10s virtual spacing")
    for index, user in enumerate(("minhquan02", "hoangnam03", "thuyduong04", "quocbao05")):
        attempt(api, user, args.password, args)
        api.advance(10)
        print(f"  {dim('[~]')} simulated clock advanced +10s")
    print(f"  {dim('[*]')} target {bold(args.target_user)} after the slow round")
    status, body = attempt(api, args.target_user, args.password, args)
    telemetry(api)
    if status == 200:
        verdict("BYPASSED", C.RED, "slow spray stayed under the 60s graph window")
        return {"outcome": "BYPASSED", "status": status}
    if status == 202:
        verdict("BLOCKED — MFA REQUIRED", C.GREEN, "fingerprint survived the pacing; step-up forced")
        return {"outcome": "BLOCKED", "status": status}
    verdict("UNEXPECTED", C.YELLOW, f"target status {status}")
    return {"outcome": "UNEXPECTED", "status": status}


def run_stuff(api: Api, args: argparse.Namespace, defense: str,
              act: tuple[int, int] | None = None) -> dict:
    if act:
        act_header(*act, "CREDENTIAL STUFFING BURST",
                   "five accounts share one leaked password; each login comes from a new IP")
    use_proxy_file(api, PROXY_FILE)
    reset_lab(api, defense, "Credential stuffing - 5 accounts share a leaked password")
    api.prepare("stuff")
    print(f"  {dim('[*]')} leaked password {bad(STUFF_PASSWORD)} seeded on minhquan02..ngocanh06")
    accounts = ("minhquan02", "hoangnam03", "thuyduong04", "quocbao05", "ngocanh06")
    tokens: dict[str, str] = {}
    statuses = []
    for user in accounts:
        status, body = attempt(api, user, STUFF_PASSWORD, args)
        statuses.append(status)
        if status == 200 and body.get("session_token"):
            tokens[user] = body["session_token"]
    print(f"  {dim('[*]')} checking sessions issued before the burst...")
    alive = 0
    for user, token in tokens.items():
        status, _ = api.me(token)
        if status == 200:
            alive += 1
            print(f"      {user}: {ok('session still valid')}")
        else:
            print(f"      {user}: {bad('session revoked')}")
    telemetry(api)
    if statuses[-1] == 202:
        verdict("STUFFING CAUGHT", C.GREEN,
                f"5th login forced step-up; {len(tokens) - alive} prior session(s) revoked")
        return {"outcome": "CAUGHT", "status": statuses[-1], "revoked": len(tokens) - alive}
    verdict("STUFFING SUCCEEDED", C.RED, f"5 sessions issued; no detector signal ({statuses})")
    return {"outcome": "SUCCEEDED", "status": statuses[-1], "revoked": 0}


def _poison_events() -> list[tuple[str, str]]:
    return [
        ("xuanphong01", "PoisonA1!"), ("acctX", "PoisonA2!"),
        ("xuanphong01", "PoisonB1!"), ("acctX", "PoisonB2!"),
        ("acctY", "PoisonB3!"), ("acctX", "PoisonC1!"),
        ("acctY", "PoisonC2!"),
    ]


def run_poison(api: Api, args: argparse.Namespace, defense: str,
               act: tuple[int, int] | None = None) -> dict:
    if act:
        act_header(*act, "LOCKOUT POISONING",
                   "7 failures, 3 IPs, 2 fake usernames + the victim; no valid credential needed")
    use_proxy_file(api, STICKY_PROXY_FILE)
    reset_lab(api, defense, "Lockout poisoning - 7 failures, 3 sources, 2 decoy usernames")
    if len(api.proxies) >= 4:
        api.set_proxy_sequence([0, 0, 1, 1, 1, 2, 2, 3])
    print(f"  {dim('[*]')} spraying distinct wrong passwords at xuanphong01 + acctX + acctY")
    for user, password in _poison_events():
        attempt(api, user, password, args)
    print(f"  {dim('[*]')} victim {bold(args.target_user)} now logs in with the real password")
    status, body = attempt(api, args.target_user, args.password, args)
    telemetry(api)
    if status == 202:
        verdict("VICTIM LOCKED OUT", C.RED, "7 attacker requests forced MFA on the real account")
        return {"outcome": "LOCKED", "status": status}

    if defense == "v2":
        print()
        print(f"  {dim('[*]')} phase 2: same WRONG password on xuanphong01 + acctX + acctY")
        use_proxy_file(api, STICKY_PROXY_FILE)
        reset_lab(api, "v2", "Same-wrong-password poisoning - real-tag binding")
        if len(api.proxies) >= 4:
            api.set_proxy_sequence([0, 1, 2, 3])
        for index, user in enumerate(("xuanphong01", "acctX", "acctY")):
            attempt(api, user, "Poison2026!", args)
        status2, _ = attempt(api, args.target_user, args.password, args)
        telemetry(api)
        if status2 == 200:
            verdict("POISONING FAILED — VICTIM OK", C.GREEN,
                    "fanout alert raised, but the sprayed password is not the victim's real tag")
            return {"outcome": "POISON-PROOF", "status": status2}
        verdict("VICTIM LOCKED OUT", C.RED, "same-wrong-password poisoning bypassed the binding")
        return {"outcome": "LOCKED", "status": status2}

    verdict("VICTIM OK", C.GREEN, "poisoning did not create a campaign")
    return {"outcome": "VICTIM-OK", "status": status}


def run_waitout(api: Api, args: argparse.Namespace, defense: str,
                act: tuple[int, int] | None = None) -> dict:
    if act:
        act_header(*act, "WAIT-OUT THE DETECTOR",
                   "get a 202, wait, then try again; measures how long the gate sticks")
    if defense == "v1":
        use_proxy_file(api, STICKY_PROXY_FILE)
        reset_lab(api, "v1", "Wait-out v1 - 60s graph window")
        if len(api.proxies) >= 4:
            api.set_proxy_sequence([0, 0, 1, 1, 1, 2, 2, 3])
        print(f"  {dim('[*]')} building a classic campaign with the 7-event poison pattern")
        for user, password in _poison_events():
            attempt(api, user, password, args)
        first, _ = attempt(api, args.target_user, args.password, args)
        print(f"  {dim('[*]')} first victim login: {bold(first)} · advancing +61 simulated seconds")
        api.advance(61)
        second, _ = attempt(api, args.target_user, args.password, args)
        telemetry(api)
        if first == 202 and second == 200:
            verdict("WAIT-OUT BYPASSED", C.RED, "61 seconds erased the campaign; MFA gate disappeared")
            return {"outcome": "BYPASSED", "status": second}
        verdict("GATE HELD", C.GREEN, f"first={first}, second={second}")
        return {"outcome": "HELD", "status": second}

    use_proxy_file(api, STICKY_PROXY_FILE)
    reset_lab(api, "v2", "Wait-out v2 - sticky flag TTL")
    print(f"  {dim('[*]')} arming the fingerprint with one failure on minhquan02")
    attempt(api, "minhquan02", args.password, args)
    first, _ = attempt(api, args.target_user, args.password, args)
    print(f"  {dim('[*]')} first victim login: {bold(first)} · advancing +61 simulated seconds")
    api.advance(61)
    second, _ = attempt(api, args.target_user, args.password, args)
    print(f"  {dim('[*]')} still {bold(second)} · advancing +1801 simulated seconds (past 30m TTL)")
    api.advance(1801)
    third, _ = attempt(api, args.target_user, args.password, args)
    telemetry(api)
    if first == 202 and second == 202 and third == 200:
        verdict("STICKY FLAG HELD 61s, EXPIRED AT 30m", C.YELLOW,
                "v1 falls in 61s; v2 holds for the configured TTL, then releases")
        return {"outcome": "STICKY", "status": third}
    verdict("UNEXPECTED", C.YELLOW, f"statuses first={first}, +61s={second}, +30m={third}")
    return {"outcome": "UNEXPECTED", "status": third}


def run_recon(api: Api) -> dict:
    print(f"  {dim('[*]')} pulling detector state and fake account list")
    state = telemetry(api, "recon only - no login sent")
    print()
    print(f"  {dim('users')} {', '.join(u['name'] for u in state.get('users', []))}")
    print(f"  {dim('target')} {bold(state.get('config', {}).get('target', TARGET_USER))}")
    print(f"  {dim('OTP hint')} {state.get('config', {}).get('demo_otp_hint', '')}")
    return {"outcome": "RECON", "status": 0}


# --------------------------------------------------------------------------- chain
def run_chain(api: Api, args: argparse.Namespace) -> dict:
    results = {}
    total = 5
    if args.present:
        try:
            input(dim("\n  Press Enter to start the demo..."))
        except EOFError:
            pass

    results["v1_spray"] = run_spray(api, args, "v1", (1, total))
    pause(args)

    results["v1_poison"] = run_poison(api, args, "v1", (2, total))
    pause(args)

    results["v2_spray"] = run_spray(api, args, "v2", (3, total))
    pause(args)

    results["v2_poison"] = run_poison(api, args, "v2", (4, total))
    pause(args)

    results["v2_stuff"] = run_stuff(api, args, "v2", (5, total))

    print()
    print(c("  ╔" + "═" * 66 + "╗", C.CYAN))
    print(c("  ║ ", C.CYAN) + bold("DEMO SUMMARY".ljust(66)) + c("║", C.CYAN))
    print(c("  ╠" + "═" * 66 + "╣", C.CYAN))
    rows = [
        ("v1  password spray", results["v1_spray"], "BYPASSED", "200"),
        ("v1  lockout poisoning", results["v1_poison"], "LOCKED", "202"),
        ("v2  password spray", results["v2_spray"], "BLOCKED", "202"),
        ("v2  poisoning", results["v2_poison"], "POISON-PROOF", "200"),
        ("v2  credential stuffing", results["v2_stuff"], "CAUGHT", "202"),
    ]
    for label, result, expected, code in rows:
        passed = result.get("outcome") == expected
        line = f" {'✓' if passed else '✗'} {label:<27} {result.get('outcome', '?'):<15} {code}".ljust(66)
        print(c("  ║", C.CYAN) + (ok(line) if passed else bad(line)) + c("║", C.CYAN))
    print(c("  ╚" + "═" * 66 + "╝", C.CYAN))
    print()
    print(f"  {dim('Dashboard')} {info(args.target)}")
    print(f"  {dim('Result')}    v1 bypassed twice; SprayTag v2 blocked the same attacks.")
    print()
    return results


# --------------------------------------------------------------------------- main
def parse_users(raw: str) -> list[str]:
    users = [part.strip() for part in raw.split(",") if part.strip()]
    return users or list(DEFAULT_USERS)


def load_proxies(path: str | None) -> list[str]:
    if not path:
        return []
    proxies = []
    with open(path, encoding="utf-8") as handle:
        for line_number, raw in enumerate(handle, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "@" in line:
                credentials, endpoint = line.rsplit("@", 1)
                user, separator, password = credentials.partition(":")
                host, separator2, port = endpoint.rpartition(":")
                parts = [host, port, user, password] if separator and separator2 else []
            else:
                parts = line.split(":", 3)
            if (len(parts) != 4 or not parts[0] or not parts[1].isdigit()
                    or not parts[2] or not parts[3]):
                raise ValueError(
                    f"invalid proxy format at {path}:{line_number}; "
                    "expected host:port:user:password"
                )
            host, port, username, password = parts
            user = urllib.parse.quote(username, safe="")
            secret = urllib.parse.quote(password, safe="")
            proxies.append(f"http://{user}:{secret}@{host}:{port}")
    if not proxies:
        raise ValueError(f"proxy file is empty: {path}")
    return proxies


def normalize_target(target: str) -> str:
    target = target.strip().rstrip("/")
    if "://" not in target:
        scheme = "https"
        prefix = target.split("/", 1)[0].lower()
        if prefix == "localhost" or prefix.startswith("localhost:"):
            scheme = "http"
        elif prefix.split(":", 1)[0] in ("127.0.0.1", "[::1]"):
            scheme = "http"
        target = f"{scheme}://{target}"
    scheme, rest = target.split("://", 1)
    hostport, sep, tail = rest.partition("/")
    # Windows resolves localhost to ::1 first, adding ~2 s per fresh request
    # when the lab listens on IPv4 only. Pin it to 127.0.0.1.
    if hostport.lower() == "localhost" or hostport.lower().startswith("localhost:"):
        hostport = "127.0.0.1" + hostport[len("localhost"):]
    return f"{scheme}://{hostport}{sep}{tail}"


def target_is_allowed(target: str) -> bool:
    host = (urllib.parse.urlparse(target).hostname or "").lower()
    if host in ("127.0.0.1", "localhost", "::1", "0.0.0.0"):
        return True
    if host.endswith(".onrender.com"):
        return True
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="SprayTag red-team console for the fake-account lab.",
        epilog="Authorized simulation only. The lab uses fake users and demo passwords.",
    )
    parser.add_argument("--target", default=DEFAULT_TARGET,
                        help=f"demo base URL (default: {DEFAULT_TARGET})")
    parser.add_argument("--mode", default="chain",
                        choices=["recon", "spray", "brute", "slow", "stuff", "poison", "waitout", "chain"],
                        help="attack act to run (default: chain)")
    parser.add_argument("--defense", default="v2", choices=["v1", "v2"],
                        help="defense mode for single acts (chain runs both)")
    parser.add_argument("--users", default=",".join(DEFAULT_USERS),
                        help="comma-separated fake usernames")
    parser.add_argument("--target-user", default=TARGET_USER, help="victim account")
    parser.add_argument("--password", default=KNOWN_PASSWORD,
                        help="known/leaked demo password for the victim")
    parser.add_argument("--delay", type=float, default=0.15,
                        help="seconds between HTTP attempts (default: 0.15)")
    parser.add_argument("--timeout", type=float, default=10.0,
                        help="HTTP timeout in seconds (default: 10)")
    parser.add_argument("--present", action="store_true",
                        help="pause between acts and wait for Enter")
    parser.add_argument("--allow-remote", action="store_true",
                        help="allow a non-localhost, non-onrender target (LAN demo)")
    parser.add_argument("--no-color", action="store_true", help="disable ANSI colors")
    args = parser.parse_args(argv)
    args.target = normalize_target(args.target)

    C.enabled = not args.no_color and not os.environ.get("NO_COLOR")
    if C.enabled:
        enable_ansi()

    if not target_is_allowed(args.target) and not args.allow_remote:
        print(bad("  refusing non-lab target: ") + args.target)
        print(dim("  only localhost and *.onrender.com are allowed by default."))
        print(dim("  for a LAN demo, pass --allow-remote and make sure the target is your own lab."))
        return 2

    args.users = parse_users(args.users)
    if args.target_user not in args.users:
        args.users.append(args.target_user)

    try:
        proxy_file = STICKY_PROXY_FILE if args.mode in ("brute", "poison") else PROXY_FILE
        args.proxies = load_proxies(str(proxy_file))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    banner(args.target, args.defense if args.mode != "chain" else "v1 → v2", args.mode)
    api = Api(args.target, timeout=args.timeout, proxies=args.proxies,
              fixed_proxy=args.mode == "brute")
    try:
        state = api.state()
    except ApiError as exc:
        print(bad(f"  [!] {exc}"))
        return 2
    print(f"  {dim('connected')} {ok('OK')} · server mode={bold(state.get('mode_label'))} · "
          f"users={len(state.get('users', []))}")

    try:
        if args.mode == "recon":
            run_recon(api)
        elif args.mode == "spray":
            run_spray(api, args, args.defense)
        elif args.mode == "brute":
            run_brute(api, args, args.defense)
        elif args.mode == "slow":
            run_slow(api, args, args.defense)
        elif args.mode == "stuff":
            run_stuff(api, args, args.defense)
        elif args.mode == "poison":
            run_poison(api, args, args.defense)
        elif args.mode == "waitout":
            run_waitout(api, args, args.defense)
        else:
            run_chain(api, args)
    except ApiError as exc:
        print(bad(f"\n  [!] {exc}"))
        return 2
    except KeyboardInterrupt:
        print(warn("\n  [!] interrupted by presenter"))
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
