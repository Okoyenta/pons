#!/usr/bin/env python3
"""Check the version files and app configuration of both environments (spec 006, contracts/versions.md).

usage: scripts/versions.py [--promotion [--main <ref>]] [--pull-request <base> [--author <login>]] [folder]
       scripts/versions.py --protected [--main <ref>] [folder]

With no mode: the schema of environments/{staging,prod}/{versions,config}.yml and environments/release.yml, each
image known to registry_repositories, images and apps matching, API host ports unique across both environments, no
setting named like a secret.
--promotion: every digest in prod's version file appeared, for the same image, in staging's version file on main
  (first-parent history of <ref>, by default origin/main, else main).
--pull-request <base>: refuses a change to both environments' files (once their version files are on main); if the
  author (--author, else the pull request's author in GITHUB_EVENT_PATH) is the release bot, refuses any change but
  entries of the bot's file.
--protected: prints the images the registry's clean-up must keep (contracts/registry-cleanup.md), from main: per
  environment and image, the digest now and the one the entry held before its last change. One line each:
  `<environment> <image> current|previous <digest>`: the registry's path is not in the repository (it comes from
  pons-registry-fetch, inventory/group_vars/all.yml). Prints nothing when no file names an image.

Prints one line per fault: file, key, reason. Names files, keys, images and digests only, never a setting's value.
Exit 0: all good. 1: a fault. 2: wrong usage.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

ENVIRONMENTS = ("staging", "prod")
REGISTRY_FILE = "inventory/group_vars/all.yml"
PRODUCTS_FILE = "environments/products.yml"
RELEASE_FILE = "environments/release.yml"
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
APP = re.compile(r"[a-z][a-z0-9-]{1,30}")
CONTAINERS = ("api", "worker")
SERVERS = ("app", "workers")
MEMORY = re.compile(r"[1-9][0-9]*[kmg]")
SETTING = re.compile(r"[A-Z][A-Z0-9_]*")
# A setting is plain text in a public repository: anything that sounds like a secret belongs in the app's secrets file.
SECRET_WORDS = {"PASSWORD", "PASSWD", "PASS", "SECRET", "TOKEN", "KEY", "CREDENTIAL", "CREDENTIALS", "PRIVATE", "DSN"}
# Set by the deploy itself (data-model.md "App configuration", Derived; spec 007 contracts/app-settings.md).
RESERVED = {"APP_ENV", "DATABASE_URL", "REDIS_URL", "REDIS_PREFIX"}
APP_FIELDS = {"database", "cache", "migrate", "settings", "secrets", "containers"}
CONTAINER_FIELDS = {"image", "server", "command", "port", "host_port", "memory", "health", "metrics_port", "wait"}
BOT = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*\[bot\]")


def versions_file(environment):
    return f"environments/{environment}/versions.yml"


def config_file(environment):
    return f"environments/{environment}/config.yml"


def read(root, name):
    """The parsed file, or None when it is missing; raises ValueError when it is not valid YAML."""
    path = Path(root) / name
    if not path.is_file():
        return None
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError:
        raise ValueError("not valid YAML") from None  # The parser's message may quote the file.


def registry_images(root):
    """The image names terra's registry_repositories knows: a list of names (a map's keys are taken too)."""
    try:
        settings = read(root, REGISTRY_FILE) or {}
    except ValueError:
        return set()
    known = settings.get("registry_repositories") if isinstance(settings, dict) else None
    if isinstance(known, dict):
        return {str(name) for name in known}
    if isinstance(known, list):
        return {str(name) for name in known}
    return set()


def products(root):
    try:
        data = read(root, PRODUCTS_FILE) or {}
    except ValueError:
        return set()
    names = data.get("products") if isinstance(data, dict) else None
    return {str(name) for name in names} if isinstance(names, list) else set()


def caches(root):
    """The names with a cache login (spec 007): environments/products.yml `cache:`, empty while it is absent."""
    try:
        data = read(root, PRODUCTS_FILE) or {}
    except ValueError:
        return set()
    names = data.get("cache") if isinstance(data, dict) else None
    return {str(name) for name in names} if isinstance(names, list) else set()


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def is_command(value):
    return isinstance(value, list) and value and all(isinstance(part, str) and part for part in value)


def looks_secret(name):
    return bool(set(name.split("_")) & SECRET_WORDS)


def version_faults(root, environment):
    """(faults, {image: digest}, every image named) of one environment's version file."""
    name = versions_file(environment)
    try:
        data = read(root, name)
    except ValueError as error:
        return [f"{name}: {error}"], {}, None
    if data is None:
        return [f"{name}: missing"], {}, None
    if not isinstance(data, dict) or set(data) != {"images"} or not isinstance(data["images"], dict):
        return [f"{name}: must hold images, a mapping, and nothing else"], {}, None
    faults, digests, known = [], {}, registry_images(root)
    for image, entry in data["images"].items():
        where = f"{name}: images.{image}"
        if str(image) not in known:
            faults.append(f"{where}: not in registry_repositories ({REGISTRY_FILE})")
        if not isinstance(entry, dict) or set(entry) != {"version", "digest"}:
            faults.append(f"{where}: must hold version and digest, and nothing else")
            continue
        if not isinstance(entry["version"], (str, int, float)) or isinstance(entry["version"], bool):
            faults.append(f"{where}.version: must be text")
        if not isinstance(entry["digest"], str) or not DIGEST.fullmatch(entry["digest"]):
            faults.append(f"{where}.digest: must be sha256: and 64 lower-case hex digits")
            continue
        digests[str(image)] = entry["digest"]
    return faults, digests, {str(image) for image in data["images"]}


