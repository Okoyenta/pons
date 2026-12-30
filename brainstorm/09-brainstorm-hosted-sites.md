# Brief 9: Host any site or app, from an image or its source

## Goal
Let the owner put a website or API that is not one of fabrica's products online, from a Docker image
link or from its source code, at a subdomain of any domain on Cloudflare, with one entry in one place.

## What
- One file in pons, for example `sites.yml`, with one entry per site. An entry starts from either an
  image or a git repository, and runs either on Cloudflare Pages (static files) or on `app` (a program):

  | Starts from | `on: pages` (static files) | `on: app` (a program) |
  |---|---|---|
  | `image:` a Docker link | the site's folder is taken out of the image and published | the image runs as a container |
  | `source:` a git repository | CI runs the build command and publishes the output folder; no Docker | CI builds an arm64 image from the repository's Dockerfile, then it runs as a container |

  ```yaml
  sites:
    blog:                                 # an image of a program, on app
      image: ghcr.io/someone/blog:1.4
      host: blog.mybrand.com              # a subdomain of a domain terra has set up
      on: app
      port: 3000
      health: /                           # a page that must answer
      memory: 256M
    docs:                                 # an image holding a static site, on Pages
      image: ghcr.io/someone/docs-site:2.0
      host: docs.mybrand.com
      on: pages
      files: /usr/share/nginx/html        # the folder inside the image that holds the site
    landing:                              # a static site's source, on Pages, no Docker at all
      source: https://github.com/someone/landing
      ref: v1.2.0                         # a tag or commit, never a moving branch
      build: npm ci && npm run build
      output: dist
      host: www.mybrand.com
      on: pages
    tracker:                              # a program's source, on app
      source: https://github.com/someone/tracker
      ref: 3f2c9e1
      host: tracker.mybrand.com
      on: app
      port: 8080
      health: /health
      memory: 384M
  ```

- **On Pages** nothing runs on our servers and no memory is used on `app`. The workflow checks that the
  folder holds an `index.html` and stays within Pages' limits (number of files, size of each), and
  publishes it to the site's Pages project at its subdomain. Pages can also build from a repository by
  itself on every push; the spec decides between that and our own CI, which keeps the pinned `ref`.
- **From source**, the build runs in CI, never on our servers: fabrica's CI builds images, since pons
  builds none (constitution). A static build needs no Docker. A program's build needs a Dockerfile in the
  repository; the image is stored in our registry and the entry points at it by digest.
- A workflow the owner starts with the link (image or repository) and the subdomain. It pins what it was
  given (the image's exact digest, or the source's commit), checks that an image has an arm64 build, and
  opens the pull request that adds or changes the entry. The owner
  only merges it. Merging deploys it.
- **Images with no arm64 build.** An amd64 image cannot be converted: its programs are compiled for
  another processor. When the image has no arm64 build, the workflow rebuilds it for arm64 from its
  source (a git repository with a Dockerfile), in fabrica's CI, since pons builds no images
  (constitution). The result is stored in our registry and the entry points at it by digest. Running an
  amd64 image under emulation was considered and rejected: slow, and some programs fail under it.
- pons runs each `on: app` site as its own container with a memory limit, a health check, its own network,
  no secrets and no database access unless the entry asks for them, and routes its host to it in Caddy.
- Health alerts and logs like every other container (Constitution IX). Removing the entry removes the
  site.

**In scope:** everything above; runbook entries (add a site, a site that is not healthy, remove a site,
an image with no arm64 build, a build that fails, a site moved between `app` and Pages); a proof with
one site of each of the four kinds.
**Out of scope:** adding a domain to Cloudflare and its wildcard route (terra brief 18, once per domain);
sites only the team may open, which need an Access app from terra each; sites with a database or stored
files, which come later as an option of the entry; fabrica's products, which keep the release path of
brief 6 (staging first, then prod).
**Waiting on:** briefs 2 and 3; terra brief 18 (a wildcard route per domain to `app`'s tunnel, the Pages
token and a registry repository for sites); for sites from source, fabrica's sites workflow; for private
source, brief 10 (fabrica private, with its CI).
**Decided (the owner, 29 Dec 2026), for the spec to confirm:**
- **Pages first.** A static site goes to Pages. The workflow warns when an `on: app` image looks static
  (an `index.html` and only a web server).
