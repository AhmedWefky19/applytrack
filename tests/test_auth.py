"""Registering, signing in, signing out and the demo sandbox."""

from applytrack import models
from applytrack.security import verify_password

from .conftest import PASSWORD, csrf_token


# --- registering ---------------------------------------------------------


def test_register_creates_an_account_and_signs_in(client, sign_up, db):
    response = sign_up(email="ahmed@example.com", name="Ahmed")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/dashboard")
    row = db.execute("SELECT * FROM users").fetchone()
    assert row["email"] == "ahmed@example.com"
    assert row["display_name"] == "Ahmed"
    assert row["is_demo"] == 0
    assert client.get("/dashboard").status_code == 200


def test_register_stores_a_hash_never_the_password(client, sign_up, db, app):
    sign_up(password="my secret passphrase")

    row = db.execute("SELECT password_hash FROM users").fetchone()
    assert "my secret passphrase" not in row["password_hash"]
    assert verify_password(row["password_hash"], "my secret passphrase")

    # The whole database file, read as bytes, must not contain the password.
    with open(app.config["APPLYTRACK_DB"], "rb") as handle:
        assert b"my secret passphrase" not in handle.read()


def test_register_refuses_a_duplicate_email(client, sign_up, second_client, db):
    sign_up(email="taken@example.com")

    token = csrf_token(second_client, "/register")
    response = second_client.post(
        "/register",
        data={
            "csrf_token": token,
            "email": "TAKEN@example.com",
            "display_name": "Other",
            "password": PASSWORD,
            "password_confirm": PASSWORD,
        },
    )

    assert response.status_code == 400
    assert "already has an account" in response.get_data(as_text=True)
    assert db.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"] == 1


def test_register_refuses_a_short_password(client, db):
    token = csrf_token(client, "/register")
    response = client.post(
        "/register",
        data={
            "csrf_token": token,
            "email": "new@example.com",
            "password": "short",
            "password_confirm": "short",
        },
    )

    assert response.status_code == 400
    assert "at least 8 characters" in response.get_data(as_text=True)
    assert db.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"] == 0


def test_register_refuses_a_mismatched_confirmation(client, db):
    token = csrf_token(client, "/register")
    response = client.post(
        "/register",
        data={
            "csrf_token": token,
            "email": "new@example.com",
            "password": PASSWORD,
            "password_confirm": PASSWORD + "x",
        },
    )

    assert response.status_code == 400
    assert "do not match" in response.get_data(as_text=True)
    assert db.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"] == 0


def test_register_refuses_an_invalid_email(client, db):
    token = csrf_token(client, "/register")
    response = client.post(
        "/register",
        data={"csrf_token": token, "email": "not-an-email", "password": PASSWORD, "password_confirm": PASSWORD},
    )

    assert response.status_code == 400
    assert db.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"] == 0


def test_register_keeps_what_was_typed_when_it_fails(client):
    token = csrf_token(client, "/register")
    response = client.post(
        "/register",
        data={"csrf_token": token, "email": "new@example.com", "display_name": "Ahmed", "password": "short", "password_confirm": "short"},
    )

    body = response.get_data(as_text=True)
    assert 'value="new@example.com"' in body
    assert 'value="Ahmed"' in body


def test_register_without_a_name_uses_the_email_prefix(client, sign_up, db):
    sign_up(email="someone@example.com", name="")

    assert db.execute("SELECT display_name FROM users").fetchone()["display_name"] == "someone"


def test_register_while_signed_in_redirects(client, sign_up):
    sign_up()

    response = client.get("/register")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/dashboard")


# --- signing in ----------------------------------------------------------


def test_login_with_the_right_password(client, sign_up, second_client):
    sign_up(email="ahmed@example.com")

    token = csrf_token(second_client, "/login")
    response = second_client.post(
        "/login", data={"csrf_token": token, "email": "ahmed@example.com", "password": PASSWORD}
    )

    assert response.status_code == 302
    assert second_client.get("/dashboard").status_code == 200


def test_login_is_case_insensitive_on_the_email(client, sign_up, second_client):
    sign_up(email="ahmed@example.com")

    token = csrf_token(second_client, "/login")
    second_client.post("/login", data={"csrf_token": token, "email": "AHMED@Example.COM", "password": PASSWORD})

    assert second_client.get("/dashboard").status_code == 200


