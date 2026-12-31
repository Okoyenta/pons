#!/usr/bin/env python3
"""Check the hosted sites file and work out what its deploy runs (spec 009, data-model.md, contracts/sites-file.md).

usage: scripts/sites.py [--file <path>] [folder]
       scripts/sites.py --plan [--file <path>] [folder]
       scripts/sites.py --changed <base> [folder]
       scripts/sites.py --removed-static <base> [folder]
       scripts/sites.py --protected [folder]

With no mode: the schema of environments/prod/sites.yml, addresses that are ours and free, slots, memory of all sites
together, nothing that looks like a secret.
--plan: prints the deploy's plan as JSON: each program's project, ports, limits, configuration label and route, and each
static site's route.
--changed: prints the names of entries whose image the base commit's history never held, for scripts/site_image.py.
--removed-static: prints the names of static sites the base commit had and the file no longer has, whose uploads go.
--protected: the images of ours the registry's clean-up must keep, `sites <name> current|previous <digest>`, from main.
--file: another file in place of environments/prod/sites.yml, for the rehearsal on uat.

Prints one line per fault: file, key, reason. Never a setting's value: this repository and its logs are public.
Exit 0: all good. 1: a fault. 2: wrong usage.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import versions
import yaml

SITES_FILE = "environments/prod/sites.yml"
COMPOSE_TEMPLATE = "roles/sites/templates/compose.yml.j2"
SITES_FOLDER = "/srv/pons/sites"
MAIN_DOMAIN = "appliedintelligent.com"

NAME = re.compile(r"[a-z][a-z0-9-]{1,30}")
LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
# <registry>/<path>@sha256:<64 hex>. The registry is always written: docker.io too.
IMAGE = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)+(:[0-9]{1,5})?(/[a-z0-9]+([._-]+[a-z0-9]+)*)+@sha256:[0-9a-f]{64}")
# Built from source by fabrica, in our own registry, whose path is not in this repository (US7).
BUILT = re.compile(r"fabrica/sites@sha256:[0-9a-f]{64}")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
HEALTH = re.compile(r"/[A-Za-z0-9._~/?=&%-]*")
FOLDER = re.compile(r"(/[A-Za-z0-9_-][A-Za-z0-9._-]*)+")
MEMORY = re.compile(r"([1-9][0-9]*)m")
SETTING = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
FINDING = re.compile(r"CVE-[0-9]{4}-[0-9]{4,}|GHSA(-[0-9a-z]{4}){3}")

MEMORY_LEAST, MEMORY_MOST, MEMORY_TOGETHER = 32, 512, 1024
REGISTRY_VARIABLE = "${SITES_REGISTRY}"
SLOTS = 50
FIRST_PORT = 21000
DEFAULT_WAIT, LONGEST_WAIT = 60, 300
MOST_FOLDERS = 8
# Folders of the system itself, and /tmp, which every program gets.
KEPT_FOLDERS = ("/proc", "/sys", "/dev", "/tmp")  # noqa: S108

REQUIRED = {"host", "on", "image", "slot", "port", "health", "memory"}
OPTIONAL = {"tag", "wait", "settings", "writable", "accept", "source", "ref", "commit"}
# A static site: its files are at Cloudflare Pages, taken from an image or built from a repository (US6).
STATIC_REQUIRED = {"host", "on", "published"}
FROM_IMAGE, FROM_SOURCE = {"image", "files"}, {"source", "commit", "output"}
STATIC_OPTIONAL = {"image": {"tag"}, "source": {"ref", "build"}}
STATIC_FIELDS = FROM_IMAGE | FROM_SOURCE | {"tag", "ref", "build", "published"}
SOURCE = re.compile(r"https://[a-z0-9-]+(\.[a-z0-9-]+)+(/[A-Za-z0-9_][A-Za-z0-9._-]*){2,6}")
COMMIT = re.compile(r"[0-9a-f]{40}")
REF = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/+-]{0,99}")
OUTPUT = re.compile(r"\.|[A-Za-z0-9_][A-Za-z0-9._-]*(/[A-Za-z0-9_][A-Za-z0-9._-]*)*")
LONGEST_BUILD = 300
NOT_OFFERED = {"secrets", "database", "volumes"}

# FR-034: a name containing one of these, or a word of versions.SECRET_WORDS.
SECRET_NAMES = ("PASSWORD", "SECRET", "TOKEN", "KEY")
SECRET_VALUE = re.compile(
    r"-----BEGIN |ghp_|gho_|ghs_|github_pat_|glpat-|AKIA[0-9A-Z]{12}|xox[abprs]-|\bsk-[A-Za-z0-9]|\bsk_live_"
    r"|eyJ[A-Za-z0-9_-]{8,}\.|://[^/\s:@]*:[^/\s@]+@"
)


class OneOfEach(yaml.SafeLoader):
    """Keys as they are written, each once. Plain YAML reads the key `on` as true, and keeps the last of two equal keys
    without a word: a second site of the same name would replace the first."""


def one_of_each(loader, node, deep=False):
    found = {}
    for key_node, value_node in node.value:
        key = key_node.value
        if not isinstance(key, str):
            raise ValueError("a key is not text")  # noqa: TRY004 - a fault of the file, reported as the others
        if key in found:
            raise ValueError(f"{key}: given twice")
        found[key] = loader.construct_object(value_node, deep=True)
    return found


OneOfEach.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, one_of_each)


def read_sites(text):
    """The entries of a sites file's text; ValueError, naming no value, when it is not one."""
    try:
        data = yaml.load(text, Loader=OneOfEach)  # noqa: S506 - a SafeLoader
    except yaml.YAMLError:
        raise ValueError("not valid YAML") from None  # The parser's message may quote the file.
    if not isinstance(data, dict) or set(data) != {"sites"} or not isinstance(data["sites"], dict):
        raise ValueError("must hold sites, a mapping, and nothing else")
    return data["sites"]


