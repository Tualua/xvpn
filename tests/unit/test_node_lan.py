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
lan_errors = node_lan.node_lan_errors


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

    def test_bad_ipv4_fact_is_a_filter_error(self):
        with self.assertRaises(AnsibleFilterError) as ctx:
            own({"all_ipv4_addresses": ["10.0.0.5", "not-an-ip"]})
        self.assertIn("not-an-ip", str(ctx.exception))

    def test_ipv6_entry_without_address_is_a_filter_error(self):
        f = facts(eth0={"ipv6": [{"prefix": "64"}]})
        with self.assertRaises(AnsibleFilterError) as ctx:
            own(f)
        self.assertIn("eth0", str(ctx.exception))

    def test_bad_ipv6_address_is_a_filter_error(self):
        f = facts(eth0={"ipv6": [{"address": "zz::1", "prefix": "64"}]})
        with self.assertRaises(AnsibleFilterError) as ctx:
            own(f)
        self.assertIn("zz::1", str(ctx.exception))

    def test_ipv6_disabled_host(self):
        got = own({"all_ipv4_addresses": ["10.0.0.5"], "interfaces": ["eth0"], "eth0": {}})
        self.assertEqual(got, ["10.0.0.5/32", "127.0.0.0/8", "::1/128"])


BLOCKED = [
    "127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "169.254.0.0/16",
    "0.0.0.0/8", "::1/128", "::/128", "fc00::/7", "fe80::/10",
]
OWN = ["127.0.0.0/8", "10.0.0.5/32", "10.77.0.5/32", "203.0.113.20/32", "::1/128"]
V6_MSG = "IPv6 LAN subnets are not supported in v1"


def group(domains=("corp.test",), servers=("10.77.0.2",)):
    return {"domains": list(domains), "servers": list(servers)}


def errs(lan, dns=None, upstreams=("10.0.0.53",), own_cidrs=OWN):
    return lan_errors(lan, [] if dns is None else dns, BLOCKED, own_cidrs, list(upstreams))


