---
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
verified: 2026-11-30T12:00:00Z
status: human_needed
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
  - plugins/modules/remnawave_config_profile.py
  - roles/node/defaults/main.yml
  - roles/node/meta/argument_specs.yml
  - roles/node/tasks/lan.yml
  - roles/node/tasks/main.yml
  - roles/node/templates/config-profile.json.j2
covered_digest: "v4:sha256:f66107b0d0e92ae330b7d058ce25b1bab44fe4931ebbe510993ff70170198a61"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: passed
  previous_score: 4/4
  gaps_closed: []
  gaps_remaining: []
  regressions: []
human_verification:
  - test: "Запушить 8 локальных коммитов ревью-фиксов (51506de..ee61003) и дождаться CI: molecule-container (сценарий node), molecule-node-vm, selfsteal, lint, gate"
    expected: "Все прогоны success на текущем дереве; в сценарии node все негативы node-lan-* (включая заузенные подстроки в extensions/molecule/node/verify.yml и добавленный override xvpn_node_dns_upstreams_resolved) попадают в xvpn_negative_rejected"
    why_human: "Подтверждающие CI-прогоны относятся к 11b6711 (origin/main), а не к текущему дереву. В контейнере разработки нет podman и ВМ, поэтому изменённые molecule-негативы здесь не выполнялись"
---

# Фаза 4: Доступ в LAN для доверенного squad'а - отчёт о верификации

**Цель фазы:** Оператор объявляет в inventory приватные подсети за нодой, и клиенты ноды через единственный инбаунд на 443 получают к ним доступ (по IP и внутренним именам); за пределами объявленных подсетей, включая саму ноду, ничего приватного не достижимо, что доказывают e2e-тесты.
**Проверено:** 2026-11-30
**Статус:** human_needed
**Повторная верификация:** да, после восьми ревью-фиксов (предыдущий отчёт: passed, 4/4, устарел по отпечатку)

## Границы доказательств

- **CI доказывает 11b6711, не текущее дерево.** `gh run view 46305432516`: molecule-node-vm, success, `headSha 11b6711910e6...`. `git rev-parse origin/main` = `11b6711`. Восемь коммитов (51506de, 031baaf, 048ba9c, 86fc5ff, ce529e2, dd334f8, fc528e3, ee61003) локальны и не запушены.
- **На текущем дереве выполнено:** `bash scripts/check.sh` (ansible-lint, yamllint, юнит-тесты, сборка коллекции): `check.sh: OK` (перезапущен в этой верификации). Предупреждения о дубликатах ключей в `scripts/selfsteal/render.yml` уже были и к фиксам не относятся.
- **Не выполнялось нигде:** изменённые негативы `extensions/molecule/node/verify.yml` (контейнерный тир) и тир ВМ на текущем дереве. В контейнере нет podman и ВМ.
- **Что фиксы не трогали:** `roles/node/templates/config-profile.json.j2`, `roles/node/tasks/lan.yml`, `extensions/molecule/node-vm/*`, `extensions/molecule/shared/*` не менялись с 11b6711 (`git diff 11b6711 HEAD` по `plugins roles extensions README.md` затрагивает 9 файлов, ни одного из перечисленных). Отрисованный профиль и e2e VM-тира прежние, поэтому доказательства по истинам 1-4 о поведении Xray и клиента остаются в силе.

## Достижение цели

### Наблюдаемые истины (ROADMAP Success Criteria)

| # | Истина | Статус | Доказательства |
|---|--------|--------|----------------|
| 1 | Непустой `xvpn_node_lan_cidrs` включает LAN на существующем инбаунде (443); второго инбаунда и новых портов нет | VERIFIED | Шаблон профиля не менялся после 11b6711: один элемент `inbounds`, LAN-ветка меняет только `outbounds`/`routing`/`dns`. `xvpn_node_lan_cidrs: []` по умолчанию. Shape-assert `verify_node_panel.yml` (CI 11b6711). Ревью-фиксы только ужесточают валидацию |
| 2 | Клиент достигает хоста в объявленной подсети по IP и по имени через LAN-DNS | VERIFIED (CI на 11b6711) | `client-lan-ip`, `client-lan-name` в `verify_client.yml`, молекула node-vm run 46305432516: success x3 платформы. Файлы теста и шаблон не менялись. WR-01 (отказ, если LAN DNS-сервер совпадает с nameserver из resolv.conf) не затрагивает стенд: LAN-хост 10.77.0.x не является upstream ВМ (вывод по чтению диффа, не прогоном) |
| 3 | Не достижимы own-адреса ноды (LAN-IP, 127.0.0.1:22), link-local, приватное вне подсетей, в т.ч. через домены; нода без LAN блокирует всё приватное | VERIFIED (CI на 11b6711) | Порядок own BLOCK, затем LAN DIRECT, затем blocked закреплён шаблоном и модулем (`enforce_own_and_lan`, `enforce_dns`). Фиксы усилили: WR-02 запрещает инбаунд с тегом `xvpn-dns` (assert в `tasks/main.yml:54` и проверка в модуле `remnawave_config_profile.py:367`), WR-03 отвергает LAN 169.254.0.0/16 (`node_lan.py` `_NO_LAN_V4`). Ослабления нет: проверки только добавлены |
| 4 | Позитивные и негативные e2e входят в Molecule VM-тир и проходят | VERIFIED (CI на 11b6711), оговорка | VM-тир на 11b6711 прошёл на 3 платформах. Негативы валидации контейнерного тира (`node`) изменены в 86fc5ff/ce529e2 и на текущем дереве не запускались, см. ниже |

