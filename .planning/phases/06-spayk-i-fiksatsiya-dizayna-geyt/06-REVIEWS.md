---
phase: 6
reviewers: [opencode, qwen]
reviewed_at: 2026-12-07T06:43:43Z
plans_reviewed: [06-01-PLAN.md, 06-02-PLAN.md, 06-03-PLAN.md, 06-04-PLAN.md, 06-05-PLAN.md, 06-06-PLAN.md, 06-07-PLAN.md, 06-08-PLAN.md, 06-09-PLAN.md, 06-10-PLAN.md, 06-11-PLAN.md]
models:
  opencode: "unknown"
  qwen: "unknown"
model_sources:
  opencode: "unknown"
  qwen: "unknown"
---

# Cross-AI Plan Review — Phase 6

<!-- gsd:plan-revision-conflicts:begin -->
## Plan-Revision Conflicts
<!-- gsd:plan-revision-conflicts:end -->

## OpenCode Review

# Ревью планов фазы 6 (спайк и фиксация дизайна v1.1)

Проверка выполнена против реального репозитория: стенд `extensions/molecule/node-vm`, шаблоны и переменные ролей, workflow, `scripts/check.sh`, `.gitleaks.toml`, `.planning/STATE.md` и `.planning/research/SUMMARY.md` прочитаны. Ключевые утверждения планов о существующем коде (пины образов, формулы имён профиля, порядок правил, стенд netns, отсутствие `AddCapability`, `SUPPORTED_PANEL_SERIES`) в основном подтверждаются — ниже со ссылками на строки.

---

## 06-01

**Summary.** Tracer-план: каркас сценария `spike-v11`, ручной workflow, диспетчер частей с записью JSON и часть `c1` (ключ клиента). План хорошо скроен: минимальный сквозной путь (dispatch → VM → converge → c1 → артефакт → evidence в репо), гейт D-07 встроен как реальная задача-чекпоинт, а не условная логика. Единственные утверждения о коде, которые я не смог опровергнуть; найдено одно завышенное «известное ограничение» (см. Concerns).

**Strengths.**
- Контракт part.yml «сначала записать через `set_fact`, потом assert, жёсткие ассерты последними» — корректно реализует D-03/D-07: ложное допущение попадает в JSON, а не теряется.
- Верифицируемые утверждения о репо подтверждаются: пины action'ов (`checkout v7.0.1`, `setup-python v7.1.0`, `cache v6.1.0`, `upload-artifact v7.0.2`) совпадают с `.github/workflows/molecule-node-vm.yml:76-78,129,185`; тайминги (job 120 мин, Molecule 95) там же (:27, :161) — обоснованно увеличены до 150/180.
- Стендовые константы выведены корректно: `xvpn_node_profile_name` из `roles/node/defaults/main.yml:20` + `roles/node/vars/main.yml:4` (регекс `[A-Za-z0-9_ -]`), `xvpn_panel_secrets_file` из `roles/panel/defaults/main.yml:62` с `xvpn_panel_home` (`roles/panel/defaults/main.yml:61` → `/var/lib/xvpn/rw-panel`), токен `/var/lib/xvpn/rw-panel/secrets/api-token` совпадает с `verify_client.yml:32`.
- Сохранение `xvpn_edge_acme_ca: custom` обязательно — `scripts/check.sh:81-100` действительно читает `vars/*.yml` каждого converge и красит прогон без staging/custom (QA-05). План это знает.
- Пути хелперов через `{{ playbook_dir }}/../shared/files/` соответствуют работающему паттерну `extensions/molecule/shared/webhook_sink.yml:18`; `restorecon` после копирования повторяет `prepare.yml:269-272`.
- Сокращённый `test_sequence` без `idempotence`/`side_effect` обоснован: в `node-vm/molecule.yml:47-48` обе стадии есть и вернули бы профиль v1.0 (Pitfall 3 подтверждён структурой `converge.yml`).
- T-06-01 (inputs только через `env:`) и allowlist полей JSON — правильная гигиена для публичного репо.

**Concerns.**
- **MEDIUM — «известное ограничение» (сравнение только с 3.4.x) искусственно.** Утверждение «roles expose no variable for it and D-05 forbids changing roles, so the spike cannot switch it off» игнорирует `module_defaults`: `panel_version_check` — обычный аргумент модулей (`plugins/module_utils/remnawave.py:45`, default `True`), и spike-owned `converge.yml` может задать `module_defaults` для `remnawave_*` на уровне play, не трогая роли. Паттерн уже используется в репо (`extensions/molecule/node-vm/side_effect.yml:296`). Это напрямую влияет на D-06 (дешёвый сравнительный прогон против другой серии) и на опцию (a) в плане 06-10 (`versions-accept-3.4-only` против `versions-phase7-variable`): пользователю предложат ложную дилемму.
- **LOW — дефолтный `parts` в workflow** (`c1,c3,c7,c7load,c10,secondary,samba`) в волнах 1–4 ведёт к падению `include_tasks` на отсутствующих файлах, если кто-то диспатчит с дефолтами. Есть явное указание диспатчить с явным `parts`, но harness-проверка в `verify.yml` (play 2) проверяет только наличие c1, а не существование файлов частей.
- **LOW — «комментарий без называния пропущенных stage-ключей»** в `molecule.yml` — странное требование: сам `test_sequence` с отсутствующими ключами виден любому читающему; запрет на упоминание `idempotence` в комментарии не добавляет защиты, только путает.

**Suggestions.**
- Либо использовать `module_defaults` в spike `converge.yml` для `panel_version_check: false` (тогда ограничение исчезает), либо явно записать в «known limitation», почему этот механизм не применяется — сейчас формулировка вводит в заблуждение план 06-10.
- В play 2 `verify.yml` добавить проверку, что каждая запрошенная часть имеет `tasks/{{ part }}.yml` на контроллере, с внятным harness-сообщением.
- Разрешить в комментарии `molecule.yml` называть пропущенные стадии — это документация, а не риск.

**Risk Assessment: MEDIUM** — план добротный, но ложное «ограничение» протекает в решения финального гейта (06-10), где его исправление дороже всего.

---

## 06-02

**Summary.** Достройка Panel-хелпера (`login`, `create-users` с таймингами и ограниченным retry на 429, `get-profile`/`patch-profile` с таймингами) + unit-тесты обоих хелперов + последствия DSGN-01 (recycled username → новый id, rename). Твёрдая, хорошо ограниченная работа.

**Strengths.**
- Поведенческие тесты точны и проверяемы локально: `ThreadingHTTPServer`-паттерн уже есть в `tests/unit/fake_panel.py`; `scripts/check.sh:123` запускает `unittest discover -s tests/unit` — тесты впишутся в lint-гейт.
- Определённое поведение 429 (Retry-After с кэпом 30 с, экспоненциальный backoff, `--max-attempts`, `--max-total-seconds` с `budget_exhausted`) закрывает и A5, и риск «job timeout съедает результаты» (JSON всё равно пишется, exit 0) — хорошее следствие D-12/D-17.
- Секреты только через `--token-file`/`--password-file`, `is_loopback`-guard повторяет `plugins/module_utils/remnawave.py:65,84`; admin-пароль извлекается из `panel-secrets.yml` в 0600-файл с `no_log` — согласовано с `roles/panel/tasks/bootstrap.yml:54,88` (ключ `admin_password`).
- Последствия c1 ставятся **до** жёстких ассертов плана 01 — контракт part.yml соблюдён, ключи есть на обеих ветках D-07.

**Concerns.**
- **LOW — `create-users` с `--max-total-seconds 0.2` в тесте:** поведение «sleep не выходит за бюджет» тонкое (прерывание сна), тест на это опирается — стоит проверить и частичный сон.
- **LOW — `patch-profile` на 20k не юнит-тестирован** по телу (только `body_bytes`/тайминги) — приемлемо, реальная проверка в 06-11.
- **LOW — двойной живой прогон c1** (в 01 и 02): два CI-рана ~60–90 мин ради двух записей; возможно, стоило объединить, но split объяснён бюджетом.

**Suggestions.**
- В тест `login` добавить негатив: сервер без `response.accessToken` → helper падает с понятной ошибкой (формат ответа взят из `bootstrap.yml` — он может измениться в будущих версиях; это как раз предмет D-06-прогонов).
- Зафиксировать в SUMMARY плана, что `rename_http_status` — design input, а не допущение (уже сделано в action — хорошо, держать и в FINDINGS).

**Risk Assessment: LOW.**

---

## 06-03

**Summary.** Сборка per-squad профиля в Ansible-тасках (D-05) с фиксированным DNS-безопасным порядком правил + localhost smoke + DNS-стаб для rebinding с unit-тестами. Самый «дизайнообразный» план фазы; главный источник ложных результатов (порядок правил) прикрыт smoke-прогоном до траты CI-рана.

**Strengths.**
- Порядок правил согласован с v1.0: `config-profile.json.j2:91-92` действительно держит `xvpn-dns` перед own BLOCK с запретом «чинить» порядок, и `:78` подтверждает форму `DIRECT` c `finalRules` (block own, allow LAN). Шаг 1 плана (классификация правил по содержимому, не по индексу) корректно учитывает, что нода препендит свои правила.
- Smoke-прогон на localhost с fixture-базой и rescue-кейсом (shuffle на 1 элементе обязан провалиться) — дешёвая защита от «слепого» теста.
- Guard-акцептанс `ls extensions/molecule/shared/files/ | grep -c 'xvpn_spike_profile'` == 0 напрямую закрепляет D-05 (никакого Python-рендера) — проверяемо.
- DNS-стаб: счётчик только по A (Pitfall 5), `--ttl` (Pitfall 4), лог с ответами — соответствует `xvpn_lan_dns.py` (клон с расширением, оригинал не трогается — guard через `git diff --quiet … xvpn_lan_dns.py`).
- Sentinel `xvpn:noone` для пустого списка и явный запрет `sockopt.dialerProxy` (finalRules игнорируются) — корректные выводы из research.

