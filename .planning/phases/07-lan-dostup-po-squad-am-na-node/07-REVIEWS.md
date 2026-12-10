---
phase: 7
reviewers: [opencode, qwen]
reviewed_at: 2026-12-10T04:32:20Z
plans_reviewed: [07-01-PLAN.md, 07-02-PLAN.md, 07-03-PLAN.md, 07-04-PLAN.md, 07-05-PLAN.md, 07-06-PLAN.md, 07-07-PLAN.md, 07-08-PLAN.md, 07-09-PLAN.md, 07-10-PLAN.md, 07-11-PLAN.md, 07-12-PLAN.md, 07-13-PLAN.md, 07-14-PLAN.md]
models:
  opencode: "unknown"
  qwen: "unknown"
model_sources:
  opencode: "unknown"
  qwen: "unknown"
---

# Cross-AI Plan Review — Phase 7

<!-- gsd:plan-revision-conflicts:begin -->
## Plan-Revision Conflicts
<!-- gsd:plan-revision-conflicts:end -->

## OpenCode Review

I'll verify the plans' key claims against the actual repo before writing the review. Let me read the load-bearing files in parallel.
Now let me verify the module, filters, and scripts claims.
All load-bearing claims verified against the repo. Here is the structured review.

# Cross-AI Plan Review — Phase 7 (LAN-доступ по squad'ам), 14 plans

**Verification basis:** plans were checked against the working tree at HEAD. Key claims confirmed: `playbooks/node.yml:45-51` (роль `node` последняя), `roles/node/tasks/lan.yml:5-32` (own-CIDR из фактов, валидация, маркер), `roles/node/templates/config-profile.json.j2:23-27,73,79-80,94` (ветки lan/dnson, lazy-`mandatory`, plain DIRECT в else-ветке, own BLOCK), `plugins/modules/remnawave_config_profile.py:296,673,720,761` (сигнатура `enforce_own_and_lan`, `required_lan_cidrs` default `[]`, compare `normalize()`), `plugins/filter/node_lan.py:167,214` (`_lan_dns_errors`, текст «is outside every xvpn_node_lan_cidrs entry»), `scripts/check.sh:124,282`, `tests/unit/fake_panel.py:134,191,362-391`, `extensions/molecule/spike-v11/tasks/client.yml:76` (`'udp': false`), `extensions/molecule/node-vm/prepare.yml:297,348`, `.github/workflows/molecule-node-vm.yml:4,82-87,193`, наличие `extensions/molecule/shared/nested_playbook_run.yml` и `restore_refusal.yml`. HEAD-счётчики в acceptance-критериях 07-03 (`IPIfNonMatch` = 3, `def test_` = 80) и 07-06 (`prune_except` = 1, register.yml:57) подтверждены точно.

---

## 07-01

**Summary.** Фундаментальный план: чистая stdlib-библиотека `lan_rules.py` + mutation-тесты + заморозка v1.0-вывода шаблона raw-golden'ами до правок. Это правильный Wave 0: LSQ-05 проверяем только против golden'а, снятого до редактирования шаблона.

**Strengths.**
- Проверка чистоты через `python3 -I` (verify Task 1) — реальное доказательство отсутствия ansible-импортов, а не декларация (LSQ-06, вендоринг в Phase 8).
- Mutation-тест из четырёх мутантов (забытый sentinel, лексикографическая сортировка, несортированный порядок, ACTIVE-фильтр) — прямое закрытие ловушек 5/6 из RESEARCH; мутант ACTIVE-фильтра — редкая и правильная предусмотрительность (D-08).
- D-07-уточнение зашито в оба края тестов: `10.77.0.1/32` → problem, `10.77.0.0/24` с own `.1` → не problem.
- Golden-провенанс: `git log -1 ... golden/cidrs.raw.json` в коммите, где шаблон не тронут относительно родителя — сильный гейт.
- Prohibition-блоки (никогда не `user: []`; сортировка живёт только в `lan_rules`) — правильно фиксируют инварианты на уровне плана.

**Concerns.**
- (MEDIUM) `scripts/lan_squads/run.sh` (Task 3) запускает render через production-шаблон; с 07-04 шаблон начнёт вызывать `xvpn.remnawave.node_lan_squads_blocks`, что требует резолвимости коллекции. В 07-01 `run.sh` не задаёт `ANSIBLE_COLLECTIONS_PATH` (его добавляет только 07-05 для validate_smoke). Если `.ansible/collections` не в путях по умолчанию — гейт упадёт в 07-04.
- (LOW) `effective_access(users, squads, squad_uuids, node_squad_uuids)` в 07-01 vs `node_squads` в формулировках 07-02 — сигнатурная согласованность между планами держится на аккуратности исполнителя; тривиально, но стоит синхронизировать имя параметра в текстах.
- (LOW) Признанный самим планом факт: все estimate фазы некалиброваны (confidence low).

**Suggestions.** В Task 3 сразу задавать `ANSIBLE_COLLECTIONS_PATH=$ROOT/.ansible/collections` в `run.sh` для всех вызовов ansible-playbook, а не только для validate_smoke в 07-05.

**Risk Assessment: LOW.** План самодостаточен, verify-команды исполняемы локально (unit + render без KVM), зависимости корректны.

---

## 07-02

**Summary.** Read-only модуль `remnawave_lan_squad_members` с fail'ом на отсутствующем squad'е, keyset-пагинацией, username-free summary и report-вариантом. Разделение «дефолтный результат без username / report только под no_log» спроектировано правильно и проверяется тестом.

**Strengths.**
- `grep -cE 'client\.(post|patch|delete)\(' EXPECT==0` — статический гейт read-only, а не только комментарий.
- `test_summary_has_no_usernames` через `json.dumps(result)` — проверка привата на уровне сериализации, а не отдельных полей.
- Пагинационные гарды (повторный курсор, `hasMore` без `nextCursor`, лимит страниц) с контрактными сообщениями — закрывает DoS-класс T-07-07.
- Точки расширения FakePanel существуют именно там, где план их ищет: `seed_squad` (fake_panel.py:134), `_squads_request` (:191), лог запросов (:62, :362-391); verify корректно требует, чтобы `test_internal_squad`/`test_config_profile` остались зелёными.
- Честная пометка `[ASSUMED]` на имени cursor-параметра до чтения контракта 3.4.11 в Task 1.

**Concerns.**
- (MEDIUM) Warning-«сверка» с `info.membersCount` — A1 `[ASSUMED]`; план корректно понижает до warning, но реализация будет ветвиться по полю, путь которого не подтверждён. Риск ограничен (warning не сработает).
- (LOW) `total_guard` 200000 пользователей: при большем числе — fail с контрактным сообщением, а не усечение; для целевой аудитории приемлемо, но behavior стоит отразить в документации модуля.
- (LOW) Параллельность wave 2: 07-02 расширяет `fake_panel.py`, а 07-03 в той же волне явно запрещает себе его трогать — конфликтов нет, но 07-02 verify гоняет `test_config_profile`; при параллельном исполнении возможен ложный красный из-за промежуточного состояния чужой ветки. Организационный момент.

**Suggestions.** В DOCUMENTATION модуля явно написать, что при >200k пользователей модуль падает (сейчас это только в действии Task 2).

**Risk Assessment: LOW-MEDIUM.** Основной риск — недоказанные детали контракта Panel (cursor, membersCount), но все они помечены и не блокируют.

---

## 07-03

**Summary.** Squads-режим в `remnawave_config_profile`: инъекция списков до normalized-compare (changed=0 без PATCH) и независимый `enforce_lan_squads` как вторая линия fail-closed. Это ядро двойной защиты (research: «две независимые проверки инварианта»).

**Strengths.**
- Взаимоисключение через явный `fail_json`, а не `mutually_exclusive` — обосновано проверяемо: `required_lan_cidrs` действительно default `[]` (remnawave_config_profile.py:673), поэтому `mutually_exclusive` не сработал бы. План поймал реальную ловушку.
- CR-01 (IPIfNonMatch + routeOnly) пере-проверяется внутри `enforce_lan_squads`, независимо от `enforce_declared` — правильная реакция на то, что в squads-режиме `enforce_declared` вызывается с `lan=()` (сигнатура :296 и `enforce_own_and_lan` с ранним return при пустом `lan` это позволяют — проверено).
- Точки интеграции названы точно: `normalize(stored) == normalize(desired)` → `exit_json(changed=False)` без PATCH (remnawave_config_profile.py:761) — механизм `changed=0` реален, не декларативен.
- Refusal-матрица в behavior Task 2 (own BLOCK не первый, reordering, лишний ключ, расширенный ip, дроп порта, `user: []` через override, дубль ruleTag, лишний `DIRECT-*`, DIRECT без UseIP, лишний allow в plain DIRECT) — почти исчерпывающий набор тамперинга профиля.
- HEAD-пины acceptance (IPIfNonMatch=3, тестов=80) соответствуют факту — план писался по реальному коду.

**Concerns.**
- (MEDIUM) Проверка (2) «правила между own BLOCK и blocked BLOCK равны build_squad_blocks(...) после подстановки user» — самая сложная часть; сравнение «ключи правила ровно `{type, ruleTag, user, ip, [port]}`» запретит оператору легитимно добавить, например, `sniffing`-атрибут правила через override. Это осознанный trade-off безопасности (запрет любых расширений), но стоит зафиксировать в сообщении об ошибке, что расширение правил в squads-режиме не поддерживается.
- (LOW) `enforce_dns` в squads-режиме требует «add a keyword if the current signature takes it from lan» — сигнатура `enforce_dns(module, desired, dns_groups, upstreams, block_tag, dns_tag, dns_outbound_tag)` (:395) не принимает lan-набор; правка неизбежна, план её допускает, но это ещё одна точка, где v1.0-путь должен остаться нетронутым — тест `test_v1_paths_unchanged` это покрывает только косвенно (весь старый suite).
- (LOW) Ceiling-warning при >1000 id — warning, не fail (D-11); согласовано с 07-02.

