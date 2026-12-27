# Research: Redis for apps (spec 007)

Each decision: what was chosen, why, and what else was weighed. Items marked **V** are checked during implementation
and recorded in the proof (`docs/proofs/0007-cache.md`); if one fails, the plan changes before the step that needs it.

## R1. Image and version

**Decision**: Valkey from its project's image `valkey/valkey` on Docker Hub, the newest stable release at
implementation, Debian variant, pinned in `roles/cache/defaults/main.yml` by **index digest** after checking that the
index holds `linux/arm64`, as spec 004 R5 did for pgvector. Chosen on 2026-12-26 (T002):
`valkey/valkey:9.2.2-trixie@sha256:4f4df4329a2987d49cc51196136f523cbba2f8bd331cca23a7d85ca058e2d28d`, published
2026-12-22; the registry's index lists `linux/arm64`. The Debian variant is now trixie.

**Rationale**: the owner chose Valkey (spec Q3) for its BSD licence. The project's own image is multi-arch and
publishes patch tags; the Debian variant matches the other images' C library and ships `valkey-cli` and
`valkey-benchmark`, which the health check and the proof use, so the proof needs no second image.

**Alternatives**: Alpine variant (smaller, but musl and a different allocator build: no gain at this size); Bitnami's
image (its own config layout and entrypoint, more to learn); Redis 8 (rejected by the owner).

**V1**: the pinned index lists `linux/arm64`; `valkey-server --version` on `workers` prints the pinned version.

## R2. One Compose project per environment, no volume, read-only

**Decision**: role `cache`, Compose projects `cache-prod` and `cache-staging`, each in `/opt/pons/cache-<env>/` with
`compose.yml`, `valkey.conf` and `users.acl`, one service `valkey`, its own default network, and:

- `user: "999:999"` (the image's `valkey` user) and the command `valkey-server /etc/valkey/valkey.conf`, bypassing the
  entrypoint's switch of user, so that `cap_drop: [ALL]` and `security_opt: [no-new-privileges:true]` hold;
- `read_only: true`, with a `tmpfs` of 1 MB at `/data` (its working folder, into which nothing is written);
- `restart: unless-stopped`, `mem_limit` 128m (prod) or 64m (staging), no `volumes:` entry for data;
- the configuration and login files bind-mounted read-only.

**Rationale**: the stores are caches (spec Q1, FR-004): nothing on disk means nothing to back up and nothing left
behind. One project per environment keeps the two apart by project, network and memory limit (Constitution IV), and a
run on one never restarts the other (FR-022). `/opt/pons/` follows the AI database (spec 004), the other third-party
service on `workers`; `/srv/pons/ai-<env>/` stays for fabrica's apps.

**Alternatives**: both stores in one project (a change to one recreates both); a service inside `ai-<env>` (the deploy
would own a third-party service and its passwords would follow app releases); a named volume with persistence off
(a volume that holds nothing invites someone to switch persistence on without a backup).

**V2**: the container starts as 999 with no capabilities; `docker diff` shows no write; after a restart `DBSIZE` is 0.

## R3. Memory ceiling inside the limit

**Decision**: `maxmemory` at 70% of the container limit, rounded down: **90mb** for prod (128m), **44mb** for staging
(64m). `maxmemory-policy allkeys-lru`, `maxmemory-samples 5`, `lazyfree-lazy-eviction yes`, `maxclients 256`,
`io-threads 1`, `save ""`, `appendonly no`.

**Rationale**: `maxmemory` counts the data set and client buffers, not the allocator's fragmentation or the process's
own few MB. With jemalloc's usual fragmentation of 1.1 to 1.3 for small values, 70% leaves the container's resident
memory under its limit when the store is full, so a full cache evicts instead of being killed by the kernel
(Constitution VIII: limits inside a container set to fit its `mem_limit`). `allkeys-lru` is what the owner chose for a
cache (Q1): keys without an expiry are evicted too, so a product that forgets expiries cannot fill the store with
unevictable keys. 256 clients is far above two servers' pools and caps the buffers' share. One I/O thread: one core.

**Alternatives**: 75% to 80% (less margin under fragmentation; the fill drill would show whether 80% is safe, and the
numbers can rise later by a budget change); `volatile-lru` (only keys with an expiry evicted: writes fail when the
rest fills, the opposite of a cache); `noeviction` (Q1 rejected it).

**V3**: in the fill drill (quickstart step 6) the container's peak memory, from cAdvisor, stays under its limit and
`mem_fragmentation_ratio` is recorded. If the peak passes 90% of the limit, lower `maxmemory` before prod's fill.

## R4. Who can connect: addresses, ports and the firewall

**Decision**: inside the container Valkey listens on 6379. It is published on `127.0.0.1` and on `workers`' private
address (from facts at run time), port **6380** for prod and **6381** for staging. The firewall role gets a
`cache_clients` list (app's address on `workers`; uat's network on uat; empty elsewhere), built exactly like
`database_clients`, and one rule: `ip saddr <client> ct original proto-dst { 6380, 6381 } accept` in the forward
chain (corrected in PR 2: after Docker's NAT the port is the container's 6379, so `tcp dport` would never match; and
no drop by port, which would refuse the worker containers below: the existing drop of other machines covers it).
Every app, on `app` or on `workers`, uses the private address: one address per environment.

**Rationale**: Constitution VI allows the private address when another server in the VCN needs a service. terra's
`internal` security group admits all traffic between its members (`modules/network/main.tf`, rule `internal` from
`internal`), and dev (10.30.0.0/16) and uat (10.20.0.0/16) are separate networks with no path to 10.10.0.0/16, so
no terra change is needed (spec "Linked changes", confirmed). Containers on `workers` reach a published port through
Docker's NAT before the firewall's input chain, as they reach the AI database (firewall README), so worker containers
need no shared network. Distinct ports, not distinct addresses, because `workers` has one private address.

**Alternatives**: worker containers join `cache-<env>`'s network (the plan's draft): it would tie the deploy's
projects to the cache's network and add nothing, since apps on `app` must use the private address anyway; staging is
kept out of prod by its password, as for both databases (spec 006 research R7). A firewall rule per environment and
source (no gain: the only source is `app`).

