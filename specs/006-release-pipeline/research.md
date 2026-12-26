# Research: Release Pipeline

Spec: [spec.md](spec.md). Each section: the decision, why, and what else was weighed. Points that only a real run can
settle are in the verify list at the end; none of them changes the design unless it fails.

**Waiting on terra**: its registry proofs (terra `docs/proofs/0015-app-image-registry.md`) are all unrecorded on
2026-12-24. Proof 7 (a prod server fetches by fingerprint with `pons-registry-fetch`) and proof 12 (the clean-up keeps
in-use versions) carry this plan. The tasks may be written now; nothing that logs a server in to the registry is merged
before they are recorded.

## R1. A prod run waiting for approval never holds up staging (FR-018, FR-019)

- **Facts** (spec 001, research.md R5 and V3, proved 2026-12-16): a job waiting for an environment's approval holds its
  place in its concurrency group. Every job that changes production's servers is in `servers-prod`, so one unapproved
  `prod` or `shared` job stops every run behind it, staging deploys included. GitHub asks again for every job that uses
  a protected environment, and only an environment can hand a job its secrets.
- **Decision**: spec 001's option C, with the lock on the server.
  - Jobs that wait for an approval (environment `prod` or `shared`) leave the GitHub queue. All other jobs keep
    `servers-prod` / `servers-uat` / `servers-dev` with `queue: max`, as now.
  - Every run that changes or reads a server takes a **run lock** first, in `scripts/run-playbook.sh`, which every
    workflow already uses (tests enforce it). The lock is a directory made atomically on the first server of the target's
    set (`app` for production's, `uat`, `dev`), at `/var/lib/pons/run-lock`, holding the run's address, its start time
    and how long it may hold the lock. The script removes it on exit, failure included. It is not under `/run`: uat's
    test reboots its server in the middle of a run, and a reboot empties `/run` (found while building, 2026-12-24).
  - A run that finds the lock waits, checking every 20 seconds, up to 50 minutes and never past half of its job's time
    left, then fails, naming the holder. It never cancels anything. The cap came from the uat run of PR 1 (#52): a
    15-minute `connect` job waited out its whole timeout and was cancelled with no message, because the output was
    buffered. The shared setup action now records each job's end from its timeout, and every message is flushed.
  - A lock held longer than its holder said is taken over, with a warning in the summary: its holder is dead. A holder
    says its job's timeout and 5 minutes: 65 minutes by default, 245 for `backups` start and `restore` apply, whose jobs
    may run 240 minutes (`PONS_RUN_LOCK_HOLD`, set for the job; a test checks every job against its timeout).
  - Applies to every approval job, not only deploys: `server`, `databases`, `monitoring`, `backups` and `restore` applies
    in `prod` or `shared` would block staging in the same way.
- **Why**: the GitHub queue alone cannot both wait for approval and not hold its place. The lock is taken only once a job
  runs, that is after approval. It sits where all server access already passes, so no workflow can forget it.
- **Alternatives**:
  - Two approvals (an approval-only job, then the real job): the second approval again holds the queue.
  - A separate queue per environment: staging and prod deploys would overlap on the same servers (Constitution III).
  - Removing the reviewer from `prod` and approving in an environment without secrets: the prod age key would then be
    open to any workflow on `main`; the required reviewer on `prod` is a closed constitution exception.
  - A lock in GitHub (creating a git ref): the job holding server credentials would need write rights, which
    `tests/test_workflow_queues.py` forbids.
- **Cost**: our own code now guards against overlap. It is short, tested with two concurrent processes against a local
  folder, and proved on the servers (V1).

## R2. Staging bumps merge by themselves, and nothing else does (FR-005, FR-006)

- **Facts**: GitHub's auto-merge cannot be limited to a file or an author, and whoever turns it on needs the right to
  merge. A GitHub App with write rights to `contents` could also merge any other pull request whose checks pass, a
  promotion included, because `main` needs no approving review (the owner cannot approve their own). In a repository
  owned by a person, GitHub cannot restrict who merges. A merge made with the workflow token starts no `push` workflow.
- **Decision**:
  - fabrica's release bot (a GitHub App, fabrica's) has **no write right in pons**. It pushes its branch to its own fork
    and opens the pull request from there; on pons it holds `pull_requests: write` only, which cannot merge.
  - A new workflow `release-merge.yml` follows `checks` through `workflow_run`, like `uat-required.yml`. It merges a pull
    request only when all of these hold: the author is the bot named in `environments/release.yml`; the only file changed
    is `environments/staging/versions.yml`; `checks` passed on the pull request's current head commit; the pull request
    is open and not a draft. It merges with the workflow token (`contents: write`, `pull-requests: write`, no server
    credential), then starts `deploy` for staging (`actions: write`). It never checks out the pull request's code.
  - `checks` also refuses a bot pull request that changes anything but entries of the staging version file, so a bot
    pull request outside the rule cannot even be merged by hand without the owner noticing a red check.
  - Repository setting: workflows from forks need approval only for first-time contributors, so the bot's later pull
    requests run `checks` at once. Fork runs get no secrets and a read-only token, as now.
- **Why**: least privilege. The bot can propose; only pons's own workflow, with its rule in this repository, merges.
- **Alternatives**: GitHub's auto-merge turned on by the bot (needs write rights, see facts); the bot dispatches a pons
  workflow (also needs write rights); pons polls fabrica for releases (couples the repositories).
- **Correction to the brief and the guide**: they name GitHub's own auto-merge. The effect is the same; the mechanism is
  pons's workflow.

## R3. The promotion check (FR-002, FR-004, FR-009)

- **Decision**: `scripts/versions.py`, standard library and PyYAML, no credential:
  - schema of both version files and both configuration files (data-model.md);
  - each fingerprint `sha256:` and 64 hex digits; each image in `registry_repositories` (terra's output, copied to
    `inventory/group_vars/all.yml`); each app in its environment's configuration, and the reverse;
  - every prod fingerprint appeared in `environments/staging/versions.yml` on `main`, found in `git log -p` of that file
    (`--first-parent main`);
  - on a pull request: refuse a change under both `environments/staging/` and `environments/prod/` (or both environments'
    `secrets/` folders); refuse a bot pull request outside the rule of R2.
- Run by `scripts/checks.sh` (the checkout fetches `main`'s full history) and again at the start of every prod deploy,
  before any server is reached.
- **Alternative**: keeping a list of "fingerprints that ran in staging": a second source of truth, editable by hand.

## R4. The deploy (FR-011 to FR-017)

- **Decision**: one role `apps`, one playbook `playbooks/deploy.yml` with `target=staging|prod`, driven only by
  `environments/<env>/config.yml` and `versions.yml`. Per run, in order:
  1. `expected-servers.yml`, then on the runner: `versions.py` (prod: the promotion check).
  2. Log both servers in to the registry: `pons-registry-fetch` read on the runner with `scripts/read_secret.py`,
     `community.docker.docker_login` (the token goes through the Docker API, never a command line; stored in root's
     Docker credential file only). `no_log`.
  3. Render, per server, `/srv/pons/<project>/compose.yml` (no secret) and one env file per container (0600 root, `no_log`,
     `diff: false`), from configuration, the environment's secrets files and the database model.
  4. Pull every image by fingerprint; refuse one whose architecture is not `arm64` and an app container without a health
     check (image's own or configuration's).
  5. For each app whose fingerprint changed and that has a `migrate` command: run it once, as a one-off container on the
     server of its first container, with the new image and the new env file. A failure stops the play on every server
     before step 6 (`any_errors_fatal`).
  6. `community.docker.docker_compose_v2` with `pull: never`, `wait: true`, `wait_timeout` from configuration (default 300
     seconds). Compose recreates only what changed.
  7. Smoke check on `app`: for each API, `GET http://127.0.0.1/health` with its `Host`; success means status 200 and
     `"status":"ok"`.
  8. Write `/var/lib/pons/metrics/apps-<env>.prom`: the expected containers (R8).
- **Idempotent**: unchanged templates, an unchanged fingerprint and running containers mean no task changes; the migration
  step runs only for a changed fingerprint.
- **Unhealthy**: Compose fails the wait; the run fails, naming the container; nothing is rolled back (Constitution II).
- **Removal**: an app missing from a configuration is stopped and its files removed by the next deploy
  (`remove_orphans`, and a loop over `/srv/pons/<project>/` folders), which is how the test app leaves.
- **Alternatives**: a deploy script on the server (a second way to change servers); one role per product (FR-003 forbids).

## R5. What a deploy shows first (FR-011, Constitution III)

- **Decision**: `deploy.yml`:
  - **staging**: one job in environment `staging`, in the queue: check out `main`'s head (so queued runs all end on the
    newest file), preview with `--check --diff`, then apply. Started by a push to `main` under `environments/staging/` or
    `secrets/staging/`, by `release-merge`, or by hand.
  - **prod**: started by hand from `main`. Job `preview` in `staging` (queue; holds no prod key) shows the version changes
    and the rendered files that hold no secret. Job `apply` in `prod` waits for the owner's approval, out of the queue
    (R1), repeats the promotion check, refuses if `environments/prod/` or `secrets/prod/` changed on `main` since the
    previewed commit, and deploys that commit.
  - The summary lists, per app: old and new version and fingerprint, files changed, containers recreated, and each step's
    result. Env files are shown as "changed" or "unchanged", never their content.
- **Correction to the spec** (US3 scenario 4): an approval given after prod's files changed on `main` refuses and asks for
  a new run, instead of deploying something the owner did not preview.

## R6. The proxy (FR-022)

- **Decision**: the Caddy role adds `import /etc/caddy/sites/*.caddy` once (server-level, uat run). The deploy writes
  `/etc/caddy/sites/<env>.caddy` with its routes: `<p>-api.appliedintelligent.com` (prod) or
  `<p>-api-staging.appliedintelligent.com` (staging) to the API's port on `127.0.0.1`. It runs `caddy validate` on the
  whole configuration before a graceful `caddy reload`; an invalid file is put back and the run fails.
- Ports on `127.0.0.1` come from configuration; `versions.py` refuses a port used twice across both environments.
- Prod's `/health` passes through unchanged (contract P2). `/metrics` is answered 404 by the proxy.
- **Alternative**: routes in the Caddy role, from `server.yml`: every new product would need a server run and uat.

## R7. Isolation (FR-020, FR-021, SC-009)

- **Decision**: Compose projects `ai-staging` and `ai-prod` on each server, each with its own network. Ports published on
  `127.0.0.1` only, which containers on another network cannot reach. Settings from `environments/<env>/config.yml`,
  secrets from `secrets/<env>/…` with that environment's key, in that environment's GitHub environment.
- The managed MySQL serves both environments (constitution, Databases); staging is kept out of prod's database by login
  rights, not by network. The proof (SC-009) shows, from the staging test container: the prod test container's address
  and port refused; a login to `ponstest_prod` with staging's credentials refused.
- **Correction to the spec**: SC-009's "cannot reach the prod database" means "cannot log in to it". The constitution
  separates databases by database and user, not by network.

## R8. Monitoring (FR-026, FR-027)

- **Expected containers**: the deploy writes `pons_expected_container{project="ai-<env>",service="<container>"}` to the
  textfile folder; spec 003's `ServiceDown` and `ServiceRestarting` already alert on them, by project and service.
- **Unhealthy**: cAdvisor has no health state. The monitoring role adds a one-minute timer, `pons-container-health`, that
  writes `pons_container_unhealthy{project,service}` for containers Docker reports unhealthy. New rule `AppUnhealthy`
  (critical, 5 minutes, runbook `app-unhealthy`), tested with `promtool`.
- **Logs and container metrics**: already collected by Alloy from every Compose container, labels `project` and
  `service` only.
- **App metrics**: Compose labels each container that exposes `/metrics` with `pons.metrics.port`; Alloy (host network)
  scrapes containers with that label, keeping `project` and `service` only.
- **Comparison**: `compare.sh` adds `deploy.yml` for both environments in check mode with no secret read (env files
  compared by mode and owner only), plus a check that every image named now or before by a version file is still in the
  registry (R9).

## R9. Images protected from the clean-up (FR-024, FR-025)

- **Decision** (owner, 2026-12-24): terra's daily clean-up keeps, for each environment's version file on pons's `main`,
  every fingerprint it names now and, per entry, the fingerprint it named before its last change. terra reads them from
  pons's public repository's history; the rule and the file's form are a contract (`contracts/registry-cleanup.md`),
  changed only by linked pull requests.
- pons's side: the version files keep that form; `versions.py` has a mode that prints the protected set, which terra's
  test may run against its copy; `drift` checks each protected fingerprint is still fetchable, from `app`, with
  `docker manifest inspect` and the stored login.
- **Alternatives**: rejected by the owner on 2026-12-24 (spec, Assumptions).

## R10. The test app (FR-028 to FR-030)

- **Images**: fabrica's `pons-test`, one image with an API (default command) and a worker (`worker`), a `migrate` command
  creating or altering one table, `/health` and `/metrics`, a Docker `HEALTHCHECK`. Releases: `1` (good), `2` (good,
  adds a column: backward compatible), `3` (migration fails), `4` (never healthy), `5` (good, never deployed to staging:
  the refused promotion). See `contracts/runtime.md`.
- **Database**: product `ponstest` (database names allow letters and digits only, spec 004), so `ponstest_prod` and
  `ponstest_staging` with their logins, through the `passwords` workflow and `databases`, as any product. Its nightly
  backups run while it exists.
- **Removal**: a fresh backup of both databases first (`backups` workflow, `start`), then a new reviewed playbook
  `database-remove.yml`: it drops a product's databases and logins only if the product is not listed, a backup of each
  database from the same day is in its store, and the owner approved the run in `prod`. It replaces the "by hand" step of
  runbook `database-product-remove`, which conflicts with the rule that state changes go through a reviewed playbook.
- **Correction to the spec**: FR-030 drops the test databases after a fresh dump, as Constitution VII says, instead of
  recording an exception. Names `pons_test_*` become `ponstest_*`.
- **Address**: none from terra. The proxy gets routes for `pons-test-api.appliedintelligent.com` and its staging name,
  which no tunnel sends; the smoke check uses them locally.

## R11. Memory (Constitution VIII)

- Test app: API 64 MB per environment on `app`, worker 64 MB per environment on `workers`; migration container 64 MB
  while it runs. Temporary: 128 MB per server, zero after removal. `pons-container-health`: a few MB for a second each
  minute. The budget gains rows for the test app while it exists, and the planned totals stay below 85%.

## R12. Cost

- 0 USD: GitHub Actions is free for a public repository; the registry stays far below terra's 16 GiB warning (a few test
  images of tens of MB); no new server or service.

