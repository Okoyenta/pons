"""roles/apps and playbooks/deploy.yml (spec 006, research.md R4 to R7, data-model.md): the plan, the files the deploy
writes, the order of its steps and the separation of staging and prod. No real server: scripts/apps_plan.py on a
sample configuration, and the role's templates rendered as Ansible renders them."""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import jinja2
import yaml

ROOT = Path(__file__).resolve().parent.parent
ROLE = ROOT / "roles/apps"
PLAYBOOK = ROOT / "playbooks/deploy.yml"
WORKFLOW = ROOT / ".github/workflows/deploy.yml"
sys.path.insert(0, str(ROOT / "scripts"))
import apps_plan
import versions

DIGEST = "sha256:" + "4" * 64
HOST = "ocir.example.invalid"
SECRET = "made-up-secret-value"


def config(environment, host_port, apps=("pons-test",)):
    result = {"apps": {}}
    for app in apps:
        result["apps"][app] = {
            "database": "ponstest",
            "migrate": {"image": app, "command": ["migrate"]},
            "settings": {"LOG_LEVEL": "debug", "FEATURE_X": "on"},
            "secrets": ["API_TOKEN"],
            "containers": {
                "api": {
                    "image": app,
                    "server": "app",
                    "port": 3000,
                    "host_port": host_port,
                    "memory": "64m",
                    "metrics_port": 3000,
                },
                "worker": {
                    "image": app,
                    "server": "workers",
                    "command": ["worker"],
                    "memory": "64m",
                    "health": ["/app/healthcheck"],
                    "metrics_port": 3001,
                    "wait": 120,
                },
            },
        }
        host_port += 1
    return result


def repository(apps=("pons-test",)):
    root = Path(tempfile.mkdtemp())

    def write(name, data):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    write(
        "inventory/group_vars/all.yml",
        {"registry_host": HOST, "registry_repositories": list(apps)},
    )
    write("environments/products.yml", {"products": ["ponstest"]})
    write("environments/release.yml", {"bot": None, "file": "environments/staging/versions.yml"})
    for environment, port in (("staging", 18100), ("prod", 18000)):
        write(
            f"environments/{environment}/versions.yml",
            {"images": {app: {"version": "1", "digest": DIGEST} for app in apps}},
        )
        write(f"environments/{environment}/config.yml", config(environment, port, apps))
    return root


def environment():
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(ROLE / "templates"), trim_blocks=True, undefined=jinja2.StrictUndefined
    )
    env.filters["to_json"] = json.dumps
    env.filters["combine"] = lambda a, b: {**a, **b}
    return env


def render(template, plan, server="app", secrets=None, item=None):
    here = [c for c in plan["containers"] if c["server"] == server]
    variables = {
        "apps_plan": plan,
        "apps_server": server,
        "apps_here": here,
        "hostvars": {"localhost": {"apps_secret_env": secrets or {}}},
    }
    if item is not None:
        variables["item"] = item
    return environment().get_template(template).render(variables)


def tasks(name):
    return yaml.safe_load((ROLE / "tasks" / name).read_text(encoding="utf-8"))


