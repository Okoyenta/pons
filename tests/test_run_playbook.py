"""scripts/run-playbook.sh with stand-ins for Ansible and the token reader."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
SECRETS = {"OCI_PRIVATE_KEY": "made-up-cloud-key", "SSH_PRIVATE_KEY": "made-up-login-key\r"}
SETTINGS = {name: name.lower() for name in ("OCI_USER_OCID", "OCI_FINGERPRINT", "OCI_TENANCY_OCID", "OCI_REGION")}
ANSIBLE = """#!/usr/bin/env bash
echo "arguments: $*"
echo "modes: $(stat -c %a "$PONS_SSH_KEY_FILE" "$OCI_CONFIG_FILE" "$(dirname "$OCI_CONFIG_FILE")" | tr '\\n' ' ')"
[[ "$(cat "$PONS_SSH_KEY_FILE")" == made-up-login-key ]] && echo "login key ready"
[[ "$TUNNEL_SERVICE_TOKEN_ID/$TUNNEL_SERVICE_TOKEN_SECRET" == the-id/the-secret ]] && echo "token ready"
env | grep -c '_PRIVATE_KEY=' | sed 's/^/keys in the environment: /'
exit "${ANSIBLE_RESULT:-0}"
"""


@unittest.skipIf(sys.platform == "win32", "needs Linux file modes")
class RunPlaybook(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in ("scripts", "bin", "temp", "inventory/group_vars"):
            (self.root / name).mkdir(parents=True)
        for name in ("run-playbook.sh", "targets.py"):
            shutil.copy(SCRIPTS / name, self.root / "scripts")
        shutil.copy(SCRIPTS.parent / "inventory/group_vars/all.yml", self.root / "inventory/group_vars")
        (self.root / "scripts/read_access_token.py").write_text(
            "import sys\nopen(sys.argv[2], 'w').write('the-id\\nthe-secret\\n')\n"
        )
        (self.root / "play.yml").write_text("[]\n")
        (self.root / "bin/ansible-playbook").write_text(ANSIBLE)
        (self.root / "bin/ansible-playbook").chmod(0o755)

    def run_script(self, *arguments, leave_out=(), **extra):
        environment = {
            "PATH": f"{self.root}/bin:{os.environ['PATH']}",
            "HOME": str(self.root),
            "RUNNER_TEMP": str(self.root / "temp"),
            **SETTINGS,
            **SECRETS,
            **extra,
        }
        for name in leave_out:
            del environment[name]
        result = subprocess.run(
            [str(self.root / "scripts/run-playbook.sh"), *arguments], capture_output=True, text=True, env=environment
        )
        output = result.stdout + result.stderr
        for secret in ("made-up-cloud-key", "made-up-login-key", "the-secret"):
            self.assertNotIn(secret, output)
        self.assertEqual(list((self.root / "temp").iterdir()), [], "files were left behind")
        return result.returncode, output

    def test_run(self):
        code, output = self.run_script("shared", "play.yml")
        self.assertEqual(code, 0, output)
        self.assertIn("arguments: --inventory inventory/prod.oci.yml --extra-vars target=shared play.yml", output)
        self.assertIn("modes: 600 600 700", output)
        self.assertIn("login key ready", output)
        self.assertIn("token ready", output)
        self.assertIn("keys in the environment: 0", output)

    def test_options_are_passed_on(self):
        code, output = self.run_script("uat", "play.yml", "--check", "--extra-vars", "reboot=true")
        self.assertEqual(code, 0, output)
        self.assertIn("target=uat --check --extra-vars reboot=true play.yml", output)

    def test_any_failed_playbook_is_exit_1(self):
        # Ansible's own codes, such as 2 and 4, would look like wrong usage to a caller.
        for result in ("1", "2", "4"):
            self.assertEqual(self.run_script("dev", "play.yml", ANSIBLE_RESULT=result)[0], 1)

    def test_token_cannot_be_read(self):
        (self.root / "scripts/read_access_token.py").write_text("raise SystemExit(1)\n")
        code, output = self.run_script("dev", "play.yml")
        self.assertEqual(code, 1)
        self.assertNotIn("arguments:", output)

    def test_wrong_usage(self):
        self.assertEqual(self.run_script("nowhere", "play.yml")[0], 2)
        self.assertEqual(self.run_script("dev")[0], 2)
        self.assertEqual(self.run_script("dev", "missing.yml")[0], 2)
        code, output = self.run_script("dev", "play.yml", leave_out=("SSH_PRIVATE_KEY",))
        self.assertEqual(code, 2)
        self.assertIn("SSH_PRIVATE_KEY is missing", output)


if __name__ == "__main__":
    unittest.main()
