# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import importlib.util
import pathlib
import socket
import threading
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
HELPER = ROOT / "extensions" / "molecule" / "shared" / "files" / "xvpn_spike_stream.py"

_spec = importlib.util.spec_from_file_location("xvpn_spike_stream", HELPER)
stream = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(stream)


def recv_exact(sock, count):
    data = b""
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise OSError("closed")
        data += chunk
    return data


class FakeSocks:
    """SOCKS5 server on 127.0.0.1:0. behavior(index) returns ("reject",), ("stream", lines, close) or ("http", body)."""

    def __init__(self, behavior, shared=None):
        self.behavior = behavior
        self.shared = shared
        self.requests = []
        self.count = 0
        self.lock = threading.Lock()
        self.listener = socket.socket()
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(64)
        self.port = self.listener.getsockname()[1]
        self.closed = False
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while not self.closed:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            with self.lock:
                index = self.count
                self.count += 1
            threading.Thread(target=self.serve, args=(conn, index), daemon=True).start()

    def serve(self, conn, index):
        counted = False
        try:
            recv_exact(conn, 3)
            conn.sendall(b"\x05\x00")
            head = recv_exact(conn, 4)
            if head[3] == 1:
                host = ".".join(str(b) for b in recv_exact(conn, 4))
            else:
                host = recv_exact(conn, recv_exact(conn, 1)[0]).decode()
            port = int.from_bytes(recv_exact(conn, 2), "big")
            self.requests.append((head[3], host, port))
            action = self.behavior(index)
            if action[0] == "reject":
                conn.sendall(b"\x05\x05\x00\x01\x00\x00\x00\x00\x00\x00")
                return
            conn.sendall(b"\x05\x00\x00\x01\x00\x00\x00\x00\x00\x00")
            if self.shared is not None:
                self.shared.enter()
                counted = True
            if action[0] == "stream":
                for number in range(action[1]):
                    conn.sendall(("%d,0\n" % number).encode())
                    time.sleep(0.02)
                if not action[2]:
                    while conn.recv(64):
                        pass
            else:
                conn.recv(4096)
                time.sleep(0.03)
                conn.sendall(action[1].encode())
        except OSError:
            pass
        finally:
            if counted:
                self.shared.leave()
            conn.close()

    def stop(self):
        self.closed = True
        self.listener.close()


class Gauge:
    def __init__(self):
        self.lock = threading.Lock()
        self.now = 0
        self.peak = 0

    def enter(self):
        with self.lock:
            self.now += 1
            self.peak = max(self.peak, self.now)

    def leave(self):
        with self.lock:
            self.now -= 1


class Socks5ConnectTest(unittest.TestCase):
    def test_domain_and_ipv4_targets_and_error_reply(self):
        server = FakeSocks(lambda i: ("reject",) if i == 2 else ("stream", 0, True))
        self.addCleanup(server.stop)
        for host in ("name.corp.test", "10.77.0.2"):
            sock = socket.create_connection(("127.0.0.1", server.port), timeout=2)
            stream.socks5_connect(sock, host, 18100)
            sock.close()
        self.assertEqual(server.requests[0], (3, "name.corp.test", 18100))
        self.assertEqual(server.requests[1], (1, "10.77.0.2", 18100))
        sock = socket.create_connection(("127.0.0.1", server.port), timeout=2)
        with self.assertRaises(stream.SocksError):
            stream.socks5_connect(sock, "x.test", 1)
        sock.close()


class ServeTest(unittest.TestCase):
    def test_serve_sends_seq_and_epoch_lines(self):
        server = stream.make_server("127.0.0.1", 0, 20)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        sock = socket.create_connection(server.server_address, timeout=2)
        data = b""
        while data.count(b"\n") < 3:
            data += sock.recv(256)
        sock.close()
        lines = data.decode().splitlines()
        self.assertEqual([line.split(",")[0] for line in lines[:3]], ["0", "1", "2"])
        self.assertGreater(int(lines[0].split(",")[1]), 1_000_000_000_000)


