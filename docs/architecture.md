# Architecture

```
 Check-in canvas app ─┐                           ┌─ Organizer Hub (model-driven app on Dataverse)
 (Power Apps)         │                           │
                      ▼                           ▼
               Custom connector  ◄──  Power Automate flows  ──►  Outlook / Teams / Approvals
                      │ HTTPS + X-API-Key
                      ▼
             EventFlow API (FastAPI)  ──►  Database (SQLite here; Azure SQL / Dataverse in production)
                      ▲
             Check-in simulator / QR scanners / web forms
```

## Why an API behind a custom connector?
Real projects often have to integrate with a system the platform doesn't ship a connector for. A custom connector wraps the REST API so makers use it like any built-in connector, while the API owns the business rules (capacity, waitlist promotion, venue clashes, overlapping shifts), keeping them out of client-side Power Fx.

## Key design decisions
- **Server-side rules:** the client can never over-book an event or double-book a volunteer.
- **State machine:** event status can only move along allowed transitions (draft → pending approval → published → completed/cancelled).
- **Safe OData:** field names are whitelisted and values are bound as parameters (tested against injection strings).
- **Timestamps** are normalised to UTC ISO-8601 so filtering and comparison are reliable.

## Production hardening (next steps)
- Host on Azure App Service or Azure Functions; keep the API key in Key Vault; switch the connector to OAuth 2.0 (Microsoft Entra ID).
- Replace SQLite with Azure SQL, or use Dataverse as the system of record.
- Add idempotency keys for registration calls, Application Insights logging and alerts.
