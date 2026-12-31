# Feature Specification: Hosted Sites — any website or API online at a subdomain of our domains, from one entry in one file

**Feature Branch**: `009-hosted-sites`

**Created**: 2026-12-30

**Status**: Draft (Q1 and Q2 answered by the owner on 2026-12-30)

**Input**: User description: "Let the owner put any website or API online at a subdomain of one of our domains on
Cloudflare by adding one entry in one file. An entry starts from a Docker image link or from a git repository, and says
whether the site is static files, served by our static site host, or a program, run on the app server. A workflow takes
the link and the subdomain, pins exactly what was given, and opens the pull request; merging it puts the site online.
Static files are taken out of the image, or built from the source without Docker, and published to the static site
host, so nothing runs on our servers. A program given as an image must have an Arm build; a program given as source, or
an image with no Arm build whose source is known, is built for Arm by the application repository's CI and stored in our
registry, since programs built for another processor cannot be converted. Each program runs on the app server as its own
container with a memory limit, a health check, its own network and no secrets or database access unless its entry asks
for them, and is watched like every other container. Removing the entry removes the site. Done means: one site of each
kind (static from an image, static from source, a program from an image, a program from source) answers at its
subdomain over HTTPS; the static ones run nothing on our servers; an image with no Arm build and no known source is
refused with the reason; an unknown subdomain gets a not-found page; a program over its memory limit is restarted
without affecting the other containers; removing an entry removes its site and route; and a second run changes nothing.
Adding a domain to Cloudflare and sites only the team may open are not part of this. The cost is zero."

Brief: `brainstorm/09-brainstorm-hosted-sites.md`, with the owner's decisions of 2026-12-29. Contract: terra's
`docs/pons/hosted-sites.md` (its spec 017), called P1 to P6 below. The problem it solves (Constitution XI): putting one
site online that is not a fabrica product takes changes in three repositories today, so it does not happen, or happens
by hand.

## Scope & Impact *(required by the constitution)*

| Item | Value |
|---|---|
| Environments affected | Production only. Hosted sites are third-party software and have no staging copy (Constitution II). `uat`: a rehearsal of the server-level changes, then destroyed. `staging`, `shared` and `dev` are not touched. |
| Servers affected | `app`: the hosted programs and their routes. `workers`: only the alert rules for them. Static sites run no container on either; the proxy on `app` forwards their addresses. |
| Services added or changed | Added: the sites file, the workflow that prepares an entry, the deploy of hosted sites, one container per hosted program, alerts and runbook entries. Changed: the web proxy (routes for hosted sites, a not-found page for unknown names), the host firewall (what hosted programs may reach), the daily comparison (`drift`) and the build guide's memory budget. |
| Memory impact | `app`: at most 1 GB for all hosted programs together, at most 512 MB each. The planned total goes from about 4.1 GB to about 5.1 GB of 6 GB, which is the constitution's 85% ceiling with nothing to spare: any later growth on `app` must take from this share or record a decision. While one program is updated, both its versions run, so for a few minutes up to 512 MB more is planned (about 5.6 GB, 93%): a temporary excess that the plan must record as a decision under Constitution VIII. `workers`: none. |
| Monthly cost | 0 USD. Routes, certificates, the static site host's free plan, the registry's free allowance and CI are used within their free limits. |
| uat run required | Yes, for the web proxy and host firewall changes (Constitution III), with a hosted program from a public image. uat has no login to our registry, so programs built by us are proven in production. |
| Linked changes | **terra**: spec 017 (wildcard route, `fabrica/sites`) applied on 2026-12-30, with its proofs still being recorded; its image clean-up learns to read the sites file (P5). For static sites (Q1): its contract P6 and constitution change, and its Pages credential is made available to fabrica's sites workflow. **fabrica**: a sites workflow that builds and publishes; fabrica has no CI at all yet. **Constitutions**: static site projects made by fabrica's workflow (Q1: terra, fabrica and pons), and a merged sites file deploying to production by itself (Q2: pons, III). |
| Needs the owner | Approving the uat run, the first production run, each drill and the constitution amendments; placing the credential that starts fabrica's workflow; merging each site's pull request. |

