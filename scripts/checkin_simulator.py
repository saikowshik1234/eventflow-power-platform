"""Simulates a check-in desk: scans member codes (QR/ID) for an event and reports the live count.
Usage: python scripts/checkin_simulator.py --url http://localhost:8000 --event 1 M-0001 M-0002 M-0003
"""
import argparse
import os
import sys

import httpx


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("codes", nargs="+")
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--event", type=int, default=1)
    a = ap.parse_args()
    headers = {"X-API-Key": os.environ.get("EVENTFLOW_API_KEY", "dev-key-change-me")}
    failures = 0
    with httpx.Client(base_url=a.url, headers=headers, timeout=10) as c:
        for code in a.codes:
            r = c.post(f"/api/events/{a.event}/checkin", json={"member_code": code})
            if r.status_code == 200:
                b = r.json()
                print(f"OK   {code}  {b['full_name']:<18} (checked in so far: {b['checked_in_total']})")
            else:
                failures += 1
                print(f"FAIL {code}  {r.json().get('detail')}")
        s = c.get(f"/api/events/{a.event}/summary").json()
        print(f"\n{s['title']}: {s['checked_in']}/{s['confirmed']} confirmed attendees checked in "
              f"({s['attendance_rate_pct']}%), {s['seats_left']} seats left")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
