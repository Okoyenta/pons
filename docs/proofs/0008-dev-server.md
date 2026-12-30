# Proof 0008: the dev server

Spec 008 (`specs/008-dev-server`); the numbered steps are in its `quickstart.md`. Times are UTC. Never paste a secret,
token, sign-in, address of a login, or private key here. Each run on dev was started by the agent on the owner's
instruction of 2026-12-27 ("yes do them"); the checks in a browser were made by the agent in the owner's browser on
2026-12-28, on the owner's request ("can you check all this yourself").

| # | What | Expected | Result |
|---|---|---|---|
| 1 | uat (step 1) | the dev setup on a new server, previewed, applied, again with 0 changes; after a reboot both tools back on `127.0.0.1` only, the policy loaded, a process past its ceiling stopped while the editor runs | Pull request 90: [run 52164002109](https://github.com/Okoyenta/pons/actions/runs/52164002109), and again on its final commit [run 52178152112](https://github.com/Okoyenta/pons/actions/runs/52178152112) (the first, [run 52151598345](https://github.com/Okoyenta/pons/actions/runs/52151598345), found npm in a Node.js tarball reads `<prefix>/etc/npmrc`, not `/etc/npmrc`; [run 52155695909](https://github.com/Okoyenta/pons/actions/runs/52155695909) stopped at the job's 60 minutes after every dev step had passed, so the limit is now 90). Pull request 91: [run 52189051490](https://github.com/Okoyenta/pons/actions/runs/52189051490), with the dev setup's preview on the new uat first. uat destroyed after each |
| 2 | First setup on dev (step 2, SC-005) | preview, apply, then a second run with 0 changes | dev started by terra's [run 52186649425](https://github.com/Okoyenta/terra/actions/runs/52186649425). The first `dev` run, [run 52188162104](https://github.com/Okoyenta/pons/actions/runs/52188162104), stopped in its preview before changing anything: a preview makes no download folder, so it could not fetch into one (fixed by pull request 91). Then [run 52198499965](https://github.com/Okoyenta/pons/actions/runs/52198499965): preview 23 to change, apply 34 changed; [run 52199764129](https://github.com/Okoyenta/pons/actions/runs/52199764129): 0 and 0 |
| 3 | The two addresses (step 3, SC-001, V1) | each asks for the Access login, then opens its tool; refused for another account; T3 Code's pairing noted | Both asked for nothing more in a browser already signed in to Access and opened their tool. T3 Code asked to pair, and `t3 pair` was refused: "policy does not allow remote clients". So the browser through the tunnel is a remote client, and under `local-browser` alone T3 Code could not be used (V1). Pull request 93 allows `remote` (`connect` still off; it still listens on `127.0.0.1` only), uat [run 52274882209](https://github.com/Okoyenta/pons/actions/runs/52274882209), applied by [run 52288144300](https://github.com/Okoyenta/pons/actions/runs/52288144300). After it, the owner paired the browser with `t3 pair` and T3 Code opened (owner, 2026-12-28). Another account was refused by Access (owner, 2026-12-29) |
| 4 | What listens, the tools, the tunnel (step 4, SC-003, SC-006, SC-007, V6) | 8080 and 3773 on `127.0.0.1` only; every listed tool and extension answers; `cloudflared`'s start time and version unchanged | Every setup run (rows 2 and 7) passed its own check that nothing listens on 8080 or 3773 beyond `127.0.0.1` and `[::1]`, and installs the listed tools and extensions by id. Read in an editor terminal on 2026-12-28: Node.js v26.15.1, code-server 1.151.0 (its VS Code version; package 4.151.0), T3 Code 0.1.18, Claude Code 2.1.358, Codex 0.180.0, the five extensions at their pinned versions (and three they pull in). 8080 on `127.0.0.1`. `cloudflared` 2026.12.0, started 07:18:48, 18 seconds after the boot, 0 restarts, before every setup run that day |
| 5 | dev cannot reach prod (step 5, SC-003) | every connection to prod's servers (22), the MySQL, the AI database and the caches fails | [Run 52248182724](https://github.com/Okoyenta/pons/actions/runs/52248182724): all failed |
| 6 | A busy agent (step 6, SC-004, V3) | a stand-in in an editor terminal stopped at about 3.5 GB; the editor answers throughout; no restart First, with `MemoryHigh=3G` and `MemoryMax=3584M`: the stand-in was never stopped. The soft limit slowed it about 68,000 times, it stayed just under the ceiling (peak 3.60 GB), the server had about 450 MB left, memory pressure `full avg10=89`, and new editor terminals failed to start (`systemd-run` exit 1). The editor still typed; 0 restarts. The editor's terminal profile was `systemd-run` itself, which also kept the Claude Code extension from starting. Pull request 93: no `MemoryHigh`, `MemoryMax=3G`, and the terminal through `/usr/local/bin/dev-agents-shell`; uat [run 52274882209](https://github.com/Okoyenta/pons/actions/runs/52274882209), applied by [run 52288144300](https://github.com/Okoyenta/pons/actions/runs/52288144300). Then at 11:56:30 in an editor terminal (in `dev-agents.slice`): `Killed`, exit 137, after 2 seconds; the editor not restarted. The terminal closed with it; since pull request 95 (uat [run 52354214192](https://github.com/Okoyenta/pons/actions/runs/52354214192)) a terminal's unit has `OOMPolicy=continue`, so only the program stops |
| 7 | Stop and start (step 7, SC-002) | both tools back with no run; `check: setup` changes nothing | terra's nightly stop, [run 52205970021](https://github.com/Okoyenta/terra/actions/runs/52205970021) at 01:58; started by [run 52246456778](https://github.com/Okoyenta/terra/actions/runs/52246456778). [Run 52248215836](https://github.com/Okoyenta/pons/actions/runs/52248215836) after it: 0 changes, so both services were already running and listening. In a browser at 08:40, after that start with no run in between, both addresses opened their tool (row 3) |
| 8 | Sign-ins and the search (step 8) | the agents signed in and the read-only token added by the owner; another setup changes nothing; no token shape in any run log | The owner signed in to Claude Code, Codex and `gh` (read-only token) and reported it done on 2026-12-29. [Run 52430817285](https://github.com/Okoyenta/pons/actions/runs/52430817285) after it: 0 changes. A search of 17 runs' logs (every `dev` run and the 7 uat rehearsals) for GitHub, Anthropic and OpenAI token shapes, private keys, age keys and JWTs: 0 matches |

## Verify list (research.md)

- **V1**: the browser through the tunnel is a remote client; `remote` is allowed since pull request 93, and one pairing opens it (row 3).
- **V2**: the ceiling holds; on dev a stand-in was stopped at 3 GB after 2 seconds (row 6). The first limits did not
  stop it (row 6).
- **V3**: on uat a process started as the editor's terminals are sits in `dev-agents.slice` (row 1); the editor's own
  terminal on dev too (row 6).
- **V4**: after a reboot on uat (row 1) and after a stop and start on dev (row 7), both services were running with no
  run, on `127.0.0.1` only.
- **V5**: `t3 policy show` lists the policy on uat (row 1); on dev the policy passed `t3 policy check` when written.
- **V6**: `tests/test_dev.py` refuses any `cloudflared` name or path in the `dev` role and playbooks (every pull
  request's `checks`); the service started at boot and was not restarted (row 4).

## Changes after the first setup

- Pull request 93: the agents' limits (row 6), T3 Code's `remote` clients (row 3), and the terminal through
  `dev-agents-shell`, so the Claude Code extension starts.
- terra pull request 117 and pull request 94 (uat [run 52307128203](https://github.com/Okoyenta/pons/actions/runs/52307128203), applied by
  [run 52319059885](https://github.com/Okoyenta/pons/actions/runs/52319059885)): dev runs non-stop, with no nightly stop, and reboots at 03:00 UTC on a day an
  update needs it (the owner's choices, 2026-12-28).
- Pull request 95: `extensions.autoUpdate` as `"off"`, as the editor writes it (with `false` every run changed it), and
  `OOMPolicy=continue` for the terminals. Applied by [run 52368601191](https://github.com/Okoyenta/pons/actions/runs/52368601191) (1 change), then
  [run 52370019763](https://github.com/Okoyenta/pons/actions/runs/52370019763): 0 changes.
