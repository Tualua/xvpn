---
phase: 08-yadro-sinhronizatsii-s-ad
verified: 2026-12-15T11:30:00Z
status: passed
score: 6/6 must-haves verified (5 truths ROADMAP + закрытый пробел T-08-20/T-08-50)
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
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-08-PLAN.md
  - .planning/phases/08-yadro-sinhronizatsii-s-ad/08-08-SUMMARY.md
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
covered_digest: "v4:sha256:bfae2e0c85dd4d23b3c1c3d5bb0fc0e27d0706f45296f571e230a9a1a7de4902"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: gaps_found
  previous_score: 5/5 roadmap truths; 1 gap (T-08-20, CR-01)
  gaps_closed:
    - "Panel client никогда не пересылает API-токен при HTTP-редиректе (T-08-20 / T-08-50, CR-01)"
  gaps_remaining: []
  regressions: []
advisory:
  - finding: "WR-01 (08-REVIEW.md): переменные окружения http_proxy/HTTP_PROXY получают Bearer-токен при http://127.0.0.1-цели; ProxyHandler установлен build_opener по умолчанию"
    category: security
    reason: "Подтверждено воспроизведением (прокси получил 'Bearer SECRET'). Не входит в заявленные митигации T-08-20/T-08-50 (они про non-loopback http и редиректы). Исправление: urllib.request.ProxyHandler({}) первым в handlers. Желательно закрыть до Phase 9, когда токен попадёт на таймер"
    evidence_status: "reproduced"
deferred: []
human_verification: []
---

# Phase 8: Отчёт о верификации ядра синхронизации с AD (повторная)

**Phase Goal:** Логика синхронизации AD -> Panel с полным жизненным циклом пользователей и защитами от потери данных готова и доказана на фейковых LDAP и Panel до того, как таймер коснётся реальной Panel.
**Verified:** 2026-12-15
**Status:** passed
**Re-verification:** Да, после закрытия пробела планом 08-08

## Итог

Единственный пробел предыдущего отчёта (CR-01: токен пересылался при редиректе) закрыт. В `files/xvpn_ad_sync/panel.py` появился `_NoRedirect(HTTPRedirectHandler)` с `redirect_request`, возвращающим `None`. `PanelClient.__init__` один раз строит `self._opener = build_opener(_NoRedirect(), [HTTPSHandler(context=self._context)])`, а `_once` вызывает `self._opener.open(...)`. Любой 3xx доходит до существующей ветки `HTTPError` и превращается в `PanelError(status=3xx)`. 3xx не входит в `RETRY_STATUSES`, поэтому повторов нет. CA-проверяемый контекст для https сохранён (`create_default_context(cafile=ca_file)`, без `check_hostname=False`). Регрессий по ранее пройденным истинам нет: полный набор `test_ad_sync_*` даёт 232 теста OK (было 229, плюс 3 новых редирект-теста), диф 08-08 затрагивает только `panel.py` и `test_ad_sync_panel.py`.

## Достижение цели

### Наблюдаемые истины

| # | Истина | Статус | Доказательства |
|---|--------|--------|----------------|
| 1 | Только LDAPS с CA; вложенные группы на клиенте, paging; создание с `AD_SYNC`, меткой, базовым squad'ом и `expireAt`; отключённый в AD не создаётся | ✓ VERIFIED (регрессия: нет) | `directory.py` и `reconcile.py` не менялись после 08-07; `test_sc1`, `test_tracer_*` в зелёном прогоне |
| 2 | Squad'ы приводятся к точному набору, ручные сохраняются; тёзка без метки не меняется и идёт в конфликт | ✓ VERIFIED | `reconcile.py` без изменений; `test_sc2` OK |
| 3 | Disable в том же прогоне, delete через N дней только для `AD_SYNC` с `off=`; возврат включает того же пользователя; часы назад не удаляют; rename = delete+create | ✓ VERIFIED | `reconcile.py` без изменений; `test_sc3` OK |
| 4 | Ошибка LDAP, неполный paging, size limit, пустая группа прерывают прогон до записей (exit 3); без явного включения это dry-run тем же кодом | ✓ VERIFIED | `runner.py` без изменений; `test_abort_*`, `test_dry_run_parity`, `test_sc4` OK |
| 5 | Ровно один PATCH на профиль и только при изменении, общие правила `lan_rules`; `explain` | ✓ VERIFIED | `profiles.py`, `rules.py`, `cli.py` без изменений; `test_sc5`, `test_explain_*` OK. `patch_profile` в `panel.py` не затронут правкой |
| 6 | (закрытый пробел, T-08-20/T-08-50) API-токен не уходит на чужой хост ни через http к не-loopback, ни через редирект | ✓ VERIFIED | Код `panel.py` (см. выше); `RedirectTest`: `test_redirect_not_followed` (sink получает 0 запросов, origin ровно 1, токена и Location нет в тексте ошибки), `test_redirect_codes_and_methods_not_followed` (301/302/303/307/308 x GET/POST/PATCH), `test_https_opener_carries_context` (один `HTTPRedirectHandler`, и он `_NoRedirect`, один `HTTPSHandler` с контекстом клиента). Все проходят в моём прогоне |

