# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import json
import os
import pathlib
import sys
import tempfile
import unittest
import uuid
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "files"))

from tests.unit.fake_ldap import FakeDirectory, filetime, group_entry, user_entry  # noqa: E402
from tests.unit.fake_panel import FakePanel  # noqa: E402
from xvpn_ad_sync import config, runner  # noqa: E402
from xvpn_ad_sync.panel import PanelClient  # noqa: E402

VPN_DN = "CN=VPN-Users,OU=Groups,DC=corp,DC=example"
LAN_DN = "CN=LAN-HQ,OU=Groups,DC=corp,DC=example"
USER_DN = "CN=Ivan Ivanov,OU=Users,DC=corp,DC=example"
GUID = "6f1c2d3e-4a5b-4c6d-8e7f-0a1b2c3d4e5f"
NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)


def writes(fake):
    return [r for r in fake.requests if r["method"] in ("POST", "PATCH", "DELETE")]


class TracerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.token_file = os.path.join(self.tmp.name, "tok")
        with open(self.token_file, "w") as handle:
            handle.write("tok-" + uuid.uuid4().hex + "\n")
        self.pw_file = os.path.join(self.tmp.name, "pw")
        with open(self.pw_file, "w") as handle:
            handle.write("secret\n")

    def cfg(self, fake, apply=True, with_lan=False):
        data = {
            "ldap": {"uri": "ldaps://dc.corp.example", "ca_file": "/etc/ca.pem", "bind_dn": "CN=svc,DC=corp,DC=example",
                     "bind_password_file": self.pw_file, "base_dn": "DC=corp,DC=example"},
            "panel": {"url": fake.url, "token_file": self.token_file},
            "vpn_groups": {VPN_DN: ["vpn-all"]},
        }
        if apply is not None:
            data["apply"] = apply
        if with_lan:
            data["squad_groups"] = {LAN_DN: ["lan-hq"]}
        return config.parse_config(data)

    def client(self, fake):
        return PanelClient(fake.url, "tok", timeout=10)

    def directory(self, sam="i.ivanov", enabled=True, expires=0, lan=False):
        entries = {
            USER_DN: user_entry(sam, GUID, enabled=enabled, expires=expires),
            VPN_DN: group_entry([USER_DN]),
            LAN_DN: group_entry([USER_DN] if lan else []),
        }
        return FakeDirectory(entries)

    def panel(self, fake):
        self.vpn = fake.seed_squad("vpn-all", [uuid.uuid4().hex])
        self.lan_squad = fake.seed_squad("lan-hq", [uuid.uuid4().hex])

    def test_tracer_creates_one_user(self):
        with FakePanel() as fake:
            self.panel(fake)
            res = runner.run(self.cfg(fake), self.directory(), self.client(fake), NOW)
            posts = [r for r in writes(fake) if r["method"] == "POST"]
            self.assertEqual(len(writes(fake)), 1)
            self.assertEqual(len(posts), 1)
            self.assertEqual(posts[0]["path"], "/api/users")
            body = posts[0]["json"]
            self.assertEqual(body["username"], "i_ivanov")
            self.assertEqual(body["tag"], "AD_SYNC")
            self.assertEqual(body["description"], "ad:guid=%s;name=i_ivanov" % GUID)
            self.assertEqual(body["activeInternalSquads"], [self.vpn["uuid"]])
            self.assertEqual(body["expireAt"], "2099-12-31T00:00:00.000Z")
            self.assertEqual(res.mode, "apply")
            self.assertEqual(res.outcomes[0]["status"], "done")

    def test_second_run_writes_nothing(self):
        with FakePanel() as fake:
            self.panel(fake)
            runner.run(self.cfg(fake), self.directory(), self.client(fake), NOW)
            before = len(writes(fake))
            res = runner.run(self.cfg(fake), self.directory(), self.client(fake), NOW)
            self.assertEqual(len(writes(fake)), before)
            self.assertEqual(res.plan.actions, ())

    def test_dry_run_default(self):
        with FakePanel() as fake:
            self.panel(fake)
            res = runner.run(self.cfg(fake, apply=None), self.directory(), self.client(fake), NOW)
            self.assertEqual(writes(fake), [])
            self.assertEqual(res.mode, "dry-run")
            self.assertEqual([(a.kind, a.username) for a in res.plan.actions], [("create", "i_ivanov")])
            self.assertEqual(res.outcomes[0]["status"], "planned")

    def test_dry_run_flag_overrides_apply(self):
        with FakePanel() as fake:
            self.panel(fake)
            res = runner.run(self.cfg(fake, apply=True), self.directory(), self.client(fake), NOW, dry_run=True)
            self.assertEqual(writes(fake), [])
            self.assertEqual(res.mode, "dry-run")

    def test_account_expires_passed_through(self):
        ticks = filetime(datetime(2031, 5, 1, 12, 0, 0, tzinfo=timezone.utc))
        with FakePanel() as fake:
            self.panel(fake)
            runner.run(self.cfg(fake), self.directory(expires=ticks), self.client(fake), NOW)
            self.assertEqual(writes(fake)[0]["json"]["expireAt"], "2031-05-01T12:00:00.000Z")

    def test_disabled_ad_user_not_created(self):
        with FakePanel() as fake:
            self.panel(fake)
            res = runner.run(self.cfg(fake), self.directory(enabled=False), self.client(fake), NOW)
            self.assertEqual(writes(fake), [])
            self.assertEqual([a for a in res.plan.actions if a.kind == "create"], [])

    def test_held_name_not_created(self):
        with FakePanel() as fake:
            self.panel(fake)
            holder = fake.seed_user(7, "I_Ivanov")
            res = runner.run(self.cfg(fake), self.directory(), self.client(fake), NOW)
            self.assertEqual(writes(fake), [])
            self.assertEqual(res.plan.actions, ())
            self.assertEqual(len(res.plan.findings), 1)
            finding = res.plan.findings[0]
            self.assertEqual((finding.kind, finding.username), ("conflict", "i_ivanov"))
            self.assertIn(str(holder["id"]), finding.detail)
        with FakePanel() as fake:
            self.panel(fake)
            res = runner.run(self.cfg(fake), self.directory(sam="ab"), self.client(fake), NOW)
            self.assertEqual(writes(fake), [])
            self.assertEqual(res.plan.actions, ())
            self.assertEqual([(f.kind, f.guid) for f in res.plan.findings], [("name_invalid", GUID)])

    def test_created_lan_member_gets_union(self):
        with FakePanel() as fake:
            self.panel(fake)
            runner.run(self.cfg(fake, with_lan=True), self.directory(lan=True), self.client(fake), NOW)
            posts = writes(fake)
            self.assertEqual(len(posts), 1)
            self.assertEqual(posts[0]["json"]["activeInternalSquads"], sorted([self.vpn["uuid"], self.lan_squad["uuid"]]))
            # the Panel-side record carries both squads: nothing to update on the next run
            self.assertEqual(len(json.loads(json.dumps(fake.users))), 1)


if __name__ == "__main__":
    unittest.main()
