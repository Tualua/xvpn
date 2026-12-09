# Phase 6: FINDINGS — фиксация дизайна LAN squad'ов и AD-синхронизации

**Дата:** 2026-12-09
**Авторитетный прогон:** https://github.com/Tualua/xvpn/actions/runs/48234518360 (workflow `molecule-spike-v11`, `parts=c1,c3,c10,c7,secondary,c7load,samba`, headSha `0983a5c`, backend 3.4.11, node 3.4.6, `stand.panel_version_check: true` во всех part JSON). Метаданные: `evidence/09-full/run.json`.
**Вспомогательный прогон:** https://github.com/Tualua/xvpn/actions/runs/48228992500 (headSha `d86e5f2`, те же входы). Помечен `superseded_by: 48234518360` по причине харнесса: побочные файлы `secondary` назывались `sec-meter-*.json` и не атрибутировались к части по имени файла (исправлено коммитом `0983a5c`, файлы переименованы в `secondary-meter-*.json`). Оставлены только семь part JSON этого прогона. Его model-level значения читаются наравне с авторитетными (см. C3 и C5: два расхождения между прогонами, оба записаны ниже).

Пути вида `evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/{part}.json` ниже сокращены до `{part}.json` в тексте, но каждая таблица доказательств даёт полный путь. Все пути относительно каталога фазы.

Формат раздела: исходное допущение, доказательство, вывод, решение, что меняется в фазах 7–9 (D-08).

## C1 — ключ клиента Xray, пересоздание и переименование

- **Исходное допущение:** Xray логирует в `email` клиента числовой `id` пользователя Panel или `username`; от этого зависит форма массивов `user` в правилах (research SUMMARY C1).
- **Доказательство:** run 48234518360, `evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/c1.json`: `measurements.email_key = "id"`, `access_lines_matched = 1`, `asserts.email_is_id = true`, `asserts.email_is_not_username = true`. Пересоздание: `asserts.recreated_username_new_id = true` (старый id 2, новый 3, `notes`). Переименование: `measurements.rename_http_status = 200`, но username после PATCH не изменился (`notes`). Те же значения в первом прогоне (`evidence/09-full/48228992500/spike-v11-results-48228992500-1/panel/c1.json`) и в планах 01/02 (`evidence/01-c1/run.json`, `evidence/02-c1/run.json`).
- **Вывод:** допущение подтверждено: ключ клиента — числовой `id` (строкой). `username` Xray не видит. Удалённый и пересозданный username получает новый id, поэтому правила со старым id его не захватывают. Переименование через PATCH `/api/users` невозможно.
- **Решение:** ключ `id`; решение `c1_decision:` не требовалось (в 06-01-SUMMARY.md строки нет, ветка `other` не сработала); `c1_recreate_decision:` не требовалось (`recreated_username_new_id: true`). Автоматический fallback D-07 «ключ = username» не применён.
- **Что меняется в фазах 7–9:** массивы `user` в правилах несут числовые id пользователей Panel; Phase 8 переименование пользователя AD выполняет как удаление и создание (новый id, новая ссылка подписки: ADS-05 это не затрагивает, т.к. возврат до срока идёт тем же пользователем Panel); у пользователей Panel 3.4.11 нет `uuid`, API-вызовы адресуются по числовому `id` (DELETE, enable/disable, PATCH по `id` или `username`).

## C3 — per-squad DIRECT, rebinding, управление ключом

- **Исходное допущение:** правило `user`+`ip` на отдельный `DIRECT-{squad}` с `finalRules` и `UseIP` пускает в LAN только членов squad'а, в том числе по доменному имени и при DNS rebinding (research SUMMARY C3, DSGN-02).
- **Доказательство:** `evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/c3.json`, `status: passed`, все 33 клетки матрицы: 7 положительных true, 26 отрицательных true; блокировки в логе ноды: 21 `routing`, 5 `dial` (`measurements.matrix_block`). `rebind_resolved_twice: true` (заглушка ответила на каждое rebind-имя не менее 4 раз, `measurements.dns_a_queries`: ab 4, own 4, pub-lan 6). `ip-own-node` заблокирован для всех трёх ролей. `dial_block_probe_signal: true` (строка freedom «target blocked by a finalrule», rc 28).
- **Cache-on (план 04):** профиль с shipped-блоком `dns` (кэш включён, TTL 30 с). Для rebind-ab / rebind-pub-lan / rebind-own: `cacheon_profile_matches_shipped: true`, `cacheon_rebind_ab_member_a: true`, `cacheon_rebind_own_member_a: true`, `cacheon_rebind_pub_lan_nonmember: true`; `measurements.cacheon.expired.{rebindc-ab, rebindc-own, rebindc-pub-lan}`: `stub_served_forbidden: true`, `block: routing`; `measurements.cacheon.cache_observed: true` (контекст, вердикт не определяет). Все три вердикта true: **подтверждено** — rebinding-негативы держатся и при включённом DNS-кэше продукта после истечения кэшированного ответа; `finalRules` покрывают окно кэша. Строка `c3_decision:` в 06-04-SUMMARY.md: «none (c3 part passed, no stop-point reached)».
  - `cacheon_rebind_ab_member_a: true` (expired: `block routing`, `stub_served_forbidden true`)
  - `cacheon_rebind_own_member_a: true` (то же)
  - `cacheon_rebind_pub_lan_nonmember: true` (то же)
