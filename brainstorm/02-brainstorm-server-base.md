# Brief 2: Server base

## Goal
Turn the bare prod servers into safe, ready-to-use hosts, with every server-level change proven on a
throwaway server first, because a mistake here can lock everyone out.

## What
- On `app` and `workers`: key-only SSH with no root login, automatic security updates with a set
  reboot window, limited system logs, correct time, 2 GB of swap, and a container runtime with capped
  logs.
- A host firewall that drops everything unexpected but can never cut SSH arriving through the tunnel.
- On `app`: a local web proxy that only the tunnel can reach, serving a holding page on
  `appliedintelligent.com` and `staging.appliedintelligent.com`.
- Upgrades of the tunnel software's package only, one server at a time, never its configuration.
- A run against uat from any branch, then prod from `main`: `app` first, then `workers`.
- A check that keeps a server-level pull request red until a uat run from that commit has passed.
- A scheduled dry run against prod that reports any difference as drift.

**In scope:** everything above.
**Out of scope:** metrics and alerts (brief 3); the registry login (brief 7); the dev server (brief 11).
**Waiting on:** brief 1. Afterwards, terra unpauses the two site monitors.
**Open questions:**
- How the scheduled dry run gets its credentials. Since 2026-12-16 the `prod` environment waits for the
  owner's approval, so a scheduled run there would never start by itself. Its report is also public, so
  it must not show secrets.
- The reboot window. It must avoid the nightly backups (02:00 UTC) and Sunday's database maintenance
  (05:00 UTC).
- Principle IX wants metrics and an alert for every service, and monitoring arrives in brief 3. This
  needs a recorded exception that ends with brief 3.
- How a drift report reaches the owner before brief 3 exists.

## Why
Every later service stands on these hosts. Setting them up by hand would leave servers nobody can
rebuild, and terra has already replaced `workers` once. The uat run matters most here: a wrong
firewall or SSH setting removes the only everyday way in.

## Prompt for /specify
Prepare our two production servers to run services safely, entirely from the repository. Each server
allows only key-based logins, installs security updates by itself within a set reboot window, keeps its
logs and time under control, has swap space, and can run containers. A host firewall drops unexpected
traffic but can never cut the administrative access that arrives through our tunnel. The app server
answers our main and staging site names with a holding page, reachable only through the tunnel. The
tunnel's own software may be upgraded, but its configuration is never touched. Any server-level change
must first pass on a throwaway test server, from the same commit, before it can be merged; it then goes
to production one server at a time. A scheduled dry run reports any difference between the repository
and the servers. Done means: a test-server run and the production runs pass, a second run changes
nothing, both site names show the holding page, administrative access survives a reboot, and no service
listens on a public address. The cost is zero.
