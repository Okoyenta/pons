"""scripts/compare.sh: it compares the server base and then monitoring, and a playbook that could not be compared wins."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Stand-ins: the runner records the playbook, the report answers with the code set for that playbook.
RUNNER = """#!/usr/bin/env bash
echo "ran $2"
name="$(basename "$2" .yml)"
echo "playbook=$name"
exit "${FAIL_RUN:-0}"
"""
TARGETS = """#!/usr/bin/env python3
import sys
print({"staging": "prod", "prod": "prod", "uat": "uat"}[sys.argv[1]])
"""
REPORT = """#!/usr/bin/env python3
import os, sys
name = open(sys.argv[1]).read().split("playbook=")[1].split()[0]
print("report for " + name)
sys.exit(int(os.environ.get("CODE_" + name.upper(), "0")))
"""


@unittest.skipIf(sys.platform == "win32", "needs bash")
class Compare(unittest.TestCase):
    def run_compare(self, target="staging", **codes):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        scripts = Path(folder.name) / "scripts"
        scripts.mkdir()
        shutil.copy(ROOT / "scripts/compare.sh", scripts)
        (scripts / "run-playbook.sh").write_text(RUNNER)
        (scripts / "run_report.py").write_text(REPORT)
        (scripts / "targets.py").write_text(TARGETS)
        for script in scripts.iterdir():
            script.chmod(0o755)
        report = Path(folder.name) / "report.md"
        env = {"PATH": os.environ["PATH"], "REPORT_FILE": str(report), "RUNNER_TEMP": folder.name}
        env.update(codes)
        done = subprocess.run(
            ["bash", str(scripts / "compare.sh"), target], env=env, capture_output=True, text=True, check=False
        )
        return done.returncode, done.stdout, report.read_text()

    def test_both_playbooks_in_order(self):
        code, out, report = self.run_compare()
        self.assertEqual(code, 0)
        self.assertLess(out.index("ran playbooks/server.yml"), out.index("ran playbooks/monitoring.yml"))
        self.assertIn("report for server", report)
        self.assertIn("report for monitoring", report)

    def test_uat_has_no_monitoring(self):
        code, out, report = self.run_compare("uat", CODE_MONITORING="1")
        self.assertEqual(code, 0)
        self.assertNotIn("monitoring", out + report)

    def test_differences_in_either(self):
        self.assertEqual(self.run_compare(CODE_SERVER="3")[0], 3)
        self.assertEqual(self.run_compare(CODE_MONITORING="3")[0], 3)

    def test_could_not_compare_wins(self):
        self.assertEqual(self.run_compare(CODE_SERVER="1", CODE_MONITORING="3")[0], 1)
        self.assertEqual(self.run_compare(CODE_SERVER="3", CODE_MONITORING="1")[0], 1)
        self.assertEqual(self.run_compare(FAIL_RUN="1")[0], 1)


if __name__ == "__main__":
    unittest.main()
