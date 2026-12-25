# Feature Specification: Release Pipeline — an app release reaches staging by itself and prod on the owner's word, proved with a test app

**Feature Branch**: `006-release-pipeline`

**Created**: 2026-12-24

**Status**: Planned (corrected by the plan in US3 scenario 4, FR-030, SC-009 and two Assumptions)

**Input**: User description: "Build the path that takes an app release to staging and then to prod, and prove it with a
small test app before any real product uses it. A version file for each environment names the exact image that runs. A
staging version bump from our release bot merges by itself once checks pass, and deploys. A prod deploy that waits for
the owner's approval never holds up a staging deploy, and two deploys never overlap. Production changes only when the
owner merges a promotion of the same image and starts the deploy by hand; an image that never ran in staging is
refused. Each deploy shows what will change, applies database changes first, waits for the new version to be healthy,
and checks that it answers. If a database change fails, or the new version never becomes healthy, the deploy is
reported as failed; a failed database change leaves the old version running. Rolling back means reverting the version
change and deploying again. Staging and prod share no network, settings or secrets. Adding a product later needs
configuration only. Done means the test app has been deployed to staging, promoted, and rolled back; a failed database
change, an unhealthy version and an untested prod image have each been shown to be handled correctly; a second deploy
changes nothing; and the test app has been removed. An image that is running, or that we would roll back to, is never
removed by the registry's clean-up. The registry already exists; the contract is terra's
`docs/pons/image-registry.md`. The cost is zero within the free allowance."

## Scope & Impact *(required by the constitution)*

| Item | Value |
|---|---|
| Environments affected | `staging` and `prod`: their app projects are created and deployed for the first time. `shared` is not touched. `uat` only for the proxy's routing change, with no app (uat has no registry login). `dev` is not touched. |
| Servers affected | `app`: the test app's API in each environment, its routes in the proxy, and the registry login. `workers`: the test app's worker in each environment, the registry login, and the test app's two databases (staging and prod) on the managed MySQL, made by the existing database setup. Everything of the test app is removed at the end. |
| Services added or changed | Added: the deploy (one path for every product and environment), the automatic merge and deploy of staging version bumps, the promotion check, the comparison of running images with the version files, an alert for an app that is down or unhealthy, and their runbook entries. Changed: the proxy routes product addresses to each environment's project; the daily comparison (`drift`) also compares the running apps; the database setup gives the test app its databases for the duration of the proof. Temporary: the test app (API and worker, staging and prod). |
| Memory impact | Permanent: none (the deploy runs from CI; the registry login is a file). Temporary, while the test app exists: at most 64 MB per container, so 128 MB on `app` (two APIs) and 128 MB on `workers` (two workers), within the shares the build guide keeps for apps and workers. Zero once the test app is removed. |
| Monthly cost | 0 USD. The registry is within Oracle's free allowance and terra warns well before it; CI runs are free for a public repository; the managed MySQL and the servers already exist. |
| uat run required | Yes, for the proxy's new routing (a Caddy change): uat runs it with no app behind it. The deploy itself cannot run on uat (no registry login, terra spec 015 FR-018), so it is proven in staging and prod with the test app, as brief 6 says. |
| Linked changes | **fabrica**: builds `pons-test` into `fabrica/pons-test` in the versions the drills need (Assumptions), and its release bot opens the staging version bumps; fabrica's guide must be corrected to separate staging and prod pull requests (Constitution III) and use `/health`; its deploy labels no longer protect what pons runs (FR-024). **terra**: its registry proofs (0015) must be recorded before planning, the fetch from a prod server included; its clean-up must also keep every image named in pons's version files, current and previous (FR-024), with the
contract changed to say so. No new hostname: the test app is reached through the proxy on the server only. |
| Needs the owner | Approving the uat run and each production run that changes servers, the first deploys, each drill, every prod deploy, and the removal of the test app and its databases. Setting GitHub's auto-merge and the bot's rights, which live in GitHub's settings, not in code. |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A release reaches staging by itself (Priority: P1)

