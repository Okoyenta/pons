"""roles/sites, playbooks/sites.yml and the sites workflow (spec 009, contracts/server.md): the files as Ansible renders
them, and the order of the steps. tests/test_sites_role.py runs the role itself."""

import re
import sys
import unittest
from pathlib import Path

import jinja2
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import json

import sites

ROLE = ROOT / "roles/sites"
PLAYBOOK = ROOT / "playbooks/sites.yml"
DRILLS = ROOT / "playbooks/sites-drill.yml"
WORKFLOW = ROOT / ".github/workflows/sites.yml"
PREPARE = ROOT / ".github/workflows/site-prepare.yml"
REHEARSALS = sorted((ROOT / "tests/data").glob("sites-uat*.yml"))


def render(template, site, slot="a"):
    environment = jinja2.Environment(
        loader=jinja2.FileSystemLoader(ROLE / "templates"),
        trim_blocks=True,
        undefined=jinja2.StrictUndefined,
        keep_trailing_newline=True,
    )
    environment.filters["to_json"] = json.dumps
    return environment.get_template(template).render(sites_site=site, sites_slot=slot)


def tasks(name):
    return yaml.safe_load((ROLE / "tasks" / name).read_text(encoding="utf-8"))


def names(name):
    return [task["name"] for task in tasks(name)]


