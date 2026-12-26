"""requirements-git.yml names the same collections and versions as requirements.yml (scripts/install-tools.sh)."""

import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


class Fallback(unittest.TestCase):
    def test_same_collections_and_versions(self):
        pinned = yaml.safe_load((ROOT / "requirements.yml").read_text(encoding="utf-8"))["collections"]
        text = (ROOT / "requirements-git.yml").read_text(encoding="utf-8")
        fallback = yaml.safe_load(text)["collections"]
        named = re.findall(r"^  # (\S+) (\S+)(?: \(tag \S+\))?$", text, re.MULTILINE)
        self.assertEqual(named, [(c["name"], str(c["version"])) for c in pinned])
        # Plus the collections' own dependencies (installed with --no-deps), each named in a comment.
        dependencies = re.findall(r"^  # Dependency: (\S+) (\S+), needed by (\S+)", text, re.MULTILINE)
        self.assertEqual(len(fallback), len(pinned) + len(dependencies))
        self.assertIn("--no-deps", (ROOT / "scripts/install-tools.sh").read_text(encoding="utf-8"))
        for entry in fallback:
            with self.subTest(entry=entry["name"]):
                self.assertRegex(entry["name"], r"^https://github\.com/(oracle|ansible-collections)/[\w.-]+\.git$")
                self.assertEqual(entry["type"], "git")
                self.assertRegex(str(entry["version"]), r"^[0-9a-f]{40}$")


if __name__ == "__main__":
    unittest.main()
