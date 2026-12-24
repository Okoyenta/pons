#!/usr/bin/env python3
"""Make every database password the repository still lacks, encrypted with public keys only (spec 004, R3).

usage: scripts/passwords.py [--add <product> | --renew <mysql|postgres> | --drill-logins] [repository folder]

With --add, first adds the product to environments/products.yml. With --drill-logins, first switches on the restore
drill's logins in environments/backups.yml (spec 005, research.md R7). Then, for every login of
specs/004-databases/data-model.md "Login" whose file is missing, generates a password and writes it as
secrets/<env>/<engine>/<login>.sops.yaml, encrypted by sops for the keys .sops.yaml names for that path.
With --renew, it makes every file of that engine again, existing or not: only for logins that do not exist on the
servers yet, since a run never changes a password (runbook database-password-change).

A password never leaves this process except on sops's standard input: it is never an argument, an
environment variable, a file in plain text, or printed. Only paths are printed.

exit 0: done   1: sops failed (its message, which holds no value)   2: wrong usage, or an invalid product
"""

import re
import secrets
import string
import subprocess
import sys
from pathlib import Path

import databases_model
import yaml

PRODUCTS_FILE = Path("environments/products.yml")
# The rules for a name are databases_model's, which the repository checks apply too (FR-019).
PRODUCT_NAME = databases_model.PRODUCT_NAME
RESERVED = databases_model.RESERVED
# data-model.md, Password file.content: 40 characters, nothing to quote in a connection string, a URL, a shell or
# YAML. At least two of each kind: the managed MySQL's validate_password asks for special characters (terra gives its
# administrator two), and these four are unreserved in URLs.
SPECIALS = "-_.~"
KINDS = (string.ascii_uppercase, string.ascii_lowercase, string.digits, SPECIALS)
ALPHABET = "".join(KINDS)
LENGTH = 40
EACH = 2
PASSWORD = re.compile(r"(?=(?:.*[A-Z]){2})(?=(?:.*[a-z]){2})(?=(?:.*[0-9]){2})(?=(?:.*[-_.~]){2})[A-Za-z0-9_.~-]{40}")
ENGINES = ("mysql", "postgres")


class Refused(Exception):
    """Wrong usage or an invalid product: exit 2."""


def read_products(root):
    data = yaml.safe_load((root / PRODUCTS_FILE).read_text(encoding="utf-8")) or {}
    products = data.get("products")
    if not isinstance(products, list) or not all(isinstance(p, str) and PRODUCT_NAME.fullmatch(p) for p in products):
        raise Refused(f"{PRODUCTS_FILE}: products must be a list of valid names")
    return products


def add_product(root, name):
    """Add one product to the list, keeping the file's comments. The list is one line: products: [a, b]."""
    if not PRODUCT_NAME.fullmatch(name) or name in RESERVED:
        raise Refused(
            f"invalid product name {name!r}: lower-case letters and digits, 2 to 20, starting with a letter,"
            f" and not one of {', '.join(sorted(RESERVED))}"
        )
    products = read_products(root)
    if name in products:
        raise Refused(f"{name} is already listed")
    path = root / PRODUCTS_FILE
    text = path.read_text(encoding="utf-8")
    line = re.compile(r"^products:.*$", re.MULTILINE)
    if len(line.findall(text)) != 1:
        raise Refused(f"{PRODUCTS_FILE}: expected one line starting with 'products:'")
    text = line.sub(lambda _: f"products: [{', '.join([*products, name])}]", text)
    path.write_text(text, encoding="utf-8", newline="\n")
    if read_products(root) != [*products, name]:
        raise Refused(f"{PRODUCTS_FILE}: the list did not read back as written")


def logins(products, drill_logins=False):
    """Every (environment, engine, login) whose password the repository holds: scripts/databases_model.py's."""
    built = databases_model.model(products, drill_logins=drill_logins)
    for engine in ("mysql", "postgres"):
        for login in built[engine]["logins"]:
            yield (login["environment"], engine, login["name"])


