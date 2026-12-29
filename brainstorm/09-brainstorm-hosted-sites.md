# Brief 9: Host any Docker image at an address

## Goal
Let the owner put a website or API that is not one of fabrica's products online from a Docker image
link, at a subdomain of any domain on Cloudflare, with one entry in one place.

## What
- One file in pons, for example `sites.yml`, with one entry per site:

  ```yaml
  sites:
    blog:
      image: ghcr.io/someone/blog:1.4     # any public Docker image link
      host: blog.mybrand.com              # a subdomain of a domain terra has set up
      port: 3000
      health: /                           # a page that must answer
      memory: 256M
    docs:
      image: ghcr.io/someone/docs-site:2.0
      host: docs.mybrand.com
      on: pages                           # static files: publish to Cloudflare Pages, not app
      files: /usr/share/nginx/html        # the folder inside the image that holds the site
  ```

- **Static websites go to Cloudflare Pages when the entry says `on: pages`.** The workflow takes the
  folder named by `files` out of the image, checks that it holds an `index.html` and stays within Pages'
  limits (number of files, size of each), and publishes it to the site's Pages project with its own
  subdomain. Nothing runs on `app` and no memory is used there. Without `on: pages` the site runs on
  `app` as below.

- A workflow the owner starts with the link and the subdomain. It finds the image's exact digest, checks
  that the image has an arm64 build and opens the pull request that adds or changes the entry. The owner
  only merges it. Merging deploys it.
- **Images with no arm64 build.** An amd64 image cannot be converted: its programs are compiled for
  another processor. When the image has no arm64 build, the workflow rebuilds it for arm64 from its
  source (a git repository with a Dockerfile), in fabrica's CI, since pons builds no images
  (constitution). The result is stored in our registry and the entry points at it by digest. Running an
  amd64 image under emulation was considered and rejected: slow, and some programs fail under it.
- pons runs each site on `app` as its own container with a memory limit, a health check, its own network,
  no secrets and no database access unless the entry asks for them, and routes its host to it in Caddy.
- Health alerts and logs like every other container (Constitution IX). Removing the entry removes the
  site.

**In scope:** everything above; runbook entries (add a site, a site that is not healthy, remove a site,
an image with no arm64 build, a site moved between `app` and Pages); a proof with one real site on
`app` and one on Pages.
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
Let the owner put any website or API online from a Docker image link, at a subdomain of one of our
domains on Cloudflare, by adding one entry in one file. A workflow takes the link and the subdomain,
pins the image to its exact digest, checks that it runs on our Arm servers, and opens the pull request;
when the entry says the site is static, its files are taken out of the image and published to our
static site host instead of running on a server;
merging it puts the site online. An image with no Arm build is rebuilt for Arm from its source by the
application repository's CI and stored in our registry, because programs built for another processor
cannot be converted. Each site runs on the app server as its own container with a memory limit, a health
check, its own network and no secrets or database access unless its entry asks for them, and the site is
watched like every other container. Removing the entry removes the site. Done means: a public image
added by one entry answers at its subdomain over HTTPS; a static site marked for the static host is
served from there with nothing running on our servers; an image with no Arm build is refused with the
reason, or rebuilt from its source and then served; an unknown subdomain gets a not-found page; a site
over its memory limit is restarted without affecting the other containers; removing the entry removes
the site and its route; and a second run changes nothing. Adding a domain to Cloudflare and sites only
the team may open are not part of this. The cost is zero.
