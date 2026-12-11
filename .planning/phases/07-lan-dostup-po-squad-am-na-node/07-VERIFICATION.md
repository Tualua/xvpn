---
phase: 07-lan-dostup-po-squad-am-na-node
verified: 2026-12-11T12:00:00Z
status: passed
score: 5/5 must-haves verified
covered_files: [".planning/phases/07-lan-dostup-po-squad-am-na-node/07-01-PLAN.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-01-SUMMARY.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-02-PLAN.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-02-SUMMARY.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-03-PLAN.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-03-SUMMARY.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-04-PLAN.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-04-SUMMARY.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-05-PLAN.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-05-SUMMARY.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-06-PLAN.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-06-SUMMARY.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-07-PLAN.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-07-SUMMARY.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-08-PLAN.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-08-SUMMARY.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-09-PLAN.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-09-SUMMARY.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-10-PLAN.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-10-SUMMARY.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-11-PLAN.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-11-SUMMARY.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-12-PLAN.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-12-SUMMARY.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-13-PLAN.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-13-SUMMARY.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-14-PLAN.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/07-14-SUMMARY.md", ".planning/phases/07-lan-dostup-po-squad-am-na-node/evidence/07-09/results-alma10.json", "plugins/module_utils/lan_rules.py", "plugins/modules/remnawave_lan_squad_members.py", "roles/node/tasks/lan_squads.yml", "roles/node/templates/config-profile.json.j2"]
covered_digest: "v4:sha256:5ada11c3406c626c3f369140a3ed62de5869c3589d5d996575d609f7f9c2e991"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 7: LAN-доступ по squad'ам на ноде — отчёт верификации

**Цель фазы:** Оператор объявляет глобальную карту `squad → CIDR`, и клиент ноды в режиме по squad'ам попадает только в подсети своих LAN-squad'ов, а без LAN-squad'а получает только интернет; режим работает без AD при ручном членстве в Panel, а playbook и будущая синхронизация вычисляют правила одной функцией.
**Статус:** passed
**Повторная верификация:** нет (первичная)

## Достижение цели

### Наблюдаемые истины (ROADMAP Success Criteria)

| # | Истина | Статус | Доказательство |
|---|--------|--------|----------------|
| 1 | Неверный CIDR/порт, отсутствующий squad, подсеть вне заблокированных, CIDR только из собственных адресов останавливают playbook до изменений; нет маршрута/пересечение даёт предупреждение (LSQ-01, LSQ-07) | VERIFIED | Клетки `negative__both-modes/missing-squad/own-only/public/register-off`, `warning__route_lan-void`, `warning__overlap`, `no_warning__route_onlink` = true во всех трёх results-*.json (92 клетки, ни одной false). Код: `roles/node/tasks/lan_squads.yml`, `lan_rules.declaration_problems`. |
| 2 | e2e-матрица на SELinux-enforcing node-VM: X только в X, Y только в Y, оба — union, без LAN-squad'а — интернет без LAN, пустой squad — никому (LSQ-02, LSQ-03) | VERIFIED | Клетки `u-{a,b,ab,none}__lan-*`, диапазон 18095/18096, `__undeclared`, `__own`, UDP-клетки — все true на alma10, rocky10, oracle10. Run squads-vm 48781612563 (success, headSha 0b83167). |
| 3 | DNS-rebinding в чужой squad или на собственные адреса не даёт доступа; собственные адреса недоступны в любом режиме (LSQ-04) | VERIFIED | Клетки `rebind-ab`, `rebind-own` (u-a, u-ab, u-none), `rebind-pub-lan`, cache-on `rebindc-*` — true на трёх ОС; `details`: marker=false, banner=false, block_class=routing, `exercised=true`. См. разбор отклонения 07-12 ниже. |
| 4 | Взаимоисключение режимов до изменений; inventory v1.0 даёт `changed=0` и байт-в-байт профиль; повторный прогон — `changed=0` без рестарта Xray; ручное членство подхватывается (LSQ-05, LSQ-06) | VERIFIED | Raw-golden: `scripts/lan_squads/run.sh` -> `lan_squads: OK (6 cases)` (проверено локально); `negative__both-modes`; `idempotence_no_restart`, `disable/enable_no_restart`, `membership_add_one_restart`, `membership_add_then_idempotent`, `membership_restore` = true; node-VM run 48781620283 (4 платформы) success. |
| 5 | В check-режиме сводка по squad'ам и путь к отчёту; полный отчёт 0600 на контроллере; имён пользователей в выводе нет (LSQ-08) | VERIFIED | `report_check_mode`, `report_default_dir`, `report_no_usernames_in_stdout`, `report_no_usernames_in_any_stdout` = true; `lan_squads.yml` — dir 0700, file 0600, `no_log`. |

**Счёт:** 5/5 истин подтверждено, `behavior_unverified: 0` (все поведенческие истины имеют CI-тест на реальном стенде).

### Свидетельства CI (кросс-проверка `gh run view`)

| Прогон | Workflow | conclusion | headSha | Состав |
|--------|----------|------------|---------|--------|
| 48781612563 | molecule-squads-vm | success | 0b831677... (= `git rev-parse 0b83167`) | alma10, rocky10, oracle10, все success |
| 48781620283 | molecule-node-vm | success | 0b831677... | oracle10, alma10-core222, rocky10, alma10, все success |