def container_faults(where, container, fields, images):
    """Faults of one container; returns (faults, host_port or None)."""
    if not isinstance(fields, dict):
        return [f"{where}: must be a mapping"], None
    faults = [f"{where}.{field}: unknown field" for field in sorted(set(fields) - CONTAINER_FIELDS, key=str)]
    if fields.get("image") not in images:
        faults.append(f"{where}.image: not an image of the version file")
    if fields.get("server") not in SERVERS:
        faults.append(f"{where}.server: must be app or workers")
    if "command" in fields and not is_command(fields["command"]):
        faults.append(f"{where}.command: must be a list of words")
    if not isinstance(fields.get("memory"), str) or not MEMORY.fullmatch(fields["memory"]):
        faults.append(f"{where}.memory: required, for example 64m")
    if "health" in fields and not (
        is_command(fields["health"]) or (isinstance(fields["health"], str) and fields["health"])
    ):
        faults.append(f"{where}.health: must be a command")
    for field in ("metrics_port", "port", "host_port"):
        if field in fields and not (is_int(fields[field]) and 1 <= fields[field] <= 65535):
            faults.append(f"{where}.{field}: must be a port number")
    if "wait" in fields and not (is_int(fields["wait"]) and fields["wait"] > 0):
        faults.append(f"{where}.wait: must be a positive whole number of seconds")
    host_port = None
    if container == "api":
        # The proxy on app sends the API's address to 127.0.0.1:<host_port>.
        if fields.get("server") != "app":
            faults.append(f"{where}.server: an api runs on app, behind the proxy")
        if "port" not in fields or "host_port" not in fields:
            faults.append(f"{where}: an api needs port and host_port")
        elif is_int(fields["host_port"]):
            host_port = fields["host_port"]
    else:
        faults += [f"{where}.{field}: only an api has one" for field in ("port", "host_port") if field in fields]
    return faults, host_port


