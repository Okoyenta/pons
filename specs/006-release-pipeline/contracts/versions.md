# Contract: version files, configuration and the checks on them

Read by `playbooks/deploy.yml`, `scripts/versions.py` and, for the version files, terra's clean-up
([registry-cleanup.md](registry-cleanup.md)). Field rules: [../data-model.md](../data-model.md).

## `environments/staging/versions.yml` (prod's has the same form)

```yaml
# Changed only by fabrica's release bot (staging), promotions and reverts. The digest decides what runs.
images:
  pons-test: { version: "2", digest: "sha256:<64 hex>" }
```

Keyed by image (registry repository), not by app: one image may serve several containers (the test app's API and
worker), and several images one app (`peel-api`, `peel-worker`). This corrects the build guide's `apps:` form, whose
`image` field repeated what `registry_repositories` already says.

## `environments/staging/config.yml`

```yaml
apps:
  pons-test:
    database: ponstest
    migrate: { image: pons-test, command: [migrate] }
    settings: { LOG_LEVEL: info }
    containers:
      api:    { image: pons-test, server: app, port: 3000, host_port: 18100, memory: 64m, metrics_port: 3000 }
      worker: { image: pons-test, server: workers, command: [worker], memory: 64m, metrics_port: 3001 }
```

Prod's file holds prod's values (`host_port: 18000`). A product is added to staging's two files in one pull request,
and to prod's in a later one.

An app may also say `cache: <name>` (spec 007, `specs/007-redis/contracts/app-settings.md`): a name of
`environments/products.yml` `cache:` with its password file in `secrets/<env>/valkey/`. Its containers then get
`REDIS_URL` and `REDIS_PREFIX` from the deploy, which no app may set itself.

## `environments/release.yml`

```yaml
bot: <fabrica release bot>[bot]
file: environments/staging/versions.yml
```

## `scripts/versions.py`

| Mode | Does | Exit |
|---|---|---|
| (none) | schema of all four files; images known to `registry_repositories`; images and apps match; ports unique; settings hold no key named like a secret | 0 pass, 1 refused (each fault one line: file, key, reason) |
| `--promotion` | every prod digest is in `git log -p --first-parent main -- environments/staging/versions.yml` | 0, 1 |
| `--pull-request <base>` | refuses a change under both environments' folders (`environments/<env>/`, `secrets/<env>/`); if the author is the bot, refuses any change but entries of the bot's file | 0, 1 |
| `--protected` | prints the protected set, one `<image>@<digest>` a line, for each environment | 0, 1 |

`checks.sh` runs the first three (the third on pull requests, with `GITHUB_BASE_REF` and the author from the event). The
prod deploy runs the first two before reaching a server.

Output names files, keys, images and digests only.
