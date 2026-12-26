#!/usr/bin/env python3
"""Check that every file in secrets/ is properly encrypted, without any key.

usage: scripts/check_secrets.py [repository folder]

A file passes when its name belongs to an environment, every value is encrypted, and it can be opened
by exactly that environment's key and the recovery key, as listed in .sops.yaml. Three kinds of file:
secrets/<env>.sops.yaml; since spec 004 one file per database password,
secrets/<env>/<engine>/<login>.sops.yaml, which holds `password` and nothing else; since spec 006 one file per
app and environment, secrets/<env>/apps/<app>.sops.yaml, staging and prod only; and since spec 007 one file per cache
login, secrets/<env>/valkey/<login>.sops.yaml, staging and prod only, which holds `password` and nothing else. Values are never
printed, only the names that lead to them. Exit 0: all good. 1: a fault. 2: wrong usage.
"""

import re
import sys
from pathlib import Path

import databases_model
import yaml

ENVIRONMENTS = ("staging", "prod", "shared", "dev")
# Spec 004 (research.md R2): the passwords the passwords workflow makes, encrypted with public keys only, so each is
# a new file. dev has no database.
FOLDER_ENVIRONMENTS = ("staging", "prod", "shared")
PASSWORD_FILE = re.compile(r"(staging|prod|shared)/(mysql|postgres)/[a-z0-9_]+\.sops\.yaml")
# Spec 006 (data-model.md "App secrets"): an app's own secrets, per environment, made with the public keys only.
APP_ENVIRONMENTS = ("staging", "prod")
APP_FILE = re.compile(r"(staging|prod)/apps/[a-z][a-z0-9-]{1,30}\.sops\.yaml")
# Spec 007 (research.md R6): the caches' passwords, made like the database passwords. Each environment has its own cache.
CACHE_ENVIRONMENTS = ("staging", "prod")
CACHE_FILE = re.compile(r"(staging|prod)/valkey/[a-z0-9_]+\.sops\.yaml")
ENCRYPTED = re.compile(r"ENC\[AES256_GCM,data:[^,\]]*,iv:[^,\]]+,tag:[^,\]]+,type:[a-z]+\]")
READABLE_COMMENT = re.compile(r"(^|\s)#(?!ENC\[)")
# Post-quantum keys only. Anyone can keep a copy of these files, the repository being public, and age
# warns that files made for its older keys may one day be opened (spec 001, research.md R7).
PUBLIC_KEY = re.compile(r"age1pq1[a-z0-9]{1900,2000}")
# What SOPS writes by default. Anything else is another kind of key, or an option that leaves values
# readable. The default suffix option is harmless: a value it left readable is caught as a value.
SOPS_FIELDS = {"age", "lastmodified", "mac", "unencrypted_suffix", "version"}


class UniqueKeyLoader(yaml.SafeLoader):
    """Refuses a repeated name: YAML keeps only the last one, which would hide a readable value."""


def _mapping(loader, node, deep=False):
    names = [loader.construct_object(key, deep=True) for key, _ in node.value]
    if len(names) != len(set(map(str, names))):
        raise yaml.YAMLError("a name is repeated")
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def load(path):
    """Return the parsed file, or None when it is not one valid YAML mapping."""
    try:
        # A SafeLoader with one more refusal, so it is as safe.
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueKeyLoader)  # noqa: S506
    except (yaml.YAMLError, UnicodeDecodeError, TypeError, ValueError):
        return None  # The parser's message may quote the file, so it is dropped.
    return data if isinstance(data, dict) else None


def readable_values(value, where=""):
    """Yield the place of every value that is not encrypted. Empty values hide nothing."""
    if isinstance(value, dict):
        for name, item in value.items():
            yield from readable_values(item, f"{where}.{name}" if where else str(name))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from readable_values(item, f"{where}[{index}]")
    elif value is not None and value != "" and not ENCRYPTED.fullmatch(str(value)):
        yield where


