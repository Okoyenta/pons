#!/usr/bin/env python3
"""Write one hosted site's entry for a pull request (spec 009, contracts/workflows.md "site-prepare", FR-007 to FR-010).

usage: scripts/site_prepare.py   (in the site-prepare workflow: SITE_NAME, SITE_HOST, SITE_IMAGE, SITE_PORT, SITE_HEALTH,
                                  SITE_MEMORY, SITE_MORE, SITE_SOURCE, SITE_FILES, SITE_BUILD; writes the commit message
                                  to the file SITE_MESSAGE names)

An input left empty keeps what the entry has; a new entry gets the image's port, health / and 256m. Refuses what can be
known without a download first, then pins and checks the image, then writes environments/prod/sites.yml: this entry's lines
only. Inputs are data: they reach this script as environment variables and are never part of a command.

A static site is one with files (US6): its files must be uploaded first. A program with a source (US7) must be built
first. Both by fabrica: then nothing is written yet, and GITHUB_OUTPUT gets `request`, for scripts/fabrica_run.py, and
`entry`, the pinned entry. A second call with SITE_ENTRY and fabrica's answer, SITE_PUBLISHED or SITE_FACTS, checks and
writes that entry.
Exit 0: written. 1: refused, nothing written, the reason is the summary's last line.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import site_image
import sites
import yaml

ROOT = Path(__file__).resolve().parent.parent
MORE = ("settings", "writable", "wait", "accept")
ORDER = (
    "host",
    "on",
    "image",
    "tag",
    "files",
    "source",
    "ref",
    "commit",
    "build",
    "output",
    "published",
    "slot",
    "port",
    "health",
    "memory",
    "wait",
    "settings",
    "writable",
    "accept",
)
UNKNOWN_DIGEST = "sha256:" + "0" * 64
UNKNOWN_IMAGE = f"docker.io/library/unknown@{UNKNOWN_DIGEST}"
UNKNOWN_BUILT = f"fabrica/sites@{UNKNOWN_DIGEST}"
UNKNOWN_PORT = 1
UNKNOWN_COMMIT = "0" * 40
UNKNOWN_UPLOAD = "0" * 8
# What an upload is made from: with none of these changed, the one there is stays.
MADE_FROM = ("image", "files", "source", "commit", "build", "output")
USUAL_FOLDERS = (
    "in an image usually /usr/share/nginx/html, /usr/local/apache2/htdocs or /srv; in a repository usually dist, build, "
    "out, public or _site after a build, or . for its top folder"
)


OUR_DOMAIN = (
    f"It is on {sites.MAIN_DOMAIN}, which also carries our sign-in and product addresses: software we did not write is "
    "safer on a separate domain."
)


class Refused(Exception):
    """Nothing is written; the text is the reason."""


def number(text):
    return int(text) if re.fullmatch(r"[0-9]{1,6}", text) else text


def given(environment):
    """The inputs that were filled in, as entry fields."""
    texts = {
        field: environment.get(f"SITE_{field.upper()}", "").strip()
        for field in ("host", "image", "port", "health", "memory")
    }
    fields = {field: text for field, text in texts.items() if text}
    if "port" in fields:
        fields["port"] = number(fields["port"])
    more = environment.get("SITE_MORE", "").strip()
    if more:
        try:
            extra = yaml.load(more, Loader=sites.OneOfEach)  # noqa: S506 - a SafeLoader
        except (yaml.YAMLError, ValueError):
            raise Refused("more: not valid YAML") from None
        if not isinstance(extra, dict) or set(extra) - set(MORE):
            raise Refused(f"more: may hold {', '.join(MORE)} only")
        fields |= extra
    return fields


def draft(entries, name, fields):
    """(the entry before the image is known, whether it is new)."""
    entry = dict(entries.get(name) or {})
    new = not entry
    if new:
        missing = [field for field in ("host", "image") if field not in fields]
        if missing:
            raise Refused(f"{' and '.join(missing)}: required for a new site (or source, in place of an image)")
        used = {other.get("slot") for other in entries.values()}
        free = [slot for slot in range(sites.SLOTS) if slot not in used]
        if not free:
            raise Refused(f"slot: all {sites.SLOTS} are used; remove a site first")
        entry = {"on": "app", "slot": free[0], "port": UNKNOWN_PORT, "health": "/", "memory": "256m"}
    entry |= {field: value for field, value in fields.items() if field != "image"}
    entry.setdefault("image", UNKNOWN_IMAGE)
    if isinstance(entry.get("accept"), list):
        # Given without a digest: it is for the image this run pins.
        entry["accept"] = [
            {"digest": UNKNOWN_DIGEST, **item} if isinstance(item, dict) else item for item in entry["accept"]
        ]
    return entry, new


def refuse_faults(root, entries, name, entry):
    """Every rule of the file, for the file as it would be. Our own message when the memory does not fit."""
    size = sites.megabytes(entry.get("memory"))
    left = sites.memory_left(entries, without=name)
    if size and size <= sites.MEMORY_MOST and size > left:
        raise Refused(
            f"memory: {size}m does not fit: {max(left, 0)} MB are left of the {sites.MEMORY_TOGETHER} MB all sites share"
        )
    faults = sites.entries_faults(root, {**entries, name: entry})
    if faults:
        raise Refused("; ".join(fault.replace(f"{sites.SITES_FILE}: sites.{name}.", "") for fault in faults))


def with_image(entry, fields, facts, new):
    """The entry with the pinned image, its port and the folders it writes to."""
    entry = dict(entry, image=facts["image"])
    entry.pop("tag", None)
    if facts["tag"]:
        entry["tag"] = facts["tag"]
    if new and "port" not in fields:
        if len(facts["ports"]) != 1:
            raise Refused("port: required; the image does not name exactly one")
        entry["port"] = facts["ports"][0]
    folders = sorted({*(entry.get("writable") or []), *facts["volumes"]} - {"/tmp"})  # noqa: S108
    if folders:
        entry["writable"] = folders
    accepted = [
        dict(item, digest=facts["digest"]) if item["digest"] == UNKNOWN_DIGEST else item
        for item in entry.pop("accept", [])
    ]
    # An acceptance for an older image counts for nothing any more (FR-036).
    accepted = [item for item in accepted if item["digest"] == facts["digest"]]
    if accepted:
        entry["accept"] = accepted
    return entry


def wants_static(environment, entries, name):
    """Whether this run is about a static site: it names a folder of files, or it is one already."""

    def filled(*fields):
        return [field for field in fields if environment.get(f"SITE_{field.upper()}", "").strip()]

    static, other = filled("files", "build"), filled("port", "health", "memory", "more")
    if static and other:
        raise Refused(f"{other[0]}: only for a program, and {static[0]} only for a static site")
    return bool(static) or ((entries.get(name) or {}).get("on") == "pages" and not other)


def from_source(root, environment, entries, name, look, pin):
    """(the pinned entry of a program fabrica has to build, what to ask it for)."""
    fields = given(environment)
    address, ref = split_source(environment["SITE_SOURCE"].strip())
    if link := fields.pop("image", None):
        facts = look(link)
        if site_image.PLATFORM in facts["platforms"]:
            raise Refused("source: not needed, the image has a build for our Arm server; leave one of the two empty")
    entry, _ = draft(entries, name, {**fields, "image": UNKNOWN_BUILT})
    entry.pop("tag", None)
    entry.pop("ref", None)
    entry |= {"image": UNKNOWN_BUILT, "source": address, "commit": UNKNOWN_COMMIT}
    refuse_faults(root, entries, name, entry)
    entry["commit"] = pin(address, ref)
    if ref != entry["commit"]:
        entry["ref"] = ref
    return entry, {"action": "build", "site": name, "source": address, "commit": entry["commit"]}


def write_built(root, environment, entries, name, text, entry):
    """(the file's new text, the commit message) once fabrica built the program: it told the facts of its image."""
    try:
        facts = json.loads(environment["SITE_FACTS"])
    except ValueError:
        raise Refused("image: fabrica's answer is not readable") from None
    facts |= {"image": f"fabrica/sites@{facts['digest']}", "tag": None, "static": False}
    unknown = entry.get("port") == UNKNOWN_PORT
    entry = with_image(entry, {} if unknown else {"port": entry["port"]}, facts, unknown)
    refuse_faults(root, entries, name, entry)
    refusals, accepted = site_image.size_refusals(facts), []
    if not refusals:
        refusals, accepted = site_image.finding_refusals(facts, facts["findings"], entry.get("accept"))
    if refusals:
        raise Refused("; ".join(refusals))
    said = message(name, entry, name not in entries, facts, accepted)
    if environment.get("SITE_IMAGE", "").strip():
        said += "\nThe image that was given has no build for our Arm server and was not used: "
        said += "this one is built from the source.\n"
    return checked(text, entries, name, entry), said


def split_source(text):
    """(address, tag or commit) of `https://github.com/someone/docs@v1.2`, as one input."""
    address, _, ref = text.partition("@")
    address = re.sub(r"(\.git)?/?$", "", address)
    if not sites.SOURCE.fullmatch(address):
        raise Refused("source: must be the https address of a public repository and a tag: https://.../docs@v1.2")
    if not sites.REF.fullmatch(ref):
        raise Refused("source: name a tag or a full commit after the address: https://.../someone/docs@v1.2")
    return address, ref


def commit_of(address, ref, run=subprocess.run):
    """The commit a tag names now. A branch moves, so it pins nothing (FR-009)."""
    if sites.COMMIT.fullmatch(ref):
        return ref
    environment = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "https", "GIT_ASKPASS": "true"}
    wanted = [f"refs/tags/{ref}", f"refs/tags/{ref}^{{}}", f"refs/heads/{ref}"]
    command = ["git", "-c", "credential.helper=", "ls-remote", "--", address, *wanted]
    try:
        done = run(command, capture_output=True, text=True, check=False, timeout=60, env=environment)
    except (OSError, subprocess.TimeoutExpired):
        done = None
    if done is None or done.returncode != 0:
        raise Refused("source: the repository does not exist, needs a login, or did not answer")
    found = {name: commit for commit, name in (line.split("\t") for line in done.stdout.splitlines() if "\t" in line)}
    # An annotated tag is an object of its own; the line ending in ^{} is the commit.
    commit = found.get(wanted[1]) or found.get(wanted[0])
    if commit is None and wanted[2] in found:
        raise Refused(f"source: {ref} is a branch, and a branch moves; name a tag or a full commit")
    if commit is None:
        raise Refused(f"source: has no tag {ref}")
    return commit


