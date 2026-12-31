"""The dev setup (spec 008): its tool list and limits, units, policy, and what it must never touch."""

import json
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
ROLE = ROOT / "roles/dev"
SETTINGS = yaml.safe_load((ROOT / "inventory/group_vars/role_dev.yml").read_text(encoding="utf-8"))
TOOLS = SETTINGS["dev_tools"]
LIMITS = SETTINGS["dev_limits"]
DEV_FILES = [
    *ROLE.rglob("*"),
    ROOT / "playbooks/dev.yml",
    ROOT / "playbooks/dev-reach.yml",
    ROOT / "playbooks/uat-dev.yml",
]


def size(value):
    """A systemd memory size (1G, 3584M) in bytes."""
    number, unit = re.fullmatch(r"(\d+)([KMG]?)", value).groups()
    return int(number) * 1024 ** "_KMG".index(unit or "_")


def template(name):
    return (ROLE / "templates" / name).read_text(encoding="utf-8")


def tasks():
    for path in sorted((ROLE / "tasks").glob("*.yml")):
        for task in yaml.safe_load(path.read_text(encoding="utf-8")) or []:
            yield path.name, task


class ToolList(unittest.TestCase):
    """data-model.md DevTools."""

    def test_pinned_tools_have_a_version_and_a_checksum(self):
        for tool, pattern in (
            ("code_server", r"\d+\.\d+\.\d+"),
            ("t3code", r"\d+\.\d+\.\d+"),
            ("node", r"v\d+\.\d+\.\d+"),
        ):
            with self.subTest(tool=tool):
                self.assertRegex(TOOLS[tool]["version"], rf"^{pattern}$")
                self.assertRegex(TOOLS[tool]["sha256"], r"^[0-9a-f]{64}$")

    def test_t3code_is_a_stable_release(self):
        self.assertNotIn("nightly", TOOLS["t3code"]["version"])

    def test_every_extension_is_pinned(self):
        self.assertTrue(TOOLS["extensions"])
        for extension in TOOLS["extensions"]:
            with self.subTest(extension=extension):
                self.assertRegex(extension, r"^[a-z0-9][a-z0-9-]*\.[a-z0-9][a-z0-9-]*@\d+\.\d+\.\d+$")

    def test_agents_carry_no_version(self):
        # They update themselves; a pinned version would downgrade them on every run (research.md R4).
        for package in TOOLS["npm_global"]:
            with self.subTest(package=package):
                self.assertNotIn("@", package.lstrip("@"))

    def test_packages_are_plain_names(self):
        for package in TOOLS["packages"]:
            self.assertRegex(package, r"^[a-z0-9][a-z0-9.+-]*$")


