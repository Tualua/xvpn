#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Parser of the Xray access log of the node (stdlib only), phase 6 spike.

Usage: xvpn_spike_accesslog.py [--dest-filter TEXT] [--json] < access.log

The node runs Xray under s6, whose log process (s6-log) may prefix a line with a TAI64N label: the character @ followed
by 24 hex digits (it starts @4000 for current dates). parse_line strips such a label and any leading Xray timestamp.
An access line looks like
    2026/12/08 10:00:00.000000 from tcp:1.2.3.4:5555 accepted tcp:10.77.0.2:18090 [vless-reality-node >> DIRECT] email: 12
with the email part optional. parse_line returns a dict with src, dest, inbound, outbound, email (None when absent)
or None for any other line. The CLI keeps the lines whose dest contains --dest-filter and prints them: one JSON list
with --json, otherwise one "src dest inbound outbound email" line per record.
"""
import argparse
import json
import string
import sys

TAI64N_LENGTH = 25  # "@" + 24 hex digits
ROUTE_SEPARATORS = (" >> ", " -> ")


def strip_tai64n(line):
    """Drop a leading TAI64N label (@ and 24 hex digits followed by a space)."""
    head, _, rest = line.partition(" ")
    if len(head) == TAI64N_LENGTH and head[0] == "@" and all(c in string.hexdigits for c in head[1:]):
        return rest
    return line


def parse_line(line):
    """Return {src, dest, inbound, outbound, email} for an access line, None for anything else."""
    text = strip_tai64n(line.strip())
    marker = " accepted "
    pos = text.find(marker)
    if pos < 0:
        return None
    before, after = text[:pos], text[pos + len(marker):]
    src = before.rsplit("from ", 1)[1].strip() if "from " in before else ""
    email = None
    if " email: " in after:
        after, _, tail = after.partition(" email: ")
        email = tail.strip() or None
    dest, inbound, outbound = after.strip(), "", ""
    if " [" in after:
        dest, _, reason = after.partition(" [")
        dest = dest.strip()
        reason = reason.rstrip().rstrip("]")
        for separator in ROUTE_SEPARATORS:
            if separator in reason:
                inbound, _, outbound = reason.partition(separator)
                break
        else:
            inbound = reason
    return {"src": src, "dest": dest, "inbound": inbound.strip(), "outbound": outbound.strip(), "email": email}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dest-filter", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    records = []
    for line in sys.stdin:
        record = parse_line(line)
        if record is not None and args.dest_filter in record["dest"]:
            records.append(record)
    if args.json:
        json.dump(records, sys.stdout)
        sys.stdout.write("\n")
    else:
        for record in records:
            sys.stdout.write("%(src)s %(dest)s %(inbound)s %(outbound)s %(email)s\n" % record)
    return 0


if __name__ == "__main__":
    sys.exit(main())
