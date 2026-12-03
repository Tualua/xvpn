# Quickstart: Panel and a LAN node

This guide deploys one Panel host and one node host from [`examples/inventory`](../../examples/inventory). The node
accepts VLESS Reality clients on 443 (self-steal behind a decoy site) and gives a trusted squad access to its LAN, which
is the primary scenario of this collection.

## Before you start

- Two hosts with Rocky Linux 10, AlmaLinux 10 or Oracle Linux 10, SELinux enforcing, SSH access with a public key and
  sudo. Podman 5.4 or newer (the preflight checks it).
- Controller with ansible-core 2.21 or 2.22 (the two lines tested in CI).
- Three DNS A records, each pointing to its host before the first run (Let's Encrypt validates them over HTTP-01 on
  port 80): the Panel domain and the subscription domain to the Panel host, the node domain to the node host.
- Ports 80 and 443 free on both hosts. Behind NAT forward 80/tcp and 443/tcp to the host.
- Container image references need an explicit registry host. Docker Hub shorthand such as `postgres:18.4` is refused;
  write `docker.io/library/postgres:18.4`. Tags are exact, `latest` and similar floating tags are refused.

## 1. Install the collection

```bash
cp examples/requirements.yml requirements.yml
ansible-galaxy collection install -r requirements.yml
```

## 2. Copy and edit the inventory

```bash
cp -r examples/inventory inventory
cp examples/site.yml site.yml
```

Edit the files, replacing every example value (the roles refuse placeholder domains such as `example.com`):

| File | What to set |
|------|-------------|
| `inventory/hosts.yml` | `ansible_host` of both hosts, `ansible_user`, `xvpn_public_ip` of the Panel host |
| `inventory/group_vars/all.yml` | `xvpn_edge_acme_email`; keep `xvpn_edge_acme_ca: staging` for the first run; add the controller and jump-host addresses to `xvpn_hardening_fail2ban_ignoreip` |
| `inventory/group_vars/remnawave_panel.yml` | `xvpn_panel_domain`, `xvpn_subscription_domain` |
| `inventory/host_vars/node1.yml` | `xvpn_node_domain`, `xvpn_node_lan_cidrs` (the subnet behind the node), `xvpn_node_lan_dns` |

Every variable is listed in [the variable reference](../variables.md).

## 3. Create the vault

```bash
cp inventory/vault.yml.example inventory/group_vars/all/vault.yml
$EDITOR inventory/group_vars/all/vault.yml
ansible-vault encrypt inventory/group_vars/all/vault.yml
```

`vault_xvpn_notify_webhook_url` may be an empty string when you do not want webhook alerts yet.
`vault_xvpn_panel_admin_password` may be empty: a password is then generated on the first run and kept on the Panel host.

## 4. Deploy

```bash
ansible-playbook -i inventory/hosts.yml site.yml --ask-vault-pass
```

The run is preflight first (read-only, reports every problem at once), then the Panel play, then the node play for every
host of `remnawave_nodes`. The node registers itself in the Panel through the API; no UI step is needed.

## 5. First-run checks

- Read the admin entry URL on the Panel host and open it in a browser (it sets the gate cookie):
  `sudo cat /var/lib/xvpn/rw-panel/secrets/admin-url`. See Panel.
- The node shows as connected in the Panel (the run waits for it).
- With `xvpn_edge_acme_ca: staging` the certificates are untrusted on purpose. Set `xvpn_edge_acme_ca: production` and run
  again once everything is green, see Switching the ACME CA.
- A second run reports `changed=0`.

## Several nodes

Add one host under `remnawave_nodes` in `inventory/hosts.yml` and give it its own `inventory/host_vars/<name>.yml`
(its own `xvpn_node_domain`, LAN subnets and DNS). Keep `panel1` in the inventory: node registration runs the API calls on
the Panel host. To deploy only the new node afterwards: `ansible-playbook -i inventory/hosts.yml xvpn.remnawave.node --limit node2 --ask-vault-pass`.

## Where next

- Panel, Node, LAN access
- Backup, restore, update and rollback
- Hardening and alerts
- Troubleshooting

## Reference (moved from README)

## Usage

```bash
ansible-galaxy collection install -r requirements.yml
ansible-playbook -i inventory xvpn.remnawave.foundation
```

### Preflight checks

