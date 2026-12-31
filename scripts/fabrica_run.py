#!/usr/bin/env python3
"""Have fabrica's workflow `hosted-sites` do one thing for a hosted site, and read its answer (spec 009, research.md R14).

usage: scripts/fabrica_run.py   (FABRICA_TOKEN; FABRICA_REQUEST, a JSON object: action, site, and what the action needs)

Starts the workflow with a random `request`, finds the run by it, waits, and reads result.json from its artifact. The
token may start that workflow and nothing else; it is only ever read from the environment and never printed. The answer
goes to GITHUB_OUTPUT, as `published` or as `facts` (one line of JSON), checked first: the other repository ran code we
did not write.
Exit 0: done. 1: not done, the reason in plain words.
"""

import io
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.request
import zipfile

API = "https://api.github.com/repos/Okoyenta/fabrica/actions"
WORKFLOW = "hosted-sites.yml"
ACTIONS = {"publish": "published", "delete": "deleted", "build": "facts"}
INPUTS = {"site", "image", "files", "source", "commit", "build", "output"}
PUBLISHED = re.compile(r"[0-9a-f]{8}\.site-[a-z][a-z0-9-]{1,34}\.pages\.dev")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
FOLDER = re.compile(r"(/[A-Za-z0-9_-][A-Za-z0-9._-]*)+")
FINDING = re.compile(r"CVE-[0-9]{4}-[0-9]{4,}|GHSA(-[0-9a-z]{4}){3}")
# A build's own limit in fabrica is 60 minutes.
FIND_FOR, WAIT_FOR, PAUSE = 120, 75 * 60, 10
MOST_BYTES = 8 * 10**6


class Failed(Exception):
    """fabrica did not do it; the text is the reason."""


class Stay(urllib.request.HTTPRedirectHandler):
    """GitHub sends artifacts from another host, which must not get the token."""

    def redirect_request(self, *_arguments):
        return None


class GitHub:
    def __init__(self, token):
        self.token = token
        self.opener = urllib.request.build_opener(Stay)

    def ask(self, path, body=None):
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "site-prepare",
        }
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(f"{API}/{path}", data=data, headers=headers)  # noqa: S310 - always https
        try:
            with self.opener.open(request, timeout=30) as answer:
                return answer.read(MOST_BYTES)
        except urllib.error.HTTPError as error:
            if error.code == 302:
                return self.fetch(error.headers["Location"])
            if error.code in (401, 403, 404):
                raise Failed(
                    f"fabrica: GitHub answered {error.code}: the token has expired or lost its right, or fabrica has no "
                    "workflow `hosted-sites` (runbook fabrica-token-renew)"
                ) from None
            raise Failed(f"fabrica: GitHub answered {error.code}; try again later") from None
        except OSError:
            raise Failed("fabrica: GitHub did not answer; try again later") from None

    def fetch(self, address):
        if not address.startswith("https://"):
            raise Failed("fabrica: GitHub sent us to an address without https")
        try:
            with urllib.request.urlopen(address, timeout=30) as answer:  # noqa: S310 - checked above
                return answer.read(MOST_BYTES)
        except OSError:
            raise Failed("fabrica: its result could not be read; try again later") from None


def result(archive):
    """The object in result.json of an artifact."""
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as files, files.open("result.json") as file:
            found = json.loads(file.read(MOST_BYTES))
    except (zipfile.BadZipFile, KeyError, ValueError):
        found = None
    if not isinstance(found, dict):
        raise Failed("fabrica: its result is not readable; see the run")
    return found


def good_facts(facts):
    """Whether these are the facts of a built image, each in its own form (scripts/site_image.py names them)."""

    def every(name, kind, form=None):
        items = facts[name]
        return isinstance(items, list) and all(type(i) is kind and (form is None or form.fullmatch(i)) for i in items)

    if not isinstance(facts, dict) or set(facts) != {"digest", "size", "user", "ports", "volumes", "findings"}:
        return False
    findings = facts["findings"]
    return (
        isinstance(facts["digest"], str)
        and bool(DIGEST.fullmatch(facts["digest"]))
        and type(facts["size"]) is int
        and isinstance(facts["user"], str)
        and facts["user"].isprintable()
        and every("ports", int)
        and every("volumes", str, FOLDER)
        and isinstance(findings, dict)
        and all(FINDING.fullmatch(name) and isinstance(what, str) for name, what in findings.items())
    )


def good(action, value):
    if action == "delete":
        return value is True
    if action == "build":
        return good_facts(value)
    return isinstance(value, str) and bool(PUBLISHED.fullmatch(value))


def run(asked, github, wait=time.sleep, clock=time.monotonic):
    """fabrica's answer to one request."""
    action = asked.get("action")
    if action not in ACTIONS or set(asked) - INPUTS - {"action"} or not all(isinstance(v, str) for v in asked.values()):
        raise Failed("fabrica: not a request it knows")
    request = secrets.token_hex(8)
    github.ask(f"workflows/{WORKFLOW}/dispatches", {"ref": "main", "inputs": {**asked, "request": request}})

    started, found = clock(), None
    while found is None or found["status"] != "completed":
        if clock() - started > (FIND_FOR if found is None else WAIT_FOR):
            raise Failed("fabrica: its run did not " + ("start" if found is None else "finish") + " in time")
        wait(PAUSE)
        runs = json.loads(github.ask(f"workflows/{WORKFLOW}/runs?event=workflow_dispatch&per_page=20"))["workflow_runs"]
        found = next((item for item in runs if request in item["display_title"]), found)
    seen = f"see https://github.com/Okoyenta/fabrica/actions/runs/{int(found['id'])}"
    artifacts = json.loads(github.ask(f"runs/{int(found['id'])}/artifacts"))["artifacts"]
    artifact = next((item for item in artifacts if item["name"] == "result"), None)
    if artifact is None:
        raise Failed(f"fabrica: the run gave no result; {seen}")
    answer = result(github.ask(f"artifacts/{int(artifact['id'])}/zip"))
    if "error" in answer:
        raise Failed(f"{' '.join(str(answer['error']).split())[:500]}; {seen}")
    value = answer.get(ACTIONS[action])
    if found["conclusion"] != "success" or not good(action, value):
        raise Failed(f"fabrica: the run did not do it; {seen}")
    return value


def main(environment):
    try:
        value = run(json.loads(environment["FABRICA_REQUEST"]), GitHub(environment["FABRICA_TOKEN"]))
    except Failed as error:
        # Never a command to GitHub's log, whatever fabrica's answer holds.
        reason = str(error).replace("::", ": :")
        print(f"::error::{reason}")
        with open(environment.get("GITHUB_STEP_SUMMARY", os.devnull), "a", encoding="utf-8") as file:
            file.write(f"### Refused: nothing was prepared\n\n{reason}\n")
        return 1
    with open(environment.get("GITHUB_OUTPUT", os.devnull), "a", encoding="utf-8") as file:
        if isinstance(value, str):
            file.write(f"published={value}\n")
        elif isinstance(value, dict):
            file.write(f"facts={json.dumps(value)}\n")
    print("fabrica: done")
    return 0


if __name__ == "__main__":
    sys.exit(main(os.environ))
