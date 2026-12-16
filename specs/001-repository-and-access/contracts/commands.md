# Contract: commands and workflows

Later briefs build on these. Changing one means changing its callers in the same pull request.

## Workflows

| Workflow | Starts | Input | Environment | Queue |
|---|---|---|---|---|
| `checks.yml` | every push and pull request | none | none; no credential | newest run per branch |
| `connect.yml` | by hand | `target` | the target | the target's |
| `credentials-proof.yml` | by hand | `proof`: `keys` or `refusals` | `keys`: staging, prod, shared, dev; `refusals`: uat | none; no server is logged in to |

- The job in `checks.yml` is named `checks`. `main` requires that name.
- Every workflow: read-only token, actions pinned by commit, a time limit.

## Scripts

| Command | Needs | Exit 0 means |
|---|---|---|
| `scripts/checks.sh` | the pinned tools; no credential | every check passed |
| `scripts/install-tools.sh checks\|run` | 64-bit Intel Linux with Python 3.13 | the pinned tools are installed, every download verified |
| `scripts/targets.py <target>` | nothing | the target is known; prints its set of servers: `prod`, `uat` or `dev` |
| `scripts/run-playbook.sh <target> <playbook>` | the target's stored secrets in the environment | the playbook succeeded on every expected server |
| `scripts/read_access_token.py <target> <file>` | cloud config | the token is masked and written to the file, mode 600 |
| `scripts/check_secrets.py [folder]` | `.sops.yaml` | every secrets file is properly encrypted |
| `scripts/keys-proof.sh <environment\|recovery>` | `SOPS_AGE_KEY` or `SOPS_AGE_KEY_FILE` | exactly the right values opened |
| `scripts/refusals.py` | the uat environment's secrets | every attempt was refused and every control worked |

Rules for all of them:

1. Exit 1 for a failed check, 2 for wrong usage or a missing input.
2. Never print a secret. Never take one as an argument.
3. Files holding a credential live in the runner's temporary folder, mode 600, and are removed on exit.
4. An error is never reported as a refusal.

## Failure messages

| Step | Message must contain |
|---|---|
| Listing | `listing:` the target, the missing roles, and "not built, stopped, or a right was lost"; for dev also "start it with terra's dev workflow" |
| Gateway | `gateway:` the server, and "token refused" (302, 401 or 403), "tunnel down" (530) or "no answer" |
| Login | `login:` the server |

## Playbooks

- `playbooks/expected-servers.yml`: imported first by every playbook that reaches a server.
- `playbooks/connect.yml`: logs in, reads name, system and processor type, and reports. Always 0 changed.

## Contract with terra

Unchanged: terra's `docs/pons/credentials.md`. pons relies on the tags `env`, `role` and `managed_by`, the
hostnames `ssh-<role>.appliedintelligent.com`, the secret name `pons-access-ci` with `client_id` and
`client_secret`, and the outputs `compartment_ids` and `vault_ids`.
