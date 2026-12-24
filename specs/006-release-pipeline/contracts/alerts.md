# Contract: alerts and runbook entries

## Metrics

| Metric | Labels | Written by |
|---|---|---|
| `pons_expected_container` | `project` (`ai-staging`, `ai-prod`), `service` (container) | the deploy, `/var/lib/pons/metrics/apps-<env>.prom` |
| `pons_container_unhealthy` | `project`, `service` | `pons-container-health` timer (monitoring role), every minute; 1 while Docker says unhealthy |
| app `/metrics` | `project`, `service` added; others the app's (bounded, fabrica's contract) | Alloy, containers labelled `pons.metrics.port` |

## Rules

| Alert | Severity | When | Runbook |
|---|---|---|---|
| `ServiceDown` (spec 003) | critical | an expected app container is not running for 5 min | `service-down` |
| `ServiceRestarting` (spec 003) | warning | more than 3 starts in 15 min | `service-restarting` |
| `AppUnhealthy` (new) | critical | `pons_container_unhealthy == 1` for 5 min | `app-unhealthy` |

`AppUnhealthy` has `promtool` tests: fires after 5 minutes, stays silent at 4, silent for a healthy container.

A failed deploy needs no rule: GitHub mails the owner about the failed run.

## Runbook entries (`docs/runbook.md`)

| Entry | Covers |
|---|---|
| `deploy-failed` | reading the summary; which step; what is running now |
| `deploy-migration-failed` | old version still running; fix in fabrica; new release |
| `app-unhealthy` | the alert and a deploy's failed wait; revert the version change |
| `rollback-staging` | revert the bump on `main`; the deploy follows by itself |
| `rollback-prod` | revert pull request, owner merges, starts `deploy` for prod, approves |
| `promotion-refused` | the digest never ran in staging: promote the staging entry, not a new one |
| `run-waiting-approval` | replaces `run-stays-pending`: approval no longer holds the queue; approve or cancel |
| `run-lock-held` | a run waits for the lock: who holds it; a lock held past its holder's limit is taken over |
| `product-add` | config and version files for staging, then prod; database through `database-product-add` |
| `product-remove` | config removed; deploy removes containers; fresh backup; `database-remove` |
| `registry-login` | after terra's token rotation: run `deploy` for both environments |
| `image-not-protected` | `drift` found a protected digest missing from the registry |
