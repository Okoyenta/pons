"""scripts/databases_model.py, the parts spec 005 adds: backup jobs, the drill's logins and scratch databases, and
databases replaced by a restore (data-model.md "Backup job", "Login and database additions", "Replacement number").

A database that no job covers is never backed up, and nobody notices until it is needed; a drill login that reaches a
live database could damage it. So the model itself is held to these rules, before any server sees it.
"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import databases_model

PRODUCTS = ["lumen", "peel"]
MODEL = databases_model.model(PRODUCTS, drill_logins=True)


def jobs(built):
    return {job["job"]: job for job in built["backups"]["jobs"]}


def opens(login):
    if login["engine"] == "mysql":
        return {scope.split(".")[0] for scope in login["privileges"]}
    return set(login["databases"])


class BackupJobs(unittest.TestCase):
    def test_every_database_is_in_exactly_one_job(self):
        # data-model.md, Backup job.Databases
        for engine in ("mysql", "postgres"):
            for database in MODEL[engine]["databases"]:
                with self.subTest(database=database["name"]):
                    covering = [j for j in MODEL["backups"]["jobs"] if database["name"] in j["databases"]]
                    self.assertEqual(len(covering), 1)
                    self.assertEqual(covering[0]["engine"], engine)

    def test_the_four_jobs(self):
        found = jobs(MODEL)
        self.assertEqual(set(found), {"mysql-prod", "mysql-staging", "postgres-prod", "postgres-staging"})
        self.assertEqual(found["mysql-prod"]["databases"], ["lumen_prod", "peel_prod", "keycloak"])
        self.assertEqual(found["mysql-staging"]["databases"], ["lumen_staging", "peel_staging"])
        self.assertEqual(found["postgres-prod"]["databases"], ["ai_prod"])
        self.assertEqual(found["postgres-staging"]["databases"], ["ai_staging"])

    def test_each_job_stays_in_its_environment(self):
        # research.md R5: keycloak is prod's for backups; a job's store, heartbeat and target are its environment's.
        for job in MODEL["backups"]["jobs"]:
            with self.subTest(job=job["job"]):
                environment = job["environment"]
                self.assertEqual(job["store"], f"ai-backups-{environment}")
                self.assertEqual(job["heartbeat"], f"{job['engine']}_{environment}")
                self.assertEqual(job["target"], environment)
                self.assertEqual(job["login"], f"backup_{environment}")
                for name in job["databases"]:
                    self.assertTrue(name == "keycloak" or name.endswith(f"_{environment}"))

    def test_each_jobs_login_reads_exactly_its_databases(self):
        for job in MODEL["backups"]["jobs"]:
            (login,) = [
                login
                for login in MODEL[job["engine"]]["logins"]
                if login["name"] == job["login"] and login["environment"] == job["environment"]
            ]
            with self.subTest(job=job["job"]):
                self.assertEqual(opens(login), set(job["databases"]))

    def test_timers_in_order_before_the_reboots(self):
        # research.md R1: one after the other, all before app's 04:00 reboot.
        times = [
            jobs(MODEL)[name]["time"] for name in ("mysql-prod", "mysql-staging", "postgres-prod", "postgres-staging")
        ]
        self.assertEqual(times, sorted(times))
        self.assertLess(times[-1], "04:00")

    def test_the_drill(self):
        drill = MODEL["backups"]["drill"]
        self.assertEqual(drill["heartbeat"], "restore_drill")
        self.assertEqual(drill["login"], "drill_prod")
        self.assertEqual(drill["jobs"], ["mysql-prod", "postgres-prod"])


class DrillLogins(unittest.TestCase):
    def logins(self, built=MODEL):
        return {
            login["engine"]: login
            for e in ("mysql", "postgres")
            for login in built[e]["logins"]
            if login["kind"] == "drill"
        }

    def test_off_until_switched_on(self):
        built = databases_model.model(PRODUCTS)
        self.assertEqual(self.logins(built), {})

    def test_mysql_drill_login_opens_scratch_databases_only(self):
        # data-model.md, Login and database additions
        login = self.logins()["mysql"]
        self.assertEqual(login["name"], "drill_prod")
        self.assertEqual(login["target"], "prod")
        self.assertEqual(login["cap"], 2)
        self.assertEqual(login["file"], "secrets/prod/mysql/drill_prod.sops.yaml")
        self.assertEqual(opens(login), {"lumen_prod_drill", "peel_prod_drill", "keycloak_drill"})
        self.assertEqual(set(login["privileges"].values()), {"ALL"})

    def test_postgres_drill_login_may_create_databases_and_open_two(self):
        login = self.logins()["postgres"]
        self.assertEqual(login["name"], "drill_prod")
        self.assertEqual(login["databases"], ["postgres", "ai_prod_drill"])
        self.assertEqual(login["file"], "secrets/prod/postgres/drill_prod.sops.yaml")
        flags = set(login["attributes"].split(","))
        self.assertIn("CREATEDB", flags)
        self.assertTrue({"NOSUPERUSER", "NOCREATEROLE", "NOREPLICATION", "NOBYPASSRLS"} <= flags)

    def test_no_other_login_may_create_databases(self):
        for login in MODEL["postgres"]["logins"]:
            if login["kind"] != "drill":
                with self.subTest(login=login["name"]):
                    self.assertIn("NOCREATEDB", login["attributes"].split(","))

    def test_scratch_names(self):
        self.assertEqual(
            [s["name"] for s in MODEL["mysql"]["scratch"]], ["lumen_prod_drill", "peel_prod_drill", "keycloak_drill"]
        )
        self.assertEqual([s["name"] for s in MODEL["postgres"]["scratch"]], ["ai_prod_drill"])
        for engine in ("mysql", "postgres"):
            for scratch in MODEL[engine]["scratch"]:
                self.assertEqual(scratch["environment"], "prod")

    def test_no_staging_login_reaches_a_scratch_database(self):
        scratch = {s["name"] for e in ("mysql", "postgres") for s in MODEL[e]["scratch"]}
        for engine in ("mysql", "postgres"):
            for login in MODEL[engine]["logins"]:
                if login["environment"] == "staging":
                    with self.subTest(engine=engine, login=login["name"]):
                        self.assertFalse(opens(login) & scratch)

    def test_no_drill_login_reaches_a_live_database(self):
        live = {d["name"] for e in ("mysql", "postgres") for d in MODEL[e]["databases"]}
        for login in self.logins().values():
            self.assertFalse(opens(login) & live)

    def test_drill_is_reserved(self):
        self.assertIn("drill", databases_model.RESERVED)
        self.assertTrue(databases_model.product_faults(["drill"]))

    def test_scratch_names_fit_mysql(self):
        longest = "x" * 20
        built = databases_model.model([longest], replaced={f"{longest}_prod": 99}, drill_logins=True)
        for scratch in built["mysql"]["scratch"]:
            self.assertLessEqual(len(scratch["name"]), 64)


class Replaced(unittest.TestCase):
    def test_a_replaced_database_takes_its_new_name_everywhere(self):
        # data-model.md, Replacement number.Effect
        built = databases_model.model(PRODUCTS, replaced={"lumen_prod": 2, "ai_prod": 3}, drill_logins=True)
        mysql = {d["name"]: d for d in built["mysql"]["databases"]}
        self.assertIn("lumen_prod_2", mysql)
        self.assertNotIn("lumen_prod", mysql)
        self.assertEqual(mysql["lumen_prod_2"]["replaces"], "lumen_prod")
        login = next(login for login in built["mysql"]["logins"] if login["name"] == "lumen_prod")
        self.assertEqual(opens(login), {"lumen_prod_2"})
        backup = next(login for login in built["mysql"]["logins"] if login["name"] == "backup_prod")
        self.assertIn("lumen_prod_2", opens(backup))
        self.assertNotIn("lumen_prod", opens(backup))
        self.assertIn("lumen_prod_2", jobs(built)["mysql-prod"]["databases"])
        self.assertIn("lumen_prod_2_drill", [s["name"] for s in built["mysql"]["scratch"]])
        postgres = {d["name"]: d for d in built["postgres"]["databases"]}
        self.assertEqual(postgres["ai_prod_3"]["owner"], "ai_prod")
        ai = next(login for login in built["postgres"]["logins"] if login["name"] == "ai_prod")
        self.assertEqual(ai["databases"], ["ai_prod_3"])
        drill = next(login for login in built["postgres"]["logins"] if login["kind"] == "drill")
        self.assertEqual(drill["databases"], ["postgres", "ai_prod_3_drill"])

    def test_faults(self):
        # data-model.md, Replacement number.Key, Replacement number.Value, Replacement number.Checks
        cases = {
            "unknown database": {"nothere_prod": 2},
            "not an integer": {"lumen_prod": "2"},
            "a boolean": {"lumen_prod": True},
            "below 2": {"lumen_prod": 1},
        }
        for name, replaced in cases.items():
            with self.subTest(case=name):
                self.assertTrue(databases_model.replaced_faults(replaced, PRODUCTS))
        self.assertTrue(databases_model.replaced_faults(["lumen_prod"], PRODUCTS))
        self.assertEqual(
            databases_model.replaced_faults({"lumen_prod": 2, "keycloak": 2, "ai_staging": 4}, PRODUCTS), []
        )

    def test_a_name_too_long_for_mysql(self):
        longest = "x" * 20
        self.assertTrue(databases_model.replaced_faults({f"{longest}_staging": 10**40}, [longest]))

    def test_numbers_only_grow(self):
        self.assertTrue(databases_model.replaced_faults({"lumen_prod": 2}, PRODUCTS, previous={"lumen_prod": 3}))
        self.assertTrue(databases_model.replaced_faults({}, PRODUCTS, previous={"lumen_prod": 3}))
        self.assertEqual(databases_model.replaced_faults({"lumen_prod": 4}, PRODUCTS, previous={"lumen_prod": 3}), [])


class Files(unittest.TestCase):
    def write(self, root, name, text):
        path = root / "environments" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_read_from_the_repository(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.write(root, "products.yml", "products: [lumen]\n")
            self.write(root, "replaced.yml", "replaced:\n  lumen_staging: 2\n")
            self.write(root, "backups.yml", "drill_logins: true\n")
            self.assertEqual(databases_model.read_replaced(root), {"lumen_staging": 2})
            self.assertTrue(databases_model.read_drill_logins(root))
            built = databases_model.build(root)
            self.assertIn("lumen_staging_2", [d["name"] for d in built["mysql"]["databases"]])
            self.assertIn("drill_prod", [login["name"] for login in built["mysql"]["logins"]])

    def test_missing_files_mean_none(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(databases_model.read_replaced(Path(folder)), {})
            self.assertFalse(databases_model.read_drill_logins(Path(folder)))

    def test_the_switch_must_be_a_boolean(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.write(root, "backups.yml", "drill_logins: yes please\n")
            with self.assertRaises(TypeError):
                databases_model.read_drill_logins(root)

    def test_the_repository_files_are_valid(self):
        products = databases_model.read_products()
        self.assertEqual(databases_model.replaced_faults(databases_model.read_replaced(), products), [])
        databases_model.read_drill_logins()


if __name__ == "__main__":
    unittest.main()
