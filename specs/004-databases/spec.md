# Feature Specification: Databases and Users — every service has its own database and login, and staging can never touch prod

**Feature Branch**: `004-databases`

**Created**: 2026-12-21

**Status**: Draft

**Input**: User description: "Give each of our services its own database and its own login on our managed database. Every
app has a separate database and user for prod and for staging, and the login service has its own. Each user can reach
only its own database. The only exceptions are named read-only users for metrics and for backups, and none of them can
read both prod and staging app data. AI data lives in a separate database on our workers server, also split between
prod and staging, reachable only from our production servers. Adding a product is a small reviewed change. Passwords
are generated, stored encrypted, and never appear in logs. The database administrator login is used only for this
setup work, never by an app. Alerts cover a database being down, running short of connections, or running out of
space. Done means: each user can log in and use its own database, is refused on every other one, a staging user is
refused on prod data, a second run changes nothing, and the development server cannot connect at all. The cost is zero."

## Scope & Impact *(required by the constitution)*

| Item | Value |
|---|---|
| Environments affected | `prod`, `staging` and `shared` (Keycloak's database). `uat` only to test the AI database server and its firewall rule with throwaway logins (FR-028). `dev` is not touched; it is only checked that it cannot connect. |
| Servers affected | The managed MySQL (`10.10.2.20:3306`, terra's): databases, users and rights inside it, set up from `app` or `workers`. `workers`: the AI database server (PostgreSQL with vector search) in its own project; the collector there also reads both databases' health; one host firewall rule so that `app` can reach the AI database over the private network and nothing else can. `app`: no change. |
| Services added or changed | Added: the AI database server, the password generation, the database setup run and its daily comparison. Changed: the host firewall on `workers`; the monitoring's collector on `workers` reads both databases, and gains database alert rules and a database dashboard. |
| Memory impact | `workers`: 1 GB for the AI database server, already in the memory budget. Database metrics are read by the collector already running there, within its existing limit (plan research R8), so nothing else is added. Planned total stays under 85%. `app`: none. Measured after a week; the budget is corrected if it does not fit. |
| Monthly cost | 0 USD. The managed MySQL is terra's free system; the AI database uses the existing 50 GB disk of `workers`. |
| uat run required | Yes, because the host firewall on `workers` changes and a new long-running service is added. uat runs the AI database server with throwaway logins of its own, never prod or staging ones (Constitution IV). uat cannot reach the managed MySQL, so the MySQL part is first run against prod after a preview. |
| Linked changes | None needed in terra: the MySQL system, its address, its admin secret `pons-mysql-admin`, its network rule (only `app` and `workers`) and the private network between `app` and `workers` exist. terra's MySQL alarms (`mysql-unreachable`, `prod-mysql-storage`) keep working alongside these alerts. fabrica, informational: each app receives its connection settings from its environment's encrypted file (brief 8). |
| Needs the owner | Reviewing each password pull request the workflow opens. Approving the uat run and each production run (staging, prod, shared), naming what will change. Approving the deliberate refusal and alert tests in the success criteria. |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Each service gets its own database and login, and nothing more (Priority: P1)

The owner runs the database setup. Each app now has a database and a login for prod and another for staging, and the
login service has its own. Each login can do its work in its own database, and is refused everywhere else.

**Why this priority**: It is the reason for this work. The managed MySQL is shared by everything we run; without
separate logins, one leaked password or one staging bug can read or delete customer data. The boundary is easy to set
before any app connects and hard to set afterwards.

**Independent Test**: After the run, log in as each user from a production server. Create, read, change and drop a
test table in its own database. Then try every other database, prod's, staging's, the login service's and the AI ones,
and confirm each attempt is refused.

**Acceptance Scenarios**:

1. **Given** a product listed in the repository, **When** the setup runs, **Then** it has a prod database and a
   staging database, each with its own login, and nothing else is created for it.
2. **Given** the login service, **When** the setup runs, **Then** it has its own database and login, serving both its
   prod and staging realms.
3. **Given** any app or service login, **When** it works in its own database (creates, reads, changes and drops its
   own tables), **Then** it succeeds.
4. **Given** any app or service login, **When** it tries to read or change any other database, **Then** it is refused.
5. **Given** any app or service login, **When** it tries to create a login, grant a right, or read the list of other
   logins, **Then** it is refused.
6. **Given** a staging login, **When** it tries to open any prod database or the login service's database, **Then** it
   is refused.

---

### User Story 2 - Passwords are made and kept without being seen (Priority: P1)

Every login's password is generated, stored encrypted in its own environment's secrets file, and never appears in a
log, run output, job summary or command line. The administrator password is used only by the setup work.

**Why this priority**: The repository, its run logs and job summaries are public. A password shown once there is
leaked for good. The constitution forbids it (V).

**Independent Test**: Run the setup, then search every run log, job summary and preview of this work and the
repository for each generated password. None is found. Confirm each password opens only with its own environment's
key.

**Acceptance Scenarios**:

1. **Given** a new login, **When** its password is made, **Then** it is generated at random, long enough to resist
   guessing, and is never typed or chosen by a person.
2. **Given** a generated password, **When** it is stored, **Then** it is in its environment's encrypted secrets file
   only: prod's in prod's, staging's in staging's, the login service's in shared's.
3. **Given** any run of this work, **When** its logs, job summaries and previews are read, **Then** no password
   appears, the administrator's included.
4. **Given** a login that already has a password, **When** the setup runs again, **Then** the password is not changed.
5. **Given** any app or service, **When** it runs, **Then** it has its own login and never the administrator's.
6. **Given** the administrator password, **When** anything other than the setup work (and later the admin password
   rotation of brief 10) tries to use it, **Then** there is no path for it: no app, worker or other run receives it.

---

### User Story 3 - The AI database is split by environment and closed to everything but production (Priority: P1)

The AI data (embeddings and agent memory) has a prod database and a staging database on `workers`, each with its own
login. The apps on `app` and the workers on `workers` can reach it; the development and throwaway servers cannot.

**Why this priority**: The brief keeps it in this work (decided 2026-12-14), and products that use AI need it from
their first deploy. The same isolation rules as MySQL apply.

**Independent Test**: From `app` and from `workers`, log in with each AI login and use its own database; try the other
environment's and be refused. From dev and uat, try to connect and get no answer.

**Acceptance Scenarios**:

1. **Given** the AI database server, **When** the setup runs, **Then** it holds a prod and a staging AI database, each
   with its own login, and vector search is available in both.
2. **Given** the staging AI login, **When** it tries to open the prod AI database, **Then** it is refused, and the
   same the other way round.
3. **Given** `app` or a container on `workers`, **When** it connects to the AI database server, **Then** it is answered.
4. **Given** dev, uat, or any address outside the production servers, **When** it tries to connect, **Then** there is
   no answer.
5. **Given** a reboot of `workers`, **When** it comes back, **Then** the AI database server is running again with its
   data, without any step by hand.

---

### User Story 4 - The owner is told when a database is in trouble (Priority: P2)

When a database stops answering, runs short of connections, or runs short of space, the owner gets an email that says
which one, how serious it is, and which runbook entry to follow.

**Why this priority**: The managed MySQL is fixed at 50 GB and cannot grow; `workers` has a 50 GB disk shared with
monitoring. A full or overloaded database stops every app at once. It ranks below the isolation itself because no app
connects yet.

**Independent Test**: With the owner's approval, stop the AI database server and confirm the email. Check on sample
data in the repository checks that each database alert fires where it should and stays silent where it should not.

**Acceptance Scenarios**:

1. **Given** the managed MySQL or the AI database server, **When** it has not answered for 5 minutes, **Then** the
   owner is emailed a critical alert naming it.
2. **Given** either database, **When** its open connections stay above 80% of its limit for 10 minutes, **Then** the
   owner is emailed a warning; above 95% it is critical.
3. **Given** the managed MySQL, **When** its stored data passes 80% of its 50 GB, **Then** the owner is emailed a
   warning; past 90% it is critical.
4. **Given** the AI database, **When** its data grows so that the disk of `workers` would fill within 7 days, **Then**
   the owner is emailed a warning. (The existing disk alerts of spec 003 still cover the disk itself.)
5. **Given** the database metrics stop arriving, **When** that lasts 10 minutes, **Then** the owner is emailed, so a
   broken exporter does not hide a database fault.
6. **Given** any database alert, **When** the owner opens it, **Then** it names its severity and links a runbook entry
   that exists.

---

### User Story 5 - Adding a product is a small reviewed change, and a re-run changes nothing (Priority: P2)

To add a product, the owner merges a short pull request that names it. The next setup run creates only that product's
databases and logins. A run with nothing new reports no changes.

**Why this priority**: Products are added over time (terra lists the first, `lumen`). The setup must be safe to run
again at any time; the constitution requires it (I).

**Independent Test**: Add a test product in a branch, preview the run, and confirm the preview shows only its two
databases and two logins. Run the setup twice on an unchanged repository; the second run reports 0 changes.

**Acceptance Scenarios**:

1. **Given** a pull request that adds one product, **When** it is reviewed, **Then** it changes one list entry and adds
   that product's encrypted passwords, and nothing else.
2. **Given** that change is merged, **When** the setup runs, **Then** it creates only that product's databases and
   logins, and existing ones are untouched.
3. **Given** nothing has changed, **When** the setup runs again, **Then** it reports no changes.
4. **Given** a product removed from the list, **When** the setup runs, **Then** its databases and data are kept and the
   run reports what is no longer listed; dropping them is a separate change agreed with the owner, after a fresh dump
   (Constitution VII).
5. **Given** a right or login added to a database by hand, **When** the daily comparison runs, **Then** it is reported,
   and the next setup run removes a right that is not in the repository from a login it manages.

---

### User Story 6 - Read-only logins for metrics and backups see only what their job needs (Priority: P3)

Monitoring reads the databases' health through a metrics login that sees no app data. Backups (brief 5) will read
through one read-only login for prod and one for staging. No read-only login can read both environments' app data.

**Why this priority**: These are the only exceptions to "own database only" the constitution allows (V). They are
created here so brief 5 and the monitoring can use them, but no backup runs yet.

**Independent Test**: Log in as each read-only login. The metrics login reads health figures and is refused on every
table of app data. The prod backup login reads prod databases and the login service's, and is refused on staging. The
staging backup login reads staging databases and is refused on prod and on the login service's. None can change
anything.

**Acceptance Scenarios**:

1. **Given** the metrics login, **When** it reads server health (status, connections, sizes), **Then** it succeeds;
   **When** it reads any table of app data, **Then** it is refused.
2. **Given** the prod backup login, **When** it reads prod app databases, the login service's and the prod AI database,
   **Then** it succeeds; **When** it reads any staging database, **Then** it is refused.
3. **Given** the staging backup login, **When** it reads staging app databases and the staging AI database, **Then** it
   succeeds; **When** it reads any prod database or the login service's, **Then** it is refused.
4. **Given** any read-only login, **When** it tries to write, create, drop or grant, **Then** it is refused.

### Edge Cases

- **The managed MySQL is in its Sunday maintenance window or being upgraded by Oracle**: the setup run fails cleanly
  with a clear message and changes nothing half-way; the "database down" alert may fire, and its runbook entry names
  the window.
- **A run is stopped half-way**: running it again finishes the job and does not create duplicates or change passwords.
- **A login exists in MySQL but its password is not in the encrypted file** (for example, the file was reverted): the
  run stops and reports it, rather than generating a new password the app does not have.
- **A password is in the encrypted file but the login was dropped by hand**: the run creates the login again with the
  stored password.
- **An error message would echo a password**: tasks that handle passwords hide their output entirely, errors included.
- **The administrator password was rotated by terra** (brief 10 not yet built): the setup reads the current version
  from the vault at each run, so it keeps working; rotation itself is brief 10's.
- **A staging app opens too many connections**: each login has its own connection cap below the server limit, so
  staging cannot use up the connections prod needs.
- **The AI database fills the disk of `workers`**: monitoring data and worker containers share that disk; the growth
  alert fires days ahead, and spec 003's disk alerts fire at 80% and 90%.
- **The private address of `workers` changes**: apps reach the AI database by an address read from the server at run
  time, not typed into the repository.
- **The development server is started**: it has no network path to the managed MySQL or to `workers` (terra's
  guarantee); this work proves it rather than relies on it.
- **A product name is not a valid database name** (a hyphen, upper case): the repository checks refuse it before merge.
- **A dump from prod must be checked** (restore drill, brief 5): it goes into a scratch database on the prod side;
  no staging login has rights there. Not built here.

## Requirements *(mandatory)*

### Functional Requirements

**Databases and logins**

- **FR-001**: For each product listed in the repository, the setup MUST create a prod database and a staging database
  on the managed MySQL, named `<product>_prod` and `<product>_staging`, each with a login of the same name.
- **FR-002**: The setup MUST create a database and login `keycloak` for the login service, serving both its realms.
- **FR-003**: Each app and service login MUST have full rights on its own database and no rights on any other
  database, and MUST NOT be able to create logins, grant rights or read other logins.
- **FR-004**: The setup MUST run an AI database server (PostgreSQL with vector search) on `workers`, with databases
  `ai_prod` and `ai_staging`, each with its own login with rights on its own database only. Vector search MUST be
  available in both.
- **FR-005**: Each login MUST have a connection cap, so that no single login can use up the server's connections.
- **FR-006**: Logins MUST accept connections only from the production servers' private network.

**Read-only logins (the only exceptions)**

- **FR-007**: The setup MUST create one metrics login on each database server that can read health figures (status,
  connections, sizes) and no app data.
- **FR-008**: The setup MUST create one backup login per environment on each database server, read-only, with exactly
  the rights a consistent dump needs: prod's on prod databases and `keycloak`, staging's on staging databases.
- **FR-009**: No read-only login MAY read both prod and staging app data, and none MAY write, create, drop or grant.
- **FR-010**: No other login MAY exist with rights beyond its own database, except the administrator.

**Passwords**

- **FR-011**: Every password MUST be generated at random (at least 32 characters) and stored only encrypted to its
  environment's key: prod's and the metrics logins' for `prod`, staging's for `staging`, `keycloak`'s for `shared`.
- **FR-012**: A generated password MUST reach the encrypted file without existing in plain text on a laptop or in any
  log. A workflow MUST generate it and encrypt it at once with the environment's public key (which needs no private
  key), then open a pull request that adds only the encrypted value; the plain password exists only in that job's
  memory and is never printed. The setup run applies it after the pull request is reviewed and merged.
- **FR-013**: No password, the administrator's included, MAY appear in run logs, job summaries, previews, command
  lines, process lists or the repository in plain text. Every task that handles one MUST hide its output.
- **FR-014**: A login's stored password MUST NOT change on a later run. Changing one is a separate, deliberate step
  with a runbook entry.
- **FR-015**: The administrator password MUST be read from the vault (`pons-mysql-admin`) at run time by the setup
  only, and MUST NOT be stored in the repository or given to any app, worker or other run. The AI database server's
  own administrator MUST be usable only by the setup, from `workers` itself; it has no password that could leak.

**Isolation of runs**

- **FR-016**: Each setup run MUST hold only the key of the environment it sets up (staging, prod or shared), so a
  staging run cannot decrypt prod's or shared's passwords.
- **FR-017**: Staging setup MAY run from `main` by hand; prod and shared setup MUST run from `main` only, with the
  owner's approval after a preview, in the servers' run queue.

**Products**

- **FR-018**: The list of products MUST be one short list in the repository. Adding a product MUST need only a new
  entry and its encrypted passwords. The day-one list holds `lumen` only, matching terra's product list; others are
  added later by the same small change.
- **FR-019**: The repository checks MUST refuse a product name that is not a valid, lower-case database name, and a
  listed product without its encrypted passwords in both environments' files.
- **FR-020**: Removing a product from the list MUST NOT drop its databases or logins. The run MUST report them.

**Re-runs and drift**

- **FR-021**: A second setup run on an unchanged repository MUST report no changes.
- **FR-022**: The setup MUST remove from a login it manages any right the repository does not give it.
- **FR-023**: The daily comparison MUST report databases, logins and rights that differ from the repository,
  including ones the repository does not know, without changing them and without printing a password.
- **FR-024**: If a login exists but its password is missing from the encrypted file, the run MUST stop and say so.

**Network**

- **FR-025**: The AI database server MUST listen on `workers` itself and on its private address only. The firewall on
  `workers` MUST admit `app` and nothing else from the network to it.
- **FR-026**: The development server and uat MUST NOT be able to connect to the managed MySQL or the AI database
  server; this MUST be proved, not assumed.

**Monitoring**

- **FR-027**: Alert rules MUST cover, for both database servers: not answering for 5 minutes (critical); open
  connections above 80% of the limit for 10 minutes (warning) and above 95% (critical); database metrics missing for
  10 minutes (warning). For the managed MySQL: stored data above 80% of 50 GB (warning) and 90% (critical). For the
  AI database: growth that would fill the disk of `workers` within 7 days (warning). Each names its severity and a
  runbook entry; each is tested on sample data in the repository checks.
- **FR-028**: The AI database server and both databases' health readings MUST reach the existing monitoring, with
  logs, carry bounded labels only (server, environment, database), and stay within memory limits; the AI database
  server's own memory settings MUST fit its 1 GB limit.
- **FR-029**: A database dashboard MUST show, for both servers, whether each is up, connections against the limit, and
  size against space, per database.

**Deployment**

- **FR-030**: The AI database server MUST run at a version pinned in the repository, by digest, built for Arm.
- **FR-031**: A setup run MUST wait for the AI database server to report healthy, then check that each login it
  manages can log in, before it counts as done.
- **FR-032**: The firewall change on `workers` and the AI database server MUST pass a uat run with throwaway logins
  before merge.

**Documents**

- **FR-033**: `docs/runbook.md` MUST have an entry for every new alert, plus: adding a product, removing a product,
  changing one login's password, a missing password, and the administrator password changed by terra.
- **FR-034**: The memory budget, `README.md` and `CLAUDE.md` MUST match the finished state.

### Key Entities

- **Product**: a name in the repository's list; each gets a prod and a staging database and login.
- **Database**: a place for one service's data in one environment, on the managed MySQL or the AI database server.
- **App login**: a database user with full rights on its own database only.
- **Read-only login**: a metrics or backup login with the least rights its job needs, never both environments' app
  data.
- **Administrator login**: the managed MySQL's admin (terra's, in the vault) or the AI database server's own; used
  only by the setup.