def static_entry(root, environment, entries, name, look, pin):
    """The pinned entry of a static site, still without its new upload."""
    names = ("host", "image", "source", "files", "build")
    given = {field: environment.get(f"SITE_{field.upper()}", "").strip() for field in names}
    old = entries.get(name) or {}
    entry = dict(old) if old.get("on") == "pages" else {}
    if not any(given.values()):
        raise Refused("nothing to change: fill in at least one input beside the name")
    if given["image"] and given["source"]:
        raise Refused("image and source: give one of them")
    if not entry and not (given["image"] or given["source"]):
        raise Refused("image or source: required for a new static site")
    if given["image"] and "source" in entry or given["source"] and "image" in entry:
        entry = {"host": entry["host"]}
    host = given["host"] or entry.get("host") or old.get("host")
    if not host:
        raise Refused("host: required for a new site")
    entry |= {"host": host, "on": "pages"}
    entry.setdefault("published", f"{UNKNOWN_UPLOAD}.{sites.project(name)}.pages.dev")
    by_source = bool(given["source"]) or "source" in entry
    folder = "output" if by_source else "files"
    if given["files"]:
        entry[folder] = given["files"].rstrip("/") or "/"
    if folder not in entry:
        raise Refused(f"files: say which folder holds the website: {USUAL_FOLDERS}")
    if given["build"]:
        if not by_source:
            raise Refused("build: only with a source; an image is already built")
        entry["build"] = given["build"]
    ref = None
    if given["source"]:
        entry["source"], ref = split_source(given["source"])
        entry |= {"commit": UNKNOWN_COMMIT}
        entry.pop("ref", None)
    elif given["image"]:
        entry |= {"image": UNKNOWN_IMAGE}
        entry.pop("tag", None)
    refuse_faults(root, entries, name, entry)
    if given["source"]:
        entry["commit"] = pin(entry["source"], ref)
        if ref != entry["commit"]:
            entry["ref"] = ref
    elif given["image"]:
        # Only its files are taken, so its processor does not matter, and it is never run.
        facts = look(given["image"])
        entry["image"] = facts["image"]
        if facts["tag"]:
            entry["tag"] = facts["tag"]
    refuse_faults(root, entries, name, entry)
    return entry