## Clarifications

### Session 2026-12-30

- Q: Can a site's entry pass plain, non-secret settings to its program? → A: Yes. They are public in the repository, and
  the checks refuse any whose name or value looks like a secret.
- Q: May software we didn't write be hosted on `appliedintelligent.com`, which also carries our sign-in and product
  addresses? → A: Yes, with a warning in the pull request of every site on that domain, whoever wrote it; the owner
  decides by merging.
- Q: When an update to a program that is already online never becomes healthy, should the old version keep serving
  visitors? → A: Yes. The new version starts beside the old one and takes over only once healthy; a failed one is
  removed and the deploy is reported as failed.
- Q: When an image has a critical known vulnerability that already has a fix, can the owner put it online anyway? → A:
  Yes, per finding: the entry names the exact vulnerability and a reason, for that image only. Any other is refused.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Put a program online from an image link (Priority: P1)

The owner finds a published image of a program, starts the workflow with its link and a subdomain, and gets a pull
request with the entry filled in and the exact image pinned. They merge it, and the program answers at its address.

**Why this priority**: It is the smallest complete slice: it needs nothing from fabrica and proves the file, the
workflow, the route and the isolation that the other kinds reuse.

**Independent Test**: Start the workflow with a public image that has an Arm build and an unused subdomain. Merge the
pull request it prepares. The address answers over HTTPS with the program's page.

**Acceptance Scenarios**:

1. **Given** a public image with an Arm build and an unused subdomain, **When** the owner starts the workflow, **Then**
   a pull request adds one entry, naming the image by its exact fingerprint, and changes nothing else.
2. **Given** that pull request merged, **When** the deploy finishes, **Then** the program answers at its subdomain over
   HTTPS with a valid certificate, and it was healthy before the deploy counted as done.
3. **Given** the image's publisher moves the label to a new version, **When** any later deploy runs, **Then** the site
   still runs the pinned one.
4. **Given** a program online, **When** the owner starts the workflow again with a newer version for the same site,
   **Then** the pull request changes that entry only, and reverting it brings the earlier version back.
5. **Given** a program online, **When** an update that never becomes healthy is merged, **Then** the old version keeps
   answering throughout, and the deploy is reported as failed.

---

### User Story 2 - A hosted program cannot harm anything else on the server (Priority: P1)

A hosted program is software we did not write, running beside our products. It stays inside its memory and processor
share, reaches the internet but nothing of ours, and holds no secret.

**Why this priority**: The app server carries every product's API. Without this, story 1 must not go live.

**Independent Test**: Run a stand-in program that uses memory without limit and tries to connect to our databases,
caches, servers and other containers. It is restarted at its limit, nothing else restarts, and every connection fails.

**Acceptance Scenarios**:

1. **Given** a program that goes past its memory limit, **When** it does, **Then** it is stopped and started again, and
   no other container on the server restarts or becomes unhealthy.
2. **Given** a program that uses all the processor time it can get, **When** our other containers need it, **Then**
   they keep passing their health checks.
3. **Given** any hosted program, **When** it tries to reach another hosted program, a product's container, the
   databases, the caches, the monitoring, a service on the server itself or the server's cloud identity, **Then** no
   connection is made.
4. **Given** an entry that asks for a secret, a database or stored files, **When** the checks run, **Then** they refuse
   it and say this is not offered yet.

---

### User Story 3 - A bad request is refused early, with the reason (Priority: P1)

The workflow checks what it was given before it prepares anything. Each refusal says in plain words what is wrong and
what the owner can do.

**Why this priority**: The owner should learn from the workflow, not from a broken site, that an image cannot run here.

**Independent Test**: Start the workflow once per refusal below. Each run fails, names its reason, and prepares no pull
request.

