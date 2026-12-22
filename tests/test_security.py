"""Passwords, tokens, CSRF and the headers that go out with every response."""

from datetime import timedelta

import pytest

from applytrack import security, sessions
from applytrack.security import (
    email_problem,
    hash_password,
    is_throttled,
    password_problem,
    record_attempt,
    token_fingerprint,
    tokens_match,
    utcnow,
    verify_password,
)


# --- password hashing ----------------------------------------------------


def test_password_hash_is_not_the_password():
    hashed = hash_password("correct horse battery staple")

    assert "correct horse battery staple" not in hashed
    assert hashed.startswith("scrypt:")


def test_password_hash_is_salted():
    first = hash_password("same password twice")
    second = hash_password("same password twice")

    assert first != second
    assert verify_password(first, "same password twice")
    assert verify_password(second, "same password twice")


def test_verify_password_rejects_the_wrong_one():
    hashed = hash_password("the right one")

    assert verify_password(hashed, "the wrong one") is False
    assert verify_password(hashed, "") is False


def test_verify_password_survives_a_broken_hash():
    assert verify_password("not-a-hash", "anything") is False
    assert verify_password("", "anything") is False


@pytest.mark.parametrize(
    "password",
    ["short", "1234567", "password", "password123", "12345678901"],
)
def test_weak_passwords_are_refused(password):
    assert password_problem(password) is not None


def test_a_long_passphrase_is_accepted():
    assert password_problem("the rain in bologna") is None


def test_password_length_ceiling():
    assert password_problem("x" * (security.MAX_PASSWORD_LENGTH + 1)) is not None


@pytest.mark.parametrize("email", ["", "no-at-sign", "no@tld", "two@@at.com", "spaces in@mail.com"])
def test_bad_emails_are_refused(email):
    assert email_problem(email) is not None


@pytest.mark.parametrize("email", ["a@b.co", "ahmed.wefky@example.com", "first+tag@sub.domain.org"])
def test_good_emails_pass(email):
    assert email_problem(email) is None


# --- tokens --------------------------------------------------------------


def test_tokens_are_random_and_url_safe():
    tokens = {security.new_token() for _ in range(50)}

    assert len(tokens) == 50
    assert all(len(token) >= 32 for token in tokens)
    assert all("/" not in token and "+" not in token for token in tokens)


def test_the_database_never_holds_the_raw_token():
    token = security.new_token()
    fingerprint = token_fingerprint(token)

    assert fingerprint != token
    assert len(fingerprint) == 64
    assert token_fingerprint(token) == fingerprint


def test_token_comparison_is_strict():
    assert tokens_match("abc", "abc") is True
    assert tokens_match("abc", "abd") is False
    assert tokens_match("", "") is False
    assert tokens_match("abc", "") is False


# --- the login throttle --------------------------------------------------


def test_failures_are_counted_and_trip_the_throttle(db):
    email = "target@example.com"
    for _ in range(security.MAX_FAILED_LOGINS - 1):
        record_attempt(db, email, succeeded=False)

    assert is_throttled(db, email) is False

    record_attempt(db, email, succeeded=False)
    assert is_throttled(db, email) is True


def test_a_successful_login_clears_the_failures(db):
    email = "target@example.com"
    for _ in range(security.MAX_FAILED_LOGINS):
        record_attempt(db, email, succeeded=False)
    record_attempt(db, email, succeeded=True)

    assert is_throttled(db, email) is False


def test_old_failures_fall_out_of_the_window(db):
    email = "target@example.com"
    long_ago = utcnow() - security.LOGIN_WINDOW - timedelta(minutes=1)
    for _ in range(security.MAX_FAILED_LOGINS):
        record_attempt(db, email, succeeded=False, now=long_ago)

    assert is_throttled(db, email) is False


# --- CSRF ----------------------------------------------------------------


def test_a_post_without_a_csrf_token_is_refused(client, sign_up):
    sign_up()

    response = client.post("/applications/new", data={"company": "Acme", "role": "Dev"})

    assert response.status_code == 400
    assert "expired" in response.get_data(as_text=True).lower()


def test_a_post_with_the_wrong_csrf_token_is_refused(client, sign_up):
    sign_up()
    token = client.get("/applications/new").get_data(as_text=True)

    response = client.post(
        "/applications/new",
        data={"csrf_token": "not-the-right-token", "company": "Acme", "role": "Dev"},
    )

    assert response.status_code == 400
    assert token  # the page itself rendered fine


