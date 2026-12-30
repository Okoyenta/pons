#!/usr/bin/env python3
"""Ask every hosted site through its public address, and expect our own mark (spec 009, research.md R12, FR-029).

usage: scripts/site_answers.py [--tries <n>]

Every site's answer carries `X-Pons-Site: <name>`. Without it the address leads somewhere else, even if a page answers:
terra gave the name to something of its own, or the tunnel or the proxy does not know it. A site that is down answers
through our proxy, with the mark; whether it is healthy is SiteUnhealthy's business.
Changes nothing. Exit 0: all ours. 1: could not read the sites file. 3: a difference, one line each.
"""

import argparse
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import sites

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 15
PAUSE = 10


class Stay(urllib.request.HTTPRedirectHandler):
    """A redirect is an answer too: its own headers count, not those of where it leads."""

    def redirect_request(self, *_arguments):
        return None


def mark(host):
    """(status or None, the X-Pons-Site header or None) of the address's front page."""
    request = urllib.request.Request(f"https://{host}/", headers={"User-Agent": "site-check"})
    try:
        with urllib.request.build_opener(Stay).open(request, timeout=TIMEOUT) as answer:
            return answer.status, answer.headers.get("X-Pons-Site")
    except urllib.error.HTTPError as error:
        return error.code, error.headers.get("X-Pons-Site")
    except OSError:
        return None, None


def problem(name, host, ask=mark):
    status, found = ask(host)
    if found == name:
        return None
    if status is None:
        return f"{name}: {host} gives no answer"
    return f"{name}: {host} answers {status} from somewhere else, not from our proxy (runbook site-name-taken)"


def problems(entries, tries=3, ask=mark, wait=time.sleep):
    left = {name: fields["host"] for name, fields in entries.items()}
    said = {}
    for attempt in range(tries):
        said = {name: line for name, host in left.items() if (line := problem(name, host, ask))}
        left = {name: left[name] for name in said}
        if not left:
            break
        if attempt + 1 < tries:
            wait(PAUSE)
    return [said[name] for name in sorted(said)]


def main(arguments):
    parser = argparse.ArgumentParser(description="Ask every hosted site through its public address")
    parser.add_argument("--tries", type=int, default=3)
    options = parser.parse_args(arguments)
    faults, entries = sites.sites_faults(ROOT)
    if faults:
        print("\n".join(faults), file=sys.stderr)
        return 1
    found = problems(entries, options.tries)
    print("\n".join(found) if found else f"{len(entries)} hosted sites answer with our mark")
    return 3 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
