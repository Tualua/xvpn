# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import copy
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "files"))

from xvpn_ad_sync import config  # noqa: E402
from xvpn_ad_sync.model import ConfigError  # noqa: E402

VPN = "CN=VPN-Users,OU=Groups,DC=corp,DC=example"
LAN = "CN=LAN-HQ,OU=Groups,DC=corp,DC=example"


def base():
    return {
        "ldap": {"uri": "ldaps://dc.corp.example", "ca_file": "/etc/ca.pem", "bind_dn": "CN=svc,DC=corp,DC=example",
                 "bind_password_file": "/run/pw", "base_dn": "DC=corp,DC=example"},
        "panel": {"url": "http://127.0.0.1:3000", "token_file": "/run/tok"},
        "vpn_groups": {VPN: ["vpn-all"]},
    }


class ParseConfigTest(unittest.TestCase):
    def mutated(self, fn):
        data = base()
        fn(data)
        return data

    def assertRejected(self, data, fragment=None):
        with self.assertRaises(ConfigError) as ctx:
            config.parse_config(data)
        self.assertTrue(str(ctx.exception).startswith("config:"), str(ctx.exception))
        if fragment:
            self.assertIn(fragment, str(ctx.exception))

    def test_minimal_defaults(self):
        cfg = config.parse_config(base())
        self.assertFalse(cfg.apply)
        self.assertEqual(cfg.delete_after_days, 30)
        self.assertEqual(cfg.user_search_base, "DC=corp,DC=example")
        self.assertEqual((cfg.page_size, cfg.ldap_timeout, cfg.panel_timeout), (500, 30, 30))
        self.assertIsNone(cfg.panel_ca_file)
        self.assertEqual(cfg.squad_groups, ())
        self.assertEqual(cfg.vpn_groups[0].squads, ("vpn-all",))

    def test_unknown_keys(self):
        self.assertRejected(self.mutated(lambda d: d.update(bogus=1)), "bogus")
        self.assertRejected(self.mutated(lambda d: d["ldap"].update(bogus=1)), "ldap.bogus")
        self.assertRejected(self.mutated(lambda d: d["panel"].update(bogus=1)), "panel.bogus")

    def test_ldap_uri_must_be_ldaps(self):
        self.assertRejected(self.mutated(lambda d: d["ldap"].update(uri="ldap://dc")), "ldaps://")

    def test_required_keys(self):
        self.assertRejected(self.mutated(lambda d: d["ldap"].pop("ca_file")), "ldap.ca_file")
        self.assertRejected(self.mutated(lambda d: d["ldap"].pop("bind_password_file")), "bind_password_file")
        self.assertRejected(self.mutated(lambda d: d["panel"].pop("token_file")), "token_file")

    def test_vpn_groups_not_empty(self):
        self.assertRejected(self.mutated(lambda d: d.update(vpn_groups={})), "vpn_groups")
        self.assertRejected(self.mutated(lambda d: d.pop("vpn_groups")), "vpn_groups")

    def test_squad_lists(self):
        self.assertRejected(self.mutated(lambda d: d.update(vpn_groups={VPN: []})))
        self.assertRejected(self.mutated(lambda d: d.update(vpn_groups={VPN: [1]})))
        self.assertRejected(self.mutated(lambda d: d.update(vpn_groups={VPN: ["a", "a"]})))

    def test_duplicate_dn_after_normalization(self):
        self.assertRejected(self.mutated(lambda d: d.update(vpn_groups={VPN: ["a"], VPN.lower(): ["b"]})), "twice")

    def test_same_dn_in_vpn_and_squad_groups_allowed(self):
        data = base()
        data["squad_groups"] = {VPN: ["lan-hq"]}
        self.assertEqual(len(config.parse_config(data).squad_groups), 1)

    def test_invalid_group_dn(self):
        self.assertRejected(self.mutated(lambda d: d.update(vpn_groups={"not a dn": ["a"]})), "DN")

    def test_delete_after_days(self):
        for bad in (-1, 1.5, True, "30"):
            self.assertRejected(self.mutated(lambda d, b=bad: d.update(delete_after_days=b)), "delete_after_days")
        self.assertEqual(config.parse_config(self.mutated(lambda d: d.update(delete_after_days=0))).delete_after_days, 0)

    def test_apply_must_be_bool(self):
        self.assertRejected(self.mutated(lambda d: d.update(apply="yes")), "apply")
        self.assertTrue(config.parse_config(self.mutated(lambda d: d.update(apply=True))).apply)

    def test_page_size_and_timeout_ranges(self):
        for bad in (0, 1001):
            self.assertRejected(self.mutated(lambda d, b=bad: d["ldap"].update(page_size=b)), "page_size")
        self.assertRejected(self.mutated(lambda d: d["panel"].update(timeout=301)), "timeout")

    def test_panel_ca_file_needs_https(self):
        self.assertRejected(self.mutated(lambda d: d["panel"].update(ca_file="/x")), "ca_file")


class SecretsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, content, mode=0o600):
        path = os.path.join(self.tmp.name, name)
        with open(path, "w") as handle:
            handle.write(content)
        os.chmod(path, mode)
        return path

    def test_read_secret_strips(self):
        self.assertEqual(config.read_secret(self.write("a", "  pw\n")), "pw")

    def test_empty_secret_names_path_only(self):
        path = self.write("empty", " \n")
        with self.assertRaises(ConfigError) as ctx:
            config.read_secret(path)
        self.assertIn(path, str(ctx.exception))

    def test_missing_secret(self):
        with self.assertRaises(ConfigError):
            config.read_secret(os.path.join(self.tmp.name, "none"))

    def test_warnings_by_mode(self):
        data = base()
        data["ldap"]["bind_password_file"] = self.write("pw", "x", 0o644)
        data["panel"]["token_file"] = self.write("tok", "y", 0o600)
        cfg = config.parse_config(data)
        warnings = config.secret_file_warnings(cfg)
        self.assertEqual(len(warnings), 1)
        self.assertIn("pw", warnings[0])
        os.chmod(data["ldap"]["bind_password_file"], 0o600)
        self.assertEqual(config.secret_file_warnings(cfg), ())

    def test_load_config_invalid_json(self):
        path = self.write("bad.json", "{not json")
        with self.assertRaises(ConfigError) as ctx:
            config.load_config(path)
        self.assertNotIn("Traceback", str(ctx.exception))
        self.assertIn("line 1", str(ctx.exception))

    def test_load_config_ok(self):
        import json
        path = self.write("ok.json", json.dumps(base()))
        self.assertEqual(config.load_config(path).panel_url, "http://127.0.0.1:3000")


if __name__ == "__main__":
    unittest.main()
