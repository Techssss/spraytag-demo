"""SQLite-backed fake identity store for the demo lab.

The records look like an application directory, but every value is synthetic.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("DEMO_DB_PATH", ROOT / "spraytag.db"))

PROFILES = {
    "xuanphong01": ("Xuan Phong", "xuan.phong@example.test", "Security", "Analyst", "active"),
    "minhquan02": ("Minh Quan", "minh.quan@example.test", "Finance", "Accountant", "active"),
    "hoangnam03": ("Hoang Nam", "hoang.nam@example.test", "Sales", "Executive", "active"),
    "thuyduong04": ("Thuy Duong", "thuy.duong@example.test", "Engineering", "Developer", "active"),
    "quocbao05": ("Quoc Bao", "quoc.bao@example.test", "Operations", "Coordinator", "active"),
    "ngocanh06": ("Ngoc Anh", "ngoc.anh@example.test", "Marketing", "Specialist", "active"),
    "vietlong07": ("Viet Long", "viet.long@example.test", "Support", "Administrator", "active"),
}


class UserStore:
    def __init__(self, path: Path = DB_PATH) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    department TEXT NOT NULL,
                    role TEXT NOT NULL,
                    status TEXT NOT NULL,
                    password_salt BLOB NOT NULL,
                    password_digest BLOB NOT NULL,
                    mfa_enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )
            db.execute("DELETE FROM users WHERE username GLOB 'user0[1-7]'")

    @staticmethod
    def _hash(password: str, salt: bytes) -> bytes:
        return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 12_000)

    def ensure_user(self, username: str, password: str) -> None:
        profile = PROFILES[username]
        with self._connect() as db:
            exists = db.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone()
            if exists:
                return
            salt = secrets.token_bytes(16)
            db.execute(
                "INSERT INTO users (username, display_name, email, department, role, status, password_salt, password_digest) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (username, *profile, salt, self._hash(password, salt)),
            )

    def credentials(self, username: str) -> tuple[bytes, bytes] | None:
        with self._connect() as db:
            row = db.execute("SELECT password_salt, password_digest FROM users WHERE username = ?", (username,)).fetchone()
        return None if row is None else (row["password_salt"], row["password_digest"])

    def set_password(self, username: str, password: str) -> None:
        salt = secrets.token_bytes(16)
        with self._connect() as db:
            db.execute(
                "UPDATE users SET password_salt = ?, password_digest = ? WHERE username = ?",
                (salt, self._hash(password, salt), username),
            )

    def profiles(self) -> dict[str, dict[str, object]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT username, display_name, email, department, role, status, mfa_enabled, created_at FROM users ORDER BY username"
            ).fetchall()
        return {row["username"]: dict(row) for row in rows}