class MeterTest(unittest.TestCase):
    def run_meter(self, behavior, duration):
        server = FakeSocks(behavior)
        self.addCleanup(server.stop)
        return stream.run_meter(("127.0.0.1", server.port), ("10.77.0.2", 18100), duration, retry_ms=20)

    def test_tear_and_recovery_gap(self):
        def behavior(index):
            if index == 0:
                return ("stream", 5, True)
            if index in (1, 2):
                return ("reject",)
            return ("stream", 1000, False)
        res = self.run_meter(behavior, 2.0)
        self.assertTrue(res["torn"])
        self.assertFalse(res["still_down"])
        self.assertIsNotNone(res["t_first_ok_after"])
        self.assertGreaterEqual(res["t_first_ok_after"], res["t_eof_or_reset"])
        self.assertGreaterEqual(res["t_eof_or_reset"], res["t_last_byte"])
        self.assertAlmostEqual(res["gap_ms"], (res["t_first_ok_after"] - res["t_last_byte"]) * 1000, places=3)
        self.assertGreater(res["gap_ms"], 0)
        self.assertGreaterEqual(res["reconnect_attempts"], 1)
        self.assertIsNone(res["gap_ms_lower_bound"])

    def test_no_tear(self):
        res = self.run_meter(lambda i: ("stream", 1000, False), 0.6)
        self.assertFalse(res["torn"])
        self.assertFalse(res["still_down"])
        self.assertIsNone(res["gap_ms"])

    def test_still_down_records_lower_bound(self):
        res = self.run_meter(lambda i: ("stream", 4, True) if i == 0 else ("reject",), 0.8)
        self.assertTrue(res["torn"])
        self.assertTrue(res["still_down"])
        self.assertIsNone(res["t_first_ok_after"])
        self.assertIsNone(res["gap_ms"])
        self.assertAlmostEqual(res["gap_ms_lower_bound"], (res["t_end"] - res["t_last_byte"]) * 1000, places=3)
        self.assertGreaterEqual(res["reconnect_attempts"], 1)


class Rfc3339Test(unittest.TestCase):
    def test_conversions(self):
        base = stream.rfc3339_to_epoch("2026-12-07T10:00:00Z")
        self.assertAlmostEqual(base, 1796637600.0, places=6)
        a = stream.rfc3339_to_epoch("2026-12-07T10:00:00.123456789Z")
        b = stream.rfc3339_to_epoch("2026-12-07T13:00:00.123456789+03:00")
        self.assertAlmostEqual(a, base + 0.123456, places=6)
        self.assertAlmostEqual(a, b, places=6)

    def test_invalid_token(self):
        for token in ("Detected", "", "2026-12-07 10:00:00Z", "12345"):
            with self.assertRaises(ValueError):
                stream.rfc3339_to_epoch(token)


class LogscanTest(unittest.TestCase):
    TEXT = (
        "2026-12-07T10:00:00.500000000Z [Nest] Detected changes in Xray Core base configuration\n"
        "2026-12-07T10:00:05.250000000Z [Nest] Detected changes in Xray Core base configuration\n"
        "2026-12-07T10:00:06Z other line\n"
        "\n"
    )

    def test_counts_after_not_before(self):
        base = stream.rfc3339_to_epoch("2026-12-07T10:00:01Z")
        res = stream.logscan(self.TEXT, ["Detected changes in Xray Core base configuration", "no restart required"], base)
        hit = res["matches"]["Detected changes in Xray Core base configuration"]
        self.assertEqual(hit["count"], 1)
        self.assertAlmostEqual(hit["t_first"], stream.rfc3339_to_epoch("2026-12-07T10:00:05.25Z"), places=6)
        miss = res["matches"]["no restart required"]
        self.assertEqual((miss["count"], miss["t_first"]), (0, None))
        self.assertEqual(res["unparsed_lines"], 0)

    def test_unparsed_lines_are_counted(self):
        res = stream.logscan("no timestamp here\n2026-12-07T10:00:00Z ok\n", ["ok"], 0)
        self.assertEqual(res["unparsed_lines"], 1)
        self.assertEqual(res["matches"]["ok"]["count"], 1)