class Plan(unittest.TestCase):
    def setUp(self):
        self.root = repository()
        self.staging = apps_plan.plan(self.root, "staging")
        self.prod = apps_plan.plan(self.root, "prod")

    def test_project_network_and_folder(self):
        self.assertEqual(
            (self.staging["project"], self.staging["network"], self.staging["folder"]),
            ("ai-staging", "ai-staging", "/srv/pons/ai-staging"),
        )
        self.assertEqual(self.prod["project"], "ai-prod")

    def test_containers_are_named_after_app_and_role(self):
        self.assertEqual(
            [(c["service"], c["server"]) for c in self.staging["containers"]],
            [("pons-test-api", "app"), ("pons-test-worker", "workers")],
        )

    def test_images_run_by_digest(self):
        for container in self.staging["containers"]:
            self.assertEqual((container["image"], container["digest"]), ("pons-test", DIGEST))
        self.assertEqual(self.staging["registry_host"], HOST)
        self.assertEqual(self.staging["images"], [f"pons-test@{DIGEST}"])

    def test_the_plan_never_holds_the_registry_path(self):
        # The namespace comes from pons-registry-fetch at run time, never from the repository.
        self.assertNotIn("fabrica/", json.dumps(self.staging))
        self.assertNotIn("reference", json.dumps(self.staging))

    def test_plain_environment(self):
        api, worker = self.staging["containers"]
        self.assertEqual(api["env"], {"APP_ENV": "staging", "FEATURE_X": "on", "LOG_LEVEL": "debug", "PORT": "3000"})
        self.assertEqual(worker["env"]["PORT"], "3001")
        self.assertEqual(api["wait"], 300)
        self.assertEqual(worker["wait"], 120)

    def test_addresses(self):
        self.assertEqual(
            self.staging["routes"],
            [{"host": "pons-test-api-staging.appliedintelligent.com", "host_port": 18100, "service": "pons-test-api"}],
        )
        self.assertEqual(self.prod["routes"][0]["host"], "pons-test-api.appliedintelligent.com")

    def test_the_migration_runs_where_the_first_container_is(self):
        self.assertEqual(
            self.staging["migrations"],
            [
                {
                    "app": "pons-test",
                    "image": "pons-test",
                    "digest": DIGEST,
                    "command": ["migrate"],
                    "server": "app",
                    "service": "pons-test-api",
                }
            ],
        )

    def test_files_that_are_not_valid_give_no_plan(self):
        (self.root / "environments/staging/config.yml").write_text("apps: {Bad: {}}\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            apps_plan.plan(self.root, "staging")

    def test_empty_files_plan_nothing(self):
        plan = apps_plan.plan(ROOT, "staging")
        self.assertEqual((plan["containers"], plan["migrations"], plan["routes"]), ([], [], []))

    def test_an_image_without_a_registry_host(self):
        settings = self.root / "inventory/group_vars/all.yml"
        settings.write_text(yaml.safe_dump({"registry_repositories": ["pons-test"]}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "registry_host: missing"):
            apps_plan.plan(self.root, "staging")


class Files(unittest.TestCase):
    def setUp(self):
        self.root = repository()
        self.staging = apps_plan.plan(self.root, "staging")

    def compose(self, server):
        return yaml.safe_load(render("compose.yml.j2", self.staging, server))

    def test_compose_file_on_app(self):
        compose = self.compose("app")
        self.assertEqual(compose["name"], "ai-staging")
        self.assertEqual(compose["networks"], {"default": {"name": "ai-staging", "external": True}})
        self.assertEqual(list(compose["services"]), ["pons-test-api"])
        api = compose["services"]["pons-test-api"]
        # The registry's path comes from the folder's .env (APPS_REGISTRY_PREFIX), never from the repository.
        self.assertEqual(api["image"], f"{HOST}/${{APPS_REGISTRY_PREFIX}}pons-test@{DIGEST}")
        self.assertEqual(api["mem_limit"], "64m")
        self.assertEqual(api["ports"], ["127.0.0.1:18100:3000"])
        self.assertEqual(api["env_file"], ["./pons-test-api.env"])
        self.assertEqual(api["labels"]["pons.metrics.port"], "3000")
        self.assertNotIn("healthcheck", api)
        self.assertNotIn("container_name", api)

    def test_compose_file_on_workers(self):
        worker = self.compose("workers")["services"]["pons-test-worker"]
        self.assertEqual(worker["command"], ["worker"])
        self.assertEqual(worker["healthcheck"], {"test": ["CMD", "/app/healthcheck"]})
        self.assertNotIn("ports", worker)

    def test_a_shell_health_check(self):
        self.staging["containers"][1]["health"] = "curl -fs localhost:3001/health"
        worker = self.compose("workers")["services"]["pons-test-worker"]
        self.assertEqual(worker["healthcheck"], {"test": ["CMD-SHELL", "curl -fs localhost:3001/health"]})

    def test_ports_are_on_the_server_itself_only(self):
        for server in ("app", "workers"):
            for service in self.compose(server)["services"].values():
                for port in service.get("ports", []):
                    self.assertTrue(port.startswith("127.0.0.1:"), port)

    def test_no_setting_or_secret_value_in_the_compose_file(self):
        for server in ("app", "workers"):
            text = render("compose.yml.j2", self.staging, server)
            for value in ("debug", "FEATURE_X", "DATABASE_URL", SECRET):
                self.assertNotIn(value, text)

    def test_environment_file(self):
        api = self.staging["containers"][0]
        secrets = {"pons-test-api": {"API_TOKEN": SECRET, "DATABASE_URL": "mysql://u:p@10.10.2.20:3306/d"}}
        lines = render("container.env.j2", self.staging, secrets=secrets, item=api).splitlines()
        self.assertEqual(
            lines,
            [
                f"API_TOKEN={SECRET}",
                "APP_ENV=staging",
                "DATABASE_URL=mysql://u:p@10.10.2.20:3306/d",
                "FEATURE_X=on",
                "LOG_LEVEL=debug",
                "PORT=3000",
            ],
        )

    def test_routes(self):
        text = render("site.caddy.j2", self.staging)
        self.assertIn("http://pons-test-api-staging.appliedintelligent.com {", text)
        self.assertIn("\treverse_proxy 127.0.0.1:18100\n", text)
        self.assertIn("\trespond /metrics* 404\n", text)
        self.assertIn("\tbind 127.0.0.1\n", text)
        self.assertLess(text.index("respond /metrics"), text.index("reverse_proxy"))

    def test_no_routes(self):
        text = render("site.caddy.j2", apps_plan.plan(ROOT, "staging"))
        self.assertNotIn("http://", text)

    def test_expected_containers(self):
        self.assertEqual(
            render("expected.prom.j2", self.staging, "workers").splitlines()[-1],
            'pons_expected_container{project="ai-staging",service="pons-test-worker"} 1',
        )


class Order(unittest.TestCase):
    def test_every_play_stops_everywhere_on_a_failure(self):
        plays = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))
        self.assertEqual(plays[0]["ansible.builtin.import_playbook"], "expected-servers.yml")
        for play in plays[1:]:
            self.assertIs(play["any_errors_fatal"], True, play["name"])
        self.assertEqual(plays[-1]["hosts"], "role_app:role_workers")
        self.assertNotIn("serial", plays[-1])

    def test_the_steps_in_order(self):
        steps = [
            task["ansible.builtin.import_tasks"] for task in tasks("main.yml") if "ansible.builtin.import_tasks" in task
        ]
        self.assertEqual(
            steps,
            ["login.yml", "render.yml", "pull.yml", "migrate.yml", "up.yml", "routes.yml", "smoke.yml", "expected.yml"],
        )

    def test_a_migration_runs_only_for_a_changed_digest_and_records_a_pass(self):
        migrate = {task["name"]: task for task in tasks("migrate.yml")}
        self.assertEqual(
            migrate["Know which apps need their migration"]["when"],
            "(item.content | default('') | b64decode | trim) != item.item.digest",
        )
        run = migrate["Run each changed app's migration"]
        self.assertEqual(run["loop"], "{{ apps_to_migrate }}")
        self.assertIs(run["no_log"], True)
        names = list(migrate)
        self.assertLess(
            names.index("Stop if a migration failed, naming the app (the old version keeps running)"),
            names.index("Record each migration that passed"),
        )

    def test_compose_waits_and_never_pulls(self):
        start = tasks("up.yml")[0]
        up = start["block"][0]["community.docker.docker_compose_v2"]
        self.assertEqual((up["pull"], up["wait"], up["remove_orphans"]), ("never", True, True))
        # A failure names the containers and stops: nothing in the rescue starts, stops or reverts a container.
        self.assertEqual(list(start["rescue"][-1]), ["name", "ansible.builtin.fail"])
        self.assertNotIn("docker_compose", yaml.safe_dump(start["rescue"]))

    def test_secrets_are_never_shown(self):
        for name in ("login.yml", "render.yml", "migrate.yml"):
            for task in tasks(name):
                text = yaml.safe_dump(task)
                if re.search(r"password:|\benv_file:|container\.env\.j2", text):
                    self.assertIs(task.get("no_log"), True, task["name"])
        env_files = next(task for task in tasks("render.yml") if task["name"] == "Each container's environment file")
        self.assertIs(env_files["diff"], False)
        self.assertEqual(env_files["ansible.builtin.template"]["mode"], "0600")
        for task in yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[1]["tasks"]:
            if re.search(
                r"community\.sops\.sops|read_secret\.py|apps_secret_env: |apps_registry: ", yaml.safe_dump(task)
            ):
                with self.subTest(task=task["name"]):
                    self.assertIs(task.get("no_log"), True)


