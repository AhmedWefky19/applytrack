"""The CSV export: what is in it, and what a spreadsheet does with it."""

import csv
import io

from .conftest import csrf_token


def read_csv(response) -> list[list[str]]:
    text = response.get_data(as_text=True)
    assert text.startswith("\ufeff")  # Excel on Windows needs the BOM
    return list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))


def test_the_export_is_a_download_named_after_today(client, sign_up):
    sign_up()

    response = client.get("/export.csv")

    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert response.headers["Content-Disposition"].startswith("attachment; filename=\"applytrack-")


def test_an_empty_account_exports_just_the_header(client, sign_up):
    sign_up()

    rows = read_csv(client.get("/export.csv"))

    assert len(rows) == 1
    assert rows[0][0] == "company"
    assert "applied_on" in rows[0]


def test_every_application_is_one_row(client, sign_up, add_via_form):
    sign_up()
    add_via_form(client, company="Bottega AI", role="Junior AI Engineer", location="Bologna")
    add_via_form(client, company="Vela Robotics", role="Intern")

    rows = read_csv(client.get("/export.csv"))

    assert len(rows) == 3
    assert {row[0] for row in rows[1:]} == {"Bottega AI", "Vela Robotics"}


def test_the_row_carries_the_useful_columns(client, sign_up, add_via_form):
    sign_up()
    add_via_form(
        client,
        company="Bottega AI",
        role="Junior AI Engineer",
        location="Bologna, IT",
        applied_on="2026-12-01",
        source="referral",
        url="https://example.com/job",
        notes="Sent the CV",
    )

    rows = read_csv(client.get("/export.csv"))
    header = rows[0]
    row = dict(zip(header, rows[1]))

    assert row["company"] == "Bottega AI"
    assert row["role"] == "Junior AI Engineer"
    assert row["location"] == "Bologna, IT"
    assert row["stage"] == "Sent"
    assert row["applied_on"] == "2026-12-01"
    assert row["source"] == "Referral"
    assert row["link"] == "https://example.com/job"
    assert row["notes"] == "Sent the CV"


def test_commas_quotes_and_newlines_survive(client, sign_up, add_via_form):
    sign_up()
    messy = 'They said "send it", then asked for a PDF\nand a DOCX, both named correctly.'
    add_via_form(client, company="Comma, Ltd", role="Dev", notes=messy)

    rows = read_csv(client.get("/export.csv"))

    assert rows[1][0] == "Comma, Ltd"
    assert messy in rows[1]


def test_a_cell_that_looks_like_a_formula_is_neutralised(client, sign_up, add_via_form):
    """A spreadsheet runs a cell that starts with =, so the export defuses it."""
    sign_up()
    add_via_form(client, company="=HYPERLINK(\"http://evil\",\"click\")", role="Dev")

    rows = read_csv(client.get("/export.csv"))

    assert rows[1][0].startswith("'=")
    assert rows[1][0].endswith(")")


def test_the_export_follows_the_filters(client, sign_up, add_via_form):
    sign_up()
    add_via_form(client, company="Waiting Ltd", role="Dev")
    interview_id = add_via_form(client, company="Talking Ltd", role="Dev")
    token = csrf_token(client, f"/applications/{interview_id}")
    client.post(f"/applications/{interview_id}/stage", data={"csrf_token": token, "status": "interview"})

    rows = read_csv(client.get("/export.csv?status=interview"))

    assert [row[0] for row in rows[1:]] == ["Talking Ltd"]


def test_the_export_follows_the_search(client, sign_up, add_via_form):
    sign_up()
    add_via_form(client, company="Alpha Studio", role="Dev")
    add_via_form(client, company="Beta Studio", role="Dev")

    rows = read_csv(client.get("/export.csv?q=alpha"))

    assert [row[0] for row in rows[1:]] == ["Alpha Studio"]


def test_accents_and_other_scripts_survive(client, sign_up, add_via_form):
    sign_up()
    add_via_form(client, company="Città Studi", role="Sviluppatore", notes="مرحبا")

    rows = read_csv(client.get("/export.csv"))

    assert rows[1][0] == "Città Studi"
    assert rows[1][-2] == "مرحبا"


def test_the_days_since_applied_is_a_number(client, sign_up, add_via_form):
    sign_up()
    add_via_form(client, company="Acme", role="Dev", applied_on="2026-12-01")

    rows = read_csv(client.get("/export.csv"))
    row = dict(zip(rows[0], rows[1]))

    assert row["days_since_applied"].isdigit()
