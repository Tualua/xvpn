#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Stream, gap meter, port probe, sweep and log scan of the phase 6 spike (stdlib only, TEST STAND ONLY).

Modes (every result file is JSON with numbers, booleans and null only, mode 0600):
  serve       --listen ADDR --port N [--interval-ms 100]
              sends "seq,epoch_ms\\n" every interval to each accepted connection
  meter       --socks HOST:PORT --target HOST:PORT --duration S --out FILE
              keeps one stream open through a SOCKS5 proxy; on EOF/reset it retries CONNECT every 100 ms until the first
              data line comes back and records the gap (ms) from the last byte before the tear to that first line. A
              stream not back by the end of --duration is still_down with gap_ms null and gap_ms_lower_bound set.
  port-ready  --host H --port N [--interval-ms 100] [--timeout S] [--wait-drop] --out FILE
              polls connect(); with --wait-drop it first waits for a refused connect (the drop) and then for the first
              success after it (restart time taken from an observed restart)
  sweep       --socks-host H --ports A-B --target HOST:PORT --expect TEXT [--concurrency 16] [--batch-size 100]
              [--retry-failed 1] [--timeout 10] --out FILE
              one HTTP GET /marker through every SOCKS port; counts only (plan 11 uses it)
  udp-echo    --bind ADDR:PORT --marker TEXT [--rx-log PATH]
              answers every datagram with the marker text; with --rx-log it appends one line (epoch seconds, no payload)
              per received datagram, so the listener side can prove that nothing arrived (plan 07-14)
  udp-probe   --socks HOST:PORT --target IP:PORT --expect TEXT [--timeout 5]
              SOCKS5 UDP ASSOCIATE through the proxy, one datagram to the target, prints {"marker", "rc"}; a missing reply
              after the timeout is a verdict (marker false, rc 0), never an error; rc is the SOCKS reply code otherwise
  logscan     --match TEXT [--match TEXT ...] --not-before EPOCH --out FILE
              reads `podman logs --timestamps` text on stdin; per match text the count and the first epoch of the
              lines at or after --not-before; no log text is written

