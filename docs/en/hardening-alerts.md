# Host hardening and alerts

The `hardening` role runs on every host of the foundation play and is on by default; every component has its own switch.

## SSH keys only

`xvpn_hardening_ssh_enabled` (default `true`) writes `/etc/ssh/sshd_config.d/00-xvpn-hardening.conf` (validated with
`sshd -t`): password and keyboard-interactive login are off, `PermitRootLogin` is `xvpn_hardening_ssh_permit_root_login`
(`prohibit-password` or `no`), `MaxAuthTries` and `LoginGraceTime` come from `xvpn_hardening_ssh_max_auth_tries` and
`xvpn_hardening_ssh_login_grace_time`.

The lockout guard: the component refuses to run unless the current Ansible session is proven to be authenticated with a
public key (it needs an SSH connection; a local or password session cannot prove it). There is no bypass variable. The
only way past the guard on a host is `xvpn_hardening_ssh_enabled: false` for that host.

**Do not set `xvpn_hardening_ssh_permit_root_login: no` while Ansible connects as `root`.** The guard checks only that
the session used a public key; it does not check the login user against `PermitRootLogin`. With `ansible_user: root`
and `no`, the run succeeds, then `sshd` refuses root and the next connection is locked out. Create a non-root user with
your key and `sudo`, switch `ansible_user` to it, run once, and only then set `no`. The default `prohibit-password` is
safe for a root session.

## fail2ban

`xvpn_hardening_fail2ban_enabled` installs fail2ban from EPEL (`epel-release`, or `oracle-epel-release-el10` on Oracle
Linux; `xvpn_hardening_epel_manage: false` when EPEL is already provided) and enables an `sshd` jail that bans through
firewalld rich rules. Tunables: `xvpn_hardening_fail2ban_maxretry` (5), `_findtime` (`10m`), `_bantime` (`1h`).

**Add your controller and jump-host addresses to `xvpn_hardening_fail2ban_ignoreip` before the first run.** A burst of
SSH attempts from the controller (a key that is not offered first, a wrong user) could otherwise ban the machine that
runs Ansible. Loopback is always ignored.

Multi-zone caveat: the ban rule is added to the default firewalld zone unless the action carries a zone. This is proven on
hosts with one interface. When the SSH interface sits in a non-default zone, check after a test ban:
`firewall-cmd --list-rich-rules --zone <zone>`. The Traefik access log never records request paths, so there are no
path-based jails.

## Security updates

`xvpn_hardening_dnf_automatic_enabled` installs dnf-automatic and applies **security updates only**. With
`xvpn_hardening_dnf_automatic_reboot: never` (default) the host is never rebooted by the update; a daily check
(`xvpn_hardening_reboot_check_calendar`) runs `dnf needs-restarting -r` and the failure hook fires while a reboot is
pending, so you can reboot at a time of your choice. `when-needed` lets dnf-automatic reboot the host itself, which
interrupts the Panel or the node for the duration of the reboot.

## Disabled components are not managed

Setting a component switch to `false` means *not managed*: the role neither installs nor removes anything. Removing what a
previous run installed is a manual step:

- SSH: delete `/etc/ssh/sshd_config.d/00-xvpn-hardening.conf` and reload `sshd`.
- fail2ban: `systemctl disable --now fail2ban`, then `dnf remove fail2ban`, and delete the `xvpn` jail files under
  `/etc/fail2ban/jail.d/`.
- dnf-automatic: `systemctl disable --now dnf-automatic.timer`, then `dnf remove dnf-automatic`; remove the
  `xvpn-reboot-check.timer` and its service if the reboot check was active.

## Alerts

The shared failure hook `xvpn-notify@.service` is attached (`OnFailure=`) to the units that matter: the backup service,
the backup age check, the certificate check, the reboot check and dnf-automatic. Every alert is written to the journal
(`journalctl -t xvpn-notify`), and optionally posted to a webhook.

| Variable | Meaning |
|----------|---------|
| `xvpn_notify_webhook_url` | Secret. https URL; empty means journal only. Keep it in the vault. `http://` is accepted only together with `xvpn_notify_webhook_allow_http` (test stands). |
| `xvpn_notify_webhook_body_template` | Request body, one line; `{host}`, `{unit}` and `{message}` are replaced. Default `{host}: {unit}: {message}`. |
| `xvpn_notify_webhook_content_type` | Default `text/plain; charset=utf-8`. |
| `xvpn_notify_cert_probe_timeout` | Seconds one TLS probe may take (default 15). A target that accepts the connection but does not answer in time fails the check and raises the hook; the service itself is capped by `TimeoutStartSec`. |
| `xvpn_notify_cert_warn_days` | Alert when a certificate expires within this many days (default 14). |
| `xvpn_notify_cert_calendar` | When the certificate check runs (default `daily`). |

**ntfy** takes a plain-text body, so the defaults work as they are:

```yaml
xvpn_notify_webhook_url: "{{ vault_xvpn_notify_webhook_url }}"   # https://ntfy.example.net/<your-topic>
```

**Telegram or Slack** need JSON, set a body template and the content type:

```yaml
# Slack incoming webhook
xvpn_notify_webhook_body_template: '{"text": "{host}: {unit}: {message}"}'
xvpn_notify_webhook_content_type: application/json
# Telegram: the URL is https://api.telegram.org/bot<token>/sendMessage and the body carries the chat id
# xvpn_notify_webhook_body_template: '{"chat_id": "<chat id>", "text": "{host}: {unit}: {message}"}'
```

The URL of the Telegram bot carries a token: keep the whole URL in the vault.

Test the hook without waiting for a real failure: `sudo systemctl start xvpn-cert-check.service` runs the certificate
check now; it logs `certificate ok` per target when nothing is wrong (`journalctl -t xvpn-cert-check`). A failing unit
raises the hook, whose messages carry the tag `xvpn-notify` in the journal. A hung target is logged as
`no TLS answer from <address> within <N> s (connection or handshake timed out)`.
