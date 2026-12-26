# Role `cache`

One environment's Valkey cache on `workers` (spec 007, contracts/store.md). `playbooks/cache.yml` runs it once per
store of the run: the target's store for `staging` or `prod`, both for uat's test.

A cache only: nothing is written to disk (`save ""`, `appendonly no`, no volume, read-only container), and a restart
empties it. At its data ceiling it evicts the least recently used keys (`allkeys-lru`). An app must work, more slowly,
with an empty or absent cache (contracts/app-settings.md).

| What | Where |
|---|---|
| `/opt/pons/cache-<env>/compose.yml`, `valkey.conf` | the Compose project `cache-<env>` and its settings; no secret |
| `/opt/pons/cache-<env>/users.acl` | the logins, SHA-256 hashes only; 0400, owner 999 |
| `/opt/pons/cache-<env>/metrics/password` | the `metrics` login's password, for the health check and Alloy; 0440 root:999 |
| `/var/lib/pons/metrics/cache-<env>.prom` | the store must run (spec 003's `ServiceDown`); not on uat |

| Variable | From |
|---|---|
| `cache_image` | `defaults/main.yml`, pinned by digest (research.md R1) |
| `cache_stores` | `inventory/group_vars/all.yml`: each store's port, container limit and data ceiling |
| `cache_environment`, `cache_store`, `cache_logins`, `cache_passwords` | `playbooks/cache.yml`, from `scripts/databases_model.py` and `secrets/<env>/valkey/` |

**Restarts** (research.md R8): a store reads `valkey.conf` and `users.acl` only when it starts, so a change to either,
to `compose.yml` or to the image restarts it, empty. Adding a product's login is such a change. A run that changes
nothing restarts nothing.

A preview (check mode) compares the folders, `valkey.conf`, `compose.yml` and the expected-container file. It reads no
password, so it leaves out `users.acl` and the metrics password.
