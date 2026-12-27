"""scripts/versions.py: the version files, the app configuration and the rules on pull requests (spec 006,
contracts/versions.md, data-model.md). Each fault is refused with one line naming file, key and reason."""

import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import versions

ONE = "sha256:" + "1" * 64
TWO = "sha256:" + "2" * 64
THREE = "sha256:" + "3" * 64
BOT = "fabrica-release[bot]"


def sample_config(host_port=18100):
    return {
        "apps": {
            "pons-test": {
                "database": "ponstest",
                "migrate": {"image": "pons-test", "command": ["migrate"]},
                "settings": {"LOG_LEVEL": "info"},
                "containers": {
                    "api": {
                        "image": "pons-test",
                        "server": "app",
                        "port": 3000,
                        "host_port": host_port,
                        "memory": "64m",
                        "metrics_port": 3000,
                    },
                    "worker": {"image": "pons-test", "server": "workers", "command": ["worker"], "memory": "64m"},
                },
            }
        }
    }


class Repository:
    """A scratch copy of the files versions.py reads, with git when a test needs history."""

    def __init__(self, git=False):
        self.root = Path(tempfile.mkdtemp())
        self.write("inventory/group_vars/all.yml", {"registry_repositories": {"pons-test": "ns/fabrica/pons-test"}})
        self.write("environments/products.yml", {"products": ["lumen", "ponstest"]})
        self.write("environments/release.yml", {"bot": BOT, "file": "environments/staging/versions.yml"})
        for environment in versions.ENVIRONMENTS:
            self.write(f"environments/{environment}/versions.yml", {"images": {}})
            self.write(f"environments/{environment}/config.yml", {"apps": {}})
        if git:
            self.git("init", "--quiet", "--initial-branch=main")
            self.commit("start")

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    def release(self, environment, digest=ONE, config=None):
        """pons-test at a digest in one environment, with its configuration."""
        self.write(
            f"environments/{environment}/versions.yml", {"images": {"pons-test": {"version": "1", "digest": digest}}}
        )
        self.write(
            f"environments/{environment}/config.yml",
            config or sample_config(18100 if environment == "staging" else 18000),
        )

    def git(self, *arguments):
        command = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *arguments]
        return subprocess.run(command, cwd=self.root, check=True, capture_output=True, text=True).stdout

    def commit(self, message):
        self.git("add", "--all")
        self.git("commit", "--quiet", "--allow-empty", "--message", message)

    def faults(self):
        return versions.schema_faults(self.root)


