"""Server-side sessions.

The cookie only carries a random token. The row in SQLite holds its SHA-256,
the user it belongs to, the CSRF secret for the forms and when it expires.
Deleting the row ends the session at once, which a signed cookie cannot do.

There is an anonymous session too, because the login form itself needs a CSRF
token before anybody is signed in.
"""

import json

from flask import current_app, g, request

from .security import (
    ANON_SESSION_LIFETIME,
    SESSION_LIFETIME,
    iso,
    new_token,
    parse_iso,
    prune_expired_sessions,
    token_fingerprint,
    utcnow,
)

COOKIE_NAME = "applytrack_session"


def _cookie_settings():
    return {
        "httponly": True,
        "samesite": "Lax",
        "secure": bool(current_app.config.get("SESSION_COOKIE_SECURE")),
        "path": "/",
    }


def load_session(conn):
    token = request.cookies.get(COOKIE_NAME, "")
    if not token:
        return None
    row = conn.execute(
        "SELECT * FROM sessions WHERE token_hash = ?", (token_fingerprint(token),)
    ).fetchone()
    if row is None:
        return None
    if parse_iso(row["expires_at"]) <= utcnow():
        with conn:
            conn.execute("DELETE FROM sessions WHERE id = ?", (row["id"],))
        return None
    return row


def ensure_session(conn):
    row = load_session(conn)
    if row is not None:
        return row, False

    # A visitor with no cookie gets a row here, so this is also the moment to
    # clear out the ones that have expired, before the table grows.
    prune_expired_sessions(conn)

    token = new_token()
    now = utcnow()
    with conn:
        cursor = conn.execute(
            "INSERT INTO sessions (token_hash, user_id, csrf_token, created_at, expires_at, user_agent) "
            "VALUES (?, NULL, ?, ?, ?, ?)",
            (
                token_fingerprint(token),
                new_token()[:40],
                iso(now),
                iso(now + ANON_SESSION_LIFETIME),
                (request.headers.get("User-Agent") or "")[:200],
            ),
        )
    _set_cookie(token, int(ANON_SESSION_LIFETIME.total_seconds()))
    row = conn.execute("SELECT * FROM sessions WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return row, True


def sign_in(conn, session_id, user_id):
    """Turn the anonymous session into a signed-in one, with a new token and
    a new CSRF secret, so anything issued before login stops working."""
    token = new_token()
    now = utcnow()
    with conn:
        conn.execute(
            "UPDATE sessions SET token_hash = ?, csrf_token = ?, user_id = ?, created_at = ?, expires_at = ? "
            "WHERE id = ?",
            (
                token_fingerprint(token),
                new_token()[:40],
                user_id,
                iso(now),
                iso(now + SESSION_LIFETIME),
                session_id,
            ),
        )
    _set_cookie(token, int(SESSION_LIFETIME.total_seconds()))


def sign_out(conn, session_id):
    with conn:
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    g.clear_cookie = True


def refresh_expiry(conn, row):
    expires = parse_iso(row["expires_at"])
    if (expires - utcnow()) < (SESSION_LIFETIME * 6 / 7):
        with conn:
            conn.execute(
                "UPDATE sessions SET expires_at = ? WHERE id = ?",
                (iso(utcnow() + SESSION_LIFETIME), row["id"]),
            )
        _set_cookie(request.cookies.get(COOKIE_NAME, ""), int(SESSION_LIFETIME.total_seconds()))


def _set_cookie(token, max_age):
    g.set_cookie = (COOKIE_NAME, token, max_age)


def attach_cookies(response):
    if getattr(g, "clear_cookie", False):
        response.delete_cookie(COOKIE_NAME, path="/")
    pending = getattr(g, "set_cookie", None)
    if pending:
        name, token, max_age = pending
        response.set_cookie(name, token, max_age=max_age, **_cookie_settings())
    return response


def prune(conn):
    return prune_expired_sessions(conn)


def flash(conn, session_id, message, kind="ok"):
    row = conn.execute("SELECT flash FROM sessions WHERE id = ?", (session_id,)).fetchone()
    try:
        pending = json.loads(row["flash"]) if row else []
    except (TypeError, ValueError):
        pending = []
    pending.append({"kind": kind, "message": message})
    with conn:
        conn.execute(
            "UPDATE sessions SET flash = ? WHERE id = ?",
            (json.dumps(pending[-6:], ensure_ascii=False), session_id),
        )


def take_flashes(conn, session_id):
    if not session_id:
        return []
    row = conn.execute("SELECT flash FROM sessions WHERE id = ?", (session_id,)).fetchone()
    if row is None or not row["flash"]:
        return []
    try:
        pending = json.loads(row["flash"])
    except ValueError:
        pending = []
    with conn:
        conn.execute("UPDATE sessions SET flash = '[]' WHERE id = ?", (session_id,))
    return pending
