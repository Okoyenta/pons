# Quickstart: proving Repository and Access

Names and messages: [contracts/commands.md](contracts/commands.md). Record the results in
`docs/proofs/0001-repository-and-access.md`. Never paste a secret, token or private key there.

## Owner's steps

| # | Step | When |
|---|---|---|
| O1 | In terra, `terraform -chdir=bootstrap output compartment_ids` and `vault_ids`. They are not secret; paste the prod, uat and dev values into the pull request or the chat | before PR 2 |
| O2 | Make the five keys (below) and share only the five **public** halves | before PR 2 |
| O3 | Make `checks` required on `main`, or approve the agent doing it | after PR 1 merges |
| O4 | Approve the `prod` and `shared` runs in GitHub | proofs 4 and 9 |
| O5 | Start dev with terra's `dev` workflow, and stop it afterwards | proof 5 |

### O2: making the keys

With age 1.4.0 or later (older versions make a kind of key the checks refuse), in Git Bash, in a folder
outside every repository and not synced to a cloud drive:

```bash
for k in staging prod shared dev recovery; do age-keygen -o "$k.txt"; done   # prints the public halves
for e in staging prod shared dev; do
  grep '^AGE-SECRET-KEY-' "$e.txt" | gh secret set SOPS_AGE_KEY --repo Okoyenta/pons --env "$e"
done
```

Copy `recovery.txt` to at least two offline places, one of them off this laptop (for example a USB stick and
a printed copy). Run proof 10 **before** deleting anything. Then delete all five files.

## Proofs

### Checks (PR 1)

1. **Clean change**: PR 1 itself is green in under 5 minutes (SC-001, SC-003).
2. **Deliberate faults**: the script tests cover the four secrets-file faults. One throwaway pull request
   shows a formatting, a lint and a syntax fault, plus a readable test value in `secrets/dev.sops.yaml`.
   Use a made-up value: the branch is public. Expected: red, each fault named, the value not printed.
3. **Merge refused**: after O3, try to merge that pull request. Expected: GitHub refuses (SC-002). Close it.

### Connection (PR 2 merged)

4. Run `connect.yml` from `main` for `staging`, `prod` and `shared`. Expected: `prod-app` and `prod-workers`
   reached, 0 changed, under 10 minutes each (SC-004). Settles V1 and V2.
5. With dev started (O5), run it for `dev`. Expected: `dev-dev` reached (SC-005). Stop dev, run it again.
   Expected: `listing:` failure that says how to start it.
6. From a scratch branch, run it for `uat` with no uat server. Expected: `listing:` failure naming `uat` (SC-006).
7. From the same branch, run it for the other four. Expected: GitHub refuses all four before any step (SC-008).
8. Start `staging` from `main` twice within a minute. Expected: the second starts work after the first ends
   (SC-010). Then start `prod`, leave it waiting for approval, and start `staging`: record whether staging
   waits (V3).

### Keys and refusals (PR 2 merged)

9. Run `credentials-proof.yml` with `keys`. Expected: 4 of 16 pairs open, each environment only its own (SC-009).
10. On the laptop: `SOPS_AGE_KEY_FILE=<path>/recovery.txt scripts/keys-proof.sh recovery`. Expected: all 4 open.
11. From the scratch branch, run `credentials-proof.yml` with `refusals`. Expected: every attempt refused,
    every control works (SC-007).

### Afterwards

12. Download the log of every run above and search it for key headers, `AGE-SECRET-KEY`, `client_secret` and
    long random strings. Expected: none (SC-011).
13. Record the two server listings in row 19 of terra's proof 0011, by a pull request in terra.
