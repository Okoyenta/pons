# Research: Repository and Access

Date: 2026-12-16. Facts were read from the source code or official documentation of the versions named.
"Verify" marks what only a real run can settle.

## R1. Server list: Oracle's inventory plugin, with its limits covered

- **Decision**: use `oracle.oci.oci` 5.5.0 (the constitution's choice), with one inventory file per
  target: `inventory/prod.oci.yml`, `uat.oci.yml` and `dev.oci.yml`.
- **Facts from its source** (the inventory plugin is identical in 5.5.0 and 5.6.0; Galaxy's newest is 5.5.0):
  - It only reads files ending in `.oci.yml`. The build guide's `inventory/oci.yml` would be ignored.
  - It asks only for `RUNNING` servers. A stopped dev server is simply absent.
  - On a 403 or 404 it returns an **empty list without an error**. Only a 401 is raised. A lost right
    therefore looks like "no servers", which is why R2 exists.
  - `include_host_filters` and `exclude_host_filters` match every host on ansible-core 2.19 and later
    (its issue 320). Use `filters` with `freeform_tags`, which does not go through templates.
  - It imports `ansible.module_utils.six`, which ansible-core removes in 2.24.
- **Risk**: users report that Oracle has the collection in maintenance mode (issue 312). It works on
  ansible-core 2.22.1. **V1, settled 2026-12-16**: it runs, with warnings.
- **Trigger to replace it**: before moving to ansible-core **2.23**. Besides the import above, the plugin sets a
  variable named after each server, such as `prod-app`, and 2.23 stops accepting names with a hyphen (seen in
  the first run's warnings). The replacement is a small inventory
  script using Oracle's Python SDK, and needs a constitution amendment.
- **Alternative rejected for now**: writing that script today. It would report errors and stopped
  servers properly, but it replaces a constitution rule before there is a need.
- **Why one file per target**: a uat run then never lists dev, which is narrower than the contract asks
  and shrinks the accepted risk that branch code reaches dev.

## R2. Expected servers

- **Decision**: `inventory/group_vars/all.yml` names the roles each target must have: `app` and `workers`
  for prod, `uat` for uat, `dev` for dev. `playbooks/expected-servers.yml` compares them with the list and
  fails before any connection. Every later playbook imports it first.
- **Rationale**: extra servers pass without an edit; a short or empty list always fails. The message
  names the three causes: not built, stopped, or a right was lost.

## R3. Reaching a server through the gateway

- **Decision**: SSH with `ProxyCommand cloudflared access ssh --hostname %h`. The token goes in
  `TUNNEL_SERVICE_TOKEN_ID` and `TUNNEL_SERVICE_TOKEN_SECRET`, confirmed in cloudflared 2026.12.0's
  source. Nothing secret is on a command line.
- SSH ignores any personal config and agent, and uses only the environment's key. terra's proofs showed
  that without this another login can hide a key that does not work.
- **Server identity**: host keys are not pinned; trust rests on the Cloudflare tunnel, which only the
  server holding terra's tunnel token can join. The owner went from the spec to the plan without
  changing this assumption. Pinning would need an edit for every new or rebuilt server.
- **Before SSH**, one HTTPS request per server with the token headers tells the steps apart. terra's
  proof 0011 saw 403 for a refused token and 530 for a tunnel that is down. **V2, settled
  2026-12-16 as far as needed**: healthy servers answered none of 302, 401, 403 and 530. The run does not print
  the number, and nothing depends on it.

## R4. Reading the access token without leaking it

- **Decision**: `scripts/read_access_token.py` reads `pons-access-ci` by name from the target's vault,
  with the SDK the inventory plugin already needs. It registers both values with GitHub's log masking
  before anything else runs, and writes them to a file only the runner user can read.
- `scripts/run-playbook.sh` wraps it all: cloud config, token, SSH key, playbook, and removal of the files
  on exit, whatever happened. Later workflows reuse it.
- **Rationale**: GitHub masks only the secrets it stores. A value read during the run is printed in the
  clear unless masked first, and these logs are public.

## R5. Runs never overlap

- **Decision**: every job that reaches a server sets, at job level, the group `servers-prod` (for
  `staging`, `prod` and `shared`), `servers-uat` or `servers-dev`, with `queue: max` and no cancelling.
- **Facts** (GitHub's documentation): by default a new waiting run **cancels** the one already waiting.
  `queue: max` lets up to 100 wait, in order.
- actionlint 1.7.12 does not know `queue` yet (its issues 654 and 657), so that one message is ignored
  in its configuration until a release adds it.
- **V3, settled 2026-12-16**: a job waiting for approval holds its place in the group. The documentation does
  not say so; proof 8 showed it. The spec's edge case says it must not hold up staging, so this is **open: the
  owner's choice**.

| Option | Staging waits for | Cost |
|---|---|---|
| A. Keep it. Approve or cancel promptly; brief 7 settles it before staging deploys by itself | a forgotten approval, for as long as 30 days | the spec's edge case is changed to say so |
| B. A separate approval job outside the queue, then the real job | a second approval, because GitHub asks again for every job that uses the environment (expected, not tested) | two approvals per run |
| C. No GitHub queue; the job takes our own lock after the approval | nothing | our own lock code guards production, and a fault in it lets two runs overlap |

  Giving the environment's secrets to a job without approval would also work, and is refused: FR-013 and the
  constitution forbid it. **Recommended: A.** Today every run is started by hand, so nothing is held up unseen.

## R6. Checking that secrets files are encrypted

- **Decision**: `scripts/check_secrets.py`, without any key. For each file under `secrets/`:
  - its name must be one of the four environments' files;
  - every value outside the `sops` block must be encrypted, and no plain comment is allowed;
  - its recipients must be exactly the environment's key and the recovery key from `.sops.yaml`, with no
    other kind of key;
  - options that leave values readable must be off.
- It also checks `.sops.yaml`: four rules, five different public keys, the recovery key in every rule.
- **Rationale**: SOPS can leave chosen values readable, and it encrypts happily for the wrong key. A
  "does it have a sops block" check would pass both.
- **Alternative rejected**: decrypting in the checks. They must work without credentials (FR-003).

## R7. Keys

- **Decision**: one age key pair each for `staging`, `prod`, `shared` and `dev`, plus recovery. The private
  half goes in the matching GitHub environment as `SOPS_AGE_KEY`, the name SOPS reads by itself. The
  public halves go in `.sops.yaml`.
- **Post-quantum keys only** (found while building, 2026-12-16): age 1.4.0 makes them by default, with
  public halves of about 2,000 characters. Its release notes warn that files made for the older kind may
  one day be opened. Ours stay in a public history for good, so `check_secrets.py` refuses the older
  kind. SOPS 3.13.3 encrypts and decrypts with the new kind; tried with a throwaway key.
- **Proof**: `scripts/keys-proof.sh` encrypts a harmless value for each environment in a temporary
  folder, then tries to open all four. CI runs it once per environment; the owner runs it with the
  recovery key. Nothing is written to the repository. A failure counts as "refused" only when SOPS says
  no key matched. **V4, settled 2026-12-16**: SOPS 3.13.3 says "identity did not match any of the
  recipients" when it tried one key and "no identity matched any of the recipients" when it tried several,
  wrapped over lines. Both count as a refusal, nothing else does.

## R8. Proving the refusals

- **Decision**: `scripts/refusals.py`, run from the `uat` environment, which accepts branches.

| Attempt with the uat and dev set | Refused means | Control |
|---|---|---|
| Read `pons-access-ci` in the prod vault | 403 or 404 from the cloud | reads the same name in the uat and dev vaults |
| List servers in the prod compartment, through the SDK | 403 or 404 | lists the uat and dev compartments |
| Open `ssh-app` and `ssh-workers` at the gateway | exactly 403 | `ssh-uat` with the uat token and `ssh-dev` with dev's do not give 403 |

- The cloud gives the same answer for "refused" and "does not exist" (terra spec 011 FR-010). The prod
  identifiers are the same ones the production connection test uses successfully, which shows they exist.
- The controls work with uat absent and dev stopped. A timeout, a 401 or a 5xx is an error, never a refusal.

## R9. Checks

- **Decision**: one job named `checks` on every push and pull request, calling `scripts/checks.sh`:
  pre-commit (whitespace, merge markers, private keys, yamllint, shellcheck, actionlint), ansible-lint, a
  syntax check of every playbook, ruff (lint and format of our Python), `check_secrets.py`, and the script tests.
- **On the owner's Windows laptop**: Ansible does not run on Windows, so the same script runs in a
  Python 3.13 container through Docker Desktop.
- `checks` becomes required on `main` after its first green run there, as terra does.

## R10. Versions and supply chain

| Tool | Version |
|---|---|
| Python | 3.13 (ansible-core 2.22 needs it) |
| ansible-core | 2.22.1 |
| ansible-lint / yamllint / pre-commit / ruff | 26.11.1 / 1.38.0 / 4.7.0 / 0.17.7 |
| Oracle SDK (`oci`) | 2.195.0 |
| SOPS / age / cloudflared | 3.13.3 / 1.4.0 / 2026.12.0 |
| actions/checkout / setup-python | 7.0.1 / 7.1.0, by commit |

- Python packages are installed with hashes, downloaded tools are checked against a pinned SHA-256, and
  actions are pinned by commit. These jobs hold production credentials, so a swapped package is the
  likeliest way to lose them.
- Only `oracle.oci` goes in `requirements.yml` now. The other four collections in the constitution are
  added by the briefs that use them (principle XI).

## Verify list

| # | Question | When |
|---|---|---|
| V1 | Does the inventory plugin work on ansible-core 2.22.1? | settled: yes, not on 2.23 |
| V2 | What does a healthy SSH route answer over HTTPS? | settled: not 302, 401, 403 or 530, see R3 |
| V3 | Does a job waiting for approval hold the queue? | settled 2026-12-16: yes. With a `prod` run unapproved, two `staging` runs and a `shared` run stayed pending (run 49847630452). Consequence: `docs/runbook.md`, `run-stays-pending`; briefs 5 (scheduled jobs) and 7 (automatic staging deploys) must allow for it; see R5 |
| V4 | What does SOPS print when no key matches? | settled, see R7 |

If V1 fails, stop and choose between an older ansible-core and the inventory script of R1.

## Sources

- [GitHub: concurrency](https://docs.github.com/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) and [deployments and environments](https://docs.github.com/actions/reference/workflows-and-actions/deployments-and-environments)
- [Inventory plugin source](https://github.com/oracle/oci-ansible-collection/blob/v5.5.0/plugins/inventory/oci.py), issues [312](https://github.com/oracle/oci-ansible-collection/issues/312) and [320](https://github.com/oracle/oci-ansible-collection/issues/320)
- [cloudflared 2026.12.0 source](https://github.com/cloudflare/cloudflared/blob/2026.12.0/cmd/cloudflared/access/cmd.go)
- actionlint issues [654](https://github.com/rhysd/actionlint/issues/654) and [657](https://github.com/rhysd/actionlint/issues/657)
- terra: `docs/pons/credentials.md`, `docs/proofs/0011-split-pons-credentials.md`, `scripts/scope-proof.sh`