def load(root, name=SITES_FILE):
    path = Path(root) / name
    if not path.is_file():
        raise ValueError("missing")
    return read_sites(path.read_text(encoding="utf-8"))


def shared_settings(root):
    data = versions.read(root, versions.REGISTRY_FILE)
    return data if isinstance(data, dict) else {}


def product_hosts(root):
    """Every address terra gives a product (its stacks/products.yaml), from the names this repository knows."""
    names = set(versions.products(root))
    for environment in versions.ENVIRONMENTS:
        config = versions.read(root, versions.config_file(environment)) or {}
        names |= {str(app) for app in config.get("apps") or {}}
    return {f"{name}{end}.{MAIN_DOMAIN}" for name in names for end in ("", "-staging", "-api", "-api-staging")}


def host_fault(host, domains, taken):
    if not isinstance(host, str):
        return "must be a host name"
    if host in taken:
        return f"{host} is already used by terra or a product"
    if host in domains:
        return None if (domains[host] or {}).get("apex") else f"{host} itself is not routed here (terra's apex)"
    label, _, domain = host.partition(".")
    if domain in domains:
        return None if LABEL.fullmatch(label) else "must be lower-case letters, digits and -"
    if any(host.endswith(f".{name}") for name in domains):
        return f"{host} is more than one level below its domain, which has no certificate"
    return f"{host} is not on a domain of site_domains ({versions.REGISTRY_FILE})"


def looks_secret(name, value):
    upper = name.upper()
    return (
        any(word in upper for word in SECRET_NAMES)
        or bool(set(upper.split("_")) & versions.SECRET_WORDS)
        or bool(SECRET_VALUE.search(str(value)))
    )


def setting_text(value):
    """A setting as the program gets it: YAML's true is written `true`."""
    return str(value).lower() if isinstance(value, bool) else str(value)


