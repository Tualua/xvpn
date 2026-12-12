#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
module: remnawave_config_profile
short_description: Reconcile a Remnawave config profile without rotating Reality keys
version_added: "0.1.0"
description:
  - Creates, updates or deletes a Remnawave config profile (an Xray config) through the Panel API.
  - Reality keys are never taken from the declaration. For every inbound listed in O(reality_inbounds) the keys
    C(privateKey), C(publicKey) and C(shortIds) are removed from O(config); an existing profile keeps its stored keys,
    a new inbound gets a key from the Panel x25519 tool and generated shortIds, once.
  - The Panel x25519 tool returns a batch of keypairs; the module uses the first unused one per new inbound.
  - The Panel transforms a stored config (empty C(settings.clients), split C(serverNames), key order). The module
    pre-applies those transformations and compares normalized JSON, so a converged profile is never patched
    (every config PATCH restarts all nodes of the profile).
  - The private keys are never returned, printed in C(--diff) or echoed in the invocation.
extends_documentation_fragment:
  - xvpn.remnawave.remnawave
options:
  name:
    description:
      - Profile name, 2 to 30 characters of letters, digits, underscore, dash and space (Panel rule, no dots).
    type: str
    required: true
  state:
    description: V(present) reconciles the profile, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  config:
    description: The declared Xray config. Required for V(present).
    type: dict
  reality_inbounds:
    description: Inbounds (by tag) whose Reality keys the module manages.
    type: list
    elements: dict
    default: []
    suboptions:
      tag:
        description: Inbound tag.
        type: str
        required: true
      short_ids:
        description: Number of shortIds generated for a new inbound.
        type: int
        default: 2
      short_id_length:
        description: Hex characters per generated shortId (even, 2 to 16).
        type: int
        default: 16
      target:
        description: When set, C(realitySettings.target) (and C(dest) when present) of the inbound must equal it.
        type: str
      server_names:
        description: When set, C(realitySettings.serverNames) of the inbound must equal it.
        type: list
        elements: str
  required_block_cidrs:
    description:
      - When not empty, the config must contain a routing rule with C(outboundTag) O(block_outbound_tag) whose C(ip)
        list covers every entry. Guards against an override that replaces C(routing.rules). It also requires
        C(routing.domainStrategy) C(IPIfNonMatch) or C(IPOnDemand) and C(sniffing.routeOnly) on enabled sniffing of
        managed inbounds, so the rule covers domain destinations.
    type: list
    elements: str
    default: []
  block_outbound_tag:
    description: Outbound tag of the blocking rule.
    type: str
    default: BLOCK
  required_own_cidrs:
    description:
      - Own addresses of the node. When not empty, the first client-matchable routing rule (every rule except the
        O(dns_tag) rule) must be a O(block_outbound_tag) rule over exactly these addresses, and the first
        C(finalRules) entry of the O(direct_outbound_tag) outbound must be a C(block) over them (order invariant,
        D-04); an C(allow) may overlap them only after it.
    type: list
    elements: str
    default: []
  required_lan_cidrs:
    description:
      - LAN of the node (needs O(required_own_cidrs)). When not empty, exactly one non-BLOCK rule over the LAN sits
        between the own BLOCK and the BLOCK over O(required_block_cidrs), every C(ip) entry of it inside the LAN, and
        the O(direct_outbound_tag) outbound resolves with C(UseIP*) or C(ForceIP*) and allows only the LAN.
    type: list
    elements: str
    default: []
  required_dns:
    description:
      - Internal DNS groups (needs O(required_own_cidrs)). When not empty, C(dns) must carry the tag O(dns_tag),
        C(disableFallbackIfMatch) true, no C(localhost), one C(skipFallback) entry per (domain, server) on port 53,
        and only servers of the DNS set; the dns-tag rule precedes the own BLOCK and sends to O(dns_outbound_tag),
        which is pinned to C(finalRules) [allow exactly the DNS set on port 53 tcp and udp, block all].
        When empty, the profile must contain no inbound tagged O(dns_tag), no rule matching or targeting the DNS path
        and no outbound O(dns_outbound_tag).
    type: list
    elements: dict
    default: []
    suboptions:
      domains:
        description: Domains served by the servers.
        type: list
        elements: str
        required: true
      servers:
        description: IP addresses of the internal DNS servers.
        type: list
        elements: str
        required: true
  required_dns_upstreams:
    description: Nameservers of the node resolver that resolve every name outside the declared domains (plain entries, port 53).
    type: list
    elements: str
    default: []
  lan_squads:
    description:
      - The raw C(xvpn_lan_squads) map (squad name to a list of subnets or C({cidr, ports}) objects). When not empty
        the module works in squads mode, normalizes the map with the shared C(lan_rules) library, injects the user
        lists into the C(xvpn-lan:*) rules BEFORE the comparison (an unchanged membership never PATCHes) and refuses
        any profile whose squad rules, C(DIRECT-*) outbounds or plain C(DIRECT) outbound differ from the declaration.
      - Mutually exclusive with a non-empty O(required_lan_cidrs); needs a non-empty O(required_block_cidrs) and
        O(required_own_cidrs) (an empty one is refused).
    type: dict
    default: {}
  lan_squad_users:
    description:
      - Map of squad name to the list of Panel user ids of its members (the C(squad_users) result of
        M(xvpn.remnawave.remnawave_lan_squad_members)). Ids are sorted numerically; an empty list becomes the
        sentinel C(xvpn:noone), never an empty user list.
    type: dict
    default: {}
  direct_outbound_tag:
    description: Outbound tag of the LAN-capable freedom outbound.
    type: str
    default: DIRECT
  dns_tag:
    description: Tag of the Xray dns block and inbound tag of its queries.
    type: str
    default: xvpn-dns
  dns_outbound_tag:
    description: Outbound tag that carries the Xray DNS queries (pinned to the DNS set on port 53).
    type: str
    default: DNS-DIRECT
  apply_pending_file:
    description:
      - Pending-apply marker of the node that runs this profile, on the host that runs the module. When set, the
        module creates it (mode 0600, a missing parent directory 0700; an existing directory is reused, so parallel
        runs for several nodes do not race, and a symlink in place of the directory is refused) BEFORE it creates or
        patches the profile;
        M(xvpn.remnawave.remnawave_node) with the same O(xvpn.remnawave.remnawave_node#module:apply_pending_file)
        re-syncs the node and removes it only after the node confirmed a start that read the current profile, so a
        run interrupted after the write re-syncs the node on the next run. Never written in check mode or for
        V(absent). Empty disables the marker.
    type: path
notes:
  - "Check mode sends no write and no x25519 call. Key material (C(privateKey), C(shortIds)) is redacted in the diff."
author:
  - xvpn.remnawave contributors
"""

EXAMPLES = r"""
- name: Reconcile the node profile
  xvpn.remnawave.remnawave_config_profile:
    api_token_file: /home/remnawave/secrets/api_token
    name: node-1
    config: "{{ lookup('ansible.builtin.template', 'config-profile.json.j2') | from_json }}"
    reality_inbounds:
      - tag: vless-reality-node-1
        target: 127.0.0.1:8443
        server_names: [node.example.com]
    required_block_cidrs: [10.0.0.0/8, 192.168.0.0/16]
  register: profile
"""

RETURN = r"""
uuid:
  description: UUID of the profile (empty when it does not exist or would be created in check mode).
  returned: always
  type: str
inbounds:
  description: Mapping of inbound tag to inbound UUID.
  returned: always
  type: dict
changed:
  description: True exactly when a create, update or delete was sent (or would be, in check mode).
  returned: always
  type: bool
diff:
  description: Before and after text of the profile with secret values redacted.
  returned: always
  type: dict
warnings:
  description: A warning names the JSON paths where the Panel stored something different from what was sent.
  returned: when the read-back differs
  type: list
"""

import copy
import ipaddress
import json
import re
import secrets

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.xvpn.remnawave.plugins.module_utils import lan_rules
from ansible_collections.xvpn.remnawave.plugins.module_utils.remnawave import (
    RemnawaveClient,
    apply_panel_mutations,
    common_argument_spec,
    diff_paths,
    find_by,
    mark_apply_pending,
    normalize,
    redact,
)

NAME_RULE = re.compile(r"^[A-Za-z0-9_ -]{2,30}$")
PLACEHOLDER = "<generated on apply>"
OVERRIDE = "xvpn_node_profile_override"


def _reality(inbound):
    stream = inbound.setdefault("streamSettings", {})
    return stream.setdefault("realitySettings", {})


def _find_inbound(config, tag):
    return find_by((config or {}).get("inbounds"), "tag", tag)


def _split_names(names):
    out = []
    for name in names or []:
        for part in str(name).split(","):
            part = part.strip()
            if part not in out:
                out.append(part)
    return out


def _parse_network(text):
    return ipaddress.ip_network(str(text), strict=False)


def _entries(rule_ip):
    """Parsed networks of an ip list, or None when the list is not a list of valid networks."""
    if not isinstance(rule_ip, list) or not rule_ip:
        return None
    try:
        return [_parse_network(item) for item in rule_ip]
    except ValueError:
        return None


def _covers(required, rule_ip):
    """Every required network is a subnet of some entry of the same IP version (cross-version subnet_of raises)."""
    nets = _entries(rule_ip)
    if nets is None:
        return False
    return all(any(r.version == n.version and r.subnet_of(n) for n in nets) for r in required)


def _inside(rule_ip, allowed):
    """Every entry of the ip list is a subnet of some allowed network of the same IP version."""
    nets = _entries(rule_ip)
    if nets is None:
        return False
    return all(any(n.version == a.version and n.subnet_of(a) for a in allowed) for n in nets)


def _networks(module, field, items):
    out = []
    for item in items:
        try:
            out.append(_parse_network(item))
        except ValueError:
            module.fail_json(msg="%s entry %r is not a valid network" % (field, item))
    return out


def _addresses(module, field, items):
    out = []
    for item in items:
        try:
            out.append(ipaddress.ip_address(str(item)))
        except ValueError:
            module.fail_json(msg="%s entry %r is not a valid IP address" % (field, item))
    return out


def _is_dns_rule(rule, dns_tag, dns_outbound_tag):
    return (
        isinstance(rule, dict)
        and set(rule) == {"type", "inboundTag", "outboundTag"}
        and rule.get("inboundTag") == [dns_tag]
        and rule.get("outboundTag") == dns_outbound_tag
    )


def _outbound(config, tag):
    return find_by((config or {}).get("outbounds"), "tag", tag) or {}


def _fail_override(module, text):
    module.fail_json(msg="%s; %s must not change it" % (text, OVERRIDE))


def enforce_own_and_lan(module, desired, own, lan, required_cidrs, block_tag, direct_tag, dns_tag, dns_outbound_tag):
    rules = (desired.get("routing") or {}).get("rules") or []
    client = [r for r in rules if not _is_dns_rule(r, dns_tag, dns_outbound_tag)]
    first = client[0] if client else None
    if (
        not isinstance(first, dict)
        or first.get("outboundTag") != block_tag
        or not set(first) <= {"type", "ip", "outboundTag", "ruleTag"}
        or not _covers(own, first.get("ip"))
    ):
        _fail_override(
            module,
            "the first client routing rule must be the %s rule over every own address of the node (LAN-03, D-04); "
            "an override of routing.rules has to keep it first" % block_tag,
        )
    final_rules = (_outbound(desired, direct_tag).get("settings") or {}).get("finalRules")
    head = final_rules[0] if isinstance(final_rules, list) and final_rules else None
    if not isinstance(head, dict) or head.get("action") != "block" or not _covers(own, head.get("ip")):
        _fail_override(
            module,
            "the first finalRules entry of outbound %s must block every own address of the node (LAN-03, D-04)"
            % direct_tag,
        )
    for entry in final_rules:
        if isinstance(entry, dict) and entry.get("action") == "allow" and "ip" in entry and _entries(entry["ip"]) is None:
            _fail_override(module, "an allow entry of the finalRules of outbound %s lists an invalid ip" % direct_tag)
    if not lan:
        return
    blocked = None
    if required_cidrs:
        for idx, rule in enumerate(client):
            if idx and isinstance(rule, dict) and rule.get("outboundTag") == block_tag and set(required_cidrs) <= set(
                rule.get("ip") or []
            ):
                blocked = idx
                break
        if blocked is None:
            _fail_override(module, "the %s rule over xvpn_node_blocked_cidrs must follow the own %s rule" % (block_tag, block_tag))
    between = client[1:blocked] if blocked is not None else client[1:]
    ok = (
        len(between) == 1
        and isinstance(between[0], dict)
        and between[0].get("outboundTag") == direct_tag
        and _inside(between[0].get("ip"), lan)
        and _covers(lan, between[0].get("ip"))
    )
    if not ok:
        _fail_override(
            module,
            "between the own and the blocked-CIDR %s rule there must be exactly one %s rule over the LAN "
            "(xvpn_node_lan_cidrs), no entry of it outside the LAN (D-04, D-05)" % (block_tag, direct_tag),
        )
    settings = _outbound(desired, direct_tag).get("settings") or {}
    strategy = str(settings.get("domainStrategy") or "")
    if not (strategy.startswith("UseIP") or strategy.startswith("ForceIP")):
        _fail_override(
            module,
            "outbound %s needs settings.domainStrategy UseIP or ForceIP, otherwise a domain is not checked against "
            "the finalRules (D-05)" % direct_tag,
        )
    allows = [e for e in final_rules if isinstance(e, dict) and e.get("action") == "allow"]
    if (
        not allows
        or any(not _inside(e.get("ip"), lan) for e in allows)
        or not any(_covers(lan, e.get("ip")) for e in allows)
    ):
        _fail_override(
            module,
            "the allow entries of the finalRules of outbound %s must cover the LAN and lie inside it (D-05)" % direct_tag,
        )


def enforce_no_dns_path(module, desired, dns_tag, dns_outbound_tag):
    """Without LAN DNS the profile carries no DNS path, so the _is_dns_rule exemption is unreachable (D-04)."""
    for inbound in desired.get("inbounds") or []:
        if isinstance(inbound, dict) and inbound.get("tag") == dns_tag:
            _fail_override(
                module,
                "without xvpn_node_lan_dns no inbound may carry the dns tag %s (it would skip the own BLOCK, D-04)" % dns_tag,
            )
    for rule in (desired.get("routing") or {}).get("rules") or []:
        if not isinstance(rule, dict):
            continue
        tags = rule.get("inboundTag")
        if isinstance(tags, str):
            tags = [tags]
        if isinstance(tags, list) and dns_tag in tags:
            _fail_override(module, "without xvpn_node_lan_dns no routing rule may match inboundTag %s" % dns_tag)
        if rule.get("outboundTag") == dns_outbound_tag:
            _fail_override(module, "without xvpn_node_lan_dns no routing rule may target outbound %s" % dns_outbound_tag)
    for outbound in desired.get("outbounds") or []:
        if isinstance(outbound, dict) and outbound.get("tag") == dns_outbound_tag:
            _fail_override(
                module,
                "without xvpn_node_lan_dns the profile must not define outbound %s (it is pinned only by required_dns)"
                % dns_outbound_tag,
            )


def enforce_dns(module, desired, dns_groups, upstreams, block_tag, dns_tag, dns_outbound_tag):
    declared = []
    for group in dns_groups:
        declared.extend(_addresses(module, "required_dns servers", group["servers"]))
    upstream_ips = _addresses(module, "required_dns_upstreams", upstreams)
    dns_set = set(declared) | set(upstream_ips)
    dns = desired.get("dns")
    if not isinstance(dns, dict) or dns.get("tag") != dns_tag or dns.get("disableFallbackIfMatch") is not True:
        _fail_override(
            module,
            "the dns block must carry tag %s and disableFallbackIfMatch true, otherwise names of a declared domain "
            "may be resolved by another server (D-06)" % dns_tag,
        )
    if any(isinstance(i, dict) and i.get("tag") == dns_tag for i in desired.get("inbounds") or []):
        _fail_override(
            module,
            "no inbound may carry the dns tag %s: client connections would match the dns rule that precedes the own "
            "block (D-04)" % dns_tag,
        )
    servers = dns.get("servers")
    if not isinstance(servers, list) or not servers:
        _fail_override(module, "the dns block lists no servers (D-06)")
    entries = []
    for server in servers:
        address = server.get("address") if isinstance(server, dict) else server
        if "localhost" in str(address).lower() or not isinstance(server, dict):
            _fail_override(
                module,
                "the dns block must not contain localhost or a string server: Xray attaches its local-TLD matchers "
                "(*.local) to it, so an internal name would leave the declared servers when the LAN server is silent (D-06)",
            )
        try:
            ip = ipaddress.ip_address(str(address))
        except ValueError:
            _fail_override(module, "dns server %r is not an IP address of the DNS set (D-06)" % (address,))
        if ip not in dns_set or server.get("port") != 53:
            _fail_override(
                module,
                "dns server %s:%s is not one of the declared DNS servers or upstreams on port 53 (D-06, user guidance)"
                % (address, server.get("port")),
            )
        entries.append((ip, server))
    managed = set()
    for group in dns_groups:
        for domain in group["domains"]:
            managed.add("domain:" + domain)
            for server in group["servers"]:
                address = ipaddress.ip_address(str(server))
                if not any(
                    ip == address
                    and srv.get("port") == 53
                    and "domain:" + domain in (srv.get("domains") or [])
                    and srv.get("skipFallback") is True
                    for ip, srv in entries
                ):
                    _fail_override(
                        module,
                        "dns server %s of domain %s must be an entry on port 53 with the matcher domain:%s and "
                        "skipFallback true (D-06)" % (server, domain, domain),
                    )
    for ip, srv in entries:
        domains = srv.get("domains")
        if domains:
            for matcher in domains:
                owners = [
                    ipaddress.ip_address(str(server))
                    for group in dns_groups
                    if matcher in ["domain:" + d for d in group["domains"]]
                    for server in group["servers"]
                ]
                if matcher in managed and ip not in owners:
                    _fail_override(
                        module,
                        "dns server %s lists the managed matcher %s without being declared for it (D-06)" % (ip, matcher),
                    )
        elif ip in declared:
            _fail_override(
                module,
                "dns server %s is a declared LAN server and may not also be a plain entry: names outside its domains "
                "would reach it (D-06)" % ip,
            )
    rules = (desired.get("routing") or {}).get("rules") or []
    dns_rules = [i for i, r in enumerate(rules) if _is_dns_rule(r, dns_tag, dns_outbound_tag)]
    client_idx = [i for i, r in enumerate(rules) if not _is_dns_rule(r, dns_tag, dns_outbound_tag)]
    if len(dns_rules) != 1 or not client_idx or dns_rules[0] > client_idx[0]:
        _fail_override(
            module,
            "exactly one routing rule with only the matcher inboundTag [%s] -> %s must precede the own %s rule" % (dns_tag, dns_outbound_tag, block_tag),
        )
    if any(isinstance(r, dict) and r.get("outboundTag") == dns_outbound_tag for r in (rules[i] for i in client_idx)):
        _fail_override(module, "no client routing rule may target outbound %s" % dns_outbound_tag)
    outbound = _outbound(desired, dns_outbound_tag)
    settings = outbound.get("settings")
    final = settings.get("finalRules") if isinstance(settings, dict) else None
    allow = final[0] if isinstance(final, list) and len(final) == 2 and isinstance(final[0], dict) else {}
    deny = final[1] if isinstance(final, list) and len(final) == 2 and isinstance(final[1], dict) else {}
    allow_nets = _entries(allow.get("ip"))
    deny_nets = _entries(deny.get("ip"))
    pinned = (
        outbound.get("protocol") == "freedom"
        and isinstance(settings, dict)
        and set(settings) == {"finalRules"}
        and set(allow) == {"action", "network", "port", "ip"}
        and allow.get("action") == "allow"
        and set(str(allow.get("network")).split(",")) == {"tcp", "udp"}
        and allow.get("port") == "53"
        and allow_nets is not None
        and len(allow_nets) == len(set(allow_nets))
        and set(n.network_address for n in allow_nets) == dns_set
        and all(n.num_addresses == 1 for n in allow_nets)
        and set(deny) == {"action", "ip"}
        and deny.get("action") == "block"
        and deny_nets is not None
        and _covers([_parse_network("0.0.0.0/0"), _parse_network("::/0")], deny.get("ip"))
    )
    if not pinned:
        _fail_override(
            module,
            "outbound %s must be a freedom outbound whose only setting is finalRules [allow exactly the DNS set on "
            "port 53 tcp,udp, block 0.0.0.0/0 and ::/0] (user guidance, T-04-18)" % dns_outbound_tag,
        )


def enforce_declared(
    module,
    desired,
    managed,
    required_cidrs,
    block_tag,
    own=(),
    lan=(),
    dns_groups=(),
    upstreams=(),
    direct_tag="DIRECT",
    dns_tag="xvpn-dns",
    dns_outbound_tag="DNS-DIRECT",
):
    inbounds = desired.get("inbounds")
    if not isinstance(inbounds, list) or not inbounds:
        module.fail_json(msg="config has no inbounds (the Panel rejects it)")
    tags = [i.get("tag") for i in inbounds if isinstance(i, dict)]
    if len(tags) != len(set(tags)) or not all(tags):
        module.fail_json(msg="every inbound needs a unique tag")
    for entry in managed:
        inbound = _find_inbound(desired, entry["tag"])
        if inbound is None:
            module.fail_json(msg="reality_inbounds tag %s is not an inbound of config" % entry["tag"])
        reality = (inbound.get("streamSettings") or {}).get("realitySettings") or {}
        if entry.get("target"):
            for field in ("target", "dest"):
                if field in reality or field == "target":
                    if reality.get(field) != entry["target"]:
                        module.fail_json(
                            msg="realitySettings.%s of managed inbound %s is managed by the collection "
                            "(xvpn_edge_https_address / xvpn_node_domain); remove it from %s"
                            % (field, entry["tag"], OVERRIDE)
                        )
        if entry.get("server_names"):
            if _split_names(reality.get("serverNames")) != _split_names(entry["server_names"]):
                module.fail_json(
                    msg="realitySettings.serverNames of managed inbound %s is managed by the collection "
                    "(xvpn_edge_https_address / xvpn_node_domain); remove it from %s" % (entry["tag"], OVERRIDE)
                )
    if required_cidrs:
        # An IP rule matches a domain destination only when routing resolves it (AsIs, the Xray default, never does),
        # and a sniffed domain replaces an IP destination unless sniffing is routeOnly: both reopen the private ranges.
        strategy = (desired.get("routing") or {}).get("domainStrategy")
        if strategy not in ("IPIfNonMatch", "IPOnDemand"):
            module.fail_json(
                msg="routing.domainStrategy must be IPIfNonMatch or IPOnDemand, otherwise the %s rule does not apply to "
                "domain destinations; %s must not change it" % (block_tag, OVERRIDE)
            )
        for entry in managed:
            sniffing = (_find_inbound(desired, entry["tag"]) or {}).get("sniffing") or {}
            if sniffing.get("enabled") and not sniffing.get("routeOnly"):
                module.fail_json(
                    msg="sniffing of managed inbound %s must set routeOnly: true, otherwise a sniffed domain replaces "
                    "the destination and bypasses the %s rule; %s must keep it" % (entry["tag"], block_tag, OVERRIDE)
                )
        rules = (desired.get("routing") or {}).get("rules") or []
        ok = any(
            isinstance(r, dict)
            and r.get("outboundTag") == block_tag
            and set(required_cidrs) <= set(r.get("ip") or [])
            for r in rules
        )
        if not ok:
            module.fail_json(
                msg="the private-destination %s rule over xvpn_node_blocked_cidrs is missing from the profile; "
                "%s replaces lists such as routing.rules instead of merging them, so an override of "
                "routing.rules must keep that rule (a LAN allow may precede it)" % (block_tag, OVERRIDE)
            )
    if own:
        enforce_own_and_lan(module, desired, own, lan, required_cidrs, block_tag, direct_tag, dns_tag, dns_outbound_tag)
    if dns_groups:
        enforce_dns(module, desired, dns_groups, upstreams, block_tag, dns_tag, dns_outbound_tag)
    else:
        enforce_no_dns_path(module, desired, dns_tag, dns_outbound_tag)


def enforce_lan_squads(
    module,
    desired,
    own,
    squads,
    lists,
    managed,
    block_tag,
    direct_tag,
    dns_tag,
    dns_outbound_tag,
    required_cidrs=(),
    dns_groups=(),
):
    """Squads mode: the final desired config must be exactly the declared squad shape (LSQ-03, LSQ-04)."""
    var = "xvpn_lan_squads"
    own_text = [str(n) for n in own]
    own_nets = _networks(module, "required_own_cidrs", own_text)
    problems = lan_rules.invariant_problems(desired)
    if problems:
        _fail_override(module, "%s: %s" % (var, "; ".join(problems)))
    # CR-01 holds in every mode and does not depend on enforce_declared
    strategy = (desired.get("routing") or {}).get("domainStrategy")
    if strategy not in ("IPIfNonMatch", "IPOnDemand"):
        _fail_override(
            module,
            "routing.domainStrategy must be IPIfNonMatch or IPOnDemand, otherwise the squad and %s rules do not apply "
            "to domain destinations" % block_tag,
        )
    for entry in managed:
        sniffing = (_find_inbound(desired, entry["tag"]) or {}).get("sniffing") or {}
        if sniffing.get("enabled") and not sniffing.get("routeOnly"):
            _fail_override(
                module,
                "sniffing of managed inbound %s must set routeOnly: true, otherwise a sniffed domain replaces the "
                "destination and bypasses the %s rules" % (entry["tag"], block_tag),
            )
    enforce_own_and_lan(module, desired, own_nets, (), required_cidrs, block_tag, direct_tag, dns_tag, dns_outbound_tag)
    expected = lan_rules.build_squad_blocks(squads, own_text)
    exp_rules = lan_rules.apply_user_lists({"routing": {"rules": expected["rules"]}}, lists)["routing"]["rules"]
    rules = (desired.get("routing") or {}).get("rules") or []
    client = [r for r in rules if not _is_dns_rule(r, dns_tag, dns_outbound_tag)]
    blocked = next(
        (i for i, r in enumerate(client) if i and isinstance(r, dict) and r.get("outboundTag") == block_tag), None
    )
    if blocked is None:
        _fail_override(module, "the %s rule over xvpn_node_blocked_cidrs must follow the squad rules" % block_tag)
    if required_cidrs and not _covers(_networks(module, "required_block_cidrs", list(required_cidrs)), client[blocked].get("ip")):
        _fail_override(module, "the %s rule after the squad rules must cover xvpn_node_blocked_cidrs" % block_tag)
    between = client[1:blocked]
    _compare_declared(module, "squad rule", between, exp_rules, "ruleTag", var, ())
    outbounds = desired.get("outbounds") or []
    wanted = dict((o["tag"], o) for o in expected["outbounds"])
    for outbound in outbounds:
        tag = str(outbound.get("tag", "")) if isinstance(outbound, dict) else ""
        if tag.startswith(lan_rules.OUTBOUND_PREFIX) and tag not in wanted:
            _fail_override(module, "%s: outbound %s is not declared by a squad" % (var, tag))
    for tag, want in sorted(wanted.items()):
        found = [o for o in outbounds if isinstance(o, dict) and o.get("tag") == tag]
        if len(found) != 1:
            _fail_override(module, "%s: outbound %s must exist exactly once" % (var, tag))
        got = found[0]
        settings = got.get("settings") if isinstance(got.get("settings"), dict) else {}
        if got.get("protocol") != "freedom" or not (
            str(settings.get("domainStrategy") or "").startswith(("UseIP", "ForceIP"))
        ):
            _fail_override(
                module, "%s: outbound %s must be a freedom outbound with domainStrategy UseIP or ForceIP" % (var, tag)
            )
        _compare_declared(module, "outbound", [got], [want], "tag", var, ("domainStrategy",))
    plain = (_outbound(desired, direct_tag).get("settings") or {}).get("finalRules")
    if not (
        isinstance(plain, list)
        and len(plain) == 1
        and isinstance(plain[0], dict)
        and set(plain[0]) == {"action", "ip"}
        and plain[0]["action"] == "block"
        and _covers(own_nets, plain[0]["ip"])
        and _inside(plain[0]["ip"], own_nets)
    ):
        _fail_override(
            module,
            "%s: the finalRules of outbound %s must be exactly [block own addresses]: LAN is reachable only through a "
            "per-squad DIRECT-<squad> outbound gated by a user rule (LSQ-04)" % (var, direct_tag),
        )
    if dns_groups:
        nets = [ipaddress.ip_network(e["cidr"]) for s in squads for e in s["entries"]]
        for group in dns_groups:
            for server in group["servers"]:
                address = ipaddress.ip_address(str(server))
                if not any(address in net for net in nets):
                    module.fail_json(
                        msg="xvpn_node_lan_dns server %s lies outside every subnet of xvpn_lan_squads" % server
                    )
    ids = set(i for ids in lists.values() for i in ids)
    if len(ids) > lan_rules.MEMBER_CEILING:
        module.warn(
            "xvpn_lan_squads: %d unique user ids exceed the ceiling of %d (06-CONTEXT D-11); the profile grows with "
            "every member" % (len(ids), lan_rules.MEMBER_CEILING)
        )


def _compare_declared(module, what, got_items, want_items, key, var, ignore):
    """Items must equal the declaration (user lists of rules compared too); an ADDED key gets its own message."""
    if len(got_items) != len(want_items):
        _fail_override(
            module,
            "%s: the %ss must be exactly the declared ones (%d expected, %d found, in order)"
            % (var, what, len(want_items), len(got_items)),
        )
    for got, want in zip(got_items, want_items):
        if lan_rules.normalize(got) == lan_rules.normalize(want):
            continue
        label = want.get(key)
        if isinstance(got, dict) and set(want) < set(got) and all(
            lan_rules.normalize(got[k]) == lan_rules.normalize(v) for k, v in want.items()
        ):
            _fail_override(
                module,
                "%s: extending the LAN squad rules is not supported in squads mode (%s %s carries the extra keys %s)"
                % (var, what, label, ", ".join(sorted(set(got) - set(want)))),
            )
        _fail_override(module, "%s: %s %s differs from the declaration" % (var, what, label))


class Keys(object):
    """Lazy source of one x25519 batch per run (the Panel returns 30 keypairs per call)."""

    def __init__(self, client):
        self.client = client
        self.batch = None
        self.used = 0

    def next_private(self):
        if self.batch is None:
            data = self.client.get("/api/system/tools/x25519/generate") or {}
            self.batch = [k for k in data.get("keypairs") or [] if k.get("privateKey")]
        if self.used >= len(self.batch):
            self.client.module.fail_json(msg="the Panel x25519 tool returned no usable keypair")
        key = self.batch[self.used]["privateKey"]
        self.used += 1
        return key


def inject_keys(module, desired, stored_config, managed, keys, name):
    """D-03: drop any declared key material, then fill stored keys or generate new ones once."""
    for entry in managed:
        tag = entry["tag"]
        inbound = _find_inbound(desired, tag)
        if inbound is None:
            module.fail_json(msg="reality_inbounds tag %s is not an inbound of config" % tag)
        reality = _reality(inbound)
        for key in ("privateKey", "publicKey", "shortIds"):
            reality.pop(key, None)
        stored = _find_inbound(stored_config, tag)
        if stored is not None:
            sreal = (stored.get("streamSettings") or {}).get("realitySettings") or {}
            if not sreal.get("privateKey") or not sreal.get("shortIds"):
                module.fail_json(
                    msg="stored profile %s inbound %s has no privateKey/shortIds; delete the profile in the Panel "
                    "to re-key (clients must be re-issued)" % (name, tag)
                )
            reality["privateKey"] = sreal["privateKey"]
            reality["shortIds"] = copy.deepcopy(sreal["shortIds"])
        elif module.check_mode:
            reality["privateKey"] = PLACEHOLDER
            reality["shortIds"] = [PLACEHOLDER]
        else:
            length = entry["short_id_length"]
            reality["privateKey"] = keys.next_private()
            reality["shortIds"] = [secrets.token_hex(length // 2) for _ in range(entry["short_ids"])]


def read_profiles(client):
    data = client.get("/api/config-profiles") or {}
    return data.get("configProfiles") or []


def inbound_map(profile):
    return dict((i.get("tag"), i.get("uuid")) for i in (profile or {}).get("inbounds") or [])


def main():
    spec = common_argument_spec()
    spec.update(
        name=dict(type="str", required=True),
        state=dict(type="str", default="present", choices=["present", "absent"]),
        config=dict(type="dict"),
        reality_inbounds=dict(
            type="list",
            elements="dict",
            default=[],
            options=dict(
                tag=dict(type="str", required=True),
                short_ids=dict(type="int", default=2),
                short_id_length=dict(type="int", default=16),
                target=dict(type="str"),
                server_names=dict(type="list", elements="str"),
            ),
        ),
        required_block_cidrs=dict(type="list", elements="str", default=[]),
        block_outbound_tag=dict(type="str", default="BLOCK"),
        required_own_cidrs=dict(type="list", elements="str", default=[]),
        required_lan_cidrs=dict(type="list", elements="str", default=[]),
        lan_squads=dict(type="dict", default={}),
        lan_squad_users=dict(type="dict", default={}),
        required_dns=dict(
            type="list",
            elements="dict",
            default=[],
            options=dict(
                domains=dict(type="list", elements="str", required=True),
                servers=dict(type="list", elements="str", required=True),
            ),
        ),
        required_dns_upstreams=dict(type="list", elements="str", default=[]),
        direct_outbound_tag=dict(type="str", default="DIRECT"),
        dns_tag=dict(type="str", default="xvpn-dns"),
        dns_outbound_tag=dict(type="str", default="DNS-DIRECT"),
        apply_pending_file=dict(type="path"),
    )
    module = AnsibleModule(
        argument_spec=spec,
        supports_check_mode=True,
        required_if=[("state", "present", ["config"])],
    )
    p = module.params
    name = p["name"]
    declared = p.get("config")
    # the invocation echoes module.params: keep key material out of it
    if declared is not None:
        module.params["config"] = redact(declared)

    if not NAME_RULE.match(name):
        module.fail_json(msg="name %r violates the Panel rule ^[A-Za-z0-9_ -]{2,30}$ (no dots)" % name)
    if name == "Default-Profile":
        module.fail_json(msg="Default-Profile is reserved by the Panel")
    for entry in p["reality_inbounds"]:
        length = entry["short_id_length"]
        if length < 2 or length > 16 or length % 2:
            module.fail_json(msg="short_id_length must be an even number from 2 to 16")
        if entry["short_ids"] < 1:
            module.fail_json(msg="short_ids must be at least 1")

    desired = None
    if p["state"] == "present":
        desired = copy.deepcopy(declared)
        own = _networks(module, "required_own_cidrs", p["required_own_cidrs"])
        lan = _networks(module, "required_lan_cidrs", p["required_lan_cidrs"])
        _networks(module, "required_block_cidrs", p["required_block_cidrs"])
        squads = []
        lists = {}
        if p["lan_squads"]:
            if lan:
                module.fail_json(
                    msg="xvpn_node_lan_cidrs and xvpn_node_lan_squads_enabled are mutually exclusive on one node: "
                    "use either the shared LAN set or the LAN squads"
                )
            if not p["required_block_cidrs"] or not p["required_own_cidrs"]:
                module.fail_json(
                    msg="lan_squads needs a non-empty required_block_cidrs and a non-empty required_own_cidrs: "
                    "the squad subnets are checked against the blocked ranges and the own addresses of the node "
                    "must be blocked before any LAN access is declared"
                )
            # The same rules as the role pre-flight: the module is public API and must not trust its caller
            # (IPv6, public ranges, loopback, link-local and cloud metadata must never become a squad subnet).
            try:
                declared_problems = lan_rules.declaration_problems(
                    p["lan_squads"], p["required_block_cidrs"], p["required_own_cidrs"]
                )
            except ValueError as exc:
                declared_problems = [str(exc)]
            if declared_problems:
                module.fail_json(msg="xvpn_lan_squads: %s" % "; ".join(declared_problems))
            try:
                squads = lan_rules.normalize_squads(p["lan_squads"])
                lists = dict(
                    (str(k), sorted(set(str(i) for i in (v or [])), key=lambda x: int(x)))
                    for k, v in p["lan_squad_users"].items()
                )
            except ValueError as exc:
                module.fail_json(msg="xvpn_lan_squads / lan_squad_users: %s" % exc)
        if (lan or p["required_dns"] or squads) and not own:
            module.fail_json(
                msg="required_lan_cidrs, lan_squads and required_dns need required_own_cidrs: the own addresses of "
                "the node must be blocked before any LAN access is declared"
            )
        if squads:
            try:
                desired = lan_rules.apply_user_lists(desired, lists)
            except ValueError as exc:
                module.fail_json(msg="lan_squad_users: %s" % exc)
        enforce_declared(
            module,
            desired,
            p["reality_inbounds"],
            p["required_block_cidrs"],
            p["block_outbound_tag"],
            own=own,
            lan=lan,
            dns_groups=p["required_dns"],
            upstreams=p["required_dns_upstreams"],
            direct_tag=p["direct_outbound_tag"],
            dns_tag=p["dns_tag"],
            dns_outbound_tag=p["dns_outbound_tag"],
        )
        if squads:
            enforce_lan_squads(
                module,
                desired,
                [str(n) for n in p["required_own_cidrs"]],
                squads,
                lists,
                p["reality_inbounds"],
                p["block_outbound_tag"],
                p["direct_outbound_tag"],
                p["dns_tag"],
                p["dns_outbound_tag"],
                required_cidrs=p["required_block_cidrs"],
                dns_groups=p["required_dns"],
            )
        try:
            apply_panel_mutations(desired)
        except ValueError as exc:
            module.fail_json(msg=str(exc))

    client = RemnawaveClient(module)
    stored = find_by(read_profiles(client), "name", name)

    if p["state"] == "absent":
        if stored is None:
            module.exit_json(changed=False, uuid="", inbounds={}, diff={"before": "", "after": ""})
        diff = {"before": json.dumps(redact(stored.get("config")), indent=2, sort_keys=True), "after": ""}
        if not module.check_mode:
            client.delete("/api/config-profiles/%s" % stored["uuid"])
        module.exit_json(changed=True, uuid=stored["uuid"], inbounds=inbound_map(stored), diff=diff)

    stored_config = stored.get("config") if stored else None
    inject_keys(module, desired, stored_config, p["reality_inbounds"], Keys(client), name)

    before = redact(stored_config) if stored else {}
    diff = {
        "before": json.dumps(before, indent=2, sort_keys=True) if stored else "",
        "after": json.dumps(redact(desired), indent=2, sort_keys=True),
    }
    if stored is not None and normalize(stored_config) == normalize(desired):
        module.exit_json(changed=False, uuid=stored["uuid"], inbounds=inbound_map(stored), diff=diff)
    if module.check_mode:
        module.exit_json(
            changed=True,
            uuid=stored["uuid"] if stored else "",
            inbounds=inbound_map(stored) if stored else {},
            diff=diff,
        )

    # The marker goes first: once the Panel accepted the write, an interrupted run must still leave it behind.
    if p["apply_pending_file"]:
        try:
            mark_apply_pending(p["apply_pending_file"], {"profile": name, "reason": "config profile write"})
        except OSError as exc:
            module.fail_json(msg="cannot write the pending-apply marker %s: %s" % (p["apply_pending_file"], exc))
    if stored is None:
        client.post("/api/config-profiles", {"name": name, "config": desired})
    else:
        client.patch("/api/config-profiles", {"uuid": stored["uuid"], "config": desired})

    after = find_by(read_profiles(client), "name", name)
    warnings = []
    if after is None:
        module.fail_json(msg="profile %s is not listed by the Panel after the write" % name)
    if normalize(after.get("config")) != normalize(desired):
        paths = diff_paths(after.get("config"), desired)
        warnings.append(
            "Panel transformed profile %s at %s; the next run will PATCH again - report this mutation"
            % (name, ", ".join(paths) or "$")
        )
    for text in warnings:
        module.warn(text)
    module.exit_json(changed=True, uuid=after["uuid"], inbounds=inbound_map(after), diff=diff)


if __name__ == "__main__":
    main()
