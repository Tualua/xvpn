# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Remnawave Panel API client on urllib (no Ansible imports; contract of Panel 3.4.11)."""
import json
import math
import socket
import ssl
import urllib.error
import urllib.request
from urllib.parse import quote, urlparse

from .model import PanelUser, Squad, SyncAbort
from .names import parse_panel_iso

USERS_STREAM_CURSOR_PARAM = "cursor"
PAGE_SIZE = 1000
TOTAL_GUARD = 200000
MAX_PAGES = int(math.ceil(TOTAL_GUARD / float(PAGE_SIZE))) + 2
STATUSES = ("ACTIVE", "DISABLED", "LIMITED", "EXPIRED")
_LOOPBACK_HOSTS = ("localhost", "::1")


class PanelError(Exception):
    def __init__(self, status, code, message):
        Exception.__init__(self, "Panel API error %s %s: %s" % (status, code, message))
        self.status = status
        self.code = code
        self.message = message


class PanelContractError(PanelError):
    def __init__(self, message):
        PanelError.__init__(self, 0, "CONTRACT", message)


def _is_loopback(host):
    host = (host or "").strip("[]").lower()
    if host in _LOOPBACK_HOSTS:
        return True
    parts = host.split(".")
    return len(parts) == 4 and parts[0] == "127" and all(p.isdigit() for p in parts)


def _contract(message):
    return PanelContractError("Panel contract: " + message)


def parse_user(raw):
    """Strict parse of one Panel user; shortUuid and subscriptionUrl are dropped here (D-15)."""
    if not isinstance(raw, dict):
        raise _contract("a user is not an object")
    uid = raw.get("id")
    if isinstance(uid, bool) or not isinstance(uid, int):
        raise _contract("a user without a numeric id")
    if not isinstance(raw.get("username"), str):
        raise _contract("user %s has no username" % uid)
    if raw.get("status") not in STATUSES:
        raise _contract("user %s has an unknown status" % uid)
    try:
        expire_at = parse_panel_iso(raw.get("expireAt"))
    except ValueError:
        raise _contract("user %s has an invalid expireAt" % uid)
    for key in ("description", "tag"):
        if raw.get(key) is not None and not isinstance(raw.get(key), str):
            raise _contract("user %s has a non-string %s" % (uid, key))
    squads = raw.get("activeInternalSquads")
    if not isinstance(squads, list):
        raise _contract("user %s has no activeInternalSquads" % uid)
    uuids = []
    for squad in squads:
        if not isinstance(squad, dict) or not isinstance(squad.get("uuid"), str):
            raise _contract("user %s has a malformed squad entry" % uid)
        uuids.append(squad["uuid"])
    return PanelUser(
        id=uid,
        username=raw["username"],
        status=raw["status"],
        expire_at=expire_at,
        description=raw.get("description"),
        tag=raw.get("tag"),
        squads=frozenset(uuids),
    )


class PanelClient(object):
    def __init__(self, url, token, timeout=30, ca_file=None):
        self.url = url.rstrip("/")
        self.timeout = timeout
        parsed = urlparse(self.url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise SyncAbort("config", "panel url %s is not a valid http(s) URL" % self.url)
        if parsed.scheme == "http" and not _is_loopback(parsed.hostname):
            raise SyncAbort("config", "refusing to send the API token over plain http to a non-loopback host")
        self._token = token
        self._context = None
        if parsed.scheme == "https":
            self._context = ssl.create_default_context(cafile=ca_file)

    def _headers(self):
        return {
            "Authorization": "Bearer " + self._token,
            "X-Forwarded-For": "127.0.0.1",
            "X-Forwarded-Proto": "https",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def _request(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(self.url + path, data=data, method=method, headers=self._headers())
        try:
            with urllib.request.urlopen(request, timeout=self.timeout, context=self._context) as resp:
                text = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            code, message = None, None
            try:
                payload = json.loads(exc.read().decode("utf-8", "replace"))
                code = payload.get("errorCode")
                message = payload.get("message")
            except (ValueError, AttributeError):
                pass
            raise PanelError(exc.code, code, message)
        except (socket.timeout, TimeoutError):
            raise PanelError(0, "TIMEOUT", "no answer from %s within %s s" % (self.url, self.timeout))
        except Exception as exc:  # URLError, ConnectionError, SSL errors: text without request headers
            reason = getattr(exc, "reason", None) or exc.__class__.__name__
            raise PanelError(0, "CONNECTION", "cannot reach %s: %s" % (self.url, reason))
        if not text:
            return None
        try:
            payload = json.loads(text)
        except ValueError:
            raise PanelContractError("Panel contract: Panel answered with non-JSON content")
        if isinstance(payload, dict) and "response" in payload:
            return payload["response"]
        return payload

    def read_squads(self):
        data = self._request("GET", "/api/internal-squads") or {}
        squads = {}
        for item in data.get("internalSquads") or []:
            if not isinstance(item, dict) or not isinstance(item.get("uuid"), str) or not isinstance(item.get("name"), str):
                raise _contract("internal-squads returned a malformed squad")
            inbounds = item.get("inbounds")
            squads[item["name"]] = Squad(item["uuid"], item["name"], len(inbounds) if isinstance(inbounds, list) else 0)
        return squads

    def read_users(self):
        users, seen_cursors, cursor, pages = {}, set(), None, 0
        while True:
            pages += 1
            if pages > MAX_PAGES:
                raise _contract(
                    "users/stream returned more than %d pages (more than %d users); refusing to truncate"
                    % (MAX_PAGES - 2, TOTAL_GUARD)
                )
            path = "/api/users/stream?size=%d" % PAGE_SIZE
            if cursor is not None:
                path += "&%s=%s" % (USERS_STREAM_CURSOR_PARAM, quote(cursor, safe=""))
            data = self._request("GET", path) or {}
            for raw in data.get("users") or []:
                user = parse_user(raw)
                users[user.id] = user
            if not data.get("hasMore"):
                break
            nxt = data.get("nextCursor")
            if nxt is None or nxt == "":
                raise _contract("users/stream says hasMore but returned no nextCursor")
            nxt = str(nxt)
            if nxt in seen_cursors:
                raise _contract("users/stream repeated the cursor %s" % nxt)
            seen_cursors.add(nxt)
            cursor = nxt
        return tuple(users[k] for k in sorted(users))

    def create_user(self, payload):
        data = self._request("POST", "/api/users", payload)
        return parse_user(data)
