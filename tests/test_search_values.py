"""scripts/search_values.py: counts per folder, never a value (spec 004, SC-007)."""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import search_values

SECRET = "Q7wXk2pLm9RtYv4BnC8dF3gH6jK1sA5zE0uI2oPq"


def run(arguments, values):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = search_values.main(arguments, io.StringIO(values))
    return code, out.getvalue(), err.getvalue()


class SearchValues(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        (self.folder / "clean.log").write_text("nothing here\n", encoding="utf-8")

    def test_nothing_found(self):
        code, out, _ = run([str(self.folder)], SECRET + "\n")
        self.assertEqual(code, 0)
        self.assertIn("| 0 |", out)

    def test_found_shows_counts_only(self):
        (self.folder / "sub").mkdir()
        (self.folder / "sub" / "leak.log").write_text(f"password={SECRET}\n", encoding="utf-8")
        code, out, err = run([str(self.folder)], f"other-value\n{SECRET}\n")
        self.assertEqual(code, 1)
        self.assertIn("| 1 |", out)
        self.assertIn("Values searched: 2", out)
        for stream in (out, err):
            self.assertNotIn(SECRET, stream)
            self.assertNotIn("leak.log", stream)

    def test_no_values_is_an_error(self):
        code, _, err = run([str(self.folder)], "\n\n")
        self.assertEqual(code, 2)
        self.assertIn("no value", err)

    def test_expected_count(self):
        code, out, _ = run(["--expect", "2", str(self.folder)], f"other-value\n{SECRET}\n")
        self.assertEqual(code, 0)
        self.assertIn("Values searched: 2", out)

    def test_values_run_together_are_refused(self):
        # sops --extract prints no newline: six passwords would arrive as one line (prod run 51388562997).
        code, out, err = run(["--expect", "2", str(self.folder)], f"other-value{SECRET}\n")
        self.assertEqual(code, 2)
        self.assertIn("1 values given, 2 expected", err)
        self.assertEqual(out, "")
        self.assertNotIn(SECRET, err)

    def test_missing_folder(self):
        code, _, _ = run([str(self.folder / "absent")], SECRET)
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
