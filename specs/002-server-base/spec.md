# Feature Specification: Server Base — production servers safe, ready and rebuilt from the repository

**Feature Branch**: `002-server-base`

**Created**: 2026-12-16

**Status**: Draft

**Input**: User description: "Prepare our two production servers to run services safely, entirely from
the repository. Each server allows only key-based logins, installs security updates by itself within a
set reboot window, keeps its logs and time under control, has swap space, and can run containers. A host
firewall drops unexpected traffic but can never cut the administrative access that arrives through our
tunnel. The app server answers our main and staging site names with a holding page, reachable only
through the tunnel. The tunnel's own software may be upgraded, but its configuration is never touched.
Any server-level change must first pass on a throwaway test server, from the same commit, before it can
be merged; it then goes to production one server at a time. A scheduled dry run reports any difference
between the repository and the servers. Done means: a test-server run and the production runs pass, a
second run changes nothing, both site names show the holding page, administrative access survives a
reboot, and no service listens on a public address. The cost is zero."

## Scope & Impact *(required by the constitution)*

| Item | Value |
|---|---|
| Environments affected | `prod` and `uat`. `staging` and `shared` live on the same two servers, so they get the same base; nothing is deployed to them. `dev` is not touched. |
| Servers affected | `app` and `workers`, changed for the first time. `uat`, created by terra for each test and destroyed after it. |
| Services added or changed | Added: a container runtime on every server, and a local web proxy with a holding page on `app`. Changed: login rules, updates, logs, time, swap and firewall. The tunnel software may be upgraded; its configuration is not changed. |
| Memory impact | No new line in the memory budget. Everything must fit the share already set aside for the system: 0.5 GB on `app` and 0.4 GB on `workers`. It is measured, and the budget is corrected if it does not fit. Swap adds 2 GB of disk use per server. |
| Monthly cost | 0 USD. The test server fits the free allowance and workflow minutes are free on a public repository. |
| uat run required | Yes, for this work and for every later server-level change. |
| Linked changes | terra, afterwards: switch on the outside monitors of both site names (its runbook `site-down`), and close row 20 of its proof 0011 with the first run on uat. terra, for one test: a branch that opens the test server's emergency access to the owner's address (SC-006). No fabrica change. |
| Needs the owner | Creating and destroying uat; approving each production run and reboot; making the test-server check required in GitHub; opening the emergency session in SC-006. |
| Exception to record | Constitution IX asks for metrics, logs and an alert for every service. Monitoring arrives in brief 3, so this work records an Active Exception that ends with brief 3. |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A server-level change is proven before it can be merged (Priority: P1)

Someone proposes a change to how servers are set up. It cannot be merged until the same commit has
passed on a throwaway test server, where a mistake harms nobody.

**Why this priority**: A wrong login or firewall setting removes the only everyday way in. This story
comes first because the production servers must not be changed for the first time without it.

**Independent Test**: Open a pull request with a server-level change and confirm it cannot be merged.
Run it on uat and confirm it can. Push another commit and confirm it is blocked again.

**Acceptance Scenarios**:

1. **Given** a pull request with a server-level change and no test run, **When** anyone tries to merge
   it, the owner included, **Then** GitHub refuses and the message says how to run the test.
2. **Given** a fresh test server, **When** the test run passes from the pull request's newest commit,
   **Then** that pull request can be merged.
3. **Given** a commit that passed, **When** another commit is pushed, **Then** merging is refused until
   the new commit passes too.
4. **Given** a test run that fails at any step, **When** it ends, **Then** the commit does not count as tested.
5. **Given** a pull request with no server-level change, **When** its other checks pass, **Then** it can
   be merged without a test server.

---

### User Story 2 - The production servers are set up from the repository (Priority: P1)

The owner starts a production run from `main`, sees what would change, and approves it. `app` is set up
first. `workers` follows only if `app` came through healthy. Afterwards both servers are safe to build on.

**Why this priority**: Every later brief installs something on these servers.

**Independent Test**: Run it on production, then run it again and confirm that nothing changes. Check
each setting on both servers against the repository.

**Acceptance Scenarios**:

1. **Given** a merged change, **When** the owner starts a production run, **Then** a preview of the
   changes to both servers is shown before the owner is asked to approve, and nothing has changed yet.
2. **Given** an approved run, **When** `app` fails at any point, **Then** `workers` is not touched.
3. **Given** a finished run, **When** the same run is started again, **Then** it reports no changes on
   either server.
4. **Given** a server terra has rebuilt from nothing, **When** the same run is started, **Then** the
   server reaches the same state with no step done by hand.
