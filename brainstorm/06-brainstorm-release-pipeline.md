# Brief 6: Release pipeline

## Goal
Prove the whole release path (deploy, promote, roll back) with a small test image, so the first real
product meets a pipeline that already works.

## What
- A version file per environment says exactly which image runs. The exact image decides, never a tag.
- Staging: a version bump from fabrica's release bot merges by itself once checks pass, then deploys.
  GitHub's own auto-merge does this now that the repository is public, only for pull requests that
  change nothing but the staging version file.
- Prod: the owner merges a promotion and starts the deploy by hand. A prod image that never ran in
  staging is refused.
- Every deploy shows what will change, runs database changes first, waits until the new version is
  healthy, then checks it through the local proxy.
- If a database change fails, the deploy stops and the old version keeps running.
- Rollback is reverting the version change and deploying again.
- Staging and prod run as separate projects with their own networks, settings and secrets.
- Adding a product later is configuration, not new deployment code.

**In scope:** everything above; drills for rollback, a failed database change, and a version that never
becomes healthy; removing the test app afterwards.
**Out of scope:** a real product (brief 11); building images (fabrica); releases without a few seconds
of restart, which the guide accepts for now.
**Waiting on:** briefs 2 to 4. The registry is live (terra spec 015); the contract is terra's
`docs/pons/image-registry.md`. Before planning, terra's registry proofs need running: none of the 16 in
proof 0015 is recorded yet, including a fetch from a prod server. uat has no registry login, so this
path is proven in staging, not on uat.
**Open questions** (settled by spec 006, `specs/006-release-pipeline/`):
- ~~Who moves the deploy labels?~~ Settled 2026-12-26: nobody needs to. terra's clean-up keeps every digest pons's
  version files name, now and before their last change, read from pons's `main` (terra #108,
  `contracts/registry-cleanup.md`); labels stay fabrica's, for people. pons's daily `drift` checks each protected image
  can still be fetched.
- ~~Who supplies the test image?~~ fabrica, into `fabrica/pons-test`, releases 1 to 5 of `contracts/runtime.md`, each
  with a `probe` command for the isolation proof. Still to build (task T002).
- ~~fabrica's guide adds a product to both version files in one pull request.~~ Settled: one environment per pull
  request, enforced by `checks` (`versions.py`, FR-004); the correction is in `contracts/runtime.md` for fabrica.
- ~~Whether the release bot's access can be limited to the staging version file.~~ Settled: `release-merge` merges the
  bot's pull request only when it changes `environments/staging/versions.yml` and nothing else, and `checks` refuses
  anything else from the bot (`environments/release.yml`).
- ~~A prod run waiting for approval blocks staging.~~ Solved (#52): jobs that wait for approval stay out of the
  servers' queue, and a run lock on the servers keeps two runs apart.

## Why
The guide proved the pipeline and the first product together, which would have left this work waiting
until fabrica ships. It would also have made every failure ambiguous: pipeline or product? A test image
separates the two, and lets us break things on purpose before anyone depends on them.

## Prompt for /specify
Build the path that takes an app release to staging and then to prod, and prove it with a small test
app before any real product uses it. A version file for each environment names the exact image that
runs. A staging version bump from our release bot merges by itself once checks pass, and deploys.
A prod deploy that
waits for the owner's approval never holds up a staging deploy, and two deploys never overlap. Production changes only when the owner merges a promotion of the same image and starts the deploy by
hand; an image that never ran in staging is refused. Each deploy shows what will change, applies
database changes first, waits for the new version to be healthy, and checks that it answers. If a
database change fails, or the new version never becomes healthy, the deploy is reported as failed; a
failed database change leaves the old version running. Rolling back means reverting the version change
and deploying again. Staging and prod share no network, settings or secrets. Adding a product later
needs configuration only. Done means the test app has been deployed to staging, promoted, and rolled
back; a failed database change, an unhealthy version and an untested prod image have each been shown to
be handled correctly; a second deploy changes nothing; and the test app has been removed. An image
that is running, or that we would roll back to, is never removed by the registry's clean-up. The
registry already exists; the contract is terra's `docs/pons/image-registry.md`. The cost is zero within
the free allowance.
