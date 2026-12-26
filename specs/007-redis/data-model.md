# Data model: Redis for apps (spec 007)

What the repository holds and what the runs make from it. No secret value appears here or in any file but the
encrypted ones.

## Store

One per environment, on `workers` (uat: both, for the test).

| Field | prod | staging | Rule |
|---|---|---|---|
| Compose project | `cache-prod` | `cache-staging` | `cache-<env>`; folder `/opt/pons/cache-<env>/` |
| Image | `cache_image` | same | one value in `roles/cache/defaults/main.yml`, `valkey/valkey:<version>@sha256:<index>`; arm64 checked (research R1) |
| Port on `workers` | 6380 | 6381 | published on `127.0.0.1` and the private address; container port 6379 |
| Container limit | 128m | 64m | `cache_stores.<env>.memory`; the build guide's budget |
| Data ceiling | 90mb | 44mb | `cache_stores.<env>.maxmemory`, 70% of the limit (R3); the checks refuse more than 75% |
| Eviction | `allkeys-lru` | same | fixed (spec Q1) |
| Persistence | none | none | `save ""`, `appendonly no`, no volume, read-only container (R2) |
| Logins | `metrics`, each `cache:` name | same | from the model (below) |

Defined once in `inventory/group_vars/all.yml` as `cache_stores: {prod: {...}, staging: {...}}`; the playbook sets up
the target's entry only.

**States**: absent → running (first run) → restarted empty (any change to `valkey.conf`, `users.acl` or image; a
reboot; a crash) → running. There is no state with data that must be kept.

## Cache login

| Field | Rule |
|---|---|
| `name` | `metrics`, or a name in `environments/products.yml` `cache:`: lower-case letters and digits, 2 to 20, starting with a letter, not in `RESERVED` (`ai`, `backup`, `metrics`, `keycloak`, `killbill`, `drill`) and not `proofa`/`proofb` (reserved for the proof) |
| `environment` | `prod` or `staging`: every name has one login in each |
| `kind` | `product` or `metrics` |
| `prefix` | product: `<name>:`; metrics: none |
| `file` | `secrets/<env>/valkey/<name>.sops.yaml`, one key `password`, 40 characters from `scripts/passwords.py`'s alphabet (letters, digits, `-_.~`: safe in a URL unencoded) |

Made by `scripts/passwords.py` (the `passwords` workflow), never by a run. Listed by `scripts/databases_model.py` under
`valkey.logins`, next to `mysql` and `postgres`. `scripts/check_secrets.py` requires a file for each and no file
without a login.

**Rules on the server** (contracts/store.md): a product login reaches `~<name>:*` and `&<name>:*` with every command
but the refused ones; `metrics` reaches no key. `default` is off.

## Products list

`environments/products.yml` gains one line, `cache: []`, after `products:`, written by the `passwords` workflow's
`cache_logins` together with the two `metrics` files. While it is absent there is no cache login. A name in `cache:` may or may not be in
`products:`. Removing a name removes its login from both stores on their next runs; its password files are removed in
the same pull request.

## Cache request (app configuration)

`environments/<env>/config.yml`, per app: `cache: <name>` (optional). Checked by `scripts/versions.py`:

- `<name>` is in `products.yml` `cache:` and `secrets/<env>/valkey/<name>.sops.yaml` exists;
- the app's `settings` and secrets do not set `REDIS_URL` or `REDIS_PREFIX` (reserved, like `DATABASE_URL`).

## Store settings (what an app receives)

| Setting | Value | Where |
|---|---|---|
| `REDIS_URL` | `redis://<name>:<password, URL-encoded>@<workers' private address>:<port>/0` | each container's env file, mode 600, root; never in a log or summary |
| `REDIS_PREFIX` | `<name>:` | same file |

## Files on `workers`

| Path | Mode | Holds |
|---|---|---|
| `/opt/pons/cache-<env>/compose.yml` | 0644 root | the service, no secret |
| `/opt/pons/cache-<env>/valkey.conf` | 0644 root | settings, no secret |
| `/opt/pons/cache-<env>/users.acl` | 0400, owner 999 | login rules with SHA-256 hashes only |
| `/opt/pons/cache-<env>/metrics/password` | 0440 root:999, folder 0750 | the `metrics` password, for the health check and Alloy |
| `/var/lib/pons/metrics/cache-<env>.prom` | 0644 root | the expected container, for `ServiceDown` |

The previews (`--check --diff`, drift) compare all but `users.acl` and `metrics/password`, whose content needs the
passwords; their tasks are `no_log` and skipped in check mode, as in `databases.yml`.
