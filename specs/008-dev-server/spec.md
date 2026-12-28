# Feature Specification: Dev server — a browser editor and a coding-agent workspace on `dev`, behind Access, with no path to prod

**Feature Branch**: `008-dev-server`

**Created**: 2026-12-27

**Status**: Draft (Q1 and Q2 answered by the owner on 2026-12-27)

**Input**: User description: "Set up our development server so the owner can code from any browser. It offers a full
code editor and a coding-agent workspace at their two existing addresses, both behind our access login and open only to
the owner. Neither listens outside the server itself, and both come back on their own each time the server starts,
because it is stopped by default and every night. It has the languages, tools and editor extensions the owner uses, all
listed in the repository, with limits so that a busy agent cannot freeze the editors. The software that connects the
server to us is never touched. Done means: both addresses ask for the access login and then open the right tool; both
return after a stop and start with no further work; nothing listens publicly; a second run changes nothing; and the
server cannot reach prod or its databases. Starting and stopping the server, monitoring it and backing it up are not
part of this. The cost is zero."

Brief: `brainstorm/09-brainstorm-dev-server.md`. Contract: terra's `docs/pons/dev-role.md`. The problem it solves
(Constitution XI): terra built the dev server and routed its two addresses on 2026-12-14, but nothing is installed
behind them. The owner has nowhere to code from a browser, and nowhere to run coding agents apart from the servers
that carry customers.

## Scope & Impact *(required by the constitution)*

