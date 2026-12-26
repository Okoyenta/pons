#!/usr/bin/env python3
"""Merge the release bot's staging bump once checks have passed on it, then start staging's deploy (spec 006,
research.md R2, contracts/deploy.md "release-merge.yml").

usage: scripts/release_merge.py   (in the release-merge workflow: GH_TOKEN, GITHUB_REPOSITORY, GITHUB_EVENT_PATH)

Merges a pull request only when all of these hold: its author is environments/release.yml's bot; it changes that
file's `file` and nothing else; checks passed on its current head commit; it is open, into main, not a draft and
mergeable. Anything else is skipped, with the reason in the job summary. Reads the pull request through the API and
never checks out its code: the repository here is main's.
Exit 0: merged or skipped. 1: a merge or the deploy could not be started.
"""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RELEASE_FILE = ROOT / "environments/release.yml"
DEPLOY_WORKFLOW = ROOT / ".github/workflows/deploy.yml"
MERGEABLE_TRIES = 6
MERGEABLE_WAIT = 5


def read_rule(path=RELEASE_FILE):
    """{bot, file} from environments/release.yml. Two plain keys: read without a YAML library, which the runner
    may not have. A bot of null, ~ or nothing is no bot."""
    rule = {"bot": None, "file": None}
    for line in path.read_text(encoding="utf-8").splitlines():
        found = re.fullmatch(r"(bot|file):\s*(.*?)\s*(#.*)?", line)
        if found:
            value = found.group(2).strip("\"'")
            rule[found.group(1)] = None if value in ("", "null", "~") else value
    return rule


def decide(rule, run, pull, files):
    """("merge", reason) or ("skip", reason), from the rule, the checks run and the pull request's API answers."""
    if run.get("event") != "pull_request":
        return "skip", "the checks run was not for a pull request"
    if run.get("conclusion") != "success":
        return "skip", f"checks ended {run.get('conclusion')}"
    if not rule.get("bot"):
        return "skip", "environments/release.yml names no release bot yet"
    author = (pull.get("user") or {}).get("login")
    if author != rule["bot"]:
        return "skip", f"pull request #{pull.get('number')} is by {author}, not the release bot"
    if pull.get("state") != "open":
        return "skip", f"pull request #{pull['number']} is {pull.get('state')}"
    if pull.get("draft"):
        return "skip", f"pull request #{pull['number']} is a draft"
    if (pull.get("base") or {}).get("ref") != "main":
        return "skip", f"pull request #{pull['number']} is not into main"
    if (pull.get("head") or {}).get("sha") != run.get("head_sha"):
        return "skip", f"checks passed on an older commit of pull request #{pull['number']}"
    names = {name for file in files for name in (file.get("filename"), file.get("previous_filename")) if name}
    if (
        names != {rule["file"]}
        or len(files) != 1
        or files[0].get("status") != "modified"
        or pull.get("changed_files") != 1
    ):
        return "skip", f"pull request #{pull['number']} changes more than the entries of {rule['file']}"
    if pull.get("mergeable") is not True:
        return "skip", f"pull request #{pull['number']} cannot be merged as it is"
    return "merge", f"pull request #{pull['number']}: the release bot's bump of {rule['file']}, checks passed"


def api(*arguments):
    command = ["gh", "api", *arguments]
    result = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603
    if result.returncode != 0:
        raise RuntimeError(f"GitHub refused: gh api {arguments[0]}")
    return json.loads(result.stdout) if result.stdout.strip() else None


def pull_requests_for(repository, sha):
    """Open pull requests into main whose newest commit is sha. By commit: GitHub names no pull request for a fork."""
    pulls = api("--paginate", "--slurp", f"repos/{repository}/pulls?state=open&base=main&per_page=100")
    return [pull["number"] for page in pulls for pull in page if pull["head"]["sha"] == sha]


def pull_request(repository, number):
    """The pull request, once GitHub has worked out whether it can be merged."""
    for _ in range(MERGEABLE_TRIES):
        pull = api(f"repos/{repository}/pulls/{number}")
        if pull.get("mergeable") is not None:
            break
        time.sleep(MERGEABLE_WAIT)
    files = api("--paginate", "--slurp", f"repos/{repository}/pulls/{number}/files?per_page=100")
    return pull, [file for page in files for file in page]


def summary(lines):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    text = "\n".join(lines) + "\n"
    print(text, end="")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(text)


def main():
    repository = os.environ["GITHUB_REPOSITORY"]
    run = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))["workflow_run"]
    rule = read_rule()
    lines, failed = ["### release-merge", ""], False
    numbers = pull_requests_for(repository, run["head_sha"]) if run.get("event") == "pull_request" else []
    if not numbers:
        summary([*lines, "Skipped: no open pull request into main has this as its newest commit."])
        return 0
    for number in numbers:
        pull, files = pull_request(repository, number)
        action, reason = decide(rule, run, pull, files)
        if action == "skip":
            lines.append(f"- Skipped: {reason}.")
            continue
        try:
            api(
                "--method", "PUT", f"repos/{repository}/pulls/{number}/merge",
                "-f", "merge_method=squash", "-f", f"sha={run['head_sha']}",
            )  # fmt: skip
        except RuntimeError as error:
            lines.append(f"- Not merged: {reason}, but {error}.")
            failed = True
            continue
        lines.append(f"- Merged {reason}.")
        # A merge made with the workflow token starts no push workflow, so staging's deploy is started here.
        if not DEPLOY_WORKFLOW.is_file():
            lines.append("- Staging's deploy not started: .github/workflows/deploy.yml does not exist yet.")
            continue
        result = subprocess.run(
            ["gh", "workflow", "run", "deploy.yml", "--ref", "main", "-f", "environment=staging"],  # noqa: S607
            capture_output=True, text=True, check=False,
        )  # fmt: skip
        if result.returncode != 0:
            lines.append("- Staging's deploy could not be started: start `deploy` for staging by hand.")
            failed = True
        else:
            lines.append("- Started `deploy` for staging.")
    summary(lines)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
