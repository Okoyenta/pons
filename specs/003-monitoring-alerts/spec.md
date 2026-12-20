# Feature Specification: Monitoring and Alerts — the owner hears when something breaks, and when monitoring itself goes silent

**Feature Branch**: `003-monitoring-alerts`

**Created**: 2026-12-20

**Status**: Draft

**Input**: User description: "Give our production servers monitoring that tells the owner when something breaks,
and that cannot fail silently itself. It collects metrics and logs from both production servers, covering prod and
staging, and shows them on dashboards that only our team can open. Alerts go out by email; each one has a severity
and points to written instructions. The first alerts cover memory above 85 percent, a filling disk, a service that
is down or restarting, and a server that has stopped reporting. A constant signal goes to an outside service, which
emails the owner if it stops for more than five minutes. Metrics are kept for 15 days and logs for 7, within limits
that stop monitoring from filling the disk. Dashboards and alert rules live in the repository. The throwaway and
development servers are not covered. Done means: a deliberately triggered alert arrives by email, stopping the
alerting service causes an outside alert, dashboards ask for our access login first, secrets do not appear in the
logs, and a rebuilt stack shows the same dashboards. Related alerts are grouped and repeats limited, a regular test
alert proves that mail still arrives, and a failure to send mail is reported by another route. It must fit the
memory planned for it. The mail service already exists; the contract is terra's `docs/pons/alert-mail.md`. The cost
is zero."

## Scope & Impact *(required by the constitution)*

| Item | Value |
|---|---|
| Environments affected | `prod`: the monitoring runs there and watches `app` and `workers`, so it covers everything prod, staging and shared run on them. `uat` only to test the firewall change (FR-030). `dev` is not touched. Neither uat nor dev is monitored. |
| Servers affected | `workers`: the monitoring stack (metrics store, log store, alert sender, dashboards) in its own project, plus a collector. `app`: a collector. Both: one host firewall rule, so that `app`'s collector can deliver to `workers` over the private network and nothing else can. |
| Services added or changed | Added: the monitoring stack and the two collectors. Changed: the host firewall on `workers`. Ends the constitution's Principle IX exception for what spec 002 installed. |
| Memory impact | `workers`: at most 1.35 GB for the stack, as the memory budget already plans (metrics 512 MB, logs 512 MB, dashboards 256 MB, alert sender 64 MB). The collectors must fit the system share already set aside: 0.5 GB on `app` and 0.4 GB on `workers`. Measured after a week; the budget is corrected if it does not fit. |
| Monthly cost | 0 USD. Mail goes through terra's existing service (free allowance; terra warns at 80 mails in 24 hours). The outside heartbeat is terra's, on a free plan. Monitoring data uses the existing 50 GB disk of `workers`. |
| uat run required | Yes, because the host firewall changes. The monitoring stack itself holds production secrets and data, so it is not run on uat (Constitution IV). |
| Linked changes | terra, afterwards: switch on the outside heartbeat once it receives signals (terra spec 009, PR 3; runbook `monitoring-silent`). The servers' private addresses are read from the servers at run time, and the heartbeat secret by name, so no terra output is copied. Grafana's address and its Access policy already exist in terra; the private network already lets `app` reach `workers`. No fabrica change. |
| Needs the owner | Before planning: confirm that terra's three test mails reached the inbox, not spam (terra proof 0012, row 2). Approving the uat run and each production run. Holding the dashboards' admin login. Approving the deliberate tests in the success criteria. Telling terra to switch the heartbeat on. |
| Exception to end | Constitution IX, Active Exception "for what spec 002 installs": ends when this work is in production. |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The owner is emailed when something breaks (Priority: P1)

A server runs low on memory, a disk fills, a service stops or keeps restarting, or a server goes quiet. Within
minutes the owner gets one email that says what is wrong, where, how serious it is, and which runbook entry to follow.

