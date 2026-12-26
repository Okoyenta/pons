"""scripts/passwords.py with the real sops and age, and throwaway keys whose private halves exist only here.

What it must prove (spec 004, FR-011, FR-012, FR-013): the exact set of files; each opens with its own environment's
key and no other's; a password is 40 characters and appears nowhere but encrypted; a second run adds nothing; the
product list takes only valid names.
"""

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "passwords.py"
sys.path.insert(0, str(ROOT / "scripts"))
import passwords

ENVIRONMENTS = ("staging", "prod", "shared", "dev")
FOLDER_ENVIRONMENTS = ("staging", "prod", "shared")
# Spec 007: the caches' password files, staging and prod only.
CACHE_ENVIRONMENTS = ("staging", "prod")
METRICS_FILES = {"secrets/prod/valkey/metrics.sops.yaml", "secrets/staging/valkey/metrics.sops.yaml"}
EXPECTED_FOR_LUMEN = {
    "secrets/prod/mysql/lumen_prod.sops.yaml",
    "secrets/prod/mysql/backup_prod.sops.yaml",
    "secrets/prod/mysql/metrics.sops.yaml",
    "secrets/prod/postgres/ai_prod.sops.yaml",
    "secrets/prod/postgres/backup_prod.sops.yaml",
    "secrets/prod/postgres/metrics.sops.yaml",
    "secrets/staging/mysql/lumen_staging.sops.yaml",
    "secrets/staging/mysql/backup_staging.sops.yaml",
    "secrets/staging/postgres/ai_staging.sops.yaml",
    "secrets/staging/postgres/backup_staging.sops.yaml",
    "secrets/shared/mysql/keycloak.sops.yaml",
}


def key_pair():
    text = subprocess.run(["age-keygen"], check=True, capture_output=True, text=True).stdout
    return text, re.search(r"public key: (age1\S+)", text).group(1)


