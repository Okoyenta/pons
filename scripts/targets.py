#!/usr/bin/env python3
"""Look up a target in inventory/group_vars/all.yml.

usage: scripts/targets.py <target>     prints the name of its server set: prod, uat or dev
"""

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def settings(root=ROOT):
    return yaml.safe_load((root / "inventory/group_vars/all.yml").read_text(encoding="utf-8"))


def server_set(target, root=ROOT):
    """Return the server set's name, or None for an unknown target."""
    return settings(root)["targets"].get(target)


def vault_id(name, root=ROOT):
    return settings(root)["server_sets"][name]["vault_id"]


def compartment_id(name, root=ROOT):
    inventory = yaml.safe_load((root / f"inventory/{name}.oci.yml").read_text(encoding="utf-8"))
    return inventory["compartments"][0]["compartment_ocid"]


if __name__ == "__main__":
    found = server_set(sys.argv[1]) if len(sys.argv) == 2 else None
    if found is None:
        print(f"unknown target; use one of: {', '.join(settings()['targets'])}", file=sys.stderr)
        sys.exit(2)
    print(found)
