# Runbook

What to do when something breaks. This file, like the whole repository and its logs, is public: never
write a secret here.

## connection-failed

A run stopped before or while reaching a server. Run the `connect` workflow for the same target: it changes
nothing and its message names the step that failed.

| Message starts with | Meaning | Do |
|---|---|---|
| `listing:` | A server the target needs is not in the cloud's list of running servers. It is not built or is stopped, or our cloud identity lost its right to see it: the cloud answers that with an empty list, not an error | Look at the server in the OCI console. Running there means a lost right or a changed tag: fix it in terra. For dev, start it with terra's `dev` workflow |
| `gateway: could not read pons-access-ci` | The gateway token could not be read from the vault. 401: the cloud key is wrong. 404: the right or the secret is gone | Compare with terra's `docs/pons/credentials.md`, and fix it in terra |
| `gateway: token refused` | Cloudflare Access refused the token: expired, replaced or no longer allowed | Follow terra's runbook `access-token-rotate` |
| `gateway: tunnel down` | `cloudflared` on that server is not connected | Check the server is running. If it is, use terra's runbook `bastion-break-glass`. Never edit `cloudflared`'s settings or token from here |
| `gateway: no answer` | GitHub's machine could not reach Cloudflare, or the server's address does not exist | Run it again. If it repeats, check Cloudflare's status page, then the server's hostname in terra |
| `login:` | The gateway answered, but SSH did not accept us | The login key on the server and the one in the GitHub environment differ: see `login-key-replace` |

## run-waiting-approval

A `prod` or `shared` run waits for the owner's approval. Since spec 006 it holds up nobody: jobs that wait for an
approval are outside GitHub's queue, and every run takes the servers' run lock only once it starts
(research.md R1). Approve it after reading its preview, or cancel it. GitHub cancels a waiting run after 30 days.

A run that stays "pending" for another reason waits in the queue behind a run that is running: see the Actions page.

## run-lock-held

A run's log says `run lock: held by <run> for <n> s; waiting`. Another run on the same servers is changing them, and
this one waits for it, checking every 20 seconds, for 50 minutes at most and never more than half of its own job's time
left, so that it still has time for its own work.

1. Open the holder's run. If it is still running, let it finish; this run then goes on by itself.
2. If this run gave up (`still held by … giving up while this job has time left`), start it again once the holder has
   finished. Short jobs such as `connect` (15 minutes) give up after about 7 minutes.
3. A holder that died (cancelled runner, lost connection) leaves the lock behind. The next run takes it over once it is
   older than the holder's limit (65 minutes; 140 for a uat test; 245 for `backups` start and `restore`), and says so in its summary. Do not
   remove the lock by hand: wait, or start the run again later.
