# caddy

The web proxy on `app` (and uat). It listens on `127.0.0.1:80`, where terra's tunnel sends every public name, and
picks the service by name. It runs on the server and not in a container, because a container would have to join
both staging's and production's networks (spec 002, research.md R9).

It serves the holding page for `caddy_holding_names`, the routes each environment's deploy writes to
`/etc/caddy/sites/<env>.caddy` (spec 006; this role keeps the folder and never touches its files), and answers 404 to
any other name.

| Variable | Meaning |
|---|---|
| `caddy_version` | exact version |
| `caddy_holding_names` | names that show the holding page |

The names are routes in terra's `stacks/prod/servers.tf`; a new one starts there.
