# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import pathlib
import sys
import unittest
import uuid

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "files"))

from tests.unit.fake_ldap import (  # noqa: E402
    FakeControl, FakeLdapModule, fsp_entry, group_entry, user_entry,
)
from xvpn_ad_sync import config, directory  # noqa: E402
from xvpn_ad_sync.model import SyncAbort  # noqa: E402

BASE = "DC=corp,DC=example"
VPN = "CN=VPN-Users,OU=Groups," + BASE
LAN = "CN=LAN-HQ,OU=Groups," + BASE
CANARY = "pw-canary-7f3a"
KEY = "cn=vpn-users,ou=groups,dc=corp,dc=example"


def udn(name):
    return "CN=%s,OU=Users,%s" % (name, BASE)


def gdn(name):
    return "CN=%s,OU=Groups,%s" % (name, BASE)


def new_user(sam, **kw):
    return user_entry(sam, str(uuid.uuid4()), **kw)


def make_cfg(vpn=(VPN,), lan=(), page_size=500):
    data = {
        "ldap": {"uri": "ldaps://dc.corp.example", "ca_file": "/etc/ca.pem", "bind_dn": "CN=svc," + BASE,
                 "bind_password_file": "/nonexistent", "base_dn": BASE, "page_size": page_size},
        "panel": {"url": "https://panel.example", "token_file": "/nonexistent"},
        "vpn_groups": dict((dn, ["vpn-all"]) for dn in vpn),
    }
    if lan:
        data["squad_groups"] = dict((dn, ["lan-hq"]) for dn in lan)
    return config.parse_config(data)


def source(tree, cfg=None, **switches):
    cfg = cfg or make_cfg()
    module = FakeLdapModule(tree, **switches)
    src = directory.LdapDirectory(cfg, CANARY, ldap_module=module, control_class=FakeControl)
    src.connect()
    return src, module


class ConnectTest(unittest.TestCase):
    def test_connect_sets_tls_options_before_bind(self):
        cfg = make_cfg()
        src, module = source({}, cfg)
        events = module.conn.events
        names = [e[1] for e in events if e[0] == "option"]
        self.assertEqual(events[-1], ("bind", cfg.bind_dn))
        self.assertEqual(names[-1], "OPT_X_TLS_NEWCTX")
        self.assertIn(("OPT_X_TLS_CACERTFILE", "/etc/ca.pem"), module.conn.options)
        self.assertIn(("OPT_X_TLS_REQUIRE_CERT", module.OPT_X_TLS_DEMAND), module.conn.options)
        self.assertIn(("OPT_X_TLS_PROTOCOL_MIN", module.OPT_X_TLS_PROTOCOL_TLS1_2), module.conn.options)
        self.assertIn(("OPT_REFERRALS", 0), module.conn.options)
        self.assertIn(("OPT_PROTOCOL_VERSION", 3), module.conn.options)
        self.assertEqual(names[0], "OPT_REFERRALS")

    def test_protocol_min_optional(self):
        src, module = source({}, lacking=("OPT_X_TLS_PROTOCOL_MIN", "OPT_X_TLS_PROTOCOL_TLS1_2"))
        self.assertNotIn("OPT_X_TLS_PROTOCOL_MIN", [o[0] for o in module.conn.options])
        self.assertEqual(module.conn.events[-1][0], "bind")

    def test_foreign_ca_aborts(self):
        module = FakeLdapModule({})
        module.switches["fail_bind"] = module.CONNECT_ERROR({"desc": "Can't contact LDAP server"})
        src = directory.LdapDirectory(make_cfg(), CANARY, ldap_module=module, control_class=FakeControl)
        with self.assertRaises(SyncAbort) as ctx:
            src.connect()
        self.assertEqual(ctx.exception.stage, "ad")
        self.assertNotIn(CANARY, str(ctx.exception))
        self.assertIn("Can't contact", str(ctx.exception))

    def test_bind_failure_by_class_name(self):
        module = FakeLdapModule({})
        module.switches["fail_bind"] = module.INVALID_CREDENTIALS({"info": CANARY})
        src = directory.LdapDirectory(make_cfg(), CANARY, ldap_module=module, control_class=FakeControl)
        with self.assertRaises(SyncAbort) as ctx:
            src.connect()
        self.assertIn("INVALID_CREDENTIALS", str(ctx.exception))
        self.assertNotIn(CANARY, str(ctx.exception))

    def test_plain_ldap_uri_refused(self):
        cfg = make_cfg()
        object.__setattr__(cfg, "ldap_uri", "ldap://dc.corp.example")
        src = directory.LdapDirectory(cfg, CANARY, ldap_module=FakeLdapModule({}), control_class=FakeControl)
        with self.assertRaises(SyncAbort) as ctx:
            src.connect()
        self.assertEqual(ctx.exception.stage, "config")

    def test_no_forbidden_oid_in_source(self):
        text = (ROOT / "files" / "xvpn_ad_sync" / "directory.py").read_text()
        self.assertNotIn("1.2.840.113556.1.4.1941", text)

    def test_base_search_sends_original_dn(self):
        tree = {"CN=VPN-Users,OU=Groups,DC=corp,DC=example": group_entry([udn("a")])}
        src, module = source(tree)
        attrs = src.read_group("cn=VPN-Users,ou=Groups,DC=corp,DC=example")
        self.assertIsNotNone(attrs)
        self.assertEqual(module.conn.base_requests, ["cn=VPN-Users,ou=Groups,DC=corp,DC=example"])

    def test_tracer_collect_over_ldap(self):
        guid = str(uuid.uuid4())
        tree = {udn("ivan"): user_entry("ivan", guid), VPN: group_entry([udn("ivan")])}
        src, _ = source(tree)
        state = directory.collect(src, make_cfg())
        self.assertIn(guid, state.users)
        self.assertEqual(state.vpn[guid], frozenset([KEY]))
        self.assertEqual(state.chains[(guid, KEY)], (VPN, udn("ivan")))


