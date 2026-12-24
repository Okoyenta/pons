#!/bin/sh
# The run lock, on the server that holds it (spec 006, research.md R1). Sent by scripts/run_lock.py through Ansible,
# as root. One call takes or releases once and never waits: run_lock.py waits between calls.
#
#   usage: run-lock.sh take <token> <holder> <hold seconds>
#          run-lock.sh release <token>
#   prints one line starting with "pons-lock:": taken, taken-over <age> <holder>, held <age> <holder>, released,
#   not-held. exit 0 for all of these; anything else is a fault.
#
# The lock is a folder, so it survives a reboot in the middle of a run (uat's test reboots). A short flock makes each
# check-and-take atomic. Each holder says how long it may hold the lock (<hold seconds>: its job's timeout and a
# margin); a lock held longer than its holder said belongs to a run that is surely dead, and is taken over.
set -eu

root="${PONS_LOCK_ROOT:-/var/lib/pons}"
lock="$root/run-lock"
mkdir -p "$root"
exec 9>"$root/run-lock.flock"
flock 9
now="$(date +%s)"

holder_line() { # line number
  sed -n "${1}p" "$lock/holder" 2>/dev/null || true
}

case "${1:-}" in
  take)
    [ $# -eq 4 ] || { echo "usage: $0 take <token> <holder> <hold seconds>" >&2; exit 2; }
    over=""
    if [ -d "$lock" ]; then
      if [ "$(holder_line 1)" = "$2" ]; then
        echo "pons-lock: taken"
        exit 0
      fi
      start="$(holder_line 3)"
      hold="$(holder_line 4)"
      case "$start" in '' | *[!0-9]*) start=0 ;; esac
      case "$hold" in '' | *[!0-9]*) hold=0 ;; esac
      age=$((now - start))
      if [ "$age" -le "$hold" ]; then
        echo "pons-lock: held $age $(holder_line 2)"
        exit 0
      fi
      over="$age $(holder_line 2)"
      rm -rf "$lock"
    fi
    mkdir -m 0700 "$lock"
    printf '%s\n%s\n%s\n%s\n' "$2" "$3" "$now" "$4" > "$lock/holder"
    if [ -n "$over" ]; then echo "pons-lock: taken-over $over"; else echo "pons-lock: taken"; fi
    ;;
  release)
    [ $# -eq 2 ] || { echo "usage: $0 release <token>" >&2; exit 2; }
    if [ -d "$lock" ] && [ "$(holder_line 1)" = "$2" ]; then
      rm -rf "$lock"
      echo "pons-lock: released"
    else
      echo "pons-lock: not-held"
    fi
    ;;
  *)
    echo "usage: $0 take|release ..." >&2
    exit 2
    ;;
esac
