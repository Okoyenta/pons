"""roles/cache and playbooks/cache.yml (spec 007, contracts/store.md, data-model.md Store): the files a store is set
up from, rendered as Ansible renders them with sample passwords, and the rules of the playbook. No real server."""

import hashlib
import re
import unittest
from pathlib import Path

import jinja2
import yaml

ROOT = Path(__file__).resolve().parent.parent
ROLE = ROOT / "roles/cache"
PLAYBOOK = ROOT / "playbooks/cache.yml"
STORES = yaml.safe_load((ROOT / "inventory/group_vars/all.yml").read_text(encoding="utf-8"))["cache_stores"]
DEFAULTS = yaml.safe_load((ROLE / "defaults/main.yml").read_text(encoding="utf-8"))
ADDRESS = "10.10.2.35"
PASSWORDS = {
    "prod": {"metrics": "P" * 40, "lumen": "Q" * 40, "peel": "R" * 40},
    "staging": {"metrics": "S" * 40, "lumen": "T" * 40, "peel": "U" * 40},
}
PRODUCT_RULE = (
    "resetkeys ~{p}:* resetchannels &{p}:* +@all -@admin -@dangerous -select -move -swapdb -scan -randomkey "
    "-function|load -function|delete -function|flush -function|restore -script|flush -script|kill"
)


def size(text):
    # Valkey's 90mb and Docker's 128m are both mebibytes.
    return int(re.fullmatch(r"(\d+)mb?", text).group(1))


def logins(environment):
    result = [{"name": "metrics", "kind": "metrics", "target": environment}]
    # Not in order: the file sorts them.
    for name in ("peel", "lumen"):
        result.append({"name": name, "kind": "product", "prefix": f"{name}:", "target": environment})
    return result


def render(template, environment):
    jinja = jinja2.Environment(
        loader=jinja2.FileSystemLoader(ROLE / "templates"),
        trim_blocks=True,
        undefined=jinja2.StrictUndefined,
        keep_trailing_newline=True,
    )
    jinja.filters["hash"] = lambda value, kind: hashlib.new(kind, value.encode()).hexdigest()
    variables = DEFAULTS | {
        "cache_environment": environment,
        "cache_store": STORES[environment],
        "cache_private_address": ADDRESS,
        "cache_logins": logins(environment),
        "cache_passwords": PASSWORDS[environment],
    }
    return jinja.get_template(f"{template}.j2").render(variables)


