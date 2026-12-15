# Phase 8: Ядро синхронизации с AD - Context

**Gathered:** 2026-12-14
**Status:** Ready for planning

<domain>
## Phase Boundary

Логика синхронизации AD → Panel как самостоятельная Python-программа (stdlib + `python3-ldap`), которая работает без Ansible: чтение AD по LDAPS, полный жизненный цикл пользователей Panel (создание, точное членство в управляемых squad'ах, отключение, возврат, удаление через N дней), защиты от потери данных, dry-run по умолчанию, обновление LAN-правил на профилях нод одним PATCH и команда `explain <user>`. Всё доказывается юнит-тестами на фейковых LDAP и Panel.

Не входит в фазу (Phase 9): Quadlet `.build`/`.container`/`.timer`, Podman secrets, роль Ansible, webhook `notify`, запуск из playbook, e2e с Samba AD на VM-тире, документация en/ru.

Требования: ADS-01..08, SAFE-01, SAFE-03, SAFE-04, ADOP-05. **SAFE-02 снят решением пользователя (D-11).**

</domain>

<decisions>
## Implementation Decisions

### Решения, которые эта фаза не пересматривает (ROADMAP v1.1, 06-FINDINGS.md, Phase 7)
- LDAP-клиент — `python3-ldap` 3.4.7 из AppStream EL10; клиент Panel — stdlib `urllib` (свой, `module_utils/remnawave.py` не импортируется — он тянет `ansible.module_utils`). Без pip, `ldap3`, `requests`, sssd/Kerberos.
- LDAPS с проверкой CA (`OPT_X_TLS_CACERTFILE`); отказ при чужом CA. Paging до финального cookie. Вложенные группы раскрываются **на клиенте** рекурсивным чтением `member` (защита от циклов); серверный `LDAP_MATCHING_RULE_IN_CHAIN` (1941) не используется. Отключённые учётки отсекаются битовым UAC-фильтром 803 (подтверждён на Samba) или эквивалентной проверкой `userAccountControl`.
- Метка владения: тег `AD_SYNC`; `description` = `ad:guid=<objectGUID>;off=<ISO>` (до 2000 символов подтверждено). Ключ адресации пользователя Panel — числовой `id`. Переименование в AD = удаление + создание (PATCH username не меняет username в 3.4.11).
- Чтение пользователей Panel: `GET /api/users/stream` (курсор `cursor`, `hasMore`/`nextCursor`) — как в `remnawave_lan_squad_members`; фильтр по тегу `AD_SYNC` допустим. Оба способа (`start/size` и stream) подтверждены токеном синхронизации.
- Управляемый набор squad'ов = squad'ы из обеих карт (VPN-группы и LAN-группы, D-04); остальные squad'ы пользователя сохраняются read-modify-write `activeInternalSquads` (C8).
- В профилях синхронизация меняет **только** массивы `user` правил `xvpn-lan:*`, вычисленные той же функцией, что у playbook (`lan_rules.lan_user_rules`/`apply_user_lists`, sentinel `xvpn:noone`, сортировка), повторное чтение перед PATCH, один PATCH на профиль и только при реальном изменении (ADS-08, C6). DNS, outbounds, own BLOCK, finalRules, инбаунды и ключи не трогаются.
- В `user`-списки попадают все члены squad'а независимо от статуса (Phase 7 D-08): disable/enable/expire не перезапускают Xray.
- Токен синхронизации — ровно `users:*`, `internal-squads:read`, `config-profiles:read`, `config-profiles:write`.
- Чистое ядро `reconcile(ad_state, panel_state, now, config) -> actions` без I/O; LDAP и Panel — тонкие края; локального файла состояния нет (всё восстановимо из Panel: тег + description).
- Блокировка перекрытия прогонов (`flock`) — забота юнита Phase 9, не ядра.

### Маппинг AD → Panel
- **D-01:** username в Panel = `sAMAccountName`, приведённый к нижнему регистру, точки заменяются на `_`. Если результат не проходит правила Panel (3–36 символов, `^[a-zA-Z0-9_-]+$`; например кириллица или короче 3), пользователь не создаётся и попадает в отчёт как ошибка с GUID; прогон продолжается. — **Reversibility:** costly — смена правила нормализации меняет username существующих пользователей, а переименование = удаление + создание (новые ссылки подписки).
- **D-02:** Доступ к VPN дают **отдельные VPN-группы**. Карта «группа AD → LAN-squad'ы» только добавляет LAN-squad'ы тем, кто уже проходит через VPN-группу. Член LAN-группы без VPN-группы не создаётся и попадает в отчёт. (Совпадает с Phase 7 D-09: базовый squad даёт ноды, LAN-squad'ы — подсети.) — **Reversibility:** costly — публичная схема конфига синхронизации.
- **D-03:** Группы в конфиге задаются **полным DN** (и VPN-группы, и ключи LAN-карты). DN, которого нет в AD (или который не читается), прерывает прогон до записей (SAFE-01). Сравнение DN нормализованное (регистр, пробелы вокруг `,`/`=`) — точные правила выбирает планировщик.
- **D-04:** Базовый squad — **свой у каждой VPN-группы**: карта `DN VPN-группы → [squad'ы]`, той же формы, что LAN-карта `DN группы → [squad'ы]`. Пользователь получает объединение squad'ов всех своих VPN- и LAN-групп. При старте прогона проверяется, что все squad'ы из обеих карт существуют в Panel, а у базовых squad'ов есть хотя бы один инбаунд (иначе пользователь не сможет подключиться) — fail до записей. — **Reversibility:** costly — публичная схема конфига.
  ```json
  {
    "vpn_groups": {"CN=VPN-Users,OU=Groups,DC=corp,DC=example": ["vpn-all"]},
    "squad_groups": {"CN=LAN-HQ,OU=Groups,DC=corp,DC=example": ["lan-hq"]}
  }
  ```
  (иллюстрация формы; точные имена ключей выбирает планировщик)
- **D-05:** Коллизия имён после нормализации (два разных GUID → один username, например `i.ivanov` и `i_ivanov`) или недопустимое имя: **все** конфликтующие AD-пользователи пропускаются (не создаются) и попадают в отчёт с GUID; уже существующий AD_SYNC-пользователь с одним из этих GUID остаётся как есть (не отключается и не меняется из-за коллизии). Прогон продолжается. Пользователь Panel без метки `AD_SYNC` с тем же username — конфликт в отчёте, не трогается (ADS-06).

### Жизненный цикл
- **D-06:** Синхронизация включает обратно **только** тех, кого отключила сама (в `description` есть `off=`). Пользователь AD_SYNC, отключённый вручную в Panel (нет `off=`), остаётся отключённым, попадает в отчёт, срока удаления у него нет и синхронизация его не удаляет (SAFE-03). Это «стоп-кран» админа без правки AD.
- **D-07:** Срок удаления N по умолчанию **30 дней**; `0` = никогда не удалять (только отключать). Отсчёт от метки `off=` в description. Перевод часов назад не вызывает удаления (`off` в будущем относительно `now` = не истёк; SAFE-03). — **Reversibility:** reversible.
- **D-08:** `accountExpires` → `expireAt` пользователя Panel (ADS-07); не задан (0 или `0x7FFFFFFFFFFFFFFF`) → бессрочно (дальняя дата). Истёкший `accountExpires` при активной учётке в VPN-группе **не считается уходом**: только `expireAt`, Panel сама переводит в EXPIRED, синхронизация не отключает и не удаляет; продление срока в AD возвращает доступ следующим прогоном. Новый пользователь с уже истёкшим `accountExpires` не создаётся (в отчёт).
- **D-09:** При отключении ушедшего (вышел из VPN-групп или отключён в AD) управляемые squad'ы **не снимаются** до удаления: disable не меняет `user`-списки и не перезапускает Xray; вернувшийся до срока получает те же squad'ы без рестарта. Списки меняются при удалении пользователя (и при изменении членства активных). Возврат = enable тем же `id`, `off=` удаляется из description, старая ссылка подписки сохраняется (ADS-05).

### Защиты
- **D-10:** SAFE-01 без изменений: ошибка LDAP, неполный paging (нет финального cookie), size limit, отсутствующий/нечитаемый DN группы или **пустая** сопоставленная VPN-группа прерывают прогон до любой записи с ненулевым кодом выхода и сообщением (оповещение через webhook подключает Phase 9). Неожиданная форма ответа Panel API также прерывает прогон до записей (строгий разбор, см. D-12).
- **D-11:** **Порог массовых отключений/удалений (SAFE-02) убран совсем** — решение пользователя (2026-12-14): override и пороги признаны оверинжинирингом. Защита от потери данных держится на SAFE-01, 30 днях отключения до удаления (отключение обратимо следующим прогоном, та же ссылка), dry-run по умолчанию и удалении только своих (SAFE-03). Kill-switch-файла тоже нет. REQUIREMENTS.md (SAFE-02) и критерий 4 Phase 8 в ROADMAP.md обновлены этим же коммитом. — **Reversibility:** reversible — порог можно добавить позже в `reconcile` без смены схемы.
- **D-12:** Проверки версии Panel нет: токен остаётся с четырьмя scope'ами (без `system:read`). Версию обеспечивает playbook той же коллекции; расхождение контракта ловится строгим разбором ответов (обязательные ключи и типы), что прерывает прогон до записей.

### CLI, конфиг и отчёт
- **D-13:** Запись включается **полем конфига** (`apply`, по умолчанию `false` → dry-run; в Phase 9 это переменная роли). Флаг CLI `--dry-run` делает любой прогон пробным независимо от конфига (внеочередной dry-run ADOP-04). Флага, включающего запись вопреки конфигу, нет. Dry-run идёт тем же кодом (тот же `reconcile`, исполнитель действий в режиме «только печать») (SAFE-04).
- **D-14:** `explain <user>` = полный dry-run (чтение AD и Panel, тот же `reconcile`) с фильтром вывода по одному пользователю. Пользователь задаётся по `sAMAccountName` или username Panel. Вывод: через какие группы (с цепочкой вложенности) он получает каждый squad, текущее состояние в Panel (id, статус, squad'ы, метка, off=), что сделает следующий прогон и почему (включая конфликты, D-05/D-06/D-08). Ничего не пишет.
- **D-15:** username разрешено выводить в stdout/journald на Panel-хосте (план изменений, конфликты, explain). В лог никогда не попадают пароль bind, токен, ссылки подписки (shortUuid/subscription URL). В webhook (Phase 9) — только счётчики.
- **D-16:** Конфиг — **JSON** (stdlib, без PyYAML; в Phase 9 Ansible рендерит через `to_nice_json`). Отчёт — читаемый текст по умолчанию; флаг `--json` даёт машиночитаемый отчёт (план/результат по действиям, счётчики created/disabled/enabled/deleted/squads_changed/profiles_patched/conflicts/errors), который Phase 9 использует для playbook-отчёта и webhook. Секреты (пароль bind, токен Panel) читаются из файлов по путям из конфига (готовность к Podman secret в Phase 9), не из аргументов и не из JSON-конфига.

### Решения после исследования (plan-phase, 2026-12-14)
- **D-17:** Существующий активный AD_SYNC-пользователь с уже истёкшим `accountExpires`: Panel отклоняет `PATCH expireAt` в прошлом, поэтому `expireAt` однократно зажимается до `now + 60 s` (Panel сама переводит в EXPIRED); в отчёте отметка `expire_clamped`. Уходом это не считается (D-08 в силе). — **Reversibility:** reversible.
- **D-18:** Переименование в AD (тот же `objectGUID`, новое имя): старая запись Panel удаляется **в том же прогоне** перед созданием новой (действие `rename`); новая ссылка подписки — задокументированное следствие. Две живые записи с одним GUID не допускаются. Это **явное исключение из SAFE-03 и критерия 3 ROADMAP** (подтверждено пользователем 2026-12-14): удаляется только своя запись `AD_SYNC` с тем же GUID, без ожидания N дней и независимо от `off=`, и в том же прогоне создаётся заново; запись, отключённая вручную (DISABLED без `off=`), не переименовывается (D-06). — **Reversibility:** costly — удаление необратимо (новая ссылка подписки).
- **D-19:** Участник сопоставленной группы, чей DN не читается (нет прав или объект не существует), **прерывает прогон до записей** (fail closed, как D-03/D-10). Исключение — `foreignSecurityPrincipal` (пропускается с warning). — **Reversibility:** reversible.

- **D-20:** Метка хранит имя из AD: description = `ad:guid=<GUID>;name=<нормализованный username из AD>[;off=<ISO>]`. `rename` (D-18) срабатывает **только** когда нормализованное имя из AD отличается от `name=` в метке (настоящее переименование в AD). Username записи в Panel, отличный от `name=` при неизменном имени в AD (ручная правка админа, в т.ч. только регистр), **не трогается** и попадает в отчёт (finding `panel_renamed`); никаких DELETE/POST. Запись без `name=` (созданная до D-20) получает `name=` одним PATCH description без rename. Решение пользователя 2026-12-15. — **Reversibility:** costly — формат метки публичный (меняется ADS-02).

### Claude's Discretion
- Раскладка кода: каталог пакета (research предлагал `files/xvpn_ad_sync/`), точка входа (`python3 -m ...`), подкоманды (`run`, `explain`), коды выхода.
- Как `lan_rules.py` попадает в пакет синхронизации (вендор-копия с проверкой идентичности в тесте, симлинк или импорт по пути) — главное, одна функция для playbook и синхронизации (LSQ-06).
- Точные имена ключей JSON-конфига и формат текстового отчёта.
- Фейковый LDAP (интерфейс над `ldap`-объектом или абстракция источника) и расширение `tests/unit/fake_panel.py` под users CRUD/actions; тесты на stdlib `unittest`, как в v1.0.
- Порядок действий внутри прогона (сначала чтение и валидация всего, потом записи; профили — после изменений членства) и поведение при частичной ошибке записи посреди прогона (level-triggered: следующий прогон доводит).
- Форма `expireAt` для «бессрочно» (дальняя дата) и конвертация FILETIME `accountExpires`.
- Как исключать отключённых: серверный фильтр 803 или клиентская проверка UAC (оба допустимы; отключённый не должен создаваться и должен считаться ушедшим).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Требования и дизайн
- `.planning/REQUIREMENTS.md` — ADS-01..08, SAFE-01/03/04, ADOP-05 (SAFE-02 снят, D-11); Out of Scope (нет усыновления без метки, нет двусторонней синхронизации, нет `ldap3`/pip)
- `.planning/ROADMAP.md` §Phase 8 — цель и критерии успеха
- `.planning/research/SUMMARY.md` — конфликты C1, C4, C5, C6, C8, C10, C11, C12; раздел стека синхронизации (python-ldap, urllib, `users/stream`, `POST /api/users` поля)
- `.planning/research/PITFALLS.md` — PITFALLS 5 (пустой/частичный LDAP → массовое отключение), 6, 7, 14, 19
- `.planning/research/ARCHITECTURE.md` — владение правилами (sync владеет только `user`-массивами `xvpn-lan:*`), чистое ядро reconcile
- `.planning/research/STACK.md` — Panel API контракт для пользователей и squad'ов

### Доказательства спайка (Phase 6)
- `.planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-FINDINGS.md` — C1 (ключ `id`, rename = delete+create), C10 (scope'ы, `users_list_endpoint: both`, description 2000, тег AD_SYNC), C5 (LDAPS+CA, paging 500/1209, 803 ок, 1941 нестабилен → клиентское раскрытие), disable не рвёт открытую сессию
- `.planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-CONTEXT.md` — решения спайка

### Phase 7 (общая функция правил)
- `.planning/phases/07-lan-dostup-po-squad-am-na-node/07-CONTEXT.md` — D-05 (схема `xvpn_lan_squads`), D-08 (все члены независимо от статуса), D-09 (LAN-squad'ы — метки)
- `plugins/module_utils/lan_rules.py` — `lan_user_rules`, `apply_user_lists`, `invariant_problems`, SENTINEL, MEMBER_CEILING, `xray_client_key`
- `plugins/modules/remnawave_lan_squad_members.py` — чтение пользователей через `users/stream` (курсор `cursor`), образец для клиента синхронизации

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `plugins/module_utils/lan_rules.py` (stdlib-only, 414 строк): вычисление `user`-списков и применение к профилю — синхронизация обязана использовать её, а не копировать логику.
- `extensions/molecule/shared/files/xvpn_spike_ldap.py`: спайковый python-ldap хелпер (LDAPS bind с CA, paged results, чтение `objectGUID`/`accountExpires`) — образец, не продуктовый код.
- `tests/unit/fake_panel.py`: фейковая Panel для юнит-тестов модулей — расширить под users create/update/actions/delete и config-profiles для синхронизации.
- `tests/unit/test_lan_rules.py`, `test_lan_squad_members.py`, `test_spike_ldap.py`: стиль тестов (stdlib unittest, mutation-проверки).
- `plugins/module_utils/remnawave.py`: знание контракта Panel 3.4.11 (заголовки, ошибки) — переиспользовать знание, не файл.

### Established Patterns
- Модули v1.0/v1.1: stdlib unittest + фейковая Panel; секреты не попадают в вывод; строгая проверка ответов API.
- Phase 7: одна функция вычисления списков для playbook и синхронизации; сортировка и sentinel; PATCH только при реальном изменении.

### Integration Points
- Panel API 3.4.11: `/api/users/stream`, `POST /api/users`, `PATCH /api/users`, actions enable/disable, `DELETE /api/users/{id}` (адресация по `id`), `/api/internal-squads` (squad'ы и их инбаунды), `/api/config-profiles` (read + PATCH).
- Phase 9 упаковывает пакет в образ (`.build` на Rocky minimal + `python3-ldap`), рендерит JSON-конфиг, передаёт секреты файлами и подключает webhook по `--json`-отчёту.

</code_context>

<specifics>
## Specific Ideas

- Пользователь считает пороги с override оверинжинирингом: предпочитать простые защиты, которые прямо закрывают реальный сценарий, а не страховку поверх страховки.
- Ручной disable в Panel — штатный «стоп-кран» администратора; синхронизация его уважает.

</specifics>

<deferred>
## Deferred Ideas

- Порог массовых отключений/удалений с разовым override (бывший SAFE-02) — снят; при необходимости вернуть как простую настройку в `reconcile`.
- Настраиваемый атрибут username (UPN и др.) — не нужен сейчас (D-01).
- Суффикс из GUID при коллизии имён — отклонён в пользу пропуска + отчёта (D-05).

</deferred>

---

*Phase: 08-yadro-sinhronizatsii-s-ad*
*Context gathered: 2026-12-14*
