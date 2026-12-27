# Contract: how an app gets its cache (with fabrica)

A change to fabrica's runtime contract (Constitution X): the linked fabrica pull request adds these two settings to its
guide's list of environment variables, with the rules below. Linked pull request: https://github.com/Okoyenta/fabrica/pull/1 (T048).

## Asking for it (pons)

1. The `passwords` workflow, input `cache: <name>`, opens a pull request adding `<name>` to `environments/products.yml`
   `cache:` and its two encrypted password files. The owner merges it.
2. The app's entry in `environments/staging/config.yml` gets `cache: <name>`; later, in its own pull request, the same in
   `environments/prod/config.yml`.

Nothing else: no role, playbook or workflow. The next run of the `cache` workflow per environment adds the login
(restarting that store, which empties it, research R8); the next deploy hands out the settings. Order: cache run, then
deploy. `scripts/versions.py` refuses a `cache:` whose name has no login (FR-013).

## What the app receives

| Variable | Example (staging) | Notes |
|---|---|---|
| `REDIS_URL` | `redis://lumen:<password>@10.10.2.148:6381/0` | the address and port differ per environment; never log it |
| `REDIS_PREFIX` | `lumen:` | every key and channel the app uses must start with it |

## What the app must do (fabrica)

- Use `REDIS_URL` as given: it names the login (`<name>`), so clients must send a user name (`AUTH <user> <password>`,
  RESP3 `HELLO … AUTH`); every current Redis and Valkey client does when the URL has one.
- Start every key and pub/sub channel with `REDIS_PREFIX`; other keys are refused with `NOPERM`.
- Treat the store as a cache: any key may be gone at any time (eviction at the ceiling, restart, a login change).
  Rebuild from the source of truth. Sessions and job queues that must survive need a later pons spec first.
- Do not use `SCAN`, `KEYS`, `SELECT`, `FLUSHDB` or `FLUSHALL`; keep track of your own keys or give them expiries.
- Set an expiry on keys where one makes sense; eviction removes the least recently used keys of every product when the
  store is full.
- Reconnect after a dropped connection (restarts at 04:30 UTC with `workers`' updates, and on any cache run).
- Clients may hold a few connections per container; the store accepts 256 in all.
