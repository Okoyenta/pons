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

## run-stays-pending

A run on the production servers stays "pending" and nothing happens. `staging`, `prod` and `shared` share one
queue, and a `prod` or `shared` run holds its place **while it waits for the owner's approval**. Everything
started after it waits too, automatic staging deploys included.

Open the Actions page, find the run marked "waiting", and approve it or cancel it. Do not leave one waiting.
Brief 7 must remove this before staging deploys by itself (spec 001, research.md R5).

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

The dev server is not set up by these runs (brief 11). Replace its key as terra's `credentials.md` says, with dev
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
