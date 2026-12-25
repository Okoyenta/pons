# Data Model: Release Pipeline

Files in the repository and what they become on the servers. Schemas in full: [contracts/versions.md](contracts/versions.md).

## Version file — `environments/<env>/versions.yml`

One per environment (`staging`, `prod`). Changed by the release bot (staging), by promotions and by reverts.

| Field | Rule |
|---|---|
| `images.<image>` | key: a repository name in `registry_repositories` (`pons-test`) |
| `.version` | text, for people; never decides what runs |
| `.digest` | `sha256:` and 64 lower-case hex digits; decides what runs |

Checks: every image used by the environment's configuration has an entry, and every entry is used. In `prod`, every
digest appeared in staging's file on `main` (research.md R3).

**Protected set** (R9): per environment and image, the digest now and the digest before its last change on `main`.

## App configuration — `environments/<env>/config.yml`

One per environment; the whole definition of every app there.

| Field | Rule |
|---|---|
| `apps.<app>` | `[a-z][a-z0-9-]{1,30}`; the product name in addresses (`<app>-api…`) |
| `.database` | optional: a product of `environments/products.yml`; gives `DATABASE_URL` for `<product>_<env>` |
| `.migrate` | optional: `{image, command}`; run before the switch when that image's digest changes |
| `.settings` | plain values for every container's env file; no secret (checked against known secret names) |
| `.secrets` | optional: names of keys in `secrets/<env>/apps/<app>.sops.yaml` passed to the containers |
| `.containers.<name>` | `api` or `worker` |
| `..image` | an image of the version file |
| `..server` | `app` or `workers` |
| `..command` | optional |
| `..port` | `api` only: the container's port, and `host_port` on `127.0.0.1` (unique across both environments) |
| `..memory` | required, for example `64m` |
| `..health` | optional: a health check command, when the image has none |
| `..metrics_port` | optional: Alloy scrapes `/metrics` there |
| `..wait` | optional: seconds to wait for health, default 300 |

Derived per environment: Compose project `ai-<env>`, network `ai-<env>`, container `<app>-<name>`, address
`<app>-api.appliedintelligent.com` (prod) or `<app>-api-staging.appliedintelligent.com` (staging), `APP_ENV=<env>`.

## Release rule — `environments/release.yml`

| Field | Rule |
|---|---|
| `bot` | the release bot's GitHub login, `<name>[bot]` |
| `file` | `environments/staging/versions.yml`, the only file it may change |

## App secrets — `secrets/<env>/apps/<app>.sops.yaml`

Optional, one file per app and environment, encrypted to that environment's key and the recovery key; can be made with
the public key only (spec 004's pattern). `check_secrets.py` accepts the new path.

## On the servers

| Path | What | Mode |
|---|---|---|
| `/srv/pons/ai-<env>/compose.yml` | the project's containers on this server | 0644 root |
| `/srv/pons/ai-<env>/<container>.env` | settings, secrets, `DATABASE_URL` | 0600 root |
| `/etc/caddy/sites/<env>.caddy` | `app` only: the environment's routes | 0644 root |
| `/var/lib/pons/metrics/apps-<env>.prom` | expected containers | 0644 root |
| `/var/lib/pons/run-lock/` | first server of the set: the run lock, `holder` file (token, run address, start, limit) | 0700 root |

## Deploy run

States, in order; a failure ends the run in **failed** with the step named.

| State | Entered when | Failure leaves |
|---|---|---|
| checked | versions and promotion checks pass | nothing changed |
| previewed | `--check --diff` shown (prod: in its own job before approval) | nothing changed |
| approved | prod only: owner approved; prod files unchanged since the preview | nothing changed |
| locked | run lock taken | nothing changed |
| pulled | logged in, files rendered, images pulled, arm64 and health checks present | new files on disk, old containers running |
| migrated | each changed app's migration passed | old containers running; a failed migration's partial change is the app's (expand only) |
| switched | Compose up with wait: all changed containers healthy | new containers, possibly unhealthy (no automatic rollback) |
| answered | every API's `/health` through the proxy says `"status":"ok"` | new containers running, not answering |
| done | expected containers written, lock released | |

## Run lock

| Field | Rule |
|---|---|
| place | `/var/lib/pons/run-lock` on `app` (production's set), `uat`, `dev`; kept across reboots |
| taken | `mkdir` succeeds; `holder` written |
| wait | every 20 s, up to 50 min and at most half of the job's time left (`PONS_JOB_DEADLINE`), then fail naming the holder |
| stale | held longer than its holder's limit (`PONS_RUN_LOCK_HOLD`: 65 min by default, the job's timeout and 5 min where longer): taken over with a warning |
| released | the script's exit, whatever its result |
