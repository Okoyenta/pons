# Research: Hosted Sites (spec 009)

Decisions R1 to R16, then the checks (V) that only a run can settle. The owner reviewed the design on 2026-12-30.

## R1 — One file, prod only

**Decision**: `environments/prod/sites.yml`, checked by `scripts/sites.py` (schema, names, memory, secrets, protected
images), which also turns it into the deploy's plan as `scripts/apps_plan.py` does for apps.
**Rationale**: hosted sites run in production only (Constitution II: third-party images have no staging copy). The
folder already means "prod", and the rule that one pull request never changes both environments covers it.
**Rejected**: a `sites.yml` at the root (says nothing about where it runs); entries in `config.yml` (its promotion rule
demands a staging run first).

## R2 — Preparing an entry: a branch and a link

**Decision**: the workflow `site-prepare` pushes a branch `sites/<name>-<run>` and puts the "open the pull request" link
and the warnings in its summary, exactly as `passwords` does.
**Rationale**: a pull request opened with a workflow's own token does not start `checks`, which `main` requires. One
click avoids a standing credential that can write to pons. Accepted by the owner in the plan review.
**Rejected**: a GitHub App or token with pull request rights.

## R3 — Merging deploys

**Decision**: the workflow `sites` runs on a push to `main` that changes `environments/prod/sites.yml`, and by hand. One
job: preview into the summary, then apply. It uses the GitHub environment `staging`, the `servers-prod` queue and the
run lock.
**Rationale**: `staging` already holds the production servers' credentials without a reviewer and accepts `main` only;
`drift` uses it the same way. `prod` always asks for approval, which the owner decided against here (Q2). A new
environment would be a second copy of the same credentials.
**Cost**: that environment also holds staging's age key. The job never references it.
**Needs**: the amendment to Constitution III, merged first. `release-merge` merges only `versions.yml` of staging, so
no automatic merge can touch this file; a test keeps it so.

## R4 — Two slots per site

**Decision**: each site has a number `slot`, given by `site-prepare` and never reused while the entry exists. It gives
two ports on `127.0.0.1`: `21000 + 2*slot` (service `a`) and the next one (service `b`). The live one is the one Caddy's
route names. An update starts the other, probes it, switches the route, then stops the old one.
**Rationale**: FR-035 without a load balancer. Fixed ports survive a reboot; ports Docker picks do not.
**Rejected**: Compose's own recreate, which stops the old container first.
**Interrupted run**: the route still names a running container. The next run compares the live one's configuration
label with the entry and starts again from there; anything in the other slot is replaced.

## R5 — Health is asked from the server

**Decision**: the server requests `http://127.0.0.1:<port><health>` with the site's `Host`. 200 to 399 is healthy. The
deploy waits for it (default 60 s). Afterwards a timer, `pons-site-health`, asks every minute and writes
`pons_site_unhealthy`.
**Rationale**: many images hold no shell or `curl`, so a health check inside the container cannot be assumed
(Constitution III allows the deploy to run it).
**Rejected**: `pons_container_unhealthy` from a second file: the collector rejects one metric described twice.

## R6 — Limits

**Decision**, per container: `mem_limit` from the entry (32 MB to 512 MB) with `memswap_limit` equal, so it cannot use
swap; `cpus: 0.5` and low `cpu_shares`; `pids_limit: 256`; Docker's existing log rotation; `restart: unless-stopped`.
**Rationale**: `app` has one core. A site may use half of it when idle, and yields to the products when they need it.

## R7 — Nothing written to the disk

**Decision**: `read_only: true`. `/tmp` and each folder in the entry's `writable` are held in memory (`tmpfs`), 64 MB
each at most, counted in the container's limit. A folder the image declares as a volume must be in `writable`;
`site-prepare` adds it.
**Rationale**: Docker cannot limit a container's disk use on this file system, and a declared volume would silently get
one on disk with no limit. Accepted by the owner in the plan review.
**Consequence**: some images need folders named before they start. The runbook shows how to find them in the log.

## R8 — Rights

**Decision**: `cap_drop: [ALL]`, adding back only `CHOWN`, `SETUID`, `SETGID` and `NET_BIND_SERVICE`, with
`no-new-privileges`. Never privileged, no devices, no host folders, no Docker socket.
**Rationale**: common web servers start as root and drop to their own user, which needs these four.

