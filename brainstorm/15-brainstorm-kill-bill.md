# Brief 15: Billing with Kill Bill

**Start this when a product is about to charge money, not before** (decided 2026-12-14).

## Goal
Let products sell subscriptions through one shared billing service, with test payments and real money
kept fully apart.

## What
- One Kill Bill for both environments, with a separate tenant each for prod and staging. A staging
  credential never sees or changes prod billing.
- Only our own APIs can reach it. It has no public address.
- Upgrades are rehearsed the way brief 14 does it: against a scratch copy on the prod side, with a fresh
  backup right before the real one.
- Nightly backups to the prod store.
- Alerts for billing down and for failing payments, each with a runbook entry.
- Revenue, subscription and churn dashboards showing totals only.

**In scope:** everything above. Memory on `app`: 1 GB, reserved in the memory budget until then.
**Out of scope:** prices, plans and checkout screens (fabrica); tax and accounting.
**Waiting on:** briefs 3 to 6, 11 and 14 (customers need accounts), and a product with something to sell.
**Open questions:**
- ~~Is Kill Bill still the right choice?~~ Resolved 2 Jan 2027: yes. The owner wants to self-host, after hearing that a
  payment provider's own subscription billing would need no memory, upgrades or backups. The timing stays the
  same: not before a product is about to charge. Kill Bill still needs a payment provider behind it.
- Which payment provider, and what its notifications need. They may require a public address, which is
  a terra change.
- App Store and Google Play rules on selling digital goods inside mobile apps.
- Whether the admin pages (Kaui) are needed. If so, behind an Access address from terra (terra brief 20). Their
  memory is not in the 1 GB, and `app` is already planned at 85%.
- Whether the 1 GB still fits once real products are running.

## Why
Kill Bill is the largest single service planned for `app`, and no product needs it yet. Running it early
would mean upgrades, backups and alerts for something nobody uses. Once someone pays, billing mistakes
cost real money and trust, so it deserves its own brief, with time in staging well before the first
payment.

## Prompt for /specify
Give our products one shared billing service for subscriptions, with test billing and real billing kept
fully apart. Prod and staging have separate spaces and credentials inside it, and a staging credential
can neither see nor change prod billing. Only our own APIs can reach it. Before any version upgrade, the
new version is tried against a restored scratch copy of the real billing data on the production side,
and a fresh backup is taken right before the real upgrade. Billing data is backed up every night. The
owner is alerted when billing is down or payments start failing, and can see revenue, subscription and
churn totals on dashboards that never show individual customers. Done means: a test subscription runs
through its full life in staging, a staging credential is refused on prod billing, the service cannot be
reached publicly, an upgrade rehearsal and a restore have both worked, and the app server stays within
its memory limit. Prices, checkout screens, tax and accounting are not part of this. The monthly cost,
including payment fees, must be stated.
