# Contract: images the registry's clean-up keeps for pons (linked terra change)

Decided by the owner on 2026-12-24 (spec FR-024). terra changes its clean-up and `docs/pons/image-registry.md`; pons keeps
the files in this form. A change to either side is a linked pull request in both.

## What terra's clean-up keeps, in addition to its current rules

For each of `environments/staging/versions.yml` and `environments/prod/versions.yml` on pons's `main`
(`https://github.com/Okoyenta/pons`, public):

1. every `images.<image>.digest` in the file now;
2. per image, the `digest` the entry held immediately before its current value, found in the file's history
   (`git log -p --first-parent main`). An entry that has never changed has none.

The repository of `<image>` is `registry_repositories[<image>]`.

## Failure rule

If the clean-up cannot read pons's files (network, format), it deletes nothing that run and warns, as it does when the
registry cannot be listed.

## pons's side

- `scripts/versions.py --protected` prints the same set, so terra's test can compare against it.
- `drift` checks daily that every protected digest can still be fetched; a missing one is reported (FR-025).

## Proof

terra: a branch of the clean-up, in dry-run, lists the pons-test digests named by pons's files as kept, including one older
than 30 days and outside the newest 5. pons: quickstart step 12.
