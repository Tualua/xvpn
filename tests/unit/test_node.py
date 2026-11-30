# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import copy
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
MODULE = ROOT / "plugins" / "modules" / "remnawave_node.py"


def run_module(args, check_mode=False):
    params = dict(args)
    if check_mode:
        params["_ansible_check_mode"] = True
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / ".ansible" / "collections") + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(
        [sys.executable, str(MODULE)], input=json.dumps({"ANSIBLE_MODULE_ARGS": params}),
        capture_output=True, text=True, env=env, timeout=60,
    )
    return json.loads(proc.stdout)


class NodeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.token_file = os.path.join(self.tmp.name, "tok")
        with open(self.token_file, "w") as handle:
            handle.write(secrets.token_hex(16) + "\n")

    def args(self, fake, **extra):
        out = {"api_url": fake.url, "api_token_file": self.token_file, "name": "node-1",
               "address": "n1.test", "config_profile": "node-1", "inbound_tags": [TAG],
               "wait_delay": 0, "wait_retries": 3}
        out.update(extra)
        return out

    def writes(self, fake):
        return [r for r in fake.requests if r["method"] != "GET"]

    def status_gets(self, fake):
        return [r for r in fake.requests if r["method"] == "GET" and r["path"].startswith("/api/nodes/")]

    def profile(self, fake):
        profile = fake.seed_profile("node-1", base_config())
        return profile["uuid"], fake.inbound_uuid("node-1", TAG)

    def test_create_posts_once_and_rerun_is_idempotent(self):
        with FakePanel() as fake:
            puuid, inb = self.profile(fake)
            res = run_module(self.args(fake, wait_connected=True))
            self.assertTrue(res["changed"], res)
            self.assertTrue(res["is_connected"], res)
            posts = [r for r in self.writes(fake) if r["method"] == "POST" and r["path"] == "/api/nodes"]
            self.assertEqual(len(posts), 1)
            # a created node is re-synced once it is connected
            self.assertEqual(fake.restart_requests, [{"forceRestart": False}])
            self.assertEqual(posts[0]["json"], {
                "name": "node-1", "address": "n1.test", "port": 2222, "countryCode": "XX",
                "configProfile": {"activeConfigProfileUuid": puuid, "activeInbounds": [inb]}})
            fake.requests.clear()
            res = run_module(self.args(fake))
            self.assertFalse(res["changed"], res)
            self.assertEqual(self.writes(fake), [])

    def test_address_change_sends_one_patch(self):
        with FakePanel() as fake:
            self.profile(fake)
            run_module(self.args(fake))
            fake.requests.clear()
            res = run_module(self.args(fake, address="n2.test"))
            self.assertTrue(res["changed"], res)
            patch = self.writes(fake)
            self.assertEqual(len(patch), 1)
            self.assertEqual(patch[0]["method"], "PATCH")
            self.assertEqual(patch[0]["json"]["address"], "n2.test")
            self.assertEqual(set(patch[0]["json"]), {"uuid", "address"})

    def test_wait_succeeds_after_two_false_polls(self):
        with FakePanel() as fake:
            self.profile(fake)
            fake.connect_after = 3
            res = run_module(self.args(fake, wait_connected=True, wait_retries=5))
            self.assertFalse(res.get("failed"), res)
            first_restart = next(i for i, r in enumerate(fake.requests) if r["path"].endswith("/actions/restart"))
            before = [r for r in fake.requests[:first_restart] if r["method"] == "GET" and r["path"].startswith("/api/nodes/")]
            # 3 polls of the connected wait, then 1 settle poll before the restart request
            self.assertEqual(len(before), 4)

    def test_wait_budget_below_three_fails_before_any_request(self):
        with FakePanel() as fake:
            self.connected_node(fake)
            for retries in (1, 2):
                fake.requests.clear()
                res = run_module(self.args(fake, address="n2.test", wait_connected=True, wait_retries=retries))
                self.assertTrue(res.get("failed"), res)
                self.assertIn("wait_retries must be at least 3", res["msg"])
                self.assertIn("xvpn_node_connect_retries", res["msg"])
                self.assertEqual(fake.requests, [])
            # without waiting the budget is irrelevant (state absent and plain reconcile still work)
            res = run_module(self.args(fake, wait_retries=1))
            self.assertFalse(res.get("failed"), res)

    def test_wait_timeout_message_pins_diagnostics(self):
        with FakePanel() as fake:
            self.profile(fake)
            fake.connect_after = None
            res = run_module(self.args(fake, wait_connected=True, wait_retries=3))
            self.assertTrue(res.get("failed"), res)
            self.assertEqual(len(self.status_gets(fake)), 3)
            for needle in ("not connected after", "lastStatusMessage=", "xvpn_node_panel_sources",
                           "remnanode.service", "xvpn_node_rekey"):
                self.assertIn(needle, res["msg"], needle)
            self.assertNotIn("delete", res["msg"])
            self.assertIn("connection refused", res["msg"])

    def connected_node(self, fake, stamp="2026-11-30T04:00:00.000Z"):
        puuid, inb = self.profile(fake)
        node = fake.seed_node("node-1", "n1.test", puuid, [inb])
        node.update(isConnected=True, lastStatusChange=stamp)
        return node

    def restart_posts(self, fake):
        return [r for r in fake.requests if r["method"] == "POST" and r["path"].endswith("/actions/restart")]

    def test_unchanged_node_without_wait_applied_never_restarts(self):
        with FakePanel() as fake:
            self.connected_node(fake)
            res = run_module(self.args(fake, wait_connected=True))
            self.assertFalse(res["changed"], res)
            self.assertEqual(self.writes(fake), [])
            self.assertEqual(fake.restart_requests, [])

    def test_wait_applied_does_not_trust_a_stale_is_connected(self):
        # The profile changed in an earlier task; the Panel still reports the node connected from before.
        with FakePanel() as fake:
            node = self.connected_node(fake)
            fake.restart_polls = 2
            res = run_module(self.args(fake, wait_connected=True, wait_applied=True, wait_retries=6))
            self.assertFalse(res.get("failed"), res)
            self.assertFalse(res["changed"], res)
            self.assertEqual(fake.restart_requests, [{"forceRestart": False}])
            self.assertEqual(self.restart_posts(fake)[0]["path"], "/api/nodes/%s/actions/restart" % node["uuid"])
            # returned only after the start job finished: it wrote a new lastStatusChange and the profile was applied
            self.assertEqual(node["lastStatusChange"], "2026-11-30T04:20:01.000Z")
            self.assertFalse(node["isConnecting"])
            self.assertEqual(fake.applied[node["uuid"]], fake.resources["config_profiles"][0]["config"])

    def test_wait_applied_lets_an_in_flight_start_job_settle_first(self):
        # A start job that may hold the old profile is still running: its completion must not count.
        with FakePanel() as fake:
            node = self.connected_node(fake)
            fake.start_job(node, polls=2)
            res = run_module(self.args(fake, wait_connected=True, wait_applied=True, wait_retries=10))
            self.assertFalse(res.get("failed"), res)
            # the restart was requested only after the in-flight job ended, so it was queued, not dropped
            self.assertEqual(fake.job_log, [
                ("started", "in-flight"), ("finished", "in-flight", 1, True),
                ("restart", "queued"), ("started", "restart"), ("finished", "restart", 2, True)])
            self.assertEqual(len(fake.restart_requests), 1)
            self.assertEqual(res["is_connected"], True)

    def stale_job_and_profile_patch(self, fake):
        """A start job read the old profile (remnanode restart, health check); then the profile is PATCHed.

        The PATCH starts a profile job that the node rejects ('Request already in progress'), so the stale job is
        the last one to end and leaves the node connected on the OLD profile with a stamp newer than the PATCH.
        """
        node = self.connected_node(fake)
        profile = fake.resources["config_profiles"][0]
        old = copy.deepcopy(profile["config"])
        fake.start_job(node, polls=2, source="stale")
        new = copy.deepcopy(old)
        new["log"] = {"loglevel": "debug"}
        status, _ = fake._profiles_request("PATCH", "/api/config-profiles", {"uuid": profile["uuid"], "config": new})
        self.assertEqual(status, 200)
        return node, old, profile

    def test_a_stale_start_job_that_ends_last_is_not_taken_as_the_apply(self):
        with FakePanel() as fake:
            node, old, profile = self.stale_job_and_profile_patch(fake)
            res = run_module(self.args(fake, wait_connected=True, wait_applied=True, wait_retries=10))
            self.assertFalse(res.get("failed"), res)
            self.assertEqual(fake.applied[node["uuid"]], profile["config"])
            self.assertNotEqual(fake.applied[node["uuid"]], old)
            # the stale job ended last among the Panel's own jobs; the module asked only after that
            self.assertEqual(fake.job_log, [
                ("started", "stale"), ("started", "profile"), ("finished", "profile", 1, False),
                ("finished", "stale", 2, True),
                ("restart", "queued"), ("started", "restart"), ("finished", "restart", 3, True)])

    def test_a_stale_start_job_still_running_after_the_connected_wait_is_not_taken_as_the_apply(self):
        # The rejected profile job is slow, so the node still looks connected (from before) while the stale job runs:
        # a restart requested now would be dropped (same jobId) and the stale job's end would look like the apply.
        with FakePanel() as fake:
            fake.profile_job_polls = 3
            node, old, profile = self.stale_job_and_profile_patch(fake)
            res = run_module(self.args(fake, wait_connected=True, wait_applied=True, wait_retries=12))
            self.assertFalse(res.get("failed"), res)
            self.assertEqual(fake.applied[node["uuid"]], profile["config"])
            self.assertNotIn(("restart", "dropped"), fake.job_log)
            stale_end = fake.job_log.index(("finished", "stale", 1, True))
            first_restart = next(i for i, e in enumerate(fake.job_log) if e[0] == "restart")
            self.assertGreater(first_restart, stale_end)
            self.assertTrue(res["is_connected"])
            self.assertTrue(node["isConnected"])

    def test_interrupted_run_with_a_stale_job_re_syncs_on_the_next_run(self):
        # The run that PATCHed the profile died before the node task; the stale job then ended last. The next run
        # sees an unchanged profile (no wait_applied) and only the pending-apply marker tells it to re-sync.
        with FakePanel() as fake:
            node, old, profile = self.stale_job_and_profile_patch(fake)
            self.write_marker()
            res = run_module(self.args(fake, wait_connected=True, wait_retries=10, apply_pending_file=self.marker()))
            self.assertFalse(res.get("failed"), res)
            self.assertTrue(res["changed"], res)
            self.assertEqual(fake.applied[node["uuid"]], profile["config"])
            self.assertFalse(os.path.exists(self.marker()))

    def test_wait_applied_retries_a_start_rejected_by_the_node(self):
        with FakePanel() as fake:
            node = self.connected_node(fake)
            fake.restart_results = [False]
            fake.connect_after = None
            # the health check of the Panel marks the node connected again without restarting it
            fake.restart_polls = 0
            orig = fake._nodes_request

            def health(command, path, body, _orig=orig):
                out = _orig(command, path, body)
                if command == "GET" and node["lastStatusMessage"] == "Request already in progress" and not node["isConnected"]:
                    node["isConnected"] = True  # next GET sees it connected with the stale stamp of the failed job
                return out
            fake._nodes_request = health
            res = run_module(self.args(fake, wait_connected=True, wait_applied=True, wait_retries=10))
            self.assertFalse(res.get("failed"), res)
            self.assertEqual(fake._stamp, 2)
            self.assertGreaterEqual(len(fake.restart_requests), 2)
            self.assertTrue(node["isConnected"])
            self.assertIsNone(node["lastStatusMessage"])

    def test_wait_applied_timeout_pins_diagnostics(self):
        with FakePanel() as fake:
            self.connected_node(fake)
            fake.restart_polls = 100
            res = run_module(self.args(fake, wait_connected=True, wait_applied=True, wait_retries=4))
            self.assertTrue(res.get("failed"), res)
            for needle in ("did not confirm the current config profile", "restart requested=True",
                           "isConnecting=True", "remnanode.service"):
                self.assertIn(needle, res["msg"], needle)

    def test_node_patch_implies_the_re_sync(self):
        with FakePanel() as fake:
            self.connected_node(fake)
            res = run_module(self.args(fake, address="n2.test", wait_connected=True, wait_retries=6))
            self.assertTrue(res["changed"], res)
            self.assertEqual(fake.restart_requests, [{"forceRestart": False}])

    # --- WR-05: an unconfirmed apply of an earlier run is carried by the pending-apply marker ---

    def marker(self):
        return os.path.join(self.tmp.name, "node-sync", "node-1.pending")

    def write_marker(self):
        os.makedirs(os.path.dirname(self.marker()), exist_ok=True)
        with open(self.marker(), "w") as handle:
            handle.write('{"profile": "node-1"}\n')

    def test_failed_confirmation_keeps_the_marker_and_the_next_run_re_syncs(self):
        # Run 1 changed the profile (marker written by remnawave_config_profile) and timed out confirming it.
        with FakePanel() as fake:
            node = self.connected_node(fake)
            self.write_marker()
            fake.restart_polls = 100
            res = run_module(self.args(fake, wait_connected=True, wait_applied=True, wait_retries=4,
                                       apply_pending_file=self.marker()))
            self.assertTrue(res.get("failed"), res)
            self.assertTrue(os.path.exists(self.marker()))
            # Run 2: the profile is unchanged now (wait_applied false), but the marker forces the re-sync.
            fake._start_jobs.clear()
            node["isConnecting"] = False
            fake.restart_polls = 1
            fake.restart_requests.clear()
            res = run_module(self.args(fake, wait_connected=True, wait_retries=6, apply_pending_file=self.marker()))
            self.assertFalse(res.get("failed"), res)
            self.assertTrue(res["changed"], res)
            self.assertEqual(fake.restart_requests, [{"forceRestart": False}])
            self.assertEqual(self.writes(fake)[-1]["path"], "/api/nodes/%s/actions/restart" % node["uuid"])
            self.assertFalse(os.path.exists(self.marker()))
            # Run 3: nothing pending, nothing sent, changed=0.
            fake.requests.clear()
            res = run_module(self.args(fake, wait_connected=True, apply_pending_file=self.marker()))
            self.assertFalse(res["changed"], res)
            self.assertEqual(self.writes(fake), [])

    def test_node_write_leaves_the_marker_until_confirmed(self):
        with FakePanel() as fake:
            self.connected_node(fake)
            orig = fake._nodes_request
            seen = []

            def watch(command, path, body, _orig=orig):
                if command == "PATCH" and path == "/api/nodes":
                    seen.append(os.path.exists(self.marker()))
                return _orig(command, path, body)
            fake._nodes_request = watch
            # PATCH without waiting (interrupted before the confirmation): the marker stays
            res = run_module(self.args(fake, address="n2.test", apply_pending_file=self.marker()))
            self.assertTrue(res["changed"], res)
            self.assertEqual(seen, [True])
            self.assertEqual(fake.restart_requests, [])
            self.assertTrue(os.path.exists(self.marker()))
            res = run_module(self.args(fake, address="n2.test", wait_connected=True, wait_retries=6,
                                       apply_pending_file=self.marker()))
            self.assertTrue(res["changed"], res)
            self.assertEqual(fake.restart_requests, [{"forceRestart": False}])
            self.assertFalse(os.path.exists(self.marker()))

    def test_pending_marker_in_check_mode_reports_changed_and_keeps_it(self):
        with FakePanel() as fake:
            self.connected_node(fake)
            self.write_marker()
            res = run_module(self.args(fake, wait_connected=True, apply_pending_file=self.marker()), check_mode=True)
            self.assertTrue(res["changed"], res)
            self.assertEqual(self.writes(fake), [])
            self.assertTrue(os.path.exists(self.marker()))

    def test_pending_marker_without_wait_completes_nothing_and_is_not_a_change(self):
        # WR-07: outside check mode, wait_connected false sends no re-sync and keeps the marker, so the marker alone
        # must not report changed (it would on every run while the marker exists).
        with FakePanel() as fake:
            self.connected_node(fake)
            self.write_marker()
            for _ in range(2):
                res = run_module(self.args(fake, apply_pending_file=self.marker()))
                self.assertFalse(res.get("failed"), res)
                self.assertFalse(res["changed"], res)
                self.assertEqual(self.writes(fake), [])
                self.assertEqual(fake.restart_requests, [])
                self.assertTrue(os.path.exists(self.marker()))
            # check mode with wait_connected false (what the role passes in check mode) still reports the pending apply
            res = run_module(self.args(fake, apply_pending_file=self.marker()), check_mode=True)
            self.assertTrue(res["changed"], res)
            self.assertTrue(os.path.exists(self.marker()))

    def test_absent_removes_the_marker(self):
        with FakePanel() as fake:
            self.connected_node(fake)
            self.write_marker()
            res = run_module(self.args(fake, state="absent", apply_pending_file=self.marker()))
            self.assertTrue(res["changed"], res)
            self.assertFalse(os.path.exists(self.marker()))
            res = run_module(self.args(fake, state="absent", apply_pending_file=self.marker()))
            self.assertFalse(res["changed"], res)

    def test_wait_applied_is_ignored_in_check_mode(self):
        with FakePanel() as fake:
            self.connected_node(fake)
            res = run_module(self.args(fake, wait_connected=True, wait_applied=True), check_mode=True)
            self.assertFalse(res.get("failed"), res)
            self.assertEqual(self.writes(fake), [])
            self.assertEqual(self.status_gets(fake), [])

    def test_duplicate_address_fails_before_post(self):
        with FakePanel() as fake:
            puuid, inb = self.profile(fake)
            fake.seed_node("other-node", "N1.Test", puuid, [inb])
            res = run_module(self.args(fake))
            self.assertTrue(res.get("failed"), res)
            self.assertIn("xvpn_node_address", res["msg"])
            self.assertEqual(self.writes(fake), [])

    def test_address_change_to_another_nodes_address_fails_before_patch(self):
        with FakePanel() as fake:
            puuid, inb = self.profile(fake)
            run_module(self.args(fake))
            fake.seed_node("other-node", "N2.Test", puuid, [inb])
            fake.requests.clear()
            res = run_module(self.args(fake, address="n2.test"))
            self.assertTrue(res.get("failed"), res)
            self.assertIn("xvpn_node_address", res["msg"])
            self.assertEqual(self.writes(fake), [])
            res = run_module(self.args(fake, address="n2.test"), check_mode=True)
            self.assertTrue(res.get("failed"), res)

    def test_different_address_on_same_host_is_not_a_duplicate(self):
        with FakePanel() as fake:
            puuid, inb = self.profile(fake)
            fake.seed_node("other-node", "n9.test", puuid, [inb])
            res = run_module(self.args(fake))
            self.assertFalse(res.get("failed"), res)
            self.assertTrue(res["changed"])

    def test_check_mode_without_profile_would_create_and_never_polls(self):
        with FakePanel() as fake:
            res = run_module(self.args(fake, wait_connected=True), check_mode=True)
            self.assertTrue(res["changed"], res)
            self.assertEqual(self.writes(fake), [])
            self.assertEqual(self.status_gets(fake), [])

    def test_check_mode_existing_node_reports_drift_without_write(self):
        with FakePanel() as fake:
            self.profile(fake)
            run_module(self.args(fake))
            fake.requests.clear()
            res = run_module(self.args(fake, address="n3.test", wait_connected=True), check_mode=True)
            self.assertTrue(res["changed"], res)
            self.assertIn("n3.test", res["diff"]["after"])
            self.assertEqual(self.writes(fake), [])
            self.assertEqual(self.status_gets(fake), [])

    def test_absent_deletes_and_polls_until_gone(self):
        with FakePanel() as fake:
            self.profile(fake)
            run_module(self.args(fake))
            fake.requests.clear()
            res = run_module(self.args(fake, state="absent"))
            self.assertTrue(res["changed"], res)
            self.assertEqual([r["method"] for r in self.writes(fake)], ["DELETE"])
            lists = [r for r in fake.requests if r["method"] == "GET" and r["path"] == "/api/nodes"]
            self.assertGreaterEqual(len(lists), 3)
            self.assertEqual(fake.resources["nodes"], [])
            self.assertFalse(run_module(self.args(fake, state="absent"))["changed"])


if __name__ == "__main__":
    unittest.main()
