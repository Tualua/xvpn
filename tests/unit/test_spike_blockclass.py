# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
HELPER = ROOT / "extensions" / "molecule" / "shared" / "files" / "xvpn_spike_blockclass.py"

_spec = importlib.util.spec_from_file_location("xvpn_spike_blockclass", HELPER)
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)

TEXT = "target blocked by a finalrule"


def access(dest, outbound, email):
    return "@40000000deadbeef00000000 2026/12/09 10:00:00.000000 from tcp:1.2.3.4:5555 accepted tcp:%s [in >> %s] email: %s" % (
        dest, outbound, email)


def block(dest):
    return "@40000000deadbeef00000001 2026/12/09 10:00:01 [Warning] app: %s: tcp:%s, blackholing connection for 41s" % (TEXT, dest)


class ClassifyTest(unittest.TestCase):
    def run_cells(self, lines, cells):
        return bc.classify(lines, cells, TEXT)

    def test_routing_dial_none_and_no_entry(self):
        lines = [
            access("10.78.0.2:18090", "BLOCK", "7"),
            access("rebind-ab.corp.test:18090", "DIRECT-lan-a", "7"),
            block("10.78.0.2:18090"),
            access("10.79.0.2:18090", "DIRECT", "7"),
        ]
        cells = [
            {"id": "c1", "email": "7", "dest": "10.78.0.2:18090"},
            {"id": "c2", "email": "7", "dest": "rebind-ab.corp.test:18090"},
            {"id": "c3", "email": "7", "dest": "10.79.0.2:18090"},
            {"id": "c4", "email": "7", "dest": "10.80.0.2:18090"},
        ]
        got = self.run_cells(lines, cells)
        self.assertEqual([got[c["id"]]["block"] for c in cells], ["routing", "dial", "none", "no-entry"])
        self.assertEqual(got["c2"]["block_lines"], [block("10.78.0.2:18090")])
        self.assertEqual(got["c2"]["outbound"], "DIRECT-lan-a")

    def test_block_line_after_next_cell_does_not_count(self):
        lines = [
            access("10.78.0.2:18090", "DIRECT-lan-a", "7"),
            access("10.79.0.2:18090", "DIRECT-lan-a", "7"),
            block("10.79.0.2:18090"),
        ]
        cells = [
            {"id": "a", "email": "7", "dest": "10.78.0.2:18090"},
            {"id": "b", "email": "7", "dest": "10.79.0.2:18090"},
        ]
        got = self.run_cells(lines, cells)
        self.assertEqual(got["a"]["block"], "none")
        self.assertEqual(got["b"]["block"], "dial")

    def test_other_email_is_not_the_cell(self):
        lines = [access("10.78.0.2:18090", "BLOCK", "8")]
        got = self.run_cells(lines, [{"id": "a", "email": "7", "dest": "10.78.0.2:18090"}])
        self.assertEqual(got["a"]["block"], "no-entry")

    def test_dest_needs_the_colon_boundary(self):
        lines = [access("110.78.0.2:18090", "BLOCK", "7")]
        got = self.run_cells(lines, [{"id": "a", "email": "7", "dest": "10.78.0.2:18090"}])
        self.assertEqual(got["a"]["block"], "no-entry")

    def test_pick_last_takes_the_final_retry(self):
        lines = [
            access("10.77.0.2:18090", "BLOCK", "7"),
            access("10.77.0.2:18090", "DIRECT-lan-a", "7"),
        ]
        first = self.run_cells(lines, [{"id": "a", "email": "7", "dest": "10.77.0.2:18090"}])
        last = self.run_cells(lines, [{"id": "a", "email": "7", "dest": "10.77.0.2:18090", "pick": "last"}])
        self.assertEqual(first["a"]["outbound"], "BLOCK")
        self.assertEqual(last["a"]["outbound"], "DIRECT-lan-a")

    def test_block_lines_are_trimmed_and_capped(self):
        lines = [access("10.78.0.2:18090", "DIRECT", "7")] + [block("x" * 400)] * 5
        got = self.run_cells(lines, [{"id": "a", "email": "7", "dest": "10.78.0.2:18090"}])
        self.assertEqual(len(got["a"]["block_lines"]), 3)
        self.assertTrue(all(len(line) <= 300 for line in got["a"]["block_lines"]))


if __name__ == "__main__":
    unittest.main()
