# Quickstart: proving Server Base

Names and messages: [contracts/commands.md](contracts/commands.md). Record the results in
`docs/proofs/0002-server-base.md`. Logs are public: never paste a secret.

## Owner's steps

| # | Step | When |
|---|---|---|
| O1 | Make `uat-tested` required on `main`, or approve the agent doing it | after PR 1 merges |
| O2 | terra's `uat` workflow: `create`, and `destroy` afterwards | before and after each test of PR 2 |
| O3 | Read the preview, then approve the production run | proofs 2, 7 and 9 |
| O4 | Open the bastion session to uat | proof 6 |
| O5 | Make and undo the deliberate difference | proof 11 |

## PR 1: workflow, gate and report

1. After the merge, run `connect` from `main` for `staging`. Expected: the new facts for both servers. Settles V1 to V4.
2. Run `server.yml` from `main` for `prod`. Expected: a preview first, then a wait for approval; after it, 0
   changes. Nothing is set up yet, so this only proves the path.

## PR 2: the setup

3. Open the pull request. Expected: `uat-tested` is red and GitHub refuses to merge with the owner's account (SC-001).
4. Create uat, then run `server.yml` for `uat` from the branch. Expected: every step passes within 45 minutes,
   0 changes the second time, login back within 5 minutes of the reboot, tunnel software upgraded with its files
   unchanged, `uat-tested` green (SC-002 to SC-005, SC-009, SC-012).
5. Push any further commit. Expected: red again. Test the final commit on a **new** uat before merging.
6. Create uat from a terra branch with the owner's address in `bastion_client_cidrs` of `stacks/uat`, run
   `server.yml` on it, then follow terra's runbook `bastion-break-glass`, steps 3 to 5, against uat. Expected: a
   login without the tunnel (SC-006). Destroy uat and delete the branch. This run can also be proof 4.
7. Merge. Run `server.yml` for `prod` with `reboot`. Expected: preview, approval, `prod-app` done and checked
   before `prod-workers` starts, both rebooted and back within 5 minutes (SC-004, SC-005, SC-008).
8. From outside, ten times each:

   ```bash
   for h in appliedintelligent.com staging.appliedintelligent.com; do
     for i in {1..10}; do curl -s -o /dev/null -w '%{http_code}\n' "https://$h/"; done
   done
   curl -s -o /dev/null -w '%{http_code}\n' https://auth.appliedintelligent.com/
   ```

   Expected: twenty times 200, then 404 (SC-007).
9. Run `server.yml` for `prod` again. Expected: 0 changes (SC-003).

## PR 3: differences

10. Run `drift.yml` by hand from `main`. Expected: green, no issue.
11. On `workers`, the owner adds a comment line to `/etc/systemd/journald.conf.d/pons.conf`. Expected after the next
    **scheduled** run: red, one issue naming `prod-workers` and the task, an email, and the line still there. Run
    it by hand again: a comment on the same issue. Remove the line: the next run is green (SC-010).

## Afterwards

12. A day after proof 7, run `connect` for `staging` and compare memory with the budget (SC-013, V6).
13. Search the log and summary of every run above, and the issue, for keys, tokens and long random strings (SC-014).
14. terra, by pull request: `site_monitors_enabled` for both site names, and row 20 of its proof 0011.

SC-011 (a failure on the first server leaves the second alone) is a script test in `checks`, with two pretend
servers and the same play settings. It is not tried on production.
