[Русская версия](../ru/quickstart.md)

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
| `inventory/group_vars/all/main.yml` | `xvpn_edge_acme_email`; keep `xvpn_edge_acme_ca: staging` for the first run; add the controller and jump-host addresses to `xvpn_hardening_fail2ban_ignoreip` |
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
  `sudo cat /var/lib/xvpn/rw-panel/secrets/admin-url`. See [Panel](panel.md).
- The node shows as connected in the Panel (the run waits for it).
- With `xvpn_edge_acme_ca: staging` the certificates are untrusted on purpose. Set `xvpn_edge_acme_ca: production` and run
  again once everything is green, see [Switching the ACME CA](panel.md#switching-the-acme-ca).
- A second run reports `changed=0`.

## Several nodes

Add one host under `remnawave_nodes` in `inventory/hosts.yml` and give it its own `inventory/host_vars/<name>.yml`
(its own `xvpn_node_domain`, LAN subnets and DNS). Keep `panel1` in the inventory: node registration runs the API calls on
the Panel host. To deploy only the new node afterwards: `ansible-playbook -i inventory/hosts.yml xvpn.remnawave.node --limit node2 --ask-vault-pass`.

## Where next

- [Panel](panel.md), [Node](node.md), [LAN access](lan-access.md)
- [Backup, restore, update and rollback](backup-restore-upgrade.md)
- [Hardening and alerts](hardening-alerts.md)
- [Troubleshooting](troubleshooting.md)
