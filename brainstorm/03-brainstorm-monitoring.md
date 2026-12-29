# Brief 3: Monitoring and alerts

## Goal
Know when anything pons runs breaks, and know when the monitoring itself goes silent, before adding
the services that matter.

## What
- Metrics, logs, dashboards and alerts on `workers`, covering `app` and `workers` (so prod and
  staging). uat and dev are left out: they have no network path to prod.
- Metrics kept 15 days and logs 7 days, with limits so monitoring cannot fill the 50 GB disk.
- Dashboards at `grafana.appliedintelligent.com`, behind Cloudflare Access and its own login.
- Alerts by email (decided 2026-12-14), each with a severity and a runbook entry. The first set:
  memory above 85%, disk filling, a container restarting or down, a server not reporting.
- Alerts are grouped and repeats limited, so one fault sends few emails: terra warns at 80 in 24 hours.
- A regular test alert, the only way to notice mail that is accepted and then filed as spam.
- A failure to send mail is reported by another route.
- A constant "still alive" signal to the outside heartbeat, so silence raises an alert.
- Metrics, logs and alerts for what brief 2 installed, which ends that brief's exception.
- Dashboards and alert rules are files here. Edits made in the web interface do not last.

**In scope:** everything above. Memory on `workers`: about 1.35 GB for the stack, plus the collector.
**Out of scope:** database metrics (brief 4); business dashboards (brief 12); the cloud alarms and site
monitors, which are terra's and keep working when this stack is down.
**Waiting on:** brief 2 only. The mail service is live (terra spec 012, Oracle's own, 0 USD); its
contract is terra's `docs/pons/alert-mail.md`. Before planning, the owner checks that terra's three test
mails reached the inbox and not spam (proof 0012, row 2). Afterwards, terra switches the heartbeat on
(its spec 009).
**Open questions:**
- ~~Which mail service~~ Resolved 2026-12-14: Oracle's own, through terra spec 012.
- The other route that reports failed mail. The outside heartbeat is the obvious candidate.
- Where Grafana's own admin password lives and who holds it.

## Why
The build guide put monitoring fifth. Databases and backups would then have shipped with nobody told
when they fail, against our own rule that every service arrives with an alert. Moving it to third
means each later brief adds its own alerts to something that already works.

## Prompt for /specify
Give our production servers monitoring that tells the owner when something breaks, and that cannot
fail silently itself. It collects metrics and logs from both production servers, covering prod and
staging, and shows them on dashboards that only our team can open. Alerts go out by email; each one
has a severity and points to written instructions. The first alerts cover memory above 85 percent, a
filling disk, a service that is down or restarting, and a server that has stopped reporting. A constant
signal goes to an outside service, which emails the owner if it stops for more than five minutes.
Metrics are kept for 15 days and logs for 7, within limits that stop monitoring from filling the disk.
Dashboards and alert rules live in the repository. The throwaway and development servers are not
covered. Done means: a deliberately triggered alert arrives by email, stopping the alerting service
causes an outside alert, dashboards ask for our access login first, secrets do not appear in the logs,
and a rebuilt stack shows the same dashboards. Related alerts are grouped and repeats limited, a regular
test alert proves that mail still arrives, and a failure to send mail is reported by another route. It
must fit the memory planned for it. The mail service already exists; the contract is terra's
`docs/pons/alert-mail.md`. The cost is zero.
