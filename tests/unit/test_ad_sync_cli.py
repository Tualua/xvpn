# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""CLI, exit codes, explain and the leak canary sweep of the AD sync (plan 08-07)."""
import io
import json
import os
import pathlib
import secrets
import subprocess
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "files"))

from tests.unit.fake_ldap import (  # noqa: E402
    FakeControl, FakeDirectory, FakeLdapModule, filetime, group_entry, user_entry,
)
from tests.unit.fake_panel import FakePanel  # noqa: E402
from tests.unit.test_ad_sync_runner import (  # noqa: E402
    BASE, DAY, HQ_DN, LAB_DN, NOW, VPN_DN, Env, guid, make_config, owned, udn, writes,
)
from xvpn_ad_sync import cli, config, directory, report  # noqa: E402
from xvpn_ad_sync.model import SyncAbort  # noqa: E402

N_DN = "CN=Nested,OU=Groups," + BASE


def gets_only(fake):
    return [r for r in fake.requests if r["method"] != "GET"] == []


class CliEnv(Env):
    """Env with a config file on disk and random secret canaries (generated at runtime, never literals)."""

    def setUp(self):
        Env.setUp(self)
        self.token = "tok-" + secrets.token_hex(12)
        self.password = "pw-" + secrets.token_hex(12)
        self.short = secrets.token_hex(10)
        self.key = "key-" + secrets.token_hex(12)
        with open(self.token_file, "w") as handle:
            handle.write(self.token + "\n")
        with open(self.pw_file, "w") as handle:
            handle.write(self.password + "\n")

    def canaries(self):
        return (self.token, self.password, self.short, "https://sub.example.test/" + self.short, self.key)

    def cfgfile(self, fake, apply=None, days=30, lan=True, vpn_squads=("vpn-all",), name="cfg.json"):
        data = {
            "ldap": {"uri": "ldaps://dc.corp.example", "ca_file": "/etc/ca.pem", "bind_dn": "CN=svc," + BASE,
                     "bind_password_file": self.pw_file, "base_dn": BASE},
            "panel": {"url": fake.url, "token_file": self.token_file},
            "vpn_groups": {VPN_DN: list(vpn_squads)},
            "delete_after_days": days,
        }
        if apply is not None:
            data["apply"] = apply
        if lan:
            data["squad_groups"] = {HQ_DN: ["lan-hq"], LAB_DN: ["lan-lab"]}
        path = os.path.join(self.tmp.name, name)
        with open(path, "w") as handle:
            json.dump(data, handle)
        return path

    def ldap_factory(self, ad, **switches):
        """A real LdapDirectory over the python-ldap shaped fakes; it reads the bind password from its secret file."""
        def factory(cfg):
            module = FakeLdapModule(ad.entries, **switches)
            src = directory.LdapDirectory(cfg, config.read_secret(cfg.bind_password_file), ldap_module=module,
                                          control_class=FakeControl)
            src.connect()
            return src
        return factory

    def call(self, argv, ad=None, fake=None, now=NOW, source_factory=None, client_factory=None):
        out, err = io.StringIO(), io.StringIO()
        if source_factory is None and ad is not None:
            source_factory = lambda cfg: ad  # noqa: E731
        if client_factory is None and fake is not None:
            client_factory = lambda cfg: self.client(fake)  # noqa: E731
        code = cli.main(argv, source_factory=source_factory, client_factory=client_factory, now=now, stdout=out, stderr=err)
        return code, out.getvalue(), err.getvalue()

    def nested_ad(self, sam="p.petrov", n=1):
        entries = {
            udn(sam): user_entry(sam, guid(n)),
            VPN_DN: group_entry([udn(sam)]),
            N_DN: group_entry([udn(sam)]),
            HQ_DN: group_entry([N_DN]),
            LAB_DN: group_entry([]),
        }
        return FakeDirectory(entries)


