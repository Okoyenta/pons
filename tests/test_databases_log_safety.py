"""No password reaches a run's output (spec 004, US2, SC-007). The login checks run on this machine with a made-up
password against databases that are not there, so every task fails the way a wrong password would, and the output
is searched for that password. Skips on Windows, as the other Ansible tests do."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import databases_model

SENTINEL = "SentinelPassword0000000000000000000000AB"
ADMIN_SENTINEL = "SentinelAdmin000000000000000000000000000"


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


@unittest.skipIf(sys.platform == "win32", "Ansible does not run on Windows")
class LogSafety(unittest.TestCase):
    def run_play(self, tasks_file, extra):
        folder = Path(tempfile.mkdtemp())
        model = databases_model.model(["lumen"])
        passwords = {
            f"{login['engine']}/{login['name']}": SENTINEL
            for e in ("mysql", "postgres")
            for login in model[e]["logins"]
        }
        play = [
            {
                "name": "Set up what the role reads from localhost",
                "hosts": "localhost",
                "connection": "local",
                "gather_facts": False,
                "tasks": [
                    {
                        "name": "Facts",
                        "ansible.builtin.set_fact": {
                            "databases_passwords": passwords,
                            "databases_mysql_admin": {"username": "dbadmin", "password": ADMIN_SENTINEL},
                        },
                        "no_log": True,
                    },
                    {"name": "Run", "ansible.builtin.include_tasks": str(ROOT / "roles/databases/tasks" / tasks_file)},
                ],
            }
        ]
        (folder / "play.yml").write_text(json.dumps(play), encoding="utf-8")
        variables = {
            "databases_model": model,
            "databases_targets": ["prod", "staging", "shared"],
            "target": "prod",
            "mysql_address": "127.0.0.1",
            "mysql_port": free_port(),
            "databases_postgres_port": free_port(),
            "databases_mysql_admin_reserve": 10,
            "databases_can_connect": True,
        } | extra
        (folder / "vars.json").write_text(json.dumps(variables), encoding="utf-8")
        result = subprocess.run(
            [
                "ansible-playbook",
                "-i",
                "localhost,",
                "-vvv",
                "-e",
                f"@{folder / 'vars.json'}",
                str(folder / "play.yml"),
            ],
            capture_output=True,
            text=True,
            env=os.environ | {"ANSIBLE_NOCOLOR": "1"},
            check=False,
        )
        return result

    def assert_clean(self, result):
        output = result.stdout + result.stderr
        self.assertNotIn(SENTINEL, output)
        self.assertNotIn(ADMIN_SENTINEL, output)

    def test_failed_login_checks_show_no_password(self):
        result = self.run_play("checks.yml", {})
        self.assertNotEqual(result.returncode, 0, "no database is there, so the check must fail")
        self.assert_clean(result)
        # It did try: the task ran (and failed), it was not skipped.
        self.assertIn("Each MySQL login logs in", result.stdout)

    def test_failed_setup_shows_no_password(self):
        result = self.run_play("mysql.yml", {})
        self.assertNotEqual(result.returncode, 0)
        self.assert_clean(result)


if __name__ == "__main__":
    unittest.main()
