"""Alertmanager must never write the heartbeat address, the mail password or the owner's address into its log,
which the monitoring itself collects (spec 003, research.md R8, SC-005).

Runs the pinned alertmanager binary with made-up values, makes both the heartbeat and a mail fail, and reads what it
printed. Needs alertmanager (scripts/install-tools.sh checks); skips without it."""

import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from alertmanager_config import MADE_UP, ROOT, render

ALERTMANAGER = shutil.which("alertmanager")
SECRETS = ("made-up-heartbeat-marker", "made-up-password", "owner@example.invalid", "made-up-user")


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@unittest.skipUnless(ALERTMANAGER, "alertmanager is not installed: scripts/install-tools.sh checks")
class LogSafety(unittest.TestCase):
    def test_failed_sends_do_not_reveal_secrets(self):
        port = free_port()  # Nothing listens there: every send is refused at once.
        mail = MADE_UP["monitoring_mail"] | {"port": port}
        heartbeat = {"url": f"http://127.0.0.1:{port}/made-up-heartbeat-marker"}
        with tempfile.TemporaryDirectory() as folder:
            config = render(monitoring_mail=mail, monitoring_heartbeat=heartbeat)
            template = ROOT / "roles/monitoring/files/mail.tmpl"
            config = config.replace("/etc/alertmanager/mail.tmpl", template.as_posix())
            (Path(folder) / "alertmanager.yml").write_text(config, encoding="utf-8")
            web = free_port()
            log = Path(folder) / "alertmanager.log"
            with log.open("w", encoding="utf-8") as sink:
                process = subprocess.Popen(
                    [
                        ALERTMANAGER,
                        f"--config.file={Path(folder) / 'alertmanager.yml'}",
                        f"--storage.path={folder}",
                        f"--web.listen-address=127.0.0.1:{web}",
                        "--cluster.listen-address=",
                        "--log.level=debug",
                    ],
                    stdout=sink,
                    stderr=subprocess.STDOUT,
                )
                try:
                    self.send_alerts(web)
                    time.sleep(10)
                finally:
                    process.terminate()
                    process.wait(timeout=30)
            output = log.read_text(encoding="utf-8")
        failures = [line for line in output.splitlines() if "failed" in line.lower() and "notify" in line.lower()]
        self.assertTrue(
            any("webhook" in line for line in failures), "the heartbeat never failed, so nothing was proved"
        )
        self.assertTrue(any("email" in line for line in failures), "no mail failed, so nothing was proved")
        for secret in SECRETS:
            self.assertNotIn(secret, output)

    def send_alerts(self, port):
        now = datetime.now(UTC)
        alerts = [
            {
                "labels": {"alertname": name, "severity": "warning"},
                "startsAt": now.isoformat(),
                "endsAt": (now + timedelta(minutes=5)).isoformat(),
            }
            for name in ("Watchdog", "TestAlert")
        ]
        for _ in range(50):
            try:
                request = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/v2/alerts",
                    data=json.dumps(alerts).encode(),
                    headers={"Content-Type": "application/json"},
                )
                urllib.request.urlopen(request, timeout=5).close()
                return
            except OSError:
                time.sleep(0.2)
        self.fail("alertmanager did not start")


if __name__ == "__main__":
    unittest.main()
