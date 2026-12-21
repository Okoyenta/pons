"""Every job that reaches a server waits in that server's queue, and cannot write to GitHub. Later workflows are
held to it too."""

import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
# The scripts that log in to a server, directly or through another one.
REACHES_SERVERS = ("run-playbook.sh", "compare.sh", "uat-test.sh")
PRODUCTION = {"staging", "prod", "shared"}
CHOSEN = (
    'servers-${{ contains(fromJSON(\'["staging", "prod", "shared"]\'), inputs.target) && \'prod\' || inputs.target }}'
)


def workflows():
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        yield path.name, yaml.safe_load(path.read_text(encoding="utf-8"))


def jobs():
    for file, workflow in workflows():
        for name, job in workflow["jobs"].items():
            yield file, name, job, job.get("permissions", workflow.get("permissions"))


def target_options(workflow):
    """The choices of a workflow's `target` input, or None."""
    # PyYAML reads the key `on` as True.
    trigger = workflow.get(True, workflow.get("on")) or {}
    dispatch = (trigger.get("workflow_dispatch") or {}) if isinstance(trigger, dict) else {}
    return set((dispatch.get("inputs") or {}).get("target", {}).get("options", [])) or None


def reaches_a_server(job):
    return any(script in step.get("run", "") for step in job.get("steps", []) for script in REACHES_SERVERS)


def expected_group(environment, options=None):
    if environment == "${{ inputs.target }}":
        # A workflow whose targets all live on production's servers has one queue for all of them.
        return "servers-prod" if options and options <= PRODUCTION else CHOSEN
    return "servers-prod" if environment in PRODUCTION else f"servers-{environment}"


class WorkflowQueues(unittest.TestCase):
    def test_every_run_on_a_server_is_queued(self):
        found = 0
        for file, workflow in workflows():
            for name, job in workflow["jobs"].items():
                if not reaches_a_server(job):
                    continue
                found += 1
                group = expected_group(job["environment"], target_options(workflow))
                with self.subTest(workflow=file, job=name):
                    self.assertEqual(
                        job.get("concurrency"), {"group": group, "cancel-in-progress": False, "queue": "max"}
                    )
        self.assertGreater(found, 0)

    def test_a_failure_is_not_lost_in_a_pipe(self):
        # GitHub's default shell takes the exit code of a pipe's last command only.
        for workflow, name, job, _ in jobs():
            for step in job.get("steps", []):
                command = step.get("run", "").replace("||", "")
                if any(script in command for script in REACHES_SERVERS) and "|" in command:
                    with self.subTest(workflow=workflow, job=name):
                        self.assertIn("set -o pipefail", command)

    def test_every_script_that_reaches_a_server_is_known(self):
        callers = {
            path.name
            for path in (ROOT / "scripts").glob("*.sh")
            if any(f"scripts/{script}" in path.read_text(encoding="utf-8") for script in REACHES_SERVERS)
        }
        self.assertLessEqual(callers, set(REACHES_SERVERS))

    def test_no_job_holds_credentials_and_may_write(self):
        for workflow, name, job, permissions in jobs():
            with self.subTest(workflow=workflow, job=name):
                self.assertIsInstance(permissions, dict, "say what the job's token may do")
                # A secret is `${{ secrets.NAME }}`; a path such as scripts/check_secrets.py is not one.
                if "environment" in job or "${{ secrets." in str(job):
                    self.assertNotIn("write", permissions.values())

    def test_targets_agree_with_the_inventory(self):
        targets = yaml.safe_load((ROOT / "inventory/group_vars/all.yml").read_text(encoding="utf-8"))["targets"]
        self.assertEqual({t for t, servers in targets.items() if servers == "prod"}, PRODUCTION)


if __name__ == "__main__":
    unittest.main()
