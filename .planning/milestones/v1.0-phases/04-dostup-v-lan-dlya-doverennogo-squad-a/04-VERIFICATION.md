---
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
verified: 2026-11-30T17:00:00Z
status: passed
score: 4/4 must-haves verified
covered_files:
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-01-PLAN.md
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-01-SUMMARY.md
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-02-PLAN.md
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-02-SUMMARY.md
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-03-PLAN.md
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-03-SUMMARY.md
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-04-PLAN.md
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-04-SUMMARY.md
  - README.md
  - extensions/molecule/node-vm/verify.yml
  - extensions/molecule/node/verify.yml
  - extensions/molecule/shared/verify_client.yml
  - extensions/molecule/shared/verify_node_panel.yml
  - plugins/filter/node_lan.py
  - plugins/module_utils/remnawave.py
  - plugins/modules/remnawave_config_profile.py
  - plugins/modules/remnawave_node.py
  - roles/node/defaults/main.yml
  - roles/node/meta/argument_specs.yml
  - roles/node/tasks/decommission.yml
  - roles/node/tasks/lan.yml
  - roles/node/tasks/main.yml
  - roles/node/tasks/register.yml
  - roles/node/templates/config-profile.json.j2
  - roles/node/vars/main.yml
  - tests/unit/fake_panel.py
  - tests/unit/test_node.py
covered_digest: "v4:sha256:2c5043d1f17b082b4b0f7c7502ed35276903267e2d1426102245ab40195805b1"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: human_needed
  previous_score: 4/4
  gaps_closed:
    - "CI на текущем дереве (единственный пункт human_verification прошлого отчёта)"
  gaps_remaining: []
  regressions: []
---

# Фаза 4: Доступ в LAN для доверенного squad'а - отчёт о верификации

**Цель фазы:** Оператор объявляет в inventory приватные подсети за нодой, и клиенты ноды через единственный инбаунд на 443 получают к ним доступ (по IP и внутренним именам); за пределами объявленных подсетей, включая саму ноду, ничего приватного не достижимо, что доказывают e2e-тесты.
**Проверено:** 2026-11-30 (код: 7726442; HEAD 47f40d6 отличается от него только двумя docs-коммитами ревью)
**Статус:** passed
**Повторная верификация:** да (прошлый отчёт: human_needed, устарел по отпечатку после гонки применения профиля и ревью-фиксов WR-05..WR-07, IN-05..IN-08)

## Границы доказательств

- **CI на текущем коде.** Подтверждено через `gh run view` на headSha 7726442: molecule-node-vm 46403186506 (alma10, oracle10, rocky10: success), lint 46403113835, gate 46403113939, selfsteal 46403113729, molecule-container 46403113829 (container, node, preflight: success). `git diff 7726442 HEAD` затрагивает только `04-REVIEW.md` и `04-REVIEW-DISPOSITION.md`.
- **Локально:** `bash scripts/check.sh` (ansible-lint, yamllint, юнит-тесты, сборка коллекции) завершился `check.sh: OK`.
- **Не менялось с 11b6711 (прошлого подтверждённого e2e):** `roles/node/templates/config-profile.json.j2`, `roles/node/tasks/lan.yml`, `extensions/molecule/shared/*`. В `extensions/molecule/node-vm/verify.yml` изменён только комментарий. Профиль Xray и e2e-матрица прежние.
- **Не выполнялось в этой сессии:** сами molecule-прогоны (нет podman и ВМ); опора на CI-прогоны выше.

## Достижение цели

### Наблюдаемые истины (ROADMAP Success Criteria)

| # | Истина | Статус | Доказательства |
|---|--------|--------|----------------|
| 1 | Непустой `xvpn_node_lan_cidrs` включает LAN на существующем инбаунде (443); второго инбаунда и новых портов нет | VERIFIED | Шаблон профиля не менялся: один элемент `inbounds`, LAN-ветка меняет `outbounds`/`routing`/`dns`. `xvpn_node_lan_cidrs: []` по умолчанию. Shape-assert в `verify_node_panel.yml`, node-vm 46403186506 success |
| 2 | Клиент достигает хоста в объявленной подсети по IP и по внутреннему имени через LAN-DNS | VERIFIED | Кейсы `client-lan-ip`, `client-lan-name` в `shared/verify_client.yml`; node-vm success на 3 платформах (HEAD-код) |
| 3 | Не достижимы own-адреса ноды (LAN-IP, 127.0.0.1:22), link-local, приватное вне подсетей, в т.ч. через домены; нода без LAN блокирует всё приватное | VERIFIED | Порядок own BLOCK, LAN DIRECT, blocked закреплён шаблоном и модулем (`enforce_own_and_lan`, `enforce_dns`); негативы VM-тира и selfsteal-gate (реальный Xray) success. WR-02/WR-03 лишь добавили запреты |
| 4 | Позитивные и негативные e2e входят в Molecule VM-тир и проходят | VERIFIED | node-vm 46403186506 и пять предшествующих зелёных прогонов (46361630754, 46366010990, 46370088053, 46390940377, 46396515309): 18 платформенных прогонов подряд success; контейнерный сценарий `node` с изменёнными негативами тоже success (46403113829) |

**Счёт:** 4/4. Поведенческих истин без теста: 0.

### Гонка применения профиля (11b6711 -> 4564c50 и далее)

Ночной прогон 46349308992 (oracle10): LAN оставался достижимым после переключения профиля на no-LAN, так как роль возвращалась раньше, чем нода применила профиль (`isConnected` не меняется при пуше профиля).