**Why this priority**: It is the reason for this work. Every later brief (databases, backups, Keycloak, APIs) adds its
alerts to this, and the constitution forbids shipping a service without one.

**Independent Test**: With the owner's approval, trigger one alert on purpose on a production server and confirm that
the email arrives, names the server, environment and severity, and links a runbook entry that exists. Then let the
condition end and confirm the "resolved" email.

**Acceptance Scenarios**:

1. **Given** a server's memory use above 85% for 10 minutes, **When** the condition holds, **Then** the owner is
   emailed a warning naming the server.
2. **Given** a disk that will be full within 24 hours at its current rate, or is above 80% full, **When** the
   condition holds for 15 minutes, **Then** the owner is emailed a warning; above 90% full it is critical.
3. **Given** a service that should be running, **When** it has not run for 5 minutes, **Then** the owner is emailed a
   critical alert naming the service, its environment and its server.
4. **Given** a service that restarts more than 3 times in 15 minutes, **When** that happens, **Then** the owner is
   emailed a warning, even if the service is running at that moment.
5. **Given** either server, **When** no data has arrived from it for 5 minutes, **Then** the owner is emailed a
   critical alert that the server stopped reporting.
6. **Given** an alert that was sent, **When** its condition ends, **Then** the owner is emailed once that it is resolved.
7. **Given** any alert email, **When** the owner opens it, **Then** it states the severity and links a runbook entry
   that exists in the repository.

---

### User Story 2 - Monitoring cannot fail silently (Priority: P1)

If the monitoring itself stops, or cannot send mail, or its mail lands in spam, the owner still finds out, by a route
that does not depend on the monitoring.

**Why this priority**: A monitoring system that is quietly down is worse than none: the owner believes all is well.
The brief's goal names this explicitly.

**Independent Test**: With the owner's approval, stop the alert sender and confirm the outside service emails the
owner. Separately, make mail sending fail on purpose and confirm that the owner is told by the outside route.
Check that the regular test email arrives in the inbox each day.

**Acceptance Scenarios**:

1. **Given** the monitoring runs, **When** a minute passes, **Then** a signal has reached the outside heartbeat.
2. **Given** the alert sender is stopped, or `workers` is down, **When** no signal has reached the outside heartbeat
   for 5 minutes, **Then** the outside service emails the owner, through mail that does not use this monitoring.
3. **Given** mail sending fails, **When** it has failed for 10 minutes, **Then** the signal to the outside heartbeat
   stops, so the owner is told by the outside route. When mail works again, the signal resumes by itself.
4. **Given** a normal day, **When** the test alert's time comes, **Then** the owner receives one test email, marked
   as a test, so the owner can see that mail still arrives in the inbox and not in spam.
5. **Given** a part of the monitoring stops working while the rest runs (a collector, the log store, the metrics
   store, rule evaluation), **When** that lasts 10 minutes, **Then** the owner is emailed.

---

### User Story 3 - One fault does not flood the inbox (Priority: P1)

When a server goes down, the owner gets a few emails about it, not dozens; related alerts arrive together, and a
problem still open is repeated rarely.

**Why this priority**: terra warns the owner at 80 emails in 24 hours, and a flooded inbox hides the alert that
matters. Floods also make the owner ignore the mail.

**Independent Test**: With the owner's approval, cause a fault that fires several alerts at once on one server and
leave it for some hours. Count the emails.

**Acceptance Scenarios**:

1. **Given** several alerts fire on the same server within a minute, **When** they are sent, **Then** they arrive
   in one email.
2. **Given** an alert still firing, **When** it was last sent less than 4 hours ago, **Then** it is not sent again.
3. **Given** a server that stopped reporting, **When** its other alerts would also fire because of it, **Then** only
   the "stopped reporting" alert is sent.
4. **Given** a fault that lasts 24 hours, **When** it ends, **Then** it caused at most 8 emails.

---

### User Story 4 - The team reads dashboards that only the team can open (Priority: P2)

