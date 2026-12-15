# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Unit tests of the squads-mode profile computation of the AD sync (ADS-08)."""
import copy
import datetime
import importlib.util
import pathlib
import tempfile
import unittest
from unittest import mock

from files.xvpn_ad_sync import profiles, rules
from files.xvpn_ad_sync.model import PanelUser, Squad, SyncAbort

ROOT = pathlib.Path(__file__).resolve().parents[2]
LIB = ROOT / "plugins" / "module_utils" / "lan_rules.py"
_spec = importlib.util.spec_from_file_location("direct_lan_rules", LIB)
lr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lr)

OWN = ["127.0.0.0/8"]
EXPIRE = datetime.datetime(2030, 1, 1, tzinfo=datetime.timezone.utc)


def make_config(raw_map):
    blocks = lr.build_squad_blocks(lr.normalize_squads(raw_map), OWN)
    return {
        "outbounds": [{"tag": "DIRECT", "protocol": "freedom"}] + blocks["outbounds"] + [{"tag": "BLOCK", "protocol": "blackhole"}],
        "dns": {"servers": ["1.1.1.1"]},
        "inbounds": [{"tag": "in", "streamSettings": {"realitySettings": {"privateKey": "k"}}}],
        "routing": {"rules": [{"type": "field", "ip": OWN, "outboundTag": "BLOCK"}] + blocks["rules"]},
    }


def panel_user(uid, squads=(), status="ACTIVE"):
    return PanelUser(
        id=uid, username="u%d" % uid, status=status, expire_at=EXPIRE, description=None, tag=None,
        squads=frozenset("uuid-" + s for s in squads),
    )


def squad_map(*names):
    return dict((n, Squad(uuid="uuid-" + n, name=n, inbound_count=1)) for n in names)


def rule(config, tag):
    return next(r for r in config["routing"]["rules"] if r.get("ruleTag") == "xvpn-lan:" + tag)


def change(config, users, squads):
    out = profiles.profile_changes([("p1", "prof", config)], users, squads)
    return out[0] if out else None


class TracerTest(unittest.TestCase):
    def test_tracer_parity(self):
        config = make_config({"lan-hq": ["10.1.0.0/16"]})
        users = [panel_user(12, ["lan-hq"], "DISABLED"), panel_user(3, ["lan-hq"]), panel_user(40)]
        got = change(config, users, squad_map("lan-hq"))
        self.assertEqual(rule(got.desired, "lan-hq")["user"], ["3", "12"])
        lists = lr.lan_user_rules(profiles.lan_users(users), {"lan-hq": "uuid-lan-hq"})
        self.assertEqual(got.desired, lr.apply_user_lists(config, lists))
        self.assertTrue(got.changed)
        self.assertEqual(got.added, {"xvpn-lan:lan-hq": ["3", "12"]})

    def test_loader_prefers_package_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy_path = pathlib.Path(tmp) / "lan_rules.py"
            copy_path.write_text("MARK = 1\n")
            with mock.patch.object(rules, "CANDIDATES", (copy_path, LIB)), mock.patch.object(rules, "_cache", {}):
                self.assertEqual(rules.load().MARK, 1)
            with mock.patch.object(rules, "CANDIDATES", (pathlib.Path(tmp) / "none.py",)), mock.patch.object(rules, "_cache", {}):
                with self.assertRaises(SyncAbort) as ctx:
                    rules.load()
                self.assertEqual(ctx.exception.stage, "config")