def settings_faults(where, settings):
    if not isinstance(settings, dict):
        return [f"{where}: must be a mapping"]
    faults = []
    for name, value in settings.items():
        if not SETTING.fullmatch(name):
            faults.append(f"{where}.{name}: name must be letters, digits and _")
        elif not isinstance(value, (str, int, float)):
            faults.append(f"{where}.{name}: must be a single value; quote it")
        elif re.search(r"[\r\n\0]", str(value)):
            faults.append(f"{where}.{name}: must be one line")
        elif looks_secret(name, value):
            faults.append(
                f"{where}.{name}: looks like a secret. Secrets are not offered yet, and this file is public: if it is a "
                "real one, replace it first (runbook site-secret-pasted)"
            )
    return faults


def writable_faults(where, folders):
    if not isinstance(folders, list) or not all(isinstance(folder, str) for folder in folders):
        return [f"{where}: must be a list of folders"]
    faults = []
    if len(folders) > MOST_FOLDERS:
        faults.append(f"{where}: at most {MOST_FOLDERS} folders")
    if len(set(folders)) != len(folders):
        faults.append(f"{where}: a folder is given twice")
    for folder in folders:
        if not FOLDER.fullmatch(folder):
            faults.append(f"{where}: {folder} must be a full path of plain names, such as /var/cache/app")
        elif folder == "/tmp":  # noqa: S108
            faults.append(f"{where}: /tmp is always writable; leave it out")
        elif any(folder == kept or folder.startswith(f"{kept}/") for kept in KEPT_FOLDERS):
            faults.append(f"{where}: {folder} belongs to the system or lies in /tmp")
    return faults


def accept_faults(where, accepted):
    if not isinstance(accepted, list):
        return [f"{where}: must be a list"]
    faults = []
    for number, item in enumerate(accepted, 1):
        if not isinstance(item, dict) or set(item) != {"id", "reason", "digest"}:
            faults.append(f"{where} {number}: must hold id, reason and digest, and nothing else")
            continue
        if not isinstance(item["id"], str) or not FINDING.fullmatch(item["id"]):
            faults.append(f"{where} {number}.id: must be a CVE-... or GHSA-... identifier")
        if not isinstance(item["reason"], str) or not item["reason"].strip():
            faults.append(f"{where} {number}.reason: required")
        if not isinstance(item["digest"], str) or not DIGEST.fullmatch(item["digest"]):
            faults.append(f"{where} {number}.digest: must be sha256: and 64 lower-case hex digits")
    return faults


def megabytes(memory):
    """The number of a memory limit such as 256m, or None."""
    match = MEMORY.fullmatch(memory) if isinstance(memory, str) else None
    return int(match.group(1)) if match else None


def built(image):
    """Whether fabrica built this image from source."""
    return isinstance(image, str) and bool(BUILT.fullmatch(image))


def full_name(image):
    return image.replace("fabrica/", REGISTRY_VARIABLE) if built(image) else image


def source_faults(where, fields):
    """Which source an image was built from: always known for one of ours, and only for those."""
    if not built(fields.get("image")):
        given = [field for field in ("commit", "ref", "source") if field in fields]
        return [f"{where}.{field}: only with an image fabrica built" for field in given]
    missing = [field for field in ("commit", "source") if field not in fields]
    faults = [f"{where}.{field}: required with an image fabrica built" for field in missing]
    if "tag" in fields:
        faults.append(f"{where}.tag: an image fabrica built has none; use ref")
    return faults + form_faults(where, fields, ORIGIN_FORMS)


def form_faults(where, fields, forms):
    return [
        f"{where}.{field}: {reason}"
        for field, form, reason in forms
        if field in fields and not (isinstance(fields[field], str) and form.fullmatch(fields[field]))
    ]


ORIGIN_FORMS = (
    ("source", SOURCE, "must be the https address of a public repository, without a login"),
    ("commit", COMMIT, "must be the full commit, 40 hex digits"),
    ("ref", REF, "must be the name of a tag"),
)


def project(name):
    """The Compose project of a program, and the Pages project of a static site."""
    return f"site-{name}"


