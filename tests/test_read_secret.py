"""scripts/read_secret.py with a fake cloud: the value goes to standard output only, never to an error or a file."""

import base64
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import read_secret

PASSWORD = "made-up-password"  # not a real one


class CloudError(Exception):
    status = 404


class FakeClient:
    def __init__(self, content=None, error=None):
        self.content, self.error, self.asked = content, error, None

    def get_secret_bundle_by_name(self, secret_name, vault_id):
        self.asked = (secret_name, vault_id)
        if self.error:
            raise self.error
        content = SimpleNamespace(content=base64.b64encode(self.content.encode()).decode())
        return SimpleNamespace(data=SimpleNamespace(secret_bundle_content=content))


class ReadSecret(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "inventory/group_vars").mkdir(parents=True)
        (self.root / "inventory/group_vars/all.yml").write_text(
            "targets: {prod: prod, staging: prod}\nserver_sets: {prod: {vault_id: prod-vault}}\n"
        )

    def run_script(self, *arguments, client):
        out, err = io.StringIO(), io.StringIO()
        before = set(os.listdir(self.root))
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = read_secret.main(list(arguments), client=lambda: client, root=self.root)
        self.assertEqual(set(os.listdir(self.root)), before, "it wrote a file")
        return code, out.getvalue(), err.getvalue()

    def test_prints_the_json(self):
        value = {"host": "smtp.example", "password": PASSWORD}
        client = FakeClient(json.dumps(value))
        code, out, err = self.run_script("prod", "pons-alert-mail-smtp", client=client)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out), value)
        self.assertEqual(client.asked, ("pons-alert-mail-smtp", "prod-vault"))

    def test_wrong_usage(self):
        for arguments in ((), ("prod",), ("nowhere", "pons-x"), ("prod", "terra-secret"), ("prod", "pons-x", "y")):
            with self.subTest(arguments=arguments):
                code, out, _ = self.run_script(*arguments, client=FakeClient("{}"))
                self.assertEqual((code, out), (2, ""))

    def test_cloud_error_names_the_secret_and_status_only(self):
        error = CloudError(f"details {PASSWORD}")
        code, out, err = self.run_script("prod", "pons-betterstack-heartbeat", client=FakeClient(error=error))
        self.assertEqual((code, out), (1, ""))
        self.assertIn("vault: could not read pons-betterstack-heartbeat for prod (404)", err)
        self.assertNotIn(PASSWORD, err)

    def test_code_error_says_where_without_its_text(self):
        class Broken(FakeClient):
            def get_secret_bundle_by_name(self, secret_name, vault_id):
                return SimpleNamespace(data=SimpleNamespace(secret_bundle_content=None))

        code, out, err = self.run_script("prod", "pons-x", client=Broken())
        self.assertEqual((code, out), (1, ""))
        self.assertRegex(err, r"\(AttributeError content at vault\.py:\d+ in read\)")

    def test_content_that_is_not_an_object_is_not_printed(self):
        for content in (PASSWORD, json.dumps([PASSWORD]), json.dumps(PASSWORD)):
            with self.subTest(content=content):
                code, out, err = self.run_script("prod", "pons-x", client=FakeClient(content))
                self.assertEqual((code, out), (1, ""))
                self.assertNotIn(PASSWORD, err)


if __name__ == "__main__":
    unittest.main()