class Files(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = {s["name"]: s for s in sites.plan(ROOT, "tests/data/sites-uat-update.yml")["programs"]}
        cls.web, cls.bin = cls.plan["uat-web"], cls.plan["uat-bin"]

    def service(self, site, slot="a"):
        compose = yaml.safe_load(render("compose.yml.j2", site, slot))
        self.assertEqual(list(compose["services"]), [slot])
        return compose, compose["services"][slot]

    def test_every_rehearsal_file_is_valid(self):
        self.assertEqual(len(REHEARSALS), 5)
        for path in REHEARSALS:
            with self.subTest(file=path.name):
                self.assertEqual(sites.sites_faults(ROOT, f"tests/data/{path.name}")[0], [])

    def test_the_container(self):
        compose, service = self.service(self.web, "b")
        self.assertEqual(compose["name"], "site-uat-web")
        self.assertRegex(service["image"], r"^docker\.io/library/nginx@sha256:[0-9a-f]{64}$")
        self.assertEqual(service["ports"], ["127.0.0.1:21001:80"])
        self.assertEqual(service["restart"], "unless-stopped")
        self.assertEqual(service["labels"], {"pons.site": "uat-web", "pons.config": self.web["config"]})
        network = compose["networks"]["default"]
        self.assertEqual((network["name"], network["enable_ipv6"]), ("site-uat-web", False))
        self.assertEqual(network["driver_opts"], {"com.docker.network.bridge.name": "site-0"})

    def test_the_route_of_a_static_site(self):
        site = {"name": "docs", "host": "docs.mybrand.com", "published": "0a1b2c3d.site-docs.pages.dev"}
        text = render("site.caddy.j2", site)
        self.assertIn("http://docs.mybrand.com {\n\tbind 127.0.0.1\n", text)
        self.assertIn("\theader X-Pons-Site docs\n", text)
        self.assertIn("\treverse_proxy https://0a1b2c3d.site-docs.pages.dev {\n", text)
        self.assertIn("header_up Host 0a1b2c3d.site-docs.pages.dev\n", text)
        for gone in ("up -Cf-*", "up -X-Forwarded-*", "up -Cookie", "down -X-Robots-Tag", "down -Set-Cookie"):
            self.assertIn(f"\t\theader_{gone}\n", text)
        self.assertIn(r"^https://0a1b2c3d\.site-docs\.pages\.dev(.*)$ https://docs.mybrand.com$1", text)
        self.assertNotIn("127.0.0.1:", text)

    def test_limits_and_rights(self):
        _, service = self.service(self.web)
        self.assertEqual((service["mem_limit"], service["memswap_limit"]), ("64m", "64m"))
        self.assertEqual((service["cpus"], service["cpu_shares"], service["pids_limit"]), (0.5, 128, 256))
        self.assertIs(service["read_only"], True)
        self.assertEqual([entry.split(":")[0] for entry in service["tmpfs"]], ["/tmp", "/run", "/var/cache/nginx"])
        self.assertTrue(all("size=64m" in entry for entry in service["tmpfs"]))
        self.assertEqual(service["cap_drop"], ["ALL"])
        self.assertEqual(service["cap_add"], ["CHOWN", "NET_BIND_SERVICE", "SETGID", "SETUID"])
        self.assertEqual(service["security_opt"], ["no-new-privileges:true"])

    def test_what_a_container_never_gets(self):
        for site in self.plan.values():
            compose, service = self.service(site)
            for key in ("volumes", "privileged", "network_mode", "networks", "devices", "env_file", "pid", "ipc"):
                self.assertNotIn(key, service)
            self.assertNotIn("volumes", compose)
            self.assertNotIn("docker.sock", render("compose.yml.j2", site))

    def test_settings_reach_the_program_unchanged(self):
        _, service = self.service(self.bin)
        # Compose reads $$ as one $.
        self.assertEqual(service["environment"], {"MAX_BODY_SIZE": "300000000", "NOTE": 'costs $$5 "or" more'})
        self.assertNotIn("environment", self.service(self.web)[1])

    def test_the_route(self):
        text = render("site.caddy.j2", self.bin, "b")
        self.assertIn("http://uat-bin.appliedintelligent.com {\n\tbind 127.0.0.1\n", text)
        self.assertIn("\theader X-Pons-Site uat-bin\n", text)
        self.assertIn("\treverse_proxy 127.0.0.1:21003\n", text)

    def test_the_expected_container(self):
        line = render("expected.prom.j2", self.bin, "b").splitlines()[-1]
        self.assertEqual(line, 'pons_expected_container{project="site-uat-bin",service="b"} 1')


class Order(unittest.TestCase):
    def test_the_new_version_answers_before_it_gets_the_route(self):
        steps = tasks("site.yml")
        block = next(task for task in steps if "block" in task)
        self.assertEqual(
            [task.get("ansible.builtin.include_tasks") for task in block["block"][1:4]],
            ["start.yml", "route.yml", "smoke.yml"],
        )
        self.assertEqual(block["rescue"][1]["ansible.builtin.include_tasks"], "back.yml")
        # Stopping the old slot is in finish.yml, after the block.
        self.assertEqual(steps[-1]["ansible.builtin.include_tasks"], "finish.yml")
        self.assertEqual(steps[-1]["when"], "sites_well")

    def test_a_new_health_page_is_asked_before_the_route_and_the_watch_change(self):
        # Alone it starts no new container: on 2026-12-31 a page that always answers 500 was deployed as a success.
        block = next(task for task in tasks("site.yml") if "block" in task)["block"]
        self.assertEqual(block[0]["ansible.builtin.include_tasks"], "page.yml")
        self.assertEqual(tasks("start.yml")[-1]["block"][-1]["ansible.builtin.include_tasks"], "page.yml")

    def test_a_static_site_is_asked_before_its_route_changes(self):
        block = next(task for task in tasks("pages.yml") if "block" in task)
        self.assertIn("ansible.builtin.uri", block["block"][0])
        self.assertEqual(
            [task.get("ansible.builtin.include_tasks") for task in block["block"][2:]], ["route.yml", "smoke.yml"]
        )
        self.assertEqual(block["rescue"][-1]["ansible.builtin.include_tasks"], "route-back.yml")

    def test_what_a_program_left_goes_after_the_static_route_is_there(self):
        order = names("main.yml")
        self.assertLess(
            order.index("Set up each static site"), order.index("Remove what static sites left behind as programs")
        )

    def test_memory_is_checked_before_anything_starts(self):
        self.assertEqual(names("start.yml")[1], "Refuse without enough free memory for {{ sites_site.name }}")

    def test_a_route_is_checked_before_the_proxy_reads_it(self):
        block = tasks("route.yml")[0]
        done = [task["name"] for task in block["block"]]
        self.assertLess(done.index("Check the proxy's whole configuration"), len(done) - 1)
        self.assertIn("Reload the proxy", done[-1])
        self.assertIn("Put back the old route", block["rescue"][0]["name"])

    def test_removal_ends_the_watch_then_the_route_then_the_container(self):
        steps = names("remove.yml")
        order = [
            "Stop watching the sites that go",
            "Remove the routes of the sites that go",
            "Reload the proxy without them",
            "Stop and remove their containers",
            "Remove their networks",
            "Remove their images",
            "Remove their folders",
        ]
        self.assertEqual([step for step in steps if step in order], order)

    def test_removal_looks_at_sites_only(self):
        looked = tasks("remove.yml")[0]["loop"]
        self.assertEqual([entry["pattern"] for entry in looked], ["*", "site-*.caddy"])
        self.assertEqual(looked[0]["path"], "{{ sites_folder }}")
        for task in tasks("remove.yml"):
            for module in ("community.docker.docker_container", "community.docker.docker_network"):
                if module in task:
                    self.assertTrue(task[module]["name"].startswith("site-{{ item"), task["name"])

    def test_nothing_starts_without_the_firewall(self):
        main = names("main.yml")
        self.assertLess(
            main.index("Stop if the server base is not ready for hosted sites"), main.index("Set up each site")
        )
        ready = next(task for task in tasks("main.yml") if "Stop if the server base" in task["name"])
        pattern = re.search(r"search\('(.*)'\)", ready["ansible.builtin.assert"]["that"][1]).group(1)
        rules = (ROOT / "roles/firewall/templates/firewall.nft.j2").read_text(encoding="utf-8")
        # As the kernel prints it back: the same line.
        self.assertRegex(rules, pattern)


class Playbook(unittest.TestCase):
    def setUp(self):
        self.plays = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))

    def test_the_server_list_first_and_every_failure_stops(self):
        self.assertEqual(self.plays[0]["ansible.builtin.import_playbook"], "expected-servers.yml")
        for play in self.plays[1:]:
            self.assertIs(play["any_errors_fatal"], True)
        self.assertEqual(self.plays[-1]["hosts"], "{{ 'role_uat' if target | default('') == 'uat' else 'role_app' }}")

    def test_only_uat_reads_another_file(self):
        rules = self.plays[1]["tasks"][0]["ansible.builtin.assert"]["that"]
        self.assertEqual(rules[0], "target in ['staging', 'uat']")
        self.assertEqual(rules[1], "target == 'uat' or sites_file is not defined")
        pattern = re.search(r"match\('(.*)'\)", rules[2]).group(1)
        for path in REHEARSALS:
            self.assertRegex(f"tests/data/{path.name}", pattern)
        for other in ("environments/prod/sites.yml", "tests/data/../../x.yml", "/etc/passwd"):
            self.assertNotRegex(other, pattern)


