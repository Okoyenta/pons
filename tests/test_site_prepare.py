"""scripts/site_prepare.py: the entry a run writes, and what it refuses (spec 009, contracts/workflows.md)."""

import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import site_prepare
import sites

OLD = "sha256:" + "1" * 64
NEW = "sha256:" + "2" * 64
FILE = f"""# Hosted sites. A comment that stays.
sites:
  # The blog's own comment.
  blog:
    host: blog.appliedintelligent.com
    on: app
    image: docker.io/someone/blog@{OLD}
    tag: "1.4"
    slot: 0
    port: 3000
    health: /
    memory: 256m

  docs:   # kept as it is
    host: docs.appliedintelligent.com
    on: app
    image: docker.io/someone/docs@{OLD}
    slot: 2
    port: 80
    health: /up
    memory: 512m
"""


def look(**changes):
    def inspect(link):
        given = re.search(r"@(sha256:.*)", link)
        pinned = given.group(1) if given else NEW
        name = re.split(r"[@:]", link)[0]
        return {
            "image": f"{name}@{pinned}",
            "digest": pinned,
            "tag": None if given else link.rpartition(":")[2],
            "platforms": ["linux/arm64"],
            "size": 5_000_000,
            "user": "app",
            "volumes": [],
            "ports": [8080],
            "static": False,
        } | changes

    return inspect


