"""playbooks/databases.yml, its proof, the role and the workflow keep secrets out of logs and run where they may
(spec 004, contracts/workflows.md "Playbook", "Secret handling")."""

import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PLAYBOOKS = [ROOT / "playbooks/databases.yml", ROOT / "playbooks/databases-proof.yml"]
TASK_FILES = sorted((ROOT / "roles/databases/tasks").glob("*.yml")) + [ROOT / "playbooks/tasks/database-passwords.yml"]
# A task that sees a password or the administrator. login_password alone is hidden by the modules, but the rule is
# simpler without exceptions: such a task is no_log, unless it only reads (a query whose result holds no secret).
SECRET = re.compile(r"databases_passwords\[|passwords\[|databases_admin_read\.stdout|community\.sops\.sops")
ADMIN = re.compile(r"databases_mysql_admin\b")


def tasks(node):
    """Every task, blocks opened."""
    if isinstance(node, list):
        for item in node:
            yield from tasks(item)
    elif isinstance(node, dict):
        if "block" in node:
            yield from tasks(node["block"])
            yield from tasks(node.get("rescue", []))
            yield from tasks(node.get("always", []))
        elif "tasks" in node:
            yield from tasks(node["tasks"])
        elif "name" in node and "hosts" not in node and "import_playbook" not in node:
            yield node


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8")) or []


class Playbook(unittest.TestCase):
    def test_server_list_first(self):
        for path in PLAYBOOKS:
            with self.subTest(playbook=path.name):
                self.assertEqual(
                    load(path)[0],
                    {"name": "Check the server list", "ansible.builtin.import_playbook": "expected-servers.yml"},
                )

    def test_targets(self):
        text = (ROOT / "playbooks/databases.yml").read_text(encoding="utf-8")
        self.assertIn("target in ['staging', 'prod', 'shared', 'uat']", text)
        proof = (ROOT / "playbooks/databases-proof.yml").read_text(encoding="utf-8")
        self.assertIn("target in ['staging', 'prod', 'shared'] and not ansible_check_mode", proof)

    def test_tasks_with_a_secret_are_no_log(self):
        found = 0
        for path in PLAYBOOKS + TASK_FILES:
            for task in tasks(load(path)):
                text = yaml.safe_dump(task)
                if SECRET.search(text):
                    found += 1
                    with self.subTest(file=path.name, task=task["name"]):
                        self.assertIs(task.get("no_log"), True)
        self.assertGreater(found, 5)

    def test_the_administrator_never_leaves_no_log(self):
        for path in PLAYBOOKS + TASK_FILES:
            for task in tasks(load(path)):
                text = yaml.safe_dump(task)
                if ADMIN.search(text) and "login_password" not in text and " is defined" not in text:
                    with self.subTest(file=path.name, task=task["name"]):
                        self.assertIs(task.get("no_log"), True)

    def test_no_template_holds_a_password(self):
        for template in (ROOT / "roles/databases/templates").glob("*.j2"):
            with self.subTest(template=template.name):
                expressions = re.findall(r"\{\{(.*?)\}\}|\{%(.*?)%\}", template.read_text(encoding="utf-8"))
                self.assertNotIn("password", str(expressions))

    def test_connection_strings_are_never_shown(self):
        secrets = load(ROOT / "roles/monitoring/tasks/secrets.yml")
        task = next(t for t in secrets if "connection strings" in t["name"])
        self.assertIs(task["no_log"], True)
        self.assertIs(task["diff"], False)
        self.assertEqual(task["ansible.builtin.copy"]["mode"], "0600")


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = yaml.safe_load((ROOT / ".github/workflows/databases.yml").read_text(encoding="utf-8"))

    def test_inputs(self):
        inputs = self.workflow[True]["workflow_dispatch"]["inputs"]
        self.assertEqual(inputs["target"]["options"], ["prod", "staging", "shared"])
        self.assertEqual(inputs["drill"]["options"], ["none", "postgres-down"])
        self.assertEqual({"target", "proof", "drill", "search_logs"}, set(inputs))

    def test_only_from_main(self):
        self.assertEqual(self.workflow["jobs"]["preview"]["if"], "github.ref == 'refs/heads/main'")
        for name in ("apply", "proof", "search"):
            self.assertIn("needs", self.workflow["jobs"][name])

    def test_preview_holds_no_age_key(self):
        self.assertEqual(self.workflow["jobs"]["preview"]["environment"], "staging")
        self.assertNotIn("SOPS_AGE_KEY", str(self.workflow["jobs"]["preview"]))
        self.assertIn("--check --diff", str(self.workflow["jobs"]["preview"]))

    def test_the_target_opens_only_its_own_files(self):
        for name in ("apply", "proof", "search"):
            self.assertEqual(self.workflow["jobs"][name]["environment"], "${{ inputs.target }}")


if __name__ == "__main__":
    unittest.main()
