# Proof 0008: the dev server

Spec 008 (`specs/008-dev-server`); the numbered steps are in its `quickstart.md`. Times are UTC. Never paste a secret,
token, sign-in, address of a login, or private key here. Each run on dev was started by the agent on the owner's
instruction of 2026-12-27 ("yes do them").

| # | What | Expected | Result |
|---|---|---|---|
| 1 | uat (step 1) | the dev setup on a new server, previewed, applied, again with 0 changes; after a reboot both tools back on `127.0.0.1` only, the policy loaded, a process past its ceiling stopped while the editor runs | Pull request 90: [run 52164002109](https://github.com/Okoyenta/pons/actions/runs/52164002109), and again on its final commit [run 52178152112](https://github.com/Okoyenta/pons/actions/runs/52178152112) (the first, [run 52151598345](https://github.com/Okoyenta/pons/actions/runs/52151598345), found npm in a Node.js tarball reads `<prefix>/etc/npmrc`, not `/etc/npmrc`; [run 52155695909](https://github.com/Okoyenta/pons/actions/runs/52155695909) stopped at the job's 60 minutes after every dev step had passed, so the limit is now 90). Pull request 91: [run 52189051490](https://github.com/Okoyenta/pons/actions/runs/52189051490), with the dev setup's preview on the new uat first. uat destroyed after each |
| 2 | First setup on dev (step 2, SC-005) | preview, apply, then a second run with 0 changes | dev started by terra's [run 52186649425](https://github.com/Okoyenta/terra/actions/runs/52186649425). The first `dev` run, [run 52188162104](https://github.com/Okoyenta/pons/actions/runs/52188162104), stopped in its preview before changing anything: a preview makes no download folder, so it could not fetch into one (fixed by pull request 91). Then [run 52198499965](https://github.com/Okoyenta/pons/actions/runs/52198499965): preview 23 to change, apply 34 changed; [run 52199764129](https://github.com/Okoyenta/pons/actions/runs/52199764129): 0 and 0 |
| 3 | The two addresses (step 3, SC-001, V1) | each asks for the Access login, then opens its tool; refused for another account; T3 Code's pairing noted | open (owner, in a browser) |
| 4 | What listens, the tools, the tunnel (step 4, SC-003, SC-006, SC-007, V6) | 8080 and 3773 on `127.0.0.1` only; every listed tool and extension answers; `cloudflared`'s start time and version unchanged | Every setup run (rows 2 and 7) passed its own check that nothing listens on 8080 or 3773 beyond `127.0.0.1` and `[::1]`, and installs the listed tools and extensions by id. The tool versions and `cloudflared`'s start time: open (no pons run on dev reads them yet) |
| 5 | dev cannot reach prod (step 5, SC-003) | every connection to prod's servers (22), the MySQL, the AI database and the caches fails | [Run 52248182724](https://github.com/Okoyenta/pons/actions/runs/52248182724): all failed |
| 6 | A busy agent (step 6, SC-004, V3) | a stand-in in an editor terminal stopped at about 3.5 GB; the editor answers throughout; no restart | open (owner, in a browser). On uat: row 1 |
| 7 | Stop and start (step 7, SC-002) | both tools back with no run; `check: setup` changes nothing | terra's nightly stop, [run 52205970021](https://github.com/Okoyenta/terra/actions/runs/52205970021) at 01:58; started by [run 52246456778](https://github.com/Okoyenta/terra/actions/runs/52246456778). [Run 52248215836](https://github.com/Okoyenta/pons/actions/runs/52248215836) after it: 0 changes, so both services were already running and listening. In a browser: open (owner) |
| 8 | Sign-ins and the search (step 8) | the agents signed in and the read-only token added by the owner; another setup changes nothing; no token shape in any run log | open (owner) |

## Verify list (research.md)

- **V1**: open (row 3).
- **V2**: on uat a stand-in past its ceiling was stopped (-9) and the editor kept running (row 1); on dev at 3.5 GB:
  open (row 6).
- **V3**: on uat a process started as the editor's terminals are sits in `dev-agents.slice` (row 1); the editor's own
  terminal on dev: open (row 6).
- **V4**: after a reboot on uat (row 1) and after a stop and start on dev (row 7), both services were running with no
  run, on `127.0.0.1` only.
- **V5**: `t3 policy show` lists the policy on uat (row 1); on dev the policy passed `t3 policy check` when written.
- **V6**: `tests/test_dev.py` refuses any `cloudflared` name or path in the `dev` role and playbooks (every pull
  request's `checks`); the service's start time and version on dev: open (row 4).
