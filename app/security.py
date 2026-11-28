"""Authentication, authorization, CSRF, rate limiting, encryption and audit logging."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import string
import threading
import time
from collections import defaultdict, deque
from typing import Optional

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request, Response

from app import config, db

SESSION_COOKIE = "__Host-ss_session" if config.IS_PROD else "ss_session"
ROLES = ("officer", "planner", "nutrition", "admin")
MAX_FAILED_LOGINS = 5
LOCK_SECONDS = 15 * 60

_hasher = PasswordHasher()  # Argon2id with library defaults
_fernet = Fernet(config.FIELD_ENCRYPTION_KEY.encode())
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


# ---------------------------------------------------------------- passwords
def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored: str, password: str) -> bool:
    try:
        return _hasher.verify(stored, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_problem(password: str) -> Optional[str]:
    if len(password) < 10:
        return "Password must be at least 10 characters."
    if len(password) > 128:
        return "Password is too long."
    classes = sum(any(ch in group for ch in password) for group in (string.ascii_lowercase, string.ascii_uppercase, string.digits))
    if classes < 2:
        return "Use a mix of letters and numbers."
    return None


def generate_password() -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(16))


# ---------------------------------------------------------------- field encryption
def encrypt(value: str) -> str:
    return _fernet.encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet.decrypt(token.encode()).decode()
    except InvalidToken:
        return ""


def keyed_hash(value: str) -> str:
    return hmac.new(config.SESSION_SECRET.encode(), value.encode(), hashlib.sha256).hexdigest()


def mask_phone(last2: str) -> str:
    return "XXXXXXXX" + last2


# ---------------------------------------------------------------- client ip
def client_ip(request: Request) -> str:
    """Azure App Service appends the real client address as the last X-Forwarded-For entry."""
    fwd = request.headers.get("x-forwarded-for", "") if config.IS_PROD else ""
    if fwd:
        ip = fwd.split(",")[-1].strip()
        if ip.count(":") == 1:  # strip port from IPv4:port
            ip = ip.split(":")[0]
        return ip[:64]
    return request.client.host if request.client else "unknown"


# ---------------------------------------------------------------- rate limiting
class RateLimiter:
    """Sliding-window limiter kept in memory (single instance on App Service F1)."""

    def __init__(self) -> None:
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window: int) -> bool:
        now = time.time()
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= now - window:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            if len(self._hits) > 50000:
                self._hits.clear()
            return True


limiter = RateLimiter()


def rate_limit(name: str, limit: int, window: int):
    def dep(request: Request) -> None:
        if not limiter.check(f"{name}:{client_ip(request)}", limit, window):
            raise HTTPException(status_code=429, detail="Too many requests. Wait a minute and try again.")
    return dep


# ---------------------------------------------------------------- audit
def audit(user_id: Optional[int], action: str, target: str = "", request: Optional[Request] = None) -> None:
    db.execute("INSERT INTO audit_log (user_id, action, target, ip, created_at) VALUES (?, ?, ?, ?, ?)",
               (user_id, action[:80], (target or "")[:200], client_ip(request) if request else None, time.time()))


# ---------------------------------------------------------------- sessions
def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(response: Response, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    now = time.time()
    db.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
    db.execute("INSERT INTO sessions (token_hash, user_id, csrf_token, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
               (_token_hash(token), user_id, csrf, now, now + config.SESSION_MAX_AGE))
    response.set_cookie(SESSION_COOKIE, token, max_age=config.SESSION_MAX_AGE, httponly=True,
                        secure=config.IS_PROD, samesite="strict", path="/")
    return csrf


def destroy_session(request: Request, response: Response) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))
    response.delete_cookie(SESSION_COOKIE, path="/", secure=config.IS_PROD, httponly=True, samesite="strict")


def destroy_user_sessions(user_id: int) -> None:
    db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


def _session_user(request: Request):
    token = request.cookies.get(SESSION_COOKIE)
    if not token or len(token) > 100:
        return None, None
    row = db.query_one(
        "SELECT s.csrf_token, s.expires_at, u.id, u.username, u.display_name, u.role, u.district_id, u.active "
        "FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?", (_token_hash(token),))
    if row is None or row["expires_at"] < time.time() or not row["active"]:
        return None, None
    user = {"id": row["id"], "username": row["username"], "display_name": row["display_name"],
            "role": row["role"], "district_id": row["district_id"]}
    return user, row["csrf_token"]


def optional_user(request: Request) -> Optional[dict]:
    user, _ = _session_user(request)
    return user


def current_user(request: Request) -> dict:
    user, csrf = _session_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Please sign in.")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        sent = request.headers.get("x-csrf-token", "")
        if not sent or not hmac.compare_digest(sent, csrf):
            raise HTTPException(status_code=403, detail="Your session check failed. Refresh the page and try again.")
    request.state.user = user
    return user


def require_roles(*roles: str):
    def dep(user: dict = Depends(current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="You do not have access to this.")
        return user
    return dep


def district_scope(user: dict, district_id: str) -> None:
    """Officers can act only in their own district; planners, nutrition staff and admins see all."""
    if user["role"] == "officer" and user["district_id"] != district_id:
        raise HTTPException(status_code=403, detail="This belongs to another district.")


# ---------------------------------------------------------------- login
def authenticate(username: str, password: str) -> Optional[dict]:
    row = db.query_one("SELECT * FROM users WHERE username = ?", (username,))
    now = time.time()
    if row is None:
        verify_password(_DUMMY_HASH, password)  # same timing whether or not the user exists
        return None
    if not row["active"] or row["locked_until"] > now:
        verify_password(_DUMMY_HASH, password)
        return None
    if verify_password(row["password_hash"], password):
        db.execute("UPDATE users SET failed_logins = 0, locked_until = 0 WHERE id = ?", (row["id"],))
        if _hasher.check_needs_rehash(row["password_hash"]):
            db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(password), row["id"]))
        return dict(row)
    failed = row["failed_logins"] + 1
    locked = now + LOCK_SECONDS if failed >= MAX_FAILED_LOGINS else 0
    db.execute("UPDATE users SET failed_logins = ?, locked_until = ? WHERE id = ?",
               (0 if locked else failed, locked, row["id"]))
    return None


# ---------------------------------------------------------------- same-origin check for public POSTs
def same_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin is None:
        return
    host = request.headers.get("host", "")
    if origin.split("://", 1)[-1] != host:
        raise HTTPException(status_code=403, detail="Request from another site was blocked.")