class Schema(unittest.TestCase):
    def assert_refused(self, repository, *expected):
        faults = repository.faults()
        for text in expected:
            self.assertTrue(any(text in fault for fault in faults), f"{text!r} not in {faults}")

    def test_the_repository_passes(self):
        self.assertEqual(versions.schema_faults(ROOT), [])

    def test_empty_files_pass(self):
        self.assertEqual(Repository().faults(), [])

    def test_the_test_app_passes(self):
        repository = Repository()
        repository.release("staging")
        repository.release("prod")
        self.assertEqual(repository.faults(), [])

    def test_an_image_terra_does_not_know(self):
        repository = Repository()
        repository.write("inventory/group_vars/all.yml", {"registry_repositories": {"lumen": "ns/fabrica/lumen"}})
        repository.release("staging")
        self.assert_refused(
            repository, "environments/staging/versions.yml: images.pons-test: not in registry_repositories"
        )

    def test_no_registry_yet_refuses_every_image(self):
        repository = Repository()
        repository.write("inventory/group_vars/all.yml", {"targets": {}})
        repository.release("staging")
        self.assert_refused(repository, "images.pons-test: not in registry_repositories")

    def test_a_digest_that_is_not_one(self):
        for digest in ("sha256:" + "A" * 64, "sha256:" + "1" * 63, "1" * 64, "latest", 7):
            with self.subTest(digest=digest):
                repository = Repository()
                repository.release("staging", digest=digest)
                self.assert_refused(repository, "images.pons-test.digest: must be sha256: and 64 lower-case hex")

    def test_an_entry_with_more_or_less_than_version_and_digest(self):
        repository = Repository()
        repository.write(
            "environments/staging/versions.yml", {"images": {"pons-test": {"digest": ONE, "tag": "latest"}}}
        )
        self.assert_refused(repository, "images.pons-test: must hold version and digest, and nothing else")

    def test_an_image_nobody_uses(self):
        repository = Repository()
        repository.write(
            "environments/staging/versions.yml", {"images": {"pons-test": {"version": "1", "digest": ONE}}}
        )
        self.assert_refused(
            repository, "environments/staging/versions.yml: images.pons-test: no app of environments/staging/config.yml"
        )

    def test_an_image_missing_from_the_version_file(self):
        repository = Repository()
        repository.write("environments/prod/config.yml", sample_config(18000))
        self.assert_refused(
            repository,
            "environments/prod/config.yml: apps.pons-test.containers.api.image: not an image of the version file",
            "apps.pons-test.migrate.image: not an image of the version file",
        )

    def test_an_app_name_outside_the_rule(self):
        for name in ("Peel", "p", "9peel", "peel_api", "a" * 32):
            with self.subTest(name=name):
                repository = Repository()
                config = sample_config()
                config["apps"] = {name: config["apps"]["pons-test"]}
                repository.release("staging", config=config)
                self.assert_refused(repository, f"apps.{name}: name must be lower-case letters")

    def test_a_container_without_memory(self):
        repository = Repository()
        config = sample_config()
        del config["apps"]["pons-test"]["containers"]["worker"]["memory"]
        repository.release("staging", config=config)
        self.assert_refused(repository, "apps.pons-test.containers.worker.memory: required")

    def test_a_server_outside_app_and_workers(self):
        repository = Repository()
        config = sample_config()
        config["apps"]["pons-test"]["containers"]["worker"]["server"] = "uat"
        repository.release("staging", config=config)
        self.assert_refused(repository, "containers.worker.server: must be app or workers")

    def test_a_container_that_is_neither_api_nor_worker(self):
        repository = Repository()
        config = sample_config()
        config["apps"]["pons-test"]["containers"]["web"] = {"image": "pons-test", "server": "app", "memory": "64m"}
        repository.release("staging", config=config)
        self.assert_refused(repository, "containers.web: must be api or worker")

    def test_a_port_on_a_worker(self):
        for field in ("port", "host_port"):
            with self.subTest(field=field):
                repository = Repository()
                config = sample_config()
                config["apps"]["pons-test"]["containers"]["worker"][field] = 3001
                repository.release("staging", config=config)
                self.assert_refused(repository, f"containers.worker.{field}: only an api has one")

    def test_an_api_needs_its_ports_and_the_proxy(self):
        repository = Repository()
        config = sample_config()
        api = config["apps"]["pons-test"]["containers"]["api"]
        del api["host_port"]
        api["server"] = "workers"
        repository.release("staging", config=config)
        self.assert_refused(
            repository, "containers.api: an api needs port and host_port", "containers.api.server: an api runs on app"
        )

    def test_a_host_port_used_twice_across_both_environments(self):
        repository = Repository()
        repository.release("staging", config=sample_config(18100))
        repository.release("prod", config=sample_config(18100))
        self.assert_refused(
            repository,
            "environments/prod/config.yml: apps.pons-test.containers.api.host_port: 18100 is also used by "
            "environments/staging/config.yml: apps.pons-test.containers.api",
        )

    def test_a_setting_named_like_a_secret(self):
        for name in ("API_KEY", "DB_PASSWORD", "STRIPE_SECRET", "AUTH_TOKEN", "SENTRY_DSN"):
            with self.subTest(name=name):
                repository = Repository()
                config = sample_config()
                config["apps"]["pons-test"]["settings"] = {name: "hunter2-value"}
                repository.release("staging", config=config)
                faults = repository.faults()
                self.assertIn(
                    f"environments/staging/config.yml: apps.pons-test.settings.{name}: named like a secret; put it in "
                    "the app's secrets file",
                    faults,
                )
                self.assertNotIn("hunter2-value", "\n".join(faults))

    def test_a_setting_the_deploy_sets_itself(self):
        repository = Repository()
        config = sample_config()
        config["apps"]["pons-test"]["settings"] = {"APP_ENV": "prod", "DATABASE_URL": "x"}
        repository.release("staging", config=config)
        self.assert_refused(
            repository, "settings.APP_ENV: set by the deploy", "settings.DATABASE_URL: set by the deploy"
        )

    def test_an_app_that_asks_for_its_cache(self):
        # Spec 007 (contracts/app-settings.md): a name of products.yml `cache:` with its environment's password file.
        repository = Repository()
        repository.write("environments/products.yml", {"products": ["lumen", "ponstest"], "cache": ["ponstest"]})
        repository.write("secrets/staging/valkey/ponstest.sops.yaml", "password: ENC[...]\n")
        config = sample_config()
        config["apps"]["pons-test"]["cache"] = "ponstest"
        repository.release("staging", config=config)
        self.assertEqual(repository.faults(), [])

    def test_a_cache_without_a_login_or_a_password_file(self):
        repository = Repository()
        config = sample_config()
        config["apps"]["pons-test"]["cache"] = "ponstest"
        repository.release("staging", config=config)
        self.assert_refused(repository, "apps.pons-test.cache: not a name of environments/products.yml cache:")
        repository.write("environments/products.yml", {"products": ["lumen", "ponstest"], "cache": ["ponstest"]})
        # prod's file does not stand in for staging's.
        repository.write("secrets/prod/valkey/ponstest.sops.yaml", "password: ENC[...]\n")
        self.assert_refused(repository, "apps.pons-test.cache: secrets/staging/valkey/ponstest.sops.yaml is missing")

    def test_the_cache_settings_are_the_deploys(self):
        repository = Repository()
        config = sample_config()
        config["apps"]["pons-test"]["settings"] = {"REDIS_PREFIX": "x:"}
        config["apps"]["pons-test"]["secrets"] = ["REDIS_URL", "API_TOKEN"]
        repository.release("staging", config=config)
        self.assert_refused(
            repository, "settings.REDIS_PREFIX: set by the deploy", "secrets.REDIS_URL: set by the deploy"
        )

    def test_ordinary_settings_pass(self):
        repository = Repository()
        config = sample_config()
        config["apps"]["pons-test"]["settings"] = {"LOG_LEVEL": "info", "MONKEY_COUNT": 3, "KEYBOARD_LAYOUT": "us"}
        repository.release("staging", config=config)
        self.assertEqual(repository.faults(), [])

    def test_a_database_that_is_not_a_product(self):
        repository = Repository()
        config = sample_config()
        config["apps"]["pons-test"]["database"] = "peel"
        repository.release("staging", config=config)
        self.assert_refused(repository, "apps.pons-test.database: not a product of environments/products.yml")

    def test_a_migration_without_its_command(self):
        repository = Repository()
        config = sample_config()
        config["apps"]["pons-test"]["migrate"] = {"image": "pons-test"}
        repository.release("staging", config=config)
        self.assert_refused(repository, "apps.pons-test.migrate: must hold image and command")

    def test_wait_that_is_not_a_positive_whole_number(self):
        for wait in (0, -5, "300", True, 1.5):
            with self.subTest(wait=wait):
                repository = Repository()
                config = sample_config()
                config["apps"]["pons-test"]["containers"]["api"]["wait"] = wait
                repository.release("staging", config=config)
                self.assert_refused(repository, "containers.api.wait: must be a positive whole number of seconds")

    def test_unknown_fields(self):
        repository = Repository()
        config = sample_config()
        config["apps"]["pons-test"]["replicas"] = 2
        config["apps"]["pons-test"]["containers"]["api"]["privileged"] = True
        repository.release("staging", config=config)
        self.assert_refused(
            repository, "apps.pons-test.replicas: unknown field", "containers.api.privileged: unknown field"
        )

    def test_missing_and_broken_files(self):
        repository = Repository()
        (repository.root / "environments/prod/config.yml").unlink()
        repository.write("environments/staging/versions.yml", "images: [unclosed\n")
        self.assert_refused(
            repository,
            "environments/prod/config.yml: missing",
            "environments/staging/versions.yml: not valid YAML",
        )

    def test_the_release_rule(self):
        for rule, expected in (
            ({"bot": "someone", "file": "environments/staging/versions.yml"}, "bot: must be a GitHub App's login"),
            ({"bot": BOT, "file": "environments/prod/versions.yml"}, "file: must be environments/staging/versions.yml"),
            ({"bot": BOT}, "must hold bot and file"),
        ):
            with self.subTest(rule=rule):
                repository = Repository()
                repository.write("environments/release.yml", rule)
                self.assert_refused(repository, f"environments/release.yml: {expected}")

    def test_no_bot_yet(self):
        repository = Repository()
        repository.write("environments/release.yml", {"bot": None, "file": "environments/staging/versions.yml"})
        self.assertEqual(repository.faults(), [])

    def test_the_command_line(self):
        repository = Repository()
        repository.release("staging", digest="latest")
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/versions.py"), str(repository.root)], capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("version files: 1 faults", result.stdout)
        self.assertEqual(versions.main([str(Repository().root)]), 0)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(versions.main(["--unknown"]), 2)