class Store(unittest.TestCase):
    def test_each_store_has_its_own_port_and_ceiling_within_its_limit(self):
        self.assertEqual(STORES["prod"]["port"], 6380)
        self.assertEqual(STORES["staging"]["port"], 6381)
        for environment, store in STORES.items():
            with self.subTest(environment=environment):
                self.assertLessEqual(size(store["maxmemory"]), size(store["memory"]) * 0.75)
                self.assertIn(f"maxmemory {store['maxmemory']}\n", render("valkey.conf", environment))

    def test_a_cache_keeps_nothing_on_disk(self):
        for environment in STORES:
            with self.subTest(environment=environment):
                settings = render("valkey.conf", environment)
                for line in (
                    'save ""',
                    "appendonly no",
                    "maxmemory-policy allkeys-lru",
                    "aclfile /etc/valkey/users.acl",
                ):
                    self.assertIn(f"\n{line}\n", settings)
                compose = yaml.safe_load(render("compose.yml", environment))
                self.assertNotIn("volumes", compose)
                service = compose["services"]["valkey"]
                self.assertTrue(service["read_only"])
                self.assertEqual(service["cap_drop"], ["ALL"])
                self.assertEqual(service["user"], "999:999")
                # Only the role's three files, all read-only: no data volume.
                self.assertTrue(
                    all(volume.startswith("./") and volume.endswith(":ro") for volume in service["volumes"])
                )
                self.assertTrue(service["tmpfs"][0].startswith("/data:"))

    def test_it_listens_only_on_the_server_and_its_private_address(self):
        for environment, store in STORES.items():
            with self.subTest(environment=environment):
                compose = yaml.safe_load(render("compose.yml", environment))
                self.assertEqual(compose["name"], f"cache-{environment}")
                service = compose["services"]["valkey"]
                self.assertEqual(
                    service["ports"], [f"127.0.0.1:{store['port']}:6379", f"{ADDRESS}:{store['port']}:6379"]
                )
                self.assertEqual(service["mem_limit"], store["memory"])
                self.assertEqual(service["image"], DEFAULTS["cache_image"])
                self.assertRegex(DEFAULTS["cache_image"], r"^valkey/valkey:[^@]+@sha256:[0-9a-f]{64}$")

    def test_the_health_check_names_no_password(self):
        for environment in STORES:
            with self.subTest(environment=environment):
                text = render("compose.yml", environment)
                check = " ".join(yaml.safe_load(text)["services"]["valkey"]["healthcheck"]["test"])
                self.assertIn("--user metrics", check)
                self.assertIn("/run/pons/password", check)
                for password in PASSWORDS[environment].values():
                    self.assertNotIn(password, text)

    def test_the_logins(self):
        for environment in STORES:
            with self.subTest(environment=environment):
                lines = render("users.acl", environment).splitlines()
                digest = {
                    name: hashlib.sha256(value.encode()).hexdigest() for name, value in PASSWORDS[environment].items()
                }
                self.assertEqual(lines[0], "user default off resetpass resetkeys resetchannels -@all")
                self.assertTrue(
                    lines[1].startswith(f"user metrics on #{digest['metrics']} resetkeys resetchannels -@all ")
                )
                self.assertNotIn("+@", lines[1])
                # research.md R5: statistics only, none that reads a key. LATENCY HISTOGRAM: the exporter asks on
                # every scrape (staging proof run 52094971081, rejected_calls=2).
                self.assertEqual(
                    lines[1].split(" -@all ")[1].split(),
                    [
                        "+ping",
                        "+info",
                        "+client|info",
                        "+client|setname",
                        "+slowlog|get",
                        "+slowlog|len",
                        "+latency|latest",
                        "+latency|histogram",
                    ],
                )
                self.assertEqual(
                    lines[2:],
                    [f"user {p} on #{digest[p]} " + PRODUCT_RULE.format(p=p) for p in ("lumen", "peel")],
                )
                for password in PASSWORDS[environment].values():
                    self.assertNotIn(password, "\n".join(lines))

    def test_staging_and_prod_share_no_password(self):
        # Constitution IV: different sample passwords give different files with no hash in common.
        hashes = {
            environment: set(re.findall(r"#([0-9a-f]{64})", render("users.acl", environment))) for environment in STORES
        }
        self.assertEqual(len(hashes["prod"]), 3)
        self.assertFalse(hashes["prod"] & hashes["staging"])

    def test_the_expected_container(self):
        self.assertIn(
            'pons_expected_container{project="cache-staging",service="valkey"} 1', render("expected.prom", "staging")
        )


class Playbook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = PLAYBOOK.read_text(encoding="utf-8")
        cls.plays = yaml.safe_load(cls.text)
        cls.role = yaml.safe_load((ROLE / "tasks/main.yml").read_text(encoding="utf-8"))

    def test_it_checks_the_server_list_first(self):
        self.assertEqual(self.plays[0]["ansible.builtin.import_playbook"], "expected-servers.yml")

    def test_it_refuses_another_target(self):
        check = self.plays[1]["tasks"][0]
        self.assertEqual(check["name"], "Refuse any other target")
        self.assertIn("target in ['staging', 'prod', 'uat']", check["ansible.builtin.assert"]["that"])
        self.assertIn(
            "scope | default(target) == target or ansible_check_mode", check["ansible.builtin.assert"]["that"]
        )

    def test_every_task_that_holds_a_password_is_no_log(self):
        tasks = self.plays[1]["tasks"] + self.role
        for task in tasks:
            text = yaml.safe_dump(task)
            if "password" in text.lower() and (
                "set_fact" in text or "assert" in text or "copy" in text or "users.acl" in text
            ):
                with self.subTest(task=task["name"]):
                    self.assertTrue(task.get("no_log"), task["name"])

    def test_a_preview_reads_no_password(self):
        for task in self.plays[1]["tasks"]:
            if "database-passwords.yml" in yaml.safe_dump(task):
                self.assertIn("not ansible_check_mode", task["when"])
        for task in self.role:
            if task.get("no_log"):
                with self.subTest(task=task["name"]):
                    self.assertIn("not ansible_check_mode", task["when"])

    def test_one_target_opens_only_its_own_files(self):
        # The logins come from the model filtered by the run's environments; a run that changes a store covers one.
        task = next(t for t in self.plays[1]["tasks"] if t["name"] == "The logins this run sets up")
        self.assertIn(
            "selectattr('target', 'in', cache_environments)", task["ansible.builtin.set_fact"]["cache_run_logins"]
        )
        self.assertIn("{'all': ['prod', 'staging'], 'uat': ['prod', 'staging']}", self.text)

    def test_uat_uses_throwaway_logins(self):
        self.assertIn("pons-uat-passwords", self.text)
        self.assertNotRegex(self.text, r"secrets/(prod|staging)")


