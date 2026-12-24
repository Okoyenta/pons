"""roles/backups/files/pons-backup without a server: counting, names, manifests, reports, the drill and restore rules
(spec 005, contracts/jobs.md, research.md R3, R4, R6, R8, R9).

Every outside action (Docker, the store, the heartbeat) is replaced by a fake that keeps what it was given, so the
tests can say what was stored, what was reported and what was printed.
"""

import contextlib
import datetime
import importlib.machinery
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests/data/backups"
_loader = importlib.machinery.SourceFileLoader("pons_backup", str(ROOT / "roles/backups/files/pons-backup"))
_spec = importlib.util.spec_from_loader("pons_backup", _loader)
pb = importlib.util.module_from_spec(_spec)
_loader.exec_module(pb)

SECRET = "Sentinel-Password-1234567890-abcdefghij"
ADDRESS = "https://uptime.example/api/v1/heartbeat/SENTINEL-ADDRESS"
NOW = datetime.datetime(2026, 12, 24, 2, 0, 3, tzinfo=datetime.UTC)


def count(engine, text):
    counter = pb.COUNTERS[engine]()
    for line in io.BytesIO(text.encode()):
        counter.feed(line)
    return counter


class Counting(unittest.TestCase):
    """research.md R3; data-model.md Manifest.tables, Manifest.views."""

    def test_mysql_dump(self):
        counter = count("mysql", (DATA / "mysql-skip-extended.sql").read_text(encoding="utf-8"))
        self.assertEqual(counter.tables, {"items": 3, "empty": 0, "odd`name": 1})
        self.assertEqual(counter.views, {"item_view"})

    def test_postgres_dump(self):
        counter = count("postgres", (DATA / "postgres-plain.sql").read_text(encoding="utf-8"))
        self.assertEqual(
            counter.tables,
            {"public.items": 2, "public.events": 0, "public.events_2026": 1, "public.empty": 0, 'public."Odd Name"': 1},
        )
        self.assertEqual(counter.views, {"public.item_view"})

    def test_definer_removed(self):
        line = b"/*!50013 DEFINER=`lumen_prod`@`10.10.0.0/255.255.0.0` SQL SECURITY DEFINER */\n"
        self.assertEqual(pb.strip_definer(line), b"/*!50013 SQL SECURITY DEFINER */\n")
        self.assertEqual(pb.strip_definer(b"INSERT INTO `t` VALUES (1);\n"), b"INSERT INTO `t` VALUES (1);\n")
        self.assertEqual(pb.prepare_line("postgres", b"COMMENT ON EXTENSION vector IS 'x';\n"), b"")
        self.assertEqual(pb.prepare_line("postgres", b"1\tCOMMENT ON EXTENSION\n"), b"1\tCOMMENT ON EXTENSION\n")


class Errors(unittest.TestCase):
    """contracts/jobs.md "What it prints": one line, the one that names the error."""

    def test_the_error_line_not_a_notice_before_it(self):
        stderr = (
            '2026/12/24 10:03:28 NOTICE: Config file "/config/rclone/rclone.conf" not found - using defaults\n'
            "2026/12/24 10:03:28 ERROR : : error listing: directory not found\n"
            "2026/12/24 10:03:28 Failed to lsf with 2 errors: last error was: directory not found\n"
        )
        self.assertEqual(pb.first_line(stderr), "2026/12/24 10:03:28 ERROR : : error listing: directory not found")
        self.assertTrue(pb.StoreError(stderr).missing)
        self.assertEqual(pb.first_line("just one line\nsecond"), "just one line")
        self.assertEqual(pb.first_line(""), "no message")

    def test_no_quoted_value_survives(self):
        # FR-028: these lines reach public run logs.
        cases = {
            "ERROR 1062 (23000) at line 52: Duplicate entry 'ann@example.com' for key 'users.email'": "ERROR 1062 (23000) at line 52: Duplicate entry '…'",
            "ERROR 1062: Duplicate entry 'ann O'Brien' for key 'users.email'": "ERROR 1062: Duplicate entry '…'",
            'ERROR:  duplicate key value violates unique constraint "users_email_key"\nDETAIL:  Key (email)=(ann@x) exists.': 'ERROR:  duplicate key value violates unique constraint "…"',
            "DETAIL:  Key (email)=(ann@x (2)) already exists.": "DETAIL:  Key (email)=(…) already exists.",
            "ERROR 1366: Incorrect string value: 'it\\'s secret' for column": "ERROR 1366: Incorrect string value: '…' for column",
            'ERROR: invalid input syntax: "secret and more': 'ERROR: invalid input syntax: "…"',
        }
        for text, shown in cases.items():
            with self.subTest(text=text):
                self.assertEqual(pb.client_error(text), shown)
                self.assertNotIn("ann", pb.client_error(text))
                self.assertNotIn("secret", pb.client_error(text))
                self.assertNotIn("ann", str(pb.StoreError(text)))
        self.assertEqual(pb.first_line("the manifest's SHA-256"), "the manifest's SHA-256", "own messages are kept")


