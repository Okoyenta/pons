# Contract: what pons asks of every image (linked fabrica change)

fabrica's guide, "The runtime contract with pons", with these corrections. A fabrica pull request makes them.

| Rule | pons needs |
|---|---|
| Architecture | single-platform `linux/arm64`; the deploy refuses others |
| Health | `GET /health` answering 200 with `"status":"ok"` (terra's monitor expects it; the guide says `/healthz`). A Docker `HEALTHCHECK` in the image, or the app's configuration gives one |
| Workers | the same health check, inside the container; no port published |
| Port | listens on `PORT`; pons publishes it on `127.0.0.1` only (APIs) |
| Metrics | `GET /metrics` on the port named in configuration |
| Migration | a command in the image, idempotent, expand-only; exit 0 on success, anything else is a failure. pons runs it once, before the switch, with the same environment variables as the API |
| Settings | environment variables only: `APP_ENV`, `PORT`, `DATABASE_URL`, `LOG_LEVEL`, and those the app's configuration lists |
| Logs | JSON lines on stdout; no secret, no personal data |
| Fingerprint | the release bot hands pons the digest; one pull request per staging change, the staging version file only |
| Promotions | a separate pull request for prod (Constitution III); the guide's single pull request for both files is wrong |
| Deploy labels | still fabrica's, for people; they no longer protect what pons runs ([registry-cleanup.md](registry-cleanup.md)) |

## The test image `fabrica/pons-test`

| Release | Behaviour | Used for |
|---|---|---|
| `1` | good; migration creates table `probe` | first staging deploy, promotion |
| `2` | good; migration adds a nullable column | second deploy, rollback to `1` |
| `3` | migration exits 1 before changing anything | failed database change |
| `4` | starts, `/health` never answers ok | never healthy |
| `5` | good, same as `2` with a new label | never deployed to staging: refused promotion |

API by default, worker with `worker`, `migrate` with `migrate`. `/health` reports the release. Under 64 MB each.

Every release also carries a `probe` command, for the isolation proof (SC-009, `playbooks/deploy-proof.yml`), run by
`docker exec` inside the staging API container. It prints one word (`connected` or `refused`) and never a value:

| Command | Does | Exit |
|---|---|---|
| `probe connect <host> <port>` | opens a TCP connection, 3-second timeout | 0 connected, 1 refused or timed out |
| `probe login <database>` | connects with `DATABASE_URL`'s user, password and server to `<database>` instead | 0 logged in, 1 refused |

Anything else, or bad arguments: exit 2.