**V4**: from `app`, `valkey-cli -h <private> -p 6380 ping` gets `NOAUTH` (reached, refused without login); from dev and
uat, a TCP connect to `10.10.x.x:6380` times out; `ss -ltn` on `workers` shows 6380/6381 only on 127.0.0.1 and the
private address.

## R5. Logins and the rules they carry

**Decision**: a file `users.acl` per store, loaded by `aclfile /etc/valkey/users.acl`, rendered by the playbook with
`no_log: true`, mode 0400, owner 999. It holds only SHA-256 hashes (`#<hex>`), never a password. Lines:

- `user default off resetkeys resetchannels -@all`: no login without a name and password;
- one line per product in `environments/products.yml` `cache:` (contracts/store.md "Product login"): its own keys
  `~<p>:*` and channels `&<p>:*`, every command except `@admin`, `@dangerous` (flushes, `KEYS`, `CONFIG`, `SHUTDOWN`,
  `DEBUG`, `MONITOR`, `INFO`…), and those that would see or touch other products' keys or the whole store: `SELECT`,
  `MOVE`, `SWAPDB`, `SCAN`, `RANDOMKEY`, `FUNCTION LOAD|DELETE|FLUSH|RESTORE`, `SCRIPT FLUSH|KILL`;
- `user metrics …`: `PING`, `INFO`, `CLIENT INFO`, `CLIENT SETNAME`, `SLOWLOG GET|LEN`, `LATENCY LATEST`, no key.

**Rationale**: the owner chose one login per product with a key prefix (Q2). Key patterns limit every key a command
names, including keys inside scripts; `SCAN` and `RANDOMKEY` are not limited by them and would show other products'
key names, which may hold user ids. Hashes on disk mean the server's files hold nothing an attacker can log in with;
passwords exist only in the encrypted files, the run's memory and each app's rendered env file (FR-016). A login file
rather than `requirepass` because `requirepass` is one password for the default user, which Q2 excludes.

**Alternatives**: allow `SCAN` (convenient for clients' `scan_iter`, but leaks key names across products; a product
that needs it can ask, and a later change can allow `SCAN` if all products agree); `+@read +@write` lists (shorter
rules miss commands clients need, like `CLIENT SETNAME` and `HELLO`); `ACL SETUSER` at run time (needs an
administrator login and leaves the state in memory only).

**V5**: with a product login, `SET <p>:k`, `GET <p>:k`, `EVAL` on `<p>:k` succeed; `GET <other>:k`, `FLUSHALL`,
`KEYS *`, `SCAN 0`, `SELECT 1`, `CONFIG SET maxmemory 0`, `SHUTDOWN`, `ACL LIST` are refused with `NOPERM`. With
`metrics`, the exporter scrapes with no `NOPERM` in the store's ACL log (`ACL LOG` read by the proof with a temporary
login, R10). Any command the exporter needs beyond the list is added only if it reads no key.

## R6. Passwords: a third engine for the existing workflow

