# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
FILTER = ROOT / "plugins" / "filter" / "node_lan.py"

_spec = importlib.util.spec_from_file_location("xvpn_node_lan_filter", FILTER)
node_lan = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(node_lan)

from ansible.errors import AnsibleFilterError  # noqa: E402

own = node_lan.node_own_cidrs


def facts(**changes):
    base = {
        "all_ipv4_addresses": ["203.0.113.20", "10.0.0.5"],
        "all_ipv6_addresses": ["2001:db8:1::20", "fd00:77::1", "fe80::1"],
        "interfaces": ["eth0", "lo"],
        "eth0": {
            "ipv6": [
                {"address": "2001:db8:1::20", "prefix": "64", "scope": "global"},
                {"address": "fd00:77::1", "prefix": "64", "scope": "global"},
                {"address": "fe80::1", "prefix": "64", "scope": "link"},
            ]
        },
    }
    base.update(changes)
    return base


def v6_iface(address, prefix):
    return {
        "all_ipv4_addresses": ["10.0.0.5"],
        "all_ipv6_addresses": [address],
        "interfaces": ["eth0"],
        "eth0": {"ipv6": [{"address": address, "prefix": str(prefix), "scope": "global"}]},
    }


class OwnCidrsTest(unittest.TestCase):
    def test_exact_sorted_list(self):
        self.assertEqual(
            own(facts(), "203.0.113.7"),
            [
                "10.0.0.5/32",
                "127.0.0.0/8",
                "203.0.113.7/32",
                "203.0.113.20/32",
                "::1/128",
                "2001:db8:1::/64",
                "fd00:77::/64",
            ],
        )

    def test_slaac_rotation_changes_nothing(self):
        rotated = facts()
        rotated["all_ipv6_addresses"] = rotated["all_ipv6_addresses"] + ["2001:db8:1::abcd"]
        rotated["eth0"] = {
            "ipv6": rotated["eth0"]["ipv6"] + [{"address": "2001:db8:1::abcd", "prefix": "64", "scope": "global"}]
        }
        self.assertEqual(own(rotated, "203.0.113.7"), own(facts(), "203.0.113.7"))

    def test_address_without_interface_data_is_a_host_route(self):
        f = facts()
        f["all_ipv6_addresses"] = f["all_ipv6_addresses"] + ["2001:db8:9::9"]
        self.assertIn("2001:db8:9::9/128", own(f))

    def test_cap_48_becomes_64(self):
        got = own(v6_iface("2001:db8:a:b::5", 48))
        self.assertIn("2001:db8:a:b::/64", got)
        self.assertNotIn("2001:db8:a::/48", got)

    def test_cap_56_becomes_64(self):
        self.assertIn("2001:db8:c:d::/64", own(v6_iface("2001:db8:c:d::5", 56)))

    def test_cap_64_unchanged(self):
        self.assertIn("2001:db8:e:f::/64", own(v6_iface("2001:db8:e:f::5", 64)))

    def test_longer_prefix_stays(self):
        self.assertIn("2001:db8:1:2:3::/80", own(v6_iface("2001:db8:1:2:3::5", 80)))

    def test_fact_order_is_irrelevant(self):
        shuffled = facts()
        shuffled["all_ipv4_addresses"] = list(reversed(shuffled["all_ipv4_addresses"]))
        shuffled["all_ipv6_addresses"] = list(reversed(shuffled["all_ipv6_addresses"]))
        shuffled["eth0"] = {"ipv6": list(reversed(shuffled["eth0"]["ipv6"]))}
        self.assertEqual(own(shuffled, "203.0.113.7"), own(facts(), "203.0.113.7"))

    def test_public_ip_equal_to_interface_address_appears_once(self):
        got = own(facts(), "203.0.113.20")
        self.assertEqual(got.count("203.0.113.20/32"), 1)

    def test_empty_public_ip_is_not_added(self):
        self.assertEqual(own(facts(), ""), own(facts()))
        self.assertNotIn("0.0.0.0/32", own(facts(), "  "))

    def test_bad_public_ip_names_the_variable(self):
        with self.assertRaises(AnsibleFilterError) as ctx:
            own(facts(), "not-an-ip")
        self.assertIn("xvpn_public_ip", str(ctx.exception))

    def test_missing_ipv4_facts_ask_to_gather_facts(self):
        f = facts()
        del f["all_ipv4_addresses"]
        with self.assertRaises(AnsibleFilterError) as ctx:
            own(f)
        self.assertIn("gather facts", str(ctx.exception))

    def test_empty_facts_ask_to_gather_facts(self):
        with self.assertRaises(AnsibleFilterError) as ctx:
            own({})
        self.assertIn("gather facts", str(ctx.exception))

    def test_ipv6_disabled_host(self):
        got = own({"all_ipv4_addresses": ["10.0.0.5"], "interfaces": ["eth0"], "eth0": {}})
        self.assertEqual(got, ["10.0.0.5/32", "127.0.0.0/8", "::1/128"])


if __name__ == "__main__":
    unittest.main()
