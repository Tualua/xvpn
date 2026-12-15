# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Scenario tables for the pure reconcile core (plan 08-03). No fakes, no I/O: states in, plan out."""
import pathlib
import random
import sys
import unittest
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "files"))

from xvpn_ad_sync import config, reconcile  # noqa: E402
from xvpn_ad_sync.model import AdState, AdUser, PanelState, PanelUser, Squad  # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
