# Phase 6: Спайк и фиксация дизайна (гейт) - Context

**Gathered:** 2026-12-07
**Status:** Ready for planning

<domain>
## Phase Boundary

Живой спайк на VM с Panel 3.4.11 и нодой 3.4.6 (SELinux enforcing) подтверждает или опровергает допущения дизайна v1.1, от которых зависят фазы 7–9:
- **C1 / DSGN-01:** что Xray видит как `email` клиента (`id` или `username`), и срабатывает ли правило `user` с этим значением.
- **C3 / DSGN-02:** `user`+`ip` → `DIRECT-<squad>` с `finalRules` и `domainStrategy: UseIP` пускает в подсеть squad'а только его членов, по IP и по имени. Не-член и член другого squad'а не проходят, в том числе при DNS-rebinding в чужую подсеть и на адрес ноды. Squad, где в `user` только sentinel `xvpn:noone`, не пускает никого.
- **C7 / DSGN-03:** перезапускается ли Xray при PATCH, меняющем только `user`-список; длительность разрыва долгоживущего TCP; время рестарта и размер профиля при 1k/5k/20k относительно лимита тела PATCH.
- **C10, C5 / DSGN-04:** строки scope'ов из `GET /api/tokens/scopes`, работа токена с набором для синхронизации; фильтры Samba AD `1.2.840.113556.1.4.1941` и `1.2.840.113556.1.4.803`.
- Вторичные вопросы: рвёт ли disable живые сессии; можно ли сопоставить DNS-запрос с `user` (C9); допустимая длина `description` для метки `ad:guid=...;off=...`; round-trip `ruleTag` через PATCH/GET Panel.

Результат фазы — записанные решения и, где допущение не подтвердилось, изменения дизайна фаз 7–9 до их планирования. Продуктовый код (рендер профиля, `lan_rules.py`, синхронизация) в этой фазе не пишется.

</domain>

<decisions>
## Implementation Decisions