class LanErrorsTest(unittest.TestCase):
    def one(self, errors, variable, text=None):
        self.assertEqual(len(errors), 1, errors)
        self.assertTrue(errors[0].startswith(variable), errors)
        if text:
            self.assertIn(text, errors[0])

    def test_valid_single_lan(self):
        self.assertEqual(errs(["10.77.0.0/24"]), [])

    def test_empty_lists_mean_no_lan(self):
        self.assertEqual(errs([], []), [])

    def test_none_lan_names_the_variable(self):
        self.one(errs(None), "xvpn_node_lan_cidrs")

    def test_adjacent_cidrs_are_kept(self):
        self.assertEqual(errs(["10.0.0.0/25", "10.0.0.128/25"]), [])

    def test_duplicate_cidr(self):
        self.one(errs(["10.77.0.0/24", "10.77.0.0/24"]), "xvpn_node_lan_cidrs", "duplicate")

    def test_overlapping_cidrs_name_both(self):
        errors = errs(["10.0.0.0/8", "10.1.0.0/16"])
        self.one(errors, "xvpn_node_lan_cidrs", "10.0.0.0/8")
        self.assertIn("10.1.0.0/16", errors[0])

    def test_host_bits(self):
        self.one(errs(["10.77.0.1/24"]), "xvpn_node_lan_cidrs", "10.77.0.1/24")

    def test_public_range(self):
        self.one(errs(["8.8.8.0/24"]), "xvpn_node_lan_cidrs", "8.8.8.0/24")

    def test_supernet(self):
        self.one(errs(["0.0.0.0/0"]), "xvpn_node_lan_cidrs", "0.0.0.0/0")

    def test_loopback_overlap(self):
        self.one(errs(["127.9.0.0/24"]), "xvpn_node_lan_cidrs", "overlaps the loopback range 127.0.0.0/8")

    def test_unspecified_overlap(self):
        self.one(errs(["0.0.0.0/8"]), "xvpn_node_lan_cidrs", "overlaps the unspecified range 0.0.0.0/8")

    def test_link_local_metadata_overlap(self):
        self.one(errs(["169.254.169.254/32"]), "xvpn_node_lan_cidrs", "the link-local range 169.254.0.0/16")
        self.one(errs(["169.254.0.0/16"]), "xvpn_node_lan_cidrs", "cloud metadata service")

    def test_cgnat_stays_allowed(self):
        self.assertEqual(errs(["100.64.0.0/10"]), [])

    def test_ipv6_ula_cidr(self):
        self.one(errs(["fd00:77::/64"]), "xvpn_node_lan_cidrs", V6_MSG)

    def test_ipv6_link_local_cidr(self):
        self.one(errs(["fe80::/64"]), "xvpn_node_lan_cidrs", V6_MSG)

    def test_ipv6_documentation_cidr(self):
        self.one(errs(["2001:db8::/32"]), "xvpn_node_lan_cidrs", V6_MSG)

    def test_dns_without_lan(self):
        self.one(errs([], [group()]), "xvpn_node_lan_dns", "xvpn_node_lan_cidrs")

    def test_empty_dns_with_empty_lan(self):
        self.assertEqual(errs([], []), [])

    def test_group_with_empty_domains(self):
        self.one(errs(["10.77.0.0/24"], [group(domains=())]), "xvpn_node_lan_dns")

    def test_group_with_empty_servers(self):
        self.one(errs(["10.77.0.0/24"], [group(servers=())]), "xvpn_node_lan_dns")

    def _bad_domain(self, domain):
        self.one(errs(["10.77.0.0/24"], [group(domains=(domain,))]), "xvpn_node_lan_dns", domain)

    def test_domain_uppercase(self):
        self._bad_domain("Corp.test")

    def test_domain_trailing_dot(self):
        self._bad_domain("corp.test.")

    def test_domain_matcher_prefix(self):
        self._bad_domain("domain:corp.test")

    def test_domain_regexp_matcher(self):
        self._bad_domain("regexp:.*")

    def test_domain_geosite_matcher(self):
        self._bad_domain("geosite:cn")

    def test_domain_punycode_passes(self):
        self.assertEqual(errs(["10.77.0.0/24"], [group(domains=("xn--80ak6aa92e.test",))]), [])

    def test_single_label_domain_passes(self):
        self.assertEqual(errs(["10.77.0.0/24"], [group(domains=("corp",))]), [])

    def test_duplicate_domain_across_groups(self):
        dns = [group(("corp.test",), ("10.77.0.2",)), group(("corp.test",), ("10.77.0.3",))]
        self.one(errs(["10.77.0.0/24"], dns), "xvpn_node_lan_dns", "corp.test")

    def test_nested_domains_name_both(self):
        dns = [group(("corp.test",), ("10.77.0.2",)), group(("a.corp.test",), ("10.77.0.3",))]
        errors = errs(["10.77.0.0/24"], dns)
        self.one(errors, "xvpn_node_lan_dns", "a.corp.test")
        self.assertIn("corp.test", errors[0])

    def test_no_upstreams_name_resolv_conf(self):
        self.one(errs(["10.77.0.0/24"], [group()], upstreams=()), "xvpn_node_lan_dns", "/etc/resolv.conf")

    def test_non_ip_upstream_is_named(self):
        self.one(errs(["10.77.0.0/24"], [group()], upstreams=("resolver1",)), "xvpn_node_lan_dns", "resolver1")

    def test_ipv4_and_ipv6_upstreams_pass(self):
        self.assertEqual(errs(["10.77.0.0/24"], [group()], upstreams=("10.0.0.53", "fd00::53")), [])

    def test_loopback_upstream_passes(self):
        self.assertEqual(errs(["10.77.0.0/24"], [group()], upstreams=("127.0.0.53",)), [])

    def test_upstream_with_zone_id_fails(self):
        self.one(
            errs(["10.77.0.0/24"], [group()], upstreams=("fe80::1%eth0",)),
            "xvpn_node_lan_dns",
            "zone id",
        )

    def test_server_equal_to_resolv_conf_nameserver(self):
        self.one(
            errs(["10.77.0.0/24"], [group(servers=("10.77.0.2",))], upstreams=("10.77.0.2",)),
            "xvpn_node_lan_dns",
            "also a resolv.conf nameserver",
        )

    def test_server_outside_lan(self):
        self.one(errs(["10.77.0.0/24"], [group(servers=("10.99.0.53",))]), "xvpn_node_lan_dns", "10.99.0.53")

    def test_server_is_own_address(self):
        self.one(errs(["10.77.0.0/24"], [group(servers=("10.77.0.5",))]), "xvpn_node_lan_dns", "10.77.0.5")

    def test_server_is_not_an_ip(self):
        self.one(errs(["10.77.0.0/24"], [group(servers=("dns1",))]), "xvpn_node_lan_dns", "dns1")

    def test_ipv6_server(self):
        self.one(errs(["10.77.0.0/24"], [group(servers=("fd00:77::53",))]), "xvpn_node_lan_dns", V6_MSG)

    def test_local_domain_passes(self):
        self.assertEqual(errs(["10.77.0.0/24"], [group(domains=("corp.local",))]), [])


if __name__ == "__main__":
    unittest.main()