All times are time.time() of the machine the mode runs on: a result is never subtracted against another machine's clock.
"""
import argparse
import datetime
import json
import os
import re
import socket
import socketserver
import sys
import threading
import time

READ_CHUNK = 4096
RFC3339 = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})[Tt](\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,9}))?([Zz]|[+-]\d{2}:\d{2})$"
)


class SocksError(OSError):
    """The SOCKS5 proxy refused the request or answered something that is not SOCKS5."""


def recv_exact(sock, count):
    data = b""
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise SocksError("proxy closed the connection during the handshake")
        data += chunk
    return data


def socks5_connect(sock, host, port):
    """No-auth SOCKS5 greeting and CONNECT to an IPv4 literal or a domain; raises SocksError on a non-zero reply."""
    sock.sendall(b"\x05\x01\x00")
    greeting = recv_exact(sock, 2)
    if greeting != b"\x05\x00":
        raise SocksError("proxy did not accept no-auth: %r" % (greeting,))
    try:
        address = b"\x01" + socket.inet_aton(host)
        if host.count(".") != 3:
            raise OSError
    except OSError:
        raw = host.encode("idna")
        address = b"\x03" + bytes([len(raw)]) + raw
    sock.sendall(b"\x05\x01\x00" + address + int(port).to_bytes(2, "big"))
    head = recv_exact(sock, 4)
    if head[0] != 5:
        raise SocksError("not a SOCKS5 reply")
    if head[1] != 0:
        raise SocksError("SOCKS5 reply code %d" % head[1])
    atyp = head[3]
    if atyp == 1:
        recv_exact(sock, 4 + 2)
    elif atyp == 4:
        recv_exact(sock, 16 + 2)
    elif atyp == 3:
        recv_exact(sock, recv_exact(sock, 1)[0] + 2)
    else:
        raise SocksError("unknown address type %d" % atyp)


def gap_ms(events):
    """Gap in ms from the last byte before the tear to the first data line after it; None when either is missing."""
    last = events.get("t_last_byte")
    first = events.get("t_first_ok_after")
    if last is None or first is None:
        return None
    return (first - last) * 1000.0


def rfc3339_to_epoch(token):
    """Epoch seconds of an RFC3339 timestamp (Z or +-hh:mm, 0-9 fractional digits, cut to microseconds)."""
    match = RFC3339.match(token or "")
    if match is None:
        raise ValueError("not an RFC3339 timestamp: %r" % (token,))
    year, month, day, hour, minute, second, frac, zone = match.groups()
    if zone in ("Z", "z"):
        tz = datetime.timezone.utc
    else:
        sign = -1 if zone[0] == "-" else 1
        tz = datetime.timezone(sign * datetime.timedelta(hours=int(zone[1:3]), minutes=int(zone[4:6])))
    micro = int((frac or "0")[:6].ljust(6, "0"))
    moment = datetime.datetime(
        int(year), int(month), int(day), int(hour), int(minute), int(second), micro, tzinfo=tz
    )
    return moment.timestamp()


def write_json(path, data):
    """Write through a temp file and rename, so a reader that waits for the path never sees half a file."""
    temp = "%s.tmp.%d" % (path, os.getpid())
    descriptor = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        json.dump(data, handle, sort_keys=True)
        handle.write("\n")
    os.replace(temp, path)


def split_hostport(text):
    host, _, port = text.rpartition(":")
    return host, int(port)


# serve ---------------------------------------------------------------------------------------------------------------

class StreamHandler(socketserver.BaseRequestHandler):
    def handle(self):
        seq = 0
        interval = self.server.interval_s
        while True:
            line = ("%d,%d\n" % (seq, int(time.time() * 1000))).encode("ascii")
            try:
                self.request.sendall(line)
            except OSError:
                return
            seq += 1
            time.sleep(interval)


class StreamServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address, interval_ms):
        super().__init__(address, StreamHandler)
        self.interval_s = interval_ms / 1000.0


def make_server(listen, port, interval_ms):
    return StreamServer((listen, port), interval_ms)


# meter ---------------------------------------------------------------------------------------------------------------

def open_stream(socks, target, timeout):
    sock = socket.create_connection(socks, timeout=timeout)
    try:
        sock.settimeout(timeout)
        socks5_connect(sock, target[0], target[1])
    except OSError:
        sock.close()
        raise
    return sock


def read_first_line(sock, timeout):
    """True when a complete line arrived before the timeout; raises ConnectionResetError on EOF."""
    deadline = time.time() + timeout
    buf = b""
    while time.time() < deadline:
        sock.settimeout(max(0.05, min(0.5, deadline - time.time())))
        try:
            chunk = sock.recv(READ_CHUNK)
        except socket.timeout:
            continue
        if not chunk:
            raise ConnectionResetError("eof")
        buf += chunk
        if b"\n" in buf:
            return True
    return False


def run_meter(socks, target, duration, retry_ms=100, stall_s=5.0, connect_timeout=3.0):
    """One stream through SOCKS5; see the module doc. socks and target are (host, port) tuples."""
    t_start = time.time()
    deadline = t_start + duration
    res = {
        "t_start": t_start, "t_end": None, "t_last_byte": None, "t_eof_or_reset": None,
        "t_first_ok_after": None, "gap_ms": None, "gap_ms_lower_bound": None, "torn": False,
        "still_down": False, "reconnect_attempts": 0, "ever_streamed": False,
    }
    sock = None
    last_seen = None
    while time.time() < deadline:
        if sock is None:
            if res["torn"] and res["t_first_ok_after"] is None:
                res["reconnect_attempts"] += 1
            try:
                sock = open_stream(socks, target, min(connect_timeout, max(0.2, deadline - time.time())))
                got = read_first_line(sock, min(connect_timeout, max(0.2, deadline - time.time())))
            except OSError:
                got = False
                if sock is not None:
                    sock.close()
                    sock = None
            if not got:
                if sock is not None:
                    sock.close()
                    sock = None
                time.sleep(retry_ms / 1000.0)
                continue
            now = time.time()
            if res["torn"] and res["t_first_ok_after"] is None:
                res["t_first_ok_after"] = now
                res["gap_ms"] = gap_ms(res)
            if not res["torn"]:
                res["t_last_byte"] = now
            res["ever_streamed"] = True
            last_seen = now
            continue
        sock.settimeout(max(0.05, min(0.5, deadline - time.time())))
        lost = False
        try:
            chunk = sock.recv(READ_CHUNK)
            if not chunk:
                lost = True
            else:
                last_seen = time.time()
                if not res["torn"]:
                    res["t_last_byte"] = last_seen
        except socket.timeout:
            if last_seen is not None and time.time() - last_seen > stall_s:
                lost = True
        except OSError:
            lost = True
        if lost:
            sock.close()
            sock = None
            if not res["torn"]:
                res["torn"] = True
                res["t_eof_or_reset"] = time.time()
    if sock is not None:
        sock.close()
    res["t_end"] = time.time()
    if res["torn"] and res["t_first_ok_after"] is None:
        res["still_down"] = True
        res["gap_ms_lower_bound"] = (res["t_end"] - res["t_last_byte"]) * 1000.0
    return res


# port-ready ----------------------------------------------------------------------------------------------------------

def try_connect(host, port, timeout=1.0):
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
    except OSError:
        return False
    sock.close()
    return True


def port_ready(host, port, interval_ms=100, timeout=60.0, wait_drop=False):
    interval = interval_ms / 1000.0
    t_start = time.time()
    deadline = t_start + timeout
    res = {"t_start": t_start, "interval_ms": interval_ms, "timed_out": False}
    if not wait_drop:
        res["t_ready"] = None
        while time.time() < deadline:
            if try_connect(host, port):
                res["t_ready"] = time.time()
                return res
            time.sleep(interval)
        res["timed_out"] = True
        return res
    res.update({"port_dropped": False, "t_port_drop": None, "t_port_ready_after_drop": None})
    while time.time() < deadline:
        if not try_connect(host, port):
            res["port_dropped"] = True
            res["t_port_drop"] = time.time()
            break
        time.sleep(interval)
    if not res["port_dropped"]:
        res["timed_out"] = True
        return res
    while time.time() < deadline:
        if try_connect(host, port):
            res["t_port_ready_after_drop"] = time.time()
            return res
        time.sleep(interval)
    res["timed_out"] = True
    return res


# sweep ---------------------------------------------------------------------------------------------------------------

def probe_port(socks_host, port, target, expect, timeout):
    """True when a GET /marker through the SOCKS port returns a body that contains expect."""
    try:
        sock = socket.create_connection((socks_host, port), timeout=timeout)
    except OSError:
        return False
    try:
        sock.settimeout(timeout)
        socks5_connect(sock, target[0], target[1])
        sock.sendall(b"GET /marker HTTP/1.0\r\nHost: " + target[0].encode("idna") + b"\r\n\r\n")
        body = b""
        while len(body) < 65536:
            chunk = sock.recv(READ_CHUNK)
            if not chunk:
                break
            body += chunk
        return expect.encode("utf-8") in body
    except OSError:
        return False
    finally:
        sock.close()


def run_batches(socks_host, ports, target, expect, concurrency, batch_size, timeout):
    """Sequential batches, each by a pool of at most concurrency threads. Returns (ok_ports, failed_ports, batches)."""
    ok, failed, batches = [], [], 0
    for start in range(0, len(ports), batch_size):
        batch = ports[start:start + batch_size]
        batches += 1
        outcome = {}
        queue = list(batch)
        lock = threading.Lock()

        def worker():
            while True:
                with lock:
                    if not queue:
                        return
                    port = queue.pop(0)
                outcome[port] = probe_port(socks_host, port, target, expect, timeout)

        threads = [threading.Thread(target=worker) for _ in range(max(1, min(concurrency, len(batch))))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        for port in batch:
            (ok if outcome.get(port) else failed).append(port)
    return ok, failed, batches


def run_sweep(socks_host, ports, target, expect, concurrency=16, batch_size=100, retry_failed=1, timeout=10.0):
    t0 = time.time()
    ok, failed, batches = run_batches(socks_host, list(ports), target, expect, concurrency, batch_size, timeout)
    ok_first = len(ok)
    for _ in range(max(0, retry_failed)):
        if not failed:
            break
        again_ok, failed, _ = run_batches(socks_host, failed, target, expect, concurrency, batch_size, timeout)
        ok = ok + again_ok
    return {
        "ports": len(ports), "ok": len(ok), "failed": len(failed), "ok_first_pass": ok_first,
        "ok_after_retry": len(ok) - ok_first, "failed_ports": sorted(failed)[:50], "batches": batches,
        "seconds": time.time() - t0,
    }


def parse_port_range(text):
    low, _, high = text.partition("-")
    return list(range(int(low), int(high or low) + 1))


# udp-echo and udp-probe (plan 07-14) ------------------------------------------------------------------------------------

def run_udp_echo(bind, marker, rx_log=None, stop=None):
    """Answer every datagram on bind (host, port) with marker; append one line per datagram to rx_log. Runs until stop."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(bind)
    sock.settimeout(0.2)
    handle = None
    if rx_log:
        descriptor = os.open(rx_log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        handle = os.fdopen(descriptor, "a")
    try:
        while stop is None or not stop.is_set():
            try:
                _, peer = sock.recvfrom(READ_CHUNK)
            except socket.timeout:
                continue
            if handle is not None:
                handle.write("%d\n" % int(time.time()))
                handle.flush()
            sock.sendto(marker.encode("utf-8"), peer)
    finally:
        sock.close()
        if handle is not None:
            handle.close()


def socks5_udp_associate(sock):
    """UDP ASSOCIATE on an open SOCKS5 control connection; returns (reply_code, bind_host, bind_port)."""
    sock.sendall(b"\x05\x01\x00")
    greeting = recv_exact(sock, 2)
    if greeting != b"\x05\x00":
        raise SocksError("proxy did not accept no-auth: %r" % (greeting,))
    sock.sendall(b"\x05\x03\x00\x01\x00\x00\x00\x00\x00\x00")
    head = recv_exact(sock, 4)
    if head[0] != 5:
        raise SocksError("not a SOCKS5 reply")
    atyp = head[3]
    if atyp == 1:
        host = socket.inet_ntoa(recv_exact(sock, 4))
    elif atyp == 4:
        host = socket.inet_ntop(socket.AF_INET6, recv_exact(sock, 16))
    elif atyp == 3:
        host = recv_exact(sock, recv_exact(sock, 1)[0]).decode("idna")
    else:
        raise SocksError("unknown address type %d" % atyp)
    port = int.from_bytes(recv_exact(sock, 2), "big")
    return head[1], host, port


def udp_request_header(host, port):
    """RFC 1928 section 7 header (RSV 0, FRAG 0, ATYP IPv4) for the datagram payload that follows."""
    return b"\x00\x00\x00\x01" + socket.inet_aton(host) + int(port).to_bytes(2, "big")


def udp_payload(datagram):
    """Payload of a SOCKS5 UDP reply datagram; None for a fragment or a malformed header."""
    if len(datagram) < 10 or datagram[2] != 0:
        return None
    atyp = datagram[3]
    if atyp == 1:
        offset = 4 + 4 + 2
    elif atyp == 4:
        offset = 4 + 16 + 2
    elif atyp == 3:
        offset = 4 + 1 + datagram[4] + 2
    else:
        return None
    return datagram[offset:] if len(datagram) >= offset else None


def run_udp_probe(socks, target, expect, timeout=5.0):
    """One UDP ASSOCIATE and one datagram; {"marker": bool, "rc": int}. rc -1: the proxy could not be reached or spoke no SOCKS5."""
    try:
        control = socket.create_connection(socks, timeout=timeout)
    except OSError:
        return {"marker": False, "rc": -1}
    try:
        control.settimeout(timeout)
        try:
            code, bind_host, bind_port = socks5_udp_associate(control)
        except OSError:
            return {"marker": False, "rc": -1}
        if code != 0:
            return {"marker": False, "rc": code}
        if bind_host in ("0.0.0.0", "::", ""):
            bind_host = socks[0]
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            udp.sendto(udp_request_header(target[0], target[1]) + b"xvpn-udp-probe", (bind_host, bind_port))
            deadline = time.time() + timeout
            needle = expect.encode("utf-8")
            while time.time() < deadline:
                udp.settimeout(max(0.05, deadline - time.time()))
                try:
                    datagram, _ = udp.recvfrom(65535)
                except socket.timeout:
                    break
                except OSError:
                    break
                payload = udp_payload(datagram)
                if payload is not None and needle in payload:
                    return {"marker": True, "rc": 0}
            return {"marker": False, "rc": 0}
        finally:
            udp.close()
    finally:
        control.close()


# logscan -------------------------------------------------------------------------------------------------------------

def logscan(text, matches, not_before):
    """Per match text {count, t_first} over the lines at or after not_before; lines without a timestamp are counted."""
    result = {m: {"count": 0, "t_first": None} for m in matches}
    unparsed = 0
    for line in text.splitlines():
        if not line.strip():
            continue
        token, _, rest = line.partition(" ")
        try:
            epoch = rfc3339_to_epoch(token)
        except ValueError:
            unparsed += 1
            continue
        if epoch < not_before:
            continue
        for match in matches:
            if match in rest:
                entry = result[match]
                entry["count"] += 1
                if entry["t_first"] is None or epoch < entry["t_first"]:
                    entry["t_first"] = epoch
    return {"matches": result, "unparsed_lines": unparsed}


# main ----------------------------------------------------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)

    serve = sub.add_parser("serve")
    serve.add_argument("--listen", required=True)
    serve.add_argument("--port", type=int, required=True)
    serve.add_argument("--interval-ms", type=int, default=100)

    meter = sub.add_parser("meter")
    meter.add_argument("--socks", required=True)
    meter.add_argument("--target", required=True)
    meter.add_argument("--duration", type=float, required=True)
    meter.add_argument("--out", required=True)

    ready = sub.add_parser("port-ready")
    ready.add_argument("--host", required=True)
    ready.add_argument("--port", type=int, required=True)
    ready.add_argument("--interval-ms", type=int, default=100)
    ready.add_argument("--timeout", type=float, default=60.0)
    ready.add_argument("--wait-drop", action="store_true")
    ready.add_argument("--out", required=True)

    sweep = sub.add_parser("sweep")
    sweep.add_argument("--socks-host", default="127.0.0.1")
    sweep.add_argument("--ports", required=True)
    sweep.add_argument("--target", required=True)
    sweep.add_argument("--expect", required=True)
    sweep.add_argument("--concurrency", type=int, default=16)
    sweep.add_argument("--batch-size", type=int, default=100)
    sweep.add_argument("--retry-failed", type=int, default=1)
    sweep.add_argument("--timeout", type=float, default=10.0)
    sweep.add_argument("--out", required=True)

    echo = sub.add_parser("udp-echo")
    echo.add_argument("--bind", required=True)
    echo.add_argument("--marker", required=True)
    echo.add_argument("--rx-log")

    probe = sub.add_parser("udp-probe")
    probe.add_argument("--socks", required=True)
    probe.add_argument("--target", required=True)
    probe.add_argument("--expect", required=True)
    probe.add_argument("--timeout", type=float, default=5.0)

    scan = sub.add_parser("logscan")
    scan.add_argument("--match", action="append", required=True)
    scan.add_argument("--not-before", type=float, required=True)
    scan.add_argument("--out", required=True)

    args = parser.parse_args(argv)
    if args.mode == "serve":
        make_server(args.listen, args.port, args.interval_ms).serve_forever()
    elif args.mode == "meter":
        write_json(args.out, run_meter(split_hostport(args.socks), split_hostport(args.target), args.duration))
    elif args.mode == "port-ready":
        write_json(args.out, port_ready(args.host, args.port, args.interval_ms, args.timeout, args.wait_drop))
    elif args.mode == "sweep":
        write_json(args.out, run_sweep(
            args.socks_host, parse_port_range(args.ports), split_hostport(args.target), args.expect,
            args.concurrency, args.batch_size, args.retry_failed, args.timeout))
    elif args.mode == "udp-echo":
        run_udp_echo(split_hostport(args.bind), args.marker, args.rx_log)
    elif args.mode == "udp-probe":
        sys.stdout.write(json.dumps(run_udp_probe(
            split_hostport(args.socks), split_hostport(args.target), args.expect, args.timeout), sort_keys=True) + "\n")
    else:
        write_json(args.out, logscan(sys.stdin.read(), args.match, args.not_before))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
