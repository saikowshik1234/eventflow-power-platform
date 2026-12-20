# Flow 1: Event approval and publishing (automated cloud flow)

**Business need:** an event only opens for registration after an administrator approves it and the venue is confirmed free.

- **Trigger (Dataverse):** *When a row is added, modified or deleted* → Table `Event`, Change type `Modified`, Column filter `ef_status`.
- **Condition:** `ef_status` equals *Pending Approval*.
- **Start and wait for an approval** (Approve/Reject – First to respond): assignee = Club Admin group; details = title, venue, date, expected capacity.
- **If Approve:** call connector action **Change event status** with `status = published`. If the API returns *409 venue already booked*, send the organizer an email with the clash message (use *Configure run after → has failed*).
- **If Reject:** set status back to *Draft* and email the organizer with the approver's comments (`outputs('Start_and_wait_for_an_approval')?['body/responses'][0]['comments']`).

**Governance:** approvals go to a security group, not an individual; the connection runs under a service account.
