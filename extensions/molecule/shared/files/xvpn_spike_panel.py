#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Panel API helper of the phase 6 spike (stdlib only; tracer subset, plan 06-02 completes it).

Usage: xvpn_spike_panel.py [--base-url URL] --token-file FILE call --method M --path P [--body-file F] [--out F]
       xvpn_spike_panel.py [--base-url URL] --token-file FILE create-users --count N --prefix P --squad-uuid U --out F

The API token is read from a file, never from argv or the environment. The base URL must be loopback (the same rule as
plugins/module_utils/remnawave.py). `call` writes {"status": int, "body": json} to --out (0600) or to stdout; the
other subcommands write only to a 0600 file. create-users writes a list of {id, username, uuid, vlessUuid, shortUuid}
and is meant for a file under /var/lib/xvpn-spike/private/, which never leaves the VM.
"""
import argparse
import datetime
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

LOOPBACK_HOSTS = ("localhost", "::1")
USER_KEYS = ("id", "username", "uuid", "vlessUuid", "shortUuid")


def is_loopback(url):
    """True when the URL host is loopback (127.0.0.0/8, ::1, localhost)."""
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host in LOOPBACK_HOSTS:
        return True
    parts = host.split(".")
    return len(parts) == 4 and parts[0] == "127" and all(p.isdigit() for p in parts)


def allowlist(record, keys):
    """Copy of the dict record with only the listed keys (every writer of a result file goes through this)."""
    return dict((k, record[k]) for k in keys if k in record)


def write_private(path, data):
    """Write the JSON data to path with mode 0600 (created with that mode, never widened)."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.write("\n")
    os.chmod(path, 0o600)


class PanelError(Exception):
    def __init__(self, status, message):
        Exception.__init__(self, "HTTP %s: %s" % (status, message))
        self.status = status


class PanelClient(object):
    def __init__(self, base_url, token):
        self.base_url = base_url.rstrip("/")
        if not is_loopback(self.base_url):
            raise PanelError(0, "refusing a non-loopback base URL")
        self.token = token

    def headers(self):
        return {
            "Authorization": "Bearer " + self.token,
            "X-Forwarded-For": "127.0.0.1",
            "X-Forwarded-Proto": "https",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def request(self, method, path, body=None):
        """Return (status, parsed JSON or None). HTTP errors are returned, not raised; connection errors raise."""
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.base_url + path, data=data, method=method.upper(), headers=self.headers())
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                status, text = resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            status, text = exc.code, exc.read().decode("utf-8", "replace")
        except (urllib.error.URLError, OSError) as exc:
            raise PanelError(0, "cannot reach the Panel: %s" % getattr(exc, "reason", exc.__class__.__name__))
        try:
            return status, (json.loads(text) if text else None)
        except ValueError:
            return status, None


def read_token(path):
    with open(path, "r") as handle:
        token = handle.read().strip()
    if not token:
        raise PanelError(0, "the token file is empty")
    return token


def expiry():
    when = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)
    return when.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def cmd_call(client, args):
    body = None
    if args.body_file:
        with open(args.body_file, "r") as handle:
            body = json.load(handle)
    status, payload = client.request(args.method, args.path, body)
    result = {"status": status, "body": payload}
    if args.out:
        write_private(args.out, result)
    else:
        json.dump(result, sys.stdout)
        sys.stdout.write("\n")
    return 0


def cmd_create_users(client, args):
    users = []
    for index in range(args.count):
        body = {
            "username": "%s%04d" % (args.prefix, index),
            "expireAt": expiry(),
            "activeInternalSquads": [args.squad_uuid],
        }
        status, payload = client.request("POST", "/api/users", body)
        if status not in (200, 201) or not isinstance(payload, dict) or not isinstance(payload.get("response"), dict):
            raise PanelError(status, "POST /api/users did not create user %d" % index)
        users.append(allowlist(payload["response"], USER_KEYS))
    write_private(args.out, users)
    print("created %d users" % len(users))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    parser.add_argument("--token-file", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    call = sub.add_parser("call")
    call.add_argument("--method", required=True)
    call.add_argument("--path", required=True)
    call.add_argument("--body-file")
    call.add_argument("--out")
    call.set_defaults(func=cmd_call)
    create = sub.add_parser("create-users")
    create.add_argument("--count", type=int, required=True)
    create.add_argument("--prefix", required=True)
    create.add_argument("--squad-uuid", required=True)
    create.add_argument("--out", required=True)
    create.set_defaults(func=cmd_create_users)
    args = parser.parse_args(argv)
    try:
        client = PanelClient(args.base_url, read_token(args.token_file))
        return args.func(client, args)
    except (PanelError, OSError, ValueError) as exc:
        sys.stderr.write("xvpn_spike_panel: %s\n" % exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
