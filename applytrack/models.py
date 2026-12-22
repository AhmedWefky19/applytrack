"""Dataclasses and queries.

Every function here takes the user id it works for and filters on it, so an
application that belongs to somebody else behaves like one that does not exist.
"""

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

from . import stages
from .security import iso, parse_iso, utcnow

# Nothing has moved in this long: worth chasing.
STALE_AFTER_DAYS = 10
TREND_WEEKS = 8


@dataclass(frozen=True)
class User:
    id: int
    email: str
    display_name: str
    is_demo: bool
    created_at: str


@dataclass(frozen=True)
class Application:
    id: int
    user_id: int
    company: str
    role: str
    location: str
    applied_on: str
    url: str
    source: str
    status: str
    notes: str
    follow_up_on: str | None
    created_at: str
    updated_at: str

    @property
    def stage(self):
        return stages.STAGE_BY_KEY.get(self.status)

    @property
    def source_label(self):
        return stages.source_label(self.source)

    @property
    def initials(self):
        letters = [part[0] for part in self.company.split() if part]
        return "".join(letters[:2]).upper() or "?"

    @property
    def applied_date(self):
        return _as_date(self.applied_on)

    @property
    def days_since_applied(self):
        applied = self.applied_date
        return (utcnow().date() - applied).days if applied else 0

    @property
    def days_quiet(self):
        try:
            last = parse_iso(self.updated_at).date()
        except ValueError:
            return 0
        return max(0, (utcnow().date() - last).days)

    @property
    def follow_up_due(self):
        target = _as_date(self.follow_up_on)
        return bool(target) and target <= utcnow().date() and not stages.is_terminal(self.status)

    @property
    def follow_up_overdue_days(self):
        target = _as_date(self.follow_up_on)
        return max(0, (utcnow().date() - target).days) if target else 0


@dataclass(frozen=True)
class StageEvent:
    id: int
    application_id: int
    status: str
    note: str
    happened_at: str

    @property
    def label(self):
        return stages.label(self.status)

    @property
    def when(self):
        try:
            return parse_iso(self.happened_at)
        except ValueError:
            return utcnow()


@dataclass(frozen=True)
class Week:
    start: date
    end: date
    count: int

    @property
    def label(self):
        return self.start.strftime("%d %b").lstrip("0")

    @property
    def is_current(self):
        today = utcnow().date()
        return self.start <= today <= self.end


