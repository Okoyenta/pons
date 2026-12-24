"""playbooks/backups.yml, its start, proof and restore playbooks, the role and the workflows keep secrets out of logs and
run where they may (spec 005, contracts/workflows.md "Playbooks", "Secret handling"; data-model.md "Backup job")."""

import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PLAYBOOKS = [ROOT / f"playbooks/{name}.yml" for name in ("backups", "backups-start", "backups-proof", "restore")]
TASK_FILES = sorted((ROOT / "roles/backups/tasks").glob("*.yml"))
# A task that sees a store key, a password or a heartbeat address.
SECRET = re.compile(
    r"backups_secrets|backups_passwords|backups_store\b|backups_store_read\.stdout|backups_addresses|"
    r"backups_heartbeat_read|restore_password|community\.sops\.sops"
)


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


def every_task():
    for path in PLAYBOOKS + TASK_FILES:
        for task in tasks(load(path)):
            yield path, task


class Playbooks(unittest.TestCase):
    def test_server_list_first(self):
        for path in PLAYBOOKS:
            with self.subTest(playbook=path.name):
                self.assertEqual(
                    load(path)[0],
                    {"name": "Check the server list", "ansible.builtin.import_playbook": "expected-servers.yml"},
                )

    def test_targets_refused(self):
        text = (ROOT / "playbooks/backups.yml").read_text(encoding="utf-8")
        self.assertIn("target in ['prod', 'staging', 'uat']", text)
        self.assertIn("drill | default('none') == 'none' or target == 'staging'", text)
        # FR-029: every job, only in a preview (scripts/compare.sh).
        self.assertIn("not backups_all or (ansible_check_mode and target in ['prod', 'staging'])", text)
        self.assertIn("or backups_all", text)
        start = (ROOT / "playbooks/backups-start.yml").read_text(encoding="utf-8")
        self.assertIn("start != 'restore-drill' or target == 'prod'", start)
        self.assertIn("start != 'postgres-staging-failure' or target == 'staging'", start)
        restore = (ROOT / "playbooks/restore.yml").read_text(encoding="utf-8")
        self.assertIn("target in ['prod', 'staging', 'shared']", restore)

    def test_every_task_with_a_secret_is_no_log(self):
        for path, task in every_task():
            if SECRET.search(yaml.safe_dump(task)) and not task.get("ansible.builtin.fail"):
                with self.subTest(file=path.name, task=task["name"]):
                    self.assertIs(task.get("no_log"), True)

    def test_secret_files_are_0600_and_show_no_diff(self):
        for path, task in every_task():
            module = task.get("ansible.builtin.copy") or task.get("ansible.builtin.template")
            if module and task.get("no_log"):
                with self.subTest(file=path.name, task=task["name"]):
                    self.assertEqual(module["mode"], "0600")
                    self.assertIs(task.get("diff"), False)
                    self.assertIn("not ansible_check_mode", task.get("when", ""))

    def test_failures_show_only_error_lines(self):
        """A failed vault read shows stderr only (scripts/read_secret.py never prints a value there)."""
        for path, task in every_task():
            message = str((task.get("ansible.builtin.fail") or {}).get("msg", ""))
            with self.subTest(file=path.name, task=task["name"]):
                self.assertNotIn("stdout", message)


class Units(unittest.TestCase):
    """data-model.md "Backup job": MemoryMax, Persistent, and the times of the model."""

    def test_service_and_timer(self):
        service = (ROOT / "roles/backups/templates/pons-backup.service.j2").read_text(encoding="utf-8")
        timer = (ROOT / "roles/backups/templates/pons-backup.timer.j2").read_text(encoding="utf-8")
        defaults = load(ROOT / "roles/backups/defaults/main.yml")
        self.assertIn("MemoryMax={{ backups_memory }}", service)
        self.assertEqual(defaults["backups_memory"], "256M")
        self.assertIn("Type=oneshot", service)
        self.assertIn("Persistent=true", timer)
        self.assertIn("OnCalendar={{ unit.calendar }}", timer)

    def test_times_come_from_the_model(self):
        main = (ROOT / "roles/backups/tasks/main.yml").read_text(encoding="utf-8")
        self.assertIn("'*-*-* ' ~ item.time ~ ':00 UTC'", main)
        self.assertIn("'calendar': backups_drill.time,", main)

    def test_images_pinned_by_digest(self):
        for name, image in load(ROOT / "roles/backups/defaults/main.yml")["backups_images"].items():
            with self.subTest(image=name):
                self.assertRegex(image, r"^[a-z0-9/._-]+@sha256:[0-9a-f]{64}$")

    def test_every_timer_is_an_expected_unit(self):
        expected = load(ROOT / "inventory/group_vars/role_workers.yml")["monitoring_expected_units"]
        for job in ("mysql-prod", "mysql-staging", "postgres-prod", "postgres-staging", "restore-drill"):
            with self.subTest(job=job):
                self.assertIn(f"pons-backup-{job}.timer", expected)


class Workflows(unittest.TestCase):
    def test_free_text_reaches_the_playbook_as_json(self):
        """A restore input with a space cannot add a variable of its own."""
        text = (ROOT / ".github/workflows/restore.yml").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"extra-vars \"[^\"]*=\$(DATABASE|COPY|INTO)")
        self.assertIn('--extra-vars "$vars"', text)

    def test_refusals_before_anything_runs(self):
        text = (ROOT / ".github/workflows/backups.yml").read_text(encoding="utf-8")
        for reason in (
            "proof is for target prod only",
            "drill is for target staging only",
            "restore-drill is prod's",
            "postgres-staging-failure is staging's",
        ):
            with self.subTest(reason=reason):
                self.assertIn(reason, text)


if __name__ == "__main__":
    unittest.main()
