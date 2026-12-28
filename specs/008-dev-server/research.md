# Research: Dev server (spec 008)

Sources read on 2026-12-27: terra `docs/pons/dev-role.md` and `credentials.md`; the code-server releases on GitHub;
T3 Code's releases and its user docs (`install.md`, `background-service.md`, `remote-access.md`, `managed-policy.md`,
`telemetry.md`, `updating.md`, `cli.md` in `pingdotgg/t3code`); Node.js's release index; npm and Open VSX registries.

## R1 — code-server: version, install, how it runs

**Decision**: code-server **4.151.0**, from its arm64 `.deb` on GitHub (`code-server_4.151.0_arm64.deb`), checked
against a SHA-256 pinned in the repository (the project publishes no checksum file, so pons records its own when it
pins a version: for 4.151.0, `a7bfacea27dd6540399102df2f4e82197090e933081212d1187b170a809466f2`, 230,584,648
bytes, computed 2026-12-27). It runs as a **systemd user service** of `ubuntu` (`/etc/systemd/user/code-server.service`, from the
repository), not the package's own `code-server@.service`, so it sits in the same user manager as T3 Code and the
memory slices (R5). Its settings are flags in the unit: `--bind-addr 127.0.0.1:8080 --auth none
--disable-telemetry --disable-update-check`. Flags win over `~/.config/code-server/config.yaml`, so the owner's own
file cannot move the bind address, and pons never writes that file.

**Rationale**: the `.deb` is the contract's preferred route (repeatable). A user unit lets the editor be protected
from agent work by slices of one manager. Flags in the unit keep `auth: none` tied to the loopback address in one file
pons owns (Constitution VI).

**Alternatives**: the package's system unit `code-server@ubuntu` (rejected: its children would sit in the system
slice, apart from the agents' user slice, and the config would live in the owner's home); the install script piped to
`sh` (rejected: not checkable).

## R2 — T3 Code: version, install, port, how it runs

**Decision**: T3 Code **0.1.18** (latest stable, 2026-12-26), from `t3-0.1.18-linux-arm64.tar.gz`, checked against
the release's own `SHA256SUMS` (`2ca70437fa3e5ab01db0c9f97a8d4a8e9cd5f774815522816536f1ba6ed09bb5`), unpacked to
`/opt/t3code/0.1.18/` with `/usr/local/bin/t3` pointing at it. It runs as a **systemd user service** of `ubuntu`
(`/etc/systemd/user/t3code.service` from the repository) with `t3 serve --host 127.0.0.1 --port 3773`. **Port 3773
is confirmed**: it is T3 Code's documented default and the value its own service file writes (`T3CODE_PORT=3773`,
`T3CODE_HOST=127.0.0.1`), so terra's route and contract need no change (closes the brief's open question).

**Rationale**: `t3 service install` would write its own unit under `~/.config/systemd/user/` and a launcher that
downloads releases, outside the repository; pons's own unit keeps the version pinned and the files known. The docs
require systemd user services with lingering on Linux, which R5 needs anyway.

**Alternatives**: `curl https://t3.codes/install.sh | sh` and `npx t3@latest` (rejected: unpinned, always latest);
the desktop `.deb` (rejected: a desktop app, not a server).

## R3 — T3 Code's own remote access must stay off

**Finding**: T3 Code ships its own remote access: **T3 Connect**, a relay through T3's cloud that lets any device
signed in to the account reach the host, plus LAN pairing and Tailscale. Any of them would reach `dev` **without**
passing Cloudflare Access (Constitution VI).

**Decision**: a machine policy at `/etc/t3code/policy.json` (root-owned, mode 0644, from the repository), the
documented Linux location, which the server reads at start and enforces for every client:

```json
{
  "schemaVersion": 1,
  "organization": "Applied Intelligent (pons)",
  "limits": {
    "clients": ["local-browser"],
    "connect": false,
    "previewTunnel": false,
    "webhookTasks": false,
    "browserCookieImport": false,
    "telemetry": false,
    "updates": { "mode": "off", "allowNightly": false }
  }
}
```

