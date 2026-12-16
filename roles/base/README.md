# base

What every server needs before anything runs on it (spec 002, research.md R5 to R7): logins by key only and never as
root, daily security updates with a reboot window, limited logs, the right time, and swap. It also
switches off `rpcbind`, which the image starts and which listens on every address.

| Variable | From | Meaning |
|---|---|---|
| `login_keys` | `inventory/group_vars/env_*.yml`, a copy of terra's `stacks/*/keys/` | the only keys that may log in |
| `reboot_time` | `inventory/group_vars/role_*.yml` | when an update may reboot this server, UTC |
| `base_swap_mb` | defaults | size of the swap file. Changing it does not resize a file that exists |
| `base_journal_limit` | defaults | size limit of the system's log |

Logs are in the journal only (`journalctl`); there is no `/var/log/syslog`.
