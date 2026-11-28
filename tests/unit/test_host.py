# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import json
import os
import pathlib
import secrets
import subprocess
import sys
import tempfile
import unittest

from tests.unit.fake_panel import FakePanel
from tests.unit.test_config_profile import base_config, TAG

ROOT = pathlib.Path(__file__).resolve().parents[2]
MODULE = ROOT / "plugins" / "modules" / "remnawave_host.py"


def run_module(args, check_mode=False):
    params = dict(args)
    if check_mode:
        params["_ansible_check_mode"] = True
        params["_ansible_diff"] = True
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / ".ansible" / "collections") + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(
        [sys.executable, str(MODULE)], input=json.dumps({"ANSIBLE_MODULE_ARGS": params}),
        capture_output=True, text=True, env=env, timeout=60,
    )
    return json.loads(proc.stdout)


class HostTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.token_file = os.path.join(self.tmp.name, "tok")
        with open(self.token_file, "w") as handle:
            handle.write(secrets.token_hex(16) + "\n")

    def args(self, fake, **extra):
        out = {"api_url": fake.url, "api_token_file": self.token_file, "remark": "node-1",
               "address": "n1.test", "config_profile": "node-1", "inbound_tag": TAG}
        out.update(extra)
        return out

    def writes(self, fake):
        return [r for r in fake.requests if r["method"] != "GET"]

    def profile(self, fake, name="node-1"):
        profile = fake.seed_profile(name, base_config())
        return profile["uuid"], fake.inbound_uuid(name, TAG)

    def test_create_posts_once_and_rerun_is_idempotent(self):
        with FakePanel() as fake:
            puuid, inb = self.profile(fake)
            res = run_module(self.args(fake))
            self.assertTrue(res["changed"], res)
            posts = self.writes(fake)
            self.assertEqual(len(posts), 1)
            self.assertEqual(posts[0]["method"], "POST")
            body = posts[0]["json"]
            self.assertEqual(
                {k: body[k] for k in ("remark", "address", "port", "sni", "fingerprint", "inbound")},
                {"remark": "node-1", "address": "n1.test", "port": 443, "sni": "n1.test", "fingerprint": "chrome",
                 "inbound": {"configProfileUuid": puuid, "configProfileInboundUuid": inb}})
            fake.requests.clear()
            res = run_module(self.args(fake))
            self.assertFalse(res["changed"], res)
            self.assertEqual(self.writes(fake), [])
            self.assertEqual(len(fake.resources["hosts"]), 1)

    def test_remark_change_sends_one_patch_on_same_uuid(self):
        with FakePanel() as fake:
            self.profile(fake)
            first = run_module(self.args(fake))
            fake.requests.clear()
            res = run_module(self.args(fake, remark="Renamed"))
            self.assertTrue(res["changed"], res)
            self.assertEqual(res["uuid"], first["uuid"])
            writes = self.writes(fake)
            self.assertEqual([w["method"] for w in writes], ["PATCH"])
            self.assertEqual(writes[0]["json"], {"uuid": first["uuid"], "remark": "Renamed"})
            self.assertEqual(len(fake.resources["hosts"]), 1)

    def test_two_hosts_remark_match_updates_that_one(self):
        with FakePanel() as fake:
            puuid, inb = self.profile(fake)
            fake.seed_host("other", "x.test", puuid, inb)
            mine = fake.seed_host("node-1", "old.test", puuid, inb)
            res = run_module(self.args(fake))
            self.assertTrue(res["changed"], res)
            self.assertEqual(res["uuid"], mine["uuid"])
            writes = self.writes(fake)
            self.assertEqual([w["method"] for w in writes], ["PATCH"])
            self.assertEqual(writes[0]["json"]["uuid"], mine["uuid"])
            self.assertEqual(len(fake.resources["hosts"]), 2)

    def test_two_hosts_without_remark_match_fail_without_write(self):
        with FakePanel() as fake:
            puuid, inb = self.profile(fake)
            fake.seed_host("a", "a.test", puuid, inb)
            fake.seed_host("b", "b.test", puuid, inb)
            res = run_module(self.args(fake, remark="node-1"))
            self.assertTrue(res.get("failed"), res)
            self.assertIn("several hosts", res["msg"])
            self.assertEqual(self.writes(fake), [])

    def test_absent_deletes_the_bound_host_only(self):
        with FakePanel() as fake:
            puuid, inb = self.profile(fake)
            fake.seed_host("node-1", "n1.test", puuid, inb)
            _, other_inb = self.profile(fake, "node-2")
            other = fake.seed_host("other", "o.test", fake.resources["config_profiles"][1]["uuid"], other_inb)
            res = run_module(self.args(fake, state="absent"))
            self.assertTrue(res["changed"], res)
            self.assertEqual([w["method"] for w in self.writes(fake)], ["DELETE"])
            self.assertEqual([h["uuid"] for h in fake.resources["hosts"]], [other["uuid"]])
            fake.requests.clear()
            res = run_module(self.args(fake, state="absent"))
            self.assertFalse(res["changed"], res)
            self.assertEqual(self.writes(fake), [])

    def test_absent_with_profile_gone_deletes_the_remark_match(self):
        with FakePanel() as fake:
            fake.seed_host("node-1", "n1.test", None, None)
            fake.seed_host("keep", "k.test", None, None)
            res = run_module(self.args(fake, state="absent"))
            self.assertTrue(res["changed"], res)
            self.assertEqual([w["method"] for w in self.writes(fake)], ["DELETE"])
            self.assertEqual([h["remark"] for h in fake.resources["hosts"]], ["keep"])

    def test_check_mode_create_writes_nothing_and_reports_diff(self):
        with FakePanel() as fake:
            self.profile(fake)
            res = run_module(self.args(fake), check_mode=True)
            self.assertTrue(res["changed"], res)
            self.assertEqual(self.writes(fake), [])
            self.assertIn("n1.test", res["diff"]["after"])
            self.assertEqual(res["diff"]["before"], "")

    def test_check_mode_update_and_missing_profile_write_nothing(self):
        with FakePanel() as fake:
            self.profile(fake)
            run_module(self.args(fake))
            fake.requests.clear()
            res = run_module(self.args(fake, remark="Renamed"), check_mode=True)
            self.assertTrue(res["changed"], res)
            self.assertIn("Renamed", res["diff"]["after"])
            self.assertIn("node-1", res["diff"]["before"])
            self.assertEqual(self.writes(fake), [])
        with FakePanel() as fake:
            res = run_module(self.args(fake), check_mode=True)
            self.assertTrue(res["changed"], res)
            self.assertEqual(self.writes(fake), [])
            res = run_module(self.args(fake))
            self.assertTrue(res.get("failed"), res)

    def test_check_mode_absent_writes_nothing(self):
        with FakePanel() as fake:
            puuid, inb = self.profile(fake)
            fake.seed_host("node-1", "n1.test", puuid, inb)
            res = run_module(self.args(fake, state="absent"), check_mode=True)
            self.assertTrue(res["changed"], res)
            self.assertEqual(self.writes(fake), [])
            self.assertEqual(len(fake.resources["hosts"]), 1)


if __name__ == "__main__":
    unittest.main()
