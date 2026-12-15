# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Pure helpers: names, ownership marker, DN normalisation, AD attribute decoding, Panel timestamps."""
import re
import uuid
from collections import namedtuple
from datetime import datetime, timedelta, timezone

AD_SYNC_TAG = "AD_SYNC"
FAR_FUTURE = datetime(2099, 12, 31, tzinfo=timezone.utc)
USERNAME_RE = re.compile(r"^[a-zA-Z0-9_-]{3,36}$")
ACCOUNTDISABLE = 0x2

_EPOCH_1601 = datetime(1601, 1, 1, tzinfo=timezone.utc)
_NEVER_TICKS = 0x7FFFFFFFFFFFFFFF
_GUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
_MARKER_RE = re.compile(
    r"^ad:guid=(" + _GUID + r")(?:;name=([a-z0-9_-]{3,36}))?(?:;off=(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z))?$"
)
_ISO_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,9}))?(?:Z|\+00:00)$")

Marker = namedtuple("Marker", ["guid", "name", "off"])


def panel_username(sam):
    """sAMAccountName lowercased, dots to underscores; None when the Panel would refuse it (D-01)."""
    name = str(sam).lower().replace(".", "_")
    return name if USERNAME_RE.match(name) else None


def format_off(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def format_marker(guid, name=None, off=None):
    text = "ad:guid=" + str(guid).lower()
    if name is not None:
        text += ";name=" + name
    if off is not None:
        text += ";off=" + format_off(off)
    return text


def parse_marker(text):
    """Strict, anchored parse of the ownership marker; None for anything else (D-20)."""
    if not isinstance(text, str):
        return None
    match = _MARKER_RE.match(text)
    if not match:
        return None
    guid, name, off = match.groups()
    off_dt = None
    if off is not None:
        try:
            off_dt = parse_panel_iso(off)
        except ValueError:
            return None
    return Marker(guid.lower(), name, off_dt)


def panel_iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def parse_panel_iso(text):
    match = _ISO_RE.match(text) if isinstance(text, str) else None
    if not match:
        raise ValueError("not a Panel timestamp: %r" % (text,))
    year, month, day, hour, minute, second, frac = match.groups()
    micro = int((frac or "0").ljust(6, "0")[:6])
    return datetime(int(year), int(month), int(day), int(hour), int(minute), int(second), micro, tzinfo=timezone.utc)


def guid_from_bytes(raw):
    raw = bytes(raw)
    if len(raw) != 16:
        raise ValueError("objectGUID must be 16 bytes, got %d" % len(raw))
    return str(uuid.UUID(bytes_le=raw))


def _as_int(raw):
    if isinstance(raw, (bytes, bytearray)):
        raw = bytes(raw).decode("ascii", "replace")
    return int(str(raw).strip())


def account_expires(raw):
    """FILETIME ticks (bytes or str) -> aware UTC datetime truncated to microseconds; None means never."""
    ticks = _as_int(raw)
    if ticks <= 0 or ticks == _NEVER_TICKS:
        return None
    try:
        return _EPOCH_1601 + timedelta(microseconds=ticks // 10)
    except OverflowError:
        return None


def uac_disabled(raw):
    return _as_int(raw) & ACCOUNTDISABLE != 0


_SPECIALS = ',+"\\<>;='


def _split_unescaped(text, sep):
    parts, cur, i = [], [], 0
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            if i + 1 >= len(text):
                raise ValueError("DN has a dangling escape")
            cur.append(text[i:i + 2])
            i += 2
            continue
        if ch == sep:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
        i += 1
    parts.append("".join(cur))
    return parts


def _unescape(value):
    out = bytearray()
    i = 0
    while i < len(value):
        ch = value[i]
        if ch == "\\":
            nxt = value[i + 1:i + 3]
            if len(nxt) == 2 and all(c in "0123456789abcdefABCDEF" for c in nxt):
                out.append(int(nxt, 16))
                i += 3
                continue
            out.extend(value[i + 1].encode("utf-8"))
            i += 2
            continue
        out.extend(ch.encode("utf-8"))
        i += 1
    return bytes(out).decode("utf-8", "replace")


def _escape(value):
    out = []
    for i, ch in enumerate(value):
        if ch in _SPECIALS or (ch == "#" and i == 0) or (ch == " " and i in (0, len(value) - 1)):
            out.append("\\%02x" % ord(ch))
        else:
            out.append(ch)
    return "".join(out)


def normalize_dn(text):
    """Canonical comparison form of a DN (D-03); ValueError on an empty or malformed DN."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("DN is empty")
    rdns = []
    for rdn in _split_unescaped(text, ","):
        avas = []
        for ava in _split_unescaped(rdn, "+"):
            pieces = _split_unescaped(ava, "=")
            if len(pieces) < 2:
                raise ValueError("DN component without '=': %r" % ava)
            attr = pieces[0].strip().casefold()
            if not attr:
                raise ValueError("DN component with an empty attribute type: %r" % ava)
            value = "=".join(pieces[1:]).lstrip(" ")
            bare = value.rstrip(" ")
            if len(bare) < len(value) and (len(bare) - len(bare.rstrip("\\"))) % 2 == 1:
                bare += " "  # an escaped trailing space is data, not padding
            value = bare
            avas.append(attr + "=" + _escape(_unescape(value).casefold()))
        rdns.append("+".join(sorted(avas)))
    return ",".join(rdns)
