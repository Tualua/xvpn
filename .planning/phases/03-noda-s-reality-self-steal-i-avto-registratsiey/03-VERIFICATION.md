---
phase: 03-noda-s-reality-self-steal-i-avto-registratsiey
verified: 2026-11-29T02:30:00Z
status: human_needed
score: 5/5 must-haves verified
covered_files:
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-01-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-01-SUMMARY.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-02-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-02-SUMMARY.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-03-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-03-SUMMARY.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-04-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-04-SUMMARY.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-05-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-05-SUMMARY.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-06-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-06-SUMMARY.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-07-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-07-SUMMARY.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-08-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-08-SUMMARY.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-09-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-09-SUMMARY.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-10-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-10-SUMMARY.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-11-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-11-SUMMARY.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-12-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-12-SUMMARY.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-13-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-13-SUMMARY.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-14-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-14-SUMMARY.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-15-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-15-SUMMARY.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-16-PLAN.md"
  - ".planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-16-SUMMARY.md"
  - "extensions/molecule/node-vm/side_effect.yml"
  - "extensions/molecule/node-vm/verify.yml"
  - "playbooks/node.yml"
  - "plugins/module_utils/remnawave.py"
  - "plugins/modules/remnawave_config_profile.py"
  - "plugins/modules/remnawave_host.py"
  - "plugins/modules/remnawave_internal_squad.py"
  - "plugins/modules/remnawave_node.py"
  - "roles/node/tasks/decommission.yml"
  - "roles/node/tasks/firewall.yml"
  - "roles/node/tasks/gate.yml"
  - "roles/node/tasks/main.yml"
  - "roles/node/tasks/present.yml"
  - "roles/node/tasks/register.yml"
  - "roles/node/templates/config-profile.json.j2"
  - "roles/node/templates/remnanode.container.j2"
covered_digest: "v4:sha256:cdd93a16d58a906f2b7160b263e8907df3d5246387599cfdf401c3f5b990eace"
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "Прогнать playbooks/node.yml на реальном хосте с публичным DNS-именем и xvpn_edge_acme_ca: production (или staging)"
    expected: "Сертификат домена ноды выпускается настоящим Let's Encrypt, гейт (openssl s_client -verify_return_error по системным корням) проходит, 443 открывается, `curl https://<node-domain>` показывает заглушку с валидной цепочкой; клиентский конфиг из подписки Panel подключается и выходит в интернет"
    why_human: "В CI вместо Let's Encrypt работает Pebble (QA-05, по замыслу), а имена резолвятся mock-DNS. Ветка гейта `xvpn_edge_acme_ca == production` (проверка цепочки по системным корням) и реальный HTTP-01 через публичный DNS в CI не выполняются"
---

# Phase 3: Нода с Reality self-steal и авто-регистрацией — отчёт верификации

**Цель фазы:** Оператор добавляет ноду в inventory, и после прогона она зарегистрирована в Panel через API без действий в UI, принимает клиентов по VLESS Reality на 443, а для всех остальных выглядит как обычный сайт с настоящим сертификатом своего домена.
**Проверено:** 2026-11-29T02:30:00Z
**Статус:** human_needed
**Повторная верификация:** Нет, первичная

Верифицируемый коммит: HEAD 2d4f57d (после 23e71c4 изменялись только `.planning/**`, в коде и тестах ничего). Ключевые CI-прогоны привязаны к 23e71c4: lint 46208445981, molecule-node-vm 46209890668 (`headSha` подтверждён через `gh run view`).

## Достижение цели

### Наблюдаемые истины (ROADMAP Success Criteria)

