---
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
reviewed: 2026-11-30T00:00:00Z
depth: standard
files_reviewed: 6
files_reviewed_list:
  - extensions/molecule/node/verify.yml
  - plugins/filter/node_lan.py
  - plugins/modules/remnawave_config_profile.py
  - roles/node/tasks/main.yml
  - tests/unit/test_config_profile.py
  - tests/unit/test_node_lan.py
findings:
  critical: 0
  warning: 0
  info: 4
  total: 4
  necessity: 0
status: issues_found
---

# Phase 4: Code Review Report

**Reviewed:** 2026-11-30
**Depth:** standard
**Files Reviewed:** 6
**Status:** issues_found

## Summary

Инкрементальное повторное ревью после коммитов 51506de, 031baaf, 048ba9c, 86fc5ff. Все четыре исправления (WR-01..WR-04) закрывают свои находки, обхода и регрессий не найдено, поэтому они не перечислены повторно. Новые тесты не пустые: `test_inbound_with_dns_tag_fails` проверяет причину отказа и отсутствие записи в Panel, `test_server_equal_to_resolv_conf_nameserver` и `test_link_local_metadata_overlap` проверяют текст причины.

IN-01 и IN-02 остаются в силе, код не менялся, они перенесены с теми же id. Добавлены две новые info-находки: CGNAT не задокументирован (IN-03) и мелкая неточность в WR-04 (IN-04). Критичных и warning-находок нет.

## Info

### IN-01: nameserver с IPv6 zone id попадает в profile как невалидный CIDR

**File:** `roles/node/templates/config-profile.json.j2:46-49`, `plugins/filter/node_lan.py:104-108`
**Issue:** `_parse_ip` на Python >= 3.9 принимает `fe80::1%eth0`; такой адрес пройдёт валидацию, а шаблон сформирует `fe80::1%eth0/128` (невалидный для Xray) и `address: fe80::1%eth0`. Модуль на регистрации откажет, но с невнятной причиной. Новая проверка совпадения с объявленным сервером (WR-01) этого не затрагивает.
**Fix:** В `_lan_dns_errors` отвергать upstream с `%` или нормализовывать до адреса без zone id.

### IN-02: `node_own_cidrs` падает трассировкой при нестандартных фактах

**File:** `plugins/filter/node_lan.py:68,74`
**Issue:** `ipaddress.ip_network(...)` для некорректного адреса в `all_ipv4_addresses` и `entry["address"]` без ключа выбрасывают ValueError/KeyError, а не `AnsibleFilterError` с понятным текстом (в отличие от обработки `public_ip`).
**Fix:** Обернуть разбор в try/except и поднимать `AnsibleFilterError` с именем проблемного интерфейса/адреса.

### IN-03: 100.64.0.0/10 (CGNAT) остаётся допустимым LAN-диапазоном без документации риска

**File:** `plugins/filter/node_lan.py:113-117`, `roles/node/vars/main.yml:25`, `README.md`, `roles/node/meta/argument_specs.yml`
**Issue:** Диапазон входит в `xvpn_node_blocked_cidrs`, поэтому `xvpn_node_lan_cidrs: [100.64.0.0/10]` проходит валидацию. Тест `test_cgnat_stays_allowed` закрепляет это поведение, но ни README, ни описание переменной не предупреждают оператора. На части облаков в этом диапазоне лежит metadata-сервис (например, 100.100.100.200 у Alibaba), и весь squad получит к нему доступ. Это осознанное решение (реальные CGNAT/Tailscale LAN существуют), но риск нигде не описан. Не дефект кода, поэтому уровень info.
**Fix:** Добавить в README и в описание `xvpn_node_lan_cidrs` строку о том, что 100.64.0.0/10 допустим, но на облачных хостах содержит metadata-эндпоинты, поэтому лучше указывать самый узкий подсеть-префикс (например, /24 реального LAN). Опционально: отдельный opt-in вместо разрешения по умолчанию.

### IN-04: Сообщение об overlap объединяет три диапазона, а кейс node-lan-cidr-loopback проверяет подстроку 'overlaps the loopback'

**File:** `plugins/filter/node_lan.py:138`, `extensions/molecule/node/verify.yml:774`
**Issue:** После WR-03 одно и то же сообщение выдаётся для 127/8, 0/8 и 169.254/16, и подстрока `overlaps the loopback` совпадёт с любым из них. Кейс `node-lan-cidr-loopback` использует 127.x, поэтому сейчас он корректен, но уже не различает причину между тремя диапазонами. Второстепенно: строка сообщения длиннее 160 символов, остальной файл придерживается более коротких строк.
**Fix:** Либо отдельный molecule-кейс для 169.254.169.254/32 с проверкой подстроки `metadata`, либо сообщение с именем конкретного диапазона (`overlaps %s`), и тогда проверять `127.0.0.0/8`. Разбить длинную строку на две.

---

_Reviewed: 2026-11-30_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
