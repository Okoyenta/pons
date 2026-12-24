#!/usr/bin/env bash
# Every check a change must pass, the same in CI and on a laptop. Needs no credential.
# Runs them all, then fails if any failed. Tools: scripts/install-tools.sh checks
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2

failed=()
check() { # name, command...
  local name="$1"
  shift
  echo "=== $name"
  "$@" || failed+=("$name")
}

syntax() {
  local playbook bad=0
  shopt -s nullglob
  for playbook in playbooks/*.yml; do
    ansible-playbook --inventory localhost, --syntax-check "$playbook" || bad=1
  done
  return "$bad"
}

# Spec 003: the rules parse, and each alert fires and stays silent as its tests say.
rules() {
  promtool check rules roles/monitoring/files/rules/*.yml &&
    (cd roles/monitoring/files && promtool test rules rule-tests/*.test.yml)
}

check "files and formatting" pre-commit run --all-files --show-diff-on-failure
check "ansible-lint" ansible-lint
check "playbook syntax" syntax
check "alert rules" rules
check "Python lint" ruff check .
check "Python format" ruff format --check --diff .
check "secrets are encrypted" python3 scripts/check_secrets.py
check "script tests" python3 -m unittest discover --start-directory tests

# Spec 004, SC-008: on a pull request, say which databases and logins it adds. Information, never a failure.
# Spec 005, data-model.md "Replacement number.Checks": a replacement number may only grow, and a line never goes.
if [[ -n "${GITHUB_BASE_REF:-}" ]] && git fetch --quiet --depth=1 origin "$GITHUB_BASE_REF"; then
  python3 scripts/databases_diff.py FETCH_HEAD >> "${GITHUB_STEP_SUMMARY:-/dev/null}" || true
  replaced_before="$(mktemp)"
  git show FETCH_HEAD:environments/replaced.yml > "$replaced_before" 2>/dev/null || : > "$replaced_before"
  check "replacement numbers only grow" python3 scripts/databases_model.py --replaced-since "$replaced_before"
  rm -f "$replaced_before"
fi

if ((${#failed[@]})); then
  printf '\nFAILED:'
  printf ' [%s]' "${failed[@]}"
  echo
  exit 1
fi
printf '\nAll checks passed\n'
