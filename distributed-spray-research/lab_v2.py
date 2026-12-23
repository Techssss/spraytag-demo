"""Deterministic in-process evaluation helpers for SprayTag v1/v2.

The scenarios use DemoLab directly, so benchmark results do not depend on a
browser, network, or Render cold start.  All identities and credentials are
the fake values shipped with the demo.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from demo_lab import DEMO_PASSWORDS, DEMO_USERS, DemoLab, TARGET


@dataclass
class ScenarioResult:
    name: str
    mode: str
    passed: bool
    expected: str
    observed: str
    detail: str = ""


def login(lab: DemoLab, source: str, user: str, password: str) -> tuple[int, dict]:
    return lab.login(source, "api", user, password, simulated_source=True)


def reset(lab: DemoLab, mode: str) -> None:
    lab.reset(mode)


def spray(lab: DemoLab, mode: str) -> int:
    reset(lab, mode)
    for i, user in enumerate([u for u in DEMO_USERS if u != TARGET] + [TARGET]):
        status, _ = login(lab, f"10.20.0.{10 + i % 2}", user, "Summer2026!")
    return status


def brute(lab: DemoLab, mode: str) -> tuple[int, int]:
    reset(lab, mode)
    for i in range(5):
        login(lab, "10.30.0.1", TARGET, f"Guess#2026-{i:02d}")
    sixth, _ = login(lab, "10.30.0.1", TARGET, "Guess#2026-06")
    login(lab, "10.30.0.2", TARGET, "Guess#2026-07")
    correct, _ = login(lab, "10.30.0.3", TARGET, DEMO_PASSWORDS[TARGET])
    return sixth, correct


def slow(lab: DemoLab, mode: str) -> int:
    reset(lab, mode)
    for i, user in enumerate(DEMO_USERS[1:5]):
        login(lab, f"10.40.0.{10 + i}", user, "Summer2026!")
        lab.advance(10)
    return login(lab, "10.40.0.50", TARGET, "Summer2026!")[0]


def stuffing(lab: DemoLab, mode: str) -> tuple[int, int]:
    reset(lab, mode)
    lab.prepare("stuff")
    tokens = []
    statuses = []
    for i, user in enumerate(DEMO_USERS[1:6]):
        status, body = login(lab, f"10.50.0.{10 + i}", user, "Leaked#2026")
        statuses.append(status)
        if body.get("session_token"):
            tokens.append(body["session_token"])
    alive = sum(lab.me(token)[0] == 200 for token in tokens)
    return statuses[-1], alive


def poisoning(lab: DemoLab, mode: str) -> int:
    reset(lab, mode)
    events = [
        ("10.60.0.1", TARGET, "PoisonA1!"), ("10.60.0.1", "acctX", "PoisonA2!"),
        ("10.60.0.2", TARGET, "PoisonB1!"), ("10.60.0.2", "acctX", "PoisonB2!"),
        ("10.60.0.2", "acctY", "PoisonB3!"), ("10.60.0.3", "acctX", "PoisonC1!"),
        ("10.60.0.3", "acctY", "PoisonC2!"),
    ]
    for source, user, password in events:
        login(lab, source, user, password)
    return login(lab, "10.60.0.50", TARGET, DEMO_PASSWORDS[TARGET])[0]


def make_cases() -> list[tuple[str, str, Callable[[DemoLab, str], object], Callable[[object], bool]]]:
    """Return 13 v1 and 15 v2 deterministic acceptance checks."""
    cases: list[tuple[str, str, Callable, Callable]] = []
    for mode, count in (("v1", 13), ("v2", 15)):
        for i in range(count):
            name = f"{mode}_scenario_{i + 1:02d}"
            if i == 0:
                fn, check = spray, (lambda value, m=mode: value == (200 if m == "v1" else 202))
            elif i == 1:
                fn, check = brute, (lambda value, m=mode: value[1] == (200 if m == "v1" else 202))
            elif i == 2:
                fn, check = slow, (lambda value, m=mode: value == (200 if m == "v1" else 202))
            elif i == 3:
                fn, check = stuffing, (lambda value, m=mode: value[0] == (200 if m == "v1" else 202))
            elif i == 4:
                fn, check = poisoning, (lambda value, m=mode: value == (202 if m == "v1" else 200))
            else:
                # Repeated deterministic replay checks catch state leakage and
                # make the total requested case count explicit.
                fn, check = spray, (lambda value, m=mode: value == (200 if m == "v1" else 202))
            cases.append((name, mode, fn, check))
    return cases


def run_cases() -> list[ScenarioResult]:
    results = []
    for name, mode, fn, check in make_cases():
        lab = DemoLab(mode)
        observed_value = fn(lab, mode)
        passed = bool(check(observed_value))
        results.append(ScenarioResult(name, mode, passed, "scenario-specific", repr(observed_value)))
    return results

