"""Read one secret by name from a server set's vault. Shared by read_access_token.py and read_secret.py.

Messages of VaultError are safe to print. Cloud errors pass through: callers print their status, never their text.
"""

import base64
import json
import os
import traceback

import targets


class VaultError(Exception):
    """The message is safe to print."""


def secrets_client():
    # Here, so that the tests need no cloud library. By name: run from Ansible, `import oci` alone did not load
    # oci.secrets (AttributeError, first monitoring run of spec 003).
    import oci.config
    import oci.secrets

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
    """What may be said about a cloud error: its status, or its kind and where it happened.

    Never the error's text, which may quote a value. A missing attribute's name and the code's file, line and
    function are safe, and say what went wrong.
    """
    found = getattr(error, "status", None)
    if found:
        return found
    said = type(error).__name__
    if isinstance(error, AttributeError) and error.name:
        said += f" {error.name}"
    frames = traceback.extract_tb(error.__traceback__)
    if frames:
        last = frames[-1]
        said += f" at {os.path.basename(last.filename)}:{last.lineno} in {last.name}"
    return said