class PagingTest(unittest.TestCase):
    def users(self, count):
        return dict((udn("u%05d" % i), new_user("u%05d" % i)) for i in range(count))

    def test_three_pages(self):
        src, module = source(self.users(1209))
        result = src.read_users()
        self.assertEqual(len(result), 1209)
        self.assertEqual(module.conn.sub_calls, 3)

    def test_missing_control_aborts(self):
        src, _ = source(self.users(1209), drop_control_from=2)
        with self.assertRaises(SyncAbort) as ctx:
            src.read_users()
        self.assertEqual(ctx.exception.stage, "ad")
        self.assertIn("paged results control", str(ctx.exception))

    def test_two_controls_abort(self):
        src, _ = source(self.users(10), double_control=True)
        with self.assertRaises(SyncAbort):
            src.read_users()

    def test_sizelimit_aborts(self):
        src, _ = source(self.users(10), sizelimit=True)
        with self.assertRaises(SyncAbort) as ctx:
            src.read_users()
        self.assertIn("size limit", str(ctx.exception))

    def test_page_cap(self):
        src, _ = source(self.users(3), cfg=make_cfg(page_size=1), endless_cookie=True)
        with self.assertRaises(SyncAbort) as ctx:
            src.read_users()
        self.assertIn("MAX_PAGES", str(ctx.exception))
        self.assertIn("ldap.page_size", str(ctx.exception))

    def test_page_cap_boundary(self):
        src, module = source(self.users(directory.MAX_PAGES), cfg=make_cfg(page_size=1))
        self.assertEqual(len(src.read_users()), directory.MAX_PAGES)
        self.assertEqual(module.conn.sub_calls, directory.MAX_PAGES)

    def test_referrals_counted(self):
        guid = str(uuid.uuid4())
        tree = {udn("a"): user_entry("a", guid), VPN: group_entry([udn("a")])}
        src, _ = source(tree, referrals=2)
        state = directory.collect(src, make_cfg())
        self.assertEqual(sum("2 referral" in w for w in state.warnings), 1)


