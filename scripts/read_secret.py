#!/usr/bin/env python3
"""Print one pons-* secret of a target's vault, as JSON, on standard output.

usage: scripts/read_secret.py <target> <secret-name>
needs: OCI_CONFIG_FILE, the cloud settings scripts/run-playbook.sh writes

For playbooks: call it from a task with no_log, which keeps the output out of the log (spec 003, contracts/workflow.md).
It writes no file, and its errors name the secret and the cloud's status, never a value.
Exit 1: it could not be read. 2: wrong usage.
"""

import json
import re
import sys

import targets
import vault

NAME = re.compile(r"pons-[a-z0-9-]+")


def main(arguments, client=vault.secrets_client, root=targets.ROOT):
    server_set = targets.server_set(arguments[0], root) if len(arguments) == 2 else None
    if server_set is None or not NAME.fullmatch(arguments[1]):
        print(__doc__, file=sys.stderr)
        return 2
    target, name = arguments
    try:
        value = vault.read(client(), name, server_set, root)
    except vault.VaultError as error:
        print(f"vault: {error}", file=sys.stderr)
        return 1
    except Exception as error:  # noqa: BLE001 - any cloud error; its text is dropped, its kind is enough
        print(f"vault: could not read {name} for {target} ({vault.status(error)})", file=sys.stderr)
        return 1
    print(json.dumps(value))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
