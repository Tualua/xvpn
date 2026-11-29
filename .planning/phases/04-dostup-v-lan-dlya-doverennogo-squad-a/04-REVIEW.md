---
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
reviewed: 2026-11-29T00:00:00Z
depth: standard
files_reviewed: 23
files_reviewed_list:
  - README.md
  - extensions/molecule/node-vm/prepare.yml
  - extensions/molecule/node-vm/side_effect.yml
  - extensions/molecule/node-vm/vars/node-vm.yml
  - extensions/molecule/node-vm/verify.yml
  - extensions/molecule/node/verify.yml
  - extensions/molecule/shared/files/xvpn_lan_dns.py
  - extensions/molecule/shared/verify_client.yml
  - extensions/molecule/shared/verify_node_panel.yml
  - plugins/filter/node_lan.py
  - plugins/modules/remnawave_config_profile.py
  - roles/node/defaults/main.yml
  - roles/node/meta/argument_specs.yml
  - roles/node/tasks/lan.yml
  - roles/node/tasks/main.yml
  - roles/node/tasks/register.yml
  - roles/node/templates/config-profile.json.j2
  - roles/node/vars/main.yml
  - scripts/selfsteal/profile-nolan.golden.json
  - scripts/selfsteal/render.yml
  - scripts/selfsteal/run.sh
  - tests/unit/test_config_profile.py
  - tests/unit/test_node_lan.py
findings:
  critical: 0
  warning: 4
  info: 2
  total: 6
  necessity: 0
status: issues_found
---

# Phase 4: Code Review Report

**Reviewed:** 2026-11-29
**Depth:** standard
**Files Reviewed:** 23
**Status:** issues_found

## Summary

Основная логика (всегда включённый BLOCK собственных адресов, finalRules, закрепление DNS-DIRECT, guards модуля) выглядит последовательной, и прямых обходов блокировки own-адресов через маршрутизацию я не нашёл. Найдены: сценарий, при котором валидная типичная конфигурация падает в модуле уже на регистрации (вместо ранней понятной ошибки в валидации), отсутствие защиты от совпадения inbound tag с dns tag (клиент получает доступ к loopback-резолверу узла), LAN-диапазон 169.254.0.0/16 (metadata облака) допускается валидатором, и отрицательные molecule-кейсы, которые проходят по имени переменной, а не по причине отказа (риск vacuous pass). Раздел structural findings не передавался.

## Warnings

### WR-01: resolv.conf nameserver, совпадающий с объявленным LAN DNS-сервером, ломает регистрацию

**File:** `roles/node/templates/config-profile.json.j2:46-50`, `plugins/modules/remnawave_config_profile.py` (enforce_dns, ветка `elif ip in declared`), `plugins/filter/node_lan.py:147-198`
**Issue:** Шаблон всегда добавляет каждый nameserver из resolv.conf как plain-запись (без domains). Если узел в LAN использует тот же DNS-сервер, что и объявлен в `xvpn_node_lan_dns` (типичный случай: AD/внутренний резолвер), в `dns.servers` оказывается plain-запись с адресом объявленного LAN-сервера. `enforce_dns` отвергает это ("declared LAN server may not also be a plain entry"). Валидация в `node_lan_errors` этого не ловит, поэтому ошибка возникает поздно, в модуле на хосте Panel, после изменений на узле, с сообщением, не указывающим на причину во входных данных. Юнит-тестов на пересечение upstream и declared servers нет (`test_node_lan.py`, `test_config_profile.py`).
**Fix:** В `_lan_dns_errors` добавить явную проверку и сообщение (например, "resolv.conf nameserver X is also a declared LAN DNS server: names outside the declared domains would reach it"). Либо в шаблоне пропускать upstream, совпадающий с объявленным сервером, и задокументировать выбранное поведение. Добавить тест на оба варианта.

### WR-02: Нет защиты от `xvpn_node_inbound_tag == dns_tag` (клиентский трафик попадает в правило DNS-DIRECT выше own BLOCK)

