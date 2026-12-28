# Role `dev`

Sets up the development server terra hands over (spec 008; terra `docs/pons/dev-role.md`). Run by
`playbooks/dev.yml` from the `dev` workflow while `dev` runs, and on uat by `scripts/uat-test.sh`.

## What it installs

- The `base` role's login rules (keys only, no root), and security updates, with a reboot at `dev_reboot_time` (03:00
  UTC) on a day one needs it (`tasks/base.yml`). No firewall, Docker, Caddy or swap (spec Q2).
- Node.js, code-server and T3 Code at the versions and checksums in `inventory/group_vars/role_dev.yml`, the listed
  Ubuntu packages, the coding agents (once, if missing) and the pinned editor extensions.
- T3 Code's machine policy `/etc/t3code/policy.json`: browsers on this server only, no T3 Connect, LAN pairing,
  telemetry or self-updates.
- Two user services of `ubuntu`, started at boot by lingering: `code-server.service` on `127.0.0.1:8080` in
  `dev-editors.slice`, and `t3code.service` on `127.0.0.1:3773` in `dev-agents.slice`. The editor's terminals open in
  the agents' slice through its machine settings. Limits: `dev_limits`.

## What it never touches

- `cloudflared`: its package, configuration, token and service. The role does not name it.
- The owner's own files: the workspace, `~/.config/code-server/`, the editor's user settings, `~/.t3/`, the agents'
  sign-ins and git's credentials. It removes nothing it did not install.
