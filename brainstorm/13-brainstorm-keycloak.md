# Brief 13: Shared login with Google

## Goal
Give every product one login service where people sign in with Google, with prod and staging kept fully
apart even though they share it.

## What
- One Keycloak for both environments at `auth.appliedintelligent.com`, with a separate realm each for
  prod and staging. A staging login or credential never works in prod.
- **Google is the only way users sign in for now** (decided 2026-12-14), with a separate Google client
  for prod and for staging. No user passwords, resets or verification emails.
- The administrator keeps a local login with a second factor, so a Google problem cannot lock us out.
- Admin pages are refused on the public login address. The owner reaches them at
  `auth-admin.appliedintelligent.com`, behind Cloudflare Access.
- The public address shows one health page, `/health/ready`, which says `"UP"` only when people can
  really sign in. No other management page is public.
- Realm settings live in the repository; changes made by hand are not kept.
- **Upgrades are rehearsed on the prod side:** last night's copy is restored into a scratch database,
  the new version starts against it privately on `app`, is checked, and both are removed. A fresh copy
  is taken right before the real upgrade.
- Alerts for login down and for failing Google sign-ins, each with a runbook entry.

**In scope:** everything above; nightly backup of its database and a weekly export of realm settings.
Memory on `app`: 0.75 GB, and about the same again during a rehearsal.
**Out of scope:** Kill Bill (brief 14); a branded login page (fabrica); Apple and Facebook sign-in.
**When:** once a product needs sign-in (owner's decision, 24 Dec 2026); it then adds sign-in to every API
already live (brief 10 ships without it).
**Waiting on:** briefs 3 to 5; the owner creating the two Google clients. Both addresses are live and the
outside monitor is paused (terra spec 014); the contract is terra's `docs/pons/auth-addresses.md`. Once
the health page shows `"UP"`, terra switches the monitor on.
**Before planning:** a constitution amendment. Principle III requires this rehearsal on uat and
Principle IV allows prod data there. A login copy holds the keys that sign prod logins, uat can be
controlled by any branch, and uat has no managed MySQL to test against.
**Open questions:**
- What Google needs before anyone outside a test list can sign in (published consent screen, privacy
  policy).
- **Later: Apple and Facebook.** An iPhone app offering only Google will probably need Sign in with
  Apple to pass review; check Apple's current rule before the first App Store release. Apple needs a
  paid developer account (about 99 USD a year) and a sign-in secret renewed at least every six months.
  Facebook needs Meta's approval and may share no email address.
- **Later: account linking.** Once there is a second provider, link accounts only after the person
  signs in with the original one, never just because the emails match.

## Why
fabrica's first product cannot sign anyone in without this. Google alone removes the riskiest part of
running logins, which is storing passwords. The cost is that a Google client problem stops all user
logins, hence the alert and the separate administrator login. Sharing one service saves memory on
`app`, but makes the wall between realms, and the upgrade rehearsal, essential.

**Note for fabrica:** Google blocks sign-in inside an app's embedded web view, so mobile apps must open
login in the system browser.

## Prompt for /specify
Run one shared login service for all our products at our login address, where users sign in with Google
only. Prod and staging are kept apart inside it: separate user spaces, separate Google clients, and no
staging login or credential that works in prod. We store no user passwords. Administrators have their
own login with a second factor that does not depend on Google, and the administration pages cannot be
reached from the public login address. All settings live in the repository. Before any version upgrade,
the new version is tried against a restored scratch copy of the real login data on the production side,
out of public reach, and the copy is removed afterwards; prod login data never goes to the throwaway
test server. A fresh backup is taken right before the real upgrade, and login data is backed up every
night. The owner is alerted when login is down or Google sign-ins start failing. Done means: a user can
sign in with Google in each environment, a staging token is refused by prod, the administration pages
are unreachable publicly, an upgrade rehearsal completes and leaves nothing behind, and the service
stays within its planned memory. Signing in with Apple or Facebook, linking accounts across providers,
billing and a branded login page are not part of this. The public address shows one health page, which
says the service is up only when people can sign in. Both addresses already exist; the contract is
terra's `docs/pons/auth-addresses.md`. This depends on an amendment to our rules on where upgrades are
rehearsed. The cost is zero.