Preflight is a read-only first play: on failure it reports every problem in one message and changes nothing on the host.

| Variable | Default | Meaning |
|----------|---------|---------|
| `xvpn_preflight_domains` | `[]` | Domains whose A record must point to this host. The A-record check runs only when the list is non-empty. With the default `xvpn_preflight_dns_check: true` and no domains, preflight prints the warning `A-record check skipped: xvpn_preflight_domains is empty` and continues. |
| `xvpn_preflight_dns_check` | `true` | `false` disables every DNS check. |
| `xvpn_public_interface` | default-route interface | Interface whose IPv4 addresses (primary and secondary) are the expected public IPs. |
| `xvpn_public_ip` | empty | Expected public IPv4 given directly; takes precedence over the interface. |
| `xvpn_preflight_ports` | `[80, 443]` | TCP ports that must be free or held by an accepted service user. |
| `xvpn_preflight_service_users` | `[rw-edge, rw-panel, rw-node]` | Users whose listeners are accepted, so a re-run on a converged host passes. The effective set also includes every `xvpn_podman_rootless_users` name from the inventory. |
| `xvpn_preflight_podman_min_version` | `5.4` | Installed (or newest available) Podman must be at least this version. |

Enable the A-record check by naming the domains, or skip DNS entirely:

```bash
ansible-playbook -i inventory xvpn.remnawave.foundation -e '{"xvpn_preflight_domains": ["node1.example.com"]}'
ansible-playbook -i inventory xvpn.remnawave.foundation -e xvpn_preflight_dns_check=false
```

The read-only checks can also run alone, with the same `-e` options:

```bash
ansible-playbook -i inventory xvpn.remnawave.preflight
```

Notes:

- DNS and proxy setup is the operator's responsibility; no CDN or proxy detection is done. A wrong A record fails preflight unless you set `xvpn_preflight_dns_check: false`. AAAA mismatches only produce a warning.
- The A-record check uses the target host's own resolver (NSS), not a specific DNS server.
- Internationalised domains must be given in punycode (`xn--...`) form.
- `rw-panel` and `rw-node` in the `xvpn_preflight_service_users` default are forward-declared for later phases and harmless before those users exist.
- Play 1 of `xvpn.remnawave.foundation` carries the tag `preflight`: `--tags preflight` runs only the read-only checks, `--skip-tags preflight` skips them (not recommended).

## Panel host

One command deploys the Panel host: Traefik with Let's Encrypt, the Remnawave backend with PostgreSQL and Valkey, the first administrator, an automation API token and the subscription page.

```bash
ansible-galaxy collection install -r requirements.yml
ansible-playbook -i inventory xvpn.remnawave.panel
```

`xvpn.remnawave.site` runs the Panel play first and then the node play for every host of `remnawave_nodes`. A re-run changes nothing and never touches the stored secrets.

Inventory (YAML), one host in the group `remnawave_panel`:

```yaml
all:
  children:
    remnawave_panel:
      hosts:
        panel1:
          ansible_host: 203.0.113.10
      vars:
        xvpn_panel_domain: panel.example.com
        xvpn_subscription_domain: sub.example.com
        xvpn_edge_acme_email: admin@example.com
        xvpn_panel_admin_password: <from vault>   # optional, generated on first run when empty
```

Both FQDNs are required and must differ; their A records must point to the host before the run, because Let's Encrypt validates them over HTTP-01 on port 80.

