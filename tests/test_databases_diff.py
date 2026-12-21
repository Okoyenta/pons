"""scripts/databases_diff.py: what adding or removing a product changes (spec 004, US5, SC-008)."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import databases_diff


def table_rows(text):
    return [line for line in text.splitlines() if line.startswith("| ") and not line.startswith("| Engine")]


class DatabasesDiff(unittest.TestCase):
    def test_adding_a_product(self):
        text = databases_diff.report(["lumen"], ["lumen", "peel"])
        rows = table_rows(text)
        databases = [r for r in rows if "| database |" in r]
        logins = [r for r in rows if "| login |" in r]
        self.assertEqual(databases, ["| mysql | database | peel_prod |  |", "| mysql | database | peel_staging |  |"])
        self.assertEqual(len(logins), 2)
        rights = [r for r in rows if "| right |" in r]
        self.assertIn(
            "| mysql | right | backup_prod | SELECT,SHOW VIEW,TRIGGER,EVENT,LOCK TABLES on peel_prod.* |", rights
        )
        self.assertIn(
            "| mysql | right | backup_staging | SELECT,SHOW VIEW,TRIGGER,EVENT,LOCK TABLES on peel_staging.* |", rights
        )
        self.assertIn("| mysql | right | peel_prod | ALL on peel_prod.* |", rights)
        self.assertEqual(len(rights), 4)
        self.assertNotIn("lumen", "\n".join(rows))

    def test_first_product(self):
        rows = table_rows(databases_diff.report([], ["lumen"]))
        self.assertIn("| mysql | database | lumen_prod |  |", rows)

    def test_removing_a_product_drops_nothing(self):
        text = databases_diff.report(["lumen", "peel"], ["lumen"])
        self.assertIn("None.", text)
        self.assertIn("- peel: peel_prod, peel_staging", text)
        self.assertIn("kept, not listed", text)

    def test_no_change(self):
        self.assertIn("None.", databases_diff.report(["lumen"], ["lumen"]))

    def test_no_secret_in_the_output(self):
        text = databases_diff.report([], ["lumen"])
        self.assertNotIn("sops", text)
        self.assertNotIn("password", text.lower())


if __name__ == "__main__":
    unittest.main()
