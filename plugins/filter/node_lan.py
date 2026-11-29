# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
name: node_own_cidrs
short_description: Own addresses of a node host as a sorted list of CIDRs
version_added: "0.1.0"
description:
  - Turns the Ansible facts of a node host into the list of CIDRs that the node profile always blocks (LAN-03).
  - The list holds the whole loopback (127.0.0.0/8 and ::1/128), every IPv4 address of the host as /32 (public
    interface addresses included), the on-link IPv6 subnet of every non-link-local interface address with the
    prefix length capped at /64 (a longer prefix stays as is), a /128 for every other IPv6 address of the host
    outside fe80::/10 and ::1, and O(public_ip) as /32 when it is not empty.
  - The result is sorted (IPv4 first, by address, then prefix length) and free of duplicates, so the same host always
    yields the same list.
positional: facts, public_ip
options:
  facts:
    description: The facts of the node host (C(ansible_facts)).
    type: dict
    required: true
  public_ip:
    description: Public IPv4 address of the node from the inventory (C(xvpn_public_ip)); empty when unset.
    type: str
    default: ""
"""

RETURN = r"""
_value:
  description: Sorted CIDR strings.
  type: list
  elements: str
"""

import ipaddress

from ansible.errors import AnsibleFilterError

_LINK_LOCAL_V6 = ipaddress.ip_network("fe80::/10")
_LOOPBACK_V6 = ipaddress.ip_address("::1")
_V6_CAP = 64


def _interface_key(name):
    return name.replace("-", "_").replace(".", "_")


def _is_foreign_v6(addr):
    return addr not in _LINK_LOCAL_V6 and addr != _LOOPBACK_V6


def node_own_cidrs(facts, public_ip=""):
    if not isinstance(facts, dict) or "all_ipv4_addresses" not in facts:
        raise AnsibleFilterError(
            "node_own_cidrs needs the host facts (all_ipv4_addresses is missing): gather facts on the node host "
            "(gather_facts: true) before the node role runs"
        )
    nets = {
        ipaddress.ip_network("127.0.0.0/8"),
        ipaddress.ip_network("::1/128"),
    }
    for address in facts["all_ipv4_addresses"]:
        nets.add(ipaddress.ip_network(str(address).strip() + "/32"))

    v6_nets = set()
    for name in facts.get("interfaces", []):
        iface = facts.get(_interface_key(name)) or {}
        for entry in iface.get("ipv6", []) or []:
            addr = ipaddress.ip_address(str(entry["address"]).strip().split("%", 1)[0])
            if not _is_foreign_v6(addr):
                continue
            prefix = max(int(entry["prefix"]), _V6_CAP)
            v6_nets.add(ipaddress.ip_network("%s/%d" % (addr, prefix), strict=False))
    for address in facts.get("all_ipv6_addresses", []) or []:
        addr = ipaddress.ip_address(str(address).strip().split("%", 1)[0])
        if not _is_foreign_v6(addr):
            continue
        if not any(addr in net for net in v6_nets):
            v6_nets.add(ipaddress.ip_network("%s/128" % addr))
    nets.update(v6_nets)

    if public_ip and str(public_ip).strip():
        try:
            nets.add(ipaddress.IPv4Network(str(public_ip).strip() + "/32"))
        except ValueError:
            raise AnsibleFilterError("xvpn_public_ip must be a plain IPv4 address, got %r" % str(public_ip))

    ordered = sorted(nets, key=lambda n: (n.version, int(n.network_address), n.prefixlen))
    return [str(n) for n in ordered]


class FilterModule(object):
    def filters(self):
        return {"node_own_cidrs": node_own_cidrs}
