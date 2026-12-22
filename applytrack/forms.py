"""Reading and checking the application form."""

import re
from datetime import date, timedelta

from . import stages
from .security import utcnow

MAX_COMPANY = 120
MAX_ROLE = 160
MAX_LOCATION = 120
MAX_URL = 500
MAX_NOTES = 4000
EARLIEST_DATE = date(2000, 1, 1)
LINK_SCHEMES = ("http://", "https://")
# "javascript:" and "data:" look like a scheme; "example.com:8080" does not,
# because a scheme never carries a dot.
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+\-]*:")


def _clean(value, limit):
    return (value or "").strip()[:limit]


def _parse_date(value):
    raw = (value or "").strip()
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def normalise_url(value):
    """example.com/x and https://example.com/x should store the same thing."""
    url = (value or "").strip()[:MAX_URL]
    if not url or "://" in url or SCHEME_RE.match(url):
        return url
    return f"https://{url.lstrip('/')}"


def link_problem(url):
    """Only a web link. A stored javascript: or data: address becomes an href,
    and clicking your own row should never run anything."""
    if not url:
        return None
    if not url.lower().startswith(LINK_SCHEMES):
        return "A link has to start with http:// or https://."
    if any(character.isspace() for character in url):
        return "That link has a space in it. Copy it again without the space."
    return None


def parse_application_form(form, today=None, allow_status=True):
    today = today or utcnow().date()
    values = {
        "company": _clean(form.get("company"), MAX_COMPANY),
        "role": _clean(form.get("role"), MAX_ROLE),
        "location": _clean(form.get("location"), MAX_LOCATION),
        "applied_on": _clean(form.get("applied_on"), 10),
        "url": normalise_url(form.get("url")),
        "source": _clean(form.get("source"), 20) or "other",
        "notes": _clean(form.get("notes"), MAX_NOTES),
        "follow_up_on": _clean(form.get("follow_up_on"), 10),
        "status": _clean(form.get("status"), 20) or "sent",
    }
    errors = {}

    if not values["company"]:
        errors["company"] = "Which company? This one is required."
    if not values["role"]:
        errors["role"] = "Which role? This one is required."

    if not values["applied_on"]:
        values["applied_on"] = today.isoformat()
    applied = _parse_date(values["applied_on"])
    if applied is None:
        errors["applied_on"] = "Use a real date, in the form 2026-12-09."
    elif applied > today + timedelta(days=1):
        errors["applied_on"] = "That date is in the future."
    elif applied < EARLIEST_DATE:
        errors["applied_on"] = "That date is too far back."

    if values["follow_up_on"] and _parse_date(values["follow_up_on"]) is None:
        errors["follow_up_on"] = "Use a real date, or leave it empty."
    problem = link_problem(values["url"])
    if problem:
        errors["url"] = problem
    if not stages.valid_source(values["source"]):
        errors["source"] = "Pick where it came from."
    if allow_status and not stages.valid_stage(values["status"]):
        errors["status"] = "Pick a stage."

    return values, errors
