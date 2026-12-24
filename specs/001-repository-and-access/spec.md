# Feature Specification: Repository and Access — every change checked, and servers reachable from CI

**Feature Branch**: `001-repository-and-access`

**Created**: 2026-12-16

**Status**: Draft

**Input**: User description: "Set up the pons deployment repository so that every change is checked
and CI can safely reach our servers before anything is changed on them. Every commit and pull request
is checked for formatting, lint, valid syntax and encrypted secrets files. The list of servers comes
from the tags our infrastructure repository puts on them, so a new server appears without an edit
here. CI reaches each server only through our access gateway, and a connection test proves it without
changing anything. Credentials come in two separate sets: one for the production servers, usable only
from the main branch, and one for the throwaway test server and the development server. Each deployment
environment holds only what it needs. Secrets files are encrypted with a separate key for staging,
prod, shared and dev, and an offline recovery key held by the owner can open all of them. Runs on the
same server never overlap. Done means: the production servers are listed and reachable from CI; the
test-server credential is refused when it tries to read a production secret or log in to a production
server; an unencrypted secrets file fails the checks; and the recovery key alone opens a test file
from every environment. A run also fails when a server it expects is missing from the list. The two
credential sets already exist; the contract is terra's `docs/pons/credentials.md`. The cost is zero."

Two lines were added to brief 1 on 2026-12-16, when the repository became public, and are part of
this spec: a change cannot merge until the checks pass, and no secret appears in the logs.

## Scope & Impact *(required by the constitution)*

| Item | Value |
|---|---|
| Environments affected | `staging`, `prod`, `shared`, `uat` and `dev`, for their credentials and keys only. Nothing is deployed to any of them. |
| Servers affected | `app`, `workers` and `dev` are listed and logged in to, read-only. `uat` is supported but does not need to exist; its first real run belongs to brief 2. **Nothing changes on any server.** |
| Services added or changed | None. |
| Memory impact | None on either production server. |
| Monthly cost | 0 USD. Workflow minutes are free on a public repository. |
| uat run required | No: nothing at server level changes. |
| Linked changes | terra, documentation only: record the first server listing with each credential set in row 19 of `docs/proofs/0011-split-pons-credentials.md`. No fabrica change. |
| Needs the owner | Creating the encryption keys and the recovery key; placing four of them in GitHub; the GitHub setting that makes the checks required; approving `prod` and `shared` runs; starting dev once. |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A bad change cannot reach `main` (Priority: P1)

Anyone proposing a change, the owner or a coding agent, learns within minutes whether it is well
formed. A change with a formatting, lint or syntax fault, or with a secret that is not properly
encrypted, cannot be merged.

**Why this priority**: Every later piece of work goes through these checks. The repository is public,
so a secret committed in the clear is exposed the moment it is pushed.

**Independent Test**: Open one throwaway pull request per fault and confirm each fails for the stated
reason and cannot be merged. Open a clean one and confirm it passes.

**Acceptance Scenarios**:

1. **Given** a change with no faults, **When** it is pushed, **Then** all checks pass and it can be merged.
2. **Given** a change with a formatting, lint or syntax fault, **When** it is pushed, **Then** the
   checks fail and name the file and the fault.
3. **Given** a secrets file with any value readable, **When** it is pushed, **Then** the checks fail
   and name the file without printing the value.
4. **Given** a secrets file encrypted for the wrong environment, or without the recovery key,
   **When** it is pushed, **Then** the checks fail and say which key is wrong or missing.
5. **Given** a pull request whose checks failed or have not finished, **When** anyone tries to merge
   it, the owner included, **Then** GitHub refuses.
6. **Given** a pull request from an outside contributor's copy, **When** its checks run, **Then** they
   work without any credential.

---

### User Story 2 - CI can see and reach the production servers (Priority: P1)

The owner starts a connection test. It finds the production servers from terra's tags, logs in to each
through the access gateway, reads a few facts and reports what it found. It changes nothing.

**Why this priority**: Every later brief works through this path. It must be proven while there is
still nothing to break.

**Independent Test**: Run the test from `main` for each production environment and confirm the report
names `app` and `workers` as reached. Confirm afterwards that neither server was changed.

**Acceptance Scenarios**:

1. **Given** both production servers are running, **When** the test runs from `main`, **Then** it lists
   and reaches exactly `app` and `workers`, and reports no changes.
2. **Given** terra adds a server with the usual tags and address, **When** the test next runs, **Then**
   the server appears with no edit in this repository.
3. **Given** an expected server is missing from the list, **When** any run starts, **Then** it fails
   before contacting any server and names what is missing.
4. **Given** an empty list, **When** any run starts, **Then** it fails. It never succeeds by doing nothing.
5. **Given** a server that is listed but does not answer, **When** the test runs, **Then** it fails,
   names that server, and still reports the result for the others.

---

### User Story 3 - Unmerged work cannot touch production (Priority: P1)

Branch code may run against the throwaway test server, so its credentials are treated as if an
attacker held them. They open the test and development servers and nothing in production. The
production credentials cannot be used from a branch at all.

