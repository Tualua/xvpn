---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
verified: 2026-12-05T15:00:00Z
status: passed
score: 5/5 must-haves verified
covered_files: [".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-01-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-01-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-02-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-02-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-03-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-03-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-04-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-04-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-05-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-05-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-06-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-06-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-07-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-07-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-08-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-08-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-09-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-09-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-10-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-10-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-11-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-11-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-12-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-12-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-13-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-13-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-14-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-14-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-15-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-15-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-16-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-16-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-17-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-17-SUMMARY.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-18-PLAN.md", ".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-18-SUMMARY.md", "README.md", "docs/variables.md", "examples/inventory/hosts.yml", "playbooks/restore.yml", "playbooks/rollback.yml", "roles/backup/tasks/main.yml", "roles/hardening/tasks/main.yml", "roles/notify/tasks/main.yml"]
covered_digest: "v4:sha256:9d7921a03cd9dbebdfc74038b68f188d32b3241538e344bbe1765fb98521af4d"
behavior_unverified: 0
overrides_applied: 0
behavior_unverified_items: []
re_verification:
  previous_status: human_needed
  previous_score: 5/5
  gaps_closed:
    - "Человеческая проверка 2 (README / quickstart, changed=0): пройдена в 05-UAT.md (реальный Panel-хост, второй прогон ok=728 changed=0)"
    - "DOC-02: в REQUIREMENTS.md теперь [x] и Complete (бухгалтерский пробел закрыт)"
    - "Ревью WR-01, WR-03, WR-04, WR-06, WR-07, IN-01/02/03/05 исправлены; WR-02 принят и задокументирован"
  gaps_remaining: []
  regressions: []
deferred:
  - truth: "Выпуск реального сертификата Let's Encrypt на реальном DNS и срабатывание xvpn-cert-check на реальном webhook"
    addressed_in: "ROADMAP backlog 999.2"
    evidence: "05-UAT.md тест 1: skipped (отложенный follow-up); ROADMAP.md, Phase 999.2"
  - truth: "Откат после повторного прогона частично упавшего обновления (WR-05)"
    addressed_in: "ROADMAP backlog 999.1"
    evidence: "05-REVIEW-DISPOSITION.md: WR-05 deferred; ROADMAP.md, Phase 999.1"
---

# Phase 5: Эксплуатация, hardening и готовность к публикации — отчёт верификации

**Цель фазы:** оператор безопасно эксплуатирует инсталляцию долго (бэкап/восстановление, обновление сменой тега с дампом и откатом, оповещения о сертификатах, hardening хоста); внешний пользователь по README и примерам поднимает Panel + 1 LAN-ноду и получает `changed=0`.
**Проверено:** 2026-12-05
**Статус:** passed
**Повторная верификация:** да (после post-review правок 261204-38q, 261204-vw9, 261205-7yk и 8f749db)

## Что перепроверено после первичного отчёта

Изменённые области прочитаны в коде, а не взяты из SUMMARY:

- `playbooks/restore.yml`: этап validate/stage обёрнут в `block/rescue`; в `rescue` вызывается `restore_cleanup` (удаляет plaintext staging и входящий архив), затем повторный `fail` с причиной. Это закрывает WR-06. Подписка (`subscription-page`) на новом хосте стартует только после reconcile токена (`restore_subpage`).
- `roles/notify/tasks/main.yml`: URL webhook проверяется общим `validate_webhook_url.yml` (WR-07: кавычки и обратные слэши отвергаются), параметры `xvpn_notify_cert_probe_timeout` (1..300) проверяются assert'ом, curl-конфиг `0600` под `no_log`. Закрывает WR-03 и WR-07. Тело отказа не печатает значение URL.
- `playbooks/rollback.yml`, `roles/backup/tasks/{postgres_major,pre_update,restore_apply,restore_validate}.yml`: правки WR-01 (мажор Postgres берётся из тега, а не из digest). Диф с ea6a810: 34 файла, изменения подтверждены.
- `docs/variables.md` перегенерирован из `argument_specs` (gate дрейфа зелёный). Маркеров `TBD/FIXME/XXX` без ссылки в roles, playbooks, scripts, docs, examples, extensions, .github нет (единственное совпадение `XXXXXX` в шаблоне `mktemp`). Вхождений `:latest` в defaults/examples нет.

## Достижение цели

### Наблюдаемые истины (ROADMAP Success Criteria)

| # | Истина | Статус | Доказательства |
|---|--------|--------|----------------|
| 1 | Таймер снимает дампы Postgres, хранит последние N; restore восстанавливает Panel, проверено в VM | VERIFIED | `roles/backup`, `playbooks/restore.yml` (теперь с rescue-очисткой), `vm/ops/{backup,restore,restore_new_host}.yml` (restore_new_host расширен на 147 строк); molecule-vm run 47489088020 на 1304320: success |
| 2 | Смена тега обновляет компонент, перед этим автоматический дамп; rollback возвращает прежний тег; `latest` не используется | VERIFIED (WR-05 в backlog 999.1) | `pre_update.yml`, `image_state.yml`, `image_ref_validate.yml`, `rollback.yml`; `latest` не найден в defaults/examples. Happy path подтверждён VM-тестами; аварийный повтор после частичного обновления вынесен в backlog (см. предупреждения) |
| 3 | Оповещение о скором истечении/сбое продления сертификата Panel/ноды | VERIFIED (реальный LE: отложено, 999.2) | `roles/notify` (OnFailure-хук, `xvpn-cert-check` с таймаутом, ежедневный таймер), `vm/ops/alerts.yml`, `node-vm/ops/alerts.yml`, `webhook_sink.yml` |
| 4 | SSH-drop-in с `sshd -t`, fail2ban + firewalld, dnf-automatic security; каждый компонент отключаем | VERIFIED (WR-02 принят) | `roles/hardening/tasks/{ssh,fail2ban,dnf_automatic}.yml`, переключатели `xvpn_hardening_*_enabled`, `verify_hardening.yml`; WR-02 принят и задокументирован (дефолт `prohibit-password` безопасен) |
| 5 | README/гайды EN+RU, example inventory (Panel + 1 нода), vault-пример; `changed=0`; справочник из `argument_specs` | VERIFIED | `examples/inventory/*` (group_vars перенесён в `all/main.yml`), `vault.yml.example`, `docs/en`, `docs/ru`, `docs/variables.md` + drift-gate; UAT тест 2: реальный Panel-хост, обновление ok=754 changed=46, повтор ok=728 changed=0; CI idempotence на example-значениях |