### Стенд и форма спайка
- **D-01:** Спайк — **новый Molecule-сценарий** (рабочее имя `spike-v11`, точное имя на усмотрение планировщика) на базе `extensions/molecule/node-vm`: те же две VM (Panel + node), LAN-хост в netns на node-VM, Pebble. Отдельный workflow с `workflow_dispatch`. Существующий `node-vm` не трогается. В devcontainer нет KVM, поэтому спайк запускается только в CI.
- **D-02:** После фазы сценарий **остаётся в репо, но запускается только вручную** (`workflow_dispatch`): в required checks и в nightly он не входит. Его используют, чтобы перепроверить допущения при подъёме пинов backend/node. Фикстуры (rebinding, измеритель разрыва TCP, нагрузочный генератор) пишутся переиспользуемыми, фаза 7 берёт их в свою e2e-матрицу. — **Reversibility:** reversible — workflow удаляется одним коммитом.
- **D-03:** **Форма проверок:** бинарные допущения (ключ клиента, позитив и негатив per-squad DIRECT, rebinding, sentinel, scope'ы токена, фильтры AD, LDAPS с CA) оформлены как жёсткие `assert`, сценарий краснеет при неверном допущении. Замеры (время рестарта, длительность разрыва, размер профиля, время старта DC) пишутся сырыми числами в JSON-артефакт рана **без порогов в assert**, интерпретация идёт в FINDINGS.
- **D-04:** **Только AlmaLinux 10**, один лег. Матрица ОС остаётся за e2e фаз 7 и 9.
- **D-05:** Профиль с per-squad правилами и `DIRECT-<squad>` сценарий собирает **прямо в тасках и отправляет в Panel сырым PATCH через API**. Роли, модули и шаблоны v1.0 (`remnawave_config_profile`, `config-profile.json.j2`) не меняются, `lan_rules.py` не прототипируется. Настоящий рендер строит фаза 7 по уже проверенной форме.
- **D-06:** Версии backend и node — inputs сценария (по умолчанию текущие пины 3.4.11 и 3.4.6), чтобы прогон против другой версии был дешёвым.

### Политика гейта
- **D-07:** **Решения при провале делятся по тяжести.**
  - Фолбэки, заранее описанные в `.planning/research/SUMMARY.md`, Claude применяет сам и записывает в FINDINGS. Примеры: ключ — `username`, а не `id` → становятся обязательными стражи PITFALLS 6/14 и политика коллизий (C1, C12); `description` слишком короткий → срок храним в tag/`expireAt`; DNS не сопоставим с `user` → DNS остаётся глобальным (C9, уже рекомендация).
  - Если ломается сама модель, Claude останавливается (`checkpoint:decision`) и спрашивает. Это случаи: per-squad DIRECT не закрывает rebinding или sentinel не работает; разрыв при рестарте больше ~10 с (D-10); 1k не проходит и лимит тела не настраивается (D-12); Samba AD не поддерживает нужные фильтры; disable в Panel не рвёт живые сессии (бьёт по «отключается сразу» в ADS-04).
- **D-08:** **Итог** записывается в `06-FINDINGS.md`. По каждому пункту (C1, C3, C4/sentinel, C7, C9, C10, C5, вторичные): исходное допущение, доказательство со ссылкой на CI-ран и артефакт, вывод, решение и что меняется в фазах 7–9. Изменения дизайна вносятся в `ROADMAP.md`, `REQUIREMENTS.md` и `.planning/research/SUMMARY.md` (раздел конфликтов) там, где они затронуты. Ключевые решения дублируются в `STATE.md` → Decisions.
- **D-09:** **Пины без тихого подъёма.** Если спайк упирается в баг запиненной версии, а в более новой он исправлен, нужен `checkpoint:decision` у пользователя (тот же принцип, что в фазе 2 для пары subscription-page/backend). Сравнительный прогон на другой версии через inputs (D-06) допустим как свидетельство.
- **D-17:** Стоп-пункты D-07/D-10, обнаруженные в автономных частях (06-05 разрыв > ~10 с, 06-06 disable не рвёт сессии, 06-11 1k не проходит, 06-08 неверный результат фильтров 1941/803), не останавливают исполнение сразу: замеры добегают, все такие пункты решаются одним checkpoint:decision в 06-10 до любых изменений дизайна. Принятое пользователем исключение из буквы D-07/D-10 (2026-12-07).

### Пороги нагрузки и разрыва
- **D-10:** **Допустимый разрыв** у подключённых клиентов при рестарте Xray из-за изменения LAN-`user`-списка — **до ~10 с**. Сессии рвутся, клиенты переподключаются сами, ограничение описывается в документации (фаза 9, ADOP-07). Если замер даёт больше 10 с, это checkpoint (D-07).
- **D-11:** **Официальный потолок — 1000 пользователей** в LAN-squad'ах. 5k и 20k замеряются только для справки (DSGN-03) и в документации не обещаются. — **Reversibility:** costly — потолок попадает в публичную документацию; поднять его позже можно, но это значит новый замер и правки docs.
- **D-12:** **Нагрузка:** 1000 реальных пользователей создаются через API Panel и проходят всю цепочку до ноды; заодно проверяется троттлинг Panel. Для 5k и 20k в `user`-списки профиля подставляются синтетические id, замеряется размер тела PATCH и время рестарта Xray.
- **D-13:** **Лимит тела PATCH.** Если профиль на 1k не помещается в лимит backend 3.4.11, а у backend есть настройка лимита через env, роль `panel` выставляет её переменной с запасом на 1k. Это записывается как требование в фазу 7. Если настройки нет — checkpoint.

### Стенд Samba AD
- **D-14:** **Samba AD DC — контейнер из собственного Containerfile** на пиненном Debian или Ubuntu с пакетом `samba` из дистрибутива; provision идёт при старте. Готовые образы сообщества и третья VM не используются. Где запускать контейнер (Panel-VM или раннер), выбирает планировщик. Этот же Containerfile потом служит фикстурой VM-тира фазы 9 (ADOP-06). — **Reversibility:** costly — фаза 9 строит на нём интеграционный тест.
- **D-15:** **Объём проверок на Samba**, кроме двух фильтров DSGN-04:
  - LDAPS bind через `python3-ldap` из AppStream EL10 (тот же стек, что у будущей синхронизации) с проверкой CA и отказ при чужом CA;
  - paged results до финального cookie на объёме больше 1000 объектов, чтение `objectGUID` и `accountExpires`;
  - замер времени сборки и provision DC, чтобы понять, укладывается ли фикстура в бюджет VM-тира фазы 9.
- **D-16:** **Samba DC запускается rootless.** Первая попытка — rootless Podman без добавленных capabilities; для xattr используется обход в образе/provision (`posix:eadb`, `vfs objects = acl_xattr xattr_tdb` и т. п.). Если rootless provision не проходит, часть останавливается на `checkpoint:decision` **до** любой попытки с root podman или `--cap-add SYS_ADMIN`. Автоматического фолбэка на root/SYS_ADMIN нет. (Решение пользователя от 2026-12-07, принято при ревизии планов.) — **Reversibility:** reversible — способ запуска фикстуры меняется правкой одной части сценария.

### Claude's Discretion
- Имя сценария и workflow, раскладка файлов внутри `extensions/molecule/`.
- Как устроена фикстура DNS-rebinding (подмена ответа LAN-DNS в netns между двумя запросами, отдельный резолвер и т. п.) и измеритель разрыва TCP (долгоживущее соединение через клиент Xray к LAN-хосту).
- Как сценарий читает access-лог ноды для C1 (log level, путь).
- Как проверяется C9 (DNS-запрос с `user`-правилом) и длина `description`.
- Где запускается контейнер Samba (Panel-VM, отдельный rootless-пользователь или раннер) и версия базового образа.
- Как собрать артефакт с замерами (формат JSON, загрузка через `actions/upload-artifact`).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Дизайн v1.1 и проверяемые допущения
- `.planning/research/SUMMARY.md` — конфликты C1–C12, разделы «Phase 6: Spike and design lock» и «Gaps to Address»: что проверять и какие фолбэки уже предусмотрены
- `.planning/research/ARCHITECTURE.md` — F1–F8 (email = `user.id.toString()`, рестарт при изменении routing), форма правил
- `.planning/research/PITFALLS.md` — PITFALLS 1, 2, 3, 6, 13, 14, 26 (fail-open `user: []`, union finalRules и rebinding, рестарты, размер профиля, OpenLDAP vs Samba)
- `.planning/research/STACK.md` — python3-ldap, scope'ы токена, контракт Panel 3.4.11
- `.planning/ROADMAP.md` §Phase 6 — success criteria 1–5
- `.planning/REQUIREMENTS.md` — DSGN-01..04

### Решения v1.0, которые спайк не пересматривает
- `.planning/milestones/v1.0-phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-CONTEXT.md` — D-01 (один инбаунд 443), D-04 (порядок правил), D-05 (CR-01 `IPIfNonMatch` + `routeOnly`)
- `.planning/milestones/v1.0-phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-SECURITY.md` — IN-01 (rebinding), T-04-*

### Стенд
- `extensions/molecule/node-vm/molecule.yml`, `prepare.yml` — две VM, LAN-хост в netns `xvpn-lan`, Pebble
- `extensions/molecule/shared/verify_client.yml` — LAN-кейсы и негативы фазы 4, образец клиентских проверок
- `.github/workflows/molecule-node-vm.yml` — образец VM-workflow с `workflow_dispatch`

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `extensions/molecule/node-vm/`: двухмашинный стенд (Panel + node, SELinux enforcing, Pebble). Основа нового сценария.
- `extensions/molecule/shared/verify_client.yml`: клиентские проверки через ноду (IP, имя, негативы приватных диапазонов, LAN-хост `xvpn-lan-host-ok` на :18090). Образец для позитивов и негативов per-squad.
- `extensions/molecule/shared/node_panel_read.yml`, `node_registration_read.yml`: чтение состояния Panel из сценария.
- `extensions/molecule/diagnostics/collect.yml`: сбор журналов, AVC и firewall при падении (quick 261206-fbp).
- `plugins/modules/remnawave_config_profile.py`, `plugins/module_utils/remnawave.py`: знание контракта API Panel (PATCH профиля, auth). В спайке используется как справка, не меняется.

### Established Patterns
- VM-тир: Vagrant + libvirt, бокс `almalinux/10` с пином версии, `cpu_mode: host-passthrough`.
- Профиль ноды: порядок правил D-04 v1.0 (own BLOCK → LAN allow → blocked BLOCK → DIRECT), `IPIfNonMatch` + `routeOnly`.
- Проверки через `until`-ретраи с явными `assert`.

### Integration Points
- Новый workflow рядом с `.github/workflows/molecule-node-vm.yml`.
- Результаты идут в `06-FINDINGS.md` и правки `ROADMAP.md`/`REQUIREMENTS.md`/`research/SUMMARY.md`.

</code_context>

<specifics>
## Specific Ideas

- Официальный потолок — ровно 1000 пользователей в LAN-squad'ах (ответ пользователя).
- Разрыв до ~10 с при рестарте Xray пользователь принимает, но хочет отдельно исследовать, можно ли обойтись без рестарта (см. Deferred).

</specifics>

<deferred>
## Deferred Ideas

- **Бэклог (исследование):** можно ли менять LAN `user`-списки без перезапуска Xray. Кандидаты: Xray `RoutingService` `AddRule`/`RemoveRule` (remnanode его наружу не отдаёт), иной механизм remnanode. Запрос пользователя; в v1.1 не входит.
- **Отдельная quick-задача (вне фазы 6):** во всех Quadlet-юнитах v1.0 стоит `LogDriver=k8s-file` + `LogOpt=max-size=50m` (`roles/edge/templates/{traefik,xvpn-decoy}.container.j2`, `roles/panel/templates/remnawave*.container.j2`, `roles/node/templates/remnanode.container.j2`). Это отклонение от дефолта Podman (`journald`): его выбрал research фазы 2 (A4, open question 5), а с пользователем не согласовали. Пользователь указал на это. Нужно проверить зависимости verify и диагностики от `podman logs` и решить, возвращать ли дефолт.

</deferred>

---

*Phase: 06-spayk-i-fiksatsiya-dizayna-geyt*
*Context gathered: 2026-12-07*
