"""scripts/drift_report.py with a stand-in for GitHub's command line."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts/drift_report.py"
# Records every call; answers `issue list` with the numbers in OPEN_ISSUES.
GH = """#!/usr/bin/env python3
import json, os, sys
with open(os.environ["CALLS"], "a") as calls:
    calls.write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1:3] == ["issue", "list"]:
    print("\\n".join(os.environ.get("OPEN_ISSUES", "").split()))
"""
TABLE = """| Server | What | Task |
|---|---|---|
| prod-workers | changed | base : Limit the system's log |
| prod-app | failed | firewall : Write the rules |
"""


@unittest.skipIf(sys.platform == "win32", "needs a stand-in program on PATH")
class DriftReport(unittest.TestCase):
    def run_report(self, result, code, report=TABLE, open_issues=""):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        (root / "gh").write_text(GH)
        (root / "gh").chmod(0o755)
        environment = {
            "PATH": f"{root}:{os.environ['PATH']}",
            "CALLS": str(root / "calls"),
            "OPEN_ISSUES": open_issues,
            "COMPARE_RESULT": result,
            "COMPARE_CODE": code,
            "REPORT": report,
            "RUN_URL": "https://github.com/o/pons/actions/runs/7",
            "OWNER": "the-owner",
            "GITHUB_REPOSITORY": "o/pons",
        }
        done = subprocess.run(
            [sys.executable, SCRIPT], env=environment, capture_output=True, text=True, timeout=30, check=False
        )
        calls = root / "calls"
        lines = calls.read_text().splitlines() if calls.exists() else []
        return done, [json.loads(line) for line in lines]

    @staticmethod
    def body(call):
        return call[call.index("--body") + 1]

    def test_no_difference_reports_nothing(self):
        done, calls = self.run_report("success", "0", report="No changes on prod-app, prod-workers.")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(calls, [])

    def test_a_difference_opens_one_issue_for_the_owner(self):
        done, calls = self.run_report("success", "3")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(calls[0][:2], ["issue", "list"])
        self.assertIn("drift", calls[0])
        create = calls[1]
        self.assertEqual(create[:2], ["issue", "create"])
        for option, value in (("--label", "drift"), ("--assignee", "the-owner")):
            self.assertEqual(create[create.index(option) + 1], value)
        self.assertEqual(create[create.index("--title") + 1], "Servers differ from the repository")
        body = self.body(create)
        for text in ("prod-workers", "base : Limit the system's log", "runs/7", "servers-differ"):
            self.assertIn(text, body)
        self.assertEqual(len(calls), 2)

    def test_an_open_issue_gets_a_comment(self):
        done, calls = self.run_report("success", "3", open_issues="12")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(calls[1][:3], ["issue", "comment", "12"])
        self.assertIn("prod-app", self.body(calls[1]))
        self.assertEqual(len(calls), 2)

    def test_a_failed_or_cancelled_comparison_is_reported(self):
        for result, code in (("failure", ""), ("cancelled", ""), ("success", "1")):
            with self.subTest(result=result, code=code):
                done, calls = self.run_report(result, code, report="")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn("could not finish", self.body(calls[1]))

    def test_only_server_and_task_names_appear(self):
        leaky = TABLE + "-PasswordAuthentication yes\n+secret: hunter2\n| a | b |\n"
        _, calls = self.run_report("success", "3", report=leaky)
        body = self.body(calls[1])
        for text in ("hunter2", "PasswordAuthentication", "| a | b |"):
            self.assertNotIn(text, body)
        self.assertIn("| prod-app | failed | firewall : Write the rules |", body)


if __name__ == "__main__":
    unittest.main()
