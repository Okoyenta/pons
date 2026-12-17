# Research: Server Base

Date: 2026-12-16. Facts come from package repositories, source code or official documentation read that day.
"Verify" marks what only a real server can settle.

## R1. Order of work: how the first test run can happen before a merge

- **Problem**: GitHub starts a workflow by hand only if its file is already on `main`. The setup must pass on
  uat before it is merged, so the workflow has to arrive first.
- **Decision**: pull request 1 brings the workflow, the merge gate and the checks, with a `server.yml` that
  changes nothing. Pull request 2 brings the roles and is the first one the gate holds back.
- PR 1 also extends `connect.yml` to report what each server has today: listening services, firewall rules,
  time service, tunnel-software version, memory. That answers most of the verify list before any role is
  written. These facts may be public; none is a secret.

## R2. The merge gate

- **Decision**: a commit status named `uat-tested`, required on `main`, administrators included.
  - `uat-required.yml` sets it on every pull request: success when no server-level path changed, otherwise
    failure with "needs a uat run", unless that commit has already passed.
  - `server.yml` sets it to success after a passing uat run, in a separate job that holds no server credential.
- `uat-required.yml` follows the `checks` run of a pull request (`workflow_run`). It always runs `main`'s version, so
  a branch cannot edit its own gate, and it can set the status for outside contributors' pull requests too. That is
  dangerous in a workflow that runs the pull request's code. This one never checks that code out: it asks GitHub for
  the list of changed files. The repository has no repository-wide secret it could lose.
- `pull_request_target`, the first choice, does the same more directly, but GitHub has blocked it in public
  repositories since 2026-12-02. We leave that protection on.
- The paths are in `scripts/server-level-paths.txt`, one prefix per line, as in terra.
- **What counts as a pass** (FR-003, FR-004): the server was new when the run started, and no server-level path
  has changed on `main` since the branch left it. Other runs are useful while developing and do not set the status.
- **Alternatives rejected**: a job inside `checks`, which would stay red until someone re-ran it. terra's version,
  which a branch can edit and which nothing enforces. "Branches must be up to date", which makes every pull
  request wait, not only server-level ones.

## R3. Production runs

- **Decision**: `server.yml` for `prod` has two jobs. `preview` runs in the `staging` environment, which holds
  the same credentials and needs no approval, and writes the differences to the run's summary. `apply` runs in
  `prod` and waits for the owner. So the owner approves after reading the preview (FR-007).
- One play with `serial: 1`, `order: sorted` (`prod-app` before `prod-workers`) and `any_errors_fatal`. The
  checks and the optional reboot are part of each server's turn, so `workers` starts only after `app` is proven.
- While `apply` waits for approval it holds the production queue (spec 001, R5). Accepted until brief 7.

## R4. Firewall

- **Decision**: nftables, in a table of our own, loaded by our own small service `pons-firewall`. Docker keeps
  its default way of making rules.
- **Why not the `nftables` service Ubuntu ships**: its stop action is `nft flush ruleset`, which also deletes
  Docker's rules and Oracle's. Our file replaces only our table, in one step, so a reload never leaves a gap and
  never touches container networking.
- **Incoming**, dropped unless it is:

| Allowed | Why |
|---|---|
| everything on the loopback interface | tunnel logins and site traffic arrive here |
| replies to our own connections | |
| port 22 from the private network's range | terra's bastion logs in from an address inside it |
| traffic from `169.254.0.0/16` | Oracle's disk and cloud services. Oracle warns that a server may not boot without them |
| DHCP replies, ICMP | keeping the address; diagnosis |

- **Forwarded**, for containers. Docker's published ports bypass the incoming rules, so a second chain drops:
  - new connections from the network card to a container;
  - container traffic to `169.254.0.0/16`, except name lookups at `169.254.169.254`.
- **Why the second one**: terra's first-boot script reads the tunnel token with the server's cloud identity,
  which any program that reaches `169.254.169.254` can borrow. Without the rule, one broken container could
  read the token that carries every route, SSH included. Added to the spec as FR-033.
- **The rules the image arrives with** are in `/etc/iptables/rules.v4`. Its incoming and forwarding rules are
  removed once ours are loaded. Its outgoing `InstanceServices` rules are kept: Oracle says they stop ordinary
  users from reaching the server's disk over the network. The exact content is V1.