def config_faults(root, environment, images):
    """(faults, {host_port: where}, images used, or None when the file cannot be read) of one environment."""
    name = config_file(environment)
    try:
        data = read(root, name)
    except ValueError as error:
        return [f"{name}: {error}"], {}, None
    if data is None:
        return [f"{name}: missing"], {}, None
    if not isinstance(data, dict) or set(data) != {"apps"} or not isinstance(data["apps"], dict):
        return [f"{name}: must hold apps, a mapping, and nothing else"], {}, None
    faults, ports, used, known_products, known_caches = [], {}, set(), products(root), caches(root)
    for app, fields in data["apps"].items():
        where = f"{name}: apps.{app}"
        if not isinstance(app, str) or not APP.fullmatch(app):
            faults.append(f"{where}: name must be lower-case letters, digits and -, 2 to 31, starting with a letter")
        if not isinstance(fields, dict):
            faults.append(f"{where}: must be a mapping")
            continue
        faults += [f"{where}.{field}: unknown field" for field in sorted(set(fields) - APP_FIELDS, key=str)]
        if "database" in fields and fields["database"] not in known_products:
            faults.append(f"{where}.database: not a product of {PRODUCTS_FILE}")
        # Spec 007: the app's containers get REDIS_URL and REDIS_PREFIX from the deploy, from this login's password.
        if "cache" in fields:
            login = fields["cache"]
            password = f"secrets/{environment}/valkey/{login}.sops.yaml"
            if login not in known_caches:
                faults.append(f"{where}.cache: not a name of {PRODUCTS_FILE} cache: (runbook cache-product-add)")
            elif not (Path(root) / password).is_file():
                faults.append(f"{where}.cache: {password} is missing (runbook cache-product-add)")
        if "migrate" in fields:
            migrate = fields["migrate"]
            if not isinstance(migrate, dict) or set(migrate) != {"image", "command"}:
                faults.append(f"{where}.migrate: must hold image and command, and nothing else")
            else:
                if migrate["image"] not in images:
                    faults.append(f"{where}.migrate.image: not an image of the version file")
                used.add(migrate["image"])
                if not is_command(migrate["command"]):
                    faults.append(f"{where}.migrate.command: must be a list of words")
        settings = fields.get("settings", {})
        if not isinstance(settings, dict):
            faults.append(f"{where}.settings: must be a mapping")
            settings = {}
        for setting, value in settings.items():
            if not isinstance(setting, str) or not SETTING.fullmatch(setting):
                faults.append(f"{where}.settings.{setting}: name must be upper-case letters, digits and _")
            elif setting in RESERVED:
                faults.append(f"{where}.settings.{setting}: set by the deploy")
            elif looks_secret(setting):
                faults.append(f"{where}.settings.{setting}: named like a secret; put it in the app's secrets file")
            if isinstance(value, (dict, list)):
                faults.append(f"{where}.settings.{setting}: must be a single value")
        secrets = fields.get("secrets", [])
        if not isinstance(secrets, list) or not all(isinstance(s, str) and SETTING.fullmatch(s) for s in secrets):
            faults.append(f"{where}.secrets: must be a list of upper-case names")
        elif reserved := sorted(set(secrets) & RESERVED):
            faults += [f"{where}.secrets.{name}: set by the deploy" for name in reserved]
        containers = fields.get("containers")
        if not isinstance(containers, dict) or not containers:
            faults.append(f"{where}.containers: required, api and/or worker")
            continue
        for container, spec in containers.items():
            place = f"{where}.containers.{container}"
            if container not in CONTAINERS:
                faults.append(f"{place}: must be api or worker")
                continue
            found, host_port = container_faults(place, container, spec, images)
            faults += found
            if isinstance(spec, dict) and isinstance(spec.get("image"), str):
                used.add(spec["image"])
            if host_port is not None:
                ports[host_port] = place
    return faults, ports, used


