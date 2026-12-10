# Phase 7: LAN-доступ по squad'ам на ноде - Context

**Gathered:** 2026-12-09
**Status:** Ready for planning

<domain>
## Phase Boundary

Оператор объявляет в group_vars глобальную карту `xvpn_lan_squads` (internal squad Panel → подсети, опционально порты) и явно включает режим по squad'ам на нужных нодах. Нода в этом режиме рендерит в профиль по одному `DIRECT-{squad}` и правила `user`+`ip` с отсортированными числовыми id членов squad'а, прочитанными из Panel. Клиент попадает только в подсети (и порты) своих LAN-squad'ов, без LAN-squad'а получает только интернет. Режим работает без AD: членство в squad'ах задаётся вручную в Panel. Списки пользователей вычисляет одна чистая функция, которую в Phase 8 переиспользует синхронизация.

В фазу входят: переменные и argument_specs, валидация до изменений (LSQ-01, LSQ-07), рендер и enforce в `remnawave_config_profile`, общая функция правил, отчёт об эффективном доступе (LSQ-08), взаимоисключение с `xvpn_node_lan_cidrs` и `changed=0` для старых inventory (LSQ-05, LSQ-06), e2e-матрица на SELinux-enforcing node-VM (LSQ-02..04).

В фазу **не входят**: синхронизация с AD (Phase 8), таймер, документация en/ru по AD и ADOP-* (Phase 9), выбор squad'ов на отдельной ноде и переопределение CIDR на ноде (LSQ-F1), LAN-DNS по squad'ам (LSQ-F2), изменение списков без перезапуска Xray (бэклог из Phase 6).

</domain>

<decisions>
## Implementation Decisions

### Решения, которые эта фаза не пересматривает (из ROADMAP v1.1 и 06-FINDINGS.md)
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

### Включение режима на ноде
- **D-01:** Режим по squad'ам включается **явным bool-флагом в host_vars ноды**, рабочее имя `xvpn_node_lan_squads_enabled`, по умолчанию `false`. Сама по себе непустая карта `xvpn_lan_squads` ничего на нодах не меняет. Нода, которая видит карту без флага, работает как раньше. — **Reversibility:** costly — это публичный интерфейс inventory; переименование или переход на enum ломает inventory пользователей.
- **D-02:** Режим общего набора не меняется с v1.0: он включается непустым `xvpn_node_lan_cidrs` (Phase 4 D-03). Отдельного enum режима нет. Если на одной ноде заданы и флаг, и непустой `xvpn_node_lan_cidrs`, это fail до изменений с сообщением, где названы обе переменные (LSQ-05). Если флаг включён, а `xvpn_lan_squads` пуст или не задан, это тоже fail. Нода в режиме squads рендерит правила для **всех** squad'ов карты.
- **D-03:** LAN-DNS в режиме squads задаётся той же переменной `xvpn_node_lan_dns`. Её форма и рендер (`dns`-блок, DNS-DIRECT, пришитый к серверам на :53) остаются как в v1.0. Валидация v1.0 переносится на объединение CIDR всех squad'ов: каждый DNS-сервер обязан лежать внутри этого объединения. Имена резолвятся для всех одинаково, а доступ к полученному IP решают правила squad'ов.
- **D-04:** Если в режиме squads во всех LAN-squad'ах нет ни одного члена (типичный случай — переход с `xvpn_node_lan_cidrs` до заполнения членства), playbook **не падает**: печатает warning «на ноде X LAN не доступен никому» и пишет отчёт как обычно. Пустой squad — штатное состояние (LSQ-03). Порядок миграции (сначала членство, потом флаг, сначала `--check`) записывается в документацию переменной (argument_specs/README роли). Подробный гайд пишется в Phase 9.
  - *Решение пользователя (2026-12-10):* текст warning выводится на английском: `LAN is reachable by nobody on node <X>`. Это выбор пользователя (решение пользователя), а не требование CLAUDE.md. Смысл и поведение D-04 не меняются; планы 07-02 и 07-10 используют этот английский текст и ссылаются на это решение пользователя.

