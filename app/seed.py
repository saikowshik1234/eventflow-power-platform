"""Synthetic demo data. Run: python -m app.seed"""
from datetime import datetime, timedelta, timezone

from .db import get_conn, init_db

FMT = "%Y-%m-%dT%H:%M:%S"


def seed() -> None:
    init_db()
    start = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=7)).replace(hour=10, minute=0, second=0, microsecond=0)
    with get_conn() as c:
        c.executemany("INSERT OR IGNORE INTO venues VALUES (?,?,?)",
                      [("V-AUD", "Main Auditorium", 200), ("V-SEM", "Seminar Hall", 40)])
        c.executemany("INSERT OR IGNORE INTO attendees (member_code,full_name,email,department) VALUES (?,?,?,?)",
                      [("M-0001", "Demo Member A", "a@example.com", "CSE"),
                       ("M-0002", "Demo Member B", "b@example.com", "ECE"),
                       ("M-0003", "Demo Member C", "c@example.com", "MBA")])
        if c.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0:
            c.execute("INSERT INTO events (title,venue_id,start_time,end_time,capacity,status,organizer) VALUES (?,?,?,?,?,?,?)",
                      ("Cultural Night", "V-AUD", start.strftime(FMT), (start + timedelta(hours=4)).strftime(FMT),
                       150, "published", "Culture Club"))
            c.execute("INSERT INTO shifts (event_id,role,start_time,end_time,slots_needed) VALUES (1,?,?,?,?)",
                      ("Registration desk", start.strftime(FMT), (start + timedelta(hours=2)).strftime(FMT), 3))
    print("Seeded synthetic demo data.")


if __name__ == "__main__":
    seed()
