"""Dashboards are files, loaded at start and never saved from the web interface (spec 003, data-model.md Dashboard)."""

import json
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FILES = ROOT / "roles/monitoring/files"
UIDS = {"overview", "containers", "logs", "monitoring", "databases"}
SOURCES = {"prometheus", "loki", "alertmanager"}
# Dashboards whose data carries the env label must let the reader narrow by it.
WITH_ENV = {"overview", "containers", "logs"}


def dashboards():
    for path in sorted((FILES / "dashboards").glob("*.json")):
        yield path, json.loads(path.read_text(encoding="utf-8"))


def sources(node):
    if isinstance(node, dict):
        if isinstance(node.get("datasource"), dict):
            yield node["datasource"].get("uid")
        for value in node.values():
            yield from sources(value)
    elif isinstance(node, list):
        for value in node:
            yield from sources(value)


class Dashboards(unittest.TestCase):
    def test_the_dashboards(self):
        found = {}
        for path, board in dashboards():
            with self.subTest(file=path.name):
                self.assertNotIn("id", board)
                self.assertEqual(path.stem, board["uid"])
                self.assertIs(board["editable"], False)
                found[board["uid"]] = board
        self.assertEqual(set(found), UIDS)

    def test_data_sources_by_fixed_id(self):
        provisioned = yaml.safe_load((FILES / "provisioning/datasources/datasources.yml").read_text(encoding="utf-8"))
        self.assertEqual({source["uid"] for source in provisioned["datasources"]}, SOURCES)
        for path, board in dashboards():
            with self.subTest(file=path.name):
                self.assertLessEqual(set(sources(board)), SOURCES)

    def test_narrowed_by_environment(self):
        for path, board in dashboards():
            names = {variable["name"] for variable in board["templating"]["list"]}
            if board["uid"] in WITH_ENV:
                with self.subTest(file=path.name):
                    self.assertIn("env", names)

    def test_logs_searchable_by_server_environment_and_service(self):
        board = json.loads((FILES / "dashboards/logs.json").read_text(encoding="utf-8"))
        names = {variable["name"] for variable in board["templating"]["list"]}
        self.assertLessEqual({"server", "env", "service"}, names)
        lines = next(panel for panel in board["panels"] if panel["type"] == "logs")
        self.assertIn('service=~"$service"', lines["targets"][0]["expr"])

    def test_overview_shows_the_monitorings_own_health(self):
        board = json.loads((FILES / "dashboards/overview.json").read_text(encoding="utf-8"))
        queries = " ".join(target["expr"] for panel in board["panels"] for target in panel["targets"])
        for needed in (
            'job=~"prometheus|alertmanager|loki|grafana|alloy|host"',
            "alertmanager_notifications_failed_total",
        ):
            self.assertIn(needed, queries)

    def test_not_saved_from_the_web_interface(self):
        provider = yaml.safe_load((FILES / "provisioning/dashboards/dashboards.yml").read_text(encoding="utf-8"))
        for entry in provider["providers"]:
            self.assertIs(entry["allowUiUpdates"], False)
            self.assertIs(entry["disableDeletion"], True)

    def test_every_panel_has_a_query(self):
        for path, board in dashboards():
            for panel in board["panels"]:
                with self.subTest(file=path.name, panel=panel["title"]):
                    self.assertTrue(all(target.get("expr") for target in panel["targets"]))


if __name__ == "__main__":
    unittest.main()
