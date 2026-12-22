"""Adding, editing, moving and deleting applications."""

from datetime import timedelta

from applytrack import models
from applytrack.security import utcnow

from .conftest import csrf_token


def test_adding_an_application_redirects_to_it(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(
        client, company="Bottega AI", role="Junior AI Engineer", location="Bologna, IT"
    )

    response = client.get(f"/applications/{application_id}")
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Bottega AI" in body
    assert "Junior AI Engineer" in body


def test_adding_writes_a_first_stage_event(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, company="Vela", role="Intern")

    events = db.execute(
        "SELECT status, note FROM stage_events WHERE application_id = ?", (application_id,)
    ).fetchall()
    assert len(events) == 1
    assert events[0]["status"] == "sent"


def test_company_and_role_are_required(client, sign_up, db):
    sign_up()
    token = csrf_token(client, "/applications/new")

    response = client.post("/applications/new", data={"csrf_token": token, "company": "", "role": ""})

    body = response.get_data(as_text=True)
    assert response.status_code == 400
    assert "Which company" in body
    assert "Which role" in body
    assert db.execute("SELECT COUNT(*) AS n FROM applications").fetchone()["n"] == 0


def test_a_broken_date_is_refused(client, sign_up, db):
    sign_up()
    token = csrf_token(client, "/applications/new")

    response = client.post(
        "/applications/new",
        data={"csrf_token": token, "company": "Acme", "role": "Dev", "applied_on": "31-02-2026"},
    )

    assert response.status_code == 400
    assert "real date" in response.get_data(as_text=True)
    assert db.execute("SELECT COUNT(*) AS n FROM applications").fetchone()["n"] == 0


def test_a_date_in_the_future_is_refused(client, sign_up):
    sign_up()
    token = csrf_token(client, "/applications/new")
    tomorrow = (utcnow().date() + timedelta(days=3)).isoformat()

    response = client.post(
        "/applications/new",
        data={"csrf_token": token, "company": "Acme", "role": "Dev", "applied_on": tomorrow},
    )

    assert "in the future" in response.get_data(as_text=True)


def test_a_link_without_a_scheme_gets_one(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, company="Acme", role="Dev", url="example.com/jobs/7")

    row = db.execute("SELECT url FROM applications WHERE id = ?", (application_id,)).fetchone()
    assert row["url"] == "https://example.com/jobs/7"


def test_empty_applied_on_defaults_to_today(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, company="Acme", role="Dev", applied_on="")

    row = db.execute("SELECT applied_on FROM applications WHERE id = ?", (application_id,)).fetchone()
    assert row["applied_on"] == utcnow().date().isoformat()


def test_editing_saves_the_changes(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, company="Acme", role="Dev")
    token = csrf_token(client, f"/applications/{application_id}/edit")

    response = client.post(
        f"/applications/{application_id}/edit",
        data={
            "csrf_token": token,
            "company": "Acme Srl",
            "role": "Backend Developer",
            "location": "Modena",
            "applied_on": "2026-12-05",
            "source": "referral",
            "status": "sent",
            "notes": "Asked for a CV in English.",
        },
    )

    assert response.status_code == 302
    row = db.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
    assert row["company"] == "Acme Srl"
    assert row["role"] == "Backend Developer"
    assert row["source"] == "referral"
    assert row["notes"] == "Asked for a CV in English."


def test_changing_the_stage_on_the_edit_form_is_logged(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, company="Acme", role="Dev")
    token = csrf_token(client, f"/applications/{application_id}/edit")

    client.post(
        f"/applications/{application_id}/edit",
        data={
            "csrf_token": token,
            "company": "Acme",
            "role": "Dev",
            "applied_on": "2026-12-01",
            "source": "linkedin",
            "status": "replied",
        },
    )

    events = db.execute(
        "SELECT status FROM stage_events WHERE application_id = ? ORDER BY id", (application_id,)
    ).fetchall()
    assert [event["status"] for event in events] == ["sent", "replied"]


def test_moving_a_stage_logs_the_note(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, company="Acme", role="Dev")
    token = csrf_token(client, f"/applications/{application_id}")

    client.post(
        f"/applications/{application_id}/stage",
        data={"csrf_token": token, "status": "interview", "note": "Call booked for Monday"},
    )

    row = db.execute("SELECT status FROM applications WHERE id = ?", (application_id,)).fetchone()
    assert row["status"] == "interview"
    last = db.execute(
        "SELECT status, note FROM stage_events WHERE application_id = ? ORDER BY id DESC LIMIT 1",
        (application_id,),
    ).fetchone()
    assert last["status"] == "interview"
    assert last["note"] == "Call booked for Monday"


def test_moving_to_the_same_stage_does_nothing(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, company="Acme", role="Dev")
    token = csrf_token(client, f"/applications/{application_id}")

    client.post(
        f"/applications/{application_id}/stage",
        data={"csrf_token": token, "status": "sent", "note": "again"},
    )

    count = db.execute(
        "SELECT COUNT(*) AS n FROM stage_events WHERE application_id = ?", (application_id,)
    ).fetchone()["n"]
    assert count == 1


def test_an_unknown_stage_is_refused(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, company="Acme", role="Dev")
    token = csrf_token(client, f"/applications/{application_id}")

    client.post(
        f"/applications/{application_id}/stage",
        data={"csrf_token": token, "status": "hired", "note": "x"},
    )

    row = db.execute("SELECT status FROM applications WHERE id = ?", (application_id,)).fetchone()
    assert row["status"] == "sent"


def test_a_follow_up_date_can_be_set_and_cleared(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, company="Acme", role="Dev")
    token = csrf_token(client, f"/applications/{application_id}")

    client.post(
        f"/applications/{application_id}/follow-up",
        data={"csrf_token": token, "follow_up_on": "2026-12-24"},
    )
    row = db.execute("SELECT follow_up_on FROM applications WHERE id = ?", (application_id,)).fetchone()
    assert row["follow_up_on"] == "2026-12-24"

    client.post(
        f"/applications/{application_id}/follow-up",
        data={"csrf_token": token, "action": "clear"},
    )
    row = db.execute("SELECT follow_up_on FROM applications WHERE id = ?", (application_id,)).fetchone()
    assert row["follow_up_on"] is None


def test_the_quick_follow_up_buttons_work(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, company="Acme", role="Dev")
    token = csrf_token(client, f"/applications/{application_id}")

    client.post(
        f"/applications/{application_id}/follow-up",
        data={"csrf_token": token, "action": "week"},
    )

    row = db.execute("SELECT follow_up_on FROM applications WHERE id = ?", (application_id,)).fetchone()
    expected = (utcnow().date() + timedelta(days=7)).isoformat()
    assert row["follow_up_on"] == expected


def test_a_nonsense_follow_up_date_is_refused(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, company="Acme", role="Dev")
    token = csrf_token(client, f"/applications/{application_id}")

    client.post(
        f"/applications/{application_id}/follow-up",
        data={"csrf_token": token, "follow_up_on": "next tuesday"},
    )

    row = db.execute("SELECT follow_up_on FROM applications WHERE id = ?", (application_id,)).fetchone()
    assert row["follow_up_on"] is None


def test_deleting_needs_the_company_name_typed(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, company="Bottega AI", role="Dev")
    token = csrf_token(client, f"/applications/{application_id}")

    client.post(
        f"/applications/{application_id}/delete",
        data={"csrf_token": token, "confirm": "bottega"},
    )

    assert db.execute("SELECT COUNT(*) AS n FROM applications WHERE id = ?", (application_id,)).fetchone()["n"] == 1


def test_deleting_removes_the_application_and_its_events(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, company="Bottega AI", role="Dev")
    token = csrf_token(client, f"/applications/{application_id}")

    response = client.post(
        f"/applications/{application_id}/delete",
        data={"csrf_token": token, "confirm": "Bottega AI"},
    )

    assert response.status_code == 302
    assert db.execute("SELECT COUNT(*) AS n FROM applications WHERE id = ?", (application_id,)).fetchone()["n"] == 0
    assert db.execute(
        "SELECT COUNT(*) AS n FROM stage_events WHERE application_id = ?", (application_id,)
    ).fetchone()["n"] == 0


def test_a_long_note_is_cut_rather_than_crashing(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, company="Acme", role="Dev", notes="x" * 5000)

    row = db.execute("SELECT notes FROM applications WHERE id = ?", (application_id,)).fetchone()
    assert len(row["notes"]) == 4000


def test_the_list_filters_by_stage(client, sign_up, add_via_form):
    sign_up()
    add_via_form(client, company="Waiting Ltd", role="Dev")
    interview_id = add_via_form(client, company="Talking Ltd", role="Dev")
    token = csrf_token(client, f"/applications/{interview_id}")
    client.post(f"/applications/{interview_id}/stage", data={"csrf_token": token, "status": "interview"})

    body = client.get("/applications?status=interview").get_data(as_text=True)
    assert "Talking Ltd" in body
    assert "Waiting Ltd" not in body


def test_the_list_searches_notes_too(client, sign_up, add_via_form):
    sign_up()
    add_via_form(client, company="One Ltd", role="Dev", notes="they use PyTorch")
    add_via_form(client, company="Two Ltd", role="Dev", notes="they use Excel")
    client.get("/applications")  # clear the "saved" message before reading the page

    body = client.get("/applications?q=pytorch").get_data(as_text=True)
    assert "One Ltd" in body
    assert "Two Ltd" not in body


def test_the_list_sorts_by_company(client, sign_up, add_via_form):
    sign_up()
    add_via_form(client, company="Zeta", role="Dev", applied_on="2026-12-01")
    add_via_form(client, company="Alpha", role="Dev", applied_on="2026-12-02")

    body = client.get("/applications?sort=company").get_data(as_text=True)
    assert body.index("Alpha") < body.index("Zeta")


def test_a_broken_filter_does_not_break_the_page(client, sign_up):
    sign_up()

    response = client.get("/applications?status=banana&sort=nonsense&source=nope")

    assert response.status_code == 200


def test_models_move_stage_refuses_a_stage_that_does_not_exist(db, make_user, add_application):
    user_id = make_user()
    application_id = add_application(user_id)

    assert models.move_stage(db, user_id, application_id, "promoted") is False
    assert models.get_application(db, user_id, application_id).status == "sent"


def test_the_stage_sort_follows_the_pipeline(db, make_user, add_application):
    """Sent first, rejected last: the alphabet would put interview at the top."""
    user_id = make_user()
    for status in ("offer", "sent", "rejected", "interview", "replied"):
        add_application(user_id, status=status)

    rows = models.list_applications(db, user_id, sort="stage")

    assert [row.status for row in rows] == ["sent", "replied", "interview", "offer", "rejected"]


def test_a_link_that_is_not_http_is_refused(client, sign_up, db):
    sign_up()

    token = csrf_token(client, "/applications/new")
    response = client.post(
        "/applications/new",
        data={
            "csrf_token": token,
            "company": "Acme",
            "role": "Dev",
            "url": "javascript:alert(document.cookie)",
        },
    )

    assert response.status_code == 400
    assert "A link has to start with http:// or https://." in response.get_data(as_text=True)
    assert db.execute("SELECT COUNT(*) AS n FROM applications").fetchone()["n"] == 0


def test_a_bare_domain_still_gets_https(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, url="bottega.example/jobs/42")

    row = db.execute("SELECT url FROM applications WHERE id = ?", (application_id,)).fetchone()

    assert row["url"] == "https://bottega.example/jobs/42"


def test_saving_an_empty_follow_up_date_clears_it(client, sign_up, add_via_form, db):
    sign_up()
    application_id = add_via_form(client, follow_up_on=(utcnow().date() + timedelta(days=3)).isoformat())

    token = csrf_token(client, f"/applications/{application_id}")
    client.post(
        f"/applications/{application_id}/follow-up",
        data={"csrf_token": token, "action": "set", "follow_up_on": ""},
    )

    row = db.execute("SELECT follow_up_on FROM applications WHERE id = ?", (application_id,)).fetchone()
    assert row["follow_up_on"] is None
