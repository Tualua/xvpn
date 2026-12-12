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


BLOCKED = ["127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10",
           "169.254.0.0/16", "0.0.0.0/8", "::1/128", "::/128", "fc00::/7", "fe80::/10"]


class PortsTest(unittest.TestCase):
    def test_normalized(self):
        cases = {22: "22", "443, 22": "22,443", "22,23,24": "22-24", "1-10,5-20": "1-20", "65535": "65535",
                 "": "", None: "", "1": "1", " 80 - 90 , 91": "80-91"}
        for raw, want in cases.items():
            self.assertEqual(lr.normalize_ports(raw), want, raw)

    def test_rejected(self):
        for bad in ("0", "65536", "22,,80", "80-22", "http", "any", True, "22;80", ",", "1-", "-5", "1-2-3", 0, 70000):
            with self.assertRaises(ValueError, msg=repr(bad)):
                lr.normalize_ports(bad)


class TagsTest(unittest.TestCase):
    def test_port_groups(self):
        raw = {"lan-hq": ["10.1.0.0/16", {"cidr": "10.9.0.0/24", "ports": "22,443,3389"}]}
        blocks = lr.build_squad_blocks(lr.normalize_squads(raw), ["127.0.0.0/8"])
        tags = [r["ruleTag"] for r in blocks["rules"]]
        self.assertEqual(tags, ["xvpn-lan:lan-hq", "xvpn-lan:lan-hq#2"])
        self.assertNotIn("port", blocks["rules"][0])
        self.assertEqual(blocks["rules"][1]["port"], "22,443,3389")
        self.assertEqual({r["outboundTag"] for r in blocks["rules"]}, {"DIRECT-lan-hq"})
        final = blocks["outbounds"][0]["settings"]["finalRules"]
        self.assertEqual(final, [
            {"action": "block", "ip": ["127.0.0.0/8"]},
            {"action": "allow", "ip": ["10.1.0.0/16"]},
            {"action": "allow", "ip": ["10.9.0.0/24"], "port": "22,443,3389"},
        ])

    def test_same_ports_one_group(self):
        raw = {"s": [{"cidr": "10.1.0.0/24", "ports": "80,22"}, {"cidr": "10.2.0.0/24", "ports": "22,80"}]}
        blocks = lr.build_squad_blocks(lr.normalize_squads(raw), [])
        self.assertEqual(len(blocks["rules"]), 1)
        self.assertEqual(blocks["rules"][0]["ip"], ["10.1.0.0/24", "10.2.0.0/24"])

    def test_tag_collision(self):
        with self.assertRaises(ValueError) as ctx:
            lr.normalize_squads({"a b": ["10.1.0.0/24"], "a_b": ["10.2.0.0/24"]})
        self.assertIn("a b", str(ctx.exception))
        self.assertIn("a_b", str(ctx.exception))

    def test_spaces_and_empty_name(self):
        self.assertEqual(lr.squad_tag("lan  hq"), "lan_hq")
        with self.assertRaises(ValueError):
            lr.squad_tag("  ")

    def test_unsafe_squad_names_rejected(self):
        for bad in ("a#b", "a:b", 'a"b', "a/b"):
            with self.assertRaises(ValueError, msg=bad):
                lr.squad_tag(bad)
            with self.assertRaises(ValueError, msg=bad):
                lr.normalize_squads({bad: ["10.1.0.0/24"]})
            self.assertTrue(
                lr.declaration_problems({bad: ["10.1.0.0/24"]}, ["10.0.0.0/8"], []), msg=bad
            )
        self.assertEqual(lr.squad_tag("lan-hq_1.x"), "lan-hq_1.x")

    def test_order_independent(self):
        a = {"b": ["10.2.0.0/24", "10.1.0.0/24"], "a": [{"cidr": "10.3.0.0/24", "ports": "22"}, "10.4.0.0/24"]}
        b = {"a": ["10.4.0.0/24", {"ports": "22", "cidr": "10.3.0.0/24"}], "b": ["10.1.0.0/24", "10.2.0.0/24"]}
        ba = lr.build_squad_blocks(lr.normalize_squads(a), [])
        bb = lr.build_squad_blocks(lr.normalize_squads(b), [])
        self.assertEqual(lr.normalize(ba), lr.normalize(bb))
        self.assertEqual(ba["rules"][0]["ruleTag"], "xvpn-lan:a")

    def test_bad_entries(self):
        for bad in (42, {"cidr": "10.1.0.0/16", "port": "22"}, {"ports": "22"}, ["x"]):
            with self.assertRaises(ValueError, msg=repr(bad)):
                lr.normalize_squads({"s": [bad]})

    def test_rule_tag_squad(self):
        self.assertEqual(lr.rule_tag_squad("xvpn-lan:lan-hq#2"), "lan-hq")
        self.assertEqual(lr.rule_tag_squad("xvpn-lan:lan-hq"), "lan-hq")
        self.assertIsNone(lr.rule_tag_squad("other"))


def problems(raw, own=None):
    return lr.declaration_problems(raw, BLOCKED, OWN if own is None else own)


