"""roles/databases/templates, rendered: the AI database's project, settings and pg_hba.conf (spec 004, research.md R5;
contracts/network.md)."""

import re
import sys
import unittest
from pathlib import Path

import jinja2
import yaml

ROOT = Path(__file__).resolve().parent.parent
ROLE = ROOT / "roles/databases"
sys.path.insert(0, str(ROOT / "scripts"))
import databases_model

PRIVATE = "10.10.2.35"


def variables():
    defaults = yaml.safe_load((ROLE / "defaults/main.yml").read_text(encoding="utf-8"))
    environment = jinja2.Environment(undefined=jinja2.StrictUndefined)
    # Defaults refer to each other (the socket folder to the folder).
    for name, value in list(defaults.items()):
        if isinstance(value, str) and "{{" in value:
            defaults[name] = environment.from_string(value).render(defaults)
    # The drill's logins switched on (spec 005), so their pg_hba.conf lines are rendered and checked too.
    built = databases_model.model(["lumen"], drill_logins=True)
    return defaults | {"databases_private_address": PRIVATE, "databases_model": built}


def render(template):
    environment = jinja2.Environment(
        loader=jinja2.FileSystemLoader(ROLE / "templates"), trim_blocks=True, undefined=jinja2.StrictUndefined
    )
    return environment.get_template(template).render(variables())


def megabytes(size):
    number, unit = re.fullmatch(r"(\d+)(MB|GB|m|g)", str(size)).groups()
    return int(number) * (1024 if unit in ("GB", "g") else 1)


class Compose(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = yaml.safe_load(render("compose.yml.j2"))
        cls.service = cls.project["services"]["postgres"]

    def test_one_service_named_as_the_constitution_allows(self):
        self.assertEqual(self.project["name"], "databases")
        self.assertEqual(set(self.project["services"]), {"postgres"})

    def test_image_by_digest(self):
        self.assertRegex(self.service["image"], r"^pgvector/pgvector:[\w.-]+@sha256:[0-9a-f]{64}$")

    def test_memory(self):
        self.assertEqual(self.service["mem_limit"], "1g")
        self.assertEqual(self.service["shm_size"], "128m")

    def test_ports_only_on_the_server_and_its_private_address(self):
        self.assertEqual(self.service["ports"], ["127.0.0.1:5432:5432", f"{PRIVATE}:5432:5432"])
        for port in self.service["ports"]:
            self.assertFalse(port.startswith("0.0.0.0"))
            self.assertEqual(port.count(":"), 2)

    def test_health_and_restart(self):
        self.assertIn("pg_isready", self.service["healthcheck"]["test"])
        self.assertEqual(self.service["restart"], "unless-stopped")

    def test_the_setups_socket_is_not_the_images_folder(self):
        self.assertIn("/opt/pons/databases/socket:/run/pons", self.service["volumes"])


class Settings(unittest.TestCase):
    def test_fit_one_gigabyte(self):
        settings = dict(re.findall(r"^(\w+) = (\S+)$", render("postgresql.conf.j2"), flags=re.MULTILINE))
        shared = megabytes(settings["shared_buffers"])
        work = megabytes(settings["work_mem"]) * int(settings["max_connections"])
        maintenance = megabytes(settings["maintenance_work_mem"])
        self.assertLess(shared + work + maintenance + megabytes("128m"), 1024 * 0.8)
        self.assertEqual(settings["password_encryption"], "'scram-sha-256'")
        self.assertEqual(settings["unix_socket_permissions"], "0700")

    def test_room_for_every_cap(self):
        defaults = variables()
        caps = sum(login["cap"] for login in databases_model.model(["lumen"], drill_logins=True)["postgres"]["logins"])
        limit = defaults["databases_postgres_settings"]["max_connections"]
        reserved = defaults["databases_postgres_settings"]["superuser_reserved_connections"]
        self.assertLessEqual(caps, limit - reserved)


class HostBasedAccess(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lines = [
            line.split()
            for line in render("pg_hba.conf.j2").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]

    def test_order(self):
        self.assertEqual(self.lines[0], ["local", "all", "postgres", "trust"])
        self.assertEqual(self.lines[-2:], [["local", "all", "all", "reject"], ["host", "all", "all", "all", "reject"]])

    def test_each_login_only_its_own_database(self):
        model = databases_model.model(["lumen"], drill_logins=True)
        allowed = {(d, login["name"]) for login in model["postgres"]["logins"] for d in login["databases"]}
        found = {(line[1], line[2]) for line in self.lines[1:-2]}
        self.assertEqual(found, allowed)
        for line in self.lines[1:-2]:
            self.assertEqual(line[0], "host")
            self.assertEqual(line[-1], "scram-sha-256")
            self.assertIn(line[3], ["10.10.1.0/24", "172.16.0.0/12"])

    def test_the_drill_reaches_its_scratch_database_and_postgres_only(self):
        # Spec 005, research.md R7.
        self.assertEqual({line[1] for line in self.lines if line[2] == "drill_prod"}, {"postgres", "ai_prod_drill"})
        for line in self.lines:
            if line[1] == "ai_prod_drill":
                self.assertEqual(line[2], "drill_prod")

    def test_nothing_trusted_over_the_network(self):
        for line in self.lines:
            if line[0] == "host":
                self.assertNotEqual(line[-1], "trust")


if __name__ == "__main__":
    unittest.main()