class ExplainTest(CliEnv):
    def test_tracer_explain(self):
        with FakePanel() as fake:
            self.panel(fake, profiles=False)
            owned(fake, 1, "p_petrov", 1, squads=[self.vpn["uuid"]])
            path = self.cfgfile(fake, apply=True)
            code, out, err = self.call(["explain", "p.petrov", "--config", path], self.nested_ad(), fake)
            self.assertEqual((code, err), (0, ""))
            low = out.casefold()
            self.assertIn("lan-hq", out)
            self.assertIn("vpn-all", out)
            self.assertIn(("%s -> %s -> %s" % (HQ_DN, N_DN, udn("p.petrov"))).casefold(), low)
            self.assertIn("id=1 status=active", low)
            self.assertIn("name=p_petrov", out)
            self.assertIn("update p_petrov (id 1) reason=squads_changed", out)
            self.assertTrue(gets_only(fake))
            self.assertTrue(fake.requests)

    def test_explain_by_panel_username(self):
        with FakePanel() as fake:
            self.panel(fake, profiles=False)
            owned(fake, 1, "p_petrov", 1, squads=[self.vpn["uuid"]])
            path = self.cfgfile(fake)
            _, first, _ = self.call(["explain", "p.petrov", "--config", path], self.nested_ad(), fake)
            code, second, _ = self.call(["explain", "P_Petrov", "--config", path], self.nested_ad(), fake)
            self.assertEqual(code, 0)
            self.assertEqual(first, second)
            self.assertIn("Panel username: p_petrov", second)

    def test_explain_not_found(self):
        with FakePanel() as fake:
            self.panel(fake, profiles=False)
            path = self.cfgfile(fake)
            code, out, err = self.call(["explain", "nobody", "--config", path], self.nested_ad(), fake)
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(out, "not found: nobody (not returned by the AD read, no Panel user)\n")
            code, out, _ = self.call(["explain", "nobody", "--config", path, "--json"], self.nested_ad(), fake)
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out), {"user": "nobody", "found": False, "decisions": []})
            self.assertTrue(gets_only(fake))

    def test_explain_user_outside_groups(self):
        with FakePanel() as fake:
            self.panel(fake, profiles=False)
            ad = self.ad([("a.member", 1), ("o.utside", 2)], vpn=["a.member"])
            path = self.cfgfile(fake)
            code, out, _ = self.call(["explain", "o.utside", "--config", path], ad, fake)
            self.assertEqual(code, 0)
            self.assertIn("outside configured groups, no action", out)
            self.assertNotIn("not found", out)
            self.assertIn("next run would: no action", out)
            code, out, _ = self.call(["explain", "o.utside", "--config", path, "--json"], ad, fake)
            data = json.loads(out)
            self.assertTrue(data["found"])
            self.assertEqual(data["decisions"][0]["state"], "outside configured groups, no action")
            self.assertEqual(data["decisions"][0]["actions"], [])
            self.assertTrue(gets_only(fake))

    def test_explain_ad_user_without_record(self):
        far = filetime(NOW - 5 * DAY)
        cases = [
            ("name_invalid", "ab", [("ab", 1)], dict(vpn=["ab"]), None),
            ("name_collision", "a.b", [("a.b", 1), ("a_b", 2)], dict(vpn=["a.b", "a_b"]), None),
            ("lan_only", "l.only", [("l.only", 1), ("v.user", 2)], dict(vpn=["v.user"], hq=["l.only"]), None),
            ("conflict", "x.user", [("x.user", 1)], dict(vpn=["x.user"]), (7, "x_user")),
            ("skipped_expired", "e.xpired", [("e.xpired", 1, {"expires": far})], dict(vpn=["e.xpired"]), None),
            ("in_vpn_group", "n.ew", [("n.ew", 1)], dict(vpn=["n.ew"]), None),
        ]
        for expect, sam, users, groups, held in cases:
            with self.subTest(case=expect):
                with FakePanel() as fake:
                    self.panel(fake, profiles=False)
                    if held:
                        fake.seed_user(held[0], held[1])
                    path = self.cfgfile(fake, apply=True)
                    code, out, err = self.call(["explain", sam, "--config", path], self.ad(users, **groups), fake)
                    self.assertEqual((code, err), (0, ""))
                    self.assertIn(expect, out)
                    self.assertNotIn("not found", out)
                    if expect == "in_vpn_group":
                        self.assertIn("create n_ew reason=in_vpn_group", out)
                    self.assertTrue(gets_only(fake))

    def test_explain_conflict(self):
        with FakePanel() as fake:
            self.panel(fake, profiles=False)
            fake.seed_user(5, "p_petrov")
            path = self.cfgfile(fake, apply=True)
            code, out, _ = self.call(["explain", "p.petrov", "--config", path], self.nested_ad(), fake)
            self.assertEqual(code, 0)
            self.assertIn("conflict: name held by Panel user id 5", out)
            self.assertTrue(gets_only(fake))

    def test_explain_panel_renamed(self):
        with FakePanel() as fake:
            self.panel(fake, profiles=False)
            owned(fake, 1, "petr_vip", 1, squads=[self.vpn["uuid"]], marker_name="p_petrov")
            ad = self.ad([("p.petrov", 1)], vpn=["p.petrov"])
            path = self.cfgfile(fake, apply=True)
            for who in ("p.petrov", "petr_vip"):
                with self.subTest(who=who):
                    code, out, _ = self.call(["explain", who, "--config", path], ad, fake)
                    self.assertEqual(code, 0)
                    self.assertIn("name=p_petrov", out)
                    self.assertIn("Panel username: petr_vip", out)
                    self.assertIn("panel_renamed", out)
                    self.assertIn("next run would: no action", out)
            self.assertTrue(gets_only(fake))


