# xvpn.remnawave

Ansible collection that deploys [Remnawave](https://github.com/remnawave) Panel and Remnawave Node on Rocky Linux 10, AlmaLinux 10 and
Oracle Linux 10 with SELinux enforcing and rootless Podman (Quadlet).

- **Panel** behind Traefik with Let's Encrypt, a protected admin entry, an automation API token and the subscription page.
- **Nodes** with VLESS Reality in self-steal mode: Reality points to the node's own domain, behind it stands a plausible
  decoy site. Nodes register themselves in the Panel through its API.
- **LAN access** (the main scenario): a trusted squad reaches the internal network the node sits in; everything else stays
  blocked.
- **Operations**: database backup and restore, updates by changing an image tag with an automatic dump, rollback, host
  hardening (SSH keys, fail2ban, security updates) and failure alerts.

## Requirements

- Target hosts: Rocky/Alma/Oracle Linux 10, SELinux enforcing, SSH key login, Podman 5.4 or newer.
- Controller: ansible-core 2.21 or 2.22 (the two lines tested in CI).
- DNS A records for the Panel, subscription and node domains pointing to their hosts; ports 80 and 443 free (HTTP-01).
- Image references need an explicit registry host and an exact tag: Docker Hub shorthand such as `postgres:18.4` is
  refused, write `docker.io/library/postgres:18.4`.

## Quickstart

```bash
ansible-galaxy collection install -r examples/requirements.yml
cp -r examples/inventory inventory && cp examples/site.yml site.yml
# edit inventory/: hosts, domains, ACME e-mail, LAN subnet and DNS of the node
cp inventory/vault.yml.example inventory/group_vars/all/vault.yml   # fill in, then: ansible-vault encrypt ...
ansible-playbook -i inventory/hosts.yml site.yml --ask-vault-pass
```

A second run reports `changed=0`. Step by step: [docs/en/quickstart.md](docs/en/quickstart.md).

## Documentation

| Guide | Content |
|-------|---------|
| [docs/en/quickstart.md](docs/en/quickstart.md) | Panel and a LAN node from `examples/inventory` |
| [docs/en/panel.md](docs/en/panel.md) | Preflight, Panel host, secrets, admin entry, ports |
| [docs/en/node.md](docs/en/node.md) | Node host, decoy, profile override, re-key, decommission |
| [docs/en/lan-access.md](docs/en/lan-access.md) | LAN subnets, DNS, own-address block, limits |
| [docs/en/backup-restore-upgrade.md](docs/en/backup-restore-upgrade.md) | Backup, restore, update by tag, rollback |
| [docs/en/hardening-alerts.md](docs/en/hardening-alerts.md) | SSH, fail2ban, security updates, alerts |
| [docs/en/troubleshooting.md](docs/en/troubleshooting.md) | SELinux, ACME, registration, recovery |
| [docs/en/development.md](docs/en/development.md) | Checks, Molecule tiers, CI notes |
| [docs/variables.md](docs/variables.md) | Every role variable (generated) |

### Документация на русском

| Руководство | Содержание |
|-------------|------------|
| [docs/ru/quickstart.md](docs/ru/quickstart.md) | Panel и LAN-нода из `examples/inventory` |
| [docs/ru/backup-restore-upgrade.md](docs/ru/backup-restore-upgrade.md) | Бэкап, восстановление, обновление по тегу, откат |
| [docs/ru/lan-access.md](docs/ru/lan-access.md) | LAN-подсети, DNS, блок собственных адресов, ограничения |
| [docs/ru/troubleshooting.md](docs/ru/troubleshooting.md) | SELinux, ACME, регистрация ноды, восстановление доступа |

## Development

`bash scripts/check.sh` runs ansible-lint, yamllint, the secret scan, the docs and example gates and the collection
build. Molecule scenarios and the CI matrix (ansible-core 2.21 and 2.22) are described in
[docs/en/development.md](docs/en/development.md).
