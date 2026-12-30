# Quickstart: proving hosted sites (spec 009)

Record each step with its run in `docs/proofs/0009-hosted-sites.md`. Anything marked **(owner)** needs the owner's
approval for that specific run. Details: [contracts/](contracts/), [data-model.md](data-model.md).

## Step 2: programs from an image

1. **Checks**: `scripts/checks.sh` passes; the tests cover every refusal of `scripts/sites.py`.
2. **uat (owner)**: create uat in terra, start `server` for `uat` from the branch. It sets up two small public images
   twice (the second run changes nothing), then checks V1 to V6, the not-found page and the return after a reboot.
3. **Before production**: record every existing address with terra's `scripts/address-baseline.sh`.
4. **Production base (owner)**: after the merge, `server` for `prod` (Caddy, firewall), then `monitoring`. The addresses
   answer as before (SC-011). 10 of 10 unused names give the not-found page (SC-005).
5. **First site (owner)**: `site-prepare` with a public image; time it (SC-002). Merge: it answers over HTTPS with
   `X-Pons-Site`. Start `sites` again: 0 changes (SC-009).
6. **Refusals** (SC-004): no Arm build; over 1 GB; a critical finding, then the same accepted; a taken, foreign and
   two-level name; memory that does not fit; a branch as `ref`. Each run fails with its reason and pushes nothing. A
   branch with a setting named `DB_PASSWORD`: `checks` refuses it without its value (use a made-up value).
7. **Drills (owner)**, with a stand-in site beside the first:
   - past its memory limit: back within 1 minute, nothing else restarted (SC-006);
   - connections from inside it: SC-007's list;
   - unhealthy for 10 minutes: the mail names the site; a second mail clears it (SC-010);
   - updates, one good and one that never gets healthy, under steady requests: 0 fail (SC-013).
8. **Removal**: remove the stand-in's entry and merge: not-found page, nothing left on `app`, the first site lost no
   request (SC-008).
9. **`drift`**: no difference.

## Step 3: static sites

1. **V8 first**: one hand-made Pages project behind a temporary route on uat's Caddy, then through the tunnel on an
   unused name (owner). Stop here if it fails.
2. V9 and V10.
3. One site from an image, one from source: both answer; the container lists on both servers are unchanged (SC-001,
   SC-003). A folder without `index.html` is refused.
4. Remove one: its address gives the not-found page, and its `pages.dev` addresses no longer serve it.

## Step 4: programs from source

1. One repository with a Dockerfile: built, pinned, merged, answers (SC-001: 4 of 4).
2. An image with no Arm build plus its source: built from the source, and the pull request says so.
3. terra's clean-up dry run keeps the current and previous digests.

## End

Remove the proof's sites. Search every log and summary for credentials: none. The bill is 0 USD (SC-012).
