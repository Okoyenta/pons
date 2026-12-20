# Quickstart: proving monitoring and alerts

Each step names the success criterion it proves. Results go into `docs/proofs/0003-monitoring.md`, with run links.
Every step that changes production needs the owner's approval for that run, named in the request.

## Before

1. The owner confirms that terra's three test mails reached the inbox, not spam (terra proof 0012, row 2).
2. `secrets/prod.sops.yaml` exists with `alert_mail_to` and `grafana_admin_password` (research.md R14);
   `scripts/check_secrets.py` passes.
3. Checks pass locally: `scripts/install-tools.sh checks && scripts/checks.sh`. Rule tests are in that run (SC-009).

## PR 1: firewall

4. uat: `server` workflow, target `uat`, from the PR's branch. Expect: pass, second run 0 changes, `uat-tested`
   green.
5. prod: `server` workflow, target `prod`, after merge. Expect: preview shows only the new firewall lines; apply passes; tunnel
   logins work.

## PR 2: the stack

6. uat run as in step 4 (inventory and requirements changed).
7. `monitoring` workflow, `drill: none`, after merge. Expect: preview lists the new files and containers, with
   secret tasks skipped; apply passes; the checks report data from `app` and `workers` and `Watchdog` firing.
8. Run it again. Expect 0 changes (SC-013).
9. Open `https://grafana.appliedintelligent.com` in a private window. Expect the Access login first, then Grafana's
   own (SC-004, 3 tries). Open `overview`: both servers, filter `env`. Open `logs`: lines from both servers.
10. From `app`, try `workers`' receiver ports from a container (spec 002's test container); expect no answer. From
    another container on `workers`, try `127.0.0.1`-published ports via the private address; expect no answer.

## Alerts and the heartbeat

11. **SC-001**: `drill: service-down`. Expect within 5 minutes after `for` elapses: a `[CRITICAL] workers: ServiceDown`
    mail with a runbook link that opens `service-down`. Then `drill: none`; expect `[RESOLVED]` within 5 minutes.
12. **SC-012**: terra's heartbeat shows a signal every minute for 24 hours. Then the owner asks terra to switch it on.
13. **SC-002**: `drill: sender-stopped`. Expect Better Stack's mail within 10 minutes. Then `drill: none`; the heartbeat
    resumes and Better Stack resolves.
14. **SC-003**: `drill: mail-broken`. Expect `MailFailing` firing in Grafana, the heartbeat silent, and Better Stack's
    mail within 20 minutes. Then `drill: none`; mail and heartbeat resume with no other step.
15. **SC-008**: the daily test mail is in the inbox on 7 of 7 days.
16. **SC-007**: count mails over a week (Grafana's `monitoring` dashboard counts sends): under 10 a day. The 24-hour
    fault figure follows from routing (contracts/alerts.md) and is checked by counting during step 13's alerts.

## Limits

17. **SC-010**: after 7 days, peak memory of each container against its limit; Alloy on `app` and `workers` against
    the system share. Correct the memory budget if needed.
18. **SC-011**: after 16 days, oldest metric 15 days, oldest log 7 days, `pons_directory_bytes` total ≤ 10 GB.
19. **SC-006**: with the owner's agreement, `drill: rebuild` (removes the stack's containers and volumes, then deploys). Expect the same dashboards and rules; a dashboard edited in the web interface earlier cannot be
    saved, and a new one made there is gone.

## Safety

20. **SC-005**: search 7 days of Loki, every run log and summary of this work, and the repository for the three
    credentials' patterns and for the heartbeat host's path, as proof 0002 row 13 did. Expect none.
21. **SC-013** reboot: at each server's next reboot window, data from it back within 5 minutes; no alert but
    `ServerNotReporting` if the reboot outlasts 5 minutes.
22. **SC-014**: no new bill line; terra's mail count under its warning.