The owner or a team member opens the dashboards' address, signs in with the team's access login, then with the
dashboards' own login, and sees memory, disk, services and logs of both servers, with prod and staging told apart.

**Why this priority**: Alerts say that something is wrong; dashboards and logs show why. It ranks below the alerts
because an emailed alert with a runbook already lets the owner act.

**Independent Test**: Open the address from a private browser window and confirm the access login comes first. Sign
in and confirm both servers and both environments show data. Search the logs of one service.

**Acceptance Scenarios**:

1. **Given** someone who has not signed in, **When** they open the dashboards' address, **Then** the team's access
   login appears and nothing of the dashboards is shown.
2. **Given** someone past the access login, **When** the dashboards open, **Then** they still ask for their own login.
3. **Given** a signed-in team member, **When** they open the overview dashboard, **Then** it shows memory, disk and
   service state of `app` and `workers`, and can be narrowed to prod or staging.
4. **Given** a signed-in team member, **When** they search the logs of one service in one environment for the last
   7 days, **Then** the results show.
5. **Given** the dashboards' address, **When** anyone tries to reach the dashboards on the server's network address
   instead, **Then** there is no answer.

---

### User Story 5 - Dashboards and alert rules come from the repository (Priority: P2)

A change to a dashboard or alert rule is a pull request. A rebuilt monitoring stack shows exactly what the repository
holds, and a change made only in the web interface does not last.

**Why this priority**: The constitution requires it (I, IX), and it is what makes a rebuild safe. It ranks below the
dashboards themselves because it is about keeping them, not having them.

**Independent Test**: Remove the monitoring stack and its stored settings (with the owner's approval), run the
deployment again, and compare dashboards and alert rules with the repository.

**Acceptance Scenarios**:

1. **Given** the stack is rebuilt from nothing, **When** the deployment finishes, **Then** the same dashboards and
   alert rules are present, with no step done by hand.
2. **Given** a dashboard changed in the web interface, **When** the stack restarts or is rebuilt, **Then** the
   repository's version is back.
3. **Given** an alert rule in the repository, **When** the repository checks run, **Then** they prove that the rule
   is valid, fires on sample data where it should and stays silent where it should not, and names a severity and a
   runbook entry that exists.
4. **Given** a deployment of the monitoring, **When** it runs a second time unchanged, **Then** it reports no changes.

---

### User Story 6 - Monitoring stays within its limits (Priority: P3)

Monitoring keeps 15 days of metrics and 7 days of logs, never fills the disk, and never takes more memory than planned.

**Why this priority**: The limits protect the services monitoring watches. They matter from the first day but are
verified over weeks.

**Independent Test**: After 16 days, confirm nothing older than the retention is kept, the monitoring data stays
within its disk share, and memory stays within its limits.

**Acceptance Scenarios**:

1. **Given** 16 days of running, **When** the oldest data is looked up, **Then** no metrics are older than 15 days
   and no logs older than 7 days.
2. **Given** a service that suddenly writes far more logs than usual, **When** the log limit is reached, **Then**
   excess logs are dropped, the disk share holds, and the owner is warned that logs are being dropped.
3. **Given** monitoring data reaches 90% of its disk share, **When** that happens, **Then** the owner is warned,
   before any limit is hit.
4. **Given** any monitoring part, **When** it tries to use more memory than its limit, **Then** it is held to that
   limit and the other services on the server are unaffected.

### Edge Cases

- **`workers` itself goes down**: the monitoring goes down with it and cannot alert. The outside heartbeat (5 minutes)
  and terra's own cloud alarms report it.
- **`app` goes down**: `workers` reports that `app` stopped reporting; the alerts that would follow from it are held back.
- **The network between the servers breaks**: `app` looks silent although it runs. The alert says "stopped reporting",
  and its runbook entry covers both causes.
- **A deployment restarts the monitoring**: a restart under 5 minutes causes no outside alert. Longer work follows the
  runbook (accept the alert or have terra pause the heartbeat for the window).
- **The alert sender writes the address it failed to reach into its own log**: the heartbeat address is a credential,
  so it must not appear in logs, including error messages, and those logs are themselves collected.
- **A service logs a secret by mistake**: that is the service's fault and is fixed there, but monitoring's own
  credentials must never reach any log.
- **The mail credential is rotated by terra**: the old one keeps working until pons re-reads the secret, reloads, and
  sends a test alert (alert-mail contract item 6).
- **Mail is accepted but filed as spam**: nothing fails, so only the owner missing the daily test email reveals it.
- **terra's mail limit is reached**: terra warns at 80 mails in 24 hours by its own route; grouping and repeat limits
  must keep normal running far below that.
- **A staging service fails**: it is alerted like prod, and the email says "staging" plainly.
- **A collector restarts**: a gap of a few minutes in data must not raise "stopped reporting" unless it lasts 5 minutes.
- **A container on `app` tries to send data to the monitoring**: only `app`'s collector is expected; the firewall
  admits `app` only, and anything arriving there is labelled by the collector, not trusted from the sender.
- **The disk share is reached before 15 days**: the size cap wins over time, and the owner is warned (User Story 6).
- **Clocks drift**: data with a wrong time is rejected or misplaced; servers keep time synchronised (spec 002).
- **The outside heartbeat is still paused** (before terra switches it on): silence raises nothing until then. The
  runbook says so, and the switch-on is a listed follow-up.

## Requirements *(mandatory)*

### Functional Requirements

**Collection**

- **FR-001**: Monitoring MUST collect metrics and logs from `app` and `workers`: the servers themselves (memory, disk,
  processor, network), every container, and the services spec 002 installed (container runtime, web proxy, host
  firewall, tunnel software, automatic updates).
- **FR-002**: Every metric and log line MUST carry its server and, where it belongs to one, its environment (`prod`,
  `staging`, `shared`) and service. Labels MUST have bounded values only: never user ids, emails or raw addresses.
- **FR-003**: uat and dev MUST NOT be monitored and MUST NOT be able to reach the monitoring.
- **FR-004**: The monitoring's own credentials (mail login, heartbeat address, dashboards' admin login) MUST NOT appear
  in any log, collected or not, nor in run output, job summaries, previews or the repository.