class RunTest(CliEnv):
    def new_users(self, fake):
        self.panel(fake)
        return self.ad([("a.first", 1), ("b.second", 2)], vpn=["a.first", "b.second"], hq=["a.first"])

    def test_run_default_dry_run(self):
        with FakePanel() as fake:
            ad = self.new_users(fake)
            code, out, err = self.call(["run", "--config", self.cfgfile(fake)], ad, fake)
            self.assertEqual((code, err), (0, ""))
            self.assertTrue(out.startswith("mode: dry-run\n"))
            self.assertIn("[planned] create a_first", out)
            self.assertTrue(gets_only(fake))

    def test_run_apply_json(self):
        with FakePanel() as fake:
            ad = self.new_users(fake)
            code, out, err = self.call(["run", "--config", self.cfgfile(fake, apply=True), "--json"], ad, fake)
            self.assertEqual((code, err), (0, ""))
            data = json.loads(out)
            self.assertEqual(data["mode"], "apply")
            self.assertEqual(data["exit_class"], "ok")
            self.assertEqual(sorted(data["counters"]), sorted((
                "created", "renamed", "disabled", "enabled", "deleted", "squads_changed", "expire_changed",
                "profiles_patched", "conflicts", "errors")))
            self.assertEqual(data["counters"]["created"], 2)
            self.assertEqual([a["status"] for a in data["actions"]], ["done", "done"])
            self.assertEqual([a["username"] for a in data["actions"]], ["a_first", "b_second"])
            self.assertEqual(len(data["profiles"]), 2)
            self.assertTrue(all(isinstance(v, int) for p in data["profiles"] for v in p["added"].values()))
            self.assertEqual(len([r for r in writes(fake) if r["path"] == "/api/users"]), 2)

    def test_dry_run_flag_wins(self):
        with FakePanel() as fake:
            ad = self.new_users(fake)
            code, out, _ = self.call(["run", "--config", self.cfgfile(fake, apply=True), "--dry-run"], ad, fake)
            self.assertEqual(code, 0)
            self.assertTrue(out.startswith("mode: dry-run\n"))
            self.assertTrue(gets_only(fake))

    def test_no_force_flag(self):
        with FakePanel() as fake:
            path = self.cfgfile(fake)
            for flag in ("--apply", "--force", "--no-dry-run", "--write"):
                with self.subTest(flag=flag):
                    code, out, err = self.call(["run", "--config", path, flag], FakeDirectory({}), fake)
                    self.assertEqual(code, 2)
                    self.assertEqual(out, "")
                    self.assertIn("usage:", err)
            self.assertEqual(fake.requests, [])

    def test_exit_codes(self):
        with FakePanel() as fake:
            ad = self.new_users(fake)
            bad = os.path.join(self.tmp.name, "bad.json")
            with open(bad, "w") as handle:
                handle.write('{"ldap": {}}')
            code, out, err = self.call(["run", "--config", bad], ad, fake)
            self.assertEqual((code, out), (2, ""))
            self.assertIn("config:", err)
            code, out, err = self.call(["run", "--config", os.path.join(self.tmp.name, "missing.json")], ad, fake)
            self.assertEqual(code, 2)
            code, out, err = self.call(["run", "--config", self.cfgfile(fake, apply=True)], self.empty_vpn_ad(), fake)
            self.assertEqual(code, 3)
            self.assertEqual(len(err.splitlines()), 1)
            self.assertTrue(err.startswith("abort (ad): "))
            self.assertEqual(out, "")
            code, _, err = self.call(["run", "--config", self.cfgfile(fake, vpn_squads=("nope",), name="nope.json")], ad, fake)
            self.assertEqual(code, 3)
            self.assertTrue(err.startswith("abort (panel): "))
            self.assertEqual(len(err.splitlines()), 1)
            self.assertEqual(writes(fake), [])
        with FakePanel() as fake:
            ad = self.new_users(fake)
            fake.fail_on("POST", "/api/users", 400)
            code, out, _ = self.call(["run", "--config", self.cfgfile(fake, apply=True)], ad, fake)
            self.assertEqual(code, 4)
            self.assertIn("mode: apply", out)
        with FakePanel() as fake:
            self.panel(fake)
            path = self.cfgfile(fake)

            def boom(cfg):
                raise RuntimeError("boom " + self.password)

            code, out, err = self.call(["run", "--config", path], fake=fake, source_factory=boom)
            self.assertEqual((code, out), (1, ""))
            self.assertEqual(err, "unexpected error: RuntimeError\n")
            with mock.patch.dict(os.environ, {"XVPN_AD_SYNC_DEBUG": "1"}):
                code, _, err = self.call(["run", "--config", path], fake=fake, source_factory=boom)
            self.assertEqual(code, 1)
            self.assertIn("Traceback", err)

    def empty_vpn_ad(self):
        return self.ad([("a.first", 1)], vpn=[])

    def test_abort_json(self):
        with FakePanel() as fake:
            self.panel(fake)
            cases = (
                ("ad", self.cfgfile(fake, apply=True), self.empty_vpn_ad()),
                ("panel", self.cfgfile(fake, apply=True, vpn_squads=("nope",), name="nope.json"),
                 self.ad([("a.first", 1)], vpn=["a.first"])),
            )
            for stage, path, ad in cases:
                with self.subTest(stage=stage):
                    code, out, err = self.call(["run", "--config", path, "--json"], ad, fake)
                    self.assertEqual(code, 3)
                    data = json.loads(out)
                    self.assertEqual((data["exit_class"], data["stage"], data["mode"]), ("abort", stage, "apply"))
                    self.assertTrue(data["message"])
                    self.assertEqual(sorted(data["counters"]), sorted(runner_counter_keys()))
                    self.assertTrue(all(v == 0 for v in data["counters"].values()))
                    for key in ("actions", "findings", "profiles", "warnings"):
                        self.assertEqual(data[key], [])
                    self.assertEqual(len(err.splitlines()), 1)
                    self.assertIn(stage, err)
                    code, out, err = self.call(["run", "--config", path], ad, fake)
                    self.assertEqual((code, out), (3, ""))
            self.assertTrue(gets_only(fake))

    def test_abort_mode(self):
        with FakePanel() as fake:
            self.panel(fake)
            ad = self.empty_vpn_ad()
            expected = (
                (["run", "--json"], True, "apply"),
                (["run", "--json", "--dry-run"], True, "dry-run"),
                (["run", "--json"], None, "dry-run"),
                (["run", "--json"], False, "dry-run"),
            )
            for argv, apply, mode in expected:
                with self.subTest(argv=argv, apply=apply):
                    path = self.cfgfile(fake, apply=apply)
                    _, out, _ = self.call(argv + ["--config", path], ad, fake)
                    self.assertEqual(json.loads(out)["mode"], mode)
            _, out, _ = self.call(["explain", "a.first", "--json", "--config", self.cfgfile(fake, apply=True)], ad, fake)
            self.assertEqual(json.loads(out)["mode"], "dry-run")
        self.assertEqual(json.loads(report.render_abort("ad", "x"))["mode"], "dry-run")

    def test_escape_control_chars(self):
        self.assertEqual(report.escape("a\x1b[31m\nb​c"), "a\\x1b[31m\\x0ab\\u200bc")
        with FakePanel() as fake:
            self.panel(fake)
            sam = "e\x1b[31m.\nx"
            ad = self.ad([(sam, 1), ("a.first", 2)], vpn=[sam, "a.first"])
            code, out, _ = self.call(["run", "--config", self.cfgfile(fake)], ad, fake)
            self.assertEqual(code, 0)
            self.assertIn("name_invalid", out)
            self.assertIn("\\x1b[31m", out)
            self.assertIn("\\x0a", out)
            self.assertNotIn("\x1b", out)
            self.assertEqual(len(out.splitlines()), out.count("\n"))
            code, out, _ = self.call(["explain", sam, "--config", self.cfgfile(fake)], ad, fake)
            self.assertNotIn("\x1b", out)
            self.assertIn("\\x1b", out)

    def test_fatal_stop_warning_reported(self):
        for as_json in (False, True):
            with self.subTest(json=as_json), FakePanel() as fake:
                ad = self.new_users(fake)
                fake.fail_on("POST", "/api/users", 401)
                argv = ["run", "--config", self.cfgfile(fake, apply=True)] + (["--json"] if as_json else [])
                code, out, _ = self.call(argv, ad, fake)
                self.assertEqual(code, 4)
                if as_json:
                    self.assertTrue(any("profiles were not updated" in w for w in json.loads(out)["warnings"]))
                else:
                    self.assertIn("profiles were not updated because of a fatal stop", out)

    def test_leak_canaries(self):
        def fresh(fake):
            self.panel(fake, profiles=False)
            for name, extra in (("P1", {"lan-hq": ["10.1.0.0/16"]}), ("P2", {"lan-hq": ["10.1.0.0/16"], "lan-lab": ["10.2.0.0/16"]})):
                conf = make_config(extra)
                conf["inbounds"][0]["streamSettings"]["realitySettings"]["privateKey"] = self.key
                fake.seed_profile(name, conf)
            fake.seed_user(40, "someone_else", short_uuid=self.short)
            owned(fake, 41, "gone_one", 41, squads=[self.vpn["uuid"]], expire_at="2099-12-31T00:00:00.000Z")
            return self.ad([("a.first", 1), ("b.second", 2)], vpn=["a.first", "b.second"], hq=["a.first"])

        runs = (
            (["run"], True), (["run", "--json"], True), (["run", "--dry-run"], True), (["run", "--json", "--dry-run"], False),
            (["explain", "a.first"], True), (["explain", "someone_else", "--json"], False), (["explain", "gone_one"], False),
        )
        for argv, apply in runs:
            with self.subTest(argv=argv), FakePanel() as fake:
                ad = fresh(fake)
                path = self.cfgfile(fake, apply=apply)
                code, out, err = self.call(argv + ["--config", path], ad, fake, source_factory=self.ldap_factory(ad),
                                           client_factory=cli._default_client)
                self.assertEqual(code, 0, err)
                self.assertTrue(out)
                self.check_clean(out + err)
        with self.subTest(case="abort"), FakePanel() as fake:
            ad = fresh(fake)
            ad.entries[VPN_DN] = group_entry([])
            code, out, err = self.call(["run", "--json", "--config", self.cfgfile(fake, apply=True)], ad, fake,
                                       source_factory=self.ldap_factory(ad), client_factory=cli._default_client)
            self.assertEqual(code, 3)
            self.check_clean(out + err)
        with self.subTest(case="failed write"), FakePanel() as fake:
            ad = fresh(fake)
            fake.fail_on("POST", "/api/users", 400, message="rejected " + self.token)
            code, out, err = self.call(["run", "--config", self.cfgfile(fake, apply=True)], ad, fake,
                                       source_factory=self.ldap_factory(ad), client_factory=cli._default_client)
            self.assertEqual(code, 4)
            self.assertIn("mode: apply", out)
            self.check_clean(out + err)
        with self.subTest(case="ldap bind failure"), FakePanel() as fake:
            ad = fresh(fake)
            module_error = lambda cfg: (_ for _ in ()).throw(SyncAbort("ad", "LDAP error: Can't contact LDAP server"))  # noqa: E731
            code, out, err = self.call(["run", "--config", self.cfgfile(fake, apply=True)], ad, fake,
                                       source_factory=module_error, client_factory=cli._default_client)
            self.assertEqual(code, 3)
            self.check_clean(out + err)
        with self.subTest(case="debug traceback"), FakePanel() as fake:
            ad = fresh(fake)

            def client_factory(cfg):
                token, password = config.read_secret(cfg.panel_token_file), config.read_secret(cfg.bind_password_file)
                client = self.client(fake)

                def broken():
                    raise RuntimeError("unexpected failure %d" % (len(token) + len(password)))
                client.read_squads = broken
                return client

            with mock.patch.dict(os.environ, {"XVPN_AD_SYNC_DEBUG": "1"}):
                code, out, err = self.call(["run", "--config", self.cfgfile(fake, apply=True)], ad, fake,
                                           source_factory=self.ldap_factory(ad), client_factory=client_factory)
            self.assertEqual(code, 1)
            self.assertIn("Traceback", err)
            self.check_clean(out + err)

    def check_clean(self, text):
        for canary in self.canaries():
            self.assertNotIn(canary, text)


def runner_counter_keys():
    from xvpn_ad_sync import runner
    return runner.COUNTER_KEYS


class SmokeTest(unittest.TestCase):
    def run_module(self, *args):
        env = dict(os.environ, PYTHONPATH=str(ROOT / "files"))
        return subprocess.run([sys.executable, "-m", "xvpn_ad_sync"] + list(args), env=env, capture_output=True,
                              text=True, timeout=60, cwd=str(ROOT))

    def test_help(self):
        proc = self.run_module("--help")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("explain", proc.stdout)

    def test_config_error(self):
        proc = self.run_module("run", "--config", "/nonexistent/xvpn-ad-sync.json")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("config:", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
