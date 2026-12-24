"""We never delete backups ourselves (spec 005, FR-014, research.md R15): no file in the repository calls a deleting or
moving command of rclone or S3, except the proof playbook, and that one only on its own proof objects."""

import re
import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PROOF = "playbooks/backups-proof.yml"
# rclone's and the S3 tools' commands that remove or replace objects.
DELETING = re.compile(
    r"(?<![\w-])(delete|deletefile|purge|move|moveto|sync|rmdir|rmdirs|delete-object|delete-objects|rb)(?![\w-])"
)
# Where those commands could be written: what reaches a server or a store.
WHERE = re.compile(r"^(roles|playbooks|scripts|\.github)/")
# Files that name the words for another reason: this test, and documents.
IGNORED = {"tests/test_backups_no_delete.py"}


def files():
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return [name for name in listed if WHERE.match(name) and name not in IGNORED and (ROOT / name).is_file()]


def rclone_lines(text):
    """Lines that hand words to rclone or an S3 tool: the command lines of the jobs and the proof."""
    return [line for line in text.splitlines() if re.search(r"rclone|_rclone\(|aws s3|s3api|item\.verb|verb:", line)]


class NoDelete(unittest.TestCase):
    def test_no_file_deletes_a_backup(self):
        for name in files():
            if name == PROOF:
                continue
            text = (ROOT / name).read_text(encoding="utf-8", errors="replace")
            with self.subTest(file=name):
                self.assertEqual([line for line in rclone_lines(text) if DELETING.search(line)], [])

    def test_the_script_asks_rclone_for_nothing_but_these(self):
        text = (ROOT / "roles/backups/files/pons-backup").read_text(encoding="utf-8")
        verbs = set(re.findall(r'_rclone\(\s*\[\s*"(\w+)"', text))
        self.assertEqual(verbs, {"lsf", "copyto", "size"})
        self.assertIn('"copyto", "--immutable"', text, "an upload never replaces an object")

    def test_the_proof_deletes_only_its_own_objects(self):
        plays = yaml.safe_load((ROOT / PROOF).read_text(encoding="utf-8"))
        cases = next(play["vars"]["backups_cases"] for play in plays if "vars" in play)
        for case in cases:
            with self.subTest(case=case["name"]):
                self.assertTrue(case["object"].startswith("proof/"))
                self.assertIn(case["verb"], {"copyto", "deletefile", "lsf", "cat"})


if __name__ == "__main__":
    unittest.main()