**Suggestions.** Добавить в Task 2 тест «override добавляет валидный extra-ключ в squad-правило → отказ с внятным сообщением», чтобы поведение было задокументированным, а не случайным.

**Risk Assessment: MEDIUM.** Самый насыщенный план фазы по логике enforce; риск не в архитектуре (она верна), а в объёме refusal-логики и сохранении нетронутых v1.0-путей. Смягчается полным существующим suite (80 тестов) как регрессионной сеткой.

---

## 07-04

**Summary.** Рендер squads-ветки через фильтр над `lan_rules` + валидационные/route-фильтры + squad-golden'ы при байт-в-байт заморозке старых веток. Ключевая дисциплина плана — «шаблон излучает вывод `build_squad_blocks` через `to_json`, а не строит JSON руками» — устраняет целый класс дрейфа (T-07-14).

**Strengths.**
- Схема тегов `#k` обоснована проверяемо (Xray `router.go` duplicate ruleTag), и первый/all-ports-группа-первая, сортировка по ports-строке — детерминизм, нужный для LSQ-06.
- `node_lan_squads_cidrs` с probe-адресом `network+1` до /30 и сетевым адресом для /31-/32 — закрывает ложный route-warning для не-own /32; тест-кейс `10.9.9.9/32` это фиксирует.
- Параметр `label` у `_lan_dns_errors` сохраняет v1.0-текст по умолчанию — подтверждено: текущая сигнатура без label (node_lan.py:167), текст «is outside every xvpn_node_lan_cidrs entry» на :214, и `test_node_lan` остаётся в verify-ране.
- Golden-иерархия разумна: старые ветки — raw text (`rstrip=false`), новые — parsed JSON; negative-кейс «squads без `xvpn_node_lan_validated` → fail с именем переменной» повторяет существующий lazy-`mandatory` приём шаблона (config-profile.json.j2:27).
- Честная фиксация:dnson правка `(lan or squads) and ...` не меняет вывод старых веток — подтверждено structure шаблона (:23-24, `lan` false в squads-режиме → else-ветка plain DIRECT :79-80).

**Concerns.**
- (MEDIUM) Импорт приватной `_lan_dns_errors` из `node_lan.py` в `node_lan_squads.py` — межмодульная зависимость на underscore-функции; при рефакторинге v1.0-фильтра сломается squads-валидация. Альтернатива — поднять функцию в `module_utils` (туда её всё равно тянет D-03 «один набор правил DNS»). Не блокирует, но техдолг с первого дня.
- (LOW) `dnson`-условие: в squads-режиме `xvpn_node_dns_upstreams_resolved` обязателен (mandatory-блок :30) — v1.0-семантика переносится корректно, но валидация «DNS-сервер внутри объединения» идёт фильтром, а mandatory в шаблоне — до фильтра; порядок сообщений об ошибках для оператора смешанный. Косметика.
- (LOW) Golden `squads-multi` с тремя squad'ами и порт-группами — хороший, но нет golden'а с коллизией тегов после санитизации (отклонение `a b`/`a_b` покрыто юнит-тестом 07-01, не рендером) — приемлемо.

**Suggestions.** Рассмотреть перенос `_lan_dns_errors` в `module_utils/` в этом же плане (одна правка вместо кросс-фильтрового импорта); иначе — оставить TODO для Phase 9.

**Risk Assessment: MEDIUM.** Байт-в-байт требование делает план хрупким к любой мелкой опечатке в `{%- ... -%}`-разметке, но именно поэтому golden-гейт 07-01 и существует; связка работает.

---

## 07-05

**Summary.** Публичный интерфейс (три переменные + argument_specs), новый первый read-only play и локальный negative-smoke. Развилка «валидация до изменений» решена архитектурно верно — подтверждено: роль `node` действительно последняя в play «Node host» (playbooks/node.yml:45-51), без нового play критерий 1 невыполним.

**Strengths.**
- `tags: [always]` + `any_errors_fatal` + `meta: end_host` для absent — гейт нельзя обойти `--tags`, и decommission не ломается (паттерн существующего preflight play, node.yml:12-14).
- Гейт `xvpn_node_register: false` ДО любого Panel-вызова — с сообщением, называющим обе переменные; T-07-32 из threat-model 07-10 закрыт уже здесь.
- Negative-smoke через `include_role`/`block`/`rescue` с assert на текст — исполняемо локально без KVM; кейс `10.77.0.1/32` при `xvpn_public_ip: 10.77.0.1` валиден, потому что `node_own_cidrs` действительно добавляет public_ip в own-набор (node_lan.py:99-103).
- Документация миграции (сначала членство → флаг → `--check`) попадает в argument_specs, а не в отложенные docs — D-04 выполнен в фазе.
- Guard-стратегия честно разделена с 07-10: локальные assert'ы повторяются на каждый include, тяжёлые операции — один раз (07-10).

**Concerns.**
- (MEDIUM) Несогласованная строгость bool: `when` в новом play и в шаблоне использует `| default(false) | bool` (терпит строки `"true"`), а assert в `lan_squads.yml` требует «real bool only». Инвентарь со строковым `xvpn_node_lan_squads_enabled: "true"` пройдёт гейт play и упадёт на assert с сообщением про тип — fail-closed, но сбивающий. `tasks_from: lan` не проходит argument_specs (план это сам признаёт), поэтому coercion типа не случится.
- (LOW) Validate-smoke на localhost: `lan.yml` считает own-адреса из фактов localhost (контейнер/CI-раннер) — negative-кейс «public CIDR 8.8.8.0/24» не зависит от own-набора, но кейс `10.77.0.1/32` зависит от того, что 10.77.0.1 попадает в own только через `xvpn_public_ip`; план это учитывает, но хрупко к изменениям `node_own_cidrs`.
- (LOW) `xvpn_node_lan_squads_enabled is boolean` не примет `yes/no` (YAML 1.1 булевы тоже станут bool при парсинге — ок), но строка из `-e` на CLI всегда строка: запуск с `-e xvpn_node_lan_squads_enabled=true` упадёт. Операторский UX.

**Suggestions.** Либо ослабить assert до `xvpn_node_lan_squads_enabled | bool` c отдельной проверкой «строка 'true'/'false' → warning», либо документировать в argument_specs, что только настоящий bool. Первое дружелюбнее, второе честнее.

**Risk Assessment: LOW-MEDIUM.** Архитектурно самый важный план фазы; риски — UX типизации и хрупкость localhost-smoke, оба fail-closed.

---

## 07-06

**Summary.** Связка «один Panel-read → профиль + отчёт» и запись отчёта 0600 на контроллер с конвейером no_log-гардов. Самая аккуратная работа с приватностью во всей фазе; решения по порядку задач (error set_fact → видимый assert → всё остальное) снято с реального механизма no_log.

**Strengths.**
- Отказ от второго чтения перед PATCH (Pitfall 11) с явной ссылкой на приоритет D-11 — правильное разрешение конфликта требований, а не его замалчивание; рассинхрон профиль/отчёт невозможен по построению (T-07-21).
- `check_no_log.py` SENSITIVE-паттерны — статический гейт, дополняющий runtime no_log; механика скрипта (`SENSITIVE`/`PATTERN`, scripts/check_no_log.py:14,38) это позволяет.
- Отчёт: JSON, sort_keys, без timestamp (идемпотентный файл), 0700/0600, `expanduser` на контроллере, `become: false` (файл принадлежит оператору, а не root) — детали продуманы.
- Сохранение видимости ошибки под no_log через отдельный `xvpn_node_lan_read_error` + видимый assert — и сообщение «does not exist in the Panel» доживает до 07-11 `negative__missing-squad`; awk-гейт `error-first-ok` закрепляет порядок структурно.
- Пример inventory только в комментариях с GUARD-мутацией на случай раскомментирования — защита от случайного включения фичи в примерах.

**Concerns.**
- (MEDIUM) Отчёт пишется при каждом прогоне squads-ноды всегда (D-11, «выключателя нет») — на контроллере накапливаются файлы со списком пользователей и статусами; ротации/TTL нет. Для open-source-коллекции это документированное решение, но «~/.cache/xvpn/lan-report» с месяцами истории username — вектор данных; стоит хотя бы задокументировать в argument_specs (07-05 пишет про режимы, но не про lifecycle файлов).
- (LOW) `combine({'node': ..., 'warnings': ...})` в content copy — shallow combine достаточен (ключи верхнего уровня), корректно.
- (LOW) Acceptance `grep -c 'return_report: true' EXPECT==1` + запрет второго вызова модуля — жёстко, но правильно для D-11.

**Suggestions.** В description `xvpn_node_lan_report_dir` добавить одну строку «файлы не удаляются автоматически; чистите каталог вручную» — это снимет вопрос у операторов без введения выключателя (запрещённого D-11).

**Risk Assessment: LOW.** План с наилучшим соотношением сложность/контроль; основные риски уже сняты порядковыми гейтами и 07-10/07-11 зависимостями.

---

## 07-07

**Summary.** Скелет e2e: сценарий `squads-vm` на продуктовых playbook'ах + workflow с D-14 покрытием + зелёный CI-ран как evidence. Правильное решение не копировать node-plays (import продукта гарантирует, что новый первый play тестируется сам), и не раздувать node-vm (1805-строчный side_effect).

