# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Integration tests of one sync run over FakeDirectory/FakeConn and the FakePanel HTTP server (plan 08-06)."""
import copy
import os
import pathlib
import sys
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "files"))

from tests.unit.fake_ldap import (  # noqa: E402
    FakeControl, FakeDirectory, FakeLdapModule, filetime, group_entry, user_entry,
)
from tests.unit.fake_panel import FakePanel  # noqa: E402
from xvpn_ad_sync import config, directory, profiles as profiles_mod, rules, runner  # noqa: E402
from xvpn_ad_sync.model import Action, SyncAbort  # noqa: E402
from xvpn_ad_sync.names import format_marker, panel_iso  # noqa: E402
from xvpn_ad_sync.panel import PanelClient  # noqa: E402

BASE = "DC=corp,DC=example"
VPN_DN = "CN=VPN-Users,OU=Groups," + BASE
HQ_DN = "CN=LAN-HQ,OU=Groups," + BASE
LAB_DN = "CN=LAN-LAB,OU=Groups," + BASE
NOW = datetime.now(timezone.utc).replace(microsecond=0)
DAY = timedelta(days=1)
OWN = ["127.0.0.0/8"]
LEGACY = object()


def guid(n):
    return str(uuid.UUID(int=n))


def udn(sam):
    return "CN=%s,OU=Users,%s" % (sam, BASE)


def writes(fake, start=0):
    return [r for r in fake.requests[start:] if r["method"] in ("POST", "PATCH", "DELETE")]


def sig(request):
    method, path, body = request["method"], request["path"], request["json"] or {}
    if path == "/api/users" and method == "PATCH":
        return (method, "/api/users#%s" % body["id"])
    if path == "/api/users" and method == "POST":
        return (method, "/api/users:%s" % body["username"])
    if path == "/api/config-profiles":
        return (method, "/api/config-profiles#%s" % body["uuid"])
    return (method, path)


def sigs(fake, start=0):
    return [sig(r) for r in writes(fake, start)]


def make_config(raw_map):
    lr = rules.load()
    blocks = lr.build_squad_blocks(lr.normalize_squads(raw_map), OWN)
    return {
        "outbounds": [{"tag": "DIRECT", "protocol": "freedom"}] + blocks["outbounds"] + [{"tag": "BLOCK", "protocol": "blackhole"}],
        "dns": {"servers": ["1.1.1.1"]},
        "inbounds": [{"tag": "in", "streamSettings": {"realitySettings": {"privateKey": "k"}}}],
        "routing": {"rules": [{"type": "field", "ip": OWN, "outboundTag": "BLOCK"}] + blocks["rules"]},
    }


def rule_users(profile, tag):
    for rule in profile["config"]["routing"]["rules"]:
        if rule.get("ruleTag") == "xvpn-lan:" + tag:
            return [u for u in rule["user"] if u != "xvpn:noone"]
    return None


def owned(fake, uid, username, n, status="ACTIVE", squads=(), off=None, marker_name=None, expire_at=None):
    """An AD_SYNC record; marker_name defaults to the username, LEGACY gives a marker without name=."""
    name = username if marker_name is None else marker_name
    if name is LEGACY:
        description = "ad:guid=" + guid(n)
    else:
        description = format_marker(guid(n), name, off)
    return fake.seed_user(uid, username, status=status, squad_uuids=list(squads), tag="AD_SYNC",
                          description=description, expire_at=expire_at)


def record(fake, uid):
    return next(u for u in fake.users if u["id"] == uid)


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.token_file = os.path.join(self.tmp.name, "tok")
        with open(self.token_file, "w") as handle:
            handle.write("tok-" + uuid.uuid4().hex + "\n")
        self.pw_file = os.path.join(self.tmp.name, "pw")
        with open(self.pw_file, "w") as handle:
            handle.write("secret\n")

    def cfg(self, fake, apply=True, days=30, lan=True, vpn_squads=("vpn-all",)):
        data = {
            "ldap": {"uri": "ldaps://dc.corp.example", "ca_file": "/etc/ca.pem", "bind_dn": "CN=svc," + BASE,
                     "bind_password_file": self.pw_file, "base_dn": BASE},
            "panel": {"url": fake.url, "token_file": self.token_file},
            "vpn_groups": {VPN_DN: list(vpn_squads)},
            "delete_after_days": days,
            "apply": apply,
        }
        if lan:
            data["squad_groups"] = {HQ_DN: ["lan-hq"], LAB_DN: ["lan-lab"]}
        return config.parse_config(data)

    def panel(self, fake, profiles=True):
        self.vpn = fake.seed_squad("vpn-all", [uuid.uuid4().hex], squad_uuid=str(uuid.UUID(int=0xA1)))
        self.hq = fake.seed_squad("lan-hq", squad_uuid=str(uuid.UUID(int=0xA2)))
        self.lab = fake.seed_squad("lan-lab", squad_uuid=str(uuid.UUID(int=0xA3)))
        self.p1 = self.p2 = None
        if profiles:
            self.p1 = fake.seed_profile("P1", make_config({"lan-hq": ["10.1.0.0/16"]}))
            self.p2 = fake.seed_profile("P2", make_config({"lan-hq": ["10.1.0.0/16"], "lan-lab": ["10.2.0.0/16"]}))

    def ad(self, users, vpn=(), hq=(), lab=(), **switches):
        """users: (sam, n[, kwargs]); vpn/hq/lab: sams that are members of the groups."""
        entries, dns = {}, {}
        for item in users:
            sam, n = item[0], item[1]
            kwargs = item[2] if len(item) > 2 else {}
            dns[sam] = udn(sam)
            entries[dns[sam]] = user_entry(sam, guid(n), **kwargs)
        entries[VPN_DN] = group_entry([dns[s] for s in vpn])
        entries[HQ_DN] = group_entry([dns[s] for s in hq])
        entries[LAB_DN] = group_entry([dns[s] for s in lab])
        return FakeDirectory(entries, **switches)

    def client(self, fake):
        return PanelClient(fake.url, "tok", timeout=10)

    def go(self, fake, ad, apply=True, now=NOW, cfg=None, **kwargs):
        cfg = cfg or self.cfg(fake, apply)
        return runner.run(cfg, ad, self.client(fake), now, **kwargs)


