# Proof 0001: repository and access

Spec 001 (`specs/001-repository-and-access`); the numbered steps are in its `quickstart.md`. Times are UTC.
Never paste a secret, token or private key here.

## Checks

| # | What | Expected | Result |
|---|---|---|---|
| 1 | Pull request 1 | green, under 5 minutes | 2026-12-16 15:27, [run 49832690674](https://github.com/Okoyenta/pons/actions/runs/49832690674): green in 43 s. The log shows each of the five checks running, with 20 script tests. There was no playbook yet for the syntax check to read |
| 2 | Pull request 5: a formatting, a lint and a syntax fault, and a made-up readable value | red, each fault named, value not printed | 2026-12-16, [run 49835013756](https://github.com/Okoyenta/pons/actions/runs/49835013756): red for all four, each naming its file. The value appears nowhere in the log. The log did show that the formatting hook prints the lines it fixes, so `secrets/` was then left out of those hooks |
| 3 | Merging pull request 5 with the owner's account | refused | 2026-12-16: refused while the checks ran and after they failed; GitHub's API answered 405 "Required status check "checks" is failing". Closed unmerged, branch deleted |
| 4 | `connect` from `main` for `staging`, `prod` and `shared` | `prod-app` and `prod-workers` reached, 0 changed, under 10 minutes | `staging`: 2026-12-16 16:22, [run 49844836655](https://github.com/Okoyenta/pons/actions/runs/49844836655): both reached, Ubuntu 24.04, aarch64, 0 changed, 69 s. `prod` 16:50, [run 49847630452](https://github.com/Okoyenta/pons/actions/runs/49847630452), and `shared` 16:54, [run 49847766325](https://github.com/Okoyenta/pons/actions/runs/49847766325): the same, 67 s and 54 s |
| 5 | `connect` for `dev`, started and then stopped | `dev-dev` reached; once stopped, a `listing:` failure that says how to start it | 2026-12-16: started with terra's `dev` workflow; 18:16, [run 49869657562](https://github.com/Okoyenta/pons/actions/runs/49869657562): `dev-dev` reached, 0 changed, 91 s. Stopped 18:19 and confirmed stopped in the cloud; 18:20, [run 49870428422](https://github.com/Okoyenta/pons/actions/runs/49870428422): failed with "Start it with terra's dev workflow" |
| 6 | `connect` for `uat` from a scratch branch, with no uat server | `listing:` failure naming `uat` | 2026-12-16, [run 49845222056](https://github.com/Okoyenta/pons/actions/runs/49845222056): as expected, stopped before any connection |
| 7 | `connect` for the other four from that branch | GitHub refuses all four before any step | 2026-12-16: all four refused by the environment's branch rule with no step run: [staging](https://github.com/Okoyenta/pons/actions/runs/49845231323), [prod](https://github.com/Okoyenta/pons/actions/runs/49845241598), [shared](https://github.com/Okoyenta/pons/actions/runs/49845251375), [dev](https://github.com/Okoyenta/pons/actions/runs/49845260989) |
| 8 | `prod` left waiting for approval, then `staging` twice and `shared` | never two at once | 2026-12-16: the later three stayed pending while `prod` waited, so an unapproved run holds the queue (V3). After approval they ran one after another: `prod` 16:50:43 to 16:51:50, `staging` 16:51:54 to 16:52:54 ([run](https://github.com/Okoyenta/pons/actions/runs/49847720048)), `staging` 16:52:57 to 16:53:56 ([run](https://github.com/Okoyenta/pons/actions/runs/49847745949)), `shared` 16:54:12 to 16:55:06 |
| 9 | `credentials-proof` with `keys` from `main` | each environment opens only its own | 2026-12-16, [run 49845271251](https://github.com/Okoyenta/pons/actions/runs/49845271251): 4 of 16 pairs opened, each environment's own; the other 12 were refused |
| 10 | `scripts/keys-proof.sh recovery` on the laptop, with the real recovery key and the rules in `.sops.yaml` | all four opened | 2026-12-16, SOPS 3.13.3: all four opened. The four environments' keys were tried there too: each opened its own value and was refused the other three. Run by the agent at the owner's request; no key was displayed |
| 11 | `credentials-proof` with `refusals` from the scratch branch | every attempt refused, every control works | 2026-12-16, [run 49845212839](https://github.com/Okoyenta/pons/actions/runs/49845212839): 6 of 6 attempts refused, 6 of 6 controls worked. The ids used for production are right: run 49844836655 used the same ones successfully |
| 12 | Search the log of every run for key headers, age keys, token values, user and tenancy ids and long random strings | none | 2026-12-16: 28 runs searched, none found; the patterns were tried on made-up secrets first and caught them all. Four more runs have no log, because GitHub refused them before any step (proof 7). Runs after this one, such as those of pull request 3, are not included |
| 13 | Row 19 of terra's proof 0011 | recorded | by pull request in terra, linked from pull request 3 |

`checks` has been required on `main`, administrators included, since 2026-12-16, after its first green run there
([run 49834538560](https://github.com/Okoyenta/pons/actions/runs/49834538560)). The setting was read back.

The five keys were made on the owner's laptop on 2026-12-16 with age 1.4.0, and the four environments' private
halves stored in GitHub. The compartment and vault ids were looked up by name in the cloud, not read from
terra's outputs; the names match terra's code.

FR-018 says the owner creates the keys. The agent ran the commands instead, at the owner's request; no private
half was displayed. On 2026-12-16 the owner was offered replacement keys and decided to keep these.

The `prod` and `shared` approvals of 2026-12-16 were submitted by the agent through the owner's account, on the
owner's instruction for those three runs (49847630452, 49847766325 and 49845271251).

## Recovery key

2026-12-20: the owner made two offline copies of the recovery key and checked both; one is on a disk kept away
from the laptop, copied there by the agent and compared by checksum. The agent then deleted `C:\Users\user\pons-keys`,
with all five key files, on the owner's approval, without the Recycle Bin. The four environment keys remain only in
their GitHub environments (`SOPS_AGE_KEY`); the recovery key only offline.

## Still open

- Running the checks on the owner's Windows laptop through Docker, as `README.md` describes: Docker Desktop did
  not start on 2026-12-16. GitHub runs the same script on every push.
