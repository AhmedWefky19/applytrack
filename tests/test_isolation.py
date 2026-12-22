"""One user must never reach another user's rows.

These are the tests that matter most in this app: every route that takes an
application id is tried with an id that belongs to somebody else.
"""

import pytest

from .conftest import csrf_token


@pytest.fixture
def two_users(client, second_client, sign_up_as, add_via_form):
    """Two signed-in browsers, each with one application."""
    sign_up_as(client, "first@example.com")
    first_id = add_via_form(
        client, company="First Company", role="First Role", applied_on="2026-12-01"
    )

    sign_up_as(second_client, "second@example.com")
    second_id = add_via_form(
        second_client, company="Second Company", role="Second Role", applied_on="2026-12-02", source="indeed"
    )

    return {
        "first": client,
        "first_id": first_id,
        "second": second_client,
        "second_id": second_id,
    }


def test_the_list_only_shows_your_own(two_users):
    body = two_users["first"].get("/applications").get_data(as_text=True)

    assert "First Company" in body
    assert "Second Company" not in body


def test_search_cannot_reach_across_accounts(two_users):
    body = two_users["first"].get("/applications?q=Second").get_data(as_text=True)

    assert "Second Company" not in body
    assert "No application matches" in body


def test_another_users_application_is_a_404_not_a_403(two_users):
    """A 403 would confirm that the id exists. A 404 says nothing."""
    response = two_users["first"].get(f"/applications/{two_users['second_id']}")

    assert response.status_code == 404


def test_another_users_edit_page_is_a_404(two_users):
    response = two_users["first"].get(f"/applications/{two_users['second_id']}/edit")

    assert response.status_code == 404


def test_you_cannot_edit_another_users_application(two_users, db):
    browser = two_users["first"]
    token = csrf_token(browser, "/dashboard")

    response = browser.post(
        f"/applications/{two_users['second_id']}/edit",
        data={
            "csrf_token": token,
            "company": "Hijacked",
            "role": "Hijacked",
            "applied_on": "2026-12-02",
            "source": "indeed",
            "status": "offer",
        },
    )

    assert response.status_code == 404
    row = db.execute("SELECT company FROM applications WHERE id = ?", (two_users["second_id"],)).fetchone()
    assert row["company"] == "Second Company"


def test_you_cannot_move_another_users_stage(two_users, db):
    browser = two_users["first"]
    token = csrf_token(browser, "/dashboard")

    response = browser.post(
        f"/applications/{two_users['second_id']}/stage",
        data={"csrf_token": token, "status": "offer", "note": "mine now"},
    )

    assert response.status_code == 404
    row = db.execute("SELECT status FROM applications WHERE id = ?", (two_users["second_id"],)).fetchone()
    assert row["status"] == "sent"


def test_you_cannot_delete_another_users_application(two_users, db):
    browser = two_users["first"]
    token = csrf_token(browser, "/dashboard")

    response = browser.post(
        f"/applications/{two_users['second_id']}/delete",
        data={"csrf_token": token, "confirm": "Second Company"},
    )

    assert response.status_code == 404
    assert db.execute("SELECT COUNT(*) AS n FROM applications WHERE id = ?", (two_users["second_id"],)).fetchone()["n"] == 1


def test_you_cannot_set_a_follow_up_on_another_users_row(two_users, db):
    browser = two_users["first"]
    token = csrf_token(browser, "/dashboard")

    response = browser.post(
        f"/applications/{two_users['second_id']}/follow-up",
        data={"csrf_token": token, "action": "week"},
    )

    assert response.status_code == 404
    row = db.execute("SELECT follow_up_on FROM applications WHERE id = ?", (two_users["second_id"],)).fetchone()
    assert row["follow_up_on"] is None


def test_the_export_only_contains_your_own_rows(two_users):
    csv_body = two_users["first"].get("/export.csv").get_data(as_text=True)

    assert "First Company" in csv_body
    assert "Second Company" not in csv_body


def test_the_export_ignores_an_id_belonging_to_someone_else(two_users):
    csv_body = two_users["first"].get(f"/export.csv?id={two_users['second_id']}").get_data(as_text=True)

    assert "Second Company" not in csv_body


def test_the_dashboard_counts_only_your_own(two_users):
    body = two_users["first"].get("/dashboard").get_data(as_text=True)

    assert "First Company" in body
    assert "Second Company" not in body


def test_deleting_your_own_leaves_the_other_alone(two_users, db):
    browser = two_users["first"]
    token = csrf_token(browser, "/dashboard")
    browser.post(
        f"/applications/{two_users['first_id']}/delete",
        data={"csrf_token": token, "confirm": "First Company"},
    )

    assert db.execute("SELECT COUNT(*) AS n FROM applications WHERE user_id = (SELECT id FROM users WHERE email = 'first@example.com')").fetchone()["n"] == 0
    assert db.execute("SELECT COUNT(*) AS n FROM applications WHERE id = ?", (two_users["second_id"],)).fetchone()["n"] == 1


def test_stage_events_are_scoped_to_the_owner(two_users, db):
    """The timeline query takes the user id too, not just the application id."""
    from applytrack import models

    first_user = db.execute("SELECT id FROM users WHERE email = 'first@example.com'").fetchone()["id"]

    assert models.timeline(db, first_user, two_users["second_id"]) == []
    assert models.get_application(db, first_user, two_users["second_id"]) is None


def test_a_signed_out_visitor_reaches_nothing(client, two_users, db):
    anonymous = client.application.test_client()

    for path in ("/dashboard", "/applications", "/applications/1", "/export.csv", "/applications/1/edit"):
        response = anonymous.get(path)
        assert response.status_code == 302, path
        assert "/login" in response.headers["Location"]