class DeclarationTest(unittest.TestCase):
    def test_own_only_is_a_problem(self):
        got = problems({"lan-a": ["10.77.0.1/32"]})
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0].startswith("xvpn_lan_squads.lan-a:"), got)
        self.assertIn("consists only of own addresses", got[0])

    def test_subnet_containing_own_is_fine(self):
        self.assertEqual(problems({"lan-a": ["10.77.0.0/24"]}), [])

    def test_own_cover_by_small_own_net(self):
        got = problems({"lan-a": ["10.77.0.0/31"]}, own=["10.77.0.0/31"])
        self.assertEqual(len(got), 1)

    def test_malformed_blocked_entry_is_named(self):
        got = lr.declaration_problems({"lan-a": ["10.77.0.0/24"]}, ["10.0.0.0/8", "bogus"], OWN)
        self.assertEqual(len(got), 1, got)
        self.assertIn("xvpn_node_blocked_cidrs", got[0])
        self.assertIn("bogus", got[0])

    def test_individual_rejections(self):
        cases = {
            "8.8.8.0/24": "is not inside a private or reserved range of xvpn_node_blocked_cidrs",
            "10.0.0.1/8": "host bits",
            "fd00::/64": "IPv6 LAN subnets are not supported in v1",
            "127.9.0.0/24": "loopback",
            "not-a-cidr": "not a network CIDR",
        }
        for cidr, text in cases.items():
            got = problems({"lan-a": [cidr]})
            self.assertEqual(len(got), 1, (cidr, got))
            self.assertTrue(got[0].startswith("xvpn_lan_squads.lan-a:"), got)
            self.assertIn(text, got[0], cidr)

    def test_overlap_forbidden_ranges(self):
        self.assertTrue(problems({"s": ["169.254.1.0/24"]}))
        self.assertTrue(problems({"s": ["0.0.0.0/8"]}))

    def test_duplicate_in_squad(self):
        got = problems({"s": ["10.1.0.0/16", "10.1.0.0/16"]})
        self.assertEqual(len(got), 1)
        self.assertIn("duplicate", got[0])

    def test_same_cidr_two_squads_is_a_warning(self):
        raw = {"a": ["10.1.0.0/16"], "b": ["10.1.0.0/16"]}
        self.assertEqual(problems(raw), [])
        warns = lr.declaration_warnings(lr.normalize_squads(raw))
        self.assertEqual(len(warns), 1)
        for needle in ("of a", "of b", "10.1.0.0/16"):
            self.assertIn(needle, warns[0])

    def test_no_warning_for_disjoint(self):
        squads = lr.normalize_squads({"a": ["10.1.0.0/16"], "b": ["10.2.0.0/16"]})
        self.assertEqual(lr.declaration_warnings(squads), [])

    def test_overlap_inside_one_squad_is_no_cross_warning(self):
        squads = lr.normalize_squads({"a": ["10.1.0.0/16", "10.1.1.0/24"]})
        self.assertEqual(lr.declaration_warnings(squads), [])

    def test_bad_entry_types(self):
        for bad in (42, {"cidr": "10.1.0.0/16", "port": "22"}):
            got = problems({"s": [bad]})
            self.assertEqual(len(got), 1, bad)
            self.assertTrue(got[0].startswith("xvpn_lan_squads.s:"), got)

    def test_bad_ports(self):
        got = problems({"s": [{"cidr": "10.1.0.0/16", "ports": "22;80"}]})
        self.assertEqual(len(got), 1)
        self.assertIn("22;80", got[0])

    def test_empty_squad(self):
        got = problems({"s": []})
        self.assertEqual(len(got), 1)
        self.assertIn("declares no subnet", got[0])

    def test_map_shape(self):
        for raw in ("typo", {}, None, ["a"]):
            got = problems(raw)
            self.assertEqual(len(got), 1, raw)
            self.assertIn("xvpn_lan_squads", got[0])

    def test_entries_not_a_list(self):
        got = problems({"s": "10.1.0.0/16"})
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0].startswith("xvpn_lan_squads.s:"))


