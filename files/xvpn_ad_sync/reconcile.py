# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Pure reconcile core: AD state + Panel state -> Plan. No I/O and no clock (``now`` is an argument).

This plan implements the create rule only; the full lifecycle is plan 08-03.
"""
from .model import Action, Finding, Plan
from .names import AD_SYNC_TAG, FAR_FUTURE, format_marker, panel_iso, panel_username, parse_marker


def desired_squads(guid, ad, cfg, squads):
    """Sorted squad uuids of a user: union of the squads of all its VPN and LAN groups (D-04)."""
    by_key = {}
    for group in tuple(cfg.vpn_groups) + tuple(cfg.squad_groups):
        by_key.setdefault(group.key, set()).update(group.squads)
    names = set()
    for key in set(ad.vpn.get(guid, ())) | set(ad.lan.get(guid, ())):
        names.update(by_key.get(key, ()))
    return sorted(squads[name].uuid for name in names if name in squads)


def _owned(panel_user, guid):
    if panel_user.tag != AD_SYNC_TAG:
        return False
    marker = parse_marker(panel_user.description)
    return marker is not None and marker.guid == guid


def reconcile(ad, panel, now, cfg):
    actions, findings = [], []
    owned_guids = set()
    holders = {}
    for user in panel.users:
        holders.setdefault(user.username.lower(), user)
        marker = parse_marker(user.description) if user.tag == AD_SYNC_TAG else None
        if marker is not None:
            owned_guids.add(marker.guid)
    for guid in sorted(ad.vpn):
        ad_user = ad.users.get(guid)
        if ad_user is None or not ad_user.enabled or guid in owned_guids:
            continue
        name = panel_username(ad_user.sam)
        if name is None:
            findings.append(Finding("name_invalid", guid=guid, username=None, detail=ad_user.sam))
            continue
        holder = holders.get(name.lower())
        if holder is not None:
            findings.append(
                Finding("conflict", guid=guid, username=name, detail="name held by Panel user id %s" % holder.id)
            )
            continue
        actions.append(
            Action(
                "create",
                name,
                guid=guid,
                payload={
                    "username": name,
                    "expireAt": panel_iso(ad_user.expires or FAR_FUTURE),
                    "tag": AD_SYNC_TAG,
                    "description": format_marker(guid, name),
                    "activeInternalSquads": desired_squads(guid, ad, cfg, panel.squads),
                },
                reason="in_vpn_group",
            )
        )
    return Plan(actions=tuple(actions), findings=tuple(findings), decisions=())
