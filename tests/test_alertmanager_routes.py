"""Alertmanager's settings: valid, routed as contracts/alerts.md says, and few mails per fault (spec 003, SC-007).
Needs amtool (scripts/install-tools.sh checks); skips without it."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from alertmanager_config import render

AMTOOL = shutil.which("amtool")


class Routing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = yaml.safe_load(render())

    def test_default_route_groups_by_server_and_repeats_rarely(self):
        route = self.config["route"]
        self.assertEqual(route["receiver"], "owner")
        self.assertEqual(route["group_by"], ["server"])
        self.assertEqual((route["group_wait"], route["group_interval"], route["repeat_interval"]), ("1m", "5m", "4h"))

    def test_a_day_long_fault_sends_at_most_8_mails(self):
        repeat_hours = int(self.config["route"]["repeat_interval"].rstrip("h"))
        first, resolved = 1, 1
        self.assertLessEqual(first + (24 - 1) // repeat_hours + resolved, 8)

    def test_a_silent_server_holds_back_what_follows(self):
        rules = self.config["inhibit_rules"]
        self.assertIn(
            {
                "source_matchers": ['alertname="ServerNotReporting"'],
                "target_matchers": ['alertname!="ServerNotReporting"'],
                "equal": ["server"],
            },
            rules,
        )
        self.assertIn(
            {"source_matchers": ['alertname="MailFailing"'], "target_matchers": ['alertname="Watchdog"']}, rules
        )

    def test_heartbeat_every_minute_without_resolved(self):
        heartbeat = next(r for r in self.config["route"]["routes"] if r["receiver"] == "heartbeat")
        self.assertEqual(
            (heartbeat["group_wait"], heartbeat["group_interval"], heartbeat["repeat_interval"]), ("0s", "1m", "1m")
        )
        receiver = next(r for r in self.config["receivers"] if r["name"] == "heartbeat")
        self.assertIs(receiver["webhook_configs"][0]["send_resolved"], False)

    def test_mail_requires_tls_and_the_contract_sender(self):
        self.assertIs(self.config["global"]["smtp_require_tls"], True)
        self.assertEqual(self.config["global"]["smtp_from"], "monitoring@example.invalid")

    def test_the_mail_drill_changes_only_the_port(self):
        broken = yaml.safe_load(render(monitoring_drill="mail-broken"))
        self.assertEqual(broken["global"]["smtp_smarthost"], "127.0.0.1:2")
        broken["global"]["smtp_smarthost"] = self.config["global"]["smtp_smarthost"]
        self.assertEqual(broken, self.config)

    def test_odd_characters_in_a_secret_survive(self):
        self.assertEqual(self.config["global"]["smtp_auth_password"], 'made-up-password-"quoted"\\')


@unittest.skipUnless(AMTOOL, "amtool is not installed: scripts/install-tools.sh checks")
class WithAmtool(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.file = Path(folder.name) / "alertmanager.yml"
        cls.file.write_text(render(), encoding="utf-8")

    def amtool(self, *arguments):
        result = subprocess.run([AMTOOL, *arguments], capture_output=True, text=True, check=False)
        return result.returncode, result.stdout + result.stderr

    def route(self, *labels):
        code, output = self.amtool("config", "routes", "test", f"--config.file={self.file}", *labels)
        self.assertEqual(code, 0, output)
        return output.strip()

    def test_valid(self):
        code, output = self.amtool("check-config", str(self.file))
        self.assertEqual(code, 0, output)
        self.assertNotIn("made-up-password", output)

    def test_routes(self):
        self.assertEqual(self.route("alertname=Watchdog"), "heartbeat")
        self.assertEqual(self.route("alertname=DailyTestAlert", "test=true"), "test")
        self.assertEqual(self.route("alertname=TestAlert"), "test")
        self.assertEqual(self.route("alertname=ServiceDown", "server=app", "severity=critical"), "owner")
        self.assertEqual(self.route("alertname=MailFailing", "server=workers"), "owner")


if __name__ == "__main__":
    unittest.main()
