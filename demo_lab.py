"""In-memory demo lab for the SprayTag Render deployment.

This module is deliberately self-contained and dependency-free:

  * detector.py       - the original v1 graph detector (copied verbatim)
  * detector_v2.py    - the SprayTag credential/identity detector
  * demo_lab.py       - fake accounts, sessions, challenges, virtual clock,
                        event feed and the v1/v2 response logic

Everything runs in one process and is safe to expose as a *fake* lab.  The
passwords are demo values, never real credentials, and password hashes are
PBKDF2 with a low iteration count so the presentation stays snappy.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
import time
from collections import Counter, deque
from dataclasses import asdict, dataclass
from typing import Any

from detector import SprayDetector
from detector_v2 import SprayDetectorV2
from user_store import UserStore

TARGET = "xuanphong01"
KNOWN_PASSWORD = "Summer2026!"          # the "leaked" candidate used in demos
STUFF_PASSWORD = "Leaked#2026"          # shared password for the stuffing act
DEMO_OTP = "246810"                     # fixed OTP for the legitimate-user path
SESSION_TTL = 300.0
CHALLENGE_TTL = 90.0
CHALLENGE_ATTEMPTS = 3

DEMO_USERS = ("xuanphong01", "minhquan02", "hoangnam03", "thuyduong04", "quocbao05", "ngocanh06", "vietlong07")
DEMO_PASSWORDS = {
    "xuanphong01": KNOWN_PASSWORD,
    "minhquan02": "Welcome2026!",
    "hoangnam03": "Password123!",
    "thuyduong04": "Company@2026",
    "quocbao05": "Dragon#2026",
    "ngocanh06": "Sunshine2026!",
    "vietlong07": "Qwerty2026!",
}

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.@-]{1,64}$")


class SimClock:
    """Monotonic virtual clock; the dashboard can fast-forward it."""

    def __init__(self) -> None:
        self._t = 0.0

    def __call__(self) -> float:
        return self._t

    def advance(self, seconds: float) -> float:
        self._t += max(0.0, float(seconds))
        return self._t

    def reset(self) -> None:
        self._t = 0.0


@dataclass
class Event:
    seq: int
    at: float
    mode: str
    source: str
    account: str
    surface: str
    result: str
    status: int
    latency_ms: float
    detail: str = ""


class DemoLab:
    """A tiny authentication service with v1/v2 defenses and fake users."""

    def __init__(self, mode: str = "v2") -> None:
        self.lock = threading.RLock()
        self.clock = SimClock()
        self.user_store = UserStore()
        self._dummy_salt = secrets.token_bytes(16)
        self._dummy_digest = hashlib.pbkdf2_hmac(
            "sha256", b"not-a-real-password", self._dummy_salt, 12_000
        )
        self._init_state(mode)

    # ------------------------------------------------------------------ setup
    def _init_state(self, mode: str) -> None:
        self.mode = mode if mode in ("v1", "v2") else "v2"
        self.detectors = {
            "v1": SprayDetector(window=60.0, threshold=5, clock=self.clock),
            "v2": SprayDetectorV2(clock=self.clock),
        }
        self.users: dict[str, dict[str, bytes]] = {}
        for name in DEMO_USERS:
            self._set_password_unlocked(name, DEMO_PASSWORDS[name])
        self.sessions: dict[str, dict[str, Any]] = {}
        self.challenges: dict[str, dict[str, Any]] = {}
        self.events: deque[Event] = deque(maxlen=800)
        self.stats: Counter[str] = Counter()
        self._seen_campaigns: dict[str, set[tuple]] = {"v1": set(), "v2": set()}
        self.seq = 0
        self.label = "Ready - waiting for red-team traffic"
        self.last_verdict: dict[str, Any] | None = None
        self.started_wall = time.time()

    def _set_password_unlocked(self, username: str, password: str) -> None:
        self.user_store.ensure_user(username, password)
        self.user_store.set_password(username, password)
        credentials = self.user_store.credentials(username)
        if credentials is not None:
            salt, digest = credentials
            self.users[username] = {"salt": salt, "digest": digest}

    def _verify(self, username: str, password: str) -> bool:
        user = self.users.get(username)
        if user is None:
            # Constant-shape dummy verification for unknown usernames.
            hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), self._dummy_salt, 12_000)
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), user["salt"], 12_000
        )
        return hmac.compare_digest(digest, user["digest"])

    # ------------------------------------------------------------------ helpers
    def _event(
        self,
        *,
        source: str,
        account: str,
        surface: str,
        result: str,
        status: int,
        latency_ms: float,
        detail: str = "",
        mode: str | None = None,
    ) -> Event:
        self.seq += 1
        event = Event(
            seq=self.seq,
            at=round(self.clock(), 2),
            mode=mode or self.mode,
            source=source,
            account=account,
            surface=surface,
            result=result,
            status=status,
            latency_ms=round(latency_ms, 1),
            detail=detail,
        )
        self.events.append(event)
        self.stats[result] += 1
        return event

    def _prune_sessions(self, now: float) -> None:
        for token in [t for t, s in self.sessions.items() if s["expires"] <= now]:
            self.sessions.pop(token, None)

        for key in [k for k, c in self.challenges.items() if c["expires"] <= now]:
            self.challenges.pop(key, None)

    def _new_session(self, account: str, source: str, surface: str, now: float,
                     *, method: str = "password") -> str:
        token = secrets.token_urlsafe(24)
        self.sessions[token] = {
            "account": account,
            "source": source,
            "surface": surface,
            "created": now,
            "method": method,
            "expires": now + SESSION_TTL,
            "mode": self.mode,
        }
        return token

    def _revoke_sessions(self, accounts: set[str] | tuple[str, ...], reason: str) -> int:
        targets = set(accounts)
        doomed = [t for t, s in self.sessions.items() if s["account"] in targets
                  and s["method"] == "password" and s["mode"] == self.mode]
        for token in doomed:
            self.sessions.pop(token, None)
        if doomed:
            self._event(
                source="-",
                account=",".join(sorted(targets))[:80],
                surface="-",
                result="session_revoked",
                status=0,
                latency_ms=0.0,
                detail=f"revoked {len(doomed)} session(s): {reason}"[:300],
            )
        return len(doomed)

    @staticmethod
    def _campaign_key(campaign) -> tuple:
        return (
            tuple(campaign.sources),
            tuple(campaign.targets),
            campaign.reason,
        )

    def _check_campaigns(self, mode: str) -> list:
        self._prune_sessions(self.clock())
        signals = self.detectors[mode].signals()
        campaigns = signals["campaigns"]
        seen = self._seen_campaigns[mode]
        keys = set()
        for campaign in campaigns:
            key = self._campaign_key(campaign)
            keys.add(key)
            if key in seen:
                continue
            seen.add(key)
            self._event(
                source=", ".join(campaign.sources)[:120] or "-",
                account=", ".join(campaign.targets)[:120] or "-",
                surface=", ".join(campaign.surfaces) or "-",
                result="campaign",
                status=0,
                latency_ms=0.0,
                detail=f"risk {campaign.risk_score}: {campaign.reason}"[:400],
                mode=mode,
            )
        self._seen_campaigns[mode] = keys
        if mode == "v2" and signals["revoke_accounts"]:
            self._revoke_sessions(set(signals["revoke_accounts"]), "strong account signal")
        return campaigns

    def _matching_campaign(self, campaigns: list, account: str):
        for campaign in campaigns:
            if account in campaign.targets:
                return campaign
        return None

    # ------------------------------------------------------------------ auth API
    def login(
        self,
        source: str,
        surface: str,
        username: str,
        password: str,
    ) -> tuple[int, dict[str, Any]]:
        with self.lock:
            started = time.perf_counter()
            username = (username or "").strip()
            surface = surface if surface in ("api", "web") else "api"
            if not USERNAME_RE.match(username):
                return 400, {"status": "invalid_request", "detail": "invalid username"}

            mode = self.mode
            detector = self.detectors[mode]

            if mode == "v2" and detector.source_throttled(source):
                retry = round(detector.source_retry_after(source), 1)
                self._event(
                    source=source,
                    account=username,
                    surface=surface,
                    result="rate_limited",
                    status=429,
                    latency_ms=(time.perf_counter() - started) * 1000,
                            detail=f"retry_after={retry}s",
                )
                return 429, {
                    "status": "rate_limited",
                    "retry_after": retry,
                    "mode": mode,
                    "detail": "source throttle fired before password verification",
                }

            if not self._verify(username, password):
                if mode == "v1":
                    detector.record_failure(source, username, surface)
                else:
                    detector.record_failure(
                        source, username, surface, password=password
                    )
                self._check_campaigns(mode)
                self._event(
                    source=source,
                    account=username,
                    surface=surface,
                    result="failure",
                    status=401,
                    latency_ms=(time.perf_counter() - started) * 1000,
                            detail="invalid_credentials",
                )
                return 401, {"status": "invalid_credentials", "mode": mode}

            if mode == "v2":
                detector.record_success(source, username, surface, password=password)
            campaigns = self._check_campaigns(mode)
            campaign = self._matching_campaign(campaigns, username)

            if campaign is not None:
                challenge_id = secrets.token_urlsafe(18)
                self.challenges[challenge_id] = {
                    "account": username,
                    "source": source,
                    "surface": surface,
                    "created": self.clock(),
                    "expires": self.clock() + CHALLENGE_TTL,
                    "attempts_left": CHALLENGE_ATTEMPTS,
                    "mode": mode,
                }
                self._event(
                    source=source,
                    account=username,
                    surface=surface,
                    result="mfa_required",
                    status=202,
                    latency_ms=(time.perf_counter() - started) * 1000,
                            detail=f"challenge issued: {campaign.reason[:180]}",
                )
                self.last_verdict = {
                    "verdict": "PROTECTED",
                    "account": username,
                    "mode": mode,
                    "at": round(self.clock(), 2),
                    "reason": campaign.reason[:220],
                }
                return 202, {
                    "status": "mfa_required",
                    "account": username,
                    "mode": mode,
                    "challenge_id": challenge_id,
                    "expires_in": int(CHALLENGE_TTL),
                    "reason": campaign.reason[:220],
                }

            token = self._new_session(username, source, surface, self.clock())
            self._event(
                source=source,
                account=username,
                surface=surface,
                result="success",
                status=200,
                latency_ms=(time.perf_counter() - started) * 1000,
                    detail="session issued",
            )
            self.last_verdict = {
                "verdict": "BYPASSED",
                "account": username,
                "mode": mode,
                "at": round(self.clock(), 2),
                "reason": "no active campaign for this account",
            }
            return 200, {
                "status": "authenticated",
                "account": username,
                "mode": mode,
                "session_token": token,
                "expires_in": int(SESSION_TTL),
            }

    def verify_otp(self, challenge_id: str, code: str) -> tuple[int, dict[str, Any]]:
        with self.lock:
            challenge = self.challenges.get(challenge_id)
            if challenge is None:
                return 404, {"status": "challenge_not_found"}
            if self.clock() >= challenge["expires"]:
                self.challenges.pop(challenge_id, None)
                return 401, {"status": "challenge_expired"}
            if challenge["attempts_left"] <= 0:
                self.challenges.pop(challenge_id, None)
                return 401, {"status": "challenge_exhausted"}

            if isinstance(code, str) and code.isascii() and hmac.compare_digest(code, DEMO_OTP):
                account = challenge["account"]
                token = self._new_session(
                    account, challenge["source"], challenge["surface"], self.clock(), method="otp"
                )
                self.challenges.pop(challenge_id, None)
                self._event(
                    source=challenge["source"],
                    account=account,
                    surface=challenge["surface"],
                    result="mfa_passed",
                    status=200,
                    latency_ms=0.0,
                        detail="demo OTP accepted",
                )
                self.last_verdict = {
                    "verdict": "MFA_PASSED",
                    "account": account,
                    "mode": challenge["mode"],
                    "at": round(self.clock(), 2),
                    "reason": "legitimate second factor completed",
                }
                return 200, {
                    "status": "authenticated",
                    "account": account,
                    "session_token": token,
                    "expires_in": int(SESSION_TTL),
                }

            challenge["attempts_left"] -= 1
            remaining = challenge["attempts_left"]
            if remaining <= 0:
                self.challenges.pop(challenge_id, None)
            self._event(
                source=challenge["source"],
                account=challenge["account"],
                surface=challenge["surface"],
                result="mfa_failed",
                status=401,
                latency_ms=0.0,
                detail=f"wrong OTP; remaining={remaining}",
            )
            return 401, {"status": "invalid_otp", "remaining_attempts": remaining}

    def me(self, token: str) -> tuple[int, dict[str, Any]]:
        with self.lock:
            self._prune_sessions(self.clock())
            session = self.sessions.get(token)
            if session is None:
                return 401, {"status": "invalid_session"}
            return 200, {
                "status": "ok",
                "account": session["account"],
                "mode": session["mode"],
                "expires_in": round(session["expires"] - self.clock(), 1),
            }

    # ------------------------------------------------------------------ controls
    def reset(self, mode: str = "v2") -> dict[str, Any]:
        with self.lock:
            self.clock.reset()
            self._init_state(mode)
            return self.state_unlocked()

    def set_mode(self, mode: str) -> dict[str, Any]:
        with self.lock:
            if mode not in ("v1", "v2"):
                raise ValueError("mode must be v1 or v2")
            if mode != self.mode:
                self.sessions.clear()
                self.challenges.clear()
                self.last_verdict = None
                self.mode = mode
            return self.state_unlocked()

    def advance(self, seconds: float) -> dict[str, Any]:
        with self.lock:
            seconds = max(0.0, min(float(seconds), 7 * 86400.0))
            self.clock.advance(seconds)
            self._check_campaigns(self.mode)
            self._prune_sessions(self.clock())
            return {"clock": round(self.clock(), 2), "advanced": seconds}

    def prepare(self, scenario: str) -> dict[str, Any]:
        with self.lock:
            if scenario == "stuff":
                for name in ("minhquan02", "hoangnam03", "thuyduong04", "quocbao05", "ngocanh06"):
                    self._set_password_unlocked(name, STUFF_PASSWORD)
                self.label = "Credential stuffing - 5 accounts share a leaked password"
            elif scenario == "spray":
                self._set_password_unlocked(TARGET, KNOWN_PASSWORD)
                self.label = "Password spray - leaked candidate wordlist"
            elif scenario == "restore-passwords":
                for name in DEMO_USERS:
                    self._set_password_unlocked(name, DEMO_PASSWORDS[name])
                self.label = "Passwords restored"
            else:
                raise ValueError("unknown scenario")
            return self.state_unlocked()

    def set_label(self, label: str) -> dict[str, Any]:
        with self.lock:
            self.label = str(label)[:120]
            return self.state_unlocked()

    def state(self) -> dict[str, Any]:
        with self.lock:
            return self.state_unlocked()

    def state_unlocked(self) -> dict[str, Any]:
        now = self.clock()
        self._prune_sessions(now)
        detector = self.detectors[self.mode]
        signals = detector.signals()
        campaigns = []
        for campaign in signals["campaigns"]:
            campaigns.append(
                {
                    "sources": list(campaign.sources),
                    "targets": list(campaign.targets),
                    "surfaces": list(campaign.surfaces),
                    "linked_pairs": campaign.linked_pairs,
                    "risk": campaign.risk_score,
                    "reason": campaign.reason,
                }
            )

        sessions_by_account = Counter(s["account"] for s in self.sessions.values())
        flagged = signals.get("flagged_accounts", {})
        risk = signals.get("account_risk", {})
        users = []
        profiles = self.user_store.profiles()
        for name in DEMO_USERS:
            profile = profiles.get(name, {})
            users.append(
                {
                    "name": name,
                    "display_name": profile.get("display_name", name),
                    "email": profile.get("email", ""),
                    "department": profile.get("department", ""),
                    "role": profile.get("role", ""),
                    "status": profile.get("status", "active"),
                    "mfa_enabled": bool(profile.get("mfa_enabled", 0)),
                    "sessions": sessions_by_account.get(name, 0),
                    "flagged": name in flagged,
                    "flag_ttl": flagged.get(name, 0),
                    "risk": risk.get(name, 0),
                    "target": name == TARGET,
                }
            )

        attempts = (
            self.stats["failure"]
            + self.stats["success"]
            + self.stats["mfa_required"]
            + self.stats["rate_limited"]
        )
        return {
            "mode": self.mode,
            "mode_label": (
                "Legacy graph v1" if self.mode == "v1" else "SprayTag v2"
            ),
            "clock": round(now, 2),
            "uptime_wall_s": round(time.time() - self.started_wall, 1),
            "label": self.label,
            "last_verdict": self.last_verdict,
            "users": users,
            "stats": {
                "attempts": attempts,
                "failures": self.stats["failure"],
                "successes": self.stats["success"],
                "mfa": self.stats["mfa_required"],
                "throttled": self.stats["rate_limited"],
                "campaigns": len(campaigns),
                "sessions": len(self.sessions),
                "challenges": len(self.challenges),
            },
            "events": [asdict(event) for event in list(self.events)[-180:]],
            "campaigns": campaigns,
            "signals": {
                "ip_threshold": list(signals.get("ip_threshold", [])),
                "account_threshold": list(signals.get("account_threshold", [])),
                "flagged_accounts": dict(flagged),
                "account_risk": dict(risk),
                "armed_fingerprints": int(signals.get("armed_fingerprints", 0)),
                "fanout_fingerprints": int(signals.get("fanout_fingerprints", 0)),
                "tracked_fingerprints": int(signals.get("tracked_fingerprints", 0)),
            },
            "config": {
                "target": TARGET,
                "users": list(DEMO_USERS),
                "demo_otp_hint": "fixed demo OTP: " + DEMO_OTP,
                "v1": {
                    "window_s": 60,
                    "threshold": 5,
                    "deque": 512,
                    "min_sources": 3,
                    "min_shared_accounts": 2,
                },
                "v2": {
                    "fp_window_s": 86400,
                    "fp_gate_threshold": 1,
                    "fp_alert_threshold": 3,
                    "account_half_life_s": 3600,
                    "account_threshold": 5.0,
                    "flag_ttl_s": 1800,
                    "success_window_s": 600,
                    "success_threshold": 5,
                    "source_threshold": 5,
                    "source_window_s": 60,
                },
            },
        }
