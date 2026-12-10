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
import re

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
        try:
            nets.add(ipaddress.ip_network(str(address).strip() + "/32"))
        except ValueError:
            raise AnsibleFilterError("node_own_cidrs: all_ipv4_addresses holds %r, which is not an IPv4 address" % (address,))

    v6_nets = set()
    for name in facts.get("interfaces", []):
        iface = facts.get(_interface_key(name)) or {}
        for entry in iface.get("ipv6", []) or []:
            try:
                addr = ipaddress.ip_address(str(entry["address"]).strip().split("%", 1)[0])
                prefix = max(int(entry["prefix"]), _V6_CAP)
            except (KeyError, TypeError, ValueError):
                raise AnsibleFilterError(
                    "node_own_cidrs: interface %s has an unusable ipv6 fact entry %r (needs a valid address and prefix)"
                    % (name, entry)
                )
            if not _is_foreign_v6(addr):
                continue
            v6_nets.add(ipaddress.ip_network("%s/%d" % (addr, prefix), strict=False))
    for address in facts.get("all_ipv6_addresses", []) or []:
        try:
            addr = ipaddress.ip_address(str(address).strip().split("%", 1)[0])
        except ValueError:
            raise AnsibleFilterError("node_own_cidrs: all_ipv6_addresses holds %r, which is not an IP address" % (address,))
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


_DOMAIN = re.compile(r"^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)([.][a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$")
_V6_MSG = "IPv6 LAN subnets are not supported in v1"
_NO_LAN_V4 = (
    (ipaddress.ip_network("127.0.0.0/8"), "the loopback range 127.0.0.0/8"),
    (ipaddress.ip_network("0.0.0.0/8"), "the unspecified range 0.0.0.0/8"),
    (
        ipaddress.ip_network("169.254.0.0/16"),
        "the link-local range 169.254.0.0/16 (it holds the cloud metadata service)",
    ),
)


def _lan_cidr_errors(lan_cidrs, blocked):
    errors = []
    lan_nets = []
    for raw in lan_cidrs:
        net = _parse_net(raw)
        if net is None:
            errors.append("xvpn_node_lan_cidrs: %r is not a network CIDR (host bits must be zero)" % (raw,))
            continue
        if net.version != 4:
            errors.append("xvpn_node_lan_cidrs: %s: %s" % (net, _V6_MSG))
            continue
        if not any(net.version == b.version and net.subnet_of(b) for b in blocked):
            errors.append(
                "xvpn_node_lan_cidrs: %s is not inside a private or reserved range of xvpn_node_blocked_cidrs "
                "(a public range or a supernet is never a LAN)" % net
            )
            continue
        forbidden = next((text for n, text in _NO_LAN_V4 if net.overlaps(n)), None)
        if forbidden is not None:
            errors.append("xvpn_node_lan_cidrs: %s overlaps %s" % (net, forbidden))
            continue
        if net in lan_nets:
            errors.append("xvpn_node_lan_cidrs: duplicate entry %s" % net)
            continue
        clash = next((n for n in lan_nets if net.overlaps(n)), None)
        if clash is not None:
            errors.append("xvpn_node_lan_cidrs: %s overlaps %s" % (net, clash))
            continue
        lan_nets.append(net)
    return errors, lan_nets


