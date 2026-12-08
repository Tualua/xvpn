# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import importlib.util
import pathlib
import unittest
import uuid

ROOT = pathlib.Path(__file__).resolve().parents[2]
HELPER = ROOT / "extensions" / "molecule" / "shared" / "files" / "xvpn_spike_ldap.py"

_spec = importlib.util.spec_from_file_location("xvpn_spike_ldap", HELPER)
spike_ldap = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spike_ldap)


class FilterTest(unittest.TestCase):
    def test_in_chain_filter_wraps_the_dn(self):
        self.assertEqual(
            spike_ldap.filter_in_chain("CN=A,OU=g,DC=corp,DC=test"),
            "(memberOf:1.2.840.113556.1.4.1941:=CN=A,OU=g,DC=corp,DC=test)",
        )

    def test_in_chain_filter_escapes_special_characters(self):
        flt = spike_ldap.filter_in_chain("CN=a*(b)\\c,DC=x")
        self.assertEqual(flt, "(memberOf:1.2.840.113556.1.4.1941:=CN=a\\2a\\28b\\29\\5cc,DC=x)")

    def test_disabled_filter(self):
        self.assertEqual(spike_ldap.filter_disabled(), "(userAccountControl:1.2.840.113556.1.4.803:=2)")


class GuidTest(unittest.TestCase):
    def test_little_endian_guid_to_canonical_string(self):
        known = uuid.UUID("12345678-9abc-def0-1122-334455667788")
        self.assertEqual(spike_ldap.guid_to_str(known.bytes_le), "12345678-9abc-def0-1122-334455667788")


class AccountExpiresTest(unittest.TestCase):
    def test_zero_and_max_mean_never(self):
        self.assertTrue(spike_ldap.accountexpires_is_never("0"))
        self.assertTrue(spike_ldap.accountexpires_is_never(b"9223372036854775807"))

    def test_real_filetime_is_not_never(self):
        self.assertFalse(spike_ldap.accountexpires_is_never("133500000000000000"))


class FakeConn:
    """Two pages with a cookie, then an empty cookie. Mimics search_ext/result3 of python-ldap."""

    def __init__(self, pages):
        self.pages = pages
        self.calls = 0

    def search_ext(self, base, scope, flt, attrs, serverctrls=None):
        self.calls += 1
        return self.calls

    def result3(self, msgid):
        entries, cookie = self.pages[msgid - 1]
        return (100, entries, msgid, [FakeControl(True, 0, cookie)])


class FakeControl:
    controlType = "1.2.840.113556.1.4.319"

    def __init__(self, criticality=True, size=0, cookie=b""):
        self.criticality = criticality
        self.size = size
        self.cookie = cookie


class PagedSearchTest(unittest.TestCase):
    def test_collects_all_pages_until_the_empty_cookie(self):
        conn = FakeConn([
            ([("CN=a", {"x": [b"1"]}), ("CN=b", {"x": [b"2"]})], b"c1"),
            ([("CN=c", {"x": [b"3"]})], b"c2"),
            ([], b""),
        ])
        entries = spike_ldap.paged_search(conn, "DC=x", "(objectClass=user)", ["x"], 2, _control=FakeControl)
        self.assertEqual([dn for dn, _ in entries], ["CN=a", "CN=b", "CN=c"])
        self.assertEqual(conn.calls, 3)

    def test_referrals_without_a_dn_are_dropped(self):
        conn = FakeConn([([(None, ["ldap://ref"]), ("CN=a", {"x": [b"1"]})], b"")])
        entries = spike_ldap.paged_search(conn, "DC=x", "(objectClass=user)", ["x"], 2, _control=FakeControl)
        self.assertEqual([dn for dn, _ in entries], ["CN=a"])


if __name__ == "__main__":
    unittest.main()
