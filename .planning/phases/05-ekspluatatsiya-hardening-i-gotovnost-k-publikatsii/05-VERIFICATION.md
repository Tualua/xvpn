---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
verified: 2026-12-03T07:10:00Z
status: human_needed
score: 5/5 must-haves verified
covered_files: [".planning/phases/05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii/05-01-PLAN.md", "README.md", "docs/variables.md", "examples/inventory/hosts.yml", "playbooks/restore.yml", "playbooks/rollback.yml", "roles/backup/tasks/main.yml", "roles/hardening/tasks/main.yml", "roles/notify/tasks/main.yml"]
covered_digest: "v4:sha256:131900c827670d9b85f3294d1d350ac2e55a766b019732dea677356c2f4e71f0"
behavior_unverified: 0
overrides_applied: 0
behavior_unverified_items: []
human_verification:
  - test: "Выпуск реального сертификата Let's Encrypt на реальном DNS (Panel и нода), затем проверка оповещения xvpn-cert-check на реальном webhook"
    expected: "Сертификат выпускается по HTTP-01; при искусственно заниженном пороге дней приходит webhook-оповещение"
    why_human: "CI использует тестовый стенд (webhook-sink, тестовый ACME); реальный LE и реальный DNS в CI недоступны"
  - test: "Внешний пользователь проходит README / docs/en/quickstart.md (и docs/ru/quickstart.md) с нуля на двух чистых Rocky/Alma 10 хостах"
    expected: "Panel + 1 LAN-нода поднимаются по примеру inventory; второй прогон даёт changed=0"
    why_human: "CI доказывает converge и changed=0 на example-значениях, но понятность документации внешнему читателю программно не проверить"
---

# Phase 5: Эксплуатация, hardening и готовность к публикации — отчёт верификации

**Цель фазы:** оператор безопасно эксплуатирует инсталляцию долго (бэкап/восстановление, обновление сменой тега с дампом и откатом, оповещения о сертификатах, hardening хоста); внешний пользователь по README и примерам поднимает Panel + 1 LAN-ноду и получает `changed=0`.
**Проверено:** 2026-12-03
**Статус:** human_needed (автоматические проверки пройдены; блокирующих пробелов нет)
**Повторная верификация:** нет, первичная

## Достижение цели

### Наблюдаемые истины (ROADMAP Success Criteria)

| # | Истина | Статус | Доказательства |
|---|--------|--------|----------------|
| 1 | Таймер снимает дампы Postgres, хранит последние N; restore восстанавливает Panel, проверено в VM | VERIFIED | `roles/backup` (таймер `xvpn-panel-backup.timer`, `xvpn_backup_keep: 7`, OnFailure -> notify), `playbooks/restore.yml`; сценарии `extensions/molecule/vm/ops/{backup,restore,restore_new_host}.yml`; CI molecule-vm run 47036361621 на f3108ad: alma10/rocky10/oracle10 success |
| 2 | Смена тега обновляет компонент, перед этим автоматический дамп; rollback возвращает прежний тег; `latest` не используется | VERIFIED (см. WR-05) | `roles/backup/tasks/pre_update.yml`, `roles/podman_rootless/tasks/{image_state,image_ref_validate}.yml`, `playbooks/rollback.yml`; `vm/ops/update_rollback.yml`, `node-vm/ops/rollback.yml`; валидатор отвергает `latest/dev/main/...`; в defaults/examples `:latest` не найден (единственное вхождение — assert-запрет в `roles/node/tasks/main.yml:28`) |
| 3 | Оповещение о скором истечении/сбое продления сертификата Panel/ноды | VERIFIED (реальный LE: человек) | `roles/notify` (`xvpn-notify@.service` OnFailure-хук, `xvpn-cert-check` с `openssl -checkend`, ежедневный таймер), пользовательский хук для rw-panel; `vm/ops/alerts.yml`, `node-vm/ops/alerts.yml`, `shared/webhook_sink.yml` |
| 4 | SSH-drop-in с `sshd -t`, fail2ban + firewalld, dnf-automatic security; каждый компонент отключаем | VERIFIED (см. WR-02) | `roles/hardening/tasks/{ssh,fail2ban,dnf_automatic}.yml`; SSH через `fedora.linux_system_roles.sshd` с guard'ом key-сессии (журнал sshd, SSH_CONNECTION); переключатели `xvpn_hardening_*_enabled`; `shared/verify_hardening.yml`; node-vm все 4 ноги success |
| 5 | README/гайды EN+RU, example inventory (Panel + 1 нода) и vault-пример; полный playbook, `changed=0` на матрице 2.21/2.22; справочник из `argument_specs` | VERIFIED (внешний читатель: человек) | `examples/inventory/*`, `vault.yml.example`, `examples/site.yml`; node-vm converge грузит значения из `examples/inventory` и импортирует `playbooks/site.yml`; idempotence run 47031410615: node ok=470 changed=0, panel ok=723 changed=0 (alma10), ноги rocky10, oracle10, alma10-core222 success; lint и molecule-container матрица `core: [2.21, 2.22]` success на 2f0a578; `scripts/gen_variables.py` + `docs/variables.md` + gate дрейфа; `docs/en` (8 гайдов), `docs/ru` (4 гайда); `gate` workflow success на HEAD ea6a810 |

**Счёт:** 5/5 истин подтверждено, 0 behavior-unverified.

### Покрытие требований

