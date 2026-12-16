#!/usr/bin/env bash
# Compare a target's servers with the repository. Changes nothing. Writes the result to the run's summary.
#
#   usage: scripts/compare.sh <target> [ansible options]
#   exit:  as scripts/run_report.py: 0 no difference, 1 could not compare, 2 wrong usage, 3 differences
set -euo pipefail
cd "$(dirname "$0")/.."

target="${1:?usage: $0 <target> [ansible options]}"
shift
log="$(mktemp "${RUNNER_TEMP:-/tmp}/compare.XXXXXX")"
trap 'rm -f "$log"' EXIT

ran=0
scripts/run-playbook.sh "$target" playbooks/server.yml --check --diff "$@" 2>&1 | tee "$log" || ran=$?

code=0
report="$(python3 scripts/run_report.py "$log")" || code=$?
# A run that failed is never "no difference", whatever its log says.
if ((ran != 0)); then code=1; fi

printf '\n%s\n' "$report"
if [[ -n "${REPORT_FILE:-}" ]]; then printf '%s\n' "$report" > "$REPORT_FILE"; fi
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  {
    printf '### %s compared with the repository\n\n%s\n\n' "$target" "$report"
    # GitHub drops a summary above 1 MB.
    printf '<details><summary>Full output</summary>\n\n~~~~text\n%s\n~~~~\n\n</details>\n' "$(tail -c 500000 "$log")"
  } >> "$GITHUB_STEP_SUMMARY"
fi
exit "$code"
