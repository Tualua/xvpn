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
    tag = re.sub(r"\s+", "_", name.strip())
    # '#' separates the port-group suffix of a ruleTag and ':' its prefix, so neither may appear in a tag.
    if not re.fullmatch(r"[\w.\-]+", tag):
        raise ValueError("squad name %r may contain only letters, digits, '_', '.', '-' and whitespace" % (name,))
    return tag


_V6_MSG = "IPv6 LAN subnets are not supported in v1"
_NO_LAN_V4 = (
    (ipaddress.ip_network("127.0.0.0/8"), "the loopback range 127.0.0.0/8"),
    (ipaddress.ip_network("0.0.0.0/8"), "the unspecified range 0.0.0.0/8"),
    (
        ipaddress.ip_network("169.254.0.0/16"),
        "the link-local range 169.254.0.0/16 (it holds the cloud metadata service)",
    ),
)
_PORT_TOKEN = re.compile(r"([0-9]+)(?:\s*-\s*([0-9]+))?")


def normalize_ports(value):
    """Normalized ports string: N and N-M tokens, merged and sorted; "" means no restriction (D-06)."""
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError("ports %r must be a number or a string like 22,443,8000-8100" % (value,))
    text = str(value).strip()
    if text == "":
        return ""
    ranges = []
    for token in text.split(","):
        match = _PORT_TOKEN.fullmatch(token.strip())
        if match is None:
            raise ValueError("ports %r: %r is not a port or a range N-M" % (value, token.strip()))
        low = int(match.group(1))
        high = int(match.group(2)) if match.group(2) is not None else low
        if not 1 <= low <= high <= 65535:
            raise ValueError("ports %r: %r is outside 1..65535 or reversed" % (value, token.strip()))
        ranges.append((low, high))
    ranges.sort()
    merged = [list(ranges[0])]
    for low, high in ranges[1:]:
        if low <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], high)
        else:
            merged.append([low, high])
    return ",".join(str(lo) if lo == hi else "%d-%d" % (lo, hi) for lo, hi in merged)


def _net_key(net):
    return (net.version, int(net.network_address), net.prefixlen)


def _entry_parts(entry):
    """(cidr text, ports value) of a raw entry: a CIDR string or a {cidr, ports} object; ValueError otherwise."""
    if isinstance(entry, str):
        return entry, None
    if isinstance(entry, dict):
        unknown = sorted(str(k) for k in entry if k not in ("cidr", "ports"))
        if unknown or "cidr" not in entry or not isinstance(entry["cidr"], str):
            raise ValueError(
                "entry %r must be a CIDR string or an object with a string cidr and an optional ports (unknown keys: %s)"
                % (entry, ", ".join(unknown) or "-")
            )
        return entry["cidr"], entry.get("ports")
    raise ValueError("entry %r must be a CIDR string or a {cidr, ports} object" % (entry,))


def _parse_net(text):
    try:
        return ipaddress.ip_network(text.strip(), strict=True)
    except ValueError:
        raise ValueError("%r is not a network CIDR (host bits must be zero)" % (text,))


def normalize_squads(raw_map):
    if not isinstance(raw_map, dict):
        raise ValueError("xvpn_lan_squads must be a map of squad name to a list of subnets, got %r" % (raw_map,))
    squads = []
    seen = {}
    for name in sorted(raw_map, key=str):
        tag = squad_tag(name)
        if tag in seen:
            raise ValueError("squads %r and %r map to the same tag %r" % (seen[tag], name, tag))
        seen[tag] = name
        entries = raw_map[name]
        if not isinstance(entries, list) or not entries:
            raise ValueError("xvpn_lan_squads.%s declares no subnet (it must be a non-empty list)" % name)
        parsed = []
        for entry in entries:
            try:
                cidr, ports = _entry_parts(entry)
                parsed.append((normalize_ports(ports), _parse_net(cidr)))
            except ValueError as exc:
                raise ValueError("xvpn_lan_squads.%s: %s" % (name, exc))
        parsed.sort(key=lambda p: (p[0], _net_key(p[1])))
        squads.append(
            {
                "name": name,
                "tag": tag,
                "entries": [{"cidr": str(net), "ports": ports} for ports, net in parsed],
            }
        )
    return squads


def entry_groups(squad):
    """Entries of a squad grouped by normalized ports: the all-ports group first, then by the ports string."""
    groups = {}
    for entry in squad["entries"]:
        groups.setdefault(entry["ports"], []).append(entry["cidr"])
    result = []
    for ports in sorted(groups):
        cidrs = sorted(groups[ports], key=lambda c: _net_key(ipaddress.ip_network(c)))
        result.append({"ports": ports, "cidrs": cidrs})
    return result


