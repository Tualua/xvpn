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

ROOT = pathlib.Path(__file__).resolve().parents[2]
MODULE = ROOT / "plugins" / "modules" / "remnawave_lan_squad_members.py"


def run_module(args, check_mode=False):
    params = dict(args)
    if check_mode:
        params["_ansible_check_mode"] = True
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / ".ansible" / "collections") + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(
        [sys.executable, str(MODULE)], input=json.dumps({"ANSIBLE_MODULE_ARGS": params}),
        capture_output=True, text=True, env=env, timeout=120,
    )
    return json.loads(proc.stdout)


def texts(res):
    """Warning texts: ansible wraps the reserved warnings key into WarningSummary events."""
    out = []
    for w in res.get("warnings") or []:
        out.append(w["event"]["msg"] if isinstance(w, dict) else w)
    return out


class LanSquadMembersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.token_file = os.path.join(self.tmp.name, "tok")
        with open(self.token_file, "w") as handle:
            handle.write(secrets.token_hex(16) + "\n")

    def args(self, fake, **extra):
        out = {"api_url": fake.url, "api_token_file": self.token_file,
               "lan_squads": {"lan-a": ["10.77.0.0/24"]}}
        out.update(extra)
        return out

    def basic(self, fake):
        a = fake.seed_squad("lan-a")
        d = fake.seed_squad("Default-Squad")
        fake.seed_user(10, "alice", squad_uuids=[a["uuid"], d["uuid"]])
        fake.seed_user(9, "bob", status="DISABLED", squad_uuids=[a["uuid"]])
        fake.seed_user(40, "carol", squad_uuids=[d["uuid"]])
        return a, d

    def test_tracer_one_squad(self):
        with FakePanel() as fake:
            self.basic(fake)
            res = run_module(self.args(fake))
        self.assertFalse(res.get("failed"), res)
        self.assertFalse(res["changed"])
        self.assertEqual(res["squad_users"], {"lan-a": ["9", "10"]})

    def test_check_mode_same_result(self):
        with FakePanel() as fake:
            self.basic(fake)
            res = run_module(self.args(fake), check_mode=True)
        self.assertFalse(res["changed"])
        self.assertEqual(res["squad_users"], {"lan-a": ["9", "10"]})

    def test_only_get_requests(self):
        with FakePanel() as fake:
            self.basic(fake)
            run_module(self.args(fake))
            methods = set(r["method"] for r in fake.requests)
        self.assertEqual(methods, {"GET"})

    def test_missing_squad_fails(self):
        with FakePanel() as fake:
            self.basic(fake)
            res = run_module(self.args(fake, lan_squads={"lan-x": ["10.1.0.0/24"]}))
        self.assertTrue(res["failed"])
        self.assertTrue(res["msg"].startswith("xvpn_lan_squads: squad 'lan-x' does not exist in the Panel"), res["msg"])
        self.assertIn("never creates", res["msg"])

    def test_pagination(self):
        with FakePanel() as fake:
            a = fake.seed_squad("lan-a")
            for i in range(1, 2501):
                fake.seed_user(i, "u%d" % i, squad_uuids=[a["uuid"]] if i % 2 else [])
            fake.users_page_size = 1000
            res = run_module(self.args(fake))
            gets = [r for r in fake.requests if "/api/users/stream" in r["path"]]
        self.assertEqual(len(gets), 3)
        self.assertEqual(len(res["squad_users"]["lan-a"]), 1250)
        self.assertEqual(res["squad_users"]["lan-a"][:3], ["1", "3", "5"])

    def test_pagination_cursor_is_url_encoded(self):
        with FakePanel() as fake:
            a = fake.seed_squad("lan-a")
            for i in range(1, 6):
                fake.seed_user(i, "u%d" % i, squad_uuids=[a["uuid"]])
            fake.users_page_size = 2
            fake.users_cursor_prefix = "a+b/=&#"
            res = run_module(self.args(fake))
        self.assertFalse(res.get("failed"), res)
        self.assertEqual(res["squad_users"]["lan-a"], ["1", "2", "3", "4", "5"])

    def test_repeated_cursor_fails(self):
        with FakePanel() as fake:
            self.basic(fake)
            fake.users_break = "repeat_cursor"
            res = run_module(self.args(fake))
        self.assertTrue(res["failed"])
        self.assertIn("users/stream", res["msg"])

    def test_has_more_without_cursor_fail(self):
        with FakePanel() as fake:
            self.basic(fake)
            fake.users_break = "no_cursor"
            res = run_module(self.args(fake))
        self.assertTrue(res["failed"])
        self.assertIn("users/stream", res["msg"])

    def test_duplicate_user_across_pages(self):
        with FakePanel() as fake:
            a = fake.seed_squad("lan-a")
            fake.seed_user(5, "dup", squad_uuids=[a["uuid"]])
            fake.seed_user(5, "dup", squad_uuids=[a["uuid"]])
            res = run_module(self.args(fake))
        self.assertEqual(res["squad_users"], {"lan-a": ["5"]})
        self.assertEqual(res["summary"]["lan-a"]["members"], 1)

    def test_bad_user_contract(self):
        with FakePanel() as fake:
            a = fake.seed_squad("lan-a")
            fake.seed_user("abc", "bad", squad_uuids=[a["uuid"]])
            res = run_module(self.args(fake))
        self.assertTrue(res["failed"])
        self.assertIn("Panel contract", res["msg"])
        with FakePanel() as fake:
            fake.seed_squad("lan-a")
            user = fake.seed_user(3, "nosq")
            del user["activeInternalSquads"]
            res = run_module(self.args(fake))
        self.assertTrue(res["failed"])
        self.assertIn("activeInternalSquads", res["msg"])

    def test_warnings_empty_and_all_empty(self):
        with FakePanel() as fake:
            fake.seed_squad("lan-a")
            fake.seed_squad("lan-b")
            res = run_module(self.args(fake, node_name="node1",
                                       lan_squads={"lan-a": ["10.77.0.0/24"], "lan-b": ["10.78.0.0/24"]}))
        self.assertFalse(res.get("failed"), res)
        self.assertTrue(any("'lan-a' has no members" in w for w in texts(res)))
        self.assertTrue(any("LAN is reachable by nobody on node node1" in w for w in texts(res)))
        self.assertTrue(res["summary"]["lan-a"]["empty"])

    def test_warning_member_without_node_access(self):
        with FakePanel() as fake:
            a, d = self.basic(fake)
            res = run_module(self.args(fake, node_squads=["Default-Squad"], node_name="n1"))
        # bob (9) is only in lan-a: no node access; alice (10) is in Default-Squad
        self.assertTrue(any("1 LAN member(s)" in w for w in texts(res)), texts(res))
        self.assertEqual(res["summary"]["lan-a"]["without_node_access"], 1)

    def test_warning_node_squad_not_created_yet(self):
        with FakePanel() as fake:
            a, d = self.basic(fake)
            res = run_module(self.args(fake, node_squads=["Default-Squad", "node-new"], node_name="n1"))
        self.assertFalse(res.get("failed"), res)
        self.assertTrue(any("'node-new' does not exist in the Panel yet" in w for w in texts(res)), texts(res))
        self.assertFalse(any("have no access" in w for w in texts(res)), texts(res))

    def test_warning_overlap(self):
        with FakePanel() as fake:
            a = fake.seed_squad("lan-a")
            b = fake.seed_squad("lan-b")
            fake.seed_user(1, "x", squad_uuids=[a["uuid"], b["uuid"]])
            res = run_module(self.args(fake, lan_squads={"lan-a": ["10.77.0.0/24"], "lan-b": ["10.77.0.0/16"]}))
        self.assertTrue(any("overlaps" in w for w in texts(res)), texts(res))

    def test_warning_ceiling(self):
        with FakePanel() as fake:
            a = fake.seed_squad("lan-a")
            for i in range(1, 1002):
                fake.seed_user(i, "u%d" % i, squad_uuids=[a["uuid"]])
            res = run_module(self.args(fake))
        self.assertTrue(any("1000" in w and "ceiling" in w for w in texts(res)), texts(res))

    def test_members_count_mismatch(self):
        with FakePanel() as fake:
            a, d = self.basic(fake)
            fake.set_members_count("lan-a", 5)
            res = run_module(self.args(fake))
            self.assertTrue(any("reports 5" in w for w in texts(res)), texts(res))
        with FakePanel() as fake:
            self.basic(fake)
            res = run_module(self.args(fake))
        self.assertFalse(any("reports" in w for w in texts(res)))

    def test_summary_has_no_usernames(self):
        with FakePanel() as fake:
            self.basic(fake)
            res = run_module(self.args(fake))
        text = json.dumps(res)
        for name in ("alice", "bob", "carol"):
            self.assertNotIn(name, text)
        entry = res["summary"]["lan-a"]
        self.assertEqual(entry["entries"], [{"cidr": "10.77.0.0/24", "ports": ""}])
        for key in ("members", "empty", "without_node_access"):
            self.assertIn(key, entry)
        self.assertNotIn("report", res)

    def test_report_variant(self):
        with FakePanel() as fake:
            self.basic(fake)
            res = run_module(self.args(fake, return_report=True, node_squads=["Default-Squad"], node_name="n1"))
        users = dict((u["id"], u) for u in res["report"]["users"])
        self.assertEqual(sorted(users), [9, 10])
        self.assertEqual(users[10]["username"], "alice")
        self.assertEqual(users[10]["status"], "ACTIVE")
        self.assertEqual(users[10]["squads"], ["lan-a"])
        self.assertEqual(users[10]["access"], [{"cidr": "10.77.0.0/24", "ports": ""}])
        self.assertTrue(users[10]["node_access"])
        self.assertFalse(users[9]["node_access"])  # orphan: LAN member without node access (D-09)
        self.assertEqual(res["report"]["users_without_lan"], 1)


if __name__ == "__main__":
    unittest.main()
