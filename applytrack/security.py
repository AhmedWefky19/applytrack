"""Passwords, session tokens, CSRF tokens and the login throttle."""

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone

from werkzeug.security import check_password_hash, generate_password_hash

SESSION_LIFETIME = timedelta(days=14)
ANON_SESSION_LIFETIME = timedelta(hours=2)
MAX_FAILED_LOGINS = 5
LOGIN_WINDOW = timedelta(minutes=15)

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 200

# The obvious ones. Not a real check, just a speed bump.
COMMON_PASSWORDS = {
    "password", "password1", "password123", "12345678", "123456789",
    "1234567890", "qwerty123", "qwertyuiop", "letmein123", "iloveyou",
    "welcome123", "admin123", "abc12345", "football1", "princess1",
    "sunshine1", "dragon123", "monkey123", "baseball1", "trustno1",
}

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$")


def utcnow():
    return datetime.now(timezone.utc)


def iso(moment):
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def parse_iso(value):
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def hash_password(password):
    return generate_password_hash(password, method="scrypt")


def verify_password(password_hash, password):
    if not password_hash or not password:
        return False
    try:
        return check_password_hash(password_hash, password)
    except (ValueError, TypeError):
        return False


def password_problem(password):
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Use at least {MIN_PASSWORD_LENGTH} characters."
    if len(password) > MAX_PASSWORD_LENGTH:
        return f"Keep it under {MAX_PASSWORD_LENGTH} characters."
    if password.strip().lower() in COMMON_PASSWORDS:
        return "That password is on every leaked-password list. Pick another one."
    if password.isdigit():
        return "Digits alone are too easy. Mix in letters."
    return None


def email_problem(email):
    if not email:
        return "Enter your email."
    if len(email) > 254 or not EMAIL_RE.match(email):
        return "That does not look like an email address."
    return None


def new_token():
    return secrets.token_urlsafe(32)


def token_fingerprint(token):
    """Only the hash goes in the database, so a copy of it holds no live cookies."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def tokens_match(left, right):
    if not left or not right:
        return False
    return hmac.compare_digest(left, right)


def is_throttled(conn, email, now=None):
    now = now or utcnow()
    row = conn.execute(
        "SELECT COUNT(*) AS failures FROM login_attempts "
        "WHERE email = ? AND succeeded = 0 AND happened_at >= ?",
        (email, iso(now - LOGIN_WINDOW)),
    ).fetchone()
    return int(row["failures"]) >= MAX_FAILED_LOGINS


def record_attempt(conn, email, succeeded, ip="", now=None):
    now = now or utcnow()
    with conn:
        conn.execute(
            "INSERT INTO login_attempts (email, ip, succeeded, happened_at) VALUES (?, ?, ?, ?)",
            (email, ip[:64], 1 if succeeded else 0, iso(now)),
        )
        if succeeded:
            conn.execute("DELETE FROM login_attempts WHERE email = ? AND succeeded = 0", (email,))
        conn.execute("DELETE FROM login_attempts WHERE happened_at < ?", (iso(now - timedelta(days=30)),))


def prune_expired_sessions(conn, now=None):
    now = now or utcnow()
    with conn:
        cursor = conn.execute("DELETE FROM sessions WHERE expires_at < ?", (iso(now),))
    return cursor.rowcount or 0
