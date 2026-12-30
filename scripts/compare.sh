#!/usr/bin/env bash
# Compare a target's servers with the repository: the server base, then on production's servers monitoring (spec 003,
# research.md R15), every target's databases and logins (spec 004, playbooks/databases.yml with scope=all) and the
# backup jobs, their keys' files and the drill (spec 005 FR-029, playbooks/backups.yml with scope=all), both caches
# (spec 007, playbooks/cache.yml with scope=all), each
# environment's apps (spec 006, playbooks/deploy.yml for staging and for prod) and the images the registry's clean-up
# must keep (playbooks/protected-images.yml), and the hosted sites: what runs, and that each public address still leads
# to us (spec 009 FR-029, playbooks/sites.yml and scripts/site_answers.py). Needs main's history: the promotion check and the protected images read it.
# Changes nothing. Writes the result to the run's summary.
#
#   usage: scripts/compare.sh <target> [ansible options]
#   exit:  as scripts/run_report.py: 0 no difference, 1 could not compare, 2 wrong usage, 3 differences.
#          A playbook that could not be compared makes the whole result 1, whatever the other found.
set -euo pipefail
cd "$(dirname "$0")/.."

target="${1:?usage: $0 <target> [ansible options]}"
shift
work="$(mktemp -d "${RUNNER_TEMP:-/tmp}/compare.XXXXXX")"
trap 'rm -rf "$work"' EXIT

# Monitoring runs on production's servers only: uat and dev have none to compare.
playbooks=(playbooks/server.yml)
if [[ "$(python3 scripts/targets.py "$target")" == prod ]]; then
  playbooks+=(playbooks/monitoring.yml playbooks/databases.yml playbooks/backups.yml playbooks/cache.yml)
  playbooks+=(playbooks/deploy.yml:staging playbooks/deploy.yml:prod playbooks/sites.yml playbooks/protected-images.yml)
fi

code=0
full=""
for entry in "${playbooks[@]}"; do
  # playbook[:environment]: the deploy's preview, once per environment.
  playbook="${entry%%:*}"
  environment=""
  if [[ "$entry" == *:* ]]; then environment="${entry#*:}"; fi
  name="$(basename "$playbook" .yml)${environment:+-$environment}"
  log="$work/$name.log"
  ran=0
  extra=()
  # One preview covers prod's, staging's and shared's databases; it reads no password (playbooks/databases.yml).
  if [[ "$name" == databases ]]; then extra=(--extra-vars "scope=all drill=none"); fi
  # One preview covers prod's and staging's jobs and the drill; it reads no secret (playbooks/backups.yml).
  if [[ "$name" == backups ]]; then extra=(--extra-vars "scope=all drill=none"); fi
  # One preview covers prod's and staging's caches; it reads no password (playbooks/cache.yml).
  if [[ "$name" == cache ]]; then extra=(--extra-vars "scope=all"); fi
  # One preview per environment's apps; it reads no secret (playbooks/deploy.yml).
  if [[ -n "$environment" ]]; then extra=(--extra-vars "target=$environment"); fi
  scripts/run-playbook.sh "$target" "$playbook" --check --diff "${extra[@]}" "$@" 2>&1 | tee "$log" || ran=$?

  found=0
  part="$(python3 scripts/run_report.py "$log")" || found=$?
  # A run that failed is never "no difference", whatever its log says.
  if ((ran != 0)); then found=1; fi
  # Could not compare (1) wins over differences (3), which win over none (0).
  if ((found == 1 || code == 1)); then code=1; elif ((found == 3)); then code=3; fi

  full+="$(printf '#### %s\n\n%s' "$name" "$part")"$'\n\n'
done

# A name terra has since given to something else answers without our mark: 3, a difference.
if [[ " ${playbooks[*]} " == *" playbooks/sites.yml "* ]]; then
  found=0
  part="$(python3 scripts/site_answers.py)" || found=$?
  if ((found != 0 && found != 3)); then found=1; fi
  if ((found == 1 || code == 1)); then code=1; elif ((found == 3)); then code=3; fi
  full+="$(printf '#### site addresses\n\n%s' "$part")"$'\n\n'
fi

printf '\n%s\n' "$full"
if [[ -n "${REPORT_FILE:-}" ]]; then printf '%s\n' "$full" > "$REPORT_FILE"; fi
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  {
    printf '### %s compared with the repository\n\n%s\n\n' "$target" "$full"
    # GitHub drops a summary above 1 MB.
    for log in "$work"/*.log; do
      printf '<details><summary>Full output: %s</summary>\n\n~~~~text\n%s\n~~~~\n\n</details>\n' \
        "$(basename "$log" .log)" "$(tail -c 240000 "$log")"
    done
  } >> "$GITHUB_STEP_SUMMARY"
fi
exit "$code"
