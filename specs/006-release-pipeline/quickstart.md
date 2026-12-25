# Quickstart: proving the release pipeline

The proof steps of FR-029, in order. Each production step needs the owner's approval for that run, named in the request.
Record each step's run and result in `docs/proofs/0006-release-pipeline.md`.

## Before

- terra proofs 0015 recorded, 7 and 12 above all; terra's clean-up change merged and proved
  ([contracts/registry-cleanup.md](contracts/registry-cleanup.md)).
- fabrica: `pons-test` releases 1 to 5 published ([contracts/runtime.md](contracts/runtime.md)); the release bot installed
  with `pull_requests: write` on pons and its fork ready.
- PRs 1 to 5 merged (plan.md, Delivery); uat runs of PRs 1 and 2 passed.
- `scripts/checks.sh` passes; `python -m unittest tests/test_versions.py tests/test_run_lock.py` passes.

## Steps

| # | Do | Expect |
|---|---|---|
| 1 | `passwords` for product `ponstest`; merge its PR; `databases` for staging and prod | `ponstest_staging`, `ponstest_prod` and logins exist |
| 2 | PR: staging config and secrets for `pons-test`, staging version `1`; merge | `deploy` staging runs by itself; summary shows the new containers; `/health` through the proxy says release 1 |
| 3 | `deploy` staging again by hand | 0 changes, 0 containers recreated (SC-008) |
| 4 | The bot opens a bump to `2` | `checks` green, `release-merge` merges, `deploy` staging runs, release 2 answers; no owner action (SC-001) |
| 5 | Promotion PR: prod config for `pons-test` and prod version `1`, a digest staging ran; owner merges | `checks` green; prod unchanged until started |
| 6 | Start `deploy` prod; leave it unapproved; have the bot bump staging to `1` and back to `2` | both staging deploys finish while prod waits (SC-007) |
| 7 | Approve prod; then a promotion PR to `2`, merge, deploy prod, approve | prod runs release 1, then release 2, each the digest staging ran (SC-002) |
| 8 | Start `server` for prod twice in a row, approve both at once | the second waits for the lock; their times never overlap; neither cancelled (SC-007) |
| 9 | Revert the promotion to `2`; owner merges; deploy prod. Then revert staging's bump to `2` | prod, then staging, run release 1 against the schema of release 2, healthy and answering (SC-003) |
| 10 | Staging bump to `3` | migration fails; run failed naming `pons-test`, step migrate; release 1 kept answering throughout (a loop of `/health` during the run: SC-004). Revert |
| 11 | Staging bump to `4` | run fails within 5 min naming `pons-test-api`; `AppUnhealthy` mail after 5 more minutes (SC-005). Revert; alert resolves |
| 12 | Promotion PR with release `5`'s digest; then start `deploy` prod from that PR's branch | `checks` refuses it naming the digest; the deploy refuses before reaching a server (its `preview` job runs `versions.py --promotion` first, and `prod` accepts `main` only), 2 of 2 (SC-006). The PR is closed |
| 13 | From the staging API container: connect to prod API's address and port; log in to `ponstest_prod` with staging's login | both refused (SC-009) |
| 14 | `drift` | no difference; every protected digest fetchable |
| 15 | terra's clean-up in dry-run | keeps every digest of `versions.py --protected` (SC-011) |
| 16 | Search every run log and summary of the proof with `scripts/search_values.py` | no secret, token or env value (SC-010) |

## Removal

| # | Do | Expect |
|---|---|---|
| 17 | PR (prod): remove `pons-test` from prod's config and versions; merge; deploy prod | containers, env files, routes and expected metrics gone from prod |
| 18 | PR (staging): the same for staging; merge | staging deploy removes them |
| 19 | PR: take `ponstest` off `environments/products.yml`; `backups` `start` for both MySQL jobs | fresh copies of `ponstest_*` in their stores |
| 20 | `database-remove` with `product=ponstest`, owner approves | databases and logins dropped; password files removed by PR |
| 21 | `drift` the next day | no difference, nothing left (SC-012) |