def static_faults(where, name, fields):
    """The rules of an entry with `on: pages`, but for its host."""
    faults = []
    origins = [origin for origin in ("image", "source") if origin in fields]
    if len(origins) != 1:
        faults.append(f"{where}: a static site needs image and files, or source, commit and output")
        allowed, required = STATIC_REQUIRED | STATIC_FIELDS, STATIC_REQUIRED
    else:
        required = STATIC_REQUIRED | (FROM_IMAGE if origins == ["image"] else FROM_SOURCE)
        allowed = required | STATIC_OPTIONAL[origins[0]]
    for field in sorted(set(fields) - allowed):
        if field in NOT_OFFERED:
            faults.append(f"{where}.{field}: not offered yet")
        elif field in REQUIRED | OPTIONAL | STATIC_FIELDS:
            faults.append(f"{where}.{field}: does not belong to this kind of site")
        else:
            faults.append(f"{where}.{field}: unknown field")
    faults += [f"{where}.{field}: required" for field in sorted(required - set(fields))]
    # Pages may add a few characters to a project name that is taken anywhere in the world.
    published = rf"[0-9a-f]{{8}}\.{re.escape(project(name))}(-[a-z0-9]{{3}})?\.pages\.dev"
    forms = (
        ("image", IMAGE, "must be <registry>/<path>@sha256:<64 hex digits>; a tag alone is not enough"),
        ("files", FOLDER, "must be a full path of plain names inside the image, such as /usr/share/nginx/html"),
        *ORIGIN_FORMS,
        ("output", OUTPUT, "must be a folder inside the repository, such as dist, or ."),
        ("published", re.compile(published), f"must be <8 hex digits>.{project(name)}.pages.dev"),
    )
    faults += form_faults(where, fields, forms)
    if "tag" in fields and not isinstance(fields["tag"], str):
        faults.append(f"{where}.tag: must be text; quote it")
    if "build" in fields:
        build = fields["build"]
        if not isinstance(build, str) or not build.strip() or not build.isprintable() or len(build) > LONGEST_BUILD:
            faults.append(f"{where}.build: must be one line of at most {LONGEST_BUILD} characters")
        elif SECRET_VALUE.search(build):
            faults.append(f"{where}.build: looks like it holds a secret, and this file is public")
    return faults


def entry_faults(where, name, fields, domains, taken):
    faults = []
    if not NAME.fullmatch(name):
        faults.append(f"{where}: name must be lower-case letters, digits and -, 2 to 31, starting with a letter")
    if not isinstance(fields, dict):
        return [*faults, f"{where}: must be a mapping"]
    if fields.get("on") == "pages":
        if "host" in fields and (fault := host_fault(fields["host"], domains, taken)):
            faults.append(f"{where}.host: {fault}")
        return faults + static_faults(where, name, fields)
    for field in sorted(set(fields) - REQUIRED - OPTIONAL):
        reason = "unknown field"
        if field in NOT_OFFERED:
            reason = "not offered yet"
        elif field in STATIC_FIELDS:
            reason = "only for a static site (on: pages)"
        faults.append(f"{where}.{field}: {reason}")
    faults += [f"{where}.{field}: required" for field in sorted(REQUIRED - set(fields))]

    def number(field, least, most):
        if field in fields and not (versions.is_int(fields[field]) and least <= fields[field] <= most):
            faults.append(f"{where}.{field}: must be a whole number from {least} to {most}")

    if "host" in fields and (fault := host_fault(fields["host"], domains, taken)):
        faults.append(f"{where}.host: {fault}")
    if "on" in fields and fields["on"] != "app":
        faults.append(f"{where}.on: must be app or pages")
    faults += source_faults(where, fields)
    if "image" in fields and not (
        built(fields["image"]) or (isinstance(fields["image"], str) and IMAGE.fullmatch(fields["image"]))
    ):
        faults.append(f"{where}.image: must be <registry>/<path>@sha256:<64 hex digits>; a tag alone is not enough")
    if "tag" in fields and not isinstance(fields["tag"], str):
        faults.append(f"{where}.tag: must be text; quote it")
    number("slot", 0, SLOTS - 1)
    number("port", 1, 65535)
    number("wait", 1, LONGEST_WAIT)
    if "health" in fields and not (isinstance(fields["health"], str) and HEALTH.fullmatch(fields["health"])):
        faults.append(f"{where}.health: must be a path starting with /")
    if "memory" in fields:
        size = megabytes(fields["memory"])
        if size is None or not MEMORY_LEAST <= size <= MEMORY_MOST:
            faults.append(f"{where}.memory: must be from {MEMORY_LEAST}m to {MEMORY_MOST}m")
    if "settings" in fields:
        faults += settings_faults(f"{where}.settings", fields["settings"])
    if "writable" in fields:
        faults += writable_faults(f"{where}.writable", fields["writable"])
    if "accept" in fields:
        faults += accept_faults(f"{where}.accept", fields["accept"])
    return faults


