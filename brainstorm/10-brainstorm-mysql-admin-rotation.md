# Brief 10: Database admin password rotation

## Goal
Be able to change the most powerful database password safely and quickly, above all on the day it
leaks.

## What
- The owner starts a rotation by hand: terra stores a new password in the vault, and pons makes the
  database accept it.
- pons logs in with the previous password, sets the new one, and confirms that the new one works and
  the old one is refused.
- Running it again after success changes nothing. If it stops halfway, the runbook says how to recover.
- No app is affected: apps never use this password.
- No password appears in a log, a job summary or a command line.

**In scope:** everything above; the runbook entry; telling terra its `mysql-admin-rotate` runbook can be
marked available.
**Out of scope:** rotating the apps' own database passwords; rotating on a schedule.
**Waiting on:** brief 4. Small, and can be done any time after it.
**Open questions:**
- How to rehearse it. uat has no managed MySQL, so the first real run is on prod's.
- Whether rotation should also cover the app users' passwords. That needs restarts, so it would be its
  own brief.

## Why
Our rule is that an exposed credential is rotated first, before anything else. Today there is no
reviewed way to do that for this password: terra's runbook is marked unavailable until pons provides
one. An incident is the wrong time to find out whether it works.

## Prompt for /specify
Let the owner change our managed database's administrator password safely, at any time, without
affecting any app. Once the infrastructure repository has stored a new password in our secret store, the
owner starts a rotation that makes the database accept it, then confirms that the new password works and
the old one is refused. Running it again after success changes nothing, and written steps explain how to
recover if it stops partway. No password ever appears in a log, a summary or a command line. Done means:
a real rotation has been completed and confirmed, every app kept working throughout, the routine
database setup still works with the new password, and the matching instructions in the infrastructure
repository are marked as available. Rotating the apps' own passwords is not part of this. The cost is
zero.
