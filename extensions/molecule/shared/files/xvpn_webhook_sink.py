#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Tiny HTTP webhook sink for the VM test stands (stdlib only, TEST STAND ONLY).

Usage: xvpn_webhook_sink.py --port N --log FILE [--bind ADDR]

Every POST is appended to the log as one line "<content-type>TAB<body>" (CR and LF in the body are replaced by a
space, so one request is always one line) and answered with 204. Any other method gets 405.
"""
import argparse
import http.server


class Handler(http.server.BaseHTTPRequestHandler):
    log_path = ""

    def do_POST(self):  # noqa: N802 (http.server naming)
        length = int(self.headers.get("Content-Length", "0") or "0")
        body = self.rfile.read(length).decode("utf-8", "replace")
        body = body.replace("\r", " ").replace("\n", " ")
        ctype = self.headers.get("Content-Type", "")
        with open(self.log_path, "a", encoding="utf-8") as handle:
            handle.write("%s\t%s\n" % (ctype, body))
            handle.flush()
        self.send_response(204)
        self.end_headers()

    def do_GET(self):  # noqa: N802
        self.send_response(405)
        self.end_headers()

    def log_message(self, fmt, *args):
        return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--log", required=True)
    args = parser.parse_args()
    Handler.log_path = args.log
    server = http.server.HTTPServer((args.bind, args.port), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