def _as_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _to_application(row: sqlite3.Row):
    return Application(
        id=row["id"],
        user_id=row["user_id"],
        company=row["company"],
        role=row["role"],
        location=row["location"],
        applied_on=row["applied_on"],
        url=row["url"],
        source=row["source"],
        status=row["status"],
        notes=row["notes"],
        follow_up_on=row["follow_up_on"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


# --- users ---


def create_user(conn, email, display_name, password_hash, is_demo=False):
    with conn:
        cursor = conn.execute(
            "INSERT INTO users (email, display_name, password_hash, is_demo, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                email.strip().lower(),
                display_name.strip()[:80] or "You",
                password_hash,
                1 if is_demo else 0,
                iso(utcnow()),
            ),
        )
    return int(cursor.lastrowid)


def get_user(conn, user_id):
    row = conn.execute(
        "SELECT id, email, display_name, is_demo, created_at FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if row is None:
        return None
    return User(
        id=row["id"],
        email=row["email"],
        display_name=row["display_name"],
        is_demo=bool(row["is_demo"]),
        created_at=row["created_at"],
    )


def find_user_by_email(conn, email):
    """Includes the password hash, so only the login route should call this."""
    return conn.execute(
        "SELECT id, email, display_name, password_hash, is_demo, created_at FROM users WHERE email = ?",
        (email.strip().lower(),),
    ).fetchone()


def delete_demo_users(conn, older_than_days=7):
    cutoff = iso(utcnow() - timedelta(days=older_than_days))
    with conn:
        cursor = conn.execute("DELETE FROM users WHERE is_demo = 1 AND created_at < ?", (cutoff,))
    return cursor.rowcount or 0


# --- writing applications ---


def create_application(
    conn,
    user_id,
    company,
    role,
    location="",
    applied_on=None,
    url="",
    source="other",
    status="sent",
    notes="",
    follow_up_on=None,
    note="",
    when=None,
):
    moment = when or utcnow()
    stamp = iso(moment)
    applied = applied_on or moment.date().isoformat()
    with conn:
        cursor = conn.execute(
            "INSERT INTO applications (user_id, company, role, location, applied_on, url, source, "
            "status, notes, follow_up_on, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user_id, company.strip(), role.strip(), location.strip(), applied, url.strip(),
                source, status, notes.strip(), follow_up_on, stamp, stamp,
            ),
        )
        application_id = int(cursor.lastrowid)
        conn.execute(
            "INSERT INTO stage_events (application_id, user_id, status, note, happened_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (application_id, user_id, status, note.strip(), stamp),
        )
    return application_id


def update_application(
    conn,
    user_id,
    application_id,
    company,
    role,
    location,
    applied_on,
    url,
    source,
    notes,
    follow_up_on,
    status=None,
):
    current = get_application(conn, user_id, application_id)
    if current is None:
        return False
    stamp = iso(utcnow())
    new_status = status or current.status
    with conn:
        conn.execute(
            "UPDATE applications SET company = ?, role = ?, location = ?, applied_on = ?, url = ?, "
            "source = ?, notes = ?, follow_up_on = ?, status = ?, updated_at = ? "
            "WHERE id = ? AND user_id = ?",
            (
                company.strip(), role.strip(), location.strip(), applied_on, url.strip(),
                source, notes.strip(), follow_up_on, new_status, stamp, application_id, user_id,
            ),
        )
        if new_status != current.status:
            conn.execute(
                "INSERT INTO stage_events (application_id, user_id, status, note, happened_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (application_id, user_id, new_status, "", stamp),
            )
    return True


def move_stage(conn, user_id, application_id, status, note="", when=None):
    if not stages.valid_stage(status):
        return False
    if get_application(conn, user_id, application_id) is None:
        return False
    stamp = iso(when or utcnow())
    with conn:
        conn.execute(
            "UPDATE applications SET status = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (status, stamp, application_id, user_id),
        )
        conn.execute(
            "INSERT INTO stage_events (application_id, user_id, status, note, happened_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (application_id, user_id, status, note.strip()[:500], stamp),
        )
    return True


def delete_application(conn, user_id, application_id):
    with conn:
        cursor = conn.execute(
            "DELETE FROM applications WHERE id = ? AND user_id = ?", (application_id, user_id)
        )
    return (cursor.rowcount or 0) > 0


def set_follow_up(conn, user_id, application_id, follow_up_on):
    with conn:
        cursor = conn.execute(
            "UPDATE applications SET follow_up_on = ? WHERE id = ? AND user_id = ?",
            (follow_up_on, application_id, user_id),
        )
    return (cursor.rowcount or 0) > 0


# --- reading applications ---


def get_application(conn, user_id, application_id):
    row = conn.execute(
        "SELECT * FROM applications WHERE id = ? AND user_id = ?", (application_id, user_id)
    ).fetchone()
    return _to_application(row) if row else None


SORTS = {
    "recent": "applied_on DESC, id DESC",
    "oldest": "applied_on ASC, id ASC",
    "updated": "updated_at DESC, id DESC",
    "company": "company COLLATE NOCASE ASC, role COLLATE NOCASE ASC",
    # Pipeline order, not the alphabet: sent first, rejected last.
    "stage": f"{stages.order_sql()} ASC, applied_on DESC, id DESC",
}
DEFAULT_SORT = "recent"


def list_applications(conn, user_id, q="", status="all", source="all", sort=DEFAULT_SORT, limit=None):
    clauses = ["user_id = ?"]
    params = [user_id]

    if q.strip():
        needle = f"%{q.strip().lower()}%"
        clauses.append(
            "(LOWER(company) LIKE ? OR LOWER(role) LIKE ? OR LOWER(location) LIKE ? OR LOWER(notes) LIKE ?)"
        )
        params.extend([needle, needle, needle, needle])

    if status in stages.STAGE_BY_KEY:
        clauses.append("status = ?")
        params.append(status)
    elif status == "active":
        clauses.append("status IN ('sent', 'replied', 'interview')")
    elif status == "closed":
        clauses.append("status IN ('offer', 'rejected')")

    if source in stages.SOURCE_LABELS:
        clauses.append("source = ?")
        params.append(source)

    sql = f"SELECT * FROM applications WHERE {' AND '.join(clauses)} ORDER BY {SORTS.get(sort, SORTS[DEFAULT_SORT])}"
    if limit:
        sql += f" LIMIT {int(limit)}"
    return [_to_application(row) for row in conn.execute(sql, params).fetchall()]


def stage_counts(conn, user_id):
    counts = {key: 0 for key in stages.STAGE_KEYS}
    for row in conn.execute(
        "SELECT status, COUNT(*) AS n FROM applications WHERE user_id = ? GROUP BY status", (user_id,)
    ).fetchall():
        if row["status"] in counts:
            counts[row["status"]] = int(row["n"])
    return counts


def source_counts(conn, user_id):
    rows = conn.execute(
        "SELECT source, COUNT(*) AS n FROM applications WHERE user_id = ? GROUP BY source ORDER BY n DESC",
        (user_id,),
    ).fetchall()
    return [(stages.source_label(row["source"]), int(row["n"])) for row in rows]


def metrics(conn, user_id, today=None):
    today = today or utcnow().date()
    counts = stage_counts(conn, user_id)
    total = sum(counts.values())
    active = counts["sent"] + counts["replied"] + counts["interview"]
    answered = total - counts["sent"]
    interview_plus = counts["interview"] + counts["offer"]

    def since(start):
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM applications WHERE user_id = ? AND applied_on >= ?",
            (user_id, start.isoformat()),
        ).fetchone()
        return int(row["n"])

    def rate(part):
        return round(100 * part / total) if total else 0

    attention = nudges(conn, user_id, today=today)
    due_count = sum(1 for row in attention if row[1] == "Follow-up due")
    return {
        "total": total,
        "active": active,
        "counts": counts,
        "this_week": since(today - timedelta(days=today.weekday())),
        "this_month": since(today.replace(day=1)),
        "response_rate": rate(answered),
        "interview_rate": rate(interview_plus),
        "offer_rate": rate(counts["offer"]),
        "rejection_rate": rate(counts["rejected"]),
        # One row per application, even when it is both late and quiet.
        "needs_nudge": len(attention),
        "quiet_count": len(attention) - due_count,
        "due_count": due_count,
        "answered": answered,
        "today": today,
    }


