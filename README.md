# EventFlow: Event, Registration & Volunteer Management for Microsoft Power Platform

[![CI](https://github.com/saikowshik1234/eventflow-power-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/saikowshik1234/eventflow-power-platform/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688)
![License](https://img.shields.io/badge/license-MIT-green)

A low-code-ready solution for running events: planning and approval, registration with automatic waitlists, QR check-in, volunteer shifts and feedback. It pairs a **tested REST API** with a **Microsoft Power Platform design** (custom connector, Dataverse model, Power Automate flows, Power Fx, ALM).

## Project status

| Part | Status | Evidence |
|---|---|---|
| EventFlow REST API (FastAPI) | **Built and tested** | 12 automated tests pass on every push (CI badge above) |
| OData-style querying (`$filter`, `$orderby`, `$top`, `$skip`, `$select`) | **Built and tested** | Injection-safety test; examples in [docs/demo.md](docs/demo.md) |
| Custom connector definition (Swagger 2.0) | **Built and validated** | CI checks it is valid and matches the real API routes |
| Dockerfile, CI pipeline | **Built** | `docker build` and GitHub Actions |
| Dataverse model and security roles | **Designed** | [powerplatform/dataverse-schema.md](powerplatform/dataverse-schema.md) |
| Power Automate flows (approval, reminders, feedback) | **Designed** | [powerplatform/flows/](powerplatform/flows/) |
| Power Fx for the check-in canvas app | **Designed** | [powerplatform/powerfx-snippets.md](powerplatform/powerfx-snippets.md) |
| ALM (environments, managed solutions, pac CLI) | **Documented** | [powerplatform/alm.md](powerplatform/alm.md) |

The API, tests and connector are working code. The Power Apps and Power Automate parts are documented designs and formulas, ready to build in the maker portal with the connector (see [Build it in Power Platform](#build-it-in-power-platform)).

## Architecture

```mermaid
flowchart LR
    A["Check-in canvas app<br/>(Power Apps)"] --> C["Custom connector<br/>(Swagger 2.0)"]
    F["Power Automate flows<br/>approval, reminders, feedback"] --> C
    C -->|"HTTPS + X-API-Key"| API["EventFlow API<br/>(FastAPI)"]
    API --> DB[("Database<br/>SQLite here, Azure SQL or Dataverse in production")]
    S["Check-in simulator /<br/>QR scanners / web forms"] --> API
    F --> O["Outlook / Teams / Approvals"]
```

**Why an API behind a custom connector?** Real projects often integrate with systems that have no built-in connector. The connector lets makers use the API like any other connector, while the API owns the business rules (capacity, waitlists, venue clashes, overlapping shifts) so they cannot be bypassed from client-side Power Fx. More in [docs/architecture.md](docs/architecture.md).

## Business processes covered

| Process | Where |
|---|---|
| Event approval and publishing | `POST /api/events/{id}/status`, Flow 1 |
| Registration, waitlist, promotion on cancellation | `POST /api/events/{id}/register`, `POST /api/registrations/{id}/cancel` |
| QR / ID check-in | `POST /api/events/{id}/checkin`, Power Fx scan handler |
| Volunteer shift sign-up (full and overlapping shifts rejected) | `POST /api/shifts/{id}/signup` |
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

Interactive docs: <http://localhost:8000/docs> (calls need the `X-API-Key` header, so use curl or the simulator).

Simulate a check-in desk in a second terminal:

```bash
python scripts/checkin_simulator.py --event 1 M-0001 M-0002
```

Register the members first, for example:
`curl -X POST -H "X-API-Key: my-secret-key" -H "Content-Type: application/json" -d '{"attendee_id":1}' http://localhost:8000/api/events/1/register`

Run the tests: `pytest -q`

Docker: `docker build -t eventflow . && docker run -p 8000:8000 -e EVENTFLOW_API_KEY=my-secret-key eventflow`

## Example

```bash
curl -H "X-API-Key: my-secret-key" "http://localhost:8000/api/events?\$filter=status eq 'published'&\$orderby=start_time asc"
```

See [docs/demo.md](docs/demo.md) for real request and response output.

## What the tests cover

12 tests run on every push through GitHub Actions:

- **API behaviour (9):** authentication, OData parsing and injection safety, event validation, status workflow and venue clashes, registration with waitlist promotion, no registration for unpublished events, check-in rules, volunteer shift capacity and overlap, feedback rules.
- **Connector contract (3):** the connector is valid Swagger 2.0, every connector action exists in the real API, and every action has a readable name for makers.

## Build it in Power Platform

1. Host the API over HTTPS (Azure App Service, or a dev tunnel for demos).
2. Power Apps, then Custom connectors, then Import an OpenAPI file, and choose `connector/eventflow.swagger.json`. Set the host; authentication is an API key in the `X-API-Key` header.
3. Create the Dataverse tables from `powerplatform/dataverse-schema.md` inside a solution.
4. Build the canvas app with `powerplatform/powerfx-snippets.md` and the flows from `powerplatform/flows/`.
5. Export with `pac solution export` and commit the unpacked solution to `solution/` (see `powerplatform/alm.md`).

## Roadmap

- [ ] Build and screenshot the check-in canvas app and the approval flow in a Power Apps developer environment
- [ ] Host the API (Azure App Service) and publish a live demo link
- [ ] Switch connector authentication to OAuth 2.0 (Microsoft Entra ID)
- [ ] Commit the exported, unpacked solution to `solution/`

## Repo layout

```
app/            FastAPI service (database, OData parser, endpoints, seed data)
tests/          API tests and connector contract tests
connector/      Swagger 2.0 custom connector definition
powerplatform/  Dataverse model, security roles, Power Fx, flows, ALM guide
scripts/        Check-in desk simulator
docs/           Architecture and demo output
```

## License

MIT, see [LICENSE](LICENSE).
