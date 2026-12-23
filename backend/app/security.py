"""Passwords and sessions, using only the standard library."""

import hashlib
import hmac
import secrets
import time

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import LoginSession, User

SESSION_HOURS = 8
_SCRYPT = {"n": 2**14, "r": 8, "p": 1}
MAX_FAILURES, FAILURE_WINDOW = 5, 300  # five wrong passwords block a username for five minutes


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT).hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **_SCRYPT)
    return hmac.compare_digest(actual.hex(), digest)


_UNKNOWN_USER = hash_password(secrets.token_hex(8))  # same work for unknown names, so timing reveals nothing


class LoginThrottle:
    """In memory: enough for a single local server process."""

    def __init__(self):
        self.failures: dict[str, list[float]] = {}

    def blocked(self, username: str) -> bool:
        recent = [t for t in self.failures.get(username, []) if t > time.time() - FAILURE_WINDOW]
        self.failures[username] = recent
        return len(recent) >= MAX_FAILURES

    def failed(self, username: str) -> None:
        self.failures.setdefault(username, []).append(time.time())


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def authenticate(db: Session, username: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.username == username))
    stored = user.password_hash if user else ""  # empty: the account is closed
    valid = check_password(password, stored or _UNKNOWN_USER)
    return user if stored and valid else None


def open_session(db: Session, user: User) -> str:
    """Only a hash of the token is stored, so a leaked database gives no usable session."""
    now = int(time.time())
    db.execute(delete(LoginSession).where(LoginSession.expires_at < now))
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(token_hash=_digest(token), user_id=user.id, expires_at=now + SESSION_HOURS * 3600))
    return token


def session_user(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    query = select(User).join(LoginSession, LoginSession.user_id == User.id)
    return db.scalar(
        query.where(LoginSession.token_hash == _digest(token), LoginSession.expires_at > int(time.time()))
    )


def close_all_sessions(db: Session, user: User, keep: str | None = None) -> None:
    query = delete(LoginSession).where(LoginSession.user_id == user.id)
    db.execute(query.where(LoginSession.token_hash != _digest(keep)) if keep else query)


def close_session(db: Session, token: str | None) -> None:
    if token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == _digest(token)))