**Strengths.**
- Проверяемые привязки к существующим механизмам: prepare через `provisioner.playbooks.prepare: ../node-vm/prepare.yml`, include_vars-паттерн из spike-v11/converge.yml:17-44, клиентские клетки через `c3_attempt.yml`, artifacts `if: always()` (molecule-node-vm.yml:193), KVM-гейт (:82-87), quoted `"on":` (:4) — всё это реально существует в репо.
- Раскладка стенда зафиксирована «для всех планов 07-xx» в Decisions (lan-a/b/s/void/ov, u-a/b/ab/none/orphan) — последующие планы не смогут разъехаться в топологии.
- Enforcing-assert на обеих VM + запретный grep на `setenforce|permissive|SecurityLabelDisable` по каталогу сценария — CLAUDE.md-требование закреплено автоматикой.
- Ограниченный CI fix-loop (3 цикла, потом stop-and-report) — реалистичная гигиена для VM-тира.
- Результаты без uuid/token/username; артефакт — только `squads-results`.

**Concerns.**
- (HIGH, признан) Один tracer-задача создаёт 10 файлов + гонит CI: самый концентрированный риск фазы. Смягчения (переиспользование spike-харнесса, bounded loop) адекватны, но первый зелёный прогон, вероятно, займёт несколько итераций; план это честно фиксирует как решение пользователя.
- (MEDIUM) `converge.yml` импортирует `panel.yml` и `node_run.yml` → первый play squads-check делегирует на Panel-хост; при первом прогоне Panel поднимается только что — тайминг «Panel API готов к моменту Squad-check» зависит от `wait_connected`-логики panel.yml. Если Panel не готов, Squad-check упадёт до retry-логики ноды. Стоит убедиться, что panel.yml не завершается до готовности API (в v1.0 это так — first admin через API), иначе добавить wait в fixtures.
- (LOW) `xvpn_edge_acme_ca: custom` + Pebble-значения из spike.yml — правильный обход LE, но проверка acceptance (`grep -c 'xvpn_edge_acme_ca: custom'`) держится на том, что spike.yml не переименует переменные.

**Suggestions.** В `panel_fixtures.yml` первым делом добавить явный wait «Panel API отвечает» (до создания squads), чтобы тайминг-отказ давал внятное сообщение, а не отказ первого play squads-check.

**Risk Assessment: MEDIUM-HIGH** для этого плана в отдельности (объём + внешняя зависимость CI), **LOW** для дизайна (переиспользование проверенного харнесса). Это приемлемая цена за этап, который иначе нельзя доказать.

---

## 07-08

**Summary.** Полная TCP-матрица «роль × цель» на enforcing-стенде: подсети/порты, мульти-членство, пустой squad, недекларированные цели, own-адреса. Прямое доказательство SC 2 и закрытие A3/A4 наблюдением.

**Strengths.**
- Вердикты только по маркеру + block-class из лога ноды, «curl rc не классифицируется» — перенос проверенного решения от флейка спайка (06-FINDINGS C3) в продукционный сценарий.
- Порядок «сначала записать, потом assert'ить» делает results.json полным даже при падении — качественная диагностика.
- Фикстуры до негативов и node-converge — own-набор одинаков во всех стадиях; юниты по образцу `fixtures_node.yml` (NetworkNamespacePath, без `ip netns exec` — guard grep это требует).
- Порог >= 40 клеток (4×10) в jq — количественный гейт, а не «что-то зелёное».
- 18097-слушатели рядом с объявленными портами — негатив «та же подсеть, чужой порт» для обоих типов записей (список и диапазон).

**Concerns.**
- (MEDIUM) Клетки `u-a__lan-s`/`u-none__undeclared` в acceptance (`jq '.cells["u-a__lan-s"] ... == true'`) требуют, чтобы негативы (marker absent + block class) записывались как `true` — т.е. cell=true означает «ожидание подтверждено». Семантика верна, но в results.json не видно знак ожидания; `details` с marker/block_class это компенсирует. Мелочь.
- (LOW) Диапазон lan-b «18090-18095» на 10.78: негатив на 18097 проверяет верхнюю границу, но не «порт сразу за диапазоном» (18096) и не нижнюю (18089) — покрытие границ диапазона неполное. Для юнит-уровня грамматики портов это покрыто в 07-01; на e2e уровне достаточно, но одна клетка 18096 усилила бы A4.
- (LOW) 10.80/10.81 адреса добавляются на `xvlan0` —增长 own-набора ноды (все interface-адреса /32 попадают в own, node_lan.py:67-69): 10.80.0.1/10.81.0.1 станут own-адресами. Клетки таргетируют `.2` (namespace-side), так что корректно, но если кто-то later таргетирует `.1`, это будет own-BLOCK, а не squad-правило. Задокументировано в плане косвенно («namespace-side 10.80.0.2»).

**Suggestions.** Добавить клетку `u-b__lan-b-range-18096` (порт сразу за диапазоном) — дешёвая, закрывает верхнюю границу range-семантики наблюдением.

**Risk Assessment: MEDIUM.** Риск — флейки VM-тира и недоказанность порт-форм (A3/A4), которые план как раз и закрывает; при отказе A3/A4 клетки дадут точный диагноз.

---

## 07-09

**Summary.** Финальный гейт: замер 1000 участников в каждом прогоне (D-13), прогон на трёх ОС (D-14), регрессия node-vm (LSQ-05 на VM-тире), секрет-фри evidence.

**Strengths.**
- Большой список в конце verify (после всех клеток) — state change не влияет на другие клетки; мыслимо правильно.
- Замер gap через `xvpn_spike_stream.py` живым потоком через u-a — измерение на реальном клиентском пути, а не прокси-метрика.
- Регрессия `molecule-node-vm` как отдельный dispatch — доказывает, что v1.0-cidrs-инвентарь не сломан именно этой фазой, а не «мы не трогали».
- Секрет-скан перед коммитом evidence с конкретными паттернами (`vlessUuid|accessToken|Bearer |vless://`) в verify.
- Порог >= 70 клеток на платформу — суммарный гейт по всем стадиям, согласован с накоплением cells в одном results.json.

**Concerns.**
- (MEDIUM) Длительность: +1000 пользователей и замер в каждом прогоне (включая push-прогоны на alma10) удлиняет каждый CI-ран; пользователь решил (D-13), принято. Но на nightly трёх ОС это утраивается — бюджет CI стоит перепроверить после первого зелёного прогона.
- (LOW) `>= 70 cells` — магическое число; при добавлении клетки в поздний план (07-12/07-13/07-14) порог нужно править здесь же. Хрупкость принятия, не безопасности.
- (LOW) `superseded_by` для re-dispatch после harness-флейка — хорошая практика, но зависит от дисциплины исполнителя.

**Suggestions.** Порог 70 заменить на явный список обязательных имён клеток + `length` нижней границей (jq умеет оба) — устойчивее к переименованиям.

**Risk Assessment: MEDIUM.** Все риски — эксплуатационные (время CI, флейки трёх ОС oracle10 — известная нестабильность из v1.0 Known Gaps), дизайн гейта корректен.

---

## 07-10

**Summary.** Достройка первого play: Panel-read, route-probe, warnings, role-level отказ двух режимов; single-read guard через факт. Технически самые тонкие места Ansible (регистрация на delegated-задаче, персистентность фактов между play) разобраны корректно.

**Strengths.**
- Верно поним机制: `register` на задаче с `delegate_to` сохраняется на хосте-источнике (ноде), поэтому не-delegated `set_fact` читает результат — и план добавляет runtime-assert «membership facts are set on the node host» вместо надежды на это (плюс запрет `delegate_facts` в acceptance).
- Guard `xvpn_node_lan_squad_users is not defined` — факт живёт в рамках одного `ansible-playbook`-рана между plays: механизм реален, три include `lan.yml` дёшевы.
- Route-probe закрывает Pitfall 8 (при default-маршруте `rc==0`, ловим gateway == default-gateway), probe-адрес из `node_lan_squads_cidrs` 07-04; argv-форма без shell с guard grep.
- Порядок error-задач (read → error set_fact → видимый assert) зафиксирован в 07-10 и наследуется 07-06 — упреждающее решение проблемы no_log до её появления; awk-гейты `order-ok`/`guard-ok`/`error-first-ok`/`delegation-ok` структурно закрепляют все четыре инварианта.
- Ролевой дубль отказа (main.yml) — защита при прямом вызове роли, согласована с message 07-05.

**Concerns.**
- (LOW) Probe-адрес для lan-a на стенде = 10.77.0.1 — собственный адрес ноды; `ip route get` вернёт `local` (нет gateway) → no warning. Верно, но маршрут до *чужих* хостов подсети (.2) фактически не проверяется; для предупреждения это приемлемо (on-link и есть штатный случай), просто помнить, что клетка `warning__route_lan-void` в 07-12 — единственная, проверяющая негативную ветку на реальном маршруте.
- (LOW) Warning-дубли между plays исключены guard'ом, но при direct-вызове `register.yml` (side_effect) блок выполнится там — задокументировано; ok.
- (LOW) `xvpn_node_lan_warnings` аккумулирует `default([]) + ...` внутри guard'а — при повторном include не задвоится, корректно.

**Suggestions.** Ничего существенного; можно добавить в WARNING-строку route-предупреждения подсказку «subnet declared but reached via the default gateway — check the node uplink», чтобы сообщение было actionably.