def release_faults(root):
    try:
        data = read(root, RELEASE_FILE)
    except ValueError as error:
        return [f"{RELEASE_FILE}: {error}"]
    if not isinstance(data, dict) or set(data) != {"bot", "file"}:
        return [f"{RELEASE_FILE}: must hold bot and file, and nothing else"]
    faults = []
    if data["bot"] is not None and not (isinstance(data["bot"], str) and BOT.fullmatch(data["bot"])):
        faults.append(f"{RELEASE_FILE}: bot: must be a GitHub App's login, <name>[bot], or null")
    if data["file"] != versions_file("staging"):
        faults.append(f"{RELEASE_FILE}: file: must be {versions_file('staging')}")
    return faults


def schema_faults(root):
    faults, ports = [], {}
    for environment in ENVIRONMENTS:
        found, _, images = version_faults(root, environment)
        faults += found
        found, env_ports, used = config_faults(root, environment, images or set())
        faults += found
        if images is not None and used is not None:
            faults += [
                f"{versions_file(environment)}: images.{image}: no app of {config_file(environment)} uses it"
                for image in sorted(images - used)
            ]
        for port, where in sorted(env_ports.items()):
            if port in ports:
                faults.append(f"{where}.host_port: {port} is also used by {ports[port]}")
            else:
                ports[port] = where
    return faults + release_faults(root)


def git(root, *arguments):
    """git's output; RuntimeError when it fails. Its arguments are refs and paths of this repository."""
    command = ["git", *arguments]
    result = subprocess.run(command, cwd=root, capture_output=True, text=True, check=False)  # noqa: S603
    if result.returncode != 0:
        raise RuntimeError(f"git {arguments[0]} failed")
    return result.stdout


def main_ref(root):
    for ref in ("origin/main", "main"):
        try:
            git(root, "rev-parse", "--verify", "--quiet", ref)
        except RuntimeError:
            continue
        return ref
    raise RuntimeError("neither origin/main nor main is here: fetch main's history first")


def digests_at(root, commit, name):
    """{image: digest} of a version file at a commit; {} when it is missing or not valid there."""
    try:
        data = yaml.safe_load(git(root, "show", f"{commit}:{name}"))
    except (RuntimeError, yaml.YAMLError):
        return {}
    images = data.get("images") if isinstance(data, dict) else None
    if not isinstance(images, dict):
        return {}
    return {
        str(image): entry["digest"]
        for image, entry in images.items()
        if isinstance(entry, dict) and isinstance(entry.get("digest"), str)
    }


def staging_history(root, ref):
    """Every (image, digest) staging's version file has held on main, in its first-parent history."""
    name = versions_file("staging")
    seen = set()
    for commit in git(root, "rev-list", "--first-parent", ref, "--", name).split():
        seen |= set(digests_at(root, commit, name).items())
    return seen


def promotion_faults(root, ref=None):
    _, prod, _ = version_faults(root, "prod")
    if not prod:
        return []
    seen = staging_history(root, ref or main_ref(root))
    return [
        f"{versions_file('prod')}: images.{image}: {digest} never ran in staging; promote staging's entry "
        "(runbook promotion-refused)"
        for image, digest in sorted(prod.items())
        if (image, digest) not in seen
    ]


def protected(root, ref=None):
    """[(environment, image, 'current' | 'previous', digest)], from the version files on main (data-model.md)."""
    ref = ref or main_ref(root)
    found = []
    for environment in ENVIRONMENTS:
        name = versions_file(environment)
        commits = git(root, "rev-list", "--first-parent", ref, "--", name).split()
        current = digests_at(root, ref, name)
        for image, digest in sorted(current.items()):
            found.append((environment, image, "current", digest))
            # Newest first: the first commit holding another value is the one before the entry's last change.
            for commit in commits:
                held = digests_at(root, commit, name).get(image)
                if held != digest:
                    if held:
                        found.append((environment, image, "previous", held))
                    break
    return sorted(found)


# The generated passwords' folders: databases' (spec 004) and caches' (spec 007).
DATABASE_PASSWORDS = ("mysql", "postgres", "valkey")


