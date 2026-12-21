"""roles/monitoring/templates/compose.yml.j2, rendered for app and workers: pinned images, memory limits, and nothing
listening beyond the server (spec 003, research.md R2, R11; contracts/network.md)."""

import re
import unittest
from pathlib import Path

import jinja2
import yaml

ROOT = Path(__file__).resolve().parent.parent
ROLE = ROOT / "roles/monitoring"
STACK = {"prometheus", "alertmanager", "loki", "grafana"}


def defaults():
    return yaml.safe_load((ROLE / "defaults/main.yml").read_text(encoding="utf-8"))


def render(template, **variables):
    environment = jinja2.Environment(
        loader=jinja2.FileSystemLoader(ROLE / "templates"), trim_blocks=True, undefined=jinja2.StrictUndefined
    )
    return environment.get_template(template).render(defaults() | variables)


def compose(stack):
    return yaml.safe_load(render("compose.yml.j2", monitoring_stack=stack))


def megabytes(size):
    number, unit = re.fullmatch(r"(\d+)([mg])", size).groups()
    return int(number) * (1024 if unit == "g" else 1)


def mebibytes(size):
    return int(re.fullmatch(r"(\d+)MiB", size).group(1))


class Compose(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = {"app": compose(False), "workers": compose(True)}

    def test_what_runs_where(self):
        self.assertEqual(set(self.servers["app"]["services"]), {"alloy"})
        self.assertEqual(set(self.servers["workers"]["services"]), {"alloy"} | STACK)
        for project in self.servers.values():
            self.assertEqual(project["name"], "monitoring")

    def test_images_are_pinned_by_digest(self):
        for server, project in self.servers.items():
            for name, service in project["services"].items():
                with self.subTest(server=server, service=name):
                    self.assertRegex(service["image"], r"^[a-z0-9/._-]+:[\w.-]+@sha256:[0-9a-f]{64}$")

    def test_every_container_has_a_memory_limit_and_go_stays_below_it(self):
        for server, project in self.servers.items():
            for name, service in project["services"].items():
                with self.subTest(server=server, service=name):
                    limit = megabytes(service["mem_limit"])
                    self.assertLess(mebibytes(service["environment"]["GOMEMLIMIT"]), limit)

    def test_the_stack_fits_the_budget(self):
        services = self.servers["workers"]["services"]
        self.assertLessEqual(sum(megabytes(services[name]["mem_limit"]) for name in STACK), 1344)

    def test_nothing_is_published_beyond_the_server(self):
        for server, project in self.servers.items():
            for name, service in project["services"].items():
                for port in service.get("ports", []):
                    with self.subTest(server=server, service=name, port=port):
                        self.assertTrue(port.startswith("127.0.0.1:"))

    def test_the_collector_listens_on_loopback_or_the_receiver_ports(self):
        # Alloy runs in the host's network: every server it starts listens on the host. Each receiver starts a
        # gRPC server too, on every interface unless told otherwise (drift, 2026-12-21).
        config = (ROLE / "templates/config.alloy.j2").read_text(encoding="utf-8")
        receivers = re.findall(
            r'^(?:prometheus\.receive_http|loki\.source\.api) "\w+" \{\n(.*?)^\}', config, re.MULTILINE | re.DOTALL
        )
        self.assertEqual(len(receivers), 2)
        for body in receivers:
            with self.subTest(body=body[:40]):
                grpc = re.search(r"grpc \{(.*?)\}", body, re.DOTALL)
                self.assertIsNotNone(grpc)
                self.assertIn('listen_address = "127.0.0.1"', grpc[1])

    def test_the_collector_reads_the_host(self):
        for project in self.servers.values():
            alloy = project["services"]["alloy"]
            self.assertEqual((alloy["network_mode"], alloy["pid"]), ("host", "host"))
            self.assertIn("--server.http.listen-addr=127.0.0.1:12345", alloy["command"])
            self.assertTrue(all(volume.endswith(":ro") for volume in alloy["volumes"] if volume.startswith("/")))

    def test_grafana_keeps_nothing(self):
        grafana = self.servers["workers"]["services"]["grafana"]
        self.assertEqual(len(grafana["tmpfs"]), 1)
        self.assertTrue(grafana["tmpfs"][0].startswith("/var/lib/grafana:size=64m,"))
        self.assertFalse([volume for volume in grafana["volumes"] if not volume.endswith(":ro")])

    def test_health_checks(self):
        # research.md R17 and V1: a health check in each image that carries a tool; the deploy polls the others.
        services = compose(True)["services"]
        with_tool = {"prometheus", "alertmanager", "grafana"}
        for name, service in services.items():
            with self.subTest(service=name):
                self.assertEqual("healthcheck" in service, name in with_tool)
        tasks = (ROOT / "roles/monitoring/tasks/main.yml").read_text(encoding="utf-8")
        for page in ("12345/-/ready", "3100/ready"):
            self.assertIn(page, tasks)

    def test_retention(self):
        command = self.servers["workers"]["services"]["prometheus"]["command"]
        self.assertIn("--storage.tsdb.retention.time=15d", command)
        self.assertIn("--storage.tsdb.retention.size=6GB", command)


if __name__ == "__main__":
    unittest.main()
