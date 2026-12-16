"""playbooks/expected-servers.yml against small fixed lists, without a cloud or a server."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@unittest.skipIf(sys.platform == "win32", "Ansible does not run on Windows")
class ExpectedServers(unittest.TestCase):
    def run_with(self, target, servers):
        """servers: {name: (env, role)}"""
        groups = {}
        for name, (env, role) in servers.items():
            for group in (f"env_{env}", f"role_{role}"):
                groups.setdefault(group, {"hosts": {}})["hosts"][name] = {"ansible_connection": "local"}
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "list.yml").write_text(json.dumps({"all": {"children": groups}}))
            (Path(folder) / "play.yml").write_text(
                json.dumps(
                    [
                        {"import_playbook": str(ROOT / "playbooks/expected-servers.yml")},
                        {
                            "hosts": "all",
                            "gather_facts": False,
                            "tasks": [{"ansible.builtin.debug": {"msg": "WENT ON"}}],
                        },
                    ]
                )
            )
            result = subprocess.run(
                ["ansible-playbook", "-i", f"{folder}/list.yml", "-e", f"target={target}", f"{folder}/play.yml"],
                capture_output=True,
                text=True,
                cwd=ROOT,
                env=os.environ | {"ANSIBLE_NOCOLOR": "1"},
            )
        return result.returncode, " ".join((result.stdout + result.stderr).split())

    def assert_stops(self, target, servers, *texts):
        code, output = self.run_with(target, servers)
        self.assertNotEqual(code, 0, output)
        self.assertNotIn("WENT ON", output)
        for text in texts:
            self.assertIn(text, output)

    def test_full_list(self):
        for target in ("staging", "prod", "shared"):
            code, output = self.run_with(target, {"a": ("prod", "app"), "w": ("prod", "workers")})
            self.assertEqual(code, 0, output)
            self.assertIn("WENT ON", output)

    def test_extra_server(self):
        code, output = self.run_with("prod", {"a": ("prod", "app"), "w": ("prod", "workers"), "n": ("prod", "new")})
        self.assertEqual(code, 0, output)

    def test_one_missing(self):
        self.assert_stops("prod", {"a": ("prod", "app")}, "listing: prod has no running server with the role workers")

    def test_empty_list(self):
        self.assert_stops("uat", {}, "listing: uat has no running server with the role uat", "a right was lost")

    def test_server_of_another_environment_does_not_count(self):
        self.assert_stops("prod", {"a": ("prod", "app"), "w": ("uat", "workers")}, "the role workers")

    def test_dev_says_how_to_start_it(self):
        self.assert_stops("dev", {}, "Start it with terra's dev workflow.")


if __name__ == "__main__":
    unittest.main()
