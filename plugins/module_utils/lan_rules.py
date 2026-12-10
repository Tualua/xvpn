# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Squad LAN rules library (LSQ-01..03, LSQ-06, LSQ-07).

Stdlib only, no ansible import: the node playbook (this phase) and the AD sync (Phase 8) share this one file, and
Phase 8 vendors it unchanged into the sync image. Every error is a ValueError.

The ordering of the per-squad user lists lives only here (numeric sort of the Panel user ids as decimal strings).
An empty squad is the sentinel ["xvpn:noone"], never [] (an empty user list is fail-open in Xray).
"""
from __future__ import absolute_import, division, print_function

__metaclass__ = type

import copy
import ipaddress
import json
import re

SENTINEL = "xvpn:noone"
RULE_TAG_PREFIX = "xvpn-lan:"
OUTBOUND_PREFIX = "DIRECT-"
MEMBER_CEILING = 1000


def normalize(obj):
    """Key-order independent canonical JSON text."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def squad_tag(name):
    """The only sanitizer of a squad name for outbound and rule tags."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("a squad name must be a non-empty string, got %r" % (name,))
    return re.sub(r"\s+", "_", name.strip())


def normalize_squads(raw_map):
    if not isinstance(raw_map, dict):
        raise ValueError("xvpn_lan_squads must be a map of squad name to a list of subnets, got %r" % (raw_map,))
    squads = []
    seen = {}
    for name in sorted(raw_map):
        tag = squad_tag(name)
        if tag in seen:
            raise ValueError("squads %r and %r map to the same tag %r" % (seen[tag], name, tag))
        seen[tag] = name
        entries = raw_map[name]
        if not isinstance(entries, list):
            raise ValueError("xvpn_lan_squads.%s must be a list of subnets, got %r" % (name, entries))
        nets = []
        for entry in entries:
            if not isinstance(entry, str):
                raise ValueError("xvpn_lan_squads.%s: entry %r must be a CIDR string" % (name, entry))
            nets.append(ipaddress.ip_network(entry.strip(), strict=True))
        squads.append(
            {
                "name": name,
                "tag": tag,
                "entries": [{"cidr": str(n), "ports": ""} for n in sorted(nets, key=_net_key)],
            }
        )
    return squads


def _net_key(net):
    return (net.version, int(net.network_address), net.prefixlen)


def build_squad_blocks(squads, own):
    outbounds = []
    rules = []
    for squad in sorted(squads, key=lambda s: s["name"]):
        tag = squad["tag"]
        cidrs = [e["cidr"] for e in squad["entries"]]
        outbound_tag = OUTBOUND_PREFIX + tag
        outbounds.append(
            {
                "tag": outbound_tag,
                "protocol": "freedom",
                "settings": {
                    "domainStrategy": "UseIP",
                    "finalRules": [{"action": "block", "ip": list(own)}, {"action": "allow", "ip": cidrs}],
                },
            }
        )
        rules.append(
            {
                "type": "field",
                "ruleTag": RULE_TAG_PREFIX + tag,
                "user": [SENTINEL],
                "ip": cidrs,
                "outboundTag": outbound_tag,
            }
        )
    return {"outbounds": outbounds, "rules": rules}


def xray_client_key(user):
    """The Xray client key of a Panel user: its numeric id as a decimal string (C1)."""
    uid = user.get("id") if isinstance(user, dict) else None
    if isinstance(uid, bool) or not isinstance(uid, (int, str)):
        raise ValueError("user %r has no integer id" % (user,))
    try:
        return str(int(uid))
    except ValueError:
        raise ValueError("user id %r is not an integer" % (uid,))


def rule_tag_squad(rule_tag):
    if not isinstance(rule_tag, str) or not rule_tag.startswith(RULE_TAG_PREFIX):
        return None
    return rule_tag[len(RULE_TAG_PREFIX):].split("#", 1)[0]


def _sorted_ids(ids):
    return sorted(set(ids), key=int)


def _member_ids(users, uuid):
    """Client keys of the users that belong to the squad uuid; the user status is never read (D-08)."""
    ids = []
    for user in users:
        for item in user.get("activeInternalSquads") or []:
            member = item.get("uuid") if isinstance(item, dict) else item
            if member == uuid:
                ids.append(xray_client_key(user))
                break
    return ids


def _user_list(ids):
    return _sorted_ids(ids) or [SENTINEL]


def lan_user_rules(users, squad_uuids):
    return dict((name, _sorted_ids(_member_ids(users, uuid))) for name, uuid in squad_uuids.items())


def apply_user_lists(config, lists):
    out = copy.deepcopy(config)
    by_tag = dict((squad_tag(name), ids) for name, ids in lists.items())
    for rule in (out.get("routing") or {}).get("rules") or []:
        tag = rule_tag_squad(rule.get("ruleTag"))
        if tag is None:
            continue
        rule["user"] = _user_list(by_tag.get(tag, []))
    return out


def _user_problem(user):
    if not isinstance(user, list) or not user:
        return "has an empty or missing user list (fail-open in Xray)"
    if user == [SENTINEL]:
        return None
    if SENTINEL in user:
        return "mixes the sentinel %s with user ids" % SENTINEL
    if not all(isinstance(u, str) and re.fullmatch(r"[0-9]+", u) for u in user):
        return "has a non-numeric user entry"
    numbers = [int(u) for u in user]
    if any(a >= b for a, b in zip(numbers, numbers[1:])):
        return "has a user list that is not strictly increasing in numeric order"
    return None


def invariant_problems(config):
    problems = []
    declared = set(
        o.get("tag") for o in config.get("outbounds") or [] if str(o.get("tag", "")).startswith(OUTBOUND_PREFIX)
    )
    seen = set()
    used = set()
    for rule in (config.get("routing") or {}).get("rules") or []:
        rtag = rule.get("ruleTag")
        out_tag = rule.get("outboundTag")
        squad = rule_tag_squad(rtag)
        direct = isinstance(out_tag, str) and out_tag.startswith(OUTBOUND_PREFIX)
        if squad is None and not direct:
            continue
        label = "rule %s" % (rtag or "-> " + str(out_tag))
        if rtag is not None:
            if rtag in seen:
                problems.append("duplicate ruleTag %s" % rtag)
            seen.add(rtag)
        problem = _user_problem(rule.get("user"))
        if problem:
            problems.append("%s %s" % (label, problem))
        if squad is not None:
            if out_tag not in declared:
                problems.append("%s points to the undeclared outbound %s" % (label, out_tag))
            elif out_tag != OUTBOUND_PREFIX + squad:
                problems.append("%s points to %s, not %s%s" % (label, out_tag, OUTBOUND_PREFIX, squad))
            else:
                used.add(out_tag)
    for tag in sorted(declared - used):
        problems.append("outbound %s has no matching %s rule" % (tag, RULE_TAG_PREFIX + "*"))
    return problems
