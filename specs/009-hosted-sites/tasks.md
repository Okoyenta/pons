---
description: "Task list for spec 009, Hosted Sites"
---

# Tasks: Hosted Sites

**Input**: Design documents from `specs/009-hosted-sites/`

**Prerequisites**: plan.md, spec.md, research.md (R, V), data-model.md, contracts/ (sites-file.md, workflows.md,
server.md), quickstart.md

**Tests**: included. The constitution's definition of done requires `checks.yml` to pass, and every earlier spec tests
its scripts, templates, firewall rules, workflow queues and alert rules.

**Organization**: by user story. US1 to US5 ship together as the plan's step 2, in one pull request, PR 2, after uat. (A first PR 2a without
server changes was planned; `inventory/` and `scripts/server-level-paths.txt` need uat by themselves, so it was folded in.) US6 is step 3 and US7 is step 4; both wait for fabrica.
Tasks marked **(owner)** need the owner: a merge, an approval or a setting.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 to US7 of spec.md

---

## Phase 1: Setup

- [ ] T001 Commit `specs/009-hosted-sites/` on branch `009-hosted-sites`, update `brainstorm/09-brainstorm-hosted-sites.md` with the owner's answers of 2026-12-30, and open PR 0 "Plan hosted sites (no server changes)"; merge after review **(owner)**
- [ ] T002 Open PR 1 "Let a merge of the sites file deploy hosted sites (constitution 1.3.0, no server changes)": amendments 1 and 3 of plan.md in `.specify/memory/constitution.md`, with their reason; merge **(owner)**
- [X] T003 [P] Choose the test images and note their arm64 digests in `specs/009-hosted-sites/research.md`: a common web server that starts as root (V4, V5), and a stand-in whose main process itself grows when asked over HTTP, configured by plain settings only (V2, V6; first candidate `mccutchen/go-httpbin`)
- [X] T004 [P] Try `docker buildx imagetools inspect` on public images without a login, and record in `specs/009-hosted-sites/research.md` how it gives digest, platforms and layer sizes (V11)

---

## Phase 2: Foundational (blocks every story)

- [X] T005 Create `environments/prod/sites.yml` with `sites: {}` and a comment that names its rules and says that everything in it is public (FR-001)
- [X] T006 [P] Add `site_domains` (domain and `apex`) and `reserved_hostnames` to `inventory/group_vars/all.yml`, copied from terra's committed files (`stacks/domains.yaml` and the names compared in `docs/proofs/0017-sites-any-domain.md`); terra's state is never read, and the owner checks the list in the pull request (R12)
- [X] T007 Write `scripts/sites.py` with the schema for programs from an image, citing data-model.md "Site entry": Site entry.host, Site entry.on (only `app` until T061), Site entry.image, Site entry.tag, Site entry.slot, Site entry.port, Site entry.health, Site entry.memory, Site entry.wait, Site entry.settings, Site entry.writable, Site entry.accept; `secrets`, `database` and `volumes` refused by name; no setting's value ever printed (FR-002 to FR-006, FR-015, FR-034)
- [X] T008 Add `--plan` to `scripts/sites.py`: project, folder, bridge, ports, `pons.config`, routes and health list from data-model.md "Derived" (R4)
- [X] T009 [P] Tests in `tests/test_sites.py`: every rule of T007 refused with its key named; memory of all entries together; a `DB_PASSWORD` setting refused without its value; hosts that are reserved, foreign, two levels deep or repeated; the plan of a sample file, and a label that changes only with fields that affect the container
- [X] T010 Run `scripts/sites.py` from `scripts/checks.sh`, and add its new paths to `scripts/server-level-paths.txt` (`roles/sites/`; not the sites file itself, or every site would need uat)
- [ ] T011 Push branch `009-sites-app` and open PR 2 as a draft, "Run hosted sites on app, with their firewall rules and alerts", so that `checks` runs `scripts/checks.sh` on every push; it is merged in T048

**Checkpoint**: the file exists, is empty and is checked.

---

## Phase 3: User Story 1 - Put a program online from an image link (P1)

**Goal**: start a workflow with an image and a name, merge, and the program answers.

**Independent Test**: quickstart step 2.5: a public image answers over HTTPS at an unused name; a second run changes nothing.

### Tests

- [ ] T012 [P] [US1] Tests in `tests/test_sites_playbook.py`: render the Compose and route files from a sample plan and compare with contracts/server.md; targets other than `staging` and `uat` refused; the route is written only after the health wait; the old slot stops only after the route
- [ ] T013 [P] [US1] Tests in `tests/test_site_image.py` with recorded registry answers in `tests/data/`: pinning a tag, a digest given directly, an image with one platform and with several

