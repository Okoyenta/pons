"""scripts/release_merge.py: what release-merge merges, decided over recorded API answers (spec 006, research.md R2).
Only the release bot's pull request that changes its one file, with checks passed on its current head, is merged."""

import copy
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import release_merge

BOT = "fabrica-release[bot]"
FILE = "environments/staging/versions.yml"
HEAD = "a" * 40
RULE = {"bot": BOT, "file": FILE}
# Trimmed from GitHub's answers: the workflow_run of a `checks` run, a pull request, and its files.
RUN = {"name": "checks", "event": "pull_request", "conclusion": "success", "head_sha": HEAD}
PULL = {
    "number": 61,
    "state": "open",
    "draft": False,
    "user": {"login": BOT, "type": "Bot"},
    "base": {"ref": "main"},
    "head": {"sha": HEAD, "ref": "release/pons-test-2"},
    "mergeable": True,
    "changed_files": 1,
}
FILES = [{"filename": FILE, "status": "modified", "additions": 1, "deletions": 1}]


def decide(rule=None, run=None, pull=None, files=None):
    return release_merge.decide(
        rule or RULE, run or RUN, pull or PULL, files if files is not None else copy.deepcopy(FILES)
    )


def changed(answer, **fields):
    result = copy.deepcopy(answer)
    result.update(fields)
    return result


class Decide(unittest.TestCase):
    def test_the_bots_bump_is_merged(self):
        action, reason = decide()
        self.assertEqual(action, "merge")
        self.assertIn("#61", reason)

    def assert_skipped(self, expected, **parts):
        action, reason = decide(**parts)
        self.assertEqual(action, "skip")
        self.assertIn(expected, reason)

    def test_no_bot_named_yet(self):
        self.assert_skipped("names no release bot", rule={"bot": None, "file": FILE})

    def test_someone_else(self):
        for login in ("Okoyenta", "fabrica-release", "dependabot[bot]", "fabrica-release[bot]-fork"):
            with self.subTest(login=login):
                self.assert_skipped("not the release bot", pull=changed(PULL, user={"login": login}))

    def test_another_file_or_more_files(self):
        for files in (
            [{"filename": "environments/prod/versions.yml", "status": "modified"}],
            # Spec 009: merging this file deploys to production, so only the owner merges it.
            [{"filename": "environments/prod/sites.yml", "status": "modified"}],
            [*FILES, {"filename": "environments/prod/sites.yml", "status": "modified"}],
            [*FILES, {"filename": "scripts/checks.sh", "status": "modified"}],
            [{"filename": "environments/staging/other.yml", "previous_filename": FILE, "status": "renamed"}],
            [{"filename": FILE, "status": "added"}],
            [],
        ):
            with self.subTest(files=files):
                self.assert_skipped("changes more than", files=files)

    def test_github_counts_more_files_than_it_listed(self):
        self.assert_skipped("changes more than", pull=changed(PULL, changed_files=2))

    def test_checks_did_not_pass(self):
        for conclusion in ("failure", "cancelled", "skipped", None):
            with self.subTest(conclusion=conclusion):
                self.assert_skipped("checks ended", run=changed(RUN, conclusion=conclusion))

    def test_checks_passed_on_an_older_commit(self):
        self.assert_skipped("older commit", pull=changed(PULL, head={"sha": "b" * 40}))

    def test_not_a_pull_request_run(self):
        self.assert_skipped("not for a pull request", run=changed(RUN, event="push"))

    def test_closed_draft_or_not_into_main(self):
        self.assert_skipped("is closed", pull=changed(PULL, state="closed"))
        self.assert_skipped("is a draft", pull=changed(PULL, draft=True))
        self.assert_skipped("not into main", pull=changed(PULL, base={"ref": "release"}))

    def test_not_mergeable_or_not_known_yet(self):
        for mergeable in (False, None):
            with self.subTest(mergeable=mergeable):
                self.assert_skipped("cannot be merged", pull=changed(PULL, mergeable=mergeable))


class Rule(unittest.TestCase):
    def read(self, text):
        path = Path(tempfile.mkdtemp()) / "release.yml"
        path.write_text(text, encoding="utf-8")
        return release_merge.read_rule(path)

    def test_the_repository_file(self):
        rule = release_merge.read_rule()
        self.assertEqual(rule["file"], FILE)

    def test_a_bot_and_no_bot(self):
        self.assertEqual(self.read(f"# comment\nbot: {BOT}\nfile: {FILE}\n"), RULE)
        self.assertEqual(self.read(f'bot: "{BOT}"  # quoted\nfile: {FILE}\n'), RULE)
        for empty in ("null", "~", ""):
            with self.subTest(empty=empty):
                self.assertIsNone(self.read(f"bot: {empty}\nfile: {FILE}\n")["bot"])


if __name__ == "__main__":
    unittest.main()