**Risk Assessment: LOW.** Тонкие места Ansible разрулены с пониманием и закреплены гейтами.

---

## 07-11

**Summary.** Негативы «до изменений» на реальном стеке, идемпотентность без рестарта через write-once baseline, отчёт в `--check` без username в stdout, дефолтный каталог вне worktree.

**Strengths.**
- Write-once baseline (`copy` с `force: false`) — элегантное решение реальной ловушки T-07-38: idempotence-стадия Molecule перезапускает converge.yml и не должна затирать базовую линию, иначе рестарт в idempotence был бы невидим. Acceptance grep `force: false` + jq `baseline == final` закрывают это с двух сторон.
- Негативы проверяют не только факт падения, но и «до изменений»: failing play = первый play, `xvpn_nested_changed_tasks | length == 0`, отсутствие `rw-node`/`rw-edge` — точная формулировка SC 1.
- register-off негатив дополнительно требует отсутствия delegated-to-Panel задач в JSON-выводе — проверка гейта, а не только сообщения.
- `report_no_usernames_in_stdout` по всем пяти fixture-username — конкретика вместо абстрактного «нет утечек»; stdout сохраняется в ephemeral (0600) для 07-12, никогда не артефактится.
- Готовые точки: `nested_playbook_run.yml` и `restore_refusal.yml` существуют в shared (проверено), формат `xvpn_nested_failed/changed_tasks` переиспользуется.

**Concerns.**
- (MEDIUM) Негативные nested-раны живут в converge.yml и, значит, исполняются и в idempotence-стадии; их «ок» статус должен быть стабильным и не создавать changed-задач. План негласно полагается на то, что `nested_playbook_run.yml` не рендерит changed (прецедент restore_refusal это подтверждает), но явного теста/замечания нет. При первом прогоне это проявится сразу (idempotence даст changed>0) — обнаружимо, но лучше знать заранее.
- (LOW) `report_default_dir` пишет в реальный `$HOME/.cache/xvpn/lan-report` раннера — между прогонами CI файл остаётся (runner ephemeral — не проблема), но на локальной машине разработчика клетка станет stateful. Приемлемо, отметить.
- (LOW) 5 негативов + нод-ассерты в одной задаче — ок, но при расширении матрицы негативов файл быстро распухнет.

**Suggestions.** В действие Task 1 добавить одну строку: «убедиться, что nested-негативы в idempotence-стадии не создают changed-задач (idempotence-гейт это покажет; при необходимости — `changed_when: false` на wrapper)».

**Risk Assessment: MEDIUM.** Логика sound и опирается на существующий харнесс; риск — непроверенные взаимодействия стадий Molecule, обнаруживаемые на первом прогоне.

---

## 07-12

**Summary.** Rebinding (включая cache-on-ногу и own-адреса для non-LAN пользователя), LSQ-07 warnings из check-mode stdout, Panel round-trip профиля. Закрывает SC 3 и A2/A5.

**Strengths.**
- `u-none__rebind-own`/`u-none__rebindc-own` добавлены по решению plan-check — SC 3 требует own-запрет и для non-LAN; без этих клеток критерий был бы покрыт наполовину.
- `nonmember__rebind-pub-lan` с двойным вердиктом (marker отсутствует И нет SSH-баннера) — точный перенос anti-flake решения Phase 6; details фиксируют оба.
- Cache-on-нога через фазу `rebound` и ожидание TTL — то, что спайк доказал, теперь доказано на продуктовом профиле (не на синтетическом) — принципиальная разница.
- Round-trip проверяет и `#2`-тег, и порт-строки, и sentinel для пустых squad'ов, и отсортированность user — закрывает A5 и подтверждает схему тегов end-to-end.
- Условная правка `node_lan_route_warnings` только при расхождении с A2 — с сохранением юнит-теста в том же коммите.

**Concerns.**
- (MEDIUM) Условная модификация исходников (фильтр правится «только если клетка упала из-за A2») — анти-паттерн для плана: исполнитель может использовать её как лазейку для прочих правок. Смягчено ограничением «в том же коммите + тест»; лучше было бы: A2-проверка отдельным маленьким шагом до клеток.
- (LOW) `no_warning__route_onlink` для 10.77/78/79/80 — на стенде 10.78/10.79/10.80 достигаются через xvlan0 (on-link), но 10.80-адреса добавлены в 07-08; порядок волн (07-08 в wave 8, 07-12 в wave 10) корректен.
- (LOW) Warnings берутся из stdout-файла 07-11 — зависимость от формата `WARNING: <text>` debug-строк 07-10; обе стороны в этой фазе, согласованы.

**Suggestions.** Превратить условную правку A2 в отдельный пре-шаг Task 2 («прогнать одну пробу `ip -j route get`, сверить контракт; при расхождении — правка фильтра до клеток»), чтобы правка исходников не была реакцией на красный CI.

**Risk Assessment: MEDIUM.** Rebinding-клетки — самый флейкоопасный класс (DNS-тайминги, cache TTL), но харнесс спайка этот класс уже обкатал; риски операционные.

---

## 07-13

**Summary.** side_effect-стадия: ручное изменение членства → ровно один рестарт → доступ → идемпотентность; disable/enable без рестарта (D-08). Единственный план, проверяющий поведенческий контракт рестартов на реальном стеке.

**Strengths.**
- Точный количественный критерий «count +1 exactly и profile task в changed_tasks» — рестарт детектируется по логу ноды, как в c7, а не по эвристикам.
- Явное решение конфликта версий клетки `idempotence_no_restart`: она переезжает в side_effect (сравнение с write-once baseline до любых изменений) — клетка становится сильнее (сравнение на момент начала side_effect) и остаётся совместимой с results-накоплением для 07-09.
- Панель-вызовы disable/enable (числовой id, `/api/users/{userId}/actions/{disable,enable}`) изолированы как stand-only фикстуры с оговоркой про COVERAGE.md — чистота контракта роли не пачкается.
- Merge результатов, а не перезапись — данные остальных клеток не теряются.
- D-08 доказывается симметрично: добавление членства = 1 рестарт, статусные изменения = 0 — это ровно тот инвариант, который делает Phase 8 дешёвой.

**Concerns.**
- (MEDIUM) Три nested-рана + restore + два статусных прогона в одной side_effect-стадии — самая долгая стадия сценария; каждый nested-ран читает всех пользователей Panel (к этому моменту +1000 из... нет, large_list — это 07-09 после). Ок, ~5 пользователей, дёшево.
- (LOW) Restore u-none и disable/enable u-a меняют стенд между клетками матрицы? Нет — side_effect идёт после verify... наоборот: sequence `... idempotence, side_effect, verify`? В 07-07 sequence: `destroy, syntax, create, prepare, converge, idempotence, verify, destroy`; 07-13 добавляет side_effect «between idempotence and verify». Значит side_effect идёт ДО verify, и его изменения (u-none в lan-a → restore; u-a disable→enable) откатываются до verify — restore явно выполняется, disable/enable возвращают статус. Финальное состояние стенда эквивалентно. Корректно, но хрупко к будущим стадиям, добавляемым после verify.
- (LOW) `membership_restore` проверяет «count +1, потом idempotent» — а доступ u-none к lan-a после restore не перепроверяется негативно; одна лишняя клетка сделала бы симметрию полной.

**Suggestions.** Добавить после restore одну негативную попытку `u-none__lan-a-18090` (доступ исчез) — дешёвая, замыкает цикл add→access→restore→no-access.

**Risk Assessment: LOW-MEDIUM.** Дизайн точен; риски — длительность стадии и чувствительность подсчёта строк лога к смене формата лога Xray (пин фиксирован, риск низкий).

---

## 07-14

**Summary.** UDP-матрица через SOCKS5 UDP ASSOCIATE клиентского Xray: D-06 (порты для TCP и UDP сразу, без поля `network`) доказывается наблюдением. Разделение TCP (07-08) и UDP (07-14) по план-check разумно.

**Strengths.**
- UDP-проба возвращает вердикт-объект (`{"marker": false}`, exit 0), а не ошибку — таймаут не может «пройти» негатив; плюс требование block-class из лога ноды (prohibition) — тот же стандарт доказательств, что у TCP.
- Юнит-тесты хелпера против fake SOCKS-сервера с UDP ASSOCIATE (включая разбор RFC 1928 заголовка, игнор фрагментированных ответов) — сетевой код тестируется до CI.
- Обратная совместимость спайка: `xvpn_spike_client_udp` default false, «спайк не выставляет» — проверяемая гарантия (`client.yml:76` действительно `'udp': false`); acceptance-гейт на byte-identical рендер спайка был бы ещё сильнее, но default-false достаточен.
- Tracer-first: один позитив end-to-end до негативов — правильная декомпозиция отладки UDP-ассоциаций.
- Покрытие негативами: чужой порт (18097), чужая подсеть (10.78 для u-a), non-member, недекларированная подсеть (u-ab на 10.81) — все четыре класса утечки.

**Concerns.**
- (MEDIUM) Block-class для UDP: `xvpn_spike_blockclass.py` обкатан на TCP-блоках; предполагается, что Xray логирует блок UDP-датаграмм так же. Это A3-смежное допущение; prohibition требует block class для негативов — если UDP-блоки не логируются, негативы нельзя будет классифицировать и план упрётся в собственный запрет. Нужен заранее продуманный fallback (например, класс «no log line within window» как отдельный допустимый вердикт для UDP — но он ослабляет доказательство; лучше сначала проверить на прогоне).
- (LOW) UDP-позитив u-b на 10.78.0.2:18090 (в диапазоне 18090-18095) — нижняя граница диапазона; верхняя (18095) не пробуется по UDP. Симметрично замечанию к 07-08.
- (LOW) «Контрольное TCP-соединение держится открытым при пробе» — деталь реализации SOCKS ASSOCIATE учтена, хорошо.