**Счёт:** 4/4 истин проверено (поведение Xray и клиента доказано CI на 11b6711 и не изменено правками). Поведенческих истин без теста: 0.

### Проверка, что ревью-фиксы не сломали must-have

| Фикс | Что изменено | Проверка на текущем дереве | Риск |
|------|--------------|----------------------------|------|
| WR-01 51506de | ранний отказ при совпадении LAN DNS-сервера с nameserver resolv.conf | юнит-тест `test_server_equal_to_resolv_conf_nameserver`; check.sh OK. В негативах `node-lan-dns-*` добавлен `xvpn_node_dns_upstreams_resolved: ["192.0.2.53"]`, чтобы отказ шёл по заявленной причине | низкий; сам CI не запускался |
| WR-02 031baaf | запрет тега `xvpn-dns` для инбаунда | юнит-тест `test_inbound_with_dns_tag_fails`; assert в `main.yml` | низкий |
| WR-03 048ba9c | LAN 169.254.0.0/16 отвергается | юнит-тесты; README описывает правило | низкий |
| WR-04 86fc5ff | негативы привязаны к причине отказа | все 8 подстрок найдены статически в сообщениях `node_lan.py`: `is not inside a private`, `host bits must be zero`, `is outside every`, `is an own address`, `bare lowercase name`, `is empty: declare the LAN subnets first`, ` overlaps %s`, `overlaps the loopback range 127.0.0.0/8` | средний: поведение в molecule не доказано |
| IN-01 fc528e3, IN-02 ee61003 | сообщения об ошибках (zone id, битые факты) | юнит-тесты, check.sh OK | низкий |
| IN-03 dd334f8, IN-04 ce529e2 | документация CGNAT, имя перекрытого диапазона в ошибке | check.sh OK, подстроки совпадают с сообщением | низкий |

### Обязательные артефакты

| Артефакт | Статус | Детали |
|----------|--------|--------|
| `roles/node/templates/config-profile.json.j2` | VERIFIED | не менялся после 11b6711 |
| `roles/node/tasks/lan.yml` | VERIFIED | не менялся |
| `plugins/filter/node_lan.py` | VERIFIED | валидация ужесточена, юнит-тесты и check.sh проходят |
| `plugins/modules/remnawave_config_profile.py` | VERIFIED | добавлена проверка тега `xvpn-dns` в `enforce_dns` |
| `extensions/molecule/node-vm/*`, `shared/*` | VERIFIED | не менялись |
| `extensions/molecule/node/verify.yml` | VERIFIED статически, не прогнан | синтаксис проходит lint; поведение ждёт CI |
| `README.md`, `argument_specs.yml`, `defaults/main.yml` | VERIFIED | добавлена заметка о CGNAT |

### Покрытие требований

| Требование | Статус | Доказательства |
|-----------|--------|----------------|
| LAN-01 | SATISFIED | один инбаунд 443, список из `xvpn_node_lan_cidrs` |
| LAN-02 | SATISFIED | `client-lan-ip`, `client-lan-name` (CI 11b6711) |
| LAN-03 | SATISFIED | own BLOCK, 16 негативов VM-тира (CI 11b6711), новые валидации WR-02/WR-03 |
| LAN-04 | SATISFIED | e2e в node-vm на 3 платформах (CI 11b6711) |

Все четыре ID (LAN-01..04) заявлены в PLAN и значатся в REQUIREMENTS.md как Complete. Осиротевших требований Фазы 4 нет.

### Решение по замечаниям ревью

04-REVIEW-DISPOSITION.md: 0 из 8 открыты, 04-REVIEW.md чистый. Расхождений с кодом нет: все восемь фиксов присутствуют в дифе 11b6711..HEAD.

### Безопасность (04-SECURITY.md)

22/22 угроз закрыты. Остаётся одно неблокирующее наблюдение аудитора: проверки тега `xvpn-dns` и закрепления DNS-DIRECT в модуле выполняются только при непустом `required_dns`. Фикс WR-02 частично закрывает вектор (assert в роли отвергает тег независимо от `required_dns`), а без LAN DNS правило DNS-DIRECT не создаётся. Остаточный риск: вручную подсунутый override с dns-правилом при пустом `required_dns` модуль не проверит. Цель фазы не нарушает.

### Антипаттерны

TBD/FIXME/XXX в изменённых коммитами файлах не добавлялись (дифф прочитан целиком). Заглушек нет.

### Требуется проверка человеком

1. **CI на текущем дереве.** Запушить восемь локальных коммитов и убедиться, что молекульные прогоны (`molecule-container` сценарий node, `molecule-node-vm`, `selfsteal`, `lint`, `gate`) зелёные. Ожидание: все негативы `node-lan-*` рассматриваются как отвергнутые по заявленной причине. Почему не автоматически: в контейнере разработки нет podman и ВМ. Цель фазы по сути достигнута (поведение на VM-стенде не менялось), но изменённые негативы без CI-прогона остаются недоказанными.

UAT (04-UAT.md): 13/13, из них проверка README пройдена пользователем.

### Итог

Цель достигнута по кодовой базе: шаблон профиля, роль LAN и e2e VM-тира с 11b6711 не менялись, ревью-фиксы только ужесточают валидацию и не ослабляют ни одно ограничение, локальный `scripts/check.sh` проходит. Статус `human_needed` выставлен только потому, что подтверждающие CI-прогоны относятся к 11b6711, а изменённые molecule-негативы на текущем дереве не запускались. Блокеров и пробелов нет; после зелёного CI статус становится `passed`.

---

_Проверено: 2026-11-30_
_Верификатор: Claude (gsd-verifier)_