class Separation(unittest.TestCase):
    def test_each_render_names_its_own_environment_only(self):
        root = repository()
        for environment, other in (("staging", "prod"), ("prod", "staging")):
            plan = apps_plan.plan(root, environment)
            for server in ("app", "workers"):
                for template in ("compose.yml.j2", "site.caddy.j2", "expected.prom.j2"):
                    text = render(template, plan, server)
                    with self.subTest(environment=environment, server=server, template=template):
                        self.assertNotIn(f"ai-{other}", text)
                        self.assertNotRegex(text, rf"-api-{other}\.")

    def test_the_cache_settings_only_for_an_app_that_asks(self):
        # Spec 007, contracts/app-settings.md: REDIS_URL and REDIS_PREFIX come from the app's `cache:` login, in this
        # environment's store on workers, only when the app asks; the task holding them is no_log.
        root = repository()
        self.assertEqual({c["cache"] for c in apps_plan.plan(root, "staging")["containers"]}, {None})
        tasks = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[1]["tasks"]
        build = next(t for t in tasks if t["name"] == "Put each container's secret values together")
        text = build["ansible.builtin.set_fact"]["apps_secret_env"]
        self.assertIn("if item.cache else {}", text)
        self.assertIn("'redis://' ~ item.cache ~ ':' ~ apps_cache_passwords[item.cache] | urlencode ~ '@'", text)
        self.assertIn("cache_stores[target].port ~ '/0'", text)
        self.assertIn("'REDIS_PREFIX': item.cache ~ ':'", text)
        opened = next(t for t in tasks if t["name"] == "Open each app's cache password")
        self.assertIs(opened["no_log"], True)
        self.assertIn("not ansible_check_mode", opened["when"])
        self.assertIn("'/secrets/' ~ target ~ '/valkey/'", opened["ansible.builtin.set_fact"]["apps_cache_passwords"])

    def test_the_playbook_opens_only_the_targets_secrets(self):
        text = PLAYBOOK.read_text(encoding="utf-8")
        opened = re.findall(r"'/secrets/' ~ (\w+)", text)
        self.assertTrue(opened)
        self.assertEqual(set(opened), {"target"})
        self.assertNotRegex(text, r"secrets/(staging|prod)/")

    def test_no_template_names_an_environment(self):
        for path in (ROLE / "templates").glob("*.j2"):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"\b(ai-staging|ai-prod)\b", path.name)

    def test_a_second_product_needs_configuration_only(self):
        # FR-003: adding a product is environments/ (and secrets/) only; the role and playbook stay as they are.
        root = repository(apps=("pons-test", "peel"))
        plan = apps_plan.plan(root, "staging")
        self.assertEqual(
            [c["service"] for c in plan["containers"]],
            ["peel-api", "peel-worker", "pons-test-api", "pons-test-worker"],
        )
        text = render("site.caddy.j2", plan)
        self.assertIn("http://peel-api-staging.appliedintelligent.com {", text)
        self.assertEqual(versions.schema_faults(root), [])


