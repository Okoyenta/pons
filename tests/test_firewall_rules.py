"""The firewall file: a missing rule here locks everyone out, so it must not get as far as a server."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class FirewallRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = (ROOT / "roles/firewall/templates/firewall.nft.j2").read_text(encoding="utf-8")
        cls.rules = re.sub(r"#.*", "", text)
        cls.incoming = cls.chain("incoming")
        cls.forwarded = cls.chain("forwarded")

    @classmethod
    def chain(cls, name):
        body = cls.rules.split(f"chain {name} {{", 1)[1].split("\n\t}", 1)[0]
        return [line.strip() for line in body.splitlines() if line.strip()]

    def test_everything_else_is_dropped(self):
        self.assertEqual(self.incoming[0], "type filter hook input priority filter; policy drop;")

    def test_administrative_access_always_gets_in(self):
        for rule in (
            'iif "lo" accept',
            "ip saddr {{ private_network }} tcp dport 22 accept",
            "ip saddr 169.254.0.0/16 accept",
            "ct state established,related accept",
            "udp sport 67 udp dport 68 accept",
        ):
            self.assertIn(rule, self.incoming)
        # Nothing may drop traffic before these are reached.
        self.assertFalse([line for line in self.incoming[1:] if not line.endswith("accept")])

    def test_only_login_is_open_to_other_machines(self):
        self.assertEqual(re.findall(r"tcp dport .*", "\n".join(self.incoming)), ["tcp dport 22 accept"])

    def test_other_tables_are_left_alone(self):
        self.assertNotIn("flush", self.rules)
        self.assertEqual(re.findall(r"delete .*", self.rules), ["delete table inet pons"])
        service = (ROOT / "roles/firewall/tasks/main.yml").read_text(encoding="utf-8")
        self.assertNotIn("ExecStop", service)

    def test_containers(self):
        order = [
            'iifname "{{ ansible_facts.default_ipv4.interface }}" drop',
            "ip daddr 169.254.169.254 meta l4proto { tcp, udp } th dport 53 accept",
            "ip daddr 169.254.0.0/16 drop",
        ]
        self.assertEqual(self.forwarded[-3:], order)


if __name__ == "__main__":
    unittest.main()