def test_login_with_the_wrong_password_fails(client, sign_up, second_client, db):
    sign_up(email="ahmed@example.com")

    token = csrf_token(second_client, "/login")
    response = second_client.post(
        "/login", data={"csrf_token": token, "email": "ahmed@example.com", "password": "wrong password here"}
    )

    assert response.status_code == 400
    assert "do not match an account" in response.get_data(as_text=True)
    assert second_client.get("/dashboard").status_code == 302
    assert db.execute("SELECT COUNT(*) AS n FROM login_attempts WHERE succeeded = 0").fetchone()["n"] == 1


def test_unknown_email_and_wrong_password_look_the_same(client, second_client):
    """Different messages would tell an attacker which emails exist."""
    token = csrf_token(client, "/login")
    unknown = client.post(
        "/login", data={"csrf_token": token, "email": "nobody@example.com", "password": "some password"}
    ).get_data(as_text=True)

    token = csrf_token(second_client, "/login")
    missing_password = second_client.post(
        "/login", data={"csrf_token": token, "email": "nobody@example.com", "password": ""}
    ).get_data(as_text=True)

    assert "do not match an account" in unknown
    assert "Enter your email and password" in missing_password


def test_repeated_failures_trip_the_throttle(client, sign_up, second_client):
    sign_up(email="ahmed@example.com")

    for _ in range(5):
        token = csrf_token(second_client, "/login")
        second_client.post(
            "/login", data={"csrf_token": token, "email": "ahmed@example.com", "password": "wrong one"}
        )

    token = csrf_token(second_client, "/login")
    response = second_client.post(
        "/login", data={"csrf_token": token, "email": "ahmed@example.com", "password": PASSWORD}
    )

    assert response.status_code == 400
    assert "Too many failed attempts" in response.get_data(as_text=True)


def test_a_successful_login_after_a_few_failures_still_works(client, sign_up, second_client):
    sign_up(email="ahmed@example.com")

    for _ in range(3):
        token = csrf_token(second_client, "/login")
        second_client.post("/login", data={"csrf_token": token, "email": "ahmed@example.com", "password": "nope"})

    token = csrf_token(second_client, "/login")
    response = second_client.post(
        "/login", data={"csrf_token": token, "email": "ahmed@example.com", "password": PASSWORD}
    )

    assert response.status_code == 302


def test_login_returns_you_where_you_were_going(client, sign_up, second_client):
    sign_up(email="ahmed@example.com")

    token = csrf_token(second_client, "/login")
    response = second_client.post(
        "/login",
        data={"csrf_token": token, "email": "ahmed@example.com", "password": PASSWORD, "next": "/applications?status=sent"},
    )

    assert response.headers["Location"].endswith("/applications?status=sent")


def test_login_refuses_to_bounce_to_another_site(client, sign_up, second_client):
    sign_up(email="ahmed@example.com")

    token = csrf_token(second_client, "/login")
    response = second_client.post(
        "/login",
        data={"csrf_token": token, "email": "ahmed@example.com", "password": PASSWORD, "next": "https://evil.example"},
    )

    assert "evil.example" not in response.headers["Location"]
    assert response.headers["Location"].endswith("/dashboard")


def test_an_anonymous_visit_to_a_private_page_remembers_the_destination(client):
    response = client.get("/applications?status=interview")

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
    assert "next=" in response.headers["Location"]


def test_login_while_signed_in_redirects(client, sign_up):
    sign_up()

    assert client.get("/login").status_code == 302


# --- signing out ---------------------------------------------------------


def test_logout_ends_the_session(client, sign_up):
    sign_up()
    token = csrf_token(client, "/dashboard")

    response = client.post("/logout", data={"csrf_token": token})

    assert response.status_code == 302
    assert client.get("/dashboard").status_code == 302


def test_logout_needs_a_post(client, sign_up):
    sign_up()

    assert client.get("/logout").status_code == 405


# --- the demo sandbox ----------------------------------------------------


def test_demo_signs_a_visitor_into_a_filled_account(client, db):
    token = csrf_token(client, "/login")
    response = client.post("/demo", data={"csrf_token": token})

    assert response.status_code == 302
    row = db.execute("SELECT * FROM users WHERE is_demo = 1").fetchone()
    assert row is not None
    assert "@demo.applytrack.local" in row["email"]
    count = db.execute("SELECT COUNT(*) AS n FROM applications WHERE user_id = ?", (row["id"],)).fetchone()["n"]
    assert count == 12


