#!/usr/bin/env bash
# The whole test of a commit on uat (spec 002, contracts/commands.md). Started by the server workflow.
#
#   usage: scripts/uat-test.sh
#   needs: the uat environment's secrets, as scripts/run-playbook.sh; origin/main fetched
#   exit 0: everything passed. GITHUB_OUTPUT gets counts=true only if the pass may open the merge gate
set -euo pipefail
cd "$(dirname "$0")/.."

work="$(mktemp -d "${RUNNER_TEMP:-/tmp}/uat-test.XXXXXX")"
trap 'rm -rf "$work"' EXIT

step() { printf '\n=== %s\n' "$1"; }

step "Is the server new?"
scripts/run-playbook.sh uat playbooks/uat-before.yml --extra-vars "server_state_file=$work/state"

step "Preview"
code=0
scripts/compare.sh uat --skip-tags checks || code=$?
# 3 means differences, which is what a new server shows.
if ((code != 0 && code != 3)); then exit 1; fi

step "Set up"
scripts/run-playbook.sh uat playbooks/server.yml

step "Set up again: nothing may change"
scripts/run-playbook.sh uat playbooks/server.yml | tee "$work/second.log"
if ! python3 scripts/run_report.py "$work/second.log"; then
  echo "::error::The second run changed something. A role is not idempotent."
  exit 1
fi

# Spec 004: the AI database with throwaway logins, twice; the second run may change nothing.
step "The AI database"
scripts/run-playbook.sh uat playbooks/databases.yml
scripts/run-playbook.sh uat playbooks/databases.yml | tee "$work/databases.log"
if ! python3 scripts/run_report.py "$work/databases.log"; then
  echo "::error::The second databases run changed something. The databases role is not idempotent."
  exit 1
fi

# Spec 007: both caches with throwaway logins, twice; the second run may change nothing and restart nothing.
step "The caches"
scripts/run-playbook.sh uat playbooks/cache.yml
scripts/run-playbook.sh uat playbooks/cache.yml | tee "$work/cache.log"
if ! python3 scripts/run_report.py "$work/cache.log"; then
  echo "::error::The second cache run changed something. The cache role is not idempotent."
  exit 1
fi

# Spec 009: two hosted sites from public images, twice; the second run may change nothing and restart nothing.
step "The hosted sites"
sites() { scripts/run-playbook.sh uat playbooks/sites.yml --extra-vars "sites_file=tests/data/$1.yml" "${@:2}"; }
# Its preview first, on a server it has never seen, as the sites workflow runs it.
sites sites-uat --check --diff
sites sites-uat
sites sites-uat | tee "$work/sites.log"
if ! python3 scripts/run_report.py "$work/sites.log"; then
  echo "::error::The second sites run changed something. The sites role is not idempotent."
  exit 1
fi

# Spec 008: the dev setup, rehearsed here because the dev environment takes runs from main only (research.md R8).
step "The dev setup"
# Its preview first, on a server it has never seen, as the dev workflow runs it (run 52188162104 failed there).
scripts/run-playbook.sh uat playbooks/dev.yml --check --diff
scripts/run-playbook.sh uat playbooks/dev.yml
scripts/run-playbook.sh uat playbooks/dev.yml | tee "$work/dev.log"
if ! python3 scripts/run_report.py "$work/dev.log"; then
  echo "::error::The second dev run changed something. The dev role is not idempotent."
  exit 1
fi

step "Reboot, then every check"
scripts/run-playbook.sh uat playbooks/server.yml --extra-vars reboot=true

# After the reboot it must answer within 5 minutes (the run waits for it) and still change nothing.
step "The AI database after the reboot"
scripts/run-playbook.sh uat playbooks/databases.yml | tee "$work/databases-reboot.log"
if ! python3 scripts/run_report.py "$work/databases-reboot.log"; then
  echo "::error::The databases run after the reboot changed something."
  exit 1
fi

# The caches come back by themselves, empty, and the run finds nothing to change.
step "The caches after the reboot"
scripts/run-playbook.sh uat playbooks/cache.yml | tee "$work/cache-reboot.log"
if ! python3 scripts/run_report.py "$work/cache-reboot.log"; then
  echo "::error::The cache run after the reboot changed something."
  exit 1
fi

# Both sites came back by themselves: the first check asks them.
step "What a hosted site may do"
scripts/run-playbook.sh uat playbooks/uat-sites.yml --extra-vars step=checks
step "A good and a bad update of a hosted site, while both are asked all the time"
scripts/run-playbook.sh uat playbooks/uat-sites.yml --extra-vars step=watch
sites sites-uat-update
if sites sites-uat-bad > "$work/sites-bad.log" 2>&1; then
  echo "::error::An update that never answers was reported as a success."
  exit 1
fi
cat "$work/sites-bad.log"
if ! grep -q "uat-web: / answered nothing after 10 seconds" "$work/sites-bad.log"; then
  echo "::error::The bad update failed for another reason than the site not answering."
  exit 1
fi
# Only the health page changes: no new container, and still it is asked first.
if sites sites-uat-health > "$work/sites-health.log" 2>&1; then
  echo "::error::A health page that always answers 500 was reported as a success."
  exit 1
fi
cat "$work/sites-health.log"
if ! grep -q "uat-bin: /status/500 answered 500 after 10 seconds" "$work/sites-health.log"; then
  echo "::error::The bad health page failed for another reason than its answer."
  exit 1
fi
scripts/run-playbook.sh uat playbooks/uat-sites.yml --extra-vars step=watched
step "A hosted site removed"
sites sites-uat-removed
scripts/run-playbook.sh uat playbooks/uat-sites.yml --extra-vars step=removed

# Both dev tools came back by themselves, and the memory limits hold.
step "The dev setup after the reboot"
scripts/run-playbook.sh uat playbooks/uat-dev.yml

# Spec 005 (research.md R14): the AI database's jobs into a folder on uat, twice; the second run may change nothing.
step "The backups"
scripts/run-playbook.sh uat playbooks/backups.yml
scripts/run-playbook.sh uat playbooks/backups.yml | tee "$work/backups.log"
if ! python3 scripts/run_report.py "$work/backups.log"; then
  echo "::error::The second backups run changed something. The backups role is not idempotent."
  exit 1
fi

# Copies, a job with a database missing (SC-006), the drill, then runbook backup-restore-lost on ai_staging: lost,
# made again empty by databases, filled by a restore.
step "Copies, a failure and the drill"
scripts/run-playbook.sh uat playbooks/uat-backups.yml --extra-vars step=copies
step "One lost database, made again and restored"
scripts/run-playbook.sh uat playbooks/databases.yml
scripts/run-playbook.sh uat playbooks/uat-backups.yml --extra-vars step=restore

step "Containers and the firewall"
scripts/run-playbook.sh uat playbooks/uat-after.yml

# A pass counts only on a new server, and only if it was tested together with everything on main.
reason=""
if [[ "$(cat "$work/state")" != new ]]; then
  reason="the server was set up before. Destroy uat, create a new one and run this again"
fi
missing="$(git diff --name-only HEAD...origin/main | python3 scripts/server_level.py)"
if [[ -n "$missing" ]]; then
  reason="main has server-level changes this branch does not: ${missing//$'\n'/, }. Merge main into it"
fi
if [[ -n "$reason" ]]; then
  echo "::warning::Everything passed, but it does not count for the merge: $reason."
else
  echo "counts=true" >> "${GITHUB_OUTPUT:-/dev/null}"
  echo "Everything passed, and it counts for the merge."
fi
