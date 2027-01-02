# Brief 16: Developing fabrica on the dev server

## Goal
Let the owner work on fabrica from any browser on `dev`, as on pons: clone it, run its web apps and APIs,
see them in the browser and run their tests, with dev still holding no credential that can push and no path
to prod or its data.

## What
- **fabrica's tools on dev**, listed in `inventory/group_vars/role_dev.yml` like the others (runbook
  `dev-tool-add`): pnpm through Corepack, at the version fabrica's `package.json` pins; uv for Python; rustup
  for Rust only once fabrica has a Rust service. Node.js LTS is already there.
- **Seeing a running app**: a dev server started in an editor terminal opens through code-server's own port
  forwarding, `https://vscode.appliedintelligent.com/absproxy/<port>/`, behind the same Access login. No new
  hostname, no new route and nothing listening outside the server. The runbook says how to set Vite's base
  path and live reload for it.
- **Local databases for an API**: fabrica's local stack (`tools/dev/compose.yml`: MySQL, PostgreSQL with
  pgvector, MinIO, Keycloak with test realms) holds only local test data. How it runs on dev is the main open
  question below.
- **Limits**: all of it runs in the agents' share (`dev-agents.slice`, 3 GB today) so a build or a database
  cannot freeze the editors. The runbook says which parts fit at once.
- **Disk**: `node_modules`, pnpm's store and the databases' data live in the owner's home on dev's 50 GB.
  `dev-disk-full` gains the cleanup steps.
- **Getting code in and out**: the read-only git token must cover fabrica (the owner widens it when fabrica
  goes private). Work leaves through `dev-work-out`, as for pons.

**In scope:** the tools above; the database choice below; runbook entries (`dev-fabrica-start`,
`dev-preview`, changes to `dev-work-out` and `dev-disk-full`); a short proof.
**Out of scope:** fabrica's code and its compose file (fabrica); CI on dev (brief 10, parked while fabrica
stays public); mobile builds (they need a laptop, as fabrica's guide says); image builds and publishing
(GitHub's runners); any prod or staging credential on dev; monitoring and backups of dev (Constitution IX).
**Waiting on:** brief 7 only. terra only if the database choice needs a change to `docs/pons/dev-role.md`.
**Open questions:**
- **How the local databases run.** Docker is ruled out: spec 008 keeps it off dev, and terra's contract
  says the `docker` group is an administrator right (W1). The choices:
  1. **Rootless Podman** running fabrica's same compose file as `ubuntu`, with no daemon and no group.
     Closest to the laptop. Check that its containers stay inside `dev-agents.slice` and do not escape to
     the user's own slice, and that it needs no change to terra's contract.
  2. **Ubuntu's own PostgreSQL (with pgvector) and MySQL packages**, listening on `127.0.0.1` only, started
     on demand, not at boot. Lighter, but it differs from the compose file, and MinIO and Keycloak are left
     out.
  3. **None on dev**: web work and tests with no database on dev; anything that needs one on the laptop.
- Whether the full stack fits: MySQL, PostgreSQL, MinIO and Keycloak together take about 2 to 2.5 GB, inside
  a 3 GB share that the agents also use. Likely answer: one database at a time, Keycloak only when needed.
- Whether `/absproxy/` serves Vite's live reload (a websocket) well enough, or the app needs its own
  settings for it.
- fabrica's guide names the compose file `tooling/dev/compose.yml` in one place and `tools/dev/compose.yml`
  in another. fabrica fixes it; the runbook uses whichever it keeps.

## Why
The dev server exists so the owner can code from anywhere, but today it only suits pons: fabrica's package
manager is missing and its APIs cannot start without their databases. fabrica is where the products are, so
this is where most of the coding will happen. Keeping it on dev, not the laptop, keeps agents and
experiments away from everything else, and dev's network already has no path to prod.

## Prompt for /specify
Let the owner work on our application code on the development server from any browser. The server gets the
extra tools that code needs, listed in the repository with the others, and a way to run its local test
databases there without giving anyone administrator rights. An app started in the editor can be opened in the
browser through the editor's own address, behind the same access login, with nothing new listening outside
the server. Everything it runs shares the agents' memory limit, so the editors never freeze. The code comes in
with the existing read-only token and leaves the way pons's does, because dev still cannot push. Done means:
the owner clones the code, starts a web app and an API with its database, opens both in the browser behind the
login, and runs their tests; the editors stay responsive throughout; nothing new listens publicly; a second run
changes nothing; and the server still cannot reach prod or its databases. Continuous integration on the
server, mobile builds and the application code itself are not part of this. The cost is zero.
