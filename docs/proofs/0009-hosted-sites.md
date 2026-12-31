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
| 8 | Its time (SC-002) | under 15 minutes without the owner's time | **Missed by about 20 seconds.** `site-prepare` 2:35, `checks` 6:17, merge (00:15:17) to the first answer seen (00:21:47) 6:30: 15:22. 2:14 of the first was installing tools it does not use; it now installs only what it needs. Met by the next new site: row 11 |
| 9 | Second run (step 2.5, SC-009) | 0 changes | [Run 52872635753](https://github.com/Okoyenta/pons/actions/runs/52872635753): 0 changed in the preview and in the deploy |
| 10 | Refusals (step 2.6, SC-004) | each fails with its reason and pushes nothing | next section |
| 11 | A second new site, the stand-in (SC-002) | under 15 minutes without the owner's time | 13:57: `site-prepare` 0:26 ([run 52876130221](https://github.com/Okoyenta/pons/actions/runs/52876130221)), `checks` 6:17, merge of [pull request 106](https://github.com/Okoyenta/pons/pull/106) (01:16:15) to the first answer (01:23:29) 7:14 ([run 52877233037](https://github.com/Okoyenta/pons/actions/runs/52877233037)) |
| 12 | Past the memory limit (step 2.7, SC-006, V2) | back within a minute, nothing else restarted | [Run 52877284182](https://github.com/Okoyenta/pons/actions/runs/52877284182): answering again within a second; the other containers of `app` kept their start times |
| 13 | Not answering (step 2.7, SC-010) | `SiteUnhealthy` and its mail within 10 minutes; a second mail clears it | [Run 52878912290](https://github.com/Okoyenta/pons/actions/runs/52878912290): paused 01:30:43, firing by 01:38:09 (7:26), answering again 01:38:12, cleared by 01:38:58. Mail times: open, from the owner's inbox |
| 14 | Updates under steady requests (step 2.7, SC-013, V6) | a good one and one that never gets healthy: 0 requests fail; the old version stays after the second | [Run 52885288609](https://github.com/Okoyenta/pons/actions/runs/52885288609) counted 12,342 answers from each site from 01:41 to 02:26, all 200. Meanwhile: 2.26.0 to 2.27.0 ([run 52880557509](https://github.com/Okoyenta/pons/actions/runs/52880557509)); a program on the wrong port, whose deploy failed after its wait and left 2.27.0 running ([run 52884130165](https://github.com/Okoyenta/pons/actions/runs/52884130165)); and two reverts |
| 15 | Connections from inside (step 2.7, SC-007, V1) | the internet answers; nothing of ours does | [Run 52885302776](https://github.com/Okoyenta/pons/actions/runs/52885302776): `app` itself reached all nine (both servers' logins, the AI database, both caches, the metrics receiver, MySQL, the other site's container, the cloud identity); the stand-in reached the internet and none of them |
| 16 | Removal (step 2.8, SC-008) | not-found page, nothing left, no request to the other site lost | [Pull request 114](https://github.com/Okoyenta/pons/pull/114), [run 52887082518](https://github.com/Okoyenta/pons/actions/runs/52887082518): route, container, network, image and folder removed. [Run 52887104314](https://github.com/Okoyenta/pons/actions/runs/52887104314): the first site 1,906 answers, all 200; the stand-in 1,082 times 200, then 824 times 404 |
| 17 | Drift (step 2.9) | no difference in the hosted sites | [Run 52887116186](https://github.com/Okoyenta/pons/actions/runs/52887116186): none. It still reports two older differences outside this spec, in [issue 83](https://github.com/Okoyenta/pons/issues/83) |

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

- **The copied address of `workers` is stale.** `prod_private_addresses` (`inventory/group_vars/all.yml`) says
  10.10.2.35; terra replaced `workers` on 2026-12-11, and its guide says 10.10.2.148 since. The connections drill stopped
  at its control ([run 52881613145](https://github.com/Okoyenta/pons/actions/runs/52881613145)) and now asks the servers (pull request 112). The checks in `playbooks/connect.yml`,
  `playbooks/dev-reach.yml` and `playbooks/uat-after.yml` that uat and dev cannot reach `workers` have no control and used
  the stale address, so for `workers` they proved nothing; their MySQL part used the right one. Production's own traffic
  reads the address from the servers.
- **A change of only `health` is not tried.** It starts no new container, so a page that always answers 500 was deployed
  without a failure ([run 52881656942](https://github.com/Okoyenta/pons/actions/runs/52881656942), pull request 109, reverted by 110). `SiteUnhealthy` would have told the owner
  after 5 minutes. The drill was repeated with a wrong port (row 14).
- The connections drill first read a name that does not exist ([run 52877298705](https://github.com/Okoyenta/pons/actions/runs/52877298705)); a test now looks for such names.

## Fixed since (pull request 116, merged 2026-12-31)

- uat [run 52941511121](https://github.com/Okoyenta/pons/actions/runs/52941511121), 112 minutes, on the exact commit: after a control, uat reaches neither
  `app`, `workers`, the AI database nor the two caches, with the right address of `workers`. A changed `health` page
  that answers 500 is refused by name and the old one stays watched; no request to either site was lost.
- dev [run 52962577388](https://github.com/Okoyenta/pons/actions/runs/52962577388): after a control, dev reaches neither `app` nor `workers` over SSH, nor the
  MySQL, the AI database or the caches.
- `ssh-ci.appliedintelligent.com` is reserved, and `server`'s preview, so `drift`, shows a copied address that is stale.
- **Lost connections to uat, explained.** Runs [52925690479](https://github.com/Okoyenta/pons/actions/runs/52925690479) and [52988127775](https://github.com/Okoyenta/pons/actions/runs/52988127775) lost
  SSH while dev's packages were installed. uat's journal ([run 53003987804](https://github.com/Okoyenta/pons/actions/runs/53003987804)): the step upgraded
  `libc6`, and Ubuntu's `needrestart` then restarted the network, name lookups, SSH and containerd within two seconds.
  Two other runs that day survived the same step. Every step that installs packages now sets `NEEDRESTART_SUSPEND`.

## Open

- The mail times of row 13.
