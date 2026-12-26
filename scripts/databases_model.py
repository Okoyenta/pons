#!/usr/bin/env python3
"""The databases and logins pons owns, their backups, and the caches' logins (specs 004, 005 and 007, data-model.md of
each).

usage: scripts/databases_model.py [repository folder]     prints the model as JSON
       scripts/databases_model.py --replaced-since <file>  checks environments/replaced.yml against an older copy

Built from environments/products.yml, environments/replaced.yml and environments/backups.yml. The one place that says
which database exists, which login may open what, its connection cap, where its password lives, which backup job
copies it, and which logins each environment's cache has (spec 007). playbooks/databases.yml and playbooks/backups.yml read this output; the tests, scripts/check_secrets.py,
scripts/passwords.py and scripts/databases_diff.py import it. No secret is read here.
"""

import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PRODUCTS_FILE = Path("environments/products.yml")
# Spec 005, research.md R9: databases replaced by a restore, <database>: <number>.
REPLACED_FILE = Path("environments/replaced.yml")
# Spec 005, research.md R7: whether the restore drill's logins exist. Switched on by the passwords workflow together
# with their passwords, so that no listed login ever lacks its file.
BACKUPS_FILE = Path("environments/backups.yml")
# MySQL's longest database name.
MYSQL_NAME_LIMIT = 64
# research.md R4: what a consistent mysqldump --single-transaction --no-tablespaces needs, and nothing more.
MYSQL_BACKUP = "SELECT,SHOW VIEW,TRIGGER,EVENT,LOCK TABLES"
# research.md R4, R13. Caps per login; the run checks they fit the server's limit.
MYSQL_CAPS = {"prod": 20, "staging": 5, "keycloak": 15, "backup": 2, "metrics": 3, "drill": 2}
POSTGRES_CAPS = {"prod": 15, "staging": 5, "backup": 2, "metrics": 3, "drill": 2}
# PostgreSQL role attributes. Only the drill's login may create a database, and only to restore into it (spec 005,
# research.md R7); pg_hba.conf still lets it open none but its scratch database and `postgres`.
POSTGRES_ATTRIBUTES = "NOSUPERUSER,NOCREATEDB,NOCREATEROLE,NOREPLICATION,NOBYPASSRLS"
POSTGRES_DRILL_ATTRIBUTES = "NOSUPERUSER,CREATEDB,NOCREATEROLE,NOREPLICATION,NOBYPASSRLS"
# Spec 005, data-model.md "Backup job": the nightly jobs, in the order they run (UTC, before the 04:00 reboot).
BACKUP_TIMES = {"mysql-prod": "02:00", "mysql-staging": "02:30", "postgres-prod": "02:45", "postgres-staging": "03:00"}
# The drill: the 1st of each month, in daylight (research.md R1). A systemd OnCalendar value.
DRILL_TIME = "*-*-01 10:00:00 UTC"
SCRATCH_SUFFIX = "_drill"


# data-model.md, Product.name: becomes <p>_staging, within MySQL's 32 characters, with no `_` to blur the split.
PRODUCT_NAME = re.compile(r"[a-z][a-z0-9]{1,19}")
# Names a product may not take, because its logins would be another login's (data-model.md, Login).
RESERVED = {"ai", "backup", "metrics", "keycloak", "killbill", "drill"}
# Spec 007, data-model.md "Cache login.name": the proof's temporary logins, which never have a password file.
CACHE_RESERVED = {"proofa", "proofb"}


def product_faults(products):
    """FR-019: what is wrong with the list itself. Empty if every name is valid, unreserved and listed once."""
    if not isinstance(products, list):
        return [f"{PRODUCTS_FILE.as_posix()}: products must be a list"]
    faults = [
        f"{PRODUCTS_FILE.as_posix()}: {name!r} is not a valid product name (lower-case letters and digits, 2 to 20,"
        f" starting with a letter, and not one of {', '.join(sorted(RESERVED))})"
        for name in products
        if not isinstance(name, str) or not PRODUCT_NAME.fullmatch(name) or name in RESERVED
    ]
    faults += [
        f"{PRODUCTS_FILE.as_posix()}: {name!r} is listed twice"
        for name in sorted({n for n in products if isinstance(n, str) and products.count(n) > 1})
    ]
    return faults


