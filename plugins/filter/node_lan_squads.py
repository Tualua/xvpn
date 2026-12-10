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

from ansible.errors import AnsibleFilterError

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


class FilterModule(object):
    def filters(self):
        return {
            "node_lan_squads_blocks": node_lan_squads_blocks,
            "node_lan_squads_cidrs": node_lan_squads_cidrs,
        }
