# Demo: real output from the running API

Everything below was captured from the API running locally with the seeded demo data
(`python -m app.seed`, then `uvicorn app.main:app`). No Power Platform tenant is needed to reproduce it.

## 1. Health check (no key required)

```bash
curl http://localhost:8000/health
```
```json
{"status":"ok"}
```

## 2. Authentication is enforced

```bash
curl -i http://localhost:8000/api/events
```
```
HTTP/1.1 401 Unauthorized
```

## 3. OData-style query

```bash
curl -H "X-API-Key: my-secret-key" -G http://localhost:8000/api/events \
  --data-urlencode "\$filter=status eq 'published'" \
  --data-urlencode "\$orderby=start_time asc" \
  --data-urlencode "\$top=2"
```
```json
{
  "@odata.context": "$metadata#events",
  "@odata.count": 1,
  "value": [
    {
      "event_id": 1,
      "title": "Cultural Night",
      "venue_id": "V-AUD",
      "start_time": "2026-12-27T10:00:00",
      "end_time": "2026-12-27T14:00:00",
      "capacity": 150,
      "status": "published",
      "organizer": "Culture Club"
    }
  ]
}
```

## 4. Event summary (used by the feedback/report flow)

```bash
curl -H "X-API-Key: my-secret-key" http://localhost:8000/api/events/1/summary
```
```json
{
  "event_id": 1,
  "title": "Cultural Night",
  "status": "published",
  "capacity": 150,
  "confirmed": 0,
  "waitlisted": 0,
  "cancelled": 0,
  "checked_in": 0,
  "seats_left": 150,
  "attendance_rate_pct": null,
  "feedback_count": 0,
  "average_rating": null
}
```

## 5. Interactive docs

Open <http://localhost:8000/docs> (Swagger UI) to try every endpoint. Add the `X-API-Key` header through the
**Authorize** button or use `curl`.

## How the pieces are verified in CI

| What | How it is checked |
|---|---|
| Business rules (waitlist, check-in, shifts, validation) | 9 API tests |
| OData injection safety | dedicated test with hostile `$filter` strings |
| Custom connector is valid Swagger 2.0 | contract test using `openapi-spec-validator` |
| Connector matches the real API routes | contract test compares connector paths with the FastAPI OpenAPI schema |
| Connector actions have names makers can read | contract test for `operationId` and `summary` |