class PortReadyTest(unittest.TestCase):
    @staticmethod
    def free_port():
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        return port

    @staticmethod
    def listen(port):
        sock = socket.socket()
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        for _ in range(50):
            try:
                sock.bind(("127.0.0.1", port))
                break
            except OSError:
                time.sleep(0.05)
        sock.listen(8)

        def drain():
            while True:
                try:
                    conn, _ = sock.accept()
                except OSError:
                    return
                conn.close()

        threading.Thread(target=drain, daemon=True).start()
        return sock

    def test_ready_after_start(self):
        port = self.free_port()
        holder = []

        def later():
            time.sleep(0.25)
            holder.append(self.listen(port))

        threading.Thread(target=later, daemon=True).start()
        res = stream.port_ready("127.0.0.1", port, interval_ms=20, timeout=5)
        self.assertFalse(res["timed_out"])
        self.assertGreaterEqual(res["t_ready"] - res["t_start"], 0.2)
        self.assertEqual(res["interval_ms"], 20)
        holder[0].close()

    def test_timeout_when_nothing_answers(self):
        res = stream.port_ready("127.0.0.1", self.free_port(), interval_ms=20, timeout=0.3)
        self.assertTrue(res["timed_out"])
        self.assertIsNone(res["t_ready"])

    def test_wait_drop_sees_close_and_reopen(self):
        port = self.free_port()
        sock = self.listen(port)
        holder = [sock]

        def cycle():
            time.sleep(0.3)
            try:
                holder[0].shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            holder[0].close()
            time.sleep(0.4)
            holder[0] = self.listen(port)

        threading.Thread(target=cycle, daemon=True).start()
        res = stream.port_ready("127.0.0.1", port, interval_ms=20, timeout=5, wait_drop=True)
        self.assertTrue(res["port_dropped"])
        self.assertLess(res["t_port_drop"], res["t_port_ready_after_drop"])
        self.assertGreater(res["t_port_ready_after_drop"] - res["t_port_drop"], 0.2)
        holder[0].close()

    def test_wait_drop_without_drop(self):
        port = self.free_port()
        sock = self.listen(port)
        self.addCleanup(sock.close)
        res = stream.port_ready("127.0.0.1", port, interval_ms=20, timeout=0.4, wait_drop=True)
        self.assertFalse(res["port_dropped"])
        self.assertIsNone(res["t_port_ready_after_drop"])
        self.assertTrue(res["timed_out"])


class SweepTest(unittest.TestCase):
    def servers(self, count, behavior, shared=None):
        servers = [FakeSocks(behavior, shared) for _ in range(count)]
        for server in servers:
            self.addCleanup(server.stop)
        return servers

    def test_counts_ok_and_failed(self):
        good = self.servers(3, lambda i: ("http", "HTTP/1.0 200 OK\r\n\r\nxvpn-lan-host-ok"))
        bad = self.servers(2, lambda i: ("http", "nothing"))
        ports = [s.port for s in good + bad]
        res = stream.run_sweep("127.0.0.1", ports, ("10.77.0.2", 18090), "xvpn-lan-host-ok", retry_failed=0, timeout=3)
        self.assertEqual((res["ports"], res["ok"], res["failed"]), (5, 3, 2))
        self.assertEqual(sorted(res["failed_ports"]), sorted(s.port for s in bad))

    def test_batches_bound_concurrency(self):
        gauge = Gauge()
        servers = self.servers(10, lambda i: ("http", "xvpn-lan-host-ok"), gauge)
        res = stream.run_sweep(
            "127.0.0.1", [s.port for s in servers], ("10.77.0.2", 18090), "xvpn-lan-host-ok",
            concurrency=2, batch_size=4, retry_failed=0, timeout=3)
        self.assertEqual(res["batches"], 3)
        self.assertEqual(res["ok"], 10)
        self.assertLessEqual(gauge.peak, 2)

    def test_retry_failed(self):
        def behavior(index):
            return ("reject",) if index == 0 else ("http", "xvpn-lan-host-ok")
        for retry, expect_ok in ((1, 4), (0, 0)):
            servers = self.servers(4, behavior)
            res = stream.run_sweep(
                "127.0.0.1", [s.port for s in servers], ("10.77.0.2", 18090), "xvpn-lan-host-ok",
                retry_failed=retry, timeout=3)
            self.assertEqual(res["ok"], expect_ok)
            if retry:
                self.assertEqual((res["ok_first_pass"], res["ok_after_retry"]), (0, 4))

    def test_parse_port_range(self):
        self.assertEqual(stream.parse_port_range("20000-20003"), [20000, 20001, 20002, 20003])