class Drills(unittest.TestCase):
    def setUp(self):
        self.plays = yaml.safe_load(DRILLS.read_text(encoding="utf-8"))
        self.tasks = self.plays[2]["tasks"]

    def test_the_server_list_first_and_every_failure_stops(self):
        self.assertEqual(self.plays[0]["ansible.builtin.import_playbook"], "expected-servers.yml")
        for play in self.plays[1:]:
            self.assertIs(play["any_errors_fatal"], True)

    def test_the_servers_are_asked_for_their_addresses(self):
        # The copied ones were stale: every "cannot reach" would have passed, had there been no control.
        self.assertEqual(self.plays[1]["hosts"], "role_workers")
        self.assertIs(self.plays[1]["gather_facts"], True)
        self.assertNotIn("{{ prod_private_addresses", DRILLS.read_text(encoding="utf-8"))

    def test_the_workflow_offers_the_playbook_s_drills(self):
        workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
        offered = workflow[True]["workflow_dispatch"]["inputs"]["drill"]["options"]
        rules = self.tasks[0]["ansible.builtin.assert"]["that"]
        self.assertEqual(rules[0], "target == 'staging'")
        self.assertEqual(rules[1], f"drill in {offered[1:]}")
        self.assertEqual(offered[0], "none")

    def test_only_the_stand_in_is_broken(self):
        self.assertEqual(self.plays[2]["vars"]["drill_site"], "stand-in")
        self.assertIn("drill_site in drill_sites", self.tasks[3]["ansible.builtin.assert"]["that"])
        text = DRILLS.read_text(encoding="utf-8")
        for command in re.findall(r"docker (?:pause|unpause) (.*?)(?: &&|\n)", text):
            self.assertEqual(command, "{{ drill_sites[drill_site] }}")
        self.assertNotRegex(text, r"docker (rm|stop|kill|restart|exec)")

    def test_every_name_it_reads_exists(self):
        # A syntax check does not see an unknown name; the first connections drill stopped on one.
        known = set(self.plays[2]["vars"]) | {"groups", "target", "drill", "item"}
        known |= set(yaml.safe_load((ROOT / "inventory/group_vars/all.yml").read_text(encoding="utf-8")))

        def walk(task):
            known.update(name for name in [task.get("register")] if name)
            known.update(task.get("ansible.builtin.set_fact", {}))
            for inner in task.get("block", []) + task.get("always", []):
                walk(inner)

        for task in self.tasks:
            walk(task)
        environment = jinja2.Environment()
        text = re.sub(r"{% raw %}.*?{% endraw %}", "", DRILLS.read_text(encoding="utf-8"))
        for expression in re.findall(r"{{(.*?)}}", text, re.DOTALL):
            names = set(re.findall(r"(?<![.\w'\"])[a-z]\w*(?=[.\[ )]|$)", re.sub(r"'[^']*'", "", expression)))
            ours = ("drill_", "prod_", "server_", "cache_", "monitoring_", "mysql_")
            named = {name for name in names if name.startswith(ours)}
            with self.subTest(expression=expression.strip()):
                environment.parse("{{" + expression + "}}")
                self.assertLessEqual(named, known)

    def test_a_paused_site_answers_again_whatever_happens(self):
        block = next(task for task in self.tasks if task["name"] == "Make the stand-in unhealthy")
        # The server's own reminder is set before the pause, and the run lets it answer after a failure too.
        self.assertIn("--on-active=20min", block["block"][0]["ansible.builtin.command"]["argv"])
        self.assertIn("docker pause", block["block"][1]["ansible.builtin.shell"]["cmd"])
        self.assertIn("docker unpause", block["always"][0]["ansible.builtin.shell"]["cmd"])


