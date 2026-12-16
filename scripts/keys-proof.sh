#!/usr/bin/env bash
# Prove which secrets one key opens: an environment's key only its own, the recovery key all four.
# Uses harmless values in a temporary folder and the rules in .sops.yaml. Never prints a key.
#
#   usage: scripts/keys-proof.sh <staging|prod|shared|dev|recovery>
#   needs: sops, and the private key in SOPS_AGE_KEY, or its file's path in SOPS_AGE_KEY_FILE
#   exit 0: exactly the right values opened. 1: not. 2: a missing input.
set -euo pipefail
cd "$(dirname "$0")/.."

environments=(staging prod shared dev)
owner="${1:-}"
case "$owner" in
  staging | prod | shared | dev | recovery) ;;
  *) echo "usage: $0 <staging|prod|shared|dev|recovery>" >&2; exit 2 ;;
esac
if [[ -n "${SOPS_AGE_KEY:-}" && -n "${SOPS_AGE_KEY_FILE:-}" ]] ||
  [[ -z "${SOPS_AGE_KEY:-}" && -z "${SOPS_AGE_KEY_FILE:-}" ]]; then
  echo "set either SOPS_AGE_KEY or SOPS_AGE_KEY_FILE" >&2
  exit 2
fi
if [[ -n "${SOPS_AGE_KEY_FILE:-}" && ! -r "$SOPS_AGE_KEY_FILE" ]]; then
  echo "SOPS_AGE_KEY_FILE cannot be read" >&2
  exit 2
fi
command -v sops > /dev/null || { echo "sops is not installed" >&2; exit 2; }

umask 077
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# sops also tries keys it finds on the machine. Point it at an empty home, so only the given key counts.
alone() {
  env -u SOPS_AGE_KEY_CMD -u SOPS_AGE_SSH_PRIVATE_KEY_FILE -u SOPS_AGE_SSH_PRIVATE_KEY_CMD \
    HOME="$work" USERPROFILE="$work" APPDATA="$work" XDG_CONFIG_HOME="$work" sops "$@"
}

echo "proof: harmless" > "$work/plain.yaml"
fault=0
for e in "${environments[@]}"; do
  if ! alone --config .sops.yaml encrypt --filename-override "secrets/$e.sops.yaml" \
    "$work/plain.yaml" > "$work/$e.yaml" 2> "$work/error"; then
    echo "$e: could not be encrypted with the rules in .sops.yaml" >&2
    exit 2
  fi
  expected=refused
  if [[ "$owner" == recovery || "$owner" == "$e" ]]; then expected=opened; fi

  # SOPS words a refusal one way when it tried one key, and another way when it tried several.
  if opened="$(alone decrypt "$work/$e.yaml" 2> "$work/error")"; then
    answer=opened
    [[ "$opened" == "proof: harmless" ]] || answer="error: opened, but the value differs"
  elif grep -qE "(identity did not match|no identity matched) any of the recipients" <<< "$(tr -s '[:space:]|' ' ' < "$work/error")"; then
    answer=refused
  else
    answer="error: sops failed for another reason"
  fi
  echo "$owner key, $e value: expected $expected, $answer"
  [[ "$answer" == "$expected" ]] || fault=1
done
exit "$fault"