class TracerTest(Env):
    def scenario(self, fake):
        self.panel(fake)
        v = self.vpn["uuid"]
        owned(fake, 1, "leave_one", 1, squads=[v])
        owned(fake, 2, "back_one", 2, status="DISABLED", squads=[v], off=NOW - 2 * DAY)
        owned(fake, 3, "old_name", 3, squads=[v])
        owned(fake, 4, "gone_one", 4, status="DISABLED", squads=[v], off=NOW - 31 * DAY)
        return self.ad(
            [("leave.one", 1), ("back.one", 2), ("new.name", 3), ("gone.one", 4), ("i.ivanov", 5)],
            vpn=["back.one", "new.name", "i.ivanov"], hq=["i.ivanov"],
        )

    def test_tracer_full_run(self):
        with FakePanel() as fake:
            ad = self.scenario(fake)
            res = self.go(fake, ad)
            posts = [r for r in writes(fake) if (r["method"], r["path"]) == ("POST", "/api/users")]
            new = [p for p in posts if p["json"]["username"] == "i_ivanov"]
            self.assertEqual(len(new), 1)
            self.assertEqual(new[0]["json"]["activeInternalSquads"], sorted([self.vpn["uuid"], self.hq["uuid"]]))
            self.assertEqual(sigs(fake).count(("DELETE", "/api/users/3")), 1)
            self.assertEqual(sigs(fake).count(("POST", "/api/users:new_name")), 1)
            patches = [r for r in writes(fake) if r["path"] == "/api/config-profiles"]
            self.assertEqual(sorted(p["json"]["uuid"] for p in patches), sorted([self.p1["uuid"], self.p2["uuid"]]))
            self.assertEqual(res.exit_class, "ok")
            self.assertEqual(record(fake, 1)["status"], "DISABLED")
            self.assertEqual(record(fake, 2)["status"], "ACTIVE")
            self.assertNotIn("off=", record(fake, 2)["description"])
            self.assertEqual(rule_users(self.p1, "lan-hq"), ["4"])

    def test_second_run_idempotent(self):
        with FakePanel() as fake:
            ad = self.scenario(fake)
            self.go(fake, ad)
            start = len(fake.requests)
            res = self.go(fake, ad)
            self.assertEqual(writes(fake, start), [])
            self.assertEqual(res.plan.actions, ())
            self.assertEqual(res.exit_class, "ok")

    def test_request_order(self):
        with FakePanel() as fake:
            ad = self.scenario(fake)
            self.go(fake, ad)
            self.assertEqual(sigs(fake), [
                ("DELETE", "/api/users/4"),
                ("DELETE", "/api/users/3"),
                ("POST", "/api/users:new_name"),
                ("POST", "/api/users:i_ivanov"),
                ("PATCH", "/api/users#1"),
                ("POST", "/api/users/1/actions/disable"),
                ("POST", "/api/users/2/actions/enable"),
                ("PATCH", "/api/users#2"),
                ("PATCH", "/api/config-profiles#" + self.p1["uuid"]),
                ("PATCH", "/api/config-profiles#" + self.p2["uuid"]),
            ])
            stamp = writes(fake)[4]["json"]
            self.assertIn(";off=", stamp["description"])
            self.assertEqual(set(stamp), {"id", "description"})

    def test_counters(self):
        with FakePanel() as fake:
            ad = self.scenario(fake)
            res = self.go(fake, ad)
            self.assertEqual(res.counters, {
                "created": 1, "renamed": 1, "disabled": 1, "enabled": 1, "deleted": 1, "squads_changed": 0,
                "expire_changed": 0, "profiles_patched": 2, "conflicts": 0, "errors": 0,
            })
            self.assertEqual(res.exit_class, "ok")
            self.assertEqual(res.mode, "apply")


