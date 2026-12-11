#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Panel API helper of the phase 6 spike (stdlib only).

Usage: xvpn_spike_panel.py [--base-url URL] --token-file FILE call --method M --path P [--body-file F] [--out F]
                           [--header-browser] [--status-only]
       xvpn_spike_panel.py [--base-url URL] login --username U --password-file F --out F
       xvpn_spike_panel.py [--base-url URL] --token-file FILE create-users --count N --prefix P --squad-uuid U --out F
                           [--timing-out F] [--max-attempts N] [--backoff-base S] [--max-total-seconds S]
       xvpn_spike_panel.py [--base-url URL] --token-file FILE get-profile --name N --out F
       xvpn_spike_panel.py [--base-url URL] --token-file FILE patch-profile --uuid U --config-file F --timing-out F

Secrets (API token, admin password) are read from files, never from argv or the environment. The base URL must be
loopback (the same rule as plugins/module_utils/remnawave.py). `call` writes {"status": int, "body": json} (or only
{"status": int} with --status-only) to --out (0600) or to stdout; the other subcommands write only to 0600 files.
create-users writes a list of {id, username, uuid, vlessUuid, shortUuid} and is meant for a file under
/var/lib/xvpn-spike/private/, which never leaves the VM. Its timing file and the patch-profile timing file hold
numbers only.
"""
import argparse
import datetime
import json
import os
import sys
import time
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
    def __init__(self, base_url, token=None):
        self.base_url = base_url.rstrip("/")
        if not is_loopback(self.base_url):
            raise PanelError(0, "refusing a non-loopback base URL")
        self.token = token

    def headers(self, extra=None):
        result = {
            "X-Forwarded-For": "127.0.0.1",
            "X-Forwarded-Proto": "https",
            "Accept": "application/json",
        }
        if self.token:
            result["Authorization"] = "Bearer " + self.token
        if extra:
            result.update(extra)
        return result

    def request_ex(self, method, path, body=None, extra_headers=None, timeout=30):
        """Return (status, parsed JSON or None, response headers, bytes sent). HTTP errors are returned, not raised.

        The body is serialized compactly; connection errors raise PanelError.
        """
        data = None if body is None else json.dumps(body, separators=(",", ":")).encode("utf-8")
        headers = self.headers(extra_headers)
        if data is not None:
            headers["Content-Type"] = "application/json"  # a bodiless request with this header is refused by Fastify
        req = urllib.request.Request(self.base_url + path, data=data, method=method.upper(), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status, text, resp_headers = resp.status, resp.read().decode("utf-8", "replace"), resp.headers
        except urllib.error.HTTPError as exc:
            status, text, resp_headers = exc.code, exc.read().decode("utf-8", "replace"), exc.headers
        except (urllib.error.URLError, OSError) as exc:
            raise PanelError(0, "cannot reach the Panel: %s" % getattr(exc, "reason", exc.__class__.__name__))
        try:
            payload = json.loads(text) if text else None
        except ValueError:
            payload = None
        return status, payload, resp_headers, (0 if data is None else len(data))

    def request(self, method, path, body=None, extra_headers=None):
        """Return (status, parsed JSON or None)."""
        status, payload, _, _ = self.request_ex(method, path, body, extra_headers)
        return status, payload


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
    extra = {"X-Remnawave-Client-Type": "browser"} if args.header_browser else None
    status, payload = client.request(args.method, args.path, body, extra)
    result = {"status": status} if args.status_only else {"status": status, "body": payload}
    if args.out:
        write_private(args.out, result)
    else:
        json.dump(result, sys.stdout)
        sys.stdout.write("\n")
    return 0


def cmd_login(client, args):
    with open(args.password_file, "r") as handle:
        password = handle.read().strip()
    if not password:
        raise PanelError(0, "the password file is empty")
    status, payload = client.request("POST", "/api/auth/login", {"username": args.username, "password": password})
    if status not in (200, 201):
        raise PanelError(status, "POST /api/auth/login was refused")
    response = payload.get("response") if isinstance(payload, dict) else None
    token = response.get("accessToken") if isinstance(response, dict) else None
    if not token:
        raise PanelError(status, "the login answer has no response.accessToken")
    fd = os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(token + "\n")
    os.chmod(args.out, 0o600)
    return 0


def retry_after_seconds(headers):
    """Seconds from a Retry-After header (capped at 30), None when absent or not a number."""
    value = headers.get("Retry-After") if headers is not None else None
    try:
        return min(float(value), 30.0) if value is not None else None
    except ValueError:
        return None


def cmd_create_users(client, args):
    started = time.monotonic()
    deadline = started + args.max_total_seconds
    users = []
    stats = {"http_429": 0, "retries": 0, "http_other_errors": 0, "budget_exhausted": 0}
    first_error_status = None
    exhausted = False
    for index in range(args.count):
        body = {
            "username": "%s%04d" % (args.prefix, index),
            "expireAt": expiry(),
            "activeInternalSquads": [u for u in args.squad_uuid.split(",") if u],
        }
        for attempt in range(args.max_attempts):
            if time.monotonic() >= deadline:
                exhausted = True
                break
            status, payload, headers, _ = client.request_ex("POST", "/api/users", body)
            response = payload.get("response") if isinstance(payload, dict) else None
            if status in (200, 201) and isinstance(response, dict):
                users.append(allowlist(response, USER_KEYS))
                break
            if first_error_status is None:
                first_error_status = status
            if status != 429:
                stats["http_other_errors"] += 1
                break
            stats["http_429"] += 1
            if attempt + 1 >= args.max_attempts:
                break
            stats["retries"] += 1
            wait = retry_after_seconds(headers)
            if wait is None:
                wait = args.backoff_base * (2 ** attempt)
            time.sleep(max(0.0, min(wait, deadline - time.monotonic())))
        if exhausted:
            break
    ids = [u.get("id") for u in users if isinstance(u.get("id"), int)]
    timing = {
        "requested": args.count,
        "created": len(users),
        "failed": args.count - len(users),
        "seconds_total": round(time.monotonic() - started, 3),
        "http_429": stats["http_429"],
        "retries": stats["retries"],
        "http_other_errors": stats["http_other_errors"],
        "budget_exhausted": 1 if exhausted else 0,
        "first_error_status": first_error_status,
        "first_id": ids[0] if ids else None,
        "last_id": ids[-1] if ids else None,
    }
    write_private(args.out, users)
    if args.timing_out:
        write_private(args.timing_out, timing)
    print("created %d of %d users" % (len(users), args.count))
    return 0 if (len(users) == args.count or args.allow_partial) else 1


def cmd_get_profile(client, args):
    status, payload = client.request("GET", "/api/config-profiles")
    response = payload.get("response") if isinstance(payload, dict) else None
    profiles = response.get("configProfiles") if isinstance(response, dict) else None
    if status != 200 or not isinstance(profiles, list):
        raise PanelError(status, "GET /api/config-profiles did not return a profile list")
    for profile in profiles:
        if isinstance(profile, dict) and profile.get("name") == args.name:
            write_private(args.out, profile)
            return 0
    raise PanelError(status, "no config profile named %s" % args.name)


def cmd_patch_profile(client, args):
    with open(args.config_file, "r") as handle:
        config = json.load(handle)
    t_sent = time.time()
    # A 20k-entry profile takes longer than the default 30 s request timeout to be validated and stored.
    status, payload, _, sent = client.request_ex(
        "PATCH", "/api/config-profiles", {"uuid": args.uuid, "config": config}, timeout=300
    )
    t_returned = time.time()
    # Only a short code of a refused request is kept (D-13 body limit probe); never the response body.
    error_code = None
    if status not in (200, 201) and isinstance(payload, dict):
        code = payload.get("errorCode", payload.get("code", payload.get("error")))
        error_code = str(code)[:60] if code is not None else None
    write_private(
        args.timing_out,
        {"t_sent": t_sent, "t_returned": t_returned, "http_status": status, "body_bytes": sent, "error_code": error_code},
    )
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    parser.add_argument("--token-file")
    sub = parser.add_subparsers(dest="command", required=True)
    call = sub.add_parser("call")
    call.add_argument("--method", required=True)
    call.add_argument("--path", required=True)
    call.add_argument("--body-file")
    call.add_argument("--out")
    call.add_argument("--header-browser", action="store_true")
    call.add_argument("--status-only", action="store_true")
    call.set_defaults(func=cmd_call)
    login = sub.add_parser("login")
    login.add_argument("--username", required=True)
    login.add_argument("--password-file", required=True)
    login.add_argument("--out", required=True)
    login.set_defaults(func=cmd_login)
    create = sub.add_parser("create-users")
    create.add_argument("--count", type=int, required=True)
    create.add_argument("--prefix", required=True)
    create.add_argument("--squad-uuid", required=True, help="one squad uuid or several separated by commas")
    create.add_argument("--out", required=True)
    create.add_argument("--timing-out")
    create.add_argument("--allow-partial", action="store_true")
    create.add_argument("--max-attempts", type=int, default=6)
    create.add_argument("--backoff-base", type=float, default=1.0)
    create.add_argument("--max-total-seconds", type=float, default=1500.0)
    create.set_defaults(func=cmd_create_users)
    get = sub.add_parser("get-profile")
    get.add_argument("--name", required=True)
    get.add_argument("--out", required=True)
    get.set_defaults(func=cmd_get_profile)
    patch = sub.add_parser("patch-profile")
    patch.add_argument("--uuid", required=True)
    patch.add_argument("--config-file", required=True)
    patch.add_argument("--timing-out", required=True)
    patch.set_defaults(func=cmd_patch_profile)
    args = parser.parse_args(argv)
    if args.command != "login" and not args.token_file:
        parser.error("--token-file is required for %s" % args.command)
    try:
        client = PanelClient(args.base_url, None if args.command == "login" else read_token(args.token_file))
        return args.func(client, args)
    except (PanelError, OSError, ValueError) as exc:
        sys.stderr.write("xvpn_spike_panel: %s\n" % exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
