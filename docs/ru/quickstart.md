[English version](../en/quickstart.md)

Синхронизировано с EN: 2026-12-03

# Быстрый старт: Panel и LAN-нода

Это руководство разворачивает один хост Panel и один хост ноды из [`examples/inventory`](../../examples/inventory). Нода
принимает клиентов VLESS Reality на 443 (self-steal за сайтом-заглушкой) и даёт доверенному squad'у доступ к своей
локальной сети (LAN) — это основной сценарий коллекции.

## Перед началом

- Два хоста с Rocky Linux 10, AlmaLinux 10 или Oracle Linux 10, SELinux в режиме enforcing, доступ по SSH с публичным
  ключом и sudo. Podman 5.4 или новее (это проверяет preflight).
- Контроллер с ansible-core 2.21 или 2.22 (две линии, которые тестируются в CI).
- Три DNS A-записи, каждая должна указывать на свой хост до первого прогона (Let's Encrypt проверяет их по HTTP-01 на
  порту 80): домен Panel и домен подписки — на хост Panel, домен ноды — на хост ноды.
- Порты 80 и 443 свободны на обоих хостах. За NAT пробросьте 80/tcp и 443/tcp на хост.
- Ссылки на образы контейнеров требуют явного registry host. Сокращение Docker Hub вроде `postgres:18.4` отклоняется;
  пишите `docker.io/library/postgres:18.4`. Теги точные, `latest` и подобные плавающие теги отклоняются.

## 1. Установка коллекции

```bash
cp examples/requirements.yml requirements.yml
ansible-galaxy collection install -r requirements.yml
```

## 2. Копирование и правка inventory

```bash
cp -r examples/inventory inventory
cp examples/site.yml site.yml
```

Отредактируйте файлы, заменив все примерные значения (роли отказываются работать с доменами-заглушками вроде
`example.com`):

| Файл | Что задать |
|------|------------|
| `inventory/hosts.yml` | `ansible_host` обоих хостов, `ansible_user`, `xvpn_public_ip` хоста Panel |
| `inventory/group_vars/all/main.yml` | `xvpn_edge_acme_email`; для первого прогона оставьте `xvpn_edge_acme_ca: staging`; добавьте адреса контроллера и jump-хоста в `xvpn_hardening_fail2ban_ignoreip` |
| `inventory/group_vars/remnawave_panel.yml` | `xvpn_panel_domain`, `xvpn_subscription_domain` |
| `inventory/host_vars/node1.yml` | `xvpn_node_domain`, `xvpn_node_lan_cidrs` (подсеть за нодой), `xvpn_node_lan_dns` |

Все переменные перечислены в [справочнике переменных](../variables.md).

## 3. Создание vault

```bash
cp inventory/vault.yml.example inventory/group_vars/all/vault.yml
$EDITOR inventory/group_vars/all/vault.yml
ansible-vault encrypt inventory/group_vars/all/vault.yml
```

`vault_xvpn_notify_webhook_url` может быть пустой строкой, если уведомления через webhook пока не нужны.
`vault_xvpn_panel_admin_password` может быть пустым: тогда пароль сгенерируется при первом прогоне и сохранится на хосте
Panel.

## 4. Развёртывание

```bash
ansible-playbook -i inventory/hosts.yml site.yml --ask-vault-pass
```

Сначала идёт preflight (только чтение, сообщает обо всех проблемах сразу), затем play Panel, затем play ноды для каждого
хоста группы `remnawave_nodes`. Нода сама регистрируется в Panel через API; шаги в UI не нужны.

## 5. Проверки после первого прогона

- Прочитайте URL административного входа на хосте Panel и откройте его в браузере (он выставляет cookie-ключ входа):
  `sudo cat /var/lib/xvpn/rw-panel/secrets/admin-url`. См. [Panel](../en/panel.md).
- Нода отображается в Panel как подключённая (прогон дожидается этого).
- При `xvpn_edge_acme_ca: staging` сертификаты намеренно недоверенные. Когда всё зелёное, задайте
  `xvpn_edge_acme_ca: production` и запустите снова, см.
  [Switching the ACME CA](../en/panel.md#switching-the-acme-ca).
- Второй прогон сообщает `changed=0`.

## Несколько нод

Добавьте один хост в `remnawave_nodes` в `inventory/hosts.yml` и дайте ему свой `inventory/host_vars/<name>.yml`
(свои `xvpn_node_domain`, LAN-подсети и DNS). Оставьте `panel1` в inventory: регистрация ноды выполняет вызовы API на
хосте Panel. Чтобы после этого развернуть только новую ноду:
`ansible-playbook -i inventory/hosts.yml xvpn.remnawave.node --limit node2 --ask-vault-pass`.

## Что дальше

- [Panel](../en/panel.md), [Node](../en/node.md), [Доступ в LAN](lan-access.md)
- [Бэкап, восстановление, обновление и откат](backup-restore-upgrade.md)
- [Hardening и алерты](../en/hardening-alerts.md)
- [Устранение неполадок](troubleshooting.md)
