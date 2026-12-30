"""Account authentication primitives for SmartEd.

Passwords use Argon2id. Browser sessions and one-time tokens are opaque random
secrets; only SHA-256 digests are persisted. Existing anonymous learner rows
are preserved and can be explicitly linked during registration.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

SESSION_DAYS = 14
TOKEN_HOURS = 1
_hasher = PasswordHasher()


class DuplicateEmailError(ValueError):
    """Registration was attempted with an email that is already in use."""


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def expiry(*, days: int = 0, hours: int = 0) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days, hours=hours)).isoformat()


class AuthStore:
    def __init__(self, database: Path):
        self.database = database
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    name TEXT NOT NULL,
                    grade INTEGER NOT NULL CHECK(grade IN (11,12)),
                    password_hash TEXT,
                    google_sub TEXT UNIQUE,
                    email_verified INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS auth_sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS email_verification_tokens (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    expires_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS password_reset_tokens (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    expires_at TEXT NOT NULL
                );
            """)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(learners)")}
            if "user_id" not in columns:
                db.execute("ALTER TABLE learners ADD COLUMN user_id TEXT REFERENCES users(id)")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_learners_user_id ON learners(user_id) WHERE user_id IS NOT NULL")

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def register(self, email: str, name: str, grade: int, password: str, guest_id: str | None = None):
        email = email.strip().lower()
        if len(password) < 12:
            raise ValueError("Password must contain at least 12 characters.")
        user_id = secrets.token_urlsafe(24)
        raw_token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc).isoformat()
        with self.connection() as db:
            inserted = db.execute(
                """INSERT INTO users(id,email,name,grade,password_hash,email_verified,created_at)
                   VALUES(?,?,?,?,?,0,?) ON CONFLICT(email) DO NOTHING""",
                (user_id, email, name.strip(), grade, _hasher.hash(password), now),
            )
            if not inserted.rowcount:
                raise DuplicateEmailError("Unable to create account with these details.")
            if guest_id:
                row = db.execute("SELECT user_id FROM learners WHERE id=?", (guest_id,)).fetchone()
                if row and row["user_id"] is None:
                    db.execute("UPDATE learners SET user_id=? WHERE id=?", (user_id, guest_id))
            if not guest_id or not db.execute("SELECT 1 FROM learners WHERE user_id=?", (user_id,)).fetchone():
                db.execute("INSERT INTO learners(id,name,grade,user_id) VALUES(?,?,?,?)",
                           (secrets.token_urlsafe(32), name.strip(), grade, user_id))
            db.execute("INSERT INTO email_verification_tokens VALUES(?,?,?)",
                       (digest(raw_token), user_id, expiry(hours=TOKEN_HOURS)))
        return {"user_id": user_id, "email": email, "verification_token": raw_token}


    def cancel_pending_registration(self, user_id: str, guest_id: str | None = None):
        """Remove an unverified account if email delivery failed; retain guest learning data."""
        with self.connection() as db:
            user = db.execute("SELECT email_verified FROM users WHERE id=?", (user_id,)).fetchone()
            if not user or user["email_verified"]:
                return
            db.execute("DELETE FROM email_verification_tokens WHERE user_id=?", (user_id,))
            db.execute("DELETE FROM auth_sessions WHERE user_id=?", (user_id,))
            if guest_id:
                db.execute("UPDATE learners SET user_id=NULL WHERE id=? AND user_id=?", (guest_id, user_id))
            db.execute("DELETE FROM learners WHERE user_id=?", (user_id,))
            db.execute("DELETE FROM users WHERE id=?", (user_id,))


    def issue_verification(self, email: str):
        """Issue a fresh verification token only for an existing unverified account."""
        raw = secrets.token_urlsafe(32)
        with self.connection() as db:
            row = db.execute(
                "SELECT id,email_verified FROM users WHERE email=?",
                (email.strip().lower(),)
            ).fetchone()
            if not row or row["email_verified"]:
                return None
            db.execute("DELETE FROM email_verification_tokens WHERE user_id=?", (row["id"],))
            db.execute(
                "INSERT INTO email_verification_tokens VALUES(?,?,?)",
                (digest(raw), row["id"], expiry(hours=TOKEN_HOURS))
            )
            return {"user_id": row["id"], "email": email.strip().lower(), "verification_token": raw}

    def verify_email(self, token: str) -> bool:
        with self.connection() as db:
            row = db.execute(
                "SELECT user_id,expires_at FROM email_verification_tokens WHERE token_hash=?",
                (digest(token),),
            ).fetchone()
            if not row or row["expires_at"] < datetime.now(timezone.utc).isoformat():
                return False
            db.execute("UPDATE users SET email_verified=1 WHERE id=?", (row["user_id"],))
            db.execute("DELETE FROM email_verification_tokens WHERE user_id=?", (row["user_id"],))
            return True

    def create_session(self, user_id: str) -> tuple[str, dict]:
        raw = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc).isoformat()
        with self.connection() as db:
            db.execute("INSERT INTO auth_sessions VALUES(?,?,?,?)",
                       (digest(raw), user_id, expiry(days=SESSION_DAYS), now))
            row = db.execute("SELECT id,email,name,grade,email_verified FROM users WHERE id=?", (user_id,)).fetchone()
        return raw, dict(row)

    def authenticate(self, raw: str | None):
        if not raw:
            return None
        with self.connection() as db:
            row = db.execute("""
                SELECT u.id,u.email,u.name,u.grade,u.email_verified
                FROM auth_sessions s JOIN users u ON u.id=s.user_id
                WHERE s.token_hash=? AND s.expires_at>?
            """, (digest(raw), datetime.now(timezone.utc).isoformat())).fetchone()
            return dict(row) if row else None

    def logout(self, raw: str | None):
        if raw:
            with self.connection() as db:
                db.execute("DELETE FROM auth_sessions WHERE token_hash=?", (digest(raw),))

    def logout_all(self, user_id: str):
        with self.connection() as db:
            db.execute("DELETE FROM auth_sessions WHERE user_id=?", (user_id,))

    def user_by_email(self, email: str):
        with self.connection() as db:
            row = db.execute("SELECT * FROM users WHERE email=?", (email.strip().lower(),)).fetchone()
            return dict(row) if row else None

    def verify_password(self, user: dict, password: str) -> bool:
        if not user or not user.get("password_hash"):
            return False
        try:
            return _hasher.verify(user["password_hash"], password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    def learner_id(self, user_id: str) -> str | None:
        with self.connection() as db:
            row = db.execute("SELECT id FROM learners WHERE user_id=?", (user_id,)).fetchone()
            return row["id"] if row else None

    def issue_reset(self, email: str):
        user = self.user_by_email(email)
        if not user:
            return None
        raw = secrets.token_urlsafe(32)
        with self.connection() as db:
            db.execute("DELETE FROM password_reset_tokens WHERE user_id=?", (user["id"],))
            db.execute("INSERT INTO password_reset_tokens VALUES(?,?,?)",
                       (digest(raw), user["id"], expiry(hours=TOKEN_HOURS)))
        return raw

    def reset_password(self, token: str, password: str) -> bool:
        if len(password) < 12:
            raise ValueError("Password must contain at least 12 characters.")
        with self.connection() as db:
            row = db.execute("SELECT user_id,expires_at FROM password_reset_tokens WHERE token_hash=?",
                             (digest(token),)).fetchone()
            if not row or row["expires_at"] < datetime.now(timezone.utc).isoformat():
                return False
            db.execute("UPDATE users SET password_hash=? WHERE id=?",
                       (_hasher.hash(password), row["user_id"]))
            db.execute("DELETE FROM password_reset_tokens WHERE user_id=?", (row["user_id"],))
            db.execute("DELETE FROM auth_sessions WHERE user_id=?", (row["user_id"],))
            return True

    def find_or_create_google_user(self, email: str, name: str, google_sub: str, grade: int = 11, guest_id: str | None = None):
        email = email.strip().lower()
        with self.connection() as db:
            row = db.execute("SELECT * FROM users WHERE google_sub=?", (google_sub,)).fetchone()
            if not row:
                row = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
                if row:
                    if not row["email_verified"]:
                        raise ValueError("Verify this email address before linking Google sign-in.")
                    db.execute("UPDATE users SET google_sub=? WHERE id=?", (google_sub, row["id"]))
                else:
                    user_id = secrets.token_urlsafe(24)
                    now = datetime.now(timezone.utc).isoformat()
                    db.execute("INSERT INTO users(id,email,name,grade,google_sub,email_verified,created_at) VALUES(?,?,?,?,?,1,?)",
                               (user_id, email, name[:60], grade, google_sub, now))
                    row = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
            if guest_id:
                guest = db.execute("SELECT user_id FROM learners WHERE id=?", (guest_id,)).fetchone()
                if guest and guest["user_id"] is None and not db.execute(
                    "SELECT 1 FROM learners WHERE user_id=?", (row["id"],)
                ).fetchone():
                    db.execute("UPDATE learners SET user_id=? WHERE id=?", (row["id"], guest_id))
            if not db.execute("SELECT 1 FROM learners WHERE user_id=?", (row["id"],)).fetchone():
                db.execute("INSERT INTO learners(id,name,grade,user_id) VALUES(?,?,?,?)",
                           (secrets.token_urlsafe(32), row["name"], row["grade"], row["id"]))
            return dict(row)
