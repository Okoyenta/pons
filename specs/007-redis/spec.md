# Feature Specification: Redis for apps — one Valkey cache per environment on `workers`, kept apart, watched, and handed to apps by configuration

**Feature Branch**: `007-redis`

**Created**: 2026-12-26

**Status**: Draft (Q1 to Q3 answered by the owner on 2026-12-26)

**Input**: User description: "Give our apps a shared Redis, one for prod and one for staging, on our workers server. Each
has its own password, memory ceiling and data, and neither environment can read or change the other's keys. Only our
two production servers can connect; the internet, the development server and the test server cannot. An app gets its
Redis address and password by asking for it in its environment's configuration, so adding a product needs
configuration only. Passwords are generated, stored encrypted and never appear in logs. Alerts cover Redis being down,
its memory near the ceiling, and keys being evicted. Whether its data must survive a restart, and so be backed up and
restored, follows from what the first product stores in it. Done means: an app in each environment can store and read
a key, is refused with the other environment's password, the development server cannot connect, filling it past its
ceiling behaves as configured and raises the alert, a second run changes nothing, and memory stays within the agreed
share. The cost is zero."

Brief: `brainstorm/13-brainstorm-redis.md`. The problem it solves (Constitution XI): products want a cache, rate
limits, sessions or a short queue soon after launch; if each brings its own store, memory on `workers` goes in pieces
nobody counts, staging and prod may end up sharing one, and nothing watches them.

## Scope & Impact *(required by the constitution)*

| Item | Value |
|---|---|
| Environments affected | `staging` and `prod`: one store each. `uat`: a rehearsal of the server-level part (host firewall) with throwaway passwords, then destroyed. `shared` and `dev` are not touched. |
| Servers affected | `workers`: the two stores, their data, and the host firewall rule that lets `app` reach them. `app`: nothing installed; its apps connect over the private network. |
| Services added or changed | Added: a Valkey store for prod and one for staging, their alert rules, their runbook entries, their place in the daily comparison (`drift`) and in the list of expected containers. Changed: the host firewall on `workers`; the deploy gives an app that asks for it the address and its own password for its environment's store; the password workflow makes one store login per product and a monitoring login per store; the memory budget. |
| Memory impact | `workers`: 128 MB for prod and 64 MB for staging, 192 MB in all, taken from the share the build guide keeps for `<app>-worker` containers (about 2.55 GB, which becomes about 2.36 GB). `app`: none. |
| Monthly cost | 0 USD. The image is free (Valkey, BSD), the servers exist, and nothing new is rented. The stores hold only what can be rebuilt, so nothing is backed up (Q1). |
| uat run required | Yes: the change touches the host firewall on `workers` (Constitution III). |
| Linked changes | **fabrica**: the runtime contract gains one environment variable, the store's address with its password, given to any app that asks for it (Constitution X). **terra**: none expected. The private network already allows server-to-server traffic inside the production network, and the host firewall decides; dev and uat are in other networks with no path to it. Planning confirms this against terra's network contract. |
| Needs the owner | Approving the uat run, the production runs that change `workers`, and the drills (filling a store past its ceiling, the refusal tests). |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - An app asks for its environment's store and uses it (Priority: P1)

A product's entry in an environment's configuration says it wants the store. On its next deploy, each of its
containers, on `app` or on `workers`, receives that environment's store address with the product's own password, and
can store and read keys under the product's own prefix. Besides the entry, the product needs only its password, made
by the existing password workflow as for its database; no deploy steps are written for it.

**Why this priority**: this is the whole point: a product gets a store with one line of configuration, the way it gets
its database.

**Independent Test**: With a stand-in app (or the first product) configured to want the store in staging and in prod,
deploy both. From a container of each environment, on each production server, store a key and read it back.

**Acceptance Scenarios**:

1. **Given** an app whose configuration asks for the store, **When** its environment deploys, **Then** each of its
   containers receives one setting with the address of that environment's store and the product's own password there,
   and nothing of the other environment.
2. **Given** that setting, **When** a container on `app` or on `workers` uses it, **Then** it can store a key under its
   product's prefix and read it back.
3. **Given** an app whose configuration does not ask for the store, **When** it deploys, **Then** it receives no store
   setting.
