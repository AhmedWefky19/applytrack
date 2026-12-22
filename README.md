# ApplyTrack

A job-application tracker. You add every application you send, move it through
its stages, and the dashboard shows the counts, the trend and the ones you have
stopped chasing.

![The dashboard](docs/screenshot-dashboard.png)

Flask, SQLite and one small CSS file. No JavaScript framework, no chart
library, no build step.

## What it does

- Register and sign in. Passwords are hashed with Werkzeug (scrypt), sessions
  live on the server, and every form carries a CSRF token.
- Add an application: company, role, location, date, link, source, notes and an
  optional follow-up date.
- Five stages: sent, replied, interview, offer, rejected. Every move is written
  to a timeline with a note, so you can read back what happened.
- Dashboard: totals, how many are still open, response rate, a bar per week for
  the last eight weeks, a funnel by stage, where the applications came from,
  and a "needs a nudge" list (follow-up dates that arrived, plus anything with
  no movement for ten days).
- Search and filter the list by text, stage, source and sort order.
- Export whatever the current filter shows to CSV.
- Each visitor can press "Try the demo" and get their own account filled with
  sample applications. It is deleted after a week, and the button stops making
  new ones after 120 in an hour, so a script cannot fill the database.

![The list](docs/screenshot-applications.png)

## Running it

You need Python 3.10 or newer.

Windows (PowerShell):

```powershell
cd applytrack
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m applytrack init-db
python -m applytrack serve
```

macOS and Linux:

```bash
cd applytrack
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m applytrack init-db
python -m applytrack serve
```

Then open <http://127.0.0.1:5000> and press "Try the demo", or create an
account. The database is `applytrack.db` in the folder you started from. Delete
that file to start again.

If PowerShell refuses `Activate.ps1`, run this once in the same window:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

160 tests. They cover registering and signing in, the CSRF check on every form,
session expiry, per-user isolation (one account asking for another account's
application gets a 404), adding, editing, moving and deleting, the dashboard
numbers, the weekly series, the follow-up list and the CSV export. GitHub
Actions runs them on Ubuntu and Windows against Python 3.10 to 3.13.

## Deploy on Render

There is a `render.yaml` blueprint in the repo. On Render: New, Blueprint, pick
the repository, Apply. It builds with `requirements-prod.txt` and starts
`scripts/render-start.sh`.

Two things to know about the free plan. The disk is not persistent, so the
database is empty after each deploy and the demo button is what a visitor
lands on. And the service sleeps after fifteen minutes idle, so the first
request takes about a minute.

## How it is put together

```
applytrack/
  app.py        creates the Flask app, opens the database, checks CSRF
  db.py         the schema and the connection
  models.py     queries; every one of them takes a user id
  security.py   password hashing, tokens, the login throttle
  sessions.py   server-side sessions and flash messages
  auth.py       register, login, logout, demo
  tracker.py    dashboard, list, detail, edit, delete, CSV
  stages.py     the five stages and their labels
  charts.py     the weekly chart, built as SVG in Python
  demo.py       the sample applications
  templates/    Jinja templates
  static/       style.css and app.js
tests/
```

A few decisions worth explaining:

The session cookie holds a random token and nothing else. The database stores
its SHA-256, so a copy of the database does not hand out live sessions, and
signing out really ends the session. Login rotates the token and the CSRF
secret, so a cookie from before login stops working.

Every query in `models.py` takes the user id. Somebody else's application id
gives a 404 rather than a 403, because a 403 would confirm the id exists.

The chart is SVG written by `charts.py` on the server. It was easier than
adding Chart.js and it prints properly.

The CSV export puts a quote in front of any cell that starts with `=`, `+`, `-`
or `@`, so a spreadsheet does not run a company name as a formula.

Times are stored in UTC and shown in the timezone of the machine that runs the
app, so on your own laptop the timeline matches your clock. A link has to be
`http` or `https`; anything else is refused rather than stored and rendered as
a live `href`.

## What is not done

- No email confirmation, no password reset. If you forget the password, the
  account is gone.
- No pagination on the list. It is fine up to a few hundred applications and
  would need work after that.
- The demo cleanup only runs when the app starts. A cron job would be better.
- Notes are plain text, not Markdown, and there is no attachment for the CV
  version you sent.
- Only one language: the interface is English.

## Licence

MIT.