def test_a_csrf_failure_saves_nothing(client, sign_up, db):
    sign_up()
    client.post("/applications/new", data={"csrf_token": "wrong", "company": "Acme", "role": "Dev"})

    rows = db.execute("SELECT COUNT(*) AS n FROM applications").fetchone()
    assert rows["n"] == 0


def test_every_post_form_on_every_page_carries_a_token(client, sign_up):
    """A missed token is a form that silently cannot submit.

    GET forms (the filter bar, the search box) need no token: they change
    nothing. Every POST form must carry one.
    """
    sign_up()
    pages = ["/dashboard", "/applications", "/applications/new", "/applications/1", "/applications/1/edit"]

    for page in pages:
        html = client.get(page).get_data(as_text=True)
        for chunk in html.split("<form")[1:]:
            opening = chunk.split(">")[0]
            body = chunk.split("</form>")[0]
            if 'method="post"' in opening.lower():
                assert "csrf_token" in body, f"a POST form on {page} has no csrf token"


# --- sessions ------------------------------------------------------------


def test_login_rotates_the_session_token(client, sign_up, db):
    """Session fixation: the cookie from before login must stop working."""
    client.get("/login")  # an anonymous session, and its cookie
    before = client.get_cookie("applytrack_session").value
    sign_up()
    after = client.get_cookie("applytrack_session").value

    assert before != after

    old_fingerprint = token_fingerprint(before)
    row = db.execute("SELECT * FROM sessions WHERE token_hash = ?", (old_fingerprint,)).fetchone()
    assert row is None


def test_an_expired_session_is_anonymous(client, sign_up, db):
    sign_up()
    assert client.get("/dashboard").status_code == 200

    past = (utcnow() - timedelta(minutes=5)).isoformat(timespec="seconds")
    db.execute("UPDATE sessions SET expires_at = ?", (past,))
    db.commit()

    response = client.get("/dashboard")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_signing_out_deletes_the_row(client, sign_up, db):
    sign_up()
    token = csrf_token_of(client)
    client.post("/logout", data={"csrf_token": token})

    assert db.execute("SELECT COUNT(*) AS n FROM sessions WHERE user_id IS NOT NULL").fetchone()["n"] == 0
    assert client.get("/dashboard").status_code == 302


def csrf_token_of(client) -> str:
    """The token on the dashboard, which is where a signed-in form lives."""
    import re

    html = client.get("/dashboard").get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def test_prune_removes_only_expired_rows(db, make_user):
    user_id = make_user()
    now = utcnow()
    db.execute(
        "INSERT INTO sessions (token_hash, user_id, csrf_token, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
        ("deadbeef", user_id, "x", now.isoformat(), (now - timedelta(days=1)).isoformat()),
    )
    db.execute(
        "INSERT INTO sessions (token_hash, user_id, csrf_token, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
        ("livebeef", user_id, "y", now.isoformat(), (now + timedelta(days=1)).isoformat()),
    )
    db.commit()

    removed = sessions.prune(db)

    assert removed == 1
    assert db.execute("SELECT COUNT(*) AS n FROM sessions").fetchone()["n"] == 1


# --- response headers ----------------------------------------------------


def test_security_headers_are_present(client):
    response = client.get("/")

    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "script-src 'self'" in response.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]


def test_html_pages_are_not_cached(client, sign_up):
    sign_up()

    assert client.get("/dashboard").headers["Cache-Control"] == "no-store"


def test_the_session_cookie_is_http_only_and_lax(client):
    client.get("/login")
    cookie = client.get_cookie("applytrack_session")

    assert cookie.http_only is True
    assert cookie.same_site == "Lax"
    assert cookie.path == "/"


def test_the_session_cookie_carries_no_user_data(client, sign_up, db):
    sign_up()
    cookie = client.get_cookie("applytrack_session").value

    assert "ahmed" not in cookie.lower()
    assert "@" not in cookie


def test_a_new_visit_clears_sessions_that_have_expired(client, db):
    from applytrack.security import iso

    now = utcnow()
    db.execute(
        "INSERT INTO sessions (token_hash, user_id, csrf_token, created_at, expires_at) "
        "VALUES (?, NULL, ?, ?, ?)",
        ("abandoned", "csrf", iso(now - timedelta(days=2)), iso(now - timedelta(days=1))),
    )
    db.commit()

    client.get("/")

    left = db.execute("SELECT COUNT(*) AS n FROM sessions WHERE token_hash = ?", ("abandoned",)).fetchone()
    assert left["n"] == 0