class Workflows(unittest.TestCase):
    def test_a_merge_of_the_sites_file_deploys_main(self):
        workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
        push = workflow[True]["push"]
        self.assertEqual((push["branches"], push["paths"]), (["main"], [sites.SITES_FILE]))
        job = workflow["jobs"]["sites"]
        self.assertEqual(job["environment"], "staging")
        self.assertIn("github.ref == 'refs/heads/main'", job["if"])
        self.assertEqual(job["steps"][0]["with"]["ref"], "main")

    def test_uploads_are_deleted_only_after_a_merge_was_deployed(self):
        job = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["delete-uploads"]
        self.assertEqual((job["needs"], job["environment"]), ("sites", "sites"))
        self.assertIn("github.event_name == 'push'", job["if"])
        self.assertNotIn("${{", job["steps"][-1]["run"])

    def test_a_drill_never_deploys_and_a_deploy_never_drills(self):
        jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
        self.assertEqual(set(jobs), {"sites", "delete-uploads", "drill"})
        self.assertTrue(jobs["sites"]["if"].endswith("(inputs.drill || 'none') == 'none'"))
        self.assertTrue(jobs["drill"]["if"].endswith("(inputs.drill || 'none') != 'none'"))
        self.assertNotIn("playbooks/sites.yml", str(jobs["drill"]))
        self.assertNotIn("${{", jobs["drill"]["steps"][-1]["run"])

    def test_it_opens_no_app_secret(self):
        for path in (WORKFLOW, PLAYBOOK, DRILLS):
            self.assertNotIn("SOPS_AGE_KEY", path.read_text(encoding="utf-8"))
        self.assertNotIn("sops", PLAYBOOK.read_text(encoding="utf-8"))

    def test_preparing_holds_no_credential_and_inputs_are_never_code(self):
        jobs = yaml.safe_load(PREPARE.read_text(encoding="utf-8"))["jobs"]
        for name, job in jobs.items():
            self.assertIs(job["steps"][0]["with"]["persist-credentials"], False)
            for step in job["steps"]:
                self.assertNotIn("${{", step.get("run", ""))
            # Only the job that may write nothing holds the one credential, and reads nothing foreign with it.
            self.assertEqual("${{ secrets." in str(job), name == "ask-fabrica")
        steps = jobs["prepare"]["steps"]
        # The token is in the step that pushes, not in the one that reads what others wrote.
        self.assertEqual(["GH_TOKEN" in (step.get("env") or {}) for step in steps[2:]], [False, True])


class LostRequests(unittest.TestCase):
    """playbooks/uat-sites.yml: what SC-013 allows while a route changes, and nothing more."""

    def test_only_one_unanswered_request(self):
        play = yaml.safe_load((ROOT / "playbooks/uat-sites.yml").read_text(encoding="utf-8"))[-1]
        block = next(task for task in play["tasks"] if task.get("when") == "step == 'watched'")["block"]
        check = next(task for task in block if "ansible.builtin.assert" in task)
        environment = jinja2.Environment(undefined=jinja2.StrictUndefined)
        environment.tests["search"] = lambda text, form: bool(re.search(form, text))
        environment.tests["match"] = lambda text, form: bool(re.match(form, text))
        environment.filters["split"] = lambda text, mark: text.split(mark)

        def passes(*lines):
            known = {"uat_answers": {"stdout_lines": list(lines)}}
            for name, value in check["vars"].items():
                known[name] = environment.compile_expression(value.strip("{} "))(**known)
            conditions = check["ansible.builtin.assert"]["that"]
            return all(environment.compile_expression(condition)(**known) for condition in conditions)

        good = ("   3873 bin 200", "   3874 web 200")
        self.assertTrue(passes(*good))
        for lost, allowed in (
            (["      1 bin 000-52"], True),
            (["      1 web 000-56"], True),
            (["      2 bin 000-52"], False),
            (["      1 bin 000-52", "      1 web 000-56"], False),
            (["      1 bin 502"], False),
            (["      1 bin 000-28"], False),
            (["      1 bin 000-7"], False),
        ):
            with self.subTest(lost=lost):
                self.assertEqual(passes(*lost, *good), allowed)
        self.assertFalse(passes(good[0]))
        self.assertFalse(passes(good[0], "     12 web 200"))


if __name__ == "__main__":
    unittest.main()