**Acceptance Scenarios**:

1. **Given** an image with no Arm build and no source given, **When** the workflow runs, **Then** it refuses, says that
   such a program cannot be converted, and asks for its source.
2. **Given** a subdomain already used by terra, a product or another site, or on a domain that is not ours, or more
   than one level deep, **When** the workflow runs, **Then** it refuses and says which.
3. **Given** a program whose memory does not fit the share left for hosted programs, **When** the workflow runs,
   **Then** it refuses and says how much is left.
4. **Given** an image larger than 1 GB, or with a critical known vulnerability that has a fix, **When** the workflow
   runs, **Then** it refuses and names it.
5. **Given** an image that runs as the administrator user, or a program image that looks like static files only,
   **When** the workflow runs, **Then** the pull request is prepared and carries a warning.
6. **Given** an entry with a setting named `DB_PASSWORD`, **When** the checks run, **Then** they refuse it, naming the
   setting but not its value.
7. **Given** an image with two critical vulnerabilities that have fixes, **When** the owner accepts one with a reason,
   **Then** the workflow still refuses and names the other; with both accepted, the pull request lists both.
8. **Given** any site on `appliedintelligent.com`, **When** the workflow runs, **Then** the pull request warns that the
   site shares a domain with our sign-in and product addresses.
9. **Given** an entry edited by hand that breaks one of the file's rules, **When** the pull request's checks run,
   **Then** they refuse it too.

---

### User Story 4 - Remove a site, and unknown names find nothing (Priority: P2)

The owner deletes an entry and merges. The site, its route and everything it left on the server are gone. A name that no
entry uses gets a not-found page, never another site's content.

**Why this priority**: Without it, abandoned sites pile up in a small memory share. It follows the first site.

**Independent Test**: Remove one of two sites. Its address gives the not-found page, its container is gone, and the
other site never stopped answering.

**Acceptance Scenarios**:

1. **Given** two programs online, **When** one entry is removed and merged, **Then** its container, network, image and
   route are removed, and the other site is not restarted.
2. **Given** a subdomain no entry uses, **When** anyone opens it, **Then** they get a not-found page with a not-found
   status that names no other site.
3. **Given** the last entry removed, **When** the deploy finishes, **Then** nothing of the hosted sites runs on `app`.
4. **Given** a static site's entry removed, **When** the deploy finishes, **Then** its files are no longer served at
   its subdomain or at the static site host's own address for it.

---

### User Story 5 - The owner learns when a hosted program breaks (Priority: P2)

Hosted programs are watched like every other container: their logs and measurements are collected, and the owner gets a
mail when one is down, unhealthy or keeps restarting.

**Why this priority**: Constitution IX. There is no outside monitor for these sites, so the inside alert is the only one.

**Independent Test**: Make a hosted program unhealthy. A mail names the site and its runbook entry; another mail says
when it is over.

**Acceptance Scenarios**:

1. **Given** a hosted program that stops answering its health check, **When** 10 minutes pass, **Then** the owner has a
   mail naming the site and the runbook entry.
2. **Given** a hosted program, **When** the owner opens the monitoring, **Then** its logs and memory use are there.
3. **Given** an entry removed on purpose, **When** the site stops, **Then** no alert is sent.

---

### User Story 6 - Put a static site online from an image or its source (Priority: P2)

The owner names an image and the folder inside it that holds the site, or a repository with its build command and output
folder. The files are published to the static site host. No container runs on our servers.

**Why this priority**: Static sites are the common case and should cost no server memory, but they need
fabrica's workflow, and forwarding their addresses is untested (Q1).

**Independent Test**: Put one static site online from an image and one from source. Both answer at their subdomains;
the list of containers on both servers is the same as before.

**Acceptance Scenarios**:

1. **Given** an image and the folder that holds the site, **When** its pull request is merged, **Then** exactly those
   files answer at the subdomain over HTTPS, and the image itself was never run.