## R9 — Network isolation

**Decision**: one Docker network per site, its bridge named `site-<slot>`. The host firewall's forward chain gains, for
`iifname "site-*"`: allow name lookups as today, then drop everything to `10.0.0.0/8`, `172.16.0.0/12`,
`192.168.0.0/16`, `100.64.0.0/10` and `169.254.0.0/16`. IPv6 stays off on these networks.
**Rationale**: today containers may reach the private network, because products need MySQL and the caches. The bridge
name lets one rule cover every site, present and future. Reaching the server itself is already dropped by the incoming
chain.
**Order**: the rules come before every `accept` for databases and caches.

## R10 — Checking an image

**Decision**: `scripts/site_image.py`, used by `site-prepare` and by `checks`, asks the registry for the image over its
public HTTP interface, with Python's own library, and refuses: no `linux/arm64`; more than 1 GB as downloaded (the sum of the compressed layers); a critical vulnerability
with a fix that is not accepted. It warns: runs as root; looks static (its command is a known web server and it holds
an `index.html` in a usual folder). Trivy scans, installed by `scripts/install-tools.sh` with a pinned checksum.
**In `checks`**: only for entries whose image changed, so an ordinary pull request does not depend on an outside
registry. An entry identical to one `main` has held before is not scanned again, so a finding published later never
blocks a rollback.
**Limit**: images in `fabrica/sites` are private, and `checks` holds no credential. fabrica scans them after its build;
the deploy checks platform and size.

## R11 — Accepted vulnerabilities

**Decision**: `accept: [{id, reason, digest}]`. It counts only while `digest` equals the entry's image digest.
**Rationale**: FR-036. The pinned digest makes the acceptance lapse by itself when the image changes.

## R12 — Names, and finding a name terra took

**Decision**: `inventory/group_vars/all.yml` gains `site_domains` and `reserved_hostnames`, copied from terra's prod
outputs by pull request. `scripts/sites.py` refuses a host outside `site_domains` or in `reserved_hostnames`. Every site's answer carries the header
`X-Pons-Site: <name>`. After a deploy, and daily in `drift`, the runner requests each site through its public address
and expects that header.
**Rationale**: the copied list can be out of date, but the header cannot: if terra gave the name to something else, the
answer comes from there. It also tells Caddy's not-found page from the tunnel's own, which terra's proof 0017 left open.

## R13 — Static sites: forwarding to a fixed Pages address

**Decision**: fabrica uploads the files as a preview deployment of the project `site-<name>`. Pages gives each
deployment an address of its own, which never changes content. The entry pins it (`published`), and Caddy forwards the
site's name there. Nothing is ever deployed to the project's production branch.
**Rationale**: merging and reverting only change a route in pons, so what is live always matches the file, and pons needs
no Pages credential. The upload uses the `pages-deploy` token fabrica already gets. The full address is recorded rather
than derived, because Cloudflare may add a suffix to a project name that is taken.
**Tested 2026-12-30** from a laptop against a public `pages.dev` site: 200 with `X-Forwarded-*`, `CDN-Loop`, `CF-Ray` and
`CF-Visitor`; **403** with `CF-Connecting-IP`, which the tunnel adds to every request; 403 with another `Host`. Cloudflare
documents that header as a cause of [error 1000](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1000/)
and advises against proxying back to itself, so V8 comes before any other work on static sites.
**V8, first half, tried 2026-12-31** (run 52941187433, on a branch since removed): a request through a real Cloudflare
tunnel, Caddy 2.11.9 on a GitHub runner and a public `pages.dev` site answered 200, the same page as asked directly. The
control route, which passed `CF-Connecting-IP` on, answered 200 as well, so the 403 of the day before does not come on this
path; the headers are still removed. **Not shown yet**: the same through our own domain and `app`, a redirect, and a preview
upload's `X-Robots-Tag` (that tunnel adds one of its own). The first real static site shows these (T067).