### Implementation

- [ ] T014 [P] [US1] Create `roles/sites/defaults/main.yml` and `roles/sites/templates/compose.yml.j2`: one service per slot, digest, `127.0.0.1` port, restart, labels, the site's network (FR-013, contracts/server.md "Container"; limits and rights come in T025)
- [ ] T015 [P] [US1] Create `roles/sites/templates/site.caddy.j2` for a program, with `X-Pons-Site` (contracts/server.md "Caddy")
- [ ] T016 [US1] Write `roles/sites/tasks/main.yml` and `roles/sites/tasks/site.yml`: read each live slot from its route and label, do nothing when the label matches, else pull by digest, refuse another platform, start the free slot, wait for health from the server, switch the route with `caddy validate` and put-back, stop the old slot; on failure remove the new slot, go on with the next site, and fail at the end naming each (data-model.md "States of a program", FR-023, FR-024, FR-035)
- [ ] T017 [US1] Refuse an update in `roles/sites/tasks/site.yml` when available memory is under the new limit plus 256 MB, before anything starts (plan.md Complexity Tracking)
- [ ] T018 [US1] Create `playbooks/sites.yml`: import `playbooks/expected-servers.yml`, accept `staging` and `uat`, run `scripts/sites.py`, apply the role on `role_app` or `role_uat`; uat reads `tests/data/sites-uat.yml` (contracts/workflows.md); add it to `scripts/server-level-paths.txt`
- [ ] T019 [US1] Write `scripts/site_image.py`: resolve a link to its digest, list platforms, size, user, volumes and command (R10)
- [ ] T020 [US1] Create `.github/workflows/site-prepare.yml` and `scripts/site_prepare.py`: inputs as environment variables only, the next free Site entry.slot (data-model.md), the image's volumes added to Site entry.writable (data-model.md), an existing entry changed only where an input is given, the branch, and the summary with the pull request link (contracts/workflows.md, FR-007, FR-008)
- [ ] T021 [P] [US1] Tests in `tests/test_site_prepare.py`: a new entry, a changed one, the file's other entries and comments untouched, a hostile input (quotes, line breaks, `$()`) kept as text
- [ ] T022 [US1] Create `.github/workflows/sites.yml`: on a push to `main` changing `environments/prod/sites.yml` and by hand, environment `staging`, queue `servers-prod`, preview, apply, summary, then `scripts/site_answers.py`, which asks each public address for its `X-Pons-Site` (FR-022, FR-028, R3, R12)
- [ ] T023 [P] [US1] Extend `tests/test_workflow_queues.py` (the queue; no use of `SOPS_AGE_KEY` in `sites.yml`) and `tests/test_release_merge.py` (a bot pull request that changes `environments/prod/sites.yml` is never merged)

**Checkpoint**: works on uat. It does not go live before US2 to US5.

---

## Phase 4: User Story 2 - A hosted program cannot harm anything else (P1)

**Goal**: limits, few rights, no path to anything of ours.

**Independent Test**: quickstart step 2.7: past its memory limit only the stand-in restarts; every connection of SC-007 fails.

- [ ] T024 [P] [US2] Extend `tests/test_firewall_rules.py`: the two `site-*` rules exist and come before every `accept` for databases and caches; extend `tests/test_sites_playbook.py`: each limit and right of R6 to R8 is in the rendered file, and nothing on the "Never" list
- [ ] T025 [US2] Add to `roles/sites/templates/compose.yml.j2`: memory without swap from Site entry.memory (data-model.md), processor and process limits, `read_only`, in-memory folders for `/tmp` and Site entry.writable (data-model.md), dropped rights, `no-new-privileges` (R6 to R8, FR-014, FR-017)
- [ ] T026 [US2] Refuse in `roles/sites/tasks/site.yml` an image that declares a volume the entry's `writable` lacks (R7)
- [ ] T027 [US2] Add the `site-*` rules to `roles/firewall/templates/firewall.nft.j2` and explain them in `roles/firewall/README.md`; name the bridge in the role's network task, IPv6 off (R9, FR-016)
- [ ] T028 [US2] Create `playbooks/uat-sites.yml` with V1 to V6: throwaway clients on a site's network for the connections; the stand-in past its limit and at full processor use; the web server image; a good and a bad update under steady requests. Refuses every target but uat
- [ ] T029 [US2] Create `tests/data/sites-uat.yml` with T003's images, and add to `scripts/uat-test.sh`: `playbooks/sites.yml` twice, again after the reboot, then `playbooks/uat-sites.yml`

