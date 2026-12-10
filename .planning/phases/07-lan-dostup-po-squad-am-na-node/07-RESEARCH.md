# Phase 7: LAN-доступ по squad'ам на ноде - Research

**Researched:** 2026-12-09
**Domain:** Ansible-роль `node` + модули `remnawave_*` + Xray routing/finalRules на Panel 3.4.11 / node 3.4.6 / Xray v26.11.9; e2e на SELinux-enforcing node-VM
**Confidence:** HIGH по форме профиля и по коду репозитория (прочитан в этой сессии; форма правил подтверждена спайком Phase 6), HIGH по Xray-семантике (исходники v26.11.9 прочитаны), MEDIUM по двум вещам, которые спайк не мерил (порты в правилах и `finalRules`, ruleTag с `#`)

> Методология: прочитаны 07-CONTEXT.md, 06-FINDINGS.md, research v1.1 (ARCHITECTURE/PITFALLS/SUMMARY), весь код v1.0 Phase 4 (`config-profile.json.j2`, `node_lan.py`, `remnawave_config_profile.py`, `roles/node/tasks/*`), harness спайка (`extensions/molecule/spike-v11/**`, `shared/files/*`), исходники Xray v26.11.9 (`app/router/router.go`, `proxy/freedom/freedom.go`, `infra/conf/freedom.go`) и контракт backend 3.4.11 (`libs/contract`). Внешних пакетов эта фаза не добавляет. Seam-кэш `research-plan`/`research-store` не использовался: все источники прочитаны напрямую (репозиторий, raw GitHub по тегам).

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Решения, которые эта фаза не пересматривает (из ROADMAP v1.1 и 06-FINDINGS.md)**
- Один инбаунд на 443 (Phase 4 D-01). Карта `squad → CIDR` только глобальная, без выбора squad'ов на отдельной ноде (решение пользователя; LSQ-F1 отложен). Пересекающиеся подсети разных площадок — задокументированное ограничение.
- Ключ клиента Xray — числовой `id` пользователя Panel строкой (C1). Правила несут id, не username.
- На каждый squad свой outbound `DIRECT-{squad}` с `finalRules` и `domainStrategy: UseIP` (C3). ruleTag `xvpn-lan:{squad}`. Порядок правил: xvpn-dns (если есть LAN-DNS) → собственный BLOCK → правила squad'ов → blocked BLOCK → интернет.
- Пустой squad рендерится sentinel'ом `xvpn:noone`, `user: []` запрещён и в рендере, и в enforce модуля (C4: пустой `user` в Xray даёт fail-open). На это нужен юнит-тест с mutation-проверкой.
- Записи в списках `user` отсортированы, потому что перестановка тоже перезапускает Xray (C7).
- DNS общий на профиль (C9).
- Инвариант CR-01 (`IPIfNonMatch` + `routeOnly`) и блок собственных адресов ноды действуют во всех режимах.
- Squad из карты, которого нет в Panel, — fail до изменений. Playbook LAN-squad'ы не создаёт. Пересечение подсетей разных squad'ов и отсутствие маршрута (`ip route get`) дают warning.
- E2e-матрица сохраняет cache-on rebinding-ногу (`cacheon_*`, фикстуры `extensions/molecule/spike-v11`). Клетку `nonmember__rebind-pub-lan` проверяем по маркеру и SSH-баннеру, а не только по классу блока.
- Тест-пункты из Phase 6 (unverified): разрыв клиентского потока при большом списке `user` и повторная проверка лимита тела PATCH при смене minor backend. Роль `panel` лимит тела не настраивает.

**Включение режима на ноде**
- **D-01:** Режим по squad'ам включается **явным bool-флагом в host_vars ноды**, рабочее имя `xvpn_node_lan_squads_enabled`, по умолчанию `false`. Сама по себе непустая карта `xvpn_lan_squads` ничего на нодах не меняет. Нода, которая видит карту без флага, работает как раньше. — **Reversibility:** costly.
- **D-02:** Режим общего набора не меняется с v1.0: он включается непустым `xvpn_node_lan_cidrs` (Phase 4 D-03). Отдельного enum режима нет. Если на одной ноде заданы и флаг, и непустой `xvpn_node_lan_cidrs`, это fail до изменений с сообщением, где названы обе переменные (LSQ-05). Если флаг включён, а `xvpn_lan_squads` пуст или не задан, это тоже fail. Нода в режиме squads рендерит правила для **всех** squad'ов карты.
- **D-03:** LAN-DNS в режиме squads задаётся той же переменной `xvpn_node_lan_dns`. Её форма и рендер (`dns`-блок, DNS-DIRECT, пришитый к серверам на :53) остаются как в v1.0. Валидация v1.0 переносится на объединение CIDR всех squad'ов: каждый DNS-сервер обязан лежать внутри этого объединения. Имена резолвятся для всех одинаково, а доступ к полученному IP решают правила squad'ов.
- **D-04:** Если в режиме squads во всех LAN-squad'ах нет ни одного члена, playbook **не падает**: печатает warning «на ноде X LAN не доступен никому» и пишет отчёт как обычно. Пустой squad — штатное состояние (LSQ-03). Порядок миграции (сначала членство, потом флаг, сначала `--check`) записывается в документацию переменной (argument_specs/README роли). Подробный гайд пишется в Phase 9.

**Схема `xvpn_lan_squads`**
- **D-05:** Ключ карты — имя internal squad'а в Panel. Значение — список записей, где запись — **либо строка CIDR (все порты), либо объект `{cidr, ports}`**. Порты задаются на уровне подсети, поэтому у подсетей одного squad'а могут быть разные порты. Squad может рендериться в несколько правил, и все они ведут в его `DIRECT-{squad}`. `finalRules` этого outbound должны пускать ровно объявленные пары подсеть/порты. — **Reversibility:** costly.
  ```yaml
  xvpn_lan_squads:
    lan-hq:
      - 10.1.0.0/16
      - cidr: 10.9.0.0/24
        ports: "22,443,3389"
    lan-dev:
      - 10.2.0.0/16
  ```
- **D-06:** `ports` открывает порты для **TCP и UDP сразу**, поля протокола нет. Запись уже объект, поэтому `network` можно добавить позже без поломки схемы. Формат строки портов — как у поля `port` в Xray (список и диапазоны). Точную грамматику и валидацию выбирает планировщик.
- **D-07:** Ограничения на CIDR берутся из v1.0 без изменений: только IPv4; подсеть должна лежать внутри `xvpn_node_blocked_cidrs` (частная); пересечение с собственными адресами ноды — fail (LSQ-01). Собственные адреса ноды блокируются всегда и стоят перед правилами squad'ов.

**Кто попадает в user-списки**
- **D-08:** В список `user` правила squad'а попадают **все члены squad'а независимо от статуса** (ACTIVE, DISABLED, EXPIRED, LIMITED). Список зависит только от членства, поэтому disable, enable и истечение срока не перезапускают Xray. Доступ к ноде отключённому по-прежнему закрывает Panel. Статус выводится в отчёте. — **Reversibility:** costly.
- **D-09:** **LAN-squad'ы — только метки, инбаунд ноды они не получают.** Доступ к ноде, как и раньше, дают только `xvpn_node_squads` (точный набор с prune). Роль не добавляет инбаунд в LAN-squad'ы. Если squad из `xvpn_lan_squads` оказался и в `xvpn_node_squads`, это допустимо. Член LAN-squad'а без доступа к ноде помечается в отчёте.

**Отчёт об эффективном доступе (LSQ-08)**
- **D-10:** Отчёт состоит из двух частей. **В вывод playbook** идёт короткая сводка по ноде: для каждого squad'а его подсети и порты, число членов, warning'и (пустой squad, все squad'ы пусты, члены без доступа к ноде, пересечения, нет маршрута). **Полный отчёт по пользователям** (username, id, статус, итоговые подсети и порты как объединение по всем его squad'ам, есть ли доступ к ноде) пишется файлом на контроллере. Путь задаётся переменной с разумным дефолтом. Формат файла (JSON и/или текст) выбирает планировщик. Полный список пользователей в stdout и в логи CI не печатается.
- **D-11:** Отчёт формируется **при каждом прогоне ноды в режиме squads**, и в `--check`, и в обычном. Строится он из тех же вычисленных списков, что уходят в профиль, и задача отчёта не влияет на `changed`. Отдельного выключателя нет.

