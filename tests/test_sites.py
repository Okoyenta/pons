"""scripts/sites.py: the hosted sites file and the deploy's plan (spec 009, data-model.md, contracts/sites-file.md)."""

import contextlib
import copy
import io
import json
import subprocess
import sys
import tempfile
import typing
import unittest
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import sites

ONE = "sha256:" + "1" * 64
TWO = "sha256:" + "2" * 64


def entry(**changes):
    fields = {
        "host": "blog.appliedintelligent.com",
        "on": "app",
        "image": f"docker.io/someone/blog@{ONE}",
        "tag": "1.4",
        "slot": 0,
        "port": 3000,
        "health": "/",
        "memory": "256m",
    }
    fields.update(changes)
    return {key: value for key, value in fields.items() if value is not None}


class Repository:
    """A scratch copy of the files sites.py reads. One folder serves every test: each writes what it needs first."""

    root = Path(tempfile.mkdtemp())
    written: typing.ClassVar[dict] = {}

    def __init__(self, entries=None, text=None):
        self.write(
            "inventory/group_vars/all.yml",
            {
                "site_domains": {"appliedintelligent.com": {"apex": False}, "mybrand.com": {"apex": True}},
                "reserved_hostnames": ["grafana.appliedintelligent.com"],
            },
        )
        self.write("environments/products.yml", {"products": ["lumen"]})
        for environment in ("staging", "prod"):
            self.write(f"environments/{environment}/config.yml", {"apps": {}})
        self.write(sites.SITES_FILE, text if text is not None else {"sites": entries or {}})

    def write(self, name, data):
        if self.written.get(name) == data:
            return
        self.written[name] = copy.deepcopy(data)
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    def faults(self):
        return sites.sites_faults(self.root)[0]