def environment_of(path):
    """staging, prod or None: which environment's files a path belongs to, for FR-004 (version files, configuration,
    app secrets). Database and cache passwords (secrets/<env>/<engine>/) are not counted: the passwords workflow makes a
    product's passwords for both environments in one pull request (runbooks database-product-add, cache-product-add)."""
    for environment in ENVIRONMENTS:
        if path.startswith(tuple(f"secrets/{environment}/{engine}/" for engine in DATABASE_PASSWORDS)):
            return None
        if path.startswith((f"environments/{environment}/", f"secrets/{environment}/")):
            return environment
        if path == f"secrets/{environment}.sops.yaml":
            return environment
    return None


def entries_only(before, after):
    """True when two versions of the bot's file differ in the entries of images only: same comments, same keys."""
    comments = [[line for line in text.splitlines() if line.lstrip().startswith("#")] for text in (before, after)]
    if comments[0] != comments[1]:
        return False
    try:
        data = yaml.safe_load(after)
    except yaml.YAMLError:
        return False
    return isinstance(data, dict) and set(data) == {"images"}


def event_author():
    path = os.environ.get("GITHUB_EVENT_PATH")
    if not path or not Path(path).is_file():
        return None
    event = json.loads(Path(path).read_text(encoding="utf-8"))
    return ((event.get("pull_request") or {}).get("user") or {}).get("login")


def pull_request_faults(root, base, author=None):
    start = git(root, "merge-base", base, "HEAD").strip()
    changed = [line for line in git(root, "diff", "--name-only", "--no-renames", start, "HEAD").splitlines() if line]
    faults = []
    # An environment is one once its version file is on main: the pull request that first adds both is not a change
    # to either (spec 006, PR 4). From then on the rule holds for every file of both.
    existing = {e for e in ENVIRONMENTS if allowed_existed(root, start, versions_file(e))}
    touched = {environment_of(path) for path in changed} & existing
    if len(touched) > 1:
        faults.append(
            "this pull request changes both staging's and prod's files; one environment per pull request (FR-004)"
        )
    try:
        rule = read(root, RELEASE_FILE) or {}
    except ValueError:
        rule = {}
    bot = rule.get("bot") if isinstance(rule, dict) else None
    if bot and author == bot:
        allowed = rule.get("file")
        faults += [f"{path}: the release bot may change {allowed} only" for path in changed if path != allowed]
        if allowed in changed:
            before = git(root, "show", f"{start}:{allowed}") if allowed_existed(root, start, allowed) else ""
            after = (Path(root) / allowed).read_text(encoding="utf-8")
            if not entries_only(before, after):
                faults.append(f"{allowed}: the release bot may change the entries of images only")
    return faults


def allowed_existed(root, commit, name):
    return bool(git(root, "ls-tree", "--name-only", commit, "--", name).strip())


def main(arguments):
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--promotion", action="store_true")
    parser.add_argument("--protected", action="store_true")
    parser.add_argument("--main")
    parser.add_argument("--pull-request", dest="base")
    parser.add_argument("--author")
    parser.add_argument("folder", nargs="?")
    try:
        options = parser.parse_args(arguments)
    except SystemExit:
        print(__doc__, file=sys.stderr)
        return 2
    root = Path(options.folder) if options.folder else Path(__file__).resolve().parent.parent
    if not root.is_dir():
        print(__doc__, file=sys.stderr)
        return 2
    try:
        if options.protected:
            for environment, image, kind, digest in protected(root, options.main):
                print(environment, image, kind, digest)
            return 0
        if options.promotion:
            faults, done = promotion_faults(root, options.main), "promotion"
        elif options.base:
            faults, done = pull_request_faults(root, options.base, options.author or event_author()), "pull request"
        else:
            faults, done = schema_faults(root), "version files"
    except RuntimeError as error:
        print(f"versions: {error}")
        return 1
    for fault in faults:
        print(fault)
    print(f"{done}: {len(faults)} faults" if faults else f"{done}: no faults")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
