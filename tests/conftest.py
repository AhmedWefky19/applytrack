"""Shared fixtures: a throwaway database, a client, and helpers for both."""

import re
from datetime import datetime, timedelta, timezone

import pytest

from applytrack import models
from applytrack.app import create_app
from applytrack.db import connect
from applytrack.security import hash_password

PASSWORD = "a long enough passphrase"
CSRF_RE = re.compile(r'name="csrf_token" value="([^"]+)"')


def csrf_token(client, path: str = "/login") -> str:
    """Read the CSRF token a page was rendered with, the way a browser would."""
    html = client.get(path).get_data(as_text=True)
    match = CSRF_RE.search(html)
    assert match is not None, f"no csrf token on {path}"
    return match.group(1)


@pytest.fixture
def app(tmp_path):
    return create_app(str(tmp_path / "applytrack.db"), testing=True, demo_enabled=True)


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def second_client(app):
    """A second, completely independent browser session."""
    return app.test_client()


@pytest.fixture
def db(app):
    """A separate connection for asserting on what actually landed in SQLite."""
    conn = connect(app.config["APPLYTRACK_DB"])
    yield conn
    conn.close()


@pytest.fixture
def sign_up(client):
    """Register through the real form and stay signed in."""

    def _sign_up(email: str = "ahmed@example.com", password: str = PASSWORD, name: str = "Ahmed"):
        token = csrf_token(client, "/register")
        response = client.post(
            "/register",
            data={
                "csrf_token": token,
                "email": email,
                "display_name": name,
                "password": password,
                "password_confirm": password,
            },
        )
        return response

    return _sign_up


@pytest.fixture
def sign_in(client):
    """Sign in through the real form."""

    def _sign_in(email: str = "ahmed@example.com", password: str = PASSWORD):
        token = csrf_token(client, "/login")
        return client.post(
            "/login", data={"csrf_token": token, "email": email, "password": password}
        )

    return _sign_in


@pytest.fixture
def sign_up_as():
    """Register any given client, so a test can hold two sessions at once."""

    def _sign_up_as(browser, email: str, password: str = PASSWORD, name: str = "Test"):
        token = csrf_token(browser, "/register")
        return browser.post(
            "/register",
            data={
                "csrf_token": token,
                "email": email,
                "display_name": name,
                "password": password,
                "password_confirm": password,
            },
        )

    return _sign_up_as


@pytest.fixture
def sign_in_as():
    """Sign any given client in through the real form."""

    def _sign_in_as(browser, email: str, password: str = PASSWORD):
        token = csrf_token(browser, "/login")
        return browser.post(
            "/login", data={"csrf_token": token, "email": email, "password": password}
        )

    return _sign_in_as


@pytest.fixture
def add_via_form():
    """Add an application through the form and return its id."""

    def _add_via_form(browser, **fields):
        token = csrf_token(browser, "/applications/new")
        payload = {"csrf_token": token, "company": "Acme", "role": "Engineer", "source": "linkedin"}
        payload.update(fields)
        response = browser.post("/applications/new", data=payload)
        assert response.status_code == 302, response.get_data(as_text=True)[:400]
        return int(response.headers["Location"].rstrip("/").split("/")[-1])

    return _add_via_form


@pytest.fixture
def make_user(db):
    """Create a user directly, for tests that are not about the signup form."""

    def _make_user(email: str = "someone@example.com", password: str = PASSWORD, name: str = "Someone", demo: bool = False) -> int:
        return models.create_user(
            db, email=email, display_name=name, password_hash=hash_password(password), is_demo=demo
        )

    return _make_user


@pytest.fixture
def add_application(db):
    """Insert an application straight into the database for a given user."""

    def _add(user_id: int, *, days_ago: int = 3, when: datetime | None = None, **fields):
        moment = when or (datetime.now(timezone.utc) - timedelta(days=days_ago))
        payload = {
            "company": "Acme",
            "role": "Junior Engineer",
            "location": "Bologna, IT",
            "source": "linkedin",
            "url": "https://example.test/job",
            "notes": "",
        }
        payload.update(fields)
        return models.create_application(db, user_id, when=moment, **payload)

    return _add


@pytest.fixture
def demo_client(app):
    """A client already inside a demo sandbox."""
    client = app.test_client()
    token = csrf_token(client, "/login")
    client.post("/demo", data={"csrf_token": token})
    return client
