"""Register, sign in, sign out, and the demo sandbox."""

from urllib.parse import unquote, urlsplit

from flask import Blueprint, current_app, g, redirect, render_template, request, url_for

from . import sessions
from .demo import create_demo_user, too_many_demos
from .models import create_user, find_user_by_email
from .security import (
    LOGIN_WINDOW,
    email_problem,
    hash_password,
    is_throttled,
    password_problem,
    record_attempt,
    verify_password,
)

bp = Blueprint("auth", __name__)

HOME = "tracker.dashboard"


def _safe_next(target):
    """Only redirect inside this site.

    Starting with a slash is not enough. The Location header drops control
    characters, so "/<tab>/evil.com" would go out as "//evil.com" and the
    browser would follow it to another host. So the value has to be a plain
    path: no control characters, no backslash, no scheme and no host.
    """
    if not target or len(target) > 2000:
        return url_for(HOME)
    # Percent-encoding hides the dangerous characters: %09 arrives as a tab,
    # and the Location header drops tabs and newlines rather than encoding them.
    decoded = unquote(target)
    if any(character == "\\" or ord(character) < 32 or ord(character) == 127 for character in decoded):
        return url_for(HOME)
    parts = urlsplit(decoded)
    if parts.scheme or parts.netloc or not parts.path.startswith("/") or parts.path.startswith("//"):
        return url_for(HOME)
    return target


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return redirect(url_for(HOME))

    values = {"email": "", "display_name": ""}
    errors = {}

    if request.method == "POST":
        values["email"] = (request.form.get("email") or "").strip().lower()
        values["display_name"] = (request.form.get("display_name") or "").strip()
        password = request.form.get("password") or ""
        confirm = request.form.get("password_confirm") or ""

        problem = email_problem(values["email"])
        if problem:
            errors["email"] = problem
        elif find_user_by_email(g.db, values["email"]) is not None:
            errors["email"] = "That email already has an account. Sign in instead."

        problem = password_problem(password)
        if problem:
            errors["password"] = problem
        elif password != confirm:
            errors["password_confirm"] = "The two passwords do not match."

        if not errors:
            user_id = create_user(
                g.db,
                values["email"],
                values["display_name"] or values["email"].split("@")[0],
                hash_password(password),
            )
            sessions.sign_in(g.db, g.session_row["id"], user_id)
            sessions.flash(g.db, g.session_row["id"], "Account created. Add the first application you sent.")
            return redirect(url_for(HOME))

    return render_template("auth/register.html", values=values, errors=errors), (400 if errors else 200)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for(HOME))

    values = {"email": ""}
    errors = {}
    next_url = request.args.get("next", "")

    if request.method == "POST":
        values["email"] = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        next_url = request.form.get("next", "")

        if not values["email"] or not password:
            errors["form"] = "Enter your email and password."
        elif is_throttled(g.db, values["email"]):
            minutes = int(LOGIN_WINDOW.total_seconds() // 60)
            errors["form"] = f"Too many failed attempts for this email. Wait {minutes} minutes and try again."
            current_app.logger.warning("login throttled for %s", values["email"])
        else:
            row = find_user_by_email(g.db, values["email"])
            if row is not None and verify_password(row["password_hash"], password):
                record_attempt(g.db, values["email"], True, request.remote_addr or "")
                sessions.sign_in(g.db, g.session_row["id"], row["id"])
                sessions.flash(g.db, g.session_row["id"], f"Welcome back, {row['display_name']}.")
                return redirect(_safe_next(next_url))
            record_attempt(g.db, values["email"], False, request.remote_addr or "")
            # One message for both cases: a wrong email and a wrong password
            # should not be distinguishable from outside.
            errors["form"] = "That email and password do not match an account."

    return render_template("auth/login.html", values=values, errors=errors, next_url=next_url), (
        400 if errors else 200
    )


@bp.post("/logout")
def logout():
    sessions.sign_out(g.db, g.session_row["id"])
    return redirect(url_for("tracker.index"))


@bp.post("/demo")
def demo():
    """A throwaway account, filled with sample applications."""
    if not current_app.config.get("DEMO_ENABLED"):
        return redirect(url_for("auth.login"))

    if too_many_demos(g.db):
        sessions.flash(
            g.db,
            g.session_row["id"],
            "The demo is full at the moment. Try again in an hour, or create an account.",
            "error",
        )
        return redirect(url_for("auth.login"))

    if g.user is not None:
        sessions.sign_out(g.db, g.session_row["id"])
        g.session_row, _ = sessions.ensure_session(g.db)

    user_id = create_demo_user(g.db)
    sessions.sign_in(g.db, g.session_row["id"], user_id)
    return redirect(url_for(HOME))