class Refusals(unittest.TestCase):
    def refused(self, key, reason, **changes):
        faults = Repository({"blog": entry(**changes)}).faults()
        self.assertEqual(len(faults), 1, faults)
        self.assertIn(f"sites.blog{key}", faults[0])
        self.assertIn(reason, faults[0])
        return faults[0]

    def test_the_repository_s_own_file_is_good(self):
        self.assertEqual(sites.sites_faults(ROOT)[0], [])

    def test_a_full_entry_is_good(self):
        full = entry(
            wait=120,
            settings={"TZ": "Europe/Berlin", "title": "A blog", "WORKERS": 2, "DEBUG": False},
            writable=["/var/cache/app", "/run"],
            accept=[{"id": "CVE-2026-12345", "reason": "not reachable", "digest": ONE}],
        )
        self.assertEqual(Repository({"blog": full}).faults(), [])

    def test_required_fields(self):
        for field in sorted(sites.REQUIRED):
            with self.subTest(field):
                self.refused(f".{field}", "required", **{field: None})

    def test_what_is_not_offered_says_so(self):
        for field in ("secrets", "database", "volumes"):
            with self.subTest(field):
                self.refused(f".{field}", "not offered yet", **{field: ["x"]})
        self.refused(".command", "unknown field", command=["sh"])

    def test_addresses(self):
        for host, reason in {
            "grafana.appliedintelligent.com": "already used",
            "lumen.appliedintelligent.com": "already used",
            "lumen-api-staging.appliedintelligent.com": "already used",
            "appliedintelligent.com": "not routed here",
            "a.b.appliedintelligent.com": "more than one level",
            "blog.example.org": "not on a domain",
            "blog.notappliedintelligent.com": "not on a domain",
            "Blog.appliedintelligent.com": "lower-case",
            "*.appliedintelligent.com": "lower-case",
            "a b.appliedintelligent.com": "lower-case",
        }.items():
            with self.subTest(host):
                self.refused(".host", reason, host=host)
        self.assertEqual(Repository({"brand": entry(host="mybrand.com")}).faults(), [])

    def test_an_app_s_address_is_taken_before_it_is_a_product(self):
        repository = Repository({"blog": entry(host="shop-api.appliedintelligent.com")})
        repository.write("environments/staging/config.yml", {"apps": {"shop": {}}})
        self.assertIn("already used", repository.faults()[0])

    def test_images_are_pinned_and_name_their_registry(self):
        for image in (
            "docker.io/someone/blog:1.4",
            "docker.io/someone/blog",
            f"someone/blog@{ONE}",
            f"docker.io/someone/blog:1.4@{ONE}",
            f"docker.io/someone/blog@{ONE[:-1]}",
            f"docker.io/someone/$(id)@{ONE}",
        ):
            with self.subTest(image):
                self.refused(".image", "@sha256:", image=image)

    def test_numbers_and_paths(self):
        for field, value in (
            ("slot", 50),
            ("slot", -1),
            ("slot", True),
            ("port", 0),
            ("port", "3000"),
            ("wait", 301),
            ("health", "health"),
            ("health", "/a b"),
            ("memory", "16m"),
            ("memory", "513m"),
            ("memory", "1g"),
            ("memory", 256),
            ("on", "page"),
            ("tag", 1.4),
        ):
            with self.subTest(field=field, value=value):
                self.refused(f".{field}", "must be", **{field: value})

    def test_a_setting_that_looks_like_a_secret_is_named_without_its_value(self):
        for name, value in (
            ("DB_PASSWORD", "hunter2hunter2"),
            ("api_key", "abcabcabc"),
            ("AUTH_TOKEN", "abcabcabc"),
            ("DB_PASS", "abcabcabc"),
            ("SENTRY_DSN", "abcabcabc"),
            ("UPSTREAM", "https://someone:abcabcabc@example.org"),
            ("NOTE", "ghp_" + "a" * 36),
            ("NOTE", "-----BEGIN " + "PRIVATE KEY-----"),
        ):
            with self.subTest(name):
                fault = self.refused(f".settings.{name}", "looks like a secret", settings={name: value})
                self.assertNotIn(value, fault)

    def test_other_settings(self):
        self.refused(".settings.A-B", "letters", settings={"A-B": "x"})
        self.refused(".settings.A", "single value", settings={"A": ["x"]})
        self.refused(".settings.A", "one line", settings={"A": "x\ny"})
        self.refused(".settings", "mapping", settings=["x"])

    def test_writable_folders(self):
        for folder in ("var", "/", "/a/../b", "/a,b", "/a:ro", "/proc/x", "/dev", "/tmp", "/tmp/x"):
            with self.subTest(folder):
                self.refused(".writable", folder, writable=[folder])
        self.refused(".writable", "at most", writable=[f"/f{number}" for number in range(9)])
        self.refused(".writable", "twice", writable=["/a", "/a"])

    def test_accepted_findings(self):
        good = {"id": "CVE-2026-12345", "reason": "not reachable", "digest": ONE}
        self.refused(".accept 1.id", "identifier", accept=[{**good, "id": "all"}])
        self.refused(".accept 1.reason", "required", accept=[{**good, "reason": " "}])
        self.refused(".accept 1.digest", "sha256", accept=[{**good, "digest": "latest"}])
        self.refused(".accept 1", "nothing else", accept=[{"id": "CVE-2026-12345"}])

    def test_names(self):
        for name in ("Blog", "1blog", "b", "a" * 32, "a_b"):
            with self.subTest(name):
                self.assertIn("name must be", Repository({name: entry()}).faults()[0])