2. **Given** a repository, a tag or commit, a build command and an output folder, **When** its pull request is merged,
   **Then** the built files of that exact commit answer at the subdomain.
3. **Given** a folder with no `index.html`, or one past the static site host's limits, **When** the workflow runs,
   **Then** it refuses and says so. If no folder was named, it suggests the usual ones that hold an `index.html`.
4. **Given** static sites online, **When** the containers on our servers are listed, **Then** none belongs to them.

---

### User Story 7 - Put a program online from its source (Priority: P3)

The owner names a repository that holds a build recipe (a Dockerfile), at a tag or commit. fabrica's CI builds it for
Arm and stores it in our registry, and the pull request points at the result. The same path serves an image with no Arm
build whose source is known.

**Why this priority**: It needs the most from fabrica, which has no CI yet. Everything after the build is story 1.

**Independent Test**: Start the workflow with a small public repository that has a build recipe. The build runs in
fabrica's CI, the pull request names the built image by fingerprint, and after the merge the program answers.

**Acceptance Scenarios**:

1. **Given** a repository with a build recipe and a tag, **When** the owner starts the workflow, **Then** the tag's
   exact commit is built for Arm in fabrica's CI, and the pull request records both that commit and the built image's
   fingerprint.
2. **Given** an image with no Arm build and its source, **When** the owner starts the workflow with both, **Then** the
   program is built from the source, and the pull request says that the image given was not used.
3. **Given** a repository with no build recipe, or a build that fails, **When** the workflow runs, **Then** no pull
   request is prepared and the owner is told which step failed and where its log is.
4. **Given** a moving branch instead of a tag or commit, **When** the workflow runs, **Then** it refuses.

---

### Edge Cases

- **A new site never becomes healthy**: the deploy fails and names it, its address is not switched on, and the other
  sites are untouched. Reverting the entry cleans up.
- **An update never becomes healthy**: the new version is removed, the old one keeps serving, and the deploy is reported
  as failed. The daily comparison reports the difference until the owner reverts or corrects the entry.
- **A program with no health tool in its image**: the deploy checks the page the entry names from outside the
  container (Constitution III).
- **A program that restarts over and over** at its memory limit: the owner gets the alert; the runbook says how to
  raise the limit within the share or remove the site.
- **terra later takes a name a site uses**: terra's exact name wins silently (P2). The daily comparison compares the
  sites file with terra's names in the inventory and reports a clash.
- **A domain is retired in terra**: its sites stop answering. The checks refuse an entry on a domain that is not in the
  inventory's list.
- **A hosted site shares its parent domain with our own addresses**: on `appliedintelligent.com`, a site's pages can set
  cookies that also reach our sign-in and product addresses. Every pull request for a site on that domain
  carries the warning (FR-010), and the runbook advises a separate domain for software we did not write.
- **`app` is down or rebooting**: static sites do not answer either, because their addresses pass through its web proxy
  (Q1). The runbook says so. A static site that must stay up without `app` needs its own record from terra.
- **The static site host does not answer, or has no such site**: the visitor gets an error for that site only; the
  other sites and the products are unaffected.
- **A program writes files**: they are lost when it is replaced, since stored files are not offered yet. The runbook
  says so, and what a program writes is limited so it cannot fill the server's disk.
- **The publisher deletes the pinned image**: the running site continues, but a rebuilt server could not fetch it. The
  runbook says to build it from source or remove it.
- **A vulnerability found after the site is online**: nothing rescans it here. The owner updates a site by starting the
  workflow again.
- **Two entries prepared at once** may together exceed the memory share: the pull request's checks and the deploy
  recount, and the later one is refused.
- **A real secret is pasted as a plain setting**: a pushed branch is already public, so the refusal comes too late to keep
  it secret. The runbook says to replace that secret first, then fix the entry.
- **The repository is public**: each site's name, image, source and settings are visible to anyone. A site whose existence is
  private does not belong here.

## Requirements *(mandatory)*

### Functional Requirements