---

## Phase 5: User Story 3 - A bad request is refused early, with the reason (P1)

**Goal**: each refusal names its reason and pushes nothing.

**Independent Test**: quickstart step 2.6, one run per refusal.

- [ ] T030 [P] [US3] Extend `tests/test_site_image.py`: no Arm build; over 1 GB; a critical finding with a fix, one without; an acceptance for this digest, for another digest, and one of two findings accepted; each warning of FR-010
- [ ] T031 [US3] Install Trivy with a pinned version and checksum in `scripts/install-tools.sh`, for `checks` and for `site-prepare`
- [ ] T032 [US3] Add the refusals and warnings to `scripts/site_image.py`, with Site entry.accept (data-model.md) read as R11 says (FR-009, FR-010, FR-036)
- [ ] T033 [US3] In `scripts/site_prepare.py` refuse before any download: bad name or host, memory that does not fit (saying how much is left), no Arm build without a source (saying why it cannot be converted); the reason is the summary's last line
- [ ] T034 [US3] Add `--changed <base>` to `scripts/sites.py` and check those images in `scripts/checks.sh`; an entry identical to one `main` has held is not scanned again (R10); raise the time limit in `.github/workflows/checks.yml` if a measured run needs it; tests in `tests/test_sites.py`

---

## Phase 6: User Story 4 - Remove a site, and unknown names find nothing (P2)

**Goal**: removing an entry leaves nothing; an unknown name gets the not-found page.

**Independent Test**: quickstart step 2.8.

- [ ] T035 [P] [US4] Tests: `tests/test_caddy.py` (an unknown name gives status 404 and a page naming no site) and `tests/test_sites_playbook.py` (removal order; nothing outside `site-*` is ever selected; an empty file removes everything)
- [ ] T036 [US4] Write `roles/sites/tasks/remove.yml`: route first, then container, network, image and folder of each `site-*` the file no longer names (R15, FR-025)
- [ ] T037 [US4] Answer unknown names with a not-found page in `roles/caddy/templates/Caddyfile.j2`, from a new `roles/caddy/files/not-found.html` (FR-026)
- [ ] T038 [US4] Add a removal and an unknown name to `playbooks/uat-sites.yml`

---

## Phase 7: User Story 5 - The owner learns when a hosted program breaks (P2)

**Goal**: a mail within 10 minutes; nothing to add per site.

**Independent Test**: quickstart step 2.7: a paused program leads to a mail that names it, and a second one clears it.

- [ ] T039 [P] [US5] Write `roles/monitoring/files/rule-tests/sites.test.yml`: raised after 5 minutes, cleared, silent for a removed site
- [ ] T040 [P] [US5] Write `roles/monitoring/files/rules/sites.yml` with `SiteUnhealthy` (contracts/server.md "Alerts")
- [ ] T041 [US5] Add `roles/sites/files/pons-site-health` with its service and timer in `roles/sites/tasks/health.yml`, the health list and the expected list `sites.prom`; both lists are written after the route switch and before a removal, so that neither raises an alert (R5, FR-030); tests in `tests/test_container_health.py`
- [ ] T042 [US5] Check in `playbooks/uat-sites.yml` that `pons_site_unhealthy` turns 1 for a paused program and 0 after

---

## Phase 8: Release step 2 (US1 to US5; PR 2)