- **C4 / sentinel:** `evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/c3.json`, `asserts.empty_user_fails_open: true`: правило с `user: []` пустило не-члена (PATCH ответил 200, `measurements.mutation_patch_http: 200`), то есть матрица видит fail-open; sentinel-squad `xvpn:noone` не пускает никого (клетки `*__sentinel` true).
- **C9:** `asserts.c9_user_rule_not_matched: true`: правило с `user` и `inboundTag xvpn-dns` перед DNS-правилом не перехватило собственные DNS-запросы Xray. DNS остаётся глобальным (ожидаемый fallback RESEARCH C9). `asserts.key_control_not_matched: true`: правило в форме username не совпало (подтверждает ключ `id`).
- **ruleTag и порядок правил:** `asserts.ruletag_roundtrip: true` (теги, массивы user и sentinel переживают PATCH и GET без изменений); `asserts.rule_order_live: true` (xvpn-dns, собственный BLOCK, key control, правила squad'ов, blocked BLOCK).
- **Расхождение между прогонами (флейк):** в первом прогоне (https://github.com/Tualua/xvpn/actions/runs/48228992500, `evidence/09-full/48228992500/spike-v11-results-48228992500-1/panel/c3.json`) `c3` упал на одной клетке `nonmember__rebind-pub-lan`: `matrix_block: none`, rc 28, маркер не получен, SSH-баннера нет (в LAN не попали). В авторитетном прогоне та же клетка `dial`. Вывод: классификация клетки зависит от того, успевает ли rebind-ответ превратиться во второй dial до таймаута curl; доступ в LAN не был получен ни разу. Это нестабильность метода классификации, не нарушение модели; решение в плане 04 не требуется (`c3_decision:` существует). Phase 7 должна воспроизводить эту клетку с проверкой по маркеру и SSH-баннеру (а не только по классу блока).
- **Решение:** C3 подтверждён по авторитетному прогону; флейк superseded-прогона закрыт пользователем 2026-12-09 как харнесс-класс (`c3_decision: c3-flake-superseded-run`, см. `## Decisions taken`).
- **Что меняется в фазах 7–9:** Phase 7 рендерит `DIRECT-{squad}` + `finalRules` + `UseIP` как в профиле спайка; конвенция ruleTag `xvpn-lan:{squad}`; порядок правил xvpn-dns → собственный BLOCK → правила squad'ов → blocked BLOCK; пустой squad рендерится sentinel `xvpn:noone`, а не `user: []`; **LSQ e2e-матрица в Phase 7 сохраняет cache-on rebinding-ногу** (fixture переиспользуется, D-02).

## C4 — sentinel и контроль `user: []`

См. C3 (раздел C3 содержит оба результата, потому что они получены одной частью `c3`). Вывод: sentinel `xvpn:noone` обязателен, потому что `user: []` в Xray даёт fail-open (`empty_user_fails_open: true`). Решение: Phase 7 запрещает пустой массив `user` в рендере и имеет юнит-тест на это.

## C7 — семантика перезапуска и нагрузка

- **Исходное допущение:** изменение только списка `user` в профиле перезапускает Xray на ноде; идентичный PATCH не перезапускает; цена перезапуска (разрыв клиентов, размер профиля) допустима до ~10 с (D-10) и до 1000 пользователей (D-11).
- **Доказательство, перезапуск** (`evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/c7.json`):
  - идентичный PATCH: `asserts.identical_patch_no_restart: true`, `measurements.identical_patch.restart_logged: false`, порт не падал;
  - только список user: `asserts.user_only_patch_restarts: true`, `measurements.restart.restart_logged: true`, `port_dropped: true`, `restart_seconds_logged_to_ready: 0.1226`, `port_down_ms: 100.3` (шаг пробы 100 мс, реальный разрыв слушателя не более ~200 мс);
  - перестановка тех же пользователей: `permutation_restarts: true`, `permutation_order_differs: true`; `restart_seconds_logged_to_ready: 0.1222`.
- **Доказательство, разрыв:** `measurements.torn: true`, `still_down: false`, `gap_ms: 1722.2` (три пользователя, живой поток через путь member-A с Vision, `reconnect_attempts: 1`). `gap_ms_lower_bound` отсутствует (`null`). Тот же порядок в плане 05: `evidence/05-c7/run.json`.
- **Доказательство, нагрузка** (`evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/c7load.json`):
  - 1000 пользователей создано через API: `load_users_create.requested 1000`, `created 1000`, `failed 0`, `http_429 0`, `retries 0`, `first_error_status: null`, `seconds_total 7.337`; Panel throttling не наблюдался;
  - `asserts.load_1000_created_all: true`; PATCH 1k принят: `asserts.load_1000_patch_accepted: true`, `load_1000.http_status 200`, `patch_body_bytes 8459` (из отправленного тела; `profile_json_bytes 8459` — оценка до PATCH), `patch_seconds 0.0904`, перезапуск залогирован, `restart_seconds_logged_to_ready 0.112`, `port_down_ms 100.5`;
  - `asserts.load_1000_all_connected: true`: sweep 1000 из 1000, `sweep_ok_first_pass 1000`, `sweep_ok_after_retry 0`, 10 батчей по 100, 16 параллельно, `sweep_seconds 141.3`, `t_all_connected_seconds 0.494`; клиентский Xray с 1001 ролью: `client_rss_bytes 44843008` (~42.8 MiB), `client_fd_count 1006`, `client_fd_limit 65536`, `client_listen_ports 1000`;
  - синтетика 5000: `lan_b_entries 6000`, `patch_body_bytes 63459`, `patch_seconds 0.0506`, `restart_seconds_logged_to_ready 0.175`, `member_a_wait_seconds 0.466`; синтетика 20000: `lan_b_entries 21000`, `patch_body_bytes 228459`, `patch_seconds 0.0879`, `restart_seconds_logged_to_ready 0.121`, `member_a_wait_seconds 0.475`; `after_synthetic_5000_member_a_ok` и `after_synthetic_20000_member_a_ok` true.
- **Тело PATCH и D-13:** `patch_body_limit_probe.ran: true`, `env_setting_found: false`, `env_names: []`, `limit_source_file: /opt/app/dist/app.js`, `limit_expression`: `{limit:0}`, `{limit:65536}`, `{limit:"100mb"}` (глобальный лимит json 100mb, 64 KiB на auth-пути). Условный вывод: `load_1000_patch_accepted: true` и 20k PATCH принят (228 459 байт, `patch_body_limit_note` присутствует): **лимит тела выдерживает 1k (исходный код и измерение); роль `panel` ничего не задаёт (D-13 закрыт)**. 100 MB заметно выше 228 KB (запас по 20k есть); значение рассчитано на измеренном backend 3.4.11, и остаётся тест-пунктом Phase 7 на новых минорах backend.
- **Вывод:** допущения подтверждены: перезапуск ~0.12 с по логу ноды, разрыв потока 1.7 с при 3 пользователях, не растёт заметно с размером списка по рестарту (до 21 000 записей рестарт ~0.12–0.18 с); разрыв клиентского потока при большом списке отдельно не измерен (`unverified`, тест-пункт Phase 7). Перестановка тоже перезапускает: списки `user` должны быть отсортированы.
- **Решение:** D-10 не нарушен (1.7 с против ~10 с); D-11 потолок 1000 подтверждён измерением (см. `## Measurements`); `tear` и `restart-semantics` не сработали.
- **Что меняется в фазах 7–9:** Phase 7 сортирует записи в списках `user` (перестановка перезапускает Xray); изменение списка user — это перезапуск ноды ценой ~1.7 с разрыва (ADOP-07 документирует); Phase 8 батчит изменения членства (одна запись профиля на прогон синхронизации); потолок 1000 пользователей на squad/профиль в документации Phase 9.

## C9 — DNS по пользователю

Измерено отдельным шагом в части `c3` (`c9_user_rule_not_matched: true`, см. C3): правило с `user` не ловит DNS-запросы самого Xray (`inboundTag xvpn-dns`). Вывод: DNS остаётся глобальным (pre-agreed fallback D-07 / RESEARCH C9). Решение: DNS-правило `xvpn-dns` стоит перед правилами squad'ов и не зависит от пользователя. Phase 7: DNS-политика одна на профиль.

## C10 — scope'ы токена и форма списка пользователей

- **Исходное допущение:** минимальный sync-токен со scope'ами `users:*`, `internal-squads:read`, `config-profiles:read`, `config-profiles:write` выполняет все вызовы синхронизации и получает 403 на `GET /api/nodes` и `POST /api/tokens`.
- **Доказательство:** `evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/c10.json`: каталог `GET /api/tokens/scopes` содержит 63 строки (`scopes_catalog_count`, формат `resource:*|read|write`, список в `evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/c10-scopes.json`); все четыре строки найдены (`scope_users_all_listed`, `scope_internal_squads_read_listed`, `scope_config_profiles_read_listed`, `scope_config_profiles_write_listed` true). Токен создан (`sync_token_created: true`, `token_create_status 201`). Все одиннадцать `scoped_*_ok` true (users create/update/by_username/disable/enable/delete/list, internal-squads list, config-profiles list/get/update). Негативы: `scoped_nodes_forbidden: true` (`nodes_status 403`), `scoped_tokens_forbidden: true` (`tokens_status 403`). `GET /api/system/metadata` с токеном: 403 (`system_metadata_status`).
- **Форма списка пользователей для Phase 8 (`users_list_endpoint`):** `measurements.users_list_endpoint: "both"`: `GET /api/users?start=0&size=…` отвечает 200 с ключами `total`, `users` (`users_list_status 200`, `users_list_response_keys`); `GET /api/users/stream?size=…` отвечает 200 с ключами `hasMore`, `nextCursor`, `users` (`users_stream_status 200`, `users_stream_response_keys`). Phase 8 строит постраничное чтение на `start`/`size` с `total` (или на курсоре `nextCursor`/`hasMore`), оба варианта доступны выданному токену.
- **Описание и тег:** `description_marker_roundtrip: true` (метка `ad:guid=<36>;off=<ISO>`), `description_2000_roundtrip: true` (2000 символов переживают create, PATCH и GET, `description_len_after_patch 2000`), `tag_ad_sync_accepted: true`. Fallback «описание слишком короткое» не нужен.
- **Вывод и решение:** допущения подтверждены; `c10_decision: none`, `c10_token_decision: none` (06-07-SUMMARY.md). Токен не отказан.
- **Что меняется в фазах 7–9:** Phase 8 выдаёт sync-токен ровно с четырьмя scope'ами; для проверки версии Panel клиенту нужен `system:read` (с минимальным токеном metadata даёт 403, поэтому проверка версии либо отдельный токен, либо отказ от неё); `expireAt` и метка живут в описании (`ad:guid=…;off=…`) и теге `AD_SYNC`.

## C5 — Samba AD DC и LDAP-фильтры

- **Исходное допущение:** Samba 4.22 в CI-фикстуре поддерживает `LDAP_MATCHING_RULE_IN_CHAIN` (1941) и битовый UAC (803); LDAPS с проверкой CA и paging работают с python-ldap из AppStream.
- **Доказательство:** `evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/samba.json` (run 48234518360): `samba_version 2:4.22.11+dfsg-0+deb13u1`, `debian_snapshot 20261123T000000Z`, `samba_runtime: root`, `samba_client_gate: passed`, `python3_ldap_available: true` (python3-ldap 3.4.7-1.el10 из AppStream), `ldap_client_available: true`; `ldaps_bind_own_ca: true`, `ldaps_foreign_ca_refused: true`, `paging_complete: true` (размер страницы 500, 3 страницы, 1209 уникальных GUID, `first_page_size_at_1000 1000`, `accountExpires` прочитан у 1209 записей); `filter_803_exact: true`; **`filter_1941_exact: false`, `filter_combined_exact: false`**; ограниченный OU: `restricted_ou_1941_result: "returned 0"` (ACL применён, информативно).
- **Расхождение между прогонами:** в первом прогоне (https://github.com/Tualua/xvpn/actions/runs/48228992500, `evidence/09-full/48228992500/spike-v11-results-48228992500-1/panel/samba.json`) те же фильтры `filter_1941_exact`, `filter_803_exact`, `filter_combined_exact` были true при том же коде и том же `samba_runtime: root`. В плане 08 (`evidence/08-samba/run.json`) 1941 был false. Итого из трёх прогонов фикстуры 1941 true один раз и false два раза. Зонд записывает только булевы значения, поэтому причина (поведение `memberOf` in-chain в Samba во время инициализации/кэша вложенных групп против гонки сидирования вложенности vpn-b в vpn-a) не установлена.
- **Вывод:** Samba-часть DSGN-04 для фильтра 1941 **не подтверждена и не опровергнута**: результат нестабилен между идентичными прогонами. Фильтр 803, LDAPS с проверкой CA и paging подтверждены. Утверждение «Samba поддерживает 1941» в дизайн не записывается как факт.
- **Решение:** пользователь выбрал `samba-1941-client-side-expand` (2026-12-09, `## Decisions taken`).
- **Что меняется в фазах 7–9:** Phase 8 раскрывает вложенные группы на клиенте, серверный фильтр 1941 не используется (ADS-01); фильтр 803, LDAPS с проверкой CA и paging подтверждены; python3-ldap берётся из AppStream (D-15), PyPI-пути нет.

## Secondary — вторичные вопросы

- **Disable против живых сессий** (`evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/secondary.json`, оба варианта): вариант без capability: `disable_torn.no_cap: false`, `disable_stream_outcome.no_cap: "survived"`, `disable_live_session_survived_seconds.no_cap: 79.664` (нижняя граница: поток пережил всё окно 90 с), `disable_reconnect_attempts 0`; вариант `net_admin` (spike-only drop-in, `net_admin_cap_add: [CAP_NET_ADMIN]`): `disable_torn.net_admin: false`, `survived`, 79.658 с. Новое соединение отключённого пользователя отклонено в обоих вариантах (`disabled_new_connect_refused_no_cap: true`, `disabled_new_connect_refused_net_admin: true`). После enable положительный доступ вернулся за 0.5 с в обоих вариантах. **Вывод:** disable Panel не разрывает уже открытый VPN-поток (ни без, ни с NET_ADMIN); блокирует только новые подключения. Это стоп-пункт `disable-live-session` (`disable-new-connect` не сработал).
- **Длина description с маркером `ad:guid=…;off=…`:** подтверждено до 2000 символов (C10, `description_2000_roundtrip`).
- **ruleTag round-trip:** `ruletag_roundtrip: true` (C3).
- **Panel throttling:** при создании 1000 пользователей `http_429 0`, `retries 0` (`evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/c7load.json`, `load_users_create`); throttling не наблюдался, но порог не искали (создание 1000 за 7.3 с).
- **PATCH body limit:** см. C7 (D-13 закрыт условно по измерению).

## Measurements

Источник: `evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/{c7,c7load,samba}.json` (run 48234518360).

| Измерение | Значение | Ключ |
|---|---|---|
| Перезапуск, лог → готов (user-only, 3 user) | 0.1226 с | `c7.json` `measurements.restart.restart_seconds_logged_to_ready` |
| Разрыв порта ноды (user-only) | 100.3 мс (разрешение пробы 100 мс) | `port_down_ms` |
| Разрыв живого потока, 3 пользователя | 1722.2 мс (`still_down: false`, `gap_ms_lower_bound: null`) | `gap_ms` |
| Размер тела PATCH (user-only / permute) | 2543 байт (из отправленного тела) | `patch_body_bytes` |
| Размер профиля 1k / 5k / 20k (тело PATCH) | 8459 / 63459 / 228459 байт | `load_1000.patch_body_bytes`, `synthetic_5000.patch_body_bytes`, `synthetic_20000.patch_body_bytes` |
| PATCH 1k / 5k / 20k | 0.090 / 0.051 / 0.088 с | `patch_seconds` |
| Перезапуск, лог → готов 1k / 5k / 20k | 0.112 / 0.175 / 0.121 с | `restart_seconds_logged_to_ready` |
| Создание 1k пользователей | 1000 из 1000, 429: 0, retries 0, 7.337 с | `load_users_create` |
| Sweep 1000 | 1000 ok, first pass 1000, after retry 0, 141.3 с | `sweep_ok`, `sweep_ok_first_pass`, `sweep_ok_after_retry`, `sweep_seconds` |
| Клиентский Xray, 1000 ролей | RSS 44 843 008 Б, fd 1006, лимит fd 65536 | `client_rss_bytes`, `client_fd_count`, `client_fd_limit` |
| Samba: сборка / provision / готов / bulk / образ | 23.9 с / 3 с / 0.0 с / 5.8 с (seed 6.2 с) / 280 167 511 Б | `build_seconds`, `provision_seconds`, `ready_seconds`, `bulk_add_seconds`, `image_bytes` |
| Время частей прогона (по `started`/`finished`) | c3 7.5 мин, c7 3.6 мин, secondary 4.0 мин, c7load 4.7 мин, samba 0.8 мин | part JSON |

Интерпретация:

- **Разрыв и D-10:** 1.7 с против линии ~10 с; тело PATCH и список user не растут за пределы 1 с на рестарт. Разрыв потока при больших списках не измерялся (тест-пункт Phase 7, unverified). `still_down` не наблюдался: порог «выше 10 с — стоп-пункт» не достигнут.
- **D-11, 1000 как официальный потолок:** все 1000 пользователей создались и каждый дошёл до LAN-хоста (1000/1000 с первого прохода sweep), PATCH принят. Потолок записывается в публичную документацию Phase 9.
- **D-12/D-13:** см. C7; лимит тела 100 MB без env-настройки, 228 KB для 20 000 записей.
- **Бюджет VM-тира Phase 9 (D-03):** сборка и провижининг Samba-фикстуры занимают меньше минуты (всего часть `samba` 49 с), создание 1000 пользователей ~7 с, весь прогон c1–samba на стенде ~33 мин (job), из которых большую часть занимает c3-матрица (7.5 мин) и sweep 1000 (2.4 мин). Фикстура Samba укладывается в бюджет VM-тира.

Ceiling 1000 (D-11): proven

Основание: `asserts.load_1000_all_connected: true` в `evidence/09-full/48234518360/spike-v11-results-48234518360-1/panel/c7load.json` (единственный непереопределённый прогон c7load); в первом прогоне (`evidence/09-full/48228992500/spike-v11-results-48228992500-1/panel/c7load.json`) model-level условий load-1k нет.

## Fixture deviations

Ограничения CLAUDE.md относятся к продуктовым юнитам; перечисленное осталось на эфемерных VM спайка.

- **Samba DC runtime (D-16):** `samba_runtime: root` (root podman на эфемерной Panel VM, без `--cap-add`, без `--privileged`, без `SecurityLabelDisable`, SELinux enforcing). Выбран пользователем на стоп-пункте 2 плана 08 (`samba_outcome: samba-root-podman`, 2026-12-08/09, решение принято, не переспрашивается) после того, как rootless-провижининг упал (smbd panic, run 48154988754, `evidence/08-samba/run.json`; обходы `posix:eadb`/`xattr_tdb` не помогли). Решение относится только к фикстуре; `roles/` и продуктовые юниты не затронуты. Вопрос «может ли Phase 9 переиспользовать этот runtime» — item `samba` в `## Open decisions`.
- **NET_ADMIN на remnanode** — drop-in `AddCapability=NET_ADMIN` только на время варианта `net_admin` части `secondary`, затем удалён.
- **`python-ldap` в хелпере спайка** вместо stdlib (D-15); пакет python3-ldap 3.4.7-1.el10 из AppStream, `python3_ldap_available: true`, `ldap_outcome: ldap-appstream` (06-08-SUMMARY.md).
- **Копия двух node-play** в `converge.yml` с play-level `module_defaults`, выключающими проверку версии модулей только для backend вне серии 3.4 (сравнительные прогоны между сериями возможны; в авторитетном прогоне `stand.panel_version_check: true`).
- Прежнее «известное ограничение» (сравнение только внутри серии 3.4) снято и не применяется; пункт (a) в Open decisions не существует.

## Changes for Phases 7-9

- **REQUIREMENTS.md, DSGN-01:** ключ клиента Xray = числовой `id` (строкой); wording: правила содержат id, не username. Статус DSGN-* закрывает plan 10.
- **REQUIREMENTS.md / ROADMAP.md, LSQ-03, LSQ-04, LSQ-06 (Phase 7):** `DIRECT-{squad}` + `finalRules` + `UseIP`; sentinel `xvpn:noone` вместо `user: []`; ruleTag `xvpn-lan:{squad}`; порядок правил xvpn-dns → собственный BLOCK → правила squad'ов → blocked BLOCK; записи `user` отсортированы (перестановка перезапускает Xray, `c7.json` `permutation_restarts`); LSQ e2e-матрица сохраняет cache-on rebinding-ногу (`cacheon_*`), клетка `nonmember__rebind-pub-lan` проверяется по маркеру и SSH-баннеру.
- **REQUIREMENTS.md, ADS-04 (Phase 8):** решение `accept-new-connections-refused`: «сразу отключается» переформулировано в «не может подключиться заново» (`disabled_new_connect_refused_*: true`); живая сессия переживает disable и живёт до обрыва; ограничение попадает в ADOP-07.
- **ADS-01 (Phase 8):** решение `samba-1941-client-side-expand`: вложенные группы раскрываются на клиенте (рекурсивное чтение членов), `LDAP_MATCHING_RULE_IN_CHAIN` не используется; фильтр 803 остаётся серверным; LDAPS с проверкой CA и paging подтверждены; python3-ldap из AppStream.
- **ADS-02, ADS-05, ADS-06 (Phase 8; ADS-07 no change needed, `accountExpires` → `expireAt` не затронут спайком):** метка `AD_SYNC` в теге, `ad:guid=<36>;off=<ISO>` в описании (до 2000 символов), ключ `id`; переименование пользователя AD = удаление + создание (PATCH username не меняет username); для чтения пользователей `GET /api/users?start&size` (ключи `total`, `users`) или `GET /api/users/stream` (`hasMore`, `nextCursor`, `users`) (`users_list_endpoint: both`).
- **Phase 8 / ADOP-02, токен:** sync-токен ровно `users:*`, `internal-squads:read`, `config-profiles:read`, `config-profiles:write`; `system:read` нужен только для проверки версии Panel (с минимальным токеном metadata даёт 403).
- **Phase 7, `panel` role (D-13):** ничего не задаётся для лимита тела (лимит 100mb, нет env-настройки, `patch_body_limit_probe.env_setting_found: false`), тест-пункт Phase 7: повторить проверку лимита при смене minor backend.
- **ADOP-07 (Phase 9, документация en/ru):** потолок 1000 пользователей (D-11, `Ceiling 1000 (D-11): proven`); перезапуск Xray при изменении состава ~0.12 с, разрыв потока ~1.7 с на трёх пользователях; DNS глобален; ограничение disable: открытая сессия переживает disable, новые подключения отклоняются (`accept-new-connections-refused`).
- **ADOP-06 (Phase 9, фикстура Samba):** решение `samba-accept-elevated-fixture`: фикстура переиспользует root-podman runtime спайка (Samba 4.22, debian snapshot), только в тестовой фикстуре, никогда в `roles/` и продуктовых юнитах; вложенные группы в тесте проверяются клиентским раскрытием (`samba-1941-client-side-expand`).
- **Тест-пункты Phase 7 (unverified, не подтверждено спайком):** разрыв клиентского потока при большом списке user (измерено только на 3 пользователях); поведение Panel throttling выше 1000 созданий.

## Open decisions

Undecided stop items: none

(Пункты `disable-live-session`, `samba-filters`, `samba` и `c3-undecided` решены пользователем 2026-12-09, см. `## Decisions taken`. Предикат плана 10 по-прежнему печатает `stop-fired` для первых трёх, потому что читает модельные ключи evidence, а не ответы; ответ пользователя закрывает их.)

Item (a), «сравнительные прогоны ограничены серией 3.4», снят (plan 01 допускает кросс-серийные прогоны через `module_defaults`); метка (b) сохранена для ссылок плана 08.

### Undecided: нет

Все четыре сработавших пункта плана 10 (`c3-undecided`, `disable-live-session`, `samba-filters`, `samba`) решены пользователем 2026-12-09; варианты, доказательства и последствия записаны в `## Decisions taken`.

### Decided at a plan stop-point

- Ключ клиента: `email_key: id`, `c1_decision:` не требовалось (06-01-SUMMARY.md).
- Пересоздание username: `recreated_username_new_id: true`, `c1-recreate-same-id` не сработал, `c1_recreate_decision:` не требовалось (06-02-SUMMARY.md).
- C3 и cache-on: `c3_decision: c3-flake-superseded-run (user 2026-12-09)` (06-04-SUMMARY.md; прежнее `none` сохранено там комментарием): флейк клетки `nonmember__rebind-pub-lan` в superseded-прогоне 48228992500 закрыт пользователем как харнесс-класс, дизайн не меняется.
- Строки scope'ов: `c10_decision: none`; отказ токена: `c10_token_decision: none (token not refused)` (06-07-SUMMARY.md).
- Samba runtime и LDAP-клиент: `samba_outcome: samba-root-podman` (выбор пользователя 2026-12-09 на стоп-пункте D-16 плана 08, только для фикстуры Samba); `ldap_outcome: ldap-appstream` (`python3_ldap_available: true`, `samba_client_gate: passed`), `ldap-*` вопросов нет (06-08-SUMMARY.md).

### Пограничные случаи (edge-probe)

- Нераспределённые граничные строки DSGN-01..03: ключ клиента (C1), правила и rebinding (C3, C4, C9), перезапуск и нагрузка (C7) имеют записанные вердикты выше; строки без собственного замера (разрыв клиентского потока при больших списках, throttling выше 1000 создаваемых пользователей) записаны как `unverified` с тест-пунктами Phase 7.
- Строка concurrency DSGN-04: прерванные и параллельные прогоны не оставляют ничего вне эфемерных VM (стенд и VM уничтожаются шагом `if: always()`, результаты загружаются тоже `if: always()`); параллельные dispatch не отменяют друг друга (группа concurrency содержит `run_id`, `cancel-in-progress: false`); в эту фазу два полных прогона шли последовательно.

## Decisions taken

Дата ответов пользователя: 2026-12-09. Предикат плана 10 вывел `stop-fired` (`c3-undecided`, `disable-live-session`, `samba-filters`, `samba`); Claude варианты не выбирал.

| Пункт | Решение (option id) | Кто | Последствие |
|-------|---------------------|-----|-------------|
| `disable-live-session` | `accept-new-connections-refused` | пользователь, 2026-12-09 | ADS-04: «не может подключиться заново», открытая сессия живёт до обрыва (`secondary.json`: `disable_torn.*: false`, выживание 79.66 с); ограничение в ADOP-07; `net-admin-capability` не предлагалась (`disable_torn.net_admin: false`); `disable-new-connect` не сработал |
| `samba-filters` | `samba-1941-client-side-expand` | пользователь, 2026-12-09 | ADS-01: вложенные группы раскрываются на клиенте, серверный 1941 не используется; 803 остаётся серверным; Samba-половина DSGN-04 для 1941 не подтверждена (три прогона: true, false, false), DSGN-04 остаётся Pending |
| `samba` (пункт (b)) | `samba-accept-elevated-fixture` | пользователь, 2026-12-09 (runtime фикстуры выбран им же на плане 08: `samba_outcome: samba-root-podman`) | ADOP-06: Phase 9 переиспользует root-podman runtime фикстуры, только в тестах, не в `roles/` и продуктовых юнитах |
| `c3-undecided` | `c3-flake-superseded-run` (закрыт как харнесс-флейк, дизайн не меняется) | пользователь, 2026-12-09 | Клетка `nonmember__rebind-pub-lan` в superseded-прогоне 48228992500 (rc 28, нет маркера и баннера); в авторитетном 48234518360 `c3` passed. В 06-04-SUMMARY.md строка `c3_decision: c3-flake-superseded-run (user 2026-12-09)` заменила `none`: предикат плана 10 читает и superseded-прогоны и принимает только `c3-*`; прежнее значение сохранено там комментарием |

Решено на стоп-пунктах планов 01/02/04/07/08 (скопировано, не переспрашивается): `email_key: id`, `c1_decision` не требовалось (06-01-SUMMARY.md); `c1_recreate_decision` не требовалось (06-02-SUMMARY.md); `c3_decision: c3-flake-superseded-run` (06-04-SUMMARY.md); `c10_decision: none`, `c10_token_decision: none` (06-07-SUMMARY.md); `samba_outcome: samba-root-podman`, `ldap_outcome: ldap-appstream` (06-08-SUMMARY.md).

Не сработали и не решались: `tear`, `restart-semantics`, `disable-new-connect`, `load-1k`, `ceiling-1000-unverified`, `synthetic-after-restart`, `ldap-*`, пин-баги. Пины backend/node/Samba не меняются (D-09).

Открытое после плана 10: критерий успеха 4 фазы 6 (Samba, фильтр 1941) остаётся открытым, DSGN-04 Pending; закрыт дизайном (клиентское раскрытие), но не измерением. Критерии 1-3 и 5 закрыты записанными изменениями.
