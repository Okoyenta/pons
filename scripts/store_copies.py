#!/usr/bin/env python3
"""Say whether a database has a copy from today (UTC) in its backup store (spec 006, contracts/deploy.md
"database-remove"). From the runner, with the store key read from the vault inside this process. Lists object names
only: it never reads a copy, and never prints a key.

usage: scripts/store_copies.py <environment> <engine> <database>
needs: OCI_CONFIG_FILE, the cloud settings scripts/run-playbook.sh writes

The store is `ai-backups-<environment>`, its key `pons-r2-backup-<environment>` (spec 005). A copy counts when both its
dump and its manifest are there, as pons-backup names them: <engine>/<database>/<YYYYMMDDTHHMMSSZ>.sql.zst and .json.
Prints the newest such copy. Exit 0: one from today. 1: none from today, or the store could not be read (the reason,
without a value). 2: wrong usage.
"""

import datetime
import hashlib
import hmac
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import targets
import vault

ENVIRONMENTS = ("prod", "staging")
ENGINES = ("mysql", "postgres")
DATABASE = re.compile(r"[a-z][a-z0-9_]{1,40}")
NAME = re.compile(r"(mysql|postgres)/([a-z0-9_]+)/(\d{8})T\d{6}Z\.(sql\.zst|json)")
S3 = "{http://s3.amazonaws.com/doc/2006-03-01/}"
EMPTY = hashlib.sha256(b"").hexdigest()


def _hmac(key, text):
    return hmac.new(key, text.encode(), hashlib.sha256).digest()


def authorization(method, host, path, query, now, key_id, secret, region="auto"):
    """Signature version 4 headers for a request with no body (AWS's "Signature Calculations")."""
    stamp, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    headers = {"host": host, "x-amz-content-sha256": EMPTY, "x-amz-date": stamp}
    canonical_query = "&".join(
        f"{urllib.parse.quote(k, safe='-_.~')}={urllib.parse.quote(v, safe='-_.~')}" for k, v in sorted(query.items())
    )
    signed = ";".join(headers)
    canonical = "\n".join(
        [method, urllib.parse.quote(path, safe="/-_.~"), canonical_query]
        + [f"{name}:{value}" for name, value in headers.items()]
        + ["", signed, EMPTY]
    )
    scope = f"{day}/{region}/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    key = _hmac(_hmac(_hmac(_hmac(f"AWS4{secret}".encode(), day), region), "s3"), "aws4_request")
    signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    headers["authorization"] = (
        f"AWS4-HMAC-SHA256 Credential={key_id}/{scope}, SignedHeaders={signed}, Signature={signature}"
    )
    return headers


def list_names(store, prefix, opener=urllib.request.urlopen, clock=None):
    """Every object name under prefix in the store's bucket, following continuation tokens."""
    endpoint = urllib.parse.urlsplit(store["endpoint"])
    names, token = [], None
    while True:
        query = {"list-type": "2", "prefix": prefix}
        if token:
            query["continuation-token"] = token
        now = (clock or (lambda: datetime.datetime.now(datetime.UTC)))()
        path = f"/{store['bucket']}"
        headers = authorization(
            "GET", endpoint.netloc, path, query, now, store["access_key_id"], store["secret_access_key"]
        )
        url = f"https://{endpoint.netloc}{path}?{urllib.parse.urlencode(sorted(query.items()))}"
        with opener(urllib.request.Request(url, headers=headers), timeout=30) as answer:
            tree = ET.fromstring(answer.read())  # noqa: S314 - the store's own answer
        names += [element.text for element in tree.iter(f"{S3}Key")]
        if tree.findtext(f"{S3}IsTruncated") != "true":
            return names
        token = tree.findtext(f"{S3}NextContinuationToken")


def newest_today(names, engine, database, today):
    """The newest complete copy (dump and manifest) of the database taken today, or None."""
    dumps, manifests = {}, set()
    for name in names:
        found = NAME.fullmatch(name)
        if not found or found[1] != engine or found[2] != database or found[3] != today:
            continue
        base = name.rsplit(".sql.zst", 1)[0] if found[4] == "sql.zst" else name.rsplit(".json", 1)[0]
        if found[4] == "json":
            manifests.add(base)
        else:
            dumps[base] = name
    complete = sorted(base for base in dumps if base in manifests)
    return dumps[complete[-1]] if complete else None


def main(arguments, client=vault.secrets_client, opener=urllib.request.urlopen, clock=None):
    if (
        len(arguments) != 3
        or arguments[0] not in ENVIRONMENTS
        or arguments[1] not in ENGINES
        or not DATABASE.fullmatch(arguments[2])
    ):
        print(__doc__, file=sys.stderr)
        return 2
    environment, engine, database = arguments
    now = (clock or (lambda: datetime.datetime.now(datetime.UTC)))()
    secret = f"pons-r2-backup-{environment}"
    try:
        store = vault.read(client(), secret, targets.server_set(environment))
        for field in ("endpoint", "bucket", "access_key_id", "secret_access_key"):
            if not isinstance(store.get(field), str) or not store[field]:
                print(f"{secret} has no {field}; values are not shown", file=sys.stderr)
                return 1
        if store["bucket"] != f"ai-backups-{environment}" or not store["endpoint"].startswith("https://"):
            print(f"{secret} names another store than ai-backups-{environment}", file=sys.stderr)
            return 1
        names = list_names(store, f"{engine}/{database}/", opener, lambda: now)
    except vault.VaultError as error:
        print(error, file=sys.stderr)
        return 1
    except Exception as error:  # noqa: BLE001 - the cloud's text may hold a request; say its kind and status only
        print(f"{secret}: the store could not be listed ({vault.status(error)})", file=sys.stderr)
        return 1
    copy = newest_today(names, engine, database, now.strftime("%Y%m%d"))
    if copy is None:
        print(f"{database}: no complete copy from today ({now:%Y-%m-%d} UTC) in ai-backups-{environment}")
        return 1
    print(f"{database}: {copy}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
