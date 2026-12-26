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
        self.assertEqual({"target", "proof", "drill", "search_logs", "action", "product"}, set(inputs))
        self.assertEqual(inputs["action"]["options"], ["setup", "remove"])
        self.assertEqual(inputs["action"]["default"], "setup")

    def test_remove_runs_its_own_playbook_for_prod_only(self):
        preview, apply = (self.workflow["jobs"][name]["steps"] for name in ("preview", "apply"))
        refuse = next(step for step in preview if step.get("name") == "Refuse a removal with other inputs")
        self.assertIn('"$TARGET" != prod', refuse["run"])
        removes = [step for step in preview + apply if "database-remove.yml" in step.get("run", "")]
        self.assertEqual(len(removes), 2)
        for step in removes:
            self.assertEqual(step["if"], "inputs.action == 'remove'")
            self.assertNotIn("SOPS_AGE_KEY", step["env"])
        for step in preview + apply:
            if "playbooks/databases.yml" in step.get("run", ""):
                self.assertEqual(step["if"], "inputs.action == 'setup'")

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


class Remove(unittest.TestCase):
    """playbooks/database-remove.yml (spec 006, contracts/deploy.md "database-remove")."""

    @classmethod
    def setUpClass(cls):
        cls.plays = load(ROOT / "playbooks/database-remove.yml")
        cls.checks = {task["name"]: task for task in cls.plays[1]["tasks"]}

    def test_server_list_first_and_every_play_stops_everywhere(self):
        self.assertEqual(self.plays[0]["ansible.builtin.import_playbook"], "expected-servers.yml")
        for play in self.plays[1:]:
            self.assertIs(play["any_errors_fatal"], True)
        self.assertEqual(self.plays[2]["hosts"], "role_workers")

    def test_refusals_come_before_any_change(self):
        names = list(self.checks)
        for refusal in (
            "Refuse any other target, and a name that is not a product's",
            "Refuse a product that is still listed",
            "Refuse a product an app still uses",
            "Refuse a database with no copy from today",
        ):
            self.assertIn(refusal, names)
        self.assertIn("target == 'prod'", self.checks[names[0]]["ansible.builtin.assert"]["that"])
        self.assertIn("product not in remove_products", str(self.checks["Refuse a product that is still listed"]))
        copies = self.checks["Find today's copy of each database in its store"]
        self.assertEqual(copies["loop"], ["prod", "staging"])
        self.assertIn("scripts/store_copies.py", str(copies["ansible.builtin.command"]["argv"]))
        self.assertIs(copies["check_mode"], False)

    def test_it_drops_the_two_databases_and_logins_only(self):
        play = self.plays[2]
        self.assertEqual(play["vars"]["remove_names"], ["{{ product }}_prod", "{{ product }}_staging"])
        drops = [
            task for task in play["tasks"] if "ansible.mysql.mysql_user" in task or "ansible.mysql.mysql_db" in task
        ]
        self.assertEqual(len(drops), 2)
        for task in drops:
            module = task.get("ansible.mysql.mysql_user") or task["ansible.mysql.mysql_db"]
            self.assertEqual((module["state"], task["loop"]), ("absent", "{{ remove_names }}"))

    def test_the_administrator_is_never_shown(self):
        for task in tasks(self.plays):
            if re.search(r"remove_admin|pons-mysql-admin", yaml.safe_dump(task)) and "fail" not in str(list(task)):
                with self.subTest(task=task["name"]):
                    self.assertIs(task.get("no_log"), True)


if __name__ == "__main__":
    unittest.main()


def render(expression, variables):
    """Render one role expression with Jinja and stand-ins for the two Ansible filters it uses. A list comes back as
    Ansible returns it, read from its text."""
    import ast
    import re as regex

    import jinja2

    def regex_search(value, pattern, *groups):
        found = regex.search(pattern, value)
        if not found:
            return None
        return [found.expand(group) for group in groups] if groups else found.group(0)

    environment = jinja2.Environment(extensions=["jinja2.ext.do"])
    environment.filters["regex_search"] = regex_search
    environment.filters["difference"] = lambda a, b: [x for x in a if x not in b]
    text = environment.from_string(expression).render(**variables)
    return ast.literal_eval(text) if text.startswith("[") else text


class Differences(unittest.TestCase):
    """FR-022, FR-023: what a run cannot take away, previews and drift still count as a difference."""

    def task(self, path, name):
        return next(t for t in tasks(load(ROOT / path)) if t["name"] == name)

    def extra(self, lines):
        task = self.task("roles/databases/tasks/mysql.yml", "Report a server-wide right the repository does not give")
        item = {
            "item": {
                "name": "metrics",
                "privileges": {"*.*": "PROCESS,REPLICATION CLIENT", "performance_schema.*": "SELECT"},
            },
            "query_result": [[{"Grants for metrics@10.10.0.0/255.255.0.0": line} for line in lines]],
        }
        found = render(task["vars"]["databases_grants_found"], {"databases_grants_lines": lines})
        given = render(task["vars"]["databases_grants_given"], {"item": item})
        self.assertIn("databases_grants_extra | length > 0", task["changed_when"])
        return [right for right in found if right not in [*given, "*.* USAGE"]]

    def test_the_grants_prod_has_are_not_a_difference(self):
        # SHOW GRANTS as the prod run printed it (run 50939776210).
        lines = [
            "GRANT PROCESS, REPLICATION CLIENT ON *.* TO `metrics`@`10.10.0.0/255.255.0.0`",
            "GRANT SELECT ON `performance_schema`.* TO `metrics`@`10.10.0.0/255.255.0.0`",
        ]
        self.assertEqual(self.extra(lines), [])

    def test_a_right_added_by_hand_is(self):
        lines = [
            "GRANT PROCESS, REPLICATION CLIENT, SHOW DATABASES ON *.* TO `metrics`@`10.10.0.0/255.255.0.0`",
            "GRANT SELECT, INSERT ON `performance_schema`.* TO `metrics`@`10.10.0.0/255.255.0.0` WITH GRANT OPTION",
            "GRANT SELECT ON `lumen_prod`.* TO `metrics`@`10.10.0.0/255.255.0.0`",
        ]
        self.assertEqual(
            self.extra(lines),
            [
                "*.* SHOW DATABASES",
                "performance_schema.* INSERT",
                "performance_schema.* GRANT OPTION",
                "lumen_prod.* SELECT",
            ],
        )

    def test_unlisted_logins_count_in_a_preview_only(self):
        task = self.task("roles/databases/tasks/report.yml", "Report what is there and not in the repository")
        self.assertEqual(task["changed_when"], "ansible_check_mode and databases_unlisted | length > 0")