| Variable | Default | Meaning |
|----------|---------|---------|
| `xvpn_panel_domain` | none (required) | Public FQDN of the Panel. Placeholder names such as `example.com` are rejected. |
| `xvpn_subscription_domain` | none (required while the page is enabled) | Public FQDN of the subscription page. |
| `xvpn_panel_subscription_enabled` | `true` | Deploy the subscription page. `false` stops and removes it. |
| `xvpn_edge_acme_ca` | `production` | `production`, `staging` (untrusted certificates, for testing) or `custom`. |
| `xvpn_edge_acme_ca_server` | empty | ACME directory URL, required with `custom`. |
| `xvpn_edge_acme_email` | empty | Contact address for Let's Encrypt. |
| `xvpn_panel_admin_username` | `rwoperator` | Login of the first administrator. |
| `xvpn_panel_admin_password`, `xvpn_panel_app_secret`, `xvpn_panel_postgres_password`, `xvpn_panel_metrics_password` | empty (generated) | Optional vault inputs, shown as `<from vault>`. Placeholders and weak values are rejected. |
| `xvpn_panel_gate_path`, `xvpn_panel_gate_cookie_name`, `xvpn_panel_gate_cookie_value` | empty (generated) | Optional vault inputs of the entry gate. |
| `xvpn_panel_gate_cookie_max_age` | `2592000` | Lifetime of the gate cookie in seconds. |
| `xvpn_panel_gate_cookie_samesite` | `Strict` | `Strict` or `Lax`, see Admin entry. |
| `xvpn_panel_api_token_days` | `3650` | Lifetime of the automation API token in days. |
| `xvpn_panel_bootstrap_retries` | `60` | Attempts, 5 seconds apart, to wait for the backend during the bootstrap. |
| `xvpn_edge_decoy_src` | empty | Directory on the controller with your own decoy site; empty uses a neutral built-in page. |
| `xvpn_panel_backend_image`, `xvpn_panel_postgres_image`, `xvpn_panel_valkey_image`, `xvpn_panel_subscription_image`, `xvpn_edge_traefik_image`, `xvpn_edge_decoy_image` | pinned exact tags | Container images; bump them by changing the variable. |

#### Switching the ACME CA

Test with `xvpn_edge_acme_ca: staging`, then set `production` and re-run the playbook. The run re-renders `traefik.yml` and restarts Traefik; the empty production store makes Traefik order trusted certificates within a minute or two (the A records and port 80 must be reachable). The staging store stays on disk and is reused if you switch back. No manual restart and no login as `rw-edge` are needed. A file `acme.json` left by an earlier collection version is no longer read; it keeps mode `0600` and may be deleted by root. The stores hold private keys: back them up like the secrets files and never share them.

### Files on the Panel host

| Path | Content |
|------|---------|
| `/var/lib/xvpn/rw-panel/secrets/panel-secrets.yml` | Generated secrets, mode 0600, owner `rw-panel` |
| `/var/lib/xvpn/rw-panel/secrets/api-token` | Automation API token, mode 0600 |
| `/var/lib/xvpn/rw-panel/secrets/admin-url` | Admin entry URL, mode 0600 |
| `/var/lib/xvpn/rw-edge/traefik/` | Traefik state; the ACME stores (certificates and keys) are one file per CA in `traefik/acme/`: `acme-production.json`, `acme-staging.json`, `acme-custom-<hash>.json`, mode `0600`, owner `rw-edge` |
| `/var/log/xvpn/panel-start-failure.log` | Journals and container logs of a failed stack start, mode 0600, owner root, in the fixed (not configurable) directory `/var/log/xvpn` (root:root 0700); may contain environment values, removed after a successful start. |

Back these files up: a lost secrets file together with a surviving database volume stops the run on purpose instead of generating values that no longer match the database.

### Secrets

Secrets are generated once on the host and stored in `panel-secrets.yml`; the run prints no secret value. A vault value overrides generation. v1 has no rotation: a vault value that differs from the one already applied fails the run, except the gate values, which replace the stored ones.

### Admin entry

Read the entry URL on the Panel host:

```bash
sudo cat /var/lib/xvpn/rw-panel/secrets/admin-url
```

Opening it sets the gate cookie; without the cookie the Panel domain shows a neutral decoy site. `/api/*` except `/api/auth/*` stays reachable with an API token, and `/api/sub/*` stays public. With `Strict` the cookie is not sent on links from other sites, so only password login works and a link from another site lands on the decoy; `Lax` relaxes that.

### Subscription page

The page runs on its own domain and authenticates to the Panel with the automation token. Set `xvpn_panel_subscription_enabled: false` to switch it off: the run stops the page and removes its unit, its environment file and its route, and the Panel serves subscriptions from `<panel-domain>/api/sub`. Setting it back to `true` restores the page.

### Ports

Ports 80 and 443 are opened in firewalld. The backend (3000), the subscription page (3010) and the decoy (18080) listen on `127.0.0.1` only.

### Known limitations