fabrica's release bot opens a pull request that changes only the staging version file, naming the exact image of a new
release. Once the checks pass, it merges without anyone, and staging is deployed: the preview of what will change is
shown, database changes run first, the new version is waited for until healthy, and it is checked to answer.

**Why this priority**: This is the everyday path. Every release of every product goes through it many times a week; if
it needs the owner's hands, releases pile up.

**Independent Test**: Have the bot open a bump of the test app's staging entry to a new good version. Without any action
by the owner, the pull request merges, the staging deploy runs, its summary shows what changed, and the test app in
staging answers with the new version. prod is unchanged.

**Acceptance Scenarios**:

1. **Given** a bot pull request that changes nothing but the staging version file, **When** the checks pass, **Then** it
   merges by itself and the staging deploy starts.
2. **Given** a pull request that changes the staging version file and anything else, or comes from anyone other than
   the bot, **When** the checks pass, **Then** it does not merge by itself.
3. **Given** a staging entry, **When** the checks read it, **Then** they refuse it unless it names an image in fabrica's
   registry space by its exact fingerprint, for an app the repository knows.
4. **Given** the staging deploy, **When** it runs, **Then** it shows what will change before changing anything, runs the
   app's database changes, starts the new version, waits until it is healthy, and checks that it answers through the
   proxy, in that order.
5. **Given** the staging deploy finished, **When** the running containers are compared with the staging version file,
   **Then** each runs exactly the fingerprint the file names.

---

### User Story 2 - Prod changes only on the owner's word, with an image staging has run (Priority: P1)

To release to prod, a promotion pull request copies an entry from the staging file to the prod file, fingerprint
unchanged. The owner reviews and merges it, then starts the prod deploy by hand and approves it after seeing what will
change. A prod entry whose image never ran in staging is refused.

**Why this priority**: prod carries real users. What ships must be exactly what was tested, and only when the owner
chooses (Constitution II, III).

**Independent Test**: Promote the test app's version that runs in staging; the owner merges and starts the prod deploy;
prod runs the same fingerprint as staging. Then open a promotion of a fingerprint that never appeared in staging: the
checks refuse it, and a prod deploy started with it anyway (by any path) refuses before changing anything.

**Acceptance Scenarios**:

1. **Given** a promotion pull request, **When** it copies a staging entry to prod with the same fingerprint, **Then** the
   checks pass and it waits for the owner's merge; it never merges by itself.
2. **Given** a prod entry whose fingerprint never appeared in the staging version file's history on `main`, **When** the
   checks run, **Then** they refuse it, naming the app and the fingerprint.
3. **Given** a prod entry that the checks somehow did not refuse, **When** the prod deploy starts, **Then** it makes the
   same test and refuses before changing anything.
4. **Given** a merged promotion, **When** nobody starts the prod deploy, **Then** prod does not change.
5. **Given** the owner starts the prod deploy, **When** it reaches the point of changing anything, **Then** it has shown
   the preview and waits for the owner's approval in GitHub.
6. **Given** one pull request that changes both version files, **When** the checks run, **Then** they refuse it
   (Constitution III).

---

### User Story 3 - A waiting prod deploy never holds up staging, and two deploys never overlap (Priority: P1)

A prod deploy left waiting for the owner's approval does not stop staging from deploying, and two runs never change the
same server at the same time.

**Why this priority**: once staging deploys by itself, a forgotten prod approval would silently stop every staging
release for up to 30 days (spec 001, research.md R5, V3). Overlapping runs could leave a server half one version, half
another.

**Independent Test**: Start a prod deploy and leave it waiting for approval. Merge a staging bump: staging deploys and
finishes. Then start two runs that change the same server at once: the second waits until the first ends, and neither
is cancelled.

**Acceptance Scenarios**:

1. **Given** a prod deploy waiting for the owner's approval, **When** a staging bump merges, **Then** the staging deploy
   runs to the end without waiting for the prod approval.
2. **Given** a deploy changing a server, **When** another deploy, or any other run that changes the same servers
   (server setup, monitoring, databases, backups), wants to start, **Then** it waits until the first has finished.
