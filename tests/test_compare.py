"""scripts/compare.sh: the server base, then monitoring, the databases, the backups, each environment's apps and the
images the registry must keep; a playbook that could not be compared wins."""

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
echo "ran $2 ${*:3}"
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
ANSWERS = """#!/usr/bin/env python3
import os, sys
print("asked the public addresses")
sys.exit(int(os.environ.get("CODE_ANSWERS", "0")))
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
        (scripts / "site_answers.py").write_text(ANSWERS)
        for script in scripts.iterdir():
            script.chmod(0o755)
        report = Path(folder.name) / "report.md"
        env = {"PATH": os.environ["PATH"], "REPORT_FILE": str(report), "RUNNER_TEMP": folder.name}
        env.update(codes)
        done = subprocess.run(
            ["bash", str(scripts / "compare.sh"), target], env=env, capture_output=True, text=True, check=False
        )
        return done.returncode, done.stdout, report.read_text()

    def test_every_playbook_in_order(self):
        code, out, report = self.run_compare()
        self.assertEqual(code, 0)
        server, monitoring, databases, backups, cache = (
            out.index(f"ran playbooks/{name}.yml") for name in ("server", "monitoring", "databases", "backups", "cache")
        )
        self.assertLess(server, monitoring)
        self.assertLess(monitoring, databases)
        self.assertLess(databases, backups)
        self.assertLess(backups, cache)
        for name in ("server", "monitoring", "databases", "backups", "cache"):
            self.assertIn(f"report for {name}", report)

    def test_databases_preview_every_target_and_only_compares(self):
        _, out, _ = self.run_compare()
        for name in ("databases", "backups"):
            line = next(line for line in out.splitlines() if line.startswith(f"ran playbooks/{name}.yml"))
            self.assertIn("--check --diff --extra-vars scope=all drill=none", line)
        line = next(line for line in out.splitlines() if line.startswith("ran playbooks/cache.yml"))
        self.assertIn("--check --diff --extra-vars scope=all", line)
        for name in ("server", "monitoring"):
            other = next(line for line in out.splitlines() if line.startswith(f"ran playbooks/{name}.yml"))
            self.assertNotIn("scope", other)

    def test_each_environments_apps_then_the_protected_images(self):
        code, out, report = self.run_compare()
        self.assertEqual(code, 0)
        lines = [line for line in out.splitlines() if line.startswith("ran ")]
        self.assertEqual(
            lines[-4:],
            [
                "ran playbooks/deploy.yml --check --diff --extra-vars target=staging",
                "ran playbooks/deploy.yml --check --diff --extra-vars target=prod",
                "ran playbooks/sites.yml --check --diff",
                "ran playbooks/protected-images.yml --check --diff",
            ],
        )
        for name in ("deploy-staging", "deploy-prod", "sites", "protected-images", "site addresses"):
            self.assertIn(f"#### {name}", report)
        self.assertEqual(self.run_compare(CODE_DEPLOY="3")[0], 3)
        self.assertEqual(self.run_compare(**{"CODE_PROTECTED-IMAGES": "3"})[0], 3)

    def test_an_address_that_is_no_longer_ours_is_a_difference(self):
        # Spec 009, FR-029.
        self.assertEqual(self.run_compare(CODE_SITES="3")[0], 3)
        self.assertEqual(self.run_compare(CODE_ANSWERS="3")[0], 3)
        self.assertEqual(self.run_compare(CODE_ANSWERS="2")[0], 1)
        self.assertEqual(self.run_compare(CODE_ANSWERS="3", CODE_SERVER="1")[0], 1)

    def test_uat_has_no_monitoring_or_databases(self):
        code, out, report = self.run_compare(
            "uat", CODE_MONITORING="1", CODE_DATABASES="1", CODE_BACKUPS="1", CODE_CACHE="1"
        )
        self.assertEqual(code, 0)
        self.assertNotIn("monitoring", out + report)
        self.assertNotIn("databases", out + report)
        self.assertNotIn("backups", out + report)
        self.assertNotIn("cache", out + report)
        self.assertNotIn("deploy", out + report)
        self.assertNotIn("protected", out + report)
        self.assertNotIn("site", out + report)

    def test_differences_in_any(self):
        self.assertEqual(self.run_compare(CODE_SERVER="3")[0], 3)
        self.assertEqual(self.run_compare(CODE_MONITORING="3")[0], 3)
        self.assertEqual(self.run_compare(CODE_DATABASES="3")[0], 3)
        self.assertEqual(self.run_compare(CODE_BACKUPS="3")[0], 3)

    def test_could_not_compare_wins(self):
        self.assertEqual(self.run_compare(CODE_SERVER="1", CODE_MONITORING="3")[0], 1)
        self.assertEqual(self.run_compare(CODE_SERVER="3", CODE_MONITORING="1")[0], 1)
        self.assertEqual(self.run_compare(CODE_DATABASES="1", CODE_MONITORING="3")[0], 1)
        self.assertEqual(self.run_compare(CODE_BACKUPS="1", CODE_DATABASES="3")[0], 1)
        self.assertEqual(self.run_compare(FAIL_RUN="1")[0], 1)


if __name__ == "__main__":
    unittest.main()
