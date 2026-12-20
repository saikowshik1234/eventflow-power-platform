"""EventFlow API - event, registration and volunteer management backend, built to be consumed from
Microsoft Power Platform (Power Apps, Power Automate) through a custom connector
(see connector/eventflow.swagger.json)."""
import hmac
import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator, model_validator

from .db import get_db, init_db
from .odata import ODataError, query_entity

TRANSITIONS = {
    "draft": {"pending_approval", "cancelled"},
    "pending_approval": {"published", "draft", "cancelled"},
    "published": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="EventFlow API", version="1.0.0", lifespan=lifespan,
              description="Event, registration, check-in and volunteer-shift management for Power Platform solutions.")


@app.exception_handler(ODataError)
async def odata_error_handler(_, exc: ODataError):
    return JSONResponse(status_code=400, content={"error": {"code": "BadRequest", "message": str(exc)}})


def require_key(x_api_key: Optional[str] = Header(default=None)) -> None:
    expected = os.environ.get("EVENTFLOW_API_KEY", "dev-key-change-me")
    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def norm_ts(v: str) -> str:
    """Normalise any ISO-8601 timestamp to naive UTC 'YYYY-MM-DDTHH:MM:SS' so string comparison works."""
    try:
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("must be an ISO-8601 date-time, e.g. 2027-03-01T10:00:00")
    if d.tzinfo:
        d = d.astimezone(timezone.utc).replace(tzinfo=None)
    return d.strftime("%Y-%m-%dT%H:%M:%S")


# ----------------------------------------------------------------- schemas
class _Timed(BaseModel):
    start_time: str
    end_time: str

    @field_validator("start_time", "end_time")
    @classmethod
    def _ts(cls, v):
        return norm_ts(v)

    @model_validator(mode="after")
    def _order(self):
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class EventIn(_Timed):
    title: str = Field(min_length=1)
    venue_id: str
    capacity: int = Field(gt=0)
    organizer: str


class StatusChange(BaseModel):
    status: str


class AttendeeIn(BaseModel):
    member_code: str = Field(min_length=3)
    full_name: str
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    department: Optional[str] = None


class RegisterIn(BaseModel):
    attendee_id: int


class CheckInIn(BaseModel):
    member_code: str


class ShiftIn(_Timed):
    role: str
    slots_needed: int = Field(gt=0)


class SignupIn(BaseModel):
    attendee_id: int


class FeedbackIn(BaseModel):
    attendee_id: int
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = None


def odata_response(entity: str, rows: list, total: int) -> dict:
    return {"@odata.context": f"$metadata#{entity}", "@odata.count": total, "value": rows}