class RenameExecutorTest(Env):
    def test_rename_swap_no_writes(self):
        with FakePanel() as fake:
            self.panel(fake)
            v = self.vpn["uuid"]
            owned(fake, 1, "a_one", 1, squads=[v])
            owned(fake, 2, "b_two", 2, squads=[v])
            ad = self.ad([("b.two", 1), ("a.one", 2)], vpn=["b.two", "a.one"])
            for _ in range(2):
                res = self.go(fake, ad)
                self.assertEqual(writes(fake), [])
                self.assertEqual([f.kind for f in res.plan.findings], ["rename_blocked", "rename_blocked"])
            self.assertEqual((record(fake, 1)["username"], record(fake, 2)["username"]), ("a_one", "b_two"))

    def test_rename_after_failed_delete_skipped(self):
        with FakePanel() as fake:
            self.panel(fake)
            owned(fake, 1, "old_name", 1, squads=[self.vpn["uuid"]])
            owned(fake, 2, "new_name", 2, status="DISABLED", off=NOW - 31 * DAY)
            ad = self.ad([("new.name", 1), ("gone.one", 2)], vpn=["new.name"])
            fake.fail_on("DELETE", "/api/users/2", 500)
            res = self.go(fake, ad)
            self.assertEqual(sigs(fake), [("DELETE", "/api/users/2")])
            rename = [o for o in res.outcomes if o["kind"] == "rename"][0]
            self.assertEqual((rename["status"], rename["error"]), ("skipped", "target name not freed"))
            self.assertEqual(res.exit_class, "write_errors")
            start = len(fake.requests)
            res = self.go(fake, ad)
            self.assertEqual(sigs(fake, start), [("DELETE", "/api/users/2"), ("DELETE", "/api/users/1"),
                                                  ("POST", "/api/users:new_name")])
            self.assertEqual(res.exit_class, "ok")

    def test_create_after_failed_delete_skipped(self):
        with FakePanel() as fake:
            self.panel(fake)
            owned(fake, 1, "i_ivanov", 1, status="DISABLED", off=NOW - 31 * DAY)
            ad = self.ad([("gone.one", 1), ("i.ivanov", 2)], vpn=["i.ivanov"])
            fake.fail_on("DELETE", "/api/users/1", 500)
            res = self.go(fake, ad)
            self.assertNotIn(("POST", "/api/users:i_ivanov"), sigs(fake))
            create = [o for o in res.outcomes if o["kind"] == "create"][0]
            self.assertEqual((create["status"], create["error"]), ("skipped", "target name not freed"))
            self.assertEqual(res.exit_class, "write_errors")
            start = len(fake.requests)
            res = self.go(fake, ad)
            self.assertEqual(sigs(fake, start), [("DELETE", "/api/users/1"), ("POST", "/api/users:i_ivanov")])
            start = len(fake.requests)
            self.go(fake, ad)
            self.assertEqual(writes(fake, start), [])

    def test_rename_chain_held_executor(self):
        with FakePanel() as fake:
            self.panel(fake)
            v = self.vpn["uuid"]
            owned(fake, 1, "x_one", 1, squads=[v])
            owned(fake, 2, "y_two", 2, squads=[v])
            ad = self.ad([("y.two", 1), ("z.three", 2)], vpn=["y.two", "z.three"])
            self.go(fake, ad)
            self.assertEqual(sigs(fake), [("DELETE", "/api/users/2"), ("POST", "/api/users:z_three")])
            start = len(fake.requests)
            self.go(fake, ad)
            self.assertEqual(sigs(fake, start), [("DELETE", "/api/users/1"), ("POST", "/api/users:y_two")])
            start = len(fake.requests)
            self.go(fake, ad)
            self.assertEqual(writes(fake, start), [])

    def test_rename_expired_account_executor(self):
        with FakePanel() as fake:
            self.panel(fake)
            owned(fake, 1, "old_name", 1, status="EXPIRED", squads=[self.vpn["uuid"]], expire_at=panel_iso(NOW - 2 * DAY))
            ad = self.ad([("new.name", 1, {"expires": filetime(NOW - DAY)})], vpn=["new.name"])
            self.go(fake, ad)
            self.assertEqual(sigs(fake), [("DELETE", "/api/users/1"), ("POST", "/api/users:new_name")])
            body = writes(fake)[1]["json"]
            self.assertEqual(body["description"], format_marker(guid(1), "new_name"))
            expire = datetime.strptime(body["expireAt"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
            self.assertGreater(expire, NOW)
            self.assertLessEqual(expire, NOW + timedelta(seconds=60))
            start = len(fake.requests)
            self.go(fake, ad, now=NOW + timedelta(minutes=5))
            self.assertEqual(writes(fake, start), [])

    def test_rename_returning_user(self):
        with FakePanel() as fake:
            self.panel(fake)
            owned(fake, 1, "old_name", 1, status="DISABLED", squads=[self.vpn["uuid"]], off=NOW - 2 * DAY)
            ad = self.ad([("new.name", 1)], vpn=["new.name"])
            self.go(fake, ad)
            self.assertEqual(sigs(fake), [("DELETE", "/api/users/1"), ("POST", "/api/users:new_name")])
            body = writes(fake)[1]["json"]
            self.assertEqual(body["description"], format_marker(guid(1), "new_name"))
            self.assertEqual(body["activeInternalSquads"], [self.vpn["uuid"]])
            self.assertEqual(fake.users[-1]["status"], "ACTIVE")
            start = len(fake.requests)
            self.go(fake, ad)
            self.assertEqual(writes(fake, start), [])

    def test_panel_renamed_no_writes_executor(self):
        with FakePanel() as fake:
            self.panel(fake)
            v = self.vpn["uuid"]
            a = owned(fake, 1, "I_Ivanov", 1, squads=[v], marker_name="i_ivanov")
            b = owned(fake, 2, "petr_vip", 2, squads=[v], marker_name="p_petrov")
            ad = self.ad([("i.ivanov", 1), ("p.petrov", 2)], vpn=["i.ivanov", "p.petrov"])
            for _ in range(2):
                res = self.go(fake, ad)
                self.assertEqual(writes(fake), [])
                self.assertEqual([f.kind for f in res.plan.findings], ["panel_renamed", "panel_renamed"])
                self.assertEqual(res.counters["conflicts"], 2)
            self.assertEqual((record(fake, 1)["username"], record(fake, 1)["shortUuid"]), ("I_Ivanov", a["shortUuid"]))
            self.assertEqual((record(fake, 2)["username"], record(fake, 2)["shortUuid"]), ("petr_vip", b["shortUuid"]))

    def test_legacy_marker_one_patch(self):
        with FakePanel() as fake:
            self.panel(fake)
            rec = owned(fake, 1, "old_name", 1, squads=[self.vpn["uuid"]], marker_name=LEGACY)
            ad = self.ad([("new.name", 1)], vpn=["new.name"])
            self.go(fake, ad)
            self.assertEqual(sigs(fake), [("PATCH", "/api/users#1")])
            self.assertEqual(writes(fake)[0]["json"]["description"], "ad:guid=%s;name=new_name" % guid(1))
            self.assertEqual(record(fake, 1)["shortUuid"], rec["shortUuid"])
            start = len(fake.requests)
            res = self.go(fake, ad)
            self.assertEqual(writes(fake, start), [])
            self.assertEqual([f.kind for f in res.plan.findings], ["panel_renamed"])

    def test_held_rename_enables_executor(self):
        with FakePanel() as fake:
            self.panel(fake)
            rec = owned(fake, 1, "old_name", 1, status="DISABLED", squads=[self.vpn["uuid"]], off=NOW - 2 * DAY)
            fake.seed_user(2, "new_name")
            ad = self.ad([("new.name", 1)], vpn=["new.name"])
            res = self.go(fake, ad)
            self.assertEqual(sigs(fake), [("POST", "/api/users/1/actions/enable"), ("PATCH", "/api/users#1")])
            self.assertEqual(writes(fake)[1]["json"]["description"], format_marker(guid(1), "old_name"))
            self.assertEqual([f.kind for f in res.plan.findings], ["rename_blocked"])
            self.assertEqual((record(fake, 1)["status"], record(fake, 1)["shortUuid"]), ("ACTIVE", rec["shortUuid"]))

    def test_rename_skipped_applies_fallback(self):
        with FakePanel() as fake:
            self.panel(fake)
            rec = owned(fake, 1, "old_name", 1, status="DISABLED", squads=[self.vpn["uuid"]], off=NOW - 2 * DAY)
            owned(fake, 2, "new_name", 2, status="DISABLED", off=NOW - 31 * DAY)
            ad = self.ad([("new.name", 1), ("gone.one", 2)], vpn=["new.name"])
            fake.fail_on("DELETE", "/api/users/2", 500)
            res = self.go(fake, ad)
            self.assertEqual(sigs(fake), [("DELETE", "/api/users/2"), ("POST", "/api/users/1/actions/enable"),
                                          ("PATCH", "/api/users#1")])
            self.assertEqual(writes(fake)[2]["json"]["description"], format_marker(guid(1), "old_name"))
            rename = [o for o in res.outcomes if o["kind"] == "rename"][0]
            self.assertEqual((rename["status"], rename["error"]), ("skipped", "target name not freed"))
            fallback = [o for o in res.outcomes if o["detail"] == "rename fallback"]
            self.assertEqual([(o["kind"], o["status"]) for o in fallback], [("enable", "done")])
            self.assertEqual(res.exit_class, "write_errors")
            self.assertEqual(res.counters["enabled"], 1)
            self.assertEqual((record(fake, 1)["status"], record(fake, 1)["shortUuid"]), ("ACTIVE", rec["shortUuid"]))
            start = len(fake.requests)
            self.go(fake, ad)
            self.assertEqual(sigs(fake, start), [("DELETE", "/api/users/2"), ("DELETE", "/api/users/1"),
                                                  ("POST", "/api/users:new_name")])
            start = len(fake.requests)
            self.go(fake, ad)
            self.assertEqual(writes(fake, start), [])

    def test_gate_failed_rename_enables_executor(self):
        with FakePanel() as fake:
            self.panel(fake)
            rec = owned(fake, 1, "old_name", 1, status="DISABLED", squads=[self.vpn["uuid"], str(uuid.uuid4())],
                        off=NOW - 2 * DAY)
            ad = self.ad([("new.name", 1)], vpn=["new.name"])
            res = self.go(fake, ad)
            self.assertEqual(sigs(fake), [("POST", "/api/users/1/actions/enable"), ("PATCH", "/api/users#1")])
            self.assertEqual(writes(fake)[1]["json"]["description"], format_marker(guid(1), "old_name"))
            self.assertEqual([f.kind for f in res.plan.findings], ["payload_invalid"])
            self.assertEqual((record(fake, 1)["status"], record(fake, 1)["shortUuid"]), ("ACTIVE", rec["shortUuid"]))

    def test_rename_delete_does_not_free_name(self):
        with FakePanel() as fake:
            self.panel(fake, profiles=False)
            owned(fake, 1, "old_name", 1)
            client = self.client(fake)
            users = dict((u.id, u) for u in client.read_users())

            def payload(name, n):
                return {"username": name, "expireAt": "2099-12-31T00:00:00.000Z", "tag": "AD_SYNC",
                        "description": format_marker(guid(n), name), "activeInternalSquads": []}

            executor = runner.ApplyExecutor(client)
            rename = Action("rename", "new_name", guid=guid(1), user_id=1, payload=payload("new_name", 1))
            create = Action("create", "old_name", guid=guid(2), payload=payload("old_name", 2))
            first = executor.execute(rename, users)
            second = executor.execute(create, users)
            self.assertEqual(first["status"], "done")
            self.assertEqual((second["status"], second["error"]), ("skipped", "target name not freed"))
            self.assertNotIn(("POST", "/api/users:old_name"), sigs(fake))
            self.assertEqual(sigs(fake), [("DELETE", "/api/users/1"), ("POST", "/api/users:new_name")])

    def test_frozen_returning_no_requests(self):
        for sam_other in (None, "dup_user"):
            with FakePanel() as fake:
                self.panel(fake)
                rec = owned(fake, 1, "old_name", 1, status="DISABLED", squads=[self.vpn["uuid"]], off=NOW - 2 * DAY)
                if sam_other is None:
                    ad = self.ad([("ab", 1)], vpn=["ab"])
                    kind = "name_invalid"
                else:
                    ad = self.ad([("dup.user", 1), ("dup_user", 2)], vpn=["dup.user", "dup_user"])
                    kind = "name_collision"
                res = self.go(fake, ad)
                self.assertEqual(writes(fake), [])
                self.assertEqual(record(fake, 1)["status"], "DISABLED")
                self.assertEqual(record(fake, 1)["description"], rec["description"])
                self.assertIn((kind, guid(1)), [(f.kind, f.guid) for f in res.plan.findings])
                self.assertEqual(res.counters["errors"], len(res.plan.findings))
                self.assertEqual(res.exit_class, "ok")


class AbortTest(Env):
    """Every incomplete read or invalid Panel precondition stops the run before the first write (SAFE-01)."""

    def arm(self, fake):
        """A Panel in which a run that went on would disable a leaver and create a user."""
        self.panel(fake)
        owned(fake, 1, "leave_one", 1, squads=[self.vpn["uuid"]])

    def tree(self, members=("i.ivanov",), extra=None):
        tree = {udn("i.ivanov"): user_entry("i.ivanov", guid(2)), udn("leave.one"): user_entry("leave.one", guid(1))}
        tree[VPN_DN] = group_entry([udn(m) for m in members])
        tree[HQ_DN] = group_entry([])
        tree[LAB_DN] = group_entry([])
        tree.update(extra or {})
        return tree

    def ldap(self, fake, tree, **switches):
        module = FakeLdapModule(tree, **switches)
        src = directory.LdapDirectory(self.cfg(fake), "pw", ldap_module=module, control_class=FakeControl)
        src.connect()
        return src, module

    def aborts(self, fake, source, stage, cfg=None):
        with self.assertRaises(SyncAbort) as ctx:
            self.go(fake, source, cfg=cfg)
        self.assertEqual(ctx.exception.stage, stage)
        self.assertEqual(writes(fake), [])
        return ctx.exception

    def test_abort_ldap_error(self):
        with FakePanel() as fake:
            self.arm(fake)
            src, module = self.ldap(fake, self.tree())

            def down(*args, **kwargs):
                raise module.SERVER_DOWN({"desc": "Can't contact LDAP server"})

            module.conn.search_ext = down
            self.aborts(fake, src, "ad")
            self.aborts(fake, self.ad([("i.ivanov", 2)], vpn=["i.ivanov"], abort_users=True), "ad")

    def test_abort_missing_paged_control(self):
        with FakePanel() as fake:
            self.arm(fake)
            src, _ = self.ldap(fake, self.tree(), drop_control_from=1)
            self.aborts(fake, src, "ad")

    def test_abort_sizelimit(self):
        with FakePanel() as fake:
            self.arm(fake)
            src, _ = self.ldap(fake, self.tree(), sizelimit=True)
            self.aborts(fake, src, "ad")

    def test_abort_empty_vpn_group(self):
        with FakePanel() as fake:
            self.arm(fake)
            src, _ = self.ldap(fake, self.tree(members=()))
            self.aborts(fake, src, "ad")

    def test_abort_unreadable_member(self):
        with FakePanel() as fake:
            self.arm(fake)
            hidden = "CN=Hidden,OU=Users," + BASE
            tree = self.tree(extra={hidden: {"objectclass": [b"top", b"person"]}})
            tree[VPN_DN] = group_entry([udn("i.ivanov"), hidden])
            src, _ = self.ldap(fake, tree, unreadable=[hidden])
            self.aborts(fake, src, "ad")

    def test_abort_missing_group_dn(self):
        with FakePanel() as fake:
            self.arm(fake)
            ad = self.ad([("i.ivanov", 2)], vpn=["i.ivanov"], missing_groups=[HQ_DN])
            self.aborts(fake, ad, "ad")

    def test_abort_unknown_squad(self):
        with FakePanel() as fake:
            self.arm(fake)
            ad = self.ad([("i.ivanov", 2)], vpn=["i.ivanov"])
            exc = self.aborts(fake, ad, "panel", cfg=self.cfg(fake, vpn_squads=("vpn-nope",)))
            self.assertIn("vpn-nope", exc.message)
            self.assertIn("never creates squads", exc.message)

    def test_abort_base_squad_without_inbounds(self):
        with FakePanel() as fake:
            self.vpn = fake.seed_squad("vpn-all")
            fake.seed_squad("lan-hq")
            fake.seed_squad("lan-lab")
            owned(fake, 1, "leave_one", 1)
            ad = self.ad([("i.ivanov", 2)], vpn=["i.ivanov"])
            exc = self.aborts(fake, ad, "panel")
            self.assertIn("vpn-all", exc.message)

    def test_abort_contract(self):
        with FakePanel() as fake:
            self.arm(fake)
            fake.seed_user(None, "broken_user")
            ad = self.ad([("i.ivanov", 2)], vpn=["i.ivanov"])
            self.aborts(fake, ad, "panel")

    def test_lan_squad_without_inbounds_ok(self):
        with FakePanel() as fake:
            self.arm(fake)
            self.assertEqual(self.hq["inbounds"], [])
            ad = self.ad([("i.ivanov", 2)], vpn=["i.ivanov"], hq=["i.ivanov"])
            res = self.go(fake, ad, apply=False)
            self.assertEqual(res.exit_class, "ok")
            self.assertIn("create", [a.kind for a in res.plan.actions])

    def test_abort_wrapper_does_not_swallow(self):
        with FakePanel() as fake:
            self.arm(fake)
            src, _ = self.ldap(fake, self.tree(), sizelimit=True)
            with self.assertRaises(SyncAbort):
                self.go(fake, src, apply=True)


class HookedPanel(FakePanel):
    """FakePanel that runs a hook right before it answers the Nth GET of the profile list."""

    def __init__(self):
        FakePanel.__init__(self)
        self.profile_gets = 0
        self.hook_at = None
        self.hook = None

    def _profiles_request(self, command, path, body):
        if command == "GET" and path == "/api/config-profiles":
            self.profile_gets += 1
            if self.profile_gets == self.hook_at and self.hook is not None:
                self.hook()
        return FakePanel._profiles_request(self, command, path, body)


class FailureTest(Env):
    def leaver(self, fake):
        self.panel(fake)
        owned(fake, 1, "leave_one", 1, squads=[self.vpn["uuid"]])
        return self.ad([("leave.one", 1), ("stay.one", 2)], vpn=["stay.one"])

    def test_disable_pair_fails_second(self):
        with FakePanel() as fake:
            ad = self.leaver(fake)
            owned(fake, 2, "stay_one", 2, squads=[self.vpn["uuid"]])
            fake.fail_on("POST", "/api/users/1/actions/disable", 500)
            res = self.go(fake, ad)
            self.assertEqual(sigs(fake), [("PATCH", "/api/users#1"), ("POST", "/api/users/1/actions/disable")])
            self.assertEqual([(o["kind"], o["status"]) for o in res.outcomes], [("disable", "failed")])
            self.assertEqual(res.exit_class, "write_errors")
            self.assertEqual(record(fake, 1)["status"], "ACTIVE")
            self.assertIn(";off=", record(fake, 1)["description"])
            start = len(fake.requests)
            res = self.go(fake, ad)
            self.assertEqual(sigs(fake, start), [("PATCH", "/api/users#1"), ("POST", "/api/users/1/actions/disable")])
            self.assertEqual(record(fake, 1)["status"], "DISABLED")
            self.assertIn(";off=", record(fake, 1)["description"])
            self.assertEqual(res.exit_class, "ok")

    def test_enable_pair_fails_second(self):
        with FakePanel() as fake:
            self.panel(fake)
            owned(fake, 1, "back_one", 1, status="DISABLED", squads=[self.vpn["uuid"]], off=NOW - 2 * DAY)
            ad = self.ad([("back.one", 1)], vpn=["back.one"])
            fake.fail_on("PATCH", "/api/users", 500)
            res = self.go(fake, ad)
            self.assertEqual(sigs(fake), [("POST", "/api/users/1/actions/enable"), ("PATCH", "/api/users#1")])
            self.assertEqual(res.exit_class, "write_errors")
            self.assertEqual(record(fake, 1)["status"], "ACTIVE")
            self.assertIn(";off=", record(fake, 1)["description"])
            start = len(fake.requests)
            res = self.go(fake, ad)
            self.assertEqual(sigs(fake, start), [("PATCH", "/api/users#1")])
            self.assertNotIn("off=", record(fake, 1)["description"])
            self.assertEqual(res.exit_class, "ok")

    def test_rename_delete_fails(self):
        with FakePanel() as fake:
            self.panel(fake)
            owned(fake, 1, "old_name", 1, squads=[self.vpn["uuid"]])
            ad = self.ad([("new.name", 1)], vpn=["new.name"])
            fake.fail_on("DELETE", "/api/users/1", 500)
            res = self.go(fake, ad)
            self.assertEqual(sigs(fake), [("DELETE", "/api/users/1")])
            self.assertEqual(res.exit_class, "write_errors")
            start = len(fake.requests)
            self.go(fake, ad)
            self.assertEqual(sigs(fake, start), [("DELETE", "/api/users/1"), ("POST", "/api/users:new_name")])

    def test_rename_delete_fails_returning_user(self):
        for status, fallback in ((500, True), (401, False)):
            with FakePanel() as fake:
                self.panel(fake)
                owned(fake, 1, "old_name", 1, status="DISABLED", squads=[self.vpn["uuid"]], off=NOW - 2 * DAY)
                ad = self.ad([("new.name", 1)], vpn=["new.name"])
                fake.fail_on("DELETE", "/api/users/1", status)
                res = self.go(fake, ad)
                if fallback:
                    self.assertEqual(sigs(fake), [("DELETE", "/api/users/1"), ("POST", "/api/users/1/actions/enable"),
                                                  ("PATCH", "/api/users#1")])
                    self.assertEqual(writes(fake)[2]["json"]["description"], format_marker(guid(1), "old_name"))
                    self.assertEqual(record(fake, 1)["status"], "ACTIVE")
                else:
                    self.assertEqual(sigs(fake), [("DELETE", "/api/users/1")])
                    self.assertEqual(record(fake, 1)["status"], "DISABLED")
                self.assertEqual(res.exit_class, "write_errors")

    def test_rename_create_fails(self):
        with FakePanel() as fake:
            self.panel(fake)
            owned(fake, 1, "old_name", 1, squads=[self.vpn["uuid"]])
            ad = self.ad([("new.name", 1)], vpn=["new.name"])
            fake.fail_on("POST", "/api/users", 400)
            res = self.go(fake, ad)
            self.assertEqual(sigs(fake), [("DELETE", "/api/users/1"), ("POST", "/api/users:new_name")])
            self.assertEqual((res.outcomes[0]["kind"], res.outcomes[0]["status"]), ("rename", "failed"))
            self.assertEqual(res.exit_class, "write_errors")
            start = len(fake.requests)
            res = self.go(fake, ad)
            self.assertEqual(sigs(fake, start), [("POST", "/api/users:new_name")])
            body = writes(fake, start)[0]["json"]
            self.assertEqual(body["description"], format_marker(guid(1), "new_name"))
            self.assertEqual(res.exit_class, "ok")

    def new_users(self, fake):
        self.panel(fake)
        return self.ad([("a.first", 1), ("b.second", 2)], vpn=["a.first", "b.second"], hq=["a.first"])

    def test_auth_error_stops(self):
        with FakePanel() as fake:
            ad = self.new_users(fake)
            fake.fail_on("POST", "/api/users", 401)
            res = self.go(fake, ad)
            self.assertEqual(sigs(fake), [("POST", "/api/users:a_first")])
            self.assertEqual([o["status"] for o in res.outcomes], ["failed", "skipped"])
            self.assertEqual(res.exit_class, "write_errors")
            self.assertIn("profiles were not updated", " ".join(res.warnings))
            self.assertEqual(res.profiles, [])
        with FakePanel() as fake:
            ad = self.new_users(fake)
            client = self.client(fake)
            calls = []

            def dead(payload):
                calls.append(payload["username"])
                raise runner.PanelError(0, "CONNECTION", "cannot reach the Panel")

            client.create_user = dead
            res = runner.run(self.cfg(fake), ad, client, NOW)
            self.assertEqual(calls, ["a_first"])
            self.assertEqual(writes(fake), [])
            self.assertEqual(res.exit_class, "write_errors")
            self.assertIn("profiles were not updated", " ".join(res.warnings))

    def test_independent_failure_continues(self):
        with FakePanel() as fake:
            ad = self.new_users(fake)
            fake.fail_on("POST", "/api/users", 400)
            res = self.go(fake, ad)
            self.assertEqual([o["status"] for o in res.outcomes], ["failed", "done"])
            self.assertEqual(sigs(fake)[:2], [("POST", "/api/users:a_first"), ("POST", "/api/users:b_second")])
            self.assertEqual(res.exit_class, "write_errors")


class DryRunAndProfileTest(Env):
    def scenario(self, fake, create=True):
        self.panel(fake)
        owned(fake, 1, "leave_one", 1, squads=[self.vpn["uuid"]])
        owned(fake, 2, "stay_one", 2, squads=[self.vpn["uuid"]])
        users = [("leave.one", 1), ("stay.one", 2)]
        vpn = ["stay.one"]
        hq = []
        if create:
            users.append(("new.one", 3))
            vpn.append("new.one")
            hq.append("new.one")
        return self.ad(users, vpn=vpn, hq=hq)

    @staticmethod
    def planned(res):
        return [(e["name"], e["added"], e["removed"]) for e in res.profiles if e["status"] in ("planned", "patched")]

    def test_dry_run_parity(self):
        with FakePanel() as real:
            applied = self.go(real, self.scenario(real))
        with FakePanel() as fake:
            dry = self.go(fake, self.scenario(fake), apply=False)
            self.assertTrue(all(r["method"] == "GET" for r in fake.requests))
        self.assertEqual(dry.plan.actions, applied.plan.actions)
        self.assertEqual(dry.mode, "dry-run")
        self.assertEqual(applied.mode, "apply")
        self.assertEqual(self.planned(dry), self.planned(applied))
        self.assertEqual(len(self.planned(dry)), 2)
        self.assertIn(runner.PROJECTED_WARNING, dry.warnings)
        self.assertNotIn(runner.PROJECTED_WARNING, applied.warnings)
        self.assertEqual(dry.counters, applied.counters)
        with FakePanel() as fake:
            dry = self.go(fake, self.scenario(fake, create=False), apply=False)
            self.assertNotIn(runner.PROJECTED_WARNING, dry.warnings)
            self.assertEqual([a.kind for a in dry.plan.actions], ["disable"])

    def test_dry_run_flag(self):
        with FakePanel() as fake:
            ad = self.scenario(fake)
            res = self.go(fake, ad, apply=True, dry_run=True)
            self.assertTrue(all(r["method"] == "GET" for r in fake.requests))
            self.assertEqual(res.mode, "dry-run")
            self.assertTrue(res.plan.actions)

    def test_profile_invariant_problem_not_patched(self):
        with FakePanel() as fake:
            self.panel(fake, profiles=False)
            broken = make_config({"lan-hq": ["10.1.0.0/16"]})
            broken["outbounds"] = [o for o in broken["outbounds"] if o["tag"] != "DIRECT-lan-hq"]
            bad = fake.seed_profile("P1", broken)
            good = fake.seed_profile("P2", make_config({"lan-hq": ["10.1.0.0/16"]}))
            ad = self.ad([("new.one", 3), ("stay.one", 2)], vpn=["new.one", "stay.one"], hq=["new.one"])
            res = self.go(fake, ad)
            patched = [r["json"]["uuid"] for r in writes(fake) if r["path"] == "/api/config-profiles"]
            self.assertEqual(patched, [good["uuid"]])
            entry = [e for e in res.profiles if e["uuid"] == bad["uuid"]][0]
            self.assertEqual(entry["status"], "blocked")
            self.assertTrue(entry["problems"])
            self.assertEqual(res.counters["profiles_patched"], 1)
            self.assertTrue(any("P1" in w for w in res.warnings))

    def test_profile_reread_before_patch(self):
        with HookedPanel() as fake:
            self.panel(fake)
            fake.hook_at = 2

            def edit():
                fake.resources["config_profiles"][0]["config"]["dns"]["servers"] = ["9.9.9.9"]

            fake.hook = edit
            ad = self.ad([("new.one", 3)], vpn=["new.one"], hq=["new.one"])
            self.go(fake, ad)
            first = [r for r in writes(fake) if r["path"] == "/api/config-profiles"][0]["json"]
            self.assertEqual(first["uuid"], self.p1["uuid"])
            self.assertEqual(first["config"]["dns"]["servers"], ["9.9.9.9"])
            self.assertEqual(rule_users(self.p1, "lan-hq"), ["1"])

    def test_disable_does_not_patch_profiles(self):
        with FakePanel() as fake:
            self.panel(fake, profiles=False)
            lr = rules.load()
            fake.seed_profile("P1", lr.apply_user_lists(make_config({"lan-hq": ["10.1.0.0/16"]}), {"lan-hq": ["1"]}))
            owned(fake, 1, "leave_one", 1, squads=[self.vpn["uuid"], self.hq["uuid"]])
            owned(fake, 2, "stay_one", 2, squads=[self.vpn["uuid"]])
            ad = self.ad([("leave.one", 1), ("stay.one", 2)], vpn=["stay.one"])
            res = self.go(fake, ad)
            self.assertEqual(sigs(fake), [("PATCH", "/api/users#1"), ("POST", "/api/users/1/actions/disable")])
            self.assertEqual(res.counters["profiles_patched"], 0)

    def test_counter_composition(self):
        now = datetime.now(timezone.utc).replace(microsecond=0)
        with FakePanel() as fake:
            self.panel(fake, profiles=False)
            v = self.vpn["uuid"]
            owned(fake, 1, "manual_one", 1, status="DISABLED", squads=[v])
            owned(fake, 2, "skew_one", 2, status="DISABLED", squads=[v], off=now + DAY)
            owned(fake, 4, "clamp_one", 4, squads=[v])
            fake.seed_user(6, "taken_one")
            ad = self.ad(
                [("manual.one", 1), ("skew.one", 2), ("gone.one", 3, {"expires": filetime(now - DAY)}),
                 ("clamp.one", 4, {"expires": filetime(now - DAY)}), ("taken.one", 5)],
                vpn=["gone.one", "clamp.one", "taken.one"],
            )
            res = self.go(fake, ad, now=now)
            kinds = sorted(f.kind for f in res.plan.findings)
            self.assertEqual(kinds, ["clock_skew", "conflict", "expire_clamped", "held_manual", "skipped_expired"])
            self.assertEqual(res.counters["conflicts"], 2)
            self.assertEqual(res.counters["errors"], 1)
            self.assertEqual(res.exit_class, "ok")

    def test_no_threshold(self):
        with FakePanel() as fake:
            self.panel(fake, profiles=False)
            v = self.vpn["uuid"]
            owned(fake, 1001, "stay_two", 1001, squads=[v])
            for n in range(1, 51):
                owned(fake, n, "leaver_%02d" % n, n, squads=[v])
            ad = self.ad([("stay.two", 1001)], vpn=["stay.two"])
            res = self.go(fake, ad)
            disables = [r for r in writes(fake) if r["path"].endswith("/actions/disable")]
            self.assertEqual(len(disables), 50)
            self.assertEqual(res.counters["disabled"], 50)
            self.assertEqual(res.exit_class, "ok")


if __name__ == "__main__":
    unittest.main()