- **Refusing a bad file** (FR-020): `nft -c` tests it on the server before it is loaded, and a script test in
  `checks` fails if the loopback or port 22 rule is missing.
- **Alternatives rejected**: UFW, which Oracle warns against on this image. Docker's own nftables mode, still
  experimental in Docker 29. Only editing the image's iptables file: pons would then own Oracle's rules too.

## R5. Logins

- **Decision**: `/etc/ssh/sshd_config.d/00-pons.conf`: keys only, no root. SSH keeps the first value it reads,
  so `00-` wins over the image's own files. The check reads the effective settings (`sshd -T`) and also really
  tries a password login and a root login.
- Keys are in `inventory/group_vars/env_prod.yml` and `env_uat.yml`, copied from terra's `stacks/*/keys/`. The
  role writes the whole file for `ubuntu`, so an unlisted key disappears, and removes root's.
- Before writing, the run compares the list with the key it is using and stops if that key or the owner's is missing.
- After the SSH and firewall steps the run drops its connection and logs in again (FR-025).
- SSH keeps listening on all of the server's addresses. Binding it to the private address could stop it from
  starting at boot when the network is late, which is the lockout this work exists to avoid.

## R6. Updates and the reboot window

- **Decision**: Ubuntu's `unattended-upgrades`, with automatic reboot at 04:00 (`app`, uat) and 04:30 (`workers`).
- **Facts**: it installs between 06:00 and 07:00 UTC and then calls `shutdown -r <time>`, so the reboot comes at
  the next 04:00 or 04:30. Ubuntu's timers stay as they are.
- It takes packages only from Ubuntu's own release and security sources. Docker, Caddy and `cloudflared` come
  from their makers' sources and are left alone (FR-015). The check asserts this list.

## R7. Logs, time, swap

- **Logs**: journald limited to 500 MB, persistent. `rsyslog` is removed: it writes a second copy of everything,
  with no size limit, and brief 3 reads the journal. Containers: `json-file`, 3 files of 10 MB.
- **Time**: UTC, with the image's own `systemd-timesyncd` and Oracle's time service at `169.254.169.254`. It already
  runs and works (V2), so chrony, the first choice here, would only add a package.
- **Services that listen**: `rpcbind`, for network file shares we do not use, is switched off (V2).
- **Swap**: a 2 GB `/swapfile`, in `/etc/fstab`.

## R8. Container runtime

- **Decision**: Docker's own apt repository, exact versions: Docker 29.10.2, containerd 2.4.3, Compose 5.8.1.
  buildx is left out: nothing is built here.
- Ports without an address go to `127.0.0.1` for both kinds of network: `ip` covers the default one and
  `default-network-opts` the ones Compose makes. Docker documents both.
- The settings file is written before the package, so Docker never starts without it.
- The `ubuntu` user does not join the `docker` group.
- No Ansible Docker collection is needed yet.

## R9. Web proxy

- **Decision**: Caddy 2.11.9 from its own apt repository, running on the server, not in a container.
- **Why not a container**: the tunnel reaches `localhost:80`, and Caddy will send traffic to containers of both
  staging and prod. A Caddy container would have to join both networks, which must stay apart. On the server it
  reaches each through a port on `127.0.0.1`, as the guide already plans.
- Automatic HTTPS off, bound to `127.0.0.1`. Both site names get one static page with status 200; every other
  name gets 404. The configuration is written before the package: installing starts Caddy at once, and its
  default would listen on every address.
- **Alternative rejected**: Ubuntu's own Caddy package, which is years older.

## R10. Tunnel software

- **Fact**: Cloudflare's apt repository holds only the newest version, so a version set here could not be
  installed from it a few weeks later.
- **Decision**: download the package from the GitHub release named in the role, checked against its SHA-256.
  Today: 2026.12.0, SHA-256 `d31aef96…`, the same file as in the apt repository.
- Install it only when the server's version is older. terra's first boot installs the newest, so a rebuilt server
  may be ahead; downgrading it would gain nothing.
