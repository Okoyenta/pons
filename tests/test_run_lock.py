"""The run lock (spec 006, research.md R1; data-model.md, Run lock), with a local folder standing in for the server."""

import os
import secrets
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "scripts/run_lock.py"
sys.path.insert(0, str(ROOT / "scripts"))
import run_lock


class ReadingTheAnswer(unittest.TestCase):
    def test_ansible_one_line_output(self):
        # As the uat run of PR #53 printed it: the line end is escaped and the text quoted.
        holder = "https://github.com/Okoyenta/pons/actions/runs/51783252656"
        output = (
            'uat-uat | CHANGED => {"changed": true, "rc": 0, "stderr": "", "stderr_lines": [], '
            f'"stdout": "pons-lock: held 25 {holder}\\r\\n", "stdout_lines": ["pons-lock: held 25 {holder}"]}}'
        )
        self.assertEqual(run_lock.parse(output), ("held", 25, holder))
        self.assertEqual(run_lock.parse("pons-lock: taken\n"), ("taken", 0, ""))
        self.assertIsNone(run_lock.parse("uat-uat | UNREACHABLE! => {}"))


@unittest.skipIf(sys.platform == "win32", "needs flock and a POSIX shell")
class RunLock(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.summary = self.folder / "summary.md"

    def environment(self, token, **settings):
        return {
            **os.environ,
            "PONS_RUN_LOCK_LOCAL": str(self.folder / "server"),
            "PONS_RUN_LOCK_TOKEN": token,
            "PONS_RUN_LOCK_POLL": "1",
            "GITHUB_STEP_SUMMARY": str(self.summary),
            "GITHUB_SERVER_URL": "https://github.com",
            "GITHUB_REPOSITORY": "owner/pons",
            "GITHUB_RUN_ID": settings.pop("run", "1"),
            **settings,
        }

    def start(self, action, token, **settings):
        return subprocess.Popen(
            [sys.executable, str(LOCK), action, "prod", "inventory/prod.oci.yml"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=self.environment(token, **settings),
        )

    def run_lock(self, action, token, **settings):
        process = self.start(action, token, **settings)
        output, _ = process.communicate(timeout=60)
        return process.returncode, output

    def holder(self):
        return (self.folder / "server/run-lock/holder").read_text().splitlines()

    def test_first_taker_gets_it_and_release_frees_it(self):
        first, second = secrets.token_hex(16), secrets.token_hex(16)
        self.assertEqual(self.run_lock("take", first)[0], 0)
        self.assertEqual(self.holder()[:2], [first, "https://github.com/owner/pons/actions/runs/1"])
        self.assertEqual(oct((self.folder / "server/run-lock").stat().st_mode & 0o777), "0o700")
        code, output = self.run_lock("release", first)
        self.assertEqual(code, 0)
        self.assertIn("released", output)
        self.assertFalse((self.folder / "server/run-lock").exists())
        self.assertEqual(self.run_lock("take", second)[0], 0)

    def test_taking_again_with_the_same_token_is_harmless(self):
        token = secrets.token_hex(16)
        self.assertEqual(self.run_lock("take", token)[0], 0)
        self.assertEqual(self.run_lock("take", token)[0], 0)

    def test_a_second_run_waits_and_then_gets_it(self):
        first, second = secrets.token_hex(16), secrets.token_hex(16)
        self.run_lock("take", first)
        waiting = self.start("take", second, run="2")
        time.sleep(2.5)
        self.assertIsNone(waiting.poll(), "the second run did not wait")
        self.run_lock("release", first)
        output, _ = waiting.communicate(timeout=30)
        self.assertEqual(waiting.returncode, 0, output)
        self.assertIn("held by https://github.com/owner/pons/actions/runs/1", output)
        self.assertEqual(self.holder()[0], second)
        self.assertIn("Waited", self.summary.read_text())

    def test_a_waiter_gives_up_naming_the_holder(self):
        self.run_lock("take", secrets.token_hex(16))
        code, output = self.run_lock("take", secrets.token_hex(16), PONS_RUN_LOCK_WAIT="2")
        self.assertEqual(code, 1)
        self.assertIn("still held by https://github.com/owner/pons/actions/runs/1", output)

    def test_a_waiter_leaves_its_job_half_of_the_time_left(self):
        self.run_lock("take", secrets.token_hex(16))
        started = time.monotonic()
        # The job has 4 seconds left, so it waits about 2, far less than its own limit.
        code, output = self.run_lock("take", secrets.token_hex(16), PONS_JOB_DEADLINE=str(int(time.time()) + 4))
        self.assertEqual(code, 1)
        self.assertLess(time.monotonic() - started, 10)
        self.assertIn("giving up while this job has time left", output)

    def test_the_wait_is_shown_at_once(self):
        # A job cut off by its timeout must still show who it waited for.
        self.run_lock("take", secrets.token_hex(16))
        waiting = self.start("take", secrets.token_hex(16), run="2", PONS_RUN_LOCK_WAIT="5")
        try:
            line = waiting.stdout.readline()
            self.assertIn("held by https://github.com/owner/pons/actions/runs/1", line)
            # Printed while it waits, not only when it ends.
            self.assertIsNone(waiting.poll())
        finally:
            waiting.kill()
            waiting.communicate()

    def test_a_stale_lock_is_taken_over_with_a_warning(self):
        # Its holder said it would hold the lock for 1 second at most.
        old = secrets.token_hex(16)
        self.run_lock("take", old, PONS_RUN_LOCK_HOLD="1")
        time.sleep(2)
        code, output = self.run_lock("take", secrets.token_hex(16), run="3")
        self.assertEqual(code, 0, output)
        self.assertIn("taken over from https://github.com/owner/pons/actions/runs/1", output)
        self.assertIn("taken over", self.summary.read_text())
        # The dead run's release must not free the new holder's lock.
        self.assertIn("not-held", self.run_lock("release", old)[1])
        self.assertTrue((self.folder / "server/run-lock").exists())

    def test_two_runs_started_together_never_both_hold_it(self):
        tokens = [secrets.token_hex(16) for _ in range(4)]
        processes = [self.start("take", token, PONS_RUN_LOCK_WAIT="1") for token in tokens]
        results = [process.communicate(timeout=30) and process.returncode for process in processes]
        self.assertEqual(results.count(0), 1, results)

    def test_wrong_usage(self):
        self.assertEqual(self.run_lock("take", "short")[0], 2)
        process = subprocess.run(
            [sys.executable, str(LOCK), "take", "nowhere", "inventory/prod.oci.yml"],
            capture_output=True,
            env=self.environment(secrets.token_hex(16)),
            check=False,
        )
        self.assertEqual(process.returncode, 2)


if __name__ == "__main__":
    unittest.main()