def build_squad_blocks(squads, own):
    outbounds = []
    rules = []
    for squad in sorted(squads, key=lambda s: s["name"]):
        tag = squad["tag"]
        outbound_tag = OUTBOUND_PREFIX + tag
        final_rules = [{"action": "block", "ip": list(own)}]
        for k, group in enumerate(entry_groups(squad), 1):
            allow = {"action": "allow", "ip": group["cidrs"]}
            rule = {
                "type": "field",
                "ruleTag": RULE_TAG_PREFIX + tag + ("" if k == 1 else "#%d" % k),
                "user": [SENTINEL],
                "ip": group["cidrs"],
            }
            if group["ports"]:
                allow["port"] = group["ports"]
                rule["port"] = group["ports"]
            rule["outboundTag"] = outbound_tag
            final_rules.append(allow)
            rules.append(rule)
        outbounds.append(
            {
                "tag": outbound_tag,
                "protocol": "freedom",
                "settings": {"domainStrategy": "UseIP", "finalRules": final_rules},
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


def _collapsed(own, version):
    nets = []
    for item in own:
        try:
            net = ipaddress.ip_network(str(item).strip(), strict=False)
        except ValueError:
            continue
        if net.version == version:
            nets.append(net)
    return list(ipaddress.collapse_addresses(nets))


def declaration_problems(raw_map, blocked, own):
    """Problems of the RAW xvpn_lan_squads map, each starting with xvpn_lan_squads.<squad>: (D-07)."""
    if not isinstance(raw_map, dict) or not raw_map:
        return ["xvpn_lan_squads must be a non-empty map of squad name to a list of subnets, got %r" % (raw_map,)]
    blocked_nets = []
    blocked_problems = []
    for b in blocked:
        try:
            blocked_nets.append(ipaddress.ip_network(str(b).strip(), strict=False))
        except ValueError:
            blocked_problems.append("xvpn_node_blocked_cidrs: %r is not a network CIDR" % (b,))
    if blocked_problems:
        return blocked_problems
    own_by_version = {4: _collapsed(own, 4), 6: _collapsed(own, 6)}
    problems = []
    tags = {}
    for name in sorted(raw_map, key=str):
        prefix = "xvpn_lan_squads.%s:" % name
        try:
            tag = squad_tag(name)
        except ValueError as exc:
            problems.append("%s %s" % (prefix, exc))
            continue
        if tag in tags:
            problems.append("%s squads %r and %r map to the same tag %r" % (prefix, tags[tag], name, tag))
        tags[tag] = name
        entries = raw_map[name]
        if not isinstance(entries, list):
            problems.append("%s must be a list of subnets, got %r" % (prefix, entries))
            continue
        if not entries:
            problems.append("%s declares no subnet" % prefix)
            continue
        seen = []
        for entry in entries:
            try:
                cidr, ports = _entry_parts(entry)
                ports = normalize_ports(ports)
            except ValueError as exc:
                problems.append("%s %s" % (prefix, exc))
                continue
            try:
                net = _parse_net(cidr)
            except ValueError as exc:
                problems.append("%s %s" % (prefix, exc))
                continue
            if net.version != 4:
                problems.append("%s %s: %s" % (prefix, net, _V6_MSG))
                continue
            if not any(net.version == b.version and net.subnet_of(b) for b in blocked_nets):
                problems.append(
                    "%s %s is not inside a private or reserved range of xvpn_node_blocked_cidrs "
                    "(a public range or a supernet is never a LAN)" % (prefix, net)
                )
                continue
            forbidden = next((text for n, text in _NO_LAN_V4 if net.overlaps(n)), None)
            if forbidden is not None:
                problems.append("%s %s overlaps %s" % (prefix, net, forbidden))
                continue
            if (net, ports) in seen:
                problems.append("%s duplicate entry %s" % (prefix, net))
                continue
            seen.append((net, ports))
            if any(net.subnet_of(o) for o in own_by_version[net.version]):
                problems.append(
                    "%s %s consists only of own addresses of the node (a subnet that merely contains an own "
                    "address is allowed, the own BLOCK rule comes first)" % (prefix, net)
                )
    return problems


def declaration_warnings(squads):
    warnings = []
    ordered = sorted(squads, key=lambda s: s["name"])
    for i, first in enumerate(ordered):
        for second in ordered[i + 1:]:
            for a in first["entries"]:
                for b in second["entries"]:
                    if ipaddress.ip_network(a["cidr"]).overlaps(ipaddress.ip_network(b["cidr"])):
                        warnings.append(
                            "xvpn_lan_squads: %s of %s overlaps %s of %s: a member of both gets the union; "
                            "overlapping subnets of different sites are a documented limitation"
                            % (a["cidr"], first["name"], b["cidr"], second["name"])
                        )
    return warnings


def effective_access(users, squads, squad_uuids, node_squad_uuids):
    """Per LAN member: squads, the union of {cidr, ports} and node access (LSQ-08 data, D-09, D-10)."""
    entries_of = dict((s["name"], s["entries"]) for s in squads)
    node_uuids = set(node_squad_uuids)
    report = []
    without = 0
    for user in users:
        member = set()
        for item in user.get("activeInternalSquads") or []:
            member.add(item.get("uuid") if isinstance(item, dict) else item)
        names = sorted(n for n in entries_of if squad_uuids.get(n) in member)
        if not names:
            without += 1
            continue
        access = {}
        for n in names:
            for e in entries_of[n]:
                access[(e["cidr"], e["ports"])] = {"cidr": e["cidr"], "ports": e["ports"]}
        ordered = sorted(access, key=lambda k: (_net_key(ipaddress.ip_network(k[0])), k[1]))
        report.append(
            {
                "id": int(xray_client_key(user)),
                "username": user.get("username"),
                "status": user.get("status"),
                "squads": names,
                "access": [access[k] for k in ordered],
                "node_access": bool(member & node_uuids),
            }
        )
    report.sort(key=lambda r: r["id"])
    return {"users": report, "users_without_lan": without}
