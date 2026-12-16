"""scripts/read_access_token.py with a fake cloud."""

import base64
import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import read_access_token

ID, SECRET = "made-up-id.access", "made-up-secret"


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


class ReadAccessToken(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "inventory/group_vars").mkdir(parents=True)
        (self.root / "inventory/group_vars/all.yml").write_text(
            "targets: {staging: prod, dev: dev}\n"
            "server_sets: {prod: {vault_id: prod-vault}, dev: {vault_id: dev-vault}}\n"
        )
        self.file = self.root / "token"

    def run_script(self, *arguments, client, on_github="true"):
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.dict(os.environ, {"GITHUB_ACTIONS": on_github}),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            code = read_access_token.main(list(arguments), client=lambda: client, root=self.root)
        return code, out.getvalue(), err.getvalue()

    def good(self):
        return FakeClient(json.dumps({"client_id": ID, "client_secret": SECRET}))

    def test_masks_then_writes(self):
        client = self.good()
        code, out, err = self.run_script("staging", str(self.file), client=client)
        self.assertEqual(code, 0)
        self.assertEqual(client.asked, ("pons-access-ci", "prod-vault"))
        self.assertEqual(out, f"::add-mask::{ID}\n::add-mask::{SECRET}\n")
        self.assertEqual(err, "")
        self.assertEqual(self.file.read_text(), f"{ID}\n{SECRET}\n")
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)

    def test_prints_nothing_outside_github(self):
        code, out, err = self.run_script("dev", str(self.file), client=self.good(), on_github="")
        self.assertEqual((code, out, err), (0, "", ""))

    def test_masked_before_a_failing_write(self):
        self.file.write_text("already here")
        out = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}),
            contextlib.redirect_stdout(out),
            self.assertRaises(FileExistsError),
        ):
            read_access_token.main(["dev", str(self.file)], client=self.good, root=self.root)
        self.assertIn(f"::add-mask::{SECRET}", out.getvalue())

    def test_unknown_target(self):
        code, _, _ = self.run_script("nowhere", str(self.file), client=self.good())
        self.assertEqual(code, 2)
        self.assertFalse(self.file.exists())

    def test_cloud_error(self):
        code, _, err = self.run_script("dev", str(self.file), client=FakeClient(error=CloudError("details")))
        self.assertEqual(code, 1)
        self.assertIn("could not read pons-access-ci for dev (404)", err)
        self.assertNotIn("details", err)

    def test_unexpected_content_is_not_printed(self):
        for content in (
            SECRET,
            json.dumps({"client_id": ID}),
            json.dumps({"client_id": ID, "client_secret": f"{SECRET}\nx"}),
        ):
            code, out, err = self.run_script("dev", str(self.file), client=FakeClient(content))
            self.assertEqual(code, 1)
            self.assertNotIn(SECRET, out + err)


if __name__ == "__main__":
    unittest.main()