def memory_left(sites, without=None):
    """Megabytes of the share no entry has taken, leaving one entry out of the count."""
    taken = [megabytes(f.get("memory")) or 0 for n, f in sites.items() if n != without and isinstance(f, dict)]
    return MEMORY_TOGETHER - sum(taken)


def sites_faults(root, name=SITES_FILE):
    """(faults, entries) of the sites file."""
    try:
        sites = load(root, name)
    except ValueError as error:
        return [f"{name}: {error}"], {}
    return entries_faults(root, sites, name), sites


def entries_faults(root, sites, name=SITES_FILE):
    """The faults of these entries, as the sites file would hold them."""
    shared = shared_settings(root)
    domains = shared.get("site_domains") or {}
    taken = set(shared.get("reserved_hostnames") or []) | product_hosts(root)
    faults, used = [], {"host": {}, "slot": {}}
    for site, fields in sites.items():
        where = f"{name}: sites.{site}"
        faults += entry_faults(where, site, fields, domains, taken)
        for field, seen in used.items():
            value = fields.get(field) if isinstance(fields, dict) else None
            if not isinstance(value, (str, int)):
                continue
            if value in seen:
                faults.append(f"{where}.{field}: {value} is also used by {seen[value]}")
            seen.setdefault(value, site)
    if (left := memory_left(sites)) < 0:
        faults.append(f"{name}: the sites' memory is {-left} MB over the {MEMORY_TOGETHER} MB they share on app")
    return faults


def label(fields, template):
    """Changes when, and only when, the container has to be replaced."""
    parts = {field: fields.get(field) for field in ("image", "port", "memory", "settings", "writable")}
    return hashlib.sha256((json.dumps(parts, sort_keys=True) + template).encode()).hexdigest()[:32]


def plan(root, name=SITES_FILE):
    """The deploy's plan, or ValueError with the faults."""
    faults, sites = sites_faults(root, name)
    if faults:
        raise ValueError("\n".join(faults))
    template = Path(root) / COMPOSE_TEMPLATE
    text = template.read_text(encoding="utf-8") if template.is_file() else ""
    programs, pages = [], []
    for site, fields in sorted(sites.items()):
        if fields["on"] == "pages":
            # `health` is the page the deploy asks for: a static site always has a front page.
            pages.append({"name": site, "project": project(site), "host": fields["host"], "health": "/"})
            pages[-1]["published"] = fields["published"]
            continue
        first = FIRST_PORT + 2 * fields["slot"]
        programs.append(
            {
                "name": site,
                "project": project(site),
                "folder": f"{SITES_FOLDER}/{site}",
                "bridge": f"site-{fields['slot']}",
                "ports": {"a": first, "b": first + 1},
                "host": fields["host"],
                # Compose fills in our registry's path, which stays out of every log (roles/sites/tasks/start.yml).
                "image": full_name(fields["image"]),
                "tag": fields.get("tag"),
                "port": fields["port"],
                "health": fields["health"],
                "memory": fields["memory"],
                "wait": fields.get("wait", DEFAULT_WAIT),
                "settings": {key: setting_text(value) for key, value in sorted((fields.get("settings") or {}).items())},
                "writable": sorted(fields.get("writable") or []),
                "config": label(fields, text),
            }
        )
    return {"programs": programs, "pages": pages, "memory_left": memory_left(sites)}


