"""scripts/store_copies.py: a database's copy from today in its backup store, read from the runner (spec 006,
contracts/deploy.md "database-remove"). No cloud: a fake vault and a fake store."""

import base64
import contextlib
import datetime
import io
import json
import sys
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import store_copies

NOW = datetime.datetime(2026, 12, 26, 9, 30, tzinfo=datetime.UTC)
KEY = "made-up-store-secret"
STORE = {
    "endpoint": "https://account.r2.example.invalid",
    "bucket": "ai-backups-prod",
    "access_key_id": "made-up-key-id",
    "secret_access_key": KEY,
}


class Client:
    def __init__(self, value):
        self.value = value
        self.asked = []

    def get_secret_bundle_by_name(self, secret_name, vault_id):
        self.asked.append(secret_name)
        content = base64.b64encode(json.dumps(self.value).encode()).decode()
        return SimpleNamespace(data=SimpleNamespace(secret_bundle_content=SimpleNamespace(content=content)))


def page(names, next_token=None):
    keys = "".join(f"<Contents><Key>{name}</Key></Contents>" for name in names)
    more = f"<IsTruncated>true</IsTruncated><NextContinuationToken>{next_token}</NextContinuationToken>"
    tail = more if next_token else "<IsTruncated>false</IsTruncated>"
    return (
        f'<?xml version="1.0"?><ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">{keys}{tail}'
        "</ListBucketResult>"
    ).encode()


class Store:
    def __init__(self, *pages):
        self.pages = list(pages)
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        return contextlib.closing(io.BytesIO(self.pages.pop(0)))


def run(arguments, client, store):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = store_copies.main(arguments, client=lambda: client, opener=store, clock=lambda: NOW)
    return code, out.getvalue(), err.getvalue()


class Signing(unittest.TestCase):
    def test_aws_published_example(self):
        # AWS's Signature Version 4 example "GET Bucket (List Objects)".
        headers = store_copies.authorization(
            "GET",
            "examplebucket.s3.amazonaws.com",
            "/",
            {"max-keys": "2", "prefix": "J"},
            datetime.datetime(2013, 5, 24, tzinfo=datetime.UTC),
            "AKIAIOSFODNN7EXAMPLE",
            "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
            region="us-east-1",
        )
        self.assertEqual(
            headers["authorization"],
            "AWS4-HMAC-SHA256 Credential=AKIAIOSFODNN7EXAMPLE/20130524/us-east-1/s3/aws4_request, "
            "SignedHeaders=host;x-amz-content-sha256;x-amz-date, "
            "Signature=34b48302e7b5fa45bde8084f4b7868a86f0a534bc59db6670ed5711ef69dc6f7",
        )


class Copies(unittest.TestCase):
    def test_a_complete_copy_from_today(self):
        names = [
            "mysql/ponstest_prod/20261225T020000Z.sql.zst",
            "mysql/ponstest_prod/20261225T020000Z.json",
            "mysql/ponstest_prod/20261226T020000Z.sql.zst",
            "mysql/ponstest_prod/20261226T020000Z.json",
            "mysql/ponstest_prod/20261226T080000Z.sql.zst",
        ]
        self.assertEqual(
            store_copies.newest_today(names, "mysql", "ponstest_prod", "20261226"),
            "mysql/ponstest_prod/20261226T020000Z.sql.zst",
        )

    def test_yesterdays_or_half_a_copy_is_not_enough(self):
        names = ["mysql/ponstest_prod/20261225T020000Z.sql.zst", "mysql/ponstest_prod/20261225T020000Z.json"]
        self.assertIsNone(store_copies.newest_today(names, "mysql", "ponstest_prod", "20261226"))
        self.assertIsNone(
            store_copies.newest_today(
                ["mysql/ponstest_prod/20261226T020000Z.json"], "mysql", "ponstest_prod", "20261226"
            )
        )

    def test_another_database_does_not_count(self):
        names = ["mysql/ponstest_staging/20261226T020000Z.sql.zst", "mysql/ponstest_staging/20261226T020000Z.json"]
        self.assertIsNone(store_copies.newest_today(names, "mysql", "ponstest_prod", "20261226"))


class Main(unittest.TestCase):
    def test_found(self):
        client = Client(STORE)
        store = Store(
            page(["mysql/ponstest_prod/20261226T020000Z.sql.zst"], next_token="more"),
            page(["mysql/ponstest_prod/20261226T020000Z.json"]),
        )
        code, out, err = run(["prod", "mysql", "ponstest_prod"], client, store)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "ponstest_prod: mysql/ponstest_prod/20261226T020000Z.sql.zst\n")
        self.assertEqual(client.asked, ["pons-r2-backup-prod"])
        first, second = (urllib.parse.urlsplit(request.full_url) for request in store.requests)
        self.assertEqual((first.netloc, first.path), ("account.r2.example.invalid", "/ai-backups-prod"))
        self.assertEqual(urllib.parse.parse_qs(first.query), {"list-type": ["2"], "prefix": ["mysql/ponstest_prod/"]})
        self.assertEqual(urllib.parse.parse_qs(second.query)["continuation-token"], ["more"])
        for request in store.requests:
            self.assertNotIn(KEY, str(request.headers))

    def test_none_today(self):
        code, out, _ = run(["prod", "mysql", "ponstest_prod"], Client(STORE), Store(page([])))
        self.assertEqual(code, 1)
        self.assertIn("no complete copy from today (2026-12-26 UTC)", out)

    def test_another_store_is_refused_without_a_value(self):
        code, out, err = run(["prod", "mysql", "ponstest_prod"], Client({**STORE, "bucket": "elsewhere"}), Store())
        self.assertEqual(code, 1)
        self.assertIn("names another store than ai-backups-prod", err)
        self.assertNotIn(KEY, out + err)

    def test_a_store_error_says_its_status_only(self):
        def refuse(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 403, KEY, {}, None)

        code, out, err = run(["prod", "mysql", "ponstest_prod"], Client(STORE), refuse)
        self.assertEqual(code, 1)
        self.assertIn("could not be listed (403)", err)
        self.assertNotIn(KEY, out + err)

    def test_usage(self):
        for arguments in ([], ["shared", "mysql", "x_prod"], ["prod", "oracle", "x_prod"], ["prod", "mysql", "X;"]):
            with self.subTest(arguments=arguments):
                self.assertEqual(run(arguments, Client(STORE), Store())[0], 2)


if __name__ == "__main__":
    unittest.main()