**Concerns.**
- **MEDIUM — smoke не проверяет поведение `disable_dns_cache` в связке с мутированным профилем c9 (extra rule `before-dns`):** кейс «C9-правило перед dns-правилом» в smoke не прогоняется (только «before-dns попадает непосредственно перед dns»); фактическая форма C9-профиля собирается впервые в живом ране 06-04. Риск невелик (та же механика), но один smoke-кейс с extra `before-dns` снял бы его бесплатно.
- **LOW — `shuffle` с фиксированным seed + ротация:** семантика «тот же набор, другой порядок» ок, но запись `permutation_order_differs` отнесена к плану 05 — в smoke она не проверяется; дублирование защиты в двух планах делает триаж путаным.
- **LOW — `profile_json_bytes` считается по `to_json` с compact-сепараторами**, а `patch-profile` отправляет содержимое файла, записанного через `to_nice_json` (в `build_profile.yml` шаг «writes `to_nice_json`»). Если байты тела PATCH считает сам helper по сериализованному телу — ок; если берёт размер файла nice-json, цифра будет завышена относительно compact-оценки. Стоит явно указать один источник истины для `profile_json_bytes`.

**Suggestions.**
- Добавить в smoke кейс с `before-dns` extra-правилом и `disable_dns_cache: true` одновременно (форма C9-профиля 06-04).
- Указать в таблице артефактов, что `profile_json_bytes` = длина тела, отправленного `patch-profile` (из `body_bytes` тайминга), а не размер файла.

**Risk Assessment: LOW–MEDIUM** (главный риск — рассинхронизация метрик размера, не порядок правил).

---

## 06-04

**Summary.** Ядро фазы: живая матрица C3 (33 ячейки), rebinding, sentinel, mutation control `user: []`, key control, ruleTag round-trip, live-проверка порядка правил и отдельный шаг C9. Наиболее критичный план; дизайн матрицы и негативов корректно выводится из стенда.

**Strengths.**
- Кейс `ip-own-node` (10.77.0.1:22, `--http0.9`, баннер `SSH-`) — точное воспроизведение паттерна `verify_client.yml` (случай `client-private-node-lan-ip`, комментарии `xvpn_negative_case:` в `verify_client.yml:225-233`, форма негатива с `rc not in [7,97]` в блоке assert того же файла). Полезный кейс: 10.77.0.1 лежит внутри разрешённого 10.77.0.0/24, и его закрывает только own BLOCK — реальная проверка первого слоя.
- Подсеть sentinel 10.79.0.0/24 добавляется корректно: HTTP-слушатель в netns bind'ится на `::` (`prepare.yml:348`), значит отвечает и на 10.79.0.2 — план это явно использует. Юниты только через `NetworkNamespacePath` (`prepare.yml:324,347,366`; комментарий про `ifconfig_t` :239,311-312) — guard-акцептанс «0 вхождений `ip netns exec`» правильный.
- `rebind-pub-lan` использует 203.0.113.9 — вне `xvpn_node_blocked_cidrs` (`roles/node/vars/main.yml:26-39` — списка TEST-NET там нет), значит первый ответ проходит routing и добирается до дефолтного DIRECT. Подтверждено.
- C9 выделен в отдельный PATCH-шаг, чтобы матрица не зависела от его исхода, — грамотная изоляция; исход — записанный результат, не ассерт.
- Gate-правило D-07 («сначала исключить harness по логу стаба/GET профиля/маппингу ролей, потом не трогать кейс») — правильный порядок триажа.

**Concerns.**
- **MEDIUM — jq-гейт слабее акцептанса:** verify проверяет `>= 11` булевых с `__` в ключе, тогда как acceptance требует 33 ячейки с ровно 7 позитивами. Полярность (какая ячейка позитив/негатив) не проверяется машиной вообще — ошибка исполнителя в расстановке ожиданий пройдёт гейт как «recorded evidence». Mutation control частично страхует слепоту, но не перепутанные ожидания.
- **MEDIUM — `after-own-block` key control делает негатив «member A blocked by key control» неотличимым от честного негатива** в случае ложного срабатывания: если key-контроль вдруг совпадёт (например, при `username`-ключе и коллизии), часть покраснеет на `positives_logged_with_key`/матрице, и триаж потребует ручной сверки access-лога. Приемлемо, но в триаже стоит явно упомянуть key control как первого подозреваемого.
- **LOW — позитив «интернет» для всех трёх ролей** зависит от внешней сети CI; в `node-vm` зависимость уже есть (`verify_client.yml` client-public), так что риск известный.
- **LOW — mutation control возвращает профиль дважды PATCH'ем** (после C9 и после empty-user): каждый PATCH с изменением `user` — рестарт Xray (см. 06-05); на тайминг части это ~2 лишних рестарта, приемлемо, но в оценке длительности рана учтено не было.

**Suggestions.**
- Усилить verify-автомат: проверить, что количество ключей с `__` == 33 и что ровно 7 из них true при `status: passed` (полярность как в акцептансе).
- В gate-правиле Task 1 перечислить key control до общих причин при красной матрице.
- Зафиксировать в тексте, что реставрация профиля после mutation control сама вызывает рестарт Xray (для интерпретации таймингов в c7/c7load, если части пойдут в одном ране).

**Risk Assessment: MEDIUM** — самый важный план фазы; основная уязвимость — слабый автоматический контроль полярности матрицы.

---

## 06-05

**Summary.** Семантика рестарта (identical/user-only/permutation) и цена разрыва живого стрима, с аккуратным разделением часов (node clock для рестарта, Panel clock для gap). План методологически самый чистый в фазе.

**Strengths.**
- Правило часов сформулировано явно и последовательно: `t_restart_logged` из `podman logs --timestamps --since {t_node_before}` (node clock), `port-ready --wait-drop` против `127.0.0.1:443` на ноде (Xray в rootless с `Network=host` — `roles/node/templates/remnanode.container.j2:7` — порт виден в host netns), Panel-VM метки только вторично. Никаких межчасовых вычитаний.
- `--wait-drop` измеряет рестарт до наблюдаемого падения порта, а не до первого удачного connect — правильная реакция на resolver-вопрос «замер до наблюдаемого рестарта» (итерация чекера видна в тексте).
- Лог-строки для ассертов (`Detected changes…` / `no restart required`) — двоичные, читаются из NestJS-лога через `podman logs`, а access-лог Xray (s6-log, `/var/log/xray/current`) не путается — Pitfall 2 учтён.
- `sweep`-режим хелпера уже в этом плане (переиспользование 06-11 и фазы 7, D-02) — разумная консолидация.

**Concerns.**
- **MEDIUM — не определено поведение meter'а, когда стрим не восстановился до конца `--duration`:** behavior-буллеты покрывают «не рвался» (`torn: false, gap_ms: null`) и «рвался и вернулся», но «рвался и не вернулся за duration» не специфицировано (null? `torn: true` с `t_first_ok_after: null`?). При рестарте > ~50 с (теоретический D-10-исход) ровно этот случай и случится — а это ключевой checkpoint-данных.
- **LOW — `permutation_restarts` записывается, но не ассертится** (осознанно, A9) — ок; однако `restart_seconds_logged_to_ready` при `port_dropped: false` (рестарт без видимого провала порта на 100 мс) даёт валидное число из лог-строки — план это предусматривает через notes. Хорошо.
- **LOW —meter как transient unit на Panel VM:** при падении unit'а файл `--out` может не появиться; rescue-ветка в c7 для meter-JSON не описана (в отличие от fixture-блоков).

**Suggestions.**
- Дописать behavior-буллет: «meter, чей стрим не вернулся до конца duration, пишет `torn: true`, `gap_ms: null`, `reconnect_attempts` и `still_down: true`» + юнит-тест.
- В c7 добавить rescue на отсутствие meter-JSON (записать `measurements.gap_ms: null` + notes, не роняя часть до жёстких ассертов).

**Risk Assessment: LOW–MEDIUM** (один неспецифицированный edge, но именно на нём держится интерпретация D-10).

---

## 06-06

**Summary.** disable против живой сессии, два варианта (без NET_ADMIN и с drop-in `AddCapability=NET_ADMIN`). Самый вероятный источник checkpoint'а фазы, и план честно строится вокруг записи данных, а не решений.

**Strengths.**
- Drop-in `remnanode.container.d/90-spike-net-admin.conf` — корректный Quadlet-механизм, только на ephemeral VM, снятие в `always`; guard-акцептанс «0 вхождений `AddCapability` в `roles/node/templates/remnanode.container.j2`» проверяем — файл сейчас действительно без capabilities (строки 6-7: `ContainerName=remnanode`, `Network=host`).
- Рабочая сессия измеряется через meter (06-05) по реальному клиентскому пути Vision; `spkd1` с собственным client role и harness-ассертами «путь работает до disable и после enable» — правильная защита от измерения на сломанном пути.
- D-17 соблюдён: ни «disable не рвёт сессии», ни «disable рвёт» не останавливает план — оба исхода идут в 06-09/06-10.
- `disabled_new_connect_refused_{no_cap,net_admin}` как жёсткие ассерты корректны: отказ нового подключения ожидается в обоих вариантах.

**Concerns.**
- **MEDIUM — включённый вариант net_admin требует рестарта remnanode в середине части**, а следом — восстановления (drop-in удалён, daemon-reload, рестарт) в `always`. Если нода не поднимется после снятия drop-in (причина любого сбоя), часть падает уже на восстановлении, и вторичные данные всё равно записаны — но verify-gate требует оба `disabled_new_connect_refused_*`, т.е. красный ран даже при валидных no_cap-данных. Это согласуется с D-03 (красный = evidence), но стоит прописать в триаже, что отсутствие net_admin-данных при валидном no_cap — harness-домен, а не результат.
- **LOW — `enable_to_positive_seconds` с `retries: 24, delay: 5` (120 с)** — если re-enable требует больше (нагруженная нода), harness-ассерт `spkd1_positive_after_enable_*` уронит часть. Порог не мотивирован.
- **LOW — survive-метрика `disable_live_session_survived_seconds` вычисляется из метки disable на Panel VM и метки meter на Panel VM** — часы одни, хорошо; но сама метка disable берётся после возврата `call` — фактический момент применения на ноде смещён на RTT+обработку. Для вопроса «рвёт/не рвёт» достаточно; для точных секунд стоит note.

**Suggestions.**
- В акцептансах/триаже явно разделить: нет данных net_admin → harness-фикс и ре-диспатч; данные есть, но стрим не порвался/порвался → результат.
- Мотивировать или параметризовать тайм-аут re-enable (ввести `enable_wait_seconds` в vars сценария).

