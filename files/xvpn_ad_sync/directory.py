# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Reads the directory through a source protocol and builds the AdState.

Source protocol (implemented by the LDAP source of plan 08-02 and by tests/unit/fake_ldap.py):

- ``read_users()`` -> dict original DN -> attrs, one entry per user-like object under the user search base;
- ``read_group(dn)`` -> attrs of the group with its complete ``member`` list, or None when it is missing or unreadable;
- ``read_entry(dn)`` -> attrs of any entry by DN, or None (plan 08-02 uses it for members outside the user index).

attrs is a dict: lowercase attribute name -> list of bytes. This task handles direct members only; recursion,
base reads of unknown members and the empty-group abort belong to plan 08-02.
"""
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


def collect(source, cfg):
    users, by_dn = {}, {}
    for dn, attrs in source.read_users().items():
        if not _is_user(attrs) or not _first(attrs, "objectguid"):
            continue
        user = _to_user(dn, attrs)
        users[user.guid] = user
        by_dn[user.dn_key] = user
    vpn, lan, chains, groups = {}, {}, {}, {}
    for target, maps in ((vpn, cfg.vpn_groups), (lan, cfg.squad_groups)):
        for group in maps:
            attrs = source.read_group(group.dn)
            if attrs is None:
                raise SyncAbort("ad", "group %s does not exist or is not readable" % group.dn)
            groups[group.key] = group.dn
            for raw in attrs.get("member") or []:
                try:
                    member_key = normalize_dn(_text(raw))
                except ValueError:
                    continue
                user = by_dn.get(member_key)
                if user is None:
                    continue
                target[user.guid] = target.get(user.guid, frozenset()) | frozenset([group.key])
                chains[(user.guid, group.key)] = (group.dn, user.dn)
    return AdState(users=users, vpn=vpn, lan=lan, chains=chains, groups=groups, warnings=())
