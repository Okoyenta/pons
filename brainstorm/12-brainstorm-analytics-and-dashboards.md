# Brief 12: Product analytics and business dashboards

## Goal
Let the owner see whether people use the products, from numbers that test traffic cannot distort.

## What
- Each API can send the events that must be exact, such as a sign-up, to product analytics. Staging
  always reports to the staging project, never to prod's.
- Business dashboards in Grafana show totals and trends from the prod app databases: sign-ups, active
  accounts, and each product's key activity.
- Dashboards read through a read-only login and never list individual people.
- Dashboards are files in the repository.

**In scope:** everything above, for the products that are live.
**Out of scope:** events in web and mobile apps, and Google Analytics on the sites (fabrica and the
owner); revenue and subscription figures (brief 15); hosting analytics ourselves, which the guide
rejected for memory.
**Waiting on:** briefs 3, 4 and 11; the owner creating the two PostHog projects.
**Open questions:**
- The three to five questions the dashboards must answer. Without them this becomes charts nobody
  opens.
- Whether dashboard queries could slow the shared database, and how to limit them.

## Why
Monitoring says whether a product is up, not whether anyone uses it. With several products and one
person, that decides where the time goes. Waiting until a product is live means building charts on real
figures instead of guesses.

## Prompt for /specify
Show the owner whether people use our products. Each product's API can report the events that must be
counted exactly to our product-analytics service, with staging always reporting to a separate staging
project so that test traffic never reaches the real numbers. Business dashboards show totals and trends
from the prod app databases, such as sign-ups and active accounts, through a login that can only read.
They never show individual people, only our team can open them, and they are kept in the repository.
Dashboard use must not slow the products down. Done means: a staging event appears only in the staging
project, a prod event only in prod's, the dashboard totals match a direct count, the read-only login is
refused when it tries to write, and no chart shows personal data. Revenue and subscription figures,
website analytics and events sent by the web and mobile apps are not part of this. The cost is zero
within the free allowance.
