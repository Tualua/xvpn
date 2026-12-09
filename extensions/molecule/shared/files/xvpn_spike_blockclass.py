#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Block classifier of the C3 matrix of the phase 6 spike (stdlib only).

Usage: xvpn_spike_blockclass.py --cells-json JSON --block-text TEXT < node-xray-log

JSON is a list of cells {"id", "email", "dest", "pick"} in the order they were executed (pick is "first", the default,
or "last"; dest is host:port as the client sent it). For every cell the first (or last) access line at or after the line
of the previous cell with the same email and a destination equal to tcp:dest is its own access line. The window of a
cell runs from that line to the access line of the next cell that has one, or to the end of the log. The result is one
JSON object {id: {"block", "outbound", "block_lines"}}:
  routing   the own access line went to the outbound BLOCK
  dial      the own access line went to a freedom outbound (DIRECT or DIRECT-*) and a line of the window contains the
            fixed text of the freedom final-rule block message (--block-text)
  none      the own access line exists without either
  no-entry  the cell has no access line of its own (the request never reached the node: a harness class)
block_lines holds at most 3 lines of the window that contain the text, trimmed to 300 characters. The classification never
looks at a curl exit code.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import xvpn_spike_accesslog as accesslog  # noqa: E402

MAX_BLOCK_LINES = 3
MAX_LINE_CHARS = 300


def dest_matches(record_dest, cell_dest):
    """True when the access-line destination (tcp:host:port) is the host:port the client sent."""
    return record_dest == cell_dest or record_dest.endswith(":" + cell_dest)


def find_line(records, cell, start):
    """Index into records of the own access line of the cell at or after start, None when there is none."""
    hits = [
        i for i in range(start, len(records))
        if records[i][1]["email"] == cell["email"] and dest_matches(records[i][1]["dest"], cell["dest"])
    ]
    if not hits:
        return None
    return hits[-1] if cell.get("pick") == "last" else hits[0]


def classify(lines, cells, block_text):
    """Return {id: {block, outbound, block_lines}} for the cells in execution order."""
    records = []
    for number, line in enumerate(lines):
        parsed = accesslog.parse_line(line)
        if parsed is not None:
            records.append((number, parsed))
    found = []
    start = 0
    for cell in cells:
        index = find_line(records, cell, start)
        found.append(index)
        if index is not None and cell.get("pick") != "last":
            start = index + 1
    result = {}
    for position, cell in enumerate(cells):
        index = found[position]
        if index is None:
            result[cell["id"]] = {"block": "no-entry", "outbound": None, "block_lines": []}
            continue
        number, record = records[index]
        end = len(lines)
        for later in found[position + 1:]:
            if later is not None and records[later][0] > number:
                end = records[later][0]
                break
        window = [text.rstrip("\n") for text in lines[number + 1:end] if block_text in text]
        block_lines = [text[:MAX_LINE_CHARS] for text in window[:MAX_BLOCK_LINES]]
        outbound = record["outbound"]
        if outbound == "BLOCK":
            block = "routing"
        elif outbound.startswith("DIRECT") and window:
            block = "dial"
        else:
            block = "none"
        result[cell["id"]] = {"block": block, "outbound": outbound, "block_lines": block_lines}
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cells-json", required=True)
    parser.add_argument("--block-text", required=True)
    args = parser.parse_args(argv)
    cells = json.loads(args.cells_json)
    result = classify(sys.stdin.read().splitlines(), cells, args.block_text)
    json.dump(result, sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