if __name__ == "__main__":
    unittest.main()


class ListeningCheck(unittest.TestCase):
    """playbooks/tasks/server-checks.yml allows the caches' ports on the private address only, where the firewall opens
    them to cache_clients alone. Found by the first uat run of PR 2 (2026-12-27)."""

    def test_the_caches_ports_on_the_private_address_and_nothing_else(self):
        tasks = yaml.safe_load((ROOT / "playbooks/tasks/server-checks.yml").read_text(encoding="utf-8"))
        check = next(task for task in tasks if task.get("name") == "Nothing listens beyond the server itself")
        self.assertIn("server_checks_cache if cache_clients else '^$'", check["vars"]["server_checks_open"])
        jinja = jinja2.Environment(undefined=jinja2.StrictUndefined)
        jinja.filters["regex_escape"] = re.escape
        pattern = jinja.from_string(check["vars"]["server_checks_cache"]).render(
            ansible_facts={"default_ipv4": {"address": "10.20.1.232"}}, cache_stores=STORES
        )

        def line(address, port, program="docker-proxy"):
            return f'tcp LISTEN 0 4096 {address}:{port} 0.0.0.0:* users:(("{program}",pid=1894,fd=8))'

        for port in (6380, 6381):
            self.assertRegex(line("10.20.1.232", port), pattern)
        for other in (
            line("0.0.0.0", 6380),
            line("10.20.1.232", 6379),
            line("10.20.1.232", 63801),
            line("10.20.1.232", 6380, "valkey-server"),
        ):
            self.assertNotRegex(other, pattern)


