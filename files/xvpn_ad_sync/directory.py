# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Reads the directory through a source protocol and builds the AdState.

Source protocol (implemented by the LDAP source of plan 08-02 and by tests/unit/fake_ldap.py):

- ``read_users()`` -> dict original DN -> attrs, one entry per user-like object under the user search base;
- ``read_group(dn)`` -> attrs of the group with its complete ``member`` list, or None when it is missing or unreadable;
- ``read_entry(dn)`` -> attrs of any entry by DN, or None (plan 08-02 uses it for members outside the user index).

attrs is a dict: lowercase attribute name -> list of bytes. ``read_users`` is keyed by the ORIGINAL DN text;
``collect`` re-indexes the users by ``normalize_dn``. Base searches send the original DN text to the server.
A source may expose ``referrals`` (count of referral entries dropped by the bulk read).

The LDAP source ``LdapDirectory`` imports python-ldap lazily, so this module loads without it.
"""
import re
from collections import deque

from .model import AdState, AdUser, SyncAbort
from .names import account_expires, guid_from_bytes, normalize_dn, uac_disabled


def _first(attrs, name):
    values = attrs.get(name) or []
    return values[0] if values else None


def _text(raw):
    return raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)


def _is_user(attrs):
    classes = set(_text(c).lower() for c in attrs.get("objectclass") or [])
    return "user" in classes and "computer" not in classes


def _to_user(dn, attrs):
    guid = guid_from_bytes(_first(attrs, "objectguid"))
    sam = _text(_first(attrs, "samaccountname") or b"")
    uac = _first(attrs, "useraccountcontrol")
    expires = _first(attrs, "accountexpires")
    return AdUser(
        guid=guid,
        sam=sam,
        dn=dn,
        dn_key=normalize_dn(dn),
        enabled=not uac_disabled(uac if uac is not None else b"0"),
        expires=account_expires(expires) if expires is not None else None,
    )


PAGED_OID = "1.2.840.113556.1.4.319"
SCOPE_BASE = 0
SCOPE_SUBTREE = 2
USER_FILTER = "(&(objectClass=user)(!(objectClass=computer)))"
USER_ATTRS = ["objectGUID", "sAMAccountName", "userAccountControl", "accountExpires", "objectClass"]
MAX_PAGES = 1000
MAX_DEPTH = 32
MAX_RANGE_STEPS = 1000

_RANGE_RE = re.compile(r"^member;range=(\d+)-(\d+|\*)$")
_TOLERATED = ("NO_SUCH_OBJECT", "INSUFFICIENT_ACCESS")


def _ldap_abort(exc):
    """SyncAbort stage ad from any python-ldap exception; text from desc or class name only (T-08-10)."""
    name = type(exc).__name__
    desc = None
    if exc.args and isinstance(exc.args[0], dict):
        value = exc.args[0].get("desc")
        if isinstance(value, str):
            desc = value
    if name == "SIZELIMIT_EXCEEDED":
        return SyncAbort("ad", "LDAP size limit exceeded (%s); refusing an incomplete user list" % (desc or name))
    return SyncAbort("ad", "LDAP error: %s" % (desc or name))


def _range_key(attrs):
    """(key, start, end) of the member attribute in attrs, matched case-insensitively; end is an int or '*'."""
    for key in attrs:
        low = key.lower()
        if low == "member":
            return key, 0, "*"
        match = _RANGE_RE.match(low)
        if match:
            end = match.group(2)
            return key, int(match.group(1)), end if end == "*" else int(end)
    return None


def _lower(attrs):
    return dict((key.lower(), value) for key, value in attrs.items())


class LdapDirectory(object):
    """Directory source over python-ldap (ldaps only, CA verified, strict paging)."""

    def __init__(self, cfg, password, ldap_module=None, control_class=None):
        self.cfg = cfg
        self._password = password
        self._ldap = ldap_module
        self._control = control_class
        self._conn = None
        self.referrals = 0

    def connect(self):
        cfg = self.cfg
        if not str(cfg.ldap_uri).lower().startswith("ldaps://"):
            raise SyncAbort("config", "ldap.uri must use ldaps://")
        if self._ldap is None:
            import ldap
            from ldap.controls import SimplePagedResultsControl
            self._ldap = ldap
            if self._control is None:
                self._control = SimplePagedResultsControl
        elif self._control is None:
            from ldap.controls import SimplePagedResultsControl
            self._control = SimplePagedResultsControl
        ldap = self._ldap
        try:
            conn = ldap.initialize(cfg.ldap_uri)
            conn.set_option(ldap.OPT_REFERRALS, 0)
            conn.set_option(ldap.OPT_PROTOCOL_VERSION, 3)
            conn.set_option(ldap.OPT_NETWORK_TIMEOUT, cfg.ldap_timeout)
            conn.set_option(ldap.OPT_TIMEOUT, cfg.ldap_timeout)
            conn.set_option(ldap.OPT_X_TLS_CACERTFILE, cfg.ldap_ca_file)
            conn.set_option(ldap.OPT_X_TLS_REQUIRE_CERT, ldap.OPT_X_TLS_DEMAND)
            if hasattr(ldap, "OPT_X_TLS_PROTOCOL_MIN") and hasattr(ldap, "OPT_X_TLS_PROTOCOL_TLS1_2"):
                conn.set_option(ldap.OPT_X_TLS_PROTOCOL_MIN, ldap.OPT_X_TLS_PROTOCOL_TLS1_2)
            conn.set_option(ldap.OPT_X_TLS_NEWCTX, 0)
            conn.simple_bind_s(cfg.bind_dn, self._password)
        except SyncAbort:
            raise
        except Exception as exc:  # noqa: BLE001 - every LDAP failure becomes a fail-closed abort
            raise _ldap_abort(exc)
        self._conn = conn

    def close(self):
        conn, self._conn = self._conn, None
        if conn is not None:
            try:
                conn.unbind_s()
            except Exception:  # noqa: BLE001
                pass

    def _wrap(self, call, *args, **kwargs):
        try:
            return call(*args, **kwargs)
        except SyncAbort:
            raise
        except Exception as exc:  # noqa: BLE001
            raise _ldap_abort(exc)

    def read_users(self):
        ctrl = self._control(True, self.cfg.page_size, b"")
        result = {}
        pages = 0
        referrals = 0
        while True:
            msgid = self._wrap(
                self._conn.search_ext, self.cfg.user_search_base, SCOPE_SUBTREE, USER_FILTER, USER_ATTRS,
                serverctrls=[ctrl],
            )
            _rtype, data, _rmsgid, ctrls = self._wrap(self._conn.result3, msgid)
            pages += 1
            for dn, attrs in data:
                if dn is None:
                    referrals += 1
                else:
                    result[dn] = _lower(attrs)
            paged = [c for c in (ctrls or []) if getattr(c, "controlType", None) == PAGED_OID]
            if len(paged) != 1:
                raise SyncAbort(
                    "ad", "paged results control missing from the LDAP response; refusing an incomplete user list"
                )
            cookie = paged[0].cookie
            if not cookie:
                break
            if pages >= MAX_PAGES:
                raise SyncAbort(
                    "ad",
                    "more than MAX_PAGES (%d) pages of %d entries; raise ldap.page_size or narrow ldap.user_search_base"
                    % (MAX_PAGES, self.cfg.page_size),
                )
            ctrl.cookie = cookie
        self.referrals = referrals
        return result

    def _base(self, dn, attrs):
        """One base search with the original DN text; None when the entry does not exist or is not readable."""
        try:
            msgid = self._conn.search_ext(dn, SCOPE_BASE, "(objectClass=*)", attrs)
            _rtype, data, _rmsgid, _ctrls = self._conn.result3(msgid)
        except SyncAbort:
            raise
        except Exception as exc:  # noqa: BLE001
            if type(exc).__name__ in _TOLERATED:
                return None
            raise _ldap_abort(exc)
        for found, attributes in data:
            if found is not None:
                return _lower(attributes)
        return None

    def read_entry(self, dn):
        return self._base(dn, USER_ATTRS)

    def read_group(self, dn):
        attrs = self._base(dn, ["objectClass", "member"])
        if attrs is None:
            return None
        members = []
        steps = 0
        found = None
        for key in list(attrs):
            if key == "member" or _RANGE_RE.match(key):
                found = (key, attrs.pop(key))
        result = attrs
        while found is not None:
            key, values = found
            members.extend(values)
            info = _range_key({key: values})
            end = info[2]
            if end == "*":
                break
            steps += 1
            if steps > MAX_RANGE_STEPS:
                raise SyncAbort("ad", "member of %s: more than MAX_RANGE_STEPS (%d) range reads" % (dn, MAX_RANGE_STEPS))
            nxt = self._base(dn, ["member;range=%d-*" % (end + 1)])
            info2 = _range_key(nxt) if nxt else None
            if info2 is None or info2[1] != end + 1 or (info2[2] != "*" and info2[2] < info2[1]):
                raise SyncAbort("ad", "member of %s: range did not advance" % dn)
            found = (info2[0], nxt[info2[0]])
        result["member"] = members
        return result


def _classes(attrs):
    return set(_text(c).lower() for c in attrs.get("objectclass") or [])


def _expand(source, root_dn, index, seen, warnings):
    """BFS over one root group. Returns dict user guid -> chain of original DNs (shortest first)."""
    found = {}
    root_key = normalize_dn(root_dn)
    visited = set([root_key])
    queue = deque([(root_dn, 0, (root_dn,))])
    while queue:
        dn, depth, chain = queue.popleft()
        if depth > MAX_DEPTH:
            raise SyncAbort("ad", "group nesting under %s is deeper than %d levels" % (root_dn, MAX_DEPTH))
        attrs = source.read_group(dn)
        if attrs is None:
            raise SyncAbort("ad", "group %s does not exist or is not readable" % dn)
        for raw in attrs.get("member") or []:
            member = _text(raw)
            try:
                member_key = normalize_dn(member)
            except ValueError:
                raise SyncAbort("ad", "member %r of group %s is not a valid DN" % (member, dn))
            user = index.get(member_key)
            if user is None:
                entry = source.read_entry(member)
                if entry is None:
                    raise SyncAbort(
                        "ad",
                        "member %s of group %s cannot be read; refusing to treat it as absent" % (member, dn),
                    )
                classes = _classes(entry)
                if "foreignsecurityprincipal" in classes:
                    warnings.append("member %s of group %s is a foreignSecurityPrincipal (skipped)" % (member, dn))
                    continue
                if "group" in classes:
                    if member_key not in visited:
                        visited.add(member_key)
                        queue.append((member, depth + 1, chain + (member,)))
                    continue
                if _is_user(entry) and _first(entry, "objectguid"):
                    user = _to_user(member, entry)
                    index[member_key] = user
                    seen[user.guid] = user
                else:
                    warnings.append("member %s of group %s is not a user or group (skipped)" % (member, dn))
                    continue
            if user.guid not in found:
                found[user.guid] = chain + (member,)
    return found


def collect(source, cfg):
    users, index = {}, {}
    for dn, attrs in source.read_users().items():
        if not _is_user(attrs) or not _first(attrs, "objectguid"):
            continue
        user = _to_user(dn, attrs)
        users[user.guid] = user
        index[user.dn_key] = user
    warnings = []
    referrals = getattr(source, "referrals", 0) or 0
    if referrals:
        warnings.append("LDAP returned %d referral entries (ignored; one domain is supported)" % referrals)
    expanded = {}
    vpn, lan, chains, groups = {}, {}, {}, {}
    for target, maps, is_vpn in ((vpn, cfg.vpn_groups, True), (lan, cfg.squad_groups, False)):
        for group in maps:
            root_key = normalize_dn(group.dn)
            if root_key not in expanded:
                expanded[root_key] = _expand(source, group.dn, index, users, warnings)
            found = expanded[root_key]
            if not found:
                if is_vpn:
                    suffix = " (LDAP returned %d referral entries)" % referrals if referrals else ""
                    raise SyncAbort(
                        "ad",
                        "VPN group %s is empty after expansion; refusing to disable its users%s" % (group.dn, suffix),
                    )
                warnings.append("squad group %s is empty after expansion" % group.dn)
            groups[group.key] = group.dn
            for guid, chain in found.items():
                target[guid] = target.get(guid, frozenset()) | frozenset([group.key])
                chains[(guid, group.key)] = chain
    unique = []
    for warning in warnings:
        if warning not in unique:
            unique.append(warning)
    return AdState(users=users, vpn=vpn, lan=lan, chains=chains, groups=groups, warnings=tuple(unique))