**Suggestions.** В Task 1 (tracer) первым делом проверить наличие лог-строки блока для UDP на стенде и зафиксировать в SUMMARY, какой block_class даёт UDP-негатив — до написания всех клеток Task 2.

**Risk Assessment: MEDIUM.** Основной риск — поведение логирования Xray для UDP; он локализован в tracer-задаче и обнаружится рано.

---

# Cross-Plan Analysis

**Dependency graph** корректен: волны согласованы с `depends_on` (07-06 → 07-03+07-10 через wave 4/5; 07-12 → 07-08+07-11+07-14; 07-09 финал). Файловые конфликты внутри волн отсутствуют: 07-02/03/04 в wave 2 не пересекаются по файлам (07-03 явно запрещает себе fake_panel.py), 07-05→07-10→07-06 последовательно наращивают один `lan_squads.yml` с зафиксированным порядком задач.

**Requirement coverage (LSQ-01..08):** все 8 покрыты, с избыточностью там, где это нужно безопасности: LSQ-03/LSQ-05 имеют независимые проверки на трёх уровнях (библиотека → модуль → роль/play); LSQ-08 закрыта от модуля (07-02) через роль (07-06) до e2e (07-11). Orphan-требований нет. ROADMAP SC 1-5 отображаются на планы без дыр (SC 1 → 05/10/11; SC 2 → 07/08/14; SC 3 → 12; SC 4 → 11/13; SC 5 → 06/11).

**Сильные стороны всего набора.**
- Решения фазы (D-01..D-15) прослеживаются в конкретные acceptance-гейты, а не только в тексты: D-07 → тесты 07-01 и smoke 07-05; D-12 → grep дефолта и GUARD против каталога в worktree; D-13/D-14 → workflow и verify 07-09; D-08 → мутант ACTIVE-фильтра (07-01) и клетки 07-13.
- П plans писаны по реальному коду: все проверенные HEAD-пины (07-03: IPIfNonMatch=3, тестов=80; 07-06: prune_except=1; 07-14: client.yml:76) точны.
- Приватность проработана глубже требований: no_log + статический SENSITIVE-гейт + дефолт вне checkout + секрет-сканы evidence + отсутствие username в summary — четыре независимых слоя.

**Общие для фазы риски.**
1. (MEDIUM) Условная/отложенная модификация исходников в исследовательских целях: 07-12 правит фильтр «только если A2 не подтвердился» — единственное место, где план допускает реактивную правку кода; рекомендуется вынести в пре-шаг.
2. (MEDIUM) Несогласованная типизация bool (07-05): `| bool` в гейтах vs `is boolean` в assert — fail-closed, но с плохим UX для строковых значений инвентаря.
3. (LOW) `ANSIBLE_COLLECTIONS_PATH` в `scripts/lan_squads/run.sh` должен покрывать и render-кейсы с 07-04, не только validate_smoke.
4. (LOW) Жёсткие текстовые/количественные гейты (`>= 70 cells`, awk-порядковые проверки) — хрупкие, но это осознанный стиль plan-check фазы, и цена ошибки — красный гейт, а не дыра.

**Overall Risk Assessment: MEDIUM** — адекватно фазе, которая меняет routing-логику продакшн-нод. Архитектура (чистая библиотека, двойной enforce, первый read-only play, byte-freeze старых веток) снижает риски безопасности до LOW; остаточный риск сосредоточен в e2e-планах (07-07, 07-12, 07-14) и носит операционный характер (флейки, недоказанные допущения A2/A3/UDP-логирование), причём каждый такой риск локализован в tracer-задаче с ограниченным fix-loop и stop-and-report правилом. Набор готов к исполнению; перед стартом желательно решить три мелочи: collections-path в run.sh (07-01/05), типизацию bool (07-05) и UDP block-class fallback (07-14).


---

## Qwen Review

Now I have sufficient context. Let me write the comprehensive review.

---

# Phase 7 Plan Review: LAN-доступ по squad'ам на ноде

## Overall Assessment

This is an exceptionally thorough set of 14 plans covering a complex security-critical feature. The plans demonstrate deep understanding of the existing codebase, Xray semantics, and the threat model. The wave-based dependency structure is sound, the fail-closed design is consistent, and the verification strategy (unit → render-golden → local smoke → VM e2e) is well-layered. The primary risks are execution complexity (14 sequential plans with CI fix loops), the sheer volume of CI VM time required, and a few architectural coupling points that could cause subtle failures.

---

## 07-01

### Summary
Plan 07-01 establishes the pure stdlib `lan_rules.py` library and freezes v1.0 template output as byte-exact goldens. This is the foundation of the entire phase — every subsequent plan depends on its contract.

### Strengths
- **Pure stdlib constraint** is correct and verifiable: `plugins/module_utils/remnawave.py:1-12` shows the existing module_utils pattern uses ansible imports, but this plan explicitly forbids them so Phase 8 can vendor the file. The acceptance criterion `grep -cE '^(from|import) .*ansible'` enforces this.
- **Mutation test set** (forgotten sentinel, lexicographic sort, unsorted, ACTIVE-only filter) directly targets the four most likely implementation mistakes. This is security-critical — a missed mutant means fail-open.
- **Byte-exact golden capture before template edits** (LSQ-05) is the only way to prove old branches don't change. The `rstrip=false` raw text comparison catches whitespace drift that `from_json` comparison would miss.
- **Tag scheme `xvpn-lan:{tag}#{k}`** is correctly motivated by Xray's `router.go:135-136` duplicate ruleTag rejection.

### Concerns
- **LOW**: The `estimate` block (75000 tokens, confidence low) is uncalibrated as noted. The plan has 3 tasks touching 5+ files — this is achievable but tight for the context budget.
- **LOW**: `declaration_problems` receives `squads_raw_map` (the raw operator input) but the plan's function signature in RESEARCH Pattern 1 says `squads` (already normalized). The plan text says "catches every normalize ValueError per squad and reports it", which implies it handles raw input. The task description clarifies this, but the truth statement could be clearer about which form the function accepts.

### Suggestions
- Consider adding a `declaration_problems` test case for a non-dict input (e.g. `xvpn_lan_squads: "typo"`), since the plan says "A map that is not a dict ... return one problem naming `xvpn_lan_squads`" but this edge is easy to miss in implementation.

### Risk Assessment: LOW
Foundation plan with clear contract, well-tested, no external dependencies.

---

## 07-02

### Summary
Plan 07-02 adds the read-only `remnawave_lan_squad_members` module that reads Panel state and computes membership lists. This is the bridge between Panel API data and the rules library.

### Strengths
- **Keyset pagination** (`GET /api/users/stream`) over offset pagination is the correct choice — immune to concurrent creates/deletes. The contract reference to `get-users-stream.command.ts` is specific.
- **Privacy split** (default result has no usernames; `return_report` adds them under `no_log`) is well-designed for CI safety.
- **Six warning kinds** are comprehensive and each has a test.
- **Pagination guards** (repeated cursor, hasMore without cursor, page count limit) prevent infinite loops against a misbehaving Panel.

### Concerns
- **MEDIUM**: The plan says the module reads `GET /api/users/stream?size=1000` but the cursor parameter *name* is marked `[ASSUMED]` — "read it in Task 1". If the cursor parameter name is wrong (e.g. `cursor` vs `nextCursor` vs `after`), the module will silently return only the first page. This should be verified before implementation, not during. The RESEARCH already confirmed `nextCursor`/`hasMore` as response keys (C10 in 06-FINDINGS.md), but the *request* parameter name needs to be read from the contract file.
- **LOW**: `membersCount` cross-check is a warning only, but the field path `info.membersCount` is `[ASSUMED]`. If the path is wrong, the warning silently never fires. This is acceptable (warning-only) but should be documented as potentially dead code.
- **LOW**: The FakePanel extension adds `seed_user` and a users/stream handler. The plan correctly notes "keep the existing handlers byte-identical in behavior" but doesn't mention that `tests/unit/test_config_profile.py` also uses FakePanel — any breaking change to FakePanel's dispatch could affect 80+ existing tests.

### Suggestions
- Read the cursor parameter name from the contract file *before* writing the module code. The plan says "read it in Task 1" but this should be a precondition, not a task-time discovery.

### Risk Assessment: LOW
Read-only module with well-defined contract. The ASSUMED cursor parameter name is the only real risk.

---

## 07-03

### Summary
Plan 07-03 teaches `remnawave_config_profile` the squads mode: new options, `apply_user_lists` before compare, and `enforce_lan_squads` as an independent fail-closed check.

### Strengths
- **`apply_user_lists` before `normalize()` compare** is the key mechanism for LSQ-06 (changed=0 without restart). The plan correctly identifies the insertion point: after `enforce_declared(...)` and before the `normalize(stored_config) == normalize(desired)` comparison at line 761.
- **Mutual exclusion** via explicit `fail_json` (not just `mutually_exclusive`) is correct because `required_lan_cidrs` defaults to `[]`, not `None`, so `mutually_exclusive` alone would never fire.
- **CR-01 re-assertion** inside `enforce_lan_squads` (check 8) is a good defense-in-depth measure — squads mode doesn't depend on `enforce_declared` running with non-empty `required_cidrs`.
- **18+ new test cases** including refusal tests for every mutation category.

