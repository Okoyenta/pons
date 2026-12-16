# GitHub settings (set by hand)

These live in GitHub, not in code. Change them only on purpose, and record the change here by PR.

The repository is **public** since 2026-12-16. Its history, pull requests and the one earlier workflow
run were checked for credentials first; none was found. Workflow logs and job summaries are public
too: never print a secret, and treat `--check --diff` output as published.

## `main`

- A pull request is required, administrators included. No approving review is required, because the
  owner is the only reviewer and cannot approve their own pull request.
- Force pushes and deletion are blocked.
- **Still to do:** require the `checks` status check once brief 1 creates it. Requiring it earlier
  would block every merge.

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

There are no repository-wide secrets. `staging` holds the prod servers' credentials without a reviewer,
because it deploys by itself from `main`. So whoever can merge to `main` can reach the prod servers.
