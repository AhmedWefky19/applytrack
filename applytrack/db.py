"""SQLite connection and schema."""

import os
import sqlite3
from pathlib import Path

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT    NOT NULL UNIQUE,
    display_name  TEXT    NOT NULL,
    password_hash TEXT    NOT NULL,
    is_demo       INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash  TEXT    NOT NULL UNIQUE,
    user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
    csrf_token  TEXT    NOT NULL,
    created_at  TEXT    NOT NULL,
    expires_at  TEXT    NOT NULL,
    user_agent  TEXT    NOT NULL DEFAULT '',
    flash       TEXT    NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions(expires_at);

CREATE TABLE IF NOT EXISTS applications (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    company      TEXT    NOT NULL,
    role         TEXT    NOT NULL,
    location     TEXT    NOT NULL DEFAULT '',
    applied_on   TEXT    NOT NULL,
    url          TEXT    NOT NULL DEFAULT '',
    source       TEXT    NOT NULL DEFAULT 'other',
    status       TEXT    NOT NULL DEFAULT 'sent',
    notes        TEXT    NOT NULL DEFAULT '',
    follow_up_on TEXT,
    created_at   TEXT    NOT NULL,
    updated_at   TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_applications_user_status  ON applications(user_id, status);
CREATE INDEX IF NOT EXISTS idx_applications_user_applied ON applications(user_id, applied_on);

CREATE TABLE IF NOT EXISTS stage_events (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status         TEXT    NOT NULL,
    note           TEXT    NOT NULL DEFAULT '',
    happened_at    TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_stage_events_app  ON stage_events(application_id, happened_at);
CREATE INDEX IF NOT EXISTS idx_stage_events_user ON stage_events(user_id, happened_at);

CREATE TABLE IF NOT EXISTS login_attempts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    email       TEXT    NOT NULL,
    ip          TEXT    NOT NULL DEFAULT '',
    succeeded   INTEGER NOT NULL,
    happened_at TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_login_attempts_email ON login_attempts(email, happened_at);
"""


def default_db_path():
    return os.environ.get("APPLYTRACK_DB", "applytrack.db")


def connect(path):
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(path):
    folder = Path(path).parent
    if str(folder) not in ("", "."):
        folder.mkdir(parents=True, exist_ok=True)
    conn = connect(path)
    try:
        with conn:
            conn.executescript(SCHEMA)
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    finally:
        conn.close()
