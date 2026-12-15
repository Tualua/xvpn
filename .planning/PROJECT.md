# xvpn.remnawave — Ansible-коллекция для Remnawave

## What This Is

Публичная Ansible-коллекция `xvpn.remnawave` с ролями для развёртывания Remnawave Panel и Remnawave Node на Rocky/Alma/Oracle Linux 10 (SELinux enforcing, rootless Podman + Quadlet). Ноды используют VLESS Reality в режиме self-steal: Reality указывает на собственный домен ноды, за ним стоит правдоподобный сайт-заглушка. Отдельная группа клиентов может через ноду выходить во внутреннюю сеть (LAN), в которой стоит нода. Коллекция предназначена для сообщества (open source) и для любого, кто поднимает Remnawave на RHEL-совместимых хостах.

## Core Value

Из inventory одной командой получается рабочая, защищённая и идемпотентная инсталляция Remnawave: Panel за прокси с защищённым входом, ноды автоматически зарегистрированы через API, Reality self-steal без внешних «чужих» доменов, и всё это работает на RHEL 10 с SELinux enforcing без ослабления безопасности.

## Current State

**Shipped:** v1.0 MVP — 2026-12-06 (tag `v1.0`). Все 54 требования v1 выполнены; детали в `.planning/MILESTONES.md`, архив в `.planning/milestones/`.

Коллекция развёрнута на реальных хостах (Panel + нода): последний коммит прогоняется идемпотентно (`changed=0`). CI: lint + gitleaks, Molecule container-тир, VM-тир и двух-VM node-тир на Alma/Rocky/Oracle 10 с SELinux enforcing, ansible-core 2.21 и 2.22.

## Current Milestone: v1.1 LAN-доступ по группам и синхронизация с AD

**Goal:** Доступ клиентов в LAN через ноду определяется членством пользователя в internal squad'ах Remnawave, а пользователи и их squad'ы автоматически приходят из Active Directory.

**Target features:**
- Подсети на squad: глобально (group_vars) объявляется `squad → CIDR`; на ноде правила `routing.rules` по `user` в том же единственном инбаунде 443 (Phase 4 D-01 в силе)
- Deny по умолчанию: пользователь без LAN-squad'а получает интернет через ноду, но не LAN
- Режим `xvpn_node_lan_cidrs` (общий набор на ноду) сохраняется как отдельный, взаимоисключающий с режимом по squad'ам; существующие inventory не ломаются
- Синхронизация с AD: rootless-сервис + systemd-таймер на Panel-хосте (LDAPS к AD, Panel API на 127.0.0.1): создаёт пользователей из VPN-групп AD, точно раскладывает их по internal squad'ам, ушедших сразу отключает и удаляет через N дней (вернувшийся до срока включается со старой ссылкой)
- Правила по пользователям обновляются при изменении членства; playbook и синхронизация не затирают изменения друг друга

**Не входит в v1.1:** выдача ссылок на подписку (email/атрибут AD), долги v1.0 (backlog 999.1, 999.2, API-02, нестабильность node-vm oracle10).

## Requirements

### Validated

