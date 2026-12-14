# Phase 8: Ядро синхронизации с AD - Research

**Researched:** 2026-12-14
**Domain:** Python-программа синхронизации AD -> Remnawave Panel 3.4.11 (python-ldap 3.4.7 из AppStream EL10 + stdlib urllib), чистое ядро `reconcile`, фейковые LDAP и Panel для юнит-тестов
**Confidence:** HIGH по контракту Panel 3.4.11 (исходники backend по тегу прочитаны в этой сессии) и по коду репозитория (прочитан); MEDIUM по поведению python-ldap/Samba в краевых случаях paging (не проверялось в этой сессии, python-ldap в dev-контейнере не установлен)

> Методология: прочитаны 08-CONTEXT.md, 06-FINDINGS.md, `plugins/module_utils/lan_rules.py`, `plugins/modules/remnawave_lan_squad_members.py`, `plugins/modules/remnawave_config_profile.py` (ветка squads), `plugins/module_utils/remnawave.py`, `tests/unit/fake_panel.py`, `extensions/molecule/shared/files/xvpn_spike_ldap.py`, research v1.1 (SUMMARY/PITFALLS/STACK), и по тегу `3.4.11` репозитория remnawave/backend: `create-user.command.ts`, `update-user.command.ts`, `get-users-stream.command.ts`, `disable-user.command.ts`, `delete-user.command.ts`, `users.schema.ts`, `extended-users.schema.ts`, `status.constant.ts`, `internal-squad.schema.ts`, `src/modules/users/users.service.ts`. Seam-кэш `research-plan`/`research-store` не использовался (источники прочитаны напрямую). Внешних пакетов (pip/npm) фаза не добавляет: `python3-ldap` ставится RPM из AppStream, `package-legitimacy` не применим.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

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

### Claude's Discretion

- Раскладка кода: каталог пакета (research предлагал `files/xvpn_ad_sync/`), точка входа (`python3 -m ...`), подкоманды (`run`, `explain`), коды выхода.
- Как `lan_rules.py` попадает в пакет синхронизации (вендор-копия с проверкой идентичности в тесте, симлинк или импорт по пути) — главное, одна функция для playbook и синхронизации (LSQ-06).
- Точные имена ключей JSON-конфига и формат текстового отчёта.
- Фейковый LDAP (интерфейс над `ldap`-объектом или абстракция источника) и расширение `tests/unit/fake_panel.py` под users CRUD/actions; тесты на stdlib `unittest`, как в v1.0.
- Порядок действий внутри прогона (сначала чтение и валидация всего, потом записи; профили — после изменений членства) и поведение при частичной ошибке записи посреди прогона (level-triggered: следующий прогон доводит).
- Форма `expireAt` для «бессрочно» (дальняя дата) и конвертация FILETIME `accountExpires`.
- Как исключать отключённых: серверный фильтр 803 или клиентская проверка UAC (оба допустимы; отключённый не должен создаваться и должен считаться ушедшим).

### Deferred Ideas (OUT OF SCOPE)

- Порог массовых отключений/удалений с разовым override (бывший SAFE-02) — снят; при необходимости вернуть как простую настройку в `reconcile`.
- Настраиваемый атрибут username (UPN и др.) — не нужен сейчас (D-01).
- Суффикс из GUID при коллизии имён — отклонён в пользу пропуска + отчёта (D-05).

</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| ADS-01 | LDAPS с проверкой CA, вложенные группы на клиенте, флаг disabled, paging | Раздел «AD: чтение» (подключение, strict paging, ranged `member`, клиентское раскрытие с цепочками, UAC `0x2`), фейк на уровне `conn` для paging |
| ADS-02 | Создание в Panel: тег `AD_SYNC`, `ad:guid=...`, базовый squad | Контракт `POST /api/users` (раздел «Panel API»), кодек description, правила D-01/D-04/D-05 |
| ADS-03 | Точное членство в управляемых squad'ах, ручные squad'ы сохраняются | Управляемый набор M = squad'ы обеих карт; `new = (current - M) + desired`; `PATCH activeInternalSquads` — полная замена (контракт) |
| ADS-04 | Ушедший отключается в том же прогоне, удаляется через N дней | Таблица правил reconcile; ВАЖНО: disable только через `POST /actions/disable` (PATCH `status: DISABLED` — no-op для EXPIRED/LIMITED, см. «Находки») |
| ADS-05 | Возврат до срока: тот же `id`, старая ссылка | enable -> очистка `off=`; порядок операций и восстановление после частичного сбоя |
| ADS-06 | Только с меткой `AD_SYNC`; без метки с тем же именем — конфликт | Владение = тег `AD_SYNC` И разбираемый `ad:guid=`; чужой/битый маркер — в отчёт, не трогать |
| ADS-07 | `expireAt` из `accountExpires` | FILETIME-конвертация; ВАЖНО: `PATCH expireAt` в прошлом отклоняется Panel (см. «Находки» и Open Question 1) |
| ADS-08 | Один PATCH на профиль при реальном изменении, те же списки, что у playbook | Профили находятся по правилам `xvpn-lan:*`, списки считаются `lan_rules`, защита от затирания чужих правил (см. «Профили») |
| SAFE-01 | Ошибка LDAP/неполный paging/size limit/пустая группа — abort до записи | Исключения `AdAbort`, строгий paged-цикл, порядок «читать всё -> валидировать -> писать» |
| SAFE-03 | Удаляет только свои, отключённые синхронизацией, по сроку; часы назад не удаляют | Условия удаления в таблице правил, инъекция `now`, тесты на `off` в будущем |
| SAFE-04 | Dry-run по умолчанию, тот же код, печатает план | Исполнитель действий в двух реализациях за одним интерфейсом, `apply=false` по умолчанию |
| ADOP-05 | `explain <user>` | Модель «причина» в результате `reconcile` + цепочки вложенности из раскрытия групп |
</phase_requirements>

## Summary

