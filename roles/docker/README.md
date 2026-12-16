# docker

Docker Engine and Compose from Docker's own source, in exact versions (spec 002, research.md R8).

- A port published without an address is reachable from the server itself only.
- Each container keeps at most 30 MB of logs.
- Nobody joins the `docker` group: it would be a second way to become root.

| Variable | Meaning |
|---|---|
| `docker_packages` | packages with their exact versions |
| `docker_log_size`, `docker_log_files` | log limit per container |

To upgrade, change the versions and follow `docs/runbook.md`, `uat-test`. Containers restart with Docker. It reads no
terra output.
