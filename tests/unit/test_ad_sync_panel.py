# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "files"))

from tests.unit.fake_panel import FakePanel  # noqa: E402
from xvpn_ad_sync import panel as panel_mod  # noqa: E402
from xvpn_ad_sync.model import SyncAbort  # noqa: E402
from xvpn_ad_sync.panel import PanelClient, PanelContractError, PanelError  # noqa: E402

PAST = "2001-01-01T00:00:00.000Z"
FUTURE = "2099-06-01T00:00:00.000Z"


class LifecycleTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakePanel()
        self.fake.__enter__()
        self.addCleanup(self.fake.__exit__)
        self.client = PanelClient(self.fake.url, "tok", sleep=lambda s: None)

    def test_tracer_lifecycle(self):
        squad = self.fake.seed_squad("sq")
        created = self.client.create_user({"username": "u_one", "expireAt": FUTURE, "description": "x"})
        self.assertEqual(created, next(u for u in self.client.read_users() if u.id == created.id))
        short = self.fake.users[0]["shortUuid"]
        updated = self.client.update_user(
            created.id, {"activeInternalSquads": [squad["uuid"]], "description": "ad:guid=g;name=u_one;off=1"}
        )
        self.assertEqual(updated.squads, frozenset([squad["uuid"]]))
        self.assertEqual(self.client.disable_user(created.id, "ACTIVE").status, "DISABLED")
        self.assertEqual(self.client.enable_user(created.id, "DISABLED").status, "ACTIVE")
        self.assertEqual(self.fake.users[0]["shortUuid"], short)
        self.assertEqual(self.fake.users[0]["id"], created.id)
        self.client.delete_user(created.id)
        self.assertEqual(self.client.read_users(), ())
        for req in self.fake.requests:
            self.assertEqual(req["headers"].get("Authorization"), "Bearer tok")

    def test_disable_expired_user(self):
        self.fake.seed_user(5, "expired_u", status="EXPIRED")
        self.assertEqual(self.client.disable_user(5, "EXPIRED").status, "DISABLED")
        self.assertEqual(self.fake.users[0]["status"], "DISABLED")

    def test_patch_status_noop_in_fake(self):
        self.fake.seed_user(5, "expired_u", status="EXPIRED")
        self.client._request("PATCH", "/api/users", {"id": 5, "status": "DISABLED"})
        self.assertEqual(self.fake.users[0]["status"], "EXPIRED")

    def test_expire_in_past_rejected(self):
        self.fake.seed_user(5, "some_u")
        with self.assertRaises(PanelError) as ctx:
            self.client.update_user(5, {"expireAt": PAST})
        self.assertEqual(ctx.exception.status, 400)

    def test_expired_user_revived_by_future_expire(self):
        self.fake.seed_user(5, "expired_u", status="EXPIRED", expire_at=PAST)
        self.assertEqual(self.client.update_user(5, {"expireAt": FUTURE}).status, "ACTIVE")

    def test_noop_action_refused(self):
        self.fake.seed_user(5, "dis_u", status="DISABLED")
        before = len(self.fake.requests)
        with self.assertRaises(ValueError):
            self.client.disable_user(5, "DISABLED")
        with self.assertRaises(ValueError):
            self.client.enable_user(5, "ACTIVE")
        self.assertEqual(len(self.fake.requests), before)
        with self.assertRaises(PanelError) as ctx:
            self.client._request("POST", "/api/users/5/actions/disable")
        self.assertEqual(ctx.exception.status, 400)
        self.fake.seed_user(6, "act_u")
        with self.assertRaises(PanelError):
            self.client._request("POST", "/api/users/6/actions/enable")

    def test_update_fields_and_ids_validated(self):
        with self.assertRaises(ValueError):
            self.client.update_user(1, {"status": "DISABLED"})
        with self.assertRaises(ValueError):
            self.client.delete_user(True)
        with self.assertRaises(ValueError):
            self.client.delete_user("7")


if __name__ == "__main__":
    unittest.main()
