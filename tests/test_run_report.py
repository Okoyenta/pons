"""scripts/run_report.py on short made-up logs of a run."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts/run_report.py"

CLEAN = """
PLAY [Set up every server] *****************************************************

TASK [base : Set the journal limit] ********************************************
ok: [prod-app]

PLAY RECAP *********************************************************************
localhost                  : ok=1    changed=0    unreachable=0    failed=0    skipped=0    rescued=0    ignored=0
prod-app                   : ok=9    changed=0    unreachable=0    failed=0    skipped=1    rescued=0    ignored=0
"""

CHANGED = """
TASK [base : Set the journal limit] ********************************************
--- before: /etc/systemd/journald.conf.d/pons.conf
+++ after: /etc/systemd/journald.conf.d/pons.conf
@@ -1,2 +1,2 @@
-made-up-old-value
+made-up-new-value

changed: [prod-app]
ok: [prod-workers]

TASK [docker : Install the packages] *******************************************
changed: [prod-app] => (item=one)
changed: [prod-app] => (item=two)

RUNNING HANDLER [base : Restart the journal] ***********************************
changed: [prod-app]

PLAY RECAP *********************************************************************
prod-app                   : ok=9    changed=3    unreachable=0    failed=0    skipped=1    rescued=0    ignored=0
prod-workers               : ok=9    changed=0    unreachable=0    failed=0    skipped=1    rescued=0    ignored=0
"""

FAILED = """
TASK [firewall : Test the rules] ***********************************************
fatal: [prod-app]: FAILED! => {"changed": false, "msg": "made-up-detail"}

PLAY RECAP *********************************************************************
prod-app                   : ok=2    changed=0    unreachable=0    failed=1    skipped=0    rescued=0    ignored=0
"""

UNREACHABLE = """
TASK [Log in again] ************************************************************
[ERROR]: Task failed: Failed to connect to the host via ssh
fatal: [prod-app]: UNREACHABLE! => {"changed": false, "msg": "made-up-detail", "unreachable": true}

PLAY RECAP *********************************************************************
prod-app                   : ok=2    changed=1    unreachable=1    failed=0    skipped=0    rescued=0    ignored=0
"""

IGNORED = """
TASK [Try a password login] ****************************************************
fatal: [prod-app]: FAILED! => {"changed": false, "msg": "refused"}
...ignoring

PLAY RECAP *********************************************************************
prod-app                   : ok=2    changed=0    unreachable=0    failed=0    skipped=0    rescued=0    ignored=1
"""


class RunReport(unittest.TestCase):
    def report(self, log):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "run.log"
            path.write_text(log, encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True)
        self.assertNotIn("made-up", result.stdout + result.stderr, "file contents or details were shown")
        return result.returncode, result.stdout

    def test_no_change(self):
        code, output = self.report(CLEAN)
        self.assertEqual(code, 0)
        self.assertIn("No changes on prod-app", output)

    def test_changes(self):
        code, output = self.report(CHANGED)
        self.assertEqual(code, 3)
        self.assertIn("| prod-app | changed | base : Set the journal limit |", output)
        self.assertIn("| prod-app | changed | base : Restart the journal |", output)
        self.assertEqual(output.count("docker : Install the packages"), 1, "one line per task, not per item")
        self.assertNotIn("| prod-workers |", output)

    def test_colours_do_not_matter(self):
        coloured = CHANGED.replace("changed: [prod-app]", "\x1b[0;33mchanged: [prod-app]\x1b[0m")
        self.assertEqual(self.report(coloured), self.report(CHANGED))

    def test_failed(self):
        code, output = self.report(FAILED)
        self.assertEqual(code, 1)
        self.assertIn("| prod-app | failed | firewall : Test the rules |", output)

    def test_unreachable(self):
        code, output = self.report(UNREACHABLE)
        self.assertEqual(code, 1)
        self.assertIn("| prod-app | unreachable | Log in again |", output)

    def test_an_ignored_failure_is_not_a_failure(self):
        self.assertEqual(self.report(IGNORED)[0], 0)

    def test_cut_off(self):
        for log in ("", CHANGED.split("PLAY RECAP")[0]):
            code, output = self.report(log)
            self.assertEqual(code, 1)
            self.assertIn("did not finish", output)

    def test_only_the_local_machine_is_not_a_clean_run(self):
        # A run that reached no server must never count as "no difference".
        log = "\n".join(line for line in CLEAN.splitlines() if not line.startswith("prod-app"))
        self.assertEqual(self.report(log)[0], 1)

    def test_wrong_usage(self):
        for arguments in ([], ["/does/not/exist"]):
            result = subprocess.run([sys.executable, str(SCRIPT), *arguments], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