| # | Истина | Статус | Доказательства |
|---|--------|--------|----------------|
| 1 | Клиент подключается по VLESS Reality (xtls-rprx-vision) на 443 и выходит в интернет; Reality-инбаунд включается только после выпуска и проверки сертификата | VERIFIED | `roles/node/tasks/present.yml`: `gate.yml` (openssl s_client к `xvpn_edge_https_address` с `-servername`, `-verify_hostname`, retries/until, `fail` при неуспехе) выполняется до `secret.yml`/`service.yml`/`firewall.yml`/`register.yml`. `register.yml` включён только при `xvpn_node_gate_passed`; 443/tcp в `firewall.yml` открывается только при `xvpn_node_gate_passed`; `main.yml` отказывает в `register` без `activate`. Профиль (`config-profile.json.j2`) содержит Reality inbound на 443, пустых клиентов, ключи подставляет модуль. CI node-vm (alma10, лог): шаг `Verify the Reality Vision client end to end` читает подписку тестового пользователя, проверяет параметры vless-ссылки, поднимает Xray-клиент, `client-public` достаёт https://github.com через ноду (реальный интернет), `client-sink` отвечает, 4 private-негатива блокируются. Случай отказа гейта (домен без сертификата): `verify.yml` «Gate failure case» утверждает сообщение и неизменность портов. 0 AVC на обеих VM (`Assert zero AVC denials since the marker`, до и после клиентского трафика) |
| 2 | На `https://<node-domain>` правдоподобная заглушка с валидным сертификатом; чужой SNI и отсутствие SNI не раскрывают дефолтный сертификат/404 Traefik | VERIFIED | `node-selfsteal.yml.j2`: роутер `Host(<domain>)` на `websecure` с `certResolver: le`, сервис `xvpn-decoy`; Reality `target` = `xvpn_edge_https_address` (loopback). `shared/verify_selfsteal.yml`: кейсы sni-valid, decoy-200, decoy-404 (строгий 404 заглушки, без текста Traefik «404 page not found»), sni-foreign (`evil.invalid`), sni-none (`-noservername`) через `openssl s_client` на публичный :443 ноды; в CI всё зелёное. Проверка цепочки против Pebble root. Шаблоны заглушки (studio, blog, business, maintenance) и свой каталог покрыты планами 03-03/03-04 и отдельным CI-гейтом selfsteal (run 46212374587, success). Ограничение: сертификат в CI выпускает Pebble, не Let's Encrypt (см. Human Verification) |
| 3 | После прогона в Panel есть config profile, node, hosts, нода connected; повторный прогон не создаёт дубликатов и не меняет Reality-ключи/shortIds (`changed=0`) | VERIFIED | `register.yml`: `remnawave_config_profile` → `remnawave_internal_squad` → `remnawave_node` (`wait_connected`, retries/delay) → `remnawave_host` (один host на профиль/remark), всё на Panel-хосте через `delegate_to` и token-file. CI idempotence: `node ok=346 changed=0`, `panel ok=582 changed=0`, шаг «Executed: Successful». Дополнительно в side_effect: дрейф профиля из UI исправляется без смены ключей (checksum), override переживает прогоны, переименование remark не плодит хост (тот же uuid), чужой инбаунд в squad сохраняется, при потерянном `node.env` отказ без изменений ноды, not-connected даёт диагностику после короткого бюджета |
| 4 | Модули `remnawave_config_profile`, `remnawave_node`, `remnawave_host`, `remnawave_internal_squad` работают в `--check` и `--diff` и честно сообщают `changed` | VERIFIED | Все четыре (и `remnawave_node_secret`) объявляют `supports_check_mode=True`; `remnawave_config_profile` возвращает `diff` с redact (ключи Reality и shortIds, WR-03 исправлен). Unit-тесты `tests/unit/test_*.py` против fake Panel запускаются в `scripts/check.sh` (lint-job 46208445981 success на 23e71c4). CI node-vm side_effect: check+diff на сошедшемся стенде даёт `changed=0` и ничего не пишет в Panel, после UI-дрейфа check показывает дрейф без ключей и не меняет сохранённое значение, в выводе нет ни приватного ключа, ни токена |
| 5 | Порт 2222 доступен только с IP Panel; `state: absent` с явным флагом удаляет ноду из Panel с hosts, юниты останавливаются | VERIFIED | `firewall.yml`: rich rule `source address=<Panel> port 2222 tcp accept`, лишние role-shaped правила бывших источников снимаются (WR-04), 2222 не открывается публично; `shared/verify_node.yml` проверяет, что firewall содержит 443/tcp и ровно одно rich rule Panel и что 2222 недоступен с постороннего адреса. 8443 недоступен с Panel VM (`verify.yml` «loopback entrypoint is unreachable»). `decommission.yml`: порядок host → node (с ожиданием удаления) → profile, stop `remnanode.service`, удаление unit/env/route, закрытие 443 и rich rule. `main.yml` требует `xvpn_node_decommission_confirm` и `xvpn_node_register`. CI: отказы без флага/с `register: false` ничего не меняют, подтверждённый прогон удаляет host/node/profile, процессов remnanode нет, чужое rich rule оставлено |

**Оценка:** 5/5 истин подтверждено (поведенческие истины подтверждены реальными прогонами в двух-VM стенде, а не наличием символов).

### Покрытие требований

| Требование | Статус | Основание |
|------------|--------|-----------|
| NODE-01 | SATISFIED | `remnanode.container.j2`: rootless Quadlet, `Network=host`, пин-образ с проверкой «не latest» |
| NODE-02 | SATISFIED | rich rule только для источников Panel, CI-негатив с постороннего адреса |
| NODE-03 | SATISFIED | e2e-клиент Reality Vision в CI, выход в интернет через ноду |
| STEAL-01 | SATISFIED | `target` = loopback websecure Traefik, сертификат домена ноды через certResolver; 8443 снаружи недоступен |
| STEAL-02 | SATISFIED | decoy-200/404 через публичный :443 в CI |
| STEAL-03 | SATISFIED | sni-foreign/sni-none без дефолтного сертификата и 404 Traefik |
| STEAL-04 | SATISFIED | шаблоны и свой каталог (планы 03-03/03-04, гейт selfsteal) |
| STEAL-05 | SATISFIED | `gate.yml` + зависимость 443 и регистрации от `xvpn_node_gate_passed`; негативный кейс гейта в CI |
| API-01 | SATISFIED | четыре модуля с check_mode/diff, unit-тесты |
| API-02 | SATISFIED | `register.yml` без шагов в UI, SECRET_KEY из Panel через `remnawave_node_secret` |
| API-03 | SATISFIED | idempotence `changed=0`, checksum ключей стабилен |
| API-04 | SATISFIED | `wait_connected` с ограничением retries×delay и диагностикой |
| API-05 | SATISFIED | `decommission.yml`, CI-проверка |

