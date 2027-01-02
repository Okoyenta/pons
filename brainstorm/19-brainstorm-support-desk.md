# Brief 19: Support desk

**Draft, 2 Jan 2027.** Start it when the support mailbox gets hard to follow. Until then, the mailbox is enough.

## Goal
Make sure no customer's question is lost, and let one person answer them all quickly.

## What
- One self-hosted support desk, FreeScout, on `workers` (the owner's decision to self-host, 2 Jan 2027).
- Mail to the support address becomes a conversation with a status: open, waiting or closed.
- Replies come from the support address. The customer only ever sees ordinary email, and needs no account.
- Saved replies for common questions, and private notes.
- The owner is reminded of conversations nobody has answered for a day.
- Its screens are for the owner only, behind Cloudflare Access, with their own login as well.

**In scope:** the service, its database, attachments, backup of both, metrics, alert and runbook entry.
**Out of scope:** the mailbox itself, which is rented; live chat; phone support; a public help site
(fabrica brief 3); looking up a customer's account (fabrica brief 2).
**Memory on `workers`:** estimated 0.4 GB, to be measured (shared note in brief 17).
**Waiting on:** briefs 3 to 5; the owner renting a real mailbox, because the domain's mail is only forwarded
today; terra brief 20 (its address).
**Open questions:**
- Which mailbox, and whether it lets a program read and send mail. Some providers now refuse a plain password.
- **Who publishes the image.** Find out whether there is an official one that runs on Arm. If not: a community
  image, or one that fabrica rebuilds. Who keeps it patched matters, because it opens mail from strangers.
- Which of the extra modules we would need are paid.
- Where attachments live, so that the nightly backup covers them. Today's backups copy databases only.
- How long conversations are kept, and how a person's data is deleted on request.

## Why
Support is where a one-person company wins or loses early customers. An inbox works for the first few, then
messages get buried. Chatwoot was considered: it adds live chat but needs roughly 2 GB, and live chat promises an
instant answer that one person cannot give.

## Prompt for /specify
Give the owner one place to answer customers. An email to our support address becomes a conversation that stays
open until it is dealt with, and the customer only ever sees ordinary email. The owner can use saved replies and
private notes, and is reminded of anything unanswered for a day. We run the tool ourselves, and only the owner
can open it. Done means: a message from an outside address becomes a conversation, the reply arrives from the
support address and passes the sender checks, and the customer's answer joins the same conversation; an
attachment survives a restore from backup; an unanswered conversation causes a reminder; an outsider cannot open
the tool; if it is down, mail waits in the mailbox and nothing is lost; a person's data can be deleted by
following written steps; and the server stays within its memory limit. The mailbox itself, live chat and a
public help site are not part of this. The monthly cost of the tool is zero; the mailbox's cost must be stated.
