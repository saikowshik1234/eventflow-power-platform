# Flow 3: Post-event feedback and report (automated cloud flow)

**Business need:** collect ratings from people who actually attended, and give organizers a one-page result.

1. **Trigger:** Dataverse *Event* row modified, `ef_status` = *Completed*.
2. **Get event summary** (connector) for the event.
3. **List rows** of checked-in Registrations → *Apply to each*: send an email with a link to a Power Apps feedback screen (or Microsoft Forms), prefilled with Event ID and Member ID.
4. **Wait 3 days** (*Delay*), then call **Get event summary** again.
5. **Send email to Organizer:** attendance rate (`attendance_rate_pct`), no-shows (`confirmed - checked_in`), average rating and number of responses.
6. *(Optional)* Append a row to an Excel/Dataverse "Event Results" table for a Power BI dashboard.

**Why feedback is gated:** the API rejects ratings from people who did not check in, so the average reflects real attendees.
