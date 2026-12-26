"""scripts/databases_model.py: who may open what (spec 004, data-model.md, FR-003, FR-007 to FR-010).

A login that can cross from staging into prod would fail silently, so the model itself is held to the rules here,
before any server sees it.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import databases_model
import passwords

MODEL = databases_model.model(["lumen", "peel"])


def opens(engine, login):
    """The databases a login may open, without the `.*` of MySQL's privileges."""
    if engine == "mysql":
        return {scope.split(".")[0] for scope in login["privileges"]}
    return set(login["databases"])


def environment_of(database):
    if database.endswith("_prod") or database == "keycloak":
        return "prod"
    if database.endswith("_staging"):
        return "staging"
    return None


class DatabasesModel(unittest.TestCase):
    def test_the_names_for_lumen(self):
        built = databases_model.model(["lumen"])
        self.assertEqual([d["name"] for d in built["mysql"]["databases"]], ["lumen_prod", "lumen_staging", "keycloak"])
        self.assertEqual(
            sorted(login["name"] for login in built["mysql"]["logins"]),
            ["backup_prod", "backup_staging", "keycloak", "lumen_prod", "lumen_staging", "metrics"],
        )
        self.assertEqual([d["name"] for d in built["postgres"]["databases"]], ["ai_prod", "ai_staging"])
        self.assertEqual(
            sorted(login["name"] for login in built["postgres"]["logins"]),
            ["ai_prod", "ai_staging", "backup_prod", "backup_staging", "metrics"],
        )

    def test_each_database_is_made_by_its_own_target(self):
        for engine in ("mysql", "postgres"):
            for database in MODEL[engine]["databases"]:
                with self.subTest(database=database["name"]):
                    expected = "shared" if database["name"] == "keycloak" else database["name"].rsplit("_", 1)[1]
                    self.assertEqual(database["target"], expected)

    def test_app_and_service_logins_open_only_their_own_database(self):
        for engine in ("mysql", "postgres"):
            for login in MODEL[engine]["logins"]:
                if login["kind"] in ("app", "service"):
                    with self.subTest(engine=engine, login=login["name"]):
                        self.assertEqual(opens(engine, login), {login["name"]})
                        if engine == "mysql":
                            self.assertEqual(set(login["privileges"].values()), {"ALL"})

    def test_no_read_only_login_crosses_environments(self):
        for engine in ("mysql", "postgres"):
            for login in MODEL[engine]["logins"]:
                if login["kind"] in ("backup", "metrics"):
                    with self.subTest(engine=engine, login=login["name"]):
                        environments = {environment_of(d) for d in opens(engine, login)} - {None}
                        self.assertLessEqual(len(environments), 1)
                        if login["kind"] == "backup":
                            self.assertEqual(environments, {login["environment"]})

    def test_metrics_reads_no_app_data(self):
        for engine in ("mysql", "postgres"):
            (login,) = [login for login in MODEL[engine]["logins"] if login["kind"] == "metrics"]
            app_databases = {d["name"] for d in MODEL[engine]["databases"]}
            self.assertFalse(opens(engine, login) & app_databases)
        mysql_metrics = next(login for login in MODEL["mysql"]["logins"] if login["kind"] == "metrics")
        self.assertEqual(
            mysql_metrics["privileges"], {"*.*": "PROCESS,REPLICATION CLIENT", "performance_schema.*": "SELECT"}
        )

    def test_read_only_logins_cannot_write(self):
        for login in MODEL["mysql"]["logins"]:
            if login["kind"] == "backup":
                with self.subTest(login=login["name"]):
                    for rights in login["privileges"].values():
                        self.assertEqual(set(rights.split(",")), set(databases_model.MYSQL_BACKUP.split(",")))
                        self.assertNotIn("ALL", rights)

    def test_no_login_may_grant_or_create_logins(self):
        for login in MODEL["mysql"]["logins"]:
            for rights in login["privileges"].values():
                for forbidden in ("GRANT", "CREATE USER", "SUPER"):
                    self.assertNotIn(forbidden, rights.upper())

    def test_names_fit_mysql(self):
        longest = "x" * 20
        for login in databases_model.model([longest])["mysql"]["logins"]:
            self.assertLessEqual(len(login["name"]), 32)

    def test_caps(self):
        for engine in ("mysql", "postgres"):
            for login in MODEL[engine]["logins"]:
                with self.subTest(engine=engine, login=login["name"]):
                    self.assertGreater(login["cap"], 0)
        # Staging's apps get less than prod's, so staging cannot take the connections prod needs.
        for engine in ("mysql", "postgres"):
            apps = [login for login in MODEL[engine]["logins"] if login["kind"] == "app"]
            staging = {login["cap"] for login in apps if login["environment"] == "staging"}
            prod = {login["cap"] for login in apps if login["environment"] == "prod"}
            self.assertLess(max(staging), min(prod))

    def test_password_files_are_those_passwords_py_makes(self):
        for engine in ("mysql", "postgres"):
            for login in MODEL[engine]["logins"]:
                with self.subTest(engine=engine, login=login["name"]):
                    self.assertEqual(
                        login["file"], f"secrets/{login['environment']}/{engine}/{login['name']}.sops.yaml"
                    )
        files = {passwords.password_path(*entry).as_posix() for entry in passwords.logins(["lumen", "peel"])}
        self.assertEqual(files, {login["file"] for e in ("mysql", "postgres") for login in MODEL[e]["logins"]})

    def test_the_repository_holds_every_password_file(self):
        built = databases_model.model(databases_model.read_products())
        for engine in ("mysql", "postgres"):
            for login in built[engine]["logins"]:
                with self.subTest(file=login["file"]):
                    self.assertTrue((ROOT / login["file"]).is_file())


