"""The firewall file: a missing rule here locks everyone out, so it must not get as far as a server.

Rendered as Ansible renders it, for each kind of server: app, workers (which receives monitoring data) and uat.
"""

import re
import unittest
from pathlib import Path

import jinja2

ROOT = Path(__file__).resolve().parent.parent
PORTS = {"metrics": 12346, "logs": 12347}
SERVERS = {
    "app": {"private_network": "10.10.0.0/16", "monitoring_senders": [], "database_clients": [], "cache_clients": []},
    "workers": {
        "private_network": "10.10.0.0/16",
        "monitoring_senders": ["10.10.1.137"],
        "database_clients": ["10.10.1.137"],
        "cache_clients": ["10.10.1.137"],
    },
    "uat": {
        "private_network": "10.20.0.0/16",
        "monitoring_senders": ["10.20.0.0/16"],
        "database_clients": ["10.20.0.0/16"],
        "cache_clients": ["10.20.0.0/16"],
    },
}
CACHE_STORES = {"prod": {"port": 6380}, "staging": {"port": 6381}}


def render(server):
    environment = jinja2.Environment(
        loader=jinja2.FileSystemLoader(ROOT / "roles/firewall/templates"),
        trim_blocks=True,
        undefined=jinja2.StrictUndefined,
        keep_trailing_newline=True,
    )
    variables = SERVERS[server] | {
        "monitoring_receiver_ports": PORTS,
        "cache_stores": CACHE_STORES,
        "ansible_facts": {"default_ipv4": {"interface": "enp0s6"}},
    }
    return environment.get_template("firewall.nft.j2").render(variables)


def chain(rules, name):
    body = rules.split(f"chain {name} {{", 1)[1].split("\n\t}", 1)[0]
    return [line.strip() for line in re.sub(r"#.*", "", body).splitlines() if line.strip()]


class FirewallRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = {server: render(server) for server in SERVERS}
        cls.incoming = {server: chain(rules, "incoming") for server, rules in cls.rules.items()}
        cls.forwarded = {server: chain(rules, "forwarded") for server, rules in cls.rules.items()}

    def test_everything_else_is_dropped(self):
        for server, incoming in self.incoming.items():
            with self.subTest(server=server):
                self.assertEqual(incoming[0], "type filter hook input priority filter; policy drop;")

    def test_administrative_access_always_gets_in(self):
        for server, incoming in self.incoming.items():
            with self.subTest(server=server):
                for rule in (
                    'iif "lo" accept',
                    f"ip saddr {SERVERS[server]['private_network']} tcp dport 22 accept",
                    "ip saddr 169.254.0.0/16 accept",
                    "ct state established,related accept",
                    "udp sport 67 udp dport 68 accept",
                ):
                    self.assertIn(rule, incoming)
                # Nothing may drop traffic before these are reached.
                self.assertFalse([line for line in incoming[1:] if not line.endswith("accept")])

    def test_only_login_and_monitoring_data_are_open_to_other_machines(self):
        receiver = "tcp dport { 12346, 12347 } accept"
        expected = {
            "app": ["tcp dport 22 accept"],
            "workers": ["tcp dport 22 accept", receiver],
            "uat": ["tcp dport 22 accept", receiver],
        }
        for server, incoming in self.incoming.items():
            with self.subTest(server=server):
                self.assertEqual(re.findall(r"tcp dport .*", "\n".join(incoming)), expected[server])

    def test_monitoring_data_only_from_the_senders(self):
        self.assertIn("ip saddr 10.10.1.137 tcp dport { 12346, 12347 } accept", self.incoming["workers"])
        self.assertIn("ip saddr 10.20.0.0/16 tcp dport { 12346, 12347 } accept", self.incoming["uat"])
        self.assertFalse([line for line in self.incoming["app"] if "12346" in line])

    def test_the_senders_are_checked_before_the_rules_are_written(self):
        tasks = (ROOT / "roles/firewall/tasks/main.yml").read_text(encoding="utf-8")
        self.assertLess(
            tasks.index("Check the addresses that may send monitoring data"), tasks.index("Write the rules")
        )
        self.assertIn("monitoring_senders | length > 0 or 'role_workers' not in group_names", tasks)
        self.assertLess(
            tasks.index("Check the addresses that may reach the AI database"), tasks.index("Write the rules")
        )
        self.assertIn("database_clients | length > 0 or 'role_workers' not in group_names", tasks)
        self.assertLess(tasks.index("Check the addresses that may reach the caches"), tasks.index("Write the rules"))
        self.assertIn("cache_clients | length > 0 or 'role_workers' not in group_names", tasks)

    def test_other_tables_are_left_alone(self):
        for text in self.rules.values():
            rules = re.sub(r"#.*", "", text)
            self.assertNotIn("flush", rules)
            self.assertEqual(re.findall(r"delete .*", rules), ["delete table inet pons"])
        service = (ROOT / "roles/firewall/tasks/main.yml").read_text(encoding="utf-8")
        self.assertNotIn("ExecStop", service)

    def test_the_ai_database_only_from_its_clients(self):
        # Spec 004, contracts/network.md: above the drop of traffic from another machine to a container.
        for server in ("workers", "uat"):
            with self.subTest(server=server):
                forwarded = self.forwarded[server]
                rule = f"ip saddr {SERVERS[server]['database_clients'][0]} tcp dport 5432 accept"
                self.assertIn(rule, forwarded)
                self.assertLess(forwarded.index(rule), forwarded.index('iifname "enp0s6" drop'))
        self.assertFalse([line for line in self.forwarded["app"] if "5432" in line])

    def test_the_caches_only_from_their_clients(self):
        # Spec 007: Docker has changed the port to the container's by the time the forward chain sees it, so the rule
        # matches the port the client asked for; above the drop of traffic from another machine to a container.
        for server in ("workers", "uat"):
            with self.subTest(server=server):
                forwarded = self.forwarded[server]
                rule = f"ip saddr {SERVERS[server]['cache_clients'][0]} ct original proto-dst {{ 6380, 6381 }} accept"
                self.assertIn(rule, forwarded)
                self.assertLess(forwarded.index(rule), forwarded.index('iifname "enp0s6" drop'))
                self.assertEqual([line for line in forwarded if "6380" in line or "6379" in line], [rule])
        self.assertFalse([line for line in self.forwarded["app"] if "6380" in line])
        self.assertFalse([line for line in self.incoming["workers"] if "6380" in line or "6381" in line])

    def test_hosted_sites_reach_nothing_of_ours(self):
        # Spec 009, research.md R9: straight after the answers, so that no line that lets something through comes first.
        ours = "{ 10.0.0.0/8, 100.64.0.0/10, 169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16 }"
        for server, forwarded in self.forwarded.items():
            with self.subTest(server=server):
                first = forwarded.index("ct state established,related accept")
                self.assertEqual(first, 1)
                self.assertEqual(
                    forwarded[first + 1 : first + 3],
                    [
                        'iifname "site-*" ip daddr 169.254.169.254 meta l4proto { tcp, udp } th dport 53 accept',
                        f'iifname "site-*" ip daddr {ours} drop',
                    ],
                )

    def test_containers(self):
        order = [
            "ct state established,related accept",
            "tcp dport { 12346, 12347 } drop",
            'iifname "enp0s6" drop',
            "ip daddr 169.254.169.254 meta l4proto { tcp, udp } th dport 53 accept",
            "ip daddr 169.254.0.0/16 drop",
        ]
        for server, forwarded in self.forwarded.items():
            with self.subTest(server=server):
                rest = [line for line in forwarded if not line.startswith(("ip saddr 10.", 'iifname "site-*"'))]
                self.assertEqual(rest[-5:], order)


if __name__ == "__main__":
    unittest.main()