3. **Given** several staging bumps merged in a row, **When** their deploys queue, **Then** none is lost and the last one
   leaves staging on the newest version file.
4. **Given** a prod deploy waiting for approval, **When** the owner approves it, **Then** it deploys the commit it
   previewed; if prod's files changed on `main` since, it refuses and asks for a new run (corrected by the plan,
   research.md R5: the owner approves only what they saw).

---

### User Story 4 - A bad release is stopped, reported, and undone by a revert (Priority: P1)

If a database change fails, the deploy stops before the switch, the old version keeps running, and the deploy is
reported as failed. If the new version never becomes healthy, the deploy is reported as failed. Either way, the owner
rolls back by reverting the version change and deploying again.

**Why this priority**: releases go wrong. The pipeline must fail safe and leave one obvious way back (Constitution II,
III, VII).

**Independent Test**: In staging, deploy a test version whose database change fails: the run fails, the old version
still answers. Deploy a test version that never becomes healthy: the run fails within its wait limit and says which
container. Revert each version commit: the next deploy brings the previous version back, healthy.

**Acceptance Scenarios**:

1. **Given** a release whose database change fails, **When** it is deployed, **Then** the deploy stops before starting
   any new container, the old version keeps running and answering, and the run is marked failed with the app and step
   named.
2. **Given** a release that never becomes healthy, **When** it is deployed, **Then** the deploy waits no longer than its
   limit, is marked failed, names the container, and leaves no other app or environment changed.
3. **Given** any failed deploy, **When** it ends, **Then** the owner is told by GitHub's failed-run notice, and, if an app
   is left down or unhealthy, by our monitoring's alert naming its runbook entry.
4. **Given** a release that should be undone, **When** its version commit is reverted and the deploy runs, **Then** the
   previous fingerprint runs again and passes its health and answer checks, against the database as the newer release
   left it.
5. **Given** a rollback in prod, **When** the revert is a prod version change, **Then** it follows the prod path
   (owner merges, owner starts and approves); a rollback is not a way around the prod rules.

---

### User Story 5 - Staging and prod stay apart, and a product is added by configuration (Priority: P2)

Each environment of each product runs in its own project, with its own network, settings, secrets and database. Adding a
new product means adding its entries to configuration, never writing new deploy steps.

**Why this priority**: staging and prod share servers to stay free; sharing must never let one touch the other
(Constitution IV). Products will follow one another; the deploy must not be rewritten for each.

**Independent Test**: With the test app running in both environments, confirm that the staging containers cannot reach
the prod network or its database, that each environment's settings and secrets come only from its own files and key, and
that the proxy sends the staging address only to staging. Review the change that added the test app: it touches
configuration only.

**Acceptance Scenarios**:

1. **Given** the test app in staging and in prod, **When** their containers are inspected, **Then** they are in separate
   projects on separate networks, and neither can open a connection to the other's containers.
2. **Given** each environment's settings, **When** they are rendered on the server, **Then** they come only from that
   environment's configuration and secrets file, decrypted with that environment's key in its own GitHub environment, and
   the rendered file is readable by root only.
3. **Given** a staging deploy, **When** it runs, **Then** it holds no prod secret and no prod key, and changes nothing
   in prod's project.
4. **Given** the proxy, **When** a request arrives for the staging address of a product, **Then** it reaches only that
   product's staging API; the prod address reaches only prod.
5. **Given** a new product, **When** it is added, **Then** the change consists of its entries in the repository's
   configuration (app list, settings, secrets, version files, database list), with no new playbook, role or workflow.

---

### User Story 6 - What runs, and what we would roll back to, is never cleaned away (Priority: P2)

The registry's daily clean-up never removes the image an environment runs, nor the one it would roll back to, however
long ago they were published.

**Why this priority**: an image that disappears cannot be pulled again after a server is rebuilt, and a rollback to it
would fail exactly when it is needed.

**Independent Test**: Check after a deploy, a promotion and a rollback that the running image and the previous one of
each environment are protected from the clean-up. Show that the clean-up, run on that state, keeps them.

