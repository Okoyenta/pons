#!/usr/bin/env python3
"""Report a difference between the servers and the repository as a GitHub issue (spec 002, FR-027).

Reads the result of drift.yml's `compare` job from the environment:
  COMPARE_RESULT  the job's result: success, failure or cancelled
  COMPARE_CODE    scripts/compare.sh's exit code: 0 no difference, 3 differences, anything else could not compare
  REPORT          scripts/run_report.py's table
  RUN_URL, OWNER, GITHUB_REPOSITORY

Opens one issue labelled `drift`, assigned to the owner so that GitHub mails them, or comments on the one already
open. The report is public: only server names, task names and fixed sentences pass, never a file's contents.
"""

import os
import re
import subprocess
import sys
from datetime import UTC, datetime

LABEL = "drift"
TITLE = "Servers differ from the repository"
# A row of run_report.py's table: server, what happened, task. Nothing else is copied.
ROW = re.compile(r"^\| [a-z0-9-]+ \| (changed|failed) \| [^|`<>]{1,200} \|$")


def gh(*arguments):
    # The arguments are fixed words and text this script built; no shell is involved.
    command = ["gh", *arguments]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout  # noqa: S603


def body(finished, rows):
    environ = os.environ
    lines = [
        f"{datetime.now(UTC):%Y-%m-%d %H:%M} UTC, [run]({environ['RUN_URL']})",
        "",
    ]
    if finished:
        lines += ["The servers differ from the repository:", "", "| Server | What | Task |", "|---|---|---|", *rows]
    else:
        lines += ["The comparison could not finish, so the servers may differ unnoticed."]
        if rows:
            lines += ["", "| Server | What | Task |", "|---|---|---|", *rows]
    runbook = f"https://github.com/{environ['GITHUB_REPOSITORY']}/blob/main/docs/runbook.md#servers-differ"
    lines += ["", f"What to do: [runbook, servers-differ]({runbook})."]
    return "\n".join(lines)


def main():
    environ = os.environ
    result, code = environ.get("COMPARE_RESULT", ""), environ.get("COMPARE_CODE", "")
    if result == "success" and code == "0":
        print("No difference.")
        return 0
    finished = result == "success" and code == "3"
    rows = [line.strip() for line in environ.get("REPORT", "").splitlines() if ROW.match(line.strip())]
    text = body(finished, rows)

    found = gh("issue", "list", "--label", LABEL, "--state", "open", "--json", "number", "--jq", ".[].number")
    numbers = found.split()
    if numbers:
        gh("issue", "comment", numbers[0], "--body", text)
        print(f"Added to issue {numbers[0]}.")
    else:
        gh("issue", "create", "--title", TITLE, "--label", LABEL, "--assignee", environ["OWNER"], "--body", text)
        print("Opened an issue.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
