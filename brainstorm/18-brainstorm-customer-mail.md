# Brief 18: Newsletters and customer mailing lists

**Draft, 2 Jan 2027.** Start it when there is a list of people who asked to hear from us, not before.

## Goal
Let the owner write to customers who agreed to it, and never to anyone who did not.

## What
- One self-hosted mailing tool, Listmonk, on `workers` (the owner's decision to self-host, 2 Jan 2027).
- People join a list only by confirming an email. Every message has a working one-click unsubscribe.
- Mail goes out through the customer mail sender from terra brief 19, never through the alert sender.
- Bounces and complaints stop further mail to that address automatically.
- Sending is paced to stay under the provider's limit.
- The writing screens are for the owner only, behind Cloudflare Access. Only the confirm, preferences and
  unsubscribe pages are public.

**In scope:** the service, its database, backup, metrics, alert, runbook entry and sending limits.
**Out of scope:** mail a product must send, such as receipts and account notices: the product sends those itself
(fabrica brief 1); alert mail (brief 3); automated marketing sequences.
**Memory on `workers`:** estimated 0.1 to 0.15 GB, to be measured (shared note in brief 17).
**Waiting on:** briefs 3 to 5; terra briefs 19 (sender) and 20 (address).
**Open questions:**
- Should receipts and notices also go through this tool, for its templates? Simplest is no: then a problem here
  cannot stop a receipt.
- How bounces come back from the mail provider.
- What the law requires where our customers live: consent records, a postal address in each message, and how a
  person's data is deleted on request, backups included.
- Staging: a real list must never receive a test message. Likely no staging copy, and a test list instead.

## Why
Renting a newsletter service gets expensive as a list grows, and this tool is small. But a wrong send cannot be
taken back, and mail people did not ask for harms delivery of our receipts too. Consent and the separate sender
matter more than the tool.

## Prompt for /specify
Let the owner send newsletters and product news to people who asked for them, from a tool we run ourselves.
People join by confirming their email, and every message lets them leave with one click. An address that bounces
or complains gets no more mail. Sending never passes the provider's limit and never uses the sender our alerts
use. Only the owner can open the writing screens; the confirm, preferences and unsubscribe pages are public.
Done means: a person joins, confirms, receives a message that passes the sender checks, unsubscribes, and gets
nothing afterwards; an unconfirmed person receives nothing but the confirmation; a bounced address is stopped; an
outsider cannot open the writing screens; lists are backed up nightly; a person's data can be deleted by
following written steps; and the server stays within its memory limit. Receipts, account notices, alerts and
automated marketing are not part of this. The monthly cost must be stated and should be zero at our volume.