**Acceptance Scenarios**:

1. **Given** any deploy or rollback in either environment, **When** it finishes, **Then** the image it runs and the one
   it would roll back to are protected from the clean-up.
2. **Given** a running image older than 30 days and not among its app's 5 newest, **When** the clean-up runs, **Then** it
   is kept.
3. **Given** the daily comparison, **When** a running or roll-back image is found unprotected, **Then** the owner is told.

---

### User Story 7 - The test app proves the path, then leaves (Priority: P2)

The test app is deployed to staging, promoted, rolled back, and put through the three failure drills; a second deploy
changes nothing; then the test app, its routes, its containers and its databases are removed, and nothing of it is left.

**Why this priority**: the first real product (brief 7) must meet a path already proved, and a failure must point at the
pipeline or the product, never both. The test app must not stay to cost memory or confuse later readers.

**Independent Test**: The proof record lists each step with its run and result. After removal, the servers, the proxy,
the database setup, the version files and the monitoring hold no trace of the test app, and the daily comparison is clean.

**Acceptance Scenarios**:

1. **Given** the test app deployed, **When** the same deploy runs again with nothing changed, **Then** it reports no
   changes and restarts nothing.
2. **Given** the drills are done, **When** the test app is removed by a reviewed change with the owner's approval,
   **Then** its containers, networks, routes, settings, secrets and databases in both environments are gone, and its
   registry repository is left to terra.
3. **Given** the test app removed, **When** the next deploy and the daily comparison run, **Then** they report nothing
   left over.

---

### Edge Cases

- **A prod approval is forgotten**: staging keeps deploying (US3). The waiting run expires by GitHub's own limit; the
  runbook says how to cancel or restart it.
- **A prod approval is given days later**, after more promotions merged: the run refuses and asks for a new run
  (US3 scenario 4).
- **Two staging bumps merge seconds apart**: both deploys queue; the second deploys the newest file; neither is cancelled.
- **The bot's pull request also touches a file other than the staging version file**, or the bot is compromised: the
  pull request does not merge by itself; the checks also refuse an image outside fabrica's registry space or an app the
  repository does not know.
- **A fingerprint is reused under a new version number**, or a label was moved: only the fingerprint decides; the label
  is informational.
- **The registry, or its login, is unreachable during a deploy**: the pull fails before anything changes; the old version
  keeps running; the run fails and names the step.
- **The registry login was rotated** (terra's runbook `registry-token-rotate`): the next production run logs the servers
  in again; running containers are not affected.
- **An image is not arm64**: the deploy refuses it before changing anything.
- **A database change succeeds but the new version is unhealthy**: the deploy fails; the schema stays changed, which is
  safe because changes are backward compatible (Constitution VII); the revert brings back the old version against it.
- **A deploy is cancelled or the runner dies mid-way**: the next deploy brings the environment to what the version file
  says; nothing is left half-done that a second deploy does not repair.
- **A product is in a version file but not in the configuration**, or the reverse: the checks refuse it.
- **A product has no worker, or no database**: its deploy skips those steps without any special code.
- **The server reboots at 04:00 or 04:30 UTC** (daily updates): a deploy running then fails and is rerun; an apps'
  containers come back after the reboot with the same versions.
- **A deploy runs while the nightly backups run** (02:00 to 04:20 UTC on `workers`): it waits only for runs that change
  the same servers, not for the backup timers, which do not touch apps.
- **Memory is short on a server**: each app container has its own hard limit; a container over it is restarted and the
  monitoring alerts, without affecting the other environment.
- **The public logs**: previews and summaries are public. They show names, versions, fingerprints and what changes, never
  a secret, a rendered settings file or a login token.

## Requirements *(mandatory)*

### Functional Requirements

**Version files and configuration**

- **FR-001**: Each environment (`staging`, `prod`) MUST have one version file that names, per app, the image and its exact
  fingerprint; a human-readable version number MAY accompany it. What runs MUST be decided by the fingerprint alone.
- **FR-002**: The repository's checks MUST refuse a version file entry that has no fingerprint, names an image outside
  fabrica's registry space (terra's `repository_prefix`), or names an app the configuration does not know.
