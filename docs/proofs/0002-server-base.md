# Proof 0002: server base

Spec 002 (`specs/002-server-base`); the numbered steps are in its `quickstart.md`. Times are UTC.
Never paste a secret, token or private key here.

| # | What | Expected | Result |
|---|---|---|---|
| 1 | `connect` from `main` for `staging`, with the new facts | both servers reported, 0 changed | 2026-12-16 20:18, [run 49894866089](https://github.com/Okoyenta/pons/actions/runs/49894866089): as expected. It settled V1 to V4 in `research.md` |
| 2 | `server` for `prod` with nothing in it | a preview, then a wait for approval, then 0 changes | [run 49895428626](https://github.com/Okoyenta/pons/actions/runs/49895428626): the preview said "No changes on prod-app, prod-workers" and the run then waited for the owner. The approval and the run itself are still to come |
| 3 | Pull request 9 without a uat pass | `uat-tested` red, merge refused | 2026-12-16: GitHub reports the merge as blocked, because `uat-tested` is missing rather than red. The gate workflow did not start ([run 49897149439](https://github.com/Okoyenta/pons/actions/runs/49897149439)): GitHub blocks its trigger, `pull_request_target`, in public repositories. Pull request 9 changes the trigger; the red status is still to be proven on the next pull request |
| 4 | `server` for `uat` from the branch | every step passes, 0 changes the second time, back after the reboot, tunnel software upgraded with its files unchanged | 2026-12-16, one uat, four runs. [49898219201](https://github.com/Okoyenta/pons/actions/runs/49898219201) and [49899939762](https://github.com/Okoyenta/pons/actions/runs/49899939762) stopped on faults in the roles and checks, [49902429893](https://github.com/Okoyenta/pons/actions/runs/49902429893) on two wrong patterns in the checks. The second did the whole setup, tunnel upgrade from 2026.11.2 to 2026.12.0 included. [49904258470](https://github.com/Okoyenta/pons/actions/runs/49904258470) passed every step, with 0 changes on both setups, the reboot and the container tests. It did not open the gate, because that uat was no longer new |

`uat-tested` has been required on `main`, administrators included, since 2026-12-16, set by the agent with the
owner's approval. The setting was read back.