class RangeTest(unittest.TestCase):
    def members(self, count):
        return [udn("m%d" % i) for i in range(count)]

    def test_ranged_member_ad(self):
        tree = {VPN: group_entry(self.members(1600))}
        src, _ = source(tree, range_step=1500)
        self.assertEqual(len(src.read_group(VPN)["member"]), 1600)

    def test_ranged_member_case(self):
        tree = {VPN: group_entry(self.members(5))}
        src, _ = source(tree, range_name="Member;Range=0-1".split(";")[0])
        self.assertEqual(len(src.read_group(VPN)["member"]), 5)
        self.assertEqual(directory._range_key({"Member;Range=0-1": []})[1:], (0, 1))

    def test_plain_member_samba(self):
        tree = {VPN: group_entry(self.members(40))}
        src, _ = source(tree)
        self.assertEqual(len(src.read_group(VPN)["member"]), 40)

    def test_range_loop_guard(self):
        tree = {VPN: group_entry(self.members(10))}
        src, _ = source(tree, repeat_range=True)
        with self.assertRaises(SyncAbort) as ctx:
            src.read_group(VPN)
        self.assertIn("did not advance", str(ctx.exception))
        tree = {VPN: group_entry(self.members(directory.MAX_RANGE_STEPS + 20))}
        src, _ = source(tree, range_step=1)
        with self.assertRaises(SyncAbort) as ctx:
            src.read_group(VPN)
        self.assertIn("MAX_RANGE_STEPS", str(ctx.exception))

    def test_no_such_object_group(self):
        src, _ = source({})
        with self.assertRaises(SyncAbort) as ctx:
            directory.collect(src, make_cfg())
        self.assertIn(VPN, str(ctx.exception))