class Together(unittest.TestCase):
    def test_memory_of_all_sites(self):
        def three(last):
            return {
                name: entry(host=f"{name}.mybrand.com", slot=slot, memory=memory)
                for slot, (name, memory) in enumerate((("one", "512m"), ("two", "256m"), ("three", last)))
            }

        self.assertEqual(Repository(three("256m")).faults(), [])
        faults = Repository(three("300m")).faults()
        self.assertEqual(len(faults), 1)
        self.assertIn("44 MB over", faults[0])
        self.assertEqual(sites.memory_left(three("256m"), without="one"), 512)

    def test_an_address_and_a_slot_belong_to_one_site(self):
        faults = Repository({"one": entry(), "two": entry()}).faults()
        self.assertEqual(len(faults), 2, faults)
        self.assertIn("sites.two.host", faults[0])
        self.assertIn("also used by one", faults[1])

    def test_a_name_given_twice(self):
        one = yaml.safe_dump({"blog": entry()}, sort_keys=False)
        text = "sites:\n" + "".join(f"  {line}\n" for line in (one + one).splitlines())
        self.assertIn("given twice", Repository(text=text).faults()[0])

    def test_the_contract_s_own_example(self):
        """Its first entry as a person writes it, `on:` unquoted, which plain YAML reads as true."""
        contract = (ROOT / "specs/009-hosted-sites/contracts/sites-file.md").read_text(encoding="utf-8")
        example = contract.split("```yaml\n")[1].split("  tracker:")[0].replace("<64 hex>", "1" * 64)
        self.assertIn("    on: app\n", example)
        repository = Repository(text=example)
        self.assertEqual(repository.faults(), [])
        self.assertEqual(sites.plan(repository.root)["programs"][0]["name"], "blog")

    def test_broken_files(self):
        for text, reason in (
            ("sites: [", "not valid YAML"),
            ("", "must hold sites"),
            ("sites:\n", "must hold sites"),
            ("sites: {}\nmore: 1\n", "must hold sites"),
            ("sites: {[a]: {}}\n", "not text"),
        ):
            with self.subTest(text):
                self.assertIn(reason, Repository(text=text).faults()[0])


class Plan(unittest.TestCase):
    def test_what_the_deploy_gets(self):
        repository = Repository({"blog": entry(slot=3, settings={"DEBUG": True, "A": 1})})
        program = sites.plan(repository.root)["programs"][0]
        self.assertEqual(program["project"], "site-blog")
        self.assertEqual(program["folder"], "/srv/pons/sites/blog")
        self.assertEqual(program["bridge"], "site-3")
        self.assertEqual(program["ports"], {"a": 21006, "b": 21007})
        self.assertEqual(program["settings"], {"A": "1", "DEBUG": "true"})
        self.assertEqual(program["wait"], 60)

    def test_the_label_changes_only_with_the_container(self):
        def label(**changes):
            return sites.plan(Repository({"blog": entry(**changes)}).root)["programs"][0]["config"]

        same = label()
        for changes in (
            {"host": "other.mybrand.com"},
            {"tag": "1.5"},
            {"health": "/up"},
            {"wait": 90},
            {"accept": [{"id": "CVE-2026-12345", "reason": "x", "digest": ONE}]},
        ):
            with self.subTest(changes):
                self.assertEqual(label(**changes), same)
        for changes in (
            {"image": f"docker.io/someone/blog@{TWO}"},
            {"port": 3001},
            {"memory": "128m"},
            {"settings": {"A": "x"}},
            {"writable": ["/run"]},
        ):
            with self.subTest(changes):
                self.assertNotEqual(label(**changes), same)

    def test_the_command(self):
        def run(*arguments):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = sites.main([str(argument) for argument in arguments])
            return code, out.getvalue(), err.getvalue()

        good = Repository({"blog": entry()})
        self.assertEqual(run(good.root), (0, "", ""))
        code, out, _ = run("--plan", good.root)
        self.assertEqual((code, json.loads(out)["memory_left"]), (0, 768))
        code, out, err = run("--plan", Repository({"blog": entry(port=0)}).root)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("sites.blog.port", err)
        self.assertEqual(run("--nothing")[0], 2)
        good.write("tests/data/other.yml", {"sites": {}})
        code, out, _ = run("--plan", "--file", "tests/data/other.yml", good.root)
        self.assertEqual((code, json.loads(out)["programs"]), (0, []))


