# Brief 11: First real API

## Goal
Put the first product's API live in staging and then prod, with real data, and leave a repeatable recipe
for the next product. Sign-in is not part of it (owner's decision, 24 Dec 2026): brief 14 adds it when a
product needs it.

## What
- The first product is `lumen`, the first in terra's product list. Its API runs in staging and prod at
  `lumen-api-staging.appliedintelligent.com` and `lumen-api.appliedintelligent.com`.
- Its health page, `/health`, is public and says `"status":"ok"` only when the API can serve requests.
- It has what it needs in each environment: its database, its file storage and its own secrets. Sign-in
  through the shared login comes with brief 14; until then the API serves only what needs no sign-in.
- The web app on Cloudflare Pages and the mobile app can call it, and other websites' pages cannot.
- If the product has background work, its worker runs on `workers`.
- Metrics, logs, at least one alert and a runbook entry ship in the same change.
- A short checklist for adding the next product.

**In scope:** everything above, for one product. Memory on `app`: about 250 MB for prod and 150 MB for
staging, from the guide's estimates; the image's README gives the real figure.
**Out of scope:** the app, its web and mobile clients (fabrica); other products; analytics (brief 12);
billing (brief 15); sign-in (brief 14).
**Waiting on:** briefs 4 to 6 (not 11: no sign-in); fabrica's first API image following the runtime contract. The addresses
and Pages projects are live (terra spec 016); the contract is terra's `docs/pons/product-addresses.md`.
Only the prod API has an outside monitor, paused until the health page answers. fabrica needs a
`lumen-api` repository in terra's registry list before its first push.
**Open questions:**
- ~~Which product goes first~~ Resolved 2026-12-16: `lumen`. The guides still list only Peel, Relay,
  Errand and Trim.
- fabrica's guide says `/healthz`; terra's contract with fabrica says `/health`. fabrica's guide needs
  correcting.
- What it needs: database only, AI data, a worker, file storage.
- Whether a mobile app ships with it. If it needs sign-in, brief 14 comes first, with its Apple sign-in
  question.

## Why
This is the first brief a customer could notice, and the first test of terra, pons and fabrica working
together. Taking one product all the way through shows which parts of the plan are wrong while only one
product depends on them.

## Prompt for /specify
Bring our first product's API live, in staging and then in prod, with real data. It runs at its own
address in each environment and uses its own database, file storage and secrets there. Sign-in is not
part of this; it comes later with the shared login service. Our own web and mobile apps
can call it, and other sites' pages cannot. If the product does background work, that runs separately on
the workers server. It arrives with metrics, logs, at least one alert and written instructions for when
it fails. Done means: a person uses the API from the staging web app; the same release is promoted to
prod and works there; staging's data and secrets cannot be reached from prod; a rollback has been performed;
the alert has been seen to fire; and it stays within its planned memory. The work ends with a short
checklist for adding the next product. Other products, sign-in, analytics and billing are not part of this. The
first product is lumen. Its production address shows a public health page that says it is fine only when
it can serve requests. The addresses already exist; the contract is terra's
`docs/pons/product-addresses.md`. It depends on the product's first release. The cost is zero.
