# cloudflared_upgrade

Upgrades the tunnel software's package, and nothing else (spec 002, research.md R10). Its settings, token and service
are terra's: the role stops if any of them changed, and never reads the token. Never run it on dev.

- It upgrades only when the server's version is older. It never downgrades.
- The restart cuts this run's own connection. systemd does it, and the role then logs in again.

| Variable | Meaning |
|---|---|
| `cloudflared_upgrade_version`, `_sha256` | the wanted release and the fingerprint of its arm64 package |
| `cloudflared_upgrade_previous_version`, `_previous_sha256` | where uat starts, to rehearse the upgrade |

To upgrade, follow `docs/runbook.md`, `tunnel-software-upgrade`.