Фаза строит автономную Python-программу (stdlib + `python3-ldap`), у которой чистое ядро `reconcile(ad_state, panel_state, now, config) -> actions` не делает I/O, а края (LDAP, Panel, исполнитель) тонкие и заменяются фейками. Вся «опасная» логика (владение, жизненный цикл, коллизии, expireAt, управляемые squad'ы) живёт в ядре и проверяется таблицами сценариев; LAN-списки профилей считаются единственной функцией `lan_rules` (`lan_user_rules` + `apply_user_lists`), которую использует и playbook. Новых внешних зависимостей нет.

Чтение исходников backend 3.4.11 показало пять фактов, которых нет в CONTEXT и которые меняют реализацию (раздел «Находки»): (1) `PATCH status: DISABLED` не отключает EXPIRED/LIMITED-пользователя, отключать нужно через `POST /api/users/{id}/actions/disable`; (2) `enable`/`disable` на пользователе, уже находящемся в целевом статусе, возвращают ошибку, поэтому вызывать их нужно только при несовпадении статуса; (3) `PATCH expireAt` в прошлом отклоняется контрактом, значит D-08 («только `expireAt`») для уже истёкшей учётки нельзя исполнить буквально; (4) `apply_user_lists` затирает sentinel'ом правила, для которых не передан список, поэтому профили надо обновлять списками для ВСЕХ `xvpn-lan:*` правил профиля, а не только для squad'ов из карты синхронизации; (5) Samba отдаёт `member` целиком, а AD режет по 1500 значений (`member;range=0-1499`), поэтому клиент обязан понимать оба формата.

**Primary recommendation:** пакет `files/xvpn_ad_sync/` (stdlib + ленивый `import ldap`), LDAP-слой за интерфейсом «источник каталога» с paged-bulk чтением пользователей и базовыми чтениями групп, Panel-слой за интерфейсом клиента, исполнитель `Apply`/`DryRun` за одним протоколом; `lan_rules.py` грузится по пути (без копии в репозитории); тесты на stdlib `unittest` с расширенным `FakePanel` и in-process фейками LDAP на двух уровнях (источник каталога для сценариев, `conn` для paging/ranged).

## Находки, уточняющие CONTEXT (читать планировщику первыми)

| # | Находка | Источник | Последствие для плана |
|---|---------|----------|------------------------|
| F1 | В `updateUser` поле `status` вынимается из dto и применяется только двумя переходами: `ACTIVE` <- не-ACTIVE и `DISABLED` <- ACTIVE. `PATCH status: DISABLED` для пользователя EXPIRED или LIMITED ничего не меняет | `users.service.ts` строки 140-180 (3.4.11): `status,` в деструктуризации и `if (user.status === 'ACTIVE' && status === 'DISABLED')` [VERIFIED: raw.githubusercontent.com/remnawave/backend/3.4.11/src/modules/users/users.service.ts] | Отключать только `POST /api/users/{id}/actions/disable` (`disableUser` ставит DISABLED из любого не-DISABLED статуса). Включать можно `POST .../actions/enable` или `PATCH status: ACTIVE` |
| F2 | `disableUser` на DISABLED -> `USER_ALREADY_DISABLED`, `enableUser` на ACTIVE -> `USER_ALREADY_ENABLED` (ошибки) | там же, строки 395-445 [VERIFIED] | Вызывать action только когда статус отличается; в тестах FakePanel возвращает ошибку на повтор (мутация: пропустить проверку статуса -> тест падает) |
| F3 | `PATCH expireAt` проходит `.refine((date) => date > new Date(), { error: 'Expiration date cannot be in the past' })`; у `POST` такого refine нет | `update-user.command.ts`, `create-user.command.ts` [VERIFIED: contract at tag 3.4.11] | D-08 для существующего пользователя с истёкшей учёткой AD требует решения (Open Question 1). Рекомендация: зажим `max(desired, now + 60 s)` ровно один раз (см. правило E3) |
| F4 | EXPIRED-пользователь, которому PATCH ставит `expireAt` в будущем и без `status`, автоматически становится ACTIVE (и добавляется на ноды) | `users.service.ts` строки 195-206 [VERIFIED] | Продление срока в AD возвращает доступ следующим прогоном одним `PATCH expireAt`, отдельный enable не нужен (подтверждает D-08) |
| F5 | `apply_user_lists(config, lists)` для каждого правила `xvpn-lan:*` берёт `by_tag.get(tag, [])`: правило, чей squad не передан, получает sentinel (доступ в LAN пропадает) | `lan_rules.py` `apply_user_lists` (строка 225) [VERIFIED: прочитан] | Списки считать для ВСЕХ ruleTag профиля, а не для карты синхронизации. Для тега без однозначного squad'а в Panel передавать текущие id правила (sentinel -> `[]`), иначе `_sorted_ids` падает на `int("xvpn:noone")` |
| F6 | AD возвращает `member` порциями (`member;range=0-1499`, MaxValRange 1500), Samba `ranged_results` отдаёт диапазоны только по явному запросу диапазона и иначе все значения | MS-ADTS range retrieval [CITED: learn.microsoft.com/openspecs/windows_protocols/ms-adts/e27b48db-6f82-44cd-9038-2e54f790cc1f]; Samba [CITED: lists.samba.org samba-cvs 2007-12 r26244, bugzilla 11838: `range` только в нижнем регистре] | Клиент запрашивает `member`, принимает ключ `member` ИЛИ `member;range=a-b` (регистронезависимо), при `b != *` запрашивает `member;range=(b+1)-*`; тест с обоими форматами |
| F7 | Спайковый `paged_search` считает отсутствие paged-control в ответе концом результата | `xvpn_spike_ldap.py` `paged_search`: `if not cookies or not cookies[0]: break` [VERIFIED: прочитан] | В продукте отсутствие control в ответе = abort (SAFE-01), иначе усечённый ответ примет вид полного (см. Pitfall 2) |
| F8 | `simple_bind_s(dn, "")` в LDAP — анонимный (unauthenticated) bind, который многие серверы принимают | RFC 4513 §5.1.2 [ASSUMED: общеизвестное поведение, не проверялось в этой сессии] | Конфиг-валидация: пустой пароль из файла = ошибка до подключения |

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Источник истины о пользователях/группах | AD / Samba (LDAPS) | — | Только чтение; синхронизация однонаправленная |
| Нормализация имён, DN, GUID, FILETIME, UAC | Программа синхронизации (чистые функции) | — | Тестируется без LDAP и Panel |
| Решение «что делать» (владение, срок, squad'ы) | Программа синхронизации: `reconcile` | — | Чистое ядро, без I/O; один код для dry-run и apply |
| Хранение состояния синхронизации | Panel (тег `AD_SYNC` + `description`) | — | Локального файла нет (CONTEXT); состояние восстановимо |
| Исполнение записей пользователей | Panel API (`/api/users*`) | — | Токен с 4 scope'ами |
| LAN-правила на нодах | Panel config-profile (`user` массивы `xvpn-lan:*`) | Xray на ноде (рестарт ~0.12 с) | Sync владеет только `user`-массивами; вычисляет общая `lan_rules` |
| Блокировка перекрытия, расписание, секреты, webhook | Phase 9 (юнит, Quadlet) | — | Вне фазы |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| python3 | 3.12 на EL10 (на хосте разработки 3.14.4) | Рантайм | [CITED: STACK.md, зеркало Rocky 10: python 3.12.16]. Писать совместимо с 3.9+ (без `match`, `datetime.UTC`; `datetime.timezone.utc`); ISO `Z` разбирать регулярным выражением, не `fromisoformat` (3.9-3.10 не понимают `Z`) |
| python3-ldap (RPM, AppStream EL10) | 3.4.7-1.el10 | LDAPS bind, paged search, чтение групп | [VERIFIED: 06-FINDINGS.md C5 `python3-ldap 3.4.7-1.el10 из AppStream`, `python3_ldap_available: true`, CI-прогон 48234518360]. `import ldap` только лениво внутри `LdapDirectory` (в dev-контейнере модуля нет: `ModuleNotFoundError`, [VERIFIED: выполнено в этой сессии]) |
| stdlib: `urllib.request`, `json`, `argparse`, `re`, `uuid`, `datetime`, `ipaddress`, `unittest` | — | Клиент Panel, CLI, тесты | CONTEXT: без `requests`, `ldap3`, `pip` |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `plugins/module_utils/lan_rules.py` | в репозитории | `lan_user_rules`, `apply_user_lists`, `invariant_problems`, `squad_tag`, `rule_tag_squad`, `normalize`, `SENTINEL`, `MEMBER_CEILING` | Единственная функция LAN-списков для playbook и sync (LSQ-06). Константы [VERIFIED: lan_rules.py:21-24]: `SENTINEL = "xvpn:noone"`, `RULE_TAG_PREFIX = "xvpn-lan:"`, `OUTBOUND_PREFIX = "DIRECT-"`, `MEMBER_CEILING = 1000` |
| `tests/unit/fake_panel.py` | в репозитории | HTTP-фейк Panel | Расширить под users POST/PATCH/DELETE/actions (раздел «Фейки») |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| python-ldap | ldap3 / sssd | Запрещено CONTEXT и REQUIREMENTS (Out of Scope) |
| Свой DN-нормализатор (stdlib) | `ldap.dn.str2dn` | python-ldap нет в dev-контейнере и CI-юнитах; нормализатор нужен чистым ядром и конфиг-валидацией. Собственная функция + тесты; в рантайме можно сверять с `ldap.dn` необязательно |
| Серверный фильтр 803 | Клиентская проверка `userAccountControl & 2` | При bulk-чтении пользователей всё равно приходит `userAccountControl`; клиентская проверка проще и одна для Samba/AD (фильтр 803 подтверждён, но он лишний) |

**Installation:** на целевом образе `dnf install python3 python3-ldap` (Phase 9, `.build`). Для Phase 8 ничего ставить не нужно: юнит-тесты не импортируют `ldap`.

**Version verification:** `python3-ldap 3.4.7-1.el10` подтверждён спайком (06-FINDINGS.md). PyPI/npm не используются.

## Package Legitimacy Audit

Фаза не устанавливает внешних пакетов через pip/npm/cargo. `python3-ldap` — RPM дистрибутива (AppStream EL10), его наличие подтверждено в Phase 6 (`ldap_outcome: ldap-appstream`). `gsd-tools query package-legitimacy check` не применим (нет registry-пакетов).

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
                  JSON config (apply=false by default)         secrets: files (bind pw, panel token)
                                   |
              xvpn_ad_sync run | explain <user> [--dry-run] [--json]
                                   |
        +--------------------------+---------------------------+
        |                                                      |
   AD read (LDAPS, CA verify)                          Panel read (urllib)
   - bind (refuse empty pw)                            - GET internal-squads (names->uuid, inbounds)
   - paged bulk users (strict cookie)                  - GET users/stream (keyset, ALL users)
   - base-read groups, ranged member,                  - GET config-profiles (profiles with xvpn-lan:*)
     client-side recursion + chains
        |  any error / truncated / empty VPN group / unreadable DN
        +----------------> AdAbort -> exit != 0, NOTHING written
        |                                                      |
        +----------------------> validate (D-03, D-04: squads exist, base squads have inbounds)
                                   |
                       reconcile(ad_state, panel_state, now, config)   [pure]
                          -> actions[] + reasons + conflicts + warnings
                                   |
                  +----------------+-----------------+
                  | DryRun executor (print plan)      | Apply executor (HTTP writes)
                  +----------------+-----------------+
                                   |   order: delete -> create -> disable -> enable/update
                       users after (apply: re-read; dry-run: projection with synthetic ids)
                                   |
                  profiles step: for each profile with xvpn-lan:* rules
                  lists = lan_user_rules(users_after, ...) -> apply_user_lists -> compare
                  -> exactly 1 PATCH /api/config-profiles if lists differ, else 0
                                   |
                         report (text | --json), exit code
```

### Recommended Project Structure
```
files/xvpn_ad_sync/            # Claude's Discretion; research предлагает этот каталог
├── __init__.py
├── __main__.py                # python3 -m xvpn_ad_sync (PYTHONPATH=files)
├── cli.py                     # argparse: run / explain, --config, --dry-run, --json
├── config.py                  # загрузка и строгая валидация JSON, чтение секретов из файлов
├── rules.py                   # загрузчик lan_rules.py по пути (см. Pattern 6)
├── dn.py                      # normalize_dn (stdlib)
├── ad.py                      # чистые помощники (guid, FILETIME, UAC, range-key) + LdapDirectory (lazy import ldap)
├── model.py                   # AdUser, PanelUser, Action (dataclass)
├── reconcile.py               # чистое ядро + проекция пользователей + профили
├── panel.py                   # urllib-клиент, строгий разбор ответов
├── runner.py                  # read -> validate -> reconcile -> execute -> profiles -> report
└── report.py                  # text/--json, экранирование управляющих символов, редактирование секретов
tests/unit/test_ad_sync_*.py   # reconcile, helpers, ad_source (fake conn), panel, runner scenarios, cli
tests/unit/fake_ldap.py        # FakeDirectory (уровень источника) и FakeConn (уровень python-ldap API)
```

### Pattern 1: Чистое ядро и модель данных
**What:** `reconcile` получает неизменяемые данные и возвращает список `Action` с причиной; никакого `datetime.now()` внутри.
**Данные:**
- `AdUser`: `guid` (str, нижний регистр), `sam`, `username` (нормализованное или `None`), `name_error`, `enabled`, `expires` (aware `datetime` или `None`), `chains` (`{root_group_dn_norm: [dn, ...]}` кратчайшая цепочка `группа -> ... -> пользователь`).
- `present` = пользователи, которые в >=1 VPN-группе и `enabled`. Входит в `present` и пользователь с недопустимым/коллизионным именем (D-05: его существующая запись не отключается).
- `PanelUser`: строго разобранные `id:int`, `username`, `status`, `expireAt`, `description`, `tag`, `squads:set(uuid)`; `shortUuid`/`subscriptionUrl` в модель НЕ копировать (D-15).
- `Action`: `kind` (`create`, `rename`, `disable`, `enable`, `update`, `delete`, `report`), `user_id`, `payload`, `reason` (строка/ключ причины для explain).

### Pattern 2: Таблица правил reconcile (владение и жизненный цикл)
Владение: запись Panel принадлежит синхронизации, если `tag == "AD_SYNC"` И `description` разбирается регэкспом (Pattern 4). `AD_SYNC` с неразбираемым description — «чужой маркер», в отчёт, не трогать. Два владеемых пользователя с одним GUID — конфликт, оба не трогать.

| # | Условие (владеемая запись, GUID g) | Действие |
|---|------|----------|
| L1 | g in present, имя в Panel != ожидаемому, ожидаемое валидно и без коллизии | `rename` = `delete(id)` затем `create` (CONTEXT: переименование = удаление + создание; Open Question 2 про отсрочку) |
| L2 | g in present, status DISABLED, `off=` есть | возврат: `POST enable`, затем `PATCH description` без `off=` (+ squads/expireAt в том же PATCH) |
| L3 | g in present, status DISABLED, `off=` нет | «ручной стоп-кран»: ничего не менять, в отчёт `held_manual`, срока удаления нет (D-06) |
| L4 | g in present, status ACTIVE/EXPIRED/LIMITED | привести squad'ы (S1) и expireAt (E1-E3); если в description остался `off=` — очистить (догон после частичного сбоя) |
| L5 | g not in present, status != DISABLED | ушедший: `PATCH description` со свежим `off=<now>` (ВСЕГДА перештамповать), затем `POST disable` (D-09: squad'ы не снимать) |
| L6 | g not in present, DISABLED, `off=` есть, `N>0`, `now >= off + N дней` | `DELETE /api/users/{id}` (SAFE-03) |
| L7 | g not in present, DISABLED, `off=` есть, `off > now` | не удалять, предупреждение «часы» (SAFE-03) |
| L8 | g not in present, DISABLED, `off=` нет | `held_manual`, не удалять |
| L9 | g not in present, DISABLED, `off=` есть, срок не вышел или `N=0` | ничего |
| C1 | g in present, записи нет, имя валидно, нет коллизии, нет чужого пользователя с таким username | `create` (если `accountExpires` не в прошлом, иначе отчёт `skipped_expired`) |
| C2 | есть НЕвладеемый пользователь с тем же username (сравнение без учёта регистра) | конфликт в отчёт, не создавать, не менять (ADS-06) |
| C3 | два AD-пользователя с разными GUID -> один username, либо имя не проходит `^[a-zA-Z0-9_-]{3,36}$` | пропуск всех, отчёт с GUID; существующие записи этих GUID без изменений по причине коллизии (D-05) |
| S1 | squad'ы | `new = (current - M) | desired`, `M` = squad'ы обеих карт (uuid); `PATCH activeInternalSquads` только если `new != current` |
| E1 | `expireAt` | `desired = accountExpires` (aware UTC) или `FAR_FUTURE`; PATCH, если отличается (сравнение с точностью до секунды) |
| E2 | `desired > now` | `PATCH expireAt` (F4: EXPIRED -> ACTIVE сам) |
| E3 | `desired <= now` (учётка AD истекла) | PATCH отклонён контрактом (F3). Рекомендация: если Panel `expireAt > now` -> один раз `PATCH expireAt = now + 60 s`; если Panel `expireAt <= now` -> ничего (идемпотентно). `[ASSUMED]` Open Question 1 |

Порядок записей в прогоне: `delete` (включая rename-часть) -> `create` -> leaver-stamp+`disable` -> enable/update. Причина порядка: удаление освобождает username для rename; создание до disable не имеет значения, но удаление идёт раньше, чтобы лимит ceiling считался по итогу.

Восстановление после частичного сбоя (level-triggered, без файла состояния): stamp-перед-disable и enable-перед-очисткой гарантируют, что оборванный прогон оставляет пользователя в состоянии, которое следующий прогон либо добивает, либо оставляет безопасным (ACTIVE + `off=` у ушедшего -> L5 заново; ACTIVE + `off=` у вернувшегося -> L4 очищает). Обратный порядок породил бы DISABLED без `off=`, который выглядит как ручной стоп-кран и никогда не вернётся (L3).

### Pattern 3: AD: чтение (гибрид «bulk paged + base-чтение групп»)
1. Bind: `ldaps://` обязательно (иное = ошибка конфига), CA-файл обязателен, пароль непустой.
2. Bulk-чтение пользователей постранично: `search_ext(user_search_base, SUBTREE, "(&(objectClass=user)(!(objectClass=computer)))", ["sAMAccountName","objectGUID","userAccountControl","accountExpires","objectClass"], serverctrls=[SimplePagedResultsControl(True, page_size, b"")], sizelimit=0)`. Фильтр по `objectClass` вместо `objectCategory=person`: на Samba поведение `objectCategory` не проверялось, а `objectClass` подтверждён спайком (`(objectClass=user)`, 1209 записей, 3 страницы). Компьютеры отсекать клиентски по `objectClass`. Результат: словарь `normalize_dn(dn) -> entry`.
3. Группы: для каждой настроенной группы base-чтение `SCOPE_BASE` (атрибуты `member`, `objectClass`); `NO_SUCH_OBJECT`/нет доступа -> `AdAbort` (D-03). `member` читать с учётом диапазонов (F6). Участник-DN ищется в bulk-словаре, иначе base-чтение (пользователь вне `user_search_base`, вложенная группа); неразрешимый DN -> `AdAbort` (рекомендация, Open Question 3; foreignSecurityPrincipal пропускать с отчётом).
4. Рекурсия: BFS от каждой корневой группы, `visited` по нормализованному DN (защита от циклов), глубина <= 32, цепочки через parent-указатели для `explain`.
5. Пустой VPN-группой считается группа, у которой после раскрытия нет ни одного пользователя, включая отключённых (D-10): `AdAbort`. Пустая LAN-группа — только предупреждение.

Почему гибрид, а не только base-чтение каждого участника: ROADMAP и ADS-01 требуют paged-выдачу и отказ при неполном paging; bulk-чтение пользователей — единственное место, где paging нужен. Цена: читаются все пользователи `user_search_base` (для ~1000 VPN-пользователей и AD из тысяч — секунды; спайк читал 1209 за 3 страницы). `user_search_base` — ключ конфига (по умолчанию `base_dn`), узкий OU уменьшает объём; участники вне него дочитываются base-чтением, поэтому корректность от выбора OU не зависит.

### Pattern 4: Кодек description
```python
# Source: CONTEXT (метка владения); формат подтверждён 06-FINDINGS.md C10 (description_marker_roundtrip, 2000 символов)
import re
_MARK = re.compile(
    r"^ad:guid=([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})"
    r"(?:;off=(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ))?$"
)

def parse_marker(text):
    m = _MARK.match(text or "")
    return None if m is None else (m.group(1).lower(), m.group(2))

def format_marker(guid, off=None):
    return "ad:guid=%s" % guid.lower() + (";off=%s" % off if off else "")
```
Синхронизация владеет всем `description` владеемой записи (перезаписывает целиком). Строго (`$`): допись админа делает запись «чужим маркером» и защищает от неожиданного удаления.

### Pattern 5: Нормализация DN, username, FILETIME, UAC
```python
# username (D-01)
_USER_OK = re.compile(r"^[a-zA-Z0-9_-]{3,36}$")   # [VERIFIED: create-user.command.ts: regex /^[a-zA-Z0-9_-]+$/, min 3, max 36]
def panel_username(sam):
    name = sam.lower().replace(".", "_")
    return name if _USER_OK.match(name) else None

# accountExpires (ADS-07). 0 and 0x7FFFFFFFFFFFFFFF = never [CITED: learn.microsoft.com/windows/win32/adschema/a-accountexpires]
_EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)
def account_expires(raw):
    ticks = int(raw)                     # python-ldap returns bytes: int(b"123") works
    if ticks <= 0 or ticks >= 0x7FFFFFFFFFFFFFFF:
        return None
    try:
        return _EPOCH + timedelta(microseconds=ticks // 10)
    except OverflowError:                # > 9999-12-31 (ticks > 2650467743999999990) [VERIFIED: computed in this session]
        return None
ACCOUNTDISABLE = 0x2                     # userAccountControl bit [CITED: MS UAC flags]
```
`normalize_dn`: разбор RFC 4514 вручную (разделитель `,` и `+` без экранирования, декодирование `\xx` и `\c`, обрезка пробелов вне экранирования, `casefold` типов и значений, повторное каноническое экранирование). D-03 оставляет точные правила планировщику: сравнивать ТОЛЬКО нормализованные DN, хранить исходный DN для вывода. Тесты: регистр, пробелы вокруг `,`/`=`, `\,` против `\2c`, пустой DN -> ошибка конфига.

### Pattern 6: Единая функция LAN-списков и загрузка `lan_rules.py`
`lan_rules.py` — stdlib-only файл; docstring (строка 4-5) прямо называет цель: «Phase 8 vendors it unchanged into the sync image». Рекомендация: НЕ коммитить копию. `rules.py` ищет файл в порядке: `<пакет>/lan_rules.py` (кладёт сборка образа Phase 9 командой COPY), затем `<repo>/plugins/module_utils/lan_rules.py` (разработка, тесты); загрузка через `importlib.util.spec_from_file_location` (так же делают `tests/unit/test_lan_rules.py`). Тест паритета: результаты `lan_user_rules`/`apply_user_lists` из sync и из прямой загрузки файла равны на одних фикстурах, и в сборке образа файл побайтно совпадает (проверка в Phase 9).

Профили (ADS-08), защищённый от F5 вариант:
```python
# Source: lan_rules.py (rule_tag_squad, squad_tag, lan_user_rules, apply_user_lists, SENTINEL), поведение F5
def desired_profile(lr, config, users, panel_squads):
    rules = (config.get("routing") or {}).get("rules") or []
    tags = {t for t in (lr.rule_tag_squad(r.get("ruleTag")) for r in rules if isinstance(r, dict)) if t}
    if not tags:
        return None, []                       # not a squads-mode profile: do not touch
    by_tag, warnings = {}, []
    for squad in panel_squads:
        try:
            by_tag.setdefault(lr.squad_tag(squad["name"]), []).append(squad)
        except ValueError:
            continue                           # squad name that can never be a tag
    lists = {}
    for tag in sorted(tags):
        found = by_tag.get(tag, [])
        if len(found) == 1:
            lists[tag] = lr.lan_user_rules(users, {tag: found[0]["uuid"]})[tag]
        else:                                   # unknown or ambiguous squad: keep the rule as it is
            current = next(r["user"] for r in rules
                           if lr.rule_tag_squad(r.get("ruleTag")) == tag)
            lists[tag] = [] if current == [lr.SENTINEL] else list(current)
            warnings.append("squad for rule tag %s is %s in the Panel" % (tag, "missing" if not found else "ambiguous"))
    return lr.apply_user_lists(config, lists), warnings
```
Далее: `invariant_problems(desired)` непусто -> ошибка профиля, PATCH не делать; `normalize(desired) == normalize(config)` -> 0 PATCH; иначе ровно один `PATCH /api/config-profiles {"uuid", "config": desired}` и повторное чтение профиля прямо перед PATCH (C6 в CONTEXT). Профили без `xvpn-lan:*` правил не трогать.

### Pattern 7: Источники данных за интерфейсами (фейки)
- `DirectorySource` (уровень сценариев): `read_users() -> {dn_norm: entry}`, `read_group(dn) -> members`, `read_entry(dn) -> entry|None`. `FakeDirectory` строится из словаря; ошибки (`AdAbort`) и «усечение» задаются флагами.
- `LdapDirectory(conn_factory)`: настоящая реализация поверх python-ldap-совместимого `conn` (`search_ext`, `result3`, `simple_bind_s`, `set_option`). `FakeConn` в тестах повторяет форму python-ldap: `result3(msgid)` -> `(rtype, [(dn, {attr: [bytes]})], msgid, [ctrl])`, `ctrl.controlType`, `ctrl.cookie`. Это покрывает paged-цикл, ranged, SIZELIMIT и отсутствие control настоящим продуктовым кодом без `import ldap`.
- Классы исключений python-ldap сопоставлять по `type(exc).__name__` (`SIZELIMIT_EXCEEDED`, `NO_SUCH_OBJECT`, `INVALID_CREDENTIALS`, `SERVER_DOWN`, `CONNECT_ERROR`, `INSUFFICIENT_ACCESS`, `TIMEOUT`, `UNWILLING_TO_PERFORM`), чтобы тесты могли поднимать одноимённые исключения без установленного `ldap`; любое иное исключение LDAP-слоя -> `AdAbort`.

### Anti-Patterns to Avoid
- **Один атомарный «disable через PATCH status»:** no-op для EXPIRED/LIMITED (F1).
- **Вызов enable/disable без проверки статуса:** ошибка `ALREADY_*` (F2).
- **Считать списки профиля только для squad'ов карты синхронизации:** затирает чужие LAN-правила sentinel'ом (F5).
- **Нормализовать `description` при каждом прогоне:** вечный churn; писать description только при смене состояния `off`.
- **Отключать/удалять по отсутствию в «bulk-словаре»:** сначала доказать, что чтение полное (strict paging, неразрешимые DN).
- **Логировать `subscriptionUrl`, `shortUuid`, токен, пароль, `config` профиля (в нём приватные ключи Reality):** в отчёт только id, username, счётчики и имена правил.
- **Использовать `module_utils/remnawave.py`:** тянет `ansible.module_utils`.

## Panel API (контракт 3.4.11) для клиента синхронизации

| Операция | Вызов | Что важно | Источник |
|----------|-------|-----------|----------|
| Чтение пользователей | `GET /api/users/stream?size=1000[&cursor=<nextCursor>]` -> `{response:{users,nextCursor,hasMore}}` | `size` max 1000; `cursor` coerce number, `nextCursor` string/null; фильтр `tag` возможен, но нужны ВСЕ пользователи (коллизии с чужими, LAN-списки) | `get-users-stream.command.ts` [VERIFIED]; константы клиента [VERIFIED: remnawave_lan_squad_members.py:107-109] `USERS_STREAM_CURSOR_PARAM = "cursor"`, `PAGE_SIZE = 1000`, `TOTAL_GUARD = 200000` |
| Пользователь в ответе | поля `id:number`, `username`, `status` in `ACTIVE/DISABLED/LIMITED/EXPIRED`, `expireAt` (ISO), `description:string|null`, `tag:string|null`, `shortUuid`, `activeInternalSquads:[{uuid,name}]`, `subscriptionUrl` | строгий разбор (D-12): обязательные ключи и типы, иначе abort до записей | `users.schema.ts`, `extended-users.schema.ts`, `base-internal-squad.schema.ts`, `status.constant.ts` (`ACTIVE`, `DISABLED`, `LIMITED`, `EXPIRED`) [VERIFIED] |
| Создание | `POST /api/users` `{username, expireAt, tag:"AD_SYNC", description, activeInternalSquads:[uuid]}` (`status` по умолчанию ACTIVE) | `username` regex `^[a-zA-Z0-9_-]+$`, 3-36; `expireAt` ISO с `Z`; `tag` `^[A-Z0-9_]+$` <= 16 | `create-user.command.ts` [VERIFIED] |
| Обновление | `PATCH /api/users` `{id, ...}` | `activeInternalSquads` — полная замена списком uuid; `expireAt` только в будущем; `description` nullable; `status` только `ACTIVE`/`DISABLED` и с оговорками F1 | `update-user.command.ts`, `users.service.ts` [VERIFIED] |
| Отключение/включение | `POST /api/users/{id}/actions/disable|enable` | числовой `id`; ошибка при уже достигнутом статусе (F2) | `disable-user.command.ts` (`userId: numberParamSchema`) [VERIFIED] |
| Удаление | `DELETE /api/users/{id}` | числовой `id` | `delete-user.command.ts` [VERIFIED] |
| Squad'ы | `GET /api/internal-squads` -> `{total, internalSquads:[{uuid,name,inbounds,info:{membersCount,inboundsCount},...}]}` | D-04: у базовых squad'ов `inbounds` непуст | `internal-squad.schema.ts` [VERIFIED]; фейк уже отдаёт `inbounds` |
| Профили | `GET /api/config-profiles` -> `{configProfiles:[{uuid,name,config,...}]}`, `PATCH /api/config-profiles {uuid, config}` | Заголовки как у модулей [VERIFIED: remnawave.py:101-102] `"X-Forwarded-For": "127.0.0.1"`, `"X-Forwarded-Proto": "https"` + `Authorization: Bearer` (иначе Panel за proxy-check отклонит) | `remnawave_config_profile.py:786-788` [VERIFIED] |
| 429/5xx | не наблюдались при 1000 созданий за 7.3 с | Ограниченный retry (до 3 попыток, 1/2/4 с, `Retry-After`) только для GET и для 429/502/503/504; записи не повторять автоматически | 06-FINDINGS.md Secondary [VERIFIED: `http_429 0`, `retries 0`] |

Токен: ровно `users:*`, `internal-squads:read`, `config-profiles:read`, `config-profiles:write` (CONTEXT). HTTP только к loopback или HTTPS (как `RemnawaveClient`); Open Question 4 про сетевой путь контейнера в Phase 9.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| LAN `user`-списки профиля | Своя сортировка/sentinel | `lan_rules.lan_user_rules` + `apply_user_lists` + `invariant_problems` | LSQ-06; числовая сортировка и sentinel уже проверены мутационными тестами |
| ruleTag <-> squad имя | Собственный slug | `lan_rules.squad_tag`, `rule_tag_squad` | Единый санитайзер, коллизии ловятся |
| Keyset-пагинация Panel | Свой формат курсора | Копия цикла из `remnawave_lan_squad_members.read_users` (guard страниц, повтор курсора, `hasMore` без `nextCursor`) | Уже отлажены 3 режима поломки пагинации |
| LDAP paged search и TLS | Свой BER/сокеты | python-ldap `SimplePagedResultsControl`, `OPT_X_TLS_*` | Спайк подтвердил отказ при чужом CA |
| GUID <-> строка | Ручная раскладка | `uuid.UUID(bytes_le=raw)` | Little-endian MS-раскладка [VERIFIED: xvpn_spike_ldap.py:62-64 + тест] |
| Фейк Panel | Новый HTTP-сервер | Расширить `tests/unit/fake_panel.py` | Реальный HTTP-путь urllib, как у модулей v1.0/v1.1 |

**Key insight:** опасная часть — не вызовы API, а решения «кого отключить/удалить»; поэтому всё решение сосредоточено в одной чистой функции с таблицей сценариев и мутационными тестами, а края максимально тупые.

## Common Pitfalls

### Pitfall 1: Disable через PATCH молча не срабатывает (F1)
**What goes wrong:** ушедший пользователь в статусе EXPIRED/LIMITED остаётся «не DISABLED», `off=` проставлен, а доступа лишиться не должен был.
**Why:** `updateUser` применяет только два перехода статуса.
**How to avoid:** `POST /actions/disable`; FakePanel воспроизводит поведение 3.4.11, тест с EXPIRED-пользователем.
**Warning signs:** после прогона `status` не `DISABLED`, а следующий прогон снова «disable».

### Pitfall 2: Усечённый LDAP-ответ принят за полный (SAFE-01)
**What goes wrong:** сервер игнорирует paging, отдаёт часть, нет control -> цикл завершается -> «ушли» сотни пользователей.
**How to avoid:** ровно один paged-control в КАЖДОМ ответе (в том числе последнем, с пустым cookie), иначе `AdAbort`; `SIZELIMIT_EXCEEDED` (даже с частичными данными) -> `AdAbort`; лимит страниц; referral-записи считать и выводить предупреждением (single-domain поддерживается, Pitfall 16). Подтвердить на Samba в e2e Phase 9 (`[ASSUMED]` A1: control возвращается всегда).
**Warning signs:** число страниц 1 при числе записей, равном «круглому» лимиту.

### Pitfall 3: Недоступная ACL-ами часть дерева выглядит как «пользователя нет»
**What goes wrong:** сервисная учётка не читает OU (Samba bug 15515-класс из спайка: `restricted_ou_1941_result: "returned 0"`), пользователи в нём молча отсутствуют -> ушедшие.
**How to avoid:** участник группы, DN которого не читается base-запросом -> `AdAbort`; документировать требование «чтение всего дерева»; счётчик неразрешимых DN в отчёте.

### Pitfall 4: Возвращение и отключение ломают друг друга при частичном сбое
См. Pattern 2 (порядок stamp->disable и enable->clear). Тест: роняем FakePanel на втором вызове каждой пары и проверяем, что следующий прогон сходится, а не переходит в L3.

### Pitfall 5: expireAt в прошлом (F3) и бесконечное churn
Нельзя слепо делать `PATCH expireAt = accountExpires`: 400 на каждом прогоне и ненулевой код выхода. Правила E1-E3; тест «два прогона подряд, второй без PATCH».

### Pitfall 6: Часы назад и DST
`now` — aware UTC; `off=` пишется в UTC `Z`; сравнения только aware. Тесты: `off` в будущем не удаляется (L7), `now` на 1 с раньше срока не удаляет, ровно в срок удаляет, `N=0` не удаляет никогда.

### Pitfall 7: Primary group и cross-domain
Пользователи, для которых VPN-группа — primary group (`primaryGroupID`), не попадают в `member`. Документировать: VPN-группы обычные, не primary (PITFALLS 16). Cross-domain участники — foreignSecurityPrincipal: пропуск с отчётом, referrals выключены (`OPT_REFERRALS=0`).

### Pitfall 8: Внешний ввод попадает в вывод и фильтры
sAMAccountName/DN/описание могут содержать управляющие символы; в text-отчёте экранировать (`repr`-подобно), `--json` безопасен. В LDAP-фильтры подставлять только значения, экранированные по RFC 4515 (`\ * ( ) NUL`, образец `_escape` в `xvpn_spike_ldap.py`); в продукте фильтры статические, а `explain` ищет по уже прочитанному словарю.

### Pitfall 9: Утечка секретов
Токен Panel, пароль bind, `shortUuid`, `subscriptionUrl`, `config` профиля (Reality privateKey) не должны попасть в stdout/stderr/`--json`/исключения. Тест: запуск всех сценариев с «канарейками» в секретах и поиск в выводе (по образцу `no_log` проверок v1.0).

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Серверный `LDAP_MATCHING_RULE_IN_CHAIN` | Клиентское раскрытие рекурсией по `member` | Phase 6 (три прогона Samba: true/false/false) | Нужны ranged-чтение и защита от циклов |
| Отключение через PATCH status | `POST /actions/disable` | 3.4.11 (F1) | Единственный способ для EXPIRED/LIMITED |
| Порог массовых отключений (SAFE-02) | Снят (D-11) | 2026-12-14 | Защита = SAFE-01 + срок N + dry-run + SAFE-03 |

**Deprecated/outdated:** `ldap3`, sssd/Kerberos, `requests` — вне стека. `module_utils/remnawave.py` для sync не используется.

## Фейки и тестовая инфраструктура

**Расширение `FakePanel`** (сохранить обратную совместимость `seed_user(id, username, status, squad_uuids)`; добавить необязательные `tag`, `description`, `expire_at`, `short_uuid`):
- `POST /api/users`: валидация username-regex/длины, `tag`-regex, `expireAt` ISO; 409 при дубле username; присвоение `id` (max+1), `shortUuid`, `subscriptionUrl` (канарейка для теста утечек); `activeInternalSquads` из uuid.
- `PATCH /api/users`: селектор `id`; `expireAt` в прошлом -> 400 (F3); `status` ТОЛЬКО два перехода (F1); EXPIRED + будущий `expireAt` без `status` -> ACTIVE (F4); `activeInternalSquads` полная замена; `description` обновляется.
- `POST /api/users/{id}/actions/enable|disable`: ошибка при уже достигнутом статусе (F2).
- `DELETE /api/users/{id}`.
- Расширить `GET /api/users/stream` полями `tag/description/expireAt/shortUuid/subscriptionUrl` в отдаче и (необязательно) фильтром `tag`.
- Для профилей уже есть `seed_profile`, `GET/PATCH /api/config-profiles`; счётчик PATCH-запросов берётся из `fake.requests` (`method`/`path`).

**Фейки LDAP** — раздел Pattern 7. Мутационные проверки (как в v1.0): для каждого защитного условия тест, который падает, если условие удалить (проверка `off=`, проверка тега, сравнение с `now`, строгий cookie, ranged-цикл).

## Validation Architecture

> Примечание: в `.planning/config.json` стоит `workflow.nyquist_validation: false`, но orchestrator явно запросил этот раздел; приведён как карта доказательств критериев успеха.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | stdlib `unittest` (как в v1.0/v1.1; PyPI-раннера нет) |
| Config file | нет; автообнаружение `tests/unit/test_*.py` |
| Quick run command | `PYTHONPATH=.ansible/collections python3 -m unittest tests.unit.test_ad_sync_reconcile -q` |
| Full suite command | `PYTHONPATH=.ansible/collections python3 -m unittest discover -s tests/unit -t . -q` (как `scripts/check.sh:123`) |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| ADS-01 | `ldap://` и пустой пароль/нет CA отвергаются; опции TLS выставлены (`REQUIRE_CERT=DEMAND`, `CACERTFILE`) на инъектированном `ldap`-подобном модуле; чужой сертификат -> `INVALID`/`CONNECT_ERROR` -> `AdAbort`; paging 3 страницы + final cookie; вложенная группа и цикл; ranged `member` в обоих форматах | unit (FakeConn) | `python3 -m unittest tests.unit.test_ad_sync_source -q` | Wave 0 |
| ADS-01 | Реальный отказ чужого CA | e2e Samba (Phase 9) | уже доказан спайком (`ldaps_foreign_ca_refused: true`) | n/a |
| ADS-02, ADS-07 | Создание с тегом/marker/squad'ами/`expireAt` (из FILETIME и «бессрочно»); отключённый в AD не создаётся; истёкший не создаётся | unit (FakeDirectory + FakePanel по HTTP) | `... test_ad_sync_scenarios -q` | Wave 0 |
| ADS-03 | Точное членство: лишний управляемый squad снят, ручной сохранён; идемпотентность (2-й прогон 0 действий) | unit | `... test_ad_sync_reconcile -q` | Wave 0 |
| ADS-06 | Пользователь без тега и с тем же именем не тронут, в отчёте `conflicts`; чужой маркер; дубль GUID | unit | `... test_ad_sync_reconcile -q` | Wave 0 |
| ADS-04, ADS-05, SAFE-03 | Ушёл -> stamp+disable в том же прогоне; EXPIRED/LIMITED тоже; удаление только при `now >= off+N`; вернулся -> enable тем же `id`, `off=` очищен; `off` в будущем не удаляет; ручной disable не включается и не удаляется; `N=0` | unit (таблица + мутации) | `... test_ad_sync_reconcile -q` | Wave 0 |
| SAFE-01 | Ошибка LDAP, нет final control, нет control вообще, `SIZELIMIT_EXCEEDED`, пустая VPN-группа, нечитаемый DN группы/участника, несуществующий squad, базовый squad без inbound'ов, неожиданная форма ответа Panel: в `FakePanel.requests` нет ни одной записи, код выхода != 0 | unit (runner) | `... test_ad_sync_runner -q` | Wave 0 |
| SAFE-04 | Без `apply` нет записей; `--dry-run` при `apply=true` тоже; план печатается тем же `reconcile` (сравнение списка действий dry-run и apply на одних данных) | unit (CLI) | `... test_ad_sync_cli -q` | Wave 0 |
| ADS-08 | 2 профиля squads-режима, изменение членства -> ровно 1 PATCH на каждый; повтор -> 0; профиль без `xvpn-lan:*` не трогается; правило с неизвестным squad'ом не затёрто; списки равны `lan_rules` напрямую; `invariant_problems` пуст | unit (FakePanel) | `... test_ad_sync_profiles -q` | Wave 0 |
| ADOP-05 | `explain` по sAMAccountName и по username Panel: цепочка групп, состояние Panel, следующее действие, причина; ничего не пишет; нет секретов | unit (CLI) | `... test_ad_sync_cli -q` | Wave 0 |

### Sampling Rate
- **Per task commit:** модуль теста затронутого слоя (`-q`, секунды).
- **Per wave merge:** полный `unittest discover` (как `scripts/check.sh`).
- **Phase gate:** `scripts/check.sh` зелёный (lint+unit) и ручная сверка критериев 1-5 по таблице.

### Wave 0 Gaps
- [ ] `tests/unit/fake_panel.py` — users POST/PATCH/DELETE/actions с поведением F1-F4
- [ ] `tests/unit/fake_ldap.py` — `FakeDirectory`, `FakeConn`, `FakeControl`
- [ ] `tests/unit/test_ad_sync_{helpers,reconcile,source,panel,runner,profiles,cli,scenarios}.py`
- [ ] Каталог `files/xvpn_ad_sync/` и `rules.py` (загрузчик `lan_rules.py`)
- [ ] Опционально: `skipUnless(import ldap)` тест существования констант `ldap.OPT_X_TLS_*` (на хостах, где `python3-ldap` есть)

## Security Domain

### Applicable ASVS Categories (уровень 1, `security_enforcement: true`)

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes | Bind к AD только по LDAPS с проверкой CA, пустой пароль запрещён (F8); токен Panel из файла, `Bearer` |
| V3 Session Management | no | Сессий нет (короткоживущий процесс) |
| V4 Access Control | yes | Минимальные scope'ы токена (4 штуки); sync трогает только `AD_SYNC`-записи и `user`-массивы `xvpn-lan:*` |
| V5 Input Validation | yes | Строгий разбор ответов Panel и AD (типы/ключи), валидация username/DN/конфига, экранирование RFC 4515 для значений в фильтрах |
| V6 Cryptography | yes | `OPT_X_TLS_REQUIRE_CERT=DEMAND`, минимум TLS 1.2 (`[ASSUMED]` константы `OPT_X_TLS_PROTOCOL_MIN` есть в 3.4.7); без собственной криптографии |
| V7 Error handling/logging | yes | Нет секретов, `subscriptionUrl`, `shortUuid`, `config` в выводе; экранирование управляющих символов |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| MITM на LDAPS / подмена DC | Spoofing | CA pinning через `OPT_X_TLS_CACERTFILE`, `DEMAND`; проверка имени хоста — `[ASSUMED]` (проверить в e2e Phase 9: подключение по IP/чужому имени отказывает) |
| Пустой/усечённый ответ AD -> массовое отключение | Denial of Service / Tampering | SAFE-01: строгий paging, abort до записи; срок N до удаления; dry-run по умолчанию |
| Удаление чужих пользователей | Tampering | Только `AD_SYNC` + разбираемый marker + DISABLED + `off=` + срок; мутационные тесты |
| Утечка токена/ссылок подписки в журнал | Information disclosure | Redaction в `report.py`, тест с канарейками |
| Injection через DN/атрибуты в лог/фильтр | Tampering | Экранирование вывода; RFC 4515 для значений в фильтрах |
| Отравление `description` админом | Tampering | Строгий regexp; чужой маркер не обрабатывается |
| Чтение файла секретов с лишними правами | Information disclosure | Предупреждение, если файл читаем всеми (проверка `st_mode & 0o077`); создание файлов — Phase 9 |

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| python3 | пакет и тесты | да | 3.14.4 (dev); целевой образ 3.12 | — |
| `ldap` (python-ldap) | продуктовый LDAP-слой | нет в dev-контейнере (`ModuleNotFoundError`) | — | Юнит-тесты работают без него (ленивый импорт, фейки); реальный путь доказывается e2e в Phase 9 (Samba) и спайком |
| ansible-core/ansible-lint | `scripts/check.sh` | зависит от окружения CI | — | Юнит-тесты запускаются `python3 -m unittest` напрямую |
| Panel/AD (реальные) | e2e | не нужны в фазе | — | Фейки (по условию фазы) |

**Missing dependencies with no fallback:** none
**Missing dependencies with fallback:** python-ldap в dev (фейки + lazy import)

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Samba/AD возвращают paged-control в КАЖДОМ ответе, включая последний с пустым cookie (RFC 2696) | Pitfall 2, Pattern 3 | Строгая проверка ложно срабатывает на Samba -> все прогоны abort; обнаружится в e2e Phase 9 |
| A2 | В python-ldap 3.4.7 есть `OPT_X_TLS_PROTOCOL_MIN` и `OPT_X_TLS_PROTOCOL_TLS1_2` | Security | AttributeError при подключении; обернуть в `getattr` и пропустить, если нет |
| A3 | libldap с `REQUIRE_CERT=DEMAND` проверяет и имя хоста | Security | Подмена DC другим валидным сертификатом той же CA проходит; проверить в e2e |
| A4 | Samba отдаёт `member` целиком без явного запроса диапазона, AD режет по 1500 | F6 | Ранжированный цикл всё равно корректен для обоих форматов |
| A5 | «Бессрочно» = дальняя дата вроде `2099-12-31T00:00:00.000Z` (конвенция Remnawave) | Pattern 2 E1 | Иная константа лишь меняет значение; идемпотентность не страдает |
| A6 | Зажим `expireAt = now + 60 s` для истёкшей учётки приведёт Panel к EXPIRED в течение минут | E3 / Open Question 1 | Доступ сохраняется чуть дольше; нужно решение пользователя |
| A7 | Неразрешимый DN участника группы следует трактовать как abort, а не как warning | Pattern 3, Pitfall 3 | Слишком строго для AD с «мусорными» ссылками; решение пользователя (Open Question 3) |
| A8 | Referral-записи в bulk-поиске — предупреждение, не abort | Pitfall 2 | Многодоменный лес даст неполные данные; v1.1 — один домен |
| A9 | `DELETE /api/users/{id}` и actions возвращают разбираемый JSON, форма ответа не критична | Panel API | Нужна минимальная проверка кода 200; подтвердить на VM |
| A10 | Имена Panel-ошибок для `ALREADY_*` не нужны (проверяем статус до вызова) | F2 | Нет |

## Open Questions (RESOLVED)

1. **D-08 и истёкший `accountExpires` у существующего активного пользователя.**
   - What we know: Panel отклоняет `PATCH expireAt` в прошлом (F3); `POST` не проверяет; EXPIRED+будущая дата -> ACTIVE (F4).
   - What's unclear: CONTEXT говорит «только `expireAt`», но выставить прошлую дату нельзя.
   - Recommendation: однократный зажим `now + 60 s` (правило E3), в отчёте `expire_clamped`; альтернатива — трактовать истёкшую учётку как «disable без `off=`-удаления» (не рекомендуется, расходится с D-08). Нужно подтверждение.
   - **RESOLVED:** зажим `now + 60 s` с отметкой `expire_clamped` — 08-CONTEXT D-17; реализуется в 08-03 (Task 3, правило E3).
2. **Переименование в AD: немедленное удаление старой записи или отсрочка.**
   - What we know: CONTEXT фиксирует «удаление + создание»; две живые записи с одним GUID недопустимы.
   - Recommendation: удалять старую запись в том же прогоне перед созданием новой (действие `rename`); новая ссылка подписки — задокументированное следствие.
   - **RESOLVED:** удаление в том же прогоне (действие `rename`) — 08-CONTEXT D-18; реализуется в 08-03 (Task 2) и исполнителем 08-06.
3. **Неразрешимый DN участника группы (нет прав/не существует): abort или warning.** Рекомендация — abort (fail closed, как D-03), с исключением foreignSecurityPrincipal.
   - **RESOLVED:** abort до записей, foreignSecurityPrincipal пропускается с warning — 08-CONTEXT D-19; реализуется в 08-02.
4. **Сетевой путь контейнера к Panel (Phase 9):** `RemnawaveClient` запрещает plain http к не-loopback. Клиент sync повторяет правило; если контейнер достаёт Panel через иной адрес, нужен https или `Network=host`. Решение Phase 9, но ключ `panel.url` и правило проверки задаются здесь.
   - **DEFERRED to Phase 9** (владелец — Phase 9, развёртывание sync-контейнера): выбор сетевого пути контейнера к Panel. В Phase 8 закрыта только своя часть: ключ `panel.url` и отказ от plain http к не-loopback — 08-01 (`config.py`, `panel.PanelClient`).
5. **Строгий paged-control на Samba (A1):** подтвердить в e2e Phase 9 до закрытия SAFE-01 на VM-тире.
   - **DEFERRED to Phase 9** (владелец — e2e на VM-тире Phase 9). В Phase 8 строгая проверка финального cookie реализуется и покрывается фейками в 08-02; подтверждение на живой Samba — Phase 9.
6. **Точные имена ключей конфига и формат отчёта** (discretion): предлагается схема `ldap{uri,ca_file,bind_dn,bind_password_file,base_dn,user_search_base,page_size,timeout}`, `panel{url,token_file,timeout}`, `vpn_groups{DN:[squad]}`, `squad_groups{DN:[squad]}`, `delete_after_days`, `apply`; `--json`: `counters{created,disabled,enabled,deleted,squads_changed,profiles_patched,conflicts,errors}`, `actions[]`, `conflicts[]`, `warnings[]`. Коды выхода: 0 успех/dry-run, 2 конфиг, 3 abort чтения AD/Panel (до записей), 4 ошибки записи (частичный прогон), 1 непредвиденное.
   - **RESOLVED:** имена ключей конфига зафиксированы в 08-01 (раздел «Decisions taken in this plan», плоские атрибуты `SyncConfig`), формат отчёта `--json` и коды выхода — в 08-07 (`cli.py`, `report.py`).

## Рекомендуемая нарезка на планы (для планировщика)

1. **Чистые помощники и конфиг:** `dn.py`, `ad.py` (guid/FILETIME/UAC/range-key), кодек description, нормализация username, `config.py` + их тесты. Не зависит от остального.
2. **Ядро `reconcile` + проекция + `explain`-модель:** таблица Pattern 2, мутационные тесты. Зависит от 1.
3. **LDAP-слой:** `LdapDirectory`, `fake_ldap.py`, тесты paging/ranged/TLS-опций/рекурсии/abort. Зависит от 1.
4. **Panel-клиент + расширение `FakePanel`:** строгий разбор, retry, тесты по реальному HTTP. Независим от 2-3.
5. **Раннер, исполнители, профили, CLI, отчёт, сценарные тесты критериев 1-5, тест утечек.** Зависит от 2-4. Волны: (1,4) -> (2,3) -> 5.

## Sources

### Primary (HIGH confidence)
- Исходники репозитория (прочитаны в этой сессии): `plugins/module_utils/lan_rules.py`, `plugins/module_utils/remnawave.py`, `plugins/modules/remnawave_lan_squad_members.py`, `plugins/modules/remnawave_config_profile.py`, `tests/unit/fake_panel.py`, `tests/unit/test_lan_squad_members.py`, `extensions/molecule/shared/files/xvpn_spike_ldap.py`, `scripts/check.sh`
- `.planning/phases/06-.../06-FINDINGS.md`, `08-CONTEXT.md`, `.planning/research/{SUMMARY,PITFALLS,STACK}.md`, `.planning/REQUIREMENTS.md`, `.planning/ROADMAP.md`
- remnawave/backend tag 3.4.11 (raw.githubusercontent.com): `libs/contract/commands/users/{create-user,update-user,get-users-stream}.command.ts`, `commands/users/actions/disable-user.command.ts`, `commands/users/delete-user.command.ts`, `models/{users,extended-users,base-internal-squad,internal-squad}.schema.ts`, `constants/users/status/status.constant.ts`, `commands/internal-squads/get-internal-squads.command.ts`, `src/modules/users/users.service.ts`
- https://learn.microsoft.com/en-us/windows/win32/adschema/a-accountexpires — значения `0`/`0x7FFFFFFFFFFFFFFF`, FILETIME

### Secondary (MEDIUM confidence)
- https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-adts/e27b48db-6f82-44cd-9038-2e54f790cc1f — range retrieval (через результаты поиска, страница целиком не читалась)
- Samba: `ranged_results.c` (commit r26244, 2007), bugzilla 11838 (регистр `range`), bugzilla 15670 (`member;range=0-1499` у клиентов) — по результатам поиска
- https://www.python-ldap.org/en/latest/reference/ldap-controls.html — сигнатура `SimplePagedResultsControl(criticality, size, cookie)` (страница не описывает `result3`/отсутствие control)

### Tertiary (LOW confidence, помечены `[ASSUMED]`)
- Поведение Samba с paged-control на последней странице, имя хоста при `DEMAND`, константы `OPT_X_TLS_PROTOCOL_*` (A1-A3)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — решение зафиксировано CONTEXT и подтверждено спайком; новых зависимостей нет
- Architecture: HIGH — основана на прочитанном коде `lan_rules`, модулей и контракте backend 3.4.11
- Pitfalls: MEDIUM-HIGH — F1-F5 подтверждены исходниками; F6-F8 и A1-A3 требуют e2e Phase 9
- Panel contract: HIGH — прочитан по тегу 3.4.11 (совпадает с пином backend 3.4.11 в STACK.md)

**Research date:** 2026-12-14
**Valid until:** 2026-12-21 для контракта Panel (пин 3.4.11 меняется только осознанно); 30 дней для остального