### Схема `xvpn_lan_squads`
- **D-05:** Ключ карты — имя internal squad'а в Panel. Значение — список записей, где запись — **либо строка CIDR (все порты), либо объект `{cidr, ports}`**. Порты задаются на уровне подсети, поэтому у подсетей одного squad'а могут быть разные порты. Squad может рендериться в несколько правил, и все они ведут в его `DIRECT-{squad}`. `finalRules` этого outbound должны пускать ровно объявленные пары подсеть/порты. — **Reversibility:** costly — публичная схема group_vars, используется и синхронизацией Phase 8.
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
- **D-07:** Ограничения на CIDR берутся из v1.0 без изменений: только IPv4 (IPv6 LAN в v1 не поддерживается); подсеть должна лежать внутри `xvpn_node_blocked_cidrs` (частная); пересечение с собственными адресами ноды — fail (LSQ-01). Собственные адреса ноды блокируются всегда и стоят перед правилами squad'ов.
  - **D-07 уточнение (2026-12-09, после research):** «пересечение с собственными адресами ноды — fail» означает fail только когда CIDR целиком состоит из собственных адресов ноды (например `/32`, равный own-адресу). Подсеть, содержащая собственный адрес ноды (штатный случай: `10.77.0.1` внутри `10.77.0.0/24`), допустима — own BLOCK стоит первым и закрывает этот адрес. Формулировка отражается в argument_specs и в тексте ошибки.