5. **Given** a set-up server, **When** someone tries a password login or a login as root, **Then** it is refused.
6. **Given** a security update that needs a reboot, **When** that server's window comes, **Then** it
   reboots by itself, the other server stays up, and no reboot happens outside the window.

---

### User Story 3 - Administrative access is never lost (Priority: P1)

Whatever the firewall, login or tunnel-software change, the owner and CI can still log in through the
tunnel afterwards, also after a reboot. The emergency way in, which does not use the tunnel, keeps
working too.

**Why this priority**: A lockout stops every deployment and can only be repaired through the emergency
path. If the firewall blocked that path as well, the server would have to be rebuilt.

**Independent Test**: On uat, apply everything, reboot, and log in through the tunnel. Then log in
through the emergency path. Repeat the reboot and the tunnel login on each production server.

**Acceptance Scenarios**:

1. **Given** a run that changed login, firewall or tunnel software, **When** it finishes on a server,
   **Then** a new login through the tunnel has succeeded, not only the connection already open.
2. **Given** that new login fails, **When** the run ends, **Then** it is reported as failed and no other
   server is changed.
3. **Given** a set-up server, **When** it reboots, **Then** login through the tunnel works again within
   5 minutes with no action on the server.
4. **Given** the tunnel is down, **When** the owner opens terra's emergency access, **Then** the firewall
   lets that login through.
5. **Given** a newer version of the tunnel software, **When** it is upgraded, **Then** its configuration,
   token and service definition are the same as before, and the tunnel reconnects before the next server
   is upgraded.

---

### User Story 4 - Both site names answer with a holding page (Priority: P2)

A visitor to `appliedintelligent.com` or `staging.appliedintelligent.com` sees a simple holding page
instead of an error.

**Why this priority**: It proves the whole path from the internet to a server, which every API will use.
It also lets terra switch on its outside monitors.

**Independent Test**: Open both names in a browser from outside, then try to reach the page on the
server's own network address and confirm that it does not answer.

**Acceptance Scenarios**:

1. **Given** `app` is set up, **When** a visitor opens either name, **Then** the holding page appears with
   a success status.
2. **Given** another address that reaches `app` but has no service yet, such as `auth`, **When** it is
   opened, **Then** the answer is "not found" and not the holding page.
3. **Given** the page works through the tunnel, **When** another machine on the private network asks
   `app` for it directly, **Then** there is no answer.

---

### User Story 5 - Differences are noticed without anyone looking (Priority: P2)

Every day a dry run compares the production servers with the repository. If they differ, the owner is
told, and nothing is changed.

**Why this priority**: It keeps the repository the truth. It has value only once the servers are set up.

**Independent Test**: Create a harmless difference on purpose, let the scheduled run find it and check
that the owner is notified. Undo it and confirm that the next run is clean.

**Acceptance Scenarios**:

1. **Given** servers that match the repository, **When** the scheduled run ends, **Then** it passes and
   notifies nobody.
2. **Given** a setting that differs on one server, **When** the scheduled run ends, **Then** it fails,
   names the server and the setting, notifies the owner, and leaves the setting as it was.
3. **Given** a difference already reported, **When** the next run finds it again, **Then** it is added to
   the same report and does not open a second one.
4. **Given** a server that cannot be reached, **When** the scheduled run ends, **Then** that is reported
   too. It never counts as "no difference".

### Edge Cases

- **The run cuts its own connection**: upgrading the tunnel software or changing the firewall can drop the
  connection the run is using. The step must still finish on the server, and the run must reconnect.
- **The server image brings its own firewall rules**: only the repository's rules may be in force
  afterwards, also after a reboot.
- **Changing the firewall while containers run** must not cut the containers' own networking.
- **A container publishes a port without thinking**: container runtimes can bypass a host firewall, so the
  default must be that such a port is reachable from the server itself only.
- **The preview on an empty server**: it must work when nothing has been installed yet.
- **The package lock is held** by the server's own updates when a run starts: the run waits instead of failing.
- **The reboot window meets a run in progress**: an automatic reboot during a run makes the run fail
  visibly; running it again finishes the work.
- **A merged change waits for its production run**: the dry run reports it as a difference, which is
  correct. The owner starts the production run the same day.
- **A `prod` or `shared` run waits for approval**: the dry run waits behind it in the queue (known from
  spec 001) and may be late. It must not be lost or shown as successful.
- **No activity for 60 days**: GitHub switches scheduled workflows off. The runbook says how to notice and
  switch it on again.
- **uat is destroyed during a run** (terra does so after 3 hours): the run fails, and the commit does not
  count as tested.
