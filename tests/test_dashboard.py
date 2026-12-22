"""The numbers, the trend and the follow-up list."""

from datetime import timedelta

from applytrack import models
from applytrack.charts import trend_svg
from applytrack.security import utcnow


def test_an_empty_account_gets_an_invitation_not_a_zero(client, sign_up):
    sign_up()

    body = client.get("/dashboard").get_data(as_text=True)

    assert "An empty log is a clean start" in body
    assert "Add the first one" in body


def test_stage_counts_ignore_missing_stages(db, make_user, add_application):
    user_id = make_user()
    add_application(user_id)
    add_application(user_id, status="offer")

    counts = models.stage_counts(db, user_id)

    assert counts == {"sent": 1, "replied": 0, "interview": 0, "offer": 1, "rejected": 0}


def test_the_dashboard_shows_the_counts(client, sign_up, add_via_form):
    sign_up()
    first = add_via_form(client, company="A", role="Dev")
    add_via_form(client, company="B", role="Dev")
    token = csrf_token_from(client, f"/applications/{first}")
    client.post(f"/applications/{first}/stage", data={"csrf_token": token, "status": "interview"})

    body = client.get("/dashboard").get_data(as_text=True)

    assert "Still open" in body
    assert "at interview" in body


def csrf_token_from(client, path):
    from .conftest import csrf_token

    return csrf_token(client, path)


def test_response_rate_counts_everything_that_got_an_answer(db, make_user, add_application):
    user_id = make_user()
    for status in ("sent", "sent", "replied", "interview", "offer", "rejected"):
        add_application(user_id, status=status)

    stats = models.metrics(db, user_id)

    assert stats["total"] == 6
    assert stats["answered"] == 4
    assert stats["response_rate"] == 67
    assert stats["active"] == 4


def test_nothing_logged_means_no_division_by_zero(db, make_user):
    user_id = make_user()

    stats = models.metrics(db, user_id)

    assert stats["total"] == 0
    assert stats["response_rate"] == 0
    assert stats["offer_rate"] == 0


def test_this_week_and_this_month_count_only_this_week_and_month(db, make_user, add_application):
    user_id = make_user()
    add_application(user_id, days_ago=0)
    add_application(user_id, days_ago=1)
    add_application(user_id, days_ago=40)

    stats = models.metrics(db, user_id)

    assert stats["this_month"] >= 1
    assert stats["this_week"] >= 1
    assert stats["this_week"] <= stats["this_month"] <= stats["total"]


def test_the_weekly_series_has_eight_buckets_ending_this_week(db, make_user, add_application):
    user_id = make_user()
    add_application(user_id, days_ago=0)

    weeks = models.weekly_series(db, user_id)

    assert len(weeks) == 8
    assert weeks[-1].is_current
    assert weeks[-1].count == 1
    assert weeks[0].start < weeks[-1].start


def test_an_application_older_than_the_window_falls_out_of_the_chart(db, make_user, add_application):
    user_id = make_user()
    add_application(user_id, days_ago=200)

    weeks = models.weekly_series(db, user_id)

    assert sum(week.count for week in weeks) == 0


def test_the_chart_draws_a_bar_per_week(db, make_user, add_application):
    user_id = make_user()
    add_application(user_id, days_ago=0)
    add_application(user_id, days_ago=7)

    markup = str(trend_svg(models.weekly_series(db, user_id)))

    assert markup.startswith("<svg")
    assert markup.count('class="trend-bar"') == 2
    assert "<title>" in markup


def test_a_quiet_application_shows_up_as_needing_a_nudge(db, make_user, add_application):
    user_id = make_user()
    old = add_application(user_id, days_ago=25)

    quiet = models.stale_applications(db, user_id)

    assert [application.id for application in quiet] == [old]


def test_a_recent_application_does_not(db, make_user, add_application):
    user_id = make_user()
    add_application(user_id, days_ago=2)

    assert models.stale_applications(db, user_id) == []