def cache_faults(cache):
    """Spec 007, data-model.md "Products list": what is wrong with the `cache:` list. The same rules as a product's name,
    and not one of the proof's logins. A name need not be in `products:`: a product may want a cache and no database.
    None (no list yet: the caches' logins are not switched on) is valid."""
    where = PRODUCTS_FILE.as_posix()
    if cache is None:
        return []
    if not isinstance(cache, list):
        return [f"{where}: cache must be a list"]
    taken = RESERVED | CACHE_RESERVED
    faults = [
        f"{where}: {name!r} is not a valid cache name (lower-case letters and digits, 2 to 20, starting with a letter,"
        f" and not one of {', '.join(sorted(taken))})"
        for name in cache
        if not isinstance(name, str) or not PRODUCT_NAME.fullmatch(name) or name in taken
    ]
    faults += [
        f"{where}: cache {name!r} is listed twice"
        for name in sorted({n for n in cache if isinstance(n, str) and cache.count(n) > 1})
    ]
    return faults


def read_products(root=ROOT):
    data = yaml.safe_load((root / PRODUCTS_FILE).read_text(encoding="utf-8")) or {}
    return list(data.get("products") or [])


def read_cache(root=ROOT):
    """environments/products.yml's `cache:` list (spec 007). None while the line is absent: the caches' logins are
    switched on by the passwords workflow, which writes `cache: []` together with the `metrics` logins' passwords, so
    that no listed login ever lacks its file (as environments/backups.yml's drill_logins). Anything else is returned as
    is, for cache_faults to refuse."""
    data = yaml.safe_load((root / PRODUCTS_FILE).read_text(encoding="utf-8")) or {}
    return data.get("cache")


def password_file(environment, engine, login):
    return f"secrets/{environment}/{engine}/{login}.sops.yaml"


def read_replaced(root=ROOT):
    """environments/replaced.yml as {database: number}; {} when the file or the list is absent."""
    path = root / REPLACED_FILE
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    replaced = data.get("replaced")
    return {} if replaced is None else replaced


def read_drill_logins(root=ROOT):
    """environments/backups.yml's drill_logins; False when the file is absent. Anything but a boolean is refused."""
    path = root / BACKUPS_FILE
    if not path.is_file():
        return False
    value = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("drill_logins", False)
    if not isinstance(value, bool):
        raise TypeError(f"{BACKUPS_FILE.as_posix()}: drill_logins must be true or false")
    return value


def base_names(products):
    """Every database the model makes, by the name it has before any replacement."""
    return (
        [f"{p}_{e}" for e in ("prod", "staging") for p in products]
        + ["keycloak"]
        + [f"ai_{e}" for e in ("prod", "staging")]
    )


def replaced_faults(replaced, products, previous=None):
    """Spec 005, data-model.md "Replacement number": what is wrong with environments/replaced.yml. With `previous`
    (main's copy), a number that went down or a database taken off the list is a fault too: a name is never reused."""
    where = REPLACED_FILE.as_posix()
    if not isinstance(replaced, dict):
        return [f"{where}: replaced must be a mapping of database to number"]
    faults = []
    known = set(base_names(products))
    for database, number in replaced.items():
        if database not in known:
            faults.append(f"{where}: {database!r} is not a database of the model")
        elif isinstance(number, bool) or not isinstance(number, int) or number < 2:
            faults.append(f"{where}: {database}'s number must be a whole number of 2 or more")
        elif len(f"{database}_{number}{SCRATCH_SUFFIX}") > MYSQL_NAME_LIMIT:
            faults.append(f"{where}: {database}_{number} is too long for a database name")
    for database, number in (previous or {}).items():
        now = replaced.get(database)
        if isinstance(number, int) and (not isinstance(now, int) or now < number):
            faults.append(f"{where}: {database} was {number}; a number may only grow, and a line never goes")
    return faults