class Promotion(unittest.TestCase):
    def test_a_digest_staging_ran_on_main(self):
        repository = Repository(git=True)
        repository.release("staging", ONE)
        repository.commit("staging 1")
        repository.release("staging", TWO)
        repository.commit("staging 2")
        repository.release("prod", ONE)
        self.assertEqual(versions.promotion_faults(repository.root, "main"), [])

    def test_a_digest_staging_never_ran(self):
        repository = Repository(git=True)
        repository.release("staging", ONE)
        repository.commit("staging 1")
        repository.release("prod", THREE)
        self.assertEqual(
            versions.promotion_faults(repository.root, "main"),
            [
                (
                    f"environments/prod/versions.yml: images.pons-test: {THREE} never ran in staging; promote staging's "
                    "entry (runbook promotion-refused)"
                )
            ],
        )

    def test_a_digest_only_on_a_side_branch(self):
        repository = Repository(git=True)
        repository.release("staging", ONE)
        repository.commit("staging 1")
        repository.git("switch", "--quiet", "--create", "side")
        repository.release("staging", TWO)
        repository.commit("staging 2, never merged")
        repository.git("switch", "--quiet", "main")
        repository.release("prod", TWO)
        self.assertEqual(len(versions.promotion_faults(repository.root, "main")), 1)

    def test_a_merged_branch_counts_only_through_main_itself(self):
        # The first-parent history of main: what main itself has held, not every commit a merged branch passed through.
        repository = Repository(git=True)
        repository.git("switch", "--quiet", "--create", "side")
        repository.release("staging", ONE)
        repository.commit("staging 1 on a branch")
        repository.release("staging", TWO)
        repository.commit("staging 2 on a branch")
        repository.git("switch", "--quiet", "main")
        repository.git("merge", "--quiet", "--no-ff", "--no-edit", "side")
        repository.release("prod", TWO)
        self.assertEqual(versions.promotion_faults(repository.root, "main"), [])
        repository.release("prod", ONE)
        self.assertEqual(len(versions.promotion_faults(repository.root, "main")), 1)

    def test_an_empty_prod_needs_no_history(self):
        repository = Repository(git=True)
        self.assertEqual(versions.promotion_faults(repository.root, "main"), [])

    def test_no_main_to_compare_with(self):
        repository = Repository()
        repository.release("prod", ONE)
        with self.assertRaises(RuntimeError):
            versions.promotion_faults(repository.root)


