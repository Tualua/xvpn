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


def _parse_net(text):
    try:
        return ipaddress.ip_network(str(text).strip(), strict=True)
    except ValueError:
        return None


def _parse_ip(text):
    try:
        return ipaddress.ip_address(str(text).strip())
    except ValueError:
        return None


def node_lan_errors(lan_cidrs, lan_dns, blocked_cidrs, own_cidrs, upstreams=None):
    """Return the list of problems of the LAN inputs (empty means valid). Every message starts with the variable name."""
    errors = []
    if not isinstance(lan_cidrs, list):
        return ["xvpn_node_lan_cidrs must be a list of CIDRs (use [] for no LAN), got %r" % (lan_cidrs,)]
    if not isinstance(lan_dns, list):
        return ["xvpn_node_lan_dns must be a list of DNS groups (use [] for none), got %r" % (lan_dns,)]
    blocked = [n for n in (_parse_net(b) for b in (blocked_cidrs or [])) if n is not None]
    own = [n for n in (_parse_net(o) for o in (own_cidrs or [])) if n is not None]

    lan_nets = []
    for raw in lan_cidrs:
        net = _parse_net(raw)
        if net is None:
            errors.append("xvpn_node_lan_cidrs: %r is not a network CIDR (host bits must be zero)" % (raw,))
            continue
        lan_nets.append(net)
        if not any(net.version == b.version and net.subnet_of(b) for b in blocked):
            errors.append(
                "xvpn_node_lan_cidrs: %s is not inside a private or reserved range of xvpn_node_blocked_cidrs" % net
            )

    if lan_dns:
        if not isinstance(upstreams, list) or not upstreams:
            errors.append(
                "xvpn_node_lan_dns: the node has no nameservers in /etc/resolv.conf, names outside the declared "
                "domains would have no upstream"
            )
        else:
            for item in upstreams:
                if _parse_ip(item) is None:
                    errors.append("xvpn_node_lan_dns: the resolv.conf nameserver %r is not an IP address" % (item,))
        for group in lan_dns:
            servers = group.get("servers") if isinstance(group, dict) else None
            for server in servers or []:
                addr = _parse_ip(server)
                if addr is None:
                    errors.append("xvpn_node_lan_dns: server %r is not an IP address" % (server,))
                    continue
                if not any(addr.version == n.version and addr in n for n in lan_nets):
                    errors.append("xvpn_node_lan_dns: server %s is outside every xvpn_node_lan_cidrs entry" % addr)
                if any(addr.version == n.version and addr in n for n in own):
                    errors.append("xvpn_node_lan_dns: server %s is an own address of the node" % addr)
    return errors


class FilterModule(object):
    def filters(self):
        return {"node_own_cidrs": node_own_cidrs, "node_lan_errors": node_lan_errors}
