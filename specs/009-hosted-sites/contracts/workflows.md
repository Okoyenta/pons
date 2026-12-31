# Contract: the workflows

## pons `site-prepare` (by hand, from `main`)

Inputs: `name`, `host`, `image`, `source` (address and tag in one, `https://...@v1.2`), `files` (the folder inside the
image or the repository), `build`, `port`, `health`, `memory`, and `more` (YAML for `settings`, `writable`, `wait` and
`accept`). Ten, the most GitHub long allowed. `files` or `build` make it a static site; `source` without them is a program. If the name exists, only
the inputs given change.

1. Refuse bad input before asking anyone else: name, host, memory left (it says how much), a moving branch.
2. Pin: the image's digest, or the tag's commit.
3. Check the image (research R10). With no Arm build: go on if `source` is given, else refuse and ask for it.
4. Static, or a program to build: start fabrica's workflow and wait for its result.
5. Write the entry, run `scripts/sites.py`, push `sites/<name>-<run>`.
6. Summary: the pull request link, what was pinned, warnings, accepted findings. The commit message holds the same, so
   the pull request shows it.

A refusal pushes nothing, and its reason is the last line of the summary. Inputs reach scripts as environment
variables, never as shell text. Jobs: `prepare` (no credential, `contents: write`); for a static site also `ask-fabrica`
in the environment `sites` (the token, no write right on pons), then `write`, which checks its answer and pushes. The same
two run for a program from `source`.

Warnings: runs as root; looks static; the site is on `appliedintelligent.com`, which carries our sign-in and product
addresses.

## pons `sites` (deploy)

Starts on a push to `main` that changes `environments/prod/sites.yml`, or by hand. Queue `servers-prod`, environment
`staging`, through `scripts/run-playbook.sh staging playbooks/sites.yml`. Checks out `main`'s head.

1. `scripts/sites.py`; preview into the summary; apply; report.
2. From the runner: each site through its public address, expecting `X-Pons-Site: <name>`.
3. From step 3 of the delivery: a job in the environment `sites` asks fabrica to delete the Pages projects of static
   sites removed since the previous commit.

`playbooks/sites.yml` accepts the targets `staging` (production's servers, as `drift` uses) and `uat`, which reads
`tests/data/sites-uat.yml` instead of the real file.

## fabrica `hosted-sites` (steps 3 and 4; a linked pull request there)

Not `sites`: fabrica's guide keeps that name for our own company sites.

`workflow_dispatch`, `run-name` contains `request`. Inputs: `request`, `action`, `site`, `image`, `source`, `commit`,
`files`, `build`, `output`.

| `action` | Does | Result file `result.json` |
|---|---|---|
| `publish` | Copies `files` out of the image without running it, or builds the commit; refuses no `index.html` or past Pages' limits; makes the project `site-<site>` if missing; uploads a preview deployment | `{"published": "<address>"}` |
| `build` | Builds the commit's Dockerfile for `linux/arm64`, scans it, pushes to `fabrica/sites` with the label `<site>-<commit>-<run>`, never used twice | `{"facts": {"digest", "size", "user", "ports", "volumes", "findings"}}`; pons decides on the findings |
| `delete` | Deletes the project `site-<site>`, only with that prefix | `{"deleted": true}` |
| any | On a refusal | `{"error": "<plain words>"}` |

The job that runs foreign code (`build` command or Dockerfile) has no secret and read-only rights; a second job takes
its output and holds the publishing credential.