### Кто попадает в user-списки
- **D-08:** В список `user` правила squad'а попадают **все члены squad'а независимо от статуса** (ACTIVE, DISABLED, EXPIRED, LIMITED). Список зависит только от членства, поэтому disable, enable и истечение срока (частые операции Phase 8) не перезапускают Xray. Доступ к ноде отключённому по-прежнему закрывает Panel. Статус выводится в отчёте. — **Reversibility:** costly — от этого зависит частота рестартов нод и поведение синхронизации Phase 8, общая функция должна давать одинаковый результат в обоих местах.
- **D-09:** **LAN-squad'ы — только метки, инбаунд ноды они не получают.** Доступ к ноде, как и раньше, дают только `xvpn_node_squads` (точный набор с prune). Пользователь состоит в базовом squad'е (через него идёт интернет) и в LAN-squad'ах (через них открываются подсети); это совпадает с моделью Phase 8 «базовый squad + squad'ы из карты групп». Роль не добавляет инбаунд в LAN-squad'ы. Если squad из `xvpn_lan_squads` оказался и в `xvpn_node_squads`, это допустимо и ничего не ломает. Член LAN-squad'а без доступа к ноде (не состоит ни в одном squad'е из `xvpn_node_squads`) помечается в отчёте.

### Отчёт об эффективном доступе (LSQ-08)
- **D-10:** Отчёт состоит из двух частей. **В вывод playbook** идёт короткая сводка по ноде: для каждого squad'а его подсети и порты, число членов, warning'и (пустой squad, все squad'ы пусты, члены без доступа к ноде, пересечения, нет маршрута). **Полный отчёт по пользователям** (username, id, статус, итоговые подсети и порты как объединение по всем его squad'ам, есть ли доступ к ноде) пишется файлом на контроллере. Путь задаётся переменной с разумным дефолтом. Формат файла (JSON и/или текст) выбирает планировщик. Полный список пользователей в stdout и в логи CI не печатается.
- **D-11:** Отчёт формируется **при каждом прогоне ноды в режиме squads**, и в `--check`, и в обычном. Строится он из тех же вычисленных списков, что уходят в профиль, и задача отчёта не влияет на `changed`. Отдельного выключателя нет.

### Решения по итогам plan-check (2026-12-10, пользователь)
- **D-12:** Дефолт `xvpn_node_lan_report_dir` — `~/.cache/xvpn/lan-report` на контроллере (вне любого checkout), каталог 0700, файлы 0600. Дефолт `$PWD/xvpn-lan-report` отклонён: файл с username не должен по умолчанию попадать в рабочее дерево публичного репозитория (закрывает RESEARCH A6).
- **D-13:** Замер большого списка (~1000 участников: разрыв потока и лимит тела PATCH) выполняется в **каждом** прогоне `squads-vm`, а не как опциональный шаг (закрывает RESEARCH Open Question 3).
- **D-14:** Покрытие ОС для e2e: alma10 на каждый push в main (path-фильтр), alma10 + rocky10 + oracle10 ночью и по dispatch; фаза закрывается прогоном на всех трёх ОС (закрывает RESEARCH A7).
- **D-15:** Тексты LSQ-01, LSQ-08 и критериев 1 и 5 Phase 7 в ROADMAP приведены к D-07 (уточнение) и D-10: fail только для CIDR, целиком состоящего из собственных адресов ноды; в выводе check-режима — сводка по squad'ам и путь к файлу, полный отчёт по пользователям — в файле 0600, без username в stdout и логах CI.

### Claude's Discretion
- Где читается членство: внутри `remnawave_config_profile` (новая опция `lan_squads`, модуль сам ходит в Panel) или отдельной задачей с передачей id в модуль. Рекомендация research: модуль плюс чистая `plugins/module_utils/lan_rules.py` (`xray_client_key`, `lan_user_rules`, `apply_user_lists`, sentinel, сортировка, префикс ruleTag), которую можно вендорить в образ синхронизации.
- Способ чтения пользователей Panel (`GET /api/users?start&size` или `/api/users/stream`; оба подтверждены в C10) и пагинация.
- Санитизация имени squad'а для тега outbound `DIRECT-{squad}` и ruleTag, а также отказ при коллизии после санитизации.
- Фактическое имя флага (рабочее `xvpn_node_lan_squads_enabled`) и переменной пути отчёта в конвенции `xvpn_node_*`/`xvpn_*`.
- Как именно enforce модуля проверяет форму профиля squads: запрет пустого `user`, только объявленные `DIRECT-*`, порядок правил, совпадение `finalRules` с декларацией.
- ~~Объём e2e-матрицы по ОС~~ (решено пользователем, D-14) и раскладка LAN-хостов разных squad'ов на node-VM (переиспользуются netns и фикстуры `spike-v11`).
- Golden-профили для юнит-тестов (no-LAN, cidrs без изменений байт в байт, два squad'а, пустой squad, мульти-членство, порты).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Требования и roadmap
- `.planning/REQUIREMENTS.md` — LSQ-01..08, отложенные LSQ-F1/LSQ-F2
- `.planning/ROADMAP.md` §Phase 7 — цель и критерии успеха 1–5; «Решения, которые фазы не пересматривают» в Overview v1.1
- `.planning/PROJECT.md` — Key Decisions (строки про LAN на одном инбаунде, CR-01, точное членство `xvpn_node_squads`, дизайн v1.1 по спайку)
- `.planning/STATE.md` §Decisions — [Roadmap v1.1] глобальная карта без opt-in

### Итоги спайка Phase 6 (фиксация дизайна)
- `.planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-FINDINGS.md` — C1 (ключ id), C3/C4 (per-squad DIRECT, rebinding, cache-on, sentinel, порядок правил, ruleTag), C7 (рестарт, перестановка, потолок 1000), C9 (DNS глобален), C10 (чтение пользователей), «Changes for Phases 7-9», тест-пункты Phase 7
- `.planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-CONTEXT.md` — D-02 (фикстуры spike-v11 переиспользуются в e2e Phase 7), D-11 (потолок 1000)
- `extensions/molecule/spike-v11/` — профиль спайка с `DIRECT-{squad}`, фикстуры rebinding (в т.ч. cache-on), матрица C3

### Research v1.1
- `.planning/research/SUMMARY.md` — C2 (opt-in по нодам **не применяется**, решение пользователя), C4/C6, раздел «Phase 7» (lan_rules.py, golden-профили, fake-Panel тесты)
- `.planning/research/ARCHITECTURE.md` §5 и компоненты — форма `lan_rules.py`, поток converge (часть про `xvpn_node_lan_squads` заменена флагом D-01)
- `.planning/research/PITFALLS.md` — 1, 2, 3, 8, 13, 15 (fail-open, rebinding, рестарты, пересечения площадок, миграция режимов)

### Решения v1.0
- `.planning/milestones/v1.0-phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-CONTEXT.md` — D-01 (один инбаунд), D-03 (`xvpn_node_lan_cidrs`), D-04 (порядок правил), D-05 (CR-01), D-06 (`xvpn_node_lan_dns`)
- `.planning/milestones/v1.0-phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-SECURITY.md` — IN-01 (rebinding), T-04-*

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `roles/node/templates/config-profile.json.j2` — профиль ноды с ветками no-LAN, LAN cidrs и LAN-DNS (DNS-DIRECT на :53, отклонение порядка D-04 для xvpn-dns). Ветка squads добавляется рядом, вывод веток no-LAN и cidrs должен остаться прежним байт в байт.
- `plugins/filter/node_lan.py` — `node_own_cidrs` (собственные адреса) и `node_lan_errors` (IPv4-only, внутри blocked, DNS-серверы внутри подсетей, upstream'ы). Валидацию squads строим на ней, применяя её к объединению CIDR (D-03, D-07).
- `plugins/modules/remnawave_config_profile.py` — `enforce_declared()`, опции `required_lan_cidrs`/`required_dns`/`required_own_cidrs`. Сюда добавляется опция squads, она взаимоисключающая с `required_lan_cidrs`.
- `plugins/module_utils/remnawave.py` — клиент Panel API (auth, запросы).
- `roles/node/tasks/lan.yml` (валидация LAN), `roles/node/tasks/register.yml` (профиль, `xvpn_node_squads` с `prune_except`).
- `plugins/modules/remnawave_internal_squad.py` — чтение squad'ов Panel (проверка существования squad'ов карты).
- `extensions/molecule/node-vm/` и `extensions/molecule/shared/verify_client.yml` — VM-стенд и клиентские LAN-проверки. `extensions/molecule/spike-v11/` — матрица C3 и фикстуры rebinding/cache-on.

### Established Patterns
- `argument_specs` на роль, `no_log` на токенах, Jinja-регэкспы без обратных слешей, приведение профиля к декларации с нормализованным diff (Ф3 D-04), PATCH только при отличии.
- Валидация до любых изменений на хостах, сообщения называют переменную.
- Проверки в Molecule через `until`-ретраи и явные `assert`.

### Integration Points
- group_vars (`xvpn_lan_squads`), host_vars ноды (флаг D-01), профиль ноды в Panel, отчёт на контроллере, CI VM-тир node-vm.
- `lan_rules.py` — точка переиспользования для синхронизации Phase 8 (LSQ-06: одна функция).

</code_context>

<specifics>
## Specific Ideas

- Пример inventory, который выбрал пользователь:
  ```yaml
  # group_vars/all.yml
  xvpn_lan_squads:
    lan-hq: [10.1.0.0/16]
    lan-dev: [10.2.0.0/16]
  # host_vars/node-hq.yml
  xvpn_node_lan_squads_enabled: true
  # host_vars/node-old.yml (v1.0, не меняется)
  xvpn_node_lan_cidrs: [192.168.10.0/24]
  ```
- Пользователю важно, чтобы плановые операции жизненного цикла (disable/enable) не рвали сессии всех клиентов ноды (D-08).

</specifics>

<deferred>
## Deferred Ideas

- Поле `network` (tcp/udp) в записи squad'а — можно добавить позже, схема это допускает (D-06).
- Выключатель файла отчёта (например, чтобы не держать список пользователей на диске контроллера) — не нужен сейчас (D-11).
- LAN-DNS по squad'ам (`xvpn_lan_squads.<squad>.dns`) — это LSQ-F2.
- Подробный гайд миграции `xvpn_node_lan_cidrs` → squads (en/ru) — Phase 9.

</deferred>

---

*Phase: 07-lan-dostup-po-squad-am-na-node*
*Context gathered: 2026-12-09*