class Workflow(unittest.TestCase):
    """contracts/deploy.md "deploy.yml"."""

    def setUp(self):
        self.workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
        self.jobs = self.workflow["jobs"]

    def runs(self, job):
        return "\n".join(step.get("run", "") for step in self.jobs[job]["steps"])

    def test_staging_deploys_when_its_files_change_on_main(self):
        push = self.workflow[True]["push"]
        self.assertEqual(push["branches"], ["main"])
        self.assertEqual(push["paths"], ["environments/staging/**", "secrets/staging/**"])
        self.assertEqual(self.jobs["staging"]["environment"], "staging")
        self.assertEqual(self.jobs["staging"]["steps"][0]["with"]["ref"], "main")

    def test_release_merge_starts_it_with_the_input_it_has(self):
        inputs = self.workflow[True]["workflow_dispatch"]["inputs"]
        self.assertEqual(inputs["environment"]["options"], ["staging", "prod"])
        self.assertIn('"environment=staging"', (ROOT / "scripts/release_merge.py").read_text(encoding="utf-8"))

    def test_every_job_runs_from_main_only(self):
        for name in ("staging", "preview"):
            self.assertIn("github.ref == 'refs/heads/main'", self.jobs[name]["if"])
        self.assertEqual(self.jobs["apply"]["needs"], "preview")

    def test_prod_waits_for_the_owner_outside_the_queue(self):
        apply = self.jobs["apply"]
        self.assertEqual(apply["environment"], "prod")
        self.assertNotIn("concurrency", apply)
        self.assertEqual(self.jobs["preview"]["environment"], "staging")

    def test_apply_deploys_the_previewed_commit_and_refuses_a_later_change(self):
        apply = self.jobs["apply"]
        self.assertEqual(apply["steps"][0]["with"]["ref"], "${{ needs.preview.outputs.commit }}")
        self.assertEqual(self.jobs["preview"]["outputs"]["commit"], "${{ steps.commit.outputs.commit }}")
        runs = self.runs("apply")
        self.assertIn('git diff --quiet "$PREVIEWED" FETCH_HEAD -- environments/prod secrets/prod', runs)
        self.assertLess(runs.index("git diff"), runs.index("run-playbook.sh"))
        for job in ("preview", "apply"):
            self.assertIn("scripts/versions.py --promotion", self.runs(job))

    def test_only_a_deploy_step_holds_an_age_key(self):
        for name, job in self.jobs.items():
            for step in job["steps"]:
                if "SOPS_AGE_KEY" in (step.get("env") or {}):
                    with self.subTest(job=name, step=step["name"]):
                        self.assertNotIn("--check", step["run"])
                        self.assertNotEqual(name, "preview")

    def test_previews_are_checks(self):
        for name in ("staging", "preview"):
            previews = [step for step in self.jobs[name]["steps"] if step.get("name") == "Show what would change"]
            self.assertEqual(len(previews), 1)
            self.assertIn("playbooks/deploy.yml --check --diff", previews[0]["run"])
            self.assertNotIn("SOPS_AGE_KEY", previews[0]["env"])


