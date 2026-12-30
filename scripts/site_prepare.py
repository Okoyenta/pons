#!/usr/bin/env python3
"""Write one hosted site's entry for a pull request (spec 009, contracts/workflows.md "site-prepare", FR-007 to FR-010).

usage: scripts/site_prepare.py   (in the site-prepare workflow: SITE_NAME, SITE_HOST, SITE_IMAGE, SITE_PORT, SITE_HEALTH,
                                  SITE_MEMORY, SITE_MORE; writes the commit message to the file SITE_MESSAGE names)

An input left empty keeps what the entry has; a new entry gets the image's port, health / and 256m. Refuses what can be
known without a download first, then pins and checks the image, then writes environments/prod/sites.yml: this entry's lines
only. Inputs are data: they reach this script as environment variables and are never part of a command.
Exit 0: written. 1: refused, nothing written, the reason is the summary's last line.
"""

import os
import re
import sys
from pathlib import Path

import site_image
import sites
import yaml

ROOT = Path(__file__).resolve().parent.parent
MORE = ("settings", "writable", "wait", "accept")
ORDER = ("host", "on", "image", "tag", "slot", "port", "health", "memory", "wait", "settings", "writable", "accept")
UNKNOWN_DIGEST = "sha256:" + "0" * 64
UNKNOWN_IMAGE = f"docker.io/library/unknown@{UNKNOWN_DIGEST}"
UNKNOWN_PORT = 1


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
            raise Refused(f"{' and '.join(missing)}: required for a new site")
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
    said = site_image.warnings(facts)
    if entry["host"].endswith(sites.MAIN_DOMAIN):
        said.append(
            f"It is on {sites.MAIN_DOMAIN}, which also carries our sign-in and product addresses: software we did not "
            "write is safer on a separate domain."
        )
    lines = [first, "", f"Image: {entry['image']}" + (f" (tag {entry['tag']})" if entry.get("tag") else "")]
    lines.append(f"Limits: {entry['memory']} of memory; {facts['size'] / 1e6:.0f} MB to download")
    lines += ["", "Merging this pull request deploys it. Reverting it takes it back."]
    if said:
        lines += ["", "Warnings:", *(f"- {line}" for line in said)]
    if accepted:
        lines += ["", "Accepted vulnerabilities:", *(f"- {' '.join(line.split())}" for line in accepted)]
    return "\n".join(lines) + "\n"


def prepare(root, environment, look=site_image.inspect, scan=site_image.scan):
    """(the file's new text, the commit message), or Refused."""
    name = environment.get("SITE_NAME", "").strip()
    if not sites.NAME.fullmatch(name):
        raise Refused("name: must be lower-case letters, digits and -, 2 to 31, starting with a letter")
    text = (Path(root) / sites.SITES_FILE).read_text(encoding="utf-8")
    entries = sites.read_sites(text)
    fields = given(environment)
    if not fields:
        raise Refused("nothing to change: fill in at least one input beside the name")
    entry, new = draft(entries, name, fields)
    refuse_faults(root, entries, name, entry)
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
    changed = write_entry(text, name, entry)
    if sites.read_sites(changed) != {**entries, name: entry}:
        raise Refused(f"{sites.SITES_FILE}: this script could not change it safely; edit it by hand")
    if entry == entries.get(name):
        raise Refused("nothing to change: the entry already says this")
    return changed, message(name, entry, new, facts, accepted)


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
    (Path(root) / sites.SITES_FILE).write_text(text, encoding="utf-8", newline="\n")
    Path(environment["SITE_MESSAGE"]).write_text(said, encoding="utf-8", newline="\n")
    print(said)
    return 0


if __name__ == "__main__":
    sys.exit(main(os.environ))