def _lan_dns_errors(lan_dns, lan_nets, own, upstreams, label="xvpn_node_lan_cidrs entry"):
    errors = []
    domains_of = []
    if not isinstance(upstreams, list) or not upstreams:
        errors.append(
            "xvpn_node_lan_dns: the node has no nameservers in /etc/resolv.conf, names outside the declared "
            "domains would have no upstream"
        )
    else:
        for item in upstreams:
            if "%" in str(item):
                errors.append(
                    "xvpn_node_lan_dns: the resolv.conf nameserver %r carries an IPv6 zone id, which Xray cannot use "
                    "as a DNS address" % (item,)
                )
            elif _parse_ip(item) is None:
                errors.append("xvpn_node_lan_dns: the resolv.conf nameserver %r is not an IP address" % (item,))
    for index, grp in enumerate(lan_dns):
        domains = grp.get("domains") if isinstance(grp, dict) else None
        servers = grp.get("servers") if isinstance(grp, dict) else None
        if not isinstance(domains, list) or not domains or not isinstance(servers, list) or not servers:
            errors.append("xvpn_node_lan_dns: entry %d needs a non-empty domains list and a non-empty servers list" % (index + 1))
            domains_of.append([])
            continue
        good = []
        for domain in domains:
            if not isinstance(domain, str) or len(domain) > 253 or not _DOMAIN.match(domain):
                errors.append(
                    "xvpn_node_lan_dns: domain %r must be a bare lowercase name (LDH labels, punycode for IDN, no "
                    "trailing dot, no matcher prefix)" % (domain,)
                )
            else:
                good.append(domain)
        domains_of.append(good)
        for server in servers:
            addr = _parse_ip(server)
            if addr is None:
                errors.append("xvpn_node_lan_dns: server %r is not an IP address" % (server,))
            elif addr.version != 4:
                errors.append("xvpn_node_lan_dns: server %s: %s" % (addr, _V6_MSG))
            else:
                if any(_parse_ip(u) == addr for u in (upstreams if isinstance(upstreams, list) else [])):
                    errors.append(
                        "xvpn_node_lan_dns: server %s is also a resolv.conf nameserver of the node: names outside the "
                        "declared domains would reach it (a declared LAN server may not be a plain upstream)" % addr
                    )
                if not any(addr in n for n in lan_nets):
                    errors.append("xvpn_node_lan_dns: server %s is outside every %s" % (addr, label))
                if any(addr.version == n.version and addr in n for n in own):
                    errors.append("xvpn_node_lan_dns: server %s is an own address of the node" % addr)
    for i in range(len(domains_of)):
        for j in range(i + 1, len(domains_of)):
            for a in domains_of[i]:
                for b in domains_of[j]:
                    if a == b:
                        errors.append("xvpn_node_lan_dns: domain %s is declared in two groups" % a)
                    elif a.endswith("." + b) or b.endswith("." + a):
                        errors.append(
                            "xvpn_node_lan_dns: domains %s and %s of different groups are nested, first match would "
                            "have to pick one" % (a, b)
                        )
    return errors


# Public cross-filter API: node_lan_squads.py reuses the v1.0 DNS rules through this name (D-03, one set of DNS rules).
lan_dns_errors = _lan_dns_errors


def node_lan_errors(lan_cidrs, lan_dns, blocked_cidrs, own_cidrs, upstreams=None):
    """Return the problems of the LAN inputs (empty means valid). Every message starts with the variable name."""
    if not isinstance(lan_cidrs, list):
        return ["xvpn_node_lan_cidrs must be a list of CIDRs (use [] for no LAN), got %r" % (lan_cidrs,)]
    if not isinstance(lan_dns, list):
        return ["xvpn_node_lan_dns must be a list of DNS groups (use [] for none), got %r" % (lan_dns,)]
    blocked = [n for n in (_parse_net(b) for b in (blocked_cidrs or [])) if n is not None]
    own = [n for n in (_parse_net(o) for o in (own_cidrs or [])) if n is not None]
    errors, lan_nets = _lan_cidr_errors(lan_cidrs, blocked)
    if lan_dns and not lan_cidrs:
        errors.append("xvpn_node_lan_dns is set but xvpn_node_lan_cidrs is empty: declare the LAN subnets first")
    elif lan_dns:
        errors.extend(_lan_dns_errors(lan_dns, lan_nets, own, upstreams))
    return errors


class FilterModule(object):
    def filters(self):
        return {"node_own_cidrs": node_own_cidrs, "node_lan_errors": node_lan_errors}
