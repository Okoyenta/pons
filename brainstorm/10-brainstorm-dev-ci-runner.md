# Brief 10: fabrica's checks on the dev server

## Goal
Let fabrica become a private repository without paying for CI, by running its tests and checks on the
dev server, while dev still holds no credential that can push code or publish an image.

## What
- A GitHub Actions runner on `dev`, registered to fabrica only, with labels fabrica's workflows can
  target (for example `self-hosted`, `dev`, `arm64`). One job at a time.
- It runs as its own user, not `ubuntu`: no `sudo`, and no way to read the owner's home, where the
  agents' sign-ins, the read-only git token and the owner's work live.
- Its own memory ceiling, so a build cannot freeze the editors. The limits together still leave room
  for the operating system and the tunnel software.
- It starts at every boot and comes back by itself after a crash, with no pons run. Its version is
  pinned in the repository and checked against a pinned checksum, as for the editors.
- Only jobs that need no secret run there. fabrica's workflows that target it declare
  `permissions: contents: read` and use no secrets. Image builds, publishing to the registry and the
  release bot stay on GitHub's own runners, so no credential that can publish or push ever reaches dev.
- It never touches the tunnel software, and `dev` still cannot reach prod or its databases.

**In scope:** everything above; runbook entries (the runner is offline, a job filled the disk, adding
or removing the runner); a proof.
**Out of scope:** fabrica's workflow files and making fabrica private (fabrica, and the owner in GitHub's
settings); building and publishing images; the release bot; a runner for pons or terra. Both are
public, and a runner for a public repository would run any stranger's pull request on dev, so they
must never get one.
**Waiting on:** brief 7 (dev server, built). A linked terra change: terra's dev contract
(`docs/pons/dev-role.md`, `docs/pons/credentials.md`) must allow the runner and state its credential
rule first (terra brief 17). fabrica's side: its test and lint jobs target the runner.
**Open questions:**
- **How the runner is registered.** Registering needs a short-lived token from fabrica's settings. The
  options: the owner registers it by hand once, as for the agents' sign-ins (spec 008 Q1); or a
  registration token from a vault secret that terra adds. The token must never be in the repository, a
  log or a command line.
- **Memory.** The editors keep 1 GB and may use 2 GB, and agent work may use 3 GB, out of 6 GB. The
  runner either shares agent work's 3 GB or the split changes. A build that needs more stays on
  GitHub's runners.
- **Updates.** The runner updates itself by default, but GitHub stops sending jobs to a runner that falls
  too far behind. Pinning means turning self-updates off and updating by pull request in time.
- **Containers and databases.** Docker is not on `dev` (spec 008 FR-015). Tests that need a database or
  a container either get a local database installed for tests only, or stay on GitHub's runners.
- **One runner for every job, or one per job** (`--ephemeral`). One per job leaves nothing behind
  between jobs, but re-registering by itself needs a credential on `dev` that can add runners.
- **Who can start jobs.** The runner runs code from any fabrica branch, so anyone who can push to fabrica
  can run code on `dev`. Today that is the owner only, and fabrica's settings should keep it that way.
- **The uat rehearsal.** uat runs the same role, but must not register a runner to fabrica. The
  rehearsal installs and starts the runner without registering it, or registers it to nothing.

## Why
A private repository pays for GitHub's runners beyond a monthly allowance, and native Arm runners for
private repositories are paid. `dev` is Arm, costs nothing, already runs non-stop, and cannot reach prod.
But it also holds the owner's sign-ins and must never hold a credential that can push, because uat's
branch code shares dev's credentials (terra `docs/pons/credentials.md`). So the runner must be walled
off from the owner's files, and only jobs that need no secret may run on it.

## Prompt for /specify
Run our application repository's tests and checks on our development server, so that the repository can
be private without paying for CI. The server gets a runner for that repository only, which takes one job
at a time, runs as its own user with no administrator rights and no access to the owner's files and
sign-ins, and has its own memory ceiling so a build cannot freeze the editors. It starts at every boot and
comes back by itself after a crash. Its version is pinned in the repository. Only jobs that need no
secret and can only read the code run there; building and publishing images and the release bot stay
on GitHub's own runners, so no credential that can push code or publish an image reaches the server.
The software that connects the server to us is never touched. Done means: a test job from the
application repository runs on the server and passes; the job cannot read the owner's files; a build at
its memory ceiling leaves the editors answering; the runner is back after a stop and start with no
further work; a second run changes nothing; and the server still cannot reach prod or its databases.
The application repository's workflow files and making it private are not part of this. The cost is
zero.
