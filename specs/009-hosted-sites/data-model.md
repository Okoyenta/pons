# Data Model: Hosted Sites (spec 009)

## Site entry (`environments/prod/sites.yml`)

`sites:` maps a name to an entry. Name: `[a-z][a-z0-9-]{1,30}`. Unknown fields are refused. A field is added to the
schema in the delivery step that uses it, not before (Constitution XI).

| Field | For | Rule |
|---|---|---|
| `host` | all | One label below a name in `site_domains`, or the domain itself if listed with `apex: true`. Not in `reserved_hostnames`, not a product address, unique |
| `on` | all | `app` or `pages` |
| `image` | from an image; built programs | `<registry>/<path>@sha256:<64 hex>`, or `fabrica/sites@sha256:...` |
| `tag` | with `image` | For people only |
| `source`, `commit` | from a repository | `https://` address of a public repository; the full 40-digit commit |
| `ref` | with `source` | The tag given; for people only |
| `slot` | `app` | 0 to 49, unique; given by `site-prepare` |
| `port` | `app` | The container's port, 1 to 65535 |
| `health` | `app` | A path starting with `/` |
| `memory` | `app` | `32m` to `512m`; all entries together at most 1024 MB |
| `wait` | `app`, optional | Seconds until healthy, at most 300; default 60 |
| `settings` | `app`, optional | Name `[A-Za-z_][A-Za-z0-9_]*` to text on one line; refused if it looks like a secret |
| `writable` | `app`, optional | Absolute folders, at most 8; includes every volume the image declares |
| `accept` | `app`, optional | List of `id` (`CVE-...` or `GHSA-...`), `reason`, `digest` |
| `files` | `pages` from an image | Absolute folder inside the image |
| `build`, `output` | `pages` from source | One command line; a relative folder |
| `published` | `pages` | `<deployment>.<project>.pages.dev`, written by `site-prepare` |

`secrets`, `database` and `volumes` are refused by name with "not offered yet" (FR-005).

**Looks like a secret** (FR-034): `SECRET_WORDS` of `scripts/versions.py` compared without regard to case, or a value in a
known credential form (private key block, `ghp_`, `github_pat_`, `AKIA`, `sk-`, a URL holding a password). The message
names the setting only.

## Derived

| Value | From |
|---|---|
| Compose project, folder | `site-<name>`, `/srv/pons/sites/<name>/` |
| Bridge | `site-<slot>` |
| Ports | `a`: 21000 + 2 × slot; `b`: one more |
| Configuration label `pons.config` | SHA-256 of the entry's fields that affect the container, and of the Compose template |
| Route file | `/etc/caddy/sites/site-<name>.caddy` |

## On `app`

- `/srv/pons/sites/<name>/<slot>.yml`: the live slot's Compose file; no secret, but mode 0640.
- `/var/lib/pons/metrics/site-<name>.prom`: the expected container, for `ServiceDown`.
- `/etc/pons/sites/site-<name>`: port, host and path of one live program, read by `pons-site-health`.
- `/var/lib/pons/metrics/site-health.prom`: `pons_site_unhealthy{project}`.

## States of a program

`absent` → `starting` (free slot, no route) → `live` (route switched) → `replaced` (stopped, removed).

| From | Event | To |
|---|---|---|
| absent | healthy in time | live |
| absent | not healthy in time | absent; the run fails, naming the site |
| live | entry unchanged | live; nothing touched |
| live | entry changed, new slot healthy | the new one live, the old one replaced |
| live | entry changed, new slot not healthy | the old one stays live; the new one is removed; the run fails |
| live | too little free memory for both | live; the run fails before starting anything |
| live | entry removed | absent |

Changing only `host` rewrites the route and starts no container. One site's failure does not stop the next site; the run
fails at the end and names each.