- ✓ Rootless-фундамент: preflight (ОС, SELinux enforcing, Podman >= 5.4, порты, DNS), выделенный пользователь с linger/subuid, порты 80/443 через sysctl, Quadlet переживает перезагрузку без AVC — v1.0 (Phase 1)
- ✓ Каркас коллекции `xvpn.remnawave` (galaxy.yml, argument_specs) и тестовый стенд: ansible-lint/yamllint, Molecule container-тир и VM-тир (Alma/Rocky 10, SELinux enforcing) в CI — v1.0 (Phase 1)
- ✓ Роль Panel: Remnawave backend 3.4.11 + Postgres 18.4 + Valkey 9 в rootless Podman (Quadlet), первый админ и API-токен через API — v1.0 (Phase 2)
- ✓ Panel за Traefik v3.7.20 с TLS Let's Encrypt (HTTP-01), отдельное хранилище ACME на каждый CA; проверено на production-хосте — v1.0 (Phase 2)
- ✓ Защита входа в админку: cookie/secret-path гейт на Traefik — v1.0 (Phase 2)
- ✓ Subscription page 8.0.1 на отдельном домене за Traefik, включается и выключается переменной — v1.0 (Phase 2)
- ✓ Роль Node: remnanode 3.4.6 в rootless Podman + Quadlet (`Network=host`), `SECRET_KEY` в 0600 env-файле — v1.0 (Phase 3)
- ✓ Авто-регистрация ноды через Panel API без UI: модули `remnawave_config_profile`/`remnawave_node`/`remnawave_internal_squad`/`remnawave_host`, ожидание connected, decommission с флагом подтверждения — v1.0 (Phase 3)
- ✓ Self-steal: Reality target = Traefik на 127.0.0.1:8443 с настоящим сертификатом домена ноды, заглушка (выбор шаблона по домену) и настоящий 404; проверено на production-ноде — v1.0 (Phase 3)
- ✓ Сертификат ноды через HTTP-01 на 80; 443 открывается только после проверки сертификата — v1.0 (Phase 3)
- ✓ Доступ в LAN: клиенты ноды через единственный инбаунд на 443 маршрутизируются в объявленные приватные подсети (с LAN-DNS для внутренних доменов); сама нода и всё приватное вне подсетей недоступны, что доказано e2e на VM (alma10/rocky10/oracle10) — v1.0 (Phase 4)
- ✓ Эксплуатация: бэкапы Postgres по таймеру с ротацией и restore (в т.ч. на новый хост), обновление сменой тега с автоматическим дампом и rollback, оповещения (OnFailure-хук и ежедневная проверка сертификатов) на webhook — v1.0 (Phase 5)
- ✓ Hardening хоста: SSH drop-in с guard'ом key-сессии, fail2ban + firewalld, dnf-automatic security; каждый компонент отключаем; SELinux enforcing сохранён — v1.0 (Phase 5)
- ✓ Качество и публикация: Molecule container/VM/node-VM на ansible-core 2.21 и 2.22, gitleaks-гейт, идемпотентность `changed=0` (CI и реальный Panel-хост), README, docs/en+ru, примеры inventory, справочник переменных из argument_specs — v1.0 (Phase 5)
- ✓ Подсети LAN назначаются по internal squad'ам: глобальная карта `squad → CIDR/порты`, правила `user`+`ip` на `DIRECT-<squad>` в едином инбаунде 443; TCP и UDP, DNS-rebinding закрыт; доказано на VM alma10/rocky10/oracle10 (SELinux enforcing) — v1.1 (Phase 7)
- ✓ Пользователь без LAN-squad'а получает только интернет (deny по умолчанию, sentinel `xvpn:noone` для пустых squad'ов) — v1.1 (Phase 7)
- ✓ Режим `xvpn_node_lan_cidrs` сохранён и взаимоисключающ с режимом по squad'ам; v1.0-inventory даёт changed=0 на VM-тире — v1.1 (Phase 7)
- ✓ Ручное членство в Panel работает без AD: изменение состава применяется следующим прогоном одним рестартом Xray; отчёт о членстве на контроллере (0600) — v1.1 (Phase 7)
- ✓ Ядро синхронизации AD → Panel (создание, точное членство в squad'ах, disable/отложенное удаление/возврат, защиты от потери данных) доказано на фейковых LDAP и Panel; Panel-клиент не следует редиректам — v1.1 (Phase 8; развёртывание таймером — Phase 9)

### Active

- [ ] Синхронизация пользователей и членства в squad'ах из Active Directory по таймеру на Panel-хосте, с отложенным удалением ушедших — v1.1

Отложено (backlog, вне v1.1):
- Phase 05 UAT: реальный LE-сертификат и доставка оповещения на реальный webhook (999.2)
- Откат после повторного прогона частично упавшего обновления нескольких образов (WR-05, 999.1)
- Путь к API-токену Panel в node defaults из настроек Panel (API-02 tech debt)

### Out of Scope

- Ubuntu/Debian и RHEL 8/9 — целевая платформа только EL10; расширение позже при запросе сообщества
- Rootful Docker / Docker CE — выбран rootless Podman + Quadlet как нативный для RHEL
- DNS-01 и другие ACME-челленджи — в v1 только HTTP-01
- Туннели до LAN (WireGuard, reverse tunnel) — нода физически стоит внутри LAN
- Panel и Node на одном хосте — поддерживаемая топология: Panel отдельно, N нод на других хостах
- Публикация в Ansible Galaxy как критерий готовности v1 — коллекция публичная, но релиз в Galaxy не входит в definition of done v1

## Context

- Remnawave — панель управления прокси на базе Xray-core (VLESS/Reality и др.). Официально поставляется как docker compose (Panel: backend + Postgres + Redis; Node: контейнер remnanode, обычно `network_mode: host`). Для rootless Podman + Quadlet compose нужно адаптировать.
- Self-steal: Reality маскируется под собственный сайт на том же хосте, а не под сторонний домен. Требуется настоящий сертификат на домен ноды и локальный TLS-терминатор (здесь Traefik), куда Xray проксирует неавторизованный трафик.
- Rootless Podman и порты ниже 1024 (80/443): нужен `net.ipv4.ip_unprivileged_port_start` или иной механизм; сеть контейнера ноды (host/pasta) влияет на сохранение IP клиента и доступ в LAN.
- Traefik выбран, потому что он привычнее пользователю. Его пригодность для self-steal (TLS-терминация за Xray, HTTP-01 при занятом 443) нужно подтвердить на этапе исследования.
- Состояние после v1.0: роли `preflight`, `common`, `podman_rootless`, `edge`, `panel`, `node`, `backup`, `notify`, `hardening`; собственные модули `remnawave_*` (Panel API) со stdlib unit-тестами; плейбуки `site.yml`, `panel.yml`, `node.yml`, `restore.yml`, `rollback.yml`; docs/en + docs/ru, примеры inventory, GitLab-шаблон деплоя. ~31.5k строк YAML/Jinja/Python/shell.
- Известный tech debt: см. «Known Gaps» v1.0 в `.planning/MILESTONES.md` (info-находки ревью, разовые падения node-vm oracle10, production LE проверен только вручную).

## Constraints

- **Платформа**: Rocky Linux 10 / AlmaLinux 10 / Oracle Linux 10 (ядро UEK по умолчанию) — целевые ОС v1
- **Безопасность**: SELinux enforcing обязателен, permissive не допускается
- **Рантайм**: rootless Podman + Quadlet (systemd user units), без Docker
- **Прокси**: Traefik, если технически подходит для self-steal и Panel; иначе решение пересматривается с обоснованием
- **TLS**: Let's Encrypt через HTTP-01 на порту 80
- **Топология**: Panel на отдельном хосте, ноды на других хостах
- **Качество**: идемпотентность, Molecule + CI, ansible-lint
- **Публичность**: коллекция open source и должна быть понятна внешним пользователям (README, примеры inventory)

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Только EL10 (Rocky/Alma/Oracle) | Фокус на одной современной платформе | ✓ Good — v1.0: все три дистрибутива в CI и на production |
| Rootless Podman + Quadlet вместо Docker | Нативно для RHEL, systemd-интеграция, меньше привилегий | ✓ Good — Phase 1: тестовый Quadlet на порту 80 переживает reboot на VM-тире |
| SELinux enforcing | Не ослаблять безопасность хоста | ✓ Good — Phase 1: ноль AVC на VM-тире, гейт Enforcing до изменений хоста |
| Traefik как reverse proxy | Привычен пользователю | ✓ Good — Phase 2 (Panel: гейт, LE, sub-page); Phase 3: self-steal terminator на loopback 127.0.0.1:8443, selfsteal-гейт и production-нода |
| HTTP-01 для сертификатов | Не нужны ключи DNS-провайдера | ✓ Good — Phase 2: production LE на реальном хосте, Pebble в CI |
| Авто-регистрация нод через Panel API | Минимум ручных шагов | ✓ Good — Phase 3: собственные модули `remnawave_*` (stdlib unittest + fake Panel), вызовы через delegate_to на Panel-хост, токен не покидает его; production-нода зарегистрирована без UI |
| Доступ в LAN на единственном инбаунде 443, один набор подсетей на ноду (Phase 4 D-01/D-02); подсети по группам — отдельная фаза (правила по user + синхронизация с AD) | Корпоративный доступ сотрудников/контракторов, порт ровно один (решение пользователя 2026-11-29) | ✓ Good — Phase 4: own BLOCK всегда первым правилом, LAN DIRECT после него, LAN-DNS без `localhost` со `skipFallback` и DNS-DIRECT на объявленные серверы :53 (spike shape B на Xray 26.11.9); 16 негативов e2e |
| Panel на отдельном хосте | Типичная топология пользователя | ✓ Good — Phase 2: playbooks/panel.yml разворачивает Panel-хост одной командой |
| Имя коллекции `xvpn.remnawave` (временное) | Сменить перед публикацией | — Pending |
| Отдельный файл ACME-хранилища на каждый CA (acme-production/staging/custom-<hash>.json) | Traefik не перевыпускает сертификат при смене caServer, пока старый не близок к истечению (UAT G1); legacy acme.json не мигрируется | ✓ Good — Phase 2, план 02-12 |
| Gate (gitleaks) запускается на каждый пуш; lint и Molecule пропускают пуши только с .planning/Markdown | Экономия CI без потери проверки секретов (review WR-01, решение пользователя 2026-11-28) | ✓ Принято |
| Общение GSD/Claude с пользователем на русском (`response_language: ru`) | Предпочтение пользователя; код и технические термины на английском | ✓ Good |
| Rocky 10 в VM-тире Molecule — официальный libvirt Vagrant box с dl.rockylinux.org (версионированный, sha256 из CHECKSUM), а не nightly cloud-image job из CLAUDE.md | D-18 требует Alma и Rocky в самом VM-тире; box `rockylinux/10` в Vagrant Cloud устарел. Принято пользователем 2026-11-23 (Phase 1, планы 01-11/01-12) | ✓ Принято |
| CI Phase 1 только на ansible-core 2.21; нога 2.22 отложена до QA-06 (Phase 5), а не матрица {2.21, 2.22} из CLAUDE.md | Сознательное отступление от CLAUDE.md: фокус Phase 1 на фундаменте и VM-тире; `check.sh` локально уже идёт на 2.22. Решение пользователя 2026-11-24, D-23 (Phase 1, план 01-09) | ✓ Принято |
| Traefik на Panel-хосте в `Network=host` (а не pasta, как в таблице стека CLAUDE.md) и образ `traefik:v3.7.20` вместо пина v3.7.19 | `Network=host` нужен для EDGE-01 (реальный IP клиента, бинд 80/443, доступ к сервисам на 127.0.0.1) и входит в зону усмотрения Claude по CONTEXT фазы 2. В v3.7.20 закрыты три advisory (02-RESEARCH). При AVC-отказе нужна эскалация через `checkpoint:decision`, а не тихий boolean (планы 02-01, 02-03) | ✓ Good — Phase 2: ноль AVC на VM-тире, реальный IP клиента в логах |
| Приватные назначения блокируются для доменов тоже: `routing.domainStrategy: IPIfNonMatch` + `sniffing.routeOnly: true`, обязательны в профиле | Code review CR-01: при AsIs BLOCK-правило по CIDR обходилось доменом, резолвящимся в loopback/LAN | ✓ Good — Phase 3: selfsteal-гейт проверяет `-> BLOCK` для `localhost` и `[::ffff:127.0.0.1]` |
| Порт node API 2222 открыт rich rule только для IP Panel (не прячется за Reality) | Отдельное SNI на edge дало бы пробуемый признак (сертификат CA Remnawave); снаружи 2222 неотличим от закрытого порта. Приватный канал (WireGuard) — кандидат на будущее | ✓ Принято — Phase 3, обсуждение с пользователем 2026-11-29 |
| SSH-guard проверяет только key-сессию, не пользователя; `PermitRootLogin no` при ansible_user root задокументирован как риск блокировки, а не исправлен в коде (WR-02) | Пользователь не работает под root; дефолт `prohibit-password` безопасен (решение пользователя 2026-12-04) | ✓ Принято — Phase 5 |
| Членство ноды в squad'ах точное: `xvpn_node_squads` — полный набор, лишние squad'ы снимаются (`prune_except`) | Union-only оставлял клиентам убранного squad'а доступ к ноде и LAN (аудит v1.0, LAN-02) | ✓ Good — quick 261206-klq, node-vm зелёный |
| Закрытие v1.0 через override: устаревшие VERIFICATION приняты на основании аудита и идемпотентного production-деплоя `2e249b2` | Перезапуск верификатора по 5 фазам дорог, а реальный деплой доказывает поведение сильнее | ✓ Принято — 2026-12-06 |
| Oracle Linux 10 добавлен как целевая ОС | Реальный деплой упал в preflight на OL10. Покрытие: container-тир на docker.io/library/oraclelinux:10, VM-тир на официальном libvirt box yum.oracle.com b710 (пин sha256) | ✓ Good — container- и VM-тир OL10 зелёные; production-деплой на OL10 работает |
| Дизайн v1.1 зафиксирован спайком Phase 6: ключ клиента Xray — числовой `id` пользователя Panel; правила `user`+`ip` на `DIRECT-<squad>` с `finalRules`, `UseIP` и sentinel `xvpn:noone`; списки `user` сортируются | Живой прогон на VM с Panel 3.4.11 и нодой 3.4.6 (run 48234518360): матрица C3 из 33 ячеек, включая DNS-rebinding с кэшем; `user: []` даёт fail-open | ✓ Good — Phase 6 |
| Цена изменения состава: рестарт Xray около 0,12 с, разрыв живого потока около 1,7 с; потолок 1000 пользователей доказан, лимит тела PATCH 100 MB | C7 и C7-load спайка; выше 1000 — `unverified` | ✓ Good — Phase 6 |
| Disable пользователя отклоняет новые подключения, открытая сессия живёт до обрыва (ADS-04 переформулирован) | NET_ADMIN сессию не рвёт, рестарт Xray рвёт всех клиентов ноды (решение пользователя 2026-12-09) | ✓ Принято — Phase 6 |
| Вложенные группы AD раскрываются на клиенте; серверный фильтр 1941 не используется, 803 остаётся | Фильтр 1941 на Samba нестабилен (true/false/false); DSGN-04 закрыт override'ом (решение пользователя 2026-12-09) | ✓ Принято — Phase 6 |
| Samba AD фикстура в CI под root podman, только в тестах (никогда в `roles/`) | Rootless smbd паникует при provision (7 прогонов); решения пользователя 2026-12-09 (план 08 и 10) | ✓ Принято — Phase 6 |
| Правила squad'ов вычисляет одна функция `lan_rules.build_squad_blocks`: её зовут и шаблон роли (фильтр `node_lan_squads_blocks`), и модуль `remnawave_config_profile` (`enforce_lan_squads`); будущая синхронизация AD использует её же | Шаблон и модуль не расходятся; override не может ослабить own BLOCK, squad-правила, IPIfNonMatch/routeOnly | ✓ Good — Phase 7 |
| UDP подчиняется той же декларации портов, что и TCP (finalRules без `network`) | Xray пишет BLOCK-строку и для UDP, негативы классифицируются по логу ноды | ✓ Good — Phase 7 (07-14) |
| 1000 участников в squad: PATCH принят, разрыв потока 1,6–1,8 с при бюджете 10 с, профиль ~16 КБ | Измерение каждого прогона squads-vm (07-09) на трёх ОС | ✓ Good — Phase 7 |
| Panel-клиент синхронизации не следует HTTP-редиректам (`_NoRedirect`), любой 3xx — `PanelError` без повтора | urllib копировал `Authorization: Bearer` на хост из `Location` (CR-01) | ✓ Good — Phase 8 (08-08) |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd:complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-12-15 after Phase 8*