class FakeUdpSocks:
    """SOCKS5 server with UDP ASSOCIATE on 127.0.0.1. mode: relay (to the datagram target), drop, reject, fragment."""

    def __init__(self, mode):
        self.mode = mode
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp.bind(("127.0.0.1", 0))
        self.udp.settimeout(0.2)
        self.listener = socket.socket()
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(8)
        self.port = self.listener.getsockname()[1]
        self.headers = []
        self.closed = False
        threading.Thread(target=self.accept, daemon=True).start()
        threading.Thread(target=self.relay, daemon=True).start()

    def accept(self):
        while not self.closed:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self.control, args=(conn,), daemon=True).start()

    def control(self, conn):
        try:
            recv_exact(conn, 3)
            conn.sendall(b"\x05\x00")
            request = recv_exact(conn, 10)
            self.headers.append(request)
            if self.mode == "reject":
                conn.sendall(b"\x05\x07\x00\x01\x00\x00\x00\x00\x00\x00")
                return
            conn.sendall(b"\x05\x00\x00\x01\x7f\x00\x00\x01" + self.udp.getsockname()[1].to_bytes(2, "big"))
            while conn.recv(64):
                pass
        except OSError:
            pass
        finally:
            conn.close()

    def relay(self):
        while not self.closed:
            try:
                data, peer = self.udp.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                return
            if self.mode == "drop":
                continue
            host = ".".join(str(b) for b in data[4:8])
            port = int.from_bytes(data[8:10], "big")
            out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            out.settimeout(2)
            try:
                out.sendto(data[10:], (host, port))
                answer, _ = out.recvfrom(4096)
            except OSError:
                continue
            finally:
                out.close()
            frag = b"\x01" if self.mode == "fragment" else b"\x00"
            self.udp.sendto(b"\x00\x00" + frag + data[3:10] + answer, peer)

    def stop(self):
        self.closed = True
        self.listener.close()
        self.udp.close()


class UdpTest(unittest.TestCase):
    def start_echo(self, rx_log=None):
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        stop = threading.Event()
        threading.Thread(
            target=stream.run_udp_echo, args=(("127.0.0.1", port), "xvpn-lan-host-ok", rx_log, stop), daemon=True).start()
        self.addCleanup(stop.set)
        time.sleep(0.2)
        return port

    def test_probe_through_relay_sees_marker_and_header_is_built(self):
        echo = self.start_echo()
        socks = FakeUdpSocks("relay")
        self.addCleanup(socks.stop)
        result = stream.run_udp_probe(("127.0.0.1", socks.port), ("127.0.0.1", echo), "xvpn-lan-host-ok", 2.0)
        self.assertEqual(result, {"marker": True, "rc": 0})
        self.assertEqual(socks.headers[0], b"\x05\x03\x00\x01\x00\x00\x00\x00\x00\x00")
        self.assertEqual(stream.udp_request_header("10.77.0.2", 18090), b"\x00\x00\x00\x01\x0a\x4d\x00\x02\x46\xaa")

    def test_dropped_datagram_is_a_verdict(self):
        socks = FakeUdpSocks("drop")
        self.addCleanup(socks.stop)
        started = time.time()
        result = stream.run_udp_probe(("127.0.0.1", socks.port), ("127.0.0.1", 9), "xvpn-lan-host-ok", 0.6)
        self.assertEqual(result, {"marker": False, "rc": 0})
        self.assertGreaterEqual(time.time() - started, 0.5)

    def test_reply_code_is_reported(self):
        socks = FakeUdpSocks("reject")
        self.addCleanup(socks.stop)
        result = stream.run_udp_probe(("127.0.0.1", socks.port), ("127.0.0.1", 9), "x", 1.0)
        self.assertEqual(result, {"marker": False, "rc": 7})

    def test_fragmented_reply_is_ignored(self):
        echo = self.start_echo()
        socks = FakeUdpSocks("fragment")
        self.addCleanup(socks.stop)
        result = stream.run_udp_probe(("127.0.0.1", socks.port), ("127.0.0.1", echo), "xvpn-lan-host-ok", 0.8)
        self.assertEqual(result, {"marker": False, "rc": 0})

    def test_unreachable_proxy_is_rc_minus_one(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        listener.close()
        self.assertEqual(stream.run_udp_probe(("127.0.0.1", port), ("127.0.0.1", 9), "x", 0.5), {"marker": False, "rc": -1})

    def test_echo_writes_one_rx_line_per_datagram(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            log = pathlib.Path(tmp) / "rx.log"
            echo = self.start_echo(str(log))
            client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            client.settimeout(2)
            self.addCleanup(client.close)
            for _ in range(3):
                client.sendto(b"ping", ("127.0.0.1", echo))
                self.assertEqual(client.recvfrom(64)[0], b"xvpn-lan-host-ok")
            self.assertEqual(len(log.read_text().splitlines()), 3)
            self.assertEqual(log.stat().st_mode & 0o777, 0o600)

    def test_udp_payload_parsing(self):
        self.assertEqual(stream.udp_payload(b"\x00\x00\x00\x01\x01\x02\x03\x04\x00\x50abc"), b"abc")
        self.assertIsNone(stream.udp_payload(b"\x00\x00\x01\x01\x01\x02\x03\x04\x00\x50abc"))
        self.assertIsNone(stream.udp_payload(b"\x00\x00"))


if __name__ == "__main__":
    unittest.main()