class InvariantTest(unittest.TestCase):
    def good(self):
        return lr.apply_user_lists(make_config({"a": ["10.1.0.0/16"]}), {"a": ["9", "10"]})

    def test_clean(self):
        self.assertEqual(lr.invariant_problems(self.good()), [])

    def mutate(self, fn):
        cfg = self.good()
        fn(cfg)
        return lr.invariant_problems(cfg)

    def rule(self, cfg):
        return lan_rule(cfg, "a")

    def test_defects(self):
        cases = {
            "empty": lambda c: self.rule(c).__setitem__("user", []),
            "missing": lambda c: self.rule(c).pop("user"),
            "lex": lambda c: self.rule(c).__setitem__("user", ["10", "9"]),
            "unsorted": lambda c: self.rule(c).__setitem__("user", ["9", "5"]),
            "nonnumeric": lambda c: self.rule(c).__setitem__("user", ["abc"]),
            "mixed": lambda c: self.rule(c).__setitem__("user", ["xvpn:noone", "5"]),
            "dup-user": lambda c: self.rule(c).__setitem__("user", ["5", "5"]),
            "dup-tag": lambda c: c["routing"]["rules"].append(dict(self.rule(c))),
            "undeclared": lambda c: self.rule(c).__setitem__("outboundTag", "DIRECT-zzz"),
            "mismatch": lambda c: c["outbounds"].append({"tag": "DIRECT-b", "protocol": "freedom"})
            or self.rule(c).__setitem__("outboundTag", "DIRECT-b"),
            "orphan-outbound": lambda c: c["outbounds"].append({"tag": "DIRECT-orphan", "protocol": "freedom"}),
        }
        for name, fn in cases.items():
            self.assertTrue(self.mutate(fn), name)

    def test_direct_rule_without_lan_tag_is_checked(self):
        cfg = self.good()
        cfg["routing"]["rules"].append({"type": "field", "ip": ["10.9.0.0/16"], "outboundTag": "DIRECT-a", "user": []})
        self.assertTrue(lr.invariant_problems(cfg))

    def test_plain_direct_is_ignored(self):
        cfg = self.good()
        cfg["routing"]["rules"].append({"type": "field", "outboundTag": "DIRECT"})
        self.assertEqual(lr.invariant_problems(cfg), [])

    def test_port_groups_pass(self):
        raw = {"a": ["10.1.0.0/16", {"cidr": "10.2.0.0/24", "ports": "22"}]}
        cfg = lr.apply_user_lists(make_config(raw), {"a": ["3"]})
        self.assertEqual(lr.invariant_problems(cfg), [])


class MutationTest(unittest.TestCase):
    USERS = [
        user(10, "ACTIVE", ["lan-a", "lan-b"]),
        user(9, "DISABLED", ["lan-a"]),
        user(100, "EXPIRED", ["lan-a"]),
        user(2, "LIMITED", ["lan-a"]),
    ]

    def build(self):
        config = make_config({"lan-a": ["10.1.0.0/16"], "lan-b": ["10.2.0.0/16"], "lan-c": ["10.3.0.0/16"]})
        uuids = dict(UUIDS, **{"lan-c": "uuid-lan-c"})
        return lr.apply_user_lists(config, lr.lan_user_rules(self.USERS, uuids))

    def detected(self):
        out = self.build()
        if lr.invariant_problems(out):
            return True
        # the stability checks: every status counts, the order does not depend on the input order
        want = [r["user"] for r in out["routing"]["rules"] if r.get("ruleTag", "").startswith("xvpn-lan:")]
        return want != [["2", "9", "10", "100"], ["10"], ["xvpn:noone"]]

    def test_real_implementation_passes(self):
        self.assertFalse(self.detected())

    def with_patch(self, **patches):
        saved = dict((k, getattr(lr, k)) for k in patches)
        for k, v in patches.items():
            setattr(lr, k, v)
        try:
            return self.detected()
        finally:
            for k, v in saved.items():
                setattr(lr, k, v)

    def test_forgotten_sentinel(self):
        self.assertTrue(self.with_patch(_user_list=lambda ids: lr._sorted_ids(ids)))

    def test_lexicographic_sort(self):
        self.assertTrue(self.with_patch(_sorted_ids=lambda ids: sorted(set(ids))))

    def test_unsorted(self):
        self.assertTrue(self.with_patch(_sorted_ids=lambda ids: list(dict.fromkeys(ids))))

    def test_active_only_filter(self):
        real = lr._member_ids

        def active_only(users, uuid):
            return real([u for u in users if u.get("status") == "ACTIVE"], uuid)

        self.assertTrue(self.with_patch(_member_ids=active_only))


class EffectiveAccessTest(unittest.TestCase):
    def test_union(self):
        squads = lr.normalize_squads({
            "lan-a": [{"cidr": "10.1.0.0/24", "ports": "18090"}],
            "lan-b": ["10.2.0.0/24"],
        })
        users = [
            user(7, "ACTIVE", ["lan-b", "lan-a", "node-1"]),
            user(3, "DISABLED", ["lan-a"]),
            user(5, "ACTIVE", ["other"]),
        ]
        uuids = {"lan-a": "uuid-lan-a", "lan-b": "uuid-lan-b"}
        res = lr.effective_access(users, squads, uuids, ["uuid-node-1"])
        self.assertEqual(res["users_without_lan"], 1)
        self.assertEqual([u["id"] for u in res["users"]], [3, 7])
        u7 = res["users"][1]
        self.assertEqual(u7["squads"], ["lan-a", "lan-b"])
        self.assertEqual(u7["access"], [{"cidr": "10.1.0.0/24", "ports": "18090"}, {"cidr": "10.2.0.0/24", "ports": ""}])
        self.assertTrue(u7["node_access"])
        self.assertEqual(u7["status"], "ACTIVE")
        self.assertFalse(res["users"][0]["node_access"])

    def test_no_lan_users_only_counted(self):
        res = lr.effective_access([user(1)], lr.normalize_squads({"a": ["10.1.0.0/24"]}), {"a": "uuid-a"}, [])
        self.assertEqual(res, {"users": [], "users_without_lan": 1})


if __name__ == "__main__":
    unittest.main()