- [ ] T043 [P] Write the step 2 runbook entries of contracts/server.md in `docs/runbook.md`, and `roles/sites/README.md` (FR-032)
- [ ] T044 [P] Update the memory budget in `pons Infrastructure Repository Build Guide.md`: hosted sites 1 GB on `app`, 85% planned, 93% during an update
- [ ] T045 Add `playbooks/sites.yml` and `scripts/site_answers.py` to `scripts/compare.sh`, so that `drift` reports a difference and a name terra has taken (FR-029); tests in `tests/test_compare.py`
- [ ] T046 Run `scripts/checks.sh`; mark PR 2 ready, with its rollback in the description (`docs/runbook.md`)
- [ ] T047 Create uat in terra, run `server` for `uat` from the branch, and record V1 to V6 in `docs/proofs/0009-hosted-sites.md`; destroy uat **(owner)**
- [ ] T048 Save the baseline of every existing address with terra's `scripts/address-baseline.sh`; merge PR 2; run `server` and then `monitoring` for `prod`; compare the baseline and ask 10 unused names; record in `docs/proofs/0009-hosted-sites.md` (SC-005, SC-011) **(owner)**
- [ ] T049 Put the first site online with `site-prepare`, timed; run `sites` again: 0 changes; record in `docs/proofs/0009-hosted-sites.md` (SC-002, SC-009) **(owner)**
- [ ] T050 Run each refusal of quickstart step 2.6 and record its reason in `docs/proofs/0009-hosted-sites.md` (SC-004)
- [ ] T051 Add a stand-in site and `playbooks/sites-drill.yml`, started by an input of `.github/workflows/sites.yml` that accepts only the stand-in's name: memory, connections, pause (quickstart step 2.7)
- [ ] T052 Run the drills and the good and bad update; record times, mails and lost requests in `docs/proofs/0009-hosted-sites.md` (SC-006, SC-007, SC-010, SC-013, V7) **(owner)**
- [ ] T053 Remove the stand-in by pull request while asking the first site steadily; record in `docs/proofs/0009-hosted-sites.md`; `drift` finds no difference (SC-008) **(owner)**
- [ ] T054 Update `README.md` and `CLAUDE.md` ("Current state", "Commands") for step 2 and open its proof pull request **(owner)**

**Checkpoint**: programs from an image are in use. Everything below can wait.

---

## Phase 9: User Story 6 - Put a static site online (P2; step 3)

**Goal**: static files at a name of ours, with no container on our servers.

**Independent Test**: quickstart step 3.3: one site from an image, one from source; the container lists are unchanged.

- [ ] T055 [US6] V8 first: one hand-made Pages project, forwarded by a temporary route on uat's Caddy and then through the tunnel on an unused name; record in `specs/009-hosted-sites/research.md` R13. **If it fails, stop and take static sites back to the owner** **(owner)**
- [ ] T056 [US6] Amendment 2 of plan.md in `.specify/memory/constitution.md`, linked with terra's and fabrica's pull requests, and terra's `docs/pons/hosted-sites.md` P6 and `docs/fabrica/hosted-sites.md` F5 **(owner)**
- [ ] T057 [US6] fabrica: `.github/workflows/sites.yml` there with `publish` and `delete` as contracts/workflows.md says, foreign code in a job with no secret (FR-012, FR-019, FR-021); linked pull request **(owner)**
- [ ] T058 [US6] Make the GitHub environment `sites` and its token, and record both in `docs/github-settings.md`; prove that it starts the workflow and that a push with it is refused (V10) **(owner)**
- [ ] T059 [US6] Write `scripts/fabrica_run.py`: start with a random `request`, find the run, wait, read `result.json`, pass on `error` in plain words; the token only from the environment and never printed; tests in `tests/test_fabrica_run.py`
- [ ] T060 [P] [US6] Tests in `tests/test_sites.py` and `tests/test_sites_playbook.py` for static entries: each rule; a rendered route that removes `Cf-*`, `X-Forwarded-*`, cookies and `X-Robots-Tag`; no container in the plan
- [ ] T061 [US6] Extend `scripts/sites.py` with data-model.md Site entry.files, Site entry.build, Site entry.output, Site entry.published, Site entry.source, Site entry.commit, Site entry.ref, and `pages` for Site entry.on
- [ ] T062 [US6] Add the static form to `roles/sites/templates/site.caddy.j2` (R13, FR-018, FR-020)
- [ ] T063 [US6] Add static sites to `scripts/site_prepare.py` and the job `ask-fabrica` to `.github/workflows/site-prepare.yml`; suggest the usual folders when none is given
- [ ] T064 [US6] Add the job that deletes removed static sites' projects to `.github/workflows/sites.yml` (R15)
- [ ] T065 [P] [US6] Runbook entries `site-static` and `fabrica-token-renew` in `docs/runbook.md`, including moving a site between static and program
- [ ] T066 [US6] Run `scripts/checks.sh`, open and merge PR 3 "Serve static sites from Cloudflare Pages"; run `server` on uat if a server-level path changed **(owner)**
- [ ] T067 [US6] Put one site of each static kind online, try a folder without `index.html`, remove one; record with both servers' container lists and V9 in `docs/proofs/0009-hosted-sites.md` (SC-003) **(owner)**

---

## Phase 10: User Story 7 - Put a program online from its source (P3; step 4)

**Goal**: fabrica builds for Arm; the rest is US1.

