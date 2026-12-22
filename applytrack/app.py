"""Application factory and the per-request plumbing."""

import os
import secrets

from flask import Flask, current_app, g, jsonify, render_template, request

from . import __version__, sessions, stages
from .db import connect, default_db_path, init_db
from .models import get_user
from .security import iso, tokens_match, utcnow

MAX_FORM_BYTES = 1024 * 1024


def create_app(db_path=None, secret_key=None, testing=False, demo_enabled=None):
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.update(
        APPLYTRACK_DB=db_path or default_db_path(),
        MAX_CONTENT_LENGTH=MAX_FORM_BYTES,
        SECRET_KEY=secret_key or os.environ.get("APPLYTRACK_SECRET") or secrets.token_hex(32),
        SESSION_COOKIE_SECURE=bool(int(os.environ.get("APPLYTRACK_HTTPS", "0"))),
        DEMO_ENABLED=demo_enabled if demo_enabled is not None else os.environ.get("APPLYTRACK_DEMO", "1") == "1",
        TESTING=testing,
        APPLYTRACK_VERSION=__version__,
    )

    init_db(app.config["APPLYTRACK_DB"])
    housekeeping(app.config["APPLYTRACK_DB"])

    _blueprints(app)
    _hooks(app)
    _templates(app)
    _errors(app)
    return app


def housekeeping(db_path):
    """Clear what has expired, once per start.

    Sessions are also pruned when a new visitor arrives, so a long-running
    process does not collect them; this covers a restart after a quiet spell.
    """
    conn = connect(db_path)
    try:
        sessions.prune(conn)
    finally:
        conn.close()


def _blueprints(app):
    from .auth import bp as auth_bp
    from .tracker import bp as tracker_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(tracker_bp)

    @app.get("/healthz")
    def healthz():
        return jsonify(status="ok", version=__version__, time=iso(utcnow()))


def _hooks(app):
    @app.before_request
    def open_db():
        g.db = connect(current_app.config["APPLYTRACK_DB"])

    @app.before_request
    def load_user():
        row, _created = sessions.ensure_session(g.db)
        g.session_row = row
        g.user = get_user(g.db, row["user_id"]) if row["user_id"] else None
        if g.user is not None:
            sessions.refresh_expiry(g.db, row)

    @app.before_request
    def check_csrf():
        if request.method in ("GET", "HEAD", "OPTIONS", "TRACE"):
            return None
        sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
        expected = g.session_row["csrf_token"] if g.session_row is not None else ""
        if not tokens_match(sent, expected):
            current_app.logger.warning("CSRF rejected: %s %s", request.method, request.path)
            return (
                render_template(
                    "error.html",
                    code=400,
                    title="That form expired",
                    message=(
                        "The security token on this form did not match your session, so the "
                        "request was refused and nothing changed. Reload the page and submit it again."
                    ),
                ),
                400,
            )
        return None

    @app.after_request
    def headers_and_cookies(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        # Inline style attributes are allowed because the bars set a CSS variable
        # per row; scripts still come from our own file only.
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
        )
        if response.mimetype == "text/html":
            response.headers.setdefault("Cache-Control", "no-store")
        return sessions.attach_cookies(response)

    @app.teardown_appcontext
    def close_db(exception=None):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    @app.context_processor
    def template_globals():
        session_row = getattr(g, "session_row", None)
        return {
            "current_user": getattr(g, "user", None),
            "csrf_token": session_row["csrf_token"] if session_row is not None else "",
            "flashes": sessions.take_flashes(g.db, session_row["id"] if session_row else None),
            "STAGES": stages.STAGES,
            "SOURCES": stages.SOURCES,
            "today": utcnow().date(),
            "demo_enabled": current_app.config["DEMO_ENABLED"],
            "version": __version__,
        }


def _templates(app):
    from .formatting import days_ago, human_date, human_datetime, humanize_ago, long_date, plural

    app.jinja_env.filters["stage"] = stages.label
    app.jinja_env.filters["source"] = stages.source_label
    app.jinja_env.filters["date"] = human_date
    app.jinja_env.filters["longdate"] = long_date
    app.jinja_env.filters["datetime"] = human_datetime
    app.jinja_env.filters["ago"] = humanize_ago
    app.jinja_env.filters["daysago"] = days_ago
    app.jinja_env.filters["plural"] = plural


def _errors(app):
    @app.errorhandler(400)
    def bad_request(error):
        return (
            render_template(
                "error.html",
                code=400,
                title="That form expired",
                message=(
                    "The page sat open too long, or the request came from somewhere else. "
                    "Nothing was saved. Reload the page and try again."
                ),
            ),
            400,
        )

    @app.errorhandler(404)
    def not_found(error):
        return (
            render_template(
                "error.html",
                code=404,
                title="Nothing here",
                message="This page does not exist, or it belongs to someone else.",
            ),
            404,
        )

    @app.errorhandler(413)
    def too_large(error):
        return (
            render_template(
                "error.html",
                code=413,
                title="Too much text",
                message="That submission was larger than this app accepts.",
            ),
            413,
        )

    @app.errorhandler(405)
    def method_not_allowed(error):
        return (
            render_template(
                "error.html",
                code=405,
                title="That button does not go there",
                message=(
                    "This address only answers to one kind of request, and this was "
                    "another. Nothing changed. Go back and use the page as it was given to you."
                ),
            ),
            405,
        )

    @app.errorhandler(500)
    def server_error(error):  # pragma: no cover
        return (
            render_template(
                "error.html",
                code=500,
                title="Something broke",
                message="The app hit an error it did not expect. Nothing was saved.",
            ),
            500,
        )
