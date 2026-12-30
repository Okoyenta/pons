# firewall

Drops incoming traffic that is not listed in `templates/firewall.nft.j2`, and keeps containers away from other
machines and from the server's cloud identity (spec 002, research.md R4).

Two rules must never go: traffic inside the server, which carries tunnel logins, and SSH from the private network,
which carries terra's emergency access. `tests/test_firewall_rules.py` fails without them.

- It loads through its own service, `pons-firewall`. Ubuntu's `nftables` service stays off: stopping it deletes
  Docker's and Oracle's rules as well.
- The image's own incoming and forwarding rules are removed. Its `InstanceServices` rules stay: they keep ordinary
  users away from the server's disk.
- A container cannot reach a service on the server itself.
- Monitoring (spec 003): on `workers`, app's address may reach the collector's two receiver ports; on every server,
  containers may not send to those ports, so staging cannot reach production's monitoring.
- The AI database (spec 004): on `workers`, only the addresses in `database_clients` (app's) may reach port 5432,
  which the database publishes on the private address. Containers on `workers` reach it without crossing that drop.
- The caches (spec 007): on `workers`, only the addresses in `cache_clients` (app's) may reach ports 6380 (prod) and
  6381 (staging), which the stores publish on the private address. Docker has changed the port to the container's
  6379 by the time the forward chain sees it, so the rule matches the original port (`ct original proto-dst`).
  Containers on `workers` reach them without crossing the drop; each store's password keeps the other environment out.

- Hosted sites (spec 009): a container on a bridge named `site-*` reaches the internet and name lookups, and no private
  address: not the databases, the caches, the other server or another container. The two lines come before every line
  that lets something through. `roles/sites` refuses to start a site while they are missing.

| Variable | From |
|---|---|
| `private_network` | `inventory/group_vars/env_*.yml`, a copy of terra's output `vcn_cidr` |
| `monitoring_receiver_ports` | `inventory/group_vars/all.yml` (spec 003) |
| `monitoring_senders` | `role_workers.yml`: app's address, from the facts read at the start of the run; `role_uat.yml`: uat's network. `all.yml`: empty elsewhere |
| `database_clients` | `role_workers.yml`: app's address, from facts; `role_uat.yml`: uat's network. `all.yml`: empty elsewhere (spec 004) |
| `cache_clients` | the same, for the caches (spec 007) |
| `cache_stores` | `all.yml`: each cache's port (spec 007) |