### Concerns
- **HIGH**: The plan says to call `enforce_declared` with `lan=()` in squads mode so the v1.0 LAN branch checks don't apply. But looking at `enforce_declared` at line 589-591: `if own: enforce_own_and_lan(module, desired, own, lan, ...)`. With `lan=()`, `enforce_own_and_lan` still runs (because `own` is non-empty) and hits line 316: `if not lan: return`. This means the own-BLOCK-first check and the DIRECT finalRules[0] block-own check still run — which is what the plan wants. **However**, the plan's Task 2 says "reuse `enforce_own_and_lan(module, desired, own, (), ...)` for the own-BLOCK-first and DIRECT finalRules[0] checks" — this is correct because `enforce_own_and_lan` with `lan=()` does the own checks and returns early. Verified against `remnawave_config_profile.py:316`.
- **MEDIUM**: The plan says `enforce_lan_squads` runs on the "FINAL desired (after override combine, which the role does before calling the module, and after apply_user_lists)". But looking at `main()` at line 711-740, the override `combine` happens in the *role* (`register.yml` line 18-20: `lookup(...) | from_json | combine(xvpn_node_profile_override, recursive=True)`), not in the module. The module receives the already-combined config. So `enforce_lan_squads` runs on the combined config — this is correct, but the plan's wording "after override combine" could mislead the implementer into thinking the module does the combine.
- **MEDIUM**: The insertion point for `apply_user_lists` is described as "BEFORE `enforce_declared(...)`" in Task 1 but the plan's truth says "BEFORE comparing". Looking at `main()` lines 711-740: `enforce_declared` runs first, then `apply_panel_mutations`, then `inject_keys`, then the compare. The plan says to insert `apply_user_lists` "before the compare" — but the skeleton template renders `user: ["xvpn:noone"]`, and `enforce_declared` doesn't check `user` lists. So `apply_user_lists` should run *after* `enforce_declared` but *before* the `normalize()` compare. Task 1 says "BEFORE `enforce_declared(...)`" which contradicts the truth statement. The correct position is after `enforce_declared` + `apply_panel_mutations` + `inject_keys`, but before the `normalize()` compare at line 761.

### Suggestions
- Clarify the exact insertion point: `apply_user_lists` runs after `inject_keys` (line 753) and before the `normalize()` compare (line 761). NOT before `enforce_declared`.
- Add a test that verifies an override that drops a squad rule is refused by `enforce_lan_squads` even when `enforce_declared` with `lan=()` wouldn't catch it.

### Risk Assessment: MEDIUM
The insertion point ambiguity could cause a subtle bug where `apply_user_lists` runs too early (before the template shape is validated) or too late (after the compare, making it ineffective). The implementer must read `main()` carefully.

---

## 07-04

### Summary
Plan 07-04 adds the filter plugin, template branch, and golden cases. This is the most file-touching plan in the wave and the one most likely to break LSQ-05 (byte-identical old branches).

### Strengths
- **Filter as thin wrapper** over `lan_rules.build_squad_blocks` ensures single source of truth for the profile shape.
- **`node_lan_squads_cidrs`** probe address logic (network+1 for /30 and wider, network address for /31 and /32) correctly handles the /32 edge case that would otherwise give a false route warning.
- **`node_lan_route_warnings`** input contract is well-specified with the `ip -j route` JSON format assumption documented.
- **Three new goldens** (squads-one, squads-multi, squads-dns) cover the key shape variations.

### Concerns
- **MEDIUM**: The template edit instructions say "change `dnson` to `(lan or squads) and (xvpn_node_lan_dns | length > 0)`". Looking at the current template line 24: `{%- set dnson = lan and (xvpn_node_lan_dns | length > 0) -%}`. When `squads=true` and `lan=false` (the typical new-mode case), `dnson` becomes `true` if DNS is set. This is correct (D-03). But the plan must ensure that the `dnson` change doesn't alter the output of the `lan=true` branch — since `lan or squads` is `true` when `lan` is `true`, the output is unchanged. Verified.
- **MEDIUM**: The plan says "outbounds: in squads mode plain DIRECT uses the existing no-LAN line (the `{%- else %}` path already does when `lan` is false)". Looking at the template lines 78-82: when `lan` is true, DIRECT gets `UseIP` and `finalRules` with LAN allow; when `lan` is false, DIRECT gets plain `finalRules` with only block-own. In squads mode with `lan=false`, the `{%- else %}` path renders correctly. But the plan must ensure that when BOTH `squads=true` AND `lan=false`, the template doesn't accidentally enter the `lan` branch. Since `squads` is a separate variable from `lan`, this is fine — but it's a subtle interaction that the implementer must get right.
- **LOW**: The `squads-multi` golden includes `lan-s: ["10.79.0.0/24"]` (empty squad) — this tests the sentinel rendering, which is good.

### Suggestions
- Add a negative render case to `render.yml` that verifies squads mode WITHOUT `xvpn_node_lan_validated` fails with the right message. The plan mentions this ("Add a negative case asserting that rendering squads mode WITHOUT `xvpn_node_lan_validated` fails") but it's buried in Task 1's action section, not in the behavior block.

### Risk Assessment: MEDIUM
Template edits are the highest-risk change in the phase. The byte-identical golden comparison is the right safety net.

---

## 07-05

### Summary
Plan 07-05 wires the public interface: variables, argument_specs, the new first read-only play, and local validation smoke.

### Strengths
- **New first play** in `playbooks/node.yml` with `tags: [always]` and `any_errors_fatal: true` is the correct mechanism for "before any changes" (LSQ-01). The plan correctly identifies that `node` role is last in the "Node host" play (after `common`, `hardening`, `podman_rootless`, `edge`), so validation inside the role would be too late.
- **`xvpn_node_register` gate** before any Panel call prevents delegation to a non-existent Panel host when registration is off.
- **`validate_smoke.yml`** provides local negative testing without VMs — fast feedback loop.
- **D-09 positive case** (squad in both `xvpn_lan_squads` and `xvpn_node_squads`) prevents a false positive where the mutual exclusion assert rejects a valid configuration.

### Concerns
- **MEDIUM**: The plan says the first play runs `include_role: xvpn.remnawave.node tasks_from: lan` with `when: xvpn_node_lan_squads_enabled | default(false) | bool`. But the `lan.yml` entry point computes own addresses from facts (`ansible_facts | xvpn.remnawave.node_own_cidrs`), which requires `gather_facts: true`. The play does set `gather_facts: true`, so this is fine. However, the `when` condition means the role entry is skipped entirely when the flag is off — so old inventories (flag undefined/default false) pass through the first play with zero tasks executed. This is correct for LSQ-05 but means the mutual exclusion assert (flag + `xvpn_node_lan_cidrs`) only runs when the flag is on. If someone sets both `xvpn_node_lan_squads_enabled: false` and `xvpn_node_lan_cidrs: [...]`, the first play skips and the role's `main.yml` assert catches it later — after `common`/`hardening` have run. This is acceptable because the flag is `false` (no squads mode), so the cidrs mode runs normally.
- **LOW**: The plan moves example inventory entries to 07-06 (Task 3) by "plan-check iteration 3" but the plan header still lists `examples/inventory/group_vars/all/main.yml` and `examples/inventory/host_vars/node1.yml` in `files_modified`. This is a documentation inconsistency — the files are NOT modified by this plan.

### Suggestions
- Remove the example inventory files from `files_modified` in the plan header.

### Risk Assessment: LOW
Well-structured plan with correct play ordering. The `files_modified` inconsistency is cosmetic.

---

## 07-06

### Summary
Plan 07-06 connects the membership lists to the profile module, produces the effective-access report, and updates the no_log guard.

### Strengths
- **Single read feeds both profile and report** (D-11) is correct — the plan explicitly rejects RESEARCH Pitfall 11's suggestion of a second read, maintaining consistency.
- **Report file permissions** (directory 0700, file 0600, `become: false`) ensure the report is owned by the operator, not root.
- **Error surfacing despite `no_log`**: the plan pins the order read → error set_fact → visible assert, so a missing squad still produces a visible error message even under `no_log`. This is critical for debuggability.
- **`check_no_log.py` SENSITIVE update** with `\bxvpn_node_lan_members\b` and `\bxvpn_node_lan_report\b` ensures static enforcement.

### Concerns
- **MEDIUM**: The plan says "Convert the existing delegated `remnawave_lan_squad_members` task of 07-10 into the report variant". But 07-10 hasn't been implemented yet — this plan (07-06) depends on 07-10 (Wave 4), which runs *before* 07-06 (Wave 5). So the conversion is of 07-10's output. The dependency ordering is correct, but the plan text reads as if 07-10 already exists. This is fine for execution (07-10 runs first) but could confuse a reader.
- **LOW**: The report JSON format includes `users[]` with `username` — but the plan says "only members of at least one LAN squad" are included. A user who is in a LAN squad but has `node_access: false` (orphan) is included. This is correct per D-10 but worth verifying in the test.

### Suggestions
- None significant. The plan is well-structured.

### Risk Assessment: LOW
Clean integration plan with correct privacy controls.

---

## 07-07

### Summary
Plan 07-07 stands up the `squads-vm` Molecule scenario and CI workflow, proving the thin path end-to-end on SELinux-enforcing VMs.

### Strengths
- **Product playbook import** (`import_playbook: ../../../playbooks/node.yml`) instead of copied node plays ensures the e2e test exercises the real code path, including the new first play.
- **SELinux enforcing assertion** on both VMs in verify, plus acceptance grep forbidding `setenforce`/`permissive`/`SecurityLabelDisable`, provides defense-in-depth.
- **D-14 OS coverage** (alma10 on push, three OS nightly/dispatch) balances CI cost against coverage.
- **Bounded CI fix loop** (at most 3 fix cycles, then stop and report) prevents infinite retry loops.

