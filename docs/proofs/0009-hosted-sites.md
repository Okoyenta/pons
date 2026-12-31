# Proof 0009: hosted sites

Spec 009 (`specs/009-hosted-sites`); the numbered steps are in its `quickstart.md`. Times are UTC. Never paste a secret,
token or private key here. "Approved by the agent" means on the owner's instruction for that run, after the agent read the
preview. Step 2 (programs from an image) only; static sites and sites from source are later steps.

| # | What | Expected | Result |
|---|---|---|---|
| 1 | Offline checks (step 2.1) | `scripts/checks.sh` passes | Pull requests 102 and 103: `checks` passed, promtool's site rule tests included |
| 2 | uat (step 2.2, V1 to V6) | two sites on a new server; 0 changes on the second run; back after a reboot; isolation, limits, updates and removal hold | 2026-12-30, [run 52830849080](https://github.com/Okoyenta/pons/actions/runs/52830849080), 78 minutes, passed. The first, [run 52811399728](https://github.com/Okoyenta/pons/actions/runs/52811399728), found that old images were not removed ("Found on the way") |
| 3 | The base on prod (step 2.4) | `server` adds the firewall's two `site-*` lines and the not-found page | 2026-12-30, [run 52856111974](https://github.com/Okoyenta/pons/actions/runs/52856111974), approved by the agent: `app` 4 changed, `workers` 2 changed, 0 failed |
| 4 | The alert on prod (step 2.4) | `monitoring` adds `rules/sites.yml` and nothing else | 2026-12-31, [run 52864470342](https://github.com/Okoyenta/pons/actions/runs/52864470342), approved by the agent: `workers` 1 changed, `app` 0 |
| 5 | Existing addresses (step 2.4, SC-011) | the same answers as before | 14 of 14 the same after row 3, and again after row 7 |
| 6 | Unused names (step 2.4, SC-005) | 10 of 10 give the not-found page with 404 | 10 of 10 after row 3 |
| 7 | First site (step 2.5) | CyberChef 11.7.0 answers over HTTPS with `X-Pons-Site` | [Pull request 103](https://github.com/Okoyenta/pons/pull/103), one file; [`sites` run 52868801314](https://github.com/Okoyenta/pons/actions/runs/52868801314), `app` 9 changed, 0 failed; `x-pons-site: cyberchef`. In Chrome its To Base64 tool gave the right answer, with no script error |
| 8 | Its time (SC-002) | under 15 minutes without the owner's time | **Missed by about 20 seconds.** `site-prepare` 2:35, `checks` 6:17, merge (00:15:17) to the first answer seen (00:21:47) 6:30: 15:22. 2:14 of the first was installing tools it does not use; it now installs only what it needs. To be timed again (row 12) |
| 9 | Second run (step 2.5, SC-009) | 0 changes | [Run 52872635753](https://github.com/Okoyenta/pons/actions/runs/52872635753): 0 changed in the preview and in the deploy |
| 10 | Refusals (step 2.6, SC-004) | each fails with its reason and pushes nothing | next section |

## Refusals

Each is a run of `site-prepare` that failed and pushed no branch, except where it says otherwise.

| Asked for | Reason given | Run |
|---|---|---|
| An image for Intel only (`jwilder/whoami`) | has no build for our Arm server (linux/arm64), only linux/amd64 | [52873009143](https://github.com/Okoyenta/pons/actions/runs/52873009143) |
| An image over 1 GB (`jupyter/scipy-notebook`) | 1.3 GB as downloaded; at most 1 GB | [52873027883](https://github.com/Okoyenta/pons/actions/runs/52873027883) |
| An old image with critical findings (`nginx:1.21.0`) | each finding by its number, with the version that fixes it | [52873272878](https://github.com/Okoyenta/pons/actions/runs/52873272878) |
| The same image, each finding accepted with a reason | not refused: a branch whose message lists the accepted findings. Never merged, and deleted | [52873580842](https://github.com/Okoyenta/pons/actions/runs/52873580842) |
| A product's name (`auth`) | is already used by terra or a product | [52873426678](https://github.com/Okoyenta/pons/actions/runs/52873426678) |
| A name on another domain (`www.example.com`) | is not on a domain of `site_domains` | [52873630754](https://github.com/Okoyenta/pons/actions/runs/52873630754) |
| A name two levels down | is more than one level below its domain, which has no certificate | [52873801843](https://github.com/Okoyenta/pons/actions/runs/52873801843) |
| 700 MB of memory | must be from 32m to 512m | [52873854721](https://github.com/Okoyenta/pons/actions/runs/52873854721) |
| A setting named `DB_PASSWORD` with a made-up value, pushed by hand | `checks` refuses the branch without showing the value | [52873671590](https://github.com/Okoyenta/pons/actions/runs/52873671590) |

Not run live: more memory than the sites have left together (one site at 512 MB still fits; `tests/test_site_prepare.py`
covers it), and a branch as `ref`, which belongs to sites from source (step 4).

## Found on the way

- uat [run 52811399728](https://github.com/Okoyenta/pons/actions/runs/52811399728): the Docker module cannot remove an
  image named by its digest, and the role hid that failure. It now uses `docker image rm` and tolerates only an image
  that is in use or already gone.
- CyberChef shows joking messages while it loads, "Mining bitcoin cash..." among them. They are in its own source.
- The first stand-in, `go-httpbin:2.20.0`, was refused for CVE-2025-68121, a critical finding with a fix: a real refusal,
  not a planned one ([run 52874209665](https://github.com/Okoyenta/pons/actions/runs/52874209665)).

## Open

Drills with the stand-in site (step 2.7), its removal (2.8), `drift` (2.9), and the new time of row 8.