**The sites file**

- **FR-001**: One file in this repository MUST list every hosted site, one entry each, and MUST be the only thing that
  decides which hosted sites exist.
- **FR-002**: An entry MUST say: its name, its address, what it starts from (an image or a repository), and whether it
  is static files or a program. A program MUST also give its port, the page that must answer, and its memory limit, and
  MAY give plain settings that are passed to it (FR-034). A static site MUST also give the folder that holds the site
  and, from source, the build command.
- **FR-003**: An entry MUST pin exactly what runs: an image by fingerprint, a repository by full commit. A label or tag
  MAY be kept beside it for people and MUST NOT decide anything (Constitution II).
- **FR-004**: An address MUST be one level below a domain in terra's list, or the domain itself where terra routes it
  here, and MUST NOT be used by terra, a product or another entry (P2).
- **FR-005**: Secrets, databases and stored files MUST NOT be available to a hosted site in this version; an entry that
  asks for one MUST be refused.
- **FR-034**: Plain settings are public. The checks MUST refuse a setting whose name or value looks like a secret (a name
  containing `PASSWORD`, `SECRET`, `TOKEN` or `KEY`, or a value in the form of a known credential), MUST say that secrets
  are not offered yet, and MUST name the setting without printing its value.
- **FR-006**: The pull request's checks MUST enforce every rule of the file, whether the entry came from the workflow or
  was edited by hand.

**Preparing an entry**

- **FR-007**: The owner MUST be able to start one workflow with the link and the address, plus what the kind of site
  needs, to add a site or change an existing one. It MUST resolve the link to its exact fingerprint or commit.
- **FR-008**: The workflow MUST prepare a pull request that changes only that site's entry, and the required checks MUST
  run on it. It MUST NOT merge it.
- **FR-009**: The workflow MUST refuse, with the reason and prepare nothing: a program image with no Arm build and no
  source; an image over 1 GB; a critical known vulnerability that has a fix and
  is not accepted in the entry (FR-036); an address that breaks FR-004; a program
  that breaks FR-015; a moving branch; a static folder with no `index.html` or past the static site host's limits.
- **FR-036**: The owner MAY accept a critical vulnerability by naming its exact identifier and a reason in the entry,
  both public. The acceptance MUST hold for the pinned image only: a different image MUST be refused again until the
  owner accepts the finding for it. The pull request MUST list every accepted finding.
- **FR-010**: The workflow MUST warn in the pull request when a program runs as the administrator user, when a program
  image looks like static files only, and, for every site of either kind and whoever wrote it, when its address is on
  the domain that carries our sign-in and product addresses (`appliedintelligent.com`).
- **FR-011**: Programs and static sites from source MUST be built in fabrica's CI, never by pons and never on our
  servers (Constitution II, X). Programs MUST be built for Arm and stored in `fabrica/sites`.
- **FR-012**: The credential pons uses to start fabrica's workflow MUST be able to do that only, and never to change
  code. A build runs code we did not write, so the build step MUST NOT hold any credential that can publish, push or
  reach our servers.

**Running programs**

- **FR-013**: Each hosted program MUST run on `app` as its own container, by fingerprint, reachable from the server
  itself only, with visitors arriving through the web proxy (Constitution VI).
- **FR-014**: Each MUST have a memory limit, restart by itself when it stops or passes that limit, and come back after a
  server reboot. Its processor share, processes, logs and written files MUST be bounded so it cannot starve the other
  containers or fill the disk.
- **FR-015**: Hosted programs MUST together use at most 1 GB of memory limits, and each at most 512 MB.
  The second copy that runs during an update (FR-035) is not counted.
- **FR-016**: Each MUST have its own network. It MAY reach the internet. It MUST NOT reach any other container, the
  private network (databases, caches and servers included), a service on the server itself, or the server's cloud
  identity.
- **FR-017**: Hosted programs MUST get no extra rights over the server, whatever their image asks for.

**Static sites**

