"""scripts/site_answers.py: whether each public address still leads to our proxy (spec 009, research.md R12)."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import site_answers

ENTRIES = {"blog": {"host": "blog.example.com"}, "docs": {"host": "docs.example.com"}}


class Answers(unittest.TestCase):
    def ask(self, answers, tries=1):
        waits = []
        found = site_answers.problems(ENTRIES, tries, lambda host: answers[host.split(".")[0]].pop(0), waits.append)
        return found, len(waits)

    def test_our_mark_is_enough_whatever_the_status(self):
        self.assertEqual(self.ask({"blog": [(200, "blog")], "docs": [(502, "docs")]}), ([], 0))

    def test_an_answer_without_our_mark_is_a_difference(self):
        found, _ = self.ask({"blog": [(200, None)], "docs": [(200, "blog")]})
        self.assertEqual(len(found), 2)
        self.assertIn("blog: blog.example.com answers 200 from somewhere else", found[0])

    def test_no_answer(self):
        found, _ = self.ask({"blog": [(None, None)], "docs": [(200, "docs")]})
        self.assertEqual(found, ["blog: blog.example.com gives no answer"])

    def test_only_what_failed_is_asked_again(self):
        found, waits = self.ask({"blog": [(None, None), (200, "blog")], "docs": [(200, "docs")]}, tries=5)
        self.assertEqual((found, waits), ([], 1))


if __name__ == "__main__":
    unittest.main()
