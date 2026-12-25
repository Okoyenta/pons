#!/usr/bin/env python3
"""Take or release the run lock on a target's servers (spec 006, research.md R1).

Jobs that wait for the owner's approval are outside GitHub's queue, so that a forgotten approval holds up nobody. Every
run that reaches a server takes this lock first instead, through scripts/run-playbook.sh: two runs on the same servers
never overlap, whichever way they were started.

usage: scripts/run_lock.py take <target> <inventory>
       scripts/run_lock.py release <target> <inventory>
needs: PONS_RUN_LOCK_TOKEN, this run's own; the connection settings scripts/run-playbook.sh exports
exit:  0 taken or released; 1 not taken (waited too long, or the server could not be reached); 2 wrong usage

The lock lives on the first server of the target's set (app for production's) and is changed by scripts/run-lock.sh.
Waits are checked every PONS_RUN_LOCK_POLL seconds (20), up to PONS_RUN_LOCK_WAIT (3000), and never past half of
the job's time left (PONS_JOB_DEADLINE, written by .github/actions/setup from the job's timeout): a job that waited
longer could be cut off by its own timeout in the middle of its work. The holder says how long it
may hold the lock, PONS_RUN_LOCK_HOLD (3900: a 60-minute job and a margin; a longer job sets its own, which
tests/test_workflow_queues.py checks); held longer, its run is dead and the lock is taken over. With
PONS_RUN_LOCK_LOCAL set, run-lock.sh runs here instead, on that folder: for tests only. Prints the holder's run address
and age only.
"""

import os
import re
import subprocess
import sys
import time
from pathlib import Path

import targets

# Every line at once: a job cut off while waiting must still show who it waited for.
sys.stdout.reconfigure(line_buffering=True)
sys.stderr.reconfigure(line_buffering=True)

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/run-lock.sh"
# Ansible's one-line output escapes the script's line ends and quotes the text, so a holder ends at a backslash or a
# quote as well as at a space.
ANSWER = re.compile(r'pons-lock: (taken-over|taken|held|released|not-held)(?: (\d+) ([^\s\\"]+))?')
# A server that does not answer is retried this long: a new uat needs a minute or two after terra is done.
UNREACHABLE_FOR = 300


def setting(name, default):
    return int(os.environ.get(name, default))


def first_server(target):
    """The inventory group of the server that holds the lock for a target, or None."""
    name = targets.server_set(target)
    if name is None:
        return None
    return f"role_{targets.settings()['server_sets'][name]['roles'][0]}"


def call(target, inventory, *arguments):
    """Run run-lock.sh once. Returns (answer, age, holder), or None when the server gave no answer."""
    local = os.environ.get("PONS_RUN_LOCK_LOCAL")
    if local:
        command = ["sh", str(ROOT / SCRIPT), *arguments]
        environment = {**os.environ, "PONS_LOCK_ROOT": local}
    else:
        command = [
            "ansible",
            f"{first_server(target)}[0]",
            "--inventory",
            inventory,
            "--become",
            "--one-line",
            "--module-name",
            "ansible.builtin.script",
            "--args",
            " ".join([SCRIPT, *arguments]),
        ]
        environment = None
    result = subprocess.run(  # noqa: S603 - fixed commands; the arguments are this run's own token, address, limit
        command, capture_output=True, text=True, env=environment, cwd=ROOT, check=False
    )
    return parse(result.stdout)


def parse(output):
    """(answer, age, holder) from run-lock.sh's line, or None when there is none."""
    found = ANSWER.search(output)
    if not found:
        return None
    answer, age, holder = found.groups()
    return answer, int(age) if age else 0, holder or ""


def summary(line):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as file:
            file.write(line + "\n\n")


def run_address():
    names = ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID")
    server, repository, run = (os.environ.get(name, "") for name in names)
    return f"{server}/{repository}/actions/runs/{run}" if run else f"local:{os.getpid()}"


def take(target, inventory, token):
    wait = setting("PONS_RUN_LOCK_WAIT", 3000)
    poll = setting("PONS_RUN_LOCK_POLL", 20)
    hold = setting("PONS_RUN_LOCK_HOLD", 3900)
    started = time.monotonic()
    deadline = os.environ.get("PONS_JOB_DEADLINE")
    if deadline:
        wait = min(wait, max(0, (int(deadline) - time.time()) / 2))
    unreachable_since = None
    told = False
    while True:
        answer = call(target, inventory, "take", token, run_address(), str(hold))
        waited = time.monotonic() - started
        if answer is None:
            unreachable_since = unreachable_since or time.monotonic()
            if time.monotonic() - unreachable_since >= min(UNREACHABLE_FOR, wait):
                print(f"run lock: the {target} servers' lock holder could not be reached", file=sys.stderr)
                return 1
        else:
            unreachable_since = None
            state, age, holder = answer
            if state == "taken":
                if told:
                    summary(f"Waited {int(waited)} s for the run lock.")
                print(f"run lock: taken for {target}")
                return 0
            if state == "taken-over":
                line = f"run lock: taken over from {holder}, held for {age} s: that run must have died"
                print(line)
                summary(line)
                return 0
            if not told:
                print(f"run lock: held by {holder} for {age} s; waiting")
                told = True
            if waited >= wait:
                print(
                    f"run lock: still held by {holder} after waiting {int(waited)} s; giving up while this job has"
                    " time left for its own work. Start it again once that run has finished.",
                    file=sys.stderr,
                )
                return 1
        time.sleep(poll)


def release(target, inventory, token):
    answer = call(target, inventory, "release", token)
    if answer is None:
        print("run lock: could not be released; it is taken over once held longer than this run said", file=sys.stderr)
        return 1
    print(f"run lock: {answer[0]}")
    return 0


def main(arguments):
    token = os.environ.get("PONS_RUN_LOCK_TOKEN", "")
    if len(arguments) != 3 or arguments[0] not in ("take", "release") or not re.fullmatch(r"[0-9a-f]{16,64}", token):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    action, target, inventory = arguments
    if first_server(target) is None:
        print(f"unknown target {target}", file=sys.stderr)
        return 2
    return (take if action == "take" else release)(target, inventory, token)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
