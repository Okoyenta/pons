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
**Waiting on:** briefs 2 and 3; terra brief 18 (a wildcard route per domain to `app`'s tunnel); for
images with no arm64 build, a rebuild workflow and one registry repository for sites in fabrica and terra.
**Open questions:**
- **Who may publish to Pages and create its projects.** The constitution gives Pages to fabrica and
  every cloud resource, a Pages project and its custom domain included, to terra. For one place per
  site, the options are: terra gives the sites workflow a token limited to Pages, which creates a project
  and its domain per site (a constitution amendment in pons and terra); or terra creates a Pages project
  per entry in its own list (a second place per Pages site). The token would be a secret in pons's
  `sites` environment, never in a log.
- **Finding the files.** The owner names the folder; the workflow can suggest the usual ones
  (`/usr/share/nginx/html`, `/var/www/html`, `/app/dist`) when it finds an `index.html` there.
- **Staging.** Proposed: no staging copy for these sites; the constitution treats images we did
  not build as third-party, pinned by digest with no staging copy. A site that breaks is fixed by
  reverting its entry.
- **Memory.** `app` has 6 GB for Caddy, every prod and staging API and later Keycloak. The workflow should
  refuse a site whose limit does not fit what is left, and say how much is left.
- **The rebuild.** How the workflow in pons starts the rebuild in fabrica without pons holding a
  credential that can write to fabrica, since pons is public: the owner starts fabrica's workflow, or pons
  only reports that a rebuild is needed.
- **Trust.** These containers run next to the prod APIs. Which checks run before merge: image size, the
  user it runs as, a vulnerability scan.
- **The apex.** `mybrand.com` itself, not only its subdomains, needs its own record from terra.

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
