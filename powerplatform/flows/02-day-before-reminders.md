# Flow 2: Day-before reminders (scheduled cloud flow)

**Business need:** fewer no-shows. Every registered attendee gets a reminder the day before.

| Step | Action | Configuration |
|---|---|---|
| Trigger | Recurrence | Daily at 09:00 |
| 1 | Compose `tomorrowStart` / `tomorrowEnd` | `formatDateTime(addDays(utcNow(),1,'yyyy-MM-dd'),'yyyy-MM-ddT00:00:00')` and the matching 23:59:59 value |
| 2 | Connector – **List events** | `$filter` = `status eq 'published' and start_time ge '<tomorrowStart>' and start_time le '<tomorrowEnd>'` |
| 3 | Apply to each event | List Dataverse rows from `Registration` where Event = current and Status = Confirmed |
| 4 | Apply to each registration (concurrency 10) | Send email: title, start time, venue, "bring your member QR code" |
| 5 | Teams post | Organizer channel: "Tomorrow: *title*, *n* confirmed, *m* on waitlist" using **Get event summary** |

**Notes:** concurrency control speeds up large events; a *Scope* with Try/Catch posts failures to a monitoring channel.
