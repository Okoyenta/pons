# Quickstart: proving the dev setup (spec 008)

Each step records its run and result in `docs/proofs/0008-dev-server.md`. Steps marked **owner** need a browser or
an approval only the owner can give.

## 1. uat rehearsal (before merge)

1. Create uat with terra's `uat` workflow; wait a minute.
2. Run `server` with target `uat` from the pull request's branch. `scripts/uat-test.sh` now also runs `dev.yml`
   twice and, after its reboot, checks both services.
3. Expected: the second `dev.yml` run reports 0 changes; after the reboot, `code-server` and `t3code` are active in
   the user manager of `ubuntu` with no run, and `ss -ltn` shows 8080 and 3773 on `127.0.0.1` only (V4). The agents'
   ceiling holds: the stand-in in step 6 is run there too (V2). `t3 policy show` lists the policy as loaded (V5).
4. Destroy uat.

## 2. First setup on `dev` (after merge, **owner**)

1. Start `dev` with terra's `dev` workflow.
2. Run `dev` with `check: setup`. Read the preview in the summary, then let it apply.
3. Run it again: 0 changes, 0 restarts (SC-005).

## 3. The two addresses (**owner**)

In a private browser window:
1. `https://vscode.appliedintelligent.com`: the Access login, then the editor; open a terminal.
2. `https://code.appliedintelligent.com`: the Access login, then T3 Code (record whether it asked to pair: V1).
3. With another account: refused at Access (SC-001).

## 4. What listens, and the tunnel untouched

From the proof playbook's read-only checks (or the editor's terminal):
- `ss -ltn`: 8080 and 3773 on `127.0.0.1`, nothing pons installed elsewhere (SC-003).
- `systemctl show cloudflared -p ActiveEnterTimestamp` and `dpkg-query -W cloudflared`: the same before step 2 and
  after step 7 (V6, SC-007). Nothing under `/etc/cloudflared/` is read.
- The listed tools answer: `node --version`, `t3 --version`, `code-server --version`, `claude --version`,
  `codex --version`, and `code-server --list-extensions --show-versions` holds every listed extension (SC-006).

## 5. `dev` cannot reach prod

Run `dev` with `check: reach`: every connection to prod's servers (22), the MySQL (3306), the AI database (5432) and
the caches (6380, 6381) fails (SC-003).

## 6. A busy agent does not freeze the editor (**owner** watches the editor)

In an editor terminal (so inside `dev-agents.slice`: V3, `cat /proc/self/cgroup`), run a stand-in that allocates
memory without limit, for example `python3 -c "b=[]; [b.append(bytearray(64<<20)) for _ in iter(int,1)]"`.
Meanwhile type and switch files in the editor. Expected: the stand-in is killed at about 3.5 GB; the editor answers
within 2 seconds throughout, and neither service restarts (SC-004). The runbook entry `dev-agents-out-of-memory`
shows where the kill is logged (`journalctl --user -u ...` / `dmesg`).

## 7. Stop and start

Stop `dev` with terra's workflow, start it again, wait 5 minutes, open both addresses: both work with no run
(SC-002). Then `check: setup` once more: 0 changes.

## 8. Sign-ins and the search

1. **owner**: sign in to the agents and add the read-only git token (runbook `dev-first-sign-in`); one more
   `check: setup` changes nothing and does not touch them.
2. pons holds no credential for `dev`, so there is none of its own to leak; search every run log and summary of this
   work for the shapes of the owner's tokens (`github_pat_`, `ghp_`, `sk-ant-`, `sk-proj-`): 0 found (SC-008).
