# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import stat
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[2]
HELPER = ROOT / "extensions" / "molecule" / "shared" / "files" / "xvpn_spike_panel.py"

_spec = importlib.util.spec_from_file_location("xvpn_spike_panel", HELPER)
panel = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(panel)


class Server(object):
    """In-test HTTP server; `script` maps (method, path) to a callable(handler, body) -> (status, headers, payload)."""

    def __init__(self, script):
        outer = self
        self.requests = []
        self.script = script

        class Handler(BaseHTTPRequestHandler):
            def _serve(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                outer.requests.append(
                    {"method": self.command, "path": self.path, "headers": dict(self.headers), "raw": raw}
                )
                status, headers, payload = outer.script(self.command, self.path, raw, len(outer.requests))
                data = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PATCH = do_DELETE = _serve

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def user_answer(n):
    return 201, None, {"response": {"id": n, "username": "u%d" % n, "uuid": "uu%d" % n, "vlessUuid": "v%d" % n,
                                    "shortUuid": "s%d" % n, "subscriptionUrl": "https://x/sub"}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.servers = []

    def serve(self, script):
        server = Server(script)
        self.servers.append(server)
        self.addCleanup(server.close)
        return server

    def path(self, name):
        return os.path.join(self.tmp.name, name)

    def write(self, name, text):
        with open(self.path(name), "w") as handle:
            handle.write(text)
        return self.path(name)

    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = panel.main(argv)
            except SystemExit as exc:
                rc = exc.code
        return rc, out.getvalue(), err.getvalue()

    def mode(self, path):
        return stat.S_IMODE(os.stat(path).st_mode)


class HelpersTest(unittest.TestCase):
    def test_is_loopback(self):
        self.assertTrue(panel.is_loopback("http://127.0.0.1:3000"))
        self.assertTrue(panel.is_loopback("http://[::1]:3000"))
        self.assertFalse(panel.is_loopback("http://10.0.0.5:3000"))
        self.assertFalse(panel.is_loopback("http://panel.example.org:3000"))

    def test_allowlist_drops_planted_keys(self):
        record = {"id": 1, "username": "a", "vlessUuid": "secret", "token": "t"}
        self.assertEqual(panel.allowlist(record, ("id", "username")), {"id": 1, "username": "a"})


class ClientTest(Base):
    def test_headers_and_token_not_in_url(self):
        server = self.serve(lambda m, p, raw, n: (200, None, {"response": {}}))
        client = panel.PanelClient(server.url, "tok-123")
        client.request("GET", "/api/users")
        seen = server.requests[0]
        self.assertEqual(seen["headers"]["Authorization"], "Bearer tok-123")
        self.assertEqual(seen["headers"]["X-Forwarded-For"], "127.0.0.1")
        self.assertEqual(seen["headers"]["X-Forwarded-Proto"], "https")
        self.assertNotIn("tok-123", seen["path"])

    def test_non_loopback_base_url_refused(self):
        with self.assertRaises(panel.PanelError):
            panel.PanelClient("http://10.0.0.5:3000", "t")

    def test_call_header_browser_and_status_only(self):
        server = self.serve(lambda m, p, raw, n: (200, None, {"response": {"secret": "x"}}))
        token = self.write("tok", "tok\n")
        out = self.path("out.json")
        rc, _, _ = self.run_cli(["--base-url", server.url, "--token-file", token, "call", "--method", "GET",
                                 "--path", "/api/tokens", "--header-browser", "--status-only", "--out", out])
        self.assertEqual(rc, 0)
        self.assertEqual(server.requests[0]["headers"]["X-Remnawave-Client-Type"], "browser")
        with open(out) as handle:
            self.assertEqual(json.load(handle), {"status": 200})

    def test_call_without_header_browser(self):
        server = self.serve(lambda m, p, raw, n: (200, None, {"response": {}}))
        token = self.write("tok", "tok\n")
        self.run_cli(["--base-url", server.url, "--token-file", token, "call", "--method", "GET", "--path", "/x"])
        self.assertNotIn("X-Remnawave-Client-Type", server.requests[0]["headers"])


class LoginTest(Base):
    def login_args(self, server, **extra):
        pw = self.write("pw", "s3cret\n")
        return ["--base-url", server.url, "login", "--username", "rwoperator", "--password-file", pw,
                "--out", self.path("jwt")]

    def test_login_writes_token_0600(self):
        server = self.serve(lambda m, p, raw, n: (200, None, {"response": {"accessToken": "jwt-abc"}}))
        rc, _, _ = self.run_cli(self.login_args(server))
        self.assertEqual(rc, 0)
        seen = server.requests[0]
        self.assertEqual(json.loads(seen["raw"]), {"username": "rwoperator", "password": "s3cret"})
        self.assertNotIn("X-Remnawave-Client-Type", seen["headers"])
        self.assertNotIn("Authorization", seen["headers"])
        with open(self.path("jwt")) as handle:
            self.assertEqual(handle.read().strip(), "jwt-abc")
        self.assertEqual(self.mode(self.path("jwt")), 0o600)

    def test_login_without_username_fails(self):
        pw = self.write("pw", "s3cret\n")
        rc, _, _ = self.run_cli(["login", "--password-file", pw, "--out", self.path("jwt")])
        self.assertNotEqual(rc, 0)

    def test_login_without_access_token_fails(self):
        server = self.serve(lambda m, p, raw, n: (200, None, {"response": {}}))
        rc, _, err = self.run_cli(self.login_args(server))
        self.assertNotEqual(rc, 0)
        self.assertIn("accessToken", err)
        self.assertFalse(os.path.exists(self.path("jwt")))


class CreateUsersTest(Base):
    def args(self, server, count, *extra):
        token = self.write("tok", "tok\n")
        return ["--base-url", server.url, "--token-file", token, "create-users", "--count", str(count),
                "--prefix", "spk", "--squad-uuid", "sq", "--out", self.path("users.json"),
                "--timing-out", self.path("timing.json"), "--backoff-base", "0.01"] + list(extra)

    def timing(self):
        with open(self.path("timing.json")) as handle:
            return json.load(handle)

    def test_retries_on_429_then_succeeds(self):
        def script(method, path, raw, n):
            return (429, None, {"message": "slow down"}) if n <= 2 else user_answer(n)
        server = self.serve(script)
        rc, _, _ = self.run_cli(self.args(server, 1))
        self.assertEqual(rc, 0)
        timing = self.timing()
        self.assertEqual((timing["created"], timing["requested"], timing["failed"]), (1, 1, 0))
        self.assertEqual((timing["http_429"], timing["retries"]), (2, 2))
        self.assertEqual(timing["first_error_status"], 429)
        self.assertEqual(self.mode(self.path("users.json")), 0o600)
        with open(self.path("users.json")) as handle:
            users = json.load(handle)
        self.assertNotIn("subscriptionUrl", users[0])

    def test_several_squads_separated_by_commas(self):
        server = self.serve(lambda m, p, raw, n: user_answer(n))
        argv = self.args(server, 1)
        argv[argv.index("sq")] = "sq1,sq2"
        rc, _, _ = self.run_cli(argv)
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(server.requests[0]["raw"])["activeInternalSquads"], ["sq1", "sq2"])

    def test_all_created_has_null_first_error(self):
        server = self.serve(lambda m, p, raw, n: user_answer(n))
        self.run_cli(self.args(server, 3))
        timing = self.timing()
        self.assertIsNone(timing["first_error_status"])
        self.assertEqual((timing["first_id"], timing["last_id"]), (1, 3))

    def test_bounded_attempts(self):
        server = self.serve(lambda m, p, raw, n: (429, None, {}))
        rc, _, _ = self.run_cli(self.args(server, 2, "--max-attempts", "3"))
        self.assertEqual(rc, 1)
        timing = self.timing()
        self.assertLess(timing["created"], timing["requested"])
        self.assertGreaterEqual(timing["failed"], 1)
        self.assertEqual(timing["budget_exhausted"], 0)
        self.assertEqual(len(server.requests), 6)
        with open(self.path("users.json")) as handle:
            self.assertEqual(json.load(handle), [])

    def test_allow_partial_exits_zero(self):
        server = self.serve(lambda m, p, raw, n: (429, None, {}))
        rc, _, _ = self.run_cli(self.args(server, 2, "--max-attempts", "1", "--allow-partial"))
        self.assertEqual(rc, 0)

    def test_total_budget_stops_requests(self):
        server = self.serve(lambda m, p, raw, n: (429, None, {}))
        rc, _, _ = self.run_cli(self.args(server, 5, "--max-total-seconds", "0.2", "--max-attempts", "100"))
        self.assertEqual(rc, 1)
        timing = self.timing()
        self.assertEqual(timing["budget_exhausted"], 1)
        self.assertEqual(timing["created"] + timing["failed"], timing["requested"])
        self.assertTrue(os.path.exists(self.path("users.json")))

    def test_retry_after_sleep_cut_to_budget(self):
        server = self.serve(lambda m, p, raw, n: (429, {"Retry-After": "30"}, {}))
        started = time.monotonic()
        rc, _, _ = self.run_cli(self.args(server, 1, "--max-total-seconds", "0.2"))
        self.assertLess(time.monotonic() - started, 2.0)
        self.assertEqual(rc, 1)
        self.assertEqual(self.timing()["budget_exhausted"], 1)

    def test_other_error_not_retried(self):
        server = self.serve(lambda m, p, raw, n: (500, None, {}))
        self.run_cli(self.args(server, 1))
        timing = self.timing()
        self.assertEqual((timing["http_other_errors"], timing["http_429"], timing["failed"]), (1, 0, 1))
        self.assertEqual(timing["first_error_status"], 500)
        self.assertEqual(len(server.requests), 1)


class ProfileTest(Base):
    def test_get_profile_selects_by_name(self):
        answer = {"response": {"configProfiles": [{"name": "a", "uuid": "1"}, {"name": "b", "uuid": "2", "config": {}}]}}
        server = self.serve(lambda m, p, raw, n: (200, None, answer))
        token = self.write("tok", "t")
        rc, _, _ = self.run_cli(["--base-url", server.url, "--token-file", token, "get-profile", "--name", "b",
                                 "--out", self.path("p.json")])
        self.assertEqual(rc, 0)
        with open(self.path("p.json")) as handle:
            self.assertEqual(json.load(handle)["uuid"], "2")
        self.assertEqual(self.mode(self.path("p.json")), 0o600)

    def test_get_profile_missing_name_fails(self):
        server = self.serve(lambda m, p, raw, n: (200, None, {"response": {"configProfiles": []}}))
        token = self.write("tok", "t")
        rc, _, _ = self.run_cli(["--base-url", server.url, "--token-file", token, "get-profile", "--name", "b",
                                 "--out", self.path("p.json")])
        self.assertNotEqual(rc, 0)

    def test_patch_profile_compact_body_and_timing(self):
        server = self.serve(lambda m, p, raw, n: (200, None, {"response": {}}))
        token = self.write("tok", "t")
        config = self.write("cfg.json", json.dumps({"inbounds": [{"tag": "x", "port": 443}]}, indent=4))
        rc, _, _ = self.run_cli(["--base-url", server.url, "--token-file", token, "patch-profile", "--uuid", "u-1",
                                 "--config-file", config, "--timing-out", self.path("t.json")])
        self.assertEqual(rc, 0)
        sent = server.requests[0]["raw"]
        self.assertEqual(sent, b'{"uuid":"u-1","config":{"inbounds":[{"tag":"x","port":443}]}}')
        with open(self.path("t.json")) as handle:
            timing = json.load(handle)
        self.assertEqual(timing["body_bytes"], len(sent))
        self.assertEqual(timing["http_status"], 200)
        self.assertLessEqual(timing["t_sent"], timing["t_returned"])


if __name__ == "__main__":
    unittest.main()
