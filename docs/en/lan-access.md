[Русская версия](../ru/lan-access.md)

# LAN access

The primary scenario. Corporate remote access: clients connect from outside to `node:443`, the node sits in the internal network, and a trusted group reaches hosts of that network through the same single Reality inbound. Declare the private subnets behind the node in its host_vars:

```yaml
remnawave_nodes:
  hosts:
    node1:
      xvpn_node_domain: node1.example.com
      xvpn_node_lan_cidrs:
        - 10.20.0.0/24
        - 192.168.50.0/24
      xvpn_node_lan_dns:
        - domains: [corp.example.com]
          servers: [10.20.0.53]
        - domains: [corp.local]
          servers: [192.168.50.53]
```

- There is one inbound on 443 only. Every client of the node reaches every declared subnet, so any host inside them (the Panel too, if it sits there) is reachable by all clients of that node. Access to the node itself is still decided by `xvpn_node_squads`, the exact squad list of the node inbound: removing a squad from it removes the inbound from that squad on the next run, so its clients lose node and LAN access. The squads themselves and inbounds of other nodes are not touched.
- The own addresses of the node stay blocked even inside a declared subnet. Private, link-local and reserved destinations outside the declared subnets stay blocked as well, also when a name resolves to them.
- The CIDR rules: a LAN subnet lies inside the private IPv4 ranges or the CGNAT range of the blocked list (IPv6 ULA is not accepted for LAN, see below), has no host bits and overlaps no other LAN entry. LAN access is IPv4 only in v1: IPv6 LAN subnets and IPv6 LAN DNS servers are rejected (the node's own IPv6 addresses are still blocked).
- The CGNAT range 100.64.0.0/10 is accepted as a LAN subnet on purpose (real CGNAT and Tailscale LANs exist). On some cloud hosts it holds metadata endpoints (for example 100.100.100.200 on Alibaba Cloud), and every client of the node would reach them. Declare the narrowest prefix of the real LAN (for example a /24) instead of the whole range.
- DNS: names under a declared domain (and its subdomains, `*.local` included) are resolved only by that group's servers and never by any other resolver, even when those servers do not answer. Nested domains across groups are rejected. All other client names are resolved by the nameservers of the node's `/etc/resolv.conf`, IPv4 or IPv6; the run fails when the node has none and LAN DNS is declared. This list is the internal `xvpn_node_dns_upstreams_resolved`, computed by the role in `vars/main.yml`; it is not an inventory option, and setting it in inventory has no effect. No internal server ever receives a public name.
- A LAN DNS server sits inside a declared subnet (IP address only, port 53). The DNS path of Xray reaches only the declared DNS servers (and the resolv.conf upstreams) on port 53, nothing else: the profile's DNS routing rule precedes the own-address rule on purpose, because Xray's own DNS queries go to loopback or private resolvers that the own and blocked rules would otherwise drop. Client connections never match that rule, and the DNS-only outbound it selects is pinned to those servers on :53. A module check refuses any override that changes this order.
- In this mode the node's `/etc/hosts` is not consulted for client names.
- Behind NAT forward 443/tcp and 80/tcp from the router to the node.

## Troubleshooting LAN access

- LAN names do not resolve: the group's servers must sit inside a declared subnet and answer on port 53 from the node; check `/etc/resolv.conf` of the node for the non-LAN upstreams.
- A LAN host is unreachable: check the route from the node host to the subnet and the firewall of the LAN host. The node needs no forwarding sysctl, because Xray egresses from the host network namespace.
- A `*.local` name fails while its server is down: intended, it is never sent to another resolver.
- An address of the node itself is refused even inside a declared subnet: intended, the own-address block.


## Own addresses of the node

On every node, with or without a LAN, clients never reach the node's own addresses: every IPv4 address of every interface (public ones included), its global IPv6 addresses, `xvpn_public_ip` and the whole loopback (127.0.0.0/8). No variable opens them. The set is computed on the node host on every run and written into the profile as the first client routing rule and as the first `finalRule` of the direct outbound.

- Use static addresses: an address change re-PATCHes the profile once and restarts the Xray of the node, so clients reconnect.
- IPv6 is blocked per on-link prefix of an interface, capped at /64 (a /48 or /56 on-link prefix yields only the /64 around the node's address; longer prefixes stay as they are). SLAAC temporary addresses that rotate inside that /64 neither re-PATCH the profile nor become reachable, so `use_tempaddr` settings (for example `net.ipv6.conf.<iface>.use_tempaddr = 0`) do not matter for the own block; the profile is re-PATCHed once only when the on-link prefix itself changes (renumbering). Clients cannot reach neighbours in the same /64 (the provider's IPv6 gateway included if it is in it); wider provider ranges are not blocked.
- A node behind NAT must set `xvpn_public_ip`: its public address is not on an interface, and only that variable puts it into the own set. The role prints a NOTICE on every run while it is unset, LAN or not.

### Upgrade note

Upgrading an existing node applies exactly one profile PATCH (the own-address rule) and one Xray restart, so clients reconnect once. Later runs change nothing unless the node's IPv4 addresses, its on-link IPv6 prefixes or `xvpn_public_ip` change.

See [Node host](node.md) for registration, re-key and decommission, and [Troubleshooting](troubleshooting.md) for general diagnostics.
