"""playbooks/connect.yml when something is wrong, with a stand-in gateway and no real server.

In every case `prod-app` is broken and `prod-workers` is healthy, so each test also shows that one broken
server does not hide the other.
"""

import http.server
import json
import os
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN = {"TUNNEL_SERVICE_TOKEN_ID": "made-up-id", "TUNNEL_SERVICE_TOKEN_SECRET": "made-up-secret"}


@unittest.skipIf(sys.platform == "win32", "Ansible does not run on Windows")
class Connect(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.certificate, cls.key = Path(cls.folder.name) / "cert.pem", Path(cls.folder.name) / "key.pem"
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=localhost"]
            + ["-addext", "subjectAltName=DNS:localhost", "-keyout", str(cls.key), "-out", str(cls.certificate)],
            check=True,
            capture_output=True,
        )

    def gateway(self, status):
        """Start a gateway that always gives this status. Return its address."""
        seen = self.seen

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.headers["CF-Access-Client-Id"], self.headers["CF-Access-Client-Secret"]))
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", "https://localhost:1/login")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *_):
                pass

        server = http.server.ThreadingHTTPServer(("localhost", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.certificate, self.key)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"localhost:{server.server_address[1]}"

    def connect(self, gateway=200, login=True):
        """Run the playbook with this answer and login for prod-app. Return (exit code, output)."""
        self.seen = []
        app = {"ansible_host": self.gateway(gateway) if gateway else "localhost:1", "ansible_connection": "local"}
        if not login:
            app |= {"ansible_connection": "ssh", "ansible_ssh_common_args": "-F /dev/null -o ProxyCommand=false"}
        workers = {"ansible_host": self.gateway(200), "ansible_connection": "local"}
        servers = {
            "env_prod": {"hosts": {"prod-app": app, "prod-workers": workers}},
            "role_app": {"hosts": {"prod-app": {}}},
            "role_workers": {"hosts": {"prod-workers": {}}},
        }
        variables = {"ansible_python_interpreter": sys.executable}
        with tempfile.TemporaryDirectory() as folder:
            inventory = Path(folder) / "list.yml"
            inventory.write_text(json.dumps({"all": {"vars": variables, "children": servers}}))
            result = subprocess.run(
                ["ansible-playbook", "-i", str(inventory), "-e", "target=prod", "playbooks/connect.yml"],
                capture_output=True,
                text=True,
                cwd=ROOT,
                env=os.environ | TOKEN | {"ANSIBLE_NOCOLOR": "1", "SSL_CERT_FILE": str(self.certificate)},
            )
        output = " ".join((result.stdout + result.stderr).split())
        for value in TOKEN.values():
            self.assertNotIn(value, output)
        self.assertIn("reached prod-workers:", output)
        return result.returncode, output

    def assert_stops(self, message, **broken):
        code, output = self.connect(**broken)
        self.assertNotEqual(code, 0, output)
        self.assertIn(message, output)
        self.assertNotIn("reached prod-app:", output)
        return output

    def test_both_healthy(self):
        code, output = self.connect()
        self.assertEqual(code, 0, output)
        self.assertIn("reached prod-app:", output)
        self.assertEqual(self.seen, [tuple(TOKEN.values())] * 2)
        for about in ("listening:", "memory in MB:", "tunnel software:"):
            self.assertIn(about, output)
        self.assertNotRegex(output, r"changed=[1-9]")

    def test_token_refused(self):
        for status in (302, 401, 403):
            with self.subTest(status=status):
                self.assert_stops(f"gateway: token refused for prod-app (HTTP {status})", gateway=status)

    def test_tunnel_down(self):
        self.assert_stops("gateway: tunnel down for prod-app (HTTP 530)", gateway=530)

    def test_login_failed(self):
        output = self.assert_stops("login: prod-app did not accept the connection.", login=False)
        self.assertIn("The gateway answered HTTP 200", output)

    def test_gateway_gives_no_answer(self):
        output = self.assert_stops("prod-app", gateway=None, login=False)
        self.assertIn("gateway: no answer for prod-app", output)


@unittest.skipIf(sys.platform == "win32", "Ansible does not run on Windows")
class DatabasesUnreachable(unittest.TestCase):
    """The last play of connect.yml (spec 004): from dev or uat, a database that answers fails the run."""

    def run_play(self, target, mysql_port):
        import socket

        import yaml

        plays = yaml.safe_load((ROOT / "playbooks/connect.yml").read_text(encoding="utf-8"))
        play = next(p for p in plays if p["name"] == "Prove the databases cannot be reached from here")
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        self.addCleanup(listener.close)
        open_port = listener.getsockname()[1]
        variables = {
            "ansible_connection": "local",
            "ansible_python_interpreter": sys.executable,
            "mysql_address": "127.0.0.1",
            "mysql_port": open_port if mysql_port == "open" else 9,
            # TEST-NET-1: nothing answers there.
            "prod_private_addresses": {"workers": "192.0.2.1"},
        }
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "play.yml").write_text(json.dumps([play]))
            (Path(folder) / "list.yml").write_text(json.dumps({"all": {"hosts": {"server": variables}}}))
            result = subprocess.run(
                ["ansible-playbook", "-i", "list.yml", "-e", f"target={target}", "play.yml"],
                capture_output=True,
                text=True,
                cwd=folder,
                env=os.environ | {"ANSIBLE_NOCOLOR": "1"},
            )
        return result.returncode, " ".join((result.stdout + result.stderr).split())

    def test_no_answer_passes(self):
        code, output = self.run_play("dev", "closed")
        self.assertEqual(code, 0, output)
        self.assertIn("no answer within 10 seconds", output)

    def test_an_answer_fails(self):
        code, output = self.run_play("uat", "open")
        self.assertNotEqual(code, 0, output)
        self.assertIn("managed MySQL answered from server", output)

    def test_other_targets_skip_it(self):
        code, output = self.run_play("prod", "open")
        self.assertEqual(code, 0, output)
        self.assertNotIn("answered", output)


if __name__ == "__main__":
    unittest.main()