def static_message(name, entry, new):
    first = f"{'Put' if new else 'Change'} the site {name} {'online at' if new else 'at'} {entry['host']}"
    if "image" in entry:
        said = f"Files: {entry['files']} of {entry['image']}" + (f" (tag {entry['tag']})" if entry.get("tag") else "")
    else:
        said = f"Files: {entry['output']} of {entry['source']} at {entry['commit']}"
        said += f" (tag {entry['ref']})" if entry.get("ref") else ""
        said += f"\nBuilt with: {entry['build']}" if entry.get("build") else ""
    lines = [first, "", said, f"See it before merging: https://{entry['published']}/", ""]
    lines += ["It runs nothing on our servers. Merging this pull request deploys it. Reverting it takes it back."]
    if entry["host"].endswith(sites.MAIN_DOMAIN):
        lines += ["", "Warnings:", f"- {OUR_DOMAIN}"]
    return "\n".join(lines) + "\n"


def prepare_static(root, environment, entries, name, look, pin):
    """(the pinned entry, what to ask fabrica for or None when the upload there is stays)."""
    try:
        entry = static_entry(root, environment, entries, name, look, pin)
    except site_image.Refused as error:
        raise Refused(str(error)) from None
    old = entries.get(name) or {}
    if entry == old:
        raise Refused("nothing to change: the entry already says this")
    if old.get("on") == "pages" and all(entry.get(field) == old.get(field) for field in MADE_FROM):
        return entry, None
    return entry, {"action": "publish", "site": name} | {field: entry[field] for field in MADE_FROM if field in entry}


