#!/usr/bin/env python3
"""The databases and logins pons owns, built from environments/products.yml (spec 004, data-model.md).

usage: scripts/databases_model.py [repository folder]     prints the model as JSON

The one place that says which database exists, which login may open what, its connection cap and where its
password lives. playbooks/databases.yml reads this output; the tests and scripts/databases_diff.py import it.
No secret is read here.
"""

import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PRODUCTS_FILE = Path("environments/products.yml")
# research.md R4: what a consistent mysqldump --single-transaction --no-tablespaces needs, and nothing more.
MYSQL_BACKUP = "SELECT,SHOW VIEW,TRIGGER,EVENT,LOCK TABLES"
# research.md R4, R13. Caps per login; the run checks they fit the server's limit.
MYSQL_CAPS = {"prod": 20, "staging": 5, "keycloak": 15, "backup": 2, "metrics": 3}
POSTGRES_CAPS = {"prod": 15, "staging": 5, "backup": 2, "metrics": 3}


# data-model.md, Product.name: becomes <p>_staging, within MySQL's 32 characters, with no `_` to blur the split.
PRODUCT_NAME = re.compile(r"[a-z][a-z0-9]{1,19}")
# Names a product may not take, because its logins would be another login's (data-model.md, Login).
RESERVED = {"ai", "backup", "metrics", "keycloak", "killbill"}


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


def read_products(root=ROOT):
    data = yaml.safe_load((root / PRODUCTS_FILE).read_text(encoding="utf-8")) or {}
    return list(data.get("products") or [])


def password_file(environment, engine, login):
    return f"secrets/{environment}/{engine}/{login}.sops.yaml"


def model(products):
    """Return {"mysql": {...}, "postgres": {...}}, each with "databases" and "logins" (data-model.md)."""
    mysql_databases, mysql_logins = [], []
    for environment in ("prod", "staging"):
        for product in products:
            name = f"{product}_{environment}"
            mysql_databases.append(
                {"name": name, "environment": environment, "target": environment, "collation": "utf8mb4_0900_ai_ci"}
            )
            mysql_logins.append(
                {
                    "name": name,
                    "environment": environment,
                    "target": environment,
                    "kind": "app",
                    "cap": MYSQL_CAPS[environment],
                    "privileges": {f"{name}.*": "ALL"},
                    "file": password_file(environment, "mysql", name),
                }
            )
    # Keycloak serves both realms from one database; it counts as prod for backups (data-model.md, Database).
    mysql_databases.append(
        {"name": "keycloak", "environment": "shared", "target": "shared", "collation": "utf8mb4_bin"}
    )
    mysql_logins.append(
        {
            "name": "keycloak",
            "environment": "shared",
            "target": "shared",
            "kind": "service",
            "cap": MYSQL_CAPS["keycloak"],
            "privileges": {"keycloak.*": "ALL"},
            "file": password_file("shared", "mysql", "keycloak"),
        }
    )
    for environment, extra in (("prod", ["keycloak"]), ("staging", [])):
        readable = [f"{p}_{environment}" for p in products] + extra
        mysql_logins.append(
            {
                "name": f"backup_{environment}",
                "environment": environment,
                "target": environment,
                "kind": "backup",
                "cap": MYSQL_CAPS["backup"],
                "privileges": {f"{database}.*": MYSQL_BACKUP for database in readable},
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

    postgres_databases, postgres_logins = [], []
    for environment in ("prod", "staging"):
        name = f"ai_{environment}"
        postgres_databases.append({"name": name, "environment": environment, "target": environment, "owner": name})
        postgres_logins.append(
            {
                "name": name,
                "environment": environment,
                "target": environment,
                "kind": "app",
                "cap": POSTGRES_CAPS[environment],
                "databases": [name],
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
                "databases": [name],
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
            "file": password_file("prod", "postgres", "metrics"),
        }
    )
    for engine, logins in (("mysql", mysql_logins), ("postgres", postgres_logins)):
        for login in logins:
            login["engine"] = engine
    return {
        "mysql": {"databases": mysql_databases, "logins": mysql_logins},
        "postgres": {"databases": postgres_databases, "logins": postgres_logins},
    }


def main(arguments):
    if len(arguments) > 1:
        print(__doc__, file=sys.stderr)
        return 2
    root = Path(arguments[0]) if arguments else ROOT
    print(json.dumps(model(read_products(root)), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
