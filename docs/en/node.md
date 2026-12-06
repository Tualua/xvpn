# Node host

One command per node host deploys a Remnawave node that accepts VLESS Reality clients on 443 and looks like an ordinary website with a real certificate of its own domain to everyone else (self-steal): Traefik on loopback holds the Let's Encrypt certificate and serves a decoy site, Xray (remnanode) owns the public 443, and the node is registered in the Panel through the API, with no UI step.

```bash
ansible-playbook -i inventory xvpn.remnawave.node
```

Deploy the Panel first (`xvpn.remnawave.site` does both in order). Inventory, hosts in the group `remnawave_nodes`:

```yaml
all:
  children:
    remnawave_nodes:
      hosts:
        node1:
          ansible_host: 203.0.113.20
          xvpn_node_domain: node1.example.com
          # optional: xvpn_node_name (default: the inventory name), xvpn_node_host_remark (client entry label)
```

Prerequisites: an A record of `xvpn_node_domain` pointing at the node, ports 80 and 443 free on it, the Panel deployed, and the Panel host able to reach the node on 2222/tcp.

One run does the following: the edge (Traefik and the decoy) starts on loopback, the certificate of the node domain is obtained through HTTP-01 on port 80 and proven on the loopback TLS entrypoint, a `SECRET_KEY` is requested from the Panel once and stored in a 0600 file, remnanode starts with host networking, firewalld opens 443/tcp (after the certificate gate) and 2222/tcp for the Panel only, and the config profile with the Reality inbound, the internal squad membership, the node and the client host are created or reconciled in the Panel. The run waits until the Panel reports the node connected. A re-run changes nothing.

The Panel pushes a changed profile to the node asynchronously, so after a change of the node profile or the node the run also asks the Panel for one more start of the node and waits until that start finished; only then does the node provably run the new profile. A pending-apply marker on the Panel host (`xvpn_node_panel_pending_dir`, default `/var/lib/xvpn-node-sync`, one `node-<tag>-<sha256 of xvpn_node_name>.pending` file per node, keyed by the Panel node name so that names such as `de.1` and `de-1` never share a marker) is written before the change and removed after that confirmation. The directory must be an absolute path other than `/`; the role refuses an empty value, because the marker cannot be turned off in the role. If a run fails or is interrupted in between, the next run finds the marker, re-syncs the node and reports `changed` for the registration task even though the profile is unchanged by then; the run after that changes nothing again. The waits poll `xvpn_node_connect_retries` times (at least 3, checked before any Panel write) every `xvpn_node_connect_delay` seconds.

## Decoy site

The decoy is picked per node from the node domain (rendezvous hash over the bundled templates, so adding a template moves only the nodes for which it scores highest). Pin one with `xvpn_edge_decoy_template`, or point `xvpn_edge_decoy_src` at your own site directory on the controller (the operator directory wins over the bundled templates). Unknown paths answer with a real 404 page.

## Profile override

`xvpn_node_profile_override` is merged recursively into the Xray config of the node profile. Lists are replaced, not merged, so an override of `routing.rules` must keep the own-address BLOCK rule first and the private-destination BLOCK rule over `xvpn_node_blocked_cidrs` (and, with a LAN, the LAN rule between them); the run fails when it does not, and when the override changes the Reality `target` or `serverNames` of the managed inbound. Reality keys and short ids in the override are ignored: they are generated once and never taken from inventory. `xvpn_node_squads` is the exact set of internal squads that hold the node inbound: every run adds it to the listed squads and removes this node's inbound from all others, so a dropped squad loses the inbound on the next run (its clients lose access to the node and, with a LAN, to the LAN). Inbounds of other nodes stay and squads are never deleted.


## Node API access

The node API port (`xvpn_node_api_port`, default 2222) is opened by a firewalld rich rule for the addresses in `xvpn_node_panel_sources` only. When the list is empty it is taken from the Panel host: its inventory `xvpn_public_ip`, else its default IPv4 address. Behind NAT that is a private address, so set `xvpn_node_panel_sources` to the address the Panel connects from. Only IPv4 addresses and CIDRs are supported in v1; an IPv6-only Panel is unsupported. `NODE_PORT` lives in its own `runtime.env`, so a port change converges without touching the `SECRET_KEY`.

## Re-key

The node key is issued once. To issue a new one, run the node playbook once with `-e xvpn_node_rekey=true`: a new `SECRET_KEY` is written, remnanode restarts and the Panel keeps the node (the node certificate inside the key is valid for 3 years). This is the only re-key procedure: when `/var/lib/xvpn/rw-node/env/node.env` is missing for a node that already exists in the Panel, the run fails with a restore-or-opt-in message instead of silently re-keying.

## Check mode

`ansible-playbook --check --diff --limit remnawave_nodes` previews every change of the node hosts, including the Panel objects, without writing to the Panel. Reality private keys and the API token never appear in the output (the diff shows `<redacted>`). The Panel play is not part of that promise.

## Decommission

```bash
ansible-playbook -i inventory xvpn.remnawave.node --limit node1 \
  -e xvpn_node_state=absent -e xvpn_node_decommission_confirm=true
```

The run deletes the client host, then the node (until it is gone), then the config profile from the Panel, stops remnanode, removes its unit, `node.env`, `runtime.env` and the self-steal route, and closes 443/tcp and the node API rich rule. Service users, their homes, the ACME store, the images, the edge and any firewalld rule not added by the role stay. Without `xvpn_node_decommission_confirm: true` (or with `xvpn_node_register: false`) the run fails before any change. With `--limit <node>` it needs no `xvpn_node_panel_sources`; the Panel host only has to be reachable for the API calls.

> Warning: the clients of the node lose access at once. A later registration of the same node creates new Reality keys, so every client config of that node must be re-issued.

A normal run afterwards registers the node again.

## Reboot and known residuals

- remnanode and the edge Traefik run under two user managers without an ordering between them. After a reboot remnanode restarts (`Restart=always`) until Traefik answers on loopback, so clients fail for those seconds.
- A plain-HTTP request on port 80 with an unknown `Host` gets Traefik's own 404; only the node domain is routed there. On TLS, Reality on 443 and strict SNI hide the stack.
- Upgrading an existing node re-PATCHes the profile once (see the [upgrade note](lan-access.md#upgrade-note) under Own addresses of the node).
- The Reality keys live only in the Panel database. Back it up: the scheduled dump and `playbooks/restore.yml` are described in [Backup, restore, update and rollback](backup-restore-upgrade.md).

For LAN subnets and DNS of a node see [LAN access](lan-access.md); for the Panel see [Panel host](panel.md).