`clients` without `remote` keeps the server on loopback, revokes paired devices and turns off LAN, Tailscale Serve and
T3 Connect. `updates.mode: off` stops self-updates, because the version is pinned here. The run validates the file
with `t3 policy check` before writing it (an invalid policy stops T3 Code from starting), and the proof reads
`t3 policy show`.

**Open, checked on uat (V1)**: whether a browser reaching the loopback port through the tunnel counts as
`local-browser` and opens without pairing, or is asked for a one-time pairing link (`t3 pair`). Either is acceptable:
the spec forbids a password set by pons, not T3 Code's own device pairing. If neither works through the tunnel, the
fallback is `clients: ["local-browser", "remote"]` with `connect: false`, and the owner pairs the browser once; the
runbook says which applies.

**Found on dev (2026-12-28, proof 0008 row 3)**: the browser through the tunnel is a remote client: T3 Code asks to
pair, and under `local-browser` alone `t3 pair` is refused ("does not allow remote clients"). So the fallback applies.
T3 Code still listens on `127.0.0.1` only and `connect` stays off, so the only way in is still Cloudflare Access.

## R4 — Node.js, the agents, and the rest of the tool list

**Decision**:
- **Node.js 26 LTS** (`v26.15.1`, "Lithium", 2026-12-17), the official `linux-arm64.tar.xz`, checked against the
  release's `SHASUMS256.txt` (`47740c479c839dec174bfffccda8207540211c4d33031759fa168472f2fa6420`), unpacked to
  `/opt/node/v26.15.1/` with `node`, `npm`, `npx` linked in `/usr/local/bin`. npm's global settings (`/opt/node/<version>/etc/npmrc`, where a tarball's npm reads them; `/etc/npmrc` is ignored, found on uat) set its global prefix
  to `~/.npm-global`, so the owner and the agents install global packages without root.
- **Coding agents**: Claude Code (`@anthropic-ai/claude-code`) and Codex (`@openai/codex`), installed by npm as
  `ubuntu` **if absent**, with no version pinned. Both update themselves, and T3 Code offers to update them; pinning
  them would make every run downgrade the owner's agents, and a second run would never be quiet.
- **Ubuntu packages**: `git`, `python3`, `python3-venv`, `python3-pip`, `build-essential`, `ripgrep`, `jq`, `unzip`,
  `tmux`, at the archive's version (security updates keep them current, R6).
- **Editor extensions**: from Open VSX, each pinned `publisher.name@version`, installed with
  `code-server --install-extension` as `ubuntu`, only when that id at that version is not already installed. The
  starting list, at Open VSX's versions on 2026-12-27 (the owner edits it in the pull request):
  `anthropic.claude-code@2.1.358`, `redhat.ansible@26.13.1`, `redhat.vscode-yaml@2.1.2026122508`,
  `ms-python.python@2026.14.0`, `eamodio.gitlens@2026.12.240408`.

**Rationale**: the spec allows "a version where its source allows one"; agents are the deliberate exception, said in
the list itself. The tarball is checkable; NodeSource's apt repository would add a third-party source to `dev`.

**FR-007 wording**: the checks (offline, in CI) refuse an extension entry that is not `publisher.name@version`; that
the registry has it is proven by the run, which fails naming the extension. The spec's FR-007 is reworded to match.

## R5 — Memory: agents cannot freeze the editors

**Decision**: everything runs in the **systemd user manager of `ubuntu`** (lingering on, so it starts at boot without
a login), in two slices from `/etc/systemd/user/`:

| Slice | Holds | Limits |
|---|---|---|
| `dev-editors.slice` | `code-server.service` (the editor, its extension host and language servers) | `MemoryMin=1G` (protected), `MemoryMax=2G` |
| `dev-agents.slice` | `t3code.service` (its server and the agents it starts); every terminal opened in the editor | `MemoryMax=3G` (no `MemoryHigh`: see below) |

Both services have `Restart=always`, `RestartSec=5` and `OOMPolicy=continue`, so an out-of-memory kill in a slice
takes the largest process (the runaway build or agent), not the whole service. The editor's terminals start in the
agents' slice through a terminal profile in code-server's **machine settings**
(`~/.local/share/code-server/Machine/settings.json`, written by pons with only these keys):
`systemd-run --user --scope --slice=dev-agents.slice --quiet -- bash -l`, through the script
`/usr/local/bin/dev-agents-shell` (found on dev: extensions run the default terminal's program as a shell, `-lic`, and
the Claude Code extension could not start while that program was `systemd-run` itself). Agents started from a terminal or from T3
Code are therefore inside the agents' ceiling; the editor keeps at least 1 GB it cannot lose.

