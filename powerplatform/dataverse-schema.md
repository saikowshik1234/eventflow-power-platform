# Dataverse data model

Publisher prefix: `ef`. Tables map one-to-one to the SQLite tables in `app/db.py`, so the API and the Power Platform solution share one model.

| Dataverse table | Primary name column | Key columns | API table |
|---|---|---|---|
| Venue (`ef_venue`) | Venue Name | Venue ID (alternate key), Capacity (Whole number) | `venues` |
| Event (`ef_event`) | Title | Venue (Lookup), Start, End (Date and time), Capacity, Status (Choice: Draft / Pending Approval / Published / Completed / Cancelled), Organizer | `events` |
| Member (`ef_member`) | Full Name | Member Code (alternate key), Email (alternate key), Department | `attendees` |
| Registration (`ef_registration`) | auto-number | Event (Lookup), Member (Lookup), Status (Choice: Confirmed / Waitlisted / Cancelled / Checked In), Registered At | `registrations` |
| Shift (`ef_shift`) | Role | Event (Lookup), Start, End, Slots Needed | `shifts` |
| Shift Signup (`ef_shiftsignup`) | auto-number | Shift (Lookup), Member (Lookup) | `shift_signups` |
| Feedback (`ef_feedback`) | auto-number | Event (Lookup), Member (Lookup), Rating (Whole number 1-5), Comment | `feedback` |

## Relationships
- Venue 1:N Event; Event 1:N Registration, Shift, Feedback
- Member 1:N Registration, Shift Signup, Feedback
- Shift 1:N Shift Signup. Event owns its Registrations, Shifts and Feedback (parental cascade delete).
- Alternate key on Registration (Event + Member) enforces "one registration per person per event" at the database level, matching the API rule.

## Design decisions
- **Status as a Choice column plus a Business Process Flow** (Draft → Approval → Published → Completed) gives organisers a guided stage bar in the model-driven app.
- **Rollup columns** on Event: *Confirmed Count*, *Checked-in Count*, *Average Rating* (rollups of Registration / Feedback).
- **Business unit = club or department**, so organisers only see their own club's events.

## Security roles
| Role | Event | Registration | Shift / Signup | Member | Feedback |
|---|---|---|---|---|---|
| Event Organizer | Create, Read, Write (Business Unit) | Read, Write (BU) | Full (BU) | Read | Read (BU) |
| Check-in Volunteer | Read | Read, Write (BU; status column only) | Read | Read | none |
| Volunteer Coordinator | Read | Read | Full (BU) | Read | none |
| Club Admin | Full (Organization) | Full | Full | Full | Full |

Column-level security: only Club Admin may edit Event *Status = Published* directly (organisers go through the approval flow); hide Member *Email* from Check-in Volunteer.
