# pons Constitution

pons is the deployment repository of Applied Intelligent: "the bridge" from `fabrica` (the apps) to
`terra` (the ground they run on). It installs and configures everything that runs on the servers
terra provides, for our own APIs and workers and for third-party services alike, using Ansible run
by GitHub Actions. It starts at the operating system boundary: servers, networks, DNS, tunnels,
buckets and the managed MySQL belong to `terra`; application code, web apps on Cloudflare Pages and
mobile apps belong to `fabrica`.

## Core Principles

### I. Git Is the Only Way In

- What runs on every server MUST be described in this repository: `environments/<env>/versions.yml`
  for images, `config.yml` for settings, roles and playbooks for everything else.
- Nobody changes a server by hand. An SSH session is for reading and for emergencies; anything done
  by hand in an emergency MUST be written into a role, or undone, within one working day, and
  recorded in `docs/runbook.md`.
- Every role and playbook MUST be idempotent: a second run on an unchanged server reports no
  changes.
- A scheduled check run (`--check --diff`) against prod MUST stay enabled; a non-empty diff is
  treated as drift and investigated like an incident.

Rationale: if the repository and the servers disagree, the repository wins, and we must be able to
rebuild any server from it alone.

### II. One Artifact, Promoted

- Containers MUST run by image digest. A tag alone MUST NOT decide what runs.
- An app image reaches prod only after the same digest has run in staging. `checks.yml` MUST refuse
  a prod digest that never appeared in `environments/staging/versions.yml`.
- Third-party images (shared services, databases, monitoring, proxy) have no staging copy. They are
  pinned by digest in this repository, and shared services are rehearsed on uat instead (III).
- pons MUST NOT build application images; it deploys what fabrica built.
- Rollback is reverting the version commit and deploying again. No other rollback path is needed or
  allowed for app releases.

Rationale: what was tested is exactly what ships, and undoing a release is one revert.

### III. Change Safety

- Every change MUST arrive by pull request with `checks.yml` passing.
- Staging deploys automatically from `main`. Prod and shared-service deploys MUST run in CI, from
  `main`, only when the owner starts them, and MUST NOT run from a laptop.
- For hosted sites only (websites and programs that are not fabrica products), the owner's merge to `main` of a
  change to `environments/prod/sites.yml` counts as the owner's start. No automatic merge may change that file.
- Server-level changes (OS, users, SSH, Docker, Caddy, host firewall, `cloudflared` upgrades) MUST
  be run on a uat server created by terra from the PR's commit before merge, and then applied to
  prod one server at a time.
- A version change to a shared service (Keycloak, Kill Bill) MUST be rehearsed on uat against a
  restored copy of its prod database, and MUST take a fresh dump right before the prod deploy.
- Database migrations MUST run before the switch, and a failed migration MUST stop the deploy with
  the old containers still running.
- Deploys show their `--check --diff` output in the job summary before changing anything.
- Every long-running container MUST have a health check (run by the deploy where the image has no
  tool for one). A deploy MUST wait for it and then pass a smoke check before it counts as done.
- Runs that change the same server MUST NOT overlap.
- One PR MUST NOT change both `environments/staging/` and `environments/prod/`.

Rationale: prod changes only on purpose, after it has been seen working somewhere that does not
matter.

### IV. Environment Isolation

- Staging and prod MUST be separate Compose projects with separate networks, databases, database
  users, media buckets, backup buckets, secrets files and age keys.
- The shared Keycloak and Kill Bill MUST keep the environments apart by realm (`prod`, `staging`)
  and tenant (`prod`, `staging`). A staging credential MUST NOT work against prod's realm or
  tenant.
- The `uat` and `dev` environments MUST NOT hold any prod or staging secret, age key or data
  (restored rehearsal data on uat is destroyed with uat).
- Staging analytics MUST go to the staging PostHog project only.

Rationale: sharing servers to stay free must never mean that staging can touch prod.

### V. Secrets and Least Privilege

- App secrets MUST be stored only in `secrets/<env>.sops.yaml`, or one generated password per file in
  `secrets/<env>/<engine>/<login>.sops.yaml`, encrypted with SOPS to that environment's age key (and
  the owner's recovery key). Plain-text secrets MUST NOT appear in the repository, logs, job summaries,
  command lines or `compose.yml`.
- Credentials terra and bootstrap make (`pons-*` vault secrets) MUST be read from the OCI Vault at
  run time and MUST NOT be copied into the repository.
