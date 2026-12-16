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

## login-key-replace

The key CI logs in with. There are two, one per credential set, and terra's `docs/pons/credentials.md` says
which is where. **If a key was exposed, start now and do not wait for a quiet moment.**

1. Follow terra's runbook `login-key-rotate`. It makes the new key and stores it in GitHub.
2. On a running server, add the new public key first, prove a login with it through the `connect` workflow,
   then remove the old key and prove that it is refused. Never remove the owner's key.
3. For the uat and dev set, start dev first, or it keeps the old key.
4. Run `credentials-proof` with `refusals`.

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
