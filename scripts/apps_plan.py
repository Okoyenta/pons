#!/usr/bin/env python3
"""What one environment's deploy runs, from its configuration and version file (spec 006, data-model.md "App
configuration" Derived, research.md R4). Reads no secret: the deploy adds those on the runner.

usage: scripts/apps_plan.py <staging|prod> [folder]
       scripts/apps_plan.py --summary <staging|prod> [folder]   a Markdown table for a run's summary

Prints JSON: the project, its network and folder, the registry's host; each container with its server, image name and
digest, ports, limits and
plain environment (APP_ENV, PORT, LOG_LEVEL, settings), the secrets it needs by name; the migrations; the routes of the
proxy. The registry's path (<namespace>/fabrica/) is not in the repository: the deploy reads it from pons-registry-fetch's
repository_prefix and never shows it. Exit 0: printed. 1: the files are not valid (scripts/versions.py says why). 2: wrong usage.
"""

import json
import sys
from pathlib import Path

import versions
import yaml

DOMAIN = "appliedintelligent.com"
DEFAULT_WAIT = 300


def host_name(app, environment):
    """The API's address: <app>-api.<domain> in prod, <app>-api-staging.<domain> in staging (data-model.md)."""
    return f"{app}-api.{DOMAIN}" if environment == "prod" else f"{app}-api-{environment}.{DOMAIN}"


def registry_host(root):
    settings = yaml.safe_load((Path(root) / versions.REGISTRY_FILE).read_text(encoding="utf-8")) or {}
    return settings.get("registry_host")


def plan(root, environment):
    """The environment's plan, or raises ValueError with the faults."""
    faults = versions.schema_faults(root)
    if faults:
        raise ValueError("\n".join(faults))
    config = versions.read(root, versions.config_file(environment))["apps"]
    images = versions.read(root, versions.versions_file(environment))["images"]
    host = registry_host(root)
    if images and not host:
        raise ValueError(f"{versions.REGISTRY_FILE}: registry_host: missing, and {environment} names images")

    project = f"ai-{environment}"
    containers, migrations, routes = [], [], []
    for app, fields in sorted(config.items()):
        settings = {name: str(value) for name, value in (fields.get("settings") or {}).items()}
        first = None
        for name, spec in sorted(fields["containers"].items()):
            service = f"{app}-{name}"
            first = first or {"service": service, "server": spec["server"]}
            port = spec.get("port") or spec.get("metrics_port")
            plain = {"APP_ENV": environment, "LOG_LEVEL": "info", **settings}
            if port:
                plain["PORT"] = str(port)
            containers.append(
                {
                    "service": service,
                    "app": app,
                    "server": spec["server"],
                    "image": spec["image"],
                    "digest": images[spec["image"]]["digest"],
                    "version": str(images[spec["image"]]["version"]),
                    "command": spec.get("command"),
                    "port": spec.get("port"),
                    "host_port": spec.get("host_port"),
                    "memory": spec["memory"],
                    "health": spec.get("health"),
                    "metrics_port": spec.get("metrics_port"),
                    "wait": spec.get("wait", DEFAULT_WAIT),
                    "env": dict(sorted(plain.items())),
                    "database": fields.get("database"),
                    # Spec 007: the name whose cache login the deploy gives this container.
                    "cache": fields.get("cache"),
                    "secrets": sorted(fields.get("secrets") or []),
                }
            )
            if name == "api":
                routes.append({"host": host_name(app, environment), "host_port": spec["host_port"], "service": service})
        if fields.get("migrate"):
            migrate = fields["migrate"]
            migrations.append(
                {
                    "app": app,
                    "image": migrate["image"],
                    "digest": images[migrate["image"]]["digest"],
                    "command": migrate["command"],
                    # On the server of the app's first container, with that container's environment file.
                    "server": first["server"],
                    "service": first["service"],
                }
            )
    return {
        "environment": environment,
        "project": project,
        "network": project,
        "folder": f"/srv/pons/{project}",
        "registry_host": host,
        "containers": containers,
        "migrations": migrations,
        "routes": routes,
        "images": sorted({f"{container['image']}@{container['digest']}" for container in containers}),
    }


def summary(result):
    """Each container's server, version and short digest: what the run deploys. No setting, no secret."""
    if not result["containers"]:
        return f"No app in {result['environment']}: the deploy removes any that ran."
    lines = ["| Container | Server | Version | Digest |", "|---|---|---|---|"]
    for container in result["containers"]:
        lines.append(
            f"| {container['service']} | {container['server']} | {container['version']} | `{container['digest'][:19]}` |"
        )
    return "\n".join(lines)


def main(arguments):
    show_summary = arguments[:1] == ["--summary"]
    arguments = arguments[1:] if show_summary else arguments
    if not arguments or arguments[0] not in versions.ENVIRONMENTS or len(arguments) > 2:
        print(__doc__, file=sys.stderr)
        return 2
    root = Path(arguments[1]) if len(arguments) > 1 else Path(__file__).resolve().parent.parent
    try:
        result = plan(root, arguments[0])
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    print(summary(result) if show_summary else json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
