# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Scenario tests of the ROADMAP Phase 8 success criteria 1-5, end to end through cli.main (plan 08-07).

One test per success criterion. The directory is a python-ldap shaped fake (paging, nesting) or FakeDirectory, the
Panel is the FakePanel HTTP server; every assertion looks at Panel state, recorded requests or the --json report.
"""
import json
import pathlib
import sys
import unittest
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "files"))

from tests.unit.fake_ldap import (  # noqa: E402
    FakeControl, FakeDirectory, FakeLdapModule, filetime, group_entry, user_entry,
)
from tests.unit.fake_panel import FakePanel  # noqa: E402
from tests.unit.test_ad_sync_cli import N_DN, CliEnv, gets_only  # noqa: E402
from tests.unit.test_ad_sync_runner import (  # noqa: E402
    DAY, HQ_DN, LAB_DN, NOW, VPN_DN, guid, owned, record, rule_users, udn, writes,
)
from xvpn_ad_sync import config, directory  # noqa: E402

FAR_FUTURE = "2099-12-31T00:00:00.000Z"


def by_name(fake, username):
    return next((u for u in fake.users if u["username"] == username), None)


def squad_uuids(user):
    return sorted(s["uuid"] for s in user["activeInternalSquads"])


class ScenarioEnv(CliEnv):
    def edit(self, path, **ldap):
        with open(path) as handle:
            data = json.load(handle)
        data["ldap"].update(ldap)
        with open(path, "w") as handle:
            json.dump(data, handle)
        return path

    def ldap_source(self, entries, **switches):
        """Factory of a real LdapDirectory over the fake module; the module is kept for assertions."""
        def factory(cfg):
            self.module = FakeLdapModule(entries)
            if "fail_bind" in switches:
                self.module.switches["fail_bind"] = getattr(self.module, switches["fail_bind"])({"desc": switches.get("desc", "")})
            self.module.switches.update((k, v) for k, v in switches.items() if k not in ("fail_bind", "desc"))
            src = directory.LdapDirectory(cfg, config.read_secret(cfg.bind_password_file), ldap_module=self.module,
                                          control_class=FakeControl)
            src.connect()
            return src
        return factory

    def run_json(self, fake, ad, *extra, apply=True, now=NOW, **kwargs):
        path = self.cfgfile(fake, apply=apply, **kwargs)
        code, out, err = self.call(["run", "--config", path, "--json"] + list(extra), ad, fake, now=now)
        return code, (json.loads(out) if out.strip() else None), err


class ScenarioTest(ScenarioEnv):
    # ROADMAP SC1: LDAPS only, nested groups and paging, new user with AD_SYNC / base squad / expireAt, disabled skipped
    def test_sc1(self):
        with self.subTest(part="ldap:// is a config error"), FakePanel() as fake:
            path = self.edit(self.cfgfile(fake, apply=True), uri="ldap://dc.corp.example")
            code, out, err = self.call(["run", "--config", path], FakeDirectory({}), fake)
            self.assertEqual((code, out), (2, ""))
            self.assertIn("ldaps://", err)
            self.assertEqual(fake.requests, [])
        with self.subTest(part="foreign CA"), FakePanel() as fake:
            self.panel(fake)
            entries = self.nested_ad().entries
            path = self.cfgfile(fake, apply=True)
            code, out, err = self.call(
                ["run", "--config", path], source_factory=self.ldap_source(entries, fail_bind="CONNECT_ERROR",
                                                                            desc="certificate verify failed"),
                fake=fake)
            self.assertEqual(code, 3)
            self.assertTrue(err.startswith("abort (ad): "))
            self.assertEqual(writes(fake), [])
        with self.subTest(part="nested, paged, expiry"), FakePanel() as fake:
            self.panel(fake)
            ticks = filetime(datetime(2031, 5, 1, 12, 0, 0, tzinfo=timezone.utc))
            entries = {
                udn("n.user"): user_entry("n.user", guid(1)),
                udn("e.xp"): user_entry("e.xp", guid(2), expires=ticks),
                udn("d.isabled"): user_entry("d.isabled", guid(3), enabled=False),
                udn("p.lain"): user_entry("p.lain", guid(4)),
                VPN_DN: group_entry([N_DN, udn("e.xp"), udn("d.isabled"), udn("p.lain")]),
                N_DN: group_entry([udn("n.user")]),
                HQ_DN: group_entry([]), LAB_DN: group_entry([]),
            }
            path = self.edit(self.cfgfile(fake, apply=True), page_size=1)
            code, out, err = self.call(["run", "--config", path, "--json"], source_factory=self.ldap_source(entries),
                                       fake=fake)
            self.assertEqual((code, err), (0, ""))
            self.assertGreaterEqual(self.module.conn.sub_calls, 3)
            report = json.loads(out)
            self.assertEqual(report["counters"]["created"], 3)
            self.assertIsNone(by_name(fake, "d_isabled"))
            for name, expire in (("n_user", FAR_FUTURE), ("e_xp", "2031-05-01T12:00:00.000Z"), ("p_lain", FAR_FUTURE)):
                user = by_name(fake, name)
                self.assertEqual(user["tag"], "AD_SYNC")
                self.assertEqual(user["expireAt"], expire)
                self.assertEqual(squad_uuids(user), [self.vpn["uuid"]])
                self.assertIn("ad:guid=", user["description"])
            self.assertEqual(len(fake.users), 3)

    # ROADMAP SC2: exact managed squads (manual squad kept), an untagged name holder is never touched
    def test_sc2(self):
        with FakePanel() as fake:
            self.panel(fake)
            manual = fake.seed_squad("manual-extra", [])
            owned(fake, 1, "i_ivanov", 1, squads=[self.vpn["uuid"], self.lab["uuid"], manual["uuid"]])
            untagged = fake.seed_user(9, "d_up", squad_uuids=[manual["uuid"]], description="hand made")
            before = json.dumps(untagged, sort_keys=True)
            ad = self.ad([("i.ivanov", 1), ("d.up", 2)], vpn=["i.ivanov", "d.up"], hq=["i.ivanov"])
            code, report, _ = self.run_json(fake, ad)
            self.assertEqual(code, 0)
            self.assertEqual(squad_uuids(record(fake, 1)), sorted([self.vpn["uuid"], self.hq["uuid"], manual["uuid"]]))
            self.assertEqual(json.dumps(record(fake, 9), sort_keys=True), before)
            self.assertIsNone(by_name(fake, "d.up"))
            conflicts = [f for f in report["findings"] if f["kind"] == "conflict"]
            self.assertEqual([f["username"] for f in conflicts], ["d_up"])
            self.assertEqual(report["counters"]["conflicts"], 1)
            self.assertEqual(report["counters"]["squads_changed"], 1)
            self.assertNotIn("DELETE", [r["method"] for r in fake.requests])

    # ROADMAP SC3: leave, delete after the term, return with the same id, clock moved back
    def test_sc3(self):
        with FakePanel() as fake:
            self.panel(fake)
            v = self.vpn["uuid"]
            owned(fake, 1, "leaver", 1, squads=[v])
            owned(fake, 2, "old_gone", 2, status="DISABLED", squads=[v], off=NOW - 31 * DAY)
            owned(fake, 3, "recent_gone", 3, status="DISABLED", squads=[v], off=NOW - 5 * DAY)
            owned(fake, 4, "manual_off", 4, status="DISABLED", squads=[v])
            back = owned(fake, 5, "ret_user", 5, status="DISABLED", squads=[v], off=NOW - 2 * DAY)
            fake.seed_user(6, "plain_off", status="DISABLED")
            ad = self.ad([("leaver", 1), ("ret.user", 5), ("keep.er", 7)], vpn=["ret.user", "keep.er"])
            code, report, _ = self.run_json(fake, ad)
            self.assertEqual(code, 0)
            self.assertEqual(record(fake, 1)["status"], "DISABLED")
            self.assertIn("off=", record(fake, 1)["description"])
            self.assertIsNone(next((u for u in fake.users if u["id"] == 2), None))
            self.assertEqual(record(fake, 3)["status"], "DISABLED")
            self.assertEqual(record(fake, 4)["status"], "DISABLED")
            self.assertEqual(record(fake, 6)["status"], "DISABLED")
            again = record(fake, 5)
            self.assertEqual((again["status"], again["id"], again["shortUuid"]), ("ACTIVE", 5, back["shortUuid"]))
            self.assertNotIn("off=", again["description"])
            counters = report["counters"]
            self.assertEqual((counters["disabled"], counters["deleted"], counters["enabled"]), (1, 1, 1))
            self.assertIn("held_manual", [f["kind"] for f in report["findings"]])
            deleted = [r for r in writes(fake) if r["method"] == "DELETE"]
            self.assertEqual([r["path"] for r in deleted], ["/api/users/2"])
        with self.subTest(part="clock moved back"), FakePanel() as fake:
            self.panel(fake)
            owned(fake, 2, "old_gone", 2, status="DISABLED", squads=[self.vpn["uuid"]], off=NOW - 31 * DAY)
            ad = self.ad([("keep.er", 7)], vpn=["keep.er"])
            code, report, _ = self.run_json(fake, ad, now=NOW - 40 * DAY)
            self.assertEqual(code, 0)
            self.assertIsNotNone(record(fake, 2))
            self.assertEqual([r for r in writes(fake) if r["method"] == "DELETE"], [])
            self.assertIn("clock_skew", [f["kind"] for f in report["findings"]])
            self.assertEqual(report["counters"]["deleted"], 0)

    # ROADMAP SC4: any read problem or an empty VPN group aborts with exit 3 and zero writes; apply absent is a dry-run
    def test_sc4(self):
        users = [("a.first", 1), ("b.second", 2), ("c.third", 3)]
        cases = (
            ("ldap size limit", dict(sizelimit=True)),
            ("paged control missing", dict(drop_control_from=1)),
            ("ldap error", dict(fail_bind="SERVER_DOWN", desc="Can't contact LDAP server")),
        )
        for label, switches in cases:
            with self.subTest(case=label), FakePanel() as fake:
                self.panel(fake)
                ad = self.ad(users, vpn=["a.first", "b.second", "c.third"])
                code, out, err = self.call(["run", "--config", self.cfgfile(fake, apply=True), "--json"], fake=fake,
                                           source_factory=self.ldap_source(ad.entries, **switches))
                self.assertEqual(code, 3)
                self.assertEqual(json.loads(out)["exit_class"], "abort")
                self.assertEqual(len(err.splitlines()), 1)
                self.assertEqual(writes(fake), [])
        with self.subTest(case="empty VPN group"), FakePanel() as fake:
            self.panel(fake)
            ad = self.ad(users, vpn=[])
            code, out, err = self.call(["run", "--config", self.cfgfile(fake, apply=True)], ad, fake)
            self.assertEqual((code, out), (3, ""))
            self.assertEqual(len(err.splitlines()), 1)
            self.assertEqual(writes(fake), [])
        with self.subTest(case="apply absent"), FakePanel() as fake:
            self.panel(fake)
            ad = self.ad(users, vpn=["a.first", "b.second"])
            code, out, err = self.call(["run", "--config", self.cfgfile(fake)], ad, fake)
            self.assertEqual((code, err), (0, ""))
            self.assertTrue(out.startswith("mode: dry-run\n"))
            self.assertIn("[planned] create a_first", out)
            self.assertIn("[planned] create b_second", out)
            self.assertEqual(writes(fake), [])
            self.assertTrue(gets_only(fake))
            self.assertEqual(fake.users, [])

    # ROADMAP SC5: one PATCH per squads-mode profile, none on a repeat run, explain shows reasons and next action
    def test_sc5(self):
        with FakePanel() as fake:
            self.panel(fake)
            v = self.vpn["uuid"]
            owned(fake, 1, "i_ivanov", 1, squads=[v])
            owned(fake, 2, "p_petrov", 2, squads=[v, self.hq["uuid"]])
            ad = self.ad([("i.ivanov", 1), ("p.petrov", 2)], vpn=["i.ivanov", "p.petrov"], hq=["i.ivanov", "p.petrov"])
            path = self.cfgfile(fake, apply=True)
            code, out, _ = self.call(["explain", "i.ivanov", "--config", path], ad, fake)
            self.assertEqual(code, 0)
            self.assertIn("lan-hq: group %s" % HQ_DN, out)
            self.assertIn("update i_ivanov (id 1) reason=squads_changed", out)
            self.assertTrue(gets_only(fake))
            code, report, _ = self.run_json(fake, ad)
            self.assertEqual(code, 0)
            patches = [r for r in writes(fake) if r["path"] == "/api/config-profiles"]
            self.assertEqual(sorted(p["json"]["uuid"] for p in patches), sorted([self.p1["uuid"], self.p2["uuid"]]))
            self.assertEqual(report["counters"]["profiles_patched"], 2)
            expected = sorted(u["id"] for u in fake.users if self.hq["uuid"] in squad_uuids(u))
            self.assertEqual(expected, [1, 2])
            for profile in (self.p1, self.p2):
                self.assertEqual(sorted(int(i) for i in rule_users(profile, "lan-hq")), expected)
            mark = len(fake.requests)
            code, report, _ = self.run_json(fake, ad)
            self.assertEqual(code, 0)
            self.assertEqual(writes(fake, mark), [])
            self.assertEqual(report["counters"]["profiles_patched"], 0)
            self.assertEqual(report["actions"], [])
            code, out, _ = self.call(["explain", "i.ivanov", "--config", path], ad, fake)
            self.assertIn("next run would: no action", out)


if __name__ == "__main__":
    unittest.main()
