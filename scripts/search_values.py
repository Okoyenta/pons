#!/usr/bin/env python3
"""Search folders for values read from standard input, and print only how often they were found (spec 004, SC-007).

usage: <values, one per line> | scripts/search_values.py [--expect N] <folder> [folder ...]

The values come only on standard input, never as arguments, so they are not in the process list. The output names
folders and counts, never a value or the file it was found in. Empty lines are ignored. With --expect, a different
number of values is refused: values run together on one line would otherwise pass as one, found nowhere.
exit 0: no value found. 1: a value was found. 2: wrong usage, no value given, or not the number expected.
"""

import sys
from pathlib import Path


def search(values, folders):
    """Return {folder: number of files holding any value}."""
    needles = [value.encode() for value in values]
    found = {}
    for folder in folders:
        count = 0
        for path in sorted(Path(folder).rglob("*")):
            if not path.is_file():
                continue
            try:
                data = path.read_bytes()
            except OSError:
                continue
            if any(needle in data for needle in needles):
                count += 1
        found[folder] = count
    return found


def main(arguments, stdin=sys.stdin):
    expect = None
    if arguments[:1] == ["--expect"]:
        if len(arguments) < 2 or not arguments[1].isdigit():
            print(__doc__, file=sys.stderr)
            return 2
        expect, arguments = int(arguments[1]), arguments[2:]
    if not arguments or any(not Path(folder).is_dir() for folder in arguments):
        print(__doc__, file=sys.stderr)
        return 2
    values = [line.strip() for line in stdin.read().splitlines() if line.strip()]
    if not values:
        print("search: no value was given on standard input", file=sys.stderr)
        return 2
    if expect is not None and len(values) != expect:
        print(f"search: {len(values)} values given, {expect} expected; nothing was searched", file=sys.stderr)
        return 2
    found = search(values, arguments)
    print(f"Values searched: {len(values)}")
    print()
    print("| Folder | Files holding one |")
    print("|---|---|")
    for folder, count in found.items():
        print(f"| {folder} | {count} |")
    return 1 if any(found.values()) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
