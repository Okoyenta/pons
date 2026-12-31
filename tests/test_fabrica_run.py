"""scripts/fabrica_run.py: the talk with fabrica's workflow, with GitHub played here (spec 009, research.md R14)."""

import contextlib
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import fabrica_run

ASKED = {"action": "publish", "site": "docs", "image": "docker.io/a/docs@sha256:" + "1" * 64, "files": "/html"}
ADDRESS = "0a1b2c3d.site-docs.pages.dev"


class Played:
    """GitHub: the run shows up at the second look and is done at the third."""

    def __init__(self, answer=None, conclusion="success", artifact="result", status="completed"):
        self.answer, self.conclusion, self.artifact, self.status = answer, conclusion, artifact, status
        self.looks, self.sent, self.now = 0, None, 0

    def ask(self, path, body=None):
        if path.endswith("dispatches"):
            self.sent = body
            return b""
        if "/runs?" in path:
            self.looks += 1
            other = {"id": 1, "display_title": "sites other", "status": "completed", "conclusion": "success"}
            mine = other | {"id": 2, "display_title": f"publish docs {self.sent['inputs']['request']}"}
            mine |= {"conclusion": self.conclusion, "status": self.status if self.looks > 2 else "in_progress"}
            return json.dumps({"workflow_runs": [other] + [mine] * (self.looks > 1)}).encode()
        if path == "runs/2/artifacts":
            return json.dumps({"artifacts": [{"id": 9, "name": self.artifact}]}).encode()
        assert path == "artifacts/9/zip", path
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as files:
            files.writestr("result.json", json.dumps(self.answer))
        return packed.getvalue()

    def wait(self, seconds):
        self.now += seconds


class Run(unittest.TestCase):
    def run_it(self, played, asked=ASKED):
        return fabrica_run.run(asked, played, played.wait, lambda: played.now)

    def refused(self, reason, played, asked=ASKED):
        with self.assertRaisesRegex(fabrica_run.Failed, reason) as caught:
            self.run_it(played, asked)
        return str(caught.exception)

    def test_it_finds_its_own_run_and_reads_the_address(self):
        played = Played({"published": ADDRESS})
        self.assertEqual(self.run_it(played), ADDRESS)
        self.assertEqual(played.sent["ref"], "main")
        self.assertEqual({k: v for k, v in played.sent["inputs"].items() if k != "request"}, ASKED)
        self.assertRegex(played.sent["inputs"]["request"], r"^[0-9a-f]{16}$")

    def test_delete(self):
        self.assertIs(self.run_it(Played({"deleted": True}), {"action": "delete", "site": "docs"}), True)

    def test_a_build_s_facts(self):
        asked = {"action": "build", "site": "docs", "source": "https://github.com/a/b", "commit": "a" * 40}
        facts = {"digest": "sha256:" + "1" * 64, "size": 5, "user": "app", "ports": [80], "volumes": ["/data"]}
        facts["findings"] = {"CVE-2026-0001": "openssl 1, fixed in 2"}
        self.assertEqual(self.run_it(Played({"facts": facts}), asked), facts)
        for bad in (
            {"digest": "latest"},
            {"size": True},
            {"ports": ["80"]},
            {"volumes": ["/a b"]},
            {"findings": {"x": "y"}},
            {"user": "a\nb"},
            {"more": 1},
        ):
            with self.subTest(bad=bad):
                self.refused("did not do it", Played({"facts": facts | bad}), asked)

    def test_its_reason_is_passed_on_with_the_run(self):
        said = self.refused("^files: no index.html", Played({"error": "files: no index.html\nin /html"}, "failure"))
        self.assertIn("in /html; see https://github.com/Okoyenta/fabrica/actions/runs/2", said)

    def test_an_answer_that_is_not_one(self):
        for answer in ({"published": "evil.example.org"}, {"published": f"{ADDRESS}\nx=1"}, {"published": True}, {}):
            with self.subTest(answer=answer):
                self.refused("did not do it", Played(answer))
        self.refused("not readable", Played(["x"]))
        self.refused("did not do it", Played({"published": ADDRESS}, "failure"))
        self.refused("gave no result", Played({}, artifact="site"))

    def test_it_does_not_wait_for_ever(self):
        self.refused("did not finish in time", Played({}, status="in_progress"))
        never = Played({})
        never.looks = -(10**6)
        self.refused("did not start in time", never)

    def test_only_requests_it_knows(self):
        for asked in ({"action": "push"}, {**ASKED, "ref": "x"}, {**ASKED, "files": 1}, {}):
            with self.subTest(asked=asked):
                self.refused("not a request", Played(), asked)

    def test_the_token_is_never_shown_and_a_reason_is_no_command(self):
        environment = {"FABRICA_TOKEN": "made-up-token", "FABRICA_REQUEST": json.dumps(ASKED)}
        out = io.StringIO()
        failure = fabrica_run.Failed("a ::set-env::b")
        with contextlib.redirect_stdout(out), mock.patch.object(fabrica_run, "run", side_effect=failure):
            self.assertEqual(fabrica_run.main(environment), 1)
        self.assertEqual(out.getvalue(), "::error::a : :set-env: :b\n")
        self.assertNotIn("made-up-token", out.getvalue())


if __name__ == "__main__":
    unittest.main()
