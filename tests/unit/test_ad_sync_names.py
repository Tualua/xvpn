# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import pathlib
import sys
import unittest
import uuid
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "files"))

from tests.unit.fake_ldap import filetime  # noqa: E402
from xvpn_ad_sync import names  # noqa: E402

G = "6f1c2d3e-4a5b-4c6d-8e7f-0a1b2c3d4e5f"
OFF = datetime(2026, 12, 1, 8, 30, 15, tzinfo=timezone.utc)


class UsernameTest(unittest.TestCase):
    def test_panel_username_table(self):
        self.assertEqual(names.panel_username("I.Ivanov"), "i_ivanov")
        self.assertEqual(names.panel_username("a-b_c"), "a-b_c")
        self.assertIsNone(names.panel_username("ab"))
        self.assertIsNone(names.panel_username("a" * 37))
        self.assertEqual(names.panel_username("a" * 36), "a" * 36)
        self.assertIsNone(names.panel_username("Иван"))


class MarkerTest(unittest.TestCase):
    def test_round_trip_name(self):
        self.assertEqual(names.parse_marker(names.format_marker(G, "i_ivanov")), (G, "i_ivanov", None))

    def test_round_trip_off_keeps_name_and_second(self):
        marker = names.parse_marker(names.format_marker(G, "i_ivanov", OFF))
        self.assertEqual((marker.guid, marker.name, marker.off), (G, "i_ivanov", OFF))

    def test_legacy_markers_have_no_name(self):
        self.assertEqual(names.parse_marker("ad:guid=" + G), (G, None, None))
        marker = names.parse_marker("ad:guid=%s;off=2026-12-01T08:30:15Z" % G)
        self.assertEqual((marker.name, marker.off), (None, OFF))

    def test_strict_rejections(self):
        for bad in (
            "ad:guid=%s;off=2026-12-01T08:30:15Z;name=x_y_z" % G,
            "ad:guid=%s;name=" % G,
            "ad:guid=%s;name=I_Ivanov" % G,
            "ad:guid=%s;name=ab" % G,
            "ad:guid=%s;name=abc;name=abd" % G,
            "ad:guid=%s;off=x" % G,
            "ad:guid=%s extra" % G,
            "", None,
        ):
            self.assertIsNone(names.parse_marker(bad), bad)

    def test_uppercase_guid_lowercased(self):
        self.assertEqual(names.parse_marker("ad:guid=" + G.upper()).guid, G)


class AccountExpiresTest(unittest.TestCase):
    def test_never_values(self):
        self.assertIsNone(names.account_expires(b"0"))
        self.assertIsNone(names.account_expires(b"9223372036854775807"))
        self.assertIsNone(names.account_expires(-1))
        self.assertIsNone(names.account_expires("2650467744000000000"))

    def test_truncation_not_rounding(self):
        ticks = filetime(datetime(2031, 5, 1, 12, 0, 0, 123456, tzinfo=timezone.utc)) + 7
        self.assertEqual(names.account_expires(str(ticks)).microsecond, 123456)

    def test_plain_value(self):
        got = names.account_expires(str(filetime(datetime(2031, 5, 1, 12, tzinfo=timezone.utc))).encode())
        self.assertEqual(got, datetime(2031, 5, 1, 12, tzinfo=timezone.utc))


class NormalizeDnTest(unittest.TestCase):
    def test_case_and_spaces(self):
        self.assertEqual(names.normalize_dn("CN=A,OU=G,DC=x"), names.normalize_dn("cn = a , ou=g,dc=X"))

    def test_escape_forms(self):
        self.assertEqual(names.normalize_dn("CN=a\\,b,DC=x"), names.normalize_dn("CN=a\\2cb,DC=x"))

    def test_multi_valued_rdn_order(self):
        self.assertEqual(names.normalize_dn("CN=a+UID=1,DC=x"), names.normalize_dn("UID=1+CN=a,DC=x"))

    def test_different_dns_differ(self):
        self.assertNotEqual(names.normalize_dn("CN=a,DC=x"), names.normalize_dn("CN=b,DC=x"))

    def test_malformed(self):
        for bad in ("", "CN", "CN=a\\", "=a,DC=x", "   "):
            with self.assertRaises(ValueError, msg=bad):
                names.normalize_dn(bad)


class MiscTest(unittest.TestCase):
    def test_guid_from_bytes(self):
        self.assertEqual(names.guid_from_bytes(uuid.UUID(G).bytes_le), G)
        with self.assertRaises(ValueError):
            names.guid_from_bytes(b"x" * 15)

    def test_uac_disabled(self):
        self.assertTrue(names.uac_disabled(b"514"))
        self.assertFalse(names.uac_disabled(b"512"))

    def test_parse_panel_iso(self):
        a = names.parse_panel_iso("2026-01-02T03:04:05.678Z")
        b = names.parse_panel_iso("2026-01-02T03:04:05.678+00:00")
        self.assertEqual(a, b)
        self.assertEqual(a.tzinfo, timezone.utc)
        self.assertEqual(names.parse_panel_iso("2026-01-02T03:04:05.6Z").microsecond, 600000)
        self.assertEqual(names.parse_panel_iso("2026-01-02T03:04:05.123456789Z").microsecond, 123456)
        self.assertEqual(names.parse_panel_iso("2026-01-02T03:04:05Z").microsecond, 0)
        with self.assertRaises(ValueError):
            names.parse_panel_iso("2026-01-02T03:04:05.Z")

    def test_panel_iso_format(self):
        self.assertEqual(names.panel_iso(OFF), "2026-12-01T08:30:15.000Z")


if __name__ == "__main__":
    unittest.main()