Memory on the 6 GB server: editors up to 2 GB (1 GB guaranteed), agents up to 3 GB, the rest (about 0.7 GB of the
usable 5.7 GB, plus whatever the editors leave) for the operating system, `cloudflared` and SSH. The guarantee is what
matters: `MemoryMin` makes the kernel reclaim from the agents' slice before the editor's.

**Added during implementation**: a cgroup's guaranteed memory counts only up to its parents' guarantee, so the role
gives `user-<uid>.slice` and `user@<uid>.service` the same `MemoryMin` as the editors' slice (system drop-ins
`pons-dev.conf`); and the agents' slice has `MemorySwapMax=0`, so work past its ceiling stops instead of swapping.

**Found on dev (2026-12-28, proof 0008 row 6)**: with `MemoryHigh=3G` and `MemoryMax=3584M`, a stand-in in an editor
terminal was never stopped. The soft limit slowed it about 68,000 times, it stayed just under the ceiling, the server
had about 450 MB left, and every process spent about 90% of its time waiting for memory (memory pressure
`full avg10=89`); new editor terminals failed to start. The editor still typed and nothing restarted. So
`MemoryHigh` is gone and the ceiling is 3 GB: a runaway is stopped at once, with room left for the system.

**Known limit**: T3 Code's own web server shares the agents' slice with its agents, so at the ceiling it is slowed
with them but not killed (it is smaller than any agent). The spec's 2-second target (SC-004) is measured on the code
editor. An agent run from an editor extension (inside the extension host) counts against the editor's slice; the
runbook says to run agents from a terminal or T3 Code.

**Open, checked on uat (V2, V3)**: that Ubuntu 24.04's user manager has the memory controller delegated (systemd 255
delegates `cpu memory pids` to `user@.service` by default); that the machine-settings terminal profile is honoured
by code-server 4.151.

**Alternatives**: one cap on code-server's own unit (rejected: memory pressure in a cgroup slows every process in it,
so a runaway build would freeze the editor that holds it); `t3 service protect` (rejected: interactive, asks for
`sudo`, writes outside the repository); Docker containers per tool (rejected: Q2, no Docker on `dev`).

## R6 — The server base on `dev` (Q2)

**Decision**: the `dev` role reuses the `base` role's `logins.yml` (`include_role: base, tasks_from: logins.yml`): it
writes `authorized_keys` from `login_keys` (the owner's key and `pons-ci-uat-dev`, refusing a list that would lock
either out) and the `00-pons.conf` SSH drop-in (keys only, no root). For updates it installs `unattended-upgrades`
with `/etc/apt/apt.conf.d/52pons-unattended-upgrades` naming Ubuntu's origins and
`Unattended-Upgrade::Automatic-Reboot "false"`, and keeps `apt-daily.timer` and `apt-daily-upgrade.timer` on. Those
timers are `Persistent=true`, so a start after missed times runs them within minutes: updates install when `dev`
starts. No firewall, Docker, Caddy, swap or `cloudflared` upgrade.

**Rationale**: one copy of the login rules; the reboot is left to the nightly stop.

