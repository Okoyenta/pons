# Contract: what runs on `app`

## Container

As research R6 to R8: image by digest, `127.0.0.1:<port>` only, `read_only`, in-memory folders, dropped rights,
`no-new-privileges`, memory without swap, processor and process limits, `restart: unless-stopped`, labels `pons.site` and
`pons.config`. Never: a host folder, a volume, another network, the Docker socket, `privileged`.

## Firewall (`roles/firewall`, forward chain, after `established` and before every other rule)

```text
iifname "site-*" ip daddr 169.254.169.254 meta l4proto { tcp, udp } th dport 53 accept
iifname "site-*" ip daddr { 10.0.0.0/8, 100.64.0.0/10, 169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16 } drop
```

`tests/test_firewall_rules.py` checks the content and the order.

## Caddy

One file per site. A program:

```text
http://<host> {
	bind 127.0.0.1
	header X-Pons-Site <name>
	reverse_proxy 127.0.0.1:<port>
}
```

A static site (step 3) forwards to `https://<published>` with that host name, the header changes of research R13, and
the same `X-Pons-Site`.

The live slot is read from the port. `Caddyfile.j2`'s last block answers an unknown name with a short not-found page, status 404, which names no site and no
company detail. `caddy validate` runs before every reload, and the old file is put back if it fails.

## Alerts

| Alert | When | Severity | Runbook |
|---|---|---|---|
| `SiteUnhealthy` (new) | `pons_site_unhealthy == 1` for 5 minutes | warning | `site-unhealthy` |
| `ServiceDown` | An expected `site-*` container is gone for 5 minutes | as today | `service-down` |
| `ServiceRestarting` | More than 3 starts in 15 minutes | as today | `service-restarting` |

Logs reach Loki through Alloy as for every container. Labels are the project and service only.

## Runbook entries

`site-add`, `site-update`, `site-remove`, `site-unhealthy`, `site-refused`, `site-memory-full`, `site-name-taken`,
`site-secret-pasted`; with step 3 `site-static`, `fabrica-token-renew`; with step 4 `site-build-failed`,
`site-no-arm-build`.
