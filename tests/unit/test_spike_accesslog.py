# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
HELPER = ROOT / "extensions" / "molecule" / "shared" / "files" / "xvpn_spike_accesslog.py"

_spec = importlib.util.spec_from_file_location("xvpn_spike_accesslog", HELPER)
accesslog = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(accesslog)

BODY = "from tcp:10.77.0.1:5555 accepted tcp:10.77.0.2:18090 [vless-reality-node >> DIRECT-lan-a]"
EXPECTED = {
    "src": "tcp:10.77.0.1:5555",
    "dest": "tcp:10.77.0.2:18090",
    "inbound": "vless-reality-node",
    "outbound": "DIRECT-lan-a",
    "email": "12",
}


class ParseLineTest(unittest.TestCase):
    def test_tai64n_label_is_stripped(self):
        line = "@4000000069543a1c2f1e3b44 2026/12/07 10:00:00.123456 %s email: 12" % BODY
        self.assertEqual(accesslog.parse_line(line), EXPECTED)

    def test_line_without_label(self):
        self.assertEqual(accesslog.parse_line("%s email: 12" % BODY), EXPECTED)

    def test_xray_timestamp_prefix(self):
        line = "2026/12/07 10:00:00.123456 %s email: 12" % BODY
        self.assertEqual(accesslog.parse_line(line), EXPECTED)

    def test_accepted_line_without_email(self):
        record = accesslog.parse_line(BODY)
        self.assertIsNone(record["email"])
        self.assertEqual(record["dest"], "tcp:10.77.0.2:18090")

    def test_non_access_line(self):
        self.assertIsNone(accesslog.parse_line("@4000000069543a1c2f1e3b44 [Info] core: Xray started"))


if __name__ == "__main__":
    unittest.main()