- Every task that handles a secret MUST use `no_log: true`. Rendered env files MUST be mode 600,
  owned by root.
- Every app and service database user MUST have rights on its own database only. The only exceptions
  are named read-only users for backups, metrics and business dashboards (`analytics_ro`), each with
  the least rights its job needs; none of them MAY read both prod and staging app databases.
- The MySQL admin password is used only by `databases.yml` and the rotation playbook.
- Each GitHub environment MUST hold only the age key of its own environment. `shared` has its own
  key, separate from prod's. The owner keeps an offline recovery key.
- A credential that is exposed is rotated first, before anything else.

Rationale: a leaked file or key should open one environment at most, and be easy to replace.

### VI. Nothing Listens on the Internet

- Containers and host services MUST bind to `127.0.0.1` or the Compose network, never to a public
  interface, unless another server in the same VCN needs them (then the private IP only).
- pons MUST NOT open inbound ports to the internet; traffic arrives only through terra's Cloudflare
  Tunnels.
- pons MUST NOT change `cloudflared`'s configuration, token or service on any server; it may upgrade
  the package only. On dev it MUST NOT touch `cloudflared` at all.
- Every web interface that is not a public product (Grafana, admin tools, code-server, T3 Code)
  MUST sit behind a Cloudflare Access hostname from terra; services with `auth: none` are allowed
  only when bound to localhost behind Access.
- The host firewall MUST NOT be able to cut SSH arriving from `cloudflared` on localhost.

Rationale: terra keeps the network closed; pons must not open it from the inside.

### VII. Data Durability

- Every MySQL and PostgreSQL database with prod or staging data MUST be dumped nightly to its
  environment's R2 bucket with a unique, timestamped name (prod objects are locked for 30 days and
  cannot be overwritten).
- pons MUST NOT delete backups; expiry is terra's rule.
- Every backup job MUST report success to an outside heartbeat, so a silent stop is noticed.
- A restore MUST be rehearsed monthly by restoring prod dumps into a scratch database and checking
  them. A restore never overwrites a live database.
- Schema changes MUST be backward compatible (expand, then contract), so a rollback never needs a
  restore.
- Dropping or replacing anything that holds prod or staging data (a database, a Docker volume, a
  data directory) MUST be agreed with the owner beforehand and MUST take a fresh dump first. Scratch
  copies made by a restore drill or a uat rehearsal are exempt.

Rationale: a backup nobody has restored is a hope, not a backup.

### VIII. Fit the Free Servers

- Every container MUST have a `mem_limit`. The memory budget per server in the build guide MUST be
  updated by any change that adds or grows a container.
- Limits inside a container (JVM heap, database buffers, caches) MUST be set explicitly to fit its
  `mem_limit`, never left at a default.
- A change MUST NOT push a server's planned total above 85% of its memory; beyond that, the spec
  MUST record a decision (shrink something, move it, or ask terra for more).
- Any change that can add spend (a paid SaaS tier, a larger server through terra, more R2 than the
  free tier) MUST state the monthly cost in its spec and PR.
- Managed free services are preferred over self-hosting when they save server memory.

Rationale: two servers of 6 GB carry prod and staging; memory is the budget.

### IX. Observable by Default

- Every service pons runs MUST expose metrics to Prometheus (directly or through an exporter) and
  ship logs to Loki through Alloy. Services on dev and uat are exempt from this and from the alert
  rule below, because those servers have no network path to prod's monitoring; they still need a
  runbook entry.
- Every new service MUST ship with at least one alert rule and a `docs/runbook.md` entry in the
  same change. Every alert names its severity and its runbook entry.
- Alertmanager's `Watchdog` MUST be sent to the Better Stack heartbeat whenever the monitoring
  stack runs.
- Dashboards and alert rules MUST be files in this repository, never edited only in the Grafana UI.
- Metric retention MUST be capped by time and by size; log retention MUST be capped by time, with
  ingestion limits, so monitoring cannot fill a server's disk.
- Labels in Prometheus and Loki MUST have bounded values (such as service, environment, host or
  level), never user ids, emails or raw URLs. Secrets and personal data MUST NOT be logged.

Rationale: anything we run, we must know when it breaks, without having to remember to add it
later.

### X. Clear Boundaries

- pons owns software on servers: packages, users, Docker, Caddy, Compose projects, Keycloak, Kill
  Bill, the AI PostgreSQL, databases and users inside MySQL, backups, monitoring, the dev role.
