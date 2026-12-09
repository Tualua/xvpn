---
phase: 06-spayk-i-fiksatsiya-dizayna-geyt
verified: 2026-12-09T07:00:00Z
status: passed
score: 5/5 must-haves verified
covered_files:
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-01-PLAN.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-01-SUMMARY.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-02-PLAN.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-02-SUMMARY.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-03-PLAN.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-03-SUMMARY.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-04-PLAN.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-04-SUMMARY.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-05-PLAN.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-05-SUMMARY.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-06-PLAN.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-06-SUMMARY.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-07-PLAN.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-07-SUMMARY.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-08-PLAN.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-08-SUMMARY.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-09-PLAN.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-09-SUMMARY.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-10-PLAN.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-10-SUMMARY.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-11-PLAN.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-11-SUMMARY.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/06-FINDINGS.md"
  - ".planning/phases/06-spayk-i-fiksatsiya-dizayna-geyt/evidence/09-full/run.json"
  - "extensions/molecule/shared/files/xvpn_spike_ldap.py"
  - "extensions/molecule/shared/files/xvpn_spike_panel.py"
  - "extensions/molecule/spike-v11/tasks/c3.yml"
  - "extensions/molecule/spike-v11/tasks/samba.yml"
covered_digest: "v4:sha256:1b0465f5f7a756278969ae21960f387a3c571af2e6e71f842d5a87b6443410d3"
behavior_unverified: 0
overrides_applied: 1
overrides:
  - must_have: "Выбранная для CI версия Samba AD DC возвращает верный результат на фильтр 1.2.840.113556.1.4.1941 (вложенные группы)"
    reason: "Фильтр 1941 нестабилен на Samba 4.22 (три прогона: true/false/false, причина не установлена). Пользователь выбрал samba-1941-client-side-expand: Phase 8 раскрывает вложенные группы на клиенте, серверный 1941 не используется. Фильтр 803, LDAPS с проверкой CA и paging подтверждены."
    accepted_by: "пользователь (06-FINDINGS.md, ## Decisions taken, пункт samba-filters)"
    accepted_at: "2026-12-09T00:00:00Z"
---

# Phase 6: Спайк и фиксация дизайна (гейт) — отчёт о верификации

**Цель фазы:** допущения о Xray и Panel, на которых стоит дизайн v1.1, проверены на живой VM с Panel 3.4.11 и нодой 3.4.6, а форма правил, ключ клиента и набор scope'ов зафиксированы в решениях до планирования фаз 7–9.
**Проверено:** 2026-12-09
**Статус:** passed (с одним принятым пользователем отклонением; DSGN-04 остаётся Pending, см. ниже)
**Повторная верификация:** нет, первичная

Верификация сверяла утверждения SUMMARY/FINDINGS с исходными JSON авторитетного прогона `evidence/09-full/48234518360/.../panel/*.json`, а не с пересказом.

## Достижение цели

### Наблюдаемые истины (критерии успеха ROADMAP)

| # | Истина | Статус | Доказательство |
|---|--------|--------|----------------|
| 1 | Ключ `email` Xray определён, последствия (rename, повторное имя) записаны (DSGN-01) | ✓ VERIFIED | `c1.json`: status passed, `email_key: id`, asserts `email_is_id`, `email_is_not_username`, `recreated_username_new_id` все true. Решения и следствия: FINDINGS `## C1`, `## Changes for Phases 7-9`. |
| 2 | `user`+`ip` → `DIRECT-<squad>` с `finalRules`+`UseIP`: только член, по IP и домену, rebinding, sentinel (DSGN-02) | ✓ VERIFIED | `c3.json`: status passed, 45 asserts, ни одного не-true (проверено скриптом). Матрица 33 клетки, cache-on rebinding, `empty_user_fails_open`, sentinel. Флейк в superseded-прогоне 48228992500 закрыт пользователем как харнесс-класс; авторитетный прогон чист. |
| 3 | Рестарт при PATCH только `user`, длительность разрыва, 1k/5k/20k против лимита тела, потолок записан (DSGN-03) | ✓ VERIFIED | `c7.json` и `c7load.json`: passed; `user_only_patch_restarts`, `identical_patch_no_restart`, `permutation_restarts`, `load_1000_all_connected`, synthetic 5000/20000 ok. FINDINGS `## Measurements` и `Ceiling 1000 (D-11): proven`. Непроверенные пункты (разрыв потока при больших списках, throttling >1000) честно помечены `unverified` с тест-пунктами Phase 7. |
| 4a | Строки scope'ов из `GET /api/tokens/scopes`, токен синхронизации выполняет все вызовы, негативы 403 (DSGN-04, часть Panel) | ✓ VERIFIED | `c10.json`: passed, ни одного не-true assert; 63 строки каталога, 11 `scoped_*_ok`, `scoped_nodes_forbidden`, `scoped_tokens_forbidden`. |
| 4b | Samba AD отвечает верно на фильтры 1941 и 803 (DSGN-04, часть Samba) | ✓ PASSED (override) для 1941; ✓ VERIFIED для 803 | `samba.json`: `filter_803_exact: true`, `ldaps_*`, `paging_complete` true; **`filter_1941_exact: false`**, `filter_combined_exact: false`. Три прогона: true/false/false. Отклонение принято пользователем (`samba-1941-client-side-expand`). |
| 5 | Каждое неподтверждённое допущение даёт записанное изменение дизайна 7–9; вторичные вопросы отвечены | ✓ VERIFIED | `## Changes for Phases 7-9` и `## Decisions taken` в 06-FINDINGS.md. Secondary: `secondary.json` passed, disable не рвёт открытую сессию (`disabled_new_connect_refused_*` true); C9 DNS глобален (`c9_user_rule_not_matched`); `description_2000_roundtrip`. Решения `disable-live-session`, `samba-filters`, `samba`, `c3-undecided` зафиксированы с датой и автором. |