**Why this priority**: This separation is why two credential sets exist. If it fails, unreviewed code
can take over production.

**Independent Test**: From an unmerged branch, use the test-server set to try a production secret, the
production server list and a production login. Confirm each is refused while the same actions against
its own servers work. Then ask for each production environment from that branch.

**Acceptance Scenarios**:

1. **Given** the test-server set, **When** it tries to read a production secret, **Then** it is refused.
2. **Given** the test-server set, **When** it asks for the production servers, **Then** it sees none.
3. **Given** the test-server set, **When** it tries to log in to `app` or `workers`, **Then** it is refused.
4. **Given** the same set, **When** it reads its own access token and lists its own servers, **Then**
   that works, which shows the refusals above are real and not a broken credential.
5. **Given** an unmerged branch, **When** a run asks for `staging`, `prod`, `shared` or `dev`, **Then**
   it is refused before any credential is handed over.
6. **Given** `prod` or `shared`, **When** a run starts from `main`, **Then** it waits for the owner's approval.

---

### User Story 4 - Each environment opens only its own secrets, and the owner can recover all (Priority: P2)

Each of `staging`, `prod`, `shared` and `dev` has its own key and cannot open another's secrets. If
keys are lost, the owner's offline recovery key opens every file by itself.

**Why this priority**: No secrets file exists yet, so nothing is at risk today. Briefs 3 onwards need
the keys, and it is far cheaper to prove recovery before there is anything to lose.

**Independent Test**: Encrypt a harmless value for each environment. Confirm each environment opens
its own and is refused the other three, and that the recovery key alone opens all four.

**Acceptance Scenarios**:

1. **Given** a harmless value encrypted for each of the four environments, **When** each environment
   tries all four, **Then** it opens its own and fails on the other three.
2. **Given** only the recovery key, **When** the owner tries all four on their own machine, **Then**
   all four open.
3. **Given** `uat`, **When** its stored credentials are listed by name, **Then** there is no
   encryption key among them.
4. **Given** the proofs are finished, **When** the repository is inspected, **Then** no test secrets
   file is left in it.

---

### User Story 5 - Two runs never work on the same server at once (Priority: P2)

Staging, prod and shared all live on the same two servers. A run for one waits until a run for
another has finished.

**Why this priority**: Harmless while runs only read, but every later brief relies on it.

**Independent Test**: Start two runs for different production environments close together and confirm
from their times that the second began work only after the first ended.

**Acceptance Scenarios**:

1. **Given** a run working on the production servers, **When** a run for any of `staging`, `prod` or
   `shared` starts, **Then** it waits for the first to end.
2. **Given** a run on the production servers, **When** a run for `uat` or `dev` starts, **Then**
   neither waits for the other.
3. **Given** several runs waiting, **When** one is dropped instead of run, **Then** it is shown as
   cancelled, never as successful.

### Edge Cases

- **dev is stopped** (its normal state, and every night at 22:00 UTC): only running servers are listed,
  so it counts as missing. The message says to start it first, not only that it is missing.
- **No uat server exists** (the normal state): a run that targets it fails, naming it as missing.
- **A credential lost a right**: the cloud may answer with an empty or shorter list instead of an
  error, so a short list is always a failure.
- **A refusal check hits an outage**: "could not connect" does not count as "refused".
- **The access token or a login key is expired or revoked**: the message says which step failed
  (listing, gateway or server login), so the owner knows which credential to look at.
- **Secrets read while a run is going** are not known to GitHub in advance, so GitHub does not hide
  them by itself. They must be hidden before anything else can print them.
- **A file in the secrets folder with an unexpected name** fails the checks, rather than being skipped.
- **A run waiting for approval** holds its place in the queue, so staging waits too. Accepted by the owner on
  2026-12-16, because every run is started by hand today. The owner approves or cancels promptly. Brief 6 must
  solve it before staging deploys by itself.
- **The recovery key is lost** but the environment keys are not: the owner makes a new one and every
  secrets file is re-encrypted. The runbook covers this.
- **An encryption key is exposed**: re-encrypting is not enough, because old versions stay readable in
  public history. Every secret that key could open must be replaced too.

## Requirements *(mandatory)*

### Functional Requirements

**Checks**

- **FR-001**: Every push to any branch and every pull request MUST be checked for formatting, lint and
  valid syntax of everything the repository can run.
- **FR-002**: The checks MUST fail when a secrets file has any readable secret value, when it is not
  encrypted for exactly its own environment's key and the recovery key, or when its name does not
  belong to a known environment.
- **FR-003**: The checks MUST NOT use any credential, so that they work for outside contributors.
- **FR-004**: `main` MUST refuse a merge until the checks pass, for administrators too. Doing this MUST
  end the constitution's remaining Active Exception in the same piece of work.
- **FR-005**: The same checks MUST be runnable on the owner's machine with documented commands.

**Server list and connection test**

- **FR-006**: The server list MUST come from terra's tags at run time, with no server address written
  in this repository.
- **FR-007**: Each credential set MUST look only where its own servers are: production, or uat and dev.
- **FR-008**: The repository MUST state the minimum servers each target expects (`app` and `workers`
  for production). A run MUST fail before contacting any server when one is missing. Extra tagged
  servers MUST be included without an edit.
