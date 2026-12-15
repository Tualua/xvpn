---
phase: 08-yadro-sinhronizatsii-s-ad
verified: 2026-12-15T09:00:00Z
status: gaps_found
score: 5/5 roadmap truths verified; 1 gap in a declared threat mitigation (T-08-20, CR-01)
covered_files:
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-01-PLAN.md
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-01-SUMMARY.md
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-02-PLAN.md
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-02-SUMMARY.md
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-03-PLAN.md
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-03-SUMMARY.md
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-04-PLAN.md
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-04-SUMMARY.md
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-05-PLAN.md
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-05-SUMMARY.md
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-06-PLAN.md
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-06-SUMMARY.md
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-07-PLAN.md
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-07-SUMMARY.md
  - files/xvpn_ad_sync/__init__.py
  - files/xvpn_ad_sync/__main__.py
  - files/xvpn_ad_sync/cli.py
  - files/xvpn_ad_sync/config.py
  - files/xvpn_ad_sync/directory.py
  - files/xvpn_ad_sync/model.py
  - files/xvpn_ad_sync/names.py
  - files/xvpn_ad_sync/panel.py
  - files/xvpn_ad_sync/profiles.py
  - files/xvpn_ad_sync/reconcile.py
  - files/xvpn_ad_sync/report.py
  - files/xvpn_ad_sync/rules.py
  - files/xvpn_ad_sync/runner.py
  - tests/unit/fake_ldap.py
  - tests/unit/fake_panel.py
  - tests/unit/test_ad_sync_cli.py
  - tests/unit/test_ad_sync_config.py
  - tests/unit/test_ad_sync_directory.py
  - tests/unit/test_ad_sync_names.py
  - tests/unit/test_ad_sync_panel.py
  - tests/unit/test_ad_sync_profiles.py
  - tests/unit/test_ad_sync_reconcile.py
  - tests/unit/test_ad_sync_runner.py
  - tests/unit/test_ad_sync_scenarios.py
  - tests/unit/test_ad_sync_tracer.py
covered_digest: "v4:sha256:50decd0268a92d4813bdc51e2af11e6be33ca39e73d463064ff0361e8cecadf1"
behavior_unverified: 0
overrides_applied: 0
gaps:
  - truth: "Panel client never sends the API token over plain http to a non-loopback host (plan 08-01/08-04, threat T-08-20 high, mitigate)"
    status: failed
    reason: "Guard exists only in the constructor. urllib.request.urlopen follows 301/302/303/307/308 and copies Authorization: Bearer to the redirect target, so a redirect to http://other-host bypasses the guard (CR-01; reproduced by the reviewer, defect confirmed by reading panel.py:_once)."
    artifacts:
      - path: "files/xvpn_ad_sync/panel.py"
        issue: "_once uses urllib.request.urlopen with the default redirect handler (line ~121); the review cites lines 638-640, but the real location is panel.py:121 (file is 271 lines)"
    missing:
      - "Opener with a non-following HTTPRedirectHandler (redirect_request returns None); a 3xx must surface as PanelError"
      - "Unit test: a loopback server answering 302 must not receive Authorization"
human_verification: []
---

# Phase 8: Отчёт о верификации ядра синхронизации с AD

**Phase Goal:** Логика синхронизации AD → Panel с полным жизненным циклом пользователей и защитами от потери данных готова и доказана на фейковых LDAP и Panel до того, как таймер коснётся реальной Panel.
**Verified:** 2026-12-15
**Status:** gaps_found
**Re-verification:** Нет, первичная верификация

## Итог

Все пять критериев успеха ROADMAP подтверждены кодом и тестами, а требования ADS-01..08, SAFE-01/03/04 и ADOP-05 выполнены (SAFE-02 снято решением пользователя, D-11). Защиты от потери данных (SAFE-01/03/04) целы. Статус `gaps_found` стоит из-за одного дефекта: CR-01 из код-ревью обходит заявленную в плане защиту (T-08-20, severity high) от отправки токена по открытому http. Это не влияет на критерии успеха, но это блокер перед тем, как таймер получит реальный токен Panel. Закрывается небольшим исправлением.