class Proof(unittest.TestCase):
    """playbooks/cache-proof.yml and the workflow's proof, drills and dev check (spec 007, research.md R12)."""

    @classmethod
    def setUpClass(cls):
        cls.plays = yaml.safe_load((ROOT / "playbooks/cache-proof.yml").read_text(encoding="utf-8"))
        cls.workflow = (ROOT / ".github/workflows/cache.yml").read_text(encoding="utf-8")

    def tasks(self):
        for play in self.plays:
            for task in play.get("tasks", []):
                yield task, False
                for inner in task.get("block", []):
                    yield inner, task.get("no_log") is True

    def test_every_task_holding_a_temporary_password_is_no_log(self):
        for task, inside_no_log in self.tasks():
            # A role's include prints no variable; the role's own password tasks are no_log (Playbook above).
            if "cache_proof_passwords" in yaml.safe_dump(task) and "ansible.builtin.include_role" not in task:
                with self.subTest(task=task["name"]):
                    self.assertTrue(task.get("no_log") is True or inside_no_log, task["name"])

    def test_the_drills_are_for_staging_only_and_never_a_preview(self):
        check = self.plays[0]["tasks"][0]["ansible.builtin.assert"]["that"]
        self.assertIn("drill | default('none') == 'none' or target == 'staging'", check)
        self.assertIn("not ansible_check_mode", check)
        self.assertIn("target in ['staging', 'prod']", check)
        self.assertIn('if [[ "$DRILL" != none && ( "$TARGET" != staging || "$PROOF" == true ) ]]', self.workflow)

    def test_the_proof_ends_without_the_temporary_logins(self):
        last = self.plays[-1]
        self.assertEqual(last["name"], "Set the store up again without the temporary logins")
        role = next(t for t in last["tasks"] if "ansible.builtin.include_role" in t)
        self.assertNotIn("proof", role["vars"]["cache_logins"])
        self.assertNotIn("proof", role["vars"]["cache_passwords"])
        gone = next(t for t in last["tasks"] if t["name"] == "The temporary login is refused now")
        self.assertIn("WRONGPASS", gone["failed_when"])

    def test_the_temporary_logins_live_in_memory_only(self):
        make = next(p for p in self.plays if p.get("name") == "Make the temporary logins")["tasks"][0]
        self.assertIs(make["no_log"], True)
        self.assertEqual(yaml.safe_dump(make).count("'/dev/null'"), 2)
        # playbooks/cache.yml, which every normal run uses, knows nothing of them.
        self.assertNotIn("cache_proof", PLAYBOOK.read_text(encoding="utf-8"))

    def test_dev_only_reads(self):
        plays = yaml.safe_load((ROOT / "playbooks/cache-dev-check.yml").read_text(encoding="utf-8"))
        self.assertEqual(plays[0]["ansible.builtin.import_playbook"], "expected-servers.yml")
        self.assertEqual(plays[1]["hosts"], "role_dev")
        self.assertNotIn("become", plays[1])
        for task in plays[1]["tasks"][1:]:
            self.assertIn(next(iter(set(task) & {"ansible.builtin.command", "ansible.builtin.debug"})), task)
            self.assertIs(task.get("changed_when", False), False)


class Repository(unittest.TestCase):
    """The store stays as the repository says (spec 007 US6)."""

    def test_the_role_never_writes_a_secret_file(self):
        for path in [*(ROLE / "tasks").glob("*.yml"), PLAYBOOK, ROOT / "playbooks/cache-proof.yml"]:
            for task in yaml.safe_load(path.read_text(encoding="utf-8")) or []:
                for inner in [task, *(task.get("tasks") or []), *(task.get("block") or [])]:
                    for module in ("ansible.builtin.copy", "ansible.builtin.template", "ansible.builtin.file"):
                        dest = str((inner.get(module) or {}).get("dest", (inner.get(module) or {}).get("path", "")))
                        self.assertNotIn("secrets/", dest, f"{path.name}: {inner.get('name')}")

    def test_a_store_restarts_only_when_its_files_change(self):
        tasks = yaml.safe_load((ROLE / "tasks/main.yml").read_text(encoding="utf-8"))
        restarts = [t for t in tasks if "restarted" in yaml.safe_dump(t)]
        self.assertEqual(len(restarts), 1)
        when = restarts[0]["when"]
        self.assertIn("cache_compose is not changed", when)
        self.assertIn("cache_acl is changed", when)
        self.assertIn("'valkey.conf'", when)


class ProofSees(unittest.TestCase):
    """Staging proof run 52070435939: a play that uses the role's defaults without running the role cannot see them."""

    def test_plays_using_role_defaults_load_them(self):
        defaults = set(yaml.safe_load((ROLE / "defaults/main.yml").read_text(encoding="utf-8")))
        for play in yaml.safe_load((ROOT / "playbooks/cache-proof.yml").read_text(encoding="utf-8")):
            text = yaml.safe_dump({k: v for k, v in play.items() if k != "vars_files"})
            if "ansible.builtin.include_role" in text:
                continue
            used = {name for name in defaults if name in text}
            with self.subTest(play=play.get("name")):
                if used:
                    self.assertIn("../roles/cache/defaults/main.yml", play.get("vars_files", []), sorted(used))


class JinjaEscapes(unittest.TestCase):
    """Fill run 52076487657: in a plain YAML scalar, Jinja reads '\\1' as an escape, not a backreference."""

    def test_no_single_backslash_backreference_in_playbooks(self):
        for path in [ROOT / "playbooks/cache-proof.yml", PLAYBOOK]:
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if "regex_search" in line:
                    with self.subTest(file=path.name, line=number):
                        self.assertNotIn("'\\1'", line)