class ProfileTest(unittest.TestCase):
    def test_rule_for_squad_outside_sync_maps_is_computed(self):
        config = make_config({"lan-hq": ["10.1.0.0/16"], "lan-lab": ["10.2.0.0/16"]})
        users = [panel_user(1, ["lan-hq"]), panel_user(2, ["lan-lab"])]
        got = change(config, users, squad_map("lan-hq", "lan-lab"))
        self.assertEqual(rule(got.desired, "lan-hq")["user"], ["1"])
        self.assertEqual(rule(got.desired, "lan-lab")["user"], ["2"])

    def test_missing_squad_keeps_rule(self):
        config = make_config({"lan-hq": ["10.1.0.0/16"], "lan-gone": ["10.2.0.0/16"]})
        rule(config, "lan-gone")["user"] = ["5", "9"]
        got = change(config, [panel_user(1, ["lan-hq"])], squad_map("lan-hq"))
        self.assertEqual(rule(got.desired, "lan-gone")["user"], ["5", "9"])
        self.assertTrue(any("missing" in w for w in got.warnings))
        config2 = make_config({"lan-gone": ["10.2.0.0/16"]})
        got2 = change(config2, [], squad_map())
        self.assertEqual(rule(got2.desired, "lan-gone")["user"], [lr.SENTINEL])
        self.assertFalse(got2.changed)

    def test_ambiguous_squad_keeps_rule(self):
        config = make_config({"lan-hq": ["10.1.0.0/16"]})
        rule(config, "lan-hq")["user"] = ["7"]
        squads = squad_map("lan-hq")
        squads["lan hq"] = Squad(uuid="uuid-other", name="lan hq", inbound_count=1)
        squads["lan_hq"] = Squad(uuid="uuid-third", name="lan_hq", inbound_count=1)
        config = make_config({"lan_hq": ["10.1.0.0/16"]})
        rule(config, "lan_hq")["user"] = ["7"]
        got = change(config, [panel_user(1, ["lan_hq"])], {"lan hq": squads["lan hq"], "lan_hq": squads["lan_hq"]})
        self.assertEqual(rule(got.desired, "lan_hq")["user"], ["7"])
        self.assertTrue(any("ambiguous" in w for w in got.warnings))

    def test_non_squads_profile_untouched(self):
        config = {"outbounds": [{"tag": "DIRECT"}], "routing": {"rules": [{"type": "field", "outboundTag": "DIRECT"}]}}
        self.assertEqual(profiles.profile_changes([("p", "n", config)], [panel_user(1, ["lan-hq"])], squad_map("lan-hq")), [])

    def test_only_user_arrays_change(self):
        config = make_config({"lan-hq": ["10.1.0.0/16"], "lan-lab": ["10.2.0.0/16"]})
        got = change(config, [panel_user(1, ["lan-hq"]), panel_user(2, ["lan-lab"])], squad_map("lan-hq", "lan-lab"))
        a, b = copy.deepcopy(got.current), copy.deepcopy(got.desired)
        for cfg in (a, b):
            for r in cfg["routing"]["rules"]:
                r.pop("user", None)
        self.assertEqual(lr.normalize(a), lr.normalize(b))

    def test_no_change(self):
        config = make_config({"lan-hq": ["10.1.0.0/16"]})
        rule(config, "lan-hq")["user"] = ["1"]
        got = change(config, [panel_user(1, ["lan-hq"])], squad_map("lan-hq"))
        self.assertFalse(got.changed)
        self.assertEqual((got.added, got.removed), ({}, {}))

    def test_disabled_status_does_not_change_lists(self):
        config = make_config({"lan-hq": ["10.1.0.0/16"]})
        rule(config, "lan-hq")["user"] = ["1"]
        got = change(config, [panel_user(1, ["lan-hq"], "DISABLED")], squad_map("lan-hq"))
        self.assertFalse(got.changed)

    def test_invariant_problem(self):
        config = make_config({"lan-hq": ["10.1.0.0/16"]})
        config["outbounds"] = [o for o in config["outbounds"] if o["tag"] != "DIRECT-lan-hq"]
        got = change(config, [panel_user(1, ["lan-hq"])], squad_map("lan-hq"))
        self.assertTrue(got.problems)
        self.assertTrue(got.changed)

    def test_port_group_rules_share_list(self):
        raw = {"lan-hq": ["10.1.0.0/16", {"cidr": "10.9.0.0/24", "ports": "22"}]}
        config = make_config(raw)
        self.assertIsNotNone(rule(config, "lan-hq#2"))
        users = [panel_user(2, ["lan-hq"]), panel_user(1, ["lan-hq"])]
        got = change(config, users, squad_map("lan-hq"))
        self.assertEqual(rule(got.desired, "lan-hq")["user"], ["1", "2"])
        self.assertEqual(rule(got.desired, "lan-hq#2")["user"], ["1", "2"])
        parity = lr.apply_user_lists(config, lr.lan_user_rules(profiles.lan_users(users), {"lan-hq": "uuid-lan-hq"}))
        self.assertEqual(got.desired, parity)
        self.assertEqual(got.added, {"xvpn-lan:lan-hq": ["1", "2"]})
        again = change(got.desired, users, squad_map("lan-hq"))
        self.assertFalse(again.changed)
        gone = change(got.desired, users[:1], squad_map("lan-hq"))
        self.assertTrue(gone.changed)
        self.assertEqual(gone.removed, {"xvpn-lan:lan-hq": ["1"]})
        kept = change(got.desired, users, {})
        self.assertEqual(rule(kept.desired, "lan-hq")["user"], ["1", "2"])
        self.assertEqual(rule(kept.desired, "lan-hq#2")["user"], ["1", "2"])

    def test_member_ceiling_warning(self):
        config = make_config({"lan-hq": ["10.1.0.0/16"]})
        over = [panel_user(i, ["lan-hq"]) for i in range(1, lr.MEMBER_CEILING + 2)]
        got = change(config, over, squad_map("lan-hq"))
        text = " ".join(got.warnings)
        self.assertIn("exceed the ceiling of %d" % lr.MEMBER_CEILING, text)
        self.assertIn(str(lr.MEMBER_CEILING + 1), text)
        self.assertNotIn('"1"', text)
        self.assertTrue(got.changed)
        self.assertEqual(got.problems, ())
        exact = change(config, over[:-1], squad_map("lan-hq"))
        self.assertFalse(any("ceiling" in w for w in exact.warnings))


if __name__ == "__main__":
    unittest.main()