- **FR-003**: Everything else an app needs (its containers, settings, secrets, database, health check, address in the
  proxy, memory limits) MUST come from configuration, so adding or removing a product changes configuration only.
- **FR-004**: One pull request MUST NOT change both environments' version files or configuration; the checks MUST refuse
  it.

**Staging path**

- **FR-005**: A pull request from fabrica's release bot that changes nothing but the staging version file MUST merge by
  itself once the required checks pass. No other pull request MAY merge without the owner.
- **FR-006**: The release bot's rights in this repository MUST be the least that let it open such pull requests, and it
  MUST NOT be able to merge into `main` past the checks, approve a deploy, or reach the `prod` or `shared` environments.
- **FR-007**: A change to the staging version file or the staging configuration on `main` MUST start the staging deploy
  without anyone.

**Prod path**

- **FR-008**: A prod version change MUST arrive by a pull request the owner merges; it MUST NOT merge by itself.
- **FR-009**: The checks MUST refuse a prod entry whose fingerprint never appeared in the staging version file's history on
  `main`. The prod deploy MUST repeat this test and refuse before changing anything.
- **FR-010**: The prod deploy MUST run only in CI, from `main`, when the owner starts it, and only after the owner approves
  it in GitHub having seen its preview.

**Every deploy**

- **FR-011**: Every deploy MUST, in this order: show what will change in its job summary; log the servers in to the
  registry and pull the images by fingerprint; run each changed app's database changes; start the new versions; wait for
  every changed container to be healthy within a stated limit; and check through the proxy on the server that each app's
  `/health` answers with `"status":"ok"`. It counts as done only when all of these passed.
- **FR-012**: If a database change fails, the deploy MUST stop before any new container starts, leave the old version
  running, and be reported as failed with the app and step named.
- **FR-013**: If a new version is not healthy within the limit, or does not answer, the deploy MUST be reported as failed,
  naming the container. It MUST NOT roll back by itself (Constitution II).
- **FR-014**: Every long-running app container MUST have a health check, from the image or added by the deploy.
- **FR-015**: A deploy MUST change only the environment it is for. A second deploy with nothing changed MUST report no
  changes and restart nothing.
- **FR-016**: The servers MUST be logged in to the registry with terra's fetch login, read from the vault at run time,
  the token passed on standard input and stored only in the container runtime's own credential store.
- **FR-017**: A deploy MUST refuse an image that is not `linux/arm64` before changing anything.

**Order and isolation of runs**

- **FR-018**: A prod deploy waiting for the owner's approval MUST NOT delay a staging deploy.
- **FR-019**: No two runs that change the same server MAY run at once, and no waiting run MAY be cancelled by a newer one.
  This covers deploys and every other workflow that changes the production servers.

**Environment isolation**

- **FR-020**: Each environment of each app MUST run in its own project with its own network; the staging and prod
  containers MUST NOT be able to reach each other.
- **FR-021**: Each environment's settings MUST be rendered only from its own configuration and secrets file, with its own
  key, by a run in its own GitHub environment. Rendered files MUST be readable by root only and MUST NOT appear in any
  log, preview or summary.
- **FR-022**: The proxy MUST send `<p>-api-staging.appliedintelligent.com` only to the product's staging API and
  `<p>-api.appliedintelligent.com` only to its prod API, and publish the prod health page unchanged (terra's product
  addresses contract, P1 and P2).
- **FR-023**: Every container MUST listen only on its project's network or on `127.0.0.1`, and MUST have a memory limit.

**Registry clean-up**

- **FR-024**: The image each environment runs, and the image it would roll back to, MUST be protected from the registry's
  clean-up after every deploy, promotion and rollback. The version files decide: terra's clean-up MUST keep every
  fingerprint that a version file on `main` names now, and the one each entry named before its last change (the
  roll-back image). This is a linked terra change to its clean-up and to the contract `docs/pons/image-registry.md`;
  pons only keeps the version files in the agreed form. Deploy labels stay fabrica's, for people, and protect nothing
  pons depends on.