def read_rules(path):
    """Return ({environment: its key}, recovery key, faults, folders with rules) from .sops.yaml. A folder is an
    environment (its password files), <environment>/apps (its apps' files) or <environment>/valkey (its cache's)."""
    config = load(path) if path.is_file() else None
    if config is None:
        return {}, None, [".sops.yaml: missing or not valid"], set()
    if set(config) != {"creation_rules"} or not isinstance(config["creation_rules"], list):
        return {}, None, [".sops.yaml: must hold creation_rules and nothing else"], set()

    recipients, folders, apps, caches, faults = {}, {}, {}, {}, []
    for rule in config["creation_rules"]:
        if not isinstance(rule, dict) or set(rule) != {"path_regex", "age"}:
            faults.append(".sops.yaml: every rule must hold path_regex and age, and nothing else")
            continue
        # The path accepts both slashes, so that SOPS finds the rule on Windows too.
        names = [e for e in ENVIRONMENTS if rule["path_regex"] == rf"^secrets[/\\]{e}\.sops\.yaml$"]
        folder = [e for e in FOLDER_ENVIRONMENTS if rule["path_regex"] == folder_rule(e)]
        app = [e for e in APP_ENVIRONMENTS if rule["path_regex"] == app_rule(e)]
        cache = [e for e in CACHE_ENVIRONMENTS if rule["path_regex"] == cache_rule(e)]
        keys = rule["age"].split(",") if isinstance(rule["age"], str) else rule["age"] or []
        keys = [str(key).strip() for key in keys]
        if folder and folder[0] not in folders:
            folders[folder[0]] = set(keys)
            continue
        if app and app[0] not in apps:
            apps[app[0]] = set(keys)
            continue
        if cache and cache[0] not in caches:
            caches[cache[0]] = set(keys)
            continue
        if not names or names[0] in recipients:
            faults.append(".sops.yaml: a rule does not match exactly one environment's file, or repeats one")
            continue
        if len(keys) != 2 or len(set(keys)) != 2 or not all(PUBLIC_KEY.fullmatch(key) for key in keys):
            faults.append(
                f".sops.yaml: {names[0]} needs two different post-quantum public keys, its own and the recovery key"
            )
            continue
        recipients[names[0]] = set(keys)

    faults += [f".sops.yaml: no valid rule for {e}" for e in ENVIRONMENTS if e not in recipients]
    # A password file opens with exactly what its environment's main file opens with.
    faults += [
        f".sops.yaml: {e}'s password files need the same keys as secrets/{e}.sops.yaml"
        for e, keys in folders.items()
        if e in recipients and keys != recipients[e]
    ]
    faults += [
        f".sops.yaml: {e}'s app secrets files need the same keys as secrets/{e}.sops.yaml"
        for e, keys in apps.items()
        if e in recipients and keys != recipients[e]
    ]
    faults += [
        f".sops.yaml: {e}'s cache password files need the same keys as secrets/{e}.sops.yaml"
        for e, keys in caches.items()
        if e in recipients and keys != recipients[e]
    ]
    if faults:
        return {}, None, faults, set()
    common = set.intersection(*recipients.values())
    if len(common) != 1 or len(set.union(*recipients.values())) != len(ENVIRONMENTS) + 1:
        return {}, None, [".sops.yaml: needs five different keys, with only the recovery key in every rule"], set()
    recovery = common.pop()
    with_rules = set(folders) | {f"{e}/apps" for e in apps} | {f"{e}/valkey" for e in caches}
    return {e: (keys - {recovery}).pop() for e, keys in recipients.items()}, recovery, [], with_rules


def folder_rule(environment):
    """The path_regex of an environment's password files, accepting both slashes as the other rules do."""
    return rf"^secrets[/\\]{environment}[/\\](mysql|postgres)[/\\][a-z0-9_]+\.sops\.yaml$"


def app_rule(environment):
    """The path_regex of an environment's app secrets files (spec 006)."""
    return rf"^secrets[/\\]{environment}[/\\]apps[/\\][a-z][a-z0-9-]*\.sops\.yaml$"


def cache_rule(environment):
    """The path_regex of an environment's cache password files (spec 007)."""
    return rf"^secrets[/\\]{environment}[/\\]valkey[/\\][a-z0-9_]+\.sops\.yaml$"


def is_password_file(inside):
    """True for a file that holds one generated password: a database's (spec 004) or a cache's (spec 007)."""
    return bool(PASSWORD_FILE.fullmatch(inside) or CACHE_FILE.fullmatch(inside))