- `SameSite=Strict` allows password login only; OAuth2 and Telegram callbacks land on the decoy.
- There is no secret rotation in v1 except the gate secret.
- One full-scope API token (lifetime `xvpn_panel_api_token_days`, default 3650 days) is held by the internet-facing subscription page.
- The Traefik access log never records request paths, so path-based fail2ban jails cannot work on it.
- `FRONT_END_DOMAIN=*` is only the backend's CORS origin with credentials off; the UI is same-origin.
- Real client IPs are logged for direct clients only, not behind a CDN or another proxy.

## Node host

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

### Decoy site

The decoy is picked per node from the node domain (rendezvous hash over the bundled templates, so adding a template moves only the nodes for which it scores highest). Pin one with `xvpn_edge_decoy_template`, or point `xvpn_edge_decoy_src` at your own site directory on the controller (the operator directory wins over the bundled templates). Unknown paths answer with a real 404 page.

### Profile override

`xvpn_node_profile_override` is merged recursively into the Xray config of the node profile. Lists are replaced, not merged, so an override of `routing.rules` must keep the own-address BLOCK rule first and the private-destination BLOCK rule over `xvpn_node_blocked_cidrs` (and, with a LAN, the LAN rule between them); the run fails when it does not, and when the override changes the Reality `target` or `serverNames` of the managed inbound. Reality keys and short ids in the override are ignored: they are generated once and never taken from inventory. `xvpn_node_squads` lists the internal squads that receive the node inbound (union only, squads are never deleted).

### Own addresses of the node

On every node, with or without a LAN, clients never reach the node's own addresses: every IPv4 address of every interface (public ones included), its global IPv6 addresses, `xvpn_public_ip` and the whole loopback (127.0.0.0/8). No variable opens them. The set is computed on the node host on every run and written into the profile as the first client routing rule and as the first `finalRule` of the direct outbound.

- Use static addresses: an address change re-PATCHes the profile once and restarts the Xray of the node, so clients reconnect.
- IPv6 is blocked per on-link prefix of an interface, capped at /64 (a /48 or /56 on-link prefix yields only the /64 around the node's address; longer prefixes stay as they are). SLAAC temporary addresses that rotate inside that /64 neither re-PATCH the profile nor become reachable, so `use_tempaddr` settings (for example `net.ipv6.conf.<iface>.use_tempaddr = 0`) do not matter for the own block; the profile is re-PATCHed once only when the on-link prefix itself changes (renumbering). Clients cannot reach neighbours in the same /64 (the provider's IPv6 gateway included if it is in it); wider provider ranges are not blocked.
- A node behind NAT must set `xvpn_public_ip`: its public address is not on an interface, and only that variable puts it into the own set. The role prints a NOTICE on every run while it is unset, LAN or not.

#### Upgrade note

Upgrading an existing node applies exactly one profile PATCH (the own-address rule) and one Xray restart, so clients reconnect once. Later runs change nothing unless the node's IPv4 addresses, its on-link IPv6 prefixes or `xvpn_public_ip` change.

### LAN access

Corporate remote access: clients connect from outside to `node:443`, the node sits in the internal network, and a trusted group reaches hosts of that network through the same single Reality inbound. Declare the private subnets behind the node in its host_vars:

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