- **FR-018**: A static site's files MUST be published to the static site host, and MUST run no container on our servers.
- **FR-019**: Files taken out of an image MUST be copied without running the image.
- **FR-020**: A static site's address MUST arrive at the web proxy on `app` like every other site's, and the
  proxy MUST forward it to the site's own address at the static site host (Q1). No credential that can change a
  domain's records MAY be added for this. Visitors MUST see only the site's own address.
- **FR-021**: What is published for a static site MUST be exactly the pinned image's folder or the pinned commit's
  build, and MUST change only through its entry.

**Deploying and removing**

- **FR-022**: Merging a change to the sites file MUST start its production deploy with no further
  approval: the owner's merge counts as the owner's start (Q2). This MUST hold for the sites file only; every other
  production deploy keeps its approval. Only the owner may merge such a change, and no automatic merge MAY apply to
  it. Constitution III MUST be amended to say so before the first such deploy.
- **FR-023**: A deploy MUST show what will change first, wait for each changed program to be healthy, and check that it
  answers through the web proxy before it counts as done. A route MUST NOT be switched on for a new program that is not
  healthy.
- **FR-035**: An update to a program MUST start the new version beside the old one and move visitors over only once the
  new one is healthy. If it never is, the new version MUST be removed, the old one MUST keep serving unchanged, and the
  deploy MUST be reported as failed. Programs MUST be updated one at a time, and an update MUST NOT start when the
  server lacks the free memory for both versions.
- **FR-024**: A deploy MUST touch only the sites whose entries changed. A second run MUST change nothing (Constitution I).
- **FR-025**: Removing an entry MUST remove the site, its route, and its container, network and image, or its published
  files.
- **FR-026**: The web proxy MUST answer a name it does not know with a not-found page and status, never with a site's
  content (P1).
- **FR-027**: Rolling back MUST be reverting the entry's commit. terra's clean-up MUST NOT delete an image that the sites
  file names now or named before its last change; the file's form is published to terra for this (P5).
- **FR-028**: Deploys of hosted sites MUST use the production servers' existing queue and run lock, so they never
  overlap another run (Constitution III).
- **FR-029**: The daily comparison MUST cover hosted sites, and MUST report an address that terra has since taken.

**Watching, docs and proof**

- **FR-030**: Each hosted program's logs and measurements MUST be collected, and the owner MUST get a mail, naming the
  site and a runbook entry, when it is down, unhealthy or keeps restarting (Constitution IX, P3). A new site MUST need no
  change to the monitoring.
- **FR-031**: No credential may appear in the repository, a log, a summary or a command line (Constitution V).
- **FR-032**: `docs/runbook.md` MUST have entries for: add a site, update or roll back a site, a site that is not
  healthy, remove a site, an image with no Arm build, a build that fails, no memory left, and moving a site between
  static and program. The build guide, `README.md` and `CLAUDE.md` MUST match the finished state.
- **FR-033**: The proof MUST record each success criterion below with its run and result, and MUST remove its test sites
  at the end.

### Key Entities

- **Site entry**: one hosted site: name, address, starting point, kind, what that kind needs, its plain settings, and
  any accepted vulnerability with its reason.
- **Sites file**: all entries; the only source of what is online, read by the deploy, the checks, `drift` and terra's
  clean-up.
- **Starting point**: an image or a repository, with the exact fingerprint or commit pinned.
- **Hosted program**: a site's container on `app`, with its limits, network, health page and route.
- **Static site**: a site's published files on the static site host.
- **Memory share**: the 1 GB on `app` that all hosted programs divide.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: One site of each kind (static from an image, static from source, program from an image, program from
  source) answers at its subdomain over HTTPS with a valid certificate: 4 of 4.
- **SC-002**: From starting the workflow with an image link to the site answering takes under 15 minutes, not counting
  the owner's time, and changes one file in one repository.
