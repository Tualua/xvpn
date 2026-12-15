# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Scenario tables for the pure reconcile core (plan 08-03). No fakes, no I/O: states in, plan out."""
import dataclasses
import pathlib
import random
import sys
import unittest
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "files"))

from xvpn_ad_sync import config, reconcile  # noqa: E402
from xvpn_ad_sync.model import AdState, AdUser, Plan, PanelState, PanelUser, Squad  # noqa: E402
from xvpn_ad_sync.names import (  # noqa: E402
    AD_SYNC_TAG, FAR_FUTURE, format_marker, normalize_dn, panel_iso, parse_marker, parse_panel_iso)

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)
DAY = timedelta(days=1)
VPN_A = "CN=VPN-A,OU=Groups,DC=corp,DC=example"
VPN_B = "CN=VPN-B,OU=Groups,DC=corp,DC=example"
LAN_H = "CN=LAN-HQ,OU=Groups,DC=corp,DC=example"
LAN_N = "CN=LAN-Nested,OU=Groups,DC=corp,DC=example"
LAN_OLD = "CN=LAN-Old,OU=Groups,DC=corp,DC=example"
SAME = object()

SQUADS = dict(
    (name, Squad("u-" + name, name, 1)) for name in ("vpn-all", "vpn-b", "lan-hq", "lan-old", "manual-x")
)


def uid(name):
    return "u-" + name


def guid(n):
    return "00000000-0000-4000-8000-%012d" % n


G1, G2, G3, G4 = guid(1), guid(2), guid(3), guid(4)


def cfg(days=30):
    return config.parse_config({
        "ldap": {"uri": "ldaps://dc.corp.example", "ca_file": "/c", "bind_dn": "CN=svc,DC=corp,DC=example",
                 "bind_password_file": "/p", "base_dn": "DC=corp,DC=example"},
        "panel": {"url": "http://127.0.0.1:1", "token_file": "/t"},
        "vpn_groups": {VPN_A: ["vpn-all"], VPN_B: ["vpn-b"]},
        "squad_groups": {LAN_H: ["lan-hq"], LAN_OLD: ["lan-old"]},
        "delete_after_days": days,
        "apply": True,
    })


def key(dn):
    return normalize_dn(dn)


def ad_user(g, sam, enabled=True, expires=None):
    dn = "CN=%s,OU=Users,DC=corp,DC=example" % sam
    return AdUser(g, sam, dn, key(dn), enabled, expires)


def ad_state(*specs):
    """specs: (AdUser, vpn group DNs, lan group DNs)."""
    users, vpn, lan, chains = {}, {}, {}, {}
    for user, vpn_dns, lan_dns in specs:
        users[user.guid] = user
        for target, dns in ((vpn, vpn_dns), (lan, lan_dns)):
            if dns:
                target[user.guid] = frozenset(key(d) for d in dns)
            for dn in dns:
                chains[(user.guid, key(dn))] = (dn, user.dn)
    return AdState(users=users, vpn=vpn, lan=lan, chains=chains, groups={})


def present(g, sam, vpn=(VPN_A,), lan=(), enabled=True, expires=None):
    return ad_user(g, sam, enabled, expires), tuple(vpn), tuple(lan)


def owned(pid, username, g, name=SAME, status="ACTIVE", off=None, squads=("vpn-all",), expire=FAR_FUTURE,
          description=None):
    marker_name = username if name is SAME else name
    if description is None:
        description = format_marker(g, marker_name, off)
    return PanelUser(pid, username, status, expire, description, AD_SYNC_TAG, frozenset(uid(s) for s in squads))


def foreign(pid, username, tag=None, description=None, status="ACTIVE", squads=()):
    return PanelUser(pid, username, status, FAR_FUTURE, description, tag, frozenset(uid(s) for s in squads))


def run(ad, users, now=NOW, days=30, squads=SQUADS):
    return reconcile.reconcile(ad, PanelState(tuple(users), dict(squads)), now, cfg(days))


