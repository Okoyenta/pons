"""Every step that installs packages keeps Ubuntu from restarting services by itself (needrestart). It restarts the
network and SSH, and cut the connection the step ran through (proof 0009, uat runs 52925690479 and 52988127775)."""

import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def tasks(items):
    for item in items or []:
        yield item
        for part in ("block", "rescue", "always", "tasks", "pre_tasks", "post_tasks", "handlers"):
            yield from tasks(item.get(part))


class Packages(unittest.TestCase):
    def test_none_lets_ubuntu_restart_services(self):
        found = 0
        for path in sorted([*ROOT.glob("roles/*/*/*.yml"), *ROOT.glob("playbooks/*.yml")]):
            content = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(content, list):
                continue
            for task in tasks(content):
                if "ansible.builtin.apt" not in task:
                    continue
                found += 1
                with self.subTest(file=path.name, task=task.get("name")):
                    self.assertEqual((task.get("environment") or {}).get("NEEDRESTART_SUSPEND"), "1")
        self.assertGreater(found, 10)


if __name__ == "__main__":
    unittest.main()
