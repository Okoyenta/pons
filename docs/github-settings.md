# GitHub settings (set by hand)

These live in GitHub, not in code. Change them only on purpose, and record the change here by PR.

The repository is **public** since 2026-12-16. Its history, pull requests and the one earlier workflow
run were checked for credentials first; none was found. Workflow logs and job summaries are public
too: never print a secret, and treat `--check --diff` output as published.

## `main`

- A pull request is required, administrators included. No approving review is required, because the
  owner is the only reviewer and cannot approve their own pull request.
- Force pushes and deletion are blocked.
- The `checks` status check must pass, administrators included (since 2026-12-16). Only GitHub Actions can
  report it. A branch does not have to be up to date with `main` first.
- The `uat-tested` status must be green, administrators included (since 2026-12-16). The
  `uat-required` workflow sets it after `checks` starts on a pull request, and the `server` workflow after a pass on uat (`docs/runbook.md`, `uat-test`).

## Actions and security

- Workflows from outside collaborators' forks need approval. Forks never receive secrets. Spec 006 (research.md O1)
  changes this to first-time contributors only, before the release bot's first pull request, so that its later ones
  run `checks` at once; record the date here when it is done.
- The default workflow token is read-only.
- Secret scanning and push protection are on.

## Environments

| Environment | Branches | Required reviewer | Credential set |
|---|---|---|---|
| `staging` | `main` | none | prod servers |
| `prod` | `main` | owner | prod servers |
| `shared` | `main` | owner | prod servers |
| `uat` | any | none | uat and dev |
| `dev` | `main` | none | uat and dev |
| `sites` | `main` | none | `FABRICA_TOKEN` only: starts fabrica's workflows, reaches no server |

`staging`, `prod`, `shared` and `dev` each also hold `SOPS_AGE_KEY`, the private half of their own
encryption key (`docs/runbook.md`, `encryption-key-lost-or-exposed`). `uat` has none.

Runs on the same servers wait in one queue, set in each workflow: `servers-prod` for `staging`, `prod` and
`shared`, `servers-uat` and `servers-dev`. Jobs that may wait for an approval (environment `prod` or `shared`) are in
no queue, because a waiting job holds its place and would hold up everything behind it. Every run, queued or not, takes
the servers' run lock in `scripts/run-playbook.sh` before it changes anything, so no two overlap (spec 006,
research.md R1; `docs/runbook.md`, `run-lock-held`).

`FABRICA_TOKEN` is a fine-grained token of the owner for the repository `fabrica` alone, with Actions read and write and no
right to its contents, for at most a year (spec 009, research.md R14; `docs/runbook.md`, `fabrica-token-renew`).

## The release bot and `release-merge`

fabrica's release bot is a GitHub App with `pull_requests: write` on pons and nothing else: it pushes its branch to its
own fork and opens the pull request from there, and it cannot merge (spec 006, research.md R2). Its login is
`environments/release.yml`'s `bot`; none is named yet.

The `release-merge` workflow follows `checks` and merges such a pull request by itself, as a squash, only when it is by
that bot, changes `environments/staging/versions.yml` and nothing else, and `checks` passed on its newest commit. Its
token may write contents and pull requests and start workflows (`actions: write`), with no environment and no server
credential; it then starts `deploy` for staging, which takes the `staging` environment's credentials as any staging
deploy does. It runs main's copy of its script and never checks out the pull request. `checks` itself refuses a bot
pull request that changes anything else, so one cannot be merged by hand unnoticed.

There are no repository-wide secrets. `staging` holds the prod servers' credentials without a reviewer,
because it deploys by itself from `main`. So whoever can merge to `main` can reach the prod servers.