def kinds(plan):
    return [(a.kind, a.username) for a in plan.actions]


def finding_kinds(plan):
    return sorted(f.kind for f in plan.findings)


def project_again(ad, users, plan, now=NOW, days=30):
    panel = reconcile.project(PanelState(tuple(users), dict(SQUADS)), plan, now)
    return panel, reconcile.reconcile(ad, panel, now, cfg(days))


class LifecycleTest(unittest.TestCase):
    def test_round_trip(self):
        rec = owned(1, "u_one", G1)
        here = ad_state(present(G1, "u_one"))
        self.assertEqual(run(here, [rec]).actions, ())
        gone = ad_state((ad_user(G1, "u_one"), (), ()))
        plan = run(gone, [rec])
        self.assertEqual(kinds(plan), [("disable", "u_one")])
        action = plan.actions[0]
        self.assertEqual(action.payload, {"description": "ad:guid=%s;name=u_one;off=2026-12-14T00:00:00Z" % G1})
        self.assertEqual(action.reason, "left_groups")
        self.assertNotIn("activeInternalSquads", action.payload)
        panel = reconcile.project(PanelState((rec,), dict(SQUADS)), plan, NOW)
        disabled = panel.users[0]
        self.assertEqual(disabled.status, "DISABLED")
        self.assertEqual(parse_marker(disabled.description).off, NOW)
        again = reconcile.reconcile(gone, panel, NOW + 29 * DAY, cfg())
        self.assertEqual(again.actions, ())
        later = reconcile.reconcile(gone, panel, NOW + 30 * DAY, cfg())
        self.assertEqual([(a.kind, a.user_id, a.reason) for a in later.actions], [("delete", 1, "term_expired")])
        back = reconcile.reconcile(here, panel, NOW + 10 * DAY, cfg())
        self.assertEqual([(a.kind, a.user_id) for a in back.actions], [("enable", 1)])
        self.assertEqual(back.actions[0].payload, {"description": "ad:guid=%s;name=u_one" % G1})
        self.assertEqual(back.actions[0].reason, "returned")

    def test_disabled_in_ad_is_leaver(self):
        rec = owned(1, "u_one", G1)
        plan = run(ad_state(present(G1, "u_one", enabled=False)), [rec])
        self.assertEqual([(a.kind, a.reason) for a in plan.actions], [("disable", "disabled_in_ad")])

    def test_leaver_expired_or_limited(self):
        for status in ("EXPIRED", "LIMITED"):
            rec = owned(1, "u_one", G1, status=status)
            plan = run(ad_state((ad_user(G1, "u_one"), (), ())), [rec])
            self.assertEqual(kinds(plan), [("disable", "u_one")], status)

    def test_delete_boundary(self):
        off = NOW - 30 * DAY
        rec = owned(1, "u_one", G1, status="DISABLED", off=off)
        gone = ad_state((ad_user(G1, "u_one"), (), ()))
        self.assertEqual(run(gone, [rec], now=off + 30 * DAY - timedelta(seconds=1)).actions, ())
        self.assertEqual(kinds(run(gone, [rec], now=off + 30 * DAY)), [("delete", "u_one")])
        self.assertEqual(run(gone, [rec], now=off + 3650 * DAY, days=0).actions, ())

    def test_clock_skew(self):
        rec = owned(1, "u_one", G1, status="DISABLED", off=NOW + timedelta(hours=1))
        plan = run(ad_state((ad_user(G1, "u_one"), (), ())), [rec], days=1)
        self.assertEqual(plan.actions, ())
        self.assertEqual(finding_kinds(plan), ["clock_skew"])
        # even with the term long past in absolute terms the future stamp blocks the delete
        plan = run(ad_state((ad_user(G1, "u_one"), (), ())), [rec], now=NOW, days=1)
        self.assertEqual(plan.actions, ())

    def test_held_manual(self):
        rec = owned(1, "u_one", G1, status="DISABLED", off=None)
        for ad in (ad_state((ad_user(G1, "u_one"), (), ())), ad_state(present(G1, "u_one"))):
            for now in (NOW, NOW + 3650 * DAY):
                plan = run(ad, [rec], now=now)
                self.assertEqual(plan.actions, ())
                self.assertEqual(finding_kinds(plan), ["held_manual"])

    def test_stale_off_cleared(self):
        rec = owned(1, "u_one", G1, off=NOW - DAY)
        plan = run(ad_state(present(G1, "u_one")), [rec])
        self.assertEqual([(a.kind, a.reason) for a in plan.actions], [("update", "stale_off")])
        self.assertEqual(plan.actions[0].payload, {"description": "ad:guid=%s;name=u_one" % G1})

    def test_leaver_with_off_restamped(self):
        rec = owned(1, "u_one", G1, off=NOW - 40 * DAY)
        plan = run(ad_state((ad_user(G1, "u_one"), (), ())), [rec])
        self.assertEqual(kinds(plan), [("disable", "u_one")])
        self.assertEqual(plan.actions[0].payload["description"], "ad:guid=%s;name=u_one;off=2026-12-14T00:00:00Z" % G1)



