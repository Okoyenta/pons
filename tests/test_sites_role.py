"""roles/sites, run by Ansible itself on this machine: a site goes online, is updated, fails, moves and is removed (spec
009, data-model.md "States of a program"). Docker, the proxy, systemd and the firewall are stand-ins; the HTTP answers
are real. The real ones are for uat (playbooks/uat-sites.yml)."""

import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import run_report
import sites

PROXY = 18080
PAGES = 21090
GOOD, BAD = (f"docker.io/a/b@sha256:{digit * 64}" for digit in "12")
# Each stand-in module reads and writes $STAND_IN/docker.json: containers by name, and the images and networks there are.
MODULE = """
import json, os, re
import yaml
from ansible.module_utils.basic import AnsibleModule

KIND = "@KIND@"
SPEC = {
    "docker_container_info": ["name"],
    "docker_container": ["name", "state", "stop_timeout"],
    "docker_compose_v2": ["project_src", "files", "state", "pull", "remove_orphans"],
    "docker_image_pull": ["name", "platform"],
    "docker_image_info": ["name"],
    "docker_network": ["name", "state"],
}

def main():
    module = AnsibleModule({key: {"type": "raw"} for key in SPEC[KIND]}, supports_check_mode=True)
    path = os.path.join(os.environ["STAND_IN"], "docker.json")
    with open(path) as file:
        held = json.load(file)
    before = json.dumps(held, sort_keys=True)
    asked, answer = module.params, {}
    name = asked.get("name")
    if KIND == "docker_container_info":
        answer = {"exists": name in held["containers"], "container": held["containers"].get(name)}
    elif KIND == "docker_container":
        held["containers"].pop(name, None)
    elif KIND == "docker_network":
        held["networks"] = [n for n in held["networks"] if n != name]
    elif KIND == "docker_image_pull":
        held["images"] = sorted({*held["images"], name})
    elif KIND == "docker_image_info":
        answer = {"images": [{"Architecture": "arm64", "Config": {"Volumes": None}}] if name in held["images"] else []}
    elif KIND == "docker_compose_v2":
        with open(os.path.join(asked["project_src"], asked["files"][0])) as file:
            text = file.read()
        settings = os.path.join(asked["project_src"], ".env")
        for line in open(settings).read().splitlines() if os.path.exists(settings) else []:
            text = text.replace("${%s}" % line.partition("=")[0], line.partition("=")[2])
        compose = yaml.safe_load(text)
        for service, wanted in compose["services"].items():
            if wanted["image"] not in held["images"]:
                module.fail_json(msg="no such image")
            held["containers"]["%s-%s-1" % (compose["name"], service)] = {
                "State": {"Running": True},
                "Config": {"Image": wanted["image"], "Labels": wanted["labels"]},
                "Port": int(wanted["ports"][0].split(":")[1]),
            }
        held["networks"] = sorted({*held["networks"], compose["networks"]["default"]["name"]})
    changed = json.dumps(held, sort_keys=True) != before
    if changed and not module.check_mode:
        with open(path, "w") as file:
            json.dump(held, file)
    module.exit_json(changed=changed, **answer)

main()
"""
# Answers what systemd_service asks; the state of the one timer is a file. Caddy always runs.
SYSTEMCTL = """#!/bin/sh
on="$STAND_IN/timer"
case "$*" in
  *show*caddy*) echo ActiveState=active; echo LoadState=loaded ;;
  *show*) if [ -e "$on" ]; then echo ActiveState=active; else echo ActiveState=inactive; fi; echo LoadState=loaded ;;
  *is-enabled*) if [ -e "$on" ]; then echo enabled; else echo disabled; exit 1; fi ;;
  *reload\\ caddy*) echo reload >> "$STAND_IN/reloads" ;;
  *enable*|*start*) touch "$on" ;;
  *disable*|*stop*) rm -f "$on" ;;
esac
"""
# `docker image rm <image>` and `docker manifest inspect <image>`, as Docker answers it.
DOCKER = """#!/usr/bin/env python3
import json, os, sys
path = os.path.join(os.environ["STAND_IN"], "docker.json")
held = json.load(open(path))
if sys.argv[1:3] == ["manifest", "inspect"]:
    if "2222" in sys.argv[3]:
        sys.exit("no such manifest: " + sys.argv[3])
    print(json.dumps({"layers": [{"size": 2 * 10**9 if "3333" in sys.argv[3] else 5}, {"size": 7}]}))
    sys.exit()
assert sys.argv[1:3] == ["image", "rm"], sys.argv
name = sys.argv[3]
if name not in held["images"]:
    sys.exit("Error response from daemon: No such image: " + name)
if name in [c["Config"]["Image"] for c in held["containers"].values()]:
    sys.exit("Error response from daemon: conflict: unable to remove repository reference (must force)")
held["images"].remove(name)
json.dump(held, open(path, "w"))
"""
NFT = """#!/bin/sh
echo 'iifname "site-*" ip daddr { 10.0.0.0/8, 100.64.0.0/10, 169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16 } drop'
"""
# The proxy refuses any route for this name.
CADDY = """#!/bin/sh
! grep -rqs 'http://refused\\.' "$STAND_IN/caddy"
"""


