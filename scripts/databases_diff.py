#!/usr/bin/env python3
"""Say which databases, logins and rights a change to environments/products.yml adds or leaves (spec 004, SC-008).

usage: scripts/databases_diff.py <base git ref>     compares that ref's product list with the working tree's

Run by scripts/checks.sh on a pull request; the output goes to the job summary. Offline: it reads no secret and
reaches no server. A product taken off the list drops nothing: its databases are "kept, not listed".
exit 0: printed (also when nothing differs). 2: wrong usage or an unreadable list.
"""

import subprocess
import sys

import databases_model
import yaml


def products_at(ref, root=databases_model.ROOT):
    """The product list at a git ref; empty if the file did not exist there."""
    shown = subprocess.run(  # noqa: S603 - fixed command, the ref is checked by git
        ["git", "show", f"{ref}:{databases_model.PRODUCTS_FILE.as_posix()}"],  # noqa: S607
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if shown.returncode != 0:
        return []
    return list((yaml.safe_load(shown.stdout) or {}).get("products") or [])


def rights(model):
    """Every (engine, kind, name, detail) the model holds, as comparable rows."""
    rows = set()
    for engine in ("mysql", "postgres"):
        for database in model[engine]["databases"]:
            rows.add((engine, "database", database["name"], ""))
        for login in model[engine]["logins"]:
            rows.add((engine, "login", login["name"], f"cap {login['cap']}"))
            opens = login["privileges"].items() if engine == "mysql" else ((d, "CONNECT") for d in login["databases"])
            for scope, granted in opens:
                rows.add((engine, "right", login["name"], f"{granted} on {scope}"))
    return rows


def report(before, after):
    old = rights(databases_model.model(before))
    new = rights(databases_model.model(after))
    lines = ["### Databases this change adds", ""]
    added = sorted(new - old)
    if added:
        lines += ["| Engine | What | Name | Detail |", "|---|---|---|---|"]
        lines += [f"| {engine} | {kind} | {name} | {detail} |" for engine, kind, name, detail in added]
    else:
        lines.append("None.")
    left = sorted(set(before) - set(after))
    if left:
        lines += ["", 'Taken off the list, kept on the servers ("kept, not listed"; runbook database-product-remove):']
        lines += [f"- {product}: {product}_prod, {product}_staging" for product in left]
    return "\n".join(lines)


def main(arguments):
    if len(arguments) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        print(report(products_at(arguments[0]), databases_model.read_products()))
    except (OSError, yaml.YAMLError) as error:
        print(f"databases: cannot read the product list ({type(error).__name__})", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