class RecursionTest(unittest.TestCase):
    def collect(self, tree, cfg=None, **switches):
        cfg = cfg or make_cfg()
        src, _ = source(tree, cfg, **switches)
        return directory.collect(src, cfg)

    def test_nested_group(self):
        guid = str(uuid.uuid4())
        tree = {udn("u"): user_entry("u", guid), VPN: group_entry([gdn("B")]), gdn("B"): group_entry([udn("u")])}
        state = self.collect(tree)
        self.assertEqual(state.vpn[guid], frozenset([KEY]))
        self.assertEqual(state.chains[(guid, KEY)], (VPN, gdn("B"), udn("u")))

    def test_shortest_chain(self):
        guid = str(uuid.uuid4())
        tree = {udn("u"): user_entry("u", guid), VPN: group_entry([gdn("B"), udn("u")]),
                gdn("B"): group_entry([udn("u")])}
        state = self.collect(tree)
        self.assertEqual(len(state.chains[(guid, KEY)]), 2)

    def test_cycle_terminates(self):
        guid = str(uuid.uuid4())
        tree = {udn("u"): user_entry("u", guid), VPN: group_entry([gdn("A")]),
                gdn("A"): group_entry([gdn("B")]), gdn("B"): group_entry([gdn("A"), udn("u")])}
        state = self.collect(tree)
        self.assertEqual(list(state.vpn), [guid])

    def test_depth_cap(self):
        guid = str(uuid.uuid4())
        tree = {udn("u"): user_entry("u", guid), VPN: group_entry([gdn("g1")])}
        for i in range(1, 34):
            tree[gdn("g%d" % i)] = group_entry([gdn("g%d" % (i + 1)) if i < 33 else udn("u")])
        with self.assertRaises(SyncAbort) as ctx:
            self.collect(tree)
        self.assertIn("deeper", str(ctx.exception))

    def test_member_outside_search_base(self):
        guid = str(uuid.uuid4())
        outside = "CN=Out,OU=Elsewhere," + BASE
        tree = {outside: user_entry("out", guid), VPN: group_entry([outside, udn("in")]),
                udn("in"): user_entry("in", str(uuid.uuid4()))}
        cfg = make_cfg()
        module = FakeLdapModule(tree)
        src = directory.LdapDirectory(cfg, CANARY, ldap_module=module, control_class=FakeControl)
        src.connect()
        # The bulk search covers everything in the fake tree, so hide the outside user from it.
        original = src.read_users
        src.read_users = lambda: dict((k, v) for k, v in original().items() if k != outside)
        state = directory.collect(src, cfg)
        self.assertIn(guid, state.users)
        self.assertEqual(state.users[guid].sam, "out")
        self.assertIn(guid, state.vpn)

    def test_unreadable_member_aborts(self):
        tree = {udn("a"): user_entry("a", str(uuid.uuid4())), VPN: group_entry([udn("a"), gdn("hidden")]),
                gdn("hidden"): group_entry([])}
        with self.assertRaises(SyncAbort) as ctx:
            self.collect(tree, unreadable=[gdn("hidden")])
        self.assertIn(gdn("hidden"), str(ctx.exception))
        tree = {udn("a"): user_entry("a", str(uuid.uuid4())), VPN: group_entry([udn("a"), udn("ghost")])}
        with self.assertRaises(SyncAbort) as ctx:
            self.collect(tree)
        self.assertIn(udn("ghost"), str(ctx.exception))

    def test_fsp_skipped(self):
        fsp = "CN=S-1-5-21-1,CN=ForeignSecurityPrincipals," + BASE
        guid = str(uuid.uuid4())
        tree = {udn("a"): user_entry("a", guid), VPN: group_entry([udn("a"), fsp]), fsp: fsp_entry()}
        state = self.collect(tree)
        self.assertIn(guid, state.vpn)
        self.assertEqual(sum("foreignSecurityPrincipal" in w for w in state.warnings), 1)

    def test_empty_vpn_group_aborts(self):
        for tree in ({VPN: group_entry([])}, {VPN: group_entry([gdn("B")]), gdn("B"): group_entry([])}):
            with self.assertRaises(SyncAbort) as ctx:
                self.collect(tree)
            self.assertIn("is empty after expansion", str(ctx.exception))
        guid = str(uuid.uuid4())
        tree = {udn("d"): user_entry("d", guid, enabled=False), VPN: group_entry([udn("d")])}
        state = self.collect(tree)
        self.assertFalse(state.users[guid].enabled)
        self.assertIn(guid, state.vpn)
        with self.assertRaises(SyncAbort) as ctx:
            self.collect({VPN: group_entry([])}, referrals=3)
        self.assertIn("referral", str(ctx.exception))
        self.assertIn("3", str(ctx.exception))

    def test_empty_lan_group_warns(self):
        guid = str(uuid.uuid4())
        tree = {udn("a"): user_entry("a", guid), VPN: group_entry([udn("a")]), LAN: group_entry([])}
        state = self.collect(tree, make_cfg(lan=(LAN,)))
        self.assertEqual(state.lan, {})
        self.assertTrue(any("empty" in w for w in state.warnings))

    def test_same_group_in_both_maps(self):
        guid = str(uuid.uuid4())
        tree = {udn("a"): user_entry("a", guid), VPN: group_entry([udn("a")])}
        cfg = make_cfg(lan=(VPN,))
        module = FakeLdapModule(tree)
        src = directory.LdapDirectory(cfg, CANARY, ldap_module=module, control_class=FakeControl)
        src.connect()
        state = directory.collect(src, cfg)
        self.assertIn(guid, state.vpn)
        self.assertIn(guid, state.lan)
        self.assertEqual(module.conn.base_requests.count(VPN), 1)

    def test_computer_member_skipped(self):
        comp = "CN=PC1,OU=Computers," + BASE
        guid = str(uuid.uuid4())
        tree = {udn("a"): user_entry("a", guid), comp: user_entry(
            "pc1$", str(uuid.uuid4()), object_class=("top", "person", "organizationalPerson", "user", "computer")),
            VPN: group_entry([udn("a"), comp])}
        state = self.collect(tree)
        self.assertEqual(list(state.vpn), [guid])
        self.assertEqual(len(state.warnings), 1)


if __name__ == "__main__":
    unittest.main()