**Оценка:** 5/5 (один критерий закрыт через override).

### Честная оценка DSGN-04

Формулировка требования («подтверждены ... поддержка фильтров `LDAP_MATCHING_RULE_IN_CHAIN` и битового UAC») по фильтру 1941 **не выполнена измерением**: это наблюдаемый факт (`filter_1941_exact: false` в авторитетном прогоне, true лишь в одном из трёх). Это не пробел реализации спайка, потому что спайк обязан был измерить и измерил; он выявил, что допущение ложно или нестабильно. Цель фазы («допущения проверены, дизайн зафиксирован до планирования 7–9») при этом достигнута: допущение опровергнуто как надёжное, и решение пользователя заменило его клиентским раскрытием, что записано в ADS-01, критерий 1 Phase 8 и ADOP-06. Следовательно, это принятое пользователем отклонение (override), а не блокирующий gap. Оставлять DSGN-04 в REQUIREMENTS.md как Pending корректно и честно; закрывать галочкой его нельзя без изменения формулировки.

Предупреждение (не блокер): чтобы Pending не висел вечно на трекинге milestone, при аудите v1.1 переформулировать DSGN-04 (разделить на «scope'ы токена» и «Samba: 803, LDAPS, paging подтверждены; 1941 не используется, решение о клиентском раскрытии») или явно принять как закрытый по решению.

### Обязательные артефакты

| Артефакт | Ожидание | Статус | Детали |
|----------|----------|--------|--------|
| `evidence/09-full/48234518360/.../panel/{c1,c3,c7,c7load,c10,samba,secondary}.json` | Доказательства авторитетного прогона | ✓ VERIFIED | Присутствуют, значения совпадают с FINDINGS. Прогон помечен `conclusion: failure` на уровне job только из-за части `samba` (1941 false), остальные части passed. |
| `evidence/09-full/run.json` | Метаданные, supersede первого прогона | ✓ VERIFIED | `superseded_by: 48234518360`, причина харнесса записана. |
| `extensions/molecule/shared/files/xvpn_spike_*.py`, `tasks/*.yml`, `samba-ad/*` | Хелперы и сценарии спайка | ✓ VERIFIED | Существуют, непустые, с unit-тестами `tests/unit/test_spike_*.py`; маркеров TBD/FIXME/XXX нет. |
| `06-FINDINGS.md` | Решения, измерения, изменения 7–9 | ✓ VERIFIED | Содержательный, ссылается на конкретные ключи JSON; `## Open decisions: none`. |

### Покрытие требований

| Требование | План | Статус | Доказательство |
|------------|------|--------|----------------|
| DSGN-01 | 06-01, 06-02, 06-04, 06-09, 06-10 | ✓ SATISFIED | C1 (см. истину 1); REQUIREMENTS.md: Complete |
| DSGN-02 | 06-03, 06-04, 06-09, 06-10 | ✓ SATISFIED | C3/C4/C9 (истина 2); REQUIREMENTS.md: Complete |
| DSGN-03 | 06-03, 06-05, 06-06, 06-09, 06-10, 06-11 | ✓ SATISFIED | C7, c7load (истина 3); REQUIREMENTS.md: Complete |
| DSGN-04 | 06-07, 06-08, 06-09, 06-10 | ⚠️ PARTIAL (принято пользователем) | Scope'ы и 803/LDAPS/paging подтверждены; 1941 не подтверждён, решение о клиентском раскрытии. REQUIREMENTS.md: Pending (корректно) |

Все четыре ID из frontmatter планов учтены в REQUIREMENTS.md; ORPHANED требований нет.

### Анти-паттерны

| Файл | Строка | Паттерн | Серьёзность | Влияние |
|------|--------|---------|-------------|---------|
| `06-REVIEW-DISPOSITION.md` | — | 10 находок ревью (WR-01..05, IN-01..05) в статусе `open`, не триажены | ⚠️ Warning | Касаются тестовых хелперов спайка (например, `create-users` с кодом 0 при частичном создании, пароль Samba через `ps`), на дизайн-вывод не влияют; пароль относится к эфемерной VM. Нужен триаж до переиспользования хелперов в Phase 7/9. |
| `deferred-items.md` | — | Красный gitleaks на планировочных документах; флейк `test_override_keys_discarded_on_create` | ℹ️ Info | Вне файлов фазы, записано как отложенное. |

Маркеры TBD/FIXME/XXX в изменённых кодовых файлах: не найдены.

### Проверка поведения и зондов

Фаза является спайком: поведенческие истины подтверждены измерениями на живой VM (рестарт, разрыв, rebinding), а не наличием символов, поэтому PRESENT_BEHAVIOR_UNVERIFIED нет. Повторный запуск CI-прогона не выполнялся (требует VM и сети); верификация опирается на сохранённые JSON-артефакты прогона 48234518360. Это приемлемое ограничение, но число было прочитано из файлов напрямую, а не из пересказа.

### Требуется проверка человеком

Нет.

### Итог

Цель фазы достигнута: ключ клиента (`id`), форма правил (`DIRECT-{squad}` + `finalRules` + `UseIP`, sentinel `xvpn:noone`, порядок правил, сортировка `user`), цена изменения состава (~0.12 с рестарт, ~1.7 с разрыв, потолок 1000) и набор scope'ов (ровно четыре строки) подтверждены измерением и записаны до планирования фаз 7–9. Единственное неподтверждённое допущение (фильтр 1941 на Samba) обработано как предписано критерием 5: записано изменение дизайна и решение пользователя. Блокеров нет.

---

_Проверено: 2026-12-09_
_Верификатор: Claude (gsd-verifier)_