class ProtectedImages(unittest.TestCase):
    """playbooks/protected-images.yml (research.md R9): it only asks, on app, and a missing image is a difference."""

    def test_it_only_reads(self):
        plays = yaml.safe_load((ROOT / "playbooks/protected-images.yml").read_text(encoding="utf-8"))
        self.assertEqual(plays[0]["ansible.builtin.import_playbook"], "expected-servers.yml")
        self.assertEqual(plays[2]["hosts"], "role_app")
        commands = [task for play in plays[1:] for task in play["tasks"] if "ansible.builtin.command" in task]
        self.assertEqual(len(commands), 4)
        # The products' images, then the hosted sites' (spec 009).
        lists = [task["ansible.builtin.command"]["argv"][1:] for task in commands[:2]]
        self.assertEqual([Path(script).name for script, _ in lists], ["versions.py", "sites.py"])
        self.assertEqual({option for _, option in lists}, {"--protected"})
        for task in commands:
            self.assertEqual((task["changed_when"], task["check_mode"]), (False, False))
        # The registry's path is read from the vault and never shown.
        vault = commands[2]
        self.assertEqual(vault["ansible.builtin.command"]["argv"][-1], "pons-registry-fetch")
        self.assertIs(vault["no_log"], True)
        argv = commands[3]["ansible.builtin.command"]["argv"]
        self.assertEqual(argv[:3], ["docker", "manifest", "inspect"])
        missing = next(task for task in plays[2]["tasks"] if task.get("changed_when") is True)
        self.assertIn("ansible.builtin.debug", missing)
        self.assertIn("rejectattr('rc', '==', 0)", missing["loop"])


class DeployProof(unittest.TestCase):
    """playbooks/deploy-proof.yml (SC-009): reads and probes only, never shows the probe's output."""

    def setUp(self):
        self.plays = yaml.safe_load((ROOT / "playbooks/deploy-proof.yml").read_text(encoding="utf-8"))
        self.tasks = [task for play in self.plays[1:] for task in play["tasks"]]

    def test_it_changes_nothing(self):
        self.assertEqual(self.plays[0]["ansible.builtin.import_playbook"], "expected-servers.yml")
        writers = ("copy", "template", "file", "docker_container", "docker_compose_v2", "lineinfile", "shell")
        for task in self.tasks:
            with self.subTest(task=task["name"]):
                self.assertFalse([key for key in task if key.rsplit(".", 1)[-1] in writers])
                if "ansible.builtin.command" in task:
                    self.assertIs(task["changed_when"], False)
                    self.assertIs(task["check_mode"], False)

    def test_the_probe_runs_in_staging_and_hides_its_output(self):
        probe = next(task for task in self.tasks if task["name"].startswith("Try each"))
        self.assertIs(probe["no_log"], True)
        self.assertIn("'docker', 'exec', proof_staging_id.stdout, 'probe'", probe["ansible.builtin.command"]["argv"])

    def test_controls_and_refusals(self):
        cases = next(task for task in self.tasks if task["name"] == "The cases")["ansible.builtin.set_fact"]
        expected = [case["expected"] for case in cases["proof_cases"]]
        self.assertEqual(expected, ["connected", "connected", "refused", "refused", "refused"])

    def test_the_workflow_runs_it_for_staging_in_the_queue(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8"))
        job = workflow["jobs"]["proof"]
        self.assertEqual((job["needs"], job["environment"]), ("staging", "staging"))
        self.assertEqual(job["concurrency"]["group"], "servers-prod")
        run = job["steps"][-1]["run"]
        self.assertIn("scripts/run-playbook.sh staging playbooks/deploy-proof.yml", run)
        self.assertNotIn("SOPS_AGE_KEY", job["steps"][-1]["env"])


if __name__ == "__main__":
    unittest.main()
