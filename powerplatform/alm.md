# Application Lifecycle Management (ALM)

## Environments
`EventFlow-Dev` (unmanaged solution, makers work here) → `EventFlow-Test` (managed, UAT) → `EventFlow-Prod` (managed).

## Solution contents
Tables (see `dataverse-schema.md`), canvas app *EventFlow Check-in*, model-driven app *EventFlow Organizer Hub*, the three flows, the custom connector, **environment variables** and **connection references**.

## Source control workflow
```bash
# export from Dev and unpack into the repo so changes are reviewable in Git
pac auth create --environment https://<your-dev-org>.crm4.dynamics.com
pac solution export --name EventFlow --path ./out/EventFlow.zip --managed false
pac solution unpack --zipfile ./out/EventFlow.zip --folder ./solution/src --packagetype Unmanaged
git add solution && git commit -m "Update EventFlow solution"
```
(The domain suffix depends on your tenant region; copy the exact URL from the Power Platform admin center.)

## Deploying to Test/Prod
```bash
pac solution pack --zipfile ./out/EventFlow_managed.zip --folder ./solution/src --packagetype Managed
pac solution import --path ./out/EventFlow_managed.zip --environment <test-env-url>
```
Automate with the `microsoft/powerplatform-actions` GitHub Actions (export-solution, unpack-solution, import-solution) using a service principal stored in GitHub Secrets.

## Governance checklist
- DLP policy: put the EventFlow connector in *Business*, block consumer connectors in the same flows.
- Least-privilege security roles; no flows owned by individuals in Prod.
- Solution checker run before every release.
