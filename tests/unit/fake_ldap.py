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
    def __init__(self, entries, user_dns=None):
        self.entries = dict(entries)
        self.user_dns = user_dns

    def read_users(self):
        if self.user_dns is not None:
            return dict((dn, self.entries[dn]) for dn in self.user_dns)
        return dict(
            (dn, attrs) for dn, attrs in self.entries.items()
            if b"user" in [c.lower() for c in attrs.get("objectclass", [])]
        )

    def read_group(self, dn):
        for key, attrs in self.entries.items():
            if key.lower() == dn.lower() and b"group" in attrs.get("objectclass", []):
                return attrs
        return None

    def read_entry(self, dn):
        for key, attrs in self.entries.items():
            if key.lower() == dn.lower():
                return attrs
        return None