def check_file(path, name, environment, keys, recovery):
    """Return the faults of one secrets file."""
    data = load(path)
    if data is None:
        return [f"{name}: not valid YAML, or a name is repeated"]
    sops = data.pop("sops", None)
    if not isinstance(sops, dict):
        return [f"{name}: not encrypted"]

    faults = [f"{name}: readable value at {where}" for where in readable_values(data)]
    if is_password_file(path.parent.parent.name + "/" + path.parent.name + "/" + path.name) and set(data) != {
        "password"
    }:
        faults.append(f"{name}: must hold password and nothing else")
    if any(READABLE_COMMENT.search(line) for line in path.read_text(encoding="utf-8").splitlines()):
        faults.append(f"{name}: readable comment")
    if set(sops) - SOPS_FIELDS:
        faults.append(f"{name}: unexpected encryption settings: {', '.join(sorted(map(str, set(sops) - SOPS_FIELDS)))}")
    if not ENCRYPTED.fullmatch(str(sops.get("mac"))):
        faults.append(f"{name}: its integrity code is missing")

    entries = sops.get("age")
    entries = entries if isinstance(entries, list) else []
    if not all(isinstance(entry, dict) and set(entry) == {"recipient", "enc"} for entry in entries):
        return faults + [f"{name}: its list of keys is not valid"]
    present = {str(entry["recipient"]) for entry in entries}
    if keys[environment] not in present:
        faults.append(f"{name}: not encrypted for the {environment} key")
    if recovery not in present:
        faults.append(f"{name}: not encrypted for the recovery key")
    for key in sorted(present - {keys[environment], recovery}):
        owner = next((e for e, k in keys.items() if k == key), None)
        faults.append(f"{name}: also opens with {f'the {owner} key' if owner else 'an unknown key'}")
    return faults


def check(root):
    """Return every fault in the repository folder."""
    folder = root / "secrets"
    files = sorted(p for p in folder.rglob("*") if not p.is_dir()) if folder.is_dir() else []
    if not files and not (root / ".sops.yaml").exists():
        return []
    keys, recovery, faults, folders = read_rules(root / ".sops.yaml")
    known = {f"{e}.sops.yaml": e for e in ENVIRONMENTS}
    missing_rules = set()
    for path in files:
        name = path.relative_to(root).as_posix()
        inside = path.relative_to(folder).as_posix()
        environment = known.get(inside)
        if environment is None and PASSWORD_FILE.fullmatch(inside):
            environment = inside.split("/", 1)[0]
            if recovery is not None and environment not in folders:
                missing_rules.add(f"{environment}'s password files")
        elif environment is None and CACHE_FILE.fullmatch(inside):
            environment = inside.split("/", 1)[0]
            if recovery is not None and f"{environment}/valkey" not in folders:
                missing_rules.add(f"{environment}'s cache password files")
        elif environment is None and APP_FILE.fullmatch(inside):
            environment = inside.split("/", 1)[0]
            if recovery is not None and f"{environment}/apps" not in folders:
                missing_rules.add(f"{environment}'s app secrets files")
        if environment is None:
            faults.append(f"{name}: not the secrets file of a known environment")
        elif path.is_symlink():
            faults.append(f"{name}: must be a real file")
        elif recovery is not None:
            faults += check_file(path, name, environment, keys, recovery)
        elif not isinstance((load(path) or {}).get("sops"), dict):
            faults.append(f"{name}: not encrypted")
    faults += [f".sops.yaml: no rule for {kind}" for kind in sorted(missing_rules)]
    faults += password_file_faults(root, [p.relative_to(root).as_posix() for p in files])
    return faults


def password_file_faults(root, names):
    """Spec 004, research.md R12: every login of the model has its file, and no file lacks a login. Spec 005: the model
    includes the drill's logins when switched on, and environments/replaced.yml must be valid. Spec 007: the same for the
    caches' logins, and the `cache:` list must be valid."""
    if not (root / databases_model.PRODUCTS_FILE).is_file():
        return []
    products = databases_model.read_products(root)
    # A list with a bad name is reported as such, not as the password files its names would need.
    if faults := databases_model.product_faults(products):
        return faults
    # Spec 005: the drill's logins once switched on, and databases replaced by a restore (their logins keep their files).
    try:
        drill_logins = databases_model.read_drill_logins(root)
    except (TypeError, yaml.YAMLError) as error:
        return [str(error)]
    replaced = databases_model.read_replaced(root)
    if faults := databases_model.replaced_faults(replaced, products):
        return faults
    cache = databases_model.read_cache(root)
    if faults := databases_model.cache_faults(cache):
        return faults
    built = databases_model.model(products, replaced, drill_logins, cache)
    needed = {login["file"] for engine in ("mysql", "postgres", "valkey") for login in built[engine]["logins"]}
    present = {name for name in names if is_password_file(name.removeprefix("secrets/"))}
    return [
        f"{name}: missing; start the passwords workflow (runbook database-password-missing)"
        for name in sorted(needed - present)
    ] + [f"{name}: no login needs it; remove it by pull request" for name in sorted(present - needed)]


def main(arguments):
    root = Path(arguments[0]) if arguments else Path(__file__).resolve().parent.parent
    if len(arguments) > 1 or not root.is_dir():
        print(__doc__, file=sys.stderr)
        return 2
    faults = check(root)
    for fault in faults:
        print(fault)
    print(f"secrets: {len(faults)} faults" if faults else "secrets: no faults")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
