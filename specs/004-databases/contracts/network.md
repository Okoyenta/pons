# Contract: who can reach which database

## The managed MySQL (terra's)

| From | Reaches `10.10.2.20:3306` | Enforced by |
|---|---|---|
| `app`, `workers` (and their containers, through the server's address) | yes | terra's `mysql` security group |
| CI, laptops, the internet | no | no route, no public address (terra) |
| dev, uat | no | separate networks with no path to prod (terra); proved by `connect` (research.md R10) |

Inside MySQL: every login's host part is `10.10.0.0/255.255.0.0` (the private network; `app` is 10.10.1.137, `workers` 10.10.2.35). `REQUIRE SSL` waits for
brief 7 (research.md V2).

## The AI database on `workers`

| Listens on | Port | For |
|---|---|---|
| `127.0.0.1` | 5432 | the collector (host network), the setup (also over the socket) |
| `workers`' private address | 5432 | `app`'s containers, `workers`' containers |
| socket `/opt/pons/databases/socket` | — | the setup as root (the administrator); mode 0700 |
| `0.0.0.0` | — | never |

**Firewall on `workers`** (`roles/firewall/templates/firewall.nft.j2`, chain `forwarded`), above the drop of traffic
from another machine to a container:

```nft
# The AI database (spec 004, contracts/network.md). Only app's address; containers on workers do not cross this chain's drop.
ip saddr {{ client }} tcp dport 5432 accept      # one line per address in database_clients
```

| Server | `database_clients` |
|---|---|
| `workers` | `app`'s private address, from facts |
| uat | uat's own network (`private_network`), so the uat test covers the rule |
| others | `[]` |

**`pg_hba.conf`**, in this order:

```text
local  all          postgres                         trust          # socket: root and the container only
host   <db>         <login>     10.10.1.0/24         scram-sha-256  # app's subnet; one line per login and its database
host   <db>         <login>     172.16.0.0/12        scram-sha-256  # containers on workers; the collector (V3)
host   all          all         all                  reject
```

`metrics` may open the database `postgres` only. Expected refusals: any login on another database ("no pg_hba.conf
entry"); anything from dev or uat (no route); anything from a machine other than `app` and `workers` (firewall).
