# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import importlib.util
import pathlib
import socket
import struct
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
HELPER = ROOT / "extensions" / "molecule" / "shared" / "files" / "xvpn_spike_dns.py"

_spec = importlib.util.spec_from_file_location("xvpn_spike_dns", HELPER)
dns = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dns)


def query(name, qtype=1):
    labels = b"".join(bytes([len(p)]) + p.encode("ascii") for p in name.split("."))
    return struct.pack("!HHHHHH", 0x1234, 0x0100, 1, 0, 0, 0) + labels + b"\x00" + struct.pack("!HH", qtype, 1)


def state():
    return dns.make_state(["fixed.test=10.77.0.9"], ["rebind-ab=10.77.0.2,10.78.0.2"])


class NextAnswerTest(unittest.TestCase):
    def test_cycle_alternates_on_a_queries(self):
        st = state()
        answers = [dns.next_answer(st, "rebind-ab", 1) for _ in range(3)]
        self.assertEqual(answers, [(0, "10.77.0.2"), (0, "10.78.0.2"), (0, "10.77.0.2")])

    def test_aaaa_returns_no_address_and_does_not_advance(self):
        st = state()
        self.assertEqual(dns.next_answer(st, "rebind-ab", 28), (0, None))
        self.assertEqual(dns.next_answer(st, "rebind-ab", 1), (0, "10.77.0.2"))

    def test_unknown_name_is_nxdomain(self):
        self.assertEqual(dns.next_answer(state(), "nope.test", 1), (3, None))

    def test_record_always_returns_its_address(self):
        st = state()
        self.assertEqual([dns.next_answer(st, "fixed.test", 1) for _ in range(2)], [(0, "10.77.0.9")] * 2)

    def test_names_cycle_independently(self):
        st = dns.make_state([], ["a=1.1.1.1,2.2.2.2", "b=3.3.3.3,4.4.4.4"])
        dns.next_answer(st, "a", 1)
        self.assertEqual(dns.next_answer(st, "b", 1), (0, "3.3.3.3"))


class ReplyTest(unittest.TestCase):
    def test_ttl_in_the_answer(self):
        data = query("rebind-ab")
        _, _, qend = dns.parse_question(data)
        reply = dns.build_reply(data, qend, 0, "10.77.0.2", 7)
        self.assertEqual(struct.unpack("!I", reply[qend + 6:qend + 10])[0], 7)
        self.assertEqual(reply[-4:], socket.inet_aton("10.77.0.2"))

    def test_default_ttl_is_zero(self):
        data = query("rebind-ab")
        _, _, qend = dns.parse_question(data)
        reply = dns.build_reply(data, qend, 0, "10.77.0.2")
        self.assertEqual(struct.unpack("!I", reply[qend + 6:qend + 10])[0], 0)


class LogLineTest(unittest.TestCase):
    def test_log_line_has_name_type_and_answer(self):
        self.assertEqual(dns.log_line("rebind-ab", 1, "10.77.0.2"), "rebind-ab A 10.77.0.2")
        self.assertEqual(dns.log_line("rebind-ab", 28, None), "rebind-ab AAAA -")
        self.assertEqual(dns.log_line("nope", 1, None), "nope A -")


if __name__ == "__main__":
    unittest.main()
