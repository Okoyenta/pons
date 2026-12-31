#!/usr/bin/env python3
"""Pin and check the image of a hosted program (spec 009, research.md R10 and R11, FR-009, FR-010, FR-036).

usage: scripts/site_image.py <entry> [<entry>...]     (names in environments/prod/sites.yml; needs trivy)

Asks the registry over its public HTTP interface, without a login. Refuses: an image nobody may fetch without a login,
no linux/arm64 build, more than 1 GB as downloaded, a critical vulnerability that has a fix and is not accepted for this
exact digest. Warns, without refusing: it runs as root, it looks like static files.
Never runs the image. Exit 0: good. 1: a refusal, one line each. 2: wrong usage.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import sites

ROOT = Path(__file__).resolve().parent.parent
MOST_BYTES = 10**9
TIMEOUT = 30
MANIFESTS = (
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
)
PLATFORM = "linux/arm64"
WEB_SERVERS = {
    "nginx",
    "httpd",
    "httpd-foreground",
    "apache2",
    "apache2-foreground",
    "caddy",
    "lighttpd",
    "static-web-server",
}
# Where those servers' images keep their pages.
PAGES = re.compile(
    r"(\./)?(usr/share/nginx/html|usr/local/apache2/htdocs|usr/share/caddy|var/www(/[a-z]+)*|srv|public)/index\.html"
)


class Refused(Exception):
    """The image cannot be used; its text is the reason, in plain words."""


def parse(link):
    """(registry, repository, tag or None, digest or None) of an image link as people write or paste it."""
    text = re.sub(r"^https?://", "", link.strip()).rstrip("/")
    page = re.fullmatch(r"hub\.docker\.com/(?:r/([^/]+/[^/]+)|_/([^/]+))(?:/tags)?", text)
    if page:
        text = f"docker.io/{page.group(1) or 'library/' + page.group(2)}"
    text, _, digest = text.partition("@")
    first, slash, rest = text.partition("/")
    if not slash or not ("." in first or ":" in first):
        first, rest = "docker.io", text
    repository, _, tag = rest.partition(":")
    if first in ("docker.io", "index.docker.io", "registry-1.docker.io"):
        first = "docker.io"
        repository = repository if "/" in repository else f"library/{repository}"
    pinned = digest or "sha256:" + "0" * 64
    if not sites.IMAGE.fullmatch(f"{first}/{repository}@{pinned}") or not re.fullmatch(r"(\w[\w.-]{0,127})?", tag):
        raise Refused("image: not an image link such as ghcr.io/someone/blog:1.4")
    return first, repository, tag or (None if digest else "latest"), digest or None


class NoAuthOnRedirect(urllib.request.HTTPRedirectHandler):
    """Registries send layers from another host, which refuses the registry's own token."""

    def redirect_request(self, *arguments):
        request = super().redirect_request(*arguments)
        if request is not None:
            if not request.full_url.startswith("https://"):
                raise Refused("image: the registry sent us to an address without https")
            request.remove_header("Authorization")
        return request


class Registry:
    """Read-only calls to one repository of a registry."""

    def __init__(self, registry, repository):
        host = "registry-1.docker.io" if registry == "docker.io" else registry
        self.base = f"https://{host}/v2/{repository}"
        self.repository = repository
        self.token = None
        self.opener = urllib.request.build_opener(NoAuthOnRedirect)

    def open(self, path):
        for again in (True, False):
            headers = {"Accept": ", ".join(MANIFESTS), "User-Agent": "site-image-check"}
            if self.token:
                headers["Authorization"] = f"Bearer {self.token}"
            request = urllib.request.Request(f"{self.base}/{path}", headers=headers)  # noqa: S310 - always https
            try:
                return self.opener.open(request, timeout=TIMEOUT)
            except urllib.error.HTTPError as error:
                if error.code == 401 and again:
                    self.token = self.login(error.headers.get("WWW-Authenticate", ""))
                    continue
                if error.code in (401, 403, 404):
                    raise Refused("image: does not exist, or may not be fetched without a login") from None
                raise Refused(f"image: the registry answered {error.code}; try again later") from None
            except OSError:
                raise Refused("image: the registry did not answer; try again later") from None
        raise Refused("image: does not exist, or may not be fetched without a login")

    def login(self, challenge):
        """The token anyone gets for reading a public repository."""
        parts = dict(re.findall(r'(\w+)="([^"]*)"', challenge))
        realm = parts.get("realm", "")
        if not challenge.lower().startswith("bearer ") or not realm.startswith("https://"):
            raise Refused("image: may not be fetched without a login")
        query = urllib.parse.urlencode(
            {"service": parts.get("service", ""), "scope": f"repository:{self.repository}:pull"}
        )
        try:
            with self.opener.open(f"{realm}?{query}", timeout=TIMEOUT) as answer:
                data = json.load(answer)
        except (OSError, ValueError):
            raise Refused("image: does not exist, or may not be fetched without a login") from None
        return data.get("token") or data.get("access_token")

    def document(self, kind, reference, digest=None):
        """(its digest, the parsed document); a digest is checked against the bytes received."""
        with self.open(f"{kind}/{reference}") as answer:
            body = answer.read(8 * 10**6)
        found = "sha256:" + hashlib.sha256(body).hexdigest()
        if digest and found != digest:
            raise Refused("image: the registry's answer does not match its digest")
        return found, json.loads(body)

    def layer(self, digest):
        return self.open(f"blobs/{digest}")


def platform_name(platform):
    return f"{platform.get('os')}/{platform.get('architecture')}"


