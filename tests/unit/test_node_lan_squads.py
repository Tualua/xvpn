# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import importlib.util
import ipaddress
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


node_lan = _load("xvpn_node_lan_filter", "plugins/filter/node_lan.py")
squads = _load("xvpn_node_lan_squads_filter", "plugins/filter/node_lan_squads.py")

BLOCKED = ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"]
OWN = ["127.0.0.0/8", "10.77.0.1/32"]
TWO = {"lan-a": ["10.77.0.0/24"], "lan-b": ["10.78.0.0/24"]}


def errors(raw, dns=None, own=OWN, upstreams=None):
    return squads.node_lan_squads_errors(raw, dns or [], BLOCKED, own, upstreams)


class AliasTest(unittest.TestCase):
    def test_public_alias_is_the_v1_function(self):
        self.assertTrue(hasattr(node_lan, "lan_dns_errors"))
        self.assertIs(node_lan.lan_dns_errors, node_lan._lan_dns_errors)


class ErrorsTest(unittest.TestCase):
    def test_valid_map(self):
        self.assertEqual(errors(TWO), [])

    def test_own_only_subnet(self):
        res = errors({"lan-a": ["10.77.0.1/32"]})
        self.assertEqual(len(res), 1)
        self.assertTrue(res[0].startswith("xvpn_lan_squads.lan-a:"))

    def test_dns_union_inside(self):
        dns = [{"domains": ["corp.test"], "servers": ["10.78.0.53"]}]
        self.assertEqual(errors(TWO, dns, upstreams=["192.0.2.53"]), [])

    def test_dns_outside_every_subnet(self):
        dns = [{"domains": ["corp.test"], "servers": ["10.99.0.53"]}]
        res = errors(TWO, dns, upstreams=["192.0.2.53"])
        self.assertTrue(any("is outside every xvpn_lan_squads subnet" in m for m in res), res)

    def test_v1_wording_is_default(self):
        res = node_lan.node_lan_errors(["10.77.0.0/24"], [{"domains": ["a.test"], "servers": ["10.99.0.53"]}],
                                       BLOCKED, OWN, ["192.0.2.53"])
        self.assertTrue(any("outside every xvpn_node_lan_cidrs entry" in m for m in res), res)

    def test_non_list_dns(self):
        res = squads.node_lan_squads_errors(TWO, "x", BLOCKED, OWN, None)
        self.assertTrue(any("xvpn_node_lan_dns must be a list" in m for m in res), res)


class WarningsTest(unittest.TestCase):
    def test_overlap(self):
        res = squads.node_lan_squads_warnings({"a": ["10.77.0.0/24"], "b": ["10.77.0.0/25"]})
        self.assertEqual(len(res), 1)
        self.assertIn("a", res[0])
        self.assertIn("b", res[0])


class CidrsTest(unittest.TestCase):
    def test_probe_addresses(self):
        raw = {"a": ["10.77.0.0/24", "10.9.9.9/32"], "b": ["10.9.9.8/31", "10.77.0.0/24"]}
        items = squads.node_lan_squads_cidrs(raw)
        by = {i["cidr"]: i["address"] for i in items}
        self.assertEqual(by["10.77.0.0/24"], "10.77.0.1")
        self.assertEqual(by["10.9.9.9/32"], "10.9.9.9")
        self.assertEqual(by["10.9.9.8/31"], "10.9.9.8")
        self.assertEqual(len(items), 3)
        for i in items:
            self.assertIn(ipaddress.ip_address(i["address"]), ipaddress.ip_network(i["cidr"]))


def probe(cidr, address, rc=0, data=None, stdout=None):
    return {"cidr": cidr, "address": address, "rc": rc,
            "stdout": stdout if stdout is not None else json.dumps(data)}


DEFAULTS = [{"dst": "default", "gateway": "10.0.0.1", "dev": "eth0"}]


class RouteWarningsTest(unittest.TestCase):
    def warn(self, p, defaults=DEFAULTS):
        return squads.node_lan_route_warnings([p], defaults)

    def test_json_text_inputs(self):
        # a Jinja block renders the probe list as JSON text; the filter accepts the text of both lists
        text = json.dumps([probe("10.77.0.0/24", "10.77.0.1", rc=2, stdout="")])
        res = squads.node_lan_route_warnings(text, json.dumps(DEFAULTS))
        self.assertEqual(len(res), 1)
        self.assertIn("has no route", res[0])

    def test_no_route(self):
        res = self.warn(probe("10.77.0.0/24", "10.77.0.1", rc=2, stdout=""))
        self.assertEqual(len(res), 1)
        self.assertIn("has no route", res[0])
        self.assertTrue(res[0].startswith("xvpn_lan_squads:"))
        self.assertIn("10.77.0.0/24", res[0])

    def test_default_gateway(self):
        res = self.warn(probe("10.77.0.0/24", "10.77.0.1", data=[{"dst": "10.77.0.1", "gateway": "10.0.0.1", "dev": "eth0"}]))
        self.assertEqual(len(res), 1)
        self.assertIn("is routed through the default gateway", res[0])
        self.assertIn("check the LAN uplink of the node", res[0])

    def test_on_link(self):
        self.assertEqual(self.warn(probe("10.77.0.0/24", "10.77.0.1", data=[{"dst": "10.77.0.1", "dev": "eth1"}])), [])

    def test_other_gateway(self):
        self.assertEqual(
            self.warn(probe("10.77.0.0/24", "10.77.0.1", data={"dst": "10.77.0.1", "gateway": "10.0.0.254", "dev": "eth1"})), [])

    def test_unparsable(self):
        res = self.warn(probe("10.77.0.0/24", "10.77.0.1", stdout="not json"))
        self.assertEqual(len(res), 1)
        self.assertIn("could not parse", res[0])


if __name__ == "__main__":
    unittest.main()
