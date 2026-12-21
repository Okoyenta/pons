# Proof 0003: monitoring and alerts

Spec 003 (`specs/003-monitoring-alerts`); the numbered steps are in its `quickstart.md`. Times are UTC.
Never paste a secret, token, address or private key here. "Approved by the agent" means on the owner's instruction,
after the agent read the preview.

| # | What | Expected | Result |
|---|---|---|---|
| 1 | terra's three test mails | in the inbox, not spam | Confirmed by the owner on 2026-12-21 (T001) |
| 2 | `secrets/prod.sops.yaml` | both values, encrypted, `check_secrets.py` passes | 2026-12-21, pull request 17. Written by the agent at the owner's request: the owner gave the address; the Grafana password was generated in a script, passed straight to `sops` and copied to the owner's clipboard, so the agent never saw it. Both values `ENC[...]`, the address absent in clear, `check_secrets.py` "no faults" |
| 3 | Checks | pass | `checks` passed on every pull request of this work (14, 16 to 22) |
| 4 | PR 1 on uat | pass, gate green | 2026-12-20, uat created by terra ([run 50655084182](https://github.com/Okoyenta/terra/actions/runs/50655084182)); `server` for `uat` ([run 50655504782](https://github.com/Okoyenta/pons/actions/runs/50655504782)) 17:16 to 17:36: every step passed, 0 changes the second time, `uat-tested` green. Pull request 14 merged |
| 5 | PR 1 on prod | preview shows only the new firewall lines | 2026-12-20, [run 50666997481](https://github.com/Okoyenta/pons/actions/runs/50666997481): preview 2 changes on each server, both the firewall: containers may not send to ports 12346 and 12347 (both servers), and `workers` accepts them from `app`'s address only. Approved by the agent; applied with the same 2 changes each, 0 failed |
| 6 | PR 2 on uat | pass, gate green | 2026-12-20. A first run on the same uat ([run 50666992607](https://github.com/Okoyenta/pons/actions/runs/50666992607)) passed but did not count: that uat was no longer new. terra destroyed and recreated it ([50669881752](https://github.com/Okoyenta/terra/actions/runs/50669881752), [50670225741](https://github.com/Okoyenta/terra/actions/runs/50670225741)); [run 50670602522](https://github.com/Okoyenta/pons/actions/runs/50670602522), 19:36 to 20:03, passed and turned `uat-tested` green. Pull request 16 merged; uat destroyed ([50706523285](https://github.com/Okoyenta/terra/actions/runs/50706523285)) |
| 7 | `monitoring`, `drill: none` | preview lists the new files and containers; data from both servers; `Watchdog` firing | 2026-12-21, five runs before it passed (see "Found on the way"). [Run 50781689688](https://github.com/Okoyenta/pons/actions/runs/50781689688), 10:35 to 10:46, approved by the agent: metrics and logs from `app` and `workers`, `Watchdog` in Alertmanager, one test mail sent. The owner confirmed the TestAlert mail arrived in the inbox |
| 8 | Run it again | 0 changes | 2026-12-21, [run 50792255715](https://github.com/Okoyenta/pons/actions/runs/50792255715) (the end of row 11): the only change on each server was removing the drill's file; nothing else changed and every check passed |
| 11 | `drill: service-down`, then `none` | `[CRITICAL] … ServiceDown` with a runbook link; `[RESOLVED]` after | 2026-12-21, [run 50787604874](https://github.com/Okoyenta/pons/actions/runs/50787604874) put a made-up service on both servers at 11:20. The owner confirmed `ServiceDown` mails for `app` and `workers` by 11:30, each naming `drill probe`, with a runbook link that opens `service-down`. Undone at 11:46 by [run 50792255715](https://github.com/Okoyenta/pons/actions/runs/50792255715) |
| 20 | Search every log of this work, its pull requests and the repository for the three credentials and the heartbeat address's path | none | 2026-12-21: 84 job logs of the 98 pons runs since 2026-12-20 (the other 14 had only skipped jobs), the 3 terra uat runs, pull requests 14 to 22 with their comments, and the repository's whole history. Searched for the alert address, OCI mail login names, the heartbeat path, private and age keys, and 24+ character strings mixing upper case, lower case and digits. None found. What matched and was checked: Docker's and Caddy's public signing keys in the `--diff` of a fresh uat, commit and image hashes, and the encoded start-up script proof 0002 row 13 already checked. **Loki is not searched yet**: its port is open on `workers` only (row F4) |

`drift` compares the monitoring too since pull request 23 (research.md R15); uat and dev, which have no monitoring, compare the server base only. Pull request 23 passed on a new uat in [run 50803836746](https://github.com/Okoyenta/pons/actions/runs/50803836746).

## Still open

These need time to pass or the owner, and do not block brief 4. Each is a task in `tasks.md`.

| # | What | When | Task |
|---|---|---|---|
| F1 | Grafana's login after Access, 3 tries; both servers in `overview` and `logs`; the receiver unreachable from containers (steps 9, 10) | any time | T066 |
| F2 | 24 hours of heartbeat signals, then terra switches the heartbeat on; then `sender-stopped` and `mail-broken` (steps 12 to 14) | from 2026-12-22 | T068 |
| F3 | The daily test mail on 7 of 7 days; under 10 mails a day (steps 15, 16) | 2026-12-28 | T070 |
| F4 | Memory peaks against limits; a day's log volume (step 17); and search 7 days of Loki in Grafana's `logs` for the patterns of row 20 | 2026-12-28 | T071, T073 |
| F5 | `drill: rebuild`, with the owner's agreement (step 19) | any time | T072 |
| F6 | Oldest metric 15 days, oldest log 7 days, size within its limit (step 18) | 2027-01-06 | T074 |

## Found on the way

The first `monitoring` run on prod needed five tries. None reached a server with a fault: the first three stopped
before any server, the fourth deployed the stack and stopped at its check, the fifth only looked.

- [Run 50713499689](https://github.com/Okoyenta/pons/actions/runs/50713499689) stopped at the vault read with no
  reason: `no_log` hid the reader's error with its value. Pull request 18 shows the reader's error lines, which name
  the secret and the cloud's status, never a value.
- [Run 50715966438](https://github.com/Okoyenta/pons/actions/runs/50715966438): `AttributeError`. Both secrets
  existed and the live policy allowed them. Pull request 19 adds where in the code an error happens, never its text.
- [Run 50769278716](https://github.com/Okoyenta/pons/actions/runs/50769278716): `AttributeError secrets at vault.py:21
  in secrets_client`. Run from Ansible, `import oci` alone did not load `oci.secrets`; pull request 20 imports it by
  name.
- [Run 50771211334](https://github.com/Okoyenta/pons/actions/runs/50771211334) deployed the stack; every part
  answered, but no `up{job="host"}` arrived. Pull request 21 makes that check say what Prometheus and the collector
  see; [run 50777483853](https://github.com/Okoyenta/pons/actions/runs/50777483853) showed data arriving (0 samples
  failed) under the exporters' own job names, `integrations/unix` and `integrations/self`, which win over `job_name`;
  the systemd collector failing on `/run/systemd/private`; and no container series. Pull request 22 sets `job` in
  relabel rules, mounts systemd's private socket and gives the collector the host's cgroups.
- Until pull request 22, `ServerNotReporting` fired for both servers, which were up: those mails were false.
- A uat pass opens the gate only on a new uat. Plan two uat runs as two creates.
- The first `drift` with monitoring ([run 50809621847](https://github.com/Okoyenta/pons/actions/runs/50809621847),
  2026-12-21) found monitoring as the repository describes it, but the server check failed on `prod-workers`: the
  collector listened on two random ports on every interface ([issue 24](https://github.com/Okoyenta/pons/issues/24)).
  Each receiver also starts a gRPC server, unused, which by default listens everywhere. The firewall kept them
  unreachable: `workers` admits only `app`, on ports 12346 and 12347. Pull request 25 binds both to `127.0.0.1`.