| Item | Value |
|---|---|
| Environments affected | `dev` only: the one server `dev-dev`. `uat`: a rehearsal of the dev setup from the pull request's branch, then destroyed, because the `dev` environment runs from `main` only. `prod`, `staging` and `shared` are not touched. |
| Servers affected | `dev-dev` (1 core, 6 GB, 50 GB; stopped by default and every night at 22:00 UTC until 2026-12-28, non-stop since, terra pull request 117). No production server. |
| Services added or changed | Added: the browser editor (code-server) and the coding-agent workspace (T3 Code) as services on `dev`; key-only SSH logins and security updates at start (Q2); the languages, tools and editor extensions the owner lists; the memory limits; a manual `dev` workflow; runbook entries; a read-only check that `dev` cannot reach prod. Changed: nothing on the production servers; the build guide's dev rows and memory notes. |
| Memory impact | `dev`: the whole 6 GB is the owner's working space, split between the editors and agent work by the limits this spec sets. `app` and `workers`: none. |
| Monthly cost | 0 USD. The server and its routes exist and are free tier; the tools are free and open source. Coding agents' subscriptions or API keys are the owner's own and unchanged by this spec. |
| uat run required | Yes, as a rehearsal: the setup installs packages and services on a server (Constitution III), and the `dev` environment takes runs from `main` only, so the branch is tried on uat first. |
| Linked changes | **terra**: none expected. The addresses, routes, Access apps and network exist (spec 010). If T3 Code's real port is not 3773, terra's route and contract change in a linked PR (brief's open question). **fabrica**: none. |
| Needs the owner | Starting `dev` for each run (terra's `dev` workflow); approving the uat run and the first run on `dev`; opening both addresses in a browser to check the Access login (CI cannot pass it); signing in to the coding agents. |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The owner opens the editor and the agent workspace from any browser (Priority: P1)

The owner starts `dev`, goes to the editor's address, signs in through the Access login, and gets a full code editor
with a terminal. At the workspace's address, after the same login, they get the coding-agent workspace. Nobody else can
open either.

**Why this priority**: this is the whole point: a place to code that needs only a browser.

**Independent Test**: With `dev` started and set up, open each address in a private browser window: the Access login
appears; after it, the right tool opens. Try with another account: refused.

**Acceptance Scenarios**:

1. **Given** `dev` running and set up, **When** the owner opens the editor's address, **Then** the Access login asks
   for them, and after it the code editor opens with a working terminal.
2. **Given** the same, **When** the owner opens the workspace's address, **Then** the Access login asks for them, and
   after it the coding-agent workspace opens.
3. **Given** an account that is not the owner's, or CI's service token, **When** it opens either address, **Then** it
   is refused at the Access login.
4. **Given** either tool, **When** it is reached past the Access login, **Then** it asks for no password set by pons (T3 Code may ask once to pair the browser): the
   Access login is the only one, which is safe only while the tool listens on the server itself (Constitution VI).

---

### User Story 2 - Both come back on their own after every start (Priority: P1)

`dev` is stopped by default and every night at 22:00 UTC. Each time it starts, both tools are back without a pons run
and without the owner doing anything on the server.

**Why this priority**: a tool that needs a pons run after every start would make the server useless most mornings.

**Independent Test**: Stop `dev` with terra's workflow, start it again, and open both addresses: both work, with no
run in between.

**Acceptance Scenarios**:

1. **Given** `dev` set up, **When** it is stopped and started (by hand or by the nightly stop), **Then** both tools
   answer at their addresses within 5 minutes of the start, with no pons run.
2. **Given** a tool that crashes while `dev` runs, **When** a minute passes, **Then** it has started again.
3. **Given** the owner's open files, extensions and settings, **When** `dev` restarts, **Then** they are still there
   (they are on the server's disk). Agents in the middle of a task are stopped, and the runbook says so.

---

### User Story 3 - Nothing listens outside the server, and `dev` cannot reach prod (Priority: P1)

Both tools listen on the server itself only. The tunnel software terra installed is the one way in, and pons never
touches it. From `dev`, prod's servers, its MySQL and its AI database cannot be reached.

**Why this priority**: Constitution IV and VI. `dev` runs coding agents and code from anywhere; it must be a place
where a mistake cannot reach customers.

**Independent Test**: List what listens on `dev`: both tools on the server's own address only. Try to connect from
`dev` to prod's servers, the MySQL and the AI database: no connection. Compare the tunnel software's files and service
before and after a run: unchanged.

**Acceptance Scenarios**:

1. **Given** `dev` set up, **When** its listening sockets are listed, **Then** the two tools listen on the server's own
   address only, and nothing pons installed listens on any other address.
2. **Given** `dev`, **When** it tries to connect to prod's servers, the MySQL or the AI database, **Then** no
   connection is made.
3. **Given** a setup run, **When** it finishes, **Then** the tunnel software's package, configuration, token and service
   are exactly as before; the setup never names them.
4. **Given** `dev`, **When** its files are searched, **Then** it holds no prod, staging or shared secret, age key or
   data (Constitution IV), and no git credential that can push.

---

### User Story 4 - The tools the owner codes with are there, listed in the repository (Priority: P2)

The languages, command-line tools, coding agents and editor extensions the owner uses are installed by the setup from
a list in the repository. Adding one is a change to that list.

**Why this priority**: without the tools the editor is a text box; listing them keeps the server rebuildable from the
repository (Constitution I).

**Independent Test**: After a run, check each listed tool answers with its listed version, and each listed extension
is installed in the editor. Add one to the list, run again: it appears; nothing else changes.

**Acceptance Scenarios**:

1. **Given** the list in the repository, **When** the setup runs, **Then** each listed language, tool, agent and
   extension is installed at its listed version, where a version is listed.
2. **Given** an extension on the list, **When** it is installed, **Then** it comes from the open extension registry the
   editor uses; an extension that exists only in Microsoft's marketplace is refused by the checks with that reason.
3. **Given** something the owner installed by hand on `dev`, **When** the setup runs, **Then** it is left alone:
   `dev` is a workspace, and only what the list names is the setup's (see Assumptions).
4. **Given** the coding agents, **When** the owner first opens them, **Then** they ask for the owner's own sign-in;
   the owner places those credentials by hand (Q1).

---

### User Story 5 - A busy agent cannot freeze the editors (Priority: P2)

Agent work (agents and the builds and tests they run) has a memory ceiling that leaves room for the two editors. When
agent work hits its ceiling, it is slowed or stopped; the editors keep answering.

**Why this priority**: the server has 6 GB and one core; one runaway build would otherwise make both tools stop
answering, with no way back in but a restart.

**Independent Test**: Make agent work use all the memory it is allowed (a stand-in that allocates without limit, run
the way an agent's commands run). The editor and the workspace keep answering; the stand-in is stopped at its ceiling.

**Acceptance Scenarios**:

1. **Given** agent work using all the memory it may, **When** the owner types in the editor and switches files,
   **Then** the editor answers within 2 seconds.
2. **Given** agent work that goes past its ceiling, **When** it does, **Then** the system stops that work, not an
   editor, and the runbook says how to see that it happened.
3. **Given** the limits, **When** they are set, **Then** they are numbers in the repository, and together they fit the
   server's memory with room left for the operating system.

---

### User Story 6 - The setup is described by the repository and stays that way (Priority: P2)

The setup runs by hand from a workflow while `dev` runs. A second run changes nothing. The owner's work on the server
is never deleted by a run.

**Why this priority**: Constitution I. `dev` is stopped most of the time, so it is not in the daily comparison; a
repeat run is how it is checked.

**Independent Test**: Run the setup twice: the second run reports no changes and restarts nothing. Check that the
owner's workspace folders and agent sign-ins are untouched by both runs.

**Acceptance Scenarios**:

1. **Given** `dev` set up, **When** the same run is repeated, **Then** it reports no changes and restarts nothing.
2. **Given** a run, **When** `dev` is stopped, **Then** the run fails at once and says to start it with terra's `dev`
   workflow.
3. **Given** the owner's workspace, settings and sign-ins, **When** any run happens, **Then** none of them is deleted
   or overwritten.
4. **Given** the run's logs and summary, **When** they are read (they are public), **Then** they show no credential.

---

### Edge Cases

- **The nightly stop at 22:00 UTC** is a soft shutdown: saved files survive, unsaved editor changes may be lost, and
  agents mid-task are killed. The runbook says so and says to commit or save before 22:00.
- **Work not pushed is not backed up**: `dev` is not backed up (out of scope), and it cannot push. The runbook says how
  finished work leaves `dev` (see Assumptions) and that anything left only on `dev` can be lost if terra replaces the server.
- **A uat run from a branch can reach `dev`** while it runs, because uat and `dev` share a credential set (brief 1's
  accepted risk). So `dev` holds no credential that leads to `main` or production: no push credential, no prod secret.
- **The editor's address is reached but the tool is down**: the Access login passes and the tunnel answers with an
  error page; the tool restarts itself within a minute (US2).
- **T3 Code's port is not 3773**: the setup uses the real port and terra's route changes with it in a linked PR,
  before the setup is merged.
- **An extension the owner wants is not in the open registry**: the checks refuse it, naming it; the owner chooses
  another or installs it by hand from a file, outside the list.
- **The disk fills** (50 GB, cannot grow free): agent caches and build output are the likely cause; the runbook says how
  to see what is large and what is safe to clear. The setup does not delete the owner's files.
- **Security updates**: `dev` is off at the production servers' update and reboot times, so it installs them when it
  starts and never reboots for them; the nightly stop restarts it (Q2). Since 2026-12-28 `dev` runs non-stop and
  reboots at 03:00 UTC on a day an update needs it (FR-015 as amended).
- **terra replaces `dev`** (a new disk): one setup run brings back everything on the list; the owner's work, sign-ins
  and hand-installed tools are gone.

## Requirements *(mandatory)*

### Functional Requirements

**The two tools**

- **FR-001**: `dev` MUST run the browser code editor (code-server) for the owner's user, answering at
  `vscode.appliedintelligent.com` through terra's route, with a working terminal.
- **FR-002**: `dev` MUST run the coding-agent workspace (T3 Code) for the owner's user, answering at
  `code.appliedintelligent.com` through terra's route.
- **FR-003**: Each tool MUST listen on the server's own loopback address only, on the port terra's route names. Neither
  needs a password set by pons while it does; T3 Code's own one-time device pairing is allowed (research R3). Each tool's
  own ways of being reached from elsewhere (T3 Code's relay, LAN pairing) MUST be switched off. If a tool ever needed
  another address, it would need its own login first (Constitution VI).
- **FR-004**: Both tools MUST start at every boot of `dev` and restart by themselves after a crash, with no pons run.
- **FR-005**: Each tool's version MUST be pinned in the repository, and installed from its publisher's release for
  arm64, checked against a pinned checksum.

**Tools, agents and extensions**

- **FR-006**: The languages, command-line tools, coding agents and editor extensions MUST be installed from one list in
  the repository, each with a version where its source allows one. Adding or removing one MUST be a change to the
  list only.
- **FR-007**: Editor extensions MUST come from the open extension registry the editor uses; the checks MUST refuse an
  extension entry that is not pinned to a version, and the setup MUST fail, naming the extension, when the registry does
  not have it.
- **FR-008**: The setup MUST NOT remove anything it did not install: the owner's own installs, files and settings are
  left alone.

**Limits**

- **FR-009**: Agent work, meaning the agents and the processes they start, and the terminals in the editor, MUST have
  a memory ceiling set in the repository. Reaching it MUST stop or slow that work, never an editor.
- **FR-010**: The two editors MUST keep memory reserved for themselves, so they answer while agent work is at its
  ceiling. The limits together MUST leave room for the operating system and the tunnel software.

**Isolation and secrets**

- **FR-011**: The setup MUST NOT install, change, restart or read the tunnel software's package, configuration, token
  or service on `dev` (Constitution VI, terra's contract).
- **FR-012**: `dev` MUST NOT hold any prod, staging or shared secret, age key or data (Constitution IV), and MUST NOT
  hold a git credential that can push, whoever puts it there (terra `docs/pons/credentials.md`).
- **FR-013**: The coding agents' credentials and the read-only git credential MUST be placed by the owner by hand, after
  the first run (Q1). No run MAY write, read, print or remove them, and the repository MUST hold no secret for `dev`.
  No credential MAY appear in a run log, preview, job summary or command line (Constitution V).

**Server base on `dev`**

- **FR-014**: `dev` MUST accept SSH logins by key only, keeping the owner's key and CI's `pons-ci-uat-dev` key, as the
  production servers do (Q2).
- **FR-015**: `dev` MUST install security updates by itself, and reboot by itself for one that needs it at
  `dev_reboot_time` (03:00 UTC). Amended 2026-12-28 by the owner: terra removed the nightly stop that restarted `dev`
  (its pull request 117), so the first rule, never to reboot by itself, would have kept a new kernel from ever running. The setup MUST NOT install the host firewall or Docker on `dev`.
- **FR-016**: A check MUST prove, while `dev` runs, that `dev` cannot connect to prod's servers, the MySQL or the AI
  database. It MUST be read-only.

**Runs**

- **FR-017**: The setup MUST run from a workflow started by hand, from `main`, in the `dev` environment, through the
  run queue for `dev`, with a preview first. It MUST fail at once, naming terra's `dev` workflow, when `dev` is not
  running.
- **FR-018**: A second run MUST report no changes and restart nothing (Constitution I). The setup MUST be rehearsed on a
  uat server from the pull request's branch before merge (Constitution III).
- **FR-019**: The production setup (`server` and the playbooks for `app` and `workers`) MUST still refuse `dev`, and the
  dev setup MUST refuse every server that is not `dev` or the uat rehearsal.

**Docs**

- **FR-020**: `docs/runbook.md` MUST have entries for: starting `dev` and running the setup; a tool that does not
  answer; agent work stopped at its ceiling; the disk filling; the nightly stop and unsaved work; how finished work
  leaves `dev`; and adding a tool or extension to the list. `dev` is exempt from metrics, logs and alert rules
  (Constitution IX), so the runbook is its only watch.
- **FR-021**: The build guide, `README.md` and `CLAUDE.md` MUST match the finished state.

**Proof**

- **FR-022**: The proof MUST record, each with its run and result: both addresses asking for the Access login and then
  opening the right tool (checked by the owner in a browser); both tools back after a stop and start with no run;
  what listens on `dev`; the tunnel software unchanged by the runs; `dev` refused by prod's servers, the MySQL and the
  AI database; agent work at its ceiling with the editors still answering; each listed tool and extension present; and
  a second run changing nothing.

### Key Entities

- **Dev setup**: what pons installs on `dev`: the two tools, the tool list, the limits; run by hand while `dev` runs.
- **Tool list**: the languages, command-line tools, coding agents and editor extensions, each with a version where its
  source allows one.
- **Limits**: the memory reserved for the editors and the ceiling for agent work.
- **Owner's workspace**: the owner's folders, editor settings, agent sign-ins and anything installed by hand; never
  touched by a run.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Both addresses, opened in a private window, show the Access login and then the right tool: 2 of 2. With
  another account or CI's token: 0 of 2 open.
- **SC-002**: After a stop and a start of `dev`, both tools answer within 5 minutes with no pons run: 2 of 2.
- **SC-003**: Things pons installed that listen on an address other than the server's own: 0. Connections from `dev` to
  prod's servers, the MySQL and the AI database: 0 succeed.
- **SC-004**: With agent work at its memory ceiling, the editor answers keystrokes and file switches within 2 seconds,
  and neither editor is stopped.
- **SC-005**: A second run reports 0 changes and restarts 0 services.
- **SC-006**: Every listed tool and extension is present after a run: all of them.
- **SC-007**: The tunnel software's package, configuration and service are the same before and after every run: 0
  differences.
- **SC-008**: A search of every run log, preview and summary of this work finds no credential.
- **SC-009**: The monthly cost stays 0 USD.

## Assumptions

- **The tool list to start with**: Node.js LTS, git, Python 3, and the coding agents' command-line tools the workspace
  uses (Claude Code and Codex), plus a short list of editor extensions. The owner edits the list in the pull request;
  this is a default, not a decision.
- **The owner's user is `ubuntu`**, as terra's contract says. The tools run as that user, not as root.
- **Hand installs are allowed**: `dev` is a workspace, so the setup checks only what its list names and leaves the
  rest. This is a deliberate difference from the production servers, where a hand change is drift. `dev` is not in the
  daily comparison because it is stopped most of the time; the repeat run is its check.
- **Finished work leaves `dev` without a push from `dev`**: the owner fetches commits from `dev` over SSH from the
  laptop and pushes from there, as the brief suggests. The runbook shows the commands. The owner can change this.
- **Limits to start with**: about 1.5 GB reserved for the two editors together, and agent work capped at about 3.5 GB,
  leaving about 1 GB for the operating system and the tunnel software. Planning sets the numbers.
- **T3 Code's port** is 3773, as terra assumes, until planning confirms it (brief's open question).
- **Access**: terra's Access apps already limit both addresses to the owner's email; pons does not change them. The
  browser check is the owner's, because CI's service token cannot pass those apps.
- **The rehearsal on uat** uses only the tool list and the two tools, with no credential of the owner's; uat is
  destroyed after.

The owner answered the brief's open questions on 2026-12-27:

- **Q1 — how the coding agents' credentials and a read-only git credential reach `dev`**: the owner places them by
  hand after the first setup run: signs in to the coding agents in `dev`'s terminal and adds a read-only git token.
  The repository holds no secret for `dev`, and no run writes or reads these credentials; the runbook shows the steps.
  Chosen over pons placing them from `secrets/dev.sops.yaml` (one more secrets file, and subscription sign-ins do not
  fit a file) and over a mix.
- **Q2 — what of the production server base `dev` gets**: key-only SSH logins, and security updates installed when
  `dev` starts, with no automatic reboot (the nightly stop restarts it). No host firewall, because nothing listens
  outside the server and terra's network already closes it, and no Docker. Chosen over the same plus Docker, and over
  none.

### Dependencies

- Brief 1: the uat-and-dev credential set and the `dev` GitHub environment.
- terra: the server, its two routes and Access apps, and the `dev` workflow that starts and stops it (spec 010).

### Out of scope

- Starting and stopping `dev` (terra's `dev` workflow and its nightly stop).
- Monitoring `dev`, alerts and logs (Constitution IX exempts it: no path to prod's monitoring).
- Backing up `dev` or the owner's work on it.
- Changing the Access apps, routes or tunnel (terra).
- Anything on the production servers.