def write_answered(root, environment, entries, name, text):
    """(the file's new text, the commit message) for an entry pinned before, with fabrica's answer."""
    try:
        entry = json.loads(environment["SITE_ENTRY"])
    except ValueError:
        entry = None
    if not isinstance(entry, dict) or entry.get("on") not in ("app", "pages"):
        raise Refused("entry: not one this script pinned")
    if entry["on"] == "app":
        return write_built(root, environment, entries, name, text, entry)
    if published := environment.get("SITE_PUBLISHED", "").strip():
        entry["published"] = published
    if str(entry.get("published")).startswith(UNKNOWN_UPLOAD):
        raise Refused("published: fabrica gave no address")
    refuse_faults(root, entries, name, entry)
    return checked(text, entries, name, entry), static_message(name, entry, name not in entries)


def checked(text, entries, name, entry):
    changed = write_entry(text, name, entry)
    if sites.read_sites(changed) != {**entries, name: entry}:
        raise Refused(f"{sites.SITES_FILE}: this script could not change it safely; edit it by hand")
    return changed


def block(name, entry):
    """The entry's lines, as the contract writes them."""
    ordered = {field: entry[field] for field in ORDER if field in entry}
    text = yaml.safe_dump({name: ordered}, sort_keys=False, width=1000, allow_unicode=True)
    lines = ["  " + line for line in text.splitlines()]
    return [re.sub(r"^    'on': ", "    on: ", line) for line in lines]


def write_entry(text, name, entry):
    """The file's text with this entry's lines replaced or added at the end; every other line as it was."""
    lines = text.rstrip("\n").splitlines()
    empty = next((i for i, line in enumerate(lines) if re.fullmatch(r"sites:\s*\{\s*\}\s*", line)), None)
    if empty is not None:
        lines[empty] = "sites:"
    start = next((i for i, line in enumerate(lines) if re.match(rf"  (['\"]?){re.escape(name)}\1:(\s|$)", line)), None)
    if start is None:
        return "\n".join([*lines, *block(name, entry)]) + "\n"
    end = start + 1
    while end < len(lines) and (lines[end].startswith("   ") or not lines[end].strip()):
        end += 1
    # Blank lines after it belong to what follows.
    while not lines[end - 1].strip():
        end -= 1
    return "\n".join([*lines[:start], *block(name, entry), *lines[end:]]) + "\n"


def message(name, entry, new, facts, accepted):
    """The commit message: what was pinned, warnings and accepted findings, so that the pull request shows them."""
    first = f"{'Put' if new else 'Change'} the site {name} {'online at' if new else 'at'} {entry['host']}"
    said = site_image.warnings(facts) if facts else []
    if entry["host"].endswith(sites.MAIN_DOMAIN):
        said.append(OUR_DOMAIN)
    lines = [first, "", f"Image: {entry['image']}" + (f" (tag {entry['tag']})" if entry.get("tag") else "")]
    if entry.get("source"):
        ref = f" (tag {entry['ref']})" if entry.get("ref") else ""
        lines.append(f"Built from {entry['source']} at {entry['commit']}{ref}")
    lines.append(
        f"Limits: {entry['memory']} of memory" + (f"; {facts['size'] / 1e6:.0f} MB to download" if facts else "")
    )
    lines += ["", "Merging this pull request deploys it. Reverting it takes it back."]
    if said:
        lines += ["", "Warnings:", *(f"- {line}" for line in said)]
    if accepted:
        lines += ["", "Accepted vulnerabilities:", *(f"- {' '.join(line.split())}" for line in accepted)]
    return "\n".join(lines) + "\n"


