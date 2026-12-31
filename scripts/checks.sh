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

images() { # base commit
  local names
  names="$(python3 scripts/sites.py --changed "$1")" || return 1
  if [[ -z "$names" ]]; then return 0; fi
  local entries
  mapfile -t entries <<< "$names"
  python3 scripts/site_image.py "${entries[@]}"
}

# Every file of tests/, in two groups at once: test_sites_role.py plays a whole role many times and takes as long as all
# the others together. Only it opens fixed ports.
script_tests() {
  local slow=test_sites_role file others=() output code=0
  for file in tests/test_*.py; do
    file="$(basename "$file" .py)"
    [[ "$file" == "$slow" ]] || others+=("$file")
  done
  output="$(mktemp)"
  PYTHONPATH=tests python3 -m unittest "$slow" > "$output" 2>&1 &
  PYTHONPATH=tests python3 -m unittest "${others[@]}" || code=1
  wait $! || code=1
  cat "$output"
  rm -f "$output"
  return "$code"
}

check "files and formatting" pre-commit run --all-files --show-diff-on-failure
check "ansible-lint" ansible-lint
check "playbook syntax" syntax
check "alert rules" rules
check "Python lint" ruff check .
check "Python format" ruff format --check --diff .
check "secrets are encrypted" python3 scripts/check_secrets.py
# Spec 006 (contracts/versions.md): the version files and app configuration, and prod runs only what staging has run.
check "version files" python3 scripts/versions.py
check "promotion" python3 scripts/versions.py --promotion
# Spec 009: the hosted sites file.
check "hosted sites file" python3 scripts/sites.py
check "script tests" script_tests

# Spec 004, SC-008: on a pull request, say which databases and logins it adds. Information, never a failure.
# Spec 005, data-model.md "Replacement number.Checks": a replacement number may only grow, and a line never goes.
if [[ -n "${GITHUB_BASE_REF:-}" ]] && git fetch --quiet origin "$GITHUB_BASE_REF"; then
  # Spec 006: one environment per pull request; the release bot changes the entries of its file and nothing else.
  # Its author comes from the event (GITHUB_EVENT_PATH).
  check "pull request rules" python3 scripts/versions.py --pull-request FETCH_HEAD
  # Spec 009: the image of each hosted site this pull request adds or changes. Asks its registry, without a login.
  check "hosted sites images" images FETCH_HEAD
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