class Changed(unittest.TestCase):
    """--changed: which images a pull request has to have checked (research.md R10)."""

    def test_only_images_the_base_never_held(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        path = root / sites.SITES_FILE
        path.parent.mkdir(parents=True)

        def git(*arguments):
            who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
            subprocess.run(["git", *who, *arguments], cwd=root, check=True, capture_output=True)

        def write(**entries):
            path.write_text(yaml.safe_dump({"sites": entries}), encoding="utf-8")

        def commit(**entries):
            write(**entries)
            git("add", ".")
            git("commit", "--quiet", "--message", "x")

        blog, newer = entry(), entry(image=f"docker.io/someone/blog@{TWO}")
        git("init", "--quiet")
        commit(blog=blog)
        commit(blog=newer)
        for entries, expected in (
            ({"blog": newer}, []),
            # A rollback, and a change of something else.
            ({"blog": blog}, []),
            ({"blog": newer | {"memory": "64m"}}, []),
            ({"blog": newer, "docs": blog}, ["docs"]),
            ({"blog": entry(image=f"docker.io/other/blog@{ONE}")}, ["blog"]),
        ):
            with self.subTest(expected=expected):
                write(**entries)
                self.assertEqual(sites.changed(root, "HEAD"), expected)


class Static(unittest.TestCase):
    """Entries with `on: pages` (US6): files at Cloudflare Pages, nothing on our servers."""

    IMAGE: typing.ClassVar[dict] = {
        "host": "docs.appliedintelligent.com",
        "on": "pages",
        "image": f"docker.io/someone/docs@{ONE}",
        "tag": "1.4",
        "files": "/usr/share/nginx/html",
        "published": "0a1b2c3d.site-docs.pages.dev",
    }
    SOURCE: typing.ClassVar[dict] = {
        "host": "docs.appliedintelligent.com",
        "on": "pages",
        "source": "https://github.com/someone/docs",
        "ref": "v1.2.0",
        "commit": "a" * 40,
        "build": "npm ci && npm run build",
        "output": "dist",
        "published": "0a1b2c3d.site-docs-x1y.pages.dev",
    }

    def faults(self, fields, **changes):
        fields = {key: value for key, value in {**fields, **changes}.items() if value is not None}
        return Repository({"docs": fields}).faults()

    def test_both_kinds_are_good(self):
        self.assertEqual(self.faults(self.IMAGE), [])
        self.assertEqual(self.faults(self.SOURCE), [])
        self.assertEqual(self.faults(self.SOURCE, build=None, ref=None, output="."), [])

    def test_refusals(self):
        for fields, field, value, reason in (
            (self.IMAGE, "files", None, "required"),
            (self.IMAGE, "files", "html", "full path"),
            (self.IMAGE, "files", "/a/../etc", "full path"),
            (self.IMAGE, "image", "docker.io/someone/docs:1.4", "tag alone"),
            (self.IMAGE, "port", 80, "does not belong"),
            (self.IMAGE, "memory", "64m", "does not belong"),
            (self.IMAGE, "build", "make", "does not belong"),
            (self.IMAGE, "secrets", ["x"], "not offered yet"),
            (self.IMAGE, "command", "sh", "unknown field"),
            (self.IMAGE, "published", None, "required"),
            (self.IMAGE, "published", "site-docs.pages.dev", "hex digits"),
            (self.IMAGE, "published", "0a1b2c3d.site-blog.pages.dev", "hex digits"),
            (self.IMAGE, "published", "0a1b2c3d.site-docs.pages.dev.example.org", "hex digits"),
            (self.IMAGE, "host", "grafana.appliedintelligent.com", "already used"),
            (self.SOURCE, "source", "http://github.com/someone/docs", "https address"),
            (self.SOURCE, "source", "https://me:pw@github.com/someone/docs", "https address"),
            (self.SOURCE, "source", "https://github.com/someone/--upload-pack=x", "https address"),
            (self.SOURCE, "commit", "abc1234", "40 hex digits"),
            (self.SOURCE, "commit", None, "required"),
            (self.SOURCE, "output", "../dist", "folder inside"),
            (self.SOURCE, "output", "/dist", "folder inside"),
            (self.SOURCE, "build", "a\nb", "one line"),
            (self.SOURCE, "build", "TOKEN=ghp_abc make", "secret"),
        ):
            with self.subTest(field=field, value=value):
                faults = self.faults(fields, **{field: value})
                self.assertEqual(len(faults), 1, faults)
                self.assertIn(f"sites.docs.{field}: ", faults[0])
                self.assertIn(reason, faults[0])
                self.assertNotIn("ghp_", faults[0])

    def test_one_origin(self):
        self.assertIn("needs image and files, or source", self.faults(self.IMAGE, image=None, files=None, tag=None)[0])
        both = self.faults(self.IMAGE, source="https://github.com/someone/docs")
        self.assertIn("needs image and files, or source", both[0])

    def test_a_program_takes_no_static_field(self):
        faults = Repository({"blog": entry(files="/html")}).faults()
        self.assertIn("only for a static site", faults[0])

    def test_the_plan_starts_nothing_for_it(self):
        repository = Repository({"docs": self.IMAGE, "blog": entry()})
        plan = sites.plan(repository.root)
        self.assertEqual([program["name"] for program in plan["programs"]], ["blog"])
        self.assertEqual(
            plan["pages"],
            [
                {
                    "name": "docs",
                    "project": "site-docs",
                    "host": "docs.appliedintelligent.com",
                    "health": "/",
                    "published": "0a1b2c3d.site-docs.pages.dev",
                }
            ],
        )
        self.assertEqual(plan["memory_left"], 1024 - 256)

    def test_removed_static_sites(self):
        now = Repository({"docs": self.IMAGE, "news": entry(host="news.mybrand.com")}).root
        before = {"docs": self.IMAGE, "news": self.IMAGE, "gone": self.SOURCE, "x; id": self.IMAGE, "app": entry()}
        with mock.patch.object(sites.versions, "git", return_value=yaml.safe_dump({"sites": before})):
            # news is a program now; app was never static.
            self.assertEqual(sites.removed_static(now, "abc"), ["gone", "news"])
        with mock.patch.object(sites.versions, "git", return_value="sites: ["):
            self.assertEqual(sites.removed_static(now, "abc"), [])


class Built(unittest.TestCase):
    """Programs fabrica built from source (US7)."""

    OURS: typing.ClassVar[dict] = {
        "image": f"fabrica/sites@{ONE}",
        "tag": None,
        "source": "https://github.com/someone/blog",
        "ref": "v2.1",
        "commit": "a" * 40,
    }

    def faults(self, **changes):
        return Repository({"blog": entry(**{**self.OURS, **changes})}).faults()

    def test_rules(self):
        self.assertEqual(self.faults(), [])
        for changes, reason in (
            ({"commit": None}, "commit: required"),
            ({"source": None}, "source: required"),
            ({"tag": "1"}, "tag: an image fabrica built has none"),
            ({"commit": "main"}, "commit: must be the full commit"),
            ({"image": f"fabrica/peel@{ONE}"}, "image: must be"),
        ):
            with self.subTest(changes=changes):
                self.assertTrue(any(reason in fault for fault in self.faults(**changes)))
        faults = Repository({"blog": entry(source="https://github.com/a/b", commit="a" * 40)}).faults()
        self.assertEqual(len(faults), 2)
        self.assertIn("only with an image fabrica built", faults[0])

    def test_the_plan_never_names_the_registry(self):
        program = sites.plan(Repository({"blog": entry(**self.OURS)}).root)["programs"][0]
        self.assertEqual(program["image"], f"${{SITES_REGISTRY}}sites@{ONE}")

    def test_protected(self):
        def file(digest):
            blog = {"blog": entry(**{**self.OURS, "image": f"fabrica/sites@{digest}"})} if digest else {}
            return yaml.safe_dump({"sites": {"news": entry(), **blog}})

        def lines(*history):
            texts = {f"c{number}": text for number, text in enumerate(history)}

            def git(_root, command, *rest):
                return "\n".join(texts) if command == "rev-list" else texts[rest[0].partition(":")[0]]

            with mock.patch.object(sites.versions, "git", git):
                return sites.protected("x", "main")

        self.assertEqual(lines(file(TWO), file(ONE)), [("blog", "current", TWO), ("blog", "previous", ONE)])
        self.assertEqual(lines(file(ONE), file(ONE)), [("blog", "current", ONE)])
        # Removed: what it held last, for a revert.
        self.assertEqual(lines(file(None), file(TWO), file(ONE)), [("blog", "previous", TWO)])
        self.assertEqual(lines(file(TWO), "sites: ["), [("blog", "current", TWO)])
        with self.assertRaises(ValueError):
            lines("sites: [", file(ONE))


if __name__ == "__main__":
    unittest.main()
