"""Every job that reaches a server waits in that server's queue. Later workflows are held to it too."""

import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PRODUCTION = {"staging", "prod", "shared"}
CHOSEN = (
    "servers-${{ contains(fromJSON('[\"staging\", \"prod\", \"shared\"]'), inputs.target)"
    " && 'prod' || inputs.target }}"
)


def expected_group(environment):
    if environment == "${{ inputs.target }}":
        return CHOSEN
    return "servers-prod" if environment in PRODUCTION else f"servers-{environment}"


class WorkflowQueues(unittest.TestCase):
    def test_every_run_on_a_server_is_queued(self):
        found = 0
        for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
            for name, job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].items():
                if not any("run-playbook.sh" in step.get("run", "") for step in job.get("steps", [])):
                    continue
                found += 1
                with self.subTest(workflow=path.name, job=name):
                    self.assertEqual(
                        job.get("concurrency"),
                        {"group": expected_group(job["environment"]), "cancel-in-progress": False, "queue": "max"},
                    )
        self.assertGreater(found, 0)

    def test_targets_agree_with_the_inventory(self):
        targets = yaml.safe_load((ROOT / "inventory/group_vars/all.yml").read_text(encoding="utf-8"))["targets"]
        self.assertEqual({t for t, servers in targets.items() if servers == "prod"}, PRODUCTION)


if __name__ == "__main__":
    unittest.main()