- **The restart cuts the run's own connection.** The package does not restart the service by itself. The role asks
  systemd to restart it a few seconds later, so it happens on the server whatever becomes of the connection.
  Then it waits for a new login and checks the running version. If an earlier run stopped in between, the
  next one sees that the running program is the old file and restarts it.
- **Untouched**: the service file's checksum, and the size and change time of `/etc/cloudflared`'s files, are
  compared before and after. The token is never read.
- **Rehearsal**: a new uat arrives with the newest version, so it would never show an upgrade. The uat run first
  installs the previous one (2026.11.2) and then lets the role upgrade it.
- Both production servers were built after 2026.12.0 came out, so they probably need no upgrade now (V3).

## R11. Differences

- **Decision**: `drift.yml`, daily at 08:23 UTC, in the `staging` environment: the same playbook with `--check
  --diff`, checks included. 08:23 is after backups, reboots, MySQL's Sunday maintenance and Ubuntu's updates.
- `scripts/run_report.py` reads Ansible's output and lists each server's changed and failed tasks. The preview,
  the second run on uat and the drift check all use it, so "nothing changed" means the same everywhere.
- A second job without credentials opens an issue labelled `drift`, assigned to the owner so that GitHub mails
  them, or comments on the open one. It also runs when the comparison failed or was cancelled. The owner closes it.
- Packages without a set version are only "present", so an installed security update is not a difference (FR-028).

## R12. Previews on an empty server

Ansible's preview cannot start a service whose package is not installed yet. Those steps are skipped in a
preview while the package is missing. The uat run starts with a preview on the new server, which proves it.

## R13. Emergency access test (SC-006)

terra's bastion is closed by default. For one test, uat is created from a terra branch that puts the owner's
address in `bastion_client_cidrs` of `stacks/uat`. The branch is never merged, and prod's bastion stays closed.

## Verify list

| # | Question | When | If not |
|---|---|---|---|
| V1 | Do the image's firewall rules look as described, with `InstanceServices` separate? | **Settled 2026-12-16**, [run 49894866089](https://github.com/Okoyenta/pons/actions/runs/49894866089): as described, the same on both servers. `InstanceServices` is a chain of its own, called from `OUTPUT` | R4 stands |
| V2 | Which time service and which listening services does the image have? | **Settled**, same run: `systemd-timesyncd`, synchronised, UTC. `rpcbind` listens on port 111 on every address | R7 uses `systemd-timesyncd`; `base` switches `rpcbind` off |
| V3 | Which tunnel-software version runs in production? | **Settled**, same run: 2026.12.0 on both, the version this repository wants | the first production run upgrades nothing; the upgrade is proven on uat only |
| V4 | Does `cloudflared` hold a UDP port open on all addresses for its outgoing connection? | **Settled**, same run: yes, four UDP ports per server | the listening check allows that one program; the firewall drops anything unasked |
| V5 | Does GitHub accept `uat-tested` as a required check from its Actions app? | **Settled 2026-12-16**: yes, required from app 15368, administrators included; the setting was read back | none |
| V6 | Does system memory fit 0.5 GB and 0.4 GB? | a day after the production run | correct the budget in the guide |

## Sources

- [Oracle: platform images](https://docs.oracle.com/en-us/iaas/Content/Compute/References/images.htm) and [time service](https://docs.oracle.com/en-us/iaas/Content/Compute/Tasks/configuringntpservice.htm)
- [Docker: port publishing](https://docs.docker.com/engine/network/port-publishing/) and [packet filtering](https://docs.docker.com/engine/network/packet-filtering-firewalls/)
- [Ubuntu: automatic updates](https://documentation.ubuntu.com/server/how-to/software/automatic-updates); the upstream and Debian sources of `unattended-upgrades`, `apt` and the `nftables` service (Ubuntu's own source site did not answer; uat confirms them)
- [cloudflared releases](https://github.com/cloudflare/cloudflared/releases) and its `postinst.sh`; package lists of Docker, Caddy and Cloudflare
- [Ubuntu: SSH socket activation](https://discourse.ubuntu.com/t/sshd-now-uses-socket-based-activation-ubuntu-22-10-and-later/30189)
- terra: `modules/server/cloud-init.sh.tftpl`, `modules/network/`, `docs/runbook.md`, `stacks/*/keys/`
