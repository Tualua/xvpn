[Русская версия](../ru/troubleshooting.md)

# Troubleshooting

Run `bash scripts/check.sh` on the collection checkout first when you changed it yourself; for deployed hosts use the
sections below.

## SELinux

SELinux stays enforcing. **Never switch to permissive and never disable container confinement** (`setenforce 0`,
`SecurityLabelDisable`, `--privileged`): the collection is built and tested with enforcing and zero AVC denials.

When something does not start, look for a denial first:

```bash
sudo ausearch -m avc -ts recent
```

Report the AVC (and the Podman and policy package versions) as an issue instead of working around it.

## ACME and certificates

- Let's Encrypt validates over HTTP-01 on **port 80**. Check that the A record points to the host, that 80/tcp is open in
  firewalld and on the provider's firewall, and that nothing else holds the port.
- First runs use `xvpn_edge_acme_ca: staging` (untrusted certificates, generous rate limits). Switch to `production` once
  green, see [Switching the ACME CA](panel.md#switching-the-acme-ca). Continuous integration never talks to the production
  CA; it uses a local Pebble server through `xvpn_edge_acme_ca: custom` and `xvpn_edge_acme_ca_server`.
- Read the Traefik logs of the edge user: `sudo journalctl _UID=$(id -u rw-edge) --since today`.
- The daily certificate check (`xvpn-cert-check.service`) alerts 14 days before expiry, see
  [Hardening and alerts](hardening-alerts.md). A target that does not answer within `xvpn_notify_cert_probe_timeout` seconds
  (default 15) is reported as timed out instead of blocking the check.

## Node registration

- The node play calls the Panel API through `panel1` (`delegate_to`): the Panel host must stay in the inventory, be reachable
  over SSH and have a working API token (`/var/lib/xvpn/rw-panel/secrets/api-token`).
- The Panel connects to the node on 2222/tcp. Behind NAT or a proxy set `xvpn_public_ip` on the Panel host or
  `xvpn_node_panel_sources`, see [Node API access](node.md#node-api-access).
- `node.env` missing for a node that exists in the Panel: the run stops on purpose; restore the file or run once with
  `xvpn_node_rekey=true`, see [Re-key](node.md#re-key).
- Clients cannot reach a LAN host: [LAN access](lan-access.md#troubleshooting-lan-access).

## Panel does not start

A failed stack start writes journals and container logs to `/var/log/xvpn/panel-start-failure.log` (root only, removed after
a successful start). A lost `panel-secrets.yml` with a surviving database volume stops the run on purpose: restore the
file from a [backup archive](backup-restore-upgrade.md).

## Backups

- The age alert fires: `systemctl --user -M rw-panel@ status xvpn-panel-backup.service` and the journal of the timer; run
  the backup by hand to see the error, see [Backups](backup-restore-upgrade.md#backups).
- Updating with the Panel stack stopped fails on purpose, see [Update by changing a tag](backup-restore-upgrade.md#update-by-changing-a-tag).

## Hardening lockout

If SSH access is lost after hardening (a missing key, a ban, `xvpn_hardening_ssh_permit_root_login: no` with
`ansible_user: root`): use the provider's console or rescue mode, remove
`/etc/ssh/sshd_config.d/00-xvpn-hardening.conf`, reload `sshd`, and unban your address with
`fail2ban-client set sshd unbanip <address>`. Then fix the inventory (`xvpn_hardening_fail2ban_ignoreip`, keys) and run
again.