- **Memory on `app`.** Hosted programs share at most 1 GB, at most 512 MB each, which keeps about 1 GB of
  `app`'s 6 GB spare after the guide's budget. The workflow refuses an entry that does not fit and says
  how much is left.
- **Builds and Pages publishing in fabrica's CI**, where the constitution puts both, with private logs.
  pons's workflow starts fabrica's sites workflow with a token that can only start fabrica's workflows,
  never push. When the build is done, pons opens the pull request with the pinned digest or commit. The
  owner still starts everything from pons.
- **Pages projects and domains: made by fabrica's sites workflow** the first time a site appears, with a
  token terra issues that is limited to Pages, kept only in that workflow. This needs an amendment to
  pons's and terra's constitutions, linked to this spec.
- **Our CI builds static sites, not Pages' own Git builds**, so only the pinned `ref` is ever published.
- **No staging copy.** Images we did not build are third-party (constitution): pinned by digest, no
  staging copy. Rollback is reverting the entry. A Pages site can be checked at its free preview address
  first.
- **Checks before the pull request.** Refused: no arm64 build, an image over 1 GB, a static folder with
  no `index.html`, a critical known vulnerability that has a fix (Trivy). Warned: a container that runs
  as root.
- **No secrets or databases** for hosted sites in this brief. A later spec adds `secrets:` and
  `database:` when a site needs one.
- **No outside monitors.** The free plan's monitors are for product APIs; hosted programs get the internal
  health alerts by mail.
- **Built in three pull requests:** (a) a program's image on `app`; (b) static sites to Pages, from an
  image or from source; (c) programs from source, built for arm64.

**Changed in the spec (the owner, 30 Dec 2026; `specs/009-hosted-sites/`), which wins over the text above:**
- **Static sites** stay in this brief, but their addresses reach Pages through Caddy on `app`, not through records of
  their own: a token that can add a record could also redirect sign-in and mail. So they stop answering when `app` is
  down. The forwarding is tried first; if it fails, static sites come back to the owner.
- **Merging is the start.** A merged change to the file deploys without a further approval (constitution 1.3.0).
- **Settings.** An entry may pass plain, public settings; anything that looks like a secret is refused.
- **Updates** start beside the old version, which keeps serving until the new one is healthy.
- **A critical vulnerability** may be accepted by name, with a reason, for that exact image.
- **Our own domain** may carry hosted sites, with a warning in every such pull request.
- **The file** is `environments/prod/sites.yml`; the owner opens each pull request from a link the workflow gives.
- **A program's disk is read-only**; the folders it may write are named and held in memory.

**Still open:**
- **Finding the files.** The owner names the folder; the workflow can suggest the usual ones
  (`/usr/share/nginx/html`, `/var/www/html`, `/app/dist`) when it finds an `index.html` there.

## Why
The owner will add more domains to Cloudflare and wants to host software and sites that are not fabrica
products without going through terra, fabrica and pons for each one. Doing the domain part once per
domain in terra and the rest from one entry in pons keeps every site reviewed and pinned while making the
next one a single step.

## Prompt for /specify
Let the owner put any website or API online at a subdomain of one of our domains on Cloudflare by adding
one entry in one file. An entry starts from a Docker image link or from a git repository, and says
whether the site is static files, served by our static site host, or a program, run on the app server.
A workflow takes the link and the subdomain, pins exactly what was given, and opens the pull request;
merging it puts the site online. Static files are taken out of the image, or built from the source
without Docker, and published to the static site host, so nothing runs on our servers. A program given
as an image must have an Arm build; a program given as source, or an image with no Arm build whose
source is known, is built for Arm by the application repository's CI and stored in our registry, since
programs built for another processor cannot be converted. Each program runs on the app server as its
own container with a memory limit, a health check, its own network and no secrets or database access
unless its entry asks for them, and is watched like every other container. Removing the entry removes
the site. Done means: one site of each kind (static from an image, static from source, a program from an
image, a program from source) answers at its subdomain over HTTPS; the static ones run nothing on our
servers; an image with no Arm build and no known source is refused with the reason; an unknown subdomain
gets a not-found page; a program over its memory limit is restarted without affecting the other
containers; removing an entry removes its site and route; and a second run changes nothing. Adding a
domain to Cloudflare and sites only the team may open are not part of this. The cost is zero.