## Verify list

| # | What | How | If it fails |
|---|---|---|---|
| V1 | The run lock stops overlap and an unapproved prod job holds nothing | Leave a `prod` deploy unapproved; merge a staging bump; then start two runs at once | Fix the lock; nothing merges after PR 1 until it holds |
| V2 | The bot can open a pull request from its fork with `pull_requests: write` only, and `checks` runs on it without approval after the first | fabrica's bot, a no-op bump | Owner decides: a machine-user fork, or approving each fork run |
| V3 | A workflow-token merge respects `main`'s protection, and starts `deploy` by dispatch | First bot bump | Merge with a GitHub App token of pons's own |
| V4 | `docker_compose_v2` check mode reports truthfully, and a second run recreates nothing | uat-free: staging, test app 1 twice | Compare digests and config hashes before calling Compose |
| V5 | Compose's wait fails within the limit for a container that never becomes healthy | Drill, release 4 | Wait with our own loop over `docker inspect` |
| V6 | A prod server fetches by fingerprint with the stored login | terra proof 7, then the first staging deploy | Stop: terra |
| V7 | A non-arm64 image is refused before any change | A deliberately amd64 test push, or the unit test on recorded output | Read the manifest's platform before pulling |
| V8 | Staging's container cannot reach prod's | Proof step, SC-009 | Add a firewall rule between the projects' networks |
| V9 | terra's clean-up keeps the version files' fingerprints | terra's proof after its change, then FR-029's step | Stop prod deploys until fixed (terra) |
| V10 | Alloy on the host network reaches a container's metrics port | Test app 1 in staging | Scrape through a published `127.0.0.1` port |

## Owner actions

| # | Action | When |
|---|---|---|
| O1 | Repository setting: fork workflows need approval for first-time contributors only; record in `docs/github-settings.md` | before PR 4 |
| O2 | Approve the uat run of PRs 1 and 2, then each production run, each drill, each prod deploy, and the removal | as they come |
| O3 | Ask fabrica for the release bot and the `pons-test` releases; ask terra for the clean-up change | now. terra done 2026-12-26: clean-up keeps what pons names (terra #108), proofs 7 and 12 recorded (terra #116, after the publisher policy fixes #110, #111, #115). fabrica: open |
| O4 | Open the `passwords` run for `ponstest`, and later merge the removal | PR 6, PR 10 |

## Sources

- spec 001 research.md R5 and V3; `docs/github-settings.md`; `tests/test_workflow_queues.py`
- terra `docs/pons/image-registry.md`, `docs/fabrica/image-registry.md`, `docs/pons/product-addresses.md`, proof 0015
- fabrica guide, "The runtime contract with pons"
- GitHub documentation: concurrency, environments, automatic token triggering rules, auto-merge, fork pull request
  approvals; `community.docker` 5.4.2 modules `docker_login`, `docker_compose_v2`, `docker_compose_v2_run`