4. **Given** an app's own settings, **When** they try to set the store's setting by hand, **Then** the checks refuse
   it, as they do for the database setting.
5. **Given** a new product, **When** it is given the store, **Then** the change is its configuration entry and the
   password file the password workflow prepares for it, with no new playbook, role or workflow.

---

### User Story 2 - Staging and prod cannot touch each other's keys (Priority: P1)

The two stores have their own passwords, data and memory. A staging password does not open prod's store, and the
reverse. Staging containers cannot reach prod's store at all where they share a server's internal networks.

**Why this priority**: staging and prod share servers to stay free; sharing must never let staging read or change prod
(Constitution IV).

**Independent Test**: From a staging container, connect to prod's store with staging's password: refused. From a prod
container, connect to staging's store with prod's password: refused. A staging key is not visible in prod's store.

**Acceptance Scenarios**:

1. **Given** staging's password, **When** it is used against prod's store, **Then** the connection is refused before
   any key can be read or written; the same for prod's password against staging's store.
2. **Given** no password, **When** anyone connects to either store, **Then** nothing can be read or written.
3. **Given** a key written in staging, **When** prod's store is searched for it, **Then** it is not there.
4. **Given** an app's login, **When** it tries to change its store's own settings (its ceiling, its eviction rule, its
   persistence, its passwords) or to shut it down, **Then** it is refused.
5. **Given** a staging container on `workers`, **When** it tries to open a connection to prod's store over the
   server's internal container networks, **Then** it cannot reach it.
6. **Given** two products in the same environment, **When** one product's login tries to read, write or delete a key
   under the other's prefix, or to empty or list the whole store, **Then** it is refused (Q2).

---

### User Story 3 - Only the two production servers can connect (Priority: P1)

The stores are reachable from `app` and `workers` and from nowhere else: not from the internet, not from the
development server, not from the test server.

**Why this priority**: Constitution VI. A store with a password is still a target if anyone can knock on it.

**Independent Test**: Connect from `app` and from a container on `workers`: reached. Connect from dev (started for the
test) and from uat: no connection is made. Check that no public address or tunnel route leads to either store.

**Acceptance Scenarios**:

1. **Given** `app` and `workers`, **When** they connect to their environment's store, **Then** they reach it.
2. **Given** the development server or a test server, **When** it tries to connect, **Then** no connection is made.
3. **Given** the stores, **When** the servers' listening addresses are listed, **Then** neither listens on a public
   address, and no tunnel route names them.
4. **Given** the host firewall on `workers`, **When** it is applied, **Then** only `app`'s private address is allowed in
   to the stores' ports, besides containers and services on `workers` itself.

---

### User Story 4 - The owner hears when a store is down, nearly full, or throwing keys away (Priority: P1)

Monitoring watches each store: whether it is up, how close it is to its memory ceiling, how many keys it evicts, and how
many connections it holds. Alerts name the environment, their severity and their runbook entry.

**Why this priority**: Constitution IX. A store that fills or stops degrades every product that uses it, often
silently.

**Independent Test**: Stop a store (staging): the down alert fires. Fill staging's store past its ceiling: it behaves
as configured, and the near-ceiling and eviction alerts fire. Each alert names the environment and its runbook entry.

**Acceptance Scenarios**:

1. **Given** a store that stops or never starts, **When** a few minutes pass, **Then** the owner is alerted, naming the
   environment.
2. **Given** a store whose used memory stays near its ceiling, **When** the alert's wait passes, **Then** the owner is
   alerted.
3. **Given** a store that evicts keys, **When** the alert's window passes, **Then** the owner is alerted with the
   environment.
4. **Given** each alert rule, **When** the checks run, **Then** it is tested on sample data, as the other rules are.
5. **Given** the stores' metrics and logs, **When** they reach monitoring, **Then** their labels are bounded
   (environment, server, service), never a key name or a password.

---

### User Story 5 - Full, restarted or rebuilt, a store behaves as agreed (Priority: P2)

Each store is a cache: it has a fixed memory ceiling, throws away the least recently used keys when it reaches it, and
starts empty after a restart. Nothing in it is backed up, because everything in it can be rebuilt (Q1).

