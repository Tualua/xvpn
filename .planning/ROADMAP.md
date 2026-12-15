# Roadmap: xvpn.remnawave

## Milestones

- ✅ **v1.0 MVP** — Phases 1-5 (shipped 2026-12-06) — [archive](milestones/v1.0-ROADMAP.md)
- 🚧 **v1.1 LAN-доступ по группам и синхронизация с AD** — Phases 6-9 (in progress)

## Overview (v1.1)

Доступ клиентов в LAN через ноду определяется членством пользователя в internal squad'ах Remnawave, а пользователи и их squad'ы приходят из Active Directory. Сначала спайк на живой VM проверяет допущения о Xray и Panel, от которых зависит форма правил (ключ клиента, отдельный DIRECT на squad, цена перезапуска, scope'ы токена, фильтры Samba AD), и фиксирует дизайн. Затем на ноде появляется режим по squad'ам на общей функции вычисления правил: он работает без AD при ручном членстве в Panel и доказан e2e-матрицей с негативами. После этого строится ядро синхронизации AD → Panel с жизненным циклом и защитами от потери данных, проверенное на фейковых LDAP и Panel. В конце синхронизация разворачивается как rootless-таймер на Panel-хосте, проходит интеграционный тест с Samba AD на VM-тире и получает документацию.

Решения, которые фазы не пересматривают:
- Карта `squad → CIDR` только глобальная (`xvpn_lan_squads` в group_vars), без opt-in squad'ов по нодам (решение пользователя). Пересекающиеся подсети разных площадок — задокументированное ограничение (LSQ-F1 отложен).
- У ноды ровно один инбаунд на 443 (Phase 4 D-01); отдельный `DIRECT-<squad>` с `finalRules` на каждый squad; sentinel `xvpn:noone` вместо пустого `user`.
- Синхронизация управляет только squad'ами из карты «группа AD → squad» и базовым squad'ом; остальные squad'ы пользователя сохраняются. Dry-run включён по умолчанию.
- Логика синхронизации с защитами строится и тестируется до развёртывания таймера.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

<details>
<summary>✅ v1.0 MVP (Phases 1-5) — SHIPPED 2026-12-06</summary>

- [x] Phase 1: Rootless-фундамент и тестовый стенд (12/12 plans) — completed 2026-11-25
- [x] Phase 2: Panel за Traefik с защищённым входом (12/12 plans) — completed 2026-11-28
- [x] Phase 3: Нода с Reality self-steal и авто-регистрацией (16/16 plans) — completed 2026-11-29
- [x] Phase 4: Доступ в LAN для доверенного squad'а (4/4 plans) — completed 2026-11-29
- [x] Phase 5: Эксплуатация, hardening и готовность к публикации (18/18 plans) — completed 2026-12-05

</details>

### 🚧 v1.1 LAN-доступ по группам и синхронизация с AD (In Progress)

- [x] **Phase 6: Спайк и фиксация дизайна (гейт)** - Живая VM с Panel 3.4.11 и нодой 3.4.6 доказывает ключ клиента Xray, per-squad DIRECT против DNS-rebinding, цену перезапуска и предел профиля, scope'ы токена и фильтры Samba AD (completed 2026-12-09)
- [x] **Phase 7: LAN-доступ по squad'ам на ноде** - Общая функция правил, опция `lan_squads` модуля профиля, режим по squad'ам на ноде с валидацией, отчётом эффективного доступа и e2e-матрицей на node-VM (completed 2026-12-11)
- [x] **Phase 8: Ядро синхронизации с AD** - LDAPS-чтение AD, жизненный цикл пользователей Panel, защиты от массовых отключений, dry-run, обновление LAN-правил одним PATCH, `explain`; всё на фейковых LDAP и Panel (completed 2026-12-15)
- [ ] **Phase 9: Развёртывание синхронизации, интеграция и документация** - Rootless Quadlet-таймер на Panel-хосте без AVC, секреты файлами, оповещения и ручной прогон, e2e с Samba AD на VM-тире, docs en/ru

## Phase Details

### Phase 6: Спайк и фиксация дизайна (гейт)

**Goal**: Допущения о Xray и Panel, на которых стоит дизайн v1.1, проверены на живой VM с Panel 3.4.11 и нодой 3.4.6, а форма правил, ключ клиента и набор scope'ов зафиксированы в решениях до планирования фаз 7–9.
**Depends on**: Phase 5 (v1.0 shipped)
**Requirements**: DSGN-01, DSGN-02, DSGN-03, DSGN-04
**Success Criteria** (what must be TRUE):
  1. Для свежесозданного пользователя Panel в access-логе ноды видно, что Xray использует как `email` (`id` или `username`), и правило `user` с этим значением срабатывает; выбранный ключ и его последствия (переименование, повторное использование имени) записаны в решениях фазы (DSGN-01)
  2. На Xray из `remnawave/node` 3.4.6 правило `user`+`ip` → `DIRECT-<squad>` с `finalRules` и `UseIP` пускает в подсеть squad'а только его члена, по IP и по доменному имени; не-член и член другого squad'а не проходят, в том числе при DNS-rebinding имени в чужую подсеть или на адрес ноды; squad с одним sentinel `xvpn:noone` не пускает никого (DSGN-02)
  3. Измерено и записано (закрыто в 06-FINDINGS.md): перезапускается ли Xray при PATCH, меняющем только список `user`, сколько длится разрыв долгоживущего TCP-соединения клиента, время рестарта и размер профиля при 1k/5k/20k пользователях относительно лимита тела PATCH; поддерживаемый потолок числа пользователей указан (DSGN-03)
  4. Строки scope'ов получены из `GET /api/tokens/scopes` на 3.4.11, и токен с набором для синхронизации (`users`, `internal-squads` на чтение, `config-profiles` на чтение и запись) выполняет все нужные ей вызовы; выбранная для CI версия Samba AD DC возвращает верный результат на фильтры `1.2.840.113556.1.4.1941` (вложенные группы) и `1.2.840.113556.1.4.803` (бит disabled в UAC) (DSGN-04)
  5. Каждое неподтверждённое допущение приводит к записанному изменению дизайна фаз 7–9 до их планирования; попутно записаны ответы на вторичные вопросы SUMMARY (рвёт ли disable живые сессии: нет, новые подключения отклоняются; сопоставим ли DNS-запрос с `user` (C9): нет, DNS глобален; допустимая длина `description` для метки `ad:guid=...;off=...`: 2000). Критерий 4 открыт для фильтра 1941 на Samba (не подтверждён измерением, закрыт решением о клиентском раскрытии вложенных групп; DSGN-04 Pending)
**Plans**: 11/11 plans complete

Plans:
**Wave 1**
- [x] 06-01-PLAN.md — Tracer: сценарий `spike-v11`, workflow_dispatch-workflow с версиями как inputs, базовые Panel/access-log хелперы, часть c1 (ключ клиента `email`, гейт на обе ветки D-07)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 06-02-PLAN.md — Полный Panel-хелпер и unit-тесты хелперов, следствия c1 (пересоздание username, rename)
- [x] 06-03-PLAN.md — Сборка per-squad профиля в Ansible-тасках `build_profile.yml` (D-05: порядок правил с `xvpn-dns` перед own BLOCK, sentinel, мутации; localhost smoke) и DNS-заглушка для rebinding с unit-тестами
- [x] 06-08-PLAN.md — Часть samba: Samba AD DC (Containerfile, rootless без capabilities по D-16), фильтры 1941/803, LDAPS, paging, тайминги

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 06-04-PLAN.md — Часть c3: per-squad `DIRECT-<squad>` с ключом из c1, DNS-rebinding, sentinel, контроль `user: []`, ruleTag round-trip, C9 отдельным шагом
- [x] 06-07-PLAN.md — Часть c10: scope'ы токена как жёсткие assert (отсутствующая строка → checkpoint:decision), scoped-реплей с негативами, `description`

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 06-05-PLAN.md — Часть c7: рестарт Xray (время по строке лога и падению порта на часах ноды), разрыв TCP, перестановка

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 06-06-PLAN.md — Часть secondary: disable против живой сессии (с NET_ADMIN и без)
- [x] 06-11-PLAN.md — Часть c7load: 1k реальных пользователей (жёсткий assert на число созданных, ретраи на 429, все через ноду), 5k/20k синтетика

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 06-09-PLAN.md — Полный прогон всех частей на финальном коммите и `06-FINDINGS.md` (включая fixture-only отступления)

**Wave 7** *(blocked on Wave 6 completion)*
- [x] 06-10-PLAN.md — Решение пользователя по стоп-пунктам и правки ROADMAP/REQUIREMENTS/SUMMARY/STATE

**Cross-cutting constraints:** <!-- gsd:generated -->
- User arrays use the client key form from c1.json of the same run


**Research flag**: YES — живой спайк на VM (SUMMARY C1, C3, C5, C7, C9, C10)

### Phase 7: LAN-доступ по squad'ам на ноде

**Goal**: Оператор объявляет глобальную карту `squad → CIDR`, и клиент ноды в режиме по squad'ам попадает только в подсети своих LAN-squad'ов, а без LAN-squad'а получает только интернет; режим работает без AD при ручном членстве в Panel, а playbook и будущая синхронизация вычисляют правила одной функцией.
**Depends on**: Phase 6
**Requirements**: LSQ-01, LSQ-02, LSQ-03, LSQ-04, LSQ-05, LSQ-06, LSQ-07, LSQ-08
**Success Criteria** (what must be TRUE):
  1. Неверный CIDR или порт в `xvpn_lan_squads`, squad, которого нет в Panel, подсеть вне заблокированных (частных) адресов ноды или CIDR, целиком состоящий из собственных адресов ноды (подсеть, лишь содержащая собственный адрес, допустима), останавливают playbook до любых изменений на хостах с сообщением, называющим переменную; отсутствие маршрута с ноды в подсеть squad'а (`ip route get`) или пересечение подсетей разных squad'ов дают предупреждение (LSQ-01, LSQ-07)
  2. На SELinux-enforcing node-VM e2e-матрица проходит: член squad'а X попадает только в подсети (и порты) X, член Y — только в Y, член обоих — в обе, пользователь без LAN-squad'а получает интернет и не получает LAN, squad без членов не открывает LAN никому (LSQ-02, LSQ-03)
  3. DNS-rebinding имени в подсеть чужого squad'а или на собственные адреса ноды не даёт доступа ни пользователю без LAN-squad'а, ни члену другого squad'а; собственные адреса ноды по-прежнему недоступны в любом режиме (LSQ-04)
  4. Нода с одновременно заданными `xvpn_node_lan_cidrs` и режимом по squad'ам отклоняется до изменений; существующее inventory без новых переменных даёт `changed=0` и профиль, не изменившийся байт в байт; повторный прогон playbook при неизменном членстве даёт `changed=0` и не перезапускает Xray (списки `user` отсортированы: перестановка перезапускает), а изменённое вручную в Panel членство подхватывается следующим прогоном (LSQ-05, LSQ-06)
  5. В check-режиме playbook печатает для каждой ноды сводку по squad'ам (подсети, порты, число членов, предупреждения) и путь к файлу отчёта, а полный отчёт об эффективном доступе (какой пользователь в какие подсети и порты попадает) пишет файлом 0600 на контроллере; имён пользователей в выводе нет (LSQ-08)
**Plans**: 14/14 plans complete

Plans:
**Wave 1**
- [x] 07-01-PLAN.md — Чистая библиотека `lan_rules.py` (теги `#k`, порты, sentinel, числовая сортировка, D-07, mutation-набор) и заморозка вывода v1.0-шаблона raw-golden'ами до правок

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 07-02-PLAN.md — Read-only модуль `remnawave_lan_squad_members` (существование squad'ов, keyset-чтение пользователей, предупреждения, отчёт по запросу)
- [x] 07-03-PLAN.md — `remnawave_config_profile`: опции `lan_squads`/`lan_squad_users`, `apply_user_lists` до сравнения, `enforce_lan_squads` (включая CR-01), взаимоисключение режимов
- [x] 07-04-PLAN.md — Фильтры `node_lan_squads` (адрес проверки маршрута внутри подсети, в том числе для /32), ветка squads в шаблоне профиля, golden-кейсы с проверкой CR-01; старые ветки байт в байт

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 07-05-PLAN.md — Переменные (дефолт отчёта `~/.cache/xvpn/lan-report`) и argument_specs, новый первый read-only play в `playbooks/node.yml`, валидация до изменений, гейт `xvpn_node_register`

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 07-10-PLAN.md — Чтение Panel в первом play (факты на node-хосте), проверка маршрутов, сводка и предупреждения, отказ двух режимов в роли

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 07-06-PLAN.md — Передача списков в профиль через `register.yml`, файл отчёта об эффективном доступе (0600), no_log-гард, примеры inventory

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 07-07-PLAN.md — Сценарий `squads-vm` на продуктовых playbook'ах: tracer-клетки, workflow (alma10 на push, три ОС ночью и по dispatch по умолчанию)

**Wave 7** *(blocked on Wave 6 completion)*
- [x] 07-11-PLAN.md — Негативы до изменений, идемпотентность без рестарта (базовая линия пишется один раз), отчёт в `--check`, дефолтный каталог отчёта вне checkout

**Wave 8** *(blocked on Wave 7 completion)*
- [x] 07-08-PLAN.md — Матрица доступа TCP: подсети и порты, мульти-членство, пустой squad, необъявленные цели

**Wave 9** *(blocked on Wave 8 completion)*
- [x] 07-14-PLAN.md — UDP-клетки матрицы: UDP-хелпер, положительные на объявленных портах, отрицательные на чужих портах, подсетях и для не-членов

**Wave 10** *(blocked on Wave 9 completion)*
- [x] 07-12-PLAN.md — Rebinding с cache-on ногой (включая собственные адреса для пользователя без LAN), предупреждения LSQ-07, round-trip профиля

**Wave 11** *(blocked on Wave 10 completion)*
- [x] 07-13-PLAN.md — side_effect: ручное изменение членства (один рестарт), disable/enable без рестарта

**Wave 12** *(blocked on Wave 11 completion)*
- [x] 07-09-PLAN.md — Замер 1000 участников в каждом прогоне, финальный прогон на трёх ОС и регрессия node-vm
**Research flag**: NO (стандартные паттерны v1.0 Phase 4 после закрытия спайка)

### Phase 8: Ядро синхронизации с AD

**Goal**: Логика синхронизации AD → Panel с полным жизненным циклом пользователей и защитами от потери данных готова и доказана на фейковых LDAP и Panel до того, как таймер коснётся реальной Panel.
**Depends on**: Phase 7 (общая функция LAN-правил)
**Requirements**: ADS-01, ADS-02, ADS-03, ADS-04, ADS-05, ADS-06, ADS-07, ADS-08, SAFE-01, SAFE-03, SAFE-04, ADOP-05 (SAFE-02 dropped)
**Success Criteria** (what must be TRUE):
  1. Синхронизация подключается к AD только по LDAPS с проверкой CA и отказывает при неверном сертификате; пользователь из сопоставленной VPN-группы, в том числе через вложенную группу (раскрывается на клиенте рекурсивным чтением членов, без серверного фильтра 1941) и при выдаче постранично, создаётся в Panel с меткой `AD_SYNC`, базовым squad'ом и `expireAt` из `accountExpires` (бессрочно, если срок не задан); отключённый в AD пользователь не создаётся (ADS-01, ADS-02, ADS-07)
  2. Членство AD-пользователя в squad'ах из карты «группа AD → squad» приводится к точному, выданные вручную squad'ы вне карты сохраняются; пользователь Panel без метки `AD_SYNC` с тем же именем не меняется и попадает в отчёт как конфликт (ADS-03, ADS-06)
  3. Ушедший пользователь (вышел из групп или отключён в AD) отключается в Panel в том же прогоне (после этого не может подключиться заново; уже открытая сессия живёт до обрыва) и удаляется через `N` дней, только если он помечен `AD_SYNC` и отключён самой синхронизацией (исключение — переименование в AD: своя запись с тем же GUID удаляется и сразу создаётся заново, D-18); вернувшийся до срока снова включается тем же пользователем со старой ссылкой подписки; перевод часов назад не вызывает удаления (ADS-04, ADS-05, SAFE-03)
  4. Ошибка LDAP, неполный paging, size limit или пустая сопоставленная группа прерывают прогон до любой записи с оповещением (в Phase 8 это код выхода 3, строка в stderr и abort-объект в `--json`; доставка на webhook — Phase 9, ADOP-03, 08-CONTEXT D-10); без явного включения записи прогон работает как dry-run тем же кодом и печатает план (SAFE-01, SAFE-04; порог SAFE-02 снят решением пользователя 2026-12-14, 08-CONTEXT D-11)
  5. Изменение членства в LAN-squad'ах даёт ровно один PATCH на каждый профиль нод в режиме по squad'ам за прогон, с теми же списками, что вычисляет playbook, и ни одного PATCH без реального изменения; `explain <user>` показывает, почему пользователь в своих squad'ах и что с ним сделает следующий прогон (ADS-08, ADOP-05)
**Plans**: 8/8 plans complete

Plans:
**Wave 1**
- [x] 08-01-PLAN.md — Tracer: пакет `files/xvpn_ad_sync/`, модель, помощники, строгий JSON-конфиг; один AD-пользователь создаётся в фейковой Panel с `AD_SYNC`, меткой и базовым squad'ом; dry-run по умолчанию

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 08-02-PLAN.md — LDAP-край: LDAPS с CA, строгий paging, ranged `member`, клиентская рекурсия с цепочками, fail-closed прерывания
- [x] 08-03-PLAN.md — Чистое ядро `reconcile`: владение, конфликты, коллизии, уход/удаление/возврат, rename, точные squad'ы, `expireAt` с зажимом, Decision для explain
- [x] 08-04-PLAN.md — Panel-клиент (users CRUD/actions, профили, строгий разбор, retry только GET) и FakePanel с поведением 3.4.11
- [x] 08-05-PLAN.md — Профили нод через общую `lan_rules` (загрузка по пути, паритет с playbook, защита F5)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 08-06-PLAN.md — Раннер: чтение -> валидация -> reconcile -> упорядоченные записи -> один PATCH на профиль; abort до записей, восстановление после частичного сбоя, паритет dry-run

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 08-07-PLAN.md — CLI `run`/`explain`, текстовый и `--json` отчёт, коды выхода, проверка утечек, сценарии критериев 1-5, `scripts/check.sh`

**Gap closure**
- [x] 08-08-PLAN.md — CR-01/T-08-20: Panel-клиент не следует HTTP-редиректам (токен не уходит на Location), 3xx -> PanelError, тест с loopback-приёмником
**Research flag**: YES — специфика AD: фильтр 1941 на Samba нестабилен (клиентское раскрытие вложенных групп выбрано в Phase 6), paging в Samba AD, длина `description` (2000 подтверждено), троттлинг Panel API (429 не наблюдался до 1000)

### Phase 9: Развёртывание синхронизации, интеграция и документация

**Goal**: Синхронизация работает на Panel-хосте как rootless Quadlet-таймер в SELinux enforcing, секреты не утекают, сбои и изменения видны оператору, цепочка «изменение в AD → доступ клиента в LAN» доказана на VM-тире, а внешний пользователь коллекции может включить режим по squad'ам и синхронизацию по документации.
**Depends on**: Phase 7, Phase 8
**Requirements**: ADOP-01, ADOP-02, ADOP-03, ADOP-04, ADOP-06, ADOP-07
**Success Criteria** (what must be TRUE):
  1. Роль ставит на Panel-хост синхронизацию как rootless Quadlet (`.build`, oneshot `.container`, `.timer`); VM-тир на Alma/Rocky/Oracle 10 с SELinux enforcing проходит converge, идемпотентность (`changed=0`), прогон по таймеру и проверку нуля AVC (ADOP-01)
  2. Пароль bind-аккаунта и CA доходят до контейнера только файлами (Podman secret, монтирование только на чтение) и не видны в unit-файлах, `ps`, аргументах и журнале; синхронизация ходит в Panel отдельным API-токеном с ограниченными scope'ами (ADOP-02)
  3. Сбой прогона приходит на существующий webhook `notify`, прогон с изменениями шлёт туда сводку (создано, отключено, удалено, конфликты); оператор запускает внеочередной прогон, в том числе dry-run, из playbook и видит отчёт (ADOP-03, ADOP-04)
  4. На VM-тире с Samba AD DC добавление пользователя в группу AD после прогона синхронизации даёт правило на ноде и доступ клиента в подсеть squad'а, а удаление из группы отключает пользователя; фикстура Samba идёт под root-podman только в тестах, не в `roles/` и не в продуктовых юнитах (ADOP-06)
  5. Документация en и ru описывает режим по squad'ам, синхронизацию с AD, порядок миграции с `xvpn_node_lan_cidrs` и ограничения: пересекающиеся подсети площадок при глобальной карте, перезапуск Xray при изменении состава, DNS не разделяется по squad'ам, отключённый пользователь не может подключиться заново, но открытая сессия живёт до обрыва, потолок 1000 пользователей (ADOP-07)
**Plans**: TBD
**Research flag**: YES — rootless `.build` + oneshot + timer под SELinux enforcing, LDAPS к AD и loopback к Panel без AVC, `microdnf` в пиненном Rocky minimal
**Hard gate (из Phase 8, допущение A1)**: первый e2e на живом Samba AD DC проверяет, что paged-control приходит в каждом ответе, включая последнюю страницу с пустым cookie, до того как включается любой таймер с `apply: true` (строгий paging из 08-02 иначе прерывает каждый прогон); там же проверяются hostname-check при TLS и `OPT_X_TLS_PROTOCOL_MIN`; там же проверяется форма ответа `DELETE /api/users/{uuid}` (допущение A9 из 08-04)
**Обязанность Phase 9 (из 08-05)**: сборка образа синхронизации кладёт рядом с пакетом байт-в-байт копию `plugins/module_utils/lan_rules.py` с проверкой идентичности (LSQ-06; без неё `rules.load()` прерывает прогон с SyncAbort `config`), и docstring `lan_rules.py` исправляется: копию кладёт сборка образа Phase 9, а не Phase 8
**Документация (ADOP-07, из ревью Phase 8)**: `held_manual` удерживает имя, допуск now+60s для `expireAt` в длинном прогоне, длительность прогона

## Progress

**Execution Order:**
Phases execute in numeric order: 6 → 7 → 8 → 9

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 1. Rootless-фундамент и тестовый стенд | v1.0 | 12/12 | Complete | 2026-11-25 |
| 2. Panel за Traefik с защищённым входом | v1.0 | 12/12 | Complete | 2026-11-28 |
| 3. Нода с Reality self-steal и авто-регистрацией | v1.0 | 16/16 | Complete | 2026-11-29 |
| 4. Доступ в LAN для доверенного squad'а | v1.0 | 4/4 | Complete | 2026-11-29 |
| 5. Эксплуатация, hardening и готовность к публикации | v1.0 | 18/18 | Complete | 2026-12-05 |
| 6. Спайк и фиксация дизайна (гейт) | v1.1 | 11/11 | Complete    | 2026-12-09 |
| 7. LAN-доступ по squad'ам на ноде | v1.1 | 14/14 | Complete    | 2026-12-11 |
| 8. Ядро синхронизации с AD | v1.1 | 8/8 | Complete    | 2026-12-15 |
| 9. Развёртывание синхронизации, интеграция и документация | v1.1 | 0/? | Not started | - |

## Backlog

### Phase 999.1: Откат после повторного прогона частично упавшего обновления (WR-05) (BACKLOG)

**Goal:** [Captured for future planning] Повтор `panel.yml` после частично упавшего обновления нескольких образов Panel не должен перезаписывать `previous`/`predump` в `image-tags.yml`, иначе `rollback.yml` вернёт на новый backend и дамп после миграции. Источник: Phase 5 code review WR-05 (`.planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-REVIEW.md`).

- Код: `roles/podman_rootless/tasks/image_state.yml:61-64`, `roles/backup/tasks/pre_update.yml:24-39`.
- Сценарий: поднять backend+subscription, прогон падает после перерисовки unit backend и миграции БД; повтор записывает `previous={backend: новый, ...}` и новый predump после миграции. Обновление одного образа не затронуто.
- Исправление: не трогать `previous`/`predump`, пока обновление не завершено (или сливать `previous` по ключам только при `deployed[k] == current[k]`); не снимать новый дамп-источник отката при повторе; задокументировать «первый дамп обновления — источник отката» в `docs/en` и `docs/ru` `backup-restore-upgrade.md`.
- Тест: VM-кейс — обновление двух образов, принудительный сбой после первого unit, повтор, откат, проверка исходных тегов и первого дампа.

**Requirements:** TBD
**Plans:** 0 plans

Plans:
- [ ] TBD (promote with /gsd:review-backlog when ready)

### Phase 999.2: Follow-up — Phase 05 deferred UAT follow-up: Test 1 (BACKLOG)

**Goal:** Resolve the UAT checkpoint deferred during Phase 05 verification
**Source phase:** 05
**Deferred at:** 2026-12-05 during /gsd:verify-work 05 session completion
**Follow-ups:**
- [ ] Test 1: хука пока нет, тест нужно отложить (deferred 2026-12-05) — реальный сертификат Let's Encrypt на реальном DNS (Panel и нода) и доставка оповещения `xvpn-cert-check` на реальный webhook (`xvpn_notify_webhook_url`) при временно поднятом `xvpn_notify_cert_warn_days`; см. `05-UAT.md`.

**Requirements:** TBD
**Plans:** 0 plans

Plans:
- [ ] TBD (promote with /gsd:review-backlog when ready)
