"""roles/monitoring/files/pons-container-health: what AppUnhealthy reads (spec 006, contracts/alerts.md). Run with a
stand-in docker that prints `docker ps` lines as the script's format asks for them."""

import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "roles/monitoring/files/pons-container-health"
HEADER = [
    "# HELP pons_container_unhealthy 1 while Docker reports a Compose container unhealthy.",
    "# TYPE pons_container_unhealthy gauge",
]


@unittest.skipIf(sys.platform == "win32", "needs a POSIX shell")
class ContainerHealth(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        (self.folder / "bin").mkdir()
        (self.folder / "metrics").mkdir()

    def run_with(self, docker_ps, exit_code=0):
        docker = self.folder / "bin/docker"
        docker.write_text(f"#!/bin/sh\ncat <<'EOF'\n{docker_ps}EOF\nexit {exit_code}\n", encoding="utf-8")
        docker.chmod(0o755)
        env = os.environ | {
            "PATH": f"{self.folder / 'bin'}:{os.environ['PATH']}",
            "PONS_METRICS_FOLDER": str(self.folder / "metrics"),
        }
        return subprocess.run(["sh", str(SCRIPT)], env=env, capture_output=True, text=True)

    def written(self):
        return (self.folder / "metrics/health.prom").read_text(encoding="utf-8").splitlines()

    def test_unhealthy_is_1_and_healthy_or_starting_is_0(self):
        result = self.run_with(
            "ai-staging|pons-test-api|Up 6 minutes (unhealthy)\n"
            "ai-prod|pons-test-api|Up 2 hours (healthy)\n"
            "ai-prod|pons-test-worker|Up 20 seconds (health: starting)\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.written(),
            [
                *HEADER,
                'pons_container_unhealthy{project="ai-prod",service="pons-test-api"} 0',
                'pons_container_unhealthy{project="ai-prod",service="pons-test-worker"} 0',
                'pons_container_unhealthy{project="ai-staging",service="pons-test-api"} 1',
            ],
        )

    def test_two_replicas_are_one_line_and_one_unhealthy_replica_counts(self):
        self.run_with("ai-prod|lumen-worker|Up 1 hour (healthy)\nai-prod|lumen-worker|Up 3 hours (unhealthy)\n")
        line = 'pons_container_unhealthy{project="ai-prod",service="lumen-worker"} 1'
        self.assertEqual(self.written(), [*HEADER, line])

    def test_no_health_check_no_compose_or_odd_names_are_skipped(self):
        result = self.run_with(
            "monitoring|alloy|Up 2 days\n||Up 1 day (unhealthy)\nai-prod|bad\"name|Up 1 hour (unhealthy)\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.written(), HEADER)

    def test_no_containers_writes_the_header_only(self):
        self.assertEqual(self.run_with("").returncode, 0)
        self.assertEqual(self.written(), HEADER)

    def test_docker_not_answering_keeps_the_last_file(self):
        self.run_with("ai-prod|pons-test-api|Up 6 minutes (unhealthy)\n")
        before = self.written()
        result = self.run_with("", exit_code=1)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.written(), before)
        self.assertEqual(sorted(p.name for p in (self.folder / "metrics").iterdir()), ["health.prom"])

    def test_the_file_is_readable_by_the_collector(self):
        self.run_with("")
        mode = stat.S_IMODE((self.folder / "metrics/health.prom").stat().st_mode)
        self.assertEqual(mode, 0o644)


if __name__ == "__main__":
    unittest.main()