- **Two server-level pull requests are open**: after the first is merged, the second was tested without
  it. See FR-004.
- **An urgent fix**: there is no way around the test server. Undoing a change is a pull request like any other.
- **A pull request from an outside contributor's copy** gets no credentials and cannot run on uat. The
  owner moves the change to a branch here first.

## Requirements *(mandatory)*

### Functional Requirements

**Testing before merge**

- **FR-001**: The repository MUST keep one list of what counts as server-level: logins, updates, logs, time,
  swap, container runtime, firewall, web proxy, tunnel-software version, and what runs them.
- **FR-002**: A pull request that touches that list MUST NOT be mergeable, for administrators too, until a
  test run on uat has passed from its newest commit. Other pull requests MUST NOT need one.
- **FR-003**: A test run MUST count as passed only if, on a newly created server, the setup succeeds, a
  second run changes nothing, the server survives a reboot, and every check in FR-025 passes after it.
- **FR-004**: A test run MUST count only if its commit contains every server-level change that is on `main`
  when the run starts.
- **FR-005**: uat MUST receive everything `app` and `workers` receive, so that one test covers both.

**Production runs**

- **FR-006**: Production runs MUST start by hand, from `main` only, and need the owner's approval.
- **FR-007**: The owner MUST see a preview of the changes to both servers before approving.
- **FR-008**: `app` MUST be changed and checked before `workers` is touched. Any failure MUST stop the run.
- **FR-009**: A second run on an unchanged server MUST report no changes.
- **FR-010**: The owner MUST be able to ask for a reboot as part of a run, one server at a time. The run
  MUST check the first server as in FR-025 before rebooting the second.
- **FR-011**: The setup MUST refuse to run against `dev`.

**Logins**

- **FR-012**: Servers MUST accept key-based logins only, and never a login as root.
- **FR-013**: The accepted login keys MUST be listed in the repository (public halves only), separately for
  the production servers and uat. A key that is not listed MUST be removed. The owner's key and CI's key
  for that set MUST always be present, and a list without them MUST be refused.

**Updates, logs, time and swap**

- **FR-014**: Security updates of the operating system MUST install by themselves every day. If one needs a
  reboot, it MUST happen within the server's window: `app` from 04:00 and `workers` from 04:30 UTC, each
  finished within 30 minutes. This avoids the nightly backups (02:00 UTC), the database maintenance (Sunday
  05:00 UTC), and both servers being down together.
- **FR-015**: Automatic updates MUST NOT upgrade the tunnel software, the container runtime or the web
  proxy. Their versions MUST be set in the repository and change only through FR-002.
- **FR-016**: System logs MUST be limited to 500 MB per server and each container's logs to 30 MB.
- **FR-017**: Server clocks MUST be synchronised automatically, and use UTC.
- **FR-018**: Each server MUST have 2 GB of swap that is still there after a reboot.

**Containers and network**

- **FR-019**: Each server MUST be able to run containers, also after a reboot.
- **FR-020**: The firewall MUST drop all incoming traffic that is not explicitly allowed. It MUST always
  allow traffic inside the server itself, which carries tunnel logins, and administrative logins from the
  private network, which carry terra's emergency access. A change that lacks either MUST be refused before
  it is applied.
- **FR-021**: Only administrative login may listen beyond the server itself. Every other service MUST be
  reachable from that server itself only. Services that came with the server and listen beyond it MUST be
  switched off.
- **FR-022**: A container that publishes a port without naming an address MUST be reachable from the server
  itself only.
- **FR-023**: `app` MUST answer both site names with a holding page and a success status, reachable only
  through the tunnel. Any other name MUST get "not found". The page MUST hold no tracking, form or personal data.
- **FR-024**: The tunnel software MUST be upgradable to the version set in the repository, one server at a
  time. A newer version, which a rebuilt server may arrive with, MUST be left alone and never downgraded,
  except on uat to rehearse an upgrade. Its configuration, token and service definition MUST NOT be changed,
  and the token MUST NOT be read.
- **FR-033**: A container MUST NOT be able to use the server's own cloud identity, because that identity can
  read the server's tunnel token (found while planning, research.md R4).

**Checks and differences**

- **FR-025**: After changing a server, a run MUST check it: a new login through the tunnel, the firewall in
  force, nothing listening that FR-021 forbids, containers able to run, and on `app` and uat the holding page.
- **FR-026**: A dry run MUST compare both production servers with the repository every day, outside the
  backup and reboot hours. It MUST start without the owner's approval and MUST NOT change anything.