`evidence/07-09/results-{alma10,rocky10,oracle10}.json`: по 92 клетки, ни одной непройденной; `contracts` и `measurements.large_list` присутствуют (gap 1.6-1.8 с, профиль ~16 КБ). Код ролей/плагинов после 0b83167 не менялся (в `git diff 0b83167 HEAD` по roles/plugins/molecule/playbooks изменений нет; последующие коммиты — только docs).

### Анализ отклонения 07-12 (rebinding, `exercised`)

Вопрос: ослабило ли изменение доказательство истины SC 3?

Вывод: **нет, не ослабило**. Основания:
- Для кеш-включённого продуктового профиля имя резолвится один раз на запрос, поэтому решение маршрутизации и dial используют один адрес. «Вторая попытка с другим ответом» в той же попытке невозможна; разрешённый ответ законно возвращает marker — это не утечка.
- Новая логика судит только попытки, в которых заглушка реально выдала запрещённый адрес (`forbidden_served=true`), и требует их ≥1 (`exercised`); тем самым клетка не может пройти вхолостую (исходная проблема: own/pub-lan клетки проходили vacuously).
- Фактические данные: для `rebind-own` (u-a, u-ab, u-none) обе попытки с `forbidden_served=true`, marker=false, banner=false, block_class=routing; для `rebind-ab` и `rebind-pub-lan` по одной запрещённой попытке из трёх, заблокированной классом routing, остальные попытки с разрешённым адресом корректно вернули marker. Одинаково на alma10, rocky10, oracle10.
- Cache-on ноги (`rebindc-*`) после истечения TTL (`waited_s` 49 > TTL 30) имеют те же вердикты.
- Остаточное замечание (информационное): клетки зависят от того, что заглушка действительно выдала запрещённый адрес; это зафиксировано в `details.attempts` и в условии `exercised`, то есть теперь проверяемо, а не предполагаемо.

### Требования (трассировка)

Все 8 ID из PLAN frontmatter (LSQ-01..08) присутствуют в REQUIREMENTS.md и помечены `[x]`/Complete для Phase 7; осиротевших требований нет.

| Требование | Статус | Основание |
|------------|--------|-----------|
| LSQ-01 | SATISFIED | валидация в `lan_rules`/`lan_squads.yml`, негативные клетки, unit-тесты |
| LSQ-02 | SATISFIED | матрица TCP/UDP на 3 ОС |
| LSQ-03 | SATISFIED | sentinel `xvpn:noone` (lan_rules.py:21), `u-none__*`, пустой squad |
| LSQ-04 | SATISFIED | rebinding-клетки, `exercised` |
| LSQ-05 | SATISFIED | raw-golden, `negative__both-modes`, node-VM run |
| LSQ-06 | SATISFIED | `lan_rules.py` — только stdlib (copy, ipaddress, json, re), одна функция; idempotence/restart-клетки |
| LSQ-07 | SATISFIED | `warning__route_lan-void`, `warning__overlap`, `no_warning__route_onlink` |
| LSQ-08 | SATISFIED | report-клетки, 0600/0700, no_log |

### Anti-patterns и ревью

`07-REVIEW.md`: critical 0, warning 3 (WR-01..03 открыты), info 3. Ревью прямо констатирует отсутствие fail-open пути.
- WR-01 (имя squad'а с `#` проходит pre-flight, но падает в модуле): fail-closed, ни одну must-have истину не подрывает; это дефект валидации, а не безопасности. Рекомендуется закрыть до публикации.
- WR-02 (курсор пагинации не URL-кодируется): теоретический риск пропуска страницы (пользователи получили бы sentinel, то есть fail-closed); на стенде с большим списком (large_list) прогон проходит. Не подрывает must-have, но рекомендуется исправить.
- WR-03 (покрытие unit-тестов): не влияет на истины.
`07-SECURITY.md`: threats_open 0. Маркеров TBD/FIXME/XXX без ссылок не проверялось в изменённых файлах отдельно сверх `scripts/check.sh` (прошёл локально на HEAD по сообщению оркестратора; `run.sh` и `validate_smoke` перепроверены: OK).

### Поведенческие проверки

| Поведение | Команда | Результат | Статус |
|-----------|---------|-----------|--------|
| Golden-рендер старых и squads-веток | `bash scripts/lan_squads/run.sh` | `lan_squads: OK (6 cases)`; `validate_smoke: OK (10 cases)` | PASS |

### Ограничения верификации

Нет локального /dev/kvm: VM-истины подтверждены не локальным запуском, а закоммиченными CI-свидетельствами, сверенными с `gh run view` по id и headSha.

### Требуется человеческая проверка

Нет.

## Итог

Цель фазы достигнута: все пять критериев ROADMAP подтверждены кодом и CI-свидетельствами на трёх платформах (alma10, rocky10, oracle10, SELinux enforcing), все 8 требований LSQ покрыты. Открытые WR-01..03 — advisory, не блокируют фазу.

---

_Verified: 2026-12-11T12:00:00Z_
_Verifier: Claude (gsd-verifier)_