def test_a_closed_application_never_needs_a_nudge(db, make_user, add_application):
    user_id = make_user()
    add_application(user_id, days_ago=60, status="rejected")
    add_application(user_id, days_ago=60, status="offer")

    assert models.stale_applications(db, user_id) == []


def test_a_follow_up_that_has_arrived_is_listed(db, make_user, add_application):
    user_id = make_user()
    yesterday = (utcnow().date() - timedelta(days=1)).isoformat()
    application_id = add_application(user_id, days_ago=9, follow_up_on=yesterday)

    due = models.follow_ups_due(db, user_id)

    assert [application.id for application in due] == [application_id]


def test_a_follow_up_in_the_future_is_not(db, make_user, add_application):
    user_id = make_user()
    next_week = (utcnow().date() + timedelta(days=7)).isoformat()
    add_application(user_id, days_ago=3, follow_up_on=next_week)

    assert models.follow_ups_due(db, user_id) == []


def test_a_follow_up_on_a_closed_application_is_not(db, make_user, add_application):
    user_id = make_user()
    yesterday = (utcnow().date() - timedelta(days=1)).isoformat()
    add_application(user_id, days_ago=20, status="rejected", follow_up_on=yesterday)

    assert models.follow_ups_due(db, user_id) == []


def test_the_nudge_panel_names_the_application(client, sign_up, db, add_application):
    sign_up()
    user_id = db.execute("SELECT id FROM users").fetchone()["id"]
    add_application(user_id, company="Silent Studio", role="Dev", days_ago=30)

    body = client.get("/dashboard").get_data(as_text=True)

    assert "Silent Studio" in body
    assert "Needs a nudge" in body


def test_the_source_list_is_ordered_by_count(db, make_user, add_application):
    user_id = make_user()
    add_application(user_id, source="linkedin")
    add_application(user_id, source="linkedin")
    add_application(user_id, source="referral")

    assert models.source_counts(db, user_id) == [("LinkedIn", 2), ("Referral", 1)]


def test_recent_events_are_newest_first(db, make_user, add_application):
    user_id = make_user()
    first = add_application(user_id, company="First", days_ago=10)
    second = add_application(user_id, company="Second", days_ago=1)

    events = models.recent_events(db, user_id)

    assert events[0][1].id == second
    assert events[-1][1].id == first


def test_an_application_that_is_late_and_quiet_is_counted_once(db, make_user, add_application):
    """It is one thing to chase, so the tile, the list and the counts agree."""
    user_id = make_user()
    yesterday = (utcnow().date() - timedelta(days=1)).isoformat()
    add_application(user_id, days_ago=20, follow_up_on=yesterday)

    attention = models.nudges(db, user_id)
    stats = models.metrics(db, user_id)

    assert len(attention) == 1
    assert attention[0][1] == "Follow-up due"
    assert stats["needs_nudge"] == 1
    assert stats["due_count"] == 1
    assert stats["quiet_count"] == 0


def test_dated_reminders_come_before_the_ones_that_only_went_quiet(db, make_user, add_application):
    user_id = make_user()
    yesterday = (utcnow().date() - timedelta(days=1)).isoformat()
    quiet = add_application(user_id, company="Quiet Co", days_ago=30)
    dated = add_application(user_id, company="Dated Co", days_ago=12, follow_up_on=yesterday)

    attention = models.nudges(db, user_id)

    assert [row[0].id for row in attention] == [dated, quiet]
    assert [row[1] for row in attention] == ["Follow-up due", "No reply"]


def test_the_nudge_tile_matches_the_rows_on_the_page(client, sign_up, db, make_user, add_application):
    sign_up()
    user_id = db.execute("SELECT id FROM users").fetchone()["id"]
    yesterday = (utcnow().date() - timedelta(days=1)).isoformat()
    add_application(user_id, company="Late Ltd", days_ago=20, follow_up_on=yesterday)
    add_application(user_id, company="Quiet Ltd", days_ago=30)

    body = client.get("/dashboard").get_data(as_text=True)

    assert "2" in body
    assert "Late Ltd" in body and "Quiet Ltd" in body
    assert "more waiting" not in body
