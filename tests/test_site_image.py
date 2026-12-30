"""scripts/site_image.py: pinning and checking an image (spec 009, research.md R10, R11). A stand-in registry: no network."""

import copy
import hashlib
import io
import json
import sys
import tarfile
import typing
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import site_image


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def archive(*names):
    held = io.BytesIO()
    with tarfile.open(fileobj=held, mode="w:gz") as tar:
        for name in names:
            tar.addfile(tarfile.TarInfo(name))
    return held.getvalue()


class Shelf:
    """The documents of one stand-in registry, by reference."""

    def __init__(self):
        self.held = {}

    def put(self, data, *names):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        for name in (digest(body), *names):
            self.held[name] = body
        return digest(body)

    def image(self, architecture="arm64", size=1000, layer=None, **config):
        settings = self.put({"os": "linux", "architecture": architecture, "config": config})
        layers = [{"digest": self.put(layer or b"nothing"), "size": size}]
        return self.put({"config": {"digest": settings}, "layers": layers})

    def index(self, *names, **images):
        manifests = [{"digest": d, "platform": {"os": "linux", "architecture": a}} for a, d in images.items()]
        # Docker's build notes, which are no build of the program.
        manifests.append({"digest": "sha256:0", "platform": {"os": "unknown", "architecture": "unknown"}})
        return self.put({"manifests": manifests}, *names)

    def registry(self):
        shelf = self

        class Registry(site_image.Registry):
            def open(self, path):
                reference = path.partition("/")[2]
                if reference not in shelf.held:
                    raise site_image.Refused("image: does not exist, or may not be fetched without a login")
                return io.BytesIO(shelf.held[reference])

        return Registry


class Links(unittest.TestCase):
    def test_links_as_people_write_them(self):
        pinned = "sha256:" + "a" * 64
        for link, expected in {
            "nginx": ("docker.io", "library/nginx", "latest", None),
            "someone/blog:1.4": ("docker.io", "someone/blog", "1.4", None),
            "ghcr.io/someone/blog:1.4": ("ghcr.io", "someone/blog", "1.4", None),
            f"ghcr.io/someone/blog:1.4@{pinned}": ("ghcr.io", "someone/blog", "1.4", pinned),
            f"docker.io/someone/blog@{pinned}": ("docker.io", "someone/blog", None, pinned),
            "https://hub.docker.com/r/someone/blog": ("docker.io", "someone/blog", "latest", None),
            "https://hub.docker.com/_/nginx/": ("docker.io", "library/nginx", "latest", None),
        }.items():
            with self.subTest(link=link):
                self.assertEqual(site_image.parse(link), expected)

    def test_what_is_no_link_is_refused(self):
        for link in ("", "a b", "$(id)", "ghcr.io/x:1;ls", "http://", "ghcr.io/a@sha256:1", "../etc", "Some/Blog"):
            with self.subTest(link=link), self.assertRaises(site_image.Refused):
                site_image.parse(link)


class Inspect(unittest.TestCase):
    def setUp(self):
        self.shelf = Shelf()

    def look(self, link):
        return site_image.inspect(link, self.shelf.registry())

    def test_a_tag_is_pinned_to_the_index(self):
        arm = self.shelf.image(User="65532", ExposedPorts={"8080/tcp": {}}, Volumes={"/data": {}}, Entrypoint=["/app"])
        index = self.shelf.index("1.4", amd64=self.shelf.image("amd64"), arm64=arm)
        facts = self.look("ghcr.io/someone/blog:1.4")
        self.assertEqual(facts["image"], f"ghcr.io/someone/blog@{index}")
        self.assertEqual((facts["tag"], facts["digest"]), ("1.4", index))
        self.assertEqual(facts["platforms"], ["linux/amd64", "linux/arm64"])
        self.assertEqual((facts["size"], facts["user"], facts["volumes"]), (1000, "65532", ["/data"]))
        self.assertEqual((facts["ports"], facts["command"], facts["static"]), ([8080], ["/app"], False))

    def test_a_digest_stays_itself(self):
        index = self.shelf.index(arm64=self.shelf.image())
        facts = self.look(f"ghcr.io/someone/blog@{index}")
        self.assertEqual((facts["digest"], facts["tag"]), (index, None))

    def test_an_image_with_one_build(self):
        arm = self.shelf.image()
        self.assertEqual(self.look(f"a/b@{arm}")["platforms"], ["linux/arm64"])
        intel = self.look(f"a/b@{self.shelf.image('amd64')}")
        self.assertEqual(intel["platforms"], ["linux/amd64"])
        self.assertIn("cannot be converted", site_image.platform_refusals(intel)[0])

    def test_an_answer_that_is_not_its_digest_is_refused(self):
        wrong = "sha256:" + "b" * 64
        self.shelf.held[wrong] = b"{}"
        with self.assertRaisesRegex(site_image.Refused, "does not match its digest"):
            self.look(f"a/b@{wrong}")

    def test_an_image_that_does_not_exist(self):
        with self.assertRaisesRegex(site_image.Refused, "without a login"):
            self.look("a/b:9")

    def test_static_files_are_recognised(self):
        page = archive("usr/share/nginx/html/index.html")
        for layer, command, expected in (
            (page, ["nginx", "-g", "daemon off;"], True),
            (page, ["/bin/server"], False),
            (archive("app/index.html"), ["nginx"], False),
            (b"not an archive", ["nginx"], False),
        ):
            with self.subTest(command=command, expected=expected):
                arm = self.shelf.image(layer=layer, Cmd=command)
                self.assertIs(self.look(f"a/b@{arm}")["static"], expected)