**Risk Assessment: LOW–MEDIUM.**

---

## 06-07

**Summary.** Токеновая половина DSGN-04: каталог scope'ов из живого `GET /api/tokens/scopes`, жёсткие ассерты на ожидаемый набор, scoped-реплей всех вызовов синхронизации с двумя негативами 403, плюс `description`. Сильная сторона — явный запрет автоподмены набора (C10 не имеет pre-agreed fallback, и план это уважает).

**Strengths.**
- Архитектура «записал → ассерт в конце» даёт полный JSON и на отказавшем токене: шаг 4 заполняет `scoped_*` как false, если создание токена отклонено — JSON остаётся полным (Pitfall 9 в миниатюре).
- Ожидаемый набор и запрет автоподстановки соответствуют D-07: research/SUMMARY.md C10 действительно не описывает фолбэк (проверено: раздел C5 — Samba, C10-фолбэков нет).
- Шаг 3 (админ-логин из `xvpn_spike_panel_secrets_file`, ключ `admin_password`) согласован с `roles/panel/tasks/bootstrap.yml:88` и `roles/panel/defaults/main.yml:49,62`.
- 4 задачи с четким разделением: чекпоинт → отдельная Task 4 «применить ответ» — образцовое разделение «данные / решение / мутация».

**Concerns.**
- **MEDIUM — `PATCH /api/config-profiles` в scoped-реплее с «unchanged stored config… no restart expected»:** по research PATCH с `config` всегда зовёт `startAllNodesByProfile`; рестарта не будет только при неизменном emptyConfig-хэше. Хэш считается после `cleanInboundClients(true)` — если к моменту c10 в панели остались пользователи c1-частей (в одном ране — да, `parts=c10` идёт отдельно, но в полном ране 06-09 перед c10 были c1/c3/c7/c7load/secondary с созданными пользователями и восстановленным базовым профилем), инбаунды могут содержать клиентов, и хэш «пустого конфига» может отличаться от сохранённого профиля → неожиданный рестарт ноды посреди c10 и, как следствие, сдвинутые тайминги последующих частей. В split-ране (`parts=c10`) риска нет; в полном ране 06-09 — есть. План 06-09 это не оговаривает.
- **LOW — `measurements.scope_candidates` наполняется только при отсутствии строки** — если строки все на месте, ключа может не быть вовсе; verify этого не требует (проверяет только `scoped_*`/`scope_*_listed`) — ок, но FINDINGS-план ссылается на candidates безусловно; в 06-09 стоит писать «если отсутствовали».
- **LOW — `expiresInDays: 1` и `name` фиксированы** — повторный прогон c10 в том же ране (после adopt-candidates) столкнётся с существующим токеном `xvpn-spike-sync`; эфемерные VM это прощают, но в 06-09 split-рана на том же стенде не бывает (стенд пересоздаётся) — приемлемо.

**Suggestions.**
- В c10 (или в 06-09) явно оговорить ожидание возможного рестарта ноды при PATCH в полном ране и либо делать c10 до нагрузочных частей, либо не полагаться на «no restart expected» как на ассерт.
- Указать, что `scope_candidates` — условный ключ (пишется только при отсутствии строк).

**Risk Assessment: MEDIUM** (закрыт простой перестановкой порядка частей или оговоркой в 06-09).

---

## 06-08

**Summary.** Samba AD DC rootless (D-16) как фикстура: Containerfile, entrypoint с `posix:eadb`, LDAP-хелпер с ленивым импортом python-ldap, фильтры 1941/803, LDAPS с негативом чужого CA, paging, тайминги. Самый рискованный план технически, но с самым дисциплинированным контуром останова.

**Strengths.**
- D-16 реализован буквально и проверяемо: `spk-samba` с subuid/subgid-ассертом, linger, `become_user: spk-samba` + `XDG_RUNTIME_DIR` (паттерн `node-vm/converge.yml:57-79`), полный запрет `--privileged`/`cap-add` guard-грепами (включая comment-filtered grep по `samba.yml`), чекпоинт **до** любой эскалации, Task 5 применяет только ответ пользователя. Супersed-историю (SYS_ADMIN-автофолбэк) план явно помечает «не выполнять» — правильно.
- Ленивый импорт python-ldap сохраняет stdlib-тесты и `scripts/check.sh` (unittest discover) — отклонение от PATTERNS задокументировано как «Pattern deviation», T-06-SC аккуратен.
- Порт-публикация на 127.0.0.1:10636/10389 (выше 1024) снимает зависимость rootless-publish от sysctl — верное решение для стенда.
- Фильтр-тесты с точными множествами (`{u-direct, u-nested}`, ровно `u-disabled`) плюс контрольный кейс bug 15515 (OU с ограничивающим ACL) — информационно, без падения гейта — правильная калибровка под статус NEW бага.
- Verify-gate samba.json с тремя ветками (ldap absent / provision failed / full pass) smoke-тестирован на пяти примерах — редкая для планов тщательность.

**Concerns.**
- **HIGH (субъективно вероятностно) — rootless provision Samba может не пройти** (xattr/eadb обход — правдоподобен, но нет подтверждений для Samba 4.22 + podman 6.x + SELinux enforcing; research A8 помечает это как ASSUMED). План это признаёт и обрабатывает (чекпоинт, без авто-эскалации) — это правильная архитектура, но временной бюджет плана стоит закладывать с учётом вероятного ре-рана после checkpoint'а.
- **MEDIUM — `apt-get install samba=<версия>` с фолбэком на snapshot.debian.org**: mixing mirror + snapshot в одном образе вносит нестабильность (индексы зеркала vs snapshot); надёжнее сразу строить из snapshot-источника в Containerfile, а зеркало оставить записью в артефакте. План допускает оба варианта — стоит зафиксировать один.
- **LOW — `seed --bulk 1200` через LDAPS `add_s` пакетом:** Samba может ограничивать размер транзакции/число изменений на соединение; тайминг записывается, но поведение при отказе середины батча (частичный seed) не описано — повторный seed на маркерном файле или идемпотентность не оговорены.
- **LOW — `u-enabled` через `samba-tool user create` внутри контейнера** (`podman exec`) — дополнительная вариативность рантайма в seed; ок, но стоит записать выбранный способ в notes.

**Suggestions.**
- Закрепить в Containerfile один источник пакетов (snapshot.debian.org с датой) и записывать фактическую установленную версию в samba.json (план уже частично это требует — сделать безусловным).
- Описать идемпотентность seed (маркер-файл или `add_s` с tolerant-обработкой `entryAlreadyExists`).

**Risk Assessment: HIGH по вероятности checkpoint'а, LOW по риску процесса** — останов спроектирован правильно, эскалация невозможна без пользователя.

---

## 06-09

**Summary.** Авторитетный полный прогон на финальном коммите + `06-FINDINGS.md` с пятью полями на пункт, авто-фолбэками, fixture-отступлениями и Open decisions. Замыкающий документный план; гейты на «dangling evidence» и обязательный `UNVERIFIED` для DNS-кэша — сильные.

**Strengths.**
- Явное правило «все выводы — только на записанных измерениях; условные выводы пишутся условно» с конкретикой (D-13 только при `load_1000_patch_accepted: true`; rebinding с включённым кэшем — UNVERIFIED + требование в фазу 7) — прямое противоядие от «подтверждения на глаз».
- Open decisions сохраняют опции из RESEARCH Gate Policy и явно резервируют пункты (a)/(b) для 06-10 — связка планов прозрачна.
- Сплит-механика полного рана (с обязательным c1 в каждом ране, где нужны user-списки) заранее определена — не придётся изобретать при тайм-ауте.
- Verify на все 7 частей + grep секретов по всему evidence-каталогу.

**Concerns.**
- **MEDIUM — зависимость от порядка частей в полном ране (см. 06-07):** c10 после нагрузочных частей может увидеть рестарт ноды; FINDINGS интерпретирует `system_metadata_status` и `scoped_*` — ложный сбой c10 из-за рестарта был бы записан как результат. Стоит в Task 1 указать порядок частей при не-сплит ране (c10 раньше c7load) или оговорку.
- **LOW — `run.json` как object или array** — два формата в одном файле; все jq-программы планов используют `(if type == "array" then .[] else . end)` — нормально, но читаемость FINDINGS страдает; принять один формат (array всегда).
- **LOW — база сравнения для 06-10** (`git log -1 --format=%H --grep='^docs(06-09)'`) зависит от точного текста коммита плана 09 (`docs(06-09): spike full-run evidence`) — при повторном коммите c тем же префиксом BASE сместится корректно (последний), но произвольный `docs(06-09…)` в будущем сломает 06-10 verify. Приемлемая хрупкость, зафиксировать в SUMMARY.

**Suggestions.**
- Зафиксировать порядок частей полного рана: `c1,c3,c10,c7,secondary,c7load,samba` (c10 до нагрузочных), либо отключить expectation «no restart» в c10.
- Единый формат `run.json` (всегда array) во всех планах фазы.

**Risk Assessment: LOW–MEDIUM.**

---

## 06-10

**Summary.** Финальный гейт: батч-чекпоинт D-17 (все стоп-пункты одним ответом) + применение изменений в ROADMAP/REQUIREMENTS/SUMMARY/STATE с guard'ом против протаскивания deferred-идей. Архитектурно единственно верный способ закрыть фазу.

**Strengths.**
- Один батч-чекпоинт вместо россыпи остановов — экономит 4+ интеракции, и при этом каждая опция снабжена pros/cons и условиями валидности (например, `net-admin-capability` «only valid if the net_admin variant tore the session») — решение пользователя остаётся информированным.
- Guard-verify «в diff REQUIREMENTS не появились RoutingService/AddRule/RemoveRule/LogDriver» — машинно проверяемый запрет на протаскивание Deferred Ideas; diff пишется в mktemp (без проглоченных ошибок) — аккуратный shell.
- Сценарии samba-веток (samba-stop → опции (b) с `samba-phase9-research`/`samba-retry-elevated` и явной переоценкой критерия 4) полностью согласованы с 06-08/06-09.
- Формат `- [Phase 06]:` соответствует существующему формату `.planning/STATE.md:145+` (`- [Phase 01]: …`).

