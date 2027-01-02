# Brief 17: Error tracking for our products

**Draft, 2 Jan 2027.** Start it when the first API is live (brief 11).

## Goal
Tell the owner when a product breaks for a real person, with enough detail to fix it, before that person
has to write in.

## What
- One self-hosted error tracker, GlitchTip, on `workers` (the owner's decision to self-host, 2 Jan 2027).
- APIs, workers and web apps report their errors to it. Repeats of one error are grouped.
- Staging and prod errors stay in separate projects with separate keys, so test errors never look real.
- A new error, or a sudden rise, emails the owner through the alert mail that already exists.
- **No personal data**: sign-in tokens, request bodies, emails and names are removed before an error is stored.
- Old errors are deleted after a fixed time, so the disk cannot fill.
- Its screens are for the owner only, behind Cloudflare Access.

**In scope:** the service, its database, backup, metrics, alert, runbook entry, and the contract for fabrica.
**Out of scope:** the reporting code inside the products (fabrica); server and container alerts (brief 3);
performance tracing; session replay.
**Memory on `workers`:** estimated 0.5 to 0.75 GB, to be measured. See the shared note below.
**Waiting on:** briefs 3 to 5 and 11; terra brief 20 (its address).
**Open questions:**
- **How errors from browsers and phones arrive.** They come from anyone, but the screens must stay closed.
  Either one public path that only accepts errors, or each product's API passes them on. The second needs no
  public address.
- Does it need its own cache, or can it run on PostgreSQL alone?
- Does the publisher's image run on Arm, and can it be pinned by digest?
- One instance for both environments needs a line in Principle IV, which names only Keycloak and Kill Bill as
  shared.
- Principle VIII prefers a free managed service when it saves memory, and Sentry has a free plan. The spec
  records why we self-host anyway.

## Shared note: memory on `workers` (briefs 17, 18 and 19)
The guide's fixed items on `workers` add up to about 3.4 GB. At 85% of 6 GB, about 1.7 GB is left, and it was
meant for the products' own workers. These three briefs together need an estimated 1.0 to 1.3 GB. So:
- measure each one before starting the next;
- the brief that would pass 85% stops and records a decision: shrink something, drop a tool, or ask terra for a
  server. The free allowance is used up, so another server costs money; terra states how much.

## Why
Monitoring says a container is down. It does not say that one button fails for one in ten people. A
one-person company has no tester and no support team to notice, so the product has to report it.

## Prompt for /specify
Tell the owner when one of our products fails for a real person. Errors from each product's API, background
workers and web app are collected in one place that we run ourselves, with repeats grouped and staging kept
apart from production. The owner gets an email for a new error or a sudden rise, not for every repeat. Nothing
stored identifies a person: names, emails, sign-in tokens and request contents are removed first. Old errors are
deleted automatically. Only the owner can open the screens, although errors can arrive from anyone's browser.
Done means: a deliberate error in staging and one in production each appear only in their own project, with the
line of code that failed; one email arrives for a hundred repeats; a test error carrying a made-up email address
is stored without it; an outsider cannot open the screens; the service is backed up, watched and has a runbook
entry; and the server stays within its memory limit. The reporting code in the products, performance tracing and
session recording are not part of this. The monthly cost is zero.
