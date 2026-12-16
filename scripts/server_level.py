#!/usr/bin/env python3
"""Print the changed files that make a change server-level. The list is scripts/server-level-paths.txt.

usage: <changed file names, one per line> | scripts/server_level.py     prints nothing when none is
"""

import sys
from pathlib import Path


def prefixes():
    lines = Path(__file__).with_name("server-level-paths.txt").read_text(encoding="utf-8").splitlines()
    return tuple(line.strip() for line in lines if line.strip() and not line.startswith("#"))


def server_level(names):
    listed = prefixes()
    return [name for name in names if name.startswith(listed)]


if __name__ == "__main__":
    for found in server_level(line.strip() for line in sys.stdin):
        print(found)