- There is one inbound on 443 only. Every client of the node reaches every declared subnet, so any host inside them (the Panel too, if it sits there) is reachable by all clients of that node. Access to the node itself is still decided by `xvpn_node_squads`.
- The own addresses of the node stay blocked even inside a declared subnet. Private, link-local and reserved destinations outside the declared subnets stay blocked as well, also when a name resolves to them.
- The CIDR rules: a LAN subnet lies inside the private IPv4 ranges or the CGNAT range of the blocked list (IPv6 ULA is not accepted for LAN, see below), has no host bits and overlaps no other LAN entry. LAN access is IPv4 only in v1: IPv6 LAN subnets and IPv6 LAN DNS servers are rejected (the node's own IPv6 addresses are still blocked).
- The CGNAT range 100.64.0.0/10 is accepted as a LAN subnet on purpose (real CGNAT and Tailscale LANs exist). On some cloud hosts it holds metadata endpoints (for example 100.100.100.200 on Alibaba Cloud), and every client of the node would reach them. Declare the narrowest prefix of the real LAN (for example a /24) instead of the whole range.
- DNS: names under a declared domain (and its subdomains, `*.local` included) are resolved only by that group's servers and never by any other resolver, even when those servers do not answer. Nested domains across groups are rejected. All other client names are resolved by the nameservers of the node's `/etc/resolv.conf`, IPv4 or IPv6; the run fails when the node has none and LAN DNS is declared. This list is the internal `xvpn_node_dns_upstreams_resolved`, computed by the role in `vars/main.yml`; it is not an inventory option, and setting it in inventory has no effect. No internal server ever receives a public name.
- A LAN DNS server sits inside a declared subnet (IP address only, port 53). The DNS path of Xray reaches only the declared DNS servers (and the resolv.conf upstreams) on port 53, nothing else: the profile's DNS routing rule precedes the own-address rule on purpose, because Xray's own DNS queries go to loopback or private resolvers that the own and blocked rules would otherwise drop. Client connections never match that rule, and the DNS-only outbound it selects is pinned to those servers on :53. A module check refuses any override that changes this order.
- In this mode the node's `/etc/hosts` is not consulted for client names.
- Behind NAT forward 443/tcp and 80/tcp from the router to the node.

#### Troubleshooting LAN access

- LAN names do not resolve: the group's servers must sit inside a declared subnet and answer on port 53 from the node; check `/etc/resolv.conf` of the node for the non-LAN upstreams.
- A LAN host is unreachable: check the route from the node host to the subnet and the firewall of the LAN host. The node needs no forwarding sysctl, because Xray egresses from the host network namespace.
- A `*.local` name fails while its server is down: intended, it is never sent to another resolver.
- An address of the node itself is refused even inside a declared subnet: intended, the own-address block.

### Node API access

The node API port (`xvpn_node_api_port`, default 2222) is opened by a firewalld rich rule for the addresses in `xvpn_node_panel_sources` only. When the list is empty it is taken from the Panel host: its inventory `xvpn_public_ip`, else its default IPv4 address. Behind NAT that is a private address, so set `xvpn_node_panel_sources` to the address the Panel connects from. Only IPv4 addresses and CIDRs are supported in v1; an IPv6-only Panel is unsupported. `NODE_PORT` lives in its own `runtime.env`, so a port change converges without touching the `SECRET_KEY`.

### Re-key

The node key is issued once. To issue a new one, run the node playbook once with `-e xvpn_node_rekey=true`: a new `SECRET_KEY` is written, remnanode restarts and the Panel keeps the node (the node certificate inside the key is valid for 3 years). This is the only re-key procedure: when `/var/lib/xvpn/rw-node/env/node.env` is missing for a node that already exists in the Panel, the run fails with a restore-or-opt-in message instead of silently re-keying.

### Check mode

`ansible-playbook --check --diff --limit remnawave_nodes` previews every change of the node hosts, including the Panel objects, without writing to the Panel. Reality private keys and the API token never appear in the output (the diff shows `<redacted>`). The Panel play is not part of that promise.

### Decommission

```bash
ansible-playbook -i inventory xvpn.remnawave.node --limit node1 \
  -e xvpn_node_state=absent -e xvpn_node_decommission_confirm=true
```

The run deletes the client host, then the node (until it is gone), then the config profile from the Panel, stops remnanode, removes its unit, `node.env`, `runtime.env` and the self-steal route, and closes 443/tcp and the node API rich rule. Service users, their homes, the ACME store, the images, the edge and any firewalld rule not added by the role stay. Without `xvpn_node_decommission_confirm: true` (or with `xvpn_node_register: false`) the run fails before any change. With `--limit <node>` it needs no `xvpn_node_panel_sources`; the Panel host only has to be reachable for the API calls.

> Warning: the clients of the node lose access at once. A later registration of the same node creates new Reality keys, so every client config of that node must be re-issued.

A normal run afterwards registers the node again.

### Reboot and known residuals

- remnanode and the edge Traefik run under two user managers without an ordering between them. After a reboot remnanode restarts (`Restart=always`) until Traefik answers on loopback, so clients fail for those seconds.
- A plain-HTTP request on port 80 with an unknown `Host` gets Traefik's own 404; only the node domain is routed there. On TLS, Reality on 443 and strict SNI hide the stack.
- Upgrading an existing node re-PATCHes the profile once (see the Upgrade note under Own addresses of the node).
- The Reality keys live only in the Panel database. Back it up; restore tooling arrives with the backup work.
