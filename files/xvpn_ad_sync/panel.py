# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Remnawave Panel API client on urllib (no Ansible imports; contract of Panel 3.4.11)."""
import json
import math
import socket
import ssl
import time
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
RETRY_STATUSES = (429, 502, 503, 504)
RETRY_DELAYS = (1, 2, 4)
RETRY_AFTER_CAP = 30
MAX_MESSAGE = 300
UPDATE_FIELDS = ("activeInternalSquads", "expireAt", "description")


class PanelError(Exception):
    def __init__(self, status, code, message):
        Exception.__init__(self, "Panel API error %s %s: %s" % (status, code, message))
        self.status = status
        self.code = code
        self.message = message
        self.retry_after = None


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


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse every redirect: urllib would copy the Bearer token to the Location host (T-08-20)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class PanelClient(object):
    def __init__(self, url, token, timeout=30, ca_file=None, sleep=time.sleep):
        self.url = url.rstrip("/")
        self.timeout = timeout
        self._sleep = sleep
        parsed = urlparse(self.url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise SyncAbort("config", "panel url %s is not a valid http(s) URL" % self.url)
        if parsed.scheme == "http" and not _is_loopback(parsed.hostname):
            raise SyncAbort("config", "refusing to send the API token over plain http to a non-loopback host")
        self._token = token
        self._context = None
        if parsed.scheme == "https":
            self._context = ssl.create_default_context(cafile=ca_file)
        handlers = [_NoRedirect()]
        if self._context is not None:
            handlers.append(urllib.request.HTTPSHandler(context=self._context))
        self._opener = urllib.request.build_opener(*handlers)

    def _headers(self):
        return {
            "Authorization": "Bearer " + self._token,
            "X-Forwarded-For": "127.0.0.1",
            "X-Forwarded-Proto": "https",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def _once(self, method, path, body):
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(self.url + path, data=data, method=method, headers=self._headers())
        try:
            with self._opener.open(request, timeout=self.timeout) as resp:
                return resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            code, message, retry_after = None, None, None
            try:
                payload = json.loads(exc.read().decode("utf-8", "replace"))
                code = payload.get("errorCode")
                message = payload.get("message")
            except (ValueError, AttributeError):
                pass
            if not isinstance(code, str):
                code = None
            if isinstance(message, str):
                message = message[:MAX_MESSAGE]
            else:
                message = None
            header = exc.headers.get("Retry-After") if exc.headers is not None else None
            if header is not None and header.strip().isdigit():
                retry_after = int(header.strip())
            exc.close()
            error = PanelError(exc.code, code, message)
            error.retry_after = retry_after
            raise error from None
        except (socket.timeout, TimeoutError):
            raise PanelError(0, "TIMEOUT", "no answer for %s %s within %s s" % (method, path, self.timeout)) from None
        except Exception as exc:  # URLError, ConnectionError, SSL errors: path only, no headers
            reason = getattr(exc, "reason", None) or exc.__class__.__name__
            raise PanelError(0, "CONNECTION", "cannot reach the Panel for %s %s: %s" % (method, path, reason)) from None

    def _request(self, method, path, body=None):
        attempts = len(RETRY_DELAYS) if method == "GET" else 1
        attempt = 0
        while True:
            attempt += 1
            try:
                text = self._once(method, path, body)
                break
            except PanelError as exc:
                if method != "GET" or exc.status not in RETRY_STATUSES or attempt >= attempts:
                    raise
                delay = RETRY_DELAYS[attempt - 1]
                if exc.retry_after is not None:
                    delay = min(exc.retry_after, RETRY_AFTER_CAP)
                self._sleep(delay)
        if not text:
            return None
        try:
            payload = json.loads(text)
        except ValueError:
            raise _contract("Panel answered with non-JSON content") from None
        if isinstance(payload, dict) and "response" in payload:
            return payload["response"]
        return payload

    def read_squads(self):
        data = self._request("GET", "/api/internal-squads")
        if not isinstance(data, dict) or not isinstance(data.get("internalSquads"), list):
            raise _contract("internal-squads has no internalSquads list")
        squads = {}
        for item in data["internalSquads"]:
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("uuid"), str)
                or not isinstance(item.get("name"), str)
                or not isinstance(item.get("inbounds"), list)
            ):
                raise _contract("internal-squads returned a malformed squad")
            squads[item["name"]] = Squad(item["uuid"], item["name"], len(item["inbounds"]))
        return squads

    def read_profiles(self):
        data = self._request("GET", "/api/config-profiles")
        if not isinstance(data, dict) or not isinstance(data.get("configProfiles"), list):
            raise _contract("config-profiles has no configProfiles list")
        out = []
        for item in data["configProfiles"]:
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("uuid"), str)
                or not isinstance(item.get("name"), str)
                or not isinstance(item.get("config"), dict)
            ):
                raise _contract("config-profiles returned a malformed profile")
            out.append({"uuid": item["uuid"], "name": item["name"], "config": item["config"]})
        return out

    def patch_profile(self, uuid, config):
        if not isinstance(uuid, str) or not isinstance(config, dict):
            raise ValueError("patch_profile needs a uuid string and a config object")
        self._request("PATCH", "/api/config-profiles", {"uuid": uuid, "config": config})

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
            data = self._request("GET", path)
            if not isinstance(data, dict) or not isinstance(data.get("users"), list):
                raise _contract("users/stream has no users list")
            for raw in data["users"]:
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

    @staticmethod
    def _id(user_id):
        if isinstance(user_id, bool) or not isinstance(user_id, int):
            raise ValueError("a Panel user id must be an integer")
        return "%d" % user_id

    def update_user(self, user_id, fields):
        bad = [k for k in fields if k not in UPDATE_FIELDS]
        if bad:
            raise ValueError("update_user may only change %s, not %s" % (", ".join(UPDATE_FIELDS), ", ".join(sorted(bad))))
        body = {"id": int(self._id(user_id))}
        body.update(fields)
        return parse_user(self._request("PATCH", "/api/users", body))

    def disable_user(self, user_id, current_status):
        if current_status == "DISABLED":
            raise ValueError("user is already DISABLED: the Panel answers USER_ALREADY_DISABLED")
        return parse_user(self._request("POST", "/api/users/%s/actions/disable" % self._id(user_id)))

    def enable_user(self, user_id, current_status):
        if current_status != "DISABLED":
            raise ValueError("only a DISABLED user can be enabled (status is %s)" % current_status)
        return parse_user(self._request("POST", "/api/users/%s/actions/enable" % self._id(user_id)))

    def delete_user(self, user_id):
        self._request("DELETE", "/api/users/%s" % self._id(user_id))