class Reboot(unittest.TestCase):
    """FR-007, SC-007: every run ends 10 minutes before the server's daily reboot."""

    def at(self, hour, minute):
        return datetime.datetime(2026, 12, 25, hour, minute, tzinfo=datetime.UTC)

    def test_seconds_left(self):
        self.assertEqual(pb.seconds_before_reboot("04:30", self.at(3, 0)), 80 * 60)
        self.assertEqual(pb.seconds_before_reboot("04:30", self.at(4, 25)), -5 * 60, "inside the margin: no time left")
        self.assertEqual(pb.seconds_before_reboot("04:30", self.at(4, 30)), 24 * 3600 - 10 * 60, "the next is tomorrow")
        self.assertIsNone(pb.seconds_before_reboot(None, self.at(3, 0)))

    def test_every_nightly_job_has_time_before_the_reboot(self):
        # The timers' starts (scripts/databases_model.py) leave each job MIN_RUN or more before workers' 04:30 reboot.
        for start in ("02:00", "02:30", "02:45", "03:00"):
            hour, minute = (int(part) for part in start.split(":"))
            self.assertGreater(pb.seconds_before_reboot("04:30", self.at(hour, minute)), pb.MIN_RUN, start)

    def test_read_from_the_settings(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            self.assertIsNone(pb.reboot_of(folder))
            (folder / "a.json").write_text("not json", encoding="utf-8")
            (folder / "b.json").write_text('{"reboot": "04:30"}', encoding="utf-8")
            self.assertEqual(pb.reboot_of(folder), "04:30")

    def test_no_start_too_close_to_the_reboot(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "mysql-prod.json").write_text('{"reboot": "04:30"}', encoding="utf-8")
            out = io.StringIO()
            with (
                mock.patch.object(pb, "seconds_before_reboot", return_value=60),
                mock.patch.object(pb, "lock") as lock,
                contextlib.redirect_stdout(out),
                contextlib.redirect_stderr(out),
            ):
                self.assertEqual(pb.main(["dump", "mysql-prod"], folder), pb.REFUSED)
            lock.assert_not_called()
            self.assertIn("too close to the 04:30 UTC reboot", out.getvalue())


class Names(unittest.TestCase):
    """research.md R4; data-model.md Backup (object pair).Copy, Backup (object pair).Manifest."""

    def test_names(self):
        self.assertEqual(
            pb.object_names("mysql", "lumen_prod", NOW),
            ("mysql/lumen_prod/20261224T020003Z.sql.zst", "mysql/lumen_prod/20261224T020003Z.json"),
        )
        self.assertEqual(pb.parse_name("postgres/ai_prod/20261224T020003Z.sql.zst")[2], NOW)
        for bad in ("mysql/lumen_prod/20261224.sql.zst", "other/x/20261224T020003Z.json", "mysql/../x.json"):
            self.assertIsNone(pb.parse_name(bad))

    def test_newest_copy_needs_its_manifest(self):
        names = [
            "mysql/lumen_prod/20261222T020001Z.sql.zst",
            "mysql/lumen_prod/20261222T020001Z.json",
            "mysql/lumen_prod/20261223T020001Z.sql.zst",
            "mysql/lumen_prod/20261223T020001Z.json",
            "mysql/lumen_prod/20261224T020001Z.sql.zst",
            "mysql/peel_prod/20261225T020001Z.sql.zst",
        ]
        self.assertEqual(pb.newest_copy(names, "mysql", "lumen_prod"), "mysql/lumen_prod/20261223T020001Z.sql.zst")
        self.assertIsNone(pb.newest_copy(names, "mysql", "peel_prod"))

    def test_manifest_fields(self):
        counter = count("mysql", (DATA / "mysql-skip-extended.sql").read_text(encoding="utf-8"))
        job = {"engine": "mysql", "environment": "prod"}
        body = pb.manifest(
            job, "keycloak", NOW, "mysql/keycloak/x.sql.zst", "ab", 10, 99, counter, "utf8mb4_bin", {}, 1.25
        )
        self.assertEqual(
            set(body),
            {
                "format",
                "engine",
                "database",
                "environment",
                "taken_at",
                "object",
                "sha256",
                "compressed_bytes",
                "plain_bytes",
                "collation",
                "tables",
                "views",
                "client",
                "server",
                "duration_seconds",
            },
        )
        self.assertEqual(body["environment"], "shared")
        self.assertEqual(body["taken_at"], "20261224T020003Z")

    def test_compare(self):
        self.assertEqual(pb.compare({"a": 1, "b": 0}, {"a": 1, "b": 0}), [])
        self.assertEqual(
            pb.compare({"a": 1, "b": 0}, {"a": 2, "c": 0}),
            ["a: 2 rows, the copy had 1", "b: missing after the restore", "c: not in the copy"],
        )


class FakeProcess:
    def __init__(self, lines=b"", code=0, err=b""):
        self.stdout = io.BytesIO(lines)
        self.stderr = io.BytesIO(err)
        self.code = code

    def wait(self):
        return self.code


class FakeCompressor:
    """Stands in for zstd: writes what it is given, unchanged."""

    def __init__(self, path):
        self.handle = path.open("wb")
        self.stdin = self.handle

    def wait(self):
        return 0


class FakeTools:
    def __init__(self, config, store, dumps, fail=()):
        self.config = config
        self.store = store
        self.dumps = dumps
        self.fail = set(fail)
        self.queries = []
        self.loaded = {}
        self.databases = {}

    def exists(self, name):
        return name in self.store

    def dump(self, database):
        if database in self.fail:
            return FakeProcess(code=2, err=b"mysqldump: Got error: 1049: Unknown database\nmore detail\n")
        return FakeProcess(self.dumps[database])

    def compressor(self, path):
        compressor = FakeCompressor(path)
        return compressor, compressor.handle

    def upload(self, path, name):
        if name in self.store:
            raise RuntimeError("exists")
        self.store[name] = path.read_bytes()

    def download(self, name, path):
        path.write_bytes(self.store[name])

    def list(self, folder):
        return [name for name in self.store if name.startswith(folder + "/")]

    def collation(self, database):
        return "utf8mb4_0900_ai_ci" if self.config["engine"] == "mysql" else None

    def versions(self):
        return {"client": "fake", "server": "fake"}

    def store_bytes(self):
        return sum(len(v) for v in self.store.values())

    def query(self, sql, login, database=None):
        self.queries.append((sql, login, database))
        if sql.startswith("CREATE DATABASE"):
            self.databases[sql.split()[2].strip('`"')] = True
        if sql.startswith("DROP DATABASE"):
            self.databases.pop(sql.split()[4].strip('`"'), None)
        if "information_schema.tables" in sql or "pg_class" in sql:
            return list(self.loaded.get(database, {}).keys())
        if sql.startswith("SELECT * FROM ("):
            rows = self.loaded.get(database, {})
            return [f"{i}\t{n}" for i, n in enumerate(rows.values())]
        return []

    def load(self, source, login, database):
        text = source.read_bytes()
        counter = pb.COUNTERS[self.config["engine"]]()
        for line in io.BytesIO(text):
            counter.feed(line)
        self.loaded[database] = dict(counter.tables)

    def free_disk(self):
        return 10**12

    def mysql_used(self):
        return 10**9


def job(engine="mysql", environment="prod", databases=("lumen_prod", "keycloak"), credentials="/nowhere"):
    return {
        "job": f"{engine}-{environment}",
        "engine": engine,
        "environment": environment,
        "credentials": credentials,
        "store": f"ai-backups-{environment}",
        "heartbeat": f"{engine}_{environment}",
        "databases": list(databases),
        "restorable": list(databases),
        "login": f"backup_{environment}",
        "image": "image",
        "rclone_image": "rclone",
    }


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.metrics = self.tmp / "metrics"
        self.credentials = self.tmp / "credentials"
        self.credentials.mkdir()
        patcher = mock.patch.object(pb, "WORK", self.tmp / "work")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.beats = []

    def beat(self, config, succeeded):
        self.beats.append((config["heartbeat"], succeeded))
        return True

    def run_dump(self, config, tools, rehearse=False):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = pb.command_dump(
                config, tools, rehearse, now=lambda: NOW, clock=lambda: 1_000_000, metrics=self.metrics, beat=self.beat
            )
        return code, out.getvalue()


class Dumps(Base):
    def setUp(self):
        super().setUp()
        self.config = job(credentials=str(self.credentials))
        (self.credentials / "heartbeat-mysql_prod").write_text(ADDRESS)
        sample = (DATA / "mysql-skip-extended.sql").read_bytes()
        self.store = {}
        self.tools = FakeTools(self.config, self.store, {"lumen_prod": sample, "keycloak": sample})

    def test_every_database_stored_then_one_success(self):
        code, out = self.run_dump(self.config, self.tools)
        self.assertEqual(code, 0, out)
        self.assertEqual(
            sorted(self.store),
            [
                "mysql/keycloak/20261224T020003Z.json",
                "mysql/keycloak/20261224T020003Z.sql.zst",
                "mysql/lumen_prod/20261224T020003Z.json",
                "mysql/lumen_prod/20261224T020003Z.sql.zst",
            ],
        )
        body = json.loads(self.store["mysql/lumen_prod/20261224T020003Z.json"])
        self.assertEqual(body["tables"], {"empty": 0, "items": 3, "odd`name": 1})
        self.assertEqual(self.beats, [("mysql_prod", True)])
        text = (self.metrics / "backup-mysql-prod.prom").read_text()
        self.assertIn('pons_backup_last_result{backup="mysql-prod"} 1', text)
        self.assertIn('pons_backup_last_success_timestamp_seconds{backup="mysql-prod"} 1000000', text)
        self.assertIn('pons_backup_database_ok{backup="mysql-prod",database="keycloak"} 1', text)
        self.assertIn('pons_backup_store_bytes{store="prod"}', (self.metrics / "backup-store-prod.prom").read_text())
        self.assertFalse(any((self.tmp / "work").iterdir()), "the work folder is emptied")

    def test_one_database_fails_the_others_are_stored_and_nothing_is_reported(self):
        # FR-008, SC-006
        self.tools.fail = {"lumen_prod"}
        code, out = self.run_dump(self.config, self.tools)
        self.assertEqual(code, 1)
        self.assertEqual(sorted(n.split("/")[1] for n in self.store), ["keycloak", "keycloak"])
        self.assertEqual(self.beats, [("mysql_prod", False)])
        self.assertIn("database=lumen_prod step=failed", out)
        self.assertIn("Unknown database", out)
        self.assertNotIn("more detail", out, "only the client's first line")
        text = (self.metrics / "backup-mysql-prod.prom").read_text()
        self.assertIn('pons_backup_last_result{backup="mysql-prod"} 0', text)
        self.assertIn('pons_backup_database_ok{backup="mysql-prod",database="lumen_prod"} 0', text)

    def test_a_failure_keeps_the_last_success(self):
        self.run_dump(self.config, self.tools)
        self.tools.fail = {"keycloak"}
        with mock.patch.object(pb, "object_names", lambda e, d, t: (f"{e}/{d}/later.sql.zst", f"{e}/{d}/later.json")):
            self.run_dump(self.config, self.tools)
        self.assertIn(
            'pons_backup_last_success_timestamp_seconds{backup="mysql-prod"} 1000000',
            (self.metrics / "backup-mysql-prod.prom").read_text(),
        )

    def test_an_existing_name_is_never_replaced(self):
        # research.md R4, US3 scenario 4
        self.store["mysql/lumen_prod/20261224T020003Z.sql.zst"] = b"older"
        code, out = self.run_dump(self.config, self.tools)
        self.assertEqual(code, 1)
        self.assertEqual(self.store["mysql/lumen_prod/20261224T020003Z.sql.zst"], b"older")
        self.assertIn("exists in the store", out)
        self.assertEqual(self.beats, [("mysql_prod", False)])

    def test_a_value_in_a_clients_error_is_not_printed(self):
        # FR-028
        self.tools.dump = lambda database: FakeProcess(code=2, err=b"ERROR 1062: Duplicate entry 'ann@x' for key 'k'\n")
        code, out = self.run_dump(self.config, self.tools)
        self.assertEqual(code, 1)
        self.assertNotIn("ann@x", out)
        self.assertIn("Duplicate entry '…'", out)

    def test_stopped_at_the_deadline_every_database_left_fails(self):
        # FR-007: the reboot's deadline ends the run; nothing half made is stored, and success is not reported.
        def stopped(database):
            raise pb.Deadline("stopped before the server's reboot")

        self.tools.dump = stopped
        code, out = self.run_dump(self.config, self.tools)
        self.assertEqual(code, 1)
        self.assertEqual(self.store, {})
        self.assertEqual(self.beats, [("mysql_prod", False)])
        for database in self.config["databases"]:
            self.assertIn(f"database={database} step=failed", out)
        self.assertIn("stopped before the server's reboot", out)

    def test_rehearsed_failure_stores_nothing(self):
        # research.md R16
        code, out = self.run_dump(self.config, self.tools, rehearse=True)
        self.assertEqual(code, 1)
        self.assertEqual(self.store, {})
        self.assertEqual(self.beats, [("mysql_prod", False)])
        self.assertIn("rehearsed failure", out)

    def test_a_missing_address_stops_before_any_dump(self):
        (self.credentials / "heartbeat-mysql_prod").unlink()
        with self.assertRaises(pb.Usage):
            self.run_dump(self.config, self.tools)
        self.assertEqual(self.store, {})

    def test_no_secret_in_any_output(self):
        # contracts/jobs.md "What it prints"; SC-009
        (self.credentials / "mysql.cnf").write_text(f"[client]\nuser=backup_prod\npassword={SECRET}\n")
        self.tools.fail = {"keycloak"}
        _code, out = self.run_dump(self.config, self.tools)
        for value in (SECRET, ADDRESS, "SENTINEL-ADDRESS"):
            self.assertNotIn(value, out)
        for path in self.metrics.iterdir():
            self.assertNotIn(SECRET, path.read_text())


class Heartbeats(Base):
    """research.md R6; contracts/jobs.md "Heartbeat calls"."""

    def config(self, key="postgres_staging"):
        (self.credentials / f"heartbeat-{key}").write_text(ADDRESS + "\n")
        return {"heartbeat": key, "credentials": str(self.credentials), "environment": "staging"}

    def test_success_and_failure_addresses(self):
        called = []

        class Answer:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

        def opener(url, timeout):
            called.append(url)
            return Answer()

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertTrue(pb.heartbeat(self.config(), True, opener=opener, sleep=lambda s: None))
            self.assertTrue(pb.heartbeat(self.config(), False, opener=opener, sleep=lambda s: None))
        self.assertEqual(called, [ADDRESS, ADDRESS + "/fail"])
        self.assertNotIn("SENTINEL", out.getvalue())

    def test_three_more_tries(self):
        pauses, tries = [], []

        def opener(url, timeout):
            tries.append(url)
            raise OSError("no route")

        with contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(pb.heartbeat(self.config(), True, opener=opener, sleep=pauses.append))
        self.assertEqual(pauses, [10, 30, 90])
        self.assertEqual(len(tries), 4)

    def test_uat_has_none(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertTrue(pb.heartbeat({"heartbeat": None, "credentials": "/x"}, True, opener=None))
        self.assertIn("none on uat", out.getvalue())


class Drill(Base):
    """research.md R8; US4."""

    def setUp(self):
        super().setUp()
        self.drill = {"job": "restore-drill", "jobs": ["mysql-prod"], "heartbeat": "restore_drill"}
        self.drill["credentials"] = str(self.credentials)
        (self.credentials / "heartbeat-restore_drill").write_text(ADDRESS)
        (self.credentials / "heartbeat-mysql_prod").write_text(ADDRESS)
        self.config = job(credentials=str(self.credentials))
        sample = (DATA / "mysql-skip-extended.sql").read_bytes()
        self.store = {}
        self.tools = FakeTools(self.config, self.store, {"lumen_prod": sample, "keycloak": sample})
        Base.run_dump(self, self.config, self.tools)
        self.beats.clear()

    def run_drill(self, clock=1_000_000 + 3600):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = pb.command_drill(
                self.drill,
                [self.config],
                lambda c: self.tools,
                clock=lambda: clock,
                metrics=self.metrics,
                beat=self.beat,
            )
        return code, out.getvalue()

    def stamp(self):
        return NOW.timestamp()

    def test_restores_checks_removes_and_reports(self):
        code, out = self.run_drill(clock=self.stamp() + 3600)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.beats, [("restore_drill", True)])
        self.assertEqual(set(self.tools.loaded), {"lumen_prod_drill", "keycloak_drill"})
        self.assertEqual(self.tools.databases, {}, "every scratch database removed")
        first = [q for q in self.tools.queries if q[0].startswith(("DROP", "CREATE"))][:2]
        self.assertTrue(all(q[0].startswith("DROP DATABASE IF EXISTS") for q in first), "leftovers removed first")
        self.assertTrue(all(q[1] == ("drill",) for q in self.tools.queries), "only as the drill's login")
        self.assertIn(
            "pons_restore_drill_scratch_since_seconds 0",
            (self.metrics / "backup-restore-drill-scratch.prom").read_text(),
        )

    def test_stopped_at_the_deadline_still_removes_every_scratch_database(self):
        # FR-023, FR-007: the reboot's deadline reaches the drill while it restores its second database.
        original = self.tools.load

        def stopped(source, login, database):
            if database == "keycloak_drill":
                raise pb.Deadline("stopped before the server's reboot")
            return original(source, login, database)

        self.tools.load = stopped
        code, out = self.run_drill(clock=self.stamp() + 3600)
        self.assertEqual(code, 1)
        self.assertEqual(self.tools.databases, {}, "every scratch database removed")
        self.assertEqual(self.beats, [("restore_drill", False)])
        self.assertIn("stopped before the server's reboot", out)
        self.assertIn("step=done result=failure", out)
        text = (self.metrics / "backup-restore-drill.prom").read_text()
        self.assertIn('pons_backup_database_ok{backup="restore-drill",database="lumen_prod"} 1', text)
        self.assertIn('pons_backup_database_ok{backup="restore-drill",database="keycloak"} 0', text, "named unchecked")
        self.assertIn(
            "pons_restore_drill_scratch_since_seconds 0",
            (self.metrics / "backup-restore-drill-scratch.prom").read_text(),
        )

    def test_an_old_copy_fails_that_database(self):
        code, out = self.run_drill(clock=self.stamp() + 27 * 3600)
        self.assertEqual(code, 1)
        self.assertIn("no copy from last night", out)
        self.assertEqual(self.beats, [("restore_drill", False)])

    def test_a_count_mismatch_fails_and_names_the_table(self):
        original = self.tools.load

        def short_load(source, login, database):
            original(source, login, database)
            self.tools.loaded[database]["items"] -= 1

        self.tools.load = short_load
        code, out = self.run_drill(clock=self.stamp() + 3600)
        self.assertEqual(code, 1)
        self.assertIn("items: 2 rows, the copy had 3", out)
        self.assertEqual(self.tools.databases, {}, "removed after a failure too")
        self.assertEqual(self.beats, [("restore_drill", False)])

    def test_a_changed_copy_fails(self):
        name = "mysql/keycloak/20261224T020003Z.sql.zst"
        self.store[name] = self.store[name] + b"-- changed\n"
        code, out = self.run_drill(clock=self.stamp() + 3600)
        self.assertEqual(code, 1)
        self.assertIn("SHA-256", out)

    def test_no_answer_from_prometheus_restores_nothing(self):
        self.tools.mysql_used = mock.Mock(side_effect=OSError("refused"))
        code, out = self.run_drill(clock=self.stamp() + 3600)
        self.assertEqual(code, 1)
        self.assertEqual(self.tools.loaded, {})
        self.assertIn("free space is unknown", out)


class RestoreRules(unittest.TestCase):
    """contracts/jobs.md "Restore rules"; data-model.md Replacement number.Effect."""

    def test_rules(self):
        prod = job()
        prod["restorable"] = ["lumen_prod", "lumen_prod_2", "keycloak"]
        staging = job(environment="staging", databases=["lumen_staging"])
        self.assertEqual(pb.check_restore_target(prod, "lumen_prod", "lumen_prod_drill"), "drill")
        self.assertEqual(pb.check_restore_target(prod, "lumen_prod", "lumen_prod_2"), "own")
        self.assertEqual(pb.check_restore_target(staging, "lumen_staging", "lumen_staging"), "own")
        refused = [
            (prod, "lumen_prod", "lumen_staging"),
            (prod, "keycloak", "lumen_staging"),
            (staging, "lumen_staging", "lumen_prod"),
            (staging, "lumen_staging", "lumen_staging_drill"),
            (prod, "lumen_prod", "somewhere_else"),
            (prod, "lumen_prod", "Bad-Name"),
            (prod, "peel_prod", "peel_prod_drill"),
        ]
        for config, database, into in refused:
            with self.subTest(database=database, into=into), self.assertRaises(pb.Refused):
                pb.check_restore_target(config, database, into)

    def test_a_database_holding_tables_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            config = job(credentials=folder)
            store = {}
            tools = FakeTools(config, store, {"lumen_prod": (DATA / "mysql-skip-extended.sql").read_bytes()})
            tools.list = lambda f: list(store)
            with mock.patch.object(pb, "WORK", Path(folder) / "work"), contextlib.redirect_stdout(io.StringIO()):
                pb.dump_one(config, tools, "lumen_prod", Path(folder), lambda: NOW)
                tools.loaded["lumen_prod"] = {"items": 3}
                with self.assertRaises(pb.Refused):
                    pb.command_restore(config, tools, "lumen_prod", "lumen_prod", "latest", "/run/x.cnf", "lumen_prod")


class Metrics(unittest.TestCase):
    def test_labels_are_bounded(self):
        text = pb.metrics_text("mysql-prod", 1, True, 2.0, 3, {"lumen_prod": True}, 1)
        for line in text.splitlines():
            if not line.startswith("#"):
                labels = line[line.index("{") + 1 : line.index("}")]
                self.assertLessEqual({part.split("=")[0] for part in labels.split(",")}, {"backup", "database"})


if __name__ == "__main__":
    unittest.main()
