# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import copy
import json
import os
import pathlib
import re
import secrets
import subprocess
import sys
import tempfile
import unittest

from tests.unit.fake_panel import FakePanel

ROOT = pathlib.Path(__file__).resolve().parents[2]
MODULE = ROOT / "plugins" / "modules" / "remnawave_config_profile.py"
TAG = "vless-reality-n1"
BLOCK = ["10.0.0.0/8", "192.168.0.0/16"]


def base_config(**changes):
    cfg = {
        "log": {"loglevel": "warning"},
        "inbounds": [
            {
                "tag": TAG,
                "port": 443,
                "protocol": "vless",
                "settings": {"clients": [], "decryption": "none"},
                "streamSettings": {
                    "network": "tcp",
                    "security": "reality",
                    "realitySettings": {"show": False, "target": "127.0.0.1:8443", "xver": 0, "serverNames": ["n1.test"]},
                },
            }
        ],
        "outbounds": [
            {"tag": "DIRECT", "protocol": "freedom", "settings": {}},
            {"tag": "BLOCK", "protocol": "blackhole"},
        ],
        "routing": {"domainStrategy": "IPIfNonMatch", "rules": [{"type": "field", "ip": list(BLOCK), "outboundTag": "BLOCK"}]},
    }
    cfg.update(changes)
    return cfg


OWN = ["10.77.0.1/32", "127.0.0.0/8", "::1/128"]
LAN = ["10.77.0.0/24"]
DNS_SERVER = "10.77.0.2"
UPSTREAM = "192.168.121.1"
DNS_DOMAIN = "corp.test"


def _host(address):
    return address + ("/128" if ":" in address else "/32")


def own_config(own=None):
    """The always-on own rule on top of base_config(): own BLOCK first, DIRECT finalRules [block own]."""
    own = list(own or OWN)
    cfg = base_config()
    cfg["outbounds"][0]["settings"] = {"finalRules": [{"action": "block", "ip": list(own)}]}
    cfg["routing"]["rules"].insert(0, {"type": "field", "ip": list(own), "outboundTag": "BLOCK"})
    return cfg


def dns_allow(upstreams):
    ips = [_host(DNS_SERVER)] + [_host(u) for u in upstreams]
    return {"action": "allow", "network": "tcp,udp", "port": "53", "ip": ips}


def lan_config(upstreams=(UPSTREAM,), own=None):
    """The LAN shape of the template: dns-tag rule, own BLOCK, LAN DIRECT, blocked BLOCK, pinned DNS-DIRECT, dns block."""
    own = list(own or OWN)
    cfg = own_config(own)
    cfg["outbounds"][0]["settings"] = {
        "domainStrategy": "UseIP",
        "finalRules": [{"action": "block", "ip": list(own)}, {"action": "allow", "ip": list(LAN)}],
    }
    cfg["outbounds"].insert(
        1,
        {
            "tag": "DNS-DIRECT",
            "protocol": "freedom",
            "settings": {"finalRules": [dns_allow(upstreams), {"action": "block", "ip": ["0.0.0.0/0", "::/0"]}]},
        },
    )
    rules = cfg["routing"]["rules"]
    rules.insert(0, {"type": "field", "inboundTag": ["xvpn-dns"], "outboundTag": "DNS-DIRECT"})
    rules.insert(2, {"type": "field", "ip": list(LAN), "outboundTag": "DIRECT"})
    cfg["dns"] = {
        "tag": "xvpn-dns",
        "disableFallbackIfMatch": True,
        "servers": [{"address": DNS_SERVER, "port": 53, "domains": ["domain:" + DNS_DOMAIN], "skipFallback": True}]
        + [{"address": u, "port": 53} for u in upstreams],
    }
    return cfg


def lan_nodns_config():
    """LAN without DNS (xvpn_node_lan_cidrs set, xvpn_node_lan_dns empty): lan_config() minus every DNS artefact."""
    cfg = lan_config()
    cfg["outbounds"] = [o for o in cfg["outbounds"] if o["tag"] != "DNS-DIRECT"]
    cfg["routing"]["rules"] = [r for r in cfg["routing"]["rules"] if r.get("inboundTag") != ["xvpn-dns"]]
    del cfg["dns"]
    return cfg


def managed(**extra):
    entry = {"tag": TAG, "target": "127.0.0.1:8443", "server_names": ["n1.test"]}
    entry.update(extra)
    return [entry]