**Alerts**

- **FR-005**: The first alert rules MUST cover: memory above 85% (User Story 1, scenario 1), a filling disk
  (scenario 2), a service down (scenario 3), a service restarting (scenario 4), and a server that stopped reporting
  (scenario 5), on both servers.
- **FR-006**: Alert rules MUST also cover the monitoring itself: a part of it down, a collector silent, logs dropped
  by limits, monitoring data near its disk share, and failed mail sending (FR-013).
- **FR-007**: Every alert MUST state one of two severities, `critical` (act now) or `warning` (act within a working
  day), and link its entry in `docs/runbook.md`. Every rule MUST have such an entry before it can be merged.
- **FR-008**: Every alert email MUST name the alert, severity, server, environment (where there is one), when it
  started, and the runbook link. It MUST NOT contain secrets or personal data.
- **FR-009**: Alerts MUST go by email to the owner only, through terra's mail service as its contract requires
  (`docs/pons/alert-mail.md`): STARTTLS, the exact sender address, and the credential read from the vault at deploy time.
- **FR-010**: Alerts for the same server that fire close together MUST be sent in one email. An alert still firing
  MUST NOT be sent again within 4 hours. When a server stops reporting, alerts that follow from it MUST be held back.
  A resolved alert MUST be announced once.
- **FR-011**: A test alert MUST be emailed once a day, at a fixed time, clearly marked as a test, so the owner can see
  that mail arrives in the inbox.

**Monitoring that cannot fail silently**

- **FR-012**: While the monitoring runs, it MUST send a signal to terra's outside heartbeat every minute. The address
  MUST be read from the vault (`pons-betterstack-heartbeat`) at deploy time. The outside service emails the owner
  after 5 minutes without a signal.
