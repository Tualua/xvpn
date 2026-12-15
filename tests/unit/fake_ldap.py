# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Fake directory source implementing the protocol of files/xvpn_ad_sync/directory.py."""
import uuid
from datetime import datetime, timezone

_EPOCH_1601 = datetime(1601, 1, 1, tzinfo=timezone.utc)


def filetime(dt):
    """Aware datetime -> FILETIME ticks (100 ns since 1601), exact to the microsecond."""
    delta = dt - _EPOCH_1601
    return (delta.days * 86400 + delta.seconds) * 10 ** 7 + delta.microseconds * 10


def user_entry(sam, guid, enabled=True, expires=0, object_class=("top", "person", "organizationalPerson", "user")):
    return {
        "objectguid": [uuid.UUID(guid).bytes_le],
        "samaccountname": [sam.encode("utf-8")],
        "useraccountcontrol": [b"512" if enabled else b"514"],
        "accountexpires": [str(expires).encode("ascii")],
        "objectclass": [c.encode("ascii") for c in object_class],
    }


def group_entry(members):
    return {"objectclass": [b"top", b"group"], "member": [m.encode("utf-8") for m in members]}


def fsp_entry():
    return {"objectclass": [b"top", b"foreignSecurityPrincipal"]}


class FakeDirectory(object):
    def __init__(self, entries, user_dns=None, abort_users=False, missing_groups=()):
        self.entries = dict(entries)
        self.user_dns = user_dns
        self.abort_users = abort_users
        self.missing_groups = set(d.lower() for d in missing_groups)

    def read_users(self):
        if self.abort_users:
            from xvpn_ad_sync.model import SyncAbort
            raise SyncAbort("ad", "LDAP error: injected read failure")
        if self.user_dns is not None:
            return dict((dn, self.entries[dn]) for dn in self.user_dns)
        return dict(
            (dn, attrs) for dn, attrs in self.entries.items()
            if b"user" in [c.lower() for c in attrs.get("objectclass", [])]
        )

    def read_group(self, dn):
        if dn.lower() in self.missing_groups:
            return None
        for key, attrs in self.entries.items():
            if key.lower() == dn.lower() and b"group" in attrs.get("objectclass", []):
                return attrs
        return None

    def read_entry(self, dn):
        for key, attrs in self.entries.items():
            if key.lower() == dn.lower():
                return attrs
        return None


# ---- python-ldap shaped fakes (plan 08-02) -------------------------------------------------------------------------
PAGED_OID = "1.2.840.113556.1.4.319"


def _norm(dn):
    from xvpn_ad_sync.names import normalize_dn
    return normalize_dn(dn)


class FakeControl(object):
    controlType = PAGED_OID

    def __init__(self, criticality=True, size=500, cookie=b""):
        self.criticality = criticality
        self.size = size
        self.cookie = cookie


def _named(name):
    return type(name, (Exception,), {})


_CONSTANTS = {
    "OPT_REFERRALS": "OPT_REFERRALS",
    "OPT_PROTOCOL_VERSION": "OPT_PROTOCOL_VERSION",
    "OPT_NETWORK_TIMEOUT": "OPT_NETWORK_TIMEOUT",
    "OPT_TIMEOUT": "OPT_TIMEOUT",
    "OPT_X_TLS_CACERTFILE": "OPT_X_TLS_CACERTFILE",
    "OPT_X_TLS_REQUIRE_CERT": "OPT_X_TLS_REQUIRE_CERT",
    "OPT_X_TLS_DEMAND": "DEMAND",
    "OPT_X_TLS_PROTOCOL_MIN": "OPT_X_TLS_PROTOCOL_MIN",
    "OPT_X_TLS_PROTOCOL_TLS1_2": "TLS1_2",
    "OPT_X_TLS_NEWCTX": "OPT_X_TLS_NEWCTX",
}
_EXCEPTIONS = ("SERVER_DOWN", "CONNECT_ERROR", "INVALID_CREDENTIALS", "SIZELIMIT_EXCEEDED", "NO_SUCH_OBJECT",
               "INSUFFICIENT_ACCESS", "TIMEOUT")


class FakeLdapModule(object):
    """Stands in for the ldap module. ``lacking`` lists constant names to leave out; other kwargs go to FakeConn."""

    def __init__(self, tree=None, lacking=(), **switches):
        self.tree = tree if tree is not None else {}
        self.switches = switches
        self.conn = None
        for name, value in _CONSTANTS.items():
            if name not in lacking:
                setattr(self, name, value)
        for name in _EXCEPTIONS:
            setattr(self, name, _named(name))

    def initialize(self, uri):
        self.conn = FakeConn(self.tree, module=self, uri=uri, **self.switches)
        return self.conn