**Independent Test**: quickstart step 4.1 and 4.2.

- [ ] T068 [US7] Confirm terra's proof that `app` can fetch from `fabrica/sites` (its spec 017 T042), and note it in `specs/009-hosted-sites/research.md` **(owner)**
- [ ] T069 [US7] fabrica: add `build` to its `.github/workflows/sites.yml`: arm64, scan, push, digest; the Dockerfile runs in a job with no secret (FR-011, FR-012); linked pull request **(owner)**
- [ ] T070 [US7] Accept `fabrica/sites@sha256:...` with Site entry.source, Site entry.commit and Site entry.ref (data-model.md) for programs in `scripts/sites.py`, and add `--protected`; tests in `tests/test_sites.py`, removed entries included (FR-027, contracts/sites-file.md)
- [ ] T071 [US7] Log in and complete the registry's path in `playbooks/sites.yml` as `playbooks/deploy.yml` does (`no_log`, only when an entry needs it); refuse over 1 GB in `roles/sites/tasks/site.yml` (R10, R16)
- [ ] T072 [US7] Add building to `scripts/site_prepare.py`: from `source`, or from an image with no Arm build plus its source, saying that the image was not used; a moving branch refused
- [ ] T073 [US7] terra: the clean-up keeps what `scripts/sites.py --protected` prints (P5); linked pull request; add these images to `playbooks/protected-images.yml` here **(owner)**
- [ ] T074 [P] [US7] Runbook entries `site-build-failed` and `site-no-arm-build` in `docs/runbook.md`
- [ ] T075 [US7] Run `scripts/checks.sh`, open and merge PR 4 "Run hosted programs that fabrica built"; put one online from source and one from an Arm-less image with its source; try a failing build; record in `docs/proofs/0009-hosted-sites.md` (SC-001) **(owner)**

---

## Phase 11: Polish & Cross-Cutting Concerns

- [ ] T076 Remove the proof's sites by pull request, and confirm in `docs/proofs/0009-hosted-sites.md` that nothing of them is left (FR-033) **(owner)**
- [ ] T077 [P] Search every log and summary of this work for credentials, and confirm the bill is 0 USD; record in `docs/proofs/0009-hosted-sites.md` (FR-031, SC-012)
- [ ] T078 [P] Bring `README.md`, `CLAUDE.md` and `pons Infrastructure Repository Build Guide.md` to the finished state, and mark brief 9 built
- [ ] T079 Run `scripts/checks.sh`; open PR 5 "Record the hosted sites proof"; merge **(owner)**

---

## Dependencies & Execution Order

- **T001 → T002**. T002 must be merged before T048: without it a merge may not deploy (Constitution III).
- **Phase 2** blocks every story: T005 to T007, then T008, T010, T011.
- **US1** needs Phase 2. **US2** builds on T014 and T016; **US3** on T019 and T020; **US4** and **US5** on T016.
- **Phase 8** needs US1 to US5. Within it: T046 → T047 → T048 → T049 → T051 → T052 → T053 → T054.
- **US6** needs Phase 8 and T055 to T058. **US7** needs Phase 8, T058, T059, and the shared parts of
  T057 (fabrica's workflow file) and T063 (the job `ask-fabrica`). With those moved into it, it can go before US6.
- **Polish** last. If US6 or US7 waits long for fabrica, T077 and T078 are done for what is live.

```text
T001 → T002 ───────────────────────────────┐
Phase 2 → US1 → US2, US3, US4, US5 → Phase 8 → US6 → Polish
                                             └→ US7 ┘
```

## Parallel Opportunities

- Setup: T003 and T004. Phase 2: T006 and T009 beside T007.
- US1: T012 to T015 together, then T021 and T023.
- After T016 and T020: US3 beside US2, US4 or US5. US2, US4 and US5 share `roles/sites/tasks/` and
  `playbooks/uat-sites.yml`, so only their test and rule files run together: T024, T035, T039, T040.
- Phase 8: T043 and T044. US6: T060 and T065. US7: T074. Polish: T077 and T078.

## Implementation Strategy

**MVP**: Phases 1 to 8, so US1 to US5 together. US1 alone runs on uat only: hosting foreign software without isolation,
removal and alerts would break Constitution VI and IX and the spec's own rule in US2. It needs nothing from fabrica.

Then US6 or US7, whichever fabrica is ready for. Each pull request passes `scripts/checks.sh`. Every run that changes a
server waits for the owner's approval of that run, except the deploys that the owner's merge of the sites file starts.