def by_kind(plan, kind):
    return [a for a in plan.actions if a.kind == kind]


def desc(g, name=None, off=None):
    return format_marker(g, name, off)


def mixed():
    """One state with every kind of record (used by several tests)."""
    specs = [
        present(guid(11), "plain.new"), present(guid(12), "ret.new"),
        present(guid(13), "swap.b"), present(guid(14), "swap.a"),
        present(guid(15), "taken.name"), present(guid(16), "hm.new"), present(guid(17), "ab"),
        present(guid(18), "col.same"), present(guid(19), "col_same"),
        (ad_user(guid(20), "term_user"), (), ()), (ad_user(guid(21), "fresh_leaver"), (), ()),
        present(guid(22), "orig.name"), present(guid(23), "leg.new"), present(guid(24), "brand.new"),
    ]
    users = [
        owned(1, "plain_old", guid(11)),
        owned(2, "ret_old", guid(12), status="DISABLED", off=NOW - 5 * DAY),
        owned(3, "swap_a", guid(13)), owned(4, "swap_b", guid(14)),
        owned(5, "blk_old", guid(15)), foreign(6, "taken_name"),
        owned(7, "hm_old", guid(16), status="DISABLED", off=None),
        owned(8, "inv_old", guid(17)),
        owned(9, "col_old", guid(18)),
        owned(11, "term_user", guid(20), status="DISABLED", off=NOW - 31 * DAY),
        owned(12, "fresh_leaver", guid(21)),
        owned(13, "admin_edit", guid(22), name="orig_name"),
        owned(14, "leg_old", guid(23), name=None),
    ]
    return ad_state(*specs), users


