import pytest
from fastapi.testclient import TestClient

H = {"X-API-Key": "dev-key-change-me"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("EVENTFLOW_DB", str(tmp_path / "test.db"))
    from app.seed import seed
    seed()
    from app.main import app
    with TestClient(app) as c:
        yield c


def publish(c, capacity=1, venue="V-SEM", start="2027-06-01T10:00:00", end="2027-06-01T12:00:00", title="Workshop"):
    r = c.post("/api/events", headers=H, json={"title": title, "venue_id": venue, "start_time": start,
                                               "end_time": end, "capacity": capacity, "organizer": "Tech Club"})
    assert r.status_code == 201, r.text
    eid = r.json()["event_id"]
    for st in ("pending_approval", "published"):
        assert c.post(f"/api/events/{eid}/status", headers=H, json={"status": st}).status_code == 200
    return eid


def attendee(c, n):
    r = c.post("/api/attendees", headers=H, json={"member_code": f"M-9{n:03d}", "full_name": f"User {n}", "email": f"u{n}@example.com"})
    assert r.status_code == 201, r.text
    return r.json()["attendee_id"]


def test_health_and_auth(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/events").status_code == 401
    assert client.get("/api/events", headers={"X-API-Key": "nope"}).status_code == 401


def test_odata_filter_and_injection_safety(client):
    publish(client, title="Hack Night")
    r = client.get("/api/events", headers=H, params={"$filter": "status eq 'published' and contains(title,'Hack')"})
    assert r.json()["@odata.count"] == 1
    assert client.get("/api/events", headers=H, params={"$filter": "secret eq 1"}).status_code == 400
    assert client.get("/api/events", headers=H, params={"$filter": "title eq 'x' OR 1=1"}).status_code == 400
    r = client.get("/api/events", headers=H, params={"$filter": "title eq '''; DROP TABLE events;--'"})
    assert r.status_code == 200 and r.json()["@odata.count"] == 0
    assert client.get("/api/events", headers=H).json()["@odata.count"] == 2


def test_event_validation(client):
    base = {"title": "X", "venue_id": "V-SEM", "organizer": "Y"}
    assert client.post("/api/events", headers=H, json={**base, "start_time": "2027-06-01T12:00:00", "end_time": "2027-06-01T10:00:00", "capacity": 5}).status_code == 422
    assert client.post("/api/events", headers=H, json={**base, "start_time": "not-a-date", "end_time": "2027-06-01T10:00:00", "capacity": 5}).status_code == 422
    assert client.post("/api/events", headers=H, json={**base, "start_time": "2027-06-01T10:00:00", "end_time": "2027-06-01T12:00:00", "capacity": 999}).status_code == 422
    assert client.post("/api/events", headers=H, json={**base, "venue_id": "NOPE", "start_time": "2027-06-01T10:00:00", "end_time": "2027-06-01T12:00:00", "capacity": 5}).status_code == 404


def test_status_workflow_and_venue_clash(client):
    publish(client, venue="V-SEM")
    r = client.post("/api/events", headers=H, json={"title": "Clash", "venue_id": "V-SEM", "start_time": "2027-06-01T11:00:00",
                                                    "end_time": "2027-06-01T13:00:00", "capacity": 5, "organizer": "Z"})
    eid = r.json()["event_id"]
    assert client.post(f"/api/events/{eid}/status", headers=H, json={"status": "published"}).status_code == 409  # skips approval
    resp = client.post(f"/api/events/{eid}/status", headers=H, json={"status": "pending_approval"})
    assert resp.status_code == 409 and "already booked" in resp.json()["detail"]


def test_registration_waitlist_and_promotion(client):
    eid = publish(client, capacity=1)
    a1, a2, a3 = attendee(client, 1), attendee(client, 2), attendee(client, 3)
    r1 = client.post(f"/api/events/{eid}/register", headers=H, json={"attendee_id": a1}).json()
    r2 = client.post(f"/api/events/{eid}/register", headers=H, json={"attendee_id": a2}).json()
    r3 = client.post(f"/api/events/{eid}/register", headers=H, json={"attendee_id": a3}).json()
    assert r1["status"] == "confirmed" and r2["status"] == "waitlisted" and r2["waitlist_position"] == 1
    assert r3["waitlist_position"] == 2
    assert client.post(f"/api/events/{eid}/register", headers=H, json={"attendee_id": a1}).status_code == 409
    out = client.post(f"/api/registrations/{r1['registration_id']}/cancel", headers=H).json()
    assert out["promoted"]["attendee_id"] == a2  # first in line, not the later one
    s = client.get(f"/api/events/{eid}/summary", headers=H).json()
    assert s["confirmed"] == 1 and s["waitlisted"] == 1 and s["cancelled"] == 1 and s["seats_left"] == 0
    # a cancelled attendee can register again (joins the waitlist now)
    assert client.post(f"/api/events/{eid}/register", headers=H, json={"attendee_id": a1}).json()["status"] == "waitlisted"


def test_cannot_register_for_unpublished_event(client):
    r = client.post("/api/events", headers=H, json={"title": "Draft", "venue_id": "V-AUD", "start_time": "2027-07-01T10:00:00",
                                                    "end_time": "2027-07-01T12:00:00", "capacity": 5, "organizer": "Z"})
    a = attendee(client, 1)
    assert client.post(f"/api/events/{r.json()['event_id']}/register", headers=H, json={"attendee_id": a}).status_code == 409


def test_checkin_rules(client):
    eid = publish(client, capacity=1)
    a1, a2 = attendee(client, 1), attendee(client, 2)
    client.post(f"/api/events/{eid}/register", headers=H, json={"attendee_id": a1})
    client.post(f"/api/events/{eid}/register", headers=H, json={"attendee_id": a2})  # waitlisted
    ok = client.post(f"/api/events/{eid}/checkin", headers=H, json={"member_code": "M-9001"})
    assert ok.status_code == 200 and ok.json()["checked_in_total"] == 1
    assert client.post(f"/api/events/{eid}/checkin", headers=H, json={"member_code": "M-9001"}).status_code == 409  # duplicate
    assert client.post(f"/api/events/{eid}/checkin", headers=H, json={"member_code": "M-9002"}).status_code == 409  # waitlisted
    assert client.post(f"/api/events/{eid}/checkin", headers=H, json={"member_code": "NOPE"}).status_code == 404


def test_volunteer_shifts_capacity_and_overlap(client):
    eid = publish(client, capacity=5)
    a1, a2 = attendee(client, 1), attendee(client, 2)
    sh = client.post(f"/api/events/{eid}/shifts", headers=H, json={"role": "Stage", "start_time": "2027-06-01T10:00:00",
                                                                   "end_time": "2027-06-01T11:00:00", "slots_needed": 1}).json()
    other = client.post(f"/api/events/{eid}/shifts", headers=H, json={"role": "Desk", "start_time": "2027-06-01T10:30:00",
                                                                      "end_time": "2027-06-01T11:30:00", "slots_needed": 2}).json()
    assert client.post(f"/api/shifts/{sh['shift_id']}/signup", headers=H, json={"attendee_id": a1}).json()["slots_left"] == 0
    assert "full" in client.post(f"/api/shifts/{sh['shift_id']}/signup", headers=H, json={"attendee_id": a2}).json()["detail"]
    clash = client.post(f"/api/shifts/{other['shift_id']}/signup", headers=H, json={"attendee_id": a1})
    assert clash.status_code == 409 and "Overlaps" in clash.json()["detail"]
    assert client.post(f"/api/shifts/{other['shift_id']}/signup", headers=H, json={"attendee_id": a2}).status_code == 201


def test_feedback_and_summary(client):
    eid = publish(client, capacity=5)
    a1, a2 = attendee(client, 1), attendee(client, 2)
    for a in (a1, a2):
        client.post(f"/api/events/{eid}/register", headers=H, json={"attendee_id": a})
    client.post(f"/api/events/{eid}/checkin", headers=H, json={"member_code": "M-9001"})
    assert client.post(f"/api/events/{eid}/feedback", headers=H, json={"attendee_id": a2, "rating": 5}).status_code == 409  # didn't attend
    assert client.post(f"/api/events/{eid}/feedback", headers=H, json={"attendee_id": a1, "rating": 6}).status_code == 422
    assert client.post(f"/api/events/{eid}/feedback", headers=H, json={"attendee_id": a1, "rating": 4, "comment": "Good"}).status_code == 201
    assert client.post(f"/api/events/{eid}/feedback", headers=H, json={"attendee_id": a1, "rating": 5}).status_code == 409
    s = client.get(f"/api/events/{eid}/summary", headers=H).json()
    assert s["attendance_rate_pct"] == 50.0 and s["average_rating"] == 4.0 and s["feedback_count"] == 1
