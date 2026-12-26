"""scripts/check_secrets.py against files made here by the real sops and age-keygen, with throwaway keys."""

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check_secrets.py"
sys.path.insert(0, str(ROOT / "scripts"))
import check_secrets

ENVIRONMENTS = ("staging", "prod", "shared", "dev")
# Spec 004: one file per database password, under secrets/<env>/<engine>/ (research.md R2).
FOLDER_ENVIRONMENTS = ("staging", "prod", "shared")
# Spec 006: one file per app, under secrets/<env>/apps/, staging and prod only (data-model.md "App secrets").
APP_ENVIRONMENTS = ("staging", "prod")
# Spec 007: one file per cache login, under secrets/<env>/valkey/, staging and prod only (data-model.md "Cache login").
CACHE_ENVIRONMENTS = ("staging", "prod")
VALUE = "made-up-value-for-tests"


def public_key(*options):
    """Make a key pair and keep only the public half."""
    private = subprocess.run(["age-keygen", *options], check=True, capture_output=True, text=True).stdout
    return re.search(r"public key: (age1\S+)", private).group(1)


class CheckSecrets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keys = {name: public_key() for name in (*ENVIRONMENTS, "recovery", "stranger")}
        cls.keys["older kind"] = public_key("-pq=false")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def rules(
        self,
        changed=None,
        leave_out=(),
        folders=FOLDER_ENVIRONMENTS,
        folder_keys=None,
        apps=APP_ENVIRONMENTS,
        app_keys=None,
        caches=CACHE_ENVIRONMENTS,
        cache_keys=None,
    ):
        lines = ["creation_rules:"]
        for e in ENVIRONMENTS:
            if e not in leave_out:
                names = (changed or {}).get(e, (e, "recovery"))
                lines.append(f"  - path_regex: ^secrets[/\\\\]{e}\\.sops\\.yaml$")
                lines.append(f"    age: {','.join(self.keys[n] for n in names)}")
        for e in folders:
            names = (folder_keys or {}).get(e, (changed or {}).get(e, (e, "recovery")))
            lines.append(f"  - path_regex: ^secrets[/\\\\]{e}[/\\\\](mysql|postgres)[/\\\\][a-z0-9_]+\\.sops\\.yaml$")
            lines.append(f"    age: {','.join(self.keys[n] for n in names)}")
        for e in apps:
            names = (app_keys or {}).get(e, (changed or {}).get(e, (e, "recovery")))
            lines.append(f"  - path_regex: ^secrets[/\\\\]{e}[/\\\\]apps[/\\\\][a-z][a-z0-9-]*\\.sops\\.yaml$")
            lines.append(f"    age: {','.join(self.keys[n] for n in names)}")
        for e in caches:
            names = (cache_keys or {}).get(e, (changed or {}).get(e, (e, "recovery")))
            lines.append(f"  - path_regex: ^secrets[/\\\\]{e}[/\\\\]valkey[/\\\\][a-z0-9_]+\\.sops\\.yaml$")
            lines.append(f"    age: {','.join(self.keys[n] for n in names)}")
        (self.root / ".sops.yaml").write_text("\n".join(lines) + "\n")

    def secret(self, name="dev", keys=None, text=f"database:\n  password: {VALUE}\n", options=(), environment=None):
        """Encrypt text as secrets/<name>.sops.yaml for the named keys."""
        path = self.root / "secrets" / f"{name}.sops.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        recipients = ",".join(self.keys[k] for k in keys or (environment or name, "recovery"))
        # Encrypted in a folder of its own, so that no .sops.yaml has a say.
        with tempfile.TemporaryDirectory() as folder:
            plain = Path(folder) / "plain.yaml"
            plain.write_text(text)
            done = subprocess.run(
                ["sops", "encrypt", "--age", recipients, *options, str(plain)],
                capture_output=True,
                text=True,
                cwd=folder,
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        path.write_text(done.stdout)
        return path

    def run_check(self):
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.root)], capture_output=True, text=True)
        self.assertNotIn(VALUE, result.stdout + result.stderr, "a value was printed")
        self.assertEqual(result.stderr, "")
        return result.returncode, result.stdout

    def assert_fault(self, text):
        code, output = self.run_check()
        self.assertEqual(code, 1, output)
        self.assertIn(text, output)

    def test_nothing_to_check(self):
        self.assertEqual(self.run_check()[0], 0)

    def test_valid_files(self):
        self.rules()
        for e in ENVIRONMENTS:
            self.secret(e, text=f"# a note\nlist: [{VALUE}, 5, true]\nempty: ''\nnested:\n  key: {VALUE}\n")
        code, output = self.run_check()
        self.assertEqual(code, 0, output)

    def test_plain_file(self):
        self.rules()
        (self.root / "secrets").mkdir()
        (self.root / "secrets/dev.sops.yaml").write_text(f"password: {VALUE}\n")
        self.assert_fault("secrets/dev.sops.yaml: not encrypted")

    def test_value_added_by_hand(self):
        self.rules()
        path = self.secret()
        path.write_text(f"token: {VALUE}\n" + path.read_text())
        self.assert_fault("readable value at token")

    def test_readable_value_hidden_by_a_repeated_name(self):
        self.rules()
        path = self.secret()
        path.write_text(f"database: {VALUE}\n" + path.read_text())
        self.assert_fault("a name is repeated")

    def test_readable_comment(self):
        self.rules()
        path = self.secret()
        path.write_text(f"# {VALUE}\n" + path.read_text())
        self.assert_fault("readable comment")

    def test_value_left_readable_by_the_default_suffix(self):
        self.rules()
        self.secret(text=f"password_unencrypted: {VALUE}\n")
        self.assert_fault("readable value at password_unencrypted")

    def test_value_left_readable_by_an_option(self):
        self.rules()
        self.secret(text=f"password: {VALUE}\nhost: {VALUE}\n", options=("--encrypted-regex", "^password$"))
        self.assert_fault("readable value at host")
        self.assert_fault("unexpected encryption settings: encrypted_regex")

    def test_wrong_environment(self):
        self.rules()
        self.secret("dev", keys=("prod", "recovery"))
        self.assert_fault("not encrypted for the dev key")
        self.assert_fault("also opens with the prod key")

    def test_no_recovery_key(self):
        self.rules()
        self.secret("dev", keys=("dev",))
        self.assert_fault("not encrypted for the recovery key")

    def test_extra_key(self):
        self.rules()
        self.secret("dev", keys=("dev", "recovery", "stranger"))
        self.assert_fault("also opens with an unknown key")

    def test_unknown_file_names(self):
        self.rules()
        self.secret("dev")
        for name in ("uat.sops.yaml", "dev.yaml", "more/dev.sops.yaml"):
            path = self.root / "secrets" / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("x: 1\n")
            self.assert_fault(f"secrets/{name}: not the secrets file of a known environment")
            path.unlink()

    def test_no_rules(self):
        self.secret("dev")
        self.assert_fault(".sops.yaml: missing")

    def test_plain_file_without_rules(self):
        (self.root / "secrets").mkdir()
        (self.root / "secrets/dev.sops.yaml").write_text(f"password: {VALUE}\n")
        self.assert_fault("secrets/dev.sops.yaml: not encrypted")

    def test_rule_missing(self):
        self.rules(leave_out=("shared",))
        self.assert_fault("no valid rule for shared")

    def test_environments_share_a_key(self):
        self.rules(changed={"staging": ("prod", "recovery")})
        self.assert_fault("needs five different keys")

    def test_rule_without_recovery(self):
        self.rules(changed={"prod": ("prod", "stranger")})
        self.assert_fault("needs five different keys")

    def test_older_kind_of_key(self):
        self.rules(changed={"prod": ("older kind", "recovery")})
        self.assert_fault("prod needs two different post-quantum public keys")

    def test_broken_yaml_is_not_quoted(self):
        self.rules()
        (self.root / "secrets").mkdir()
        (self.root / "secrets/dev.sops.yaml").write_text(f"password: [{VALUE}\n")
        self.assert_fault("not valid YAML")

    def password_file(self, environment="prod", engine="mysql", login="lumen_prod", keys=None, text=None):
        """Encrypt one database password as secrets/<environment>/<engine>/<login>.sops.yaml."""
        return self.secret(
            f"{environment}/{engine}/{login}",
            keys=keys,
            text=text or f"password: {VALUE}\n",
            environment=environment,
        )

    def test_valid_password_files(self):
        self.rules()
        self.password_file("prod", "mysql", "lumen_prod")
        self.password_file("staging", "postgres", "ai_staging")
        self.password_file("shared", "mysql", "keycloak")
        code, output = self.run_check()
        self.assertEqual(code, 0, output)

    def test_password_file_of_another_environment(self):
        self.rules()
        self.password_file("staging", "mysql", "lumen_staging", keys=("prod", "recovery"))
        self.assert_fault("not encrypted for the staging key")
        self.assert_fault("also opens with the prod key")

    def test_password_file_holds_only_the_password(self):
        self.rules()
        self.password_file(text=f"password: {VALUE}\nhost: {VALUE}\n")
        self.assert_fault("secrets/prod/mysql/lumen_prod.sops.yaml: must hold password and nothing else")

    def test_password_files_in_unknown_places(self):
        self.rules()
        for name in (
            "prod/redis/x.sops.yaml",
            "dev/mysql/x.sops.yaml",
            "prod/mysql/Bad-Name.sops.yaml",
            "prod/x.sops.yaml",
        ):
            path = self.root / "secrets" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x: 1\n")
            self.assert_fault(f"secrets/{name}: not the secrets file of a known environment")
            path.unlink()

    def test_password_file_without_its_rule(self):
        self.rules(folders=("staging", "shared"))
        self.password_file("prod")
        self.assert_fault(".sops.yaml: no rule for prod's password files")

    def test_password_rule_with_other_keys(self):
        self.rules(folder_keys={"prod": ("staging", "recovery")})
        self.assert_fault(".sops.yaml: prod's password files need the same keys as secrets/prod.sops.yaml")

    def test_password_rule_for_dev(self):
        self.rules(folders=(*FOLDER_ENVIRONMENTS, "dev"))
        self.assert_fault(".sops.yaml: a rule does not match exactly one environment's file, or repeats one")

    def app_file(self, environment="prod", app="pons-test", keys=None):
        """Encrypt an app's secrets as secrets/<environment>/apps/<app>.sops.yaml."""
        return self.secret(
            f"{environment}/apps/{app}", keys=keys, text=f"API_TOKEN: {VALUE}\n", environment=environment
        )

    def test_valid_app_files(self):
        self.rules()
        self.app_file("prod", "pons-test")
        self.app_file("staging", "pons-test")
        code, output = self.run_check()
        self.assertEqual(code, 0, output)

    def test_app_file_of_another_environment(self):
        self.rules()
        self.app_file("staging", keys=("prod", "recovery"))
        self.assert_fault("secrets/staging/apps/pons-test.sops.yaml: not encrypted for the staging key")

    def test_app_files_in_unknown_places(self):
        self.rules()
        for name in (
            "shared/apps/x1.sops.yaml",
            "dev/apps/x1.sops.yaml",
            "prod/apps/Bad.sops.yaml",
            "prod/apps/a/b.sops.yaml",
        ):
            path = self.root / "secrets" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x: 1\n")
            self.assert_fault(f"secrets/{name}: not the secrets file of a known environment")
            path.unlink()

    def test_app_file_without_its_rule(self):
        self.rules(apps=("staging",))
        self.app_file("prod")
        self.assert_fault(".sops.yaml: no rule for prod's app secrets files")

    def test_app_rule_with_other_keys(self):
        self.rules(app_keys={"staging": ("prod", "recovery")})
        self.assert_fault(".sops.yaml: staging's app secrets files need the same keys as secrets/staging.sops.yaml")

    def cache_file(self, environment="prod", login="metrics", keys=None, text=None):
        """Encrypt a cache login's password as secrets/<environment>/valkey/<login>.sops.yaml (spec 007)."""
        return self.secret(
            f"{environment}/valkey/{login}", keys=keys, text=text or f"password: {VALUE}\n", environment=environment
        )

    def test_valid_cache_files(self):
        self.rules()
        self.cache_file("prod")
        self.cache_file("staging")
        code, output = self.run_check()
        self.assertEqual(code, 0, output)

    def test_cache_file_of_another_environment(self):
        self.rules()
        self.cache_file("staging", keys=("prod", "recovery"))
        self.assert_fault("secrets/staging/valkey/metrics.sops.yaml: not encrypted for the staging key")

    def test_cache_file_holds_only_the_password(self):
        self.rules()
        self.cache_file("prod", text=f"password: {VALUE}\nother: {VALUE}\n")
        self.assert_fault("secrets/prod/valkey/metrics.sops.yaml: must hold password and nothing else")

    def test_cache_files_in_unknown_places(self):
        self.rules()
        for name in ("shared/valkey/metrics.sops.yaml", "dev/valkey/metrics.sops.yaml", "prod/valkey/Bad.sops.yaml"):
            path = self.root / "secrets" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x: 1\n")
            self.assert_fault(f"secrets/{name}: not the secrets file of a known environment")
            path.unlink()

    def test_cache_file_without_its_rule(self):
        self.rules(caches=("staging",))
        self.cache_file("prod")
        self.assert_fault(".sops.yaml: no rule for prod's cache password files")

    def test_cache_rule_with_other_keys(self):
        self.rules(cache_keys={"prod": ("staging", "recovery")})
        self.assert_fault(".sops.yaml: prod's cache password files need the same keys as secrets/prod.sops.yaml")

    def test_the_cache_logins_need_their_files_once_switched_on(self):
        # Spec 007, research.md R6: no list, no cache login; `cache: []`, the two metrics logins; a name, two more.
        root = Path(tempfile.mkdtemp())
        (root / "environments").mkdir()
        products = root / "environments/products.yml"
        products.write_text("products: [lumen]\n", encoding="utf-8")
        self.assertNotIn("valkey", " ".join(check_secrets.password_file_faults(root, [])))
        products.write_text("products: [lumen]\ncache: [peel]\n", encoding="utf-8")
        faults = check_secrets.password_file_faults(root, ["secrets/prod/valkey/metrics.sops.yaml"])
        missing = "missing; start the passwords workflow (runbook database-password-missing)"
        self.assertEqual(
            [f for f in faults if "valkey" in f],
            [
                f"secrets/prod/valkey/peel.sops.yaml: {missing}",
                f"secrets/staging/valkey/metrics.sops.yaml: {missing}",
                f"secrets/staging/valkey/peel.sops.yaml: {missing}",
            ],
        )
        products.write_text("products: [lumen]\ncache: []\n", encoding="utf-8")
        faults = check_secrets.password_file_faults(root, ["secrets/prod/valkey/old.sops.yaml"])
        self.assertIn("secrets/prod/valkey/old.sops.yaml: no login needs it; remove it by pull request", faults)

    def test_cache_names_are_refused_by_the_checks(self):
        for name in ("Peel", "with_underscore", "metrics", "proofa"):
            with self.subTest(name=name):
                root = Path(tempfile.mkdtemp())
                (root / "environments").mkdir()
                (root / "environments/products.yml").write_text(
                    f"products: [lumen]\ncache: [{name}]\n", encoding="utf-8"
                )
                faults = check_secrets.password_file_faults(root, [])
                self.assertIn(f"environments/products.yml: {name!r} is not a valid cache name", " ".join(faults))
                self.assertNotIn("missing", " ".join(faults))

    def test_every_listed_login_has_exactly_its_file(self):
        root = Path(tempfile.mkdtemp())
        (root / "environments").mkdir()
        (root / "environments/products.yml").write_text("products: [lumen]\n", encoding="utf-8")
        names = [
            "secrets/prod/mysql/lumen_prod.sops.yaml",
            "secrets/prod/mysql/old_prod.sops.yaml",
            "secrets/prod.sops.yaml",
        ]
        faults = check_secrets.password_file_faults(root, names)
        self.assertIn(
            "secrets/staging/mysql/lumen_staging.sops.yaml: missing; start the passwords workflow "
            "(runbook database-password-missing)",
            faults,
        )
        self.assertIn("secrets/prod/mysql/old_prod.sops.yaml: no login needs it; remove it by pull request", faults)
        self.assertNotIn("secrets/prod/mysql/lumen_prod.sops.yaml", " ".join(faults))
        self.assertEqual(len([f for f in faults if "missing" in f]), 10)

    def test_product_names_are_refused_by_the_checks(self):
        # FR-019: a name written into products.yml by hand is checked as passwords.py checks it.
        for name in (
            "Peel",
            "a",
            "with_underscore",
            "1st",
            "x" * 21,
            "backup",
            "metrics",
            "keycloak",
            "ai",
            "killbill",
        ):
            with self.subTest(name=name):
                root = Path(tempfile.mkdtemp())
                (root / "environments").mkdir()
                (root / "environments/products.yml").write_text(f"products: [lumen, {name}]\n", encoding="utf-8")
                faults = check_secrets.password_file_faults(root, [])
                self.assertIn(f"environments/products.yml: {name!r} is not a valid product name", " ".join(faults))
                self.assertNotIn("missing", " ".join(faults), "a refused list is not turned into file faults")

    def test_a_repeated_product_is_refused(self):
        root = Path(tempfile.mkdtemp())
        (root / "environments").mkdir()
        (root / "environments/products.yml").write_text("products: [lumen, lumen]\n", encoding="utf-8")
        self.assertIn(
            "environments/products.yml: 'lumen' is listed twice", check_secrets.password_file_faults(root, [])
        )

    def test_the_drill_logins_need_their_files_once_switched_on(self):
        # Spec 005, research.md R7.
        root = Path(tempfile.mkdtemp())
        (root / "environments").mkdir()
        (root / "environments/products.yml").write_text("products: [lumen]\n", encoding="utf-8")
        (root / "environments/backups.yml").write_text("drill_logins: false\n", encoding="utf-8")
        self.assertNotIn("drill_prod", " ".join(check_secrets.password_file_faults(root, [])))
        (root / "environments/backups.yml").write_text("drill_logins: true\n", encoding="utf-8")
        faults = " ".join(check_secrets.password_file_faults(root, []))
        self.assertIn("secrets/prod/mysql/drill_prod.sops.yaml: missing", faults)
        self.assertIn("secrets/prod/postgres/drill_prod.sops.yaml: missing", faults)
        (root / "environments/backups.yml").write_text("drill_logins: maybe\n", encoding="utf-8")
        self.assertEqual(
            check_secrets.password_file_faults(root, []),
            ["environments/backups.yml: drill_logins must be true or false"],
        )

    def test_a_bad_replacement_is_refused(self):
        # Spec 005, data-model.md "Replacement number".
        root = Path(tempfile.mkdtemp())
        (root / "environments").mkdir()
        (root / "environments/products.yml").write_text("products: [lumen]\n", encoding="utf-8")
        (root / "environments/replaced.yml").write_text("replaced:\n  lumen_prod: 1\n", encoding="utf-8")
        self.assertIn("lumen_prod's number", " ".join(check_secrets.password_file_faults(root, [])))

    def test_no_product_list_no_file_check(self):
        self.assertEqual(check_secrets.password_file_faults(Path(tempfile.mkdtemp()), ["secrets/x"]), [])

    def test_the_repository_holds_exactly_its_password_files(self):
        self.assertEqual(check_secrets.check(ROOT), [])

    def test_wrong_usage(self):
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.root / "nowhere")], capture_output=True)
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
