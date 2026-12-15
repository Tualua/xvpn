# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import contextlib
import pathlib
import secrets
import sys
import threading
import traceback
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "files"))

from tests.unit.fake_panel import FakePanel  # noqa: E402
from xvpn_ad_sync import panel as panel_mod  # noqa: E402
from xvpn_ad_sync.model import SyncAbort  # noqa: E402
from xvpn_ad_sync.panel import PanelClient, PanelContractError, PanelError  # noqa: E402

PAST = "2001-01-01T00:00:00.000Z"
FUTURE = "2099-06-01T00:00:00.000Z"
TOKEN = "canary-" + "token-xyz"


class _Rec(object):
    def __init__(self):
        self.url = None
        self.requests = []


@contextlib.contextmanager
def _recording_server(status, location=None):
    rec = _Rec()

    class Handler(BaseHTTPRequestHandler):
        def _answer(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length:
                self.rfile.read(length)
            rec.requests.append((self.command, self.path, self.headers.get("Authorization")))
            body = b'{"response": {}}'
            self.send_response(status)
            if location is not None:
                self.send_header("Location", location)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = do_PATCH = do_DELETE = _answer

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    rec.url = "http://127.0.0.1:%d" % server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield rec
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)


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


class HardeningTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakePanel()
        self.fake.__enter__()
        self.addCleanup(self.fake.__exit__)
        self.sleeps = []
        self.client = PanelClient(self.fake.url, TOKEN, sleep=self.sleeps.append)

    def gets(self):
        return [r for r in self.fake.requests if r["method"] == "GET"]

    def test_contract_errors(self):
        def broken(mutate):
            self.fake.users = []
            self.fake.seed_user(1, "good_user")
            mutate(self.fake.users[0])
            with self.assertRaises(PanelContractError) as ctx:
                self.client.read_users()
            self.assertTrue(str(ctx.exception).split(": ", 1)[1].startswith("Panel contract:"))

        broken(lambda u: u.update(id="7"))
        broken(lambda u: u.update(id=True))
        broken(lambda u: u.pop("activeInternalSquads"))
        broken(lambda u: u.update(status="BANNED"))
        broken(lambda u: u.update(expireAt=12))
        self.fake.users = []
        self.fake.resources["internal_squads"] = []
        original = self.fake._squads_request
        self.fake._squads_request = lambda c, p, b: (200, {"response": {"total": 0}})
        with self.assertRaises(PanelContractError):
            self.client.read_squads()
        self.fake._squads_request = original
        for item in ({"name": "n", "config": {}}, {"uuid": "u1", "name": "n", "config": "text"}):
            self.fake._profiles_request = lambda c, p, b, item=item: (200, {"response": {"configProfiles": [item]}})
            with self.assertRaises(PanelContractError):
                self.client.read_profiles()

    def test_get_retry(self):
        self.fake.retry_status(2, 503)
        self.assertEqual(self.client.read_squads(), {})
        self.assertEqual(len(self.gets()), 3)
        self.assertEqual(self.sleeps, [1, 2])

    def test_get_retry_after_header(self):
        self.fake.retry_status(1, 429, retry_after=7)
        self.client.read_squads()
        self.fake.retry_status(1, 429, retry_after=999)
        self.client.read_squads()
        self.assertEqual(self.sleeps, [7, 30])

    def test_get_retry_exhausted(self):
        self.fake.retry_status(4, 429)
        with self.assertRaises(PanelError) as ctx:
            self.client.read_squads()
        self.assertEqual(ctx.exception.status, 429)
        self.assertEqual(len(self.gets()), 3)

    def test_write_not_retried(self):
        self.fake.fail_on("POST", "/api/users", 503)
        with self.assertRaises(PanelError):
            self.client.create_user({"username": "abc", "expireAt": FUTURE})
        self.assertEqual(len([r for r in self.fake.requests if r["method"] == "POST"]), 1)
        self.assertEqual(self.sleeps, [])

    def test_profiles(self):
        config = {"inbounds": [], "outbounds": [{"tag": "x"}]}
        profile = self.fake.seed_profile("p", config)
        self.assertEqual(self.client.read_profiles()[0]["uuid"], profile["uuid"])
        new = {"inbounds": [], "outbounds": [{"tag": "y"}], "routing": {}}
        self.client.patch_profile(profile["uuid"], new)
        patches = [r for r in self.fake.requests if r["method"] == "PATCH"]
        self.assertEqual(len(patches), 1)
        self.assertEqual(patches[0]["json"], {"uuid": profile["uuid"], "config": new})
        self.assertEqual(self.client.read_profiles()[0]["config"], new)

    def test_read_users_paginates(self):
        for i in range(1, 6):
            self.fake.seed_user(i, "user_%d" % i)
        self.fake.users_page_size = 2
        self.assertEqual([u.id for u in self.client.read_users()], [1, 2, 3, 4, 5])
        self.assertEqual(len([r for r in self.gets() if "/api/users/stream" in r["path"]]), 3)
        for mode in ("repeat_cursor", "no_cursor"):
            self.fake.users_break = mode
            with self.assertRaises(PanelContractError):
                self.client.read_users()

    def test_read_users_page_cap_aborts(self):
        self.fake.users_page_size = 1
        for i in range(1, 4):
            self.fake.seed_user(i, "user_%d" % i)
        with mock.patch.object(panel_mod, "MAX_PAGES", 3):
            self.assertEqual(len(self.client.read_users()), 3)
            for i in range(4, 6):
                self.fake.seed_user(i, "user_%d" % i)
            with self.assertRaises(PanelContractError) as ctx:
                self.client.read_users()
        self.assertIn("refusing to truncate", str(ctx.exception))

    def test_https_uses_ca_file(self):
        with mock.patch.object(panel_mod.ssl, "create_default_context") as create:
            PanelClient("https://panel.example.test", "t", ca_file="/etc/ca.pem")
            create.assert_called_once_with(cafile="/etc/ca.pem")
        with mock.patch.object(panel_mod.ssl, "create_default_context") as create:
            PanelClient("http://127.0.0.1:3000", "t")
            create.assert_not_called()

    def test_unknown_users_route_404_other_routes_unchanged(self):
        with self.assertRaises(PanelError) as ctx:
            self.client._request("POST", "/api/users/1/actions/reset")
        self.assertEqual(ctx.exception.status, 404)
        self.assertEqual(self.client._request("GET", "/api/unknown-route"), {})

    def test_fail_on_hook(self):
        self.fake.seed_user(1, "user_one")
        self.fake.fail_on("POST", "/api/users/", 500)
        self.client.read_users()
        with self.assertRaises(PanelError) as ctx:
            self.client._request("POST", "/api/users/1/actions/disable")
        self.assertEqual(ctx.exception.status, 500)
        self.assertEqual(self.client.disable_user(1, "ACTIVE").status, "DISABLED")

    def test_errors_leak_nothing(self):
        user = self.fake.seed_user(1, "leaky", short_uuid="canary-short-uuid")
        canaries = (TOKEN, "canary-short-uuid", user["subscriptionUrl"])
        errors = []

        def capture(call):
            try:
                call()
            except PanelError as exc:
                errors.append(exc)
            else:
                self.fail("no error raised")

        user["status"] = "BANNED"
        capture(self.client.read_users)
        user["status"] = "ACTIVE"
        capture(lambda: self.client.update_user(1, {"expireAt": PAST}))
        self.fake.fail_on("GET", "/api/internal-squads", 500, message="boom")
        capture(self.client.read_squads)
        capture(lambda: PanelClient("http://127.0.0.1:1", TOKEN).read_squads())
        self.assertEqual(len(errors), 4)
        for exc in errors:
            text = str(exc) + repr(exc) + "".join(traceback.format_exception(exc))
            for canary in canaries:
                self.assertNotIn(canary, text)

    def test_plain_http_non_loopback_refused(self):
        with self.assertRaises(SyncAbort) as ctx:
            PanelClient("http://10.0.0.5:3000", "t")
        self.assertEqual(ctx.exception.stage, "config")