def entry(host, image=GOOD, slot=0, **fields):
    return {
        "host": f"{host}.appliedintelligent.com",
        "on": "app",
        "image": image,
        "slot": slot,
        "port": 80,
        "health": "/up",
        "memory": "32m",
        "wait": 2,
    } | fields


def static(host, upload):
    return {
        "host": f"{host}.appliedintelligent.com",
        "on": "pages",
        "image": GOOD,
        "files": "/html",
        "published": f"{upload}.site-{host}.pages.dev",
    }


@unittest.skipIf(sys.platform == "win32", "Ansible does not run on Windows")
class Role(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.stand_ins()
        self.role()
        self.serve(PAGES, self.upload)
        for port, handler in ((PROXY, self.proxy), (21000, self.program), (21001, self.program), (21002, self.program)):
            self.serve(port, handler)

    def stand_ins(self):
        (self.folder / "docker.json").write_text('{"containers": {}, "images": [], "networks": []}', encoding="utf-8")
        (self.folder / "ansible.cfg").write_text("[connection]\npipelining = True\n", encoding="utf-8")
        for name in ("bin", "caddy", "metrics", "units", "sbin"):
            (self.folder / name).mkdir()
        for name, text in (("systemctl", SYSTEMCTL), ("docker", DOCKER), ("nft", NFT), ("caddy", CADDY)):
            path = self.folder / "bin" / name
            path.write_text(text, encoding="utf-8")
            path.chmod(0o755)
        modules = self.folder / "collections/ansible_collections/community/docker/plugins/modules"
        modules.mkdir(parents=True)
        for kind in re.findall(r'^    "(docker_\w+)":', MODULE, re.MULTILINE):
            (modules / f"{kind}.py").write_text(MODULE.replace("@KIND@", kind), encoding="utf-8")

    def role(self):
        """The role itself, without root and with this folder's paths."""
        copy = self.folder / "roles/sites"
        shutil.copytree(ROOT / "roles/sites", copy)
        for path in (copy / "tasks").glob("*.yml"):
            text = re.sub(r"(?m)^ +(owner|group): root\n", "", path.read_text(encoding="utf-8"))
            for real, here in (
                ("/usr/local/sbin", self.folder / "sbin"),
                ("/etc/systemd/system", self.folder / "units"),
                ("http://127.0.0.1{{", f"http://127.0.0.1:{PROXY}{{{{"),
                ("https://{{ sites_site.published }}", f"http://127.0.0.1:{PAGES}/{{{{ sites_site.published }}}}"),
            ):
                text = text.replace(real, str(here))
            path.write_text(text, encoding="utf-8")

    def serve(self, port, decide):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                status, headers = decide(port, self.headers["Host"], self.path)
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.end_headers()

            def log_message(self, *_arguments):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

    def docker(self):
        return json.loads((self.folder / "docker.json").read_text(encoding="utf-8"))

    def program(self, port, _host, path):
        """What the container with this port answers: BAD never gets healthy, and the page /down never answers well."""
        found = [c for c in self.docker()["containers"].values() if c["Port"] == port]
        return (200 if found and found[0]["Config"]["Image"] != BAD and path != "/down" else 503), {}

    def upload(self, _port, _host, path):
        """Cloudflare Pages: every upload answers but those starting with 0000."""
        return (404 if path.startswith("/0000") else 200), {}

    def proxy(self, _port, host, path):
        for route in (self.folder / "caddy").glob("site-*.caddy"):
            text = route.read_text(encoding="utf-8")
            if f"http://{host} {{" in text:
                mark = re.search(r"X-Pons-Site (\S+)", text).group(1)
                if at := re.search(r"reverse_proxy https://(\S+)", text):
                    return self.upload(PAGES, None, f"/{at.group(1)}/")[0], {"X-Pons-Site": mark}
                port = int(re.search(r"reverse_proxy 127\.0\.0\.1:(\d+)", text).group(1))
                return self.program(port, host, path)[0], {"X-Pons-Site": mark}
        return 404, {}

    def deploy(self, entries, *options):
        """(exit code, output, what the run report calls it) of one run with these entries."""
        text = yaml.safe_dump({"sites": entries})
        (self.folder / "sites.yml").write_text(text, encoding="utf-8")
        plan = sites.plan(ROOT, os.path.relpath(self.folder / "sites.yml", ROOT))
        play = {
            "hosts": "localhost",
            "connection": "local",
            "gather_facts": False,
            "any_errors_fatal": True,
            "vars": {
                "ansible_python_interpreter": sys.executable,
                "sites_plan": plan,
                "sites_folder": str(self.folder / "srv"),
                "sites_routes_folder": str(self.folder / "caddy"),
                "sites_metrics_folder": str(self.folder / "metrics"),
                "sites_health_folder": str(self.folder / "health"),
                "sites_spare_megabytes": 1,
                "sites_health_delay": 1,
                "sites_drain": 0,
                "sites_registry": "registry.example/space/fabrica/",
            },
            "roles": ["sites"],
        }
        (self.folder / "play.yml").write_text(yaml.safe_dump([play]), encoding="utf-8")
        environment = os.environ | {
            "STAND_IN": str(self.folder),
            "PATH": f"{self.folder / 'bin'}:{os.environ['PATH']}",
            "ANSIBLE_COLLECTIONS_PATH": str(self.folder / "collections"),
            "ANSIBLE_ROLES_PATH": str(self.folder / "roles"),
            "ANSIBLE_CONFIG": str(self.folder / "ansible.cfg"),
            "ANSIBLE_NOCOLOR": "1",
        }
        command = ["ansible-playbook", "--inventory", "localhost,", str(self.folder / "play.yml"), *options]
        done = subprocess.run(command, env=environment, capture_output=True, text=True, check=False)
        return done.returncode, done.stdout + done.stderr

    def deployed(self, entries, *options):
        code, output = self.deploy(entries, *options)
        self.assertEqual(code, 0, output)
        return output

    def changes(self, output):
        recap = next(match for line in output.splitlines() if (match := run_report.RECAP.match(line)))
        return int(recap.group(2))

    def ask(self, host):
        return self.proxy(PROXY, f"{host}.appliedintelligent.com", "/up")

    def files(self):
        kept = ("caddy", "srv", "health", "metrics")
        return sorted(
            str(p.relative_to(self.folder)) for name in kept for p in (self.folder / name).rglob("*") if p.is_file()
        )

    def test_the_life_of_two_sites(self):
        blog, docs = entry("blog"), entry("docs", slot=1)

        with self.subTest("a preview changes nothing"):
            self.assertGreater(self.changes(self.deployed({"blog": blog}, "--check", "--diff")), 0)
            self.assertEqual((self.docker()["containers"], self.files()), ({}, []))

        with self.subTest("online, and a second run changes nothing"):
            self.deployed({"blog": blog, "docs": docs})
            self.assertEqual(sorted(self.docker()["containers"]), ["site-blog-a-1", "site-docs-a-1"])
            self.assertEqual(self.ask("blog"), (200, {"X-Pons-Site": "blog"}))
            before = self.files()
            self.assertEqual(self.changes(self.deployed({"blog": blog, "docs": docs})), 0)
            self.assertEqual(self.files(), before)

        with self.subTest("a bad update: the old version stays, the next site is still done, the run fails by name"):
            moved = entry("docs-new", slot=1)
            code, output = self.deploy({"blog": entry("blog", BAD), "docs": moved})
            self.assertNotEqual(code, 0)
            self.assertIn("blog: /up answered 503 after 2 seconds", output)
            self.assertEqual(sorted(self.docker()["containers"]), ["site-blog-a-1", "site-docs-a-1"])
            self.assertEqual(self.docker()["images"], [GOOD])
            self.assertEqual(self.ask("blog")[0], 200)
            # Only its address changed: the same container.
            self.assertEqual((self.ask("docs-new")[0], self.ask("docs")[0]), (200, 404))
            self.assertNotIn("srv/blog/b.yml", self.files())

        with self.subTest("a good update takes the other slot"):
            self.deployed({"blog": entry("blog", memory="33m"), "docs": moved})
            self.assertEqual(sorted(self.docker()["containers"]), ["site-blog-b-1", "site-docs-a-1"])
            self.assertEqual(self.ask("blog")[0], 200)
            health = (self.folder / "health/site-blog").read_text(encoding="utf-8")
            self.assertEqual(health, "21001 blog.appliedintelligent.com /up\n")
            self.assertIn('service="b"', (self.folder / "metrics/site-blog.prom").read_text(encoding="utf-8"))

        with self.subTest("a health page that does not answer is refused, and the old one stays watched"):
            unwell = {"blog": entry("blog", memory="33m", health="/down"), "docs": moved}
            code, output = self.deploy(unwell)
            self.assertNotEqual(code, 0)
            self.assertIn("blog: /down answered 503 after 2 seconds", output)
            self.assertEqual(sorted(self.docker()["containers"]), ["site-blog-b-1", "site-docs-a-1"])
            self.assertEqual((self.folder / "health/site-blog").read_text(encoding="utf-8"), health)

        with self.subTest("one that answers is watched from then on, in the same container"):
            self.deployed({"blog": entry("blog", memory="33m", health="/other"), "docs": moved})
            self.assertEqual(sorted(self.docker()["containers"]), ["site-blog-b-1", "site-docs-a-1"])
            self.assertIn(" /other\n", (self.folder / "health/site-blog").read_text(encoding="utf-8"))
            self.deployed({"blog": entry("blog", memory="33m"), "docs": moved})

        with self.subTest("a route the proxy refuses is taken back"):
            code, output = self.deploy({"blog": entry("refused", memory="34m"), "docs": moved})
            self.assertNotEqual(code, 0)
            self.assertIn("blog: the proxy refused its route", output)
            self.assertEqual(sorted(self.docker()["containers"]), ["site-blog-b-1", "site-docs-a-1"])
            self.assertEqual((self.ask("blog")[0], self.ask("refused")[0]), (200, 404))

        with self.subTest("a changed slot is refused"):
            code, output = self.deploy({"blog": entry("blog", slot=5, memory="33m"), "docs": moved})
            self.assertNotEqual(code, 0)
            self.assertIn("its slot changed", output)

        with self.subTest("removed: nothing is left, the other stays"):
            self.deployed({"docs": moved})
            self.assertEqual(self.docker()["networks"], ["site-docs"])
            self.assertEqual([name for name in self.files() if "blog" in name], [])
            self.assertEqual((self.ask("blog")[0], self.ask("docs-new")[0]), (404, 200))
            self.deployed({})
            self.assertEqual(self.docker(), {"containers": {}, "images": [], "networks": []})
            self.assertEqual(self.files(), [])
            self.assertEqual(self.changes(self.deployed({})), 0)

    def test_a_static_site(self):
        good, other, gone = (static("blog", first) for first in ("1a1b2c3d", "2a1b2c3d", "0000ffff"))
        nothing = {"containers": {}, "images": [], "networks": []}

        with self.subTest("a preview changes nothing"):
            self.assertGreater(self.changes(self.deployed({"blog": good}, "--check", "--diff")), 0)
            self.assertEqual(self.files(), [])

        with self.subTest("an upload that does not answer is refused and leaves nothing"):
            code, output = self.deploy({"blog": gone})
            self.assertNotEqual(code, 0)
            self.assertIn("blog: its files at Cloudflare Pages answered 404", output)
            self.assertEqual(self.files(), [])

        with self.subTest("online with nothing running, and a second run changes nothing"):
            self.deployed({"blog": good})
            self.assertEqual((self.docker(), self.files()), (nothing, ["caddy/site-blog.caddy"]))
            self.assertEqual(self.ask("blog"), (200, {"X-Pons-Site": "blog"}))
            again = self.deployed({"blog": good}, "--diff")
            self.assertEqual(self.changes(again), 0, again)

        with self.subTest("a bad update keeps the old upload, a good one takes over"):
            self.assertNotEqual(self.deploy({"blog": gone})[0], 0)
            self.assertIn("1a1b2c3d", (self.folder / "caddy/site-blog.caddy").read_text(encoding="utf-8"))
            self.deployed({"blog": other})
            self.assertIn("2a1b2c3d", (self.folder / "caddy/site-blog.caddy").read_text(encoding="utf-8"))

        with self.subTest("it may become a program; one that fails keeps the static site"):
            self.assertNotEqual(self.deploy({"blog": entry("blog", BAD)})[0], 0)
            self.assertEqual((self.ask("blog")[0], self.docker()), (200, nothing))
            self.deployed({"blog": entry("blog")})
            self.assertEqual(list(self.docker()["containers"]), ["site-blog-a-1"])
            self.assertEqual(self.ask("blog")[0], 200)

        with self.subTest("and a program a static site; the program stays when that fails"):
            self.assertNotEqual(self.deploy({"blog": gone})[0], 0)
            self.assertEqual((list(self.docker()["containers"]), self.ask("blog")[0]), (["site-blog-a-1"], 200))
            self.deployed({"blog": good})
            self.assertEqual((self.docker(), self.files()), (nothing, ["caddy/site-blog.caddy"]))
            self.assertEqual(self.ask("blog")[0], 200)

        with self.subTest("removed"):
            self.deployed({})
            self.assertEqual(self.files(), [])

    def test_an_image_of_ours(self):
        ours, digest = {"source": "https://github.com/a/blog", "commit": "c" * 40}, "@sha256:" + "1" * 64
        self.deployed({"blog": entry("blog", f"fabrica/sites{digest}", **ours)}, "--check", "--diff")
        output = self.deployed({"blog": entry("blog", f"fabrica/sites{digest}", **ours)}, "--diff")
        # The whole name only on the server: the registry's path is in no log and no file but .env.
        self.assertNotIn("space/fabrica", output)
        self.assertEqual(self.docker()["images"], [f"registry.example/space/fabrica/sites{digest}"])
        self.assertIn("${SITES_REGISTRY}sites", (self.folder / "srv/blog/a.yml").read_text(encoding="utf-8"))
        for bad, reason in (("2", "could not be read from our registry"), ("3", "2000 MB as downloaded")):
            with self.subTest(reason=reason):
                code, output = self.deploy({"blog": entry("blog", "fabrica/sites@sha256:" + bad * 64, **ours)})
                self.assertNotEqual(code, 0)
                self.assertIn(reason, output)
                self.assertNotIn("space/fabrica", output)
                self.assertEqual(self.docker()["images"], [f"registry.example/space/fabrica/sites{digest}"])
        output = self.deployed({}, "--diff")
        self.assertNotIn("space/fabrica", output)
        self.assertEqual((self.docker()["images"], self.files()), ([], []))

    def test_a_new_site_that_fails_leaves_nothing(self):
        code, output = self.deploy({"blog": entry("blog", BAD)})
        self.assertNotEqual(code, 0)
        self.assertIn("blog: /up answered 503", output)
        self.assertEqual(self.docker(), {"containers": {}, "images": [], "networks": []})
        self.assertEqual(self.files(), [])

    def test_too_little_memory_starts_nothing(self):
        text = (self.folder / "roles/sites/tasks/start.yml").read_text(encoding="utf-8")
        text = text.replace("/proc/meminfo", str(self.folder / "meminfo"))
        (self.folder / "roles/sites/tasks/start.yml").write_text(text, encoding="utf-8")
        (self.folder / "meminfo").write_text("MemTotal: 99 kB\nMemAvailable:   10240 kB\n", encoding="utf-8")
        code, output = self.deploy({"blog": entry("blog")})
        self.assertNotEqual(code, 0)
        self.assertIn("10 MB of memory are available", output)
        self.assertEqual(self.docker()["images"], [])


if __name__ == "__main__":
    unittest.main()
