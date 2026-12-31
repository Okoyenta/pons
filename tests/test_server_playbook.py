"""playbooks/server.yml: who may run it, and that one broken server stops the rest. No real server."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PLAYBOOK = ROOT / "playbooks/server.yml"
SERVERS = {"prod": {"prod-workers": "workers", "prod-app": "app"}, "uat": {"uat-uat": "uat"}, "dev": {"dev-dev": "dev"}}


def set_up_play():
    return yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[-1]


class Order(unittest.TestCase):
    def test_one_server_at_a_time(self):
        play = set_up_play()
        self.assertEqual((play["hosts"], play["serial"], play["order"]), ("all", 1, "sorted"))
        self.assertIs(play["any_errors_fatal"], True)


@unittest.skipIf(sys.platform == "win32", "Ansible does not run on Windows")
class ServerPlaybook(unittest.TestCase):
    def run_play(self, playbook, target, *options):
        servers = SERVERS[{"staging": "prod", "shared": "prod"}.get(target, target)]
        env = next(iter(servers)).split("-")[0]
        groups = {f"env_{env}": {"hosts": {name: {} for name in servers}}}
        for name, role in servers.items():
            groups[f"role_{role}"] = {"hosts": {name: {}}}
        variables = {
            "ansible_connection": "local",
            "ansible_python_interpreter": sys.executable,
            "ansible_become": False,
        }
        with tempfile.TemporaryDirectory() as folder:
            inventory = Path(folder) / "list.yml"
            inventory.write_text(json.dumps({"all": {"vars": variables, "children": groups}}))
            result = subprocess.run(
                ["ansible-playbook", "-i", str(inventory), "-e", f"target={target}", *options, str(playbook)],
                capture_output=True,
                text=True,
                cwd=ROOT,
                env=os.environ | {"ANSIBLE_NOCOLOR": "1"},
            )
        return result.returncode, " ".join((result.stdout + result.stderr).split())

    def test_refused_targets(self):
        for target in ("dev", "staging", "shared"):
            with self.subTest(target=target):
                code, output = self.run_play(PLAYBOOK, target)
                self.assertNotEqual(code, 0)
                self.assertIn(f"target: {target} is not allowed", output)
                self.assertNotIn("Set up every server", output)

    def test_dev_is_refused_in_a_preview_too(self):
        self.assertIn("target: dev is not allowed", self.run_play(PLAYBOOK, "dev", "--check")[1])

    def test_staging_may_preview(self):
        # Everything before the roles, which would look at the machine that runs this test.
        plays = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[:-1]
        plays[0]["ansible.builtin.import_playbook"] = str(ROOT / "playbooks/expected-servers.yml")
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "play.yml"
            copy.write_text(json.dumps(plays))
            addresses = json.dumps({"prod_private_addresses": {"app": "192.0.2.1", "workers": "192.0.2.2"}})
            code, output = self.run_play(copy, "staging", "--check", "-e", addresses)
            self.assertEqual(code, 0, output)
            # A stale copy is a difference in the preview, so drift reports it; it stops nothing.
            for server, address in (("prod-app", "192.0.2.1"), ("prod-workers", "192.0.2.2")):
                self.assertRegex(output, rf"changed: \[{server}\] => .{{0,200}}says {address}")
            self.assertNotEqual(self.run_play(copy, "staging", "-e", addresses)[0], 0)

    def test_a_broken_app_leaves_workers_alone(self):
        play = set_up_play()
        for part in ("roles", "pre_tasks", "post_tasks", "handlers"):
            play.pop(part, None)
        play["gather_facts"] = False
        play["tasks"] = [
            {"ansible.builtin.fail": {"msg": "broken"}, "when": "inventory_hostname == broken_server"},
            {"ansible.builtin.debug": {"msg": "WENT ON with {{ inventory_hostname }}"}},
        ]
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "play.yml"
            copy.write_text(json.dumps([play]))
            code, output = self.run_play(copy, "prod", "-e", "broken_server=prod-app")
            self.assertNotEqual(code, 0)
            self.assertNotIn("WENT ON", output)
            code, output = self.run_play(copy, "prod", "-e", "broken_server=prod-workers")
            self.assertNotEqual(code, 0)
            self.assertIn("WENT ON with prod-app", output)


if __name__ == "__main__":
    unittest.main()