**So Caddy**: sends the Pages host name; removes `Cf-*`, `X-Forwarded-*` and cookies; removes `X-Robots-Tag` from the
answer, which Pages is expected to add to previews to keep them out of search engines; rewrites redirects that name the
Pages address.
**Accepted by the owner**: the files are public at an unlisted address before the merge.
**Limits**: [20,000 files and 25 MiB each](https://developers.cloudflare.com/pages/platform/limits/) on the free plan. The
number of projects allowed was not confirmed (V9).

## R14 — Starting fabrica's workflow

**Decision**: a fine-grained GitHub token for the fabrica repository only, with the Actions permission to write and no
right to its contents, in a new GitHub environment `sites` (`main` only, no reviewer, nothing else in it). pons sends a
random `request` id, finds the run by it, waits, and reads a small result file.
**Rationale**: FR-012. Owner-made, so it is not one of terra's vault secrets. It expires within a year; the runbook says
how to renew it.
**Not verified**: that this permission alone is enough, and that it cannot push (V10).

## R15 — Removing a site

**Decision**: the deploy finds what is on the server by name (`site-*` projects, networks and route files) and removes
what the file no longer names: route first, then container, network, image and folder. For a static site, a second job
in the environment `sites` starts fabrica's workflow to delete the Pages project.
**Consequence**: reverting the removal of a program brings it back at once. A static site must be prepared again, since
its files are gone (FR-025 asks for that).

## R16 — Images our CI built

**Decision**: written as `image: fabrica/sites@sha256:...`. The deploy completes the registry's path from
`pons-registry-fetch`, as it does for apps, and never prints it. `scripts/sites.py --protected` prints the current and
previous digest per site for terra's clean-up (P5), in the form `scripts/versions.py --protected` uses.

## To verify

| # | Check | When |
|---|---|---|
| V1 | From a site: MySQL, caches, AI database, workers, app itself, other containers and the cloud identity all refuse; the internet and name lookups work | uat, then production |
| V2 | A program past its memory limit runs again within 1 minute, and nothing else restarts | uat, then production |
| V3 | A site at full processor use leaves the other containers healthy | uat |
| V4 | With a read-only disk, a common web server image starts; what an in-memory folder hides or keeps of the image's own files | uat |
| V5 | The four rights in R8 are enough for the same images | uat |
| V6 | An update, good and bad, loses no request while the slots change | uat |
| V7 | The new metric and `expected` lists raise and clear their alerts | production |
| V8 | Tunnel → Caddy → Pages answers 200 with the right content, redirects and no `X-Robots-Tag`. **If not, static sites go back to the owner** | first in step 3 |
| V9 | How many Pages projects the free plan allows | step 3 |
| V10 | The token can start fabrica's workflow and read its result, and a push with it is refused | step 3 |
| V11 | A registry gives the digest, platforms, layer sizes, user, volumes and command without a login. **Yes** (2026-12-30, Docker Hub, plain HTTPS requests), so `buildx` is not needed | done |

**V6, found 2026-12-31**: uat run 52968126456 lost 1 request of 7,748, with no answer at all, while one route changed.
Caddy opens its port anew at every reload. Tried on a GitHub runner with Caddy 2.11.9, four visitors asking without a
pause, each request on a new connection (runs 52984064607 and 52984536839, on a branch since removed):

| Way | Reloads | Requests | No answer |
|---|---|---|---|
| as it was | 440 | about 81,700 | 131 |
| `net.ipv4.tcp_migrate_req = 1` | 440 | about 83,300 | 27 |
| one port kept open across reloads (`bind fd/3`) | 400 | about 67,200 | 27 |

The setting ends the refused connections; what is left is a visitor Caddy had just accepted when it stopped its old
half, and keeping the port does not help there. `roles/caddy` makes the setting. It also applies to our products' deploys.
**Decided by the owner**: one unanswered request per change of a route is accepted (SC-013). A switch without a reload was
rejected: one more part in production against a very rare loss.

## Test images (T003, looked up 2026-12-30)

| Use | Image | Why |
|---|---|---|
| Starts as root (V4, V5) | `docker.io/library/nginx@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce` (`stable-alpine`) | The most common web server; needs folders to write in |
| Stand-in (V2, V3, V6) | `docker.io/mccutchen/go-httpbin@sha256:873b4fdb27fe7cc66fa12cb9362574e1b0bf31df7ca8a71b2502988327a0b8a4` | One process, no root, no shell; a large request body grows its own memory, with the setting `MAX_BODY_SIZE`. That it passes its limit this way is for uat to show |

Both list `linux/arm64`; 29 MB and 5 MB as downloaded.