class OwnershipNamingTest(unittest.TestCase):
    def test_conflict_with_untagged(self):
        here = ad_state(present(G1, "i.ivanov"))
        for other in (foreign(1, "i_ivanov"), foreign(1, "i_ivanov", tag="OTHER"),
                      foreign(1, "i_ivanov", tag="OTHER", description=desc(G1, "i_ivanov"))):
            plan = run(here, [other])
            self.assertEqual(plan.actions, ())
            self.assertEqual([f.kind for f in plan.findings], ["conflict"])
            self.assertIn("id 1", plan.findings[0].detail)

    def test_conflict_case_insensitive(self):
        plan = run(ad_state(present(G1, "i.ivanov")), [foreign(1, "I_Ivanov")])
        self.assertEqual((plan.actions, finding_kinds(plan)), ((), ["conflict"]))

    def test_foreign_marker(self):
        bad = PanelUser(1, "x_user", "ACTIVE", FAR_FUTURE, "ad:guid=%s note" % G1, AD_SYNC_TAG, frozenset())
        plan = run(ad_state((ad_user(G1, "x_user"), (), ())), [bad])
        self.assertEqual(plan.actions, ())
        self.assertEqual(finding_kinds(plan), ["foreign_marker"])
        # an untagged user with a valid marker is not owned either
        untagged = PanelUser(2, "y_user", "ACTIVE", FAR_FUTURE, desc(G2, "y_user"), None, frozenset())
        self.assertEqual(run(ad_state((ad_user(G2, "y_user"), (), ())), [untagged]).actions, ())

    def test_duplicate_guid(self):
        recs = [owned(1, "dup_a", G1), owned(2, "dup_b", G1)]
        for here in (ad_state(present(G1, "dup_a")), ad_state((ad_user(G1, "dup_a"), (), ()))):
            plan = run(here, recs)
            self.assertEqual(plan.actions, ())
            self.assertEqual(finding_kinds(plan), ["duplicate_guid"])

    def test_name_collision(self):
        here = ad_state(present(G1, "i.ivanov"), present(G2, "i_ivanov"))
        plan = run(here, [owned(1, "i_ivanov", G2)])
        self.assertEqual(plan.actions, ())
        self.assertEqual(sorted((f.kind, f.guid) for f in plan.findings),
                         [("name_collision", G1), ("name_collision", G2)])
        # no disable and no squad change for the existing record
        plan = run(here, [owned(1, "i_ivanov", G2, squads=("manual-x",))])
        self.assertEqual(plan.actions, ())

    def test_name_invalid(self):
        here = ad_state(present(G1, "Иван"), present(G2, "ab"), present(G3, "good.one"))
        plan = run(here, [])
        self.assertEqual(kinds(plan), [("create", "good_one")])
        self.assertEqual(sorted((f.kind, f.guid) for f in plan.findings), [("name_invalid", G1), ("name_invalid", G2)])

    def test_lan_only(self):
        here = ad_state(present(G1, "lan.user", vpn=(), lan=(LAN_H,)))
        plan = run(here, [])
        self.assertEqual((plan.actions, finding_kinds(plan)), ((), ["lan_only"]))
        plan = run(here, [owned(1, "lan_user", G1, squads=("vpn-all", "lan-hq"))])
        self.assertEqual([(a.kind, a.reason) for a in plan.actions], [("disable", "left_groups")])

    def test_rename(self):
        rec = owned(1, "old_name", G1)
        here = ad_state(present(G1, "new.name"))
        plan = run(here, [rec])
        self.assertEqual(kinds(plan), [("rename", "new_name")])
        action = plan.actions[0]
        self.assertEqual(action.user_id, 1)
        self.assertEqual(action.payload["username"], "new_name")
        self.assertEqual(action.payload["description"], "ad:guid=%s;name=new_name" % G1)
        self.assertEqual(action.payload["activeInternalSquads"], [uid("vpn-all")])
        self.assertEqual(action.fallback, ())
        panel, again = project_again(here, [rec], plan)
        self.assertEqual(again.actions, ())
        self.assertEqual([u.username for u in panel.users], ["new_name"])

    def test_rename_blocked_by_untagged(self):
        users = [owned(1, "old_name", G1), foreign(2, "New_Name")]
        plan = run(ad_state(present(G1, "new.name")), users)
        self.assertEqual(plan.actions, ())
        self.assertEqual(finding_kinds(plan), ["rename_blocked"])
        self.assertIn("id 2", plan.findings[0].detail)

    def test_rename_swap_held(self):
        users = [owned(1, "aa_one", G1), owned(2, "bb_two", G2)]
        here = ad_state(present(G1, "bb.two"), present(G2, "aa.one"))
        plan = run(here, users)
        self.assertEqual(plan.actions, ())
        self.assertEqual(finding_kinds(plan), ["rename_blocked", "rename_blocked"])
        self.assertEqual(sorted(f.detail for f in plan.findings),
                         ["target name held by Panel user id 1", "target name held by Panel user id 2"])

    def test_rename_chain_held(self):
        users = [owned(1, "old_a", G1), owned(2, "old_b", G2)]
        here = ad_state(present(G1, "old.b"), present(G2, "free.b"))
        plan = run(here, users)
        self.assertEqual(kinds(plan), [("rename", "free_b")])
        self.assertEqual(finding_kinds(plan), ["rename_blocked"])
        self.assertEqual(plan.findings[0].guid, G1)
        panel = reconcile.project(PanelState(tuple(users), dict(SQUADS)), plan, NOW)
        second = reconcile.reconcile(here, panel, NOW, cfg())
        self.assertEqual([(a.kind, a.username, a.user_id) for a in second.actions], [("rename", "old_b", 1)])
        panel2 = reconcile.project(panel, second, NOW)
        self.assertEqual(reconcile.reconcile(here, panel2, NOW, cfg()).actions, ())

    def test_rename_does_not_free_name_for_create(self):
        users = [owned(1, "old_name", G1)]
        here = ad_state(present(G1, "new.name"), present(G2, "old.name"))
        plan = run(here, users)
        self.assertEqual(kinds(plan), [("rename", "new_name")])
        self.assertEqual(finding_kinds(plan), ["conflict"])
        self.assertEqual(plan.findings[0].guid, G2)
        self.assertIn("id 1", plan.findings[0].detail)

    def test_rename_target_freed_by_delete(self):
        users = [owned(1, "old_name", G1), owned(2, "new_name", G2, status="DISABLED", off=NOW - 31 * DAY)]
        here = ad_state(present(G1, "new.name"), (ad_user(G2, "new_name"), (), ()))
        plan = run(here, users)
        self.assertEqual(kinds(plan), [("delete", "new_name"), ("rename", "new_name")])

    def test_create_blocked_by_owned_holder(self):
        here = ad_state(present(G2, "i.ivanov"), (ad_user(G1, "i_ivanov"), (), ()))
        inside = owned(1, "i_ivanov", G1, status="DISABLED", off=NOW - 5 * DAY)
        manual = owned(1, "i_ivanov", G1, status="DISABLED", off=None)
        for holder in (inside, manual):
            plan = run(here, [holder])
            self.assertEqual(plan.actions, ())
            conflict = [f for f in plan.findings if f.kind == "conflict"]
            self.assertEqual(len(conflict), 1)
            self.assertIn("id 1", conflict[0].detail)
            self.assertIn(G1, conflict[0].detail)
        expired = owned(1, "i_ivanov", G1, status="DISABLED", off=NOW - 31 * DAY)
        plan = run(here, [expired])
        self.assertEqual(kinds(plan), [("delete", "i_ivanov"), ("create", "i_ivanov")])

    def test_panel_renamed_no_writes(self):
        here = ad_state(present(G1, "i.ivanov"))
        for panel_name in ("I_Ivanov", "ivan_vip"):
            users = [owned(1, panel_name, G1, name="i_ivanov")]
            plan = run(here, users)
            self.assertEqual(plan.actions, (), panel_name)
            self.assertEqual(finding_kinds(plan), ["panel_renamed"])
            finding = plan.findings[0]
            self.assertIn(panel_name, finding.detail)
            self.assertIn("i_ivanov", finding.detail)
            self.assertIn("id 1", finding.detail)
            _, again = project_again(here, users, plan)
            self.assertEqual((again.actions, finding_kinds(again)), ((), ["panel_renamed"]))

    def test_panel_renamed_still_aligned(self):
        users = [owned(1, "ivan_vip", G1, name="i_ivanov")]
        plan = run(ad_state(present(G1, "i.ivanov", lan=(LAN_H,))), users)
        self.assertEqual([(a.kind, a.user_id) for a in plan.actions], [("update", 1)])
        self.assertEqual(plan.actions[0].payload, {"activeInternalSquads": sorted([uid("vpn-all"), uid("lan-hq")])})
        self.assertEqual(finding_kinds(plan), ["panel_renamed"])

    def test_ad_case_only_change(self):
        plan = run(ad_state(present(G1, "I.Ivanov")), [owned(1, "i_ivanov", G1)])
        self.assertEqual((plan.actions, plan.findings), ((), ()))

    def test_legacy_marker_backfill(self):
        here = ad_state(present(G1, "i.ivanov"))
        plan = run(here, [owned(1, "i_ivanov", G1, name=None)])
        self.assertEqual([(a.kind, a.reason) for a in plan.actions], [("update", "marker_name")])
        self.assertEqual(plan.actions[0].payload, {"description": "ad:guid=%s;name=i_ivanov" % G1})
        users = [owned(1, "old_name", G1, name=None)]
        there = ad_state(present(G1, "new.name"))
        plan = run(there, users)
        self.assertEqual([(a.kind, a.reason) for a in plan.actions], [("update", "marker_name")])
        self.assertEqual(plan.actions[0].payload, {"description": "ad:guid=%s;name=new_name" % G1})
        _, again = project_again(there, users, plan)
        self.assertEqual((again.actions, finding_kinds(again)), ((), ["panel_renamed"]))
        back = run(here, [owned(1, "i_ivanov", G1, name=None, status="DISABLED", off=NOW - DAY)])
        self.assertEqual([(a.kind, a.reason) for a in back.actions], [("enable", "returned")])
        self.assertEqual(back.actions[0].payload["description"], "ad:guid=%s;name=i_ivanov" % G1)

    def test_rename_already_renamed_in_panel(self):
        here = ad_state(present(G1, "new.name"))
        for panel_name in ("new_name", "New_Name"):
            users = [owned(1, panel_name, G1, name="old_name")]
            plan = run(here, users)
            self.assertEqual([(a.kind, a.reason) for a in plan.actions], [("update", "marker_name")], panel_name)
            self.assertEqual(plan.actions[0].payload, {"description": "ad:guid=%s;name=new_name" % G1})
            if panel_name == "New_Name":
                _, again = project_again(here, users, plan)
                self.assertEqual((again.actions, finding_kinds(again)), ((), ["panel_renamed"]))

    def test_held_rename_still_aligns(self):
        returning = owned(1, "old_name", G1, status="DISABLED", off=NOW - DAY, squads=())
        here = ad_state(present(G1, "new.name"))
        plan = run(here, [returning, foreign(2, "new_name")])
        self.assertEqual(finding_kinds(plan), ["rename_blocked"])
        self.assertEqual([(a.kind, a.user_id) for a in plan.actions], [("enable", 1)])
        self.assertEqual(plan.actions[0].payload["description"], "ad:guid=%s;name=old_name" % G1)
        self.assertEqual(plan.actions[0].payload["activeInternalSquads"], [uid("vpn-all")])
        active = owned(1, "old_name", G1)
        plan = run(ad_state(present(G1, "new.name", lan=(LAN_H,))), [active, foreign(2, "new_name")])
        self.assertEqual([(a.kind, a.user_id) for a in plan.actions], [("update", 1)])
        self.assertEqual(finding_kinds(plan), ["rename_blocked"])
        self.assertEqual(kinds(run(here, [returning])), [("rename", "new_name")])

    def test_rename_carries_fallback(self):
        here = ad_state(present(G1, "new.name"))
        returning = owned(1, "old_name", G1, status="DISABLED", off=NOW - DAY, squads=())
        plan = run(here, [returning])
        held = run(here, [returning, foreign(2, "new_name")])
        self.assertEqual(kinds(plan), [("rename", "new_name")])
        self.assertEqual(plan.actions[0].fallback, held.actions)
        self.assertEqual(len(held.actions), 1)
        fb = plan.actions[0].fallback[0]
        self.assertEqual((fb.kind, fb.user_id), ("enable", 1))
        self.assertEqual(fb.payload["description"], "ad:guid=%s;name=old_name" % G1)
        stale = owned(1, "old_name", G1, off=NOW - DAY)
        plan = run(here, [stale])
        self.assertEqual([(a.kind, a.user_id, a.payload) for a in plan.actions[0].fallback],
                         [("update", 1, {"description": "ad:guid=%s;name=old_name" % G1})])
        self.assertEqual(run(here, [owned(1, "old_name", G1)]).actions[0].fallback, ())
        # project ignores fallback: with and without it the same state results
        bare = Plan(actions=tuple(dataclasses.replace(a, fallback=()) for a in plan.actions))
        self.assertEqual(reconcile.project(PanelState((stale,), dict(SQUADS)), plan, NOW),
                         reconcile.project(PanelState((stale,), dict(SQUADS)), bare, NOW))

    def test_rename_held_manual(self):
        rec = owned(1, "old_name", G1, status="DISABLED", off=None)
        plan = run(ad_state(present(G1, "new.name")), [rec])
        self.assertEqual((plan.actions, finding_kinds(plan)), ((), ["held_manual"]))

    def test_rename_returning(self):
        rec = owned(1, "old_name", G1, status="DISABLED", off=NOW - DAY)
        plan = run(ad_state(present(G1, "new.name")), [rec])
        self.assertEqual(kinds(plan), [("rename", "new_name")])
        self.assertEqual(plan.actions[0].payload["description"], "ad:guid=%s;name=new_name" % G1)

    def test_rename_stale_off(self):
        rec = owned(1, "old_name", G1, off=NOW - DAY)
        plan = run(ad_state(present(G1, "new.name")), [rec])
        self.assertEqual(kinds(plan), [("rename", "new_name")])
        self.assertNotIn("off=", plan.actions[0].payload["description"])

    def test_rename_recreates_same_guid(self):
        here, users = mixed()
        plan = run(here, users)
        by_id = dict((u.id, u) for u in users)
        renames = by_kind(plan, "rename")
        self.assertEqual(sorted(a.user_id for a in renames), [1, 2])
        known = set(s.uuid for s in SQUADS.values())
        for action in renames:
            old_marker = parse_marker(by_id[action.user_id].description)
            new_marker = parse_marker(action.payload["description"])
            self.assertEqual(new_marker.guid, old_marker.guid)
            self.assertEqual(new_marker.name, action.payload["username"])
            self.assertNotEqual(old_marker.name, new_marker.name)
            self.assertIsNone(new_marker.off)
            self.assertEqual(reconcile.post_payload_problems(action.payload, NOW, known), ())
        deletes = by_kind(plan, "delete")
        self.assertEqual([a.user_id for a in deletes], [11])
        for action in deletes:
            rec = by_id[action.user_id]
            self.assertEqual(rec.status, "DISABLED")
            self.assertIsNotNone(parse_marker(rec.description).off)
        removed = set(a.user_id for a in plan.actions if a.kind in ("rename", "delete"))
        self.assertTrue(removed.isdisjoint([3, 4, 5, 7, 8, 9, 12, 13, 14]))

    def test_rename_not_when_new_name_unusable(self):
        for sam, other in (("ab", None), ("new.name", present(G2, "new_name"))):
            specs = [present(G1, sam)] + ([other] if other else [])
            for rec in (owned(1, "old_name", G1), owned(1, "old_name", G1, status="DISABLED", off=NOW - DAY)):
                plan = run(ad_state(*specs), [rec])
                self.assertEqual(plan.actions, (), sam)
                self.assertTrue(any(f.guid == G1 and f.kind in ("name_invalid", "name_collision") for f in plan.findings))

    def test_frozen_expired_term_no_delete(self):
        rec = owned(1, "old_name", G1, status="DISABLED", off=NOW - 31 * DAY)
        for specs in ([present(G1, "ab")], [present(G1, "new.name"), present(G2, "new_name")]):
            plan = run(ad_state(*specs, present(G3, "old.name")), [rec])
            self.assertEqual(plan.actions, ())
            self.assertTrue(any(f.kind in ("name_invalid", "name_collision") and f.guid == G1 for f in plan.findings))
            self.assertTrue(any(f.kind == "conflict" and f.guid == G3 for f in plan.findings))
        # control: a record that really left the groups with the same term is deleted
        control = run(ad_state((ad_user(G1, "old_name"), (), ())), [rec])
        self.assertEqual(kinds(control), [("delete", "old_name")])


if __name__ == "__main__":
    unittest.main()
