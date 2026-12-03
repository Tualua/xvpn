# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import pathlib
import tempfile
import unittest

from scripts import check_examples as ce

ROOT = pathlib.Path(__file__).resolve().parents[2]


def make_tree(all_vars, vault="vault_xvpn_x: \"<from vault>\"\n", extra_ref="x: \"{{ vault_xvpn_x }}\"\n"):
    tmp = tempfile.TemporaryDirectory()
    root = pathlib.Path(tmp.name)
    (root / "roles" / "panel" / "meta").mkdir(parents=True)
    (root / "roles" / "panel" / "meta" / "argument_specs.yml").write_text(
        "---\nargument_specs:\n  main:\n    options:\n      xvpn_panel_domain:\n        type: str\n"
    )
    (root / "playbooks").mkdir()
    (root / "playbooks" / "panel.yml").write_text("---\n- hosts: \"{{ xvpn_panel_hosts_group | default('x') }}\"\n")
    inv = root / "examples" / "inventory"
    (inv / "group_vars").mkdir(parents=True)
    (inv / "group_vars" / "all.yml").write_text("---\n" + all_vars + extra_ref)
    (inv / "vault.yml.example").write_text("---\n" + vault)
    return tmp, root


class CheckExamplesTest(unittest.TestCase):
    def test_known_key_passes(self):
        tmp, root = make_tree("xvpn_panel_domain: panel.example.com\n")
        with tmp:
            self.assertEqual(ce.check(root), [])

    def test_unknown_key_fails(self):
        tmp, root = make_tree("xvpn_panel_domian: x\n")
        with tmp:
            errors = ce.check(root)
        self.assertEqual(len(errors), 1)
        self.assertIn("xvpn_panel_domian", errors[0])
        self.assertIn("all.yml", errors[0])

    def test_playbook_key_passes(self):
        tmp, root = make_tree("xvpn_panel_hosts_group: g\n")
        with tmp:
            self.assertEqual(ce.check(root), [])

    def test_unreferenced_vault_key_fails(self):
        tmp, root = make_tree("xvpn_panel_domain: a\n", extra_ref="")
        with tmp:
            errors = ce.check(root)
        self.assertEqual(len(errors), 1)
        self.assertIn("vault_xvpn_x", errors[0])
        self.assertIn("not referenced", errors[0])

    def test_non_placeholder_vault_value_fails(self):
        tmp, root = make_tree("xvpn_panel_domain: a\n", vault="vault_xvpn_x: realvalue123\n")
        with tmp:
            errors = ce.check(root)
        self.assertEqual(len(errors), 1)
        self.assertIn("not a placeholder", errors[0])

    def test_empty_and_change_me_are_placeholders(self):
        for value in ("''", "CHANGE_ME", "change_me"):
            tmp, root = make_tree("xvpn_panel_domain: a\n", vault=f"vault_xvpn_x: {value}\n")
            with tmp:
                self.assertEqual(ce.check(root), [], value)

    def test_repository_examples_pass(self):
        self.assertEqual(ce.check(ROOT), [])


if __name__ == "__main__":
    unittest.main()
