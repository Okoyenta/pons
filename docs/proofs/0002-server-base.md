# Proof 0002: server base

Spec 002 (`specs/002-server-base`); the numbered steps are in its `quickstart.md`. Times are UTC.
Never paste a secret, token or private key here.

| # | What | Expected | Result |
|---|---|---|---|
| 1 | `connect` from `main` for `staging`, with the new facts | both servers reported, 0 changed | 2026-12-16 20:18, [run 49894866089](https://github.com/Okoyenta/pons/actions/runs/49894866089): as expected. It settled V1 to V4 in `research.md` |
| 2 | `server` for `prod` with nothing in it | a preview, then a wait for approval, then 0 changes | [run 49895428626](https://github.com/Okoyenta/pons/actions/runs/49895428626): the preview said "No changes on prod-app, prod-workers" and the run then waited for the owner. The approval and the run itself are still to come |

`uat-tested` has been required on `main`, administrators included, since 2026-12-16, set by the agent with the
owner's approval. The setting was read back.
