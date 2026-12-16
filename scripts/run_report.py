#!/usr/bin/env python3
"""Say what a playbook run changed, from its log. The preview, uat's second run and the drift check all use this.

usage: scripts/run_report.py <log>     prints a table of servers and tasks, never a file's contents

exit 0: finished, nothing changed. 1: failed, unreachable or cut off. 2: wrong usage. 3: finished with changes.
"""

import re
import sys
from pathlib import Path

COLOUR = re.compile(r"\x1b\[[0-9;]*m")
TASK = re.compile(r"^(?:TASK|RUNNING HANDLER) \[(.*)\] \**$")
CHANGED = re.compile(r"^changed: \[([^\] ]+)")
FATAL = re.compile(r"^(?:fatal|failed): \[([^\] ]+)[^\]]*\].*?(UNREACHABLE|FAILED)!|^failed: \[([^\] ]+)")
RECAP = re.compile(r"^(\S+)\s+: ok=\d+\s+changed=(\d+)\s+unreachable=(\d+)\s+failed=(\d+)\s")


def read(log):
    """Return (rows, totals): rows of (server, what, task), totals of {server: (changed, broken)}."""
    rows, totals, task, pending = [], {}, "", []
    for raw in log.splitlines():
        line = COLOUR.sub("", raw).rstrip()
        if line == "...ignoring":
            pending.clear()
        elif found := TASK.match(line):
            rows += pending
            pending, task = [], found[1]
        elif line.startswith("PLAY RECAP"):
            rows += pending
            pending = []
        elif found := CHANGED.match(line):
            rows.append((found[1], "changed", task))
        elif found := FATAL.match(line):
            what = "unreachable" if found[2] == "UNREACHABLE" else "failed"
            pending.append((found[1] or found[3], what, task))
        elif found := RECAP.match(line):
            if found[1] != "localhost":
                totals[found[1]] = (int(found[2]), int(found[3]) + int(found[4]))
            elif int(found[3]) + int(found[4]):
                totals["localhost"] = (0, 1)
    return list(dict.fromkeys(rows + pending)), totals


def main(arguments):
    if len(arguments) != 1 or not Path(arguments[0]).is_file():
        print("usage: scripts/run_report.py <log>", file=sys.stderr)
        return 2
    rows, totals = read(Path(arguments[0]).read_text(encoding="utf-8", errors="replace"))
    if rows:
        print("| Server | What | Task |\n|---|---|---|")
        for row in rows:
            print(f"| {' | '.join(row)} |")
        print()
    if not totals:
        print("The run did not finish, or reached no server.")
        return 1
    if any(broken for _, broken in totals.values()):
        print("The run failed.")
        return 1
    clean = [server for server, (changed, _) in totals.items() if not changed]
    if clean:
        print(f"No changes on {', '.join(clean)}.")
    return 3 if len(clean) < len(totals) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
