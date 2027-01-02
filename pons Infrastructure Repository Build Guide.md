# pons: Deployment Repository Build Guide

Dec 12, 2026 · @Evaristus Okoyenta · Draft: nothing in pons is built yet

## Summary

pons is the deployment repository, "the bridge" from fabrica (the apps) to terra (the ground they run on). It works like a Kubernetes manifests repository without Kubernetes. Version files say which image of each app runs where, and GitHub Actions runs Ansible to make the servers match them.

pons starts where terra stops, at the operating system. terra hands over running, reachable Ubuntu servers with `cloudflared` already connected. pons installs and configures everything on them, for our own apps and for third-party services alike.

**What pons deploys, and what it does not.** Each product has three parts. Its **web app** (Vite and TanStack, static files) runs on Cloudflare Pages, and its **mobile apps** (the same web app wrapped with Capacitor) ship through the app stores: fabrica deploys both, and pons never sees them. pons deploys what runs on our servers: each product's **API** (Express), its **workers**, any Python or Rust services, and the shared services (Keycloak, Kill Bill, PostgreSQL, monitoring).

Goals for the first version:

- Staging and prod run as two separate Docker Compose projects on the prod servers, with separate databases. One shared Keycloak and one shared Kill Bill serve both, kept apart by a realm and a tenant per environment.
- A version bump from fabrica deploys to staging by itself. Prod changes only when the owner merges a prod bump and starts the deploy.
- The same image (same digest) is promoted from staging to prod. Rollback means reverting the version commit.
- Every database is dumped to Cloudflare R2 every night, and a restore has been tested.
- Server-level changes (OS, Docker, Caddy, host firewall) are tested on terra's throwaway uat server before they reach prod.

