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


if __name__ == "__main__":
    unittest.main()