def switch_on_drill_logins(root):
    """Set drill_logins: true in environments/backups.yml, keeping the file's comments (spec 005)."""
    path = root / databases_model.BACKUPS_FILE
    if not path.is_file():
        raise Refused(f"{databases_model.BACKUPS_FILE.as_posix()} is missing")
    if databases_model.read_drill_logins(root):
        raise Refused("the drill's logins are already switched on")
    text = path.read_text(encoding="utf-8")
    line = re.compile(r"^drill_logins:.*$", re.MULTILINE)
    if len(line.findall(text)) != 1:
        raise Refused(f"{databases_model.BACKUPS_FILE.as_posix()}: expected one line starting with 'drill_logins:'")
    path.write_text(line.sub("drill_logins: true", text), encoding="utf-8", newline="\n")
    if not databases_model.read_drill_logins(root):
        raise Refused(f"{databases_model.BACKUPS_FILE.as_posix()}: the switch did not read back as written")


def password_path(environment, engine, login):
    return Path("secrets") / environment / engine / f"{login}.sops.yaml"


def make_password():
    """40 characters from ALPHABET, at least EACH of every kind, in a random order."""
    chosen = [secrets.choice(kind) for kind in KINDS for _ in range(EACH)]
    chosen += [secrets.choice(ALPHABET) for _ in range(LENGTH - len(chosen))]
    secrets.SystemRandom().shuffle(chosen)
    return "".join(chosen)


def encrypt(root, path):
    """Generate one password and write it encrypted to path. Return sops's error, or None."""
    value = make_password()
    # No filename: sops reads standard input, and takes its rule and keys from the override. The arguments are fixed
    # words and a path this script built from the data model; no shell is involved.
    types = ["--input-type", "yaml", "--output-type", "yaml"]
    command = ["sops", "encrypt", *types, "--filename-override", path.as_posix()]
    done = subprocess.run(  # noqa: S603
        command,
        input=f"password: {value}\n",
        capture_output=True,
        text=True,
        cwd=root,
        check=False,
    )
    del value
    if done.returncode != 0 or "ENC[" not in done.stdout:
        # sops does not echo its input; the message is still cut to its last line, just in case.
        return (done.stderr.strip().splitlines() or ["no output"])[-1]
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(done.stdout, encoding="utf-8", newline="\n")
    return None


def main(arguments):
    product = renew = None
    drill = False
    if arguments[:1] == ["--drill-logins"]:
        drill, arguments = True, arguments[1:]
    elif arguments[:1] == ["--add"]:
        if len(arguments) < 2:
            print(__doc__, file=sys.stderr)
            return 2
        product, arguments = arguments[1], arguments[2:]
    elif arguments[:1] == ["--renew"]:
        if len(arguments) < 2 or arguments[1] not in ENGINES:
            print(__doc__, file=sys.stderr)
            return 2
        renew, arguments = arguments[1], arguments[2:]
    if len(arguments) > 1 or (arguments and arguments[0].startswith("-")):
        print(__doc__, file=sys.stderr)
        return 2
    root = Path(arguments[0]) if arguments else Path(__file__).resolve().parent.parent
    try:
        if product is not None:
            add_product(root, product)
            print(f"added {product} to {PRODUCTS_FILE.as_posix()}")
        if drill:
            switch_on_drill_logins(root)
            print(f"switched on the drill's logins in {databases_model.BACKUPS_FILE.as_posix()}")
        listed = list(logins(read_products(root), databases_model.read_drill_logins(root)))
        wanted = [password_path(*login) for login in listed]
        renewed = {password_path(*login) for login in listed if login[1] == renew}
    except (Refused, OSError, TypeError, yaml.YAMLError) as error:
        print(f"passwords: {error}", file=sys.stderr)
        return 2

    added = 0
    for path in wanted:
        existed = (root / path).exists()
        if existed and path not in renewed:
            continue
        error = encrypt(root, path)
        if error is not None:
            print(f"passwords: sops could not encrypt {path.as_posix()}: {error}", file=sys.stderr)
            return 1
        print(f"{'renewed' if existed else 'added'} {path.as_posix()}")
        added += 1
    if not added:
        print("nothing to add")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