def prepare(root, environment, look=site_image.inspect, scan=site_image.scan, pin=commit_of):
    """(the file's new text, the commit message), or (None, the outputs) while fabrica has to upload first; or Refused."""
    name = environment.get("SITE_NAME", "").strip()
    if not sites.NAME.fullmatch(name):
        raise Refused("name: must be lower-case letters, digits and -, 2 to 31, starting with a letter")
    text = (Path(root) / sites.SITES_FILE).read_text(encoding="utf-8")
    entries = sites.read_sites(text)
    if environment.get("SITE_ENTRY"):
        return write_answered(root, environment, entries, name, text)
    if wants_static(environment, entries, name):
        entry, request = prepare_static(root, environment, entries, name, look, pin)
        if request is None:
            return checked(text, entries, name, entry), static_message(name, entry, new=False)
        return None, {"entry": json.dumps(entry), "request": json.dumps(request)}
    kept = {}
    if (entries.get(name) or {}).get("on") == "pages":
        # It becomes a program: nothing of the static entry but its address is of use.
        kept = {"SITE_HOST": environment.get("SITE_HOST", "").strip() or entries[name]["host"]}
    others = {site: entry for site, entry in entries.items() if site != name or not kept}
    if environment.get("SITE_SOURCE", "").strip():
        try:
            entry, request = from_source(root, {**environment, **kept}, others, name, look, pin)
        except site_image.Refused as error:
            raise Refused(str(error)) from None
        return None, {"entry": json.dumps(entry), "request": json.dumps(request)}
    return program(root, {**environment, **kept}, others, name, text, look, scan)


def program(root, environment, entries, name, text, look, scan):
    """(the file's new text, the commit message) of a program."""
    fields = given(environment)
    if not fields:
        raise Refused("nothing to change: fill in at least one input beside the name")
    entry, new = draft(entries, name, fields)
    if "image" in fields:
        # From source until now, from an image from now on.
        for field in ("source", "ref", "commit"):
            entry.pop(field, None)
        if sites.built(entry["image"]):
            entry["image"] = UNKNOWN_IMAGE
    refuse_faults(root, entries, name, entry)
    if sites.built(entry["image"]):
        # What fabrica built stays; only its settings change, and nothing has to be looked at.
        if entry == entries[name]:
            raise Refused("nothing to change: the entry already says this")
        return checked(text, entries, name, entry), message(name, entry, new, None, [])
    try:
        facts = look(fields.get("image") or entry["image"])
        if refusals := site_image.platform_refusals(facts):
            raise Refused("; ".join(refusals))
        if "image" not in fields:
            facts["tag"] = entry.get("tag")
        entry = with_image(entry, fields, facts, new)
        refuse_faults(root, entries, name, entry)
        accepted = []
        # An image main already runs is not scanned again (research.md R10).
        if new or entry["image"] != entries[name]["image"]:
            refusals, accepted = site_image.finding_refusals(facts, scan(facts["image"]), entry.get("accept"))
            if refusals:
                raise Refused("; ".join(refusals))
    except site_image.Refused as error:
        raise Refused(str(error)) from None
    if entry == entries.get(name):
        raise Refused("nothing to change: the entry already says this")
    return checked(text, entries, name, entry), message(name, entry, new, facts, accepted)


def main(environment):
    root = environment.get("SITES_ROOT", ROOT)
    summary = environment.get("GITHUB_STEP_SUMMARY", os.devnull)
    try:
        text, said = prepare(root, environment)
    except (Refused, ValueError) as error:
        # Never a command to GitHub's log, whatever an input holds.
        reason = " ".join(str(error).replace("::", ": :").split())
        print(f"::error::{reason}")
        with open(summary, "a", encoding="utf-8") as file:
            file.write(f"### Refused: nothing was prepared\n\n{reason}\n")
        return 1
    if text is None:
        # JSON on one line each: no input can add an output of its own.
        with open(environment["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
            file.writelines(f"{key}={value}\n" for key, value in said.items())
        print("Pinned; fabrica uploads the files next")
        return 0
    (Path(root) / sites.SITES_FILE).write_text(text, encoding="utf-8", newline="\n")
    Path(environment["SITE_MESSAGE"]).write_text(said, encoding="utf-8", newline="\n")
    print(said)
    return 0


if __name__ == "__main__":
    sys.exit(main(os.environ))
