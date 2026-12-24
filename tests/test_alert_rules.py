"""Every alert rule names a severity and an existing runbook entry, and has tests (spec 003, data-model.md Alert rule;
contracts/alerts.md). promtool checks and runs the tests themselves in scripts/checks.sh."""

import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FILES = ROOT / "roles/monitoring/files"
SEVERITIES = {"critical", "warning"}
# Labels a summary may use: data-model.md, Label set; `backup`, one of five jobs (spec 005, contracts/alerts.md).
LABELS = {"server", "env", "project", "service", "unit", "job", "engine", "backup"}


def rules():
    for path in sorted((FILES / "rules").glob("*.yml")):
        for group in yaml.safe_load(path.read_text(encoding="utf-8"))["groups"]:
            for rule in group["rules"]:
                yield path.name, rule


def runbook_entries():
    text = (ROOT / "docs/runbook.md").read_text(encoding="utf-8")
    return set(re.findall(r"(?m)^## ([a-z0-9-]+)$", text))


class AlertRules(unittest.TestCase):
    def test_names_are_unique_with_their_labels(self):
        keys = [(rule["alert"], tuple(sorted(rule["labels"].items()))) for _, rule in rules()]
        self.assertEqual(len(keys), len(set(keys)), "two rules with one name need different labels")

    def test_severity_and_runbook(self):
        entries = runbook_entries()
        for file, rule in rules():
            with self.subTest(file=file, alert=rule["alert"]):
                severity = rule["labels"]["severity"]
                if rule["alert"] == "Watchdog":
                    self.assertEqual(severity, "heartbeat")
                else:
                    self.assertIn(severity, SEVERITIES)
                self.assertIn(rule["annotations"]["runbook"], entries)

    def test_summaries_use_bounded_labels_only(self):
        for file, rule in rules():
            used = set(re.findall(r"\$labels\.(\w+)", rule["annotations"]["summary"]))
            with self.subTest(file=file, alert=rule["alert"]):
                self.assertLessEqual(used, LABELS)

    def test_every_rule_file_has_tests(self):
        tested = set()
        for path in (FILES / "rule-tests").glob("*.test.yml"):
            tests = yaml.safe_load(path.read_text(encoding="utf-8"))
            tested |= {Path(name).name for name in tests["rule_files"]}
            for test in tests["tests"]:
                tested |= {f"alert:{case['alertname']}" for case in test["alert_rule_test"]}
        for file, rule in rules():
            self.assertIn(file, tested)
            self.assertIn(f"alert:{rule['alert']}", tested, f"{rule['alert']} is never tested")

    def test_every_production_server_is_watched(self):
        settings = yaml.safe_load((ROOT / "inventory/group_vars/all.yml").read_text(encoding="utf-8"))
        watched = {rule["labels"]["server"] for _, rule in rules() if rule["alert"] == "ServerNotReporting"}
        self.assertEqual(watched, set(settings["server_sets"]["prod"]["roles"]))

    def test_the_test_mail_and_the_heartbeat_are_routed(self):
        names = {rule["alert"] for _, rule in rules()}
        routes = (ROOT / "roles/monitoring/templates/alertmanager.yml.j2").read_text(encoding="utf-8")
        for name in ("Watchdog", "DailyTestAlert", "MailFailing", "ServerNotReporting"):
            self.assertIn(name, names)
            self.assertIn(name, routes)


if __name__ == "__main__":
    unittest.main()
