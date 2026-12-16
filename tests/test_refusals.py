"""scripts/refusals.py with made-up answers: only a real refusal may count."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import refusals  # noqa: E402


class CloudError(Exception):
    def __init__(self, status):
        super().__init__("details")
        self.status = status


def answers(value):
    """Return a function that raises or returns the value kept for its first argument."""
    def ask(name, *_):
        found = value[name]
        if isinstance(found, Exception):
            raise found
        return found
    return ask


class Refusals(unittest.TestCase):
    def setUp(self):
        self.read = {"uat": ("u", "1"), "dev": ("d", "2"), "prod": CloudError(404)}
        self.list = {"uat": [], "dev": [], "prod": CloudError(404)}
        self.gate = {"ssh-uat": 530, "ssh-dev": 530, "ssh-app": 403, "ssh-workers": 403}

    def unexpected(self):
        rows = refusals.prove(answers(self.read), answers(self.list), answers(self.gate))
        self.assertEqual(len(rows), 12)
        return [what for what, expected, answer in rows if answer != expected]

    def test_everything_as_expected(self):
        self.assertEqual(self.unexpected(), [])

    def test_production_opens(self):
        self.read["prod"], self.list["prod"], self.gate["ssh-app"] = ("p", "3"), [], 530
        self.assertEqual(len(self.unexpected()), 4)

    def test_cloud_errors_are_not_refusals(self):
        for error in (CloudError(401), CloudError(429), CloudError(500), TimeoutError()):
            self.read["prod"] = self.list["prod"] = error
            self.assertEqual(len(self.unexpected()), 2, error)
        self.read["prod"] = self.list["prod"] = CloudError(403)
        self.assertEqual(self.unexpected(), [])

    def test_gateway_errors_are_not_refusals(self):
        for status in (None, 200, 302, 401, 502, 530):
            self.gate["ssh-workers"] = status
            self.assertEqual(len(self.unexpected()), 2, status)

    def test_failing_controls(self):
        self.list["dev"] = CloudError(404)
        self.gate["ssh-uat"] = 403
        self.assertEqual(self.unexpected(), ["list dev's servers", "pass the gateway of ssh-uat with uat's token"])

    def test_no_token_means_no_proof(self):
        self.read["uat"] = CloudError(404)
        self.assertEqual(len(self.unexpected()), 4)


if __name__ == "__main__":
    unittest.main()