- **FR-025**: The daily comparison MUST tell the owner when an image a version file names, now or before its last change,
  can no longer be found in the registry.

**Watching and comparing**

- **FR-026**: The daily comparison (`drift`) MUST report any app container whose fingerprint, settings or presence differs
  from the version files and configuration, in either environment.
- **FR-027**: Monitoring MUST alert when an app container in staging or prod is down, restarting repeatedly or unhealthy
  for longer than a stated time, naming the app, the environment, its severity and its runbook entry. The rule MUST be
  tested on sample data in the checks. App containers' logs and metrics MUST reach monitoring with bounded labels.

**The test app and its proof**

- **FR-028**: The test app (`pons-test`) MUST be added by configuration only, with an API on `app` and a worker on
  `workers`, in staging and prod, and a database in each environment from the existing database setup.
- **FR-029**: The proof MUST record, each with its run and result: a staging deploy by the bot path; a promotion and prod
  deploy; a prod rollback by revert; a failed database change in staging leaving the old version answering; a never
  healthy version in staging reported failed; a prod image never seen in staging refused by the checks and by the deploy;
  a waiting prod deploy not holding up staging; two runs not overlapping; a second deploy changing nothing; the protection
  of FR-024 surviving a clean-up run; and the removal.
- **FR-030**: After the proof, the test app MUST be removed by a reviewed change with the owner's approval: its containers,
  networks, routes, settings, secrets and databases in both environments. Nothing of it may remain on the servers or in
  the configuration. Its databases are dropped only after a fresh backup, through a reviewed playbook, as Constitution
  VII requires (corrected by the plan, research.md R10).

**Running and documents**

- **FR-031**: The proxy's routing change MUST pass a uat run before merge, with no app behind it.
- **FR-032**: `docs/runbook.md` MUST have entries for: a failed deploy; a failed database change; a version that never
  becomes healthy; rolling back in staging and in prod; a refused promotion; a prod deploy waiting for approval; adding
  and removing a product; the app-down alert; and the registry login after a rotation.
- **FR-033**: The memory budget, `README.md` and `CLAUDE.md` MUST match the finished state, and fabrica's guide's errors
  named in Linked changes MUST be reported to fabrica.

### Key Entities

- **Version file**: one per environment; per app, the image, its fingerprint and a readable version number.
- **App configuration**: per app, its containers (API, worker), settings, secrets, database, health check, address and
  memory limits; the same for every product.
- **Release image**: one build of an app, identified by its fingerprint, published by fabrica in the registry.
- **Deploy**: one run that brings one environment to what its version file and configuration say.
- **Promotion**: a pull request copying an entry from the staging file to the prod file, fingerprint unchanged.
- **Rollback**: a revert of a version change, followed by a deploy.
- **Deploy label**: a registry label (`staging`, `staging-previous`, `prod`, `prod-previous`) that fabrica moves for
  people to read; what the clean-up keeps for pons is decided by the version files (FR-024).
- **Test app** (`pons-test`): a small API and worker from fabrica, used only for the proof and then removed.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A staging bump from the bot is running in staging, healthy and answering, within 20 minutes of the pull
  request being opened, with no action from the owner.
- **SC-002**: After a promotion and the owner's approval, prod runs the same fingerprint as staging, and the prod deploy
  finishes within 15 minutes of approval.
- **SC-003**: A rollback by revert brings back the previous version, healthy and answering, in staging and in prod.
- **SC-004**: In the failed database change drill, the old version answers 100% of health checks made during and after
  the deploy.
- **SC-005**: The never-healthy version is reported failed within the stated limit (at most 5 minutes), naming the
  container; the owner is alerted by monitoring if it stays down.
