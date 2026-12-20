# Power Fx snippets for the Check-in canvas app

Assumes the custom connector from `connector/eventflow.swagger.json` is added to the app with the connection name `EventFlow`.

## App.OnStart
```powerfx
Set(varEventId, 1);
Set(varLastResult, "");
```

## Event picker (drpEvent.Items)
```powerfx
EventFlow.ListEvents({'$filter': "status eq 'published'", '$orderby': "start_time asc"}).value
```
`drpEvent.OnChange`: `Set(varEventId, drpEvent.Selected.event_id); Refresh_Summary()` (see below).

## Scan to check in (BarcodeScanner1.OnScan)
```powerfx
With(
    {
        result: IfError(
            EventFlow.CheckInAttendee(varEventId, {member_code: BarcodeScanner1.Value}),
            Blank(),
            // The API returns a clear 409/404 message (not registered, already checked in, waitlisted...)
            Notify(FirstError.Message, NotificationType.Error)
        )
    },
    If(
        !IsBlank(result),
        Notify("Welcome, " & result.full_name & "!", NotificationType.Success);
        Set(varLastResult, result.full_name & " (#" & result.checked_in_total & ")")
    )
)
```

## Live counters (Timer1.OnTimerEnd, Duration = 10000, Repeat = true)
```powerfx
Set(varSummary, EventFlow.GetEventSummary(varEventId));
```
Labels: `varSummary.checked_in & " / " & varSummary.confirmed & " checked in"` and `"Seats left: " & varSummary.seats_left`.

## Registration screen (btnRegister.OnSelect)
```powerfx
With(
    { reg: IfError(
        EventFlow.RegisterAttendee(varEventId, {attendee_id: drpMember.Selected.attendee_id}),
        Blank(),
        Notify(FirstError.Message, NotificationType.Error)) },
    If(
        !IsBlank(reg),
        Notify(
            If(reg.status = "confirmed", "Seat confirmed!", "Event is full. Waitlist position " & reg.waitlist_position),
            NotificationType.Information
        )
    )
)
```

## Volunteer shifts gallery
`galShifts.Items = EventFlow.ListShifts(varEventId).value`
Disable the sign-up button when full: `btnSignup.DisplayMode = If(ThisItem.slots_left > 0, DisplayMode.Edit, DisplayMode.Disabled)`

## Tips
- Wrap every connector call in `IfError` and surface `FirstError.Message`; the API's validation messages are written to be user-readable.
- Use `Concurrent()` to load events and shifts together on screen start.
- Keep business rules (capacity, waitlist, overlap checks) in the API/Dataverse, not in Power Fx, so every client enforces the same rules.