### Claude's Discretion
- Где читается членство: внутри `remnawave_config_profile` (новая опция `lan_squads`, модуль сам ходит в Panel) или отдельной задачей с передачей id в модуль. Рекомендация research: модуль плюс чистая `plugins/module_utils/lan_rules.py` (`xray_client_key`, `lan_user_rules`, `apply_user_lists`, sentinel, сортировка, префикс ruleTag), которую можно вендорить в образ синхронизации.
- Способ чтения пользователей Panel (`GET /api/users?start&size` или `/api/users/stream`; оба подтверждены в C10) и пагинация.
- Санитизация имени squad'а для тега outbound `DIRECT-{squad}` и ruleTag, а также отказ при коллизии после санитизации.
- Фактическое имя флага (рабочее `xvpn_node_lan_squads_enabled`) и переменной пути отчёта в конвенции `xvpn_node_*`/`xvpn_*`.
- Как именно enforce модуля проверяет форму профиля squads: запрет пустого `user`, только объявленные `DIRECT-*`, порядок правил, совпадение `finalRules` с декларацией.
- Объём e2e-матрицы по ОС (alma10/rocky10/oracle10 или часть) и раскладка LAN-хостов разных squad'ов на node-VM (переиспользуются netns и фикстуры `spike-v11`).
- Golden-профили для юнит-тестов (no-LAN, cidrs без изменений байт в байт, два squad'а, пустой squad, мульти-членство, порты).

### Deferred Ideas (OUT OF SCOPE)
- Поле `network` (tcp/udp) в записи squad'а — можно добавить позже, схема это допускает (D-06).
- Выключатель файла отчёта — не нужен сейчас (D-11).
- LAN-DNS по squad'ам (`xvpn_lan_squads.<squad>.dns`) — это LSQ-F2.
- Подробный гайд миграции `xvpn_node_lan_cidrs` → squads (en/ru) — Phase 9.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| LSQ-01 | Глобальная карта `xvpn_lan_squads`, валидация до изменений (CIDR, порты, существование squad'ов, пересечение с own/blocked) | Фильтр `node_lan_squads_errors` + `lan_rules.declaration_problems`; проверка существования в Panel модулем `remnawave_lan_squad_members`; **стадия проверки идёт в новом первом play `playbooks/node.yml`, а не в роли** (см. «Когда именно "до изменений"») |
| LSQ-02 | Клиент попадает только в подсети (и порты) своих LAN-squad'ов; мульти-членство = объединение | Форма правил/outbound'ов (раздел «Форма профиля»), `lan_user_rules`, e2e-матрица (раздел Validation Architecture) |
| LSQ-03 | Без LAN-squad'а — интернет, без LAN; пустой squad — никому (sentinel) | Sentinel `xvpn:noone`, инвариант-чекер в `lan_rules` и в enforce модуля, mutation-тесты |
| LSQ-04 | DNS-rebinding не даёт доступа в чужую подсеть / на own | Per-squad `DIRECT-{squad}` + `finalRules` + `UseIP` (форма спайка), default private-block Xray, cache-on нога e2e |
| LSQ-05 | Взаимоисключение режимов; старые inventory `changed=0` | assert флаг+`xvpn_node_lan_cidrs`; golden no-LAN и **новый golden cidrs, снятый ДО правки шаблона**; новые ветки шаблона не меняют вывод старых |
| LSQ-06 | Одна функция правил в playbook и sync; `changed=0` без рестарта; `user` отсортированы | `plugins/module_utils/lan_rules.py` (pure stdlib), `normalize()`-сравнение, числовая сортировка id |
| LSQ-07 | Warning при отсутствии маршрута (`ip route get`) и при пересечении подсетей разных squad'ов | Задача на node-хосте (`ip -j route get`), `lan_rules.declaration_warnings` |
| LSQ-08 | Отчёт об эффективном доступе в check-режиме | Модуль возвращает сводку + (при `return_report`) полный отчёт; запись файла на контроллере с `check_mode: false` |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

Источник: `/workspaces/xvpn/.claude/CLAUDE.md` (project instructions, прочитан).
- Общение с пользователем на русском; код, пути, термины, промпты субагентов на английском.
- Платформа: Rocky/Alma 10; **SELinux enforcing обязателен**, permissive не допускается; `SecurityLabelDisable`, `--privileged`, `setenforce 0` запрещены.
- Рантайм: rootless Podman + Quadlet; Docker запрещён.
- Качество: идемпотентность, Molecule + CI, ansible-lint (профиль `production`); коллекция open source — README/примеры inventory должны оставаться понятными.
- GSD: репозиторные правки только через GSD-команды. Пользовательская память: не создавать лишних обёрток (`prefer-existing-galaxy-roles`), push прямо в main + `ci_watch` (user confirmed), не использовать `pgrep`-циклы ожидания.
- Профиль в Panel использует `no_log`/`diff: false` для секретов (`scripts/check_no_log.py`); `docs/variables.md` генерируется из argument_specs (`scripts/gen_variables.py --check`).

## Summary

Фаза не требует нового исследования домена: форма профиля, sentinel, ключ клиента и семантика рестарта зафиксированы спайком Phase 6. Остаётся спроектировать «швы» так, чтобы (1) старые inventory не меняли ни байта, (2) валидация действительно срабатывала до любых изменений, (3) одна чистая функция считала списки для playbook и будущей синхронизации, (4) e2e на VM проверял всё, чего спайк не мерил (порты, мульти-членство, пустой squad, idempotence).

Три вещи, которые планировщик иначе упустит и которые не очевидны из CONTEXT: **(a)** в `playbooks/node.yml` роль `node` стоит ПОСЛЕДНЕЙ (после `common`, `hardening`, `podman_rootless`, `edge`), поэтому «до любых изменений на хостах» (критерий 1) выполняется только если проверку вынести в новый первый play, а не оставлять в `roles/node/tasks`. **(b)** Xray при загрузке отвергает дубль `ruleTag` (`router.go:135-136`), поэтому squad с подсетями на разных наборах портов нельзя рендерить N правилами с одним тегом: нужна схема тегов `xvpn-lan:{tag}` / `xvpn-lan:{tag}#{k}`. **(c)** Единственная результативная защита от fail-open — две независимые проверки инварианта (в `lan_rules` и в enforce модуля) плюс mutation-тест, который доказывает, что каждая ловит «правильный» мутант.

**(d)** D-07/LSQ-01 «пересечение с собственными адресами ноды = fail» буквально ломает штатный стенд и типичную ноду: у ноды в LAN собственный адрес лежит внутри LAN-подсети (на node-VM `10.77.0.1/24` внутри `10.77.0.0/24`), а v1.0 такого не проверяла. Нужна трактовка до планирования (Приложение, п.1).

**Primary recommendation:** построить всё вокруг чистой `plugins/module_utils/lan_rules.py` (константы, нормализация, `build_squad_blocks`, `lan_user_rules`, `apply_user_lists`, `invariant_problems`, `effective_access`); читать членство новым read-only модулем `remnawave_lan_squad_members` (он же проверяет существование squad'ов и строит отчёт), передавать готовые списки в `remnawave_config_profile` (опции `lan_squads` + `lan_squad_users`), а проверку «до изменений» запускать в новом первом play `playbooks/node.yml`.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Объявление карты, флага режима | Controller (inventory, argument_specs) | — | Публичный интерфейс, источник истины оператора |
| Валидация декларации (CIDR/порты/own/blocked/DNS) | Controller (filter plugin) на фактах node-хоста | node-хост (own-адреса из facts) | Own-адреса вычисляются из facts node-хоста; как в v1.0 `lan.yml` |
| Существование squad'ов, чтение членства | Panel host (модуль через loopback API) | — | Токен и API живут на Panel-хосте (паттерн `register.yml`, `delegate_to`) |
| Расчёт `user`-списков | Pure-библиотека `lan_rules.py` | Модуль (вызывает), sync Phase 8 (вендорит) | LSQ-06: одна функция |
| Рендер скелета профиля (outbounds/rules) | Controller (template + `lan_rules.build_squad_blocks`) | — | Шаблон `config-profile.json.j2` уже на контроллере |
| Enforce формы профиля, внедрение id | Panel host (модуль `remnawave_config_profile`) | — | Модуль уже сравнивает и PATCH'ит там |
| Проверка маршрута до подсети | node-хост (`ip route get`) | — | Только node-хост знает свою таблицу маршрутов |
| Отчёт (файл с пользователями) | Controller (файл 0600) | stdout (только сводка) | D-10: список пользователей не уходит в stdout/CI-логи |
| Фактическая маршрутизация и блокировка | Xray на node-хосте (`routing` + `freedom.finalRules`) | — | Enforcement — в профиле; SELinux/firewall не участвуют |
| E2e-проверка | node-VM (SELinux enforcing) | Panel VM (клиентский Xray, Panel API) | Только VM-тир видит реальный Xray + enforcing |

## Standard Stack

Новых внешних пакетов, образов или коллекций эта фаза **не добавляет**. Всё строится на уже пиннутом стеке v1.0/v1.1 [VERIFIED: `.claude/CLAUDE.md` Technology Stack; `roles/node/defaults/main.yml`].

### Core
| Компонент | Версия | Назначение | Почему |
|-----------|--------|------------|--------|
| Xray в `remnawave/node` | 3.4.6 (Xray v26.11.9) | routing `user`+`ip`+`port`, `freedom.finalRules` | Спайк Phase 6 подтвердил форму правил на этих версиях |
| Remnawave backend | 3.4.11 | `GET /api/users/stream`, `GET /api/internal-squads`, `PATCH /api/config-profiles` | Контракт прочитан (см. Sources) |
| ansible-core | 2.21 (+2.22) | модули/фильтры/роль | Проектный пин |
| Python stdlib (`ipaddress`, `json`, `re`) | 3.12+ | `lan_rules.py` без `ansible`-импортов | Вендорится в образ синхронизации Phase 8 |

### Supporting (в репозитории, переиспользуем)
| Файл | Для чего |
|------|----------|
| `plugins/module_utils/remnawave.py` (`RemnawaveClient`, `normalize`, `common_argument_spec`) | Клиент Panel и нормализованное сравнение |
| `plugins/filter/node_lan.py` (`node_own_cidrs`, `_lan_dns_errors`, `_parse_net`, `_NO_LAN_V4`) | Валидация DNS и CIDR-ограничения |
| `extensions/molecule/spike-v11/tasks/{fixtures_node,client,c3_attempt}.yml`, `shared/files/xvpn_spike_{dns,blockclass,accesslog,panel}.py` | Фикстуры rebinding/cache-on, клиентский Xray, классификация блока по логу ноды |
| `tests/unit/fake_panel.py` | Фейковый Panel для модульных тестов (нужно добавить users-эндпоинты) |

### Alternatives Considered
| Вместо | Можно | Компромисс |
|--------|-------|------------|
| Отдельный read-only модуль `remnawave_lan_squad_members` | Чтение пользователей внутри `remnawave_config_profile` (как в ROADMAP «опция `lan_squads` модуля профиля») | Внутри профильного модуля нельзя упасть «до изменений» на ранней стадии без рендера профиля, а отчёт и профиль считались бы двумя вызовами. Опция `lan_squads` в профильном модуле остаётся (декларация + enforce). |
| `GET /api/users/stream` (keyset) | `GET /api/users?start&size` (offset) | Offset-пагинация может пропустить/задвоить строки при параллельных созданиях/удалениях; keyset — нет. Оба подтверждены спайком C10. |

**Installation:** ничего не устанавливается.

**Version verification:** новых пакетов нет; версии образов не меняются (D-09 Phase 6).

## Package Legitimacy Audit

Фаза не устанавливает внешних пакетов (`pip`/`npm`/`cargo`/коллекции/образы не добавляются). Аудит не требуется.

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
 group_vars: xvpn_lan_squads            host_vars: xvpn_node_lan_squads_enabled: true
        │                                         │
        └──────────────┬──────────────────────────┘
                       ▼
 playbooks/node.yml
 ┌─ NEW play 0 "Node LAN squads check (read-only)"  [gather_facts, any_errors_fatal, check-safe]
 │    when: state==present and flag
 │    include_role node, tasks_from: lan   ─► roles/node/tasks/lan.yml
 │       1. own CIDRs (node facts)                       ─► xvpn_node_own_cidrs
 │       2. assert: flag XOR xvpn_node_lan_cidrs; map not empty; register=true
 │       3. filter node_lan_squads_errors(...)  ──fail──► STOP (no host changed yet)
 │       4. ip -j route get <first host of each subnet>  ─► warnings (LSQ-07)
 │       5. delegate_to Panel: module remnawave_lan_squad_members
 │            ├ GET /api/internal-squads  (name→uuid; missing ─fail─► STOP)
 │            └ GET /api/users/stream (keyset, size 1000)
 │            ─► squad_users {name:[sorted int ids]}, summary, warnings
 │       6. second call return_report (no_log) ─► file on controller 0600 + stdout summary
 ├─ play "Node preflight"  ─► common, notify, hardening, podman_rootless, edge  (host changes start HERE)
 └─ play "Node host" ─► role node ─► main.yml ─► lan.yml (re-check, fresh members)
                                       └► register.yml
                         template config-profile.json.j2 (squad branch: skeleton, user=[sentinel])
                         module remnawave_config_profile(lan_squads, lan_squad_users)
                              apply_user_lists  ─► enforce_lan_squads ─► normalize() compare
                              ─ equal ─► changed=false (no PATCH, no Xray restart)
                              ─ differ ─► PATCH config-profiles ─► remnawave_node wait_applied
                                                   │
                                                   ▼ Panel pushes config
                                          Xray on node: rules by ruleTag
   client ─VLESS/Reality 443─► Xray: [dns rule] → own BLOCK → xvpn-lan:* (user+ip[+port]) → blocked BLOCK → DIRECT
                                          └► DIRECT-{squad} (UseIP, finalRules [block own, allow cidr(+port)...])
                                              └► default private-range block after finalRules (vless inbound)
 Phase 8 sync (later):  users from Panel ─► lan_rules.lan_user_rules ─► apply_user_lists on STORED profile ─► one PATCH
```

### Recommended Project Structure (файлы)

```
plugins/module_utils/lan_rules.py            NEW  pure stdlib, no ansible imports
plugins/filter/node_lan_squads.py            NEW  filters: node_lan_squads_normalize, node_lan_squads_errors,
                                                   node_lan_squads_blocks, node_lan_route_warnings (thin wrappers)
plugins/filter/node_lan.py                   MOD  expose DNS validation for an envelope (label param), keep old messages
plugins/modules/remnawave_lan_squad_members.py NEW read-only module (check mode native)
plugins/modules/remnawave_config_profile.py  MOD  options lan_squads, lan_squad_users; enforce_lan_squads
roles/node/defaults/main.yml                 MOD  xvpn_lan_squads, xvpn_node_lan_squads_enabled, xvpn_node_lan_report_dir
roles/node/meta/argument_specs.yml           MOD  the three variables (+ migration order text, D-04)
roles/node/vars/main.yml                     MOD  internal derived marker(s) only
roles/node/tasks/lan.yml                     MOD  mode branch; includes lan_squads.yml
roles/node/tasks/lan_squads.yml              NEW  validation, route probe, members, report
roles/node/tasks/main.yml                    MOD  mutual exclusion assert in "validate the inputs" block
roles/node/tasks/register.yml                MOD  fresh members + pass lan_squads/lan_squad_users to the profile module
roles/node/templates/config-profile.json.j2  MOD  squad branch (old branches byte-identical)
playbooks/node.yml                           MOD  new first play (LAN squads check)
scripts/lan_squads/{render.yml,run.sh}       NEW  render goldens (no podman) ; hooked into scripts/check.sh
scripts/selfsteal/profile-cidrs.golden.json  NEW  rendered BEFORE editing the template (Wave 0)
scripts/check_no_log.py                      MOD  add xvpn_node_lan_members to SENSITIVE
tests/unit/test_lan_rules.py, test_node_lan_squads.py, test_lan_squad_members.py   NEW
tests/unit/test_config_profile.py, fake_panel.py                                    MOD
extensions/molecule/squads-vm/{molecule,prepare,converge,verify}.yml + tasks/        NEW (see Validation Architecture)
.github/workflows/molecule-squads-vm.yml     NEW
docs/variables.md                            REGEN (scripts/gen_variables.py)
examples/inventory/group_vars/all/main.yml, host_vars/node1.yml  MOD commented examples only
```

### Форма профиля (проверена спайком; порты — новое)

Пример для карты из D-05 + LAN-DNS нет. `own` — own-адреса ноды. Порядок правил и состав outbound'ов взяты из `build_profile.yml` спайка: DIRECT = форма no-LAN ветки, `DIRECT-{tag}` = `UseIP` + `finalRules [block own, allow ...]`. [VERIFIED: extensions/molecule/spike-v11/tasks/build_profile.yml:86-87, строка `'outbound': {'tag': 'DIRECT-' ~ s.name, 'protocol': 'freedom', 'settings': {'domainStrategy': 'UseIP',` и `'finalRules': [{'action': 'block', 'ip': xvpn_spike_bp_own}, {'action': 'allow', 'ip': s.cidrs}]}}`]

```jsonc
"outbounds": [
  {"tag": "DIRECT", "protocol": "freedom", "settings": {"finalRules": [{"action": "block", "ip": OWN}]}},   // как no-LAN ветка, без UseIP
  // DNS-DIRECT — только при xvpn_node_lan_dns, как в v1.0
  {"tag": "DIRECT-lan-dev", "protocol": "freedom", "settings": {"domainStrategy": "UseIP", "finalRules": [
      {"action": "block", "ip": OWN},
      {"action": "allow", "ip": ["10.2.0.0/16"]}]}},
  {"tag": "DIRECT-lan-hq", "protocol": "freedom", "settings": {"domainStrategy": "UseIP", "finalRules": [
      {"action": "block", "ip": OWN},
      {"action": "allow", "ip": ["10.1.0.0/16"]},
      {"action": "allow", "ip": ["10.9.0.0/24"], "port": "22,443,3389"}]}},
  {"tag": "BLOCK", "protocol": "blackhole"}
],
"routing": {"domainStrategy": "IPIfNonMatch", "rules": [
  // {"type":"field","inboundTag":["xvpn-dns"],"outboundTag":"DNS-DIRECT"}   только при LAN-DNS
  {"type": "field", "ip": OWN, "outboundTag": "BLOCK"},
  {"type": "field", "ruleTag": "xvpn-lan:lan-dev",  "user": ["xvpn:noone"], "ip": ["10.2.0.0/16"], "outboundTag": "DIRECT-lan-dev"},
  {"type": "field", "ruleTag": "xvpn-lan:lan-hq",   "user": ["xvpn:noone"], "ip": ["10.1.0.0/16"], "outboundTag": "DIRECT-lan-hq"},
  {"type": "field", "ruleTag": "xvpn-lan:lan-hq#2", "user": ["xvpn:noone"], "ip": ["10.9.0.0/24"], "port": "22,443,3389", "outboundTag": "DIRECT-lan-hq"},
  {"type": "field", "ip": BLOCKED, "outboundTag": "BLOCK"}
]}
```

В шаблоне `user` всегда `["xvpn:noone"]` (скелет); реальные id внедряет модуль через `apply_user_lists`. Это единственный источник правды формы: `lan_rules.build_squad_blocks(squads, own)` строит и скелет для шаблона, и ожидаемое значение для enforce.

**Схема тегов (обязательна, не опциональна).** Xray отвергает дубль ruleTag при загрузке: [VERIFIED: Xray v26.11.9 app/router/router.go:135-136] `if rr.RuleTag != "" && existTags[rr.RuleTag] {` / `return errors.New("duplicate ruleTag ", rr.RuleTag)`. Следствие: правила squad'а группируются по нормализованному `ports`; группа с пустыми ports (все порты) идёт первой, остальные по возрастанию строки ports; первая группа получает `xvpn-lan:{tag}`, k-я (k>=2) получает `xvpn-lan:{tag}#{k}`. Панельный regex имени squad'а `[A-Za-z0-9_\s-]{2,30}` не содержит `#`, поэтому разбор `tag.split('#')[0]` однозначен [VERIFIED: remnawave/backend 3.4.11 libs/contract/commands/internal-squads/create-internal-squad.command.ts: `.min(2)`, `.max(30)`, `.regex(/^[A-Za-z0-9_\s-]+$/`]. Имя squad'а допускает пробел: `squad_tag(name)` заменяет пробел на `_` и обязан отклонять коллизию (`"a b"` и `"a_b"`), это единственное место санитизации; Phase 8 не восстанавливает имя из тега, а вычисляет тег от имени.

**Семантика Xray, на которую опирается форма** [VERIFIED: Xray v26.11.9 proxy/freedom/freedom.go]:
- `buildFinalRule`: `if len(config.Networks) == 0 { rule.network = allNetworks` — без `network` правило покрывает TCP и UDP (D-06 выполняется отсутствием поля, `network` в профиль не пишем).
- `matchPort`: `if len(r.port) == 0 { return true }` — без `port` совпадает любой порт; порядок `Apply`: network, port, ip.
- `getDefaultFinalRule`: для inbound `"vless"` возвращает `defaultBlockPrivateRule`, и `matchFinalRule` применяет его **после** явных `finalRules`. Значит приватный адрес, не попавший ни в один `allow` (нужная подсеть, но другой порт), блокируется по умолчанию; fail-closed не зависит от нашей отдельной блок-записи.
- Пересечение подсетей разных squad'ов безопасно для маршрутизации: правило срабатывает только при совпадении `user`+`ip`+`port`, и его outbound разрешает ровно эту пару. Побочный эффект (документируется): пользователь в squad'ах A и B, чьё имя при rebinding переключается из подсети A в подсеть только-B, блокируется `finalRules` A — fail-closed [CITED: .planning/research/SUMMARY.md C3].

### Pattern 1: Чистая библиотека `lan_rules.py` (LSQ-06)

**What:** модуль без `ansible`-импортов (как требует ARCHITECTURE §3), заголовок как у остальных `module_utils` (`from __future__`, `__metaclass__`). Контракт (имена ориентировочные, но набор функций обязателен):

```python
SENTINEL = "xvpn:noone"          # C4
RULE_TAG_PREFIX = "xvpn-lan:"    # C3
OUTBOUND_PREFIX = "DIRECT-"

def squad_tag(name) -> str                       # space -> "_" ; ValueError on empty
def normalize_ports(value) -> str                # "" == all ports; "22,443,3389"; merged, sorted, ValueError on bad
def normalize_squads(raw_map) -> list            # [{name, tag, entries:[{cidr, ports}]}] sorted by name; str entry -> ports ""
def entry_groups(squad) -> list                  # [{ports, cidrs}] "" first, then by ports string
def build_squad_blocks(squads, own) -> dict      # {"outbounds": [...], "rules": [...]} skeleton, user=[SENTINEL]
def xray_client_key(user) -> str                 # str(user["id"])  (C1)
def lan_user_rules(users, squad_uuids) -> dict   # {name: ["12","40",...]}  ALL statuses (D-08), numeric sort, no dups
def apply_user_lists(config, lists) -> config    # replace `user` by ruleTag; empty list -> [SENTINEL]; never []
def invariant_problems(config) -> list           # rules to DIRECT-*: user non-empty, == [SENTINEL] or sorted numeric strings,
                                                 # ruleTags unique, no undeclared DIRECT-*; used by module enforce AND tests
def declaration_problems(squads, blocked, own) -> list   # messages start with "xvpn_lan_squads."
def declaration_warnings(squads) -> list         # cross-squad overlaps
def effective_access(users, squads, squad_uuids, node_squads) -> dict   # report (LSQ-08)
```

**Пороги/правила:**
- Сортировка `sorted(ids, key=int)` и затем `str()`: числовая, не лексикографическая (`"9" < "10"`); дубли убираются. Эта сортировка живёт только здесь: Phase 8 вендорит файл и не пересчитывает порядок.
- Совпадение членства идёт по **uuid squad'а** (имя → uuid из `GET /api/internal-squads`, пользователь несёт `activeInternalSquads: [{uuid, name}]`) [VERIFIED: backend 3.4.11 libs/contract/models/extended-users.schema.ts: `activeInternalSquads: z.array(BaseInternalSquadSchema)`, base-internal-squad.schema.ts: `uuid: z.uuid(), name: z.string()`; users.schema.ts: `id: z.number()`].
- Статус пользователя в расчёт списков **не входит** (D-08); он попадает только в отчёт.

### Pattern 2: Модуль `remnawave_lan_squad_members` (read-only)

Параметры: общий `common_argument_spec()`; `lan_squads` (нормализованный список), `node_squads` (имена squad'ов, дающих доступ к ноде), `node_name`, `return_report` (bool, по умолчанию false). `supports_check_mode=True`, `changed` всегда false, в check-режиме работает как есть (чистое чтение).
Возвращает: `squad_users` (имя → отсортированные id-строки), `summary` (по squad'у: подсети/порты, число членов, пустой ли, число членов без доступа к ноде), `warnings` (дублируются `module.warn`), при `return_report` ещё `report`.
Падает (`fail_json`, сообщение называет переменную): squad из карты отсутствует в Panel (`xvpn_lan_squads: squad 'x' does not exist in the Panel; create it in the Panel first, the role never creates LAN squads`), нарушен контракт (пользователь без числового `id`, нет `activeInternalSquads`), `hasMore` без `nextCursor`, защита от зацикливания пагинации.
Чтение: `GET /api/users/stream?size=1000`, цикл по `nextCursor`/`hasMore`; ответ `{users, nextCursor: string|null, hasMore}`, `size` 1..1000 [VERIFIED: backend 3.4.11 libs/contract/commands/users/get-users-stream.command.ts: `.min(1)`, `.max(1000)`, `nextCursor: z.string().nullable()`, `hasMore: z.boolean()`]. Дедуп по `id`.
Предупреждения: пустой squad; **все** squad'ы пусты (D-04, текст «на ноде X LAN не доступен никому»); члены LAN-squad'а без доступа к ноде; пересечение подсетей разных squad'ов; число уникальных членов > 1000 (потолок D-11, `Ceiling 1000 (D-11): proven` в FINDINGS); расхождение вычисленного числа членов с `info.membersCount` из `GET /api/internal-squads` (только warning, путь поля — [ASSUMED], см. A1).

### Pattern 3: Опции профильного модуля

В `remnawave_config_profile` добавляются:
- `lan_squads` — `list` of `dict` `{name, entries: [{cidr, ports}]}` (нормализованная форма; роль приводит D-05 к ней фильтром `node_lan_squads_normalize`).
- `lan_squad_users` — `dict` имя → список id (int/str), результат `remnawave_lan_squad_members.squad_users`.
- Взаимоисключающе с `required_lan_cidrs` (`mutually_exclusive` **и** явный `fail_json`: `required_lan_cidrs` по умолчанию `[]`, не `None`).
Порядок в `main()`: после `enforce`-подготовки и **до** `inject_keys` вызвать `lan_rules.apply_user_lists(desired, lists)`, затем `enforce_lan_squads`. Затем существующее сравнение `normalize(stored_config) == normalize(desired)` обеспечивает `changed=0` и отсутствие PATCH.

`enforce_lan_squads(module, desired, own, squads, lists, dns_present, block_tag, direct_tag)` проверяет (все сообщения через `_fail_override`, называют переменную):
1. Первое клиентское правило — own BLOCK (существующий `enforce_own_and_lan(..., lan=())`, он делает ранний `return` при пустом `lan`; его вызов остаётся).
2. Между own BLOCK и blocked-BLOCK **ровно** правила из `build_squad_blocks(...)['rules']` в этом порядке (по ruleTag, ключи правила ровно `{type, ruleTag, user, ip, [port], outboundTag}`), blocked-BLOCK после них.
3. `lan_rules.invariant_problems(desired)` пуст (непустой `user`, `[SENTINEL]` либо отсортированные числовые строки, без дублей ruleTag, ни одного неизвестного `DIRECT-*` outbound и ни одного правила `xvpn-lan:*` вне декларации).
4. Каждый `DIRECT-{tag}` — freedom, `domainStrategy` начинается с `UseIP`/`ForceIP`, `finalRules` **равны** ожидаемым (`block own` первым, затем `allow` группы подсетей с `port` при необходимости).
5. Plain `DIRECT`: `finalRules` ровно `[block own]`, без `allow` и без LAN (иначе возвращается дыра IN-01).
6. DNS: `enforce_dns(...)` как в v1.0 (D-03); при пустом `lan_squads`+пустом DNS — `enforce_no_dns_path`.
7. Размер: warning при профиле >1000 уникальных id (не ошибка).

### Pattern 4: Роль и play — «до изменений»

`playbooks/node.yml` сейчас: play «Node preflight (read-only)» → play «Node host» с ролями `common, notify, hardening, podman_rootless, edge, node` [VERIFIED: playbooks/node.yml, роль `xvpn.remnawave.node` последняя]. Все проверки v1.0 внутри `roles/node/tasks/main.yml` и `lan.yml` поэтому выполняются **после** изменений предыдущих ролей. Для критериев 1 и 4 («до любых изменений», «отклоняется до изменений») нужен новый **первый** play:

```yaml
- name: Node LAN squads check (read-only)
  hosts: "{{ xvpn_node_hosts_group | default('remnawave_nodes') }}"
  become: true
  gather_facts: true
  any_errors_fatal: true
  tags: [always]            # --tags/--check не должны его пропускать
  tasks:
    - name: LAN squads check | run the read-only checks of the node role
      ansible.builtin.include_role:
        name: xvpn.remnawave.node
        tasks_from: lan
      when:
        - xvpn_node_state | default('present') == 'present'
        - (xvpn_node_lan_squads_enabled | default(false) | bool) or (xvpn_node_lan_cidrs | default([]) | length > 0)
```
Точное условие/тег — на усмотрение планировщика, но смысл обязателен: mutual-exclusion должен срабатывать и тогда, когда флаг выключен, а `xvpn_node_lan_cidrs` задан? Нет: исключение касается только «флаг + непустой cidrs». Старые inventory без флага проходят play без каких-либо действий (`changed=0`, LSQ-05). Роль по-прежнему делает те же проверки в `register.yml` (его вызывает `side_effect.yml` напрямую, как v1.0 делает для `lan.yml`) и в `main.yml`; повтор дешёвый (чтение).

Паттерн `tasks_from: lan` без записи в `argument_specs` — как `expose_defaults` [VERIFIED: scripts/check.sh: `expose_defaults must stay without an argument_specs entry`; `include_role validates the entry point named in tasks_from`]; поэтому типы/обязательность флага в этом входе проверяются явными `assert`.

### Pattern 5: Отчёт (LSQ-08, D-10, D-11)

Две задачи вместо одной, чтобы сообщения об ошибках оставались видимыми:
1. `remnawave_lan_squad_members` **без** `return_report` — без `no_log`; падает видимо; результат `squad_users`/`summary`/`warnings` печатается сводкой.
2. Тот же модуль с `return_report: true` под `no_log: true` (ошибки здесь уже исключены шагом 1), затем `ansible.builtin.copy` на контроллер (`delegate_to: localhost`, `become: false`, `check_mode: false`, `diff: false`, `no_log: true`, `changed_when: false`, `mode: "0600"`, каталог `0700`).
Файл: JSON с сортированными ключами, без метки времени (иначе лишний шум), по одному на ноду: `<xvpn_node_lan_report_dir>/<inventory_hostname>.json`. Содержимое: `node`, `squads[]` (подсети/порты, число членов), `users[]` (только члены хотя бы одного LAN-squad'а: `id`, `username`, `status`, `squads`, `access[]` = объединение `{cidr, ports}` по squad'ам пользователя, `node_access`), `users_without_lan` (число), `warnings[]`. Дефолт каталога — Claude's Discretion; ~~рекомендация `$PWD/xvpn-lan-report`~~ — по решению пользователя (2026-12-10) дефолт `~/.cache/xvpn/lan-report` на контроллере (вне любого checkout; не `playbook_dir`, который при запуске из установленной коллекции указывает внутрь `ansible_collections`). Имя переменной по конвенции: `xvpn_node_lan_report_dir`.
`scripts/check_no_log.py` — добавить `\bxvpn_node_lan_members\b` (и имя факта с отчётом) в `SENSITIVE`, чтобы статический гард требовал `no_log` на задачах, трогающих полный список.

### Pattern 6: Предупреждение о маршруте (LSQ-07)

На node-хосте, read-only (`check_mode: false`, `changed_when: false`): для первого хоста (`network_address + 1`) каждой подсети `ip -j route get <addr>`, плюс один раз `ip -j route show default`. Предупреждение, если `rc != 0` («network unreachable») **или** у маршрута есть `gateway`, равный шлюзу одного из default-маршрутов (подсеть достигается через шлюз по умолчанию — типичная ошибка «нода не в этой LAN»). Подсеть на линке (нет `gateway`) или через другой маршрутизатор предупреждения не даёт. Результат складывается в список `xvpn_node_lan_warnings`; печатается строками `WARNING: ...` через `ansible.builtin.debug` (конвенция v1.0 использует `NOTICE:` в debug) и доступен тесту как факт. Формат JSON-вывода `iproute2` [ASSUMED], см. A2.

### Anti-Patterns to Avoid
- **`user: []` где-либо** (fail-open, [VERIFIED: 06-FINDINGS.md C3/C4: `asserts.empty_user_fails_open: true`]). Никогда не опускать правило пустого squad'а и не оставлять пустой список — только sentinel.
- **Единое `allow` объединение в plain `DIRECT`** — регресс IN-01 (rebinding), см. SUMMARY C3.
- **Сортировать `user` в Jinja или лексикографически** — расхождение порядка между playbook и sync приведёт к рестарту (C7: `permutation_restarts: true`).
- **Ключ username в `user`** (C1: Xray видит только id).
- **Включать в список только ACTIVE** — рестарт на каждый disable/expire (D-08).
- **Оставлять валидацию только в роли** — после `edge`/`hardening` изменения уже сделаны (критерий 1 не выполнен).
- **Писать username-отчёт в stdout/лог CI** (D-10).
- **Менять текст рендера старых веток** — byte-for-byte требование LSQ-05.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Разбор/сравнение CIDR | свой парсер | `ipaddress` (как `_parse_net`, `subnet_of`, `overlaps`, `collapse_addresses`) | Уже так в `node_lan.py` |
| Нормализованный diff профиля | своё сравнение | `normalize()` из `module_utils/remnawave.py` + `apply_panel_mutations()` | Панель мутирует конфиг; существующий механизм уже даёт `changed=0` |
| Клиент Panel, токен, версия | свой HTTP | `RemnawaveClient` | `http`-только-loopback и редакция ошибок уже решены |
| Валидация LAN-DNS | вторая копия | `_lan_dns_errors` из `node_lan.py` (параметризовать подпись переменной) | Один набор правил DNS для обоих режимов (D-03) |
| Классификация блока в e2e | curl rc | `xvpn_spike_blockclass.py` + `c3_attempt.yml` | Спайк уже решил флейк через лог ноды |
| Клиентский Xray, пользователи | свой | `shared/files/xvpn_spike_panel.py` (`create-users`, `call`), `spike-v11/tasks/client.yml` | Готово и проверено на VM |
| Пагинация пользователей | offset-цикл | keyset `users/stream` | Устойчива к параллельным изменениям |

**Key insight:** вся новая логика — «чистые функции + тонкая интеграция»: схема тегов, порт-грамматика, сортировка и sentinel живут в одном файле, а модуль/роль/sync только вызывают её. Любая копия правила в двух местах рано или поздно разойдётся и даст либо рестарт, либо дыру.

## Runtime State Inventory

Фаза не rename/refactor/migration в смысле инфраструктуры (новые идентификаторы добавляются, старые не переименовываются). Миграция режима `xvpn_node_lan_cidrs` → squads — действие оператора, но состояние стоит учесть:

| Category | Items Found | Action Required |
|----------|-------------|-----------------|
| Stored data | Профиль ноды в Panel (Postgres): первый прогон в режиме squads PATCH'ит его целиком (смена структуры), Xray на ноде рестартует один раз | Документировать (argument_specs): сначала членство в Panel, потом флаг, сначала `--check` (D-04) |
| Live service config | Членство пользователей в LAN-squad'ах живёт в Panel UI/БД, а не в git | Playbook не создаёт и не меняет squad'ы; только читает |
| OS-registered state | None — verified: роль не регистрирует ничего ОС-уровня для этого режима | — |
| Secrets/env vars | None — токен Panel остаётся на Panel-хосте, новые секреты не вводятся | — |
| Build artifacts | None — новых артефактов сборки нет | — |

## Common Pitfalls

### Pitfall 1: Дубль ruleTag валит Xray при старте (нода выпадает)
**What goes wrong:** squad с подсетями на разных портах рендерится двумя правилами с одним `xvpn-lan:{squad}`; Xray не стартует (`duplicate ruleTag`), Panel видит ноду отключённой.
**Why:** `router.go` проверяет `existTags` при построении правил.
**How to avoid:** схема `#k`; юнит-тест `rule_tags_unique`; enforce в модуле; e2e-проверка round-trip тегов через GET профиля.
**Warning signs:** нода `isConnected=false` после PATCH, в логе Xray `duplicate ruleTag`.

### Pitfall 2: Проверка «до изменений» стоит слишком поздно
**What goes wrong:** ошибка в `xvpn_lan_squads` обнаруживается в роли `node` после того, как `common`/`hardening`/`edge` уже что-то поменяли; критерий 1 не выполнен, а e2e «reject before changes» не может это поймать, если проверяет только факт падения.
**How to avoid:** новый первый play; e2e-кейс проверяет, что до падения не изменилось ничего (например, не появился `rw-node` user/файлы edge, либо проверка по `changed`-счётчику предыдущих plays — планировщик выбирает).

### Pitfall 3: Вывод старых веток шаблона изменился (молча)
**What goes wrong:** добавление `{% if squads %}` с неосторожным управлением пробелами меняет текст рендера no-LAN/cidrs; JSON семантически тот же, но golden-сравнение текста падает, и (если сравнение в Panel нормализованное) можно не заметить дрейфа.
**How to avoid:** **Wave 0:** снять golden cidrs-профиля с текущего шаблона *до* правок (no-LAN golden уже есть: `scripts/selfsteal/profile-nolan.golden.json`, сравнение в `scripts/selfsteal/render.yml:102-108`); сравнение golden — по тексту до `from_json`, плюс по JSON. Новые ветки оборачивать `{%- if ... -%}` без вывода в старых путях.

### Pitfall 4: `lan.yml` v1.0 несовместим с режимом squads
**What goes wrong:** `node_lan_errors(xvpn_node_lan_cidrs=[], lan_dns≠[])` даёт «xvpn_node_lan_dns is set but xvpn_node_lan_cidrs is empty»; сообщения про overlap называют `xvpn_node_lan_cidrs` вместо `xvpn_lan_squads`; шаблон считает `dnson = lan and (dns)` и без `lan` не рисует DNS.
**How to avoid:** в режиме squads: валидация CIDR — `node_lan_squads_errors` (сообщения называют `xvpn_lan_squads.<squad>`); DNS — общий код на **объединении** подсетей (`collapse_addresses`), с параметром подписи (`label`), старые тексты по умолчанию неизменны (в `tests/unit/test_node_lan.py` есть проверки текстов); в шаблоне `dnson = (lan or squads) and dns`.

### Pitfall 5: Рестарты без причины
**What goes wrong:** нестабильный порядок (`dict`-порядок карты, сортировка строк) → перестановка → перезапуск Xray на каждом прогоне.
**How to avoid:** squad'ы сортируются по имени, группы портов по правилу выше, id — числово; тест «повторный `apply_user_lists` идемпотентен» и «перестановка входа не меняет выход»; e2e: второй converge `changed=0` и счётчик рестартов Xray (по логу ноды) не растёт.

### Pitfall 6: Disabled/expired пользователи
**What goes wrong:** фильтр по `status` в `lan_user_rules` (кажется «логичным») даёт рестарт при каждом disable (D-08 нарушен).
**How to avoid:** функция не принимает `status`; mutation-тест (мутант фильтрует ACTIVE) должен ловиться тестом «disable не меняет списки».

### Pitfall 7: Утечка списка пользователей
**What goes wrong:** результат модуля с `report` печатается callback'ом при `-v`; полный список в CI-логе.
**How to avoid:** `return_report` только в задаче с `no_log: true`; файл 0600/0700; сводка в stdout без username.

### Pitfall 8: `ip route get` не падает без маршрута
**What goes wrong:** при наличии default-маршрута `ip route get 10.99.0.1` успешен (уходит через шлюз) — проверка «rc != 0» ничего не ловит.
**How to avoid:** сравнивать `gateway` с default-шлюзами (Pattern 6). В e2e использовать подсеть без маршрута и проверять, что предупреждение есть, а для подсетей на veth-линке — что его нет.

### Pitfall 9: Порты в правилах не проверены спайком
**What goes wrong:** спайк мерил только подсети. Форма `port` как списка/диапазона в routing-правиле и в `finalRules` [ASSUMED] для 26.11.9 (для одного порта форма `"port": "53"` в `finalRules` уже поставляется в v1.0 [VERIFIED: roles/node/templates/config-profile.json.j2, строка `{"action": "allow", "network": "tcp,udp", "port": "53", "ip": {{ dnsset | to_json }}}`]).
**How to avoid:** отдельные порт-клетки в e2e: разрешённый порт — позитив, другой порт той же подсети — негатив (и по маркеру, и по логу), диапазон; ограничить грамматику до того, что Xray документирует (`N`, `N-M`, список через запятую), отклонять всё остальное на валидации.

### Pitfall 10: `module.params` эхо
**What goes wrong:** `lan_squad_users` содержит id пользователей и попадает в `invocation` результата.
**How to avoid:** id не секрет, но для тонкости можно `no_log`-подобно не эхом; минимально — не добавлять `username` в параметры модуля вообще (только id).

### Pitfall 11: Рассинхрон между preflight-чтением и записью профиля
**What goes wrong:** членство поменялось между первым play и `register.yml`.
**How to avoid:** `register.yml` перечитывает членство непосредственно перед профилем (повторный `remnawave_lan_squad_members`); отчёт описывает состояние на момент первого play (документировать); следующий прогон (или sync) подхватит.

## Code Examples

### Валидация CIDR и сообщения (на основе v1.0)
```python
# Source: plugins/filter/node_lan.py (_lan_cidr_errors) — тот же набор правил, другие подписи переменной.
# Для squads: "xvpn_lan_squads.<squad>: <cidr> is not a network CIDR", "... is not inside a private or reserved range
# of xvpn_node_blocked_cidrs", "... overlaps the loopback range ...", "... overlaps an own address of the node",
# "duplicate entry" ВНУТРИ одного squad'а — error; пересечение между squad'ами — только declaration_warnings().
```
Правило пересечения с own: `net.overlaps(own_net)` для каждого own-адреса той же версии (D-07); v1.0 проверяет own только для DNS-серверов, для CIDR own-пересечение — новая проверка этой фазы (LSQ-01).

### Грамматика портов (рекомендация планировщику, D-06)
```python
# value: int | str | None. "" / None == all ports (key omitted in the profile).
# token := N | N-M ; list := token ("," token)* ; whitespace around tokens allowed ; 1 <= N <= M <= 65535.
# Normalize: merge overlapping/adjacent ranges, sort ascending, join with ",", ranges as "N-M".
# Reject: empty tokens ("22,,80"), 0, >65535, reversed ranges, non-digits ("http", "tag:x", "any"), booleans.
# The same normalized string goes to routing rule "port" and to the finalRules allow entry "port".
```

### Внедрение списков (источник истины для sync)
```python
def apply_user_lists(config, lists):
    for rule in config["routing"]["rules"]:
        tag = rule.get("ruleTag") or ""
        if not tag.startswith(RULE_TAG_PREFIX):
            continue
        squad_tag_ = tag[len(RULE_TAG_PREFIX):].split("#", 1)[0]
        ids = lists.get(squad_tag_) or []
        rule["user"] = sorted({str(int(i)) for i in ids}, key=int) or [SENTINEL]   # never []
    return config
```
(Иллюстрация формы; планировщик/исполнитель пишет окончательную версию с тестами.)

### Минимальный mutation-набор (LSQ-03/06)
```python
MUTANTS = {
    "empty_user_for_empty_squad": lambda ids: [str(i) for i in ids],        # forgets the sentinel
    "lexicographic_sort":         lambda ids: sorted(str(i) for i in ids) or [SENTINEL],
    "unsorted":                   lambda ids: [str(i) for i in ids] or [SENTINEL],
    "only_active_users":          ...,                                       # filters status
}
# Тест: для каждого мутанта `invariant_problems(config_built_with_mutant)` или тест устойчивости порядка
# обязан сообщить проблему; на настоящей реализации — пусто. Тест падает, если мутант «проходит».
```

## State of the Art

| Старый подход | Текущий | Когда | Влияние |
|---------------|---------|-------|---------|
| v1.0: общий `DIRECT` с `allow` по `xvpn_node_lan_cidrs` для всех клиентов | v1.1: `DIRECT-{squad}` + правила `user`+`ip`(+`port`) | Phase 6 (спайк) | Rebinding-защита per squad; список `user` — единственное, что меняется с членством |
| Валидация LAN в роли `node` | Первый read-only play + повтор в роли | Phase 7 | Критерий «до изменений» |

**Deprecated/outdated:**
- Рекомендация ARCHITECTURE.md про `xvpn_node_lan_squads` (список squad'ов на ноде) и «единый DIRECT с union allow» заменена решениями D-01/D-02 и SUMMARY C3.
- Sentinel `"xvpn-noone"` в ARCHITECTURE.md заменён `xvpn:noone` (C4, подтверждён спайком).
- PITFALLS 15 «`xvpn_node_lan_allow_empty` + отказ при пустых членах» заменён D-04 (warning, не fail).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `GET /api/internal-squads` отдаёт `info.membersCount` (путь поля) для сверки числа членов | Pattern 2 | Сверка ничего не делает; предусмотрена как warning, не как fail |
| A2 | `ip -j route get X` на EL10 отдаёт объект с ключами `dst`, `gateway` (если есть), `dev`; `ip -j route show default` — список с `gateway`, `dev` | Pattern 6 | Warning-логика маршрута неверна; ловится e2e-клетками «нет маршрута / на линке» |
| A3 | Routing-правило Xray 26.11.9 принимает `"port": "22,443,3389"` строкой вместе с `user`+`ip` и маршрутизирует по ней | Форма профиля | Порт-ограничение не работает или нода не стартует; ловится порт-клетками e2e (позитив/негатив/диапазон) |
| A4 | `finalRules.allow` с `port` списком/диапазоном работает (в v1.0 проверена одиночная `"53"`) | Форма профиля | Пары «подсеть:порт» шире/уже декларации; ловится теми же клетками и enforce-тестом на форму |
| A5 | Panel хранит и возвращает `ruleTag` с `#` и `_` без изменений (спайк проверил round-trip тега формы `xvpn-lan:{squad}`) | Схема тегов | Постоянный PATCH на каждом прогоне (`changed` ≠ 0); ловится `idempotence` и проверкой read-back |
| A6 | ~~Дефолт каталога отчёта `$PWD/xvpn-lan-report` приемлем для оператора~~ RESOLVED: дефолт `~/.cache/xvpn/lan-report` (решение пользователя 2026-12-10) | Pattern 5 | Файл с username в рабочем дереве публичного репозитория; закрыто дефолтом вне checkout |
| A7 | RESOLVED (решение пользователя 2026-12-10): alma10 на push в main, три ОС ночью и по dispatch, фаза закрывается прогоном на трёх ОС | Validation Architecture | Дыра платформенного покрытия; закрыто решением |

## Open Questions (RESOLVED)

1. **Где именно хранить факт «проверено» между play'ями?**
   - Known: `set_fact` живёт на хосте в рамках одного запуска playbook; роль выполнит проверку повторно (дёшево).
   - Unclear: нужен ли guard, чтобы warnings не печатались дважды.
   - Recommendation: не добавлять guard; дубль warning'ов приемлем и безопаснее (register.yml вызывается и напрямую).
   - **RESOLVED (решение планировщика, 07-05/07-10, пересмотрено после review Round 1):** guard ДОБАВЛЯЕТСЯ: локальные assert'ы `lan.yml` повторяются при каждом include (дёшево, без сети), а чтение членства из Panel, проба маршрутов и печать WARNING (их добавляет 07-10) обёрнуты в один block с условием `xvpn_node_lan_squad_users is not defined` (факты живут между play'ями одного запуска), поэтому чтение и строки WARNING выполняются ровно один раз на ноду за запуск, без дублей (07-05, раздел «Decisions taken in this plan»; 07-10).
2. **Нужно ли реальное `port`-ограничение для UDP отдельно?**
   - Known: D-06 — TCP и UDP сразу, `network` не пишем.
   - Recommendation: e2e проверяет только TCP-порты (LAN-хост слушает HTTP); UDP покрыт семантикой Xray (`allNetworks`), отдельный UDP-тест в этой фазе не требуется.
   - **RESOLVED (решение планировщика, пересмотрено по plan-check 2026-12-10; UDP вынесен из 07-08 в отдельный план 07-14):** поле `network` не пишется (D-06), но UDP проверяется на стенде так же, как TCP: UDP-хелпер с маркером на LAN-хостах, опция UDP у клиента, позитивы на объявленном порту и диапазоне, негативы на необъявленном порту, в чужой подсети, для не-участника и для необъявленной подсети (07-14, Task 1 и Task 2; 07-08 покрывает только TCP).
3. **Разрыв клиентского потока при большом списке `user` (unverified в Phase 6).**
   - Recommendation: опциональный необязательный шаг e2e (синтетический список ~1000 id через модуль, замер `gap`), не блокирующий gate; запись результата в SUMMARY фазы. Требует решения пользователя о бюджете VM-времени.
   - **RESOLVED (решение пользователя 2026-12-10):** замер ~1000 участников (разрыв потока и лимит тела PATCH) выполняется в КАЖДОМ прогоне `squads-vm` как обязательная часть verify, с порогом разрыва 10 с (07-09).
4. **Дефолт каталога отчёта (A6).**
   - **RESOLVED (решение пользователя 2026-12-10):** `xvpn_node_lan_report_dir` по умолчанию `~/.cache/xvpn/lan-report` на контроллере (вне любого checkout), каталог 0700, файлы 0600; `$PWD/xvpn-lan-report` не используется (07-05, 07-06).
5. **Объём ОС для e2e (A7).**
   - **RESOLVED (решение пользователя 2026-12-10):** alma10 на каждый push в main (path-фильтр), alma10 + rocky10 + oracle10 ночью и по dispatch; фаза закрывается прогоном на всех трёх ОС (07-07 workflow, 07-09 финальный прогон).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| `ansible-playbook`, `ansible-lint` | check.sh, рендер-golden | ✓ | `/usr/local/bin/ansible-playbook`, интерпретатор `/opt/uv-tools/ansible-core/bin/python` | — |
| Системный `python3` | юнит-тесты | ✓ 3.14.4, но **без** `ansible` → модульные тесты падают (137 errors) | — | Запускать через интерпретатор ansible: `PYTHONPATH=/workspaces/xvpn/.ansible/collections /opt/uv-tools/ansible-core/bin/python -m unittest ...` (так делает `scripts/check.sh`); 68 тестов `test_node_lan`+`test_internal_squad` проходят этим способом |
| `/dev/kvm`, libvirt, Vagrant | VM-тир e2e (`squads-vm`) | ✗ в devcontainer | — | Выполнять только в GitHub Actions `ubuntu-24.04` (как `molecule-node-vm.yml`); локально — юнит/render-golden/lint |
| `molecule`, `yamllint` | `molecule syntax`, `yamllint -s .` | ✗ в devcontainer (`command -v molecule yamllint` пусто) | — | CI |
| Panel 3.4.11 / node 3.4.6 / Pebble | e2e | В CI через стенд node-vm | пины v1.0 | — |

**Missing dependencies with no fallback:** KVM для локального прогона e2e (CI закрывает).
**Missing dependencies with fallback:** `molecule`/`yamllint` локально — CI.

## Validation Architecture

> `workflow.nyquist_validation` в `.planning/config.json` равен `false`; раздел включён по прямому требованию оркестратора.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | `unittest` (stdlib) для модулей/фильтров/`lan_rules`; Molecule + vagrant-libvirt для e2e; `ansible-playbook` render для golden |
| Config file | нет (`scripts/check.sh` вызывает `unittest discover -s tests/unit -t .`) |
| Quick run command | `PYTHONPATH=/workspaces/xvpn/.ansible/collections /opt/uv-tools/ansible-core/bin/python -m unittest tests.unit.test_lan_rules tests.unit.test_node_lan_squads -q` |
| Full suite command | `bash scripts/check.sh` (lint + variables + render-golden + unit) |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| LSQ-01 | CIDR/порт/own/blocked/DNS/коллизия тегов → ошибка с именем переменной | unit | `... -m unittest tests.unit.test_node_lan_squads` | ❌ Wave 0 |
| LSQ-01 | squad отсутствует в Panel → fail | unit (fake Panel) | `... tests.unit.test_lan_squad_members` | ❌ Wave 0 |
| LSQ-01/05 | ошибка до изменений (новый play падает, предыдущие роли не запускались) | e2e (negative converge) | `molecule` scenario `squads-vm`, стадия negative | ❌ Wave 0 |
| LSQ-02 | мульти-членство = объединение; порты | unit (`lan_user_rules`, `effective_access`) + e2e матрица | `... tests.unit.test_lan_rules`; e2e | ❌ Wave 0 |
| LSQ-03 | sentinel вместо `user: []`; mutation-набор | unit | `... tests.unit.test_lan_rules` | ❌ Wave 0 |
| LSQ-03 | модуль отклоняет `user: []` | unit | `... tests.unit.test_config_profile` | ✅ файл есть, кейсы Wave 0 |
| LSQ-04 | rebinding в чужую подсеть/на own, cache-on нога | e2e | матрица `squads-vm` | ❌ Wave 0 |
| LSQ-05 | флаг + `xvpn_node_lan_cidrs` → fail; старые inventory `changed=0`; профиль не изменился байт в байт | render-golden + e2e | `bash scripts/lan_squads/run.sh`; idempotence | ❌ Wave 0 |
| LSQ-06 | одна функция; сортировка; перестановка не меняет профиль; `changed=0` без рестарта | unit + e2e | unit; e2e стадия idempotence + счётчик рестартов | ❌ Wave 0 |
| LSQ-07 | warning: пересечение, нет маршрута | unit (declaration_warnings, route filter) + e2e | unit; e2e assert на факт `xvpn_node_lan_warnings` | ❌ Wave 0 |
| LSQ-08 | отчёт в `--check`; нет username в stdout | e2e (converge `--check` стадия) + unit | e2e; unit `effective_access` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** quick run (unit-модули затронутой области).
- **Per wave merge:** `bash scripts/check.sh`.
- **Phase gate:** `check.sh` зелёный + workflow `molecule-squads-vm` зелёный на alma10 (и на остальных ОС по решению) до `/gsd:verify-work`; push в main + `scripts/ci_watch.sh` (память пользователя).

### Дизайн e2e (VM-тир, SELinux enforcing)

**Сценарий:** новый `extensions/molecule/squads-vm/` (не раздувать `node-vm`: он идёт на 4 ОС на каждый PR и уже содержит 1805-строчный `side_effect.yml`). `prepare.yml` = `import_playbook: ../node-vm/prepare.yml` (как делает `spike-v11/prepare.yml`). `converge.yml` — **продуктовые** плейбуки: `import_playbook: ../../../playbooks/panel.yml`; play-фикстуры на Panel-хосте (создание squad'ов и пользователей через API); `import_playbook: ../../../playbooks/node.yml` (новый первый play входит автоматически). Копию node-plays со спайка **не** тащим: `module_defaults` с `panel_version_check` там нужны только для кросс-серийных прогонов. Переиспользуются включением по относительному пути без переноса файлов: `../spike-v11/tasks/fixtures_node.yml` (подсети 10.77/10.78/10.79, DNS-заглушка с rebind-ab / rebind-pub-lan / rebind-own и cache-on записями `rebindc-*`), `client.yml`, `c3_attempt.yml`; хелперы `shared/files/*`. Перенос в `shared/` — опциональная уборка Phase 9. Стоимость: ~33 мин на весь прогон спайка, из них c3 ~7.5 мин (06-FINDINGS Measurements); матрица Phase 7 сопоставима, поэтому отдельный workflow `molecule-squads-vm.yml`: alma10 на PR в main (path-фильтр по `roles/node/**`, `plugins/**`, `extensions/molecule/squads-vm/**`), три ОС — ночью (A7).

**Раскладка (расширение стенда спайка):** LAN-A `10.77.0.0/24` и LAN-B `10.78.0.0/24` — подсети `lan-a`/`lan-b`; `10.79.0.0/24` (sentinel-подсеть спайка) объявляется подсетью **пустого** squad'а `lan-s` (членов нет: проверяет «пустой squad не открывает LAN никому»); недекларированная подсеть для негатива «не в карте» — `10.80.0.0/24` (нужна ещё одна фикстура-подсеть по образцу `fixtures_node.yml`) либо использовать `10.79.x` только как цель, а `lan-s` дать подсеть `10.99.0.0/24`; `lan-void` с подсетью без маршрута (например `10.98.0.0/24`) нужен только для LSQ-07. Второй слушатель на `10.77.0.2:18091` — порт-негатив рядом с `18090`; `lan-a` объявляется как `{cidr: 10.77.0.0/24, ports: "18090"}`; на LAN-B запись с диапазоном `ports: "18090-18095"`. Пользователи: `u-a` (lan-a), `u-b` (lan-b), `u-ab` (оба), `u-none` (только базовый squad), все с базовым squad'ом, дающим доступ к ноде; `u-orphan` (член lan-a без базового squad'а) — для отметки `node_access: false` в отчёте. Точное распределение подсетей — решение планировщика; обязательны: одна пустая-squad подсеть с хостом, одна недекларированная подсеть с хостом, одна подсеть без маршрута.

**Матрица (позитив/негатив по маркеру `xvpn-lan-host-ok` и SSH-баннеру `SSH-`, класс блока — из лога ноды, curl rc не классифицируется):** роли × цели из спайка (`ip-lan-a`, `ip-lan-b`, `ip-lan-s`, `fileserver-a/b`, `sentinel`, `rebind-ab`, `rebind-pub-lan`, `ip-own-node`, `rebind-own`, `internet`) для `u-a`, `u-b`, `u-none`, плюс `u-ab` (позитив в обе), плюс порт-клетки (`ip-lan-a:18090` позитив, `ip-lan-a:18091` негатив, диапазон позитив/негатив на LAN-B), плюс cache-on нога (`rebindc-ab`, `rebindc-own`, `rebindc-pub-lan` после истечения TTL/кэша: перезапустить заглушку фазой `rebound` как `fixtures_node.yml`). Клетка `nonmember__rebind-pub-lan` (ключ — роль `u-none`): проверка **маркер не получен И SSH/LAN-баннера нет** (флейк superseded-прогона закрыт как харнесс). Отдельные клетки: squad без членов (`lan-s` пустой) не открывает LAN никому (в т.ч. `u-none`, `u-a`).

**Стадии Molecule:** `create`, `prepare`, `converge` (squads-режим включён; порядок: panel → фикстуры → node), `idempotence` (должен дать `changed=0`), `side_effect` (изменение членства в Panel вручную → повторный converge подхватывает: ровно один рестарт Xray, затем идемпотентно; перестановка в Panel не имеет смысла, проверяется юнит-тестом), `verify` (матрица), plus negative-проверки до/после: (1) флаг + `xvpn_node_lan_cidrs` → fail, ничего не изменилось; (2) squad не в Panel → fail; (3) CIDR, совпадающий с собственным адресом ноды целиком, например `10.77.0.1/32` (см. Приложение п.1 о трактовке D-07), и CIDR вне `xvpn_node_blocked_cidrs` (публичный) → fail до изменений; негатив (1)-(3) проверяется вызовом плейбука с `-e` и `failed_when`/`block`-`rescue` с assert на текст сообщения (имя переменной) и на отсутствие изменений (например, файл/юнит роли `edge` не появился на чистой ноде).

**Счётчик рестартов:** сравнивать до/после по логу ноды (`podman exec remnanode ... /var/log/xray/current`, как `c3_attempt.yml`) или по `restart_logged`-признакам из `c7.yml` — переиспользовать формулировку проверки из спайка.

### Wave 0 Gaps
- [ ] `scripts/selfsteal/profile-cidrs.golden.json` — снять с **неизменённого** шаблона (LSQ-05); `scripts/lan_squads/render.yml` + `run.sh` + вызов из `scripts/check.sh`
- [ ] `tests/unit/test_lan_rules.py` — функции + mutation-набор
- [ ] `tests/unit/test_node_lan_squads.py` — валидации и сообщения
- [ ] `tests/unit/test_lan_squad_members.py` и расширение `tests/unit/fake_panel.py`: `GET /api/users/stream` (keyset), `GET /api/internal-squads` с `info.membersCount`, `seed_user`
- [ ] кейсы в `tests/unit/test_config_profile.py` для `enforce_lan_squads` (пустой `user`, неизвестный `DIRECT-*`, порядок, `finalRules` ≠ декларации, `user` не отсортирован, мутация `DIRECT` с `allow`)
- [ ] golden-профили squads (два squad'а; пустой; мульти-членство; порты; DNS) в `tests/unit/golden/` (или рядом со scripts)
- [ ] `extensions/molecule/squads-vm/**`, `.github/workflows/molecule-squads-vm.yml`
- [ ] Запускать unit-тесты интерпретатором ansible (см. Environment Availability)

## Security Domain

> `security_enforcement` включён (config.json: `true`, ASVS level 1, block_on high).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (токен Panel уже управляется Phase 2/3) | — |
| V3 Session Management | no | — |
| V4 Access Control | **yes** — это ядро фазы: LAN-доступ per squad, fail-closed | `user`+`ip`+`port` правила, `DIRECT-{squad}` `finalRules`, sentinel, default private-block Xray, own BLOCK первым |
| V5 Input Validation | **yes** | CIDR через `ipaddress`; грамматика портов; имя squad'а `[A-Za-z0-9_ -]{2,30}`, коллизии санитизации; никаких пользовательских строк в Jinja без валидации; ruleTag/outbound tag только из санитизированного имени |
| V6 Cryptography | no | — |
| V7 Error handling/logging | **yes** | Полный список пользователей — только в файл 0600 на контроллере; `no_log` на задаче с отчётом; сводка без username |

### Known Threat Patterns for {Xray routing + Ansible + Panel API}

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Пустой `user` → правило пускает всех (fail-open) | Elevation of Privilege | Sentinel + два независимых инварианта + mutation-тесты |
| DNS-rebinding в чужую подсеть / на own | Elevation of Privilege / Information Disclosure | Per-squad `DIRECT-*` `finalRules`+`UseIP`; cache-on e2e |
| Рассинхрон/перестановка `user` → рестарты (DoS клиентов) | Denial of Service | Числовая сортировка, нормализованный diff, `changed=0` |
| Обход через `xvpn_node_profile_override` (удаление squad-правил/own BLOCK) | Tampering | `enforce_lan_squads` после `combine` (как v1.0 для own/LAN) |
| Ошибочная подсеть, перекрывающая собственные адреса ноды | Elevation of Privilege | `declaration_problems`: overlap с own → fail до изменений |
| Утечка списка пользователей в логи CI | Information Disclosure | `return_report` только под `no_log`, файл 0600/0700, `check_no_log.py` |
| Дубль ruleTag → нода не стартует | Denial of Service | Схема `#k`, enforce на уникальность |
| Токен Panel на контроллере | Information Disclosure | Чтение членства только на Panel-хосте через модуль (как `register.yml`) |

## Sources

### Primary (HIGH confidence)
- Репозиторий (прочитан в этой сессии): `roles/node/templates/config-profile.json.j2`, `plugins/filter/node_lan.py`, `plugins/modules/remnawave_config_profile.py`, `plugins/module_utils/remnawave.py`, `roles/node/tasks/{main,lan,register}.yml`, `roles/node/{defaults,vars}/main.yml`, `roles/node/meta/argument_specs.yml`, `playbooks/node.yml`, `playbooks/site.yml`, `scripts/check.sh`, `scripts/check_no_log.py`, `scripts/selfsteal/render.yml`, `extensions/molecule/spike-v11/**`, `extensions/molecule/node-vm/**`, `extensions/molecule/shared/**`, `tests/unit/**`
- `.planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-FINDINGS.md`, `.planning/phases/07-.../07-CONTEXT.md`, `.planning/REQUIREMENTS.md`, `.planning/ROADMAP.md`, `.planning/research/{ARCHITECTURE,PITFALLS,SUMMARY}.md`
- Xray-core v26.11.9 (raw GitHub по тегу): `app/router/router.go`, `proxy/freedom/freedom.go`, `infra/conf/freedom.go`
- remnawave/backend 3.4.11 `libs/contract`: `commands/internal-squads/create-internal-squad.command.ts`, `commands/users/{get-users,get-users-stream}.command.ts`, `models/{extended-users,users,base-internal-squad}.schema.ts`

### Secondary (MEDIUM confidence)
- Phase 6 evidence (`evidence/09-full/...`) через цитаты 06-FINDINGS.md (сами JSON не перечитывались)

### Tertiary (LOW confidence)
- Форматы `iproute2` JSON (A2), порт-формы Xray (A3/A4), `info.membersCount` (A1): не проверялись в этой сессии

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — новых зависимостей нет
- Architecture: HIGH для формы профиля/швов (код прочитан, форма спайка), MEDIUM для порт-грамматики и тегов `#k` (e2e докажет)
- Pitfalls: HIGH — дубль ruleTag и ранний play подтверждены чтением исходников/плейбука

**Research date:** 2026-12-09
**Valid until:** 2027-01-08 (30 дней; пересмотреть при смене minor backend/Xray)

---

## Приложение: пункты, которые планировщик должен решить явно

1. **Open Question 4 (блокирующий для e2e и D-07):** на стенде node-vm LAN-подсеть `10.77.0.0/24` содержит **собственный** адрес ноды `10.77.0.1/24` на `xvlan0` [VERIFIED: extensions/molecule/node-vm/prepare.yml, строка `ExecStart=/usr/sbin/ip addr add 10.77.0.1/24 dev xvlan0`]. Правило D-07 «пересечение подсети с собственными адресами ноды — fail» буквально сработает на штатном стенде и на любой реальной ноде, у которой own-адрес лежит внутри LAN-подсети (на практике это почти всегда: нода в LAN имеет адрес в этой подсети). В v1.0 own-пересечение для CIDR **не проверялось** (own был лишь первым блок-правилом, а подсеть могла содержать own-адрес; DNS-сервер — проверялся). Нужно решение пользователя/планировщика: **LSQ-01 «пересечение с собственными адресами» = (a)** fail, только если подсеть целиком совпадает с/внутри own-/32 (не имеет смысла), **(b)** fail, если подсеть *равна* own-адресу или own-адрес — единственный в подсети (вырожденный случай), либо **(c)** разрешить own внутри подсети (own BLOCK стоит первым и блокирует адрес) и ограничиться предупреждением. Рекомендация research: **(c) для подсети, содержащей own-адреса (штатный случай, own BLOCK их закрывает, это и есть смысл «собственные адреса блокируются всегда»), и fail только когда CIDR целиком состоит из own-адресов (например `/32` равный own)**; сформулировать это в argument_specs и в тексте ошибки. Без решения планировщик не может написать ни `declaration_problems`, ни e2e-негатив. Вынести как checkpoint в начале Wave 1.
2. Имя переменной каталога отчёта и его дефолт (A6).
3. Объём ОС для e2e (A7).
4. Нужен ли необязательный замер разрыва потока при списке ~1000 id (Open Question 3).