def inspect(link, registry_class=Registry):
    """What the registry says about an image: pinned, tag, platforms, and for linux/arm64 its size and settings."""
    registry, repository, tag, digest = parse(link)
    source = registry_class(registry, repository)
    pinned, manifest = source.document("manifests", digest or tag, digest)
    facts = {"image": f"{registry}/{repository}@{pinned}", "digest": pinned, "tag": tag}
    if "manifests" in manifest:
        builds = [m for m in manifest["manifests"] if (m.get("platform") or {}).get("os") not in (None, "unknown")]
        facts["platforms"] = sorted({platform_name(m["platform"]) for m in builds})
        chosen = next((m for m in builds if platform_name(m["platform"]) == PLATFORM), None)
        if chosen is None:
            return facts
        _, manifest = source.document("manifests", chosen["digest"], chosen["digest"])
    if "config" not in manifest or "layers" not in manifest:
        raise Refused("image: not a container image")
    _, config = source.document("blobs", manifest["config"]["digest"], manifest["config"]["digest"])
    facts.setdefault("platforms", [platform_name(config)])
    if PLATFORM not in facts["platforms"]:
        return facts
    inner = config.get("config") or {}
    command = (inner.get("Entrypoint") or []) + (inner.get("Cmd") or [])
    facts |= {
        "size": sum(layer["size"] for layer in manifest["layers"]),
        "user": inner.get("User") or "",
        "volumes": sorted(inner.get("Volumes") or {}),
        "ports": sorted(int(p.split("/")[0]) for p in inner.get("ExposedPorts") or {} if not p.endswith("/udp")),
        "command": command,
    }
    facts["static"] = (
        facts["size"] <= MOST_BYTES
        and any(word.rsplit("/", 1)[-1] in WEB_SERVERS for part in command for word in part.split())
        and holds_pages(source, manifest["layers"])
    )
    return facts


def holds_pages(source, layers):
    """Whether a layer holds a web server's index.html. Only for a warning: what cannot be read is no reason to stop."""
    for layer in reversed(layers):
        try:
            with source.layer(layer["digest"]) as answer, tarfile.open(fileobj=answer, mode="r|*") as archive:
                if any(PAGES.fullmatch(member.name) for member in archive):
                    return True
        except (tarfile.TarError, OSError, EOFError, Refused):
            continue
    return False


def scan(image):
    """Critical vulnerabilities that have a fix, from Trivy: identifier to a short description."""
    command = ["trivy", "image", "--quiet", "--scanners", "vuln", "--severity", "CRITICAL", "--ignore-unfixed"]
    command += ["--format", "json", "--platform", PLATFORM, "--timeout", "8m", image]
    try:
        done = subprocess.run(command, capture_output=True, text=True, check=False, timeout=600)  # noqa: S603
        report = json.loads(done.stdout) if done.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        report = None
    if report is None:
        raise Refused("image: the vulnerability scan did not finish; try again later")
    return findings(report)


def findings(report):
    found = {}
    for result in report.get("Results") or []:
        for item in result.get("Vulnerabilities") or []:
            if item.get("Severity") == "CRITICAL" and item.get("FixedVersion"):
                found[item["VulnerabilityID"]] = (
                    f"{item['PkgName']} {item['InstalledVersion']}, fixed in {item['FixedVersion']}"
                )
    return found


def platform_refusals(facts):
    """Before any scan: what no acceptance can change."""
    if PLATFORM not in facts["platforms"]:
        has = ", ".join(facts["platforms"]) or "none we know"
        reason = f"image: has no build for our Arm server ({PLATFORM}), only {has}. A program built for another "
        reason += (
            "processor cannot be converted; give its source too, and it is built for ours (runbook site-no-arm-build)"
        )
        return [reason]
    return size_refusals(facts)


def size_refusals(facts):
    if facts["size"] > MOST_BYTES:
        return [f"image: {facts['size'] / 1e9:.1f} GB as downloaded; at most 1 GB"]
    return []


def finding_refusals(facts, found, accepted):
    """(refusals, accepted findings). An acceptance counts for its own digest only (R11)."""
    agreed = {item["id"]: item["reason"] for item in accepted or [] if item["digest"] == facts["digest"]}
    refusals = [
        f"image: critical vulnerability {name} in {what}. Take a newer image, or accept it in the entry with a reason"
        for name, what in sorted(found.items())
        if name not in agreed
    ]
    return refusals, [f"{name} in {what}: {agreed[name]}" for name, what in sorted(found.items()) if name in agreed]


def warnings(facts):
    said = []
    if facts["user"].split(":")[0] in ("", "0", "root"):
        said.append("The program runs as the administrator user inside its container.")
    if facts["static"]:
        said.append(
            "The image looks like static files only: give `files` too, and it runs nothing on our servers "
            "(runbook site-static)."
        )
    return said


def check(link, accepted=None):
    """(refusals, accepted findings) of one image; Refused when it cannot be looked at."""
    facts = inspect(link)
    if refusals := platform_refusals(facts):
        return refusals, []
    return finding_refusals(facts, scan(facts["image"]), accepted)


def main(names):
    if not names:
        print(__doc__, file=sys.stderr)
        return 2
    entries = sites.load(os.environ.get("SITES_ROOT", ROOT))
    code = 0
    for name in names:
        try:
            refusals, accepted = check(entries[name]["image"], entries[name].get("accept"))
        except Refused as error:
            refusals, accepted = [str(error)], []
        for line in refusals:
            print(f"{sites.SITES_FILE}: sites.{name}.{line}")
        for line in accepted:
            print(f"{sites.SITES_FILE}: sites.{name}: accepted {line}")
        code = max(code, int(bool(refusals)))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