| Элемент | Проверка в коде | Статус |
|---------|-----------------|--------|
| `wait_applied` в `plugins/modules/remnawave_node.py` | Читал реализацию: ждёт, пока нет летящего start-job (`isConnecting` false, `isConnected` true), запоминает `lastStatusChange`, шлёт `POST /actions/restart` с `forceRestart=false`, ждёт завершения job после запроса. Не оставшийся без подтверждения job приводит к `fail_json` с диагностикой | VERIFIED |
| Включение при изменениях | `if p["wait_applied"] or changed or pending` внутри `wait_connected`; роль передаёт `wait_applied: xvpn_node_profile is changed` (`register.yml`) | VERIFIED |
| Маркер pending-apply (WR-05) | `mark_apply_pending` до PATCH профиля и узла, `_clear` только после подтверждённого re-sync; повторный запуск подхватывает маркер и сообщает `changed` | VERIFIED |
| WR-06 | `os.makedirs(..., exist_ok=True)`, проверка, что каталог не symlink, запись через `mkstemp` + `os.replace` | VERIFIED |
| WR-07 | `completes = pending and (check_mode or wait_connected)`: без завершения применения маркер остаётся и `changed` не ставится | VERIFIED |
| IN-06 | модуль отказывает при `wait_retries < 3` с `wait_connected`; роль проверяет `xvpn_node_connect_retries >= 3` | VERIFIED |
| IN-07 | файл маркера `node-<tag[:64]>-<sha256(name)>.pending` (`roles/node/vars/main.yml`) | VERIFIED |
| IN-08 | assert: каталог непустой, абсолютный, не `/`, без компонент `.`/`..` (`tasks/main.yml`) | VERIFIED |
| IN-05 / юнит-тесты | `fake_panel.py` моделирует устаревший start-job; `tests/unit/test_node.py` (+271 строка) входит в `check.sh` (OK). Фиксер проверил мутациями | VERIFIED |
| Статистика | 6 подряд зелёных node-vm, 18 платформенных прогонов; исходный сбой был редким (~1 из 6) | достаточно, остаточный риск низкий |

### Обязательные артефакты

| Артефакт | Статус | Детали |
|----------|--------|--------|
| `roles/node/templates/config-profile.json.j2` | VERIFIED | не менялся после 11b6711, wired через `register.yml` |
| `roles/node/tasks/lan.yml` | VERIFIED | не менялся |
| `plugins/filter/node_lan.py` | VERIFIED | валидация ужесточена (WR-01/03, IN-01/02/04), юнит-тесты проходят |
| `plugins/modules/remnawave_config_profile.py` | VERIFIED | enforce-проверки, маркер |
| `plugins/modules/remnawave_node.py`, `module_utils/remnawave.py` | VERIFIED | substantive, подключены ролью (`register.yml`, `decommission.yml`) |
| `extensions/molecule/node-vm/*`, `shared/*`, `node/verify.yml` | VERIFIED | прогнаны в CI на 7726442 |
| `README.md`, `argument_specs.yml`, `defaults/main.yml` | VERIFIED | добавлены CGNAT-заметка и `xvpn_node_panel_pending_dir` |

### Покрытие требований

| Требование | Источник (PLAN) | Статус | Доказательства |
|-----------|-----------------|--------|----------------|
| LAN-01 | 04-02, 04-03, 04-04 | SATISFIED | один инбаунд 443, список из `xvpn_node_lan_cidrs` |
| LAN-02 | 04-02, 04-03, 04-04 | SATISFIED | `client-lan-ip`, `client-lan-name`, node-vm success |
| LAN-03 | 04-01, 04-02, 04-03, 04-04 | SATISFIED | own BLOCK, негативы VM-тира и selfsteal, валидации WR-02/WR-03 |
| LAN-04 | 04-04 | SATISFIED | e2e в node-vm на 3 платформах |

Все четыре ID заявлены в PLAN-frontmatter и отмечены Complete в REQUIREMENTS.md. Осиротевших требований Фазы 4 нет.

### Антипаттерны

TBD/FIXME/XXX в изменённых коммитами файлах нет. Заглушек нет: новые функции содержательны и покрыты юнит-тестами.

### Ревью, UAT, безопасность

- 04-REVIEW.md (инкрементальное ревью фиксов 2614c68, 023be9a, c9d107c, e9e5228): `status: clean`, 0 замечаний. 04-REVIEW-DISPOSITION.md: 15 найденных, 0 открыто.
- 04-UAT.md: 14/14 (пункт 14, CI после ревью-фиксов, подтверждён пользователем).
- 04-SECURITY.md: 22/22 угроз закрыто.
- **T-04-05 (принятый риск: один PATCH + рестарт на ноду при апгрейде).** Суть сохраняется. Изменение: после PATCH измененной ноды роль шлёт один `POST /actions/restart` с `forceRestart=false`; нода перезапускает Xray только при отличии хэша конфига, то есть дополнительного разрыва сессий для неизменного конфига нет. Маркер добавляет повторный re-sync лишь после прерванного запуска; неизменённый прогон маркера не находит и остаётся `changed=0`. Риск не расширился. Заметка о маркере и файле на Panel-хосте (`/var/lib/xvpn-node-sync`, 0700) относится к новой поверхности: она локальна для root и защищена проверкой symlink.

### Требуется проверка человеком

Нет. Прошлый пункт (CI на текущем дереве) закрыт зелёными прогонами на 7726442.

### Итог

Цель достигнута: профиль и LAN-ветка не изменились и доказаны e2e на трёх платформах, гонка применения профиля закрыта подтверждением применения (`wait_applied`) и маркером, юнит-тесты воспроизводят гонку, `check.sh` и все пять CI-воркфлоу зелёные на текущем коде. Блокеров и пробелов нет.

---

_Проверено: 2026-11-30_
_Верификатор: Claude (gsd-verifier)_
