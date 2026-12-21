"""SprayDetectorV2 - credential-centric, identity-aware research prototype.

This is the "new direction" prototype for the distributed-spray IPS.  It keeps
the public methods/signals shape of the reference SprayDetector closely enough
for the lab server to use it, but replaces the core detection primitive:

  1. Keyed password fingerprints (HMAC-SHA256).  The plaintext password is
     never retained or logged.  A fingerprint that failed on
     >= fp_gate_threshold distinct accounts (default 1) becomes "armed": if
     that exact password later authenticates successfully anywhere, the login
     is forced through step-up.  >= fp_alert_threshold distinct accounts
     (default 3) inside fp_window (default 24h) additionally raises a fanout
     alert.  Source topology, pacing, proxy rotation and account overlap no
     longer matter.
  2. Real-password tag binding.  On a *successful* login the detector records
     HMAC_K(real password) as that account's tag.  An account is only forced
     into TOTP step-up by the fingerprint layer when its *real* password is
     the password currently being sprayed.  Spraying a wrong password and
     including the victim's username in the attempt list does NOT lock the
     victim out.
  3. Retroactive binding + session revocation.  If an account succeeds early
     in a spray round (ordering evasion) its tag is already known, so when the
     same password later fails on enough other accounts the account is flagged
     retroactively.  LabV2 revokes its password-authenticated sessions.
  4. Decayed per-account failure velocity (exponential half-life).  Gives
     single-account brute force and low-and-slow guessing a persistent cost
     that source rotation cannot reset.  This layer is advisory for the
     response tier (threshold crossing still creates a step-up campaign in the
     lab prototype; see REPORT.md for the availability trade-off).
  5. Success-burst signal.  Many first-time successful logins across distinct
     accounts and sources inside a window (credential stuffing) are flagged.
  6. Source-scoped throttle.  >= source_threshold failures from one IP inside
     source_window cause subsequent attempts from that IP to be answered 429
     *before* PBKDF2, without locking the account for other sources.
  7. Eviction-resistant state.  Enforcement decisions live in per-key decayed
     dictionaries, not in the global FIFO deque.  Flooding 512+ junk failures
     does not erase a sprayed fingerprint or a flagged account.

Integration note: the lab server must pass the submitted password to
record_failure()/record_success() (see lab_v2.py).  Only the keyed digest is
stored in memory inside the detector; the password itself is never stored.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from collections import Counter, deque
from time import monotonic

from detector import Campaign, Failure


class SprayDetectorV2:
    STRONG_REASONS = ("sprayed_password_used", "success_burst")

    def __init__(
        self,
        *,
        clock=monotonic,
        fp_key: bytes | None = None,
        fp_window: float = 86400.0,       # 24h: fanout alert accumulation window
        fp_gate_threshold: int = 1,       # prior failures w/ same password -> arm gate
        fp_alert_threshold: int = 3,      # distinct accounts -> fanout alert
        account_half_life: float = 3600.0,
        account_threshold: float = 5.0,
        flag_ttl: float = 1800.0,         # sticky risk memory
        success_window: float = 600.0,
        success_threshold: int = 5,
        success_min_sources: int = 3,
        source_threshold: int = 5,
        source_window: float = 60.0,
        max_fingerprints: int = 100_000,
    ):
        self.clock = clock
        self._fp_key = fp_key or secrets.token_bytes(32)
        self.fp_window = fp_window
        self.fp_gate_threshold = max(1, fp_gate_threshold)
        self.fp_alert_threshold = max(self.fp_gate_threshold, fp_alert_threshold)
        self.account_half_life = account_half_life
        self.account_threshold = account_threshold
        self.flag_ttl = flag_ttl
        self.success_window = success_window
        self.success_threshold = success_threshold
        self.success_min_sources = success_min_sources
        self.source_threshold = source_threshold
        self.source_window = source_window
        self.window = source_window
        self.max_fingerprints = max_fingerprints

        # Lightweight recent view kept only for diagnostics / UI compatibility.
        # It is never used for enforcement decisions, so FIFO eviction cannot
        # erase evidence that gates an account.
        self.failures = deque(maxlen=512)

        # Credential layer.
        self._fp_attempts: dict[str, dict[str, float]] = {}
        self._armed: dict[str, float] = {}         # fp -> gate eligibility until ts
        self._fanout: dict[str, float] = {}        # fp -> fanout alert until ts
        self._real_tag: dict[str, str] = {}        # account -> fp of verified password
        self._tag_holders: dict[str, set[str]] = {}  # fp -> accounts with that real tag

        # Identity layer.
        self._account_value: dict[str, tuple[float, float]] = {}
        self._account_ips: dict[str, deque] = {}
        self._account_surfaces: dict[str, set[str]] = {}
        self._flagged: dict[str, list] = {}        # account -> [until, reason]

        # Success layer.
        self._first_success: dict[str, tuple[float, str]] = {}
        self._successes: deque = deque(maxlen=2048)

        # Source layer.
        self._source_failures: dict[str, deque] = {}

    # ------------------------------------------------------------------ helpers
    def fingerprint(self, password: str) -> str:
        return hmac.new(self._fp_key, password.encode("utf-8"), hashlib.sha256).hexdigest()

    @staticmethod
    def _reason_base(reason: str) -> str:
        return reason.split("(", 1)[0]

    def _reason_rank(self, reason: str) -> int:
        return 2 if self._reason_base(reason) in self.STRONG_REASONS else 1

    def _flag(self, account: str, t: float, reason: str) -> None:
        """Sticky flag; keeps the strongest reason if several overlap."""
        until = t + self.flag_ttl
        current = self._flagged.get(account)
        if current is None or current[0] <= t:
            self._flagged[account] = [until, reason]
            return
        old_until, old_reason = current
        new_until = max(old_until, until)
        if self._reason_rank(reason) >= self._reason_rank(old_reason):
            self._flagged[account] = [new_until, reason]
        else:
            # A weaker observation must not renew a strong revocation.
            self._flagged[account] = [old_until, old_reason]

    def _remember_source(self, account: str, ip: str, surface: str) -> None:
        ips = self._account_ips.setdefault(account, deque(maxlen=32))
        if ip not in ips:
            ips.append(ip)
        self._account_surfaces.setdefault(account, set()).add(surface)

    def _flag_known_tag_holders(self, fp: str, t: float) -> None:
        for account in self._tag_holders.get(fp, ()):
            self._flag(account, t, "sprayed_password_used")

    def _observe_failure_fingerprint(self, account: str, password: str, t: float) -> None:
        fp = self.fingerprint(password)
        accounts = self._fp_attempts.get(fp)
        if accounts is None:
            accounts = {}
            self._fp_attempts[fp] = accounts
        cutoff = t - self.fp_window
        if accounts:
            for name in [name for name, seen in accounts.items() if seen <= cutoff]:
                del accounts[name]
        accounts[account] = t
        if len(accounts) >= self.fp_gate_threshold:
            # The password failed somewhere; if it later authenticates
            # successfully, the login must step up.
            self._armed[fp] = max(self._armed.get(fp, 0.0), t + self.flag_ttl)
            # Retroactively bind accounts whose real password equals this fp
            # (covers "hit the correct account first, keep spraying after").
            self._flag_known_tag_holders(fp, t)
        if len(accounts) >= self.fp_alert_threshold:
            # Classic fanout spray indicator (for alerting / dashboard).
            self._fanout[fp] = max(self._fanout.get(fp, 0.0), t + self.flag_ttl)
        if len(self._fp_attempts) > self.max_fingerprints:
            self._prune_fingerprints(t)

    def _prune_fingerprints(self, now: float) -> None:
        cutoff = now - self.fp_window
        for fp in list(self._fp_attempts):
            accounts = self._fp_attempts[fp]
            for name in [name for name, seen in accounts.items() if seen <= cutoff]:
                del accounts[name]
            if not accounts:
                del self._fp_attempts[fp]
        self._armed = {fp: until for fp, until in self._armed.items() if until > now}
        self._fanout = {fp: until for fp, until in self._fanout.items() if until > now}
        # Safety valve under memory pressure: evict least-recently-seen
        # fingerprints (10% at a time).  Documented residual trade-off: an
        # attacker willing to burn unique passwords can try to flush fresh
        # fingerprints this way.
        if len(self._fp_attempts) > self.max_fingerprints:
            ranked = sorted(
                self._fp_attempts,
                key=lambda fp: max(self._fp_attempts[fp].values()),
            )
            for fp in ranked[: max(1, len(ranked) // 10)]:
                del self._fp_attempts[fp]

    # ------------------------------------------------------------------ source layer
    def _note_source_failure(self, ip: str, t: float) -> None:
        dq = self._source_failures.get(ip)
        if dq is None:
            dq = deque(maxlen=max(self.source_threshold * 4, 16))
            self._source_failures[ip] = dq
        dq.append(t)
        while dq and dq[0] <= t - self.source_window:
            dq.popleft()

    def source_throttled(self, ip: str) -> bool:
        now = self.clock()
        dq = self._source_failures.get(ip)
        if not dq:
            return False
        while dq and dq[0] <= now - self.source_window:
            dq.popleft()
        return len(dq) >= self.source_threshold

    def source_retry_after(self, ip: str) -> float:
        now = self.clock()
        dq = self._source_failures.get(ip)
        if not dq or not self.source_throttled(ip):
            return 0.0
        return max(0.0, dq[0] + self.source_window - now)

    # ------------------------------------------------------------------ ingestion
    def record_failure(self, ip, account, surface, *, at=None, password=None) -> None:
        t = self.clock() if at is None else at
        self.failures.append(Failure(ip, account, surface, t))

        self._note_source_failure(ip, t)

        value, last = self._account_value.get(account, (0.0, t))
        value = value * 0.5 ** (max(0.0, t - last) / self.account_half_life) + 1.0
        self._account_value[account] = (value, t)
        self._remember_source(account, ip, surface)
        if value >= self.account_threshold:
            self._flag(account, t, f"account_velocity({value:.1f})")

        if password is not None:
            self._observe_failure_fingerprint(account, password, t)

    def record_success(self, ip, account, surface, *, at=None, password=None) -> None:
        t = self.clock() if at is None else at
        self._remember_source(account, ip, surface)

        if password is not None:
            fp = self.fingerprint(password)
            # Only reached after the server verified the password: this is the
            # account's real credential tag (refreshed on password change).
            old_fp = self._real_tag.get(account)
            if old_fp is not None and old_fp != fp:
                self._tag_holders.get(old_fp, set()).discard(account)
            self._real_tag[account] = fp
            self._tag_holders.setdefault(fp, set()).add(account)
            if self._armed.get(fp, 0.0) > t:
                self._flag(account, t, "sprayed_password_used")

        self._successes.append((t, ip, account, surface))
        self._first_success.setdefault(account, (t, ip))
        cutoff = t - self.success_window
        while self._successes and self._successes[0][0] <= cutoff:
            self._successes.popleft()
        fresh = set()
        for _seen_t, _seen_ip, name, _surface in self._successes:
            first_t, _first_ip = self._first_success[name]
            if first_t > cutoff:
                fresh.add(name)
        sources = {entry[1] for entry in self._successes if entry[2] in fresh}
        if len(fresh) >= self.success_threshold and len(sources) >= self.success_min_sources:
            for name in fresh:
                self._flag(name, t, f"success_burst({len(fresh)} accounts)")

    # ------------------------------------------------------------------ signals
    def signals(self) -> dict:
        now = self.clock()
        self._flagged = {a: v for a, v in self._flagged.items() if v[0] > now}
        self._armed = {fp: until for fp, until in self._armed.items() if until > now}
        self._fanout = {fp: until for fp, until in self._fanout.items() if until > now}

        # Advisory counters kept for UI compatibility with v1.
        recent = [e for e in self.failures if e.at > now - self.window]
        ip_counts = Counter(e.ip for e in recent)
        decayed = {
            account: value * 0.5 ** (max(0.0, now - last) / self.account_half_life)
            for account, (value, last) in self._account_value.items()
        }
        strong_accounts = {name for name, (_, reason) in self._flagged.items()
                           if self._reason_base(reason) in self.STRONG_REASONS}
        campaigns = []
        for group, score in ((strong_accounts, 95), (set(self._flagged) - strong_accounts, 75)):
            if not group:
                continue
            targets = tuple(sorted(group))
            source_pool = set()
            surfaces_pool = set()
            for name in targets:
                source_pool.update(self._account_ips.get(name, ()))
                surfaces_pool.update(self._account_surfaces.get(name, ()))
            sources = tuple(sorted(source_pool))[:64]
            surfaces = tuple(sorted(surfaces_pool))
            reason = "; ".join(f"{name}={self._flagged[name][1]}" for name in targets)[:500]
            campaigns.append(Campaign(sources, targets, surfaces, 0, score, reason))

        return {
            "ip_threshold": sorted(ip for ip, count in ip_counts.items()
                                   if count >= self.source_threshold),
            "account_threshold": sorted(account for account, value in decayed.items()
                                        if value >= self.account_threshold),
            "campaigns": campaigns,
            "revoke_accounts": sorted(strong_accounts),
            "flagged_accounts": {a: round(v[0] - now, 1) for a, v in sorted(self._flagged.items())},
            "account_risk": {a: round(v, 2) for a, v in sorted(decayed.items()) if v >= 1.0},
            "tracked_fingerprints": len(self._fp_attempts),
            "armed_fingerprints": len(self._armed),
            "fanout_fingerprints": len(self._fanout),
        }