### Concerns
- **HIGH**: This plan requires `gh auth status` to succeed and pushes to main, then watches CI. If the devcontainer doesn't have `gh` auth configured (which is typical), this plan cannot execute. The plan lists this as a precondition but doesn't provide a fallback. In practice, the executor needs GitHub push access and `gh` CLI auth.
- **HIGH**: The plan is at the 10-file threshold with a single tracer task that creates the entire scenario, workflow, AND evidence of a green CI run. If the CI run fails 3 times, the plan ends as "not done" — blocking all subsequent plans (07-11 through 07-09). This is a single point of failure for the entire phase.
- **MEDIUM**: The plan says `provisioner: playbooks: prepare: ../node-vm/prepare.yml` replaces a one-line import file. But Molecule's `provisioner.playbooks.prepare` expects a path relative to the scenario directory. The path `../node-vm/prepare.yml` is correct (both scenarios are under `extensions/molecule/`). Verified.
- **MEDIUM**: The workflow's `concurrency` group uses `cancel-in-progress: true` for push, but the plan says "The project pushes straight to main (user memory)". If two pushes happen in quick succession, the first run is cancelled. This is acceptable for push-triggered runs but could mask failures.

### Suggestions
- Consider splitting the CI fix loop into a separate plan or at least documenting the fallback path (e.g., "if gh auth is unavailable, skip the CI run and record the scenario files only").
- The `xvpn_edge_acme_ca: custom` requirement in `vars/squads.yml` is correct (QA-05 gate in `check.sh`), but the plan should explicitly note that the `check_acme_ca` function in `check.sh` scans `extensions/molecule/*/converge.yml` — so the squads-vm converge must comply.

### Risk Assessment: MEDIUM-HIGH
The plan is a gating milestone for the entire phase. CI auth and the bounded fix loop are the primary risks.

---

## 07-08

### Summary
Plan 07-08 extends the verify stage to the full TCP access matrix (40+ cells).

### Strengths
- **Marker-based verdicts** with node-log block classification (not curl exit codes) prevent false negatives from timeouts.
- **Record-then-assert** pattern ensures the results file is complete even on failure.
- **Fixture subnets** (10.80, 10.81) are added in converge before negatives and node converge, so the own-address set is stable.

### Concerns
- **MEDIUM**: The plan says "at most 3 fix cycles (3 pushes after the first run)" — but each push triggers a new CI run that takes ~30 minutes. Worst case: 4 × 30 = 120 minutes of CI time just for this plan. Combined with 07-07's fix loop, this could consume an entire execution session.
- **LOW**: The plan says "4 users × 10 targets = 40 cells" but the actual count depends on how many targets are defined. The acceptance criterion says `length >= 40`, which is a floor, not an exact count.

### Suggestions
- Consider pre-running the matrix locally (if KVM is available) to catch fixture issues before pushing to CI.

### Risk Assessment: MEDIUM
Large matrix with many moving parts, but well-structured with good failure diagnostics.

---

## 07-09

### Summary
Plan 07-09 closes the phase: 1000-member measurement, final three-platform run, and v1.0 regression.

### Strengths
- **Large-list measurement in every run** (D-13) is correct — the push path filter on `roles/panel/defaults/main.yml` re-measures when the backend pin changes.
- **Write-once baseline** (`copy` with `force: false`) for restart count is a clever mechanism to prevent the idempotence re-run from overwriting the baseline.
- **Secret scan** of evidence before commit prevents credential leakage.

### Concerns
- **HIGH**: This plan dispatches TWO workflows (`molecule-squads-vm.yml` with `platforms=all` AND `molecule-node-vm.yml`) and waits for both. Each takes ~30-95 minutes. The plan has its own 3-cycle fix loop PER workflow. Worst case: 6 CI runs × 95 minutes = 9.5 hours. This is the most expensive plan in the phase.
- **MEDIUM**: The 1000-user creation uses `--max-total-seconds 300` (5 minutes). Phase 6 measured 7.3 seconds for 1000 users, so this budget is generous. But if the Panel is slow or the network is congested in CI, the creation could timeout. The plan handles this (the sweep is skipped if creation fails), but the cell `large_list_patch_accepted` would be false, failing the plan.
- **LOW**: The plan says "the large-list part runs at the very end of verify, after every other cell is recorded" — this is correct to prevent state changes from affecting other cells.

### Suggestions
- Consider making the 1000-user creation budget adaptive (e.g., `--max-total-seconds` based on the Phase 6 measurement × 3 safety factor = ~25 seconds, not 300).

### Risk Assessment: MEDIUM-HIGH
CI time is the primary risk. The plan is well-designed but expensive.

---

## 07-10

### Summary
Plan 07-10 completes the first read-only play: Panel membership read, route probe, and role-level mode exclusion.

### Strengths
- **Once-per-run guard** (`xvpn_node_lan_squad_users is not defined`) prevents repeated Panel reads when `lan.yml` is included multiple times. This is correct — facts persist across plays of one `ansible-playbook` run.
- **Error surfacing order** (read → error set_fact → visible assert) is pinned and tested. The plan explicitly forbids comment lines mentioning `xvpn_node_lan_members_read` between the read and the assert.
- **Non-delegated set_fact** tasks ensure facts land on the node host, not the Panel host. The runtime assert "membership facts are set on the node host" proves this.
- **Route probe with `argv` form** (no shell) prevents injection through CIDR values.

### Concerns
- **MEDIUM**: The plan says the route probe runs `ip -j route get <address>` for each squad subnet. On a node with no route to a private subnet (the expected case for `lan-void`), `ip route get` may still succeed if there's a default route — it would return the default gateway. The plan handles this: "a probe with gateway equal to the default-route gateway -> warning". But the `ip -j route get` JSON format on EL10 is `[ASSUMED]` (RESEARCH A2). If the format differs (e.g., different key names), the filter `node_lan_route_warnings` would produce false warnings or miss real ones. Plan 07-12 Task 2 handles this (fix the filter if cells fail), but it's a latent risk.
- **LOW**: The plan says "Do not edit `scripts/lan_squads/validate_smoke.yml`" because its D-09 positive case pre-sets `xvpn_node_lan_squad_users: {}`. This is correct — the guard skips the read block. But it means the smoke test doesn't exercise the Panel read path at all. This is acceptable (the smoke test is for local validation, not Panel integration).

### Suggestions
- None significant. The plan is well-structured with correct fact-placement guarantees.

### Risk Assessment: LOW
Well-designed plan with correct delegation and fact semantics.

---

## 07-11

### Summary
Plan 07-11 proves negatives (before-changes failures), idempotence without restart, and check-mode report on the real stack.

### Strengths
- **Five negative cases** cover every validation path: both modes, register off, missing squad, own-only CIDR, public CIDR. Each asserts zero changed tasks AND no host-level changes (no `rw-node` user, no `rw-edge` home).
- **Write-once baseline** for restart count (`copy` with `force: false`) is carried forward from 07-07 and correctly prevents the idempotence re-run from overwriting it.
- **Check-mode report** verifies both file creation AND absence of usernames in stdout.
- **Default directory check** (`~/.cache/xvpn/lan-report`) verifies D-12 compliance on the real stack.

### Concerns
- **MEDIUM**: The nested `--check` run for the report test uses `-e xvpn_node_lan_report_dir=<controller temp dir>`. But `--check` mode with `delegate_to: localhost` and `check_mode: false` on the report write task — does this work correctly? The plan says the report tasks have `check_mode: false`, so they should run even in `--check` mode. This is correct Ansible behavior, but it's a subtle interaction.
- **MEDIUM**: The plan says "Keep the nested stdout on the controller in the ephemeral directory (0600) for 07-12, which derives the warning cells from it". This creates a dependency between 07-11 and 07-12 that isn't captured in the `depends_on` list (07-12 depends on 07-08, 07-11, 07-14 — so it IS captured). Good.
- **LOW**: The `find "$MOLECULE_PROJECT_DIRECTORY/../.." -maxdepth 4 -name xvpn-lan-report` command for the default directory check is fragile — it depends on the Molecule project directory structure. If the directory structure changes, the check could give false results.

### Suggestions
- Consider using a more robust path for the work-tree search (e.g., `git rev-parse --show-toplevel` instead of relative path traversal).

### Risk Assessment: LOW
Well-structured plan with good negative coverage.

---

## 07-12

### Summary
Plan 07-12 proves DNS rebinding resistance (including cache-on leg), LSQ-07 warnings on the real stack, and Panel profile round-trip.

### Strengths
- **Cache-on leg** (rebind cells after TTL expiry) is the hardest test — it proves the protection holds even when the DNS cache has expired and the stub returns a forbidden answer.
- **`u-none__rebind-pub-lan`** checks both marker absence AND SSH banner absence, closing the flake identified in Phase 6 (C3 superseded run).
- **Profile round-trip** verifies that `#` in ruleTags and port strings survive the Panel's JSON storage.
- **Conditional filter fix** (only if A2 format mismatch) avoids unnecessary changes.

