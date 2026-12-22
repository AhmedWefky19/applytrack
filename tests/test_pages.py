"""Pages that render: the landing page, the shell, the error pages, the markup."""

import json
import re

from .conftest import csrf_token


def test_the_landing_page_explains_itself(client):
    body = client.get("/").get_data(as_text=True)

    assert "ApplyTrack" in body
    assert "Try the demo" in body
    assert "Create an account" in body


def test_a_signed_in_visitor_skips_the_landing_page(client, sign_up):
    sign_up()

    response = client.get("/")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/dashboard")


def test_healthz_answers_for_the_host(client):
    payload = json.loads(client.get("/healthz").get_data(as_text=True))

    assert payload["status"] == "ok"
    assert payload["version"]


def test_an_unknown_page_gets_a_friendly_404(client):
    response = client.get("/nothing-here")

    assert response.status_code == 404
    assert "Nothing here" in response.get_data(as_text=True)


def test_an_unknown_application_id_is_a_404(client, sign_up):
    sign_up()

    response = client.get("/applications/9999")

    assert response.status_code == 404


def test_the_stylesheet_is_served(client):
    response = client.get("/static/style.css")

    assert response.status_code == 200
    assert "text/css" in response.headers["Content-Type"]
    assert len(response.get_data()) > 5000


def test_the_javascript_is_served(client):
    response = client.get("/static/app.js")

    assert response.status_code == 200
    assert "javascript" in response.headers["Content-Type"]


def test_no_page_leaks_template_syntax(client, sign_up, add_via_form):
    sign_up()
    application_id = add_via_form(client, company="Acme", role="Dev")
    pages = [
        "/",
        "/dashboard",
        "/applications",
        "/applications/new",
        f"/applications/{application_id}",
        f"/applications/{application_id}/edit",
        "/login",
        "/register",
    ]

    for page in pages:
        body = client.get(page).get_data(as_text=True)
        assert "{{" not in body, page
        assert "{%" not in body, page


def test_every_page_has_a_title(client, sign_up):
    sign_up()

    for page in ("/dashboard", "/applications", "/applications/new"):
        body = client.get(page).get_data(as_text=True)
        assert re.search(r"<title>[^<]+</title>", body), page


def test_the_application_form_has_every_field(client, sign_up):
    sign_up()

    body = client.get("/applications/new").get_data(as_text=True)

    for name in ("company", "role", "location", "applied_on", "url", "source", "status", "notes", "follow_up_on"):
        assert f'name="{name}"' in body, name


def test_every_input_has_a_label(client, sign_up):
    """A screen reader announces the label, so every input needs one."""
    sign_up()

    for page in ("/applications/new", "/register", "/login"):
        body = client.get(page).get_data(as_text=True)
        ids = set(re.findall(r'<input[^>]*\bid="([^"]+)"', body))
        labelled = set(re.findall(r'<label[^>]*\bfor="([^"]+)"', body))
        assert ids - labelled == set(), page


def test_the_detail_page_lists_the_timeline_in_order(client, sign_up, add_via_form):
    sign_up()
    application_id = add_via_form(client, company="Acme", role="Dev")
    token = csrf_token(client, f"/applications/{application_id}")
    client.post(f"/applications/{application_id}/stage", data={"csrf_token": token, "status": "replied"})
    client.post(f"/applications/{application_id}/stage", data={"csrf_token": token, "status": "interview"})

    body = client.get(f"/applications/{application_id}").get_data(as_text=True)
    timeline = body[body.index('<ol class="timeline">'):]
    timeline = timeline[: timeline.index("</ol>")]

    # Newest first, so the interview sits above the reply, which sits above the send.
    assert timeline.index("Interview") < timeline.index("Replied") < timeline.index("Sent")


def test_the_list_keeps_the_chosen_filters(client, sign_up):
    sign_up()

    body = client.get("/applications?status=offer&sort=oldest&source=referral").get_data(as_text=True)

    assert 'value="offer" selected' in body
    assert 'value="oldest" selected' in body
    assert 'value="referral" selected' in body


def test_the_flash_message_disappears_after_one_page(client, sign_up, add_via_form):
    sign_up()
    add_via_form(client, company="Once Ltd", role="Dev")

    first = client.get("/applications").get_data(as_text=True)
    second = client.get("/applications").get_data(as_text=True)

    assert "Saved: Once Ltd" in first
    assert "Saved: Once Ltd" not in second


def test_a_get_where_only_a_post_belongs_gets_the_app_page(client, sign_up):
    """Flask's own 405 page is bare HTML with no way back."""
    sign_up()

    response = client.get("/logout")
    body = response.get_data(as_text=True)

    assert response.status_code == 405
    assert "ApplyTrack" in body
    assert "That button does not go there" in body
    assert "Back to the dashboard" in body


def test_one_application_matching_a_filter_is_written_in_the_singular(client, sign_up, add_via_form):
    sign_up()
    add_via_form(client, company="Acme", role="Dev")

    body = client.get("/applications?status=offer").get_data(as_text=True)

    assert "0 of 1 application matches these filters." in body
