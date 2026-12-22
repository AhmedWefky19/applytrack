"""The pages behind the login."""

import csv
import io
from datetime import date, timedelta
from functools import wraps

from flask import (
    Blueprint,
    Response,
    abort,
    g,
    redirect,
    render_template,
    request,
    url_for,
)

from . import charts, models, sessions, stages
from .forms import parse_application_form
from .security import utcnow

bp = Blueprint("tracker", __name__)

# How many nudge rows the dashboard shows.
NUDGE_PREVIEW = 4


def login_required(view):
    """An anonymous visitor goes to the login page, and comes back afterwards."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if getattr(g, "user", None) is None:
            return redirect(url_for("auth.login", next=request.full_path if request.query_string else request.path))
        return view(*args, **kwargs)

    return wrapped


def _filters():
    """The list filters, kept inside their own menus."""
    status = request.args.get("status", "all")
    source = request.args.get("source", "all")
    sort = request.args.get("sort", models.DEFAULT_SORT)
    return {
        "q": (request.args.get("q") or "").strip()[:120],
        "status": status if status in stages.STAGE_BY_KEY or status in ("all", "active", "closed") else "all",
        "source": source if source in stages.SOURCE_LABELS or source == "all" else "all",
        "sort": sort if sort in models.SORTS else models.DEFAULT_SORT,
    }


def _own_application(application_id):
    """The signed-in user's application, or a 404.

    Somebody else's row is not "forbidden", it does not exist: a 403 would
    confirm that the id is real.
    """
    application = models.get_application(g.db, g.user.id, application_id)
    if application is None:
        abort(404)
    return application


@bp.get("/")
def index():
    if g.user is not None:
        return redirect(url_for("tracker.dashboard"))
    return render_template("landing.html")


@bp.get("/dashboard")
@login_required
def dashboard():
    stats = models.metrics(g.db, g.user.id)
    weeks = models.weekly_series(g.db, g.user.id)
    # Dated reminders first, then the ones that have simply gone quiet; one row
    # per application, and the counts on the stat cards come from the same list.
    nudges = models.nudges(g.db, g.user.id)

    return render_template(
        "dashboard.html",
        stats=stats,
        weeks=weeks,
        trend=charts.trend_svg(weeks),
        sources=models.source_counts(g.db, g.user.id),
        events=models.recent_events(g.db, g.user.id, limit=7),
        nudges=nudges[:NUDGE_PREVIEW],
        nudge_total=len(nudges),
        stage_max=max(stats["counts"].values()) if stats["total"] else 0,
    )


@bp.get("/applications")
@login_required
def applications():
    filters = _filters()
    rows = models.list_applications(g.db, g.user.id, **filters)
    return render_template(
        "applications.html",
        applications=rows,
        filters=filters,
        counts=models.stage_counts(g.db, g.user.id),
        total=models.count_all(g.db, g.user.id),
        matched=len(rows),
    )


@bp.route("/applications/new", methods=["GET", "POST"])
@login_required
def new_application():
    values = {
        "company": "",
        "role": "",
        "location": "",
        "applied_on": utcnow().date().isoformat(),
        "url": "",
        "source": "linkedin",
        "notes": "",
        "follow_up_on": "",
        "status": "sent",
    }
    errors = {}

    if request.method == "POST":
        values, errors = parse_application_form(request.form)
        if not errors:
            application_id = models.create_application(
                g.db,
                g.user.id,
                company=values["company"],
                role=values["role"],
                location=values["location"],
                applied_on=values["applied_on"],
                url=values["url"],
                source=values["source"],
                status=values["status"],
                notes=values["notes"],
                follow_up_on=values["follow_up_on"] or None,
                note="Application sent.",
            )
            sessions.flash(g.db, g.session_row["id"], f"Saved: {values['company']}, {values['role']}.")
            return redirect(url_for("tracker.detail", application_id=application_id))

    return render_template(
        "form.html",
        mode="new",
        values=values,
        errors=errors,
        application=None,
        stage_choices=stages.STAGES,
    ), (400 if errors else 200)


@bp.route("/applications/<int:application_id>/edit", methods=["GET", "POST"])
@login_required
def edit_application(application_id):
    application = _own_application(application_id)
    values = {
        "company": application.company,
        "role": application.role,
        "location": application.location,
        "applied_on": application.applied_on,
        "url": application.url,
        "source": application.source,
        "notes": application.notes,
        "follow_up_on": application.follow_up_on or "",
        "status": application.status,
    }
    errors = {}

    if request.method == "POST":
        values, errors = parse_application_form(request.form)
        if not errors:
            changed_stage = values["status"] != application.status
            models.update_application(
                g.db,
                g.user.id,
                application.id,
                company=values["company"],
                role=values["role"],
                location=values["location"],
                applied_on=values["applied_on"],
                url=values["url"],
                source=values["source"],
                notes=values["notes"],
                follow_up_on=values["follow_up_on"] or None,
                status=values["status"],
            )
            message = "Changes saved."
            if changed_stage:
                message = f"Changes saved, and the stage moved to {stages.label(values['status'])}."
            sessions.flash(g.db, g.session_row["id"], message)
            return redirect(url_for("tracker.detail", application_id=application.id))

    return render_template(
        "form.html",
        mode="edit",
        values=values,
        errors=errors,
        application=application,
        stage_choices=stages.STAGES,
    ), (400 if errors else 200)


@bp.get("/applications/<int:application_id>")
@login_required
def detail(application_id):
    application = _own_application(application_id)
    return render_template(
        "detail.html",
        application=application,
        timeline=models.timeline(g.db, g.user.id, application.id),
        next_stages=[stage for stage in stages.STAGES if stage.key != application.status],
    )


@bp.post("/applications/<int:application_id>/stage")
@login_required
def change_stage(application_id):
    application = _own_application(application_id)
    status = (request.form.get("status") or "").strip()
    note = (request.form.get("note") or "").strip()
    back = request.form.get("next") or ""

    if not stages.valid_stage(status):
        sessions.flash(g.db, g.session_row["id"], "That is not a stage.", "error")
    elif status == application.status:
        sessions.flash(g.db, g.session_row["id"], "Nothing to change: it is already there.", "error")
    else:
        models.move_stage(g.db, g.user.id, application.id, status, note)
        sessions.flash(
            g.db,
            g.session_row["id"],
            f"{application.company} moved to {stages.label(status)}.",
        )

    if back == "list":
        return redirect(url_for("tracker.applications"))
    return redirect(url_for("tracker.detail", application_id=application.id))


@bp.post("/applications/<int:application_id>/follow-up")
@login_required
def change_follow_up(application_id):
    application = _own_application(application_id)
    action = (request.form.get("action") or "").strip()
    today = utcnow().date()

    if action == "clear":
        models.set_follow_up(g.db, g.user.id, application.id, None)
        sessions.flash(g.db, g.session_row["id"], "Follow-up reminder cleared.")
    elif action == "tomorrow":
        models.set_follow_up(g.db, g.user.id, application.id, (today + timedelta(days=1)).isoformat())
        sessions.flash(g.db, g.session_row["id"], "Reminder set for tomorrow.")
    elif action == "week":
        models.set_follow_up(g.db, g.user.id, application.id, (today + timedelta(days=7)).isoformat())
        sessions.flash(g.db, g.session_row["id"], "Reminder set for next week.")
    else:
        target = (request.form.get("follow_up_on") or "").strip()
        if not target:
            models.set_follow_up(g.db, g.user.id, application.id, None)
            sessions.flash(g.db, g.session_row["id"], "Follow-up reminder cleared.")
            return redirect(url_for("tracker.detail", application_id=application.id))
        try:
            date.fromisoformat(target)
        except ValueError:
            sessions.flash(g.db, g.session_row["id"], "That is not a date.", "error")
            return redirect(url_for("tracker.detail", application_id=application.id))
        models.set_follow_up(g.db, g.user.id, application.id, target)
        sessions.flash(g.db, g.session_row["id"], "Follow-up reminder saved.")

    return redirect(url_for("tracker.detail", application_id=application.id))


@bp.post("/applications/<int:application_id>/delete")
@login_required
def delete_application(application_id):
    application = _own_application(application_id)
    if (request.form.get("confirm") or "") != application.company:
        sessions.flash(
            g.db,
            g.session_row["id"],
            "To delete, type the company name exactly as it is written.",
            "error",
        )
        return redirect(url_for("tracker.detail", application_id=application.id))

    models.delete_application(g.db, g.user.id, application.id)
    sessions.flash(g.db, g.session_row["id"], f"Deleted {application.company}, {application.role}.")
    return redirect(url_for("tracker.applications"))


CSV_HEADER = (
    "company", "role", "location", "stage", "applied_on", "days_since_applied",
    "source", "follow_up_on", "link", "notes", "last_activity",
)


def _csv_cell(value):
    """Stop a spreadsheet from running a cell that starts with =, +, - or @."""
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


@bp.get("/export.csv")
@login_required
def export_csv():
    filters = _filters()
    rows = models.list_applications(g.db, g.user.id, **filters)

    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(CSV_HEADER)
    for application in rows:
        writer.writerow(
            [
                _csv_cell(application.company),
                _csv_cell(application.role),
                _csv_cell(application.location),
                _csv_cell(stages.label(application.status)),
                _csv_cell(application.applied_on),
                _csv_cell(application.days_since_applied),
                _csv_cell(application.source_label),
                _csv_cell(application.follow_up_on or ""),
                _csv_cell(application.url),
                _csv_cell(application.notes),
                _csv_cell(application.updated_at),
            ]
        )

    # The BOM is what makes Excel on Windows read this as UTF-8.
    payload = "\ufeff" + buffer.getvalue()
    stamp = utcnow().date().isoformat()
    response = Response(payload, mimetype="text/csv; charset=utf-8")
    response.headers["Content-Disposition"] = f'attachment; filename="applytrack-{stamp}.csv"'
    response.headers["Cache-Control"] = "no-store"
    return response
