"""Read one secret by name from a server set's vault. Shared by read_access_token.py and read_secret.py.

Messages of VaultError are safe to print. Cloud errors pass through: callers print their status, never their text.
"""

import base64
import json
import os

import targets


class VaultError(Exception):
    """The message is safe to print."""


def secrets_client():
    import oci  # Here, so that the tests need no cloud library.

    return oci.secrets.SecretsClient(oci.config.from_file(os.environ["OCI_CONFIG_FILE"]))


def read(client, name, server_set, root=targets.ROOT):
    """Return the secret's JSON object. Its value never appears in an error."""
    bundle = client.get_secret_bundle_by_name(secret_name=name, vault_id=targets.vault_id(server_set, root)).data
    try:
        value = json.loads(base64.b64decode(bundle.secret_bundle_content.content))
    except (ValueError, TypeError):
        raise VaultError(f"{name} does not hold JSON") from None
    if not isinstance(value, dict):
        raise VaultError(f"{name} does not hold a JSON object")
    return value


def status(error):
    """What may be said about a cloud error: its status or its kind."""
    return getattr(error, "status", None) or type(error).__name__