class Prepare(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.write(sites.SITES_FILE, FILE)
        self.write(
            "inventory/group_vars/all.yml",
            yaml.safe_dump(
                {
                    "site_domains": {"appliedintelligent.com": {"apex": False}, "mybrand.com": {"apex": True}},
                    "reserved_hostnames": ["grafana.appliedintelligent.com"],
                }
            ),
        )
        self.write("environments/products.yml", "products: [lumen]\n")
        for environment in ("staging", "prod"):
            self.write(f"environments/{environment}/config.yml", "apps: {}\n")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def prepare(self, facts=None, found=None, **inputs):
        environment = {f"SITE_{key.upper()}": value for key, value in inputs.items()}
        return site_prepare.prepare(self.root, environment, look(**(facts or {})), lambda _image: found or {})

    def refused(self, reason, **inputs):
        with self.assertRaisesRegex(site_prepare.Refused, reason):
            self.prepare(**inputs)

    def test_a_new_entry(self):
        text, said = self.prepare(name="shop", host="shop.mybrand.com", image="ghcr.io/a/shop:2")
        self.assertTrue(text.startswith(FILE.rstrip("\n")))
        self.assertEqual(
            sites.read_sites(text)["shop"],
            {
                "host": "shop.mybrand.com",
                "on": "app",
                "image": f"ghcr.io/a/shop@{NEW}",
                "tag": "2",
                "slot": 1,
                "port": 8080,
                "health": "/",
                "memory": "256m",
            },
        )
        self.assertIn("\n    on: app\n", text[len(FILE) :])
        self.assertTrue(said.startswith("Put the site shop online at shop.mybrand.com\n"))
        self.assertNotIn("Warnings", said)

    def test_the_first_entry_of_an_empty_file(self):
        self.write(sites.SITES_FILE, "# Hosted sites.\nsites: {}\n")
        text, _ = self.prepare(name="shop", host="shop.mybrand.com", image="ghcr.io/a/shop:2")
        self.assertTrue(text.startswith("# Hosted sites.\nsites:\n  shop:\n"))
        self.assertEqual(sites.read_sites(text)["shop"]["slot"], 0)

    def test_a_change_touches_what_was_given_and_no_other_line(self):
        text, said = self.prepare(name="blog", image="docker.io/someone/blog:1.5")
        self.assertEqual(text, FILE.replace(f"blog@{OLD}", f"blog@{NEW}").replace('"1.4"', "'1.5'"))
        self.assertIn("(tag 1.5)", said)

    def test_a_change_without_an_image_keeps_it_and_its_tag_and_scans_nothing(self):
        environment = {"SITE_NAME": "blog", "SITE_MEMORY": "128m"}
        text, _ = site_prepare.prepare(self.root, environment, look(), self.fail)
        entry = sites.read_sites(text)["blog"]
        self.assertEqual((entry["memory"], entry["tag"]), ("128m", "1.4"))
        self.assertTrue(entry["image"].endswith(OLD))

    def test_the_images_volumes_become_writable(self):
        text, _ = self.prepare(facts={"volumes": ["/data", "/tmp"]}, name="blog", more="writable: [/cache]")
        self.assertEqual(sites.read_sites(text)["blog"]["writable"], ["/cache", "/data"])

    def test_settings_keep_their_text(self):
        text, _ = self.prepare(name="blog", more='settings: {A: "x: #1 \'q\' $B", ON: "yes"}')
        self.assertEqual(sites.read_sites(text)["blog"]["settings"], {"A": "x: #1 'q' $B", "ON": "yes"})

    def test_a_finding_is_refused_then_accepted_for_the_pinned_image(self):
        inputs = {"name": "blog", "image": "docker.io/someone/blog:1.5", "found": {"CVE-2026-0001": "openssl"}}
        self.refused("critical vulnerability CVE-2026-0001", **inputs)
        text, said = self.prepare(**inputs, more="accept: [{id: CVE-2026-0001, reason: not reachable}]")
        accepted = sites.read_sites(text)["blog"]["accept"]
        self.assertEqual(accepted, [{"id": "CVE-2026-0001", "reason": "not reachable", "digest": NEW}])
        self.assertIn("CVE-2026-0001 in openssl: not reachable", said)
        # The next image needs its own acceptance.
        self.write(sites.SITES_FILE, text)
        inputs["image"] = "docker.io/someone/blog@sha256:" + "3" * 64
        self.refused("critical vulnerability", **inputs)

    def test_warnings_are_in_the_message(self):
        _, said = self.prepare(facts={"user": "root", "static": True}, name="blog", image="docker.io/someone/blog:1.5")
        for words in ("administrator", "static files", "sign-in and product addresses"):
            self.assertIn(words, said)

    def test_refused_before_any_download(self):
        def never(_link):
            self.fail("asked the registry")

        new = {"name": "shop", "host": "shop.mybrand.com", "image": "ghcr.io/a/shop:2"}
        for reason, changes in (
            ("^name", {"name": "Shop!"}),
            ("^host: .*already used by terra", {"host": "grafana.appliedintelligent.com"}),
            ("^host: .*not on a domain", {"host": "shop.example.com"}),
            ("^host: .*more than one level", {"host": "a.b.mybrand.com"}),
            ("^host: .*also used by blog", {"host": "blog.appliedintelligent.com"}),
            ("^host: required", {"host": ""}),
            ("^memory: 257m does not fit: 256 MB are left", {"memory": "257m"}),
            ("^port", {"port": "80; id"}),
            ("^more: not valid", {"more": "{a"}),
            ("^more: may hold", {"more": "secrets: [A]"}),
            ("DB_PASSWORD: looks like a secret", {"more": "settings: {DB_PASSWORD: made-up}"}),
        ):
            environment = {f"SITE_{key.upper()}": value for key, value in (new | changes).items()}
            with self.subTest(reason=reason), self.assertRaisesRegex(site_prepare.Refused, reason) as caught:
                site_prepare.prepare(self.root, environment, never, never)
            self.assertNotIn("made-up", str(caught.exception))

    def test_refused_after_looking(self):
        new = {"name": "shop", "host": "shop.mybrand.com", "image": "ghcr.io/a/shop:2"}
        self.refused("cannot be converted", facts={"platforms": ["linux/amd64"]}, **new)
        self.refused("at most 1 GB", facts={"size": 2 * 10**9}, **new)
        self.refused("^port: required", facts={"ports": [80, 443]}, **new)
        self.refused("nothing to change", name="blog")
        self.refused("nothing to change", name="blog", memory="256m")

    def test_a_hostile_input_is_text_and_writes_nothing(self):
        for value in ("$(id)", "`id`", "a\n::error::x", "'; rm -rf / #", '"'):
            for field in ("name", "host", "image", "health"):
                inputs = {"name": "shop", "host": "shop.mybrand.com", "image": "ghcr.io/a/shop:2", field: value}
                environment = {f"SITE_{key.upper()}": text for key, text in inputs.items()}
                with (
                    self.subTest(field=field, value=value),
                    self.assertRaises((site_prepare.Refused, site_prepare.site_image.Refused)),
                ):
                    site_prepare.prepare(self.root, environment, site_prepare.site_image.parse, None)

    def test_a_refusal_ends_the_summary_with_its_reason(self):
        summary = self.root / "summary"
        environment = {"SITES_ROOT": str(self.root), "GITHUB_STEP_SUMMARY": str(summary), "SITE_NAME": "blog"}
        environment |= {"SITE_HOST": "a\n::error::b", "SITE_MESSAGE": os.devnull}
        self.assertEqual(site_prepare.main(environment), 1)
        last = summary.read_text(encoding="utf-8").splitlines()[-1]
        self.assertTrue(last.startswith("host:"), last)
        self.assertNotIn("::error::", last)
        self.assertEqual((self.root / sites.SITES_FILE).read_text(encoding="utf-8"), FILE)


if __name__ == "__main__":
    unittest.main()