- **FR-013**: When mail sending has failed for 10 minutes, the heartbeat signal MUST stop until mail works again, so
  the owner is told by the outside route. The runbook MUST tell the owner, receiving that outside alert, how to tell
  "monitoring down" from "mail failing".

**Dashboards**

- **FR-014**: Dashboards MUST be reachable only through terra's address `grafana.appliedintelligent.com` behind the
  team's access login, and then MUST ask for their own login. They MUST listen on `workers` itself only.
- **FR-015**: An overview dashboard MUST show memory, disk, processor and service state for both servers, narrowed by
  environment, and the monitoring's own health. Logs MUST be searchable by server, environment and service.
- **FR-016**: Dashboards, alert rules, the alert routing and the monitoring settings MUST be files in the repository.
  The running stack MUST load them at start, and changes made only in the web interface MUST NOT survive a restart.
- **FR-017**: The repository checks MUST validate every alert rule and dashboard, test every alert rule against
  sample data, and refuse a rule without a severity or with a runbook link to a missing entry.

**Limits**

- **FR-018**: Metrics MUST be kept 15 days and logs 7 days.
- **FR-019**: Monitoring data MUST stay within a disk share of 10 GB on `workers`: metrics capped by size as well as
  time, logs capped by time with ingestion limits sized to fit.
- **FR-020**: Each monitoring part MUST have a memory limit; the stack on `workers` MUST total no more than 1.35 GB,
  and each part's internal limits MUST be set to fit its memory limit.

**Network**

- **FR-021**: Nothing the monitoring adds may listen beyond the server itself, except what `workers` must receive from
  `app`'s collector, which MUST listen on the private address only and be admitted by the firewall from `app` only.
- **FR-022**: The tunnel software's configuration MUST NOT be changed; the dashboards' address already exists in terra.

**Deployment**

- **FR-023**: The monitoring MUST be deployed from `main` only, by hand, with the owner's approval after a preview,
  in the servers' run queue. A second run on an unchanged server MUST report no changes.
- **FR-024**: A deployment MUST wait for every monitoring part to report healthy and then check that data from both
  servers arrives, before it counts as done.
- **FR-025**: All software MUST run at versions pinned in the repository.
- **FR-026**: After the mail credential or heartbeat address is rotated, a run MUST re-read it, reload the alert
  sender and send a test alert.
- **FR-027**: The monitoring MUST keep working after a server reboot without any step by hand.

**Documents**

- **FR-028**: `docs/runbook.md` MUST have an entry for every alert, plus: monitoring silent (the outside alert), mail
  failing, the daily test email missing or in spam, a rotated credential, rebuilding the stack, and planned
  maintenance longer than 5 minutes.
- **FR-029**: The constitution's Principle IX exception for spec 002 MUST be closed. The memory budget, `README.md`
  and `CLAUDE.md` MUST match the finished state.
- **FR-030**: The firewall change on `workers` MUST pass a uat run before merge, as every server-level change.

### Key Entities

- **Metric**: a number measured over time on one server, labelled by server, environment and service; kept 15 days.
- **Log line**: a line of output from a service or server, with the same labels; kept 7 days.
- **Alert rule**: a condition in the repository with a severity, a duration, and a runbook entry.
- **Alert**: a rule that is firing, for one server, environment or service; sent, grouped, repeated or resolved.
- **Test alert**: the daily email that proves mail arrives.
- **Heartbeat signal**: the minute-by-minute proof of life sent to terra's outside service.
- **Dashboard**: a view defined in the repository, opened behind the access login.
- **Runbook entry**: the written instructions an alert links to.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A deliberately triggered alert reaches the owner's inbox within 5 minutes, with severity, server and a
  runbook link that opens the right entry; its "resolved" email follows within 5 minutes of the cause ending.