- **SC-006**: A prod fingerprint never seen in staging is refused 2 of 2 times: by the checks and by the deploy.
- **SC-007**: With a prod deploy waiting for approval, a staging deploy completes; with two runs started at once on the
  same servers, they never overlap (from the runs' timings) and neither is cancelled.
- **SC-008**: A second deploy with nothing changed reports 0 changes and restarts 0 containers.
- **SC-009**: The staging test container cannot reach the prod test container, nor log in to the prod database: 0 of the
  attempts succeed. (The managed MySQL serves both environments; they are kept apart by logins, research.md R7.)
- **SC-010**: A search of every run log, job summary and preview of this work finds no secret, token or rendered setting.
- **SC-011**: After a clean-up run, the running and roll-back images of both environments are all still in the registry.
- **SC-012**: After removal, 0 traces of the test app remain on the servers, in the proxy, in the databases or in the
  configuration, and the next daily comparison is clean.
- **SC-013**: The monthly cost stays 0 USD.

## Assumptions

- **Test images**: fabrica builds `pons-test` into `fabrica/pons-test`, single-platform arm64, with a `/health` page that
  answers `"status":"ok"`, a worker mode, and a database change step. The drills need distinct releases: two good ones
  (the second with a backward-compatible database change, for promotion and rollback), one whose database change fails,
  one that never becomes healthy, and one never deployed to staging (any unused release can serve). This is assumed to be
  fabrica's work, asked for by a linked change.
- **The test app's database**: MySQL, like the products (`ponstest_prod`, `ponstest_staging`: database names allow
  letters and digits only), from the existing database setup, because the first product (`lumen`) uses it. It is
  removed with the test app (FR-030).
- **The test app's address**: none from terra. It is checked through the proxy on the server, with its `Host`, so no
  terra change is needed for a temporary app. The proxy's routing for real products uses terra's product addresses.
- **Promotion pull requests** may be opened by fabrica's `promote` workflow or by the owner; the checks are the same either
  way.
- **An unhealthy release is not rolled back automatically**: the constitution allows only the revert (II). The failed run
  and the app-down alert tell the owner, who reverts.
- **Wait limits**: about 5 minutes for health; the exact limits are a planning matter, per app in configuration.
- **A few seconds of restart** per changed container is accepted (build guide; zero-downtime releases are out of scope).
- **Scheduled runs**: the nightly backups run on `workers` from timers, not from workflows, so they do not wait in the
  run queue and a deploy does not wait for them.
- **Merging by itself**: GitHub's own auto-merge cannot be limited to one author and one file, and needs write rights
  that would let the bot merge any pull request. A pons workflow merges the bot's pull requests instead, by the same
  rule, and the bot proposes from its own fork with no write right here (corrected by the plan, research.md R2).

The owner answered one question on 2026-12-24:

- **Who protects the running and roll-back images from the clean-up** (brief 6's open question): terra's clean-up keeps
  every image named in pons's version files, current and previous (FR-024). Chosen over giving pons a login that can move
  labels (a stronger credential on the servers' side) and over fabrica moving labels with pons only warning (a revert in
  pons would leave a label wrong until someone fixed it in fabrica).

Others:


- Briefs 2 to 4: the server base (Docker, Caddy), monitoring, and the database setup.
- terra spec 015, the registry: the secret `pons-registry-fetch`, the outputs `registry_host` and
  `registry_repositories`, and the repository `fabrica/pons-test`. **terra's 16 registry proofs (0015) must be recorded
  before planning**, the fetch from a prod server (proof 7) and the clean-up keeping in-use versions (proof 12) above all.
- terra's clean-up keeping the images named in pons's version files (FR-024), merged and proved before the first prod
  deploy.
- terra spec 016, the product addresses, for the proxy's routing of real products.
- fabrica: the test images, the release bot, and the corrections to its guide.
- spec 001 research R5 and V3: a run waiting for approval holds the GitHub queue; this spec replaces option A.

### Out of scope

- A real product (brief 7); building images (fabrica); web apps on Pages and mobile apps.
- Releases without a few seconds of restart.
- Shared services' deploys (Keycloak, Kill Bill; briefs 11 and 12).
- Automatic rollback, canary or blue-green releases.
- Deploys on uat or dev.
