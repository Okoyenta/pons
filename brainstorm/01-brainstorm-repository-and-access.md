# Brief 1: Repository, checks and reaching the servers

## Goal
Give pons a safe way to work before it changes anything: every change is checked, and CI can reach
each server through Cloudflare with credentials that keep unmerged branches away from prod.

## What
- Checks on every commit and pull request: formatting, linting, playbook syntax, and proof that
  every secrets file is encrypted.
- A server list built from terra's tags, so a server added in terra appears here with no edit.
- Each credential set lists only its own servers, and a run fails if an expected server is missing: a
  missing right looks like an empty list.
- A connection test that logs in to a server through Cloudflare Access and changes nothing.
- **Two separate credential sets** (decided 2026-12-14), each with its own cloud identity and SSH key:
  - one for the prod servers, used by staging, prod and shared, from `main` only
  - one for uat and dev, which cannot read any prod secret or log in to a prod server
- Five GitHub environments (`staging`, `prod`, `shared`, `uat`, `dev`), each holding only what it
  needs. Only `uat` accepts any branch. Made 2026-12-14, with no repository-wide secret. Each holds
  `OCI_USER_OCID`, `OCI_FINGERPRINT`, `OCI_TENANCY_OCID`, `OCI_REGION`, `OCI_PRIVATE_KEY` and
  `SSH_PRIVATE_KEY`: the `pons` identity and `pons-ci` key in `staging`, `prod` and `shared`; the
  `pons-uat-dev` identity and `pons-ci-uat-dev` key in `uat` and `dev`.
- Encryption keys for `staging`, `prod`, `shared` and `dev`, made by the owner, plus an offline
  recovery key that can open every secrets file.
- Runs that touch the same server wait for each other.
- The checks become required on `main`, which ends the constitution's remaining exception. The
  repository is public (2026-12-16), so logs and summaries must never show a secret
  (`docs/github-settings.md`).

**In scope:** everything above; the README and the first `docs/runbook.md` entries; correcting the
build guide where it allows a migration that is not backward compatible (constitution VII forbids it).
**Out of scope:** changing anything on a server (brief 2); version and promotion checks (brief 7);
empty folders or placeholder files for later briefs (constitution XI).
**Waiting on:** nothing. The linked terra change (a second pons cloud identity limited to uat and dev,
the existing one narrowed to prod, a second SSH key for uat and dev) is applied and proved, terra spec
011. Its contract is terra's `docs/pons/credentials.md`. The first server listing with each set closes
row 19 of terra's proof 0011; brief 2's first uat run closes row 20.
**Open questions:**
- ~~Whether terra must replace dev to change its SSH key~~ Resolved 2026-12-14: no. terra sets keys at
  first boot only and leaves them to pons afterwards, so pons swaps the key on dev in place. uat gets
  the new key each time it is created.
- ~~How the key swap on dev is run, since this brief otherwise changes nothing on a server~~ Resolved
  2026-12-14: done once by hand, outside this brief; the result is in terra's
  `docs/proofs/0011-split-pons-credentials.md`.
- Accepted risk: uat and dev share a set, so a uat run from a branch could reach dev while it is
  running. So **no git credential that can push may ever be on dev**, the owner's included (terra spec
  011 FR-015): `main` needs a pull request but no second person's approval, and `staging` uses the prod
  set without a reviewer, so one would lead to the prod set. Read-only git
  credentials and agent credentials are allowed. Revisit if anyone else can push.

## Why
Today terra gives pons one cloud identity that reads every prod secret, including the database admin
password, and one SSH key accepted on prod, uat and dev. Used from a branch, that would let
unreviewed code take over prod. Fixing it before the first run costs one terra change; fixing it
later means rotating credentials in use. Everything after this brief depends on CI reaching servers.

## Prompt for /specify
Set up the pons deployment repository so that every change is checked and CI can safely reach our
servers before anything is changed on them. Every commit and pull request is checked for formatting,
lint, valid syntax and encrypted secrets files. The list of servers comes from the tags our
infrastructure repository puts on them, so a new server appears without an edit here. CI reaches each
server only through our access gateway, and a connection test proves it without changing anything.
Credentials come in two separate sets: one for the production servers, usable only from the main
branch, and one for the throwaway test server and the development server. Each deployment environment
holds only what it needs. Secrets files are encrypted with a separate key for staging, prod, shared
and dev, and an offline recovery key held by the owner can open all of them. Runs on the same server
never overlap. Done means: the production servers are listed and reachable from CI; the test-server
credential is refused when it tries to read a production secret or log in to a production server; an
unencrypted secrets file fails the checks; a change cannot merge until the checks pass; no secret
appears in the logs, which are public; and the recovery key alone opens a test file from every
environment. A run also fails when a server it expects is missing from the list. The two credential
sets already exist; the contract is terra's `docs/pons/credentials.md`. The cost is zero.
