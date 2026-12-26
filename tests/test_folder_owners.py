"""Each folder on a server is kept by one role. Two roles setting one folder, at different modes or owners, undo each
other on every run, and drift reports whichever ran last: /etc/pons, kept at 0755 by the firewall role and at 0700 by
the backups role from 2026-12-24 (issue #48). No real server: each role's folder tasks rendered with its defaults."""

import os
import unittest
from pathlib import Path

import jinja2
import yaml

ROOT = Path(__file__).resolve().parent.parent
ENVIRONMENT = jinja2.Environment(undefined=jinja2.StrictUndefined)
ENVIRONMENT.filters["dirname"] = os.path.dirname


def tasks(path):
    """Every task in a task file, those inside blocks included."""
    for task in yaml.safe_load(path.read_text(encoding="utf-8")) or []:
        yield task
        for part in ("block", "rescue", "always"):
            yield from tasks_in(task.get(part) or [])


def tasks_in(found):
    for task in found:
        yield task
        for part in ("block", "rescue", "always"):
            yield from tasks_in(task.get(part) or [])


def render(text, variables):
    """As Ansible does: a value may itself name variables, so render until nothing changes."""
    for _ in range(5):
        rendered = ENVIRONMENT.from_string(text).render(variables)
        if rendered == text:
            break
        text = rendered
    return text


def folders(role):
    """{folder: task name} for the role's directory tasks whose paths its defaults decide; the rest are skipped."""
    defaults_file = role / "defaults/main.yml"
    defaults = yaml.safe_load(defaults_file.read_text(encoding="utf-8")) if defaults_file.is_file() else {}
    found = {}
    for path in sorted((role / "tasks").glob("*.yml")):
        for task in tasks(path):
            module = task.get("ansible.builtin.file") or task.get("file")
            if not isinstance(module, dict) or module.get("state") != "directory":
                continue
            for item in task.get("loop") or [None]:
                try:
                    item = render(item, defaults) if isinstance(item, str) else item
                    folder = render(str(module["path"]), {**(defaults or {}), "item": item})
                except jinja2.UndefinedError:
                    continue
                found[folder.rstrip("/")] = task.get("name", "")
    return found


class FolderOwners(unittest.TestCase):
    def test_no_folder_is_kept_by_two_roles(self):
        owners = {}
        for role in sorted(p for p in (ROOT / "roles").iterdir() if (p / "tasks").is_dir()):
            for folder, name in folders(role).items():
                with self.subTest(folder=folder):
                    self.assertNotIn(folder, owners, f"{role.name} ({name}) and {owners.get(folder)} both keep it")
                owners.setdefault(folder, f"{role.name} ({name})")

    def test_the_firewall_role_keeps_etc_pons(self):
        self.assertIn("/etc/pons", folders(ROOT / "roles/firewall"))
        self.assertNotIn("/etc/pons", folders(ROOT / "roles/backups"))
        self.assertIn("/etc/pons/backups", folders(ROOT / "roles/backups"))


if __name__ == "__main__":
    unittest.main()