**Changed 2026-12-28**: terra removed the nightly stop (its pull request 117; dev runs non-stop), so nothing rebooted
dev and a new kernel never ran. The owner chose an automatic reboot only when an update needs one, at 03:00 UTC
(`dev_reboot_time`, after prod's windows): `Automatic-Reboot "true"`, `-WithUsers "true"`, `-Time` that value.

**Alternatives**: running the whole `base` role on `dev` (rejected: it reboots in a window when `dev` is off and adds
swap and Docker the owner did not choose); writing the SSH rules a second time (rejected: two copies drift).

## R7 — Credentials stay the owner's (Q1)

**Decision**: no secret for `dev` in the repository and no task that reads, writes or lists them. The owner signs in
to Claude Code (`claude auth login`) and Codex (`codex login`) in the editor's terminal, or from T3 Code's welcome
page, and adds a fine-grained GitHub token with **read-only** contents on the repositories they need, kept in git's
credential store. The runbook (`dev-first-sign-in`) shows the steps, and says that `dev` must never hold a token
that can push (terra `credentials.md` rule 3).

The `base` logins task rewrites `authorized_keys` on every run, so a key the owner adds there by hand is removed; the
owner's extra keys go in `inventory/group_vars/env_dev.yml` by pull request, as on the production servers.

## R8 — Where runs come from, and the uat rehearsal

**Decision**:
- `playbooks/dev.yml`: imports `expected-servers.yml`, then runs role `dev` on `role_dev` for target `dev`, and on
  `role_uat` for target `uat` only.
- `.github/workflows/dev.yml`: `workflow_dispatch` with `check: setup | reach` (setup: a `--check --diff` preview in
  the summary, then the setup; reach: the read-only check of R9). Environment `dev` (from `main` only), the `dev`
  server's queue. Starting it is the owner's approval of that run. `scripts/run-playbook.sh dev` already fails,
  naming terra's `dev` workflow, when `dev` is stopped.
- `playbooks/server.yml`, `databases.yml`, `cache.yml` and the others keep refusing `dev`; `dev.yml` refuses every
  target but `dev` and `uat`.
- **The uat rehearsal**: `roles/dev/` and `playbooks/dev.yml` are added to `scripts/server-level-paths.txt`, so the
  uat gate requires a pass. `scripts/uat-test.sh` gains a step: `dev.yml` twice (the second run changes nothing), then
  after its existing reboot, both services active and both ports listening on `127.0.0.1` only. uat already has the
  `base` role; the rehearsal proves the `dev` role on top of it, which is close enough for a throwaway check and
  catches the install, the units, the slices and the policy.

**Rationale**: the `dev` environment takes `main` only, so a branch can never run on `dev` itself; uat is the
constitution's place for server-level changes.

## R9 — Proving `dev` cannot reach prod

**Decision**: `playbooks/dev-reach.yml`, read-only, on `role_dev`: a TCP connection with a 5-second limit to each of
prod's private addresses on SSH (22), to the MySQL (`10.10.2.20:3306`), to the AI database on `workers` (5432) and to
both caches (6380, 6381) **must fail**. It absorbs `cache-dev-check.yml` (spec 007's single check), which the `cache`
workflow's `dev` target then calls by its new name, so one playbook answers "can `dev` reach prod?". Addresses come
from `inventory/group_vars/all.yml` (`prod_private_addresses`), because `dev` cannot read prod's facts.

## R10 — What `dev` is exempt from

- **Monitoring**: Constitution IX exempts `dev` (no path to prod's monitoring); no alert rule, no Alloy. The runbook is
  its watch (FR-020).
- **drift**: `dev` is stopped most of the time, so the daily comparison does not include it; a repeat run is its check
  (spec US6).
- **Backups**: out of scope; the runbook says work not pushed is not backed up.

## Checks to make on uat (V) and on `dev`

| # | Check | Where |
|---|---|---|
| V1 | A browser through the tunnel opens T3 Code under `clients: ["local-browser"]`, or with one pairing (R3) | `dev`, by the owner |
| V2 | The user manager has the memory controller: `systemctl --user show dev-agents.slice -p MemoryMax` is enforced (a stand-in allocating past 3.5 GB is killed, the editor answers) | uat, then `dev` |
| V3 | A terminal opened in the editor is in `dev-agents.slice` (`/proc/self/cgroup`) | `dev` |
| V4 | After a reboot (uat) and a stop and start (`dev`), both services are active with no run, ports on `127.0.0.1` only | uat, `dev` |
| V5 | `t3 policy show` lists the policy as loaded | uat, `dev` |
| V6 | The tunnel software is untouched: a test refuses any `cloudflared` name or path in the `dev` role and playbooks, and its service's start time (`systemctl show cloudflared -p ActiveEnterTimestamp`) and package version (`dpkg-query -W cloudflared`) are the same before and after the runs. Nothing under `/etc/cloudflared/` is read: it holds the tunnel token | `dev` |