### Concerns
- **MEDIUM**: The plan says "the cache-on leg repeats rebind-ab, rebind-own (for u-a AND u-none: u-a__rebindc-own, u-none__rebindc-own) and rebind-pub-lan after the cached answer expired". But the spike's cache-on leg in Phase 6 (`fixtures_node.yml` `rebound` phase) changes the DNS records, not just expires the cache. The plan must ensure the stub phase switch happens correctly and the TTL has actually expired before the rebindc cells run.
- **LOW**: The plan says `plugins/filter/node_lan_squads.py` and its test are touched ONLY on A2 format mismatch. This is good discipline but means the filter's route-warning parsing is untested on the real stack unless a failure occurs.

### Suggestions
- None significant. The plan correctly handles the most complex e2e test in the phase.

### Risk Assessment: MEDIUM
DNS rebinding with cache is inherently tricky, but the plan has good diagnostics and fallback.

---

## 07-13

### Summary
Plan 07-13 proves that manual membership changes are picked up with exactly one restart, and that disable/enable don't restart.

### Strengths
- **Restart counter** (`tasks/restart_count.yml`) provides quantitative proof of restart behavior.
- **Membership add → one restart → access → idempotent** is the complete lifecycle test.
- **Disable/enable without restart** (D-08) is critical for Phase 8 AD sync — it proves that status changes don't cause client disruptions.
- **Write-once baseline** comparison at the start of side_effect (before any deliberate change) correctly catches restarts during the idempotence stage.

### Concerns
- **MEDIUM**: The plan uses `POST /api/users/{id}/actions/disable` and `POST /api/users/{id}/actions/enable`. The plan says "Panel 3.4.11 users have no uuid; endpoint proven in Phase 6 by 06-06-SUMMARY and the c10 scope catalog". But the exact endpoint path (`/api/users/{userId}/actions/disable`) should be verified against the contract. If the endpoint is different (e.g., PATCH with `status: DISABLED`), the plan would fail.
- **LOW**: The `side_effect` stage is added to `molecule.yml` `test_sequence` after `idempotence`. This changes the Molecule test sequence for the scenario. If the scenario is re-run (e.g., for debugging), the side_effect stage runs again, which could leave the Panel in a modified state. The plan handles this (restore step at the end), but it's worth noting.

### Suggestions
- Verify the disable/enable API endpoint path against the Panel contract before implementation.

### Risk Assessment: LOW-MEDIUM
The plan tests critical lifecycle behavior. The API endpoint path is the main uncertainty.

---

## 07-14

### Summary
Plan 07-14 extends the access matrix to UDP, proving D-06 (ports open TCP and UDP simultaneously).

### Strengths
- **UDP through SOCKS5 UDP ASSOCIATE** is the correct test method — it exercises the actual client path.
- **`udp-echo` and `udp-probe` subcommands** with unit tests provide a tested helper.
- **`xvpn_spike_client_udp` default false** ensures the spike-v11 scenario's client config stays byte-identical.
- **Block class from node log** for UDP negatives (not just timeout) prevents false negatives.

### Concerns
- **MEDIUM**: UDP through SOCKS5 is inherently less reliable than TCP — datagrams can be lost, and the probe timeout must be generous enough to account for the VLESS/Reality overhead. The plan uses `--timeout` but doesn't specify the value. If the timeout is too short, UDP positives could fail spuriously.
- **LOW**: The plan adds `udp: true` to the client SOCKS inbound. This changes the client Xray config. The plan says the spike-v11 scenario doesn't set `xvpn_spike_client_udp`, so its config stays byte-identical. But the squads-vm scenario DOES set it. This means the client Xray in squads-vm has a different config from spike-v11 — which is expected and correct.

### Suggestions
- Specify the UDP probe timeout explicitly (e.g., `--timeout 10` like the TCP positives).

### Risk Assessment: LOW-MEDIUM
UDP testing is inherently less deterministic, but the plan has good retry and classification mechanisms.

---

## Cross-Plan Comparison

### Dependency Chain
The wave structure is sound:
- Wave 1: 07-01 (foundation)
- Wave 2: 07-02, 07-03, 07-04 (parallel, all depend on 07-01)
- Wave 3: 07-05 (depends on 07-02, 07-04)
- Wave 4: 07-10 (depends on 07-02, 07-04, 07-05)
- Wave 5: 07-06 (depends on 07-03, 07-10)
- Wave 6: 07-07 (depends on 07-06)
- Wave 7: 07-11 (depends on 07-07)
- Wave 8: 07-08 (depends on 07-11)
- Wave 9: 07-14 (depends on 07-08)
- Wave 10: 07-12 (depends on 07-08, 07-11, 07-14)
- Wave 11: 07-13 (depends on 07-12)
- Wave 12: 07-09 (depends on 07-13)

This is a correct topological ordering. The critical path is 07-01 → 07-04 → 07-05 → 07-10 → 07-06 → 07-07 → 07-11 → 07-08 → 07-14 → 07-12 → 07-13 → 07-09 (12 sequential steps).

### Consistency
- The `xvpn_node_lan_squad_users` fact name is consistent across 07-06, 07-10, and 07-11.
- The `xvpn_node_lan_report` register name transition (07-10 → 07-06) is well-documented.
- The sentinel `xvpn:noone` is consistent across all plans.
- The tag scheme `xvpn-lan:{tag}#{k}` is consistent across 07-01, 07-03, 07-04, and 07-12.

### Gaps
- **No rollback plan**: If a plan in the critical path fails its CI fix loop (3 cycles), there's no documented fallback. The plan "ends as not done" and blocks all subsequent plans.
- **No parallel execution**: The wave structure allows parallel execution within waves (07-02, 07-03, 07-04 could run in parallel), but the plans don't explicitly address merge conflicts when multiple plans modify the same files (e.g., 07-03 and 07-04 both touch test files).

---

## Overall Risk Assessment

**Risk Level: MEDIUM**

**Justification:**
- The plans are thorough, well-structured, and security-conscious. The fail-closed design is consistent, the verification strategy is multi-layered, and the threat model is comprehensive.
- The primary risks are operational: CI VM time (potentially 10+ hours across all plans), CI auth requirements, and the bounded fix loops that could block the entire phase.
- The architectural decisions (pure stdlib library, single read per run, byte-exact goldens, write-once baselines) are sound and well-motivated.
- The three HIGH-severity concerns (07-03 insertion point ambiguity, 07-07 CI auth dependency, 07-09 CI time) are manageable with careful execution.


---

## Consensus Summary

Both reviewers are prompt-fed and cited repository evidence (`file:line`); both covered all 14 plans. Overall verdict from both: **MEDIUM** risk, design sound, residual risk operational and concentrated in the VM-tier e2e plans (07-07, 07-08, 07-09, 07-12, 07-14).

### Agreed Strengths
- Pure-stdlib `lan_rules.py` as the single rule function for playbook and future sync; double enforcement (library + module) and fail-closed sentinel `xvpn:noone`.
- First read-only play rejects bad declarations before any host change; single Panel read per run feeding both profile and report (D-11).
- Byte-for-byte freeze of v1.0 template branches via raw goldens captured before editing (LSQ-05).
- HEAD-pinned acceptance counters in the plans match the current tree (e.g. `IPIfNonMatch`=3, 80 tests, `prune_except`=1).
- Privacy layering: `no_log`, report outside the checkout (`~/.cache/xvpn/lan-report`, 0700/0600), no usernames in stdout.

### Agreed Concerns
1. **(MEDIUM–HIGH) CI-bound e2e chain is the phase's single point of failure and cost.** 07-07 creates the whole scenario + workflow in one tracer task at the 10-file threshold; the e2e plans run strictly sequentially (waves 6–12), each with up to 3 fix cycles; 07-09 dispatches squads-vm (3 OS) and node-vm and waits for both; D-13 puts the 1000-user measurement in every run. Both reviewers flag total CI time and the "plan ends not-done → everything after blocks" property. (opencode 07-07/07-09; qwen 07-07/07-08/07-09, Cross-Plan Gaps)
2. **(MEDIUM) Unproven external contracts that tests depend on.** `users/stream` cursor name and `info.membersCount` (07-02, A1), port forms (A3/A4, 07-08), `ip -j route get` shape (A2, 07-10/07-12), disable/enable endpoint (07-13). Both accept the warn-only/fail-loud mitigations but suggest verifying earlier rather than mid-execution.
3. **(MEDIUM) UDP cells (07-14) rest on unverified Xray behaviour** — block-class logging for UDP (opencode) and probe timeout robustness for datagrams over VLESS (qwen); a fallback classification is not specified.

### Divergent Views
- **07-03 insertion point of `apply_user_lists`:** qwen reports a contradiction ("before `enforce_declared`" vs "before the compare"). Orchestrator check against `plugins/modules/remnawave_config_profile.py:711-761`: `enforce_declared` precedes the normalized compare, so "before `enforce_declared`" also satisfies "before the compare" — no contradiction; qwen's companion HIGH on `lan=()` is self-resolved in its own text ("Verified against …:316").
- **07-07 `gh` auth:** qwen rates the dependency on `gh auth`/push access HIGH; opencode does not raise it (project convention is direct push to main with CI watch).
- **opencode-only MEDIUMs:** `scripts/lan_squads/run.sh` lacks `ANSIBLE_COLLECTIONS_PATH` for render cases after 07-04 (07-01); inconsistent bool typing `| bool` gate vs `is boolean` assert (07-05); conditional source edit in 07-12 if A2 fails (prefer a pre-step); report files accumulate without rotation (07-06); importing private `_lan_dns_errors` across filter modules (07-04); idempotence-stage stability of nested negative runs (07-11).
- **qwen-only MEDIUMs:** `concurrency.cancel-in-progress` on push can mask failures (07-07); cache-on rebinding leg must switch stub phase, not just wait for TTL (07-12); 1000-user creation budget under slow CI (07-09).
