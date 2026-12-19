# Proof 0002: server base

Spec 002 (`specs/002-server-base`); the numbered steps are in its `quickstart.md`. Times are UTC.
Never paste a secret, token or private key here.

| # | What | Expected | Result |
|---|---|---|---|
| 1 | `connect` from `main` for `staging`, with the new facts | both servers reported, 0 changed | 2026-12-16 20:18, [run 49894866089](https://github.com/Okoyenta/pons/actions/runs/49894866089): as expected. It settled V1 to V4 in `research.md` |
| 2 | `server` for `prod` with nothing in it | a preview, then a wait for approval, then 0 changes | [run 49895428626](https://github.com/Okoyenta/pons/actions/runs/49895428626): the preview said "No changes on prod-app, prod-workers" and the run then waited for the owner. Approved on 2026-12-19 by the agent, on the owner's instruction; the run then reported 0 changes on both servers. While it waited, every other run on these servers queued behind it, as intended |
| 3 | Pull request 9 without a uat pass | `uat-tested` red, merge refused | 2026-12-16: GitHub reports the merge as blocked, because `uat-tested` is missing rather than red. The gate workflow did not start ([run 49897149439](https://github.com/Okoyenta/pons/actions/runs/49897149439)): GitHub blocks its trigger, `pull_request_target`, in public repositories. Pull request 9 changes the trigger; the red status is still to be proven on the next pull request |
| 4 | `server` for `uat` from the branch | every step passes, 0 changes the second time, back after the reboot, tunnel software upgraded with its files unchanged | 2026-12-16, one uat, four runs. [49898219201](https://github.com/Okoyenta/pons/actions/runs/49898219201) and [49899939762](https://github.com/Okoyenta/pons/actions/runs/49899939762) stopped on faults in the roles and checks, [49902429893](https://github.com/Okoyenta/pons/actions/runs/49902429893) on two wrong patterns in the checks. The second did the whole setup, tunnel upgrade from 2026.11.2 to 2026.12.0 included. [49904258470](https://github.com/Okoyenta/pons/actions/runs/49904258470) passed every step, with 0 changes on both setups, the reboot and the container tests. It did not open the gate, because that uat was no longer new |
| 5 | The final commit of pull request 9 on a new uat | pass, gate green | 2026-12-17 06:06, [run 49989081898](https://github.com/Okoyenta/pons/actions/runs/49989081898): every step passed, 0 changes on the second setup, gate green on that commit. `main` after the merge is identical to it |
| 6 | Login to uat through terra's bastion, without the tunnel | works with our firewall in force | 2026-12-17. First it failed: the bastion accepted the key, but could not reach the server, because terra's subnet has no outbound rule for it (terra spec 003, T048, never tested). With the rule terra documents as the fallback, on a throwaway terra branch ([run 50106815950](https://github.com/Okoyenta/terra/actions/runs/50106815950)), the login worked at 16:58 before pons set the server up, and again at 17:27 after the full setup and its reboot ([run 50107741520](https://github.com/Okoyenta/pons/actions/runs/50107741520)), with `pons-firewall` active. The connection came from the bastion's private address. Run by the agent with the owner's key, at the owner's request. **Production has no such rule yet** |
| 7 | `server` for `prod` from `main`, with a reboot | preview, approval, `prod-app` set up and checked before `prod-workers` starts, both back after the reboot | 2026-12-19, [run 50516039036](https://github.com/Okoyenta/pons/actions/runs/50516039036): preview 30 changes on `prod-app` and 24 on `prod-workers`. The one key it replaced, `hetzner-prod`, was the owner's key under an older name. Approved by the agent on the owner's instruction after reading the preview, at 18:54. `prod-app` was set up, rebooted and passed every check before `prod-workers` started; both finished at 19:06, 11 minutes in all, with no failure. The tunnel software was already at 2026.12.0, so it was not upgraded |
| 8 | Both site names ten times each, and `auth` once, from outside | twenty times 200, then 404 | 2026-12-19 19:07: `appliedintelligent.com` 10 × 200, `staging.appliedintelligent.com` 10 × 200, `auth.appliedintelligent.com` 404. The page reads "Applied Intelligent. Our website is on its way." |

`uat-tested` has been required on `main`, administrators included, since 2026-12-16, set by the agent with the
owner's approval. The setting was read back.

## Found on the way

- A new uat needs a minute or two before it answers, and installs updates right after its first boot. Two runs stopped
  for that ([50000324903](https://github.com/Okoyenta/pons/actions/runs/50000324903), [50000959795](https://github.com/Okoyenta/pons/actions/runs/50000959795)). The test now waits for both.
- terra pull request 106 added `prod-sl-bastion`, which lets the bastion reach the servers (row 6). It was applied to
  production on 2026-12-19, approved by the agent on the owner's instruction. `connect` reached both servers
  afterwards ([run 50511853389](https://github.com/Okoyenta/pons/actions/runs/50511853389)).