**Concerns.**
- **MEDIUM — опции (a) `versions-accept-3.4-only` / `versions-phase7-variable` базируются на сомнительной посылке 06-01** (что серию нельзя отключить): с `module_defaults` (см. ревью 06-01) сравнение через серии возможно уже в спайке, и пользователю не нужно выбирать между «принять ограничение» и «требование фазе 7». Исправить формулировки (a) в зависимости от решения по 06-01.
- **LOW — verify «в each requirement id named in FINDINGS … wording change visible in git diff»** не автоматизирован (только акцептанс) — расхождение «назван id, но diff не содержит» уйдёт незамеченным без ручной проверки.
- **LOW — Task 1 ожидает ответ по трём осям одновременно** (стоп-пункты + (a) + (b)) — если fired-пунктов много, ответ пользователя станет громоздким; resume-signal описывает формат, но шаблон ответа стоило бы приложить.

**Suggestions.**
- Синхронизировать формулировки (a) с фактической возможностью `module_defaults` (зависит от 06-01).
- Добавить в акцептанс машинную проверку: для каждого id из «Changes for Phases 7-9» grep по diff (loop с `git diff "$BASE" -- .planning/REQUIREMENTS.md | grep -c "$id"`).

**Risk Assessment: MEDIUM** (из-за наследуемой посылки (a); в остальном LOW).

---

## 06-11

**Summary.** Нагрузочная половина C7: 1000 реальных пользователей со строгим гейтом на созданное количество, all-users sweep до LAN, 5k/20k синтетика. Самый сильный анти-«зелёный обман» план фазы.

**Strengths.**
- Тройной гейт усечения (`created == requested` И `failed == 0` И длина user-файла), `all_connected` сравнивается с **запрошенным**, а не созданным количеством, и verify-джойн кросс-проверяет `created == requested` и `sweep_ok == requested` (T-06-27) — редкая по глубине защита.
- Прогрев цепочки перед sweep по порту последнего пользователя (Pitfall 10) с `failed_when: false` и записью `t_all_connected_seconds`/`last_user_connected` — тайм-аут становится данными, а не обрывом части.
- Синтетика добавляется к реальному списку (1000+5000, 1000+20000, без стека) с записью фактического `lan_b_entries` — корректная семантика замера.
- Skip-семантика шагов 3–4 при `load_1000_created_all: false` с явной записью null/false — JSON остаётся полным.

**Concerns.**
- **MEDIUM — клиентский Xray с 1001 SOCKS-инбаундом и 1001 VLESS-outbound сам по себе не прогонялся** (research подтверждает только масштабирование формы, не запуск). Если клиент упрётся (fd-лимиты, память Panel-VM), это harness-домен, но первый обнаруживший прогон будет дорогим. Смягчение: `ss -ltn` count-check для >20 ролей уже предусмотрен; стоит добавить запись RSS/открытых fd клиента в measurements.
- **LOW — sweep с concurrency 32 по 1000 VLESS Reality handshake'ам** может превысить `--timeout` 10 с на порт при рестарте/прогреве; partial sweep → красный гейт; retry-семантика sweep (повтор failed-портов) не описана.
- **LOW — `budget_exhausted` из 06-02** уменьшит `created` при медленном создании; тогда шаг 3–4 пропускается — корректно, но дефолт 1500 с при 1000 последовательных POST (даже без 429, ~0.5–1 с каждый из-за gRPC-догонялки) может оказаться впритык; параметр уже настраивается input'ом — ок, но дефолт стоит перепроверить на первом прогоне с меньшим `load_users`.