class Updates(unittest.TestCase):
    def test_dev_reboots_for_updates_at_its_own_time(self):
        # dev runs non-stop since terra pull request 117, so nothing else reboots it (research.md R6, 2026-12-28).
        self.assertRegex(SETTINGS["dev_reboot_time"], r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
        conf = template("52pons-unattended-upgrades.j2")
        self.assertIn('Unattended-Upgrade::Automatic-Reboot "true";', conf)
        self.assertIn('Unattended-Upgrade::Automatic-Reboot-Time "{{ dev_reboot_time }}";', conf)


class Limits(unittest.TestCase):
    """data-model.md DevLimits."""

    def test_the_editors_keep_at_least_1_gb(self):
        self.assertGreaterEqual(size(LIMITS["editors_min"]), 1024**3)
        self.assertGreater(size(LIMITS["editors_max"]), size(LIMITS["editors_min"]))

    def test_the_agents_are_stopped_not_slowed(self):
        # A soft limit with no swap only slowed a runaway, and the whole server stalled (proof 0008, row 6).
        self.assertNotIn("agents_high", LIMITS)
        self.assertNotIn("MemoryHigh=", template("dev-agents.slice.j2"))

    def test_both_maxima_leave_room_for_the_system(self):
        self.assertLessEqual(size(LIMITS["editors_max"]) + size(LIMITS["agents_max"]), int(5.5 * 1024**3))

    def test_the_slices_take_their_limits_from_the_settings(self):
        editors, agents = template("dev-editors.slice.j2"), template("dev-agents.slice.j2")
        self.assertIn("MemoryMin={{ dev_limits.editors_min }}", editors)
        self.assertIn("MemoryMax={{ dev_limits.editors_max }}", editors)
        self.assertIn("MemoryMax={{ dev_limits.agents_max }}", agents)
        self.assertIn("MemorySwapMax=0", agents)

    def test_the_editor_and_the_agents_sit_in_their_slices(self):
        self.assertIn("Slice=dev-editors.slice", template("code-server.service.j2"))
        self.assertIn("Slice=dev-agents.slice", template("t3code.service.j2"))

    def test_editor_terminals_open_in_the_agents_slice(self):
        settings = json.loads(template("machine-settings.json.j2"))
        profile = settings["terminal.integrated.profiles.linux"][settings["terminal.integrated.defaultProfile.linux"]]
        # A shell that extensions can run with `-lic` (proof 0008, row 6), which starts bash in the agents' slice.
        self.assertEqual(profile["path"], "/usr/local/bin/dev-agents-shell")
        shell = template("dev-agents-shell.j2")
        self.assertIn("--slice=dev-agents.slice", shell)
        self.assertIn('/bin/bash "$@"', shell)
        self.assertIn("-p OOMPolicy=continue", shell)
        # "off", as the editor itself writes it: with false it rewrote the file and every run changed it (run 52319059885).
        self.assertEqual(settings["extensions.autoUpdate"], "off")


class Listening(unittest.TestCase):
    """Nothing listens beyond the server (spec 008 US3, Constitution VI)."""

    def exec_start(self, name):
        return next(line for line in template(name).splitlines() if line.startswith("ExecStart="))

    def test_code_server_listens_on_loopback_only(self):
        line = self.exec_start("code-server.service.j2")
        self.assertIn("--bind-addr 127.0.0.1:8080", line)
        # No password only because of the address above.
        self.assertIn("--auth none", line)

    def test_t3code_listens_on_loopback_only(self):
        self.assertIn("--host 127.0.0.1 --port 3773", self.exec_start("t3code.service.j2"))

    def test_both_restart_themselves(self):
        for name in ("code-server.service.j2", "t3code.service.j2"):
            with self.subTest(unit=name):
                self.assertIn("Restart=always", template(name))
                self.assertIn("OOMPolicy=continue", template(name))
                self.assertIn("WantedBy=default.target", template(name))

    def test_t3code_policy_keeps_it_to_this_server(self):
        limits = json.loads(template("policy.json.j2"))["limits"]
        # "remote" for the browser through the tunnel, which T3 Code counts as remote (proof 0008, row 3); it still
        # listens on 127.0.0.1 only, so Cloudflare Access is the only way in.
        self.assertEqual(limits["clients"], ["local-browser", "remote"])
        for capability in ("connect", "previewTunnel", "webhookTasks", "browserCookieImport", "telemetry"):
            self.assertIs(limits[capability], False, capability)
        self.assertEqual(limits["updates"], {"mode": "off", "allowNightly": False})


class NeverTouched(unittest.TestCase):
    """What the setup must never name, read or write (data-model.md, research.md V6)."""

    def test_cloudflared_is_never_named(self):
        for path in DEV_FILES:
            # The README says it is never touched, which is the one mention allowed.
            if path.is_file() and path.name != "README.md":
                with self.subTest(file=str(path.relative_to(ROOT))):
                    self.assertNotIn("cloudflared", path.read_text(encoding="utf-8").lower())

    def test_the_owners_files_are_never_named(self):
        owners = ("/.config/code-server", "/.t3", "/.claude", "/.codex", ".git-credentials", "/User/")
        for file, task in tasks():
            text = yaml.safe_dump(task)
            for path in owners:
                with self.subTest(file=file, task=task.get("name"), path=path):
                    self.assertNotIn(path, text)

    def test_nothing_is_removed(self):
        for file, task in tasks():
            with self.subTest(file=file, task=task.get("name")):
                self.assertNotIn("state: absent", yaml.safe_dump(task))
                self.assertNotIn("--uninstall-extension", yaml.safe_dump(task))

    def test_extensions_install_only_by_pinned_id(self):
        commands = [t["ansible.builtin.command"]["cmd"] for _, t in tasks() if "ansible.builtin.command" in t]
        installs = [c for c in commands if "--install-extension" in c]
        self.assertEqual(installs, ["code-server --install-extension {{ item }}"])


class Playbooks(unittest.TestCase):
    def load(self, name):
        return yaml.safe_load((ROOT / "playbooks" / name).read_text(encoding="utf-8"))

    def test_no_user_id_is_written_in(self):
        # The user's id differs between servers (1001 on uat and dev), so it is looked up (T040).
        for name in ("dev.yml", "uat-dev.yml"):
            with self.subTest(playbook=name):
                self.assertNotRegex((ROOT / "playbooks" / name).read_text(encoding="utf-8"), r"/run/user/[0-9]")

    def test_the_setup_runs_on_dev_and_uat_only(self):
        plays = self.load("dev.yml")
        self.assertEqual(plays[0]["ansible.builtin.import_playbook"], "expected-servers.yml")
        self.assertEqual(plays[1]["tasks"][0]["ansible.builtin.assert"]["that"], "target in ['dev', 'uat']")
        self.assertIn("role_dev", plays[2]["hosts"])
        self.assertEqual(plays[2]["vars_files"], ["../inventory/group_vars/role_dev.yml"])

    def test_the_reach_check_only_reads(self):
        plays = self.load("dev-reach.yml")
        self.assertEqual(plays[0]["ansible.builtin.import_playbook"], "expected-servers.yml")
        self.assertEqual(plays[1]["hosts"], "role_dev")
        self.assertNotIn("become", plays[1])
        for task in plays[1]["tasks"][1:]:
            self.assertTrue(set(task) & {"ansible.builtin.command", "ansible.builtin.debug"}, task["name"])
            self.assertIs(task.get("changed_when", False), False)

    def test_the_reach_check_has_a_control(self):
        # Without one, a stale address or a broken command looks like a closed door (proof 0009).
        for name in ("dev-reach.yml", "uat-after.yml"):
            text = (ROOT / "playbooks" / name).read_text(encoding="utf-8")
            self.assertLess(text.index("/dev/tcp/127.0.0.1/22"), text.index("</dev/tcp/{{"), name)

    def test_the_reach_check_covers_prod(self):
        text = (ROOT / "playbooks/dev-reach.yml").read_text(encoding="utf-8")
        for target in (
            "prod_private_addresses.app",
            "prod_private_addresses.workers",
            "mysql_address",
            "5432",
            "cache_stores",
        ):
            self.assertIn(target, text)

    def test_other_playbooks_refuse_dev(self):
        # Their own target checks keep dev out (FR-019): none lists dev as a target.
        for name in ("server.yml", "databases.yml", "cache.yml", "backups.yml", "monitoring.yml", "deploy.yml"):
            with self.subTest(playbook=name):
                text = (ROOT / "playbooks" / name).read_text(encoding="utf-8")
                self.assertNotRegex(text, r"target in \[[^\]]*'dev'")
                self.assertNotIn("role_dev", text)


class Workflow(unittest.TestCase):
    def test_dev_runs_from_main_only_in_its_environment(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/dev.yml").read_text(encoding="utf-8"))
        job = workflow["jobs"]["dev"]
        self.assertEqual(job["environment"], "dev")
        steps = "\n".join(step.get("run", "") for step in job["steps"])
        self.assertIn("playbooks/dev.yml --check --diff", steps)
        self.assertIn("playbooks/dev-reach.yml", steps)

    def test_the_setup_is_a_server_level_path(self):
        paths = (ROOT / "scripts/server-level-paths.txt").read_text(encoding="utf-8").split()
        self.assertIn("roles/dev/", paths)
        self.assertIn("playbooks/dev.yml", paths)


if __name__ == "__main__":
    unittest.main()
