"""Settings in inventory/group_vars that would lock someone out or take both servers down together."""

import unittest
from pathlib import Path

import yaml

FOLDER = Path(__file__).resolve().parent.parent / "inventory/group_vars"
CI_KEYS = {"prod": "pons-ci", "uat": "pons-ci-uat-dev"}


def settings(name):
    return yaml.safe_load((FOLDER / f"{name}.yml").read_text(encoding="utf-8"))


def minutes(time):
    hours, rest = time.split(":")
    return int(hours) * 60 + int(rest)


class LoginKeys(unittest.TestCase):
    def test_owner_and_own_ci_key_only(self):
        for env, ci in CI_KEYS.items():
            with self.subTest(env=env):
                names = [item["name"] for item in settings(f"env_{env}")["login_keys"]]
                self.assertIn("owner", names)
                self.assertIn(ci, names)
                for other in set(CI_KEYS.values()) - {ci}:
                    self.assertNotIn(other, names)

    def test_no_key_of_one_set_opens_the_other(self):
        keys = {env: {i["name"]: i["key"] for i in settings(f"env_{env}")["login_keys"]} for env in CI_KEYS}
        self.assertNotIn(keys["uat"]["pons-ci-uat-dev"], keys["prod"].values())
        self.assertNotIn(keys["prod"]["pons-ci"], keys["uat"].values())

    def test_keys_are_public_halves_without_a_comment(self):
        for env in CI_KEYS:
            for item in settings(f"env_{env}")["login_keys"]:
                self.assertRegex(item["key"], r"^ssh-ed25519 [A-Za-z0-9+/=]+$")


class RebootTimes(unittest.TestCase):
    def test_clear_of_backups_and_maintenance(self):
        for role in ("app", "workers", "uat"):
            start = minutes(settings(f"role_{role}")["reboot_time"])
            for busy_start, busy_end in (("02:00", "03:30"), ("05:00", "07:00")):
                self.assertTrue(start + 30 <= minutes(busy_start) or start >= minutes(busy_end), role)

    def test_production_servers_are_never_down_together(self):
        app, workers = (minutes(settings(f"role_{role}")["reboot_time"]) for role in ("app", "workers"))
        self.assertGreaterEqual(abs(app - workers), 30)


class MonitoringSenders(unittest.TestCase):
    """Only app may send monitoring data to workers (spec 003, contracts/network.md)."""

    def test_workers_admits_app_only(self):
        senders = settings("role_workers")["monitoring_senders"]
        self.assertIn("groups['role_app']", senders)
        self.assertIn("'default_ipv4', 'address'", senders)

    def test_app_receives_nothing(self):
        self.assertNotIn("monitoring_senders", settings("role_app"))

    def test_uat_covers_the_rule_with_its_own_network(self):
        self.assertEqual(settings("role_uat")["monitoring_senders"], ["{{ private_network }}"])

    def test_the_ports_are_set_once(self):
        ports = settings("all")["monitoring_receiver_ports"]
        self.assertEqual(set(ports), {"metrics", "logs"})
        self.assertEqual(len(set(ports.values())), 2)


if __name__ == "__main__":
    unittest.main()