- **Encrypted password**: a generated password, in a file of its own encrypted to one environment's key.
- **Database alert**: a rule on database health with a severity and a runbook entry.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Every app and service login can log in from a production server and create, read, change and drop a
  table in its own database: 100% of logins.
- **SC-002**: Every login is refused on every database that is not its own, tried one by one: 100% of pairs refused,
  except the read-only logins' listed rights.
- **SC-003**: Every staging login is refused on every prod database, the login service's and the prod AI database.
- **SC-004**: No read-only login can read both a prod and a staging app database, and none can write anything.
- **SC-005**: A second setup run on an unchanged repository reports 0 changes, for each environment.
- **SC-006**: From the development server and from uat, every attempt to connect to either database server gets no
  answer within 10 seconds.
- **SC-007**: A search of every run log, job summary and preview of this work, and of the repository, finds none of
  the generated passwords nor the administrator's.
- **SC-008**: Adding a test product is a pull request of one list entry plus its encrypted passwords, and its preview
  shows only that product's two databases and two logins.
- **SC-009**: With the AI database server stopped on purpose, the owner receives the "database down" email within
  10 minutes; every database alert fires and stays silent correctly on sample data in the repository checks.
- **SC-010**: After a reboot of `workers`, the AI database answers within 5 minutes with its data intact, with no step
  by hand.