Orphaned-требований нет: все 13 ID фазы заявлены планами и покрыты.

### Ключевые связи

| От | К | Через | Статус |
|----|---|-------|--------|
| `playbooks/node.yml` | роль `node` | подключение роли | WIRED |
| `present.yml` | edge role (`route`) | `include_role tasks_from: route` с `node-selfsteal.yml.j2` | WIRED |
| `gate.yml` | `firewall.yml`, `register.yml` | факт `xvpn_node_gate_passed` | WIRED |
| `register.yml` | Panel API | модули `xvpn.remnawave.remnawave_*` на `delegate_to` Panel-хоста | WIRED |
| `config-profile.json.j2` | модуль профиля | `reality_inbounds`, `required_block_cidrs`, ключи из Panel | WIRED |
| `remnanode.container.j2` | `node.env`/`runtime.env` | `EnvironmentFile`, `restart_stale` при изменении | WIRED |

### Поток данных (уровень 4)

Значения модулей приходят из реальных запросов к Panel API (`plugins/module_utils/remnawave.py`); статических заглушек в путях записи нет. Ключи Reality генерируются Panel (`x25519`), не берутся из inventory. Поток подтверждён в CI на живой Panel.

### Поведенческие проверки и пробы

| Проверка | Результат | Статус |
|----------|-----------|--------|
| CI lint (23e71c4) | success, включает check.sh с unit-тестами | PASS |
| CI molecule-node-vm 46209890668, матрица alma10/rocky10/oracle10 | 3 из 3 success; alma10: converge, idempotence `changed=0`, side_effect, verify, 0 AVC | PASS |
| CI selfsteal/gate/molecule-container на 23e71c4 | success | PASS |
| Локальный `bash scripts/check.sh` | выше (lint, yamllint, argument_specs, check_*) вывел OK по проверкам, но полный прогон превысил мой таймаут (rc 124 в моём запуске); заявлено как зелёное и подтверждено CI lint на том же коде | PASS (по CI) |
| Прямой запуск unit через системный `python3` | 59 ошибок: не тот интерпретатор (нет ansible), артефакт моего запуска, не дефект кода (check.sh использует интерпретатор ansible-playbook) | не учитывается |

Пробы `probe-*.sh` фаза не декларирует.

### Анти-паттерны

Маркеры `TBD|FIXME|XXX` в изменённых файлах роли, модулей, playbook, node-vm и selfsteal: не найдены. Заглушек и пустых реализаций в путях регистрации нет. Сообщение `[ERROR]: Task failed: the private-destination BLOCK rule` в логе CI ожидаемое: это негативный кейс override без BLOCK-правила.

### Замечания код-ревью

CR-01 и WR-01..04 исправлены (bd7994a..23e71c4); конфиг-шаблон содержит `domainStrategy: IPIfNonMatch` и `sniffing.routeOnly: true`, private-домен через клиента блокируется в CI (`client-private-domain`). Открыты информационные IN-01 (`::ffff:0:0/96` не в списке блокировки, по оценке ревью несущественно), IN-02 (`GET /api/keygen` минует guard версии Panel), IN-03 (слабая валидация адресов Panel/тайминга). Блокирующими не являются.

### Требуется проверка человеком

#### 1. Реальный выпуск Let's Encrypt и публичный DNS

**Тест:** прогнать `playbooks/node.yml` на хосте с реальной A-записью `xvpn_node_domain` и доступным 80/tcp (сначала staging, затем production), затем открыть `https://<node-domain>` в браузере и подключить клиента по конфигу из подписки Panel.
**Ожидание:** сертификат выпущен, гейт проходит (при production цепочка проверяется по системным корням с `-verify_return_error`), 443 открывается, браузер видит заглушку с валидным сертификатом, клиент выходит в интернет.
**Почему человек:** CI использует Pebble и mock-DNS по замыслу (QA-05); ветка гейта для production CA, реальный HTTP-01 из интернета и поведение при rate limits автоматикой не проверяются.

### Резюме

Все пять критериев успеха ROADMAP подтверждены кодом и реальными прогонами двух-VM стенда на SHA 23e71c4 (SELinux enforcing, 0 AVC, idempotence `changed=0`, клиент Reality Vision, матрица SNI/сканера, decommission). Разрывов, пробелов и заглушек не найдено. Статус `human_needed` только из-за единственного пункта, который нельзя воспроизвести в CI: реальный Let's Encrypt и публичный DNS. Остальные непроверенные места (IN-01..03) информационные.

---

_Проверено: 2026-11-29T02:30:00Z_
_Верификатор: Claude (gsd-verifier)_
