# Contract: the sites file

`environments/prod/sites.yml` on pons's `main`, public. Fields and rules: [data-model.md](../data-model.md). Read by the
deploy, `checks`, `drift` and terra's registry clean-up. A change to the form is a linked pull request in terra.

```yaml
sites:
  blog:                       # a program from an image
    host: blog.appliedintelligent.com
    on: app
    image: ghcr.io/someone/blog@sha256:<64 hex>
    tag: "1.4"
    slot: 0
    port: 3000
    health: /
    memory: 256m
    settings: { TZ: Europe/Berlin }
  tracker:                    # a program from source (step 4)
    host: tracker.appliedintelligent.com
    on: app
    source: https://github.com/someone/tracker
    ref: v2.1
    commit: <40 hex>
    image: fabrica/sites@sha256:<64 hex>
    slot: 1
    port: 8080
    health: /health
    memory: 384m
  landing:                    # a static site from source (step 3)
    host: landing.appliedintelligent.com
    on: pages
    source: https://github.com/someone/landing
    ref: v1.2.0
    commit: <40 hex>
    build: npm ci && npm run build
    output: dist
    published: 0a1b2c3d.site-landing.pages.dev
```

## `scripts/sites.py`

| Call | Does | Exit |
|---|---|---|
| `sites.py [folder]` | Checks the file | 0 good, 1 faults, one line each, 2 wrong usage |
| `sites.py --plan` | The deploy's plan as JSON: sites, ports, labels, routes | as above |
| `sites.py --changed <base>` | Names of entries whose image needs checking (research R10) | as above |
| `sites.py --protected` | `sites <name> current\|previous <digest>`, for `fabrica/sites` images only | as above |

No call prints a setting's value.

## For terra's clean-up (P5)

Keep every `fabrica/sites` digest that `--protected` prints: the one each entry names now, and the one it held
immediately before its last change in the file's first-parent history, removed entries included. If the file cannot be
read, delete nothing.
