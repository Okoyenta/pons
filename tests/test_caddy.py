"""roles/caddy: the environments' route files are imported, and the role never manages them (spec 006, research.md R6).
No real server: the template is rendered with the role's own settings."""

import unittest
from pathlib import Path

import jinja2
import yaml

ROOT = Path(__file__).resolve().parent.parent
ROLE = ROOT / "roles/caddy"
IMPORT = "import /etc/caddy/sites/*.caddy"


def rendered():
    settings = yaml.safe_load((ROLE / "defaults/main.yml").read_text(encoding="utf-8"))
    source = (ROLE / "templates/Caddyfile.j2").read_text(encoding="utf-8")
    return jinja2.Template(source, keep_trailing_newline=True).render(**settings)


def tasks():
    return yaml.safe_load((ROLE / "tasks/main.yml").read_text(encoding="utf-8"))


class Caddyfile(unittest.TestCase):
    def test_the_environments_routes_are_imported_once(self):
        self.assertEqual(rendered().count(IMPORT), 1)

    def test_the_import_is_its_own_top_level_line(self):
        # Inside a site block it would add routes to that site only.
        lines = rendered().splitlines()
        self.assertIn(IMPORT, lines)
        before = lines[: lines.index(IMPORT)]
        self.assertEqual(sum(line.count("{") - line.count("}") for line in before), 0)

    def test_the_holding_page_and_the_catch_all_stay(self):
        text = rendered()
        self.assertIn("http://appliedintelligent.com,", text)
        self.assertIn("http://staging.appliedintelligent.com {", text)
        self.assertLess(text.index(IMPORT), text.index("http:// {"))

    def test_an_unknown_name_gets_a_page_that_names_nobody(self):
        # Spec 009, FR-026.
        last = rendered().split("\nhttp:// {", 1)[1]
        self.assertRegex(last, r"\n\t\tHTML 404\n\}\s*$")
        self.assertIn("There is no website at this address.", last)
        self.assertNotRegex(last.lower(), r"pons|applied|caddy|{{")
        page = last.split("<<HTML\n", 1)[1].split("\t\tHTML 404", 1)[0]
        # Caddy refuses a page whose lines are indented less than its end mark.
        self.assertTrue(all(line.startswith("\t\t") for line in page.splitlines()))


class Folder(unittest.TestCase):
    def test_waiting_visitors_move_to_the_new_port_when_it_reloads(self):
        tasks = yaml.safe_load((ROLE / "tasks/main.yml").read_text(encoding="utf-8"))
        written = next(task for task in tasks if task.get("register") == "caddy_sysctl")["ansible.builtin.copy"]
        self.assertIn("net.ipv4.tcp_migrate_req = 1\n", written["content"])
        used = next(task for task in tasks if "caddy_sysctl" in str(task.get("when")))
        self.assertEqual(used["ansible.builtin.command"]["argv"], ["sysctl", "--load", written["dest"]])

    def test_the_folder_is_made_before_the_caddyfile_is_checked(self):
        names = [task["name"] for task in tasks()]
        folder = names.index("Make the folder for each environment's routes")
        self.assertLess(folder, names.index("Set which names Caddy answers"))
        task = tasks()[folder]["ansible.builtin.file"]
        made = (task["path"], task["state"], task["owner"], task["mode"])
        self.assertEqual(made, ("/etc/caddy/sites", "directory", "root", "0755"))

    def test_the_role_never_writes_or_removes_a_route_file(self):
        text = (ROLE / "tasks/main.yml").read_text(encoding="utf-8")
        self.assertEqual(text.count("/etc/caddy/sites"), 1)
        self.assertNotIn("state: absent", text)


if __name__ == "__main__":
    unittest.main()