**Score:** 6/6.

### Требования

Все 12 ID сверены с REQUIREMENTS.md, сирот нет. План 08-08 намеренно имеет `requirements: []` (восстанавливает митигацию угрозы, не новую функцию).

| Требование | Статус |
|-----------|--------|
| ADS-01..ADS-08 | ✓ SATISFIED (код и тесты фазы без изменений, зелёные) |
| SAFE-01 | ✓ SATISFIED |
| SAFE-02 | снято решением пользователя 2026-12-14 (D-11) |
| SAFE-03, SAFE-04 | ✓ SATISFIED |
| ADOP-05 | ✓ SATISFIED |

Замечание по трассировке: таблица в REQUIREMENTS.md (строки 97-109) всё ещё показывает "Gaps Found" для этих ID; статус обновит оркестратор/завершение фазы (не дефект кода).

### Поведенческие проверки

| Проверка | Команда | Результат | Статус |
|----------|---------|-----------|--------|
| Все unit-тесты ядра AD-sync | `python3 -I -m unittest discover -s tests/unit -p 'test_ad_sync_*.py' -t .` | Ran 232 tests, OK | ✓ PASS |
| Воспроизведение WR-01 | временный скрипт: `http_proxy` на локальный sink, `PanelClient("http://127.0.0.1:3000", ...)` | прокси получил `Bearer SECRET` | подтверждено, advisory |
| Маркеры долга | `grep -E "TBD\|FIXME\|XXX"` по `files/xvpn_ad_sync`, тестам AD-sync и fake_* | совпадений нет | ✓ PASS |

`scripts/check.sh` (exit 0 после 08-08) принят по заявлению оркестратора, сам не перезапускал. В 08-08-SUMMARY отмечен один нестабильный чужой тест (`test_spike_stream.PortReadyTest`), вне фазы. Пробы (Step 7c) фаза не объявляет.

### Вес предупреждений инкрементального ревью (08-REVIEW.md: 0 critical, 3 warning, 2 info)

| Находка | Нарушает объявленный must-have/угрозу? | Оценка |
|---------|----------------------------------------|--------|
| WR-01 (env-прокси получает Bearer при http-loopback) | Нет. T-08-20 заявляет "non-loopback http refused", T-08-50 заявляет "редирект не выполняется". Ни одно из них не обещает игнорирование прокси. Но это тот же класс утечки токена, и он подтверждён воспроизведением | ADVISORY (warning), не блокирует. Рекомендуется `ProxyHandler({})`: одна строка, также делает `RedirectTest` независимым от окружения CI. Условия: оператор задаёт `http_proxy` без `no_proxy` для loopback и использует http-URL Panel. В Phase 9 таймер идёт с чистым окружением systemd |
| WR-02 (сбой чтения тела HTTPError выходит сырым исключением) | Нет, fail-closed, записей нет | ADVISORY |
| WR-03 (`_is_loopback` принимает `127.999.1.1`) | Нет: такие строки не разрешаются в реальный адрес | ADVISORY |
| IN-01, IN-02 | Нет | INFO |
| R1-WR-01/WR-02, R1-IN-01/IN-02 (из прошлого ревью) | Нет, SAFE не нарушены | ADVISORY, без изменений |

Решение: ни одно из предупреждений не ломает критерии успеха ROADMAP, SAFE-01/03/04 или декларированные митигации T-08-20/T-08-50. Предупреждения перенесены в `advisory`/диспозицию как открытые.

### Антипаттерны

Заглушек и маркеров долга нет. Известных stubs нет.

### Резюме

Цель фазы достигнута: все пять критериев ROADMAP подтверждены, пробел CR-01 закрыт кодом и тестами на реальных loopback-серверах, регрессий нет. Перед Phase 9 советую закрыть WR-01 (и по возможности WR-02/WR-03) малой правкой в `panel.py`.

---

_Verified: 2026-12-15_
_Verifier: Claude (gsd-verifier)_