- pons MUST NOT create or change cloud resources (servers, networks, DNS, tunnels, Access apps,
  buckets, registry repositories, alarms); a need for one is a linked terra change.
- pons MUST NOT hold application code or build images; that is fabrica.
- For hosted sites only, the Cloudflare Pages projects named `site-*` are made and deleted by fabrica's workflow
  `hosted-sites`, started by pons. pons holds no Pages credential, only one that starts fabrica's workflows.
- pons reads terra only through tags, outputs and `pons-*` vault secrets. It MUST NOT read terra's
  state. Outputs are copied into `inventory/group_vars/` by PR.
- A change to a contract with terra (hostnames, ports, outputs, secret names) or with fabrica (the
  runtime contract, environment variables) MUST link the matching PR in the other repository.

Rationale: if it is rented, it is terra; if it runs on what is rented, it is pons; if it is the
product, it is fabrica.

### XI. Simplicity

- Docker Compose on plain servers. No Kubernetes, Nomad, Swarm or service mesh until a measured
  need exists (for example, about five app servers).
- Roles do one job each; playbooks compose roles.
- Every addition MUST name the problem it solves in its spec.
- Nothing is scaffolded for later: no empty roles, placeholder playbooks or unused variables.

Rationale: a solo team's scarcest resource is attention.

## Technical Constraints

| Area | Rule |
|---|---|
| Ansible | `ansible-core` pinned in `requirements.txt`; collections pinned in `requirements.yml` (`oracle.oci`, `community.docker`, `community.mysql`, `community.postgresql`, `community.sops`) |
| Inventory | `oracle.oci.oci` dynamic inventory, `freeform_tags.managed_by == "terra"`, groups `env_<env>` and `role_<role>`; host `ssh-<role>.appliedintelligent.com`, user `ubuntu` |
| Access | SSH only through `cloudflared access ssh` with the CI Access service token (`pons-access-ci`) and the environment's key: `pons-ci` on prod servers, `pons-ci-uat-dev` on uat and dev |
| Servers | Ubuntu 24.04 aarch64 on Ampere A1; `app` and `workers`, 1 core and 6 GB each; a 2 GB swap file |
| Runtime | Docker Engine and the Compose plugin from Docker's apt repository; Compose projects `ai-prod`, `ai-staging`, `ai-shared`, `monitoring`, `databases` on `workers` (the AI PostgreSQL), and `cache-prod` and `cache-staging` on `workers` (the Valkey caches), and one `site-<name>` per hosted program on `app` |
| Images | fabrica's images from the OCI Container Registry (`ocir.eu-frankfurt-1.oci.oraclecloud.com`), pulled through the service gateway; third-party images from their publisher's registry; all run by digest, arm64 only |
| Proxy | Caddy on `app`, `127.0.0.1:80`, automatic HTTPS off (Cloudflare ends TLS), routing by `Host` |
| Databases | MySQL HeatWave at `10.10.2.20:3306` (databases and users `<app>_<env>`, `keycloak`, `killbill`); PostgreSQL with pgvector on `workers` (`ai_prod`, `ai_staging`) |
| Backups | Nightly to R2 `ai-backups-<env>`, names `<engine>/<db>/<UTC timestamp>`, compressed |
| Secrets | SOPS with age, one key per environment (`staging`, `prod`, `shared`, `dev`); files `secrets/<env>.sops.yaml` and, for generated database passwords, `secrets/<env>/<engine>/<login>.sops.yaml`; terra's credentials from the OCI Vault at run time |
| Monitoring | Prometheus, Alertmanager, Loki, Grafana on `workers`; Alloy on every prod server; retention 15 days metrics, 7 days logs |
| Checks | `yamllint`, `ansible-lint`, playbook syntax checks, `versions.yml` schema and promotion checks, SOPS encryption check, uat-required check |
| Decisions | ADRs in `docs/adr/NNNN-title.md`: context, options, decision, consequences |

## Development Workflow

Work follows Spec Kit: `/speckit.specify` → `/speckit.clarify` → `/speckit.plan` →
`/speckit.tasks` → `/speckit.implement`. One coherent capability per spec and per PR (for example
the base server roles, then databases, then backups); one deploy verified before the next begins.

**Every spec MUST state:** the environments and servers affected, the services added or changed,
the memory impact per server, the monthly cost impact, whether a uat run is required, and any
linked terra or fabrica change.

**Constitution Check (gate in every plan):**

