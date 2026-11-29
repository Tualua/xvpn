#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Tiny UDP DNS responder for the selfsteal gate and the node-vm stand (stdlib only, never recurses).

Usage: xvpn_lan_dns.py --listen ADDR --port N --log FILE --record NAME=IPV4 [--record ...]

An A query for a recorded name (lowercase, trailing dot stripped) is answered with TTL 5. Other query types for a
recorded name get NOERROR with zero answers, unknown names get NXDOMAIN. Every query name is appended to the log,
lowercase, one per line, flushed at once. Malformed packets are dropped.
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


def build_reply(data, qend, rcode, address):
    flags = 0x8000 | 0x0400 | (data[2] & 0x01) << 8 | rcode
    head = data[:2] + struct.pack("!HHHHH", flags, 1, 1 if address else 0, 0, 0)
    reply = head + data[12:qend]
    if address:
        reply += b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 5, 4) + socket.inet_aton(address)
    return reply


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listen", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--log", required=True)
    parser.add_argument("--record", action="append", default=[])
    args = parser.parse_args()
    records = {}
    for item in args.record:
        name, _, address = item.partition("=")
        socket.inet_aton(address)
        records[name.lower().rstrip(".")] = address
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((args.listen, args.port))
    with open(args.log, "a", buffering=1, encoding="ascii") as log:
        while True:
            data, peer = sock.recvfrom(2048)
            parsed = parse_question(data)
            if parsed is None:
                continue
            name, qtype, qend = parsed
            log.write(name + "\n")
            log.flush()
            if name not in records:
                reply = build_reply(data, qend, 3, None)
            elif qtype == 1:
                reply = build_reply(data, qend, 0, records[name])
            else:
                reply = build_reply(data, qend, 0, None)
            sock.sendto(reply, peer)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
