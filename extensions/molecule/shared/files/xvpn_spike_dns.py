#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Rebinding DNS stub of the spike-v11 scenario (D-02 fixture, stdlib only, never recurses).

Usage: xvpn_spike_dns.py --listen ADDR --port N --log FILE [--ttl SECONDS] [--record NAME=IPV4 ...]
                         [--cycle NAME=IP1,IP2,... ...]

An A query for a --record name always gets its single address. An A query for a --cycle name gets the next address of
its list in turn (one counter per name, advanced only by A queries, never by AAAA). Other query types for a known name
get NOERROR with zero answers, unknown names get NXDOMAIN. The answer TTL is --ttl (default 0). Every query appends
one line "name TYPE answer" (answer "-" for none) to the log, flushed at once, so a test can count A queries per name.
Malformed packets are dropped.
"""
import argparse
import socket
import struct
import sys


def parse_question(data):
    """Return (name, qtype, end offset of the question) or None for a malformed packet."""
    if len(data) < 17:
        return None
    flags = struct.unpack("!H", data[2:4])[0]
    if flags & 0x8000:
        return None
    if struct.unpack("!H", data[4:6])[0] != 1:
        return None
    labels = []
    pos = 12
    while True:
        if pos >= len(data):
            return None
        size = data[pos]
        if size == 0:
            pos += 1
            break
        if size & 0xC0 or pos + 1 + size > len(data):
            return None
        labels.append(data[pos + 1:pos + 1 + size].decode("ascii", "replace").lower())
        pos += 1 + size
    if pos + 4 > len(data):
        return None
    qtype = struct.unpack("!H", data[pos:pos + 2])[0]
    return ".".join(labels), qtype, pos + 4


def build_reply(data, qend, rcode, address, ttl=0):
    flags = 0x8000 | 0x0400 | (data[2] & 0x01) << 8 | rcode
    head = data[:2] + struct.pack("!HHHHH", flags, 1, 1 if address else 0, 0, 0)
    reply = head + data[12:qend]
    if address:
        reply += b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, ttl, 4) + socket.inet_aton(address)
    return reply


def make_state(records, cycles):
    """records: ["NAME=IP", ...]; cycles: ["NAME=IP1,IP2,...", ...]."""
    state = {"records": {}, "cycles": {}, "counters": {}}
    for item in records:
        name, _, address = item.partition("=")
        socket.inet_aton(address)
        state["records"][name.lower().rstrip(".")] = address
    for item in cycles:
        name, _, addresses = item.partition("=")
        listed = [a for a in addresses.split(",") if a]
        if not listed:
            raise ValueError("--cycle needs at least one address: " + item)
        for address in listed:
            socket.inet_aton(address)
        key = name.lower().rstrip(".")
        state["cycles"][key] = listed
        state["counters"][key] = 0
    return state


def next_answer(state, name, qtype):
    """Return (rcode, address or None); the cycle counter advances only on an A query."""
    if name in state["records"]:
        return (0, state["records"][name]) if qtype == 1 else (0, None)
    if name in state["cycles"]:
        if qtype != 1:
            return 0, None
        listed = state["cycles"][name]
        address = listed[state["counters"][name] % len(listed)]
        state["counters"][name] += 1
        return 0, address
    return 3, None


def log_line(name, qtype, address):
    label = {1: "A", 28: "AAAA"}.get(qtype, "TYPE%d" % qtype)
    return "%s %s %s" % (name, label, address or "-")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listen", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--log", required=True)
    parser.add_argument("--ttl", type=int, default=0)
    parser.add_argument("--record", action="append", default=[])
    parser.add_argument("--cycle", action="append", default=[])
    args = parser.parse_args()
    state = make_state(args.record, args.cycle)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((args.listen, args.port))
    with open(args.log, "a", buffering=1, encoding="ascii", errors="backslashreplace") as log:
        while True:
            data, peer = sock.recvfrom(2048)
            parsed = parse_question(data)
            if parsed is None:
                continue
            name, qtype, qend = parsed
            rcode, address = next_answer(state, name, qtype)
            log.write(log_line(name, qtype, address) + "\n")
            log.flush()
            sock.sendto(build_reply(data, qend, rcode, address, args.ttl), peer)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