1. Everything in the repository; idempotent; no manual steps left behind (I)
2. Images by digest; app images in staging before prod; rollback by revert (II)
3. Deploy path and health checks stated; uat run planned for server-level and shared-service
   changes (III)
4. Staging and prod stay apart: projects, data, realms, tenants, secrets (IV)
5. No plain-text secrets; vault reads at run time; `no_log`; least-privilege users (V)
6. Nothing binds to a public interface; `cloudflared` untouched; admin UIs behind Access (VI)
7. Data backed up with unique names; heartbeat; restore path; compatible migrations (VII)
8. `mem_limit` set; memory budget updated; cost stated (VIII)
9. Metrics, logs, alert rule and runbook entry included; retention and labels bounded (IX)
10. Nothing that belongs to terra or fabrica; contract changes linked (X)
11. Smallest solution; problem named (XI)

A plan that fails a gate MUST either change or record the exception and its reason in the plan's
Complexity Tracking section.

**Definition of done for every task list:**

- `checks.yml` passes; `ansible-lint` shows no new violations.
- A second run of every changed playbook reports no changes.
- uat create, pons run and destroy completed when the change is server-level or touches a shared
  service; the runs are linked in the PR.
- The deploy to staging (and to prod, when in scope) succeeded and its smoke checks passed.
- Role READMEs, the memory budget and `docs/runbook.md` updated where behaviour changed.
- Linked terra or fabrica PRs exist and are referenced.
- The PR states its rollback path.

### Agent Working Agreements

- Linting, syntax checks and `--check --diff` runs are always allowed. Any run that changes a
  server, a database, a backup or a shared service MUST NOT start without the owner's explicit
  approval for that specific change, naming the environment, the servers and what will change.
- Agents MUST NOT decrypt SOPS files, read or print secrets, vault values, private keys, rendered
  env files or `.env*` files. If a needed value is missing, ask.
- Agents MUST NOT run ad-hoc commands on servers that change state (package installs, restarts,
  SQL that writes) outside a reviewed playbook.
- When summarising a run, report the hosts, the changed tasks, anything failed or skipped, and
  anything unexpected. State plainly what was verified and what was not.
- If a task turns out to need another capability or a terra change first, stop and say so rather
  than widening the scope.

## Governance

- This constitution overrides other practices in this repository, including the build guide and the
  shared rules in `oci-infra/rules` where they disagree. Specs, plans and tasks MUST comply. Where
  pons and terra meet, terra's constitution governs the infrastructure and this one governs the
  software.
- Amendments are made by pull request that edits this file, explains the reason, and updates
  dependent templates.
- Versioning follows semantic versioning: MAJOR for removing or redefining a principle, MINOR for
  adding a principle or section, PATCH for wording and clarifications.
- Compliance is reviewed in every plan's Constitution Check and in every PR review.
- Exceptions are allowed only when recorded with their reason and an end date or trigger for
  removal.

### Active Exceptions

None.

1.3.0 (2026-12-30, spec 009, decided by the owner): merging a change to the sites file deploys hosted sites to
production without a second approval. Hosted sites are third-party software with no staging copy (II), one file decides
what is online, and only the owner merges, so the merge is already a deliberate start. The deploy still shows its
preview, waits for health and checks the answer. Every other production deploy keeps its approval. The Runtime row
names the Compose projects `site-<name>` (`specs/009-hosted-sites/plan.md`).

1.2.1 (2026-12-27, spec 007): wording only. The Runtime row names the Compose projects `cache-prod` and
`cache-staging`, one Valkey cache per environment on `workers`, kept apart as the other projects are
(`specs/007-redis/research.md` R2, R13).

1.2.0 (2026-12-21, spec 004, approved by the owner): database passwords are generated in CI and encrypted with
the environment's public key only. SOPS cannot add a value to an existing file without a private key, so each
password is a file of its own under `secrets/<env>/`. The Compose project `databases` holds the AI PostgreSQL, which
serves both environments and is set up with prod's key (`specs/004-databases/research.md` R2, R5).

The Principle IX exception for what spec 002 installs ended on 2026-12-21: spec 003's monitoring now collects
metrics and logs from `app` and `workers` and alerts on their services (`docs/proofs/0003-monitoring.md`).

The three earlier ones ended on 2026-12-16. Two ended when the repository became public: the owner is
the required reviewer on `prod` and `shared`, and `main` is protected. The third ended when `checks` became a
required status check on `main` (`docs/github-settings.md`).

**Version**: 1.4.0 | **Ratified**: 2026-12-12 | **Last Amended**: 2026-12-31
