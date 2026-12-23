import json
import sqlite3
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from demo_lab import (
    CHALLENGE_ATTEMPTS,
    CHALLENGE_TTL,
    DEMO_OTP,
    DEMO_PASSWORDS,
    DEMO_USERS,
    SESSION_TTL,
    TARGET,
    DemoLab,
)
from demo_server import DemoHTTPServer, Handler
from detector import Campaign
from user_store import UserStore


ACCOUNT = TARGET
OTHER_ACCOUNT = next(account for account in DEMO_USERS if account != ACCOUNT)
CAMPAIGN = Campaign(
    sources=(),
    targets=(ACCOUNT,),
    surfaces=("api",),
    linked_pairs=0,
    risk_score=95,
    reason="synthetic detector signal for response tests",
)


class AuthResponseTests(unittest.TestCase):
    def setUp(self):
        database = sqlite3.connect(":memory:", check_same_thread=False)
        database.row_factory = sqlite3.Row
        self.addCleanup(database.close)
        self.enterContext(patch.object(UserStore, "_connect", return_value=database))
        with patch("demo_lab.UserStore", return_value=UserStore(Path(":memory:"))):
            self.lab = DemoLab(mode="v2")
        server = DemoHTTPServer(("127.0.0.1", 0), Handler, self.lab)
        self.addCleanup(server.server_close)
        worker = threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        )
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        self.connection = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
        self.addCleanup(self.connection.close)

    def request(self, method, path, body=None, *, token=None):
        headers = {"Content-Type": "application/json"}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        payload = json.dumps(body) if body is not None else None
        self.connection.request(method, path, body=payload, headers=headers)
        response = self.connection.getresponse()
        return response.status, json.loads(response.read())

    def login(self, account=ACCOUNT):
        return self.request(
            "POST", "/api/login",
            {"username": account, "password": DEMO_PASSWORDS[account]},
        )

    def verify_otp(self, challenge_id, code=DEMO_OTP):
        return self.request(
            "POST", "/api/verify_otp", {"challenge_id": challenge_id, "code": code}
        )

    def detector_signals(self, *, revoke=False):
        return patch.object(
            self.lab.detectors["v2"],
            "signals",
            return_value={
                "campaigns": [CAMPAIGN],
                "revoke_accounts": (ACCOUNT,) if revoke else (),
            },
        )

    def issue_challenge(self):
        with self.detector_signals():
            status, body = self.login()
        self.assertEqual((status, body["status"]), (202, "mfa_required"))
        self.assertNotIn("session_token", body)
        return body["challenge_id"]

    def test_otp_grants_session_and_consumes_challenge(self):
        challenge = self.issue_challenge()
        _, state = self.request("GET", "/api/state")
        self.assertEqual(state["stats"]["sessions"], 0)

        status, body = self.verify_otp(challenge)
        self.assertEqual((status, body["status"]), (200, "authenticated"))
        status, profile = self.request("GET", "/api/me", token=body["session_token"])
        self.assertEqual((status, profile["account"]), (200, ACCOUNT))
        self.assertEqual(
            self.verify_otp(challenge), (404, {"status": "challenge_not_found"})
        )
        _, state = self.request("GET", "/api/state")
        self.assertIn("mfa_passed", [event["result"] for event in state["events"]])

    def test_otp_attempt_limit_consumes_challenge(self):
        challenge = self.issue_challenge()
        for remaining in reversed(range(CHALLENGE_ATTEMPTS)):
            status, body = self.verify_otp(challenge, "incorrect")
            self.assertEqual((status, body["status"]), (401, "invalid_otp"))
            self.assertEqual(body["remaining_attempts"], remaining)
        self.assertEqual(
            self.verify_otp(challenge), (404, {"status": "challenge_not_found"})
        )
        _, state = self.request("GET", "/api/state")
        self.assertEqual(state["stats"]["sessions"], 0)

    def test_otp_expires_at_deadline(self):
        challenge = self.issue_challenge()
        # Advance only the clock to exercise expiry inside the OTP handler.
        self.lab.clock.advance(CHALLENGE_TTL)
        self.assertEqual(
            self.verify_otp(challenge), (401, {"status": "challenge_expired"})
        )
        self.assertEqual(
            self.verify_otp(challenge), (404, {"status": "challenge_not_found"})
        )

    def test_session_expires_at_deadline(self):
        status, body = self.login()
        self.assertEqual(status, 200)
        token = body["session_token"]
        status, _ = self.request("POST", "/api/advance", {"seconds": SESSION_TTL - 1})
        self.assertEqual(status, 200)
        self.assertEqual(self.request("GET", "/api/me", token=token)[0], 200)

        status, _ = self.request("POST", "/api/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        self.assertEqual(
            self.request("GET", "/api/me", token=token),
            (401, {"status": "invalid_session"}),
        )

    def test_revocation_removes_only_target_password_session(self):
        password_status, password_login = self.login()
        other_status, other_login = self.login(OTHER_ACCOUNT)
        otp_status, otp_login = self.verify_otp(self.issue_challenge())
        self.assertEqual((password_status, other_status, otp_status), (200, 200, 200))
        with self.detector_signals(revoke=True):
            status, _ = self.request("POST", "/api/advance", {"seconds": 0})
        self.assertEqual(status, 200)

        self.assertEqual(
            self.request("GET", "/api/me", token=password_login["session_token"]),
            (401, {"status": "invalid_session"}),
        )
        for login in (otp_login, other_login):
            with self.subTest(account=login["account"]):
                status, _ = self.request("GET", "/api/me", token=login["session_token"])
                self.assertEqual(status, 200)
        _, state = self.request("GET", "/api/state")
        self.assertIn("session_revoked", [event["result"] for event in state["events"]])