**Decision**: `scripts/databases_model.py` gains an engine `valkey` with logins per environment (`prod`, `staging`):
`metrics`, and each name in a new list `cache: [...]` in `environments/products.yml`. Their files are
`secrets/<env>/valkey/<login>.sops.yaml` (`password: <value>`), encrypted to the environment's key and the recovery key
by new `.sops.yaml` rules. `scripts/passwords.py` makes missing ones, and the `passwords` workflow gains two inputs:
`cache_logins`, once, which writes `cache: []` and makes the two `metrics` files, and `cache`, which adds a name to the
list and makes its two files, each in one pull request. While the line is absent there is no cache login, as the drill's
logins wait for `drill_logins` (spec 005, R7): a list written by hand would need its files in the same pull request,
which only the workflow can make, and it runs from `main` only (corrected during implementation). `scripts/check_secrets.py`
checks the new path's keys. The list starts empty; a cache name follows `PRODUCT_NAME` and `RESERVED` and need not be in
`products:` (a product may want a cache and no database).

**Rationale**: FR-015 and Constitution V (1.2.0): one generated password per file, made in CI with public keys only,
never changed by an ordinary run. A separate list keeps the order safe: the password exists before any configuration
asks for it, and the checks can refuse an app whose cache login has no file (FR-013). Reusing the workflow means adding
a product needs no new workflow (FR-014).

**Alternatives**: one password per environment in `secrets/<env>.sops.yaml` (needs the private key to add a value; the
reason 1.2.0 exists); deriving the list from `config.yml` (staging's file changes before prod's, so prod's password
would be missing until a second run of the workflow).

## R7. Running the stores: a `cache` workflow per environment

**Decision**: `playbooks/cache.yml` (imports `expected-servers.yml`) and a workflow `cache` by hand, with input
`target` (`staging`, `prod`), `drill` (`none`, `fill`, `down`; staging only; quickstart) and `proof` (bool). As in the
`databases` workflow: a `preview` job in the `staging` environment with no key and no secret (`--check --diff`, in the
`servers-prod` queue), then an `apply` job in the target's GitHub environment, which holds only that environment's age
key (prod's waits for the owner's approval and takes the run lock instead of the queue, spec 006). Each run sets up only
its own store. uat runs the playbook through `scripts/uat-test.sh` with target `uat`: both stores on uat with throwaway
passwords made in the run and never written to the repository (FR-017), as `databases.yml` does for uat.

**Rationale**: each environment's passwords are opened only with its own key in its own GitHub environment
(Constitution IV, V); prod changes only with the owner's approval (III); the run queue and lock already enforce
FR-022. A store is a third-party service with its own life (version, ceiling, logins) apart from app releases, as the
AI database is apart from the deploy.

**Alternatives**: adding the stores to `databases` (its preview covers both databases; mixing a cache's restart with
database runs makes each run's blast radius larger, and the owner's question in the draft was answered by "start the
plan" with the draft's choice); running them from `server.yml` (that workflow holds no age key).

## R8. What restarts a store, and what that costs

**Decision**: a change to `valkey.conf` or `users.acl` restarts the store (a handler), which empties it. Adding a
product's login, rotating a password, or a new image therefore empties that environment's cache. The runbook says so,
and the cache workflow's summary names the store it will restart.

**Rationale**: for a cache an empty start is the designed state after any restart (Q1, US5); a reload without restart
needs `ACL LOAD` through an administrator login, which would be one more password on the server able to do everything.

**Alternatives**: an `admin` login for `ACL LOAD` (rejected above); `CONFIG SET` at run time (the file and memory could
disagree; the next restart would decide).

## R9. Health check and the metrics password on the server

**Decision**: each environment's run writes the `metrics` password to `/opt/pons/cache-<env>/metrics/password`,
mode 0440, owner root, group 999, folder 0750. It is mounted read-only into the store (for its health check) and into
Alloy (for the exporter). The health check: `valkey-cli --no-auth-warning --user metrics` with the password from
`VALKEYCLI_AUTH`, read from the file inside the check's own shell, `ping`, expecting `PONG`; every 30 s, 5 retries.

**Rationale**: the default login is off, so an anonymous `PING` gets `NOAUTH`; the check must log in. The password in an
environment variable of a short-lived process is never on a command line or in `ps` (FR-016), and in a file only on
the server, readable by root and the store's group. Writing it from the cache run (which holds that environment's key)
keeps the monitoring workflow from needing staging's key; Alloy, which runs as root, reads both environments' files.
`metrics` sees statistics and no key, so its spread to Alloy gives nothing a key-holder does not already have.

**Alternatives**: a TCP check without login (proves the port, not the login file); a separate `health` login (one more
password for the same right).

**V6**: `VALKEYCLI_AUTH` is honoured by the pinned `valkey-cli` (else `REDISCLI_AUTH`, which Valkey keeps for
compatibility); the health check turns `unhealthy` when `users.acl` lacks `metrics`.

## R10. Monitoring and alerts