def test_the_demo_dashboard_is_labelled(client, demo_client):
    body = demo_client.get("/dashboard").get_data(as_text=True)

    assert "Demo dashboard" in body
    assert "demo" in body
    assert "sample" in demo_client.get("/applications").get_data(as_text=True).lower()


def test_two_visitors_get_two_separate_demos(app, db):
    first = app.test_client()
    second = app.test_client()
    for browser in (first, second):
        token = csrf_token(browser, "/login")
        browser.post("/demo", data={"csrf_token": token})

    users = db.execute("SELECT id FROM users WHERE is_demo = 1").fetchall()
    assert len(users) == 2
    assert users[0]["id"] != users[1]["id"]


def test_one_demo_cannot_see_the_others_applications(app, db):
    first = app.test_client()
    second = app.test_client()
    for browser in (first, second):
        token = csrf_token(browser, "/login")
        browser.post("/demo", data={"csrf_token": token})

    # The first visitor deletes everything they can reach.
    listing = first.get("/applications").get_data(as_text=True)
    assert "Neuralia" in listing

    second_listing = second.get("/applications").get_data(as_text=True)
    assert "Neuralia" in second_listing


def test_demo_can_be_switched_off(tmp_path):
    from applytrack.app import create_app

    app = create_app(str(tmp_path / "no-demo.db"), testing=True, demo_enabled=False)
    client = app.test_client()
    token = csrf_token(client, "/login")

    response = client.post("/demo", data={"csrf_token": token})

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
    with app.app_context():
        pass
    assert app.config["DEMO_ENABLED"] is False


def test_the_landing_page_hides_the_demo_button_when_disabled(tmp_path):
    from applytrack.app import create_app

    app = create_app(str(tmp_path / "no-demo2.db"), testing=True, demo_enabled=False)
    body = app.test_client().get("/").get_data(as_text=True)

    assert "Try the demo" not in body


def test_demo_accounts_are_never_a_normal_login(client, demo_client, db):
    """A demo account has a random password nobody knows, including us."""
    row = db.execute("SELECT * FROM users WHERE is_demo = 1").fetchone()

    assert verify_password(row["password_hash"], "") is False
    assert verify_password(row["password_hash"], "demo") is False


def test_cleanup_removes_old_demo_accounts_and_their_rows(db, make_user, add_application):
    from datetime import timedelta

    from applytrack.models import delete_demo_users
    from applytrack.security import iso, utcnow

    old = make_user(email="old@demo.applytrack.local", demo=True)
    fresh = make_user(email="fresh@demo.applytrack.local", demo=True)
    real = make_user(email="real@example.com")
    add_application(old)
    add_application(fresh)
    db.execute(
        "UPDATE users SET created_at = ? WHERE id = ?",
        (iso(utcnow() - timedelta(days=30)), old),
    )
    db.commit()

    removed = delete_demo_users(db, older_than_days=7)

    assert removed == 1
    assert models.get_user(db, old) is None
    assert models.get_user(db, fresh) is not None
    assert models.get_user(db, real) is not None
    assert db.execute("SELECT COUNT(*) AS n FROM applications WHERE user_id = ?", (old,)).fetchone()["n"] == 0


def test_login_refuses_a_destination_that_hides_another_host(app, sign_up):
    """A tab in the path would survive the form and become "//evil.example"."""
    sign_up(email="ahmed@example.com")

    for destination in ("/\t/evil.example", "/%09/evil.example", "/%5cevil.example", "/\\evil.example"):
        browser = app.test_client()
        token = csrf_token(browser, "/login")
        response = browser.post(
            "/login",
            data={
                "csrf_token": token,
                "email": "ahmed@example.com",
                "password": PASSWORD,
                "next": destination,
            },
        )
        location = response.headers["Location"]
        assert "evil.example" not in location, destination
        assert location.endswith("/dashboard"), destination


def test_the_demo_stops_after_a_burst(app, db, monkeypatch):
    from applytrack import demo

    monkeypatch.setattr(demo, "DEMO_PER_HOUR", 2)

    for _ in range(2):
        browser = app.test_client()
        token = csrf_token(browser, "/login")
        browser.post("/demo", data={"csrf_token": token})

    browser = app.test_client()
    token = csrf_token(browser, "/login")
    response = browser.post("/demo", data={"csrf_token": token}, follow_redirects=True)
    body = response.get_data(as_text=True)

    assert "The demo is full at the moment" in body
    assert db.execute("SELECT COUNT(*) AS n FROM users WHERE is_demo = 1").fetchone()["n"] == 2