class Passwords(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keys = {name: key_pair() for name in (*ENVIRONMENTS, "recovery")}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "repo"
        self.keyfiles = Path(folder.name) / "keys"
        self.keyfiles.mkdir()
        for name, (private, _) in self.keys.items():
            (self.keyfiles / name).write_text(private)
        lines = ["creation_rules:"]
        for e in ENVIRONMENTS:
            lines += [f"  - path_regex: ^secrets[/\\\\]{e}\\.sops\\.yaml$", f"    age: {self.recipients(e)}"]
        for e in FOLDER_ENVIRONMENTS:
            lines += [
                f"  - path_regex: ^secrets[/\\\\]{e}[/\\\\](mysql|postgres)[/\\\\][a-z0-9_]+\\.sops\\.yaml$",
                f"    age: {self.recipients(e)}",
            ]
        for e in CACHE_ENVIRONMENTS:
            lines += [
                f"  - path_regex: ^secrets[/\\\\]{e}[/\\\\]valkey[/\\\\][a-z0-9_]+\\.sops\\.yaml$",
                f"    age: {self.recipients(e)}",
            ]
        self.root.mkdir()
        (self.root / ".sops.yaml").write_text("\n".join(lines) + "\n")
        (self.root / "environments").mkdir()
        (self.root / "environments/products.yml").write_text("# A note that must survive.\nproducts: []\n")
        (self.root / "environments/backups.yml").write_text("# A note that must stay.\ndrill_logins: false\n")

    def recipients(self, environment):
        return f"{self.keys[environment][1]},{self.keys['recovery'][1]}"

    def run_script(self, *arguments):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *arguments, str(self.root)], capture_output=True, text=True, cwd=self.root
        )
        return result.returncode, result.stdout + result.stderr

    def files(self):
        folder = self.root / "secrets"
        return (
            {p.relative_to(self.root).as_posix() for p in folder.rglob("*") if p.is_file()}
            if folder.exists()
            else set()
        )

    def decrypt(self, path, key):
        return subprocess.run(
            ["sops", "decrypt", str(self.root / path)],
            capture_output=True,
            text=True,
            env=os.environ | {"SOPS_AGE_KEY_FILE": str(self.keyfiles / key)},
        )

    def test_the_files_for_a_new_product(self):
        code, output = self.run_script("--add", "lumen")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.files(), EXPECTED_FOR_LUMEN)
        text = (self.root / "environments/products.yml").read_text()
        self.assertIn("# A note that must survive.", text)
        self.assertIn("products: [lumen]", text)

        values = []
        for path in sorted(EXPECTED_FOR_LUMEN):
            environment = path.split("/")[1]
            with self.subTest(path=path):
                opened = self.decrypt(path, environment)
                self.assertEqual(opened.returncode, 0, opened.stderr)
                match = re.fullmatch(r"password: ([A-Za-z0-9_.~-]{40})\n", opened.stdout)
                self.assertIsNotNone(match, "not one 40-character password")
                values.append(match.group(1))
                self.assertEqual(self.decrypt(path, "recovery").returncode, 0)
                others = [e for e in ENVIRONMENTS if e != environment]
                for other in others:
                    self.assertNotEqual(self.decrypt(path, other).returncode, 0, f"opens with the {other} key")
        self.assertEqual(len(set(values)), len(values), "a password was repeated")

        # Nowhere in plain text: not in the output, not in any file of the repository.
        for value in values:
            self.assertNotIn(value, output)
            for path in self.root.rglob("*"):
                if path.is_file():
                    self.assertNotIn(value, path.read_text(errors="replace"), path)

    def test_a_second_run_adds_nothing(self):
        self.run_script("--add", "lumen")
        before = {p: (self.root / p).read_bytes() for p in self.files()}
        code, output = self.run_script()
        self.assertEqual((code, output.strip()), (0, "nothing to add"))
        self.assertEqual({p: (self.root / p).read_bytes() for p in self.files()}, before)

    def test_only_missing_files_are_made(self):
        self.run_script("--add", "lumen")
        (self.root / "secrets/staging/postgres/ai_staging.sops.yaml").unlink()
        code, output = self.run_script()
        self.assertEqual(code, 0, output)
        self.assertEqual(output.strip(), "added secrets/staging/postgres/ai_staging.sops.yaml")

    def test_the_files_pass_the_secrets_check(self):
        self.run_script("--add", "lumen")
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/check_secrets.py"), str(self.root)], capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_refused_names(self):
        self.run_script("--add", "lumen")
        for name in ("lumen", "Peel", "a", "with_underscore", "with-hyphen", "1st", "x" * 21, "backup", "keycloak"):
            with self.subTest(name=name):
                code, output = self.run_script("--add", name)
                self.assertEqual(code, 2, output)
        self.assertIn("products: [lumen]", (self.root / "environments/products.yml").read_text())

    def test_the_drill_logins_and_their_files_come_together(self):
        # Spec 005, research.md R7: the switch and the two passwords in one change, so main never lacks a file.
        self.run_script("--add", "lumen")
        code, output = self.run_script("--drill-logins")
        self.assertEqual(code, 0, output)
        self.assertEqual(
            self.files() - EXPECTED_FOR_LUMEN,
            {"secrets/prod/mysql/drill_prod.sops.yaml", "secrets/prod/postgres/drill_prod.sops.yaml"},
        )
        text = (self.root / "environments/backups.yml").read_text()
        self.assertIn("# A note that must stay.", text)
        self.assertIn("drill_logins: true", text)
        for path in ("secrets/prod/mysql/drill_prod.sops.yaml", "secrets/prod/postgres/drill_prod.sops.yaml"):
            self.assertEqual(self.decrypt(path, "prod").returncode, 0)
            self.assertNotEqual(self.decrypt(path, "staging").returncode, 0)
        code, output = self.run_script("--drill-logins")
        self.assertEqual(code, 2, output)
        self.assertEqual(self.run_script(), (0, "nothing to add\n"))

    def test_the_cache_logins_and_their_files_come_together(self):
        # Spec 007, research.md R6: `cache: []` and the two metrics passwords in one change, so main never lacks a file.
        self.run_script("--add", "lumen")
        code, output = self.run_script("--cache-logins")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.files() - EXPECTED_FOR_LUMEN, METRICS_FILES)
        text = (self.root / "environments/products.yml").read_text()
        self.assertIn("# A note that must survive.", text)
        self.assertIn("products: [lumen]", text)
        self.assertTrue(text.endswith("cache: []\n"))
        for path in METRICS_FILES:
            environment = path.split("/")[1]
            other = "prod" if environment == "staging" else "staging"
            self.assertEqual(self.decrypt(path, environment).returncode, 0)
            self.assertEqual(self.decrypt(path, "recovery").returncode, 0)
            self.assertNotEqual(self.decrypt(path, other).returncode, 0, f"opens with the {other} key")
        code, output = self.run_script("--cache-logins")
        self.assertEqual(code, 2, output)
        self.assertEqual(self.run_script(), (0, "nothing to add\n"))

    def test_a_cache_name_needs_the_cache_logins_first(self):
        code, output = self.run_script("--cache", "lumen")
        self.assertEqual(code, 2, output)
        self.assertIn("cache_logins first", output)
        self.assertEqual(self.files(), set())

    def test_a_cache_name_and_its_files(self):
        self.run_script("--cache-logins")
        code, output = self.run_script("--cache", "peel")
        self.assertEqual(code, 0, output)
        # The fixed database logins (keycloak, the AI database's) get their files too; only the cache's are counted.
        self.assertEqual(
            {path for path in self.files() if "/valkey/" in path} - METRICS_FILES,
            {"secrets/prod/valkey/peel.sops.yaml", "secrets/staging/valkey/peel.sops.yaml"},
        )
        text = (self.root / "environments/products.yml").read_text()
        self.assertIn("cache: [peel]", text)
        self.assertIn("products: []", text, "a cache name needs no database")
        self.assertEqual(self.run_script("--cache", "lumen")[0], 0)
        self.assertIn("cache: [peel, lumen]", (self.root / "environments/products.yml").read_text())
        for name in ("peel", "Peel", "a", "with_underscore", "x" * 21, "metrics", "backup", "proofa", "proofb"):
            with self.subTest(name=name):
                code, output = self.run_script("--cache", name)
                self.assertEqual(code, 2, output)
        self.assertIn("cache: [peel, lumen]", (self.root / "environments/products.yml").read_text())

    def test_the_cache_files_pass_the_secrets_check(self):
        self.run_script("--add", "lumen")
        self.run_script("--cache-logins")
        self.run_script("--cache", "lumen")
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/check_secrets.py"), str(self.root)], capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_renew_valkey_makes_only_the_cache_files_again(self):
        self.run_script("--add", "lumen")
        self.run_script("--cache-logins")
        before = {p: (self.root / p).read_bytes() for p in self.files()}
        code, output = self.run_script("--renew", "valkey")
        self.assertEqual(code, 0, output)
        self.assertEqual(set(output.split()) - {"renewed"}, METRICS_FILES)
        for path, data in before.items():
            with self.subTest(path=path):
                self.assertEqual((self.root / path).read_bytes() != data, path in METRICS_FILES)

    def test_a_second_product(self):
        self.run_script("--add", "lumen")
        code, output = self.run_script("--add", "peel")
        self.assertEqual(code, 0, output)
        self.assertEqual(
            self.files() - EXPECTED_FOR_LUMEN,
            {"secrets/prod/mysql/peel_prod.sops.yaml", "secrets/staging/mysql/peel_staging.sops.yaml"},
        )
        self.assertIn("products: [lumen, peel]", (self.root / "environments/products.yml").read_text())

    def test_renew_makes_one_engines_files_again(self):
        self.run_script("--add", "lumen")
        before = {p: (self.root / p).read_bytes() for p in self.files()}
        code, output = self.run_script("--renew", "mysql")
        self.assertEqual(code, 0, output)
        mysql = {p for p in before if "/mysql/" in p}
        self.assertEqual(len(mysql), 6)
        self.assertEqual(set(output.split()) - {"renewed"}, mysql)
        for path, data in before.items():
            with self.subTest(path=path):
                if path in mysql:
                    self.assertNotEqual((self.root / path).read_bytes(), data)
                else:
                    self.assertEqual((self.root / path).read_bytes(), data)

    def test_renew_needs_a_known_engine(self):
        for arguments in (("--renew",), ("--renew", "oracle")):
            with self.subTest(arguments=arguments):
                self.assertEqual(self.run_script(*arguments)[0], 2)


