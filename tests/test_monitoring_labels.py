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
# job is set to one of three fixed names: the exporters' own (integrations/unix ...) would win over job_name.
# engine and database come with the databases' exporters on workers (spec 004, contracts/alerts.md); database is
# bounded by scripts/databases_model.py.
ADDED = {"server", "instance", "env", "project", "service", "unit", "level", "source", "job", "engine", "database"}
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
        "cache_stores": yaml.safe_load((ROOT / "inventory/group_vars/all.yml").read_text(encoding="utf-8"))[
            "cache_stores"
        ],
        # Spec 007: the role finds both caches' password files on workers.
        "monitoring_caches": ["prod", "staging"] if role == "workers" else [],
    }
    return environment.get_template("config.alloy.j2").render(variables)


class Labels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.configs = {role: render(role) for role in ("app", "workers")}

    def test_only_bounded_labels_are_added(self):
        for role, config in self.configs.items():
            with self.subTest(role=role):
                # Labels that start with __ are the scrape's own, such as its address, and are never stored.
                added = {label for label in re.findall(r'target_label\s*=\s*"([^"]+)"', config) if label[:2] != "__"}
                for block in re.findall(r"(?:labels|values)\s*=\s*\{([^}]*)\}", config):
                    added |= set(re.findall(r"(\w+)\s*=", block))
                self.assertLessEqual(added, ADDED)

    def test_jobs_have_the_names_rules_use(self):
        for role, config in self.configs.items():
            jobs = re.findall(r'target_label\s*=\s*"job"\s*replacement\s*=\s*"([^"]+)"', config)
            databases = ["mysql", "postgres", "cache", "cache"] if role == "workers" else []
            self.assertEqual(sorted(jobs), sorted(["alloy", "apps", "containers", "host", *databases]))

    def test_database_connection_strings_stay_secret(self):
        # Spec 004, contracts/alerts.md: Alloy reads them from root-only files as secrets; the configuration never
        # holds one, and app's collector has none.
        workers = self.configs["workers"]
        self.assertEqual(workers.count("is_secret = true"), 4)
        self.assertIn("data_source_name  = local.file.mysql_dsn.content", workers)
        self.assertIn("data_source_names = [local.file.postgres_dsn.content]", workers)
        self.assertNotRegex(workers, r"metrics:[^@\s]+@|postgresql://")
        self.assertNotIn("dsn", self.configs["app"])

    def test_connection_string_files_end_without_a_newline(self):
        # Alloy passes the whole file to the exporters; a trailing newline broke both DSNs on 2026-12-23.
        tasks = yaml.safe_load((ROOT / "roles/monitoring/tasks/secrets.yml").read_text(encoding="utf-8"))
        task = next(t for t in tasks if t.get("name") == "The databases' connection strings, for the metrics logins")
        self.assertEqual(task["ansible.builtin.copy"]["content"], "{{ item.dsn }}")
        for item in task["loop"]:
            self.assertFalse(item["dsn"].endswith("\n"), item["engine"])

    def test_the_caches_are_watched_by_the_metrics_login_from_a_secret_file(self):
        # Spec 007, contracts/alerts.md: one exporter per store, on its own port, no CONFIG, no key names.
        workers = self.configs["workers"]
        for environment, port in (("prod", 6380), ("staging", 6381)):
            with self.subTest(environment=environment):
                block = re.search(
                    rf'prometheus\.exporter\.redis "cache_{environment}" \{{(.*?)\n\}}', workers, re.DOTALL
                )
                self.assertIsNotNone(block)
                self.assertIn(f'redis_addr     = "127.0.0.1:{port}"', block.group(1))
                self.assertIn('redis_user     = "metrics"', block.group(1))
                self.assertIn(f"redis_password = local.file.cache_{environment}_password.content", block.group(1))
                self.assertIn('config_command = "-"', block.group(1))
                self.assertNotIn("check_keys", block.group(1))
                self.assertIn(f'filename  = "/etc/alloy/cache/{environment}/password"', workers)
                self.assertIn(f'replacement  = "{environment}"', workers)
        self.assertNotIn("redis", self.configs["app"])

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

    def test_app_metrics_come_from_labelled_app_containers_only(self):
        # Spec 006, research.md R6: the app's Compose file labels a container that serves /metrics.
        for role, config in self.configs.items():
            with self.subTest(role=role):
                block = re.search(r'discovery\.relabel "apps" \{(.*?)\n\}', config, re.DOTALL).group(1)
                self.assertIn("targets = discovery.relabel.containers.output", block)
                self.assertIn('regex         = "ai-(prod|staging|shared);[0-9]+"', block)
                self.assertIn('action        = "keep"', block)
                self.assertIn('target_label  = "__address__"', block)
                self.assertIn("targets         = discovery.relabel.apps.output", config)

    def test_unit_names_are_escaped_for_the_collector(self):
        self.assertIn('unit_include    = "(docker\\\\.service|', self.configs["app"])


class ExpectedUnits(unittest.TestCase):
    """FR-001: every service spec 002 installs must run on both production servers, so ServiceDown covers it."""

    SPEC_002 = frozenset({"docker.service", "containerd.service", "pons-firewall.service", "cloudflared.service"})
    UPDATES = frozenset({"apt-daily.timer", "apt-daily-upgrade.timer"})

    def units(self, role):
        path = ROOT / f"inventory/group_vars/role_{role}.yml"
        return set(yaml.safe_load(path.read_text(encoding="utf-8"))["monitoring_expected_units"])

    def test_both_servers(self):
        for role in ("app", "workers"):
            with self.subTest(role=role):
                self.assertLessEqual(self.SPEC_002 | self.UPDATES, self.units(role))

    def test_the_web_proxy_runs_on_app(self):
        self.assertIn("caddy.service", self.units("app"))
        self.assertNotIn("caddy.service", self.units("workers"))

    def test_the_update_timers_are_the_ones_the_base_role_keeps(self):
        updates = (ROOT / "roles/base/tasks/updates.yml").read_text(encoding="utf-8")
        for timer in self.UPDATES:
            self.assertIn(timer, updates)


if __name__ == "__main__":
    unittest.main()
