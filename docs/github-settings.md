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
- The `uat-tested` status must be green, administrators included (to be set by the owner right after spec 002's
  first pull request is merged). The `uat-required` workflow sets it on every
  pull request, and the `server` workflow after a pass on uat (`docs/runbook.md`, `uat-test`).

## Actions and security

- Workflows from outside collaborators' forks need approval. Forks never receive secrets.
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

`staging`, `prod`, `shared` and `dev` each also hold `SOPS_AGE_KEY`, the private half of their own
encryption key (`docs/runbook.md`, `encryption-key-lost-or-exposed`). `uat` has none.

Runs on the same servers wait in one queue, set in each workflow: `servers-prod` for `staging`, `prod` and
`shared`, `servers-uat` and `servers-dev`.

There are no repository-wide secrets. `staging` holds the prod servers' credentials without a reviewer,
because it deploys by itself from `main`. So whoever can merge to `main` can reach the prod servers.