- **SC-002**: With the alert sender stopped on purpose, the owner receives the outside service's email within 10 minutes.
- **SC-003**: With mail sending made to fail on purpose, the owner receives the outside service's email within
  20 minutes; once mail works again the heartbeat resumes with no step by hand.
- **SC-004**: Opening the dashboards' address from a browser that has not signed in shows the access login first, 3 of 3
  tries; past it, the dashboards' own login is asked for.
- **SC-005**: A search of 7 days of collected logs, every run log and job summary of this work, and the repository
  finds none of the monitoring's three credentials.
- **SC-006**: After the stack is rebuilt from nothing, its dashboards and alert rules match the repository exactly,
  and a change made earlier in the web interface is gone.
- **SC-007**: A fault on one server that lasts 24 hours causes at most 8 emails; in normal running, the monitoring
  sends fewer than 10 emails a day, test alert included.
- **SC-008**: The daily test email is in the owner's inbox, not spam, on 7 of 7 days.
- **SC-009**: Every alert rule fires on sample data where it should and stays silent where it should not, in the
  repository checks: 100% of rules; and every rule links an existing runbook entry.
- **SC-010**: Measured a week after deployment, the stack on `workers` uses no more than 1.35 GB, and the collectors
  fit in the system share (0.5 GB on `app`, 0.4 GB on `workers`).
- **SC-011**: After 16 days, no metrics are older than 15 days, no logs older than 7 days, and monitoring data uses no
  more than 10 GB.
- **SC-012**: The outside heartbeat shows a signal every minute for 24 hours before terra switches it on.
- **SC-013**: A second deployment reports 0 changes; after a reboot of each server, data from it is back within
  5 minutes with no step by hand.
- **SC-014**: The monthly cost stays at 0 USD.

## Assumptions

Brief 3 left two questions open. These are the answers this spec uses; `/speckit-clarify` may change them.

- **The other route for failed mail**: the outside heartbeat. Sending stops while mail fails (FR-013), so the outside
  service's own mail tells the owner. terra also warns, by its own route, when mail bounces or is dropped.
- **The dashboards' admin login**: generated once, stored encrypted in `secrets/prod.sops.yaml`, and held by the owner.
  Team members get their own logins later, if needed; this work creates only the admin.

Others:

- **Thresholds and timings**: the durations, the 4-hour repeat, the 80%/90% disk levels and the 3-restarts-in-15-minutes
  rule are common starting points, to be tuned once real data shows. Memory above 85% is the brief's.
- **Severities**: two, `critical` and `warning`. Both are emailed; only the subject and the runbook's urgency differ.
- **Staging**: its services are alerted like prod's, since both run on the same servers and a staging fault can starve prod.
- **Test alert**: daily, in the owner's morning, outside the reboot and backup hours. It costs one of terra's 80 daily mails.
- **Disk share**: 10 GB of the 50 GB on `workers`, leaving room for PostgreSQL (brief 4).
- **Rebuild**: dropping the monitoring's stored data in SC-006 is agreed with the owner first. The data holds logs,
  so the constitution's rule on data is respected. Weekly backup of the dashboards' database is brief 5's.
- **Runbook links** point to `docs/runbook.md` on GitHub; the repository is public, so entries hold no secrets.
- **The owner** is the only recipient, as the mail contract requires.

### Dependencies

- Brief 2 is finished: both servers have the base, the container runtime and the firewall.
- terra's mail service (spec 012) and its secret `pons-alert-mail-smtp`, and the owner's check of its three test mails.
- terra's outside heartbeat (spec 009) and its secret `pons-betterstack-heartbeat`, paused until terra switches it on.
- terra's dashboards' address and access policy, which already exist.

### Out of scope

- Database metrics and alerts (brief 4); backup alerts and their heartbeats (brief 5); application metrics and API
  health (brief 8); business dashboards (brief 9).
- terra's cloud alarms and outside site monitors, which keep working when this monitoring is down.
- Monitoring uat or dev.
- Any alert channel other than email.