def changed(root, base):
    """The programs whose image the base branch never held under that name: only those are looked at again, so a finding
    published later never blocks a rollback, and an ordinary pull request asks no registry (research.md R10)."""
    held = set()
    for commit in versions.git(root, "log", "--first-parent", "--format=%H", base, "--", SITES_FILE).split():
        try:
            entries = read_sites(versions.git(root, "show", f"{commit}:{SITES_FILE}"))
        except (RuntimeError, ValueError):
            continue  # Not there yet, or not valid then.
        held |= {(site, fields.get("image")) for site, fields in entries.items() if isinstance(fields, dict)}
    # An image of ours was scanned where it was built, and cannot be fetched without a login.
    programs = {s: fields for s, fields in load(root).items() if fields["on"] == "app" and not built(fields["image"])}
    return sorted(site for site, fields in programs.items() if (site, fields["image"]) not in held)


def removed_static(root, base):
    """The static sites of the base commit that are none any more (research.md R15)."""
    try:
        before = read_sites(versions.git(root, "show", f"{base}:{SITES_FILE}"))
    except ValueError:
        return []  # Not valid then, so never deployed.

    def static(entries):
        return {site for site, fields in entries.items() if isinstance(fields, dict) and fields.get("on") == "pages"}

    # Read from another commit, and used as an input of a workflow: only a name is a name.
    return sorted(site for site in static(before) - static(load(root)) if NAME.fullmatch(site))


def protected(root, ref=None):
    """[(name, 'current' | 'previous', digest)] of the images of ours (contracts/sites-file.md): what each entry names on
    main, and what it held before its last change; for a removed entry what it held last, so that a revert still works."""
    ref = ref or versions.main_ref(root)
    commits = versions.git(root, "rev-list", "--first-parent", ref, "--", SITES_FILE).split()
    history = []
    for commit in commits:
        try:
            entries = read_sites(versions.git(root, "show", f"{commit}:{SITES_FILE}"))
        except (RuntimeError, ValueError):
            if commit == commits[0]:
                raise ValueError(f"{SITES_FILE}: cannot be read on main") from None
            entries = {}  # Not there yet, or not valid then.
        history.append({s: f["image"] for s, f in entries.items() if isinstance(f, dict) and built(f.get("image"))})
    found = []
    for site in sorted({site for images in history for site in images}):
        now = history[0].get(site)
        if now:
            found.append((site, "current", now.partition("@")[2]))
        # Newest first: the first other image is the one before the last change.
        before = next((images[site] for images in history if images.get(site) not in (None, now)), None)
        if before:
            found.append((site, "previous", before.partition("@")[2]))
    return found


def main(arguments):
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--changed", metavar="base")
    parser.add_argument("--protected", action="store_true")
    parser.add_argument("--removed-static", metavar="base")
    parser.add_argument("--file", default=SITES_FILE)
    parser.add_argument("folder", nargs="?", default=str(Path(__file__).resolve().parent.parent))
    try:
        options = parser.parse_args(arguments)
    except SystemExit:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        result = plan(options.folder, options.file)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    if options.protected:
        try:
            for site, kind, digest in protected(options.folder):
                print("sites", site, kind, digest)
        except (RuntimeError, ValueError) as error:
            print(error, file=sys.stderr)
            return 1
    elif options.changed or options.removed_static:
        try:
            if options.changed:
                print("\n".join(changed(options.folder, options.changed)))
            else:
                print("\n".join(removed_static(options.folder, options.removed_static)))
        except RuntimeError as error:
            print(error, file=sys.stderr)
            return 1
    elif options.plan:
        print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