- **FR-027**: A difference, or a dry run that could not finish, MUST open one report that notifies the owner
  by email. Later findings MUST be added to the open report. The report MUST name the server and the settings.
- **FR-028**: An installed security update MUST NOT count as a difference.
- **FR-029**: No secret may appear in a preview, report or log. All of them are public.

**Documents**

- **FR-030**: The runbook MUST cover: a server that cannot be reached after a change, a reported difference,
  a failed update or reboot, the site not answering, upgrading the tunnel software, and replacing a login
  key through the repository.
- **FR-031**: The monitoring exception MUST be recorded in the constitution, with its reason and its end (brief 3).
- **FR-032**: The memory budget, `docs/github-settings.md`, the README and `CLAUDE.md` MUST match the
  finished state. No part may be added only for later briefs.

### Key Entities

- **Server**: a machine terra built and tagged with its environment and role. `app` gets the base and the
  web proxy, `workers` the base, and uat everything.
- **Server-level change**: a change to anything on the list in FR-001.
- **Test run**: a run on uat, tied to one commit, that passed or failed.
- **Reboot window**: the daily time in which one server may reboot by itself.
- **Login key list**: the public keys each set of servers accepts, and whose they are.
- **Difference report**: the open record of where servers and repository disagree.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A server-level pull request is refused before its test run and after a new commit, tried with
  the owner's account, and accepted after a passing run: 3 of 3.
- **SC-002**: A newly created test server is fully set up, run a second time, rebooted and checked within
  45 minutes, with no manual step.
- **SC-003**: The second run reports 0 changes on uat, `app` and `workers`.
- **SC-004**: After a reboot, login through the tunnel works within 5 minutes on uat, `app` and `workers`.
- **SC-005**: Password logins and root logins are refused on all three servers.
- **SC-006**: With all firewall rules in force on uat, the owner logs in once through terra's emergency
  access, without the tunnel.
- **SC-007**: Both site names show the holding page from outside on 10 of 10 tries each.
- **SC-008**: On `app` and `workers`, nothing but administrative login listens beyond the server itself, and
  neither server has a public address.
- **SC-009**: On uat, a test container that publishes a port without naming an address can be reached from
  the server itself and not on its network address, and it cannot reach the server's cloud identity. The
  container is then removed.
- **SC-010**: One deliberate difference on production is reported to the owner by the next scheduled run and
  is still there afterwards. Once undone, the following run is clean.
- **SC-011**: A deliberate failure on the first server of a run leaves the second unchanged.
- **SC-012**: A tunnel-software upgrade leaves its configuration files unchanged, and logins work afterwards.
- **SC-013**: System use stays within the budget's share, 0.5 GB on `app` and 0.4 GB on `workers`, measured
  a day after setup.
- **SC-014**: A search of every log and report this work produces finds no secret, key or token.
- **SC-015**: The monthly cost stays at 0 USD.

## Assumptions

Brief 2 left four questions open. These are the answers this spec uses; `/speckit-clarify` may change them.

- **Credentials of the dry run**: it uses the `staging` environment, which already holds the production
  servers' credentials, accepts only `main` and needs no approval. This gives nobody access they lack today.
- **Reboot window**: the times in FR-014.
- **Monitoring**: an exception until brief 3. Until then, terra's alarms report a server or tunnel that is down.
- **Reaching the owner**: a GitHub issue plus a failed run, as terra's drift check does. GitHub emails the
  owner. The issue is public, so it names settings and shows no secret.

Others:

- "No service listens on a public address" is read strictly, because the servers have no public address at
  all: see FR-021.
- The dry run finds differences only in what the repository describes. Something extra installed by hand is
  noticed only if it listens on the network, adds a login key or changes a described setting.
- Public login keys and the names in them may be shown; terra's public repository already has them.
- The container runtime, web proxy and tunnel software get no automatic security updates. The owner upgrades
  them by pull request; nothing in this work announces new versions.
- The owner is the only person who merges, so the test-server check guards against mistakes. It is not meant
  to stop someone with write access who forges a result.
- The deliberate difference in SC-010 is made and undone by the owner, or with the owner's approval for it.
- uat cannot receive traffic for the site names, so its holding page is checked from the server itself.

### Dependencies

- Brief 1 is finished: CI reaches the servers, runs on the same server queue up, and `main` requires the checks.
- terra's `uat` workflow creates and destroys the test server.

### Out of scope

- Metrics, log collection and alerts (brief 3); the image registry login (brief 7); the dev server (brief 11).
- Any API, database or shared service, and the real sites.
- Solving the queue that an unapproved production run blocks (brief 7).