| Требование | План(ы) | Статус | Доказательства |
|------------|---------|--------|----------------|
| OPS-01 | 05-03, 05-04 | SATISFIED | роль backup, таймер, ротация, age-check |
| OPS-02 | 05-06, 05-07, 05-08 | SATISFIED | restore.yml (тот же и новый хост, отказы на подделанных архивах), VM-тир |
| OPS-03 | 05-09, 05-10 | SATISFIED | общий валидатор пинов, state-файл тегов |
| OPS-04 | 05-06, 05-10, 05-11 | SATISFIED | дамп перед сменой, rollback.yml (Panel/Traefik/нода) |
| OPS-05 | 05-02, 05-04, 05-05, 05-06 | SATISFIED | роль notify, проверка сертификатов Panel и ноды |
| HARD-01 | 05-12 | SATISFIED | ssh.yml |
| HARD-02 | 05-13 | SATISFIED | fail2ban.yml |
| HARD-03 | 05-14 | SATISFIED | dnf_automatic.yml |
| HARD-04 | 05-12, 05-13, 05-14 | SATISFIED | отдельные переключатели, проверены в контейнерном тире |
| QA-04 | 05-15 | SATISFIED | idempotence changed=0 на node-vm |
| QA-06 | 05-01, 05-15 | SATISFIED | матрица 2.21/2.22 в lint/molecule-container/node-vm |
| DOC-01 | 05-17, 05-18 | SATISFIED | README, docs/en, docs/ru, gate ссылок |
| DOC-02 | 05-15, 05-16 | SATISFIED по коду; БУХГАЛТЕРСКИЙ ПРОБЕЛ | примеры и vault-пример есть, gate `check_examples.py`; но в `.planning/REQUIREMENTS.md` строка 96 остаётся `[ ]` и трассировка (строка 189) `Pending`. 05-15-SUMMARY сознательно оставил её открытой до 05-16, а 05-16 галочку не поставил |
| DOC-03 | 05-16 | SATISFIED | генератор + drift-gate |

Осиротевших требований нет: все 14 ID фазы заявлены в PLAN-фронтматтере. DOC-04 относится к Фазе 2 и сюда не входит.

### Ревью-замечания (disposition: open) и их влияние на must-have

0 критических, 7 warnings; все подтверждены чтением кода, на счёт истин не влияют, но честно фиксируются:

| ID | Влияние | Оценка |
|----|---------|--------|
| WR-05 | Повтор после частично упавшего обновления перезаписывает `previous` (см. `image_state.yml`: `previous: deployed` при любом различии), rollback может указать на неверные ссылки | Ослабляет SC2 в аварийном сценарии (сбой на середине + повтор). Happy path (смена тега -> rollback) подтверждён VM-тестами. Рекомендуется исправить до публикации |
| WR-02 | Guard не связывает `PermitRootLogin no` с root-сессией. Значение по умолчанию `prohibit-password` безопасно (ключевая root-сессия остаётся рабочей) | Ослабляет «без потери доступа» только при явной опции `no` и root-подключении. Дефолт и ключевой guard работают |
| WR-01 | Postgres-ссылка `tag@sha256` ломает разбор мажора (манифест, restore-gate, pre-update) | Затрагивает только digest+tag пины; точные теги работают. Валидатор допускает такую форму, значит это реальная несогласованность |
| WR-06 | Неудачный restore оставляет staging с секретами и остановленную subscription-page | Ухудшает аварийный путь OPS-02, не успешный restore |
| WR-03 | cert-check без timeout, может зависнуть и заглушить оповещение | Ослабляет SC3 при зависшем handshake |
| WR-04 | Режим каталога бэкапов «прыгает» между прогонами | Потенциальная неидемпотентность; в CI `changed=0` на example-значениях достигнут |
| WR-07 | Недостаточное экранирование URL webhook в curl-конфиге | Операторский ввод, не внешний; низкий риск |

Решение: ни одно замечание не превращает истину в FAILED (счёт 5/5 сохранён), но WR-05, WR-03, WR-02 рекомендуется закрыть до публичного релиза.

### Антипаттерны

Маркеров `TBD/FIXME/XXX` без ссылки на задачу в roles, playbooks, scripts, docs, examples, extensions, .github не найдено. Заглушек нет.

### Автоматические проверки

| Проверка | Результат |
|----------|-----------|
| CI lint 2.21+2.22 на 2f0a578 | success |
| molecule-container (6 ног) на 2f0a578 | success |
| molecule-vm alma10/rocky10/oracle10 на f3108ad | success |
| molecule-node-vm 4 ноги (alma10, rocky10, oracle10, alma10-core222) на f3108ad | success; idempotence changed=0 |
| gate (docs, примеры, переменные) на ea6a810 | success |
| Роли/playbooks/extensions после f3108ad | менялись только argument_specs (3fac3e0), VM-тир на них не перезапускался: низкий риск |
| Локальный `scripts/check.sh` | запущен, не дождался завершения; опираюсь на CI gate |

### Необходима проверка человеком

1. **Реальный Let's Encrypt и DNS.** Выпуск сертификата и срабатывание оповещения на живом webhook. CI использует тестовые стенды.
2. **Сквозной проход README внешним пользователем** на чистых хостах (EN и RU quickstart): понятность, полнота, `changed=0` на втором прогоне.

### Сводка

Фаза достигла цели по коду и CI-свидетельствам: все 5 критериев подтверждены. Блокеров нет. Статус `human_needed` из-за двух пунктов, которые принципиально проверяет только человек. Отдельно: исправить учёт DOC-02 в REQUIREMENTS.md (поставить `[x]`, статус `Complete`) и рассмотреть закрытие WR-05/WR-03/WR-02 до публикации.

---

_Проверено: 2026-12-03_
_Верификатор: Claude (gsd-verifier)_