class FakeConn(object):
    """tree: original DN -> attrs (lowercase name -> list of bytes). Switches model server misbehaviour."""

    def __init__(self, tree, module=None, uri=None, drop_control_from=None, double_control=False, sizelimit=False,
                 endless_cookie=False, range_step=None, repeat_range=False, fail_bind=None, range_name="member",
                 unreadable=(), referrals=0):
        self.tree = dict(tree)
        self.module = module
        self.uri = uri
        self.drop_control_from = drop_control_from
        self.double_control = double_control
        self.sizelimit = sizelimit
        self.endless_cookie = endless_cookie
        self.range_step = range_step
        self.repeat_range = repeat_range
        self.fail_bind = fail_bind
        self.range_name = range_name
        self.unreadable = set(_norm(d) for d in unreadable)
        self.referrals = referrals
        self.events = []
        self.options = []
        self.base_requests = []
        self.search_calls = 0
        self.sub_calls = 0
        self._pending = {}
        self._next = 1

    def set_option(self, name, value):
        self.options.append((name, value))
        self.events.append(("option", name))

    def simple_bind_s(self, dn, password):
        self.events.append(("bind", dn))
        if self.fail_bind is not None:
            raise self.fail_bind
        return (97, [])

    def unbind_s(self):
        self.events.append(("unbind", None))

    def search_ext(self, base, scope, flt="(objectClass=*)", attrs=None, serverctrls=None):
        self.search_calls += 1
        msgid = self._next
        self._next += 1
        if scope == 0:
            self.base_requests.append(base)
            self._pending[msgid] = ("base", base, list(attrs or []))
        else:
            self.sub_calls += 1
            self._pending[msgid] = ("sub", base, serverctrls[0] if serverctrls else None)
        return msgid

    def _user_items(self):
        out = []
        for dn, attrs in sorted(self.tree.items()):
            classes = [c.lower() for c in attrs.get("objectclass", [])]
            if b"user" in classes and b"computer" not in classes:
                out.append((dn, attrs))
        return out

    def result3(self, msgid):
        kind, base, extra = self._pending.pop(msgid)
        if kind == "base":
            return self._base_result(msgid, base, extra)
        ctrl = extra
        if self.sizelimit:
            raise self.module.SIZELIMIT_EXCEEDED({"desc": "Size limit exceeded"})
        items = self._user_items()
        size = ctrl.size if ctrl else len(items)
        offset = int(ctrl.cookie.decode()) if ctrl and ctrl.cookie else 0
        if self.endless_cookie:
            chunk, nxt = items[:size], 1
        else:
            chunk = items[offset:offset + size]
            nxt = offset + size if offset + size < len(items) else 0
        data = [(dn, dict(a)) for dn, a in chunk]
        if offset == 0:
            data += [(None, ["ldap://other.example/DC=other"]) for _ in range(self.referrals)]
        cookie = str(nxt).encode() if nxt else b""
        if self.drop_control_from is not None and self.sub_calls >= self.drop_control_from:
            ctrls = []
        else:
            ctrls = [FakeControl(True, size, cookie)]
            if self.double_control:
                ctrls.append(FakeControl(True, size, cookie))
        return (101, data, msgid, ctrls)

    def _base_result(self, msgid, base, attrs):
        key = _norm(base)
        if key in self.unreadable:
            raise self.module.INSUFFICIENT_ACCESS({"desc": "Insufficient access"})
        found = None
        for dn, entry in self.tree.items():
            if _norm(dn) == key:
                found = (dn, entry)
        if found is None:
            raise self.module.NO_SUCH_OBJECT({"desc": "No such object"})
        dn, entry = found
        wanted = set(a.lower() for a in attrs)
        out = {}
        for name, values in entry.items():
            if name != "member" and name in wanted:
                out[name] = list(values)
        members = list(entry.get("member", []))
        range_req = [a for a in wanted if a.startswith("member;range=")]
        if range_req and members:
            start = int(range_req[0].split("=")[1].split("-")[0])
            if self.repeat_range:
                out["member;range=0-1"] = members[0:2]
            else:
                step = self.range_step or len(members)
                end = min(start + step, len(members)) - 1
                suffix = "*" if end >= len(members) - 1 else str(end)
                out["%s;range=%d-%s" % (self.range_name, start, suffix)] = members[start:end + 1]
        elif "member" in wanted and members:
            if self.repeat_range:
                out["member;range=0-1"] = members[0:2]
            elif self.range_step and len(members) > self.range_step:
                out["%s;range=0-%d" % (self.range_name, self.range_step - 1)] = members[:self.range_step]
            elif self.range_name != "member":
                out["%s;range=0-*" % self.range_name] = members
            else:
                out["member"] = members
        return (101, [(dn, out)], msgid, [])
