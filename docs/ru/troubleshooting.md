[English version](../en/troubleshooting.md)

Синхронизировано с EN: 2026-12-03

# Устранение неполадок

Если вы сами меняли коллекцию, сначала запустите `bash scripts/check.sh` в её checkout; для развёрнутых хостов используйте
разделы ниже.

## SELinux

SELinux остаётся в режиме enforcing. **Никогда не переключайте его в permissive и никогда не отключайте изоляцию
контейнеров** (`setenforce 0`, `SecurityLabelDisable`, `--privileged`): коллекция собирается и тестируется с enforcing и
нулём отказов AVC.

Если что-то не запускается, сначала поищите отказ:

```bash
sudo ausearch -m avc -ts recent
```

Сообщите об AVC (и версиях пакетов Podman и политики) в issue, а не обходите проблему.

## ACME и сертификаты

- Let's Encrypt проверяет по HTTP-01 на **порту 80**. Убедитесь, что A-запись указывает на хост, что 80/tcp открыт в
  firewalld и в firewall провайдера и что порт больше никто не занимает.
- Первые прогоны используют `xvpn_edge_acme_ca: staging` (недоверенные сертификаты, щедрые лимиты). Когда всё зелёное,
  переключитесь на `production`, см. [Switching the ACME CA](../en/panel.md#switching-the-acme-ca). Непрерывная
  интеграция никогда не обращается к боевому CA; она использует локальный сервер Pebble через
  `xvpn_edge_acme_ca: custom` и `xvpn_edge_acme_ca_server`.
- Логи Traefik читайте у пользователя edge: `sudo journalctl _UID=$(id -u rw-edge) --since today`.
- Ежедневная проверка сертификатов (`xvpn-cert-check.service`) шлёт алерт за 14 дней до истечения, см.
  [Hardening и алерты](../en/hardening-alerts.md). Цель, не ответившая за `xvpn_notify_cert_probe_timeout` секунд
  (по умолчанию 15), считается ошибкой (timed out), проверка не зависает.

## Регистрация ноды

- Play ноды вызывает API Panel через `panel1` (`delegate_to`): хост Panel должен оставаться в inventory, быть доступным
  по SSH и иметь рабочий API-токен (`/var/lib/xvpn/rw-panel/secrets/api-token`).
- Panel подключается к ноде на 2222/tcp. За NAT или прокси задайте `xvpn_public_ip` на хосте Panel или
  `xvpn_node_panel_sources`, см. [Node API access](../en/node.md#node-api-access).
- `node.env` отсутствует для ноды, которая есть в Panel: прогон останавливается намеренно; восстановите файл или один раз
  запустите с `xvpn_node_rekey=true`, см. [Re-key](../en/node.md#re-key).
- Клиенты не достигают LAN-хоста: [Доступ в LAN](lan-access.md#устранение-неполадок-lan-доступа).

## Panel не запускается

Неудачный запуск стека пишет журналы и логи контейнеров в `/var/log/xvpn/panel-start-failure.log` (только для root;
удаляется после успешного запуска). Потерянный `panel-secrets.yml` при уцелевшем томе базы намеренно останавливает
прогон: восстановите файл из [архива бэкапа](backup-restore-upgrade.md).

## Бэкапы

- Сработал алерт о возрасте: `systemctl --user -M rw-panel@ status xvpn-panel-backup.service` и журнал таймера; запустите
  бэкап вручную, чтобы увидеть ошибку, см. [Бэкапы](backup-restore-upgrade.md#бэкапы).
- Обновление при остановленном стеке Panel намеренно завершается ошибкой, см.
  [Обновление сменой тега](backup-restore-upgrade.md#обновление-сменой-тега).

## Потеря SSH-доступа после hardening

Если SSH-доступ потерян после hardening (нет ключа, бан, `xvpn_hardening_ssh_permit_root_login: no` при
`ansible_user: root`): используйте консоль провайдера или rescue-режим, удалите
`/etc/ssh/sshd_config.d/00-xvpn-hardening.conf`, перезагрузите `sshd` и разбаньте свой адрес командой
`fail2ban-client set sshd unbanip <address>`. Затем исправьте inventory (`xvpn_hardening_fail2ban_ignoreip`, ключи) и
запустите снова.

Не ставьте `xvpn_hardening_ssh_permit_root_login: no`, пока Ansible подключается как `root`: защита от блокировки
проверяет только вход по ключу, но не пользователя. Сначала заведите обычного пользователя с ключом и `sudo`,
переключите на него `ansible_user`, выполните прогон, и только потом ставьте `no`. Значение по умолчанию
`prohibit-password` для root безопасно.