**Why this priority**: the ceiling protects every other container on `workers`. What happens to the data at the
ceiling, and after a restart, is what products build on.

**Independent Test**: Fill staging's store past its ceiling: it evicts the least recently used keys, keeps accepting
writes, stays up, and stays within its memory limit. Restart it: it comes back empty and answers.

**Acceptance Scenarios**:

1. **Given** a store at its ceiling, **When** more is written, **Then** it evicts the least recently used keys, accepts
   the write, stays up, and its container stays within its memory limit.
2. **Given** a store restarted (by a deploy, a reboot at 04:30 UTC, or a crash), **When** it comes back, **Then** it is
   empty, and apps reconnect without a pons run.
3. **Given** the stores, **When** `workers`' disk is inspected, **Then** neither has written its data there.

---

### User Story 6 - The stores are described by the repository and stay that way (Priority: P2)

The stores, their versions, ceilings, rules and firewall rule come from the repository only. A second run changes
nothing, and the daily comparison reports any difference.

**Why this priority**: Constitution I and II.

**Independent Test**: Run the setup twice: the second run reports no changes and restarts nothing. Change a store's
setting by hand on `workers` (uat or staging): the next daily comparison reports it.

**Acceptance Scenarios**:

1. **Given** the stores set up, **When** the same run is repeated, **Then** it reports no changes and restarts nothing.
2. **Given** a store image, **When** it is named in the repository, **Then** it is pinned by digest and is arm64.
3. **Given** a difference between `workers` and the repository (image, settings, firewall rule, presence), **When**
   the daily comparison runs, **Then** it reports it.
4. **Given** a password made once, **When** later runs happen, **Then** it is not changed; rotating it is a deliberate
   runbook step.

---

### Edge Cases

- **A staging app is misconfigured with prod's address**: it has only staging's password, so prod's store refuses it
  (US2). Staging is never given a prod password.
- **A product's bug writes without limit**: the store reaches its ceiling and applies its rule; the alerts fire; the
  other environment's store and the other containers on `workers` are unaffected.
- **One product's keys collide with another's in the same environment**: they cannot; each product's login works only
  under its own prefix (Q2). A product's bug can fill the shared ceiling, though, and evict other products' keys; the
  alerts say so, and the runbook says how to find which product.
- **A product later needs data that survives a restart** (sessions, job queues): not this store. It is a new spec
  that adds persistence, backups and the restore drill (Q1); until then the runbook tells fabrica the store is a cache.
- **`workers` reboots at 04:30 UTC**: the stores come back by themselves; apps on `app` lose their connection for that
  time and reconnect.
- **The store's password must change** (exposed, Constitution V): it is rotated first, by a runbook step, and every app
  in that environment receives the new one on its next deploy. Apps are redeployed as part of the step.
- **A deploy of an app that asks for the store runs before the store exists**: the checks or the deploy refuse it,
  naming the missing store, rather than giving the app an address that does not answer.
- **The other environment is down or being changed**: a run on one environment's store does not restart the other's.
- **The public logs**: run logs, previews and job summaries show names, versions and what changes, never a password or
  the rendered address with its password.
- **Memory share**: the stores' limits are taken from the workers' app share; a later product's workers must fit what
  is left (the budget says how much).

## Requirements *(mandatory)*

### Functional Requirements

**The stores**

- **FR-001**: `workers` MUST run one store for prod and one for staging, each kept apart from the other by its own
  project, network, password, data and memory limit.
- **FR-002**: Each store MUST have a fixed memory ceiling for its data, set explicitly to fit inside its container's
  memory limit: 128 MB for prod's container and 64 MB for staging's (Constitution VIII).
- **FR-003**: At its ceiling, each store MUST evict the least recently used keys, of any product, and keep accepting
  writes (Q1).
- **FR-004**: The stores MUST be caches: they MUST write no data to disk and start empty after a restart, so they hold
  nothing Constitution VII requires to be backed up (Q1). A product that needs data to survive a restart needs a new
  spec first.
- **FR-005**: The stores MUST come back by themselves after a restart of their container or of `workers`, and MUST have
  a health check.