4. The lock is `/var/lib/pons/run-lock` on `app` (production's servers), `uat` or `dev`, written by
   `scripts/run-lock.sh` and kept across reboots. `holder` names the run, its start and its limit.

## uat-test

`main` refuses a pull request whose status `uat-tested` is not green. It is red when the pull request changes how
servers are set up (`scripts/server-level-paths.txt`) and its newest commit has not passed on uat.

1. In terra, run the `uat` workflow with `create`. uat is destroyed after 3 hours at most.
2. Here, run the `server` workflow: "Use workflow from" the pull request's branch, target `uat`.
3. When it passes, `uat-tested` turns green by itself. In terra, run `uat` with `destroy`.

If the run passes but the status stays red, the run says why. A pass counts only when:

- the server was new. After a failed run, fix it and try again on the same server as often as you like, but the
  last run needs a new one;
- the branch holds every server-level change on `main`. Merge `main` into it;
- no commit was added since. Any new commit needs its own run.

There is no way around this check, also for an urgent fix and for a revert. If the status never appears at all,
open the `uat-required` run of that pull request: while it fails, nothing can be merged.

## unreachable-after-change

A run ended with `login: ... no new login after the change`, or a check named this entry. The run stopped there, so
no other server was changed.

1. Run `connect` for the same target. If it works, read the failed check's message: the server is reachable and only
   that setting is wrong. Fix it by pull request.
2. If it fails at `gateway: tunnel down`, wait 5 minutes and try again: the tunnel may still be restarting.
3. If nobody can log in, use terra's runbook `bastion-break-glass`. The firewall lets it in. On the server, look at
   `systemctl status pons-firewall cloudflared ssh` and `journalctl -b -p warning`.
4. As an emergency only: `nft delete table inet pons` removes our firewall until the next boot. The cloud's own
   network rules still keep strangers out. Never edit `cloudflared`'s settings.
5. Put what you did by hand into a role, or undo it, within one working day, and record it here.
6. If the server cannot be repaired, terra's runbook `server-replace` makes a new one. Then run `server` for `prod`.

"Listening beyond the server itself" means that a program accepts connections from other machines. The firewall
drops them, but find out what started it and bind it to `127.0.0.1` or remove it.

## update-or-reboot-failed

Security updates install between 06:00 and 07:00 UTC. A reboot they need comes at the next 04:00 (`app`) or 04:30
(`workers`).

- **What happened**: `/var/log/unattended-upgrades/unattended-upgrades.log`; `journalctl --list-boots`;
  `/var/run/reboot-required` exists while a reboot is still due.
- **A server did not come back**: terra's alarms `server-down` and `tunnel-down` report it, usually within 10 minutes
  of the reboot. Follow those entries. A new kernel that does not start needs terra's `server-replace`.
- **A run failed during the window**: run it again. It continues where it stopped.
- **The check for swap or the window failed**: run `server` for `prod`, which puts the setting back.

## servers-differ

The daily `drift` run found that a production server differs from the repository, or could not finish the
comparison. It opened an issue labelled `drift`, or commented on the one already open. It changed nothing.

1. Open the run linked in the issue. Its summary lists each server and task, and the full preview below it.
2. Find the cause:
   - **A merged change still waiting for its production run.** The preview shows exactly that change. Start
     `server` for `prod` as usual.
   - **A change made by hand on a server.** Put it into a role by pull request, or let the next `server` run
     for `prod` undo it. Never leave it.
   - **"Compare the address with the copy in prod_private_addresses".** terra replaced a server. Copy terra's prod output
     `server_private_ips` into `inventory/group_vars/all.yml` by pull request, with a uat run: until then the checks that
     dev and uat cannot reach production prove nothing for that server.
   - **"Could not finish".** Read the failed step: the `login:` and `check:` messages name their own runbook
     entry. If GitHub cancelled the run, run `drift` again by hand.
3. When a `drift` run by hand from `main` is clean, close the issue with a line on what it was.

An installed Ubuntu security update is not a difference: packages without a set version are only checked as
present. GitHub switches the schedule off after 60 days without a commit and says so by email. Run `drift` by
hand once to switch it on again.

## site-not-answering

`appliedintelligent.com` or `staging.appliedintelligent.com` does not show the holding page.

| You see | Meaning | Do |
|---|---|---|
| Cloudflare error 1033 or 530 | the tunnel is down | `connect` for `staging`, then `connection-failed` |
| Cloudflare error 502 | the tunnel works, Caddy does not | `systemctl status caddy` and `journalctl -u caddy` on `app`; run `server` for `prod` |
| An empty page with 404 | Caddy does not know the name | `caddy_holding_names` in `roles/caddy/defaults/main.yml` |

Other names, such as `auth`, answer 404 on purpose until their service exists.

## tunnel-software-upgrade

Cloudflare does not tell us about a new version here: look at its release page now and then.

1. In `roles/cloudflared_upgrade/defaults/main.yml`, move the current version and SHA-256 to the `previous` pair, and
   enter the new ones. The SHA-256 of `cloudflared-linux-arm64.deb` is on the release page.
2. Open a pull request and follow `uat-test`. uat starts from the previous version and upgrades it.
3. Merge, then run `server` for `prod`. SSH drops for a few seconds on each server; the run logs in again by itself.

If the run says that the tunnel's settings, token or service changed, stop: pons must never change them. Compare with
terra's `modules/server/cloud-init.sh.tftpl`.

## login-key-replace

The only keys that may log in are `login_keys` in `inventory/group_vars/env_prod.yml` and `env_uat.yml`. Each run
removes any other key. terra's `docs/pons/credentials.md` says which CI key is where. **If a key was exposed, start
now and do not wait for a quiet moment.**

1. Follow terra's runbook `login-key-rotate` to make the new key, but do not store it in GitHub yet.
2. Add the new public key to `login_keys`, next to the old one. Pull request, `uat-test`, merge, run `server` for
   `prod`.
3. Store the new private key in the GitHub environments. Run `connect`.
4. Remove the old public key the same way. A run refuses a list without the owner's key or the key it is using.
5. Prove that the old key is refused, then run `credentials-proof` with `refusals`.

For an exposed key that cannot wait for uat, remove it by hand in an SSH session first, then do the steps above.

The dev server is not set up by these runs (brief 7). Replace its key as terra's `credentials.md` says, with dev
started.

## encryption-key-lost-or-exposed

`secrets/<env>.sops.yaml` opens with two keys: the environment's own, kept in its GitHub environment as
`SOPS_AGE_KEY`, and the recovery key, kept offline by the owner.

**Lost**, with nobody else having it:

1. Make a new key with `age-keygen`, version 1.4.0 or later. Keep it out of every repository and synced folder.
2. Replace the old public half in `.sops.yaml`. If the recovery key was lost, replace it in all four rules.
3. Re-encrypt each affected file with a key that still works: `sops updatekeys secrets/<env>.sops.yaml`.
4. For an environment's key, store the new private half:
   `grep '^AGE-SECRET-KEY-' <file> | gh secret set SOPS_AGE_KEY --repo Okoyenta/pons --env <env>`.
5. Merge by pull request, then run `credentials-proof` with `keys`. For the recovery key, run
   `SOPS_AGE_KEY_FILE=<file> scripts/keys-proof.sh recovery` on the laptop, and store it in two offline places.

If both keys of a file are lost, its values cannot be recovered. Make new ones at each service and write the
file again.

**Exposed**, or possibly seen by someone else: a new key alone does not help. Old versions of the file stay in
the public history and the old key still opens them.

1. Replace **every value** in each file that key opens, at the service it belongs to. An environment's key
   opens one file; the recovery key opens all four.
2. Do the steps for a lost key, with the new values in the file.

## monitoring-secrets

`secrets/prod.sops.yaml` holds two values the monitoring needs (spec 003): `alert_mail_to`, the address alerts go
to, and `grafana_admin_password`, Grafana's own login after Access. Only the owner writes it. Encrypting needs only
the public keys in `.sops.yaml`, so no private key is needed on the laptop.

Changing one value inside the file (`sops edit` or `sops set`) needs the prod or recovery private key. Without one,
write the whole file again with the public keys only, both values included:

1. Make a password of 32 characters or more, without `'`, and keep it in your password manager: it is how you log in.
2. From the repository, with `sops` 3.13 or later, pipe both values into `sops encrypt`, never through a file or the
   screen. For example, with the password in the clipboard (PowerShell):

   ```powershell
   $doc = "alert_mail_to: ""<your address>""`ngrafana_admin_password: ""$(Get-Clipboard -Raw)"""
   $doc | sops encrypt --filename-override secrets/prod.sops.yaml --input-type yaml --output-type yaml `
     | Set-Content -Encoding utf8NoBOM secrets/prod.sops.yaml
   ```

   With a private key at hand, `sops edit secrets/prod.sops.yaml` changes one value in an editor instead.
3. `python3 scripts/check_secrets.py` must pass. Commit by pull request; it takes effect at the next prod
   `monitoring` run, which restarts Grafana.

Grafana's database is rebuilt at every start, so the password in the file is always the one that works.

## memory-high

`MemoryHigh`: a server has used more than 85% of its memory for 10 minutes. The next step is the kernel killing
containers.

1. Open the `containers` dashboard for that server: which container grew? Compare with its `mem_limit` and with the
   memory budget in `pons Infrastructure Repository Build Guide.md`.
2. A container at its limit is held there; it does not take the server down. Memory used outside containers points
   at the system share (OS, `cloudflared`, Caddy, the collector).
3. Shrink or move what grew by pull request, and correct the budget. Restarting it only buys time.

## disk-filling

`DiskFilling`: the root disk will be full within 24 hours at the last 6 hours' rate, or is above 80%.
`DiskAlmostFull`: above 90%. A full disk stops databases, logs and updates.

1. Open the `overview` dashboard: when did it start growing? Then the `monitoring` dashboard: monitoring's own data
   is capped at 10 GB (`monitoring-data-large`).
2. On the server, read only: `sudo du -xh --max-depth 2 / | sort -h | tail -20` and `docker system df`.
3. Fix the cause by pull request (a log limit, a retention, an image clean-up). Never delete backups or a database's
   files. The disk cannot grow without cost (terra).

## service-down

`ServiceDown`: something that should run on that server has not run for 5 minutes: a systemd unit (`unit` label) or
a container (`project` and `service`). The list is in `/var/lib/pons/metrics/*.prom`, written by each deploy.

1. Open the `logs` dashboard for that service; the last lines usually say why.
2. A container: run that project's deploy again (for monitoring, the `monitoring` workflow). A unit: run `server`.
3. If a deploy removed the service on purpose, its expected file must go with it: fix the deploy.
4. `project="drill"` is the `service-down` drill: run `monitoring` with `drill: none`.
5. `project="cache-prod"` or `"cache-staging"` (spec 007): run `cache` for that environment. It starts empty, which
   apps must bear; if it stops again, see `cache-not-answering`.

## service-restarting

`ServiceRestarting`: a container started more than 3 times, or a unit restarted more than 3 times, in 15 minutes.
It may be running now and still broken.

1. Open the `logs` dashboard for that service around the restarts. Look for out-of-memory: the `containers`
   dashboard shows memory against the limit.
2. Fix the cause by pull request: configuration, limit or version. Rolling back an app is reverting its version commit.

## app-unhealthy

`AppUnhealthy`: a container has been running but failing its own health check for 5 minutes (`project` and
`service`). An app deploy (spec 006) waits for the same check, so a version that never becomes healthy fails its
deploy first; this alert also covers one that turns unhealthy later. `pons-container-health` writes the state every
minute, on each server, to `/var/lib/pons/metrics/health.prom`.

1. Open the `logs` dashboard for that service; the health check's failures and the app's own errors are there.
2. If it began with a deploy, roll back: revert that version commit and deploy again.
3. If not, the cause is outside the version (a database, a secret, memory): see `service-restarting` and the
   `containers` dashboard, and fix it by pull request.
4. The alert clears on its own once Docker reports the container healthy again.

## server-not-reporting

`ServerNotReporting`: no data from a server for 5 minutes. Its other alerts are held back meanwhile.

1. Is it running? terra's `server-down` alarm and the OCI console say. If not, follow terra's runbook.
2. Running, but silent: the collector on it stopped, or `app` cannot reach `workers`' receiver (ports 12346 and
   12347). Run `connect` for `staging`; then run `monitoring` with `drill: none`, which restarts the collector.
3. If `workers` itself is silent, the whole monitoring may be down: the outside heartbeat (`monitoring-silent`) says.

## monitoring-part-down

`MonitoringPartDown`: one part of the monitoring (Prometheus, Loki, Alertmanager, Grafana or a collector) has not
answered for 10 minutes. `RulesFailing`: rules cannot be evaluated, or Prometheus cannot hand alerts to
Alertmanager. Either way, some alerts may be missing.

1. Open the `monitoring` dashboard; then the `logs` dashboard for `project="monitoring"`.
2. Run `monitoring` with `drill: none`: it restarts what is not running and waits for each part to be healthy.
3. If a configuration was just changed, revert that pull request.

## logs-dropped

`LogsDropped`: Loki refused log lines in the last 10 minutes, because a service wrote more than the limit
(research.md R10 of spec 003) or a line was too long. Those lines are lost; the disk is safe.

1. In the `logs` dashboard, find the service whose volume jumped.
2. Make that service quieter by pull request. Raise Loki's limits only if the real volume needs it, and check that
   7 days still fit in the 10 GB share.

## monitoring-data-large

`MonitoringDataLarge`: Prometheus's and Loki's data together are above 9 GB of their 10 GB share on `workers`.
Prometheus deletes its oldest data at 6 GB by itself; Loki keeps 7 days whatever their size.

1. The `monitoring` dashboard shows which grew. Loki: see `logs-dropped`, and lower the ingestion limit by pull
   request if needed. Prometheus: look for a metric with too many label values (a label that is not bounded).
2. As a last resort, with the owner's agreement, the `rebuild` drill drops all monitoring data (`monitoring-rebuild`).

## mail-failing

`MailFailing`: every alert mail tried in the last 10 minutes failed. It cannot reach you by mail: while it fires,
the heartbeat stops, so Better Stack's own mail tells you (`monitoring-silent`).

1. Grafana's `monitoring` dashboard shows mails failed and the reason in Alertmanager's log (`logs` dashboard,
   `service="alertmanager"`).
2. Authentication errors: the mail credential changed. Follow `monitoring-credential-rotated`.
3. Connection errors: check Oracle's Email Delivery status; terra warns separately about bounces and its daily limit.
4. If the `mail-broken` drill is running, run `monitoring` with `drill: none`.

## test-mail-missing

The daily test mail (`[TEST] Daily test alert`, 06:00 UTC) did not arrive, or arrived in spam. Nothing else
reports this: the mail was accepted, so no failure is counted.

1. Look in spam. If it is there, mark it as not spam and add `monitoring@alerts.appliedintelligent.com` to your
   contacts; tell terra's owner (SPF, DKIM, DMARC of `alerts.appliedintelligent.com`).
2. If it is nowhere: is the monitoring alive (Better Stack shows the heartbeat)? Is `MailFailing` firing in Grafana?
3. Run `monitoring` with `test_mail` to try again at once.

## monitoring-silent

Better Stack mailed that `prod alertmanager` sent nothing for 5 minutes (terra's heartbeat, its runbook
`monitoring-silent`). Every other alert may be silent too.

1. Can you open Grafana? If not, `workers` or the monitoring is down: check terra's `server-down` alarm, then run
   `monitoring` with `drill: none`.
2. If Grafana opens and `MailFailing` fires there, mail is the problem: see `mail-failing`. The heartbeat resumes by
   itself once mail works.
3. If a drill is running (`sender-stopped`, `mail-broken`), this is the expected result: run `drill: none`.
4. Planned work longer than 5 minutes: see `monitoring-maintenance`.

## monitoring-maintenance

Planned work that stops `workers`, Alertmanager or mail for more than 5 minutes: a reboot outside the 04:00 to 05:00
UTC window, a `server` run with a reboot, a `rebuild` drill, or terra replacing a server.

1. Before: decide whether Better Stack's mail is acceptable. For a short window it is; note the start time.
2. For a longer window, ask terra's owner to pause the heartbeat (terra's runbook) and to switch it back on after.
3. Expect `ServerNotReporting` and `MonitoringPartDown` mails for the server being worked on; one mail per server,
   grouped, and a resolved mail when it returns.
4. After: in Grafana's `monitoring` dashboard every part answers and heartbeat signals arrive each minute. If the
   heartbeat was paused, confirm terra switched it back on.

## monitoring-credential-rotated

terra replaced the mail credential (`pons-alert-mail-smtp`) or the heartbeat address (`pons-betterstack-heartbeat`).
The old mail credential keeps working until this is done, except after a leak.

1. Run `monitoring` with `test_mail`. It reads both again from the vault, reloads Alertmanager and sends one test mail.
2. Check the test mail arrived, and that Better Stack shows the heartbeat.
3. Tell terra's owner it is done (alert-mail contract, item 6).

## monitoring-rebuild

Rebuild the monitoring stack from the repository, dropping all its data: 15 days of metrics and 7 of logs. Use it
when data is damaged or to prove that a rebuild gives the same dashboards and rules (spec 003, SC-006).

1. Agree it with the owner first.
2. Run `monitoring` with `drill: rebuild`. It removes the project's containers and volumes on `workers`, then deploys.
3. Check the four dashboards and that alerts and the heartbeat work. Nothing else is lost: Grafana keeps no state.

## database-down

`DatabaseDown`: the managed MySQL (`engine="mysql"`) or the AI database (`engine="postgres"`) has not answered the
`metrics` login from `workers` for 5 minutes. Apps using it are failing now.

1. The AI database: open the `logs` dashboard for project `databases`, service `postgres`. Run `databases` for
   `prod` with `drill: none`; it starts the container again and waits until it answers. If it stops again, read why
   in its logs before running anything else. Never remove the `postgres` volume.
2. The managed MySQL: follow terra's `mysql-unreachable` (and `mysql-maintenance` during its window). pons cannot
   start it.
3. Both down at once points at `workers` or its network: `server-not-reporting`.

## database-connections

`DatabaseConnectionsHigh`: more than 80% of a database's connections in use for 10 minutes. `DatabaseConnectionsFull`:
more than 95% for 5 minutes; the next app to connect is refused.

1. Open the `databases` dashboard: which database holds them? Each login has its own cap (`scripts/databases_model.py`),
   so one app cannot take another's.
2. A leak in an app (connections never returned) is fixed in fabrica; restarting that app frees them for now.
3. If the load is real, raise that login's cap by pull request. The `databases` run refuses caps that do not fit the
   server's limit with 10 left for the administrator.

## mysql-space

`MySQLStorageHigh`: the managed MySQL holds more than 40 GiB of its 50 GiB. `MySQLStorageFull`: more than 45 GiB.
terra's `prod-mysql-storage` alarm watches the same volume from the cloud (terra runbook `mysql-storage`).

1. Open the `databases` dashboard: which database grew, and when?
2. Remove what is no longer needed in that app (fabrica), or a product taken off the list (`database-product-remove`).
3. MySQL.Free cannot grow. More space is a paid shape: terra's decision, not a pons change.

## postgres-space

`AIDatabaseFillsDisk`: at the last 24 hours' growth, the AI data fills `workers`' disk within 7 days.

1. Open the `databases` dashboard: which database grows, and how fast? Then `disk-filling` for the rest of the disk.
2. Data an app should not keep is removed in that app (fabrica). `VACUUM FULL` frees space but locks tables: agree it
   with the owner and run it from a reviewed playbook only.
3. The disk cannot grow without cost (terra).

## database-metrics-missing

`DatabaseMetricsMissing`: no `mysql_up` or `pg_up` from `workers` for 10 minutes. The databases may be fine; nobody
is watching them.

1. Was `monitoring` run after `databases` for `prod`? The `metrics` logins must exist first.
2. Open the `logs` dashboard for project `monitoring`, service `alloy`, and look for the exporter's errors (they name
   no password).
3. Run `monitoring` with `drill: none`; it writes the connection strings again from `secrets/prod/*/metrics.sops.yaml`.

## database-product-add

Give a new product its two databases and logins (spec 004, US5).

1. Start the `passwords` workflow from `main` with the product's name: the same name as in terra's
   `stacks/products.yaml`.
2. Open the pull request from the link in its summary. The `checks` run lists "Databases this change adds": exactly
   two databases and two logins, plus the backup logins' new rights. Merge it.
3. Run `databases` for `prod`, then `staging`, each with `proof: true`.

## database-product-remove

Taking a product off `environments/products.yml` drops nothing: its databases, logins and data stay, and every run
reports them as "kept, not listed".

1. Agree the removal with the owner. Its apps must be gone from both `environments/*/config.yml` first
   (`product-remove`), and its name off `environments/products.yml` by pull request.
2. The removal needs a complete copy of `<product>_prod` and `<product>_staging` from the same UTC day. The nightly
   jobs keep copying them until the next `backups` run installs jobs without them: so remove after a night's copy
   and before any `backups` run, or start `backups` with `start: mysql` for each environment before merging step 1.
3. Run `databases` from `main` with `action: remove`, target `prod`, and the product's name. The preview checks the
   refusals and says what it would drop; approve `apply`. It drops both databases and both logins.
4. Remove `secrets/{prod,staging}/mysql/<product>_*.sops.yaml` by pull request, then run `databases` for prod and
   staging: the backup logins lose their rights on the dropped databases.

## database-password-change

Replace one login's password, after a leak or by choice.

1. Remove its file (`secrets/<env>/<engine>/<login>.sops.yaml`) by pull request, then start `passwords` with the
   product (or for a fixed login, any listed product): it makes the missing file only.
2. Runs never change a password on their own (`update_password: on_create`). In a branch, set `update_password:
   always` (MySQL) or `no_password_changes: false` (PostgreSQL) for that login only, and run `databases` for its
   target from that pull request's review. Undo it in the same pull request before merging.
3. Restart the app that uses it, and run `databases` with `proof: true`.

## database-password-missing

A `databases` run stopped: "No password file for ...". It changed nothing.

1. Start `passwords` from `main` with the product named; it makes the missing files only.
2. Merge its pull request, then run `databases` again.

## database-password-refused

A `databases` run stopped: "MySQL refused to make ...", with MySQL's error. `(1819, ...)` means its password policy
(`validate_password`) refused the password's form.

1. If none of those logins exists yet, start `passwords` from `main` with `renew: mysql`, merge its pull request, and
   run `databases` again.
2. If the policy changed after logins were made, raise it in terra first: pons cannot read or set the policy.

## database-admin-rotated

terra replaced the MySQL administrator's password (`pons-mysql-admin`; terra runbook `mysql-admin-rotate`). Nothing
in pons holds it: the next `databases` run reads it again. Run `databases` for `prod` to check it works.

## database-unknown-login

A `databases` run reports a login or database marked "unknown": made by hand, not by pons. Or it reports that
`metrics` "holds" a server-wide right the repository does not give: the managed MySQL lets pons add such rights but not
take them away. In a preview, both count as a difference, so `drift` opens an issue each day until they are settled.

1. Find who made it and why. pons never drops a login or database on its own.
2. Either add it to the model by pull request, or have the owner approve dropping it, or revoking the right, by hand.
3. "kept, not listed" is a product taken off the list: `database-product-remove`.

## cache-logins-switch-on

Once, before the caches are first set up (spec 007, research.md R6). Until then `environments/products.yml` has no
`cache:` line and no cache login exists.

1. Start the `passwords` workflow from `main` with `cache_logins` ticked. It writes `cache: []` and makes
   `secrets/{prod,staging}/valkey/metrics.sops.yaml`, each encrypted to its own environment's key and the recovery
   key: the statistics-only login each cache's health check and Alloy use.
2. Open the pull request from the link in its summary and merge it.

## cache-product-add

Give a product a login in each environment's cache (spec 007, contracts/app-settings.md). Its login may use only keys
and channels that start with `<name>:`.

1. Start the `passwords` workflow from `main` with the name in `cache` (the product's name; it needs no database). It
   adds the name to `cache:` and makes `secrets/{prod,staging}/valkey/<name>.sops.yaml`.
2. Open the pull request from the link in its summary and merge it.
3. Run `cache` for `staging`, then for `prod` (the owner approves after the preview). Each store restarts with the
   new login, **empty**: every product's cached data in that environment is gone, so do it at a quiet time.
4. Add `cache: <name>` to the app's entry in `environments/staging/config.yml`, and later in prod's, each by pull
   request. Its next deploy gives its containers `REDIS_URL` and `REDIS_PREFIX`. Run `cache` before that deploy:
   the login must exist in the store first.

## cache-product-remove

Take a product's login out of both caches. Its keys go with the next restart, which the removal causes.

1. Its apps must no longer ask for the cache (`environments/*/config.yml`).
2. In one pull request, take its name off `cache:` in `environments/products.yml` and delete
   `secrets/{prod,staging}/valkey/<name>.sops.yaml`: the checks refuse one without the other.
3. After merging, run `cache` for `staging`, then for `prod`. Each store restarts without the login, empty.

## cache-password-rotate

Replace one cache login's password, after a leak or by choice.

1. One login: remove its file (`secrets/<env>/valkey/<login>.sops.yaml`) by pull request, then start `passwords` from
   `main` with any listed product: it makes the missing file only. Every cache login at once: start `passwords` with
   `renew: valkey`. Unlike the databases', a cache's logins take their password from the file on every run, so
   nothing else is needed on the server side.
2. Run `cache` for that environment (for `renew`, both): the store restarts, empty, with the new hash. The cache
   run also rewrites the `metrics` password file, which Alloy reads again by itself.
3. Restart the product's apps in that environment (its deploy), so they read the new password.

## cache-not-answering

`CacheNotAnswering`: the `cache-<env>` store runs but has refused or not answered the `metrics` login for 5 minutes.
Critical for prod, a warning for staging. Apps go on without it, more slowly.

1. Open the `logs` dashboard for service `valkey`: a crash loop, `NOPERM`, or `WRONGPASS` says which.
2. `WRONGPASS` for `metrics`: the password file and `users.acl` disagree. Run `cache` for that environment; it writes
   both from the same file.
3. Otherwise run `cache` for that environment: it starts the store again, empty. If it stops again, check workers'
   memory (`memory-high`): the store may be killed at its container limit.

## cache-memory-near-ceiling

`CacheMemoryNearCeiling`: a store has used more than 90% of its data ceiling (prod 90 MB, staging 44 MB) for 10
minutes. At the ceiling it evicts the least recently used keys, which is how a cache works; a store always near it
has too little room for what its products keep.

1. On the Overview dashboard's Cache panels, see whether memory rose with a release, and the hit ratio.
2. A product keeping keys without expiry, or large values: ask fabrica to set expiries or keep less.
3. Raise the ceiling only by changing `cache_stores` and the build guide's memory budget in one pull request, with
   the constitution's memory rule in mind. The run restarts the store, empty.

## cache-evicting

`CacheEvicting`: a store reached its ceiling and dropped keys in the last 15 minutes. It resolves 15 minutes after
evictions stop. Short bursts after a release are normal; steady eviction means a lower hit ratio.

1. The store keeps no count per product: compare the products' own metrics and recent releases with the memory curve.
2. Then as `cache-memory-near-ceiling`.

## cache-proof-and-drills

The `cache` workflow's `proof` and `drill` inputs (spec 007, quickstart.md steps 4 to 8) run `playbooks/cache-proof.yml`.
Each restarts the store, which empties it.

- `proof` (staging or prod): adds two temporary logins, `proofa` and `proofb`, whose passwords exist only in the run;
  checks store and read from `app` and `workers`, the refusals, a restart, and the health check; then sets the store up
  again without them. Each check is listed as pass or fail.
- `drill: fill` (staging): writes three times the ceiling; expect `CacheEvicting` at once and
  `CacheMemoryNearCeiling` after 10 minutes. The temporary logins stay until the next `cache` run without a drill,
  which empties the store and clears both alerts.
- `drill: down` (staging): stops the store; expect `ServiceDown` within 10 minutes. The next `cache` run starts it.
- target `dev` with `proof`: while dev runs, checks that dev cannot connect to either cache.

If a proof stops halfway, the temporary logins stay in the store with passwords nobody has; the next `cache` run
removes them.

## cache-needs-persistence

A product wants data in the cache to survive a restart. The caches keep nothing on disk (spec 007, Q1): every change
of their settings or logins, every reboot and every crash empties them, and nothing is backed up.

1. Tell fabrica: such data belongs in its database, or in a new store that a new spec plans, with persistence,
   backups, a restore drill and its own memory budget.
2. Do not turn on `save` or `appendonly` here.

## dev-setup

The `dev` workflow sets up the development server (spec 008). dev runs non-stop since 2026-12-28 (terra pull request 117); terra's `dev` workflow starts and stops it by hand.

1. Start dev with terra's `dev` workflow (start).
2. Start pons's `dev` workflow with `check: setup`. It shows what would change in the summary, then sets dev up. A run
   while dev is stopped fails at once and says so.
3. `check: reach` checks, read-only, that dev cannot connect to prod's servers, the MySQL, the AI database or the
   caches.

## dev-tool-not-answering

`vscode.appliedintelligent.com` or `code.appliedintelligent.com` passes the Access login, then shows an error.

1. Wait a minute: each tool restarts itself 5 seconds after it stops.
2. In the other tool's terminal, or over SSH: `systemctl --user status code-server t3code` and
   `journalctl --user -u code-server -u t3code -n 50`.
3. Still down: run `dev` with `check: setup`; it puts back the units, the versions and the policy. T3 Code does not start
   with an invalid `/etc/t3code/policy.json`; the run checks it before writing it.

## dev-agents-out-of-memory

An agent, a build or a terminal command stopped suddenly. T3 Code, its agents and every editor terminal share 3 GB
(`dev_limits`); past it, the largest process is stopped, and the editor keeps its own memory.

1. See it: `journalctl --user -u t3code -n 50`, or `dmesg | grep -i "out of memory"` (over SSH).
2. Run fewer agents at once, or the build with less parallelism.
3. An agent run from an editor extension counts against the editor's 2 GB instead; run agents from a terminal or T3 Code.
4. Raising the limits is a pull request to `dev_limits`; the two maxima together stay within 5.5 GB.

## dev-disk-full

dev's disk is 50 GB and cannot grow without cost.

1. See what is large: `du -xh --max-depth=2 ~ | sort -h | tail -20`.
2. Safe to clear: `~/.npm/_cacache`, `~/.cache/pip`, build output, old T3 Code worktrees (T3 Code's
   Settings → Maintenance).
3. Nothing on dev is backed up: push what you want to keep first (`dev-work-out`).

## dev-nightly-stop

There is no nightly stop since 2026-12-28 (terra pull request 117): dev runs until someone presses stop in terra's `dev`
workflow. What stops work on dev now:

- **The reboot for updates**: at 03:00 UTC (`dev_reboot_time`), only on a day a security update needs one. Both tools
  come back by themselves; unsaved editor changes can be lost, and agents in the middle of a task are stopped.
- **The stop button**: the same soft shutdown. A dev left stopped for more than 89 days needs one more press of stop,
  or its down alarm may email (terra runbook `dev-power`).

Save and commit before leaving work running overnight. dev is not backed up: work that has not
left dev (`dev-work-out`) is lost if terra replaces the server.

## dev-first-sign-in

After the first `dev` run, and again if terra replaces dev. pons holds no credential for dev (spec 008 Q1).

1. In the editor's terminal: `claude auth login` and `codex login`, or use T3 Code's welcome page.
2. A git credential that can only read: a fine-grained GitHub token with read-only "Contents" on the repositories you
   need, stored with `git config --global credential.helper store` and one `git fetch`.
3. **Never** a token or key that can push. A uat run from a branch can reach dev while it runs, so a push credential
   here would lead to `main` (terra `docs/pons/credentials.md`).
4. T3 Code may ask once to pair this browser: run `t3 pair` in the editor's terminal and open the link it prints,
   with `http://127.0.0.1:3773` replaced by `https://code.appliedintelligent.com`.

## dev-work-out

dev cannot push. From the laptop, with SSH to dev through Access (`cloudflared access ssh`, host
`ssh-dev.appliedintelligent.com`):

```sh
git remote add dev ubuntu@ssh-dev.appliedintelligent.com:/home/ubuntu/<repo>
git fetch dev
git push origin dev/<branch>:<branch>
```

## dev-tool-add

1. Edit `dev_tools` in `inventory/group_vars/role_dev.yml`: an Ubuntu package by name, an editor extension as
   `publisher.name@version` from Open VSX, or a new version of Node.js, code-server or T3 Code with its checksum.
2. Merge, start dev, run `dev` with `check: setup`.
3. Extensions do not update themselves (the editor's machine settings), so that the run does not undo an update: a new
   version is a new pin. The coding agents update themselves.

## backup-failed

`BackupFailed`: a nightly job (or the drill) ended with at least one database not stored (or not restored and checked).
The other databases of that job were still stored; the job sent `/fail` to its outside check and no success.

1. Read why: the `logs` dashboard, server `workers`, unit `pons-backup-<job>.service`. Each line names the database,
   the step and the client's first error line; never a value.
2. Usual causes: the managed MySQL in its maintenance window (terra's `mysql-maintenance`); a store key rotated by terra
   (run `backups` for that target, which reads it again); "exists in the store" (two runs in the same second: run it
   again); no room on `workers` (`disk-filling`).
3. Run the job again: `backups`, the target, `start: mysql` or `postgres` (or `restore-drill`). It must end in success
   before the night's copy counts.

## backup-late

`BackupLate`: a job has not succeeded for 26 hours (the drill: 32 days), and has not failed either: it did not run.

1. Is its timer running? `ServiceDown` for `pons-backup-<job>.timer` says no: run `backups` for its target, which starts
   it again. A `drill: skip-postgres-staging` left on is undone by a `backups` run for staging with `drill: none`.
2. Was `workers` down? `server-not-reporting`. A timer catches up a missed night when the server starts again.
3. If nothing is done, terra's outside check follows at 30 hours (33 days for the drill): `backup-silent`.

## backup-silent

terra's outside check alerts that a job is silent, and nothing here alerted. Most often the heartbeat address was
rotated by terra (its contract, step 6), so the job reports to an address that is no longer watched.

1. Run `backups` for the job's target: it reads every address again.
2. Start that job with `start` and check that the outside check shows the report. If it does not, tell terra's owner.

## backup-first-report

A job reported to its outside check for the first time. terra's checks start paused (contract step 5), so the owner of
terra must switch each on: tell them which job reported (`mysql_prod`, `mysql_staging`, `postgres_prod`,
`postgres_staging`, `restore_drill`) and when. Note the date in `docs/proofs/0005-backups.md`.

## restore-scratch-left

`RestoreDrillScratchLeft`: scratch databases (`<db>_drill`) have been on the prod side for more than a day. A drill was
stopped half way, or a `restore` into a scratch database was kept for inspection.

1. If someone is still inspecting one, leave it, and tell them. The alert stays until it is gone.
2. Otherwise run `backups`, target prod, `start: restore-drill`. The drill removes every scratch database first, and again
   at its end.

## backup-store-large

`BackupStoreLarge`: the two stores hold more than 7 GiB together; the free allowance is 10 GB (terra's `r2-usage`).
Copies expire on their own (prod after 30 days, staging after 7); pons never deletes one.

1. Find what grew: the `databases` dashboard, "Backups: bytes each job stored".
2. Back up less, never more often: a table that should not be in a copy is a change to its product, by pull request.
3. If the stores must hold more, it is a cost decision for the owner, and a change in terra.

## backup-grew

`BackupGrewSharply`: a job stored more than twice its week's average. Often an import or a migration in that product;
sometimes data that should not be there. Find which database grew (the job's journal lines name each one's bytes), ask
the product's owner, then follow `backup-store-large` if it stays.

## restore-drill-by-hand

The owner wants proof now that last night's prod copies can be restored (after a change to the jobs, or before an
audit): run `backups`, target prod, `start: restore-drill`, and approve. The summary shows each database's tables and
rows, and the result. Each database's scratch copy is removed at the end, and the drill reports to its outside check.

## backup-restore-lost

One database is gone (dropped, or its data lost), and the apps using it are failing. A restore never goes over a
database that holds a table, so the database is first made again, empty. What is lost: everything since its last copy
(up to a day).

1. Stop the product's writes if they can be stopped (its owner decides).
2. Run `databases` for its target: the database is in the model, so it is made again, empty, with its login's rights.
3. Run `restore`: the target (`shared` for `keycloak`), `database` its name, `copy: latest` (or an older one the preview
   lists), `into` the same name. Read the preview, approve. The run checks every table's rows against the copy's.
   If it stops partway or the rows differ, see `backup-restore-stopped`.
4. Start the product again and check it.

## backup-restore-stopped

A `restore` ended with exit 1 (a failure, rows that differ, or a run stopped 10 minutes before the server's daily
reboot, "stopped before the server's reboot"), or exit 3 "too close to the reboot". The copy in the store is untouched.

- **Exit 3, too close to the reboot.** Nothing was done. Every backup command refuses to start in the 25 minutes before
  the reboot (04:05 to 04:30 UTC on `workers`); run it again after the reboot.
- **Exit 1.** The database may now hold some tables, and a restore never goes over a database that holds one, so
  running it again is refused. Do not empty it by hand.
  1. Follow `backup-restore-damaged` from step 2: give the database the next number in `environments/replaced.yml`
     by pull request, and run `databases` for its target. It makes the new, empty database; the half-filled one is
     kept and reported as "replaced, kept".
  2. Run `restore` again with `into` the new name, at least 25 minutes before the reboot. A large database that took
     long the first time can start right after the reboot, which leaves the most time.
  3. Deploy the product so it reads the new name. Drop the half-filled database only when the owner agrees.

## backup-restore-damaged

One database still exists but holds wrong data. Its data is kept (Constitution VII) and a new database takes its place.

1. Take a fresh copy first: `backups`, its target, `start: mysql` or `postgres`.
2. By pull request, add it to `environments/replaced.yml` with the next number (`lumen_prod: 2`), and merge.
3. Run `databases` for its target: it makes `lumen_prod_2`, empty, and moves the login's rights to it. The damaged one
   keeps its data and is reported as "replaced, kept".
4. Run `restore` with `into: lumen_prod_2` and the copy from before the damage; approve; check.
5. Deploy the product again so it reads the new name. Drop the damaged database only when the owner agrees, by hand.

## backup-recover-workers

`workers` is lost. Everything on it is made again; what is lost: up to a day of the AI database's data (since its last
copy), and the monitoring's history.

1. terra makes a new `workers` (its runbook). Then, from `main`, in this order: `server` for prod, `monitoring`,
   `databases` for prod, then staging, then `backups` for staging, then prod.
2. `restore`, target prod, `database: ai_prod`, `copy: latest`, `into: ai_prod`; then the same for `ai_staging` with
   target staging.
3. Deploy the apps again. Tell terra's owner if any outside check stayed silent for more than a night.

## backup-recover-mysql

The managed MySQL is lost. terra makes a new system and a new administrator secret (its runbook). What is lost: up to a
day of every MySQL database.

1. Run `databases` for prod, staging and shared: every database and login is made again, empty.
2. `restore` each MySQL database of the model from its latest copy: `lumen_prod` with target prod, `lumen_staging`
   with target staging, `keycloak` with target shared, `into` the same name each time.
3. Deploy the apps and Keycloak again, and check each signs in.

## deploy-failed

A `deploy` run failed (spec 006). Its message starts with the step and names the app or container:

| Message starts with | Meaning | Do |
|---|---|---|
| `listing:` or a connection error | as in `connection-failed` | that entry |
| `environments/` | the files on `main` are not valid, or prod names an image staging never ran | `promotion-refused`, or fix the files by pull request |
| a secret's name, `pons-registry-fetch` | a secret or the registry's login is missing | `registry-login`, or add the secret to `secrets/<env>/apps/<app>.sops.yaml` by pull request |
| `...is for amd64, not arm64` | fabrica built the wrong platform | nothing changed; fabrica makes an arm64 release |
| `...has no HEALTHCHECK` | the image has no health check and the configuration gives none | nothing changed; fabrica adds one, or set `health` in `environments/<env>/config.yml` |
| `<app>: its migration` | a database change failed | `deploy-migration-failed` |
| `up:` | a container did not become healthy in its `wait` | below |
| `routes:` | the proxy refused the new routes | the old routes are back and nothing was reloaded: fix `environments/<env>/config.yml` (a duplicate `host_port`?) |
| `<app>-api: ...health answered` | the API runs but does not answer `"status":"ok"` | below |

Nothing is rolled back by the deploy itself. For `up:` and an API that does not answer, the new containers are running:

1. Open the `logs` dashboard for that container; the `containers` dashboard shows its memory and restarts.
2. If the release is at fault, roll back: `rollback-staging` or `rollback-prod`. If the cause is outside it (a
   secret, the database, memory), fix that by pull request and run `deploy` again.
3. A run that failed before `up:` changed no container; running it again after the fix is safe.

## rollback-staging

Staging runs a bad release. Rolling back is reverting the version change; there is no other way (constitution II).

1. On GitHub, revert the commit that changed `environments/staging/versions.yml` (the release bot's pull request,
   "Revert"). One pull request, staging's file only. Merge it after `checks` passes.
2. The merge starts `deploy` for staging by itself. Its summary shows the earlier version and digest.
3. The earlier image must still be in the registry: the clean-up keeps the image before the last change of each
   entry (`image-not-protected`). Its migration does not run again if the database was already migrated to it;
   migrations only add, so the older version works with the newer database.

## rollback-prod

Prod runs a bad release.

1. Revert the commit that changed `environments/prod/versions.yml` (the promotion pull request), in a pull request
   of its own. The earlier digest ran in staging before, so `checks` and the promotion check pass. Merge it.
2. Start `deploy` from `main` with `environment: prod`. Read the preview: it names the earlier version. Approve `apply`.
3. If a later prod change was merged between the preview and the approval, `apply` refuses: start a new deploy.
4. Staging may keep the newer version while it is fixed; or roll it back too (`rollback-staging`).

## promotion-refused

`checks` or a prod deploy says `environments/prod/versions.yml: images.<image>: <digest> never ran in staging`: prod
names a digest that no commit of `main`'s staging file ever named. Prod runs only what staging ran (constitution).

1. Copy the digest from `environments/staging/versions.yml` exactly, image and digest together; a digest typed by
   hand or from another image is refused.
2. If the release has not reached staging yet, wait for the bot's pull request to merge and staging to deploy it,
   then promote.
3. A promotion pull request changes `environments/prod/` only. Never change both files in one pull request.

## registry-login

The deploy could not read `pons-registry-fetch`, or the servers could not fetch an image with it.

1. `scripts/read_secret.py` names the secret and the cloud's status: a status 404 means terra has not made it,
   401 or 403 that the run's identity lost its right. Both are terra changes (its `docs/pons/image-registry.md`).
2. `...names another registry than registry_host`: terra's output changed; copy `registry_host` and the names of
   `registry_repositories` into `inventory/group_vars/all.yml` by pull request (a uat run is needed for `inventory/`).
   `...no repository_prefix`: the secret lacks `repository_prefix` (`<namespace>/fabrica/`), a terra change. The
   prefix is never copied into the repository: the namespace stays out of every public file and log.
3. A fetch refused after the token was rotated: run `deploy` again for each environment, which logs the servers in
   with the new token (terra's `registry-token-rotate`).
4. uat and dev have no registry login: a deploy there is not possible by design.

## deploy-migration-failed

A deploy stopped at `<app>: its migration (...) failed with exit code N; no container was replaced`. The old version
still runs everywhere; nothing on the servers changed except the new image being fetched and the files written.

1. The migration's output is not in the run's log, which is public: the app may print its settings. Read it by
   running the same release's migration in fabrica's own test setup.
2. Fix the migration in fabrica, and let its release bot bump staging to the new release. Migrations must only add
   (a nullable column, a new table), never drop or rename, so that the running version keeps working.
3. To stop retrying the failed release meanwhile, revert its version commit (`rollback-staging`). The next deploy
   with a new digest runs the migration again; a digest whose migration passed is never run again.

## product-add

A new product's apps, after its databases exist (`database-product-add`). Configuration only (FR-003):

1. terra makes its addresses (`<app>-api.appliedintelligent.com`, `<app>-api-staging...`) and its registry
   repository; copy `registry_repositories` into `inventory/group_vars/all.yml` by pull request.
2. Add its secrets with `sops` to `secrets/staging/apps/<app>.sops.yaml`, and its entry to
   `environments/staging/config.yml` (an unused `host_port` in staging's range), in one pull request.
3. fabrica's bot names its first image in `environments/staging/versions.yml`; staging deploys it.
4. For prod: `secrets/prod/apps/<app>.sops.yaml` and `environments/prod/config.yml` in one pull request; then
   promote the image staging runs, and start `deploy` with `environment: prod`.

## product-remove

1. Remove the app's entry from `environments/staging/config.yml` and `versions.yml` in one pull request: the next
   staging deploy stops its containers, removes their files and its routes. Then the same for prod, deployed by hand.
2. Remove its `secrets/<env>/apps/<app>.sops.yaml` files by pull request.
3. Its databases stay until `database-product-remove`.

## image-not-protected

`drift` reports `protected-images`: an image the registry's clean-up must keep cannot be fetched from `app`
(`<environment> <image> current|previous <reference>: not fetchable`). A rollback to a missing `previous` image, or a
new server for a missing `current` one, would fail.

1. Every line failing at once: the servers' registry login is the cause, not the clean-up (`registry-login`).
2. One image: terra's clean-up removed it, or fabrica deleted it. Tell terra's owner with the line from the report:
   its clean-up must keep it (pons's `specs/006-release-pipeline/contracts/registry-cleanup.md`).
3. A missing `current` image: fabrica rebuilds the same release and its bot bumps the digest; the running containers
   keep working meanwhile. A missing `previous` one: no rollback to it is possible until a new release replaces it.

## site-add

Put a program (a website or API that runs) online from a public Docker image (spec 009). For a website that is only files,
use `site-static`: it costs no memory. From source, or when the image has no Arm build: `site-no-arm-build`.

1. Actions, `site-prepare`, from `main`: a name, the address (`<name>.<one of our domains>`) and the image link. The port
   comes from the image if it names one; memory is 256 MB unless you say otherwise. For software we did not write,
   prefer another domain than `appliedintelligent.com`, which carries our sign-in and product addresses.
2. Read the run's summary: what was pinned, and any warning. Open the pull request from its link.
3. **Merging it deploys it**, with no further approval. The `sites` run says whether the address answers.
4. If it was refused, see `site-refused`. If the new site did not start, see `site-unhealthy` step 4.

A site gets no secret, no database and no disk: what it writes is in memory, inside its limit, and gone when it restarts.
It reaches the internet, and nothing of ours. It is not backed up and has no outside monitor. A setting (`more`) is
public. An image that writes to a folder of its own needs it in `writable`; volumes the image declares are added for you.

## site-no-arm-build

Our servers have Arm processors. A program built for another kind cannot be converted, but it can be built again from its
source, if the repository has a `Dockerfile` in its first folder.

1. First look for another tag or image with `linux/arm64`: it costs nothing to run and is updated by its makers.
2. `site-prepare` as in `site-add`, with `source` in place of the image: `https://github.com/someone/shop@v2.1`, a tag or a
   full commit; a branch is refused. With the image given too, the summary says that the image was not used.
3. fabrica's workflow `hosted-sites` builds that commit on an Arm machine without any credential, scans the result and
   stores it in our registry. This takes minutes, at most an hour. Then merge the pull request as usual.

A new version is the same with a new tag. Changing only a setting builds nothing again.

## site-build-failed

fabrica could not build a program or a static site. The last line of `site-prepare`'s summary has the reason, the run it
links has the build's own output. Nothing was changed and nothing of the build is kept.

| Reason | Do |
|---|---|
| no Dockerfile in its first folder | It cannot be built here. Look for an image, or another repository |
| the Dockerfile failed | Read the output. `no match for platform` or `exec format error`: a part of it has no Arm build, so neither has the program. Otherwise try another tag |
| at most 1 GB | Too large to host |
| critical vulnerability | As in `site-refused`. Building again gives another image, so accept it in the same `site-prepare` run |
| the registry refused the login | The secrets `REGISTRY*` of fabrica's environment `hosted-sites`: terra's runbook, `registry-token-rotate` |

A deploy that says "could not be read from our registry": the servers' login is refused (`registry-login`), or the image is
gone, because the pull request waited more than 30 days. Then run `site-prepare` again.

## site-static

Put a website that is only files online. Cloudflare Pages keeps the files; our servers only send visitors there.

1. Actions, `site-prepare`, from `main`: a name, the address, `files`, and one of:
   - `image`: a public Docker image that holds the website. `files` is its folder, usually `/usr/share/nginx/html`. The
     image is never run, and any processor will do.
   - `source`: a public repository and a tag, `https://github.com/someone/docs@v1.2`; a branch is refused. `files` is
     the folder with the finished website, such as `dist`, or `.`. `build` is the command that makes it, if any.
2. fabrica's workflow `hosted-sites` takes or builds the files and uploads them. The summary links the upload: look at it.
   **It is public from then on**, at an address nobody is told, also if you never merge.
3. Open the pull request from the summary, and merge it: that deploys it.

A new version is the same with a new image or tag. Reverting the pull request brings the old upload back at once.

**From program to static and back**: run `site-prepare` for the same name with `files` and an image or source, or with an
image and a port. The old kind serves until the new one answers. Going from static to program deletes the uploads after
the merge, so going back needs `site-prepare` again, not a revert.

Refusals: "no index.html" means that `files` is the wrong folder. Pages takes at most 20,000 files of 25 MiB each. A
failed build shows its log in the linked fabrica run.

## fabrica-token-renew

`site-prepare` says that the token has expired or lost its right, or a year is almost over. The token `FABRICA_TOKEN` in
the GitHub environment `sites` lets pons start fabrica's workflows, and nothing else.

1. GitHub, Settings, Developer settings, Fine-grained tokens, Generate new token. Resource owner `Okoyenta`; expiry one
   year; **only** the repository `fabrica`; repository permissions: **Actions: read and write**, nothing else (Metadata:
   read comes by itself).
2. pons, Settings, Environments, `sites`: replace the secret `FABRICA_TOKEN`.
3. Prove it: `site-prepare` for a static site with a new version. Then delete the old token.

Running sites do not need it. If it leaked, delete it at once: with it someone could start fabrica's workflows.

## site-update

Run `site-prepare` with the site's name and only what changes, then merge the pull request it links to. The new version
starts beside the old one and takes over once it answers; if it never does, the old one keeps serving and the run fails.
A new `health` page alone replaces nothing, but it must answer too, or the run fails and the old page stays watched.

To go back: revert the pull request. To repeat a deploy: run `sites` by hand; it changes nothing when all is as the file
says. A changed `slot` is refused: it stays for as long as the site exists.

## site-remove

Delete the site's lines from `environments/prod/sites.yml` in a pull request (`sites: {}` if it was the last) and merge
it. Its route, container, network, image and files go; the address then shows the not-found page. Nothing is kept.

A static site's uploads are deleted by the same run's last job, `delete-uploads`. If that failed or was skipped, start
fabrica's workflow `hosted-sites` by hand with the action `delete` and the site's name; repeating it does no harm. A static site
that was removed is prepared again (`site-static`): a revert alone finds no files, and the deploy says so.

## site-drill

The drills of `playbooks/sites-drill.yml`, to prove again that one hosted site cannot harm the rest and that you are told
when it breaks. They need a site named `stand-in`, which exists for nothing else, beside at least one real site.

1. `site-prepare`: name `stand-in`, host `stand-in.appliedintelligent.com`, image `mccutchen/go-httpbin` with a version
   tag, health `/status/200`, memory `64m`, more `{settings: {MAX_BODY_SIZE: "400000000"}}`. Merge its pull request.
2. The `sites` workflow by hand with `drill`, one at a time:
   - `memory`: it passes its memory limit; only it restarts, within a minute.
   - `connections`: from inside it, the internet answers and nothing of ours does.
   - `pause`: it stops answering until `SiteUnhealthy` fires, about 7 minutes; two mails, the second when it is over. The
     server lets it answer again after 20 minutes if the run dies.
   - `watch`, then a change of the sites file, then `watched`: no request failed meanwhile. It stops by itself after an
     hour. A single `000` at the change is the proxy taking the new route, which is accepted (spec 009, SC-013).
3. `site-remove` for `stand-in`.

## site-unhealthy

`SiteUnhealthy`: a hosted site has not answered its `health` page for 5 minutes. Only that site is affected. Many hosted
sites are not our software, so the usual cure is a restart or an older version.

1. Open the `logs` dashboard for the project `site-<name>`.
2. Restarting again and again (`ServiceRestarting`): it probably passes its memory limit. Raise `memory` (`site-update`).
3. It ran before the last change: revert that pull request (`site-update`).
4. A run that failed with `<path> answered nothing`: the `port` is wrong or it needs longer (`wait`, at most 300).
   `Read-only file system` in its log: add that folder to `writable`. `Operation not permitted`: it needs a right hosted
   sites do not get, and cannot run here.
5. The path itself is wrong: a site that answers people but not its `health` page needs another `health`.
6. `app` itself is down: every hosted site is too. See `server-not-reporting`.

## site-refused

`site-prepare` or `checks` refused an entry. The last line of the summary says why, and nothing was pushed.

| Reason | Do |
|---|---|
| no build for our Arm server | See `site-no-arm-build` |
| more than 1 GB | Look for a smaller variant (`-slim`, `-alpine`) |
| critical vulnerability | Take a newer image. If there is none and the risk is small, accept it: `more: {accept: [{id: CVE-..., reason: ...}]}`. Both are public, and it counts for that exact image only |
| may not be fetched without a login | The image is private or misspelt. Only public images can be hosted |
| address already used, not on a domain, more than one level | Take another name. A new domain is terra's work |
| looks like a secret | See `site-secret-pasted` |
| the scan did not finish, the registry did not answer | Run it again later |

## site-memory-full

All hosted sites share 1024 MB of `app`'s 6 GB. The message says how much is left. Lower a site's `memory` (Grafana shows
what it uses) or remove one.

A deploy that fails with `MB of memory are available` started nothing: during an update the old and the new version run
together, and `app` did not have room. See `memory-high`, then run `sites` again.

## site-name-taken

`drift` or `sites` reports an address that `answers ... from somewhere else`. The site itself may be fine.

1. terra gave the name to something of its own: its records win over ours. Give the site another `host` (`site-update`),
   and add the name to `reserved_hostnames` in `inventory/group_vars/all.yml`.
2. Every site is reported: the tunnel or Caddy is down. See `site-not-answering`.
3. `gives no answer`: Cloudflare or the domain itself. Compare with terra's `docs/pons/hosted-sites.md`.

## site-secret-pasted

A password or key was put into a site's `settings`. This repository is public, so once pushed it is known to others.

1. **Replace it where it was issued, first.** Removing it from the file does not help: the history keeps it.
2. Then remove the setting. Hosted sites cannot have secrets yet: a program that needs one is a product (`product-add`).
3. If it is only a name that looks like one (`KEYBOARD`), choose another name if the program allows it; the check cannot be
   switched off for one entry.