| pons owns | pons does not own |
| --- | --- |
| OS packages, users, SSH settings, unattended upgrades, swap, host firewall | Servers, disks, networks, NSGs, NAT, DNS, tunnels, Access (terra) |
| Docker and Docker Compose; the Compose projects `ai-prod`, `ai-staging`, `ai-shared`, `monitoring` | Application code and images, in any language (fabrica) |
| Running the APIs, workers and services on the servers | Web apps on Cloudflare Pages and mobile apps in the stores (fabrica) |
| Caddy (local reverse proxy behind the tunnel; routes each hostname) | TLS certificates (Cloudflare terminates TLS) |
| The shared Keycloak and Kill Bill, their realms and tenants | The MySQL DB system itself and its admin password (terra) |
| Databases and users inside MySQL; the AI PostgreSQL (pgvector) on `workers` | The container registry, R2 and media buckets, and their rules (terra) |
| Nightly backups to R2, and the restore playbook | Registry, media and backup keys (terra's bootstrap) |
| Prometheus, Alertmanager, Loki, Grafana, Alloy, exporters, business dashboards | OCI alarms, Better Stack monitors and the heartbeat itself (terra) |
| App configuration and app secrets, analytics keys included | Event tracking code and Google Analytics on the sites (fabrica) |
| `cloudflared` package upgrades (never its config or token) | `cloudflared`'s install, token and routes (terra) |
| The `dev` role on the dev server (T3 Code, code-server) | Starting and stopping the dev server (terra's `dev` workflow) |

**Rule of thumb** (decided 4 Dec 2026): a resource rented from a cloud provider goes in terra; software that runs on it goes in pons. If pons needs a new hostname, port route, bucket, secret or permission, that is a linked terra change.

## Decisions (12 Dec 2026)

| Question | Decision |
| --- | --- |
| Container registry | **OCI Container Registry** in `eu-frankfurt-1` (`ocir.eu-frankfurt-1.oci.oraclecloud.com`): the private store for Docker images. fabrica's CI pushes each API, worker and service image there; the servers pull from it. Expected cost is 0 USD: terra assumes stored images share the account's 20 GB of free Object Storage with the media buckets, and warns at 16 GB (the 500 GB Oracle quotes is a service limit, not a free amount; terra spec 015). Servers pull through the service gateway without leaving OCI. GitHub's free plan allows only 500 MB of private package storage and 1 GB of transfer a month |
| Keycloak and Kill Bill for staging | **Shared.** One Keycloak with realms `prod` and `staging`; one Kill Bill with tenants `prod` and `staging`. Saves about 1 GB on `app`; upgrades are tested on uat first because they hit both environments |
| Where each part runs | **Web apps on Cloudflare Pages** (fabrica). **APIs (Express) on `app`.** Agents, scheduled jobs and CPU-heavy work on `workers`, as `<app>-worker` containers. Mobile apps (Capacitor) in the app stores |
| URLs | A subdomain per product. Web app: `<app>.appliedintelligent.com` (prod) and `<app>-staging.appliedintelligent.com` (staging), on Pages. API: `<app>-api.appliedintelligent.com` and `<app>-api-staging.appliedintelligent.com`, on `app`'s tunnel. Names use hyphens, not extra dots: Cloudflare's free certificate covers only one level below the domain |
| Prod deploy approval | The owner merges the prod bump, then starts the prod deploy by hand and approves it in GitHub, the same as terra's applies |
| Analytics | **Google Analytics 4** for the company site and blogs; PostHog Cloud EU for product analytics in the web and mobile apps (first 1 million events a month free; separate prod and staging projects); Grafana dashboards for business figures from MySQL and Kill Bill |
| Still open | The site and blog domains (also blocks terra's Pages work); what each product needs (databases, jobs, billing, login) |

## What terra hands over

Everything in this section is already built and applied in terra (see terra's build guide, "Status"). Changing any of it is a linked change in both repositories.

**Servers**

| Server | Env | Size | Network | Hostnames through its tunnel today |
| --- | --- | --- | --- | --- |
| `prod-app` | prod | 1 core, 6 GB, 50 GB | 10.10.1.0/24 | `appliedintelligent.com` and `staging.appliedintelligent.com` → `http://localhost:80` (public); `ssh-app` |
| `prod-workers` | prod | 1 core, 6 GB, 50 GB | 10.10.2.148 | `grafana.appliedintelligent.com` → `http://localhost:3000` (Access, people); `ssh-workers` |
| `uat-uat` | uat | 1 core, 6 GB, 50 GB | 10.20.1.0/24 | `ssh-uat`; exists only during a test, destroyed after 3 hours at most |
| `dev-dev` | dev | 1 core, 6 GB, 50 GB | 10.30.1.0/24 | `ssh-dev`, `code` → `127.0.0.1:3773`, `vscode` → `127.0.0.1:8080` (Access, owner); runs non-stop since 2026-12-28 (terra #117) |

All servers are `VM.Standard.A1.Flex` (Arm), Ubuntu 24.04 aarch64, user `ubuntu`, no public IP. They reach the internet outward through a NAT gateway and Oracle services through a service gateway. Inside a VCN, the `internal` NSG allows all TCP between servers. dev and uat cannot reach prod.

**Tags** on every instance: `env` (prod, uat, dev), `role` (app, workers, uat, dev), `stack`, `managed_by = terra`.

**Managed services**

| Service | Where | Notes |
| --- | --- | --- |
| MySQL HeatWave (`MySQL.Free`, 50 GB fixed) | `10.10.2.20:3306` | Reachable only from `app` and `workers`. Admin password in `prod-vault` as `pons-mysql-admin`. Storage alarm at 70%. Maintenance Sunday 05:00 UTC; Oracle upgrades it automatically. No Oracle backups beyond 1 day, so pons's dumps are the real backup |
| Media buckets | `ai-media-prod` (versioned, 30 days), `ai-media-staging` | S3-compatible endpoint from output `media_s3_endpoint`; keys in `prod-vault` as `pons-media-prod-s3`, `pons-media-staging-s3` |
| R2 backup buckets | `ai-backups-prod` (expire 30 days, **locked 30 days**), `ai-backups-staging` (expire 7 days) | Endpoint from global output `r2_endpoint`; keys in `prod-vault` as `pons-r2-backup-prod`, `pons-r2-backup-staging` |
| Better Stack heartbeat | paused | Address in `prod-vault` as `pons-betterstack-heartbeat`; terra switches it on once Alertmanager sends signals |
| Alert mail | OCI Email Delivery | Login in `prod-vault` as `pons-alert-mail-smtp`; sends only as `monitoring@alerts.appliedintelligent.com` |
| Backup heartbeats | six, paused | Addresses in `prod-vault`, one per job; terra switches each on once its job signals |
| Image registry | OCI Container Registry | Fetch-only login in `prod-vault` as `pons-registry-fetch`; first repository `fabrica/pons-test` |

**Credentials pons holds or reads**

| Credential | Made by | How pons gets it |
| --- | --- | --- |
| OCI API key of `pons` (prod servers) | terra bootstrap | GitHub environments `staging`, `prod` and `shared`. Rights: list instances in `ai/prod` and read the prod vault's `pons-*` secrets. Nothing else |
| OCI API key of `pons-uat-dev` (uat and dev) | terra bootstrap | GitHub environments `uat` and `dev`. Rights: list instances in `ai/uat` and `ai/dev` and read their `pons-access-ci`. No prod secret |
| CI Access service token | terra | Vault secret `pons-access-ci` (prod and dev vaults; uat's in `uat-vault`). Lets CI pass Cloudflare Access to the `ssh-*` hostnames |
| SSH private keys `pons-ci` (prod servers) and `pons-ci-uat-dev` (uat and dev) | the owner | The same environments as the matching OCI key |
| Everything else above (`pons-mysql-admin`, `pons-media-*-s3`, `pons-r2-backup-*`, `pons-betterstack-*`, `pons-alert-mail-smtp`, `pons-registry-fetch`) | terra / bootstrap | Read from the vault at run time, never copied into the repository |

terra's outputs (`server_private_ips`, `mysql_endpoint`, `media_buckets`, `media_s3_endpoint`, `object_storage_namespace`, `r2_buckets`, `r2_endpoint`, `registry_host`, `registry_repositories`, `product_apis`, the `*_secret_id`s) hold no credentials. They rarely change. Copy them into `inventory/group_vars/` by PR, so each change is reviewed.

**Linked terra work.** All of it is applied (16 Dec 2026, terra specs 011 to 016). Each part has a contract in terra's `docs/pons/`, which wins over this guide on names, addresses and secrets. Some of terra's own proofs are still open; each brief lists the ones to close first.

| terra gives pons | Contract (`terra/docs/pons/`) | pons brief |
| --- | --- | --- |
| Two credential sets, prod apart from uat and dev | `credentials.md` | 1 |
| A mail login for alerts | `alert-mail.md` | 3 |
| Six backup heartbeats | `backup-heartbeats.md` | 5 |
| `auth` and `auth-admin`, and the sign-in monitor | `auth-addresses.md` | 11 |
| The private image registry and a fetch-only login | `image-registry.md` | 6 |
| API addresses per product (first: `lumen`) and the API monitor | `product-addresses.md` | 7 |
| The dev server and its two addresses | `dev-role.md` | 9 |

## Accounts and prerequisites

- **GitHub:** the `pons` repository, public since 16 Dec 2026, with a protected `main` and the owner as required reviewer on `prod` and `shared` (`docs/github-settings.md`). Workflow logs are public, so nothing secret may reach them.
- **PostHog Cloud EU:** one organisation with two projects, `prod` and `staging`, created by hand once (like the Cloudflare and Better Stack accounts). Their project keys go into pons's `config.yml` per environment.
- **Everything else** comes from terra: the OCI tenancy, Cloudflare, Better Stack and the registry, through the credentials above.
- **Local tools:** `ansible-core` (pinned in `requirements.txt`), `ansible-lint`, `yamllint`, `sops` and `age`, OCI CLI, `cloudflared`, Python 3.12.

## Repository layout

```
pons/
├── environments/
│   ├── staging/
│   │   ├── versions.yml          # image + digest per image; fabrica's release bot changes this
│   │   └── config.yml            # each app's containers, database, settings, migration; no secret
│   ├── prod/
│   │   ├── versions.yml
│   │   └── config.yml
│   └── shared/
│       ├── versions.yml          # Keycloak, Kill Bill: serve both environments; deployed like prod
│       └── config.yml            # realms, tenants
├── secrets/
│   ├── staging.sops.yaml         # app secrets, encrypted to the staging age key
│   ├── prod.sops.yaml            # encrypted to the prod age key
│   ├── shared.sops.yaml          # Keycloak and Kill Bill; encrypted to the shared age key
│   ├── dev.sops.yaml
│   ├── <env>/<mysql|postgres>/<login>.sops.yaml   # one generated database password each (spec 004)
│   ├── <env>/valkey/<login>.sops.yaml  # one generated cache password each, staging and prod (spec 007)
│   └── <env>/apps/<app>.sops.yaml      # an app's own secrets, one file per app and environment (spec 006)
├── inventory/
│   ├── prod.oci.yml  uat.oci.yml  dev.oci.yml   # dynamic inventory, one per set of servers
│   └── group_vars/
│       ├── all.yml               # terra outputs copied by PR (MySQL host, buckets, endpoints, registry)
│       ├── env_prod.yml  env_uat.yml  env_dev.yml
│       └── role_app.yml  role_workers.yml  role_dev.yml
├── playbooks/
│   ├── server.yml                # server level: base, docker, caddy, firewall (uat first)
│   ├── deploy.yml                # one environment's apps from its versions.yml and config.yml (role apps)
│   ├── deploy-proof.yml          # staging cannot reach prod's API or database (spec 006, SC-009)
│   ├── shared.yml                # Keycloak and Kill Bill, realms and tenants
│   ├── databases.yml             # MySQL databases and logins; the AI database (spec 004)
│   ├── databases-proof.yml       # each login against every database: write, read or refused
│   ├── monitoring.yml            # monitoring stack and business dashboards
│   ├── backups.yml
│   ├── restore.yml
│   ├── mysql-admin-rotate.yml    # terra runbook mysql-admin-rotate waits for this
│   └── dev.yml                   # the dev role
├── roles/
│   ├── base/  docker/  caddy/  cloudflared_upgrade/  firewall/
│   ├── compose_project/          # renders compose.yml + env files, pulls, migrates, up -d --wait
│   ├── keycloak/  killbill/
│   ├── databases/                # Compose project `databases` on workers; MySQL and PostgreSQL logins
│   ├── backups/
│   ├── monitoring/               # Alloy on app and workers; Prometheus, Alertmanager, Loki, Grafana on workers
│   └── dev/
├── scripts/                      # CI helpers: access token, ssh config, versions checks
├── docs/runbook.md
├── .github/workflows/
├── requirements.txt  requirements.yml   # ansible-core and pinned collections
├── ansible.cfg  .ansible-lint  .yamllint  .sops.yaml
└── README.md
```

**Collections** (pinned in `requirements.yml`): `oracle.oci`, `community.docker`, `ansible.mysql` (community.mysql's successor), `community.postgresql`, `community.sops`.

## Reaching the servers

There are no open ports, so Ansible reaches each server's SSH through its Cloudflare Tunnel behind Access, the same way the owner does.

1. The workflow loads its environment's OCI key (`pons`, or `pons-uat-dev` for uat and dev) and reads `pons-access-ci` (client id and secret) from the environment's vault.
2. It installs `cloudflared` and writes an SSH config that uses `cloudflared access ssh --hostname %h` as the `ProxyCommand`, with the service token in `TUNNEL_SERVICE_TOKEN_ID` / `TUNNEL_SERVICE_TOKEN_SECRET`.
3. The inventory sets each host's address from its role tag: `ansible_host: "ssh-" ~ freeform_tags.role ~ ".appliedintelligent.com"`, with `ansible_user: ubuntu`.
4. Ansible logs in with the environment's SSH key: `pons-ci` on prod servers, `pons-ci-uat-dev` on uat and dev.

**Inventory** (`inventory/<prod|uat|dev>.oci.yml`; staging and shared use prod's): the `oracle.oci.oci` plugin, in the home region `eu-frankfurt-1`, filtered on `freeform_tags.managed_by == "terra"`, with groups keyed by `env_<env>` and `role_<role>`. A server added to terra's servers list appears in pons on the next run with no change here. Each credential set lists only its own compartments (`ai/prod`, or `ai/uat` and `ai/dev`). A run fails when an expected host is missing, because a missing right looks like an empty list: every playbook that reaches a server imports `playbooks/expected-servers.yml` first, and every workflow starts it through `scripts/run-playbook.sh`. A stopped dev server must be started first with terra's `dev` workflow.

**Never touch `cloudflared`'s configuration.** cloud-init installed it with the token in `/etc/cloudflared/tunnel.env` (root, mode 600), and it carries every route, SSH included. pons upgrades only the package, one server at a time. On dev, pons does not touch it at all (terra `docs/pons/dev-role.md`).

## Environments

| Environment | Where | What runs | Deploys |
| --- | --- | --- | --- |
| **staging** | Compose project `ai-staging` on `prod-app` and `prod-workers` | Every app and its workers; staging databases | Automatically, when its `versions.yml` changes on `main` |
| **prod** | Compose project `ai-prod` on the same servers | The same | When the owner starts `deploy.yml` for prod from `main` |
| **shared** | Compose project `ai-shared` on `prod-app` | Keycloak (realms `prod`, `staging`), Kill Bill (tenants `prod`, `staging`) | Like prod: owner starts it, after a uat rehearsal for any version change |
| **uat** | `uat-uat`, only during a test | `server.yml` and smoke checks; shared-service upgrade rehearsals | From the PR branch, by hand |
| **dev** | `dev-dev` | T3 Code, code-server, coding tools | `dev.yml`, by hand (dev must be running) |

Staging and prod share servers and the two shared services, but no data: separate Compose projects and networks, separate databases and users, separate realms and tenants, separate media and backup buckets, separate secrets files and age keys. Staging's age key can never decrypt prod's or shared's file.

**Routing on `app`.** The tunnel sends every public hostname to `localhost:80`. Caddy listens on `127.0.0.1:80` with automatic HTTPS off (Cloudflare ends TLS) and routes by `Host`:

| Hostname | Goes to |
| --- | --- |
| `<app>-api.appliedintelligent.com` | `<app>-api` in `ai-prod` |
| `<app>-api-staging.appliedintelligent.com` | `<app>-api` in `ai-staging` |
| `auth.appliedintelligent.com` | Keycloak in `ai-shared` (realm in the path: `/realms/prod`, `/realms/staging`); `/admin` refused; `/health/ready` published from its management port |
| `auth-admin.appliedintelligent.com` | the same Keycloak's admin pages, behind Access for the owner |
| `appliedintelligent.com`, `staging.appliedintelligent.com` | Caddy's holding page until the site domain is settled |

The web apps (`<app>` and `<app>-staging`) are on Cloudflare Pages and never reach Caddy; they and the mobile apps call the API hostnames. Caddy adds no CORS headers: each API answers CORS itself, for its own web app's origin and the Capacitor origins only. Kill Bill has no public hostname: APIs reach it on the Compose network. Its admin UI, if wanted, gets an Access-protected hostname from terra. Containers publish ports on `127.0.0.1` only. Each new hostname is a terra route first.

## versions.yml

Each environment has two files (spec 006, `specs/006-release-pipeline/contracts/versions.md`): `versions.yml`, the exact
image each app runs, and `config.yml`, how the apps run. `scripts/versions.py` checks both on every PR.

```yaml
# environments/staging/versions.yml: changed by fabrica's release bot; promoted to prod by a separate PR
# Keyed by image (a name of registry_repositories), not by app: one image may serve several containers.
images:
  peel-api:    { version: "1.4.2", digest: "sha256:…" }
  peel-worker: { version: "1.4.2", digest: "sha256:…" }
```

```yaml
# environments/staging/config.yml: each app's containers, database, settings and migration; no secret
apps:
  peel:
    database: peel
    migrate: { image: peel-api, command: [migrate] }
    settings: { LOG_LEVEL: info }
    containers:
      api:    { image: peel-api, server: app, port: 3000, host_port: 18101, memory: 160m, metrics_port: 3000 }
      worker: { image: peel-worker, server: workers, command: [worker], memory: 128m, metrics_port: 3001 }
```

`environments/shared/versions.yml` (Keycloak, Kill Bill) comes with brief 14.

- Containers run by **digest**, so a moved tag can never change what runs. The version is for people to read.
- Promotion to prod copies an entry from staging's file to prod's in its own PR, digest unchanged: one PR never changes both environments' version files, configuration or app secrets (database passwords excepted). `checks` refuses a prod digest that never ran in staging on `main` (`versions.py --promotion`, from staging's file history).
- pons does not care which language built an image (fabrica uses TypeScript, Python and Rust). Every image follows the same runtime contract (fabrica guide, "Runtime contract").
- Servers log in to the registry with the `pons-registry-fetch` login and pull through the service gateway. `inventory/group_vars/all.yml` names the registry's host and the repositories' names only: their path, `<namespace>/fabrica/`, comes from the secret's `repository_prefix` at run time and never appears in a file or a log. uat and dev have no registry login.

## Deploys

The role `apps` (`playbooks/deploy.yml`, spec 006) deploys one environment. `scripts/apps_plan.py` turns its two files into a plan; the run then:

1. Logs the servers in to the registry, and writes `compose.yml` and one env file per container (mode 600, owner root) from the plan, the decrypted secrets (`DATABASE_URL` from the database password) and terra's outputs.
2. Pulls the images by digest, and refuses one that is not arm64 or has no health check.
3. Runs each changed app's migration as a one-off container **before** switching, once per digest. If one fails, the deploy stops naming the app, and the old containers keep running.
4. `docker compose up --wait`, which waits for each container's health check; a container that never becomes healthy fails the run, naming it.
5. Writes the environment's routes to `/etc/caddy/sites/<env>.caddy`, validates and reloads Caddy, then a smoke check through Caddy (`/health` with each API's `Host` header).

An app taken out of the configuration is stopped and removed by the next deploy. Runs on the same servers never overlap: one queue per server set, and a run lock on the servers for jobs that wait for approval outside the queue.

**Migrations must be backward compatible** (expand, then contract in a later release). Rollback reverts `versions.yml` and runs the old image against the new schema. There is no exception: a change that cannot be made this way is split into releases that can (constitution VII).

Deploys cause a few seconds of restart per changed container. That is accepted for now.

**Shared services** change rarely and carry both environments, so a Keycloak or Kill Bill version change follows a stricter path:

1. In a PR, bump `environments/shared/versions.yml`.
2. Create uat in terra, restore last night's `keycloak` and `killbill` dumps there, and run the new version against them.
3. Merge, then start the shared deploy. Take a fresh dump of both databases first (the playbook does this).

## Memory budget

Each server has 6 GB, so every container gets a `mem_limit`. These are starting estimates, to be tuned once Grafana shows real use.

**`app`**

| Item | Limit |
| --- | --- |
| Caddy, cloudflared, OS | 0.5 GB |
| Alloy (monitoring) | 256 MB (192 MB until 2026-12-30, when it peaked at 191 MiB) |
| Keycloak (shared, heap capped) | 0.75 GB |
| Kill Bill (shared, heap capped) | 1.0 GB |
| Four prod APIs (Express) | 1.0 GB |
| Four staging APIs | 0.6 GB |
| Hosted sites, all together (spec 009, `scripts/sites.py` refuses more) | 1.0 GB, and up to 0.5 GB more while one is updated |
| **Total** | about 5.1 GB of 6 GB (85%; about 93% during an update of a hosted site), plus a 2 GB swap file. The web apps cost nothing here: they are on Pages |

**`workers`**

| Item | Limit |
| --- | --- |
| Prometheus | 512 MB |
| Loki | 512 MB |
| Grafana | 256 MB |
| Alertmanager | 64 MB |
| PostgreSQL (pgvector) for AI data, Compose project `databases` | 1 GB (37 MB on 2026-12-23, before any app) |
| Alloy | 256 MB |
| cloudflared, OS | 0.4 GB |
| Backup jobs and the drill (`pons-backup-*` units, one at a time: 02:00 to 04:20 UTC, and the 1st of the month) | 256 MB, while one runs |
| Valkey cache, Compose projects `cache-prod` and `cache-staging` (spec 007; a cache only, nothing on disk) | 128 MB + 64 MB |
| `<app>-worker` containers, prod and staging | the rest, about 2.3 GB |

## Databases

**As built (spec 004, `docs/proofs/0004-databases.md`).** One role, `databases`, sets up both engines from one model
(`scripts/databases_model.py`, read from `environments/products.yml`): per product `<p>_prod` and `<p>_staging`; per
environment a `backup_<env>` login that reads only its environment (prod's also reads `keycloak`); one `metrics` login
for the collector, which reads no app data. Each login has a connection cap. Passwords are made by the `passwords`
workflow with public keys only, one file each under `secrets/<env>/<engine>/`, and are never changed by a run. A product
is added by starting `passwords` with its name and merging the pull request it prepares. The rest of this section is the
original design; where they differ, the role wins. `analytics_ro` and `killbill` are not built yet.

Things the managed MySQL taught: OCI stops the free system when idle (start it in the console); `validate_password` asks
for special characters; its administrator may not revoke rights on `*.*`, so server-wide rights are only added.

**MySQL (main database, terra's DB system).** `databases.yml` logs in as admin with `pons-mysql-admin`, from `app` or `workers` (nothing else can reach 3306). It creates one database and one user per app per environment, each user with rights on its own database only:

| Database / user | Used by |
| --- | --- |
| `peel_prod`, `peel_staging`, and the same for `relay`, `errand`, `trim` | the apps and their workers |
| `keycloak` | shared Keycloak (both realms) |
| `killbill` | shared Kill Bill (both tenants) |
| `analytics_ro` (user only) | Grafana: `SELECT` on prod app databases and `killbill`, for business dashboards |

pons generates each user's password and stores it in the matching SOPS file. Apps receive a connection string; they never see the admin password.

**Admin password rotation** (`mysql-admin-rotate.yml`): terra writes a new version of `pons-mysql-admin`. The playbook logs in with the previous version and runs `ALTER USER` to set the new one, then checks the new login. terra's runbook `mysql-admin-rotate` is marked unavailable until this playbook exists.

**AI PostgreSQL** (pgvector, for embeddings and agent memory) runs as a container on `workers`, with its data on the 50 GB disk, databases `ai_prod` and `ai_staging`, and a 1 GB limit. It listens on the workers private IP so `app` can reach it through the `internal` NSG; dev and uat cannot. Built as Compose project `databases`; its administrator is `postgres` over a socket only. Alloy's built-in PostgreSQL exporter feeds Prometheus.

**Growth watch:** the free MySQL cannot grow beyond 50 GB, and `workers` holds PostgreSQL on a 50 GB disk that cannot grow without cost. Grafana has a panel for both.

## Backups

**As built (spec 005, `docs/proofs/0005-backups.md`).** One standard-library script, `pons-backup` (role `backups`),
run by systemd timers on `workers`, one job at a time under a 256 MB cap. The jobs come from the same model as the
databases (`scripts/databases_model.py`), so adding a product adds its copies. Four nightly jobs, each with its own
outside heartbeat: prod MySQL 02:00, staging MySQL 02:30, prod AI database 02:45, staging AI database 03:00. Every
copy is plain SQL (`mysqldump --single-transaction` or `pg_dump`), compressed with zstd, stored as
`<engine>/<db>/<UTC timestamp>.sql.zst` with a manifest `.json` beside it: its SHA-256, and every table's row count
from the same moment. A run ends 10 minutes before the server's daily reboot. Each environment's store key, logins
and heartbeat addresses are in their own folder, readable by root only. The monthly drill (`pons-backup drill`, the
1st of each month, also from the `backups` workflow) restores last night's prod copies into `<db>_drill` databases as
`drill_prod`, checks every table's rows against the manifest, and drops them. `restore` puts a chosen copy into an
empty database made by `databases`. There is no Grafana export: Grafana keeps nothing of its own. The Keycloak realm
export and its heartbeat wait for brief 14. The rest of this section is the original design; where they differ, the
role wins.

| What | When | Where | Name |
| --- | --- | --- | --- |
| Each prod MySQL database, plus `keycloak` and `killbill` (`mysqldump --single-transaction`, zstd) | Nightly, 02:00 UTC | `ai-backups-prod` | `mysql/<db>/<UTC timestamp>.sql.zst` |
| Each staging MySQL database | Nightly, 02:30 UTC | `ai-backups-staging` | the same |
| Each AI PostgreSQL database (`pg_dump -Fc`) | Nightly | `ai-backups-<env>` | `postgres/<db>/<UTC timestamp>.dump` |
| Keycloak realm exports | Weekly | `ai-backups-prod` | `config/<what>/<UTC timestamp>.*` |

- **Names must be unique.** `ai-backups-prod` locks every object for 30 days, so an upload to an existing name fails. That lock is the point: a leaked key cannot delete prod backups.
- `keycloak` and `killbill` hold prod data, so they go to the prod bucket even though staging uses them too.
- Expiry is terra's rule (30 days prod, 7 days staging). pons never deletes backups.
- The jobs run on `workers` from a systemd timer, with the R2 keys from the vault.
- **Size:** terra's weekly drift run warns when R2 passes 8 GB (the free tier is 10 GB). Compress everything. If usage grows, back up less, not more often (terra runbook `r2-usage`).
- **Know when a backup did not run:** six heartbeats, one per job: MySQL and PostgreSQL for each environment, the weekly settings export, and the monthly drill. A job signals only after everything it covers succeeded and was uploaded (terra `docs/pons/backup-heartbeats.md`).
- **Restore** (`restore.yml`): download a chosen dump into a new database, never over a live one; check it; then switch the app's connection over by config. Rehearse it monthly by restoring last night's prod dumps into scratch databases on the prod side (for example `peel_prod_drill`), checking them, then dropping them. Prod data never goes into a staging database, and no staging user has rights on the scratch ones. terra's runbook `backup-restore` points here.

Media files are not backed up to R2. `ai-media-prod` keeps previous versions for 30 days (terra runbook `media-restore`).

## Secrets

terra holds infrastructure credentials only. App secrets live in pons, encrypted with SOPS and age:

- `secrets/<env>.sops.yaml`: database passwords, Keycloak client secrets, Kill Bill API keys, model provider API keys, anything else an app needs.
- One age key per environment, kept only in the matching GitHub environment (`staging`, `prod`, `shared` and `dev`; `shared` has its own key, separate from prod's). `.sops.yaml` maps each file to its environment's key and to the owner's recovery key, which is kept offline and can open every file, `shared` included.
- Values from terra's vault (`pons-*`) are read at run time and never written to the repository.
- Rendered env files on servers are mode 600, owned by root. Nothing secret goes into `compose.yml` or onto a command line.
- PostHog project keys are public by design (they ship in browser code), so they live in `config.yml`. A PostHog personal API key, if an export job needs one, is a secret.

## Analytics

Three layers, each answering a different question:

| Layer | Tool | Answers | Owner |
| --- | --- | --- | --- |
| Site traffic | Google Analytics 4 on the company site and blogs | Visits, pages, sources, campaigns, countries; marketing reports | fabrica (the tag and consent banner); the owner (the GA4 property, set up by hand) |
| Product use | PostHog Cloud EU, projects `prod` and `staging`, in the web and mobile apps and the APIs | Sign-ups, activation, feature use, funnels, retention | fabrica (the events), pons (the APIs' keys per environment) |
| Business | Grafana on `workers` | Revenue, subscriptions and churn from Kill Bill; counts from the app databases | pons (dashboards and the `analytics_ro` user) |

pons's part:

- Give each API `POSTHOG_KEY` and `POSTHOG_HOST` (`https://eu.i.posthog.com`) for its environment, for the events that must be exact (sign-up, payment). Staging always gets the staging project, so test traffic never reaches prod's numbers. The web and mobile apps get their keys from fabrica's build config, not from pons.
- Google Analytics is entirely fabrica's and the owner's: it runs only on the Pages sites, so nothing on our servers is involved.
- The business dashboards are files in pons, loaded by Grafana at start-up, and read only through `analytics_ro`. They show totals and trends, never lists of people. Grafana sits behind Access, so only the owner's team can open it.
- Self-hosting product analytics (PostHog, Plausible, Umami) was considered and dropped. Each needs memory that `workers` does not have, and PostHog's free tier covers the first million events a month.

## Monitoring

| Piece | Where | Notes |
| --- | --- | --- |
| Prometheus, Alertmanager, Loki, Grafana | `workers`, in Compose project `monitoring` | Retention: metrics 15 days, logs 7 days |
| Grafana | `127.0.0.1:3000` on workers → `grafana.appliedintelligent.com` behind Access | Grafana's own login as a second layer. No database to back up: it lives in memory, and data sources and dashboards are files in this repository |
| Alloy | `app` and `workers` (prod and staging) | Not on uat or dev: they have no network path to Loki or Prometheus. Host and container metrics, logs to Loki. On `app` it sends to Alloy's receiver on `workers`' private address (ports 12346 metrics, 12347 logs, open to `app` only); on `workers` straight to Prometheus and Loki ([replaces Promtail](https://grafana.com/docs/alloy/latest/set-up/migrate/from-promtail/)) |
| Exporters | workers | Alloy's built-in MySQL and PostgreSQL exporters, as the `metrics` logins (spec 004); later Caddy's metrics and Keycloak's and Kill Bill's metrics endpoints |
| App metrics | each app's `/metrics` | Labelled `env=prod` / `env=staging` |
| Watchdog | Alertmanager | An always-firing `Watchdog` alert sent every 60 s to the Better Stack heartbeat address from `pons-betterstack-heartbeat`. Once signals arrive, terra switches the heartbeat on (terra spec 009 PR 3) |

Alerts go by email at first. The OCI alarms (server down, CPU, memory) and Cloudflare tunnel alerts are terra's and keep working when the monitoring stack is down. Each product's prod API gets a Better Stack monitor from terra that expects `"status":"ok"` on `/health`. It starts paused; terra switches it on once the page answers. Staging APIs have no outside monitor.

## Server level and uat

`server.yml` runs these roles:

- **base:** the list of login keys, SSH (key only, no root, no passwords), unattended security upgrades with a reboot window (04:00 UTC on `app`, 04:30 on `workers`), journald limits, time sync, a 2 GB swap file.
- **docker:** Docker Engine and the Compose plugin from Docker's arm64 apt repository, exact versions; log rotation; ports without an address published on `127.0.0.1` only. The registry login comes with brief 6.
- **caddy:** on `app`, bound to `127.0.0.1:80`, from Caddy's own apt repository. It runs on the server, not in a container, so that it joins neither staging's nor prod's network.
- **firewall:** nftables, in a table of its own. Incoming: allow loopback, established connections, Oracle's link-local services and SSH from the VCN (terra's bastion); drop everything else. Containers: no connections from other machines unless a rule allows the port, and no access to the server's cloud identity, which could read the tunnel token.
- **cloudflared_upgrade:** package upgrades only, from the GitHub release with its SHA-256, because Cloudflare's apt repository keeps only the newest version. Never a downgrade.

A server-level change can lock everyone out, so it is tested first:

1. Open a PR in pons.
2. In terra, run `uat.yml create`. The run summary lists the handover: `ssh-uat`, private IP, tags, compartment, the Access token's secret id.
3. Run pons's `server.yml` workflow with target `uat` from the PR branch, then the smoke checks.
4. Destroy uat (or let terra's reaper do it after 3 hours). Link both runs in the PR.
5. Merge, then run `server.yml` for prod: `app` first, then `workers`.

`main` requires the status `uat-tested`. `uat-required.yml` turns it red on a PR that touches a path in `scripts/server-level-paths.txt`, until `server.yml` has passed on a new uat from that commit. Brief 14 decides about `environments/shared/versions.yml`.

## CI/CD

| Workflow | Trigger | What it does |
| --- | --- | --- |
| `checks.yml` | Every PR and push | `yamllint`, `ansible-lint`, syntax check of every playbook, version files and configuration (`versions.py`: schema, promotion, one environment per PR, the release bot's file only), SOPS files encrypted |
| `uat-required.yml` | Every PR | Sets `uat-tested`: red while a server-level change has not passed on uat |
| `release-merge.yml` | After `checks` passes on a PR | Merges the release bot's PR only if it changes nothing but `environments/staging/versions.yml` (`environments/release.yml`), then starts the staging deploy. GitHub's auto-merge cannot be limited to one author and one file |
| `deploy.yml` | Push to `main` touching `environments/staging/**` or `secrets/staging/**` (staging); manual from `main` (prod) | Staging: preview, then deploy. Prod: a preview job in `staging`, then the deploy of the same commit in `prod` after the owner's approval; it refuses if prod's files changed since the preview. Optional `proof` for staging (SC-009) |
| `server.yml` | Manual; target `uat` (any branch) or `prod` (`main` only) | Server-level playbook. For prod it shows a preview first and then waits for the owner's approval |
| `databases.yml`, `monitoring.yml`, `backups.yml` | Manual, and after a change to their roles | Idempotent; safe to re-run |
| `dev.yml` | Manual | Runs the `dev` role. dev must be running (terra's `dev` workflow) |
| `restore-drill.yml` | Monthly | In GitHub environment `prod`: restores last night's prod dumps into scratch databases on the prod side, checks the row counts, then drops them |

**GitHub environments.** Each holds its credential set's OCI key and SSH key (see "Credentials pons holds or reads") and that environment's age key: `staging` (`main` only), `prod` (`main` only), `shared` (`main` only), `uat` (any branch; holds no prod age key), `dev` (`main` only). Workflows get read-only `contents` permission by default. Runs share one `concurrency` group per server, so two deploys never touch the same server at once.

**Release flow** (with fabrica):

1. A merge in fabrica builds an arm64 image for each changed API or worker and pushes it to the registry. (Web apps go to Pages and mobile apps to the stores, from fabrica, after the API they need is live.)
2. fabrica's release bot opens a PR here bumping `environments/staging/versions.yml`.
3. `checks` passes, `release-merge` merges it and starts `deploy.yml` for staging.
4. Once staging looks right, a separate PR copies the entry into `environments/prod/versions.yml` (and, for a new app, prod's `config.yml` and secret file). `checks` refuses a digest staging never ran. The owner reviews and merges it.
5. The owner starts `deploy.yml` for prod.
6. Rollback: revert the version commit and deploy again.

## Conventions

- Roles are idempotent: a second run changes nothing. CI runs the deploy with `--check --diff` first and shows the diff in the job summary.
- Every role has a README listing its variables and the terra outputs it reads.
- Names: Compose projects `ai-<env>`, `ai-shared`; containers `<app>-api`, `<app>-worker`; MySQL databases and users `<app>_<env>`; API hostnames `<app>-api` and `<app>-api-staging`; backups `<engine>/<db>/<UTC timestamp>`.
- Never put a secret in a commit, a log line or a command line. Run tasks that handle secrets with `no_log: true`.
- PR titles say what changes on the servers: "Deploy Peel 1.4.2 to prod", "Cap Kill Bill heap at 768 MB".
- Every new service ships with its metrics, an alert rule and a runbook entry in the same PR.

## Build order

The work is split into 19 briefs in `brainstorm/`, one spec each (14 Dec 2026; brief 8, Redis, added 26 Dec 2026; briefs 9, hosted sites, and 10, fabrica's checks on dev, added 29 Dec 2026; brief 16, fabrica on dev, and drafts 17 to 19, self-hosted company tools, added 2 Jan 2027). They replace the 10 steps that stood here. Each brief holds its scope, open questions and the prompt for `/speckit-specify`. Where a brief records a later decision than this guide, the brief wins; the constitution wins over both.

**Built**

| Done | Brief | Left |
| --- | --- | --- |
| [x] | 1. Repository, checks and reaching the servers | nothing |
| [x] | 2. Server base, on uat then prod | nothing |
| [x] | 3. Monitoring and alerts | nothing |
| [x] | 4. Databases and users, AI PostgreSQL included | the week's memory peaks |
| [~] | 5. Backups and restore drill (live since 2026-12-24) | proofs |
| [~] | 6. Release pipeline (on prod since 2026-12-26) | the test-app proof, which waits for fabrica's `pons-test` image and release bot |
| [x] | 7. Dev server (set up 2026-12-28, `docs/proofs/0008-dev-server.md`) | nothing |
| [~] | 8. Redis for apps, one Valkey cache per environment on `workers` (live since 2026-12-27, `docs/proofs/0007-cache.md`) | the week's memory peaks; product logins when a product needs one |

**Still to do, in order of importance** (the owner's ruling, 29 Dec 2026)

| Done | Brief | Waiting on |
| --- | --- | --- |
| [ ] | 9. Host any site or app at a subdomain, from an image or its source, on Pages or `app`, from one entry | 2, 3; terra brief 18 (a wildcard route per domain); for images with no arm64 build, a rebuild workflow in fabrica |
| [ ] | 10. fabrica's checks on the dev server, so fabrica can be private | 7; terra brief 17 (dev contract) |
| [ ] | 11. First real API, without sign-in | 4 to 6; fabrica's first image |
| [ ] | 12. Product analytics and business dashboards | 3, 4, 11 |
| [ ] | 13. MySQL admin password rotation, any time | 4 |
| [ ] | 14. Shared login (Keycloak) with Google sign-in, when a product needs sign-in | 3 to 5; a constitution amendment |
| [ ] | 15. Billing with Kill Bill, only when a product is about to charge | 3 to 6, 11 and 14 |
| [ ] | 16. Developing fabrica on the dev server: its tools, previews through the editor, local test databases without Docker | 7 |
| [ ] | 17. Error tracking for the products (GlitchTip). Draft | 3 to 5, 11; terra brief 20 |
| [ ] | 18. Newsletters (Listmonk), once there is a list. Draft | 3 to 5; terra briefs 19 and 20 |
| [ ] | 19. Support desk (FreeScout), once the mailbox is hard to follow. Draft | 3 to 5; a rented mailbox; terra brief 20 |

Briefs 17 to 19 together need an estimated 1.0 to 1.3 GB on `workers`, where about 1.7 GB is left below the 85% limit.
Measure each before starting the next (the note in brief 17).

Built briefs come first, then the rest in order of importance. Renumbered on 29 Dec 2026 (the owner's
decision). Numbers used from 24 to 28 Dec 2026, which specs, proofs and pull requests from those days still
use: first API 7, analytics 8, dev server 9, MySQL rotation 10, Keycloak 11, Kill Bill 12, Redis 13. Before
24 Dec 2026: Keycloak 6, release pipeline 7, first API 8, analytics 9, dev server 11; terra's briefs may still
use these. Brief 11 does not include sign-in: brief 14, when it comes, adds sign-in to every API already live.

Decisions in the briefs that change earlier sections of this guide:

- pons has two credential sets, one for prod servers and one for uat and dev, not one shared set (brief 1).
- Keycloak and Kill Bill are separate pieces of work, and Kill Bill waits (briefs 14 and 15).
- Users sign in with Google only for now (brief 14).
- Shared-service upgrades are rehearsed on a scratch copy on the prod side, not on uat, once the constitution is amended (brief 14).

## Risks and open questions

| Risk | Effect | What we do |
| --- | --- | --- |
| `app` runs out of memory | OOM kills, sites down | `mem_limit` everywhere, swap, Grafana alerts at 85%; resize servers if 4 cores and 24 GB is confirmed for prod |
| A shared-service upgrade breaks both environments at once | Login or billing down in prod and staging | Rehearse on uat with restored dumps; dump right before the upgrade; pin by digest so rollback is a revert |
| A server-level change locks pons out | No deploys | uat first; SSH arrives on localhost through the tunnel; OCI Bastion break-glass (terra runbook `bastion-break-glass`) |
| A migration that cannot roll back | Rollback fails | Not allowed: every migration expands first and contracts in a later release (constitution VII) |
| An API change breaks installed mobile apps | Old app versions fail; store updates take days | APIs stay backward compatible; breaking changes go to a new version path (`/v2`) and the old one stays until old apps are gone (fabrica's rule) |
| Backups silently stop | Nothing to restore | Per-job heartbeats; monthly restore drill |
| MySQL auto-upgrade breaks Keycloak or Kill Bill | Login or billing down | Read the release notes before Sunday's window; nightly dumps |
| PostHog's free tier is outgrown | A bill | Watch usage monthly; sample high-volume events in fabrica |
| Losing an age key | Secrets unreadable | Offline recovery key held by the owner, a recipient of every secrets file (`shared` included) |

**Still open**

1. The site and blog domains (also unblocks terra spec 008 PR 2b), and so what the apex and `staging` hostnames finally serve.
2. What each product needs: MySQL only, AI PostgreSQL, a worker, Kill Bill, Keycloak login. Each product's first pons PR answers this for that product.

## Sources

- [Oracle Cloud Free Tier](https://cloud.oracle.com/free)
- [Oracle: Container Registry](https://www.oracle.com/cloud/cloud-native/container-registry/)
- [GitHub: how use of GitHub Packages is measured](https://docs.github.com/en/billing/concepts/product-billing/github-packages)
- [PostHog Cloud EU](https://posthog.com/eu) and [pricing](https://posthog.com/pricing)
- [Google Analytics 4](https://developers.google.com/analytics/devguides/collection/ga4)
- [Ansible: oracle.oci dynamic inventory](https://docs.oracle.com/en-us/iaas/tools/oci-ansible-collection/latest/collections/oracle/oci/oci_inventory.html)
- [Cloudflare: SSH with cloudflared and Access](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/use-cases/ssh/)
- [Cloudflare: Access service tokens](https://developers.cloudflare.com/cloudflare-one/identity/service-tokens/)
- [SOPS](https://github.com/getsops/sops)
- [Grafana: migrate from Promtail to Alloy](https://grafana.com/docs/alloy/latest/set-up/migrate/from-promtail/)
- [Docker: Compose `up --wait`](https://docs.docker.com/reference/cli/docker/compose/up/)
- terra build guide, `docs/runbook.md` and `docs/pons/dev-role.md` (the contract)