- **FR-006**: The store image MUST be pinned by digest in the repository and MUST be arm64 (Constitution II). The
  store is Valkey, which speaks Redis's protocol to apps (Q3).

**Who can connect**

- **FR-007**: Each store MUST refuse every connection that does not give a login and password of that store before any
  key can be read or written. No store MAY accept connections without a password; its default, unnamed login MUST be
  off.
- **FR-008**: Each product MUST have its own login in each store it uses, limited to keys under its own prefix (Q2). A
  product's login MUST NOT be able to touch another product's keys, empty or list the whole store, change the store's
  settings, logins or passwords, or shut it down. Monitoring MUST use a login of its own that can read the store's
  statistics but no key's value (Constitution V).
- **FR-009**: The stores MUST be reachable only from `app`'s private address and from containers and services on
  `workers`; the host firewall MUST drop the rest. They MUST NOT listen on a public address, and no tunnel route MAY
  lead to them (Constitution VI).
- **FR-010**: Staging's containers MUST NOT be able to reach prod's store over `workers`' internal container networks,
  and the reverse.
- **FR-011**: The development server and test servers MUST NOT be able to connect to either store.

**How apps get it**

- **FR-012**: An app MUST get its environment's store by one entry in that environment's configuration. On deploy, each
  of its containers MUST receive one setting holding the store's address with its product's login and password, the
  way it receives its database setting, and one holding its key prefix. The names of the settings are part of the
  runtime contract with fabrica.
- **FR-013**: The checks MUST refuse an app's settings that set the store's setting by hand, and an app that asks for a
  store its environment does not have.
- **FR-014**: Adding a product to a store MUST need only its configuration entry and its login's password, made by the
  existing password workflow as for its database: no new playbook, role or workflow. Taking a product away removes its
  login.

**Passwords**

- **FR-015**: Each store login's password (one per product, one for monitoring) MUST be generated by the existing password workflow, stored encrypted to their own
  environment's key and the recovery key, one per file, and never changed by an ordinary run (Constitution V, 1.2.0).
- **FR-016**: No password, and no address that contains one, MAY appear in a log, preview, job summary, command line,
  `compose.yml` or process list. Every task that handles one MUST hide its output, and rendered files holding one MUST
  be readable by root only.
- **FR-017**: uat MUST use throwaway passwords of its own and hold no prod or staging password (Constitution IV).

**Watching**

- **FR-018**: Each store's metrics MUST reach Prometheus and its logs Loki, with bounded labels and no key names or
  values (Constitution IX).
- **FR-019**: Monitoring MUST alert on: a store down (both stores in the expected-container list, so the existing down
  alert covers them); used memory near the ceiling for longer than a stated time; keys evicted within a stated window.
  Connections MUST be collected and shown, without an alert of their own unless planning finds one needed. Each alert
  MUST name its environment, severity and runbook entry, and be tested on sample data in the checks.
- **FR-020**: `docs/runbook.md` MUST have entries for each alert, for rotating a login's password, for giving a product
  the store and taking it away, for finding which product fills a store, and for what to do when a product needs data
  that survives a restart (Q1).

**Repository and runs**

- **FR-021**: Everything about the stores MUST come from the repository; a second run MUST report no changes and
  restart nothing, and the daily comparison MUST report any difference on `workers` (Constitution I).
- **FR-022**: Runs that change the stores MUST go through the server's run queue, like every other run that changes
  `workers`, and MUST change one environment's store without restarting the other's.
- **FR-023**: The host firewall change MUST pass a uat run before merge (Constitution III).
- **FR-024**: The memory budget in the build guide, `README.md` and `CLAUDE.md` MUST match the finished state.

**Proof**

- **FR-025**: The proof MUST record, each with its run and result: a key stored and read from a container of each
  environment on each production server; each environment refused with the other's password; a product's login refused
  on another product's prefix, on emptying or listing the store, and on changing its settings; a connection attempt
  from dev and one from uat failing; staging's store filled past its ceiling evicting keys, staying up and raising the
  near-ceiling and eviction alerts; staging's store stopped, raising the down alert; a restart leaving it empty and
  answering; a second run changing nothing; and the stores' memory use against their limits.

### Key Entities

