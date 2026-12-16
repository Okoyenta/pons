#!/usr/bin/env python3
"""Prove that the uat and dev credentials open nothing in production (spec 001, research.md R8).

usage: scripts/refusals.py
needs: the uat GitHub environment's secrets, as variables of the same names

Only a real refusal counts: a timeout, a broken credential or an outage fails the proof. Each kind of
attempt has a control that must succeed, so a credential that opens nothing at all fails too. Changes
nothing and logs in to no server. Exit 0: all as expected. 1: something was not. 2: a missing input.
"""

import os
import sys
import urllib.error
import urllib.request

import read_access_token
import targets

DOMAIN = "appliedintelligent.com"
NAMES = ("OCI_USER_OCID", "OCI_FINGERPRINT", "OCI_TENANCY_OCID", "OCI_REGION", "OCI_PRIVATE_KEY")


def cloud_answer(action):
    """Return "allowed", "refused" or "error: ..." for a call to the cloud."""
    try:
        action()
    except read_access_token.TokenError as error:
        return f"error: {error}"
    except Exception as error:  # noqa: BLE001 - whatever it is, it is reported and never counts as a refusal
        status = getattr(error, "status", None)
        return "refused" if status in (403, 404) else f"error: {status or type(error).__name__}"
    return "allowed"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


def gateway_status(host, token):
    """Return the HTTP status the gateway gives this token, or None when it did not answer."""
    request = urllib.request.Request(
        f"https://{host}.{DOMAIN}/",
        headers={
            "CF-Access-Client-Id": token[0],
            "CF-Access-Client-Secret": token[1],
            "User-Agent": "pons-ci",
        },
    )
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=20) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except OSError:
        return None


def gateway_answer(status):
    if status is None:
        return "error: no answer"
    if status == 403:
        return "refused"
    # 302 sends an unknown token to the login page: a broken token, so it proves nothing.
    return f"error: HTTP {status}" if status in (302, 401) else "allowed"


def prove(read_token, list_servers, ask_gateway):
    """Return [(what, expected, answer)]. The three arguments reach the outside world."""
    rows, tokens = [], {}

    def keep(name):
        tokens[name] = read_token(name)

    for name in ("uat", "dev"):
        rows.append((f"read {name}'s gateway token", "allowed", cloud_answer(lambda n=name: keep(n))))
        rows.append((f"list {name}'s servers", "allowed", cloud_answer(lambda n=name: list_servers(n))))
    rows.append(("read prod's gateway token", "refused", cloud_answer(lambda: read_token("prod"))))
    rows.append(("list prod's servers", "refused", cloud_answer(lambda: list_servers("prod"))))

    for name in ("uat", "dev"):
        for host, expected in ((f"ssh-{name}", "allowed"), ("ssh-app", "refused"), ("ssh-workers", "refused")):
            answer = gateway_answer(ask_gateway(host, tokens[name])) if name in tokens else "error: no token"
            rows.append((f"pass the gateway of {host} with {name}'s token", expected, answer))
    return rows


def main():
    missing = [name for name in NAMES if not os.environ.get(name)]
    if missing:
        print(f"missing: {', '.join(missing)}", file=sys.stderr)
        return 2
    import oci

    config = {
        "user": os.environ["OCI_USER_OCID"],
        "fingerprint": os.environ["OCI_FINGERPRINT"],
        "tenancy": os.environ["OCI_TENANCY_OCID"],
        "region": os.environ["OCI_REGION"],
        "key_content": os.environ["OCI_PRIVATE_KEY"].replace("\r", ""),
    }
    secrets, compute = oci.secrets.SecretsClient(config), oci.core.ComputeClient(config)
    rows = prove(
        read_token=lambda name: read_access_token.fetch(secrets, targets.vault_id(name)),
        list_servers=lambda name: compute.list_instances(targets.compartment_id(name), limit=1),
        ask_gateway=gateway_status,
    )
    print("| With the uat and dev credentials | Expected | Answer | As expected |\n|---|---|---|---|")
    for what, expected, answer in rows:
        print(f"| {what} | {expected} | {answer} | {'yes' if answer == expected else '**NO**'} |")
    return 0 if all(answer == expected for _, expected, answer in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