def run_module(args, check_mode=False, diff=False):
    params = dict(args)
    if check_mode:
        params["_ansible_check_mode"] = True
    if diff:
        params["_ansible_diff"] = True
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / ".ansible" / "collections") + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(
        [sys.executable, str(MODULE)],
        input=json.dumps({"ANSIBLE_MODULE_ARGS": params}),
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    res = json.loads(proc.stdout)
    res["_raw"] = proc.stdout
    return res


class ConfigProfileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.token_file = os.path.join(self.tmp.name, "tok")
        with open(self.token_file, "w") as handle:
            handle.write(secrets.token_hex(16) + "\n")

    def args(self, fake, **extra):
        out = {
            "api_url": fake.url,
            "api_token_file": self.token_file,
            "name": "node-1",
            "config": base_config(),
            "reality_inbounds": managed(),
            "required_block_cidrs": list(BLOCK),
        }
        out.update(extra)
        return out

    def writes(self, fake):
        return [r for r in fake.requests if r["method"] in ("POST", "PATCH", "DELETE")]

    def count(self, fake, method, path):
        return len([r for r in fake.requests if r["method"] == method and r["path"] == path])

    def stored(self, fake):
        return fake.resources["config_profiles"][0]["config"]

    def stored_real(self, fake):
        return self.stored(fake)["inbounds"][0]["streamSettings"]["realitySettings"]

    def assert_no_secret(self, fake, res):
        for profile in fake.resources["config_profiles"]:
            for inbound in profile["config"].get("inbounds") or []:
                key = (inbound.get("streamSettings") or {}).get("realitySettings", {}).get("privateKey")
                if key:
                    self.assertNotIn(key, res["_raw"])

    # --- tracer: create once, converged re-run is silent ---

    def test_create_generates_keys_once(self):
        with FakePanel() as fake:
            res = run_module(self.args(fake))
            self.assertFalse(res.get("failed"), res)
            self.assertTrue(res["changed"])
            self.assertEqual(self.count(fake, "GET", "/api/system/tools/x25519/generate"), 1)
            post = [r for r in fake.requests if r["method"] == "POST" and r["path"] == "/api/config-profiles"]
            self.assertEqual(len(post), 1)
            real = post[0]["json"]["config"]["inbounds"][0]["streamSettings"]["realitySettings"]
            self.assertTrue(real["privateKey"].startswith("key"))
            self.assertEqual(len(real["shortIds"]), 2)
            for sid in real["shortIds"]:
                self.assertRegex(sid, r"^[0-9a-f]{16}$")
            self.assertNotIn("publicKey", real)
            self.assertIn(TAG, res["inbounds"])
            self.assertTrue(res["uuid"])
            self.assert_no_secret(fake, res)
            self.assertNotIn(real["privateKey"], res["_raw"])

    def test_rerun_on_stored_profile_is_a_noop(self):
        with FakePanel() as fake:
            run_module(self.args(fake))
            fake.requests.clear()
            res = run_module(self.args(fake))
            self.assertFalse(res["changed"], res)
            self.assertEqual(self.writes(fake), [])
            self.assertEqual(self.count(fake, "GET", "/api/system/tools/x25519/generate"), 0)
            self.assertNotIn("warnings", res)

    # --- drift and redaction ---

    def test_drift_one_patch_keeps_keys_and_redacts_diff(self):
        with FakePanel() as fake:
            run_module(self.args(fake))
            keys_before = copy.deepcopy(self.stored_real(fake))
            fake.requests.clear()
            res = run_module(self.args(fake, config=base_config(log={"loglevel": "debug"})), diff=True)
            self.assertTrue(res["changed"], res)
            patches = [r for r in fake.requests if r["method"] == "PATCH"]
            self.assertEqual(len(patches), 1)
            sent = patches[0]["json"]["config"]["inbounds"][0]["streamSettings"]["realitySettings"]
            self.assertEqual(sent["privateKey"], keys_before["privateKey"])
            self.assertEqual(sent["shortIds"], keys_before["shortIds"])
            self.assertEqual(self.count(fake, "GET", "/api/system/tools/x25519/generate"), 0)
            self.assertIn("<redacted>", res["diff"]["before"])
            self.assertIn("<redacted>", res["diff"]["after"])
            self.assertNotIn(keys_before["privateKey"], res["_raw"])
            for short_id in keys_before["shortIds"]:
                self.assertNotIn(short_id, res["diff"]["before"])
                self.assertNotIn(short_id, res["diff"]["after"])

    # --- D-03: keys from an override never reach the Panel ---

    def override_config(self):
        cfg = base_config()
        real = cfg["inbounds"][0]["streamSettings"]["realitySettings"]
        real["privateKey"] = "from-override"
        real["publicKey"] = "from-override-pub"
        real["shortIds"] = ["ab12"]
        return cfg

    def test_override_keys_discarded_on_create(self):
        with FakePanel() as fake:
            res = run_module(self.args(fake, config=self.override_config()))
            self.assertFalse(res.get("failed"), res)
            blob = json.dumps(fake.requests)
            self.assertNotIn("from-override", blob)
            self.assertNotIn("ab12", blob)
            real = self.stored_real(fake)
            self.assertTrue(real["privateKey"].startswith("key"))
            self.assertEqual(len(real["shortIds"]), 2)
            self.assertNotIn("from-override", res["_raw"])

    def test_override_keys_discarded_on_update(self):
        with FakePanel() as fake:
            run_module(self.args(fake))
            fake.requests.clear()
            res = run_module(self.args(fake, config=self.override_config()))
            self.assertFalse(res["changed"], res)
            self.assertEqual(self.writes(fake), [])
            self.assertNotIn("from-override", json.dumps(fake.requests))
            self.assertNotIn("from-override", res["_raw"])

    # --- convergence against Panel-side mutations ---

    def test_server_names_comma_list_converges(self):
        cfg = base_config()
        cfg["inbounds"][0]["streamSettings"]["realitySettings"]["serverNames"] = ["a.test,b.test"]
        with FakePanel() as fake:
            run_module(self.args(fake, config=cfg, reality_inbounds=[{"tag": TAG}]))
            self.assertEqual(self.stored_real(fake)["serverNames"], ["a.test", "b.test"])
            fake.requests.clear()
            res = run_module(self.args(fake, config=cfg, reality_inbounds=[{"tag": TAG}]))
            self.assertFalse(res["changed"], res)
            self.assertEqual(self.writes(fake), [])

    def complex_config(self):
        cfg = base_config()
        first = cfg["inbounds"][0]
        first["settings"]["clients"] = [{"id": "00000000-0000-0000-0000-000000000001"}]
        first["streamSettings"]["realitySettings"]["serverNames"] = ["a.test,b.test", "a.test"]
        second = copy.deepcopy(first)
        second["tag"] = "vless-reality-second"
        second["port"] = 8443
        cfg["inbounds"].append(second)
        return cfg

    def test_second_apply_of_complex_config_is_a_noop(self):
        entries = [{"tag": TAG}, {"tag": "vless-reality-second"}]
        with FakePanel() as fake:
            seed = base_config(log={"loglevel": "debug"})
            seed["inbounds"][0]["streamSettings"]["realitySettings"]["privateKey"] = "stored-key-value"
            seed["inbounds"][0]["streamSettings"]["realitySettings"]["shortIds"] = ["0123456789abcdef"]
            fake.seed_profile("node-1", seed)
            first = run_module(self.args(fake, config=self.complex_config(), reality_inbounds=entries))
            self.assertFalse(first.get("failed"), first)
            self.assertNotIn("warnings", first)
            fake.requests.clear()
            res = run_module(self.args(fake, config=self.complex_config(), reality_inbounds=entries))
            self.assertFalse(res["changed"], res)
            self.assertEqual(self.writes(fake), [])
            self.assertEqual(self.count(fake, "GET", "/api/system/tools/x25519/generate"), 0)

    def converge_after_mutation(self, mutation, config):
        """Seed a profile as the UI would store it, apply a config the Panel will transform on update, converge."""
        with FakePanel() as fake:
            fake.mutations = {mutation}
            seed = base_config(log={"loglevel": "debug"})
            seed["inbounds"][0]["streamSettings"]["realitySettings"]["privateKey"] = "stored-key-value"
            seed["inbounds"][0]["streamSettings"]["realitySettings"]["shortIds"] = ["0123456789abcdef"]
            fake.seed_profile("node-1", seed)
            first = run_module(self.args(fake, config=config(), reality_inbounds=[{"tag": TAG}]))
            self.assertFalse(first.get("failed"), first)
            self.assertTrue(first["changed"])
            self.assertEqual([r["method"] for r in fake.requests if r["method"] == "PATCH"], ["PATCH"])
            self.assertNotIn("warnings", first, "read-back mismatch: apply_panel_mutations lacks %s" % mutation)
            fake.requests.clear()
            second = run_module(self.args(fake, config=config(), reality_inbounds=[{"tag": TAG}]))
            self.assertFalse(second["changed"], second)
            self.assertEqual(self.writes(fake), [])
            return fake

    def test_panel_mutation_clients_cleanup(self):
        def config():
            cfg = base_config()
            cfg["inbounds"][0]["settings"]["clients"] = [{"id": "00000000-0000-0000-0000-000000000001"}]
            return cfg

        fake = self.converge_after_mutation("clients_cleanup", config)
        self.assertEqual(self.stored(fake)["inbounds"][0]["settings"]["clients"], [])

    def test_panel_mutation_clients_cleanup_creates_settings(self):
        def config():
            cfg = base_config()
            del cfg["inbounds"][0]["settings"]
            return cfg

        fake = self.converge_after_mutation("clients_cleanup", config)
        self.assertEqual(self.stored(fake)["inbounds"][0]["settings"], {"clients": []})

    def test_panel_mutation_server_names(self):
        def config():
            cfg = base_config()
            cfg["inbounds"][0]["streamSettings"]["realitySettings"]["serverNames"] = ["a.test, b.test", "b.test"]
            return cfg

        fake = self.converge_after_mutation("server_names", config)
        self.assertEqual(self.stored_real(fake)["serverNames"], ["a.test", "b.test"])

    def test_panel_mutation_sorted_keys(self):
        fake = self.converge_after_mutation("sorted_keys", base_config)
        self.assertEqual(list(self.stored(fake))[0], "log")

    def test_panel_mutation_outbounds_required(self):
        with FakePanel() as fake:
            fake.mutations = {"outbounds_required"}
            fake.seed_profile("node-1", base_config(log={"loglevel": "debug"}))
            cfg = base_config()
            del cfg["outbounds"]
            res = run_module(self.args(fake, config=cfg, reality_inbounds=[]))
            self.assertTrue(res.get("failed"))
            self.assertIn("outbounds", res["msg"])
            self.assertEqual(self.writes(fake), [])

    def test_read_back_mismatch_warns_with_path_and_no_key(self):
        with FakePanel() as fake:
            fake.extra_transform = True
            res = run_module(self.args(fake))
            self.assertFalse(res.get("failed"), res)
            self.assertTrue(res["changed"])
            text = json.dumps(res.get("warnings") or [])
            self.assertIn("inbounds[0].sniffing", text)
            self.assertIn("will PATCH again", text)
            self.assertNotIn(self.stored_real(fake)["privateKey"], res["_raw"])

    # --- enforcement before any write ---

    def test_override_dropping_block_rule_fails(self):
        cfg = base_config()
        cfg["routing"]["rules"] = [{"type": "field", "ip": ["10.0.0.0/8"], "outboundTag": "BLOCK"}]
        with FakePanel() as fake:
            res = run_module(self.args(fake, config=cfg))
            self.assertTrue(res.get("failed"))
            self.assertIn("xvpn_node_profile_override", res["msg"])
            self.assertIn("BLOCK", res["msg"])
            self.assertEqual(self.writes(fake), [])

    def test_override_domain_strategy_asis_fails(self):
        cfg = base_config()
        cfg["routing"]["domainStrategy"] = "AsIs"
        with FakePanel() as fake:
            res = run_module(self.args(fake, config=cfg))
            self.assertTrue(res.get("failed"))
            self.assertIn("domainStrategy", res["msg"])
            self.assertEqual(self.writes(fake), [])

    def test_missing_domain_strategy_fails(self):
        cfg = base_config()
        del cfg["routing"]["domainStrategy"]
        with FakePanel() as fake:
            res = run_module(self.args(fake, config=cfg))
            self.assertTrue(res.get("failed"))
            self.assertIn("domainStrategy", res["msg"])
            self.assertEqual(self.writes(fake), [])

    def test_sniffing_without_route_only_fails(self):
        cfg = base_config()
        cfg["inbounds"][0]["sniffing"] = {"enabled": True, "destOverride": ["http", "tls"]}
        with FakePanel() as fake:
            res = run_module(self.args(fake, config=cfg))
            self.assertTrue(res.get("failed"))
            self.assertIn("routeOnly", res["msg"])
            self.assertEqual(self.writes(fake), [])

    def test_sniffing_with_route_only_passes(self):
        cfg = base_config()
        cfg["inbounds"][0]["sniffing"] = {"enabled": True, "destOverride": ["http", "tls"], "routeOnly": True}
        with FakePanel() as fake:
            res = run_module(self.args(fake, config=cfg))
            self.assertFalse(res.get("failed"), res)

    def test_override_changing_server_names_fails(self):
        cfg = base_config()
        cfg["inbounds"][0]["streamSettings"]["realitySettings"]["serverNames"] = ["evil.test"]
        with FakePanel() as fake:
            res = run_module(self.args(fake, config=cfg))
            self.assertTrue(res.get("failed"))
            self.assertIn("xvpn_node_profile_override", res["msg"])
            self.assertIn("serverNames", res["msg"])
            self.assertEqual(self.writes(fake), [])

    def test_override_changing_target_fails(self):
        cfg = base_config()
        cfg["inbounds"][0]["streamSettings"]["realitySettings"]["target"] = "1.2.3.4:443"
        with FakePanel() as fake:
            res = run_module(self.args(fake, config=cfg))
            self.assertTrue(res.get("failed"))
            self.assertIn("xvpn_node_profile_override", res["msg"])
            self.assertIn("target", res["msg"])
            self.assertEqual(self.writes(fake), [])

    def test_profile_name_rule(self):
        with FakePanel() as fake:
            res = run_module(self.args(fake, name="a.b"))
            self.assertTrue(res.get("failed"))
            self.assertIn("^[A-Za-z0-9_ -]{2,30}$", res["msg"])
            self.assertEqual(fake.requests, [])

    # --- key loss ---

    def test_stored_inbound_without_private_key_fails(self):
        with FakePanel() as fake:
            run_module(self.args(fake))
            fake.strip_private_key = True
            fake.requests.clear()
            res = run_module(self.args(fake))
            self.assertTrue(res.get("failed"))
            self.assertIn("delete the profile in the Panel to re-key", res["msg"])
            self.assertEqual(self.writes(fake), [])

    # --- check mode and absent ---

    def test_check_mode_on_missing_profile(self):
        with FakePanel() as fake:
            res = run_module(self.args(fake), check_mode=True, diff=True)
            self.assertTrue(res["changed"], res)
            self.assertEqual(self.writes(fake), [])
            self.assertEqual(self.count(fake, "GET", "/api/system/tools/x25519/generate"), 0)
            self.assertIn("\"shortIds\": \"<redacted>\"", res["diff"]["after"])

    def test_check_mode_on_drift_sends_nothing(self):
        with FakePanel() as fake:
            run_module(self.args(fake))
            fake.requests.clear()
            res = run_module(self.args(fake, config=base_config(log={"loglevel": "debug"})), check_mode=True)
            self.assertTrue(res["changed"])
            self.assertEqual(self.writes(fake), [])

    # --- WR-05: the pending-apply marker of the node is written before a profile write, never otherwise ---

    def test_apply_pending_marker_is_written_before_the_patch_only(self):
        marker = os.path.join(self.tmp.name, "node-sync", "node-1.pending")
        with FakePanel() as fake:
            run_module(self.args(fake))
            # unchanged profile: no marker
            res = run_module(self.args(fake, apply_pending_file=marker))
            self.assertFalse(res["changed"], res)
            self.assertFalse(os.path.exists(marker))
            # check mode on drift: no marker
            drift = base_config(log={"loglevel": "debug"})
            res = run_module(self.args(fake, config=drift, apply_pending_file=marker), check_mode=True)
            self.assertTrue(res["changed"], res)
            self.assertFalse(os.path.exists(marker))
            # the PATCH is refused by the Panel: the marker already exists (written before the write)
            orig = fake._profiles_request
            seen = []

            def refuse_patch(command, path, body, _orig=orig):
                if command == "PATCH":
                    seen.append(os.path.exists(marker))
                    return 500, {"errorCode": "A061", "message": "Config validation error"}
                return _orig(command, path, body)
            fake._profiles_request = refuse_patch
            res = run_module(self.args(fake, config=drift, apply_pending_file=marker))
            self.assertTrue(res.get("failed"), res)
            self.assertEqual(seen, [True])
            self.assertTrue(os.path.exists(marker))
            fake._profiles_request = orig
            os.remove(marker)
            res = run_module(self.args(fake, config=drift, apply_pending_file=marker))
            self.assertTrue(res["changed"], res)
            self.assertEqual(os.stat(marker).st_mode & 0o777, 0o600)
            self.assertEqual(os.stat(os.path.dirname(marker)).st_mode & 0o777, 0o700)
            self.assertEqual(json.loads(pathlib.Path(marker).read_text())["profile"], "node-1")

    def test_state_absent_deletes_once(self):
        with FakePanel() as fake:
            run_module(self.args(fake))
            fake.requests.clear()
            res = run_module(self.args(fake, state="absent", config=None))
            self.assertTrue(res["changed"], res)
            self.assertEqual([r["method"] for r in self.writes(fake)], ["DELETE"])
            self.assertEqual(fake.resources["config_profiles"], [])

    def test_state_absent_on_missing_profile(self):
        with FakePanel() as fake:
            res = run_module(self.args(fake, state="absent", config=None))
            self.assertFalse(res["changed"])
            self.assertEqual(self.writes(fake), [])

    def test_new_inbound_in_existing_profile_generates_only_its_keys(self):
        entries = [{"tag": TAG}, {"tag": "vless-reality-second"}]
        with FakePanel() as fake:
            run_module(self.args(fake, reality_inbounds=[{"tag": TAG}]))
            keys_before = copy.deepcopy(self.stored_real(fake))
            second = copy.deepcopy(base_config()["inbounds"][0])
            second["tag"] = "vless-reality-second"
            second["port"] = 8443
            cfg = base_config()
            cfg["inbounds"].append(second)
            fake.requests.clear()
            res = run_module(self.args(fake, config=cfg, reality_inbounds=entries))
            self.assertTrue(res["changed"], res)
            self.assertEqual(self.count(fake, "GET", "/api/system/tools/x25519/generate"), 1)
            inbounds = self.stored(fake)["inbounds"]
            self.assertEqual(inbounds[0]["streamSettings"]["realitySettings"]["privateKey"], keys_before["privateKey"])
            self.assertNotEqual(inbounds[1]["streamSettings"]["realitySettings"]["privateKey"], keys_before["privateKey"])
            self.assertTrue(re.match(r"^[0-9a-f]{16}$", inbounds[1]["streamSettings"]["realitySettings"]["shortIds"][0]))


    # --- Phase 4: own block, LAN shape, .local-proof dns, DNS-DIRECT pin (LAN-01..03, D-04..D-06) ---

    def own_args(self, fake, cfg, own=None, **extra):
        return self.args(fake, config=cfg, required_own_cidrs=list(own or OWN), **extra)

    def lan_args(self, fake, cfg, upstreams=(UPSTREAM,), own=None, **extra):
        return self.own_args(
            fake,
            cfg,
            own=own,
            required_lan_cidrs=list(LAN),
            required_dns=[{"domains": [DNS_DOMAIN], "servers": [DNS_SERVER]}],
            required_dns_upstreams=list(upstreams),
            **extra
        )

    def assert_refused(self, args_fn, cfg, **kwargs):
        with FakePanel() as fake:
            res = run_module(args_fn(fake, cfg, **kwargs))
            self.assertTrue(res.get("failed"), res)
            self.assertIn("xvpn_node_profile_override", res["msg"])
            self.assertEqual(self.writes(fake), [])

    def assert_accepted(self, args_fn, cfg, **kwargs):
        with FakePanel() as fake:
            res = run_module(args_fn(fake, cfg, **kwargs))
            self.assertFalse(res.get("failed"), res)
            fake.requests.clear()
            again = run_module(args_fn(fake, cfg, **kwargs))
            self.assertFalse(again.get("failed"), again)
            self.assertFalse(again["changed"], again)
            self.assertEqual(self.writes(fake), [])

    def own_refused(self, cfg, **kwargs):
        self.assert_refused(self.own_args, cfg, **kwargs)

    def lan_refused(self, cfg, **kwargs):
        self.assert_refused(self.lan_args, cfg, **kwargs)

    def lan_cfg(self, mutate, **kwargs):
        cfg = lan_config(**kwargs)
        mutate(cfg)
        return cfg

    @staticmethod
    def direct(cfg):
        return [o for o in cfg["outbounds"] if o["tag"] == "DIRECT"][0]["settings"]

    @staticmethod
    def dns_direct(cfg):
        return [o for o in cfg["outbounds"] if o["tag"] == "DNS-DIRECT"][0]["settings"]

    def test_own_rule_create_and_rerun_noop(self):
        self.assert_accepted(self.own_args, own_config())

    def test_own_rule_replaced_by_phase3_rule_fails(self):
        self.own_refused(base_config())

    def test_own_direct_finalrules_without_own_block_fails(self):
        cfg = own_config()
        self.direct(cfg)["finalRules"] = []
        self.own_refused(cfg)

    def test_own_direct_allow_before_own_block_fails(self):
        cfg = own_config()
        self.direct(cfg)["finalRules"] = [{"action": "allow", "ip": ["127.0.0.1/32"]}, {"action": "block", "ip": list(OWN)}]
        self.own_refused(cfg)

    def test_own_direct_allow_after_own_block_passes(self):
        cfg = own_config()
        self.direct(cfg)["finalRules"].append({"action": "allow", "ip": ["127.0.0.1/32"], "port": "18090"})
        self.assert_accepted(self.own_args, cfg)

    def test_own_block_lacking_an_own_cidr_fails(self):
        self.own_refused(own_config(own=OWN[:2]))

    def test_own_mixed_ip_versions_pass_without_type_error(self):
        own = ["127.0.0.0/8", "::1/128", "2001:db8:1::/64", "10.77.0.1/32"]
        self.assert_accepted(self.own_args, own_config(own=own), own=own)

    def test_own_mixed_ip_versions_missing_ipv6_fails(self):
        own = ["127.0.0.0/8", "::1/128", "2001:db8:1::/64", "10.77.0.1/32"]
        self.own_refused(own_config(own=[o for o in own if o != "2001:db8:1::/64"]), own=own)

    def test_lan_profile_create_and_rerun_noop(self):
        self.assert_accepted(self.lan_args, lan_config())

    def test_lan_loopback_resolver_upstream_passes(self):
        self.assert_accepted(self.lan_args, lan_config(upstreams=("127.0.0.53",)), upstreams=("127.0.0.53",))

    def test_lan_ipv6_upstream_passes(self):
        self.assert_accepted(self.lan_args, lan_config(upstreams=("fd00::53",)), upstreams=("fd00::53",))

    def test_lan_ipv6_upstream_wide_allow_fails(self):
        cfg = lan_config(upstreams=("fd00::53",))
        self.dns_direct(cfg)["finalRules"][0]["ip"] = [DNS_SERVER + "/32", "fd00::/64"]
        self.lan_refused(cfg, upstreams=("fd00::53",))

    def test_lan_upstream_inside_own_prefix_passes(self):
        own = OWN + ["fd00::/64"]
        self.assert_accepted(self.lan_args, lan_config(upstreams=("fd00::53",), own=own), upstreams=("fd00::53",), own=own)

    def test_lan_rule_before_own_block_fails(self):
        def mutate(cfg):
            rules = cfg["routing"]["rules"]
            rules[1], rules[2] = rules[2], rules[1]

        self.lan_refused(self.lan_cfg(mutate))

    def test_lan_own_block_lacking_own_cidr_fails(self):
        def mutate(cfg):
            cfg["routing"]["rules"][1]["ip"] = OWN[:2]

        self.lan_refused(self.lan_cfg(mutate))

    def test_lan_rule_after_blocked_block_fails(self):
        def mutate(cfg):
            rules = cfg["routing"]["rules"]
            rules[2], rules[3] = rules[3], rules[2]

        self.lan_refused(self.lan_cfg(mutate))

    def test_lan_rule_removed_fails(self):
        def mutate(cfg):
            del cfg["routing"]["rules"][2]

        self.lan_refused(self.lan_cfg(mutate))

    def test_lan_rule_widened_fails(self):
        def mutate(cfg):
            cfg["routing"]["rules"][2]["ip"] = ["0.0.0.0/0"]

        self.lan_refused(self.lan_cfg(mutate))

    def test_lan_extra_direct_rule_between_lan_and_blocked_fails(self):
        def mutate(cfg):
            cfg["routing"]["rules"].insert(3, {"type": "field", "ip": ["10.99.0.0/16"], "outboundTag": "DIRECT"})

        self.lan_refused(self.lan_cfg(mutate))

    def test_lan_direct_allow_before_own_block_fails(self):
        def mutate(cfg):
            self.direct(cfg)["finalRules"].reverse()

        self.lan_refused(self.lan_cfg(mutate))

    def test_lan_direct_allow_outside_lan_fails(self):
        def mutate(cfg):
            self.direct(cfg)["finalRules"][1]["ip"] = list(LAN) + ["10.99.0.0/16"]

        self.lan_refused(self.lan_cfg(mutate))

    def test_lan_direct_without_domain_strategy_fails(self):
        def mutate(cfg):
            del self.direct(cfg)["domainStrategy"]

        self.lan_refused(self.lan_cfg(mutate))

    def test_lan_direct_asis_domain_strategy_fails(self):
        def mutate(cfg):
            self.direct(cfg)["domainStrategy"] = "AsIs"

        self.lan_refused(self.lan_cfg(mutate))

    def test_lan_direct_useipv4_passes(self):
        def mutate(cfg):
            self.direct(cfg)["domainStrategy"] = "UseIPv4"

        self.assert_accepted(self.lan_args, self.lan_cfg(mutate))

    def test_lan_direct_forceip_passes(self):
        def mutate(cfg):
            self.direct(cfg)["domainStrategy"] = "ForceIP"

        self.assert_accepted(self.lan_args, self.lan_cfg(mutate))

    def test_dns_without_disable_fallback_if_match_fails(self):
        def mutate(cfg):
            del cfg["dns"]["disableFallbackIfMatch"]

        self.lan_refused(self.lan_cfg(mutate))

    def test_inbound_with_dns_tag_fails(self):
        def mutate(cfg):
            cfg["inbounds"].append({"tag": "xvpn-dns", "port": 8444, "protocol": "vless", "settings": {"clients": [], "decryption": "none"}})

        with FakePanel() as fake:
            res = run_module(self.lan_args(fake, self.lan_cfg(mutate)))
            self.assertTrue(res.get("failed"), res)
            self.assertIn("no inbound may carry the dns tag", res["msg"])
            self.assertEqual(self.writes(fake), [])

    def test_dns_localhost_string_fails(self):
        def mutate(cfg):
            cfg["dns"]["servers"].append("localhost")

        self.lan_refused(self.lan_cfg(mutate))

    def test_dns_localhost_object_fails(self):
        def mutate(cfg):
            cfg["dns"]["servers"].append({"address": "localhost", "port": 53})

        self.lan_refused(self.lan_cfg(mutate))

    def test_dns_extra_server_for_managed_domain_fails(self):
        def mutate(cfg):
            cfg["dns"]["servers"].append({"address": "8.8.8.8", "port": 53, "domains": ["domain:corp.test"]})

        self.lan_refused(self.lan_cfg(mutate))

    def test_dns_managed_server_without_skip_fallback_fails(self):
        def mutate(cfg):
            cfg["dns"]["servers"][0]["skipFallback"] = False

        self.lan_refused(self.lan_cfg(mutate))

    def test_dns_server_address_outside_the_dns_set_fails(self):
        def mutate(cfg):
            cfg["dns"]["servers"].append({"address": "10.77.0.9", "port": 53})

        self.lan_refused(self.lan_cfg(mutate))

    def test_dns_server_port_other_than_53_fails(self):
        def mutate(cfg):
            cfg["dns"]["servers"][1]["port"] = 5353

        self.lan_refused(self.lan_cfg(mutate))

    def test_dns_direct_redirect_fails(self):
        def mutate(cfg):
            self.dns_direct(cfg)["redirect"] = "10.77.0.1:22"

        self.lan_refused(self.lan_cfg(mutate))

    def test_dns_direct_allow_with_non_dns_ip_fails(self):
        def mutate(cfg):
            self.dns_direct(cfg)["finalRules"][0]["ip"].append("10.77.0.1/32")

        self.lan_refused(self.lan_cfg(mutate))

    def test_dns_direct_allow_port_22_fails(self):
        def mutate(cfg):
            self.dns_direct(cfg)["finalRules"][0]["port"] = "22"

        self.lan_refused(self.lan_cfg(mutate))

    def test_dns_direct_allow_port_range_fails(self):
        def mutate(cfg):
            self.dns_direct(cfg)["finalRules"][0]["port"] = "1-65535"

        self.lan_refused(self.lan_cfg(mutate))

    def test_dns_direct_without_block_all_fails(self):
        def mutate(cfg):
            del self.dns_direct(cfg)["finalRules"][1]

        self.lan_refused(self.lan_cfg(mutate))

    def test_client_rule_targeting_dns_direct_fails(self):
        def mutate(cfg):
            cfg["routing"]["rules"].insert(3, {"type": "field", "ip": ["10.77.0.2/32"], "outboundTag": "DNS-DIRECT"})

        self.lan_refused(self.lan_cfg(mutate))

    def test_dns_tag_rule_with_ip_matcher_fails(self):
        def mutate(cfg):
            cfg["routing"]["rules"][0]["ip"] = ["10.77.0.2/32"]

        self.lan_refused(self.lan_cfg(mutate))

    def test_lan_cidrs_without_own_cidrs_fails(self):
        with FakePanel() as fake:
            res = run_module(self.args(fake, config=lan_config(), required_lan_cidrs=list(LAN)))
            self.assertTrue(res.get("failed"), res)
            self.assertEqual(self.writes(fake), [])

    def test_unparseable_required_cidr_fails_before_any_request(self):
        for field in ("required_own_cidrs", "required_lan_cidrs"):
            with FakePanel() as fake:
                extra = {"required_own_cidrs": list(OWN), field: ["10.0.0.0/33"]}
                res = run_module(self.args(fake, config=lan_config(), **extra))
                self.assertTrue(res.get("failed"), res)
                self.assertIn("10.0.0.0/33", res["msg"])
                self.assertEqual(fake.requests, [])


    # --- no LAN DNS: the profile carries no DNS path (04-SECURITY auditor observation 1, LAN-03, D-04) ---

    @staticmethod
    def dns_inbound():
        return {"tag": "xvpn-dns", "port": 8444, "protocol": "vless", "settings": {"clients": [], "decryption": "none"}}

    @staticmethod
    def dns_direct_outbound():
        return {"tag": "DNS-DIRECT", "protocol": "freedom", "settings": {}}

    def nodns_bypass_config(self, cfg=None):
        cfg = cfg if cfg is not None else own_config()
        cfg["inbounds"].append(self.dns_inbound())
        cfg["routing"]["rules"].insert(0, {"type": "field", "inboundTag": ["xvpn-dns"], "outboundTag": "DNS-DIRECT"})
        cfg["outbounds"].append(self.dns_direct_outbound())
        return cfg

    def test_nodns_auditor_bypass_fails(self):
        self.own_refused(self.nodns_bypass_config())

    def lan_nodns_args(self, fake, cfg, **extra):
        return self.own_args(fake, cfg, required_lan_cidrs=list(LAN), **extra)

    def test_nodns_inbound_with_dns_tag_fails(self):
        cfg = own_config()
        cfg["inbounds"].append(self.dns_inbound())
        self.own_refused(cfg)

    def test_nodns_rule_matching_dns_tag_fails(self):
        cfg = own_config()
        cfg["routing"]["rules"].append({"type": "field", "inboundTag": ["other", "xvpn-dns"], "outboundTag": "DIRECT"})
        self.own_refused(cfg)

    def test_nodns_rule_matching_dns_tag_string_fails(self):
        cfg = own_config()
        cfg["routing"]["rules"].append({"type": "field", "inboundTag": "xvpn-dns", "outboundTag": "DIRECT"})
        self.own_refused(cfg)

    def test_nodns_rule_targeting_dns_direct_fails(self):
        cfg = own_config()
        cfg["routing"]["rules"].append({"type": "field", "ip": ["10.77.0.2/32"], "outboundTag": "DNS-DIRECT"})
        self.own_refused(cfg)

    def test_nodns_dns_direct_outbound_fails(self):
        cfg = own_config()
        cfg["outbounds"].append(self.dns_direct_outbound())
        self.own_refused(cfg)

    def test_nodns_lan_without_dns_bypass_fails(self):
        self.assert_refused(self.lan_nodns_args, self.nodns_bypass_config(lan_nodns_config()))

    def test_nodns_phase3_profile_with_dns_inbound_fails(self):
        cfg = base_config()
        cfg["inbounds"].append(self.dns_inbound())
        self.assert_refused(self.args_cfg, cfg)

    def args_cfg(self, fake, cfg):
        return self.args(fake, config=cfg)

    def test_nodns_golden_nolan_profile_passes(self):
        with open(ROOT / "scripts" / "selfsteal" / "profile-nolan.golden.json") as handle:
            cfg = json.load(handle)
        kwargs = {
            "reality_inbounds": [{"tag": "vless-reality-gate", "target": "127.0.0.1:8443", "server_names": ["node.test"]}],
            "required_block_cidrs": cfg["routing"]["rules"][1]["ip"],
            "required_own_cidrs": cfg["routing"]["rules"][0]["ip"],
        }
        with FakePanel() as fake:
            res = run_module(self.args(fake, config=cfg, **kwargs))
            self.assertFalse(res.get("failed"), res)
            fake.requests.clear()
            again = run_module(self.args(fake, config=cfg, **kwargs))
            self.assertFalse(again.get("failed"), again)
            self.assertFalse(again["changed"], again)
            self.assertEqual(self.writes(fake), [])

    def test_nodns_lan_without_dns_passes(self):
        self.assert_accepted(self.lan_nodns_args, lan_nodns_config())


SQUAD_USERS = {"lan-a": [10, 9]}


def squads_config(squads=None):
    """The squads shape of the template: own BLOCK, squad rules, blocked BLOCK, plain DIRECT [block own], DIRECT-<tag>."""
    from ansible_collections.xvpn.remnawave.plugins.module_utils import lan_rules

    declared = squads or {"lan-a": ["10.77.0.0/24"]}
    blocks = lan_rules.build_squad_blocks(lan_rules.normalize_squads(declared), list(OWN))
    cfg = own_config()
    cfg["routing"]["rules"][1:1] = copy.deepcopy(blocks["rules"])
    cfg["outbounds"].extend(copy.deepcopy(blocks["outbounds"]))
    return cfg


def squad_rule(cfg, tag="xvpn-lan:lan-a"):
    return next(r for r in cfg["routing"]["rules"] if r.get("ruleTag") == tag)


def squad_outbound(cfg, tag="DIRECT-lan-a"):
    return next(o for o in cfg["outbounds"] if o["tag"] == tag)


class LanSquadsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.token_file = os.path.join(self.tmp.name, "tok")
        with open(self.token_file, "w") as handle:
            handle.write(secrets.token_hex(16) + "\n")

    def args(self, fake, cfg=None, **extra):
        out = {
            "api_url": fake.url,
            "api_token_file": self.token_file,
            "name": "node-1",
            "config": cfg if cfg is not None else squads_config(),
            "reality_inbounds": managed(),
            "required_block_cidrs": list(BLOCK),
            "required_own_cidrs": list(OWN),
            "lan_squads": {"lan-a": ["10.77.0.0/24"]},
            "lan_squad_users": dict(SQUAD_USERS),
        }
        out.update(extra)
        return out

    def patches(self, fake):
        return [r for r in fake.requests if r["method"] == "PATCH"]

    def refused(self, cfg=None, text=None, **extra):
        with FakePanel() as fake:
            res = run_module(self.args(fake, cfg, **extra))
            self.assertTrue(res.get("failed"), res)
            if text:
                self.assertIn(text, res["msg"])
            self.assertEqual([r for r in fake.requests if r["method"] in ("POST", "PATCH")], [])
            return res

    # --- tracer ---

    def test_tracer_squads_patch_then_noop(self):
        with FakePanel() as fake:
            first = run_module(self.args(fake))
            self.assertFalse(first.get("failed"), first)
            self.assertTrue(first["changed"])
            stored = fake.resources["config_profiles"][0]["config"]
            self.assertEqual(squad_rule(stored)["user"], ["9", "10"])
            fake.requests.clear()
            again = run_module(self.args(fake))
            self.assertFalse(again.get("failed"), again)
            self.assertFalse(again["changed"], again)
            self.assertEqual(self.patches(fake), [])
            fake.requests.clear()
            third = run_module(self.args(fake, lan_squad_users={"lan-a": ["10", "9"]}))
            self.assertFalse(third["changed"], third)
            self.assertEqual(self.patches(fake), [])

    def test_membership_change_patches_once(self):
        with FakePanel() as fake:
            run_module(self.args(fake))
            fake.requests.clear()
            res = run_module(self.args(fake, lan_squad_users={"lan-a": [9, 10, 11]}))
            self.assertTrue(res["changed"], res)
            self.assertEqual(len(self.patches(fake)), 1)
            self.assertEqual(squad_rule(fake.resources["config_profiles"][0]["config"])["user"], ["9", "10", "11"])

    def test_empty_squad_becomes_sentinel(self):
        with FakePanel() as fake:
            res = run_module(self.args(fake, lan_squad_users={"lan-a": []}))
            self.assertFalse(res.get("failed"), res)
            self.assertEqual(squad_rule(fake.resources["config_profiles"][0]["config"])["user"], ["xvpn:noone"])

    # --- mutual exclusion ---

    def test_mutual_exclusion(self):
        res = self.refused(text="xvpn_node_lan_cidrs", required_lan_cidrs=["10.1.0.0/16"])
        self.assertIn("xvpn_node_lan_squads_enabled", res["msg"])

    def test_unsafe_squad_subnets_refused_by_module(self):
        for bad in ("169.254.169.0/24", "8.8.8.0/24", "127.0.0.0/24", "fd00::/64"):
            with self.subTest(bad=bad):
                res = self.refused(text="xvpn_lan_squads", lan_squads={"lan-a": [bad]})
                self.assertIn("lan-a", res["msg"])

    def test_squads_need_own(self):
        self.refused(text="required_own_cidrs", required_own_cidrs=[])

    def test_squads_need_block_cidrs_explicit_error(self):
        res = self.refused(text="non-empty required_block_cidrs", required_block_cidrs=[])
        self.assertNotIn("not inside a private or reserved range", res["msg"])

    def test_squads_with_both_empty_report_the_requirement_first(self):
        res = self.refused(text="non-empty required_block_cidrs", required_block_cidrs=[], required_own_cidrs=[])
        self.assertNotIn("not inside a private or reserved range", res["msg"])

    # --- enforce refusals ---

    def test_own_block_not_first(self):
        cfg = squads_config()
        rules = cfg["routing"]["rules"]
        rules[0], rules[1] = rules[1], rules[0]
        self.refused(cfg, "first client routing rule")

    def test_squad_rule_removed(self):
        cfg = squads_config()
        cfg["routing"]["rules"] = [r for r in cfg["routing"]["rules"] if r.get("ruleTag") != "xvpn-lan:lan-a"]
        self.refused(cfg, "xvpn_node_profile_override")

    def test_squad_rules_reordered(self):
        cfg = squads_config({"lan-a": ["10.77.0.0/24", {"cidr": "10.78.0.0/24", "ports": "22"}]})
        rules = cfg["routing"]["rules"]
        rules[1], rules[2] = rules[2], rules[1]
        self.refused(
            cfg,
            "xvpn_node_profile_override",
            lan_squads={"lan-a": ["10.77.0.0/24", {"cidr": "10.78.0.0/24", "ports": "22"}]},
        )

    def test_squad_rule_extra_key(self):
        cfg = squads_config()
        squad_rule(cfg)["domain"] = ["geosite:google"]
        self.refused(cfg, "extending the LAN squad rules is not supported in squads mode")

    def test_squads_rule_extension_refused(self):
        cfg = squads_config()
        squad_rule(cfg)["network"] = "tcp"
        self.refused(cfg, "extending the LAN squad rules is not supported in squads mode")

    def test_squad_rule_ip_widened(self):
        cfg = squads_config()
        squad_rule(cfg)["ip"] = ["10.0.0.0/8"]
        self.refused(cfg, "differs from the declaration")

    def test_squad_rule_port_dropped(self):
        decl = {"lan-a": [{"cidr": "10.77.0.0/24", "ports": "22"}]}
        cfg = squads_config(decl)
        del squad_rule(cfg)["port"]
        self.refused(cfg, "differs from the declaration", lan_squads=decl)

    def test_override_user_empty_is_reinjected_not_empty(self):
        cfg = squads_config()
        squad_rule(cfg)["user"] = []
        with FakePanel() as fake:
            res = run_module(self.args(fake, cfg))
            self.assertFalse(res.get("failed"), res)
            self.assertEqual(squad_rule(fake.resources["config_profiles"][0]["config"])["user"], ["9", "10"])

    def test_duplicate_rule_tag(self):
        cfg = squads_config()
        cfg["routing"]["rules"].insert(2, copy.deepcopy(squad_rule(cfg)))
        self.refused(cfg, "xvpn_node_profile_override")

    def test_extra_direct_outbound(self):
        cfg = squads_config()
        cfg["outbounds"].append({"tag": "DIRECT-x", "protocol": "freedom", "settings": {}})
        self.refused(cfg, "DIRECT-x")

    def test_squad_outbound_without_useip(self):
        cfg = squads_config()
        squad_outbound(cfg)["settings"]["domainStrategy"] = "AsIs"
        self.refused(cfg, "UseIP")

    def test_squad_outbound_extra_allow(self):
        cfg = squads_config()
        squad_outbound(cfg)["settings"]["finalRules"].append({"action": "allow", "ip": ["10.0.0.0/8"]})
        self.refused(cfg, "differs from the declaration")

    def test_plain_direct_with_allow(self):
        cfg = squads_config()
        cfg["outbounds"][0]["settings"]["finalRules"].append({"action": "allow", "ip": ["10.77.0.0/24"]})
        self.refused(cfg, "per-squad DIRECT")

    # --- CR-01 ---

    def test_squads_cr01_domain_strategy(self):
        cfg = squads_config()
        cfg["routing"]["domainStrategy"] = "AsIs"
        res = self.refused(cfg, "domainStrategy")
        self.assertIn("IPIfNonMatch", res["msg"])

    def test_squads_cr01_route_only(self):
        cfg = squads_config()
        cfg["inbounds"][0]["sniffing"] = {"enabled": True, "destOverride": ["http", "tls"]}
        self.refused(cfg, "routeOnly")

    # --- DNS and ceiling ---

    def dns_args(self, server):
        cfg = squads_config()
        own = list(OWN)
        cfg["outbounds"].insert(
            1,
            {
                "tag": "DNS-DIRECT",
                "protocol": "freedom",
                "settings": {
                    "finalRules": [
                        {
                            "action": "allow",
                            "network": "tcp,udp",
                            "port": "53",
                            "ip": [_host(server), _host(UPSTREAM)],
                        },
                        {"action": "block", "ip": ["0.0.0.0/0", "::/0"]},
                    ]
                },
            },
        )
        cfg["routing"]["rules"].insert(0, {"type": "field", "inboundTag": ["xvpn-dns"], "outboundTag": "DNS-DIRECT"})
        cfg["dns"] = {
            "tag": "xvpn-dns",
            "disableFallbackIfMatch": True,
            "servers": [
                {"address": server, "port": 53, "domains": ["domain:" + DNS_DOMAIN], "skipFallback": True},
                {"address": UPSTREAM, "port": 53},
            ],
        }
        self.assertTrue(own)
        return cfg, {
            "required_dns": [{"domains": [DNS_DOMAIN], "servers": [server]}],
            "required_dns_upstreams": [UPSTREAM],
        }

    def test_dns_union_inside_ok(self):
        cfg, extra = self.dns_args("10.77.0.53")
        with FakePanel() as fake:
            res = run_module(self.args(fake, cfg, **extra))
            self.assertFalse(res.get("failed"), res)

    def test_dns_union_outside_refused(self):
        cfg, extra = self.dns_args("10.99.0.53")
        self.refused(cfg, "xvpn_node_lan_dns", **extra)

    def test_ceiling_warning(self):
        with FakePanel() as fake:
            res = run_module(self.args(fake, lan_squad_users={"lan-a": list(range(1, 1002))}))
            self.assertFalse(res.get("failed"), res)
            self.assertIn("1000", json.dumps(res.get("warnings") or []))

    def test_no_warning_below_ceiling(self):
        with FakePanel() as fake:
            res = run_module(self.args(fake))
            self.assertNotIn("1000", json.dumps(res.get("warnings") or []))

    def test_v1_args_unchanged_without_squads(self):
        with FakePanel() as fake:
            res = run_module(self.args(fake, own_config(), lan_squads={}, lan_squad_users={}))
            self.assertFalse(res.get("failed"), res)


if __name__ == "__main__":
    unittest.main()
