# Data model: Dev server (spec 008)

Nothing here is a database. These are the repository's settings for `dev` and the state a run leaves on the server.

## DevTools (repository: `inventory/group_vars/role_dev.yml`, key `dev_tools`)

| Field | Type | Rule |
|---|---|---|
| `code_server.version` | string `X.Y.Z` | Required. The `.deb` `code-server_<version>_arm64.deb` from GitHub releases |
| `code_server.sha256` | 64 hex | Required. pons's own checksum of that file (research R1) |
| `t3code.version` | string `X.Y.Z` | Required. Stable releases only (no `-nightly`) |
| `t3code.sha256` | 64 hex | Required. As in the release's `SHA256SUMS` for `t3-<version>-linux-arm64.tar.gz` |
| `node.version` | string `vX.Y.Z` | Required. An LTS release |
| `node.sha256` | 64 hex | Required. As in the release's `SHASUMS256.txt` for `node-<version>-linux-arm64.tar.xz` |
| `packages` | list of Ubuntu package names | Installed at the archive's version; kept current by security updates |
| `npm_global` | list of npm package names, no version | Installed as `ubuntu` **only if absent**; they update themselves (research R4) |
| `extensions` | list of `publisher.name@X.Y.Z` | Each pinned; installed from Open VSX when that id at that version is missing |

Validation (`tests/test_dev.py`): every version and checksum present and well formed; no nightly T3 Code; every
extension pinned; no `npm_global` entry carries a version; no entry names `cloudflared`.

## DevLimits (repository: `inventory/group_vars/role_dev.yml`, key `dev_limits`)

| Field | Value | Rule |
|---|---|---|
| `editors_min` | `1G` | `MemoryMin` of `dev-editors.slice` |
| `editors_max` | `2G` | `MemoryMax` of `dev-editors.slice`; greater than `editors_min` |
| `agents_high` | `3G` | `MemoryHigh` of `dev-agents.slice`; less than `agents_max` |
| `agents_max` | `3584M` | `MemoryMax` of `dev-agents.slice` |

Validation: `editors_max + agents_max` ≤ 5.5 GB, so the operating system, `cloudflared` and SSH keep at least about
0.2 GB beyond both maxima on the 5.7 GB the server shows; `editors_min` ≥ 1 GB (research R5).

## LoginKeys (repository: `inventory/group_vars/env_dev.yml`, key `login_keys`)

As for uat: `owner` and `pons-ci-uat-dev`, from terra's `credentials.md`. The `base` role's logins task refuses a list
without both.

## Server state left by a run (`dev`, and uat in the rehearsal)

| Path | Owner, mode | What |
|---|---|---|
| `/usr/lib/code-server/`, `/usr/bin/code-server` (from the `.deb`) | root | the editor |
| `/opt/t3code/<version>/`, `/usr/local/bin/t3` | root, 0755 | T3 Code |
| `/opt/node/<version>/`, `/usr/local/bin/{node,npm,npx}` | root, 0755 | Node.js |
| `/opt/node/<version>/etc/npmrc` | root, 0644 | `prefix=${HOME}/.npm-global` (a Node.js tarball reads its global settings there) |
| `/etc/t3code/policy.json` | root, 0644 | T3 Code's machine policy (research R3) |
| `/etc/systemd/user/{code-server.service,t3code.service,dev-editors.slice,dev-agents.slice}` | root, 0644 | units and slices (R1, R2, R5) |
| `/var/lib/systemd/linger/ubuntu` | root | lingering on for `ubuntu` |
| `~ubuntu/.local/share/code-server/Machine/settings.json` | ubuntu, 0644 | the terminal profile only (R5) |
| `/etc/ssh/sshd_config.d/00-pons.conf`, `~ubuntu/.ssh/authorized_keys` | as `base` | keys only (R6) |
| `/etc/apt/apt.conf.d/{20auto-upgrades,52pons-unattended-upgrades}` | root, 0644 | updates at start, no reboot (R6) |

Never written or read by a run: the owner's workspace folders, `~/.config/code-server/`, the editor's user settings,
`~/.t3/` (T3 Code's data), the agents' sign-ins (`~/.claude*`, `~/.codex/`), git's credential store, anything under
`/etc/cloudflared/` or the `cloudflared` package and service.

## State of the services

`code-server.service` and `t3code.service`: `enabled` in the user manager, started at boot through lingering;
`Restart=always`. Out of memory in a slice: the largest process is killed (`OOMPolicy=continue`), the service stays.