**Счёт:** 5/5 истин подтверждено, 0 behavior-unverified.

### Покрытие требований

Все 14 ID (OPS-01..05, HARD-01..04, QA-04, QA-06, DOC-01..03) заявлены в PLAN-фронтматтере, имеют `[x]` в `.planning/REQUIREMENTS.md` и `Complete` в таблице трассировки (строки 71-98, 173-190). Осиротевших требований нет. DOC-04 относится к Фазе 2.

| Требование | Статус | Доказательства |
|------------|--------|----------------|
| OPS-01 | SATISFIED | роль backup, таймер, ротация |
| OPS-02 | SATISFIED | restore.yml (теперь с очисткой при отказе), VM-тир |
| OPS-03 | SATISFIED | общий валидатор пинов, state-файл тегов |
| OPS-04 | SATISFIED | дамп перед сменой, rollback.yml |
| OPS-05 | SATISFIED | роль notify, проверка сертификатов Panel и ноды |
| HARD-01..04 | SATISFIED | ssh/fail2ban/dnf_automatic, отдельные переключатели |
| QA-04 | SATISFIED | idempotence changed=0 (CI и UAT на реальном хосте) |
| QA-06 | SATISFIED | матрица ansible-core 2.21/2.22 |
| DOC-01 | SATISFIED | README, docs/en, docs/ru, gate ссылок |
| DOC-02 | SATISFIED | примеры и vault-пример, gate `check_examples.py`, учёт в REQUIREMENTS.md исправлен |
| DOC-03 | SATISFIED | генератор + drift-gate |

### Ревью и безопасность

- `05-REVIEW-DISPOSITION.md`: open 0 (WR-01/03/04/06/07, IN-01/02/03/05 fixed; WR-02 accepted; WR-05 deferred в 999.1; IN-04 deferred).
- `05-SECURITY.md`: `threats_open: 0`.
- Правило gitleaks теперь покрывает ключи `vault_xvpn_*` (8f749db); lint с gitleaks зелёный.

### Автоматические проверки

| Проверка | Результат |
|----------|-----------|
| lint, gate, selfsteal, molecule-container на ad9a5ed (HEAD кода) | success (runs 47507284483/493/476, gate 47507284525) |
| molecule-vm (alma10/rocky10/oracle10) на 1304320 (после правок WR-01) | success (run 47489088020) |
| molecule-node-vm, ручной запуск на e83bada | success, 4 ноги |
| molecule-node-vm, плановые прогоны 2026-12-04 и 2026-12-05 | failure только на ноге oracle10 (traefik.service не стартует на Panel при converge); alma10, rocky10, alma10-core222 success |
| Локальный `scripts/check.sh` | OK (по сообщению оркестратора) |

### Предупреждения (не блокируют)

1. **Нестабильная нога node-vm oracle10.** Два плановых прогона подряд (f01d5f9, 1a403bf) упали на запуске `traefik.service` у Panel; ручной прогон на e83bada был зелёным на всех ногах, а f01d5f9 отличается от него только документацией. Похоже на плавающий сбой стенда (пулл образа/старт), а не регрессию кода, но причина не установлена. На последнем коде (1eca068, правки WR-01 в backup) node-vm не перезапускался; Panel-путь покрыт molecule-vm. Рекомендуется один ручной запуск `molecule-node-vm` перед релизом и разбор падения oracle10.
2. **WR-05 (backlog 999.1).** Повтор после частично упавшего обновления перезаписывает `previous`, rollback в этом аварийном сценарии может указать на неверные ссылки. Исключительно аварийный путь SC2.
3. **WR-02 принят.** `PermitRootLogin no` при root-сессии не защищён guard'ом; дефолт безопасен.

### Проверка человеком

| Тест | Результат |
|------|-----------|
| 1. Реальный Let's Encrypt + реальный webhook-алерт | skipped, отложено в backlog 999.2 (в CI покрыто тестовым ACME и webhook-sink) |
| 2. Прохождение README/quickstart, `changed=0` | passed (UAT 2026-12-05, реальный Panel-хост: update changed=46, повтор changed=0). Чистая установка и нода вручную не прогонялись, покрыты CI converge/idempotence |

Открытых пунктов для человека в рамках фазы нет: пункт 1 осознанно перенесён в backlog пользователем.

### Сводка

Все 5 критериев ROADMAP подтверждены кодом, CI и UAT; все 14 требований учтены и закрыты, блокирующих пробелов нет. Остаточные риски: нестабильная нога oracle10 в node-vm, WR-05 (backlog) и непроверенный на реальном LE контур оповещений (backlog). Фаза готова к закрытию.

---

_Проверено: 2026-12-05_
_Верификатор: Claude (gsd-verifier)_