def get_event(db, event_id: int):
    row = db.execute("SELECT * FROM events WHERE event_id=?", (event_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Event not found")
    return row


def get_attendee(db, attendee_id: int):
    row = db.execute("SELECT * FROM attendees WHERE attendee_id=?", (attendee_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Attendee not found")
    return row


def seats_taken(db, event_id: int) -> int:
    return db.execute("SELECT COUNT(*) FROM registrations WHERE event_id=? AND status IN ('confirmed','checked_in')",
                      (event_id,)).fetchone()[0]


@app.get("/health")
def health():
    return {"status": "ok"}


# ----------------------------------------------------------------- events
EVENT_FIELDS = {"event_id", "title", "venue_id", "start_time", "end_time", "capacity", "status", "organizer"}


@app.get("/api/events", dependencies=[Depends(require_key)], tags=["Events"])
def list_events(filter_: Optional[str] = Query(None, alias="$filter"),
                orderby: Optional[str] = Query("start_time asc", alias="$orderby"),
                top: int = Query(50, alias="$top"), skip: int = Query(0, alias="$skip"),
                select: Optional[str] = Query(None, alias="$select"),
                db: sqlite3.Connection = Depends(get_db)):
    rows, total = query_entity(db, "events", EVENT_FIELDS, filter_, orderby, top, skip, select)
    return odata_response("events", rows, total)


@app.post("/api/events", status_code=201, dependencies=[Depends(require_key)], tags=["Events"])
def create_event(e: EventIn, db: sqlite3.Connection = Depends(get_db)):
    venue = db.execute("SELECT capacity FROM venues WHERE venue_id=?", (e.venue_id,)).fetchone()
    if not venue:
        raise HTTPException(404, "Unknown venue")
    if e.capacity > venue["capacity"]:
        raise HTTPException(422, f"Capacity exceeds venue capacity ({venue['capacity']})")
    cur = db.execute("INSERT INTO events (title,venue_id,start_time,end_time,capacity,organizer) VALUES (?,?,?,?,?,?)",
                     (e.title, e.venue_id, e.start_time, e.end_time, e.capacity, e.organizer))
    return {"event_id": cur.lastrowid, "status": "draft", **e.model_dump()}


@app.post("/api/events/{event_id}/status", dependencies=[Depends(require_key)], tags=["Events"])
def change_status(event_id: int, s: StatusChange, db: sqlite3.Connection = Depends(get_db)):
    """Move an event through its lifecycle: draft -> pending_approval -> published -> completed/cancelled."""
    ev = get_event(db, event_id)
    if s.status not in TRANSITIONS.get(ev["status"], set()):
        raise HTTPException(409, f"Cannot change status from '{ev['status']}' to '{s.status}'")
    if s.status == "pending_approval":
        clash = db.execute(
            "SELECT title FROM events WHERE venue_id=? AND event_id<>? AND status IN ('pending_approval','published') "
            "AND start_time < ? AND end_time > ?", (ev["venue_id"], event_id, ev["end_time"], ev["start_time"])).fetchone()
        if clash:
            raise HTTPException(409, f"Venue is already booked by '{clash['title']}' at that time")
    db.execute("UPDATE events SET status=? WHERE event_id=?", (s.status, event_id))
    return {"event_id": event_id, "status": s.status}


@app.get("/api/events/{event_id}/summary", dependencies=[Depends(require_key)], tags=["Events"])
def event_summary(event_id: int, db: sqlite3.Connection = Depends(get_db)):
    ev = get_event(db, event_id)
    counts = {r["status"]: r["n"] for r in db.execute(
        "SELECT status, COUNT(*) n FROM registrations WHERE event_id=? GROUP BY status", (event_id,))}
    confirmed_total = counts.get("confirmed", 0) + counts.get("checked_in", 0)
    checked_in = counts.get("checked_in", 0)
    fb = db.execute("SELECT COUNT(*) n, AVG(rating) a FROM feedback WHERE event_id=?", (event_id,)).fetchone()
    return {
        "event_id": event_id, "title": ev["title"], "status": ev["status"], "capacity": ev["capacity"],
        "confirmed": confirmed_total, "waitlisted": counts.get("waitlisted", 0), "cancelled": counts.get("cancelled", 0),
        "checked_in": checked_in, "seats_left": ev["capacity"] - confirmed_total,
        "attendance_rate_pct": round(100 * checked_in / confirmed_total, 1) if confirmed_total else None,
        "feedback_count": fb["n"], "average_rating": round(fb["a"], 2) if fb["n"] else None,
    }


# ----------------------------------------------------------------- attendees & registrations
ATTENDEE_FIELDS = {"attendee_id", "member_code", "full_name", "email", "department"}


@app.get("/api/attendees", dependencies=[Depends(require_key)], tags=["Attendees"])
def list_attendees(filter_: Optional[str] = Query(None, alias="$filter"),
                   orderby: Optional[str] = Query(None, alias="$orderby"),
                   top: int = Query(50, alias="$top"), skip: int = Query(0, alias="$skip"),
                   db: sqlite3.Connection = Depends(get_db)):
    rows, total = query_entity(db, "attendees", ATTENDEE_FIELDS, filter_, orderby, top, skip)
    return odata_response("attendees", rows, total)


@app.post("/api/attendees", status_code=201, dependencies=[Depends(require_key)], tags=["Attendees"])
def create_attendee(a: AttendeeIn, db: sqlite3.Connection = Depends(get_db)):
    try:
        cur = db.execute("INSERT INTO attendees (member_code,full_name,email,department) VALUES (?,?,?,?)",
                         (a.member_code, a.full_name, a.email, a.department))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Member code or email already exists")
    return {"attendee_id": cur.lastrowid, **a.model_dump()}


@app.post("/api/events/{event_id}/register", status_code=201, dependencies=[Depends(require_key)], tags=["Registrations"])
def register(event_id: int, r: RegisterIn, db: sqlite3.Connection = Depends(get_db)):
    """Register an attendee. Returns 'confirmed' while seats remain, otherwise 'waitlisted'."""
    ev = get_event(db, event_id)
    get_attendee(db, r.attendee_id)
    if ev["status"] != "published":
        raise HTTPException(409, "Registration is only open for published events")
    existing = db.execute("SELECT registration_id, status FROM registrations WHERE event_id=? AND attendee_id=?",
                          (event_id, r.attendee_id)).fetchone()
    if existing and existing["status"] != "cancelled":
        raise HTTPException(409, "Attendee is already registered for this event")
    status = "confirmed" if seats_taken(db, event_id) < ev["capacity"] else "waitlisted"
    ts = now_iso()
    if existing:
        db.execute("UPDATE registrations SET status=?, registered_at=? WHERE registration_id=?",
                   (status, ts, existing["registration_id"]))
        reg_id = existing["registration_id"]
    else:
        reg_id = db.execute("INSERT INTO registrations (event_id,attendee_id,status,registered_at) VALUES (?,?,?,?)",
                            (event_id, r.attendee_id, status, ts)).lastrowid
    position = None
    if status == "waitlisted":
        position = db.execute("SELECT COUNT(*) FROM registrations WHERE event_id=? AND status='waitlisted' "
                              "AND registration_id<=?", (event_id, reg_id)).fetchone()[0]
    return {"registration_id": reg_id, "status": status, "waitlist_position": position}


@app.post("/api/registrations/{registration_id}/cancel", dependencies=[Depends(require_key)], tags=["Registrations"])
def cancel_registration(registration_id: int, db: sqlite3.Connection = Depends(get_db)):
    """Cancel a registration. If a confirmed seat frees up, the earliest waitlisted attendee is promoted
    and returned so a flow can notify them."""
    reg = db.execute("SELECT * FROM registrations WHERE registration_id=?", (registration_id,)).fetchone()
    if not reg:
        raise HTTPException(404, "Registration not found")
    if reg["status"] not in ("confirmed", "waitlisted"):
        raise HTTPException(409, f"Cannot cancel a registration that is '{reg['status']}'")
    db.execute("UPDATE registrations SET status='cancelled' WHERE registration_id=?", (registration_id,))
    promoted = None
    if reg["status"] == "confirmed":
        nxt = db.execute("SELECT r.registration_id, a.attendee_id, a.full_name, a.email FROM registrations r "
                         "JOIN attendees a ON a.attendee_id=r.attendee_id WHERE r.event_id=? AND r.status='waitlisted' "
                         "ORDER BY r.registered_at, r.registration_id LIMIT 1", (reg["event_id"],)).fetchone()
        if nxt:
            db.execute("UPDATE registrations SET status='confirmed' WHERE registration_id=?", (nxt["registration_id"],))
            promoted = dict(nxt)
    return {"registration_id": registration_id, "status": "cancelled", "promoted": promoted}


@app.post("/api/events/{event_id}/checkin", dependencies=[Depends(require_key)], tags=["Registrations"])
def check_in(event_id: int, c: CheckInIn, db: sqlite3.Connection = Depends(get_db)):
    """Check an attendee in by scanned member code (QR code / ID card)."""
    ev = get_event(db, event_id)
    att = db.execute("SELECT * FROM attendees WHERE member_code=?", (c.member_code,)).fetchone()
    if not att:
        raise HTTPException(404, "Unknown member code")
    if ev["status"] != "published":
        raise HTTPException(409, "Check-in is only available for published events")
    reg = db.execute("SELECT * FROM registrations WHERE event_id=? AND attendee_id=?", (event_id, att["attendee_id"])).fetchone()
    if not reg or reg["status"] in ("cancelled", "waitlisted"):
        raise HTTPException(409, "No confirmed registration for this event")
    if reg["status"] == "checked_in":
        raise HTTPException(409, "Already checked in")
    db.execute("UPDATE registrations SET status='checked_in' WHERE registration_id=?", (reg["registration_id"],))
    total = db.execute("SELECT COUNT(*) FROM registrations WHERE event_id=? AND status='checked_in'", (event_id,)).fetchone()[0]
    return {"attendee_id": att["attendee_id"], "full_name": att["full_name"], "status": "checked_in", "checked_in_total": total}


# ----------------------------------------------------------------- volunteer shifts
@app.post("/api/events/{event_id}/shifts", status_code=201, dependencies=[Depends(require_key)], tags=["Volunteers"])
def create_shift(event_id: int, s: ShiftIn, db: sqlite3.Connection = Depends(get_db)):
    get_event(db, event_id)
    cur = db.execute("INSERT INTO shifts (event_id,role,start_time,end_time,slots_needed) VALUES (?,?,?,?,?)",
                     (event_id, s.role, s.start_time, s.end_time, s.slots_needed))
    return {"shift_id": cur.lastrowid, "event_id": event_id, **s.model_dump()}


@app.get("/api/events/{event_id}/shifts", dependencies=[Depends(require_key)], tags=["Volunteers"])
def list_shifts(event_id: int, db: sqlite3.Connection = Depends(get_db)):
    get_event(db, event_id)
    rows = [dict(r) for r in db.execute(
        "SELECT s.*, s.slots_needed - (SELECT COUNT(*) FROM shift_signups x WHERE x.shift_id=s.shift_id) AS slots_left "
        "FROM shifts s WHERE s.event_id=? ORDER BY s.start_time", (event_id,))]
    return odata_response("shifts", rows, len(rows))


@app.post("/api/shifts/{shift_id}/signup", status_code=201, dependencies=[Depends(require_key)], tags=["Volunteers"])
def signup(shift_id: int, s: SignupIn, db: sqlite3.Connection = Depends(get_db)):
    """Volunteer for a shift. Rejects full shifts and overlapping shifts for the same volunteer."""
    shift = db.execute("SELECT * FROM shifts WHERE shift_id=?", (shift_id,)).fetchone()
    if not shift:
        raise HTTPException(404, "Shift not found")
    get_attendee(db, s.attendee_id)
    taken = db.execute("SELECT COUNT(*) FROM shift_signups WHERE shift_id=?", (shift_id,)).fetchone()[0]
    if db.execute("SELECT 1 FROM shift_signups WHERE shift_id=? AND attendee_id=?", (shift_id, s.attendee_id)).fetchone():
        raise HTTPException(409, "Already signed up for this shift")
    if taken >= shift["slots_needed"]:
        raise HTTPException(409, "Shift is full")
    clash = db.execute(
        "SELECT sh.role FROM shift_signups su JOIN shifts sh ON sh.shift_id=su.shift_id "
        "WHERE su.attendee_id=? AND sh.start_time < ? AND sh.end_time > ?",
        (s.attendee_id, shift["end_time"], shift["start_time"])).fetchone()
    if clash:
        raise HTTPException(409, f"Overlaps with another shift ('{clash['role']}')")
    db.execute("INSERT INTO shift_signups VALUES (?,?)", (shift_id, s.attendee_id))
    return {"shift_id": shift_id, "attendee_id": s.attendee_id, "slots_left": shift["slots_needed"] - taken - 1}


# ----------------------------------------------------------------- feedback
@app.post("/api/events/{event_id}/feedback", status_code=201, dependencies=[Depends(require_key)], tags=["Feedback"])
def feedback(event_id: int, f: FeedbackIn, db: sqlite3.Connection = Depends(get_db)):
    """Only attendees who actually checked in can rate an event, once."""
    get_event(db, event_id)
    reg = db.execute("SELECT status FROM registrations WHERE event_id=? AND attendee_id=?", (event_id, f.attendee_id)).fetchone()
    if not reg or reg["status"] != "checked_in":
        raise HTTPException(409, "Only checked-in attendees can leave feedback")
    try:
        db.execute("INSERT INTO feedback VALUES (?,?,?,?)", (event_id, f.attendee_id, f.rating, f.comment))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Feedback already submitted")
    return {"event_id": event_id, "attendee_id": f.attendee_id, "rating": f.rating}
