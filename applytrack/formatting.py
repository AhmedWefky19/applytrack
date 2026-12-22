"""Turning stored values into something readable."""

from datetime import date, datetime

from .security import parse_iso, utcnow

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTH_NAMES = ("January", "February", "March", "April", "May", "June",
               "July", "August", "September", "October", "November", "December")


def _as_date(value):
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def human_date(value, with_year=False):
    parsed = _as_date(value)
    if parsed is None:
        return "-"
    text = f"{parsed.day} {MONTHS[parsed.month - 1]}"
    return f"{text} {parsed.year}" if with_year else text


def long_date(value):
    """Written out by hand: strftime("%-d") is Linux only and this runs on Windows too."""
    parsed = _as_date(value)
    if parsed is None:
        return "-"
    return f"{WEEKDAYS[parsed.weekday()]}, {parsed.day} {MONTH_NAMES[parsed.month - 1]}"


def human_datetime(value):
    """Stored times are UTC; they are shown in the timezone of the machine."""
    if not value:
        return "-"
    try:
        moment = parse_iso(str(value)).astimezone()
    except ValueError:
        return "-"
    return f"{human_date(moment)} {moment:%H:%M}"


def humanize_ago(value):
    if not value:
        return ""
    try:
        moment = parse_iso(str(value))
    except ValueError:
        return ""
    seconds = (utcnow() - moment).total_seconds()
    if seconds < 90:
        return "just now"
    minutes = seconds / 60
    if minutes < 60:
        return f"{int(minutes)} min ago"
    hours = minutes / 60
    if hours < 24:
        return f"{int(hours)} h ago"
    days = int(hours / 24)
    if days == 1:
        return "yesterday"
    if days < 7:
        return f"{days} days ago"
    weeks = days // 7
    if weeks == 1:
        return "last week"
    if weeks < 5:
        return f"{weeks} weeks ago"
    months = days // 30
    return f"{months} months ago" if months > 1 else "last month"


def days_ago(count):
    """Turn a day count into words. "0 days ago" reads like a bug."""
    try:
        days = int(count)
    except (TypeError, ValueError):
        return "-"
    if days == 0:
        return "today"
    if days == 1:
        return "yesterday"
    if days == -1:
        return "tomorrow"
    if days < 0:
        return f"in {-days} days"
    return f"{days} days ago"


def plural(count, singular, plural_form=None):
    word = singular if int(count) == 1 else (plural_form or f"{singular}s")
    return f"{count} {word}"
