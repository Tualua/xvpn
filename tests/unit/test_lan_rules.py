# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Unit tests of the stdlib-only squad rules library (LSQ-01..03, LSQ-06, LSQ-07)."""
import importlib.util
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
LIB = ROOT / "plugins" / "module_utils" / "lan_rules.py"

_spec = importlib.util.spec_from_file_location("xvpn_lan_rules", LIB)
lr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lr)

OWN = ["127.0.0.0/8", "10.77.0.1/32"]


def make_config(raw_map, own=None):
    own = OWN if own is None else own
    squads = lr.normalize_squads(raw_map)
    blocks = lr.build_squad_blocks(squads, own)
    return {
        "outbounds": [{"tag": "DIRECT", "protocol": "freedom"}] + blocks["outbounds"] + [{"tag": "BLOCK", "protocol": "blackhole"}],
        "routing": {
            "rules": [{"type": "field", "ip": own, "outboundTag": "BLOCK"}]
            + blocks["rules"]
            + [{"type": "field", "ip": ["10.0.0.0/8"], "outboundTag": "BLOCK"}]
        },
    }


def user(uid, status="ACTIVE", squads=(), name=None):
    return {
        "id": uid,
        "username": name or "u%s" % uid,
        "status": status,
        "activeInternalSquads": [{"uuid": "uuid-" + s, "name": s} for s in squads],
    }


def lan_rule(config, tag):
    return next(r for r in config["routing"]["rules"] if r.get("ruleTag") == lr.RULE_TAG_PREFIX + tag)


UUIDS = {"lan-a": "uuid-lan-a", "lan-b": "uuid-lan-b"}


class TracerTest(unittest.TestCase):
    def test_one_squad_end_to_end(self):
        config = make_config({"lan-a": ["10.77.0.0/24"]})
        users = [user(10, squads=["lan-a"]), user(9, squads=["lan-a"]), user(40)]
        lists = lr.lan_user_rules(users, {"lan-a": "uuid-lan-a"})
        self.assertEqual(lists, {"lan-a": ["9", "10"]})
        out = lr.apply_user_lists(config, lists)
        self.assertEqual(lan_rule(out, "lan-a")["user"], ["9", "10"])
        self.assertEqual(lan_rule(out, "lan-a")["outboundTag"], "DIRECT-lan-a")
        self.assertEqual(lr.invariant_problems(out), [])

    def test_empty_squad_gets_sentinel(self):
        config = make_config({"lan-a": ["10.77.0.0/24"]})
        out = lr.apply_user_lists(config, lr.lan_user_rules([user(40)], {"lan-a": "uuid-lan-a"}))
        self.assertEqual(lan_rule(out, "lan-a")["user"], ["xvpn:noone"])
        self.assertEqual(lr.invariant_problems(out), [])

    def test_apply_is_idempotent(self):
        config = make_config({"lan-a": ["10.77.0.0/24"]})
        lists = {"lan-a": ["10", "9"]}
        once = lr.apply_user_lists(config, lists)
        twice = lr.apply_user_lists(once, lists)
        self.assertEqual(lr.normalize(once), lr.normalize(twice))

    def test_status_does_not_matter(self):
        base = lr.lan_user_rules([user(10, squads=["lan-a"]), user(9, squads=["lan-a"])], {"lan-a": "uuid-lan-a"})
        for status in ("DISABLED", "EXPIRED", "LIMITED"):
            users = [user(10, status, ["lan-a"]), user(9, status, ["lan-a"])]
            self.assertEqual(lr.lan_user_rules(users, {"lan-a": "uuid-lan-a"}), base)

    def test_no_ansible_import(self):
        text = LIB.read_text()
        self.assertIsNone(re.search(r"^\s*(from|import)\s+\S*ansible", text, re.M))

    def test_xray_client_key_rejects_garbage(self):
        for bad in ({}, {"id": True}, {"id": "x1"}, {"id": 1.5}, {"id": None}):
            with self.assertRaises(ValueError):
                lr.xray_client_key(bad)
        self.assertEqual(lr.xray_client_key({"id": "07"}), "7")


if __name__ == "__main__":
    unittest.main()
