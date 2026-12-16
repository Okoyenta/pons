"""scripts/server_level.py: which changed files need a uat run, and that the gate asks for both names of a rename."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from server_level import prefixes, server_level


class ServerLevel(unittest.TestCase):
    def test_listed(self):
        for name in (
            "roles/firewall/templates/pons.nft.j2",
            "playbooks/server.yml",
            "playbooks/tasks/server-checks.yml",
            "inventory/group_vars/env_prod.yml",
            "scripts/server-level-paths.txt",
            ".github/workflows/uat-required.yml",
        ):
            self.assertEqual(server_level([name]), [name])

    def test_not_listed(self):
        names = ["docs/runbook.md", "playbooks/connect.yml", "README.md", "roles/grafana/tasks/main.yml", ""]
        self.assertEqual(server_level(names), [])

    def test_every_path_exists(self):
        for prefix in prefixes():
            with self.subTest(path=prefix):
                self.assertTrue(prefix.startswith("roles/") or any(ROOT.glob(f"{prefix}*")) or (ROOT / prefix).exists())

    def test_the_gate_reads_both_names_of_a_renamed_file_and_every_page(self):
        gate = (ROOT / ".github/workflows/uat-required.yml").read_text(encoding="utf-8")
        for text in (".previous_filename", "--paginate", "workflow_run:", "workflows: [checks]"):
            self.assertIn(text, gate)
        # With this trigger, running the pull request's own code would hand it the token.
        for text in ("head_branch", "ref:", "pull_request_target:", "environment:", "secrets."):
            self.assertNotIn(text, gate)


if __name__ == "__main__":
    unittest.main()