- **SC-011**: Measured a week after deployment, the AI database server stays within 1 GB, and the collector on
  `workers` stays within its existing limit with the database readings added.
- **SC-012**: The monthly cost stays at 0 USD.

## Assumptions

Brief 4 left two questions open. The owner answered them on 2026-12-21:

- **Day-one products**: `lumen` only, as in terra's product list (FR-018). The build guide's older names (`peel`,
  `relay`, `errand`, `trim`) get databases only when they become products.
- **Getting a generated password into the encrypted file**: a workflow generates it, encrypts it with the
  environment's public key and opens a pull request with the encrypted value (FR-012). No laptop sees it in plain text.

Others:

- **Login service database**: one database `keycloak` for both realms, as the constitution names it; its realms keep
  prod and staging apart (Constitution IV). Its password is in the `shared` file, and its backups count as prod's.
- **Metrics logins** read health figures only, so they read neither environment's app data; their passwords are in the
  `prod` file because monitoring runs from prod.
- **Backup logins** are created here and used by brief 5. Backups themselves, their schedule and heartbeats are out of
  scope.
- **Connection caps**: a share of the server limit per login, set so prod and the login service keep room when staging
  misbehaves. Exact numbers are a planning matter.
- **Thresholds**: 80%/95% for connections and 80%/90% for MySQL space are common starting points, to be tuned. terra's
  own MySQL storage alarm at 70% stays as an earlier warning by another route.
- **Encryption in transit**: the managed MySQL connections use its built-in encryption. The AI database is reached only
  over the private network between the two production servers, inside the firewall; encrypting those connections is
  not required in this work.
- **Tables and migrations** belong to each app (fabrica, brief 8). This work creates empty databases.
- **Hand-made logins** that the repository does not know are reported, not deleted: deleting a login can stop a
  service, so it is a deliberate change.

### Dependencies

- Briefs 1 to 3 are finished: access, the server base with its firewall, and monitoring with mail alerts.
- terra's managed MySQL, its admin secret `pons-mysql-admin`, and its network rule admitting only `app` and `workers`.
- terra's private network between `app` and `workers`, and the absence of any path from dev or uat.

### Out of scope

- Backups and restore drills (brief 5); tables and migrations (fabrica); the administrator password rotation
  (brief 10); the business dashboard login `analytics_ro` (brief 9); Kill Bill's database (brief 12).
- Any database on uat or dev other than uat's throwaway test of the AI database server.
- Encrypted connections inside the private network for the AI database.
