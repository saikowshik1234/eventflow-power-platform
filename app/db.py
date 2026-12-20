"""SQLite data layer. Tables mirror the Dataverse tables described in powerplatform/dataverse-schema.md."""
import os
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS venues (
    venue_id TEXT PRIMARY KEY, name TEXT NOT NULL, capacity INTEGER NOT NULL CHECK (capacity > 0));
CREATE TABLE IF NOT EXISTS events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
    venue_id TEXT NOT NULL REFERENCES venues(venue_id),
    start_time TEXT NOT NULL, end_time TEXT NOT NULL, capacity INTEGER NOT NULL CHECK (capacity > 0),
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft','pending_approval','published','cancelled','completed')),
    organizer TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attendees (
    attendee_id INTEGER PRIMARY KEY AUTOINCREMENT, member_code TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, department TEXT);
CREATE TABLE IF NOT EXISTS registrations (
    registration_id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL REFERENCES events(event_id),
    attendee_id INTEGER NOT NULL REFERENCES attendees(attendee_id),
    status TEXT NOT NULL CHECK (status IN ('confirmed','waitlisted','cancelled','checked_in')),
    registered_at TEXT NOT NULL, UNIQUE (event_id, attendee_id));
CREATE TABLE IF NOT EXISTS shifts (
    shift_id INTEGER PRIMARY KEY AUTOINCREMENT, event_id INTEGER NOT NULL REFERENCES events(event_id),
    role TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL,
    slots_needed INTEGER NOT NULL CHECK (slots_needed > 0));
CREATE TABLE IF NOT EXISTS shift_signups (
    shift_id INTEGER NOT NULL REFERENCES shifts(shift_id),
    attendee_id INTEGER NOT NULL REFERENCES attendees(attendee_id),
    PRIMARY KEY (shift_id, attendee_id));
CREATE TABLE IF NOT EXISTS feedback (
    event_id INTEGER NOT NULL REFERENCES events(event_id),
    attendee_id INTEGER NOT NULL REFERENCES attendees(attendee_id),
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5), comment TEXT,
    PRIMARY KEY (event_id, attendee_id));
"""


def db_path() -> str:
    return os.environ.get("EVENTFLOW_DB", "eventflow.db")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)


def get_db():
    """FastAPI dependency: one connection per request, committed on success, rolled back on error."""
    conn = get_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