**Suggestions.**
- Добавить в measurements `client_rss_bytes`/`client_fd_count` после старта 1001-ролевого клиента.
- Описать в c7load однократный retry sweep'а по failed-портам (или записывать частичность как данные, что уже делает гейт).
- На первом прогоне 06-11 использовать `-f load_users=100` для дешёвой калибровки бюджета (механика input'ов уже позволяет).

**Risk Assessment: MEDIUM** (главный риск — неучтённые пределы клиентского Xray на 1001 роль, не Panel).

---

## Кросс-плановый анализ

**Покрытие требований фазы — полное.** DSGN-01: 06-01/02 (ключ + последствия, правило — 06-04). DSGN-02: 06-03/04. DSGN-03: 06-03/05/11. DSGN-04: 06-07/08. Вторичные вопросы критерия 5: disable (06-06), C9 (06-04), `description` (06-07), ruleTag (06-04), throttling (06-11), полный прогон и FINDINGS (06-09), решения (06-10). Волны и `depends_on` согласованы с ROADMAP-перечнем (11 планов, 7 волн).

**Сильные сквозные решения:**
- Единый контракт part.yml («record → assert, жёсткие ассерты последними») делает все красные исходы записанными данными — последовательно проведён через 06-01…06-11.
- Ключ клиента читается из `c1.json` того же рана во всех частях, строящих `user`-списки, + harness-гейт «c1 обязателен» в `verify.yml` — консистентность D-07 обеспечена механически.
- Guard-мутации (`git diff --quiet acfe378 HEAD -- roles plugins …`, запрет `AddCapability` в `roles/`, `--privileged`-грепы, `xvpn_spike_profile.py` == 0 файлов) машинно закрепляют D-01/D-05/D-16. База `acfe378` существует (`docs(06): research phase domain`).
- Evidence-контуры (приватные файлы не фетчатся, allowlist, grep-гейты на `vlessUuid|accessToken|Bearer` в каждом evidence-каталоге, retention) согласованы с `.gitleaks.toml`.

**Главные кросс-плановые риски:**
1. **MEDIUM — «известное ограничение» серии 3.4 (06-01) неверно и протекает в 06-09 (Fixture deviations) и 06-10 (опция (a)).** `panel_version_check` — аргумент модулей (`plugins/module_utils/remnawave.py:45`), переопределяемый через `module_defaults` в spike-owned `converge.yml` (паттерн: `extensions/molecule/node-vm/side_effect.yml:296`). Роли при этом не меняются.
2. **MEDIUM — слабый автоматический контроль полярности C3-матрицы (06-04):** jq требует `>= 11` булевых, акцептанс — 33 ячейки/7 позитивов; расстановка ожиданий не проверяется машиной.
3. **MEDIUM — недоспецифицированные метрики на краях:** meter при невосстановившемся стриме (06-05); порядок частей в полном ране 06-09 и возможный рестарт ноды в c10 (06-07/06-09).
4. **LOW — клиентский Xray на 1001 роль (06-11)** — первый прогон может вскрыть harness-пределы.
5. Вероятностный **checkpoint по rootless Samba (06-08)** — признан планом и оформлен корректно; это риск данных, а не процесса.

## Итоговая оценка риска: MEDIUM

Набор планов высокого качества: проверяемые привязки к реальному коду репо почти безошибочны, политика гейта D-07/D-09/D-16/D-17 проведена механически (чекпоинт-задачи, guard-грепы, записанные вместо молчаливых исходов), секреты и evidence под контролем. Основные правки перед исполнением: (1) пересмотреть «known limitation» 3.4-серии через `module_defaults` и синхронизировать 06-09/06-10; (2) усилить jq-гейт полярности в 06-04; (3) доопределить meter-при-невосстановлении в 06-05 и порядок частей/рестарт-оговорку c10 в 06-09. Ни один из пунктов не требует реструктуризации планов — все три закрываются точечными правками текстов.


---

## Qwen Review

I now have comprehensive context. Here is the full review.

---

# Phase 6 Plan Review: Спайк и фиксация дизайна (гейт)

## Overall Assessment

Этот набор планов — исключительный по глубине проработки. 11 планов образуют строго выстроенную цепь с волновой зависимостью, каждый план имеет чёткий контракт данных, а система checkpoint:decision гарантирует, что модельные провалы не проходят автоматически. Исследовательская работа (06-RESEARCH.md) проделана на уровне исходного кода всех трёх проектов (backend, node, Xray-core), и планы последовательно переводят её находки в проверяемые assert'ы.

Тем не менее, несколько конкретных рисков и несоответствий требуют внимания до начала исполнения.

---

## 06-01

### Summary
Tracer-слайс: сценарий `spike-v11`, workflow_dispatch-workflow, part-диспетчер и первая часть `c1` (ключ клиента). План корректно определяет минимальный end-to-end путь, доказывающий работоспособность пайплайна до того, как дорогие части начнут его использовать.

### Strengths
- **`test_sequence` без `idempotence`/`side_effect`** — правильное решение (RESEARCH Pitfall 3): повторный converge вернул бы профиль v1.0 и сорвал замеры. Подтверждено: `extensions/molecule/node-vm/molecule.yml:40-50` включает оба этих этапа, а спайк их опускает.
- **`import_playbook: ../node-vm/prepare.yml`** — путь корректен: `extensions/molecule/spike-v11/prepare.yml` → `../node-vm/prepare.yml` резолвится в `extensions/molecule/node-vm/prepare.yml`. `node-vm` не модифицируется (D-01).
- **c1-first dispatch rule** в `verify.yml` (`xvpn_spike_parts_ordered`) — гарантирует, что части, читающие `c1.json`, всегда получают его из того же рана.
- **Inputs через `env:`**, никогда inline `${{ inputs.* }}` в `run:` — правильная защита от инъекций (T-06-01).
- **`concurrency.group: ${{ github.workflow }}-${{ github.run_id }}`** с `cancel-in-progress: false` — параллельные диспатчи из планов одной волны не отменяют друг друга.
- **Stand constants** (`xvpn_spike_profile_name`, `xvpn_spike_panel_secrets_file`, `xvpn_spike_panel_admin_username`) — верифицированы against source: `roles/panel/defaults/main.yml:61-62` дают `/var/lib/xvpn/rw-panel/secrets/panel-secrets.yml`, `roles/panel/defaults/main.yml:49` даёт `rwoperator`, `roles/node/defaults/main.yml:20` + `vars/main.yml:4` дают `node` для inventory_hostname `node`.
- **Guard mutation** на `git diff --quiet acfe378 HEAD -- roles plugins playbooks extensions/molecule/node-vm` — предотвращает незаметную правку v1.0.

### Concerns
- **MEDIUM: `syntax` в `test_sequence`.** План включает `syntax` между `destroy` и `create`. Это безвредно, но `syntax` проверяет синтаксис playbook'ов без подключения к хостам; для spike-сценария с `import_playbook: ../node-vm/prepare.yml` это может выявить проблемы с путями раньше, чем create. Это скорее плюс, но если `prepare.yml` node-vm использует переменные, определённые только в `vars/node-vm.yml` (который spike не загружает на этапе syntax), syntax-check может упасть. План 01 указывает, что converge.yml spike загружает `vars/spike.yml`, но syntax-check Molecule может не знать об этом.
- **LOW: `panel_memory` input default 6144.** Workflow `molecule-node-vm.yml:33` использует 4096. Spike увеличивает до 6144 для Samba + 1000 клиентов. Memory budget step проверяет floor 3072, но не проверяет, что Panel-VM с 6144 + node-VM с 2048 + 1024 overhead = 9216 MiB не превышает доступную память раннера (16 GiB = 16384 MiB). Это проходит, но с запасом ~7 GiB для runner OS + libvirt. Достаточно.
- **LOW: `xvpn_spike_panel.py` tracer subset.** План описывает только `call` и `create-users`. Plan 02 добавит `login`, `get-profile`, `patch-profile`. Если plan 01 будет перезапущен после plan 02 (например, для отладки harness), helper уже будет полным — это не проблема, но стоит зафиксировать, что tracer subset — это минимальный интерфейс, а не окончательный.

### Suggestions
- Добавить в `vars/spike.yml` явный комментарий о том, что `syntax` в test_sequence может потребовать `vars/spike.yml` в `ansible.cfg` или в Molecule `provisioner.inventory`. Проверить, что `molecule.yml` spike передаёт `ansible.args` с нужными extra-vars для syntax-check.
- Рассмотреть `retention-days: 14` (вместо 30) для results artifact — 30 дней для ephemeral spike-данных избыточно.

### Risk Assessment
**LOW.** Трассер — минимальный риск, всё строится на проверенных паттернах node-vm.

---

## 06-02

### Summary
Завершение Panel helper'а, unit-тесты обоих хелперов, и последствия DSGN-01 (пересоздание username, rename). План логично продолжает 06-01, не трогая assert'ы c1.

### Strengths
- **`--password-file` и `--token-file`** — секреты входят в helper только через файловые дескрипторы, никогда через argv или env. Подтверждено: `plugins/module_utils/remnawave.py:60-140` использует тот же паттерн (loopback guard, headers).
- **429 retry с bounded backoff** и **`--max-total-seconds`** budget — защита от бесконечного цикла при троттлинге Panel. Это критично для plan 11 (1000 пользователей).
- **`allowlist(record, keys)`** — unit-тест с посаженым `vlessUuid`/`token` гарантирует, что секреты не попадают в JSON.
- **Login `--username`** — plan правильно использует `xvpn_spike_panel_admin_username` из `vars/spike.yml` (default `rwoperator`), а не хардкодит. Это соответствует `roles/panel/defaults/main.yml:49`.
- **`tests/unit/test_spike_panel.py`** использует `importlib.util` для загрузки helper'а из `extensions/molecule/shared/files/` — тот же паттерн, что `tests/unit/test_node_lan.py:7-11` (VERIFIED).
- **FakePanel** (`tests/unit/fake_panel.py`) уже использует `ThreadingHTTPServer` на `127.0.0.1:0` — plan 02 правильно ссылается на этот паттерн.

### Concerns
- **MEDIUM: `login` требует `X-Remnawave-Client-Type: browser`?** Проверка: `roles/panel/tasks/bootstrap.yml:76-92` показывает, что `POST /api/auth/login` использует только `X-Forwarded-For` и `X-Forwarded-Proto`, без `Client-Type: browser`. Этот заголовок нужен только для `/api/tokens` (bootstrap.yml:127). План 02 правильно разделяет: `login` без `--header-browser`, `call --header-browser` для `/api/tokens/scopes`. Однако в RESEARCH C10 item "Создание и просмотр токенов... только admin JWT" и "Forbidden via API-key, admin JWT only" — plan 02 должен гарантировать, что `login` НЕ добавляет `Client-Type: browser`, иначе поведение может разойтись с реальным bootstrap. **План корректен**: `login` — отдельный subcommand без `--header-browser`.
- **MEDIUM: `create-users` с `--timing-out` и `budget_exhausted`.** План описывает `--max-total-seconds` (default 1500). Если budget исчерпан на 500-м пользователе из 1000, helper записывает 500 созданных и 500 failed. Plan 11 then hard-asserts `load_1000_created_all = (created == requested)`. Это правильно: truncated create не может пройти как зелёный. Но стоит проверить, что helper exits 0 даже при budget_exhausted (план говорит "exits 0"), иначе part.yml rescue запишет `status: failed` с `failed_task`, а не с осмысленными счётчиками.
- **LOW: `description` поля `PATCH /api/users`.** Plan упоминает `PATCH /api/users` с новым username для rename-теста, но RESEARCH C1 item 5 говорит "PATCH принимает `username` как селектор". Это значит, что PATCH с `{uuid: ..., username: "new"}` может не переименовать, а найти пользователя по старому username. План 02 правильно записывает результат как `measurements.rename_http_status` без assert — это не assumption, а design input.

### Suggestions
- Добавить в unit-тест `test_spike_panel.py` тест на `is_loopback("http://[::1]:3000")` — план упоминает это в behavior, но IPv6 loopback в `urlparse` может парситься иначе.
- Для `create-users` рассмотреть запись `first_error_status` и `first_error_body_snippet` (без секретов) в timing JSON — это ускорит диагностику, если Panel отказывает с неожиданным HTTP.

### Risk Assessment
**LOW.** Helper и тесты строятся на проверенных паттернах репо.

---

## 06-03

### Summary
`build_profile.yml` — сборка per-squad профиля в Ansible-тасках (D-05), и DNS-заглушка для rebinding. Это центральный артефакт, от которого зависят все последующие части (c3, c7, c7load, secondary).

### Strengths
- **Правила классифицируются по содержимому, не по индексу** — критически важно, потому что нода добавляет `REMNAWAVE_API` первым правилом (RESEARCH C3 item 6). Поиск dns-правила по `inboundTag: xvpn-dns`, own BLOCK по `outboundTag: BLOCK` + `ip == own CIDRs` — корректно.
- **Фиксированный порядок правил**: kept → before-dns extras → xvpn-dns → own BLOCK → after-own-block extras → squad rules → blocked BLOCK. Это расширяет порядок v1.0 (VERIFIED: `config-profile.json.j2:88-98`) и сохраняет D-04 deviation (dns перед own BLOCK).
- **`dns.disableCache: true`** только когда запрошено — правильно: продуктовый профиль кэш не выключает, но спайк должен доказать rebinding без кэша.
- **`xvpn:noone` sentinel** — невалидный username (`:` вне `^[a-zA-Z0-9_-]+$`), не числовой id. SUMMARY C1 подтверждает выбор.
- **Smoke playbook на localhost** — проверяет сборку профиля без VM, экономит CI-бюджет.
- **`shuffle` мутация** с детерминированным seed и ротацией при совпадении — гарантирует, что перестановка действительно изменит порядок.
- **Guard mutation**: `ls extensions/molecule/shared/files/ | grep -c 'xvpn_spike_profile'` [EXPECT==0] — предотвращает создание Python-профильщика (D-05).
- **DNS stub `--cycle`** считает только A-запросы, AAAA не сдвигает счётчик — правильно (RESEARCH Pitfall 5).

### Concerns
- **HIGH: `build_profile.yml` и `no_log: true` на каждом таске с конфигом.** Конфиг содержит `privateKey` и `shortIds` Reality (VERIFIED: `config-profile.json.j2` — эти ключи генерируются модулем и сохраняются в профиле). Если `set_fact` с конфигом попадёт в ansible log без `no_log`, ключи утекут в CI-журнал. План правильно требует `no_log: true`, но стоит добавить явный acceptance check: `grep -c 'no_log: true' extensions/molecule/spike-v11/tasks/build_profile.yml >= N`.
- **MEDIUM: `xvpn_spike_bp_synthetic_prefix` для username form.** Когда ключ — `username`, синтетические записи получают префикс `spks` → `spks10000001`. Но `username` имеет ограничение 3-36 символов (`^[a-zA-Z0-9_-]+$`, RESEARCH C10). `spks10000001` = 12 символов — проходит. Для 20000: `spks10020000` = 12 символов — тоже проходит. Но для 5000 записей в c7load + 1000 реальных = 6000, все с префиксом `spks` — уникальность гарантирована числовым суффиксом.
- **MEDIUM: `tempfile` в smoke playbook.** `build_profile_smoke.yml` пишет в `tempfile` directory. Если тест падает, tempfile не удаляется. Это не критично для localhost-теста, но стоит добавить `always` block с cleanup.
- **LOW: `xvpn_spike_bp_config` как fact.** Конфиг — большой dict (особенно при 20000 synthetic). `set_fact` хранит его в памяти Ansible до конца play. Для 20000 записей в `user` массиве это может быть ~200 KB JSON. Не проблема для Ansible, но стоит учитывать при параллельных частях.

### Suggestions
- Добавить acceptance check: `grep -c 'no_log: true' extensions/molecule/spike-v11/tasks/build_profile.yml` [EXPECT >= 3] (set_fact с конфигом, copy файла, как минимум).
- В smoke playbook добавить `block/always` с удалением tempfile.

### Risk Assessment
**LOW-MEDIUM.** Риск утечки Reality ключей через ansible log — контролируемый через `no_log`, но требует явного acceptance check.

---

## 06-04

### Summary
Полная матрица C3 (33 ячейки: 3 роли × 11 targets), rebinding, sentinel, мутация `user: []`, key control, ruleTag round-trip, C9 отдельным шагом. Самый объёмный и критичный план фазы.

### Strengths
- **33 ячейки матрицы полностью перечислены с полярностью** — 7 позитивов, 26 негативов. Это исключает неоднозначность при реализации.
- **`ip-own-node`** (10.77.0.1:22) — критический тест: адрес внутри `10.77.0.0/24` (DIRECT-lan-a allows), но own BLOCK должен остановить. Это проверяет взаимодействие routing rules и freedom finalRules.
- **C9 как отдельный шаг** с профилем, где C9-проба стоит ПЕРЕД dns-правилом. Если Xray DNS-запросы несут user, C9-правило заблокирует DNS, и стаб-лог не покажет A-запрос для `c9probe`. Элегантно.
- **Мутация `empty-user:lan-a`** как контроль чувствительности: если `user: []` fail-open не работает, матрица слепа.
- **Key control**: правило с ДРУГОЙ формой ключа (username, когда ключ = id, и наоборот) не должно матчиться. Это доказывает, что подтверждённая форма ключа — необходима.
- **Access-log evidence**: позитивы проверяются не только по curl rc, но и по строке лога `>> DIRECT-lan-a` + `email: {key}`.
- **D-05 соблюдён**: профиль собирается через `include_tasks: build_profile.yml`, не через Python.
- **Gate rule**: если негатив прошёл — сначала исключается harness, потом stop. Это предотвращает ложные остановки.

### Concerns
- **HIGH: `delegate_to: "{{ groups['remnawave_nodes'][0] }}"` в `fixtures_node.yml`.** Это работает, только если verify play на Panel VM имеет доступ к node VM через Ansible inventory. В node-vm `molecule.yml` определяет группы `remnawave_panel` и `remnawave_nodes`. Verify play 2 runs on `hosts: remnawave_panel`, но `delegate_to` к `remnawave_nodes` должен работать, потому что Molecule inventory содержит оба хоста. Подтверждено: `extensions/molecule/shared/verify_client.yml` использует аналогичный паттерн (Panel host reads node facts через hostvars).
- **HIGH: `podman exec remnanode tail -n 400 /var/log/xray/current`** — RESEARCH говорит, что s6-log может иметь TAI64N-префикс (`@4000...`). `xvpn_spike_accesslog.py` должен его стрипать. План 01 описывает парсер, но acceptance criteria не проверяет, что парсер обрабатывает TAI64N. Если формат отличается от ожидаемого, c1 и c3 молча не найдут строк.
- **MEDIUM: 33 curl-вызова через SOCKS** — каждый с `--max-time 10`, `retries: 3, delay: 5`. В худшем случае (все негативы таймаутят): 33 × 3 × 10 = 990 секунд = 16.5 минут. Это значительная часть 150-минутного бюджета.
- **MEDIUM: `rebind-own.corp.test` → 10.77.0.2, 10.77.0.1 на порту 22.** План использует `--http0.9` для проверки sshd banner. Но `10.77.0.1` — адрес ноды в netns (xvlan0). SSHD слушает на всех адресах ноды. Если правило маршрутизации пропустит пакет к 10.77.0.1, curl получит SSH-banner. Но `--http0.9` на порту 22 получит `SSH-2.0-...` как body. Негатив требует `SSH-` absent. Это корректно, но стоит проверить, что `--http0.9` не интерпретирует SSH-banner как HTTP-ответ.
- **LOW: `xvpn_negative_case:` comments.** План требует >= 11 таких комментариев. Это правильно для индексации, но ansible-lint может жаловаться на комментарии, если они не в ожидаемом формате.

### Suggestions
- Добавить в acceptance criteria: `grep -c 'no_log: true' extensions/molecule/spike-v11/tasks/c3.yml` [EXPECT >= 3] (user creation, token read, profile operations).
- Для 33 curl-вызовов рассмотреть параллелизацию: разбить на 3 loop'а (member-a, member-b, nonmember) и выполнить внутри каждой роли параллельно (Ansible `async`/`poll` или просто последовательно, но с меньшим `--max-time` для негативов — 5 секунд достаточно, т.к. BLOCK должен быть мгновенным).
- Добавить явный acceptance check для TAI64N в `xvpn_spike_accesslog.py`: `grep -c 'TAI64N\|@4000' extensions/molecule/shared/files/xvpn_spike_accesslog.py` [EXPECT >= 1].

### Risk Assessment
**MEDIUM.** Матрица покрывает все известные атаки, но объём (33 кейса × 3 роли) и зависимость от корректного парсинга s6-log создают риск harness-багов.

---

## 06-05

### Summary
Рестарт Xray: семантика (identical → no restart, user-only → restart), node-clock timing, tear meter, permutation.

### Strengths
- **Clock rule**: два часа (Panel VM и node) никогда не вычитаются друг из друга. Restart timing — только по node clock, tear — только по Panel VM clock. Это исключает проблему расхождения часов.
- **`--wait-drop`** в `port-ready` — измеряет не просто "первый успешный connect после PATCH", а "порт упал, потом поднялся". Это доказывает, что Xray действительно перезапустился.
- **Node log line timestamp** (`podman logs --timestamps`) как `t_restart_logged` — независимое свидетельство рестарта.
- **Permutation**: `shuffle:lan-b` с проверкой `permutation_order_differs` — если порядок не изменился, задача падает (harness check). Это предотвращает ложно-зелёный результат.
- **`xvpn_spike_stream.py`** переиспользуется plan 11 (sweep mode) — правильный паттерн.

### Concerns
- **HIGH: `podman logs --timestamps --since {t_node_before}`** — `t_node_before` это epoch seconds от `date +%s.%N` на node. `podman logs --since` принимает RFC3339 или Go duration format, НЕ raw epoch. Если план передаёт raw epoch, `--since` может интерпретировать его неверно или упасть. **Это требует явного преобразования** epoch → RFC3339 на node VM (например, `date -u -d "@${t_node_before}" "+%Y-%m-%dT%H:%M:%S.%NZ"`) перед передачей в `--since`.
- **MEDIUM: `t_restart_logged` из `podman logs --timestamps`.** Формат timestamp в `--timestamps` — RFC3339 nano. Парсер должен извлечь epoch seconds. Если `podman logs` выдаёт `2026-12-07T12:34:56.789012345Z`, парсер должен это конвертировать. Plan не описывает формат явно.
- **MEDIUM: Tear meter через SOCKS5 + Vision.** Измеритель открывает SOCKS5 CONNECT через клиентский Xray (VLESS Reality Vision). Когда Xray на ноде рестартует, VLESS-соединение рвётся. Измеритель должен отличить "соединение рвалось из-за рестарта" от "соединение рвалось из-за сетевой проблемы". План использует `t_last_byte` (последние данные до разрыва) и `t_first_ok_after` (первые данные после переподключения). Это корректно, но если переподключение занимает > 60 секунд (duration meter), измеритель не увидит `t_first_ok_after`.
- **LOW: Stream server на порту 18100.** План добавляет `xvpn-molecule-spike-stream.service` в `fixtures_node.yml`. Порт 18100 в netns `xvpn-lan` не конфликтует с 18090 (HTTP) и 53 (DNS). Корректно.

### Suggestions
- **Критично:** добавить явное преобразование epoch → RFC3339 для `podman logs --since`. Например:
  ```yaml
  - name: Convert epoch to RFC3339
    ansible.builtin.command:
      argv: [date, -u, "-d", "@{{ t_node_before | int }}", "+%Y-%m-%dT%H:%M:%SZ"]
    register: xvpn_c7_since_ts
  ```
- Добавить acceptance check: `grep -c 'since' extensions/molecule/spike-v11/tasks/c7.yml` [EXPECT >= 1] и `grep -cE 'date.*-d.*@|rfc3339|iso-8601' extensions/molecule/spike-v11/tasks/c7.yml` [EXPECT >= 1].

### Risk Assessment
**MEDIUM.** Концептуально план корректен, но `podman logs --since` с raw epoch — потенциальный harness bug, который может обнулить все restart timing'и.

---

## 06-06

### Summary
Disable vs live session: два варианта (без NET_ADMIN и с NET_ADMIN drop-in).

### Strengths
- **Drop-in `90-spike-net-admin.conf`** только на ephemeral VM, удаляется в `always` block. Product template `remnanode.container.j2` не модифицируется. Guard mutation: `grep -c 'AddCapability' roles/node/templates/remnanode.container.j2` [EXPECT==0].
- **`spkd1` dedicated user** с собственным client role — каждый disable-тест начинается с доказанного позитива.
- **Re-enable с bounded wait** (`retries: 24, delay: 5`) — если re-enable не работает, это harness stop, а не результат.
- **D-17**: stop items (disable не рвёт сессии) не останавливают план — замеры добегают, решение в plan 10.

### Concerns
- **MEDIUM: NET_ADMIN в rootless `Network=host`.** RESEARCH A2 предполагает, что `SOCK_DESTROY` через netlink в host-netns не пройдёт даже с `AddCapability=NET_ADMIN`, потому что rootless user namespace не имеет прав на host-netns. Если это так, оба варианта дадут одинаковый результат (сессия живёт), и NET_ADMIN-вариант будет бесполезен. План корректно записывает оба результата как measurements, не как asserts — это правильно.
- **MEDIUM: 90-секундный meter duration.** Если disable не рвёт сессию, meter работает 90 секунд. За это время Xray на ноде может переподключиться (keepalive, reconnect). План должен различить "сессия жива 90 секунд" и "сессия переподключилась через 30 секунд".
- **LOW: `spkd1_positive_after_enable_{no_cap,net_admin}`** — если re-enable не работает после NET_ADMIN variant, plan останавливается (harness stop). Но NET_ADMIN variant может повлиять на node state (перезапуск remnanode с новой capability). Plan описывает daemon-reload + restart, но не описывает wait для node re-connect в Panel. Это может привести к ложному `spkd1_positive_after_enable_net_admin: false`.

### Suggestions
- Добавить явный wait для node re-connect после NET_ADMIN restart (аналогично c3 step: wait until node is connected).
- Для meter рассмотреть запись `reconnects_during_measurement` (число переподключений за 90 секунд) — это даст больше информации о поведении disable.

### Risk Assessment
**LOW-MEDIUM.** План хорошо структурирован, но NET_ADMIN-вариант может не дать дополнительной информации из-за ограничений rootless.

---

## 06-07

### Summary
Scope'ы токена (C10), scoped-token replay с негативами, description/tag checks.

### Strengths
- **Scope strings как hard asserts** — если строка отсутствует в каталоге, это не автоматический фолбэк, а checkpoint:decision. Это правильно: SUMMARY C10 не описывает预-agreed fallback.
- **`c10-scopes.json`** — non-secret extract (resource/scope strings only), коммитится в evidence. Это позволяет проверить scope'ы без доступа к Panel.
- **Scoped replay** покрывает ВСЕ вызовы синхронизации: create, update, by-username, list, disable, enable, delete, internal-squads list, config-profiles list/get/update. Негативы: `/api/nodes` и `/api/tokens` → 403.
- **`system_metadata_status`** recorded, not asserted — правильно (RESEARCH Open Question 2).
- **Description 2000 chars** — recorded, not asserted. Фолбэк (expiry в tag/expireAt) описан в SUMMARY.
- **`no_log: true`** на >= 4 задачах (admin password read, admin JWT, sync token, profile operations).

### Concerns
- **MEDIUM: `call POST /api/tokens`** требует admin JWT + `X-Remnawave-Client-Type: browser` (VERIFIED: `bootstrap.yml:127`). План 07 Task 1 step 3 правильно использует `--header-browser` для создания токена. Но `call --header-browser` добавляет заголовок ко ВСЕМ вызовам в этом subcommand. Если scoped-token replay (step 4) тоже использует `--header-browser`, это может дать ложный результат: реальный sync-сервис не будет посылать `Client-Type: browser`. **План корректен**: step 4 использует `--status-only` без `--header-browser`, только `--token-file`.
- **MEDIUM: `GET /api/users` list vs stream.** RESEARCH C10 упоминает "GET /api/users (list or stream form actually exposed in 3.4.11)". `SUMMARY.md` говорит `GET /api/users/stream?tag=AD_SYNC&size=1000&cursor=...` (keyset). Plan 07 step 4 должен проверить, какой именно эндпоинт доступен: `/api/users` (offset-based paging) или `/api/users/stream` (keyset). Это влияет на фазу 8.
- **LOW: `tag: AD_SYNC`** — RESEARCH C11 говорит "Tag `AD_SYNC` (within 16 chars, matches STACK)". VERIFIED: `create-user.command.ts` `tag` matches `^[A-Z0-9_]+$`, ≤ 16 символов. `AD_SYNC` = 7 символов, все uppercase + underscore. Корректно.

### Suggestions
- Добавить в step 4 явный вызов `GET /api/users/stream` (не только `GET /api/users`), чтобы определить, какой эндпоинт доступен для фазы 8.
- Записать `measurements.users_list_endpoint` и `measurements.users_stream_endpoint` (HTTP status каждого) для фазы 8.

### Risk Assessment
**LOW.** План строг и хорошо ограничен.

---

## 06-08

### Summary
Samba AD DC: Containerfile, rootless provision, LDAPS, фильтры 1941/803, paging.

### Strengths
- **D-16 строго соблюдён**: rootless под `spk-samba`, без capabilities, `posix:eadb` workaround. Нет автоматического фолбэка на root/SYS_ADMIN. Comment-filtered grep gate: `grep -v '^[[:space:]]*#' samba.yml | grep -cE 'cap-add|SYS_ADMIN'` [EXPECT==0].
- **`spk-samba`** — dedicated unprivileged user с subuid/subgid. `loginctl enable-linger` для persistence. Все podman-команды через `become_user: spk-samba` + `XDG_RUNTIME_DIR`.
- **Host ports 10636/10389** (above 1024) — rootless publish не зависит от sysctl unprivileged ports.
- **Pinned Samba version**: `samba=2:4.22.11+dfsg-0+deb13u1` из Debian trixie. Fallback на `snapshot.debian.org` если версия ушла.
- **python3-ldap absent** → part fails BEFORE any container work, checkpoint:decision. Нет автоматической установки из EPEL/PyPI.
- **Bug 15515 control**: OU с ограничивающим ACL, результат записывается, не assert'ится.
- **Containerfile** переиспользуется фазой 9 (D-14).

### Concerns
- **HIGH: `posix:eadb` и `samba-tool domain provision`.** RESEARCH упоминает, что `posix:eadb` — "не рекомендуется" (Samba wiki). `samba-tool domain provision` может всё равно попытаться записать `security.NTACL` до того, как `posix:eadb` вступит в силу (если `--option` передаётся после provision, а не до). **План описывает `--option` lines в `samba-tool domain provision`**, что должно сработать, но это не проверено на живой системе. Если provision падает — checkpoint:decision. Это правильный подход.
- **MEDIUM: `apt-get install samba=2:4.22.11+dfsg-0+deb13u1`** — если Debian trixie обновит Samba до 4.22.12+, пин сломается. План описывает fallback на `snapshot.debian.org`, но не описывает, как узнать дату snapshot. Это может потребовать ручной интервенции при сборке образа.
- **MEDIUM: `podman build` под rootless `spk-samba`.** Rootless podman build может не работать, если `spk-samba` не имеет доступа к `/var/tmp` или другим build-зависимостям. План описывает `copy extensions/molecule/shared/samba-ad/ into spk-samba's home`, но build context и build cache могут потребовать дополнительных прав.
- **LOW: `1200 users` bulk add** через `ldapadd`/`add_s`. План предполагает, что пакетный add быстрее `samba-tool user create`. Это верно, но `add_s` с 1200 записями может упереться в `max log size` или `ldb` cache.

### Suggestions
- В Containerfile добавить комментарий с датой сборки и фактической версией Samba (записывается в `samba_version` measurement).
- Для `podman build` под rootless рассмотреть `TMPDIR=/var/lib/xvpn-spike/tmp` (создать в home spk-samba), чтобы избежать проблем с `/tmp`.

### Risk Assessment
**MEDIUM.** Samba rootless provision — главный риск фазы. План правильно обрабатывает его через checkpoint:decision.

---

## 06-09

### Summary
Полный прогон всех частей и `06-FINDINGS.md`.

### Strengths
- **Один authoritative full run** на финальном коммите — все части в одном JSON-наборе.
- **D-03**: измерения интерпретируются в FINDINGS, не в asserts.
- **D-07 automatic fallbacks** применяются в FINDINGS явно (key = username → PITFALLS 6/14 mandatory).
- **Dangling-path gate**: каждый `evidence/...json` в FINDINGS проверяется на существование.
- **Fixture deviations** записываются отдельно (Samba runtime, NET_ADMIN drop-in, python-ldap).
- **UNVERIFIED** для DNS-cache rebinding (продуктовый профиль не тестировал rebinding с кэшем).

### Concerns
- **MEDIUM: Split runs.** Если полный ран не укладывается в 150 минут, план описывает документированный split (например, `parts=c1,c3,c7,secondary`, `parts=c1,c7load`, `parts=c10,samba`). Но `run.json` становится массивом, и FINDINGS должен цитировать каждый ран. Это усложняет verification.
- **MEDIUM: `samba-stop` в FINDINGS.** Если Samba rootless provision провалилась и пользователь выбрал `samba-stop`, FINDINGS должен записать "DSGN-04 Samba half not confirmed" и success criterion 4 (Samba) — open. Это правильно, но означает, что фаза 6 не полностью закрывает DSGN-04.
- **LOW: FINDINGS "at least 8 evidence citations".** Verification gate проверяет `grep -c 'evidence/' "$F"` >= 8. Это минимум; реальный FINDINGS будет иметь 20+ ссылок.

### Suggestions
- Для split runs добавить в `run.json` поле `parts_run: ["c1,c3,c7,secondary", "c1,c7load", "c10,samba"]`, чтобы FINDINGS мог автоматически определить, какие части из какого рана.

### Risk Assessment
**LOW.** План — документирование результатов, не код.

---

## 06-10

### Summary
Решения пользователя по stop items и правки planning-документов.

### Strengths
- **Scoped Edit tool** (не Write) — предотвращает уничтожение непредназначенных секций.
- **BASE SHA** от `git log -1 --format=%H --grep='^docs(06-09)'` — acceptance criteria проверяет diff против этой базы.
- **Deferred Ideas guard**: `grep -qiE 'RoutingService|AddRule|RemoveRule|LogDriver'` в diff — предотвращает протаскивание отложенных идей в требования.
- **STATE.md `[Phase 06]:` entries** >= 5 — ключевые решения фиксируются.

### Concerns
- **MEDIUM: `versions-phase7-variable`** — если пользователь выберет этот вариант, план 10 должен добавить требование в Phase 7暴露 `panel_version_check` как переменную. Это изменение scope Phase 7, которое может повлиять на её планы.
- **MEDIUM: `samba-retry-elevated`** — если пользователь выберет root-podman, нужен gap-closure plan перед повтором samba. Это добавляет план(ы) в фазу 6, что увеличивает бюджет.
- **LOW: `git pull --rebase origin main`** перед push — правильно, но если другой план (04, 08) запушил параллельно, rebase может потребовать разрешения конфликтов в FINDINGS.

### Suggestions
- Добавить в Task 2 явный шаг: после edits, `git diff --stat "$BASE"` для быстрой проверки объёма изменений.

### Risk Assessment
**LOW.** План — правки Markdown, не код.

---

## 06-11

### Summary
Нагрузка: 1000 реальных пользователей (create → PATCH → sweep), 5k/20k synthetic.

### Strengths
- **`load_1000_created_all`** — hard assert на `created == requested AND failed == 0 AND user-file length == requested`. Truncated create не может пройти.
- **Sweep через `xvpn_spike_stream.py sweep`** — 1000 портов с `--concurrency 32`, `--timeout 10`. Каждый порт = один SOCKS CONNECT + HTTP GET. Это доказывает, что каждый пользователь прошёл всю цепочку Panel → node → Xray → LAN.
- **`sweep_ok == xvpn_spike_load_users`** (requested, не created) — если created < requested, sweep не может дать зелёный результат.
- **Last-user wait** (`until/retries: 60, delay: 5`) — bounded wait для gRPC propagation (RESEARCH Pitfall 10).
- **Synthetic 5k/20k** — не создают реальных пользователей, только `user`-списки в профиле. Измеряется body size и restart time.

### Concerns
- **HIGH: 1000 client Xray roles на Panel VM.** Каждый role = один SOCKS inbound + один VLESS outbound. Клиентский Xray с 1000 inbounds и 1000 outbounds — это ~2000 файловых дескрипторов только на listen + outbound connections. Плюс 1000 одновременных SOCKS CONNECT через sweep. Panel VM с 6144 MiB может не справиться: каждый VLESS-контекст занимает память, и 1000 одновременных соединений через один Xray-процесс — это нетривиальная нагрузка. **Стоит рассмотреть batch sweep** (например, 100 портов за раз, 10 батчей).
- **HIGH: Port range 20000-20999.** Эти порты на Panel VM используются для SOCKS inbounds клиентского Xray. `wait_for` на 1000 портах может занять значительное время. Альтернатива: `ss -ltn | grep -c '127.0.0.1:2'` для быстрой проверки.
- **MEDIUM: `create-users --count 1000`** с `--max-total-seconds 1500`. Если Panel отвечает за 100 мс на пользователя, 1000 созданий = 100 секунд. С 429 retry (backoff 1, 2, 4, 8, 16, 30 секунд) — один 429 на каждого пользователя добавит ~60 секунд. 10 пользователей с 429 = 600 секунд. Это вписывается в 1500, но barely.
- **MEDIUM: `after_synthetic_{n}_member_a_ok`** — после synthetic 5k/20k PATCH, member A должен снова достичь LAN. Это доказывает, что Xray применил правила после рестарта. Но если рестарт занимает > 30 секунд (timeout wait), member A может не успеть переподключиться.

### Suggestions
- **Критично:** рассмотреть batch sweep (100-200 портов за раз) вместо 1000 одновременных. Это снизит нагрузку на клиентский Xray и Panel VM.
- Для wait последнего пользователя: `failed_when: false` правильно, но стоит записать `last_user_connected: false` и `t_all_connected_seconds: null` в JSON, чтобы FINDINGS мог интерпретировать результат.
- Добавить acceptance check: `grep -c 'load_1000_created_all' extensions/molecule/spike-v11/tasks/c7load.yml` [EXPECT >= 3] (recorded, used in all_connected, asserted).

### Risk Assessment
**MEDIUM-HIGH.** 1000 одновременных клиентских ролей — главный ресурсный риск. Batch sweep может потребоваться.

---

## Cross-Plan Analysis

### Dependency Chain
```
Wave 1: 01 (tracer)
Wave 2: 02 (helper) → 03 (profile builder) → 08 (Samba)
Wave 3: 04 (C3 matrix, depends on 02+03) → 07 (C10 scopes)
Wave 4: 05 (C7 restart, depends on 04)
Wave 5: 06 (secondary, depends on 05) → 11 (C7 load, depends on 05)
Wave 6: 09 (full run + FINDINGS, depends on all)
Wave 7: 10 (decisions + doc edits, depends on 09)
```

Цепь корректна. Волновые зависимости обеспечивают, что каждый план получает готовые артефакты от предыдущих.

### Common Patterns (Consistency Check)
- **Record-then-assert**: все части следуют контракту `part.yml` — `set_fact` → `assert`. ✓
- **Key from c1.json**: все части, строящие `user`-списки (c3, c7, c7load, secondary), читают `measurements.email_key` из c1.json того же рана. ✓
- **D-05**: профиль собирается в `build_profile.yml` (Ansible tasks), не в Python. ✓ (Guard mutation в 06-03.)
- **D-16**: Samba rootless, нет автоматического фолбэка. ✓ (Comment-filtered grep в 06-08.)
- **no_log**: все задачи с секретами помечены. ✓
- **Evidence grep gates**: каждый план с evidence проверяет `grep -rEc 'vlessUuid|accessToken|Bearer '` = 0. ✓

### Gaps
1. **`podman logs --since` format** (06-05): raw epoch vs RFC3339 — потенциальный harness bug.
2. **1000 client roles** (06-11): resource pressure на Panel VM — может потребоваться batch sweep.
3. **`GET /api/users` vs `/api/users/stream`** (06-07): план не определяет, какой эндпоинт доступен.
4. **DNS cache rebinding** (06-04/06-09): не тестирован с продуктовым `disableCache: false`. FINDINGS помечает как UNVERIFIED.

### Security Posture
- SELinux enforcing не ослабляется (D-01). ✓
- Нет `--privileged`, `setenforce 0`, `SecurityLabelDisable` на продуктовых юнитах. ✓
- Фикстурные пароли помечены `# xvpn-test-fixture: non-secret`. ✓
- gitleaks сканирует `.planning/` (gate.yml). ✓
- NET_ADMIN drop-in только на ephemeral VM, удаляется в `always`. ✓
- Reality ключи под `no_log: true` в build_profile.yml. ✓

---

## Summary Table

| Plan | Risk | Key Concern | Verdict |
|------|------|-------------|---------|
| 06-01 | LOW | syntax-check с import_playbook | ✓ Ready |
| 06-02 | LOW | IPv6 loopback в is_loopback | ✓ Ready |
| 06-03 | LOW-MEDIUM | no_log на build_profile tasks | ✓ Ready (add acceptance check) |
| 06-04 | MEDIUM | 33 curl-вызова, s6-log парсинг | ✓ Ready |
| 06-05 | **MEDIUM** | **`podman logs --since` epoch format** | ⚠ Fix required |
| 06-06 | LOW-MEDIUM | NET_ADMIN в rootless может не работать | ✓ Ready |
| 06-07 | LOW | `/api/users` vs `/api/users/stream` | ✓ Ready (add stream check) |
| 06-08 | MEDIUM | Samba rootless provision untested | ✓ Ready (checkpoint handles it) |
| 06-09 | LOW | Split runs complexity | ✓ Ready |
| 06-10 | LOW | Scoped edits | ✓ Ready |
| 06-11 | **MEDIUM-HIGH** | **1000 client roles resource pressure** | ⚠ Consider batch sweep |

**Overall risk: MEDIUM.** Планы исключительно хорошо проработаны. Два конкретных риска требуют внимания до исполнения: формат `podman logs --since` (06-05) и ресурсная нагрузка 1000 клиентов (06-11).


---

## Consensus Summary

Оба ревьюера работали с доступом к репозиторию и цитируют `file:line`. Общая оценка у обоих — **MEDIUM**: планы высокого качества, политика гейтов D-07/D-16/D-17 проведена механически (checkpoint-задачи, guard-грепы, контракт «record → assert»), секреты и evidence под контролем. Блокирующих находок ни у кого нет. Утверждения ревьюеров, которые оркестратор перепроверил по коду, помечены ниже.

### Agreed Strengths
- Единый контракт частей «сначала записать, жёсткие assert последними»: красный исход всегда остаётся данными в JSON (оба).
- Ключ клиента из `c1.json` того же рана во всех частях, строящих `user`-списки, плюс обязательный `c1` в `verify.yml` (оба).
- 06-11: защита от «зелёного на усечённой выборке» — `created == requested`, `failed == 0`, `sweep_ok == requested` (оба).
- Samba (06-08): rootless-первым, без автоэскалации, остановка на `checkpoint:decision` по D-16 (оба).
- Guard-мутации: `git diff --quiet acfe378 HEAD -- roles plugins …`, запрет `AddCapability` в `roles/` (оба).

### Agreed Concerns
1. **MEDIUM — 06-11: клиентский Xray на ~1001 SOCKS-инбаунд/VLESS-outbound на Panel-VM ни разно не прогонялся.** Риск по fd/памяти и по таймаутам sweep при 1000 параллельных Reality-рукопожатиях. Предложения: записывать RSS и число fd клиента в measurements; ограничить параллелизм/батчи sweep и описать повтор по упавшим портам; первый прогон — с `load_users=100` для калибровки (оба).
2. **MEDIUM — 06-08: rootless provision Samba (posix:eadb/xattr) не подтверждён на Samba 4.22 + podman 6 + SELinux enforcing.** Вероятен checkpoint и повторный ран; закладывать время. План это уже обрабатывает корректно (оба).
3. **MEDIUM — 06-07 / 06-09: зависимость от порядка частей в полном ране.** opencode: c10 после нагрузочных частей может застать рестарт ноды и записать ложный сбой; qwen: проверить, какой эндпоинт списка пользователей реально есть в 3.4.11 (`/api/users` vs `/api/users/stream`), это важно для фазы 8. Предложение: зафиксировать порядок частей в 06-09 (c10 раньше c7load) и записывать фактическую форму эндпоинта.

### Divergent Views
- **«Известное ограничение» серии 3.4 (opencode, MEDIUM, ПОДТВЕРЖДЕНО оркестратором).** `panel_version_check` — обычный аргумент модулей (`plugins/module_utils/remnawave.py:43`), а группа модулей уже настраивается через `module_defaults: group/xvpn.remnawave.remnawave` (`extensions/molecule/node-vm/side_effect.yml:296`). Spike-owned `converge.yml` может выставить `panel_version_check: false` без изменения ролей (D-05 не нарушается). Значит, ограничение в 06-01, «Fixture deviations» в 06-09 и опция (a) в 06-10 построены на неверной посылке — их стоит пересмотреть. qwen этого не заметил.
- **`podman logs --since <epoch>` (qwen, HIGH, ОПРОВЕРГНУТО).** qwen утверждает, что `--since` не принимает raw epoch. Документация podman-logs: `--since` принимает Unix timestamps, даты и Go durations. Остаётся законный вопрос qwen (MEDIUM): явно описать разбор RFC3339-меток из `--timestamps` в epoch.
- **Слабый машинный контроль полярности матрицы C3 (opencode, MEDIUM).** jq-гейт 06-04 требует `>= 11` булевых, а acceptance — 33 ячейки и ровно 7 позитивов; расстановка ожиданий машиной не проверяется. qwen считает 06-04 готовым, но отмечает риск harness-багов и время 33 негативов с ретраями (до ~16 мин).
- **Края метрик 06-05/06-06 (opencode MEDIUM, qwen MEDIUM).** Не специфицирован исход измерителя «рвалось и не восстановилось до конца `--duration`» (ключевой для D-10); в 06-06 нужно различать «сессия жила 90 с» и «сессия переподключилась».
- **TAI64N-префикс в s6-log (qwen, HIGH).** Парсер access-лога должен снимать префикс `@4000…`, а acceptance 06-01 этого не проверяет — иначе c1/c3 молча не найдут строк. opencode не поднимал. Дёшево закрыть unit-тестом парсера.
- **`no_log` в `build_profile.yml` (qwen, HIGH).** План требует `no_log`, qwen просит машинную проверку (grep-гейт). opencode отметил контур секретов как закрытый.
- **Пин `samba=2:4.22.11…` и snapshot.debian.org (оба, MEDIUM, по-разному).** opencode: зафиксировать один источник (snapshot), не смешивать с зеркалом; qwen: описать, как выбирается дата snapshot.