class Protected(unittest.TestCase):
    """data-model.md "Version file" Protected set; contracts/registry-cleanup.md."""

    def test_current_and_the_digest_before_the_last_change(self):
        repository = Repository(git=True)
        repository.release("staging", ONE)
        repository.commit("staging 1")
        repository.release("staging", TWO)
        repository.commit("staging 2")
        repository.release("staging", THREE)
        repository.commit("staging 3")
        repository.release("prod", ONE)
        repository.commit("prod 1")
        self.assertEqual(
            versions.protected(repository.root, "main"),
            [
                ("prod", "pons-test", "current", ONE),
                ("staging", "pons-test", "current", THREE),
                ("staging", "pons-test", "previous", TWO),
            ],
        )

    def test_a_revert_keeps_the_digest_it_reverted_from(self):
        repository = Repository(git=True)
        repository.release("staging", ONE)
        repository.commit("staging 1")
        repository.release("staging", TWO)
        repository.commit("staging 2")
        repository.release("staging", ONE)
        repository.commit("Revert staging 2")
        self.assertEqual(
            versions.protected(repository.root, "main"),
            [("staging", "pons-test", "current", ONE), ("staging", "pons-test", "previous", TWO)],
        )

    def test_a_change_elsewhere_in_the_file_is_not_a_change_of_the_entry(self):
        repository = Repository(git=True)
        repository.release("staging", ONE)
        repository.commit("staging 1")
        repository.write(
            "environments/staging/versions.yml",
            "# a comment\nimages:\n  pons-test:\n    version: '1'\n    digest: " + ONE + "\n",
        )
        repository.commit("a comment")
        self.assertEqual(versions.protected(repository.root, "main"), [("staging", "pons-test", "current", ONE)])

    def test_main_is_read_not_the_working_copy(self):
        repository = Repository(git=True)
        repository.release("staging", ONE)
        repository.commit("staging 1")
        repository.release("staging", TWO)
        self.assertEqual(versions.protected(repository.root, "main"), [("staging", "pons-test", "current", ONE)])

    def test_printed_with_the_digest_only(self):
        # The registry's path is never in the repository or the output (inventory/group_vars/all.yml).
        repository = Repository(git=True)
        repository.write(
            "inventory/group_vars/all.yml",
            {"registry_host": "ocir.example.invalid", "registry_repositories": ["pons-test"]},
        )
        repository.release("staging", ONE)
        repository.commit("staging 1")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = versions.main(["--protected", "--main", "main", str(repository.root)])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), f"staging pons-test current {ONE}\n")

    def test_nothing_named_prints_nothing(self):
        repository = Repository(git=True)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(versions.main(["--protected", "--main", "main", str(repository.root)]), 0)
        self.assertEqual(out.getvalue(), "")