class PasswordForm(unittest.TestCase):
    def test_every_kind_at_least_twice(self):
        for _ in range(2000):
            value = passwords.make_password()
            self.assertRegex(value, passwords.PASSWORD)
            self.assertEqual(len(value), 40)
            for kind in passwords.KINDS:
                self.assertGreaterEqual(sum(c in kind for c in value), 2)

    def test_safe_in_urls_and_connection_strings(self):
        self.assertEqual(passwords.SPECIALS, "-_.~")


class NeverOnACommandLine(unittest.TestCase):
    """In-process: what reaches sops, and how. No sops is run."""

    def test_the_password_goes_only_to_standard_input(self):
        calls = []

        def fake_run(arguments, **options):
            calls.append((arguments, options))
            return subprocess.CompletedProcess(arguments, 0, stdout="password: ENC[AES256_GCM,data:x]\n", stderr="")

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(passwords.subprocess, "run", fake_run):
            error = passwords.encrypt(Path(folder), Path("secrets/prod/mysql/lumen_prod.sops.yaml"))
        self.assertIsNone(error)
        ((arguments, options),) = calls
        value = re.fullmatch(r"password: ([A-Za-z0-9_.~-]{40})\n", options["input"]).group(1)
        self.assertNotIn(value, " ".join(arguments))
        self.assertNotIn("env", options)
        self.assertEqual(arguments[-2:], ["--filename-override", "secrets/prod/mysql/lumen_prod.sops.yaml"])

    def test_a_failure_shows_no_value(self):
        def fake_run(arguments, **options):
            return subprocess.CompletedProcess(arguments, 1, stdout="", stderr="first\n" + options["input"] + "last")

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(passwords.subprocess, "run", fake_run):
            error = passwords.encrypt(Path(folder), Path("secrets/prod/mysql/x.sops.yaml"))
            self.assertEqual(error, "last")
            self.assertFalse((Path(folder) / "secrets").exists())


if __name__ == "__main__":
    unittest.main()
