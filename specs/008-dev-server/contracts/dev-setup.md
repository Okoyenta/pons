# Contract: the dev setup (spec 008)

What the owner and terra can rely on. terra's side is `../terra/docs/pons/dev-role.md`; nothing here changes it.

## Addresses (unchanged, terra's)

| Address | Tool | Listens on | Through |
|---|---|---|---|
| `https://vscode.appliedintelligent.com` | code-server 4.151.0 | `127.0.0.1:8080` | terra's tunnel route, Access for the owner's email |
| `https://code.appliedintelligent.com` | T3 Code 0.1.18 | `127.0.0.1:3773` (T3 Code's default, confirmed: research R2) | the same |

Nothing pons installs listens on any other address. code-server runs with `--auth none` because, and only while, it
listens on `127.0.0.1`. T3 Code's machine policy allows local browsers only and turns off T3 Connect, LAN pairing,
preview tunnels, telemetry and self-updates (research R3).

## The `dev` workflow (`.github/workflows/dev.yml`)

| Input | Values | Does |
|---|---|---|
| `check` | `setup` (default) | Preview (`--check --diff`, in the job summary), then the setup. Fails at once if `dev` is stopped, naming terra's `dev` workflow |
| | `reach` | Read-only: `dev` must fail to connect to prod's servers (SSH), the MySQL, the AI database and both caches (research R9) |

Runs from `main` only (GitHub environment `dev`), in `dev`'s run queue. The owner starts it; starting it is the
approval of that run. `dev` must already be running (terra's `dev` workflow, start).

## Memory

| Slice | Holds | Limits |
|---|---|---|
| `dev-editors.slice` | the editor, its extension host and language servers | at least 1 GB kept, at most 2 GB |
| `dev-agents.slice` | T3 Code and its agents; every terminal opened in the editor | largest process stopped at 3 GB; no soft limit (PR 93, proof 0008) |

An agent run from an editor extension counts against the editor's share; run agents from a terminal or T3 Code.

## The owner's part

- After the first setup: sign in to Claude Code and Codex, and add a **read-only** git token (runbook
  `dev-first-sign-in`). Never a token that can push.
- Finished work: fetch the commits from `dev` over SSH from the laptop and push from there (runbook `dev-work-out`).
- Anything installed by hand stays until terra replaces the server; the setup does not remove it, and does not bring
  it back.
- `dev` runs non-stop (terra pull request 117) and reboots at 03:00 UTC on a day an update needs it: save and commit
  before leaving work running overnight.

## Exempt

No metrics, logs or alerts (Constitution IX), no `drift`, no backups. The repeat run is the check (spec US6).