- **SC-003**: Containers added to our servers by static sites: 0.
- **SC-004**: Every refusal in FR-009 is shown once, with its reason, and prepares no pull request.
- **SC-005**: 10 of 10 unused subdomains give the not-found page.
- **SC-006**: A program made to pass its memory limit is running again within 1 minute; other containers restarted or
  made unhealthy: 0.
- **SC-013**: During an update to a working version, and during one to a version that never becomes healthy, requests to
  that site that fail: 0, but for at most one request per change of a route that gets no answer at all, while the proxy
  takes the new route (the owner, 2026-12-31; research.md V6). After the second, the old version is the one running.
- **SC-007**: From inside a hosted program, connections to other containers, the databases, the caches, both servers and
  the cloud identity: 0 succeed. A public internet address: succeeds.
- **SC-008**: After an entry is removed, its address gives the not-found page, nothing of it is left on the server, and
  no request to another site failed meanwhile, but for the one SC-013 allows.
- **SC-009**: A second deploy reports 0 changes and restarts nothing.
- **SC-010**: A program made unhealthy leads to a mail within 10 minutes.
- **SC-011**: All addresses that worked before this feature answer the same after it: 0 differences.
- **SC-012**: The monthly cost stays 0 USD.

## Assumptions

- **Decided by the owner on 2026-12-29** (brief 9) and taken as given: 1 GB together and 512 MB each; no staging copy; no
  secrets, databases or outside monitors in this version; the refusals and warnings of FR-009 and FR-010, with
  the accepted findings of FR-036 added on 2026-12-30; builds in
  fabrica's CI; our CI, not the static site host's own, builds static sites, so only the pinned commit is published.
- **"Unless its entry asks for them"** in the request is read with those decisions: isolation is the rule now, and
  asking for secrets or a database comes in a later spec. Until then such an entry is refused (FR-005).
- **Images come from public registries**, or from our own when we built them. Repositories are public; private ones wait
  for brief 10.
- **How the pull request is opened**: the workflow pushes a branch and gives the owner a link, as `passwords` does; the
  owner opens it with one click, so that the required checks start (accepted in the plan review, 2026-12-30).
- **What a program writes is held in memory**, within its limit: its disk is read-only, and the entry names the folders
  it may write (accepted in the plan review, 2026-12-30).
- **A static site's files are public before the merge**, at an unlisted address of the static site host (accepted in the
  plan review, 2026-12-30).
- **Delivery in three pull requests**, each proven before the next: (a) programs from an image, stories 1 to 5; (b)
  static sites, story 6; (c) programs from source, story 7. Only (a) can start without fabrica.
- **The proof's sites** are small public examples on `appliedintelligent.com`, the only domain in terra's list today.

The owner answered the two open questions on 2026-12-30:

- **Q1, are static sites part of this spec**: yes, with the web proxy on `app` forwarding each address to the static
  site host. Chosen over a later spec, and over one terra record per site, which would end "one entry in one file". It
  accepts that static sites depend on `app`, and replaces the brief's own-record design. Forwarding is untested:
  planning MUST try it first, and if it fails, static sites come back to the owner rather than get a wider credential.
- **Q2, does merging put a site online by itself**: yes; the owner's merge is the start. Chosen over an approval after a
  preview. The deploy still shows its preview in its summary before it changes anything (FR-023).

### Dependencies

- Briefs 2 (server base) and 3 (monitoring): built.
- terra spec 017: the wildcard route is applied. Still open there: fetching an image from `fabrica/sites` on `app`, which
  story 7 needs.
- terra: the linked change for static sites (Q1), for story 6.
- The amendment to Constitution III (Q2), before the first site goes online by a merge.
- fabrica: a sites workflow, for stories 6 and 7. fabrica holds only its constitution and guide today.

### Out of scope

- Adding a domain to Cloudflare, and its wildcard route (terra, once per domain).
- Sites that only the team may open.
- Secrets, databases and stored files for hosted sites.
- fabrica's products, which keep the release path of spec 006.
- Outside monitors for hosted sites.
