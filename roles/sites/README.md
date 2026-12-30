# Role `sites`

The hosted sites of `environments/prod/sites.yml` on `app` (spec 009, contracts/server.md). `playbooks/sites.yml` runs it with
the plan of `scripts/sites.py --plan`; on uat with `tests/data/sites-uat*.yml`. Runbook: `site-*`.

Each site is a Compose project of its own, `site-<name>`, with two slots, `a` and `b`, on ports 21000 + 2 × its `slot` and
the next. The live slot is the one its route names. A changed entry starts in the other slot, takes the route once it
answers, and only then is the old one stopped; if it never answers, it is removed and the old one keeps serving. One site's
failure does not stop the next; the run fails at the end and names each.

| What | Where |
|---|---|
| `/srv/pons/sites/<name>/<slot>.yml` | the live slot's Compose file; no secret |
| `/etc/caddy/sites/site-<name>.caddy` | the route; its port says which slot is live |
| `/etc/pons/sites/site-<name>` | port, host and path that `pons-site-health` asks every minute |
| `/var/lib/pons/metrics/site-<name>.prom` | the container must run (spec 003's `ServiceDown`) |
| `/var/lib/pons/metrics/site-health.prom` | `pons_site_unhealthy{project}`, for `SiteUnhealthy` |

| Variable | From |
|---|---|
| `sites_plan` | `playbooks/sites.yml` |
| the rest | `defaults/main.yml` |

**Changes nothing** when a site's container carries the label the plan gives it (`pons.config`: the image, port, memory,
settings, writable folders, and the Compose template). A new address or health page alone starts no container.

**Needs** the `server` base first: without the firewall's `site-*` rules it starts nothing.

A preview (check mode) shows the files, routes and containers that would change, and fetches and starts nothing.
