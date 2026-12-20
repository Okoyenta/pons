"""playbooks/monitoring.yml: who may run it, which drills exist, one server at a time, and secrets kept out of logs
and diffs (spec 003, contracts/workflow.md). No real server."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PLAYBOOK = ROOT / "playbooks/monitoring.yml"
ROLE = ROOT / "roles/monitoring"
DRILLS = ["none", "service-down", "sender-stopped", "mail-broken", "rebuild"]
SERVERS = {"prod": {"prod-workers": "workers", "prod-app": "app"}, "uat": {"uat-uat": "uat"}, "dev": {"dev-dev": "dev"}}
# Words that mark a task as handling a secret.
SECRET = re.compile(r"read_secret|sops|monitoring_mail\b|monitoring_heartbeat\b|monitoring_owner|secrets/")


def plays():
    return yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))


def tasks(items):
    for task in items or []:
        yield task
        for part in ("block", "rescue", "always"):
            yield from tasks(task.get(part))


def every_task():
    for play in plays():
        for task in tasks(play.get("tasks")):
            yield "playbook", task
    for path in sorted((ROLE / "tasks").glob("*.yml")):
        for task in tasks(yaml.safe_load(path.read_text(encoding="utf-8"))):
            yield path.name, task


class Shape(unittest.TestCase):
    def test_checks_the_server_list_first(self):
        self.assertEqual(
            plays()[0], {"name": "Check the server list", "ansible.builtin.import_playbook": "expected-servers.yml"}
        )

    def test_one_server_at_a_time(self):
        play = plays()[-1]
        self.assertEqual((play["hosts"], play["serial"], play["order"]), ("all", 1, "sorted"))
        self.assertIs(play["any_errors_fatal"], True)

    def test_the_drills_match_the_workflow(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/monitoring.yml").read_text(encoding="utf-8"))
        # PyYAML reads the key `on` as True.
        choices = workflow[True]["workflow_dispatch"]["inputs"]["drill"]["options"]
        refusal = next(t for t in plays()[1]["tasks"] if t["name"] == "Refuse an unknown drill")
        self.assertEqual(choices, DRILLS)
        self.assertEqual(refusal["vars"]["monitoring_drills"], DRILLS)

    def test_secrets_stay_out_of_logs_and_diffs(self):
        for file, task in every_task():
            text = json.dumps(task)
            if not SECRET.search(text) or "import_tasks" in text:
                continue
            with self.subTest(file=file, task=task["name"]):
                self.assertIs(task.get("no_log"), True)
                module = next(k for k in task if k.startswith(("ansible.builtin.", "community.")))
                if module.endswith(("template", "copy")):
                    self.assertIs(task.get("diff"), False)
                    self.assertIn("not ansible_check_mode", str(task.get("when")))

    def test_secret_files_are_private(self):
        for _, task in every_task():
            module = task.get("ansible.builtin.template") or {}
            if "/secrets/" in str(module.get("dest")):
                with self.subTest(task=task["name"]):
                    self.assertIn(module["mode"], ("0400", "0600"))

    def test_the_rebuild_drill_needs_its_exact_name(self):
        rebuild = [t for _, t in every_task() if "remove_volumes" in json.dumps(t)]
        self.assertEqual(len(rebuild), 1)
        self.assertIn("monitoring_drill == 'rebuild'", rebuild[0]["when"])


@unittest.skipIf(sys.platform == "win32", "Ansible does not run on Windows")
class Refusals(unittest.TestCase):
    def run_play(self, target, *options):
        servers = SERVERS[{"staging": "prod"}.get(target, target)]
        env = next(iter(servers)).split("-")[0]
        groups = {f"env_{env}": {"hosts": {name: {} for name in servers}}}
        for name, role in servers.items():
            groups[f"role_{role}"] = {"hosts": {name: {}}}
        variables = {
            "ansible_connection": "local",
            "ansible_python_interpreter": sys.executable,
            "ansible_become": False,
        }
        # Everything before the servers' plays, which would look at the machine that runs this test.
        before = plays()[:2]
        before[0]["ansible.builtin.import_playbook"] = str(ROOT / "playbooks/expected-servers.yml")
        with tempfile.TemporaryDirectory() as folder:
            inventory = Path(folder) / "list.yml"
            inventory.write_text(json.dumps({"all": {"vars": variables, "children": groups}}))
            copy = Path(folder) / "play.yml"
            copy.write_text(json.dumps(before))
            result = subprocess.run(
                ["ansible-playbook", "-i", str(inventory), "-e", f"target={target}", *options, str(copy)],
                capture_output=True,
                text=True,
                cwd=ROOT,
                env=os.environ | {"ANSIBLE_NOCOLOR": "1"},
                check=False,
            )
        return result.returncode, " ".join((result.stdout + result.stderr).split())

    def test_refused_targets(self):
        for target in ("uat", "dev", "staging"):
            with self.subTest(target=target):
                code, output = self.run_play(target)
                self.assertNotEqual(code, 0)
                self.assertIn(f"target: {target} is not allowed", output)

    def test_staging_may_preview_without_secrets(self):
        code, output = self.run_play("staging", "--check")
        self.assertEqual(code, 0, output)
        self.assertNotIn("read_secret", output)

    def test_unknown_drill(self):
        code, output = self.run_play("staging", "--check", "-e", "drill=delete-everything")
        self.assertNotEqual(code, 0)
        self.assertIn("drill: delete-everything is not one of", output)


if __name__ == "__main__":
    unittest.main()