**File:** `roles/node/tasks/main.yml:53`, `plugins/modules/remnawave_config_profile.py` (enforce_dns / enforce_declared)
**Issue:** `xvpn_node_inbound_tag` задаётся оператором и проверяется только regex `^[A-Za-z0-9_.-]{1,64}$`. Значение `xvpn-dns` проходит проверку. Тогда правило 0 (`inboundTag: [xvpn-dns] -> DNS-DIRECT`), стоящее намеренно ДО own BLOCK, совпадает со всеми клиентскими соединениями. DNS-DIRECT разрешает порт 53 к набору DNS, в который входят upstream-адреса из resolv.conf, в том числе loopback или другие own-адреса узла. Клиент получает TCP/UDP :53 к локальному резолверу узла в обход own BLOCK. Шаблон и модуль исходят из того, что "клиентские соединения никогда не несут этот inbound tag", но ничего этого не гарантирует.
**Fix:** В `main.yml` добавить assert `xvpn_node_inbound_tag != 'xvpn-dns'`, а в `enforce_dns` проверять, что ни один inbound не имеет tag, равный `dns_tag`, например:
```python
if any(isinstance(i, dict) and i.get("tag") == dns_tag for i in desired.get("inbounds") or []):
    _fail_override(module, "no inbound may carry the dns tag %s" % dns_tag)
```

### WR-03: Валидатор допускает LAN-диапазоны link-local и CGNAT (169.254.0.0/16, 100.64.0.0/10), включая metadata-эндпоинты облака

**File:** `plugins/filter/node_lan.py:113-143`
**Issue:** Проверка "внутри private/reserved" опирается на `xvpn_node_blocked_cidrs`, куда входят 169.254.0.0/16 и 100.64.0.0/10. Отсюда LAN `169.254.169.254/32` или `169.254.0.0/16` принимается, и весь squad получает доступ к metadata-сервису хостера (учётные данные инстанса). Ошибка конфигурации оператора, но защитный валидатор призван отсекать именно такие небезопасные значения (по аналогии с `_NO_LAN_V4` для loopback). Реальный LAN-кейс для 169.254/16 практически отсутствует.
**Fix:** Добавить 169.254.0.0/16 в `_NO_LAN_V4` (или отдельный список с явным opt-in) с сообщением про metadata. 100.64.0.0/10 оставить допустимым, но задокументировать риск (на некоторых облаках 100.100.100.200 является metadata).

### WR-04: Отрицательные molecule-кейсы проверяют только имя переменной в сообщении, поэтому могут проходить по постороннему отказу

**File:** `extensions/molecule/node/verify.yml` (кейсы node-lan-cidr-*, node-lan-dns-*; условие `rescue ... when`)
**Issue:** Кейс считается отклонённым, если `'xvpn_node_lan_cidrs'` или `'xvpn_node_lan_dns'` встречается в сообщении об ошибке. Для DNS-кейсов (`outside-lan`, `own-address`, `domain-matcher`) `xvpn_node_dns_upstreams_resolved` берётся из resolv.conf контейнера CI (комментарий в этом же файле признаёт зависимость). Если в контейнере нет nameserver, `_lan_dns_errors` всегда выдаёт ошибку "no nameservers in /etc/resolv.conf" с префиксом `xvpn_node_lan_dns`, и все три кейса проходят независимо от того, сработала ли проверка, которую они призваны тестировать. Аналогично `node-lan-dns-own-address` и `cidr-*` проходят по любой ошибке с тем же префиксом (в `node-lan-dns-own-address` LAN строится из default_ipv4 и может быть отвергнут как "не private").
**Fix:** Передавать `xvpn_node_dns_upstreams_resolved` явно в каждом негативном кейсе (как в положительном) и сверять уникальную подстроку причины (`'is outside every'`, `'is an own address'`, `'bare lowercase name'`, `'is not inside a private'`, `'host bits'`, `'overlaps'`).

## Info

### IN-01: nameserver с IPv6 zone id попадает в profile как невалидный CIDR

**File:** `roles/node/templates/config-profile.json.j2:46-49`, `plugins/filter/node_lan.py:104-108`
**Issue:** `_parse_ip` на Python >= 3.9 принимает `fe80::1%eth0`; такой адрес пройдёт валидацию, а шаблон сформирует `fe80::1%eth0/128` (невалидный для Xray) и `address: fe80::1%eth0`. Модуль на регистрации откажет, но с невнятной причиной.
**Fix:** В `_lan_dns_errors` отвергать upstream с `%` или нормализовывать до адреса без zone id.

### IN-02: `node_own_cidrs` падает трассировкой при нестандартных фактах

**File:** `plugins/filter/node_lan.py:68,74`
**Issue:** `ipaddress.ip_network(...)` для некорректного адреса в `all_ipv4_addresses` и `entry["address"]` без ключа выбрасывают ValueError/KeyError, а не `AnsibleFilterError` с понятным текстом (в отличие от обработки `public_ip`).
**Fix:** Обернуть разбор в try/except и поднимать `AnsibleFilterError` с именем проблемного интерфейса/адреса.

---

_Reviewed: 2026-11-29_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
