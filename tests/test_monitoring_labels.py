"""The collector's labels stay bounded: data-model.md, Label set (spec 003, research.md R4). Rendered for app and
workers, as Ansible renders it."""

import re
import unittest
from pathlib import Path

import jinja2
import yaml

ROOT = Path(__file__).resolve().parent.parent
ROLE = ROOT / "roles/monitoring"
# Labels the collector adds. Exporters keep their own machine-bounded ones (mountpoint, device, state ...).
ADDED = {"server", "instance", "env", "project", "service", "unit", "level", "source"}
ENV = {"ai-prod": "prod", "ai-staging": "staging", "ai-shared": "shared", "monitoring": "monitoring"}


def render(role):
    environment = jinja2.Environment(
        loader=jinja2.FileSystemLoader(ROLE / "templates"), trim_blocks=True, undefined=jinja2.StrictUndefined
    )
    environment.filters["regex_escape"] = re.escape
    variables = yaml.safe_load((ROOT / f"inventory/group_vars/role_{role}.yml").read_text(encoding="utf-8"))
    variables |= yaml.safe_load((ROLE / "defaults/main.yml").read_text(encoding="utf-8"))
    variables |= {
        "monitoring_server": role,
        "monitoring_receiver_address": "10.10.2.35",
        "monitoring_receiver_ports": {"metrics": 12346, "logs": 12347},
        "ansible_facts": {"default_ipv4": {"address": "10.10.2.35"}},
    }
    return environment.get_template("config.alloy.j2").render(variables)


class Labels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.configs = {role: render(role) for role in ("app", "workers")}

    def test_only_bounded_labels_are_added(self):
        for role, config in self.configs.items():
            with self.subTest(role=role):
                added = set(re.findall(r'target_label\s*=\s*"([^"]+)"', config))
                for block in re.findall(r"(?:labels|values)\s*=\s*\{([^}]*)\}", config):
                    added |= set(re.findall(r"(\w+)\s*=", block))
                self.assertLessEqual(added, ADDED)

    def test_container_identity_is_dropped(self):
        for config in self.configs.values():
            self.assertIn('regex  = "id|image|name|cpu|container_label_.+"', config)

    def test_projects_map_to_environments(self):
        for config in self.configs.values():
            patterns = re.findall(
                r'source_labels = \["project"\]\n\s+regex\s+= "([^"]+)"\n\s+target_label  = "env"', config
            )
            mapped = {}
            for project in ENV:
                for pattern in patterns:
                    found = re.fullmatch(pattern, project)
                    if found:
                        mapped[project] = found.group(1)
            self.assertEqual(mapped, ENV)

    def test_every_line_says_its_server(self):
        for role, config in self.configs.items():
            self.assertIn(f'values = {{ server = "{role}" }}', config)
            self.assertIn(f'replacement  = "{role}"', config)

    def test_app_sends_and_workers_receives_on_the_private_address(self):
        self.assertIn("http://10.10.2.35:12346/api/v1/metrics/write", self.configs["app"])
        self.assertNotIn("receive_http", self.configs["app"])
        workers = self.configs["workers"]
        self.assertEqual(workers.count('listen_address = "10.10.2.35"'), 2)
        self.assertIn("http://127.0.0.1:9090/api/v1/write", workers)

    def test_unit_names_are_escaped_for_the_collector(self):
        self.assertIn('unit_include    = "(docker\\\\.service|', self.configs["app"])


if __name__ == "__main__":
    unittest.main()