def model(products, replaced=None, drill_logins=False, cache=None):
    """Return {"mysql", "postgres", "valkey", "backups"} (specs 004, 005 and 007, data-model.md). The databases' engines
    hold "databases", "logins" and "scratch"; "valkey" holds the caches' "logins"; "backups" holds the nightly "jobs"
    and the "drill"."""
    replaced = replaced or {}

    def current(name):
        return f"{name}_{replaced[name]}" if name in replaced else name

    def database(name, environment, target, **fields):
        entry = {"name": current(name), "environment": environment, "target": target, **fields}
        if name in replaced:
            entry["replaces"] = name
        return entry

    mysql_databases, mysql_logins = [], []
    for environment in ("prod", "staging"):
        for product in products:
            name = f"{product}_{environment}"
            mysql_databases.append(database(name, environment, environment, collation="utf8mb4_0900_ai_ci"))
            mysql_logins.append(
                {
                    "name": name,
                    "environment": environment,
                    "target": environment,
                    "kind": "app",
                    "cap": MYSQL_CAPS[environment],
                    "privileges": {f"{current(name)}.*": "ALL"},
                    "file": password_file(environment, "mysql", name),
                }
            )
    # Keycloak serves both realms from one database; it counts as prod for backups (data-model.md, Database).
    mysql_databases.append(database("keycloak", "shared", "shared", collation="utf8mb4_bin"))
    mysql_logins.append(
        {
            "name": "keycloak",
            "environment": "shared",
            "target": "shared",
            "kind": "service",
            "cap": MYSQL_CAPS["keycloak"],
            "privileges": {f"{current('keycloak')}.*": "ALL"},
            "file": password_file("shared", "mysql", "keycloak"),
        }
    )
    readable = {
        "prod": [current(f"{p}_prod") for p in products] + [current("keycloak")],
        "staging": [current(f"{p}_staging") for p in products],
    }
    for environment in ("prod", "staging"):
        mysql_logins.append(
            {
                "name": f"backup_{environment}",
                "environment": environment,
                "target": environment,
                "kind": "backup",
                "cap": MYSQL_CAPS["backup"],
                "privileges": {f"{name}.*": MYSQL_BACKUP for name in readable[environment]},
                "file": password_file(environment, "mysql", f"backup_{environment}"),
            }
        )
    mysql_logins.append(
        {
            "name": "metrics",
            "environment": "prod",
            "target": "prod",
            "kind": "metrics",
            "cap": MYSQL_CAPS["metrics"],
            # Server health and storage sizes, no row of app data (research.md R4, R8).
            "privileges": {"*.*": "PROCESS,REPLICATION CLIENT", "performance_schema.*": "SELECT"},
            "file": password_file("prod", "mysql", "metrics"),
        }
    )
    # Spec 005, research.md R7: one scratch database per prod database, made and removed by the drill itself.
    mysql_scratch = [
        {"name": f"{name}{SCRATCH_SUFFIX}", "of": name, "environment": "prod"} for name in readable["prod"]
    ]
    if drill_logins:
        mysql_logins.append(
            {
                "name": "drill_prod",
                "environment": "prod",
                "target": "prod",
                "kind": "drill",
                "cap": MYSQL_CAPS["drill"],
                "privileges": {f"{scratch['name']}.*": "ALL" for scratch in mysql_scratch},
                "file": password_file("prod", "mysql", "drill_prod"),
            }
        )

    postgres_databases, postgres_logins = [], []
    for environment in ("prod", "staging"):
        name = f"ai_{environment}"
        postgres_databases.append(database(name, environment, environment, owner=name))
        postgres_logins.append(
            {
                "name": name,
                "environment": environment,
                "target": environment,
                "kind": "app",
                "cap": POSTGRES_CAPS[environment],
                "databases": [current(name)],
                "attributes": POSTGRES_ATTRIBUTES,
                "file": password_file(environment, "postgres", name),
            }
        )
        postgres_logins.append(
            {
                "name": f"backup_{environment}",
                "environment": environment,
                "target": environment,
                "kind": "backup",
                "cap": POSTGRES_CAPS["backup"],
                "databases": [current(name)],
                "attributes": POSTGRES_ATTRIBUTES,
                "file": password_file(environment, "postgres", f"backup_{environment}"),
            }
        )
    postgres_logins.append(
        {
            "name": "metrics",
            "environment": "prod",
            "target": "prod",
            "kind": "metrics",
            "cap": POSTGRES_CAPS["metrics"],
            # pg_monitor reads statistics and sizes; the database `postgres` holds no app data.
            "databases": ["postgres"],
            "attributes": POSTGRES_ATTRIBUTES,
            "file": password_file("prod", "postgres", "metrics"),
        }
    )
    postgres_scratch = [
        {"name": f"{current('ai_prod')}{SCRATCH_SUFFIX}", "of": current("ai_prod"), "environment": "prod"}
    ]
    if drill_logins:
        postgres_logins.append(
            {
                "name": "drill_prod",
                "environment": "prod",
                "target": "prod",
                "kind": "drill",
                "cap": POSTGRES_CAPS["drill"],
                # `postgres` first: it is where the drill logs in to make its scratch database.
                "databases": ["postgres", postgres_scratch[0]["name"]],
                "attributes": POSTGRES_DRILL_ATTRIBUTES,
                "file": password_file("prod", "postgres", "drill_prod"),
            }
        )
    for engine, logins in (("mysql", mysql_logins), ("postgres", postgres_logins)):
        for login in logins:
            login["engine"] = engine

    # Spec 007, data-model.md "Cache login": each environment's cache has a statistics-only `metrics` login and one
    # login per name in `cache:`, limited to keys that start with its prefix. Nothing to back up: the caches keep no data.
    # No list (None): the caches' logins are not switched on yet, and there are none.
    valkey_logins = []
    for environment in ("prod", "staging") if cache is not None else ():
        valkey_logins.append(
            {
                "name": "metrics",
                "environment": environment,
                "target": environment,
                "kind": "metrics",
                "file": password_file(environment, "valkey", "metrics"),
            }
        )
        for name in cache:
            valkey_logins.append(
                {
                    "name": name,
                    "environment": environment,
                    "target": environment,
                    "kind": "product",
                    "prefix": f"{name}:",
                    "file": password_file(environment, "valkey", name),
                }
            )
    for login in valkey_logins:
        login["engine"] = "valkey"

    # Spec 005, data-model.md "Backup job": one job per engine and environment, through that environment's backup login.
    backup_jobs = [
        {
            "job": f"{engine}-{environment}",
            "engine": engine,
            "environment": environment,
            "target": environment,
            "login": f"backup_{environment}",
            "databases": databases,
            "store": f"ai-backups-{environment}",
            "heartbeat": f"{engine}_{environment}",
            "time": BACKUP_TIMES[f"{engine}-{environment}"],
        }
        for engine, environment, databases in (
            ("mysql", "prod", readable["prod"]),
            ("mysql", "staging", readable["staging"]),
            ("postgres", "prod", [current("ai_prod")]),
            ("postgres", "staging", [current("ai_staging")]),
        )
    ]
    return {
        "mysql": {"databases": mysql_databases, "logins": mysql_logins, "scratch": mysql_scratch},
        "postgres": {"databases": postgres_databases, "logins": postgres_logins, "scratch": postgres_scratch},
        "valkey": {"logins": valkey_logins},
        "backups": {
            "jobs": backup_jobs,
            "drill": {
                "job": "restore-drill",
                "target": "prod",
                "login": "drill_prod",
                "jobs": ["mysql-prod", "postgres-prod"],
                "store": "ai-backups-prod",
                "heartbeat": "restore_drill",
                "time": DRILL_TIME,
            },
        },
    }


def build(root=ROOT):
    """The model of the repository at root."""
    return model(read_products(root), read_replaced(root), read_drill_logins(root), read_cache(root))


def main(arguments):
    if arguments[:1] == ["--replaced-since"]:
        # Spec 005, data-model.md "Replacement number.Checks": main's copy against this one. An absent file is empty.
        if len(arguments) != 2:
            print(__doc__, file=sys.stderr)
            return 2
        older = Path(arguments[1])
        previous = (yaml.safe_load(older.read_text(encoding="utf-8")) or {}).get("replaced") if older.is_file() else {}
        faults = replaced_faults(read_replaced(), read_products(), previous or {})
        for fault in faults:
            print(fault)
        return 1 if faults else 0
    if len(arguments) > 1:
        print(__doc__, file=sys.stderr)
        return 2
    root = Path(arguments[0]) if arguments else ROOT
    print(json.dumps(build(root), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