class PullRequest(unittest.TestCase):
    def branch(self):
        repository = Repository(git=True)
        repository.git("switch", "--quiet", "--create", "change")
        return repository

    def faults(self, repository, author="owner"):
        repository.commit("change")
        return versions.pull_request_faults(repository.root, "main", author)

    def test_one_environment_at_a_time(self):
        for staging, prod in (
            ("environments/staging/config.yml", "environments/prod/config.yml"),
            ("secrets/staging/apps/pons-test.sops.yaml", "secrets/prod/apps/pons-test.sops.yaml"),
            ("secrets/staging.sops.yaml", "environments/prod/versions.yml"),
        ):
            with self.subTest(staging=staging, prod=prod):
                repository = self.branch()
                repository.write(staging, "# changed\n{}\n")
                repository.write(prod, "# changed\n{}\n")
                self.assertEqual(
                    self.faults(repository),
                    [
                        "this pull request changes both staging's and prod's files; one environment per pull request (FR-004)"
                    ],
                )

    def test_database_passwords_for_both_environments_pass(self):
        # The passwords workflow adds a product's passwords for staging and prod in one pull request.
        repository = self.branch()
        repository.write("environments/products.yml", {"products": ["lumen", "ponstest"]})
        repository.write("secrets/staging/mysql/ponstest_staging.sops.yaml", "# changed\n{}\n")
        repository.write("secrets/prod/mysql/ponstest_prod.sops.yaml", "# changed\n{}\n")
        repository.write("secrets/prod/postgres/ponstest_prod.sops.yaml", "# changed\n{}\n")
        self.assertEqual(self.faults(repository), [])

    def test_cache_passwords_for_both_environments_pass(self):
        # Spec 007: the passwords workflow adds a cache login's passwords for staging and prod in one pull request.
        repository = self.branch()
        repository.write("secrets/staging/valkey/lumen.sops.yaml", "# changed\n{}\n")
        repository.write("secrets/prod/valkey/lumen.sops.yaml", "# changed\n{}\n")
        self.assertEqual(self.faults(repository), [])

    def test_database_passwords_do_not_hide_another_environment(self):
        repository = self.branch()
        repository.write("secrets/staging/mysql/ponstest_staging.sops.yaml", "# changed\n{}\n")
        repository.write("secrets/prod/mysql/ponstest_prod.sops.yaml", "# changed\n{}\n")
        repository.write("environments/staging/config.yml", "# changed\n{}\n")
        repository.write("secrets/prod/apps/pons-test.sops.yaml", "# changed\n{}\n")
        self.assertEqual(
            self.faults(repository),
            ["this pull request changes both staging's and prod's files; one environment per pull request (FR-004)"],
        )

    def test_the_first_pull_request_adds_both_environments(self):
        # Before PR 4, main had neither version file: adding both at once is how the environments begin.
        repository = Repository()
        for environment in versions.ENVIRONMENTS:
            (repository.root / f"environments/{environment}/versions.yml").unlink()
        repository.git("init", "--quiet", "--initial-branch=main")
        repository.commit("before")
        repository.git("switch", "--quiet", "--create", "change")
        for environment in versions.ENVIRONMENTS:
            repository.write(f"environments/{environment}/versions.yml", {"images": {}})
        self.assertEqual(self.faults(repository), [])

    def test_one_environment_with_anything_else_passes(self):
        repository = self.branch()
        repository.release("prod", ONE)
        repository.write("docs/notes.md", "promoted\n")
        self.assertEqual(self.faults(repository), [])

    def test_the_bot_may_change_its_file_entries(self):
        repository = self.branch()
        repository.write(
            "environments/staging/versions.yml", {"images": {"pons-test": {"version": "2", "digest": TWO}}}
        )
        self.assertEqual(self.faults(repository, BOT), [])

    def test_the_bot_may_change_nothing_else(self):
        repository = self.branch()
        repository.write("environments/staging/config.yml", sample_config())
        repository.write("scripts/anything.py", "print()\n")
        self.assertEqual(
            self.faults(repository, BOT),
            [
                "environments/staging/config.yml: the release bot may change environments/staging/versions.yml only",
                "scripts/anything.py: the release bot may change environments/staging/versions.yml only",
            ],
        )

    def test_the_bot_may_not_change_its_file_beyond_the_entries(self):
        repository = self.branch()
        repository.write("environments/staging/versions.yml", "# a comment of its own\nimages: {}\n")
        self.assertEqual(
            self.faults(repository, BOT),
            ["environments/staging/versions.yml: the release bot may change the entries of images only"],
        )

    def test_the_owner_is_not_limited_by_the_bot_rule(self):
        repository = self.branch()
        repository.write("environments/staging/config.yml", sample_config())
        repository.write("environments/staging/versions.yml", "# a comment of its own\nimages: {}\n")
        self.assertEqual(self.faults(repository, "owner"), [])

    def test_no_bot_yet_limits_nobody(self):
        repository = self.branch()
        repository.write("environments/release.yml", {"bot": None, "file": "environments/staging/versions.yml"})
        repository.write("scripts/anything.py", "print()\n")
        self.assertEqual(self.faults(repository, None), [])


if __name__ == "__main__":
    unittest.main()
