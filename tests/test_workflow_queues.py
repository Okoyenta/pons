"""Every job that reaches a server waits in that server's queue, unless it may wait for the owner's approval, and
cannot write to GitHub. Every such job also holds the run lock no longer than it said (spec 006, research.md R1).
Later workflows are held to it too."""

import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
# The scripts that log in to a server, directly or through another one.
REACHES_SERVERS = ("run-playbook.sh", "compare.sh", "uat-test.sh")
PRODUCTION = {"staging", "prod", "shared"}
# Environments whose jobs wait for the owner's approval (docs/github-settings.md).
APPROVED = {"prod", "shared"}
# scripts/run_lock.py: how long a job holds the run lock unless it says otherwise, and the margin it adds.
LOCK_HOLD = 3900
LOCK_MARGIN = 300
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


def may_wait_for_approval(environment, options=None):
    if environment == "${{ inputs.target }}":
        return bool(options and options & APPROVED)
    return environment in APPROVED


def expected_group(environment, options=None):
    if environment == "${{ inputs.target }}":
        # A workflow whose targets all live on production's servers has one queue for all of them.
        return "servers-prod" if options and options <= PRODUCTION else CHOSEN
    return "servers-prod" if environment in PRODUCTION else f"servers-{environment}"


class WorkflowQueues(unittest.TestCase):
    def test_every_run_on_a_server_is_queued_unless_it_may_wait_for_approval(self):
        found = waiting = 0
        for file, workflow in workflows():
            for name, job in workflow["jobs"].items():
                if not reaches_a_server(job):
                    continue
                found += 1
                with self.subTest(workflow=file, job=name):
                    if may_wait_for_approval(job["environment"], target_options(workflow)):
                        # A job waiting for approval holds its place in a queue (spec 001, research.md V3), so it
                        # stays out of every queue and the run lock keeps it apart instead.
                        waiting += 1
                        self.assertNotIn("concurrency", job)
                        continue
                    group = expected_group(job["environment"], target_options(workflow))
                    self.assertEqual(
                        job.get("concurrency"), {"group": group, "cancel-in-progress": False, "queue": "max"}
                    )
        self.assertGreater(found, 0)
        self.assertGreater(waiting, 0)

    def test_no_job_holds_the_run_lock_longer_than_it_says(self):
        for file, workflow in workflows():
            for name, job in workflow["jobs"].items():
                if not reaches_a_server(job):
                    continue
                with self.subTest(workflow=file, job=name):
                    minutes = job.get("timeout-minutes")
                    self.assertIsInstance(minutes, int, "a job that holds the run lock needs a timeout")
                    hold = int((job.get("env") or {}).get("PONS_RUN_LOCK_HOLD", LOCK_HOLD))
                    self.assertGreaterEqual(hold, minutes * 60 + LOCK_MARGIN)
                    for step in job.get("steps", []):
                        # Set for the whole job only, so that no step holds the lock under another limit.
                        self.assertNotIn("PONS_RUN_LOCK_HOLD", step.get("env") or {})

    def test_every_job_that_waits_for_the_lock_knows_its_own_timeout(self):
        # scripts/run_lock.py waits at most half of the job's time left, read from what the setup action notes.
        for file, workflow in workflows():
            for name, job in workflow["jobs"].items():
                if not reaches_a_server(job):
                    continue
                with self.subTest(workflow=file, job=name):
                    setups = [step for step in job["steps"] if step.get("uses") == "./.github/actions/setup"]
                    self.assertEqual(len(setups), 1)
                    self.assertEqual(setups[0]["with"].get("timeout-minutes"), job["timeout-minutes"])
                    first_server_step = next(
                        index
                        for index, step in enumerate(job["steps"])
                        if any(script in step.get("run", "") for script in REACHES_SERVERS)
                    )
                    self.assertLess(job["steps"].index(setups[0]), first_server_step)

    def test_the_lock_is_taken_before_the_playbook_and_released_on_every_exit(self):
        script = (ROOT / "scripts/run-playbook.sh").read_text(encoding="utf-8")
        take = script.index("scripts/run_lock.py take")
        self.assertLess(take, script.index("\nansible-playbook"))
        self.assertLess(script.index("read_access_token.py"), take)
        self.assertRegex(script, r"trap '[^']*scripts/run_lock.py release[^']*rm -rf")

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