def weekly_series(conn, user_id, weeks=TREND_WEEKS, today=None):
    today = today or utcnow().date()
    current_start = today - timedelta(days=today.weekday())
    starts = [current_start - timedelta(weeks=offset) for offset in range(weeks - 1, -1, -1)]
    rows = conn.execute(
        "SELECT applied_on FROM applications WHERE user_id = ? AND applied_on >= ?",
        (user_id, starts[0].isoformat()),
    ).fetchall()
    tally = {start: 0 for start in starts}
    for row in rows:
        applied = _as_date(row["applied_on"])
        if applied is None:
            continue
        for start in reversed(starts):
            if applied >= start:
                tally[start] += 1
                break
    return [Week(start=start, end=start + timedelta(days=6), count=tally[start]) for start in starts]


def recent_events(conn, user_id, limit=8):
    rows = conn.execute(
        "SELECT e.*, a.company, a.role, a.location, a.applied_on, a.url, a.source, a.status AS app_status, "
        "a.notes, a.follow_up_on, a.created_at AS app_created, a.updated_at AS app_updated, a.user_id AS app_user "
        "FROM stage_events e JOIN applications a ON a.id = e.application_id "
        "WHERE e.user_id = ? ORDER BY e.happened_at DESC, e.id DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    result = []
    for row in rows:
        event = StageEvent(
            id=row["id"],
            application_id=row["application_id"],
            status=row["status"],
            note=row["note"],
            happened_at=row["happened_at"],
        )
        application = Application(
            id=row["application_id"],
            user_id=row["app_user"],
            company=row["company"],
            role=row["role"],
            location=row["location"],
            applied_on=row["applied_on"],
            url=row["url"],
            source=row["source"],
            status=row["app_status"],
            notes=row["notes"],
            follow_up_on=row["follow_up_on"],
            created_at=row["app_created"],
            updated_at=row["app_updated"],
        )
        result.append((event, application))
    return result


def timeline(conn, user_id, application_id):
    rows = conn.execute(
        "SELECT id, application_id, status, note, happened_at FROM stage_events "
        "WHERE application_id = ? AND user_id = ? ORDER BY happened_at ASC, id ASC",
        (application_id, user_id),
    ).fetchall()
    return [
        StageEvent(
            id=row["id"],
            application_id=row["application_id"],
            status=row["status"],
            note=row["note"],
            happened_at=row["happened_at"],
        )
        for row in rows
    ]


def follow_ups_due(conn, user_id, today=None):
    today = today or utcnow().date()
    rows = conn.execute(
        "SELECT * FROM applications WHERE user_id = ? AND follow_up_on IS NOT NULL "
        "AND follow_up_on <= ? AND status IN ('sent', 'replied', 'interview') "
        "ORDER BY follow_up_on ASC, id ASC",
        (user_id, today.isoformat()),
    ).fetchall()
    return [_to_application(row) for row in rows]


def stale_applications(conn, user_id, days=STALE_AFTER_DAYS, today=None):
    today = today or utcnow().date()
    cutoff = iso(datetime.combine(today - timedelta(days=days), time.min, tzinfo=timezone.utc))
    rows = conn.execute(
        "SELECT * FROM applications WHERE user_id = ? AND status IN ('sent', 'replied', 'interview') "
        "AND updated_at <= ? ORDER BY updated_at ASC, id ASC",
        (user_id, cutoff),
    ).fetchall()
    return [_to_application(row) for row in rows]


def nudges(conn, user_id, today=None):
    """What wants attention, one row per application.

    An application can be both late for a follow-up and quiet; it is still one
    thing to chase, so it is listed once, as the follow-up. Dated reminders come
    before the ones that have only gone quiet, because a date the user chose is
    a stronger signal than a counter.
    """
    today = today or utcnow().date()
    found: dict[int, tuple[Application, str, int]] = {}
    for application in follow_ups_due(conn, user_id, today=today):
        found[application.id] = (application, "Follow-up due", application.follow_up_overdue_days)
    for application in stale_applications(conn, user_id, today=today):
        found.setdefault(application.id, (application, "No reply", application.days_quiet))
    return sorted(found.values(), key=lambda row: (row[1] != "Follow-up due", -row[2]))


def count_all(conn, user_id):
    row = conn.execute("SELECT COUNT(*) AS n FROM applications WHERE user_id = ?", (user_id,)).fetchone()
    return int(row["n"])
