# Phase 7: LAN-доступ по squad'ам на ноде - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-09
**Phase:** 07-lan-dostup-po-squad-am-na-node
**Areas discussed:** Включение режима на ноде, Схема xvpn_lan_squads, Кто попадает в user-списки, Отчёт эффективного доступа

---

## Включение режима на ноде

| Option | Description | Selected |
|--------|-------------|----------|
| Явный флаг | Флаг в host_vars; карта сама ничего не включает | ✓ |
| Неявно: непустая карта | Нода в режиме squads, если видит непустую карту; оператор ограничивает её группами inventory | |

| Option | Description | Selected |
|--------|-------------|----------|
| Bool только для squads | `xvpn_node_lan_squads_enabled: false`; cidrs-режим как в v1.0; оба заданы — fail | ✓ |
| Enum режима | `xvpn_node_lan_mode: auto\|none\|cidrs\|squads` | |
| Решай сам | | |

| Option | Description | Selected |
|--------|-------------|----------|
| Тот же xvpn_node_lan_dns | Серверы внутри объединения CIDR squad'ов | ✓ |
| DNS в записи squad'а | `xvpn_lan_squads.<squad>.dns`, сливается в один блок | |
| Решай сам | | |

| Option | Description | Selected |
|--------|-------------|----------|
| Warning + отчёт | Пустой squad штатен; порядок миграции в docs | ✓ |
| Fail без опт-аута | `xvpn_node_lan_allow_empty: true` для обхода | |

**User's choice:** явный bool-флаг; LAN-DNS из `xvpn_node_lan_dns`; при пустых squad'ах warning.

---

## Схема xvpn_lan_squads

| Option | Description | Selected |
|--------|-------------|----------|
| Список записей {cidr, ports} | Строка CIDR или объект; порты на подсеть | ✓ |
| Порты на весь squad | `{cidrs, ports}`, одно правило на squad | |
| Только CIDR | Порты отложить | |

| Option | Description | Selected |
|--------|-------------|----------|
| TCP+UDP, без поля | Порты для обоих протоколов; `network` можно добавить позже | ✓ |
| Опциональное network | `tcp\|udp\|tcp,udp` | |

**Notes:** ограничения CIDR v1.0 (только IPv4, внутри blocked, без собственных адресов) пользователь подтвердил без изменений.

---

## Кто попадает в user-списки

| Option | Description | Selected |
|--------|-------------|----------|
| Все члены независимо от статуса | disable/enable не перезапускают Xray | ✓ |
| Только ACTIVE | Меньше профиль, но каждый disable/enable/expire — рестарт | |

| Option | Description | Selected |
|--------|-------------|----------|
| LAN-squad'ы — только метки | Доступ к ноде только через `xvpn_node_squads` | ✓ |
| Автоматически наделять инбаундом | Эффективный набор = `xvpn_node_squads` ∪ ключи карты | |
| Решай сам | | |

---

## Отчёт эффективного доступа

| Option | Description | Selected |
|--------|-------------|----------|
| Сводка + файл | Сводка по squad'ам в выводе, полный отчёт по пользователям файлом на контроллере | ✓ |
| Полный отчёт в debug | Вся таблица в выводе | |
| Пользователи по squad'ам | Списки username по squad'ам в выводе | |

| Option | Description | Selected |
|--------|-------------|----------|
| Всегда в режиме squads | И в --check, и в обычном прогоне, не влияет на changed | ✓ |
| Только в --check | | |
| Выключатель, по умолчанию всегда | | |

---

## Claude's Discretion

- Где читается членство (модуль с опцией `lan_squads` + `lan_rules.py` или отдельная задача), эндпоинт чтения пользователей.
- Санитизация имён squad'ов для тегов, имена переменных флага и пути отчёта.
- Детали enforce модуля, объём e2e по ОС, раскладка LAN-хостов, golden-профили.

## Deferred Ideas

- Поле `network` в записи squad'а.
- Выключатель файла отчёта.
- LAN-DNS по squad'ам (LSQ-F2).
- Подробный гайд миграции (Phase 9).