class Refusals(unittest.TestCase):
    FACTS: typing.ClassVar[dict] = {
        "platforms": ["linux/arm64"],
        "size": 10**9,
        "digest": "sha256:" + "a" * 64,
        "user": "app",
        "static": False,
    }
    FOUND: typing.ClassVar[dict] = {"CVE-2026-0001": "openssl 1, fixed in 2", "CVE-2026-0002": "zlib 1, fixed in 2"}

    def test_platform_and_size(self):
        self.assertEqual(site_image.platform_refusals(self.FACTS), [])
        self.assertIn("at most 1 GB", site_image.platform_refusals(self.FACTS | {"size": 1_600_000_000})[0])
        refused = site_image.platform_refusals({"platforms": ["linux/amd64"]})
        self.assertIn("no build for our Arm server", refused[0])

    def test_findings_are_refused_until_accepted_for_this_digest(self):
        def accept(name, image=self.FACTS["digest"]):
            return {"id": name, "reason": "not reachable", "digest": image}

        both = [accept("CVE-2026-0001"), accept("CVE-2026-0002")]
        for accepted, refused in (
            (None, 2),
            (both[:1], 1),
            (both, 0),
            ([accept("CVE-2026-0001", "sha256:" + "b" * 64)], 2),
        ):
            with self.subTest(refused=refused):
                refusals, agreed = site_image.finding_refusals(self.FACTS, self.FOUND, accepted)
                self.assertEqual((len(refusals), len(agreed)), (refused, 2 - refused))
        self.assertIn("not reachable", agreed[0] if agreed else "not reachable")

    def test_only_critical_findings_with_a_fix_count(self):
        def item(name, severity="CRITICAL", fixed="2"):
            return {
                "VulnerabilityID": name,
                "Severity": severity,
                "PkgName": "openssl",
                "InstalledVersion": "1",
                "FixedVersion": fixed,
            }

        report = {"Results": [{"Vulnerabilities": [item("A"), item("B", "HIGH"), item("C", fixed="")]}, {}]}
        self.assertEqual(site_image.findings(report), {"A": "openssl 1, fixed in 2"})
        self.assertEqual(site_image.findings({}), {})

    def test_a_scan_that_fails_is_never_a_pass(self):
        for done in (mock.Mock(returncode=1, stdout="{}"), mock.Mock(returncode=0, stdout="")):
            with (
                mock.patch.object(site_image.subprocess, "run", return_value=done),
                self.assertRaisesRegex(site_image.Refused, "did not finish"),
            ):
                site_image.scan("a")

    def test_warnings(self):
        self.assertEqual(site_image.warnings(self.FACTS), [])
        for user in ("", "0", "root", "0:0"):
            self.assertIn("administrator", site_image.warnings(self.FACTS | {"user": user})[0])
        self.assertIn("static", site_image.warnings(self.FACTS | {"static": True})[0])


class Login(unittest.TestCase):
    def test_a_token_only_from_an_https_address(self):
        registry = site_image.Registry("ghcr.io", "a/b")
        for challenge in ("", 'Basic realm="https://x"', 'Bearer realm="http://x",service="y"'):
            with self.subTest(challenge=challenge), self.assertRaisesRegex(site_image.Refused, "without a login"):
                registry.login(challenge)

    def test_the_token_never_follows_a_redirect(self):
        request = site_image.urllib.request.Request(
            "https://ghcr.io/v2/a/b/blobs/x", headers={"Authorization": "Bearer t"}
        )
        handler = site_image.NoAuthOnRedirect()
        moved = handler.redirect_request(request, None, 307, "", {}, "https://elsewhere.example/x")
        self.assertFalse(moved.has_header("Authorization"))
        with self.assertRaises(site_image.Refused):
            handler.redirect_request(request, None, 307, "", {}, "http://elsewhere.example/x")

    def test_registry_errors_are_reasons(self):
        registry = site_image.Registry("ghcr.io", "a/b")
        for code, reason in (
            (404, "does not exist"),
            (403, "without a login"),
            (429, "answered 429"),
            (500, "try again"),
        ):
            error = urllib.error.HTTPError("https://ghcr.io", code, "", {}, None)
            registry.opener = mock.Mock(open=mock.Mock(side_effect=error))
            with self.subTest(code=code), self.assertRaisesRegex(site_image.Refused, reason):
                registry.open("manifests/1")


class Entries(unittest.TestCase):
    def test_each_named_entry_is_checked_with_its_acceptances(self):
        entries = {"blog": {"image": "x", "accept": [1]}, "docs": {"image": "y"}}
        with (
            mock.patch.object(site_image.sites, "load", return_value=copy.deepcopy(entries)),
            mock.patch.object(site_image, "check", side_effect=[([], ["CVE"]), (["image: bad"], [])]) as check,
            mock.patch("builtins.print") as said,
        ):
            self.assertEqual(site_image.main(["blog", "docs"]), 1)
        self.assertEqual([call.args for call in check.call_args_list], [("x", [1]), ("y", None)])
        self.assertIn("sites.docs.image: bad", said.call_args_list[-1].args[0])


if __name__ == "__main__":
    unittest.main()
