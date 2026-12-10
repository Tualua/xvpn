# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
name: node_lan_squads_blocks
short_description: Outbounds and routing rules of the LAN squads of a node profile
version_added: "0.1.0"
description:
  - Turns the raw C(xvpn_lan_squads) map into the Xray outbounds C(DIRECT-<tag>) and the routing rules C(xvpn-lan:<tag>)
    through the shared library C(lan_rules), the same function the module C(remnawave_config_profile) recomputes.
  - Every rule carries the sentinel user C(xvpn:noone), so a squad without members matches nobody.
positional: squads_map, own
options:
  squads_map:
    description: Map of squad name to a list of subnets (strings or C({cidr, ports}) objects).
    type: dict
    required: true
  own:
    description: Own addresses of the node as CIDRs (blocked first in every squad outbound).
    type: list
    elements: str
    required: true
"""

RETURN = r"""
_value:
  description: Dict with the lists C(outbounds) and C(rules).
  type: dict
"""

import ipaddress
import json

from ansible.errors import AnsibleFilterError

from ansible_collections.xvpn.remnawave.plugins.filter.node_lan import lan_dns_errors
from ansible_collections.xvpn.remnawave.plugins.module_utils import lan_rules


def node_lan_squads_blocks(squads_map, own):
    try:
        return lan_rules.build_squad_blocks(lan_rules.normalize_squads(squads_map), list(own))
    except ValueError as exc:
        raise AnsibleFilterError("node_lan_squads_blocks: %s" % exc)


def node_lan_squads_cidrs(squads_map):
    """Sorted unique IPv4 squad subnets as {cidr, address}; address always lies inside the subnet (route probe)."""
    try:
        squads = lan_rules.normalize_squads(squads_map)
    except ValueError as exc:
        raise AnsibleFilterError("node_lan_squads_cidrs: %s" % exc)
    nets = {}
    for squad in squads:
        for entry in squad["entries"]:
            net = ipaddress.ip_network(entry["cidr"])
            if net.version == 4:
                nets[net] = True
    result = []
    for net in sorted(nets, key=lambda n: (int(n.network_address), n.prefixlen)):
        address = net.network_address + 1 if net.prefixlen <= 30 else net.network_address
        result.append({"cidr": str(net), "address": str(address)})
    return result


def node_lan_squads_errors(squads_map, lan_dns, blocked, own, upstreams=None):
    """Problems of the squad inputs: declaration problems plus the v1.0 LAN-DNS rules against the squad union."""
    if not isinstance(lan_dns, list):
        return ["xvpn_node_lan_dns must be a list of DNS groups (use [] for none), got %r" % (lan_dns,)]
    try:
        problems = lan_rules.declaration_problems(squads_map, list(blocked or []), list(own or []))
    except ValueError as exc:
        return ["xvpn_lan_squads: %s" % exc]
    if problems or not lan_dns:
        return problems
    union = []
    for squad in lan_rules.normalize_squads(squads_map):
        union.extend(ipaddress.ip_network(e["cidr"]) for e in squad["entries"])
    union = list(ipaddress.collapse_addresses([n for n in union if n.version == 4]))
    own_nets = []
    for item in own or []:
        try:
            own_nets.append(ipaddress.ip_network(str(item).strip(), strict=False))
        except ValueError:
            continue
    problems.extend(lan_dns_errors(lan_dns, union, own_nets, upstreams, label="xvpn_lan_squads subnet"))
    return problems


def node_lan_squads_warnings(squads_map):
    try:
        return lan_rules.declaration_warnings(lan_rules.normalize_squads(squads_map))
    except ValueError as exc:
        raise AnsibleFilterError("node_lan_squads_warnings: %s" % exc)


def _route_object(stdout):
    data = json.loads(stdout)
    if isinstance(data, list):
        if len(data) != 1:
            raise ValueError("expected one route")
        data = data[0]
    if not isinstance(data, dict):
        raise ValueError("expected an object")
    return data


def _json_list(value, what):
    """A list from a list or from its JSON text (a Jinja block renders text, not a list, in newer ansible-core)."""
    if isinstance(value, (str, bytes)):
        text = value.decode("utf-8") if isinstance(value, bytes) else value
        try:
            value = json.loads(text) if text.strip() else []
        except ValueError as exc:
            raise AnsibleFilterError("node_lan_route_warnings: %s is not valid JSON: %s" % (what, exc))
    if value is None:
        return []
    if not isinstance(value, list):
        raise AnsibleFilterError("node_lan_route_warnings: %s must be a list" % what)
    return value


def node_lan_route_warnings(probes, defaults):
    """Warnings for squad subnets without a route or reached through a default gateway (LSQ-07)."""
    probes = _json_list(probes, "probes")
    defaults = _json_list(defaults, "defaults")
    gateways = set()
    for route in defaults or []:
        if isinstance(route, dict) and route.get("gateway"):
            gateways.add(str(route["gateway"]))
    warnings = []
    for probe in probes or []:
        cidr = probe.get("cidr")
        if probe.get("rc") not in (0, "0", None):
            warnings.append("xvpn_lan_squads: %s has no route from the node" % cidr)
            continue
        try:
            route = _route_object(probe.get("stdout") or "")
        except ValueError:
            warnings.append("xvpn_lan_squads: %s route check could not parse the output of ip route get" % cidr)
            continue
        if route.get("gateway") and str(route["gateway"]) in gateways:
            warnings.append(
                "xvpn_lan_squads: %s is routed through the default gateway (the subnet is declared but reached via "
                "the default route; check the LAN uplink of the node)" % cidr
            )
    return warnings


class FilterModule(object):
    def filters(self):
        return {
            "node_lan_squads_blocks": node_lan_squads_blocks,
            "node_lan_squads_cidrs": node_lan_squads_cidrs,
            "node_lan_squads_errors": node_lan_squads_errors,
            "node_lan_squads_warnings": node_lan_squads_warnings,
            "node_lan_route_warnings": node_lan_route_warnings,
        }
