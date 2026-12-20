"""Render roles/monitoring/templates/alertmanager.yml.j2 with made-up values, for the Alertmanager tests."""

import json
from pathlib import Path

import jinja2

ROOT = Path(__file__).resolve().parent.parent
MADE_UP = {
    "monitoring_mail": {
        "host": "127.0.0.1",
        "port": 9,
        "username": "made-up-user",
        "password": 'made-up-password-"quoted"\\',
        "from": "monitoring@example.invalid",
    },
    "monitoring_owner": {"alert_mail_to": "owner@example.invalid"},
    "monitoring_heartbeat": {"url": "http://127.0.0.1:9/made-up-heartbeat-marker"},
    "monitoring_drill": "none",
}


def render(**changes):
    environment = jinja2.Environment(
        loader=jinja2.FileSystemLoader(ROOT / "roles/monitoring/templates"),
        trim_blocks=True,
        undefined=jinja2.StrictUndefined,
    )
    environment.filters["to_json"] = json.dumps
    return environment.get_template("alertmanager.yml.j2").render(MADE_UP | changes)