class RedirectTest(unittest.TestCase):
    def test_redirect_not_followed(self):
        token = "redir-" + secrets.token_hex(8)
        with _recording_server(200) as sink:
            target = sink.url + "/api/internal-squads"
            with _recording_server(302, target) as origin:
                with self.assertRaises(PanelError) as ctx:
                    PanelClient(origin.url, token, sleep=lambda s: None).read_squads()
        self.assertEqual(ctx.exception.status, 302)
        self.assertEqual(sink.requests, [])
        self.assertEqual(len(origin.requests), 1)
        self.assertEqual(origin.requests[0][2], "Bearer " + token)
        text = str(ctx.exception) + repr(ctx.exception)
        self.assertNotIn(token, text)
        self.assertNotIn(target, text)

    def test_redirect_codes_and_methods_not_followed(self):
        token = "redir-" + secrets.token_hex(8)
        for code in (301, 302, 303, 307, 308):
            for method in ("GET", "POST", "PATCH"):
                with self.subTest(code=code, method=method):
                    body = None if method == "GET" else {"k": "v"}
                    with _recording_server(200) as sink:
                        with _recording_server(code, sink.url + "/api/users") as origin:
                            client = PanelClient(origin.url, token, sleep=lambda s: None)
                            with self.assertRaises(PanelError) as ctx:
                                client._request(method, "/api/users", body)
                    self.assertEqual(ctx.exception.status, code)
                    self.assertEqual(sink.requests, [])
                    self.assertEqual(len(origin.requests), 1)

    def test_https_opener_carries_context(self):
        client = PanelClient("https://panel.example.test", "t")
        handlers = client._opener.handlers
        https = [h for h in handlers if isinstance(h, urllib.request.HTTPSHandler)]
        self.assertEqual(len(https), 1)
        self.assertIs(https[0]._context, client._context)
        redirects = [h for h in handlers if isinstance(h, urllib.request.HTTPRedirectHandler)]
        self.assertEqual(len(redirects), 1)
        self.assertIsInstance(redirects[0], panel_mod._NoRedirect)
        plain = PanelClient("http://127.0.0.1:3000", "t")
        redirects = [h for h in plain._opener.handlers if isinstance(h, urllib.request.HTTPRedirectHandler)]
        self.assertEqual(len(redirects), 1)
        self.assertIsInstance(redirects[0], panel_mod._NoRedirect)


if __name__ == "__main__":
    unittest.main()
