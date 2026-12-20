# Contract: what listens, and the firewall

## Listeners added

| Server | What | Address | Reached by |
|---|---|---|---|
| workers | Grafana | `127.0.0.1:3000` | `cloudflared` (terra's route `grafana`, Access: people) |
| workers | Prometheus | `127.0.0.1:9090` | `workers`' Alloy; Grafana on the `monitoring` network |
| workers | Loki | `127.0.0.1:3100` | `workers`' Alloy; Grafana on the `monitoring` network |
| workers | Alertmanager | `127.0.0.1:9093` | Prometheus and Grafana on the `monitoring` network; the deploy's test mail |
| workers | Alloy receiver, metrics | private address, port 12346 | `app`'s Alloy only |
| workers | Alloy receiver, logs | private address, port 12347 | `app`'s Alloy only |
| app, workers | Alloy's own page | `127.0.0.1:12345` | its health check, the deploy |

Ports are set in `inventory/group_vars/all.yml` (`monitoring_receiver_ports`: 12346 metrics, 12347 logs). Nothing else
listens beyond `127.0.0.1`. The server checks from spec 002 (FR-025: "nothing listening that FR-021 forbids") allow
exactly these two on `workers`.

## Firewall changes (`roles/firewall/templates/firewall.nft.j2`)

`workers`, chain `incoming`, after the established-state rule:

```text
ip saddr { <monitoring_senders> } tcp dport { <metrics>, <logs> } accept
```

Every server, chain `forwarded`, before the rule that drops traffic from the outside interface:

```text
tcp dport { <metrics>, <logs> } drop
```

The second rule stops containers on `app` (staging's included) from sending to the receiver. `app`'s Alloy runs in the
host's network, so its traffic is not forwarded and passes.

| Variable | prod `app` | prod `workers` | uat |
|---|---|---|---|
| `monitoring_receiver_ports` | `all.yml` | same | same |
| `monitoring_senders` | `[]` (`all.yml`) | `[app's address]`, from facts | `[private_network]` |

A test renders the template for all three and checks the rules above. The firewall role refuses to write rules on
`workers` with no sender, or with a sender that is not an address.
