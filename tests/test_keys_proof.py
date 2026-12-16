"""scripts/keys-proof.sh with throwaway keys and its own .sops.yaml."""

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "keys-proof.sh"
ENVIRONMENTS = ("staging", "prod", "shared", "dev")
BASH = shutil.which("bash")


class KeysProof(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.root = Path(cls.folder.name)
        (cls.root / "scripts").mkdir()
        shutil.copy(SCRIPT, cls.root / "scripts")
        cls.private, cls.public = {}, {}
        for name in (*ENVIRONMENTS, "recovery"):
            text = subprocess.run(["age-keygen"], check=True, capture_output=True, text=True).stdout
            cls.private[name] = re.search(r"^AGE-SECRET-KEY-\S+$", text, re.MULTILINE).group()
            cls.public[name] = re.search(r"public key: (\S+)", text).group(1)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def rules(self, extra=None):
        text = "creation_rules:\n"
        for e in ENVIRONMENTS:
            text += f"  - path_regex: ^secrets[/\\\\]{e}\\.sops\\.yaml$\n    age:\n"
            for name in (e, "recovery", *(extra or {}).get(e, ())):
                text += f"      - {self.public[name]}\n"
        (self.root / ".sops.yaml").write_text(text)

    def prove(self, owner, key=None, **settings):
        environment = {k: v for k, v in os.environ.items() if not k.startswith("SOPS_")}
        if key:
            environment["SOPS_AGE_KEY"] = self.private[key]
        result = subprocess.run(
            [BASH, str(self.root / "scripts/keys-proof.sh"), owner],
            capture_output=True,
            text=True,
            env=environment | settings,
        )
        for private in self.private.values():
            self.assertNotIn(private, result.stdout + result.stderr)
        return result.returncode, result.stdout + result.stderr

    def test_each_environment_opens_only_its_own(self):
        self.rules()
        for e in ENVIRONMENTS:
            code, output = self.prove(e, key=e)
            self.assertEqual(code, 0, output)
            self.assertEqual(output.count(", opened"), 1)
            self.assertEqual(output.count(", refused"), 3)

    def test_recovery_from_a_file_opens_all(self):
        self.rules()
        file = self.root / "recovery.txt"
        file.write_text(self.private["recovery"] + "\n")
        code, output = self.prove("recovery", SOPS_AGE_KEY_FILE=str(file))
        self.assertEqual(code, 0, output)
        self.assertEqual(output.count(", opened"), 4)

    def test_wrong_key_stored(self):
        self.rules()
        self.assertEqual(self.prove("prod", key="dev")[0], 1)

    def test_key_opens_too_much(self):
        self.rules(extra={"prod": ("staging",)})
        code, output = self.prove("staging", key="staging")
        self.assertEqual(code, 1)
        self.assertIn("staging key, prod value: expected refused, opened", output)

    def test_broken_key_is_not_a_refusal(self):
        self.rules()
        code, output = self.prove("dev", SOPS_AGE_KEY="not a key")
        self.assertEqual(code, 1)
        self.assertNotIn(", refused", output)

    def test_missing_input(self):
        self.rules()
        self.assertEqual(self.prove("dev")[0], 2)
        self.assertEqual(self.prove("uat", key="dev")[0], 2)
        self.assertEqual(self.prove("dev", SOPS_AGE_KEY_FILE="/nowhere")[0], 2)


if __name__ == "__main__":
    unittest.main()
