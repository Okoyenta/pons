#!/usr/bin/env bash
# Run one playbook on one target's servers, through the gateway. Every workflow that reaches a server
# uses this, so credentials are handled in one place: written to a private folder, removed on exit,
# never on a command line and never printed. It also holds the servers' run lock while the playbook runs.
#
#   usage: scripts/run-playbook.sh <staging|prod|shared|uat|dev> <playbook> [ansible options]
#   needs: the target's GitHub environment secrets, as variables of the same names
#   exit 0: it succeeded on every expected server. 1: it failed, or the run lock was not taken. 2: wrong usage or
#         a missing input.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ $# -lt 2 || ! -f "$2" ]]; then
  echo "usage: $0 <target> <playbook> [ansible options]" >&2
  exit 2
fi
target="$1"
playbook="$2"
shift 2
servers="$(python3 scripts/targets.py "$target")" || exit 2
for name in OCI_USER_OCID OCI_FINGERPRINT OCI_TENANCY_OCID OCI_REGION OCI_PRIVATE_KEY SSH_PRIVATE_KEY; do
  if [[ -z "${!name:-}" ]]; then
    echo "$name is missing" >&2
    exit 2
  fi
done

umask 077
work="$(mktemp -d "${RUNNER_TEMP:-/tmp}/pons.XXXXXX")"
trap 'rm -rf "$work"' EXIT

# printf is part of the shell, so the keys never show in the process list.
printf '%s\n' "$OCI_PRIVATE_KEY" | tr -d '\r' > "$work/oci.pem"
printf '%s\n' "$SSH_PRIVATE_KEY" | tr -d '\r' > "$work/ssh"
cat > "$work/oci.config" <<CONFIG
[DEFAULT]
user=$OCI_USER_OCID
fingerprint=$OCI_FINGERPRINT
tenancy=$OCI_TENANCY_OCID
region=$OCI_REGION
key_file=$work/oci.pem
CONFIG
unset OCI_PRIVATE_KEY SSH_PRIVATE_KEY
export OCI_CONFIG_FILE="$work/oci.config"
export PONS_SSH_KEY_FILE="$work/ssh"

python3 scripts/read_access_token.py "$target" "$work/token"
{ read -r TUNNEL_SERVICE_TOKEN_ID && read -r TUNNEL_SERVICE_TOKEN_SECRET; } < "$work/token"
export TUNNEL_SERVICE_TOKEN_ID TUNNEL_SERVICE_TOKEN_SECRET

# The run lock (spec 006, research.md R1): no two runs on the same servers at once, also when one was approved
# outside GitHub's queue. Released on every exit, before the credentials it needs are removed.
PONS_RUN_LOCK_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
export PONS_RUN_LOCK_TOKEN
python3 scripts/run_lock.py take "$target" "inventory/$servers.oci.yml" || exit 1
trap 'python3 scripts/run_lock.py release "$target" "inventory/$servers.oci.yml" || true; rm -rf "$work"' EXIT

ansible-playbook --inventory "inventory/$servers.oci.yml" --extra-vars "target=$target" "$@" "$playbook" || exit 1
