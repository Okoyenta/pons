# Proof 0001: repository and access

Spec 001 (`specs/001-repository-and-access`); the numbered steps are in its `quickstart.md`. Times are UTC.
Never paste a secret, token or private key here. Proofs not listed are still to be done.

## Checks

| # | What | Expected | Result |
|---|---|---|---|
| 1 | Pull request 1 | green, under 5 minutes | 2026-12-16 15:27, [run 49832690674](https://github.com/Okoyenta/pons/actions/runs/49832690674): green in 43 s. The log shows each of the five checks running, with 20 script tests. There was no playbook yet for the syntax check to read |
| 2 | Pull request 5: a formatting, a lint and a syntax fault, and a made-up readable value | red, each fault named, value not printed | 2026-12-16, [run 49835013756](https://github.com/Okoyenta/pons/actions/runs/49835013756): red for all four, each naming its file. The value appears nowhere in the log. The log did show that the formatting hook prints the lines it fixes, so `secrets/` was then left out of those hooks |
| 3 | Merging pull request 5 with the owner's account | refused | 2026-12-16: refused while the checks ran and after they failed; GitHub's API answered 405 "Required status check "checks" is failing". Closed unmerged, branch deleted |

`checks` has been required on `main`, administrators included, since 2026-12-16, after its first green run there
([run 49834538560](https://github.com/Okoyenta/pons/actions/runs/49834538560)). The setting was read back.
