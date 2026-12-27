# Contract: a store on `workers`

What `roles/cache` renders for one environment. Values in `<>` come from `cache_stores.<env>` (data-model.md) or
facts. Read by the cache playbook, the tests (`tests/test_cache.py`) and the proof.

## `valkey.conf`

```conf
# Written by pons (spec 007, research.md R2, R3). A cache: nothing is written to disk, a restart empties it.
bind 0.0.0.0
port 6379
protected-mode yes
aclfile /etc/valkey/users.acl
maxmemory <90mb | 44mb>
maxmemory-policy allkeys-lru
maxmemory-samples 5
lazyfree-lazy-eviction yes
maxclients 256
io-threads 1
save ""
appendonly no
dir /data
loglevel notice
logfile ""
```

`bind 0.0.0.0` is inside the container's network only; what the server exposes is the Compose `ports:` list below.

## `compose.yml`

```yaml
name: cache-<env>
services:
  valkey:
    image: <cache_image>
    user: "999:999"
    command: [valkey-server, /etc/valkey/valkey.conf]
    restart: unless-stopped
    mem_limit: <128m | 64m>
    read_only: true
    tmpfs: ["/data:size=1m,mode=0700,uid=999,gid=999"]
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    ports:
      - 127.0.0.1:<6380 | 6381>:6379
      - <workers' private address>:<6380 | 6381>:6379
    volumes:
      - ./valkey.conf:/etc/valkey/valkey.conf:ro
      - ./users.acl:/etc/valkey/users.acl:ro
      - ./metrics:/run/pons:ro
    healthcheck:
      test: [CMD-SHELL, 'VALKEYCLI_AUTH="$$(cat /run/pons/password)" valkey-cli --no-auth-warning --user metrics ping | grep -qx PONG']
      interval: 30s
      timeout: 5s
      retries: 5
      start_period: 10s
```

## `users.acl`

Rendered with `no_log: true`; mode 0400, owner 999. `<hash>` is the SHA-256 of the login's password in lower-case hex.
Lines in this order, products sorted by name:

```text
user default off resetpass resetkeys resetchannels -@all
user metrics on #<hash> resetkeys resetchannels -@all +ping +info +client|info +client|setname +slowlog|get +slowlog|len +latency|latest +latency|histogram
user <p> on #<hash> resetkeys ~<p>:* resetchannels &<p>:* +@all -@admin -@dangerous -select -move -swapdb -scan -randomkey -function|load -function|delete -function|flush -function|restore -script|flush -script|kill
```

### Product login: what it can and cannot do

| Can | Cannot |
|---|---|
| Any data command on keys `<p>:*` (strings, hashes, lists, sets, sorted sets, streams, expiries, `INCR` for rate limits) | Any key outside `<p>:*`, for reading, writing or deleting |
| `MULTI`/`EXEC`, `EVAL`/`EVALSHA`/`FCALL` on its keys, `SCRIPT LOAD` | `FLUSHALL`, `FLUSHDB`, `KEYS`, `SCAN`, `RANDOMKEY` |
| Publish and subscribe on channels `<p>:*` | `SELECT`, `MOVE`, `SWAPDB`: everything stays in database 0 |
| `PING`, `HELLO`, `CLIENT SETNAME`, `AUTH` | `CONFIG`, `ACL` changes, `SHUTDOWN`, `DEBUG`, `MONITOR`, `INFO`, `FUNCTION` changes, `SCRIPT FLUSH` |

A product that needs `SCAN` asks; allowing it shows every product's key names to every product (research R5).

## Firewall

`roles/firewall/templates/firewall.nft.j2`, forward chain, after the AI database's rule and above the drop of
traffic from another machine to a container:

```nft
{% for client in cache_clients %}
		ip saddr {{ client }} ct original proto-dst { 6380, 6381 } accept
{% endfor %}
```

Corrected while building PR 2: published ports reach the forward chain after Docker's NAT, with the container's port
6379, so `tcp dport { 6380, 6381 }` would never match. The rule matches the port the client asked for. No drop of its
own: the existing `iifname <interface> drop` refuses every other machine, and a drop by port would also refuse the
worker containers on `workers` that use the cache (research.md R4).

`cache_clients`: `role_workers.yml` app's address from facts; `role_uat.yml` `["{{ private_network }}"]`; `all.yml` `[]`.
`tests/test_firewall_rules.py` checks the rule, its drop, and that the two existing rules that must never go remain.

## The `cache` workflow

| Input | Values | Effect |
|---|---|---|
| `target` | `staging`, `prod` | the store set up; the GitHub environment and age key used |
| `drill` | `none`, `fill`, `down` | staging only: `fill` writes three times the ceiling under a temporary login; `down` stops the store until the next run without a drill. Added with PR 4 |
| `proof` | bool | after setup, runs `playbooks/cache-proof.yml` (quickstart.md). Added with PR 4 |

Jobs: `preview` (environment `staging`, no key, `--check --diff`, queue `servers-prod`), then `apply` (environment
`<target>`, run lock; prod waits for the owner's approval). The summary names the store it restarts, never a value.