## Достижение цели

### Наблюдаемые истины (ROADMAP Success Criteria)

| # | Истина | Статус | Доказательства |
|---|--------|--------|----------------|
| 1 | Только LDAPS с проверкой CA; вложенные группы на клиенте, paging; создание с `AD_SYNC`, меткой, базовым squad'ом и `expireAt`; отключённый в AD не создаётся | ✓ VERIFIED | `directory.py:110-111` отвергает не-`ldaps://` (SyncAbort config); `:128-129` `OPT_X_TLS_CACERTFILE` + `REQUIRE_CERT=DEMAND`; `:178-187` цикл по cookie paging; `:63,:218-231` ranged `member` с `MAX_RANGE_STEPS`; рекурсия на клиенте, фильтр 1941 не используется (COVERAGE.md OPT-OUT). `test_sc1`, `test_tracer_*` проходят |
| 2 | Squad'ы приводятся к точному набору, ручные вне карты сохраняются; пользователь без метки с тем же именем не меняется и идёт в отчёт как конфликт | ✓ VERIFIED | `reconcile.py` (владение/конфликты/коллизии, `update` через read-modify-write); `test_sc2` и тесты reconcile проходят |
| 3 | Уход: disable в том же прогоне, delete через N дней только для `AD_SYNC` и `off=` от синхронизации; возврат включает того же пользователя; часы назад не удаляют; rename = delete+create | ✓ VERIFIED | `reconcile.py:274-296`: delete только при `now >= marker.off + N дней` и `off` не в будущем (`clock_skew` -> без удаления), disabled без `off=` остаётся нетронутым; `_rename_decision` (D-18); `test_sc3` проходит |
| 4 | Ошибка LDAP, неполный paging, size limit, пустая группа прерывают прогон до записей (exit 3, stderr, abort-JSON); без явного включения записи это dry-run тем же кодом | ✓ VERIFIED | `runner.run`: `read_state`+`validate` до любой записи, `SyncAbort` не перехватывается; `directory.py:76` size limit, `:301-319` пустая группа; `apply = bool(cfg.apply) and not dry_run`, общий `reconcile` для обоих режимов, `test_dry_run_parity`; `test_abort_*` (8 штук) и `test_sc4` проходят |
| 5 | Ровно один PATCH на профиль и только при изменении, списки как у playbook; `explain` | ✓ VERIFIED | `rules.py` загружает общий `plugins/module_utils/lan_rules.py` по пути (нет копии); `profiles.profile_changes` + `runner._profile_step` (перечитывание перед PATCH, `test_profile_reread_before_patch`, `test_disable_does_not_patch_profiles`, `test_legacy_marker_one_patch`); `explain` в cli, `test_explain_*`, `test_sc5` проходят |

**Score:** 5/5 истин ROADMAP верифицированы.

### Покрытие требований

Все 12 ID из ROADMAP/PLAN сверены с REQUIREMENTS.md; сирот нет.

| Требование | Статус | Свидетельство |
|-----------|--------|---------------|
| ADS-01 | ✓ SATISFIED | LDAPS+CA, nested на клиенте, UAC, paging (`directory.py`) |
| ADS-02 | ✓ SATISFIED | создание с `AD_SYNC`, маркером, базовым squad'ом (`reconcile`, `names`) |
| ADS-03 | ✓ SATISFIED | точное членство, ручные сохраняются |
| ADS-04 | ✓ SATISFIED | disable через actions + delete через N дней |
| ADS-05 | ✓ SATISFIED | enable по числовому id; rename = delete+create |
| ADS-06 | ✓ SATISFIED | тег + строгий маркер, конфликты в отчёте |
| ADS-07 | ✓ SATISFIED | `expireAt` из `accountExpires`, зажим, бессрочно без срока |
| ADS-08 | ✓ SATISFIED | один PATCH на профиль, общая `lan_rules` |
| SAFE-01 | ✓ SATISFIED | abort до записей, exit 3 |
| SAFE-02 | снято | решение пользователя 2026-12-14 (D-11), не проверяется |
| SAFE-03 | ✓ SATISFIED | удаление только своих отключённых с истёкшим `off=`; clock_skew; исключение rename |
| SAFE-04 | ✓ SATISFIED | dry-run по умолчанию тем же кодом |
| ADOP-05 | ✓ SATISFIED | `explain <user>` |

