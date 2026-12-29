# Brief 7: Dev server

## Goal
Give the owner a coding environment that works from any browser, with no path to prod or its data.

## What
- VS Code in the browser at `vscode.appliedintelligent.com` and T3 Code at
  `code.appliedintelligent.com`, both behind the Cloudflare login and limited to the owner.
- Both listen only inside the server and come back by themselves every time dev starts.
- The tools the owner codes with: Node.js, git, coding agents, and a listed set of editor extensions.
- Memory limits, so a busy agent cannot freeze the editors.
- A run started by hand while dev is on. It never touches the tunnel software.

**In scope:** everything above; a runbook entry. The contract is terra's `docs/pons/dev-role.md`.
**Out of scope:** starting and stopping dev (terra's workflow; dev runs non-stop since terra #117, 2026-12-28);
monitoring, since dev cannot reach it and is exempt; backups of dev.
**Waiting on:** brief 1 only. Can be done earlier if the owner wants to work from it.
**Open questions:**
- T3 Code's real port. terra assumes 3773 and has not confirmed it.
- How the owner's agent credentials and a read-only git credential get there: placed by the owner, or
  from the encrypted dev file. Either way, use narrow tokens, because a uat run from a branch could
  reach dev while it is running (accepted in brief 1). **No git credential on dev may push**, for the
  same reason (terra `docs/pons/credentials.md`).
- How finished work leaves dev, since it cannot push: for example, the owner fetches the commits from
  dev over SSH and pushes from the laptop.

## Why
The server already exists and its addresses are routed, but pons has installed nothing on it yet.
Keeping dev separate means experiments and coding agents run where a mistake cannot reach customers.
Work not pushed to git is not backed up, so the runbook must say so.

## Prompt for /specify
Set up our development server so the owner can code from any browser. It offers a full code editor and a
coding-agent workspace at their two existing addresses, both behind our access login and open only to
the owner. Neither listens outside the server itself, and both come back on their own each time the
server starts, because it is stopped by default and every night. It has the languages, tools and editor
extensions the owner uses, all listed in the repository, with limits so that a busy agent cannot freeze
the editors. The software that connects the server to us is never touched. Done means: both addresses
ask for the access login and then open the right tool; both return after a stop and start with no
further work; nothing listens publicly; a second run changes nothing; and the server cannot reach prod
or its databases. Starting and stopping the server, monitoring it and backing it up are not part of
this. The cost is zero.