class CacheLogins(unittest.TestCase):
    """Spec 007, data-model.md "Cache login" and "Products list"."""

    def logins(self, cache):
        return databases_model.model(["lumen"], cache=cache)["valkey"]["logins"]

    def test_none_until_switched_on(self):
        self.assertEqual(self.logins(None), [])
        self.assertEqual(databases_model.model(["lumen"])["valkey"]["logins"], [])

    def test_an_empty_list_gives_each_environment_its_metrics_login(self):
        self.assertEqual(
            [(login["environment"], login["name"], login["kind"], login["file"]) for login in self.logins([])],
            [
                ("prod", "metrics", "metrics", "secrets/prod/valkey/metrics.sops.yaml"),
                ("staging", "metrics", "metrics", "secrets/staging/valkey/metrics.sops.yaml"),
            ],
        )
        self.assertTrue(all("prefix" not in login for login in self.logins([])))

    def test_a_name_gets_a_login_in_each_environment_with_its_prefix(self):
        products = [login for login in self.logins(["lumen", "peel"]) if login["kind"] == "product"]
        self.assertEqual(
            {(login["environment"], login["name"], login["prefix"], login["file"]) for login in products},
            {
                (e, name, f"{name}:", f"secrets/{e}/valkey/{name}.sops.yaml")
                for e in ("prod", "staging")
                for name in ("lumen", "peel")
            },
        )
        for login in self.logins(["lumen"]):
            self.assertEqual((login["engine"], login["target"]), ("valkey", login["environment"]))

    def test_a_name_need_not_have_a_database(self):
        names = {login["name"] for login in databases_model.model([], cache=["peel"])["valkey"]["logins"]}
        self.assertEqual(names, {"metrics", "peel"})

    def test_refused_names(self):
        for name in ("Peel", "a", "with_underscore", "1st", "x" * 21, "metrics", "backup", "proofa", "proofb", 7):
            with self.subTest(name=name):
                self.assertNotEqual(databases_model.cache_faults(["lumen", name]), [])
        self.assertEqual(
            databases_model.cache_faults(["lumen", "lumen"]),
            ["environments/products.yml: cache 'lumen' is listed twice"],
        )
        self.assertEqual(databases_model.cache_faults("lumen"), ["environments/products.yml: cache must be a list"])
        self.assertEqual(databases_model.cache_faults(None), [])
        self.assertEqual(databases_model.cache_faults([]), [])

    def test_the_cache_logins_files_are_those_passwords_py_makes(self):
        files = {
            passwords.password_path(*entry).as_posix()
            for entry in passwords.logins(["lumen"], cache=["lumen"])
            if entry[1] == "valkey"
        }
        self.assertEqual(files, {login["file"] for login in self.logins(["lumen"])})

    def test_read_cache(self):
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "environments").mkdir()
            (root / "environments/products.yml").write_text("products: []\n", encoding="utf-8")
            self.assertIsNone(databases_model.read_cache(root))
            (root / "environments/products.yml").write_text("products: []\ncache: []\n", encoding="utf-8")
            self.assertEqual(databases_model.read_cache(root), [])
            (root / "environments/products.yml").write_text("products: []\ncache: [lumen]\n", encoding="utf-8")
            self.assertEqual(databases_model.read_cache(root), ["lumen"])
            self.assertEqual(
                [login["name"] for login in databases_model.build(root)["valkey"]["logins"]],
                ["metrics", "lumen", "metrics", "lumen"],
            )


if __name__ == "__main__":
    unittest.main()
