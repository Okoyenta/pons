#!/usr/bin/env python3
"""Read a target's gateway token (pons-access-ci) from its vault into a file only this user can read.

usage: scripts/read_access_token.py <target> <file>
needs: OCI_CONFIG_FILE, the cloud settings scripts/run-playbook.sh writes

On GitHub both values are hidden from the log before anything else happens: GitHub hides only the secrets
it stores, and this one is read during the run. The file holds the id, then the secret, one per line.
Exit 1: it could not be read. 2: wrong usage.
"""

import os
import re
import sys

import targets
import vault

SECRET_NAME = "pons-access-ci"  # noqa: S105 - the name, not the secret
SAFE = re.compile(r"[A-Za-z0-9._-]+")


class TokenError(Exception):
    """The message is safe to print."""


def secrets_client():
    return vault.secrets_client()


def fetch(client, server_set, root=targets.ROOT):
    """Return (id, secret), already hidden from GitHub's log. Cloud errors pass through."""
    try:
        token = vault.read(client, SECRET_NAME, server_set, root)
        values = (token["client_id"], token["client_secret"])
    except (vault.VaultError, KeyError):
        raise TokenError(f"{SECRET_NAME} does not hold client_id and client_secret") from None
    if not all(isinstance(value, str) and SAFE.fullmatch(value) for value in values):
        raise TokenError(f"{SECRET_NAME} holds a value with unexpected characters")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        for value in values:
            print(f"::add-mask::{value}", flush=True)
    return values


def main(arguments, client=secrets_client, root=targets.ROOT):
    name = targets.server_set(arguments[0], root) if len(arguments) == 2 else None
    if name is None:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        values = fetch(client(), name, root)
    except TokenError as error:
        print(f"gateway: {error}", file=sys.stderr)
        return 1
    except Exception as error:  # noqa: BLE001 - any cloud error; its text is dropped, its kind is enough
        print(f"gateway: could not read {SECRET_NAME} for {arguments[0]} ({vault.status(error)})", file=sys.stderr)
        return 1
    descriptor = os.open(arguments[1], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", newline="\n") as file:
        file.write("\n".join(values) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
