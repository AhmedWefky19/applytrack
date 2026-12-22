"""How stored values turn into the words on the page."""

from datetime import datetime

from applytrack.formatting import MONTHS, days_ago, human_date, human_datetime


def test_a_day_count_reads_as_words_not_a_zero():
    assert days_ago(0) == "today"
    assert days_ago(1) == "yesterday"
    assert days_ago(6) == "6 days ago"
    assert days_ago(-1) == "tomorrow"


def test_a_date_has_no_year_unless_you_ask():
    assert human_date("2026-12-09") == "9 Dec"
    assert human_date("2026-12-09", with_year=True) == "9 Dec 2026"


def test_a_stored_time_is_shown_in_the_readers_timezone():
    """The database keeps UTC; the page shows the clock on the wall."""
    stored = "2026-05-01T12:00:00+00:00"
    local = datetime.fromisoformat(stored).astimezone()

    assert human_datetime(stored) == f"{local.day} {MONTHS[local.month - 1]} {local:%H:%M}"
