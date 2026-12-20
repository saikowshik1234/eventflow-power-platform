# EventFlow: Event, Registration & Volunteer Management for Microsoft Power Platform

A low-code-ready solution for running events: planning and approval, registration with automatic waitlists, QR check-in, volunteer shifts and feedback. It combines a tested REST API with the Power Platform design (custom connector, Dataverse model, Power Automate flows, Power Fx, ALM).

It has two parts that work together:

1. **`app/`: EventFlow API** (Python, FastAPI). Event lifecycle with an approval state machine and venue-clash detection, registration with waitlist and automatic promotion, check-in by member code, volunteer shifts with capacity and overlap rules, and event summaries. Supports **OData-style queries** (`$filter`, `$orderby`, `$top`, `$skip`, `$select`).
2. **`connector/` + `powerplatform/`: the Power Platform design.** A Swagger 2.0 **custom connector** definition, the **Dataverse data model and security roles**, three **Power Automate flow designs**, **Power Fx** for a check-in canvas app, and an **ALM** guide (`pac` CLI, environments, managed solutions).

> **Scope note:** the API, tests and connector definition are working code. The Power Apps / Power Automate parts are documented designs and formulas to build in the maker portal using the connector (see "Build it in Power Platform").

## Business processes covered
| Process | Where |
|---|---|
| Event approval and publishing | `POST /api/events/{id}/status`, Flow 1 |
| Registration, waitlist, promotion on cancellation | `POST /api/events/{id}/register`, `POST /api/registrations/{id}/cancel` |
| QR / ID check-in | `POST /api/events/{id}/checkin`, Power Fx scan handler |
| Volunteer shift sign-up | `POST /api/shifts/{id}/signup` (full and overlapping shifts rejected) |
| Day-before reminders | Flow 2 |
| Feedback and event reports | `POST /api/events/{id}/feedback`, `GET /api/events/{id}/summary`, Flow 3 |

## Quick start
```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m app.seed                                    # synthetic demo data
export EVENTFLOW_API_KEY=my-secret-key                # Windows: set EVENTFLOW_API_KEY=my-secret-key
uvicorn app.main:app --reload
```
Interactive docs: http://localhost:8000/docs (calls need the `X-API-Key` header, so use curl or the simulator).

Simulate a check-in desk in a second terminal:
```bash
python scripts/checkin_simulator.py --event 1 M-0001 M-0002
```
(Register the members first, e.g. `curl -X POST -H "X-API-Key: my-secret-key" -H "Content-Type: application/json" -d '{"attendee_id":1}' http://localhost:8000/api/events/1/register`.)

Run tests: `pytest -q` (9 tests: auth, OData parsing and injection safety, validation, status workflow, waitlist promotion, check-in rules, shift capacity and overlap, feedback rules).

Docker: `docker build -t eventflow . && docker run -p 8000:8000 -e EVENTFLOW_API_KEY=my-secret-key eventflow`

## Example
```bash
curl -H "X-API-Key: my-secret-key" "http://localhost:8000/api/events?\$filter=status eq 'published'&\$orderby=start_time asc"
```

## Build it in Power Platform
1. Host the API over HTTPS (Azure App Service, or a dev tunnel for demos).
2. Power Apps → *Custom connectors* → *Import an OpenAPI file* → `connector/eventflow.swagger.json`; set the host; authentication = API key, header `X-API-Key`.
3. Create the Dataverse tables from `powerplatform/dataverse-schema.md` inside a solution.
4. Build the canvas app with `powerplatform/powerfx-snippets.md` and the flows from `powerplatform/flows/`.
5. Export with `pac solution export` and commit the unpacked solution to `solution/` (see `powerplatform/alm.md`).

## Repo layout
```
app/            FastAPI service (db, OData, endpoints, seed data)
tests/          pytest suite
connector/      Swagger 2.0 custom connector definition
powerplatform/  Dataverse model, security roles, Power Fx, flows, ALM guide
scripts/        check-in desk simulator
docs/           architecture
```
