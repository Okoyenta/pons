# Brief 13: Redis for apps, when a product needs it

## Goal
Give apps a fast shared store for caches, rate limits, sessions and short queues, without any product
running its own and without staging ever touching prod's data.

## What
- One Redis for prod and one for staging, on `workers`, each in its own Compose project with its own
  password, memory limit and data. Neither can reach the other's keys.
- Reachable from `app` and `workers` only, through the host firewall; never from the internet, dev or uat.
- An app asks for it with one line in its environment's configuration and gets `REDIS_URL`, the way it
  gets `DATABASE_URL` from brief 6's deploy. Adding a product needs configuration only.
- A fixed memory ceiling per instance, and an eviction rule that fits what the store is used for.
- Passwords generated once, stored encrypted, never shown in logs or on a command line (as brief 4).
- Monitoring: up and down, memory near its ceiling, evictions, connections, and the expected-container
  list so ServiceDown covers it.
- Images pinned by digest, arm64. `drift` compares it with the repository daily.

**In scope:** everything above. Memory on `workers`: 128 MB for prod and 64 MB for staging, taken from the
share the build guide keeps for `<app>-worker` containers (about 2.55 GB).
**Out of scope:** backups of Redis data while it holds only what can be rebuilt (caches, rate limits); a
Redis per app; clustering or a replica; anything on `app`'s memory; what each app stores (fabrica).
**Waiting on:** briefs 3 to 6, and a product that needs it.
**Open questions:**
- What the first product keeps in it. Cache only means no persistence and no backups. Sessions or job
  queues that must survive a restart mean persistence on `workers`' disk and a place in brief 5's nightly
  copies and restore drill.
- Redis or Valkey. Both speak the same protocol to apps; the choice is the licence and the image
  (Valkey is BSD-licensed, Redis 8 offers AGPLv3 among its licences). Either must have an arm64 image
  that can be pinned by digest.
- One instance per environment with logical databases per app, or ACL users per app with key prefixes.
  The second keeps one app's bug from flushing another's keys.
- Whether 128 MB and 64 MB are enough, once the first product says what it stores.

## Why
Products usually want a cache or a queue soon after launch. If each adds its own Redis, memory on
`workers` goes in pieces nobody counts, staging and prod may end up sharing one, and nothing watches them.
Deciding where it runs, how apps reach it and how it is kept apart now costs little; untangling several
ad hoc instances later does not.

## Prompt for /specify
Give our apps a shared Redis, one for prod and one for staging, on our workers server. Each has its own
password, memory ceiling and data, and neither environment can read or change the other's keys. Only our
two production servers can connect; the internet, the development server and the test server cannot. An
app gets its Redis address and password by asking for it in its environment's configuration, so adding a
product needs configuration only. Passwords are generated, stored encrypted and never appear in logs.
Alerts cover Redis being down, its memory near the ceiling, and keys being evicted. Whether its data must
survive a restart, and so be backed up and restored, follows from what the first product stores in it.
Done means: an app in each environment can store and read a key, is refused with the other environment's
password, the development server cannot connect, filling it past its ceiling behaves as configured and
raises the alert, a second run changes nothing, and memory stays within the agreed share. The cost is zero.