**Decision**: in `config.alloy.j2`, two `prometheus.exporter.redis` blocks (`cache_prod`, `cache_staging`) with
`redis_addr` = `127.0.0.1:<port>` (built: Alloy runs in the host's network, so no firewall rule is involved),
`redis_user = "metrics"`, `redis_password` from a `local.file` with `is_secret` (built: as the databases' connection
strings; it needs no exporter-specific file option), `config_command = "-"` (no `CONFIG GET`), scraped every 60 s,
relabelled `job="cache"`, `env="prod"` (built: the label every other rule uses) or
`"staging"`, and kept to a fixed list of metrics (contracts/alerts.md). The cache role writes
`/var/lib/pons/metrics/cache-<env>.prom` with `pons_expected_container{project="cache-<env>",service="valkey"} 1`, so
the existing `ServiceDown` and `ServiceRestarting` cover the stores. A rule file `rules/cache.yml` adds
`CacheNotAnswering`, `CacheMemoryNearCeiling` and `CacheEvicting`, with `promtool` tests. The overview dashboard gains
a row: memory against ceiling, evictions, connections, hits and misses per environment. Logs reach Loki as every
container's do.

**Rationale**: FR-018, FR-019, Constitution IX. The expected-container list is how specs 003 and 006 alert on a stopped
container; `redis_up` adds a store that runs but refuses the exporter (a wrong login file). Labels: `env`,
`server`, `service`, `db` (only `db0`); no key names (the exporter's key-checking options stay off).

**Alternatives**: a separate `redis_exporter` container (more memory; Alloy embeds the same exporter); per-command
metrics (bounded but some hundred series per store for no alert).

**V7**: Alloy's embedded exporter accepts `redis_user` and `redis_password_file` in the pinned Alloy version; the fixed
metric list exists under those names (`redis_memory_used_bytes`, `redis_memory_max_bytes`, `redis_evicted_keys_total`,
`redis_connected_clients`, `redis_up`…).

## R11. How an app asks for it

**Decision**: an app's entry in `environments/<env>/config.yml` takes `cache: <login>`, like `database: <name>`. The
deploy opens `secrets/<env>/valkey/<login>.sops.yaml` and adds to each of the app's containers
`REDIS_URL=redis://<login>:<password, URL-encoded>@<workers' private address>:<port>/0` and `REDIS_PREFIX=<login>:`.
`scripts/versions.py` reserves both names and refuses a `cache:` login that is not in `products.yml`'s `cache:` list or
has no password file. The deploy reads `workers`' address from its facts, as the firewall does.

**Rationale**: FR-012 to FR-014. `REDIS_URL` is what Redis and Valkey clients accept in every language fabrica uses; a
prefix setting lets an app build its keys without hard-coding its own name. Several apps may share one login (one
product's API and worker) by naming the same one.

**Alternatives**: `VALKEY_URL` (fewer client libraries read it); host, port and password as three settings (more for
fabrica to assemble; the database is given as one URL too).

## R12. The proof without a product

**Decision**: `playbooks/cache-proof.yml`, run by the `cache` workflow with `proof: true`, adds two temporary logins
(`proofa`, `proofb`, prefixes `proofa:`, `proofb:`) with passwords made in the run's memory, restarts the store with
them, runs throwaway `valkey-cli` containers from the pinned image on `app` and on `workers` (on the store's own
network and on the host's), records each result as pass or fail, then restarts the store without them. The fill drill
writes 10 KB values under `proofa:` with `valkey-benchmark` until three times the ceiling has been written; the down
drill stops the store and waits for `ServiceDown`, then starts it. dev's check runs `nc -z -w 5` from dev (started with
the `dev` workflow) to `workers`' private address; uat's from `scripts/uat-test.sh`.

**Rationale**: no product needs the store yet (spec Assumptions), and `pons-test` waits on fabrica. Temporary logins
with in-memory passwords leave no secret anywhere, and the restart they need costs nothing while no product uses the
store. Cross-environment refusal: the staging run's temporary password against prod's store, and the reverse in the
prod run, show each environment refused with the other's credentials (SC-002).

**Alternatives**: proof logins in the `cache:` list (passwords committed for a test, then removed); waiting for the
first product (the brief's done criteria would wait on fabrica).

## R13. Memory budget and the constitution

**Decision**: the build guide's `workers` table gains "Valkey cache, Compose projects `cache-prod` and `cache-staging`:
128 MB + 64 MB", and the worker share falls from about 2.55 GB to about 2.36 GB. Planned total of named items on
`workers`: 512 + 512 + 256 + 64 + 1024 + 192 + 410 + 256 + 192 = 3418 MB, 56% of 6 GB (Constitution VIII: under 85%).
The constitution's Runtime row lists the two projects: a PATCH amendment (1.2.1), wording only.

**Rationale**: Constitution VIII and its Technical Constraints table, which names every Compose project.
