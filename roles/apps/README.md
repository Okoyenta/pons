# apps

One environment's apps on production's two servers (spec 006, research.md R4). Run only by `playbooks/deploy.yml`,
which works out the plan on the runner (`scripts/apps_plan.py`) and reads the secrets; this role reads none itself.
A container's environment file holds its app's secrets, `DATABASE_URL` for an app with `database:`, and `REDIS_URL`
and `REDIS_PREFIX` for an app with `cache:` (spec 007: that name's login in this environment's cache on `workers`).

On each server, a step at a time on both, and a failure anywhere stops both:

1. `login.yml`: the registry's login, through Docker's API.
2. `render.yml`: `/srv/pons/ai-<env>/compose.yml` (no secret) and one `<container>.env` per container (0600, never
   shown); the project's own network; files of containers no longer configured are removed.
3. `pull.yml`: every image by its digest; refuses one that is not arm64 or has no health check.
4. `migrate.yml`: each app whose migration digest changed runs its command once, before any container changes.
   `<app>.migrated` holds the digest whose migration passed.
5. `up.yml`: Compose recreates what changed and waits until healthy; a server with no container of the environment
   left stops the project and removes its folder.
6. `routes.yml` (on `app`): `/etc/caddy/sites/<env>.caddy`, checked with `caddy validate` before a reload; the old
   routes are put back if it fails.
7. `smoke.yml` (on `app`): each API answers `/health` with `"status":"ok"` through the proxy.
8. `expected.yml`: `/var/lib/pons/metrics/apps-<env>.prom`, for ServiceDown.

A preview (`--check`) reads no secret: it shows the Compose files, routes and lists that would change, and says that
environment files are not compared. Nothing is rolled back: see `docs/runbook.md` `deploy-failed`.