### Поведенческие проверки

| Проверка | Команда | Результат | Статус |
|----------|---------|-----------|--------|
| Все unit-тесты ядра | `python3 -I -m unittest discover -s tests/unit -p 'test_ad_sync_*.py' -t .` | Ran 229 tests, OK | ✓ PASS |
| Полный набор и `scripts/check.sh` | выполнено оркестратором после финального merge | зелёные (со слов оркестратора, не перепроверял) | ✓ PASS |

Пробы (Step 7c) отсутствуют: фаза их не объявляет.

### Влияние находок код-ревью (08-REVIEW.md)

| Находка | Влияет на цель / SAFE? | Оценка |
|---------|------------------------|--------|
| CR-01 (токен пересылается при HTTP-редиректе, `panel.py` `_once`) | Не затрагивает SAFE-01/03/04 и критерии 1-5 (защиты от потери данных не нарушены). Но обходит защиту T-08-20 (high), заявленную в планах 08-01 и 08-04 как mitigate. Токен имеет `users:*` и `config-profiles:write` | **BLOCKER (gap)**. Исправить до Phase 9, когда токен Panel реально попадёт на таймер. Дефект подтверждён чтением кода: в `_once` вызывается `urlopen` со стандартным обработчиком редиректов. Номера строк в ревью (638-640) не совпадают с файлом (271 строка), реальное место около строки 121 |
| WR-01 (нечисловой элемент в `user` существующего профиля -> `ValueError` в `profile_changes` после записей пользователей) | SAFE не нарушается: данные не теряются, только fail-closed. Но при apply оператор теряет отчёт о выполненных записях, и каждый следующий прогон падает так же. Расходится с духом критерия 3/«восстановление после частичного сбоя» | WARNING. Не блокирует цель; желательно закрыть в Phase 9 или gap-плане |
| WR-02 (битый атрибут AD -> безымянный exit 1) | Fail-closed, записей нет, SAFE-01 в части «до любых записей» соблюдается. Страдает только диагностика (нет stage `ad`, нет abort-JSON) | WARNING, не блокирует |
| IN-01 (`secret_file_warnings` не вызывается) | Проверка прав на секрет-файлы не работает; требования фазы её не содержат | INFO |
| IN-02 (`$` вместо `fullmatch` в regex) | Строгость разбора маркера чуть слабее заявленной; последующий `fullmatch` отклоняет такие имена как `payload_invalid`, потери данных нет | INFO |

### Антипаттерны

Заглушек, TODO/FIXME/XXX в файлах фазы по критериям фазы не выявлено (тесты 229 OK, сценарии SC1-5 реализованы, а не пропущены). Отдельный grep маркеров долга я не гонял, поэтому полагаюсь на проверку ревью и `scripts/check.sh`.

### Резюме по пробелам

Единственный пробел связан с CR-01: клиент Panel должен запретить следование редиректам и считать 3xx ошибкой `PanelError`, плюс тест с loopback-сервером, отвечающим 302. После этого статус можно перевести в `passed` (WR-01/WR-02 допустимо оставить предупреждениями). Это совпадает с рекомендацией ревью: `build_opener` с `HTTPRedirectHandler`, у которого `redirect_request` возвращает `None`.

Намерение override не просматривается: решение о токене не «альтернативная реализация», а нарушение заявленной защиты.

---

_Verified: 2026-12-15_
_Verifier: Claude (gsd-verifier)_