- **Store**: one Valkey cache per environment (`prod`, `staging`) on `workers`; its image, memory limit, data ceiling,
  eviction rule (least recently used) and logins. It keeps nothing on disk.
- **Store login**: per store, one per product, limited to the product's key prefix, and one for monitoring; each with a
  password in its own encrypted file.
- **Key prefix**: the start every key of a product must have in its store, derived from the product's name.
- **Store request**: one entry in an app's configuration saying it wants its environment's store.
- **Store settings**: what a deploy gives an app: its store's address with its login and password, and its key prefix
  (fabrica's runtime contract).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A stand-in app (or the first product) in each environment, on each production server, stores a key and
  reads it back: 4 of 4 attempts succeed.
- **SC-002**: Each environment's password against the other's store, no password against either, and one product's
  login against another product's prefix: 0 of the attempts can read or write a key.
- **SC-003**: Connections from dev, from uat and from outside the production network: 0 succeed.
- **SC-004**: Filled past its ceiling, staging's store stays up, stays within its memory limit, behaves as its rule
  says, and the near-ceiling and eviction alerts reach the owner within 15 minutes; a stopped store's alert within 10
  minutes.
- **SC-005**: A second run reports 0 changes and restarts 0 containers.
- **SC-006**: Over a week of normal use after setup, neither store's container exceeds its limit (128 MB prod, 64 MB
  staging), and `workers`' planned total stays under 85% of its memory.
- **SC-007**: Giving a product the store changes 1 configuration entry and adds 1 password file per environment, and
  nothing else.
- **SC-008**: A search of every run log, job summary and preview of this work finds no password and no address holding
  one.
- **SC-009**: The monthly cost stays 0 USD.

## Assumptions

- **No product needs the store yet** (briefs 7 to 12 do not ask for one). Until one does, the proof uses a stand-in app:
  `pons-test` if fabrica's image exists by then, otherwise a check client run by the reviewed playbook in each
  environment's network on each server. A stand-in leaves nothing behind.
- **Memory**: 128 MB and 64 MB, as the brief says, until the first product says what it stores; changing them is a
  budget change by pull request.
- **One store per environment, not per app**, and no clustering or replica (brief, out of scope).
- **The address apps use** is `workers`' private address and a port per environment; apps on `workers` may use the
  internal container network instead. Planning decides; apps see one setting either way.
- **The development server** is in its own network with no path to production (terra's dev contract); the test of
  US3 starts it with the `dev` workflow and stops it after.
- **Alert waits**: near the ceiling means about 90% of it for 10 minutes; evictions mean any within 15 minutes;
  planning may tune them.
- **The stores are not a shared service** in the constitution's sense (Keycloak, Kill Bill): each belongs to one
  environment, so its version changes follow ordinary server-run rules, with a uat run for the firewall.

The owner answered the brief's three open questions on 2026-12-26:

- **Q1 — what the stores keep**: cache and rate limits only, for now. No persistence and no backups; least recently
  used keys are evicted at the ceiling. When a product needs sessions or job queues that must survive a restart, a new
  spec adds persistence, the nightly copies and the restore drill. Chosen over building persistence before any product
  asks for it (Constitution XI).
- **Q2 — how products in one environment are kept apart**: one login per product, limited to its own key prefix, so a
  bug in one product cannot read, change or flush another's keys. Chosen over numbered databases under one shared
  login, at the cost of one more password file per product, made by the existing workflow.
- **Q3 — which product**: Valkey (BSD licence, Linux Foundation), chosen over Redis 8 for its licence. Apps use it
  through the same protocol and client libraries as Redis.

### Dependencies

- Briefs 2 to 6: the server base and host firewall, monitoring, the password workflow and encrypted files, and the
  deploy that hands apps their settings.
- fabrica: the runtime contract's new setting; `pons-test` as a stand-in if it exists.
- terra: none, to be confirmed in planning.

### Out of scope

- A store per app; clustering, replicas or failover.
- Anything on `app`'s memory.
- What each product stores, and its client code (fabrica).
- Persistence, backups and restores of the stores' data (Q1): a later spec, when a product needs them.
- Redis itself, in place of Valkey (Q3).
- dev and uat stores beyond the uat rehearsal.