- **FR-009**: CI MUST reach servers only through the access gateway. No inbound port is opened.
- **FR-010**: The connection test MUST be startable by hand for any environment, log in to every listed
  server for it, change nothing, and report per server whether it was reached.
- **FR-011**: A failure MUST say which server and which step failed: listing, gateway or server login.

**Credentials**

- **FR-012**: The production set MUST be held only by `staging`, `prod` and `shared`, and the other set
  only by `uat` and `dev`. No credential may be stored repository-wide.
- **FR-013**: Only `uat` may accept unmerged branches. `prod` and `shared` MUST wait for the owner's
  approval.
- **FR-014**: A repeatable check MUST show the uat and dev set being refused a production secret, the
  production server list and a production login. It MUST also show that set succeeding on its own
  servers, and MUST NOT count an outage as a refusal.
- **FR-015**: No secret, key or token may appear in a log, summary or command line. This includes
  values read from the vault during a run.

**Encryption keys**

- **FR-016**: `staging`, `prod`, `shared` and `dev` MUST each have their own key, held only by the
  matching environment. `uat` MUST have none.
- **FR-017**: Every secrets file MUST also be readable with one recovery key, kept offline by the owner
  and never stored in GitHub, on a server or in this repository.
- **FR-018**: The owner MUST create all five keys from written instructions. Coding agents MUST NOT see
  any private half.

**Running and documenting**

- **FR-019**: Runs that touch the same server MUST NOT overlap. `staging`, `prod` and `shared` count as
  the same servers.
- **FR-020**: The README MUST say what the repository does, how to run the checks and how to run the
  connection test. The runbook MUST cover a failed connection, replacing a login key, and a lost or
  exposed encryption or recovery key.
- **FR-021**: The build guide MUST stop allowing a database migration that is not backward compatible,
  because the constitution forbids it.
- **FR-022**: `docs/github-settings.md` and `CLAUDE.md` MUST match the finished state. No empty folder
  or placeholder for later briefs may be added.

### Key Entities

- **Environment**: a named target (`staging`, `prod`, `shared`, `uat`, `dev`) with the branches it
  accepts, whether it needs approval, and the credentials it holds.
- **Credential set**: a cloud identity, a server login key and a gateway token that belong together.
  There are two.
- **Server**: something terra built and tagged with its environment and role. pons never creates one.
- **Encryption key**: one per environment that has secrets, plus the recovery key. The public half is
  in the repository; the private half never is.
- **Secrets file**: at most one per environment, readable only with that environment's key or the
  recovery key.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Each deliberate fault (formatting, lint, syntax, readable secret, wrong key, missing
  recovery key, unknown secrets file) fails the checks: 7 of 7. A clean change passes.
- **SC-002**: A pull request with failing checks cannot be merged, tried once with the owner's account.
- **SC-003**: The checks finish within 5 minutes.
- **SC-004**: From each of `staging`, `prod` and `shared`, the connection test reaches both production
  servers and reports zero changes, within 10 minutes of starting work.
- **SC-005**: With dev started, the connection test reaches it with the uat and dev set.
- **SC-006**: A run for a server that does not exist fails and names it, tried with uat absent.
- **SC-007**: The uat and dev set is refused in every attempt on production: the secret, the server
  list, and the login on both servers. Its own equivalents succeed in the same run.
- **SC-008**: From an unmerged branch, four of the five environments refuse to start and only `uat` runs.
- **SC-009**: Of the 16 pairs of environment and encrypted test value, exactly the 4 matching pairs
  open. The recovery key alone opens all 4 values.
- **SC-010**: Two runs on the production servers started within a minute of each other do not overlap.
- **SC-011**: A search of every log this work produces finds no secret, key or token.
- **SC-012**: The monthly cost stays at 0 USD.

## Assumptions

- The two credential sets and the five environments exist and match terra's contract
  (`docs/pons/credentials.md`). Their names and rules were checked on 2026-12-16. The keys stored in
  `staging`, `prod`, `shared` and `dev` have not been used yet, so this work is their first real test.
- The production login refusal is shown at the gateway, where the uat and dev set is stopped first.
  That the production servers also refuse its login key was proved by terra on 2026-12-14 (proof 0011,
  row 13) and cannot be repeated from CI without giving that set a production token.
- A server's identity rests on the authenticated tunnel it is reached through. Pinning each server's
  own key as well would need an edit for every new server. `/speckit-clarify` may revisit this.
- Server names, roles and private addresses may appear in public logs. terra's public repository
  already shows them.
- The accepted risk from brief 1 stands: branch code run on uat could reach dev while dev is running.
  So no git credential that can push may be on dev.
- The owner chooses where the recovery key is kept, with at least one copy off their everyday laptop.
- Starting dev for SC-005 uses terra's own workflow and is the owner's action.

### Out of scope

- Any change on a server, the uat-required check and the scheduled drift check (brief 2).
- Image version and promotion checks, and automatic merging (brief 6).
- Real application secrets: each later brief adds its own.
