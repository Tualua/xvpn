# Phase 6: Спайк и фиксация дизайна (гейт) - Research

**Researched:** 2026-12-07
**Domain:** живой спайк на двух SELinux-enforcing VM (Panel 3.4.11 + node 3.4.6, Xray 26.11.9): ключ клиента Xray, per-squad DIRECT с `finalRules`, цена рестарта Xray, scope'ы токена Panel, Samba AD DC как фикстура
**Confidence:** HIGH по фактам исходников (backend 3.4.11, node 3.4.6, Xray v26.11.9 прочитаны в этой сессии), MEDIUM по поведению живой системы (в devcontainer нет KVM, ничего не запускалось)

> Методология: код всех трёх проектов склонирован по тегам (`remnawave/backend 3.4.11`, `remnawave/node 3.4.6`, `XTLS/Xray-core v26.11.9`) и прочитан. Seam-кэш `research-plan`/`research-store` не использовался: все ключевые факты первичные (исходники), провайдеры документации не нужны. Новых внешних пакетов (npm/PyPI/crates) фаза не ставит, см. Package Legitimacy Audit.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Стенд и форма спайка**
- **D-01:** Спайк — **новый Molecule-сценарий** (рабочее имя `spike-v11`, точное имя на усмотрение планировщика) на базе `extensions/molecule/node-vm`: те же две VM (Panel + node), LAN-хост в netns на node-VM, Pebble. Отдельный workflow с `workflow_dispatch`. Существующий `node-vm` не трогается. В devcontainer нет KVM, поэтому спайк запускается только в CI.
- **D-02:** После фазы сценарий **остаётся в репо, но запускается только вручную** (`workflow_dispatch`): в required checks и в nightly он не входит. Его используют, чтобы перепроверить допущения при подъёме пинов backend/node. Фикстуры (rebinding, измеритель разрыва TCP, нагрузочный генератор) пишутся переиспользуемыми, фаза 7 берёт их в свою e2e-матрицу. — **Reversibility:** reversible — workflow удаляется одним коммитом.
- **D-03:** **Форма проверок:** бинарные допущения (ключ клиента, позитив и негатив per-squad DIRECT, rebinding, sentinel, scope'ы токена, фильтры AD, LDAPS с CA) оформлены как жёсткие `assert`, сценарий краснеет при неверном допущении. Замеры (время рестарта, длительность разрыва, размер профиля, время старта DC) пишутся сырыми числами в JSON-артефакт рана **без порогов в assert**, интерпретация идёт в FINDINGS.
- **D-04:** **Только AlmaLinux 10**, один лег. Матрица ОС остаётся за e2e фаз 7 и 9.
- **D-05:** Профиль с per-squad правилами и `DIRECT-<squad>` сценарий собирает **прямо в тасках и отправляет в Panel сырым PATCH через API**. Роли, модули и шаблоны v1.0 (`remnawave_config_profile`, `config-profile.json.j2`) не меняются, `lan_rules.py` не прототипируется. Настоящий рендер строит фаза 7 по уже проверенной форме.
- **D-06:** Версии backend и node — inputs сценария (по умолчанию текущие пины 3.4.11 и 3.4.6), чтобы прогон против другой версии был дешёвым.

**Политика гейта**
- **D-07:** **Решения при провале делятся по тяжести.**
  - Фолбэки, заранее описанные в `.planning/research/SUMMARY.md`, Claude применяет сам и записывает в FINDINGS. Примеры: ключ — `username`, а не `id` → становятся обязательными стражи PITFALLS 6/14 и политика коллизий (C1, C12); `description` слишком короткий → срок храним в tag/`expireAt`; DNS не сопоставим с `user` → DNS остаётся глобальным (C9, уже рекомендация).
  - Если ломается сама модель, Claude останавливается (`checkpoint:decision`) и спрашивает. Это случаи: per-squad DIRECT не закрывает rebinding или sentinel не работает; разрыв при рестарте больше ~10 с (D-10); 1k не проходит и лимит тела не настраивается (D-12); Samba AD не поддерживает нужные фильтры; disable в Panel не рвёт живые сессии (бьёт по «отключается сразу» в ADS-04).
- **D-08:** **Итог** записывается в `06-FINDINGS.md`. По каждому пункту (C1, C3, C4/sentinel, C7, C9, C10, C5, вторичные): исходное допущение, доказательство со ссылкой на CI-ран и артефакт, вывод, решение и что меняется в фазах 7–9. Изменения дизайна вносятся в `ROADMAP.md`, `REQUIREMENTS.md` и `.planning/research/SUMMARY.md` (раздел конфликтов) там, где они затронуты. Ключевые решения дублируются в `STATE.md` → Decisions.
- **D-09:** **Пины без тихого подъёма.** Если спайк упирается в баг запиненной версии, а в более новой он исправлен, нужен `checkpoint:decision` у пользователя (тот же принцип, что в фазе 2 для пары subscription-page/backend). Сравнительный прогон на другой версии через inputs (D-06) допустим как свидетельство.

**Пороги нагрузки и разрыва**
- **D-10:** **Допустимый разрыв** у подключённых клиентов при рестарте Xray из-за изменения LAN-`user`-списка — **до ~10 с**. Сессии рвутся, клиенты переподключаются сами, ограничение описывается в документации (фаза 9, ADOP-07). Если замер даёт больше 10 с, это checkpoint (D-07).
- **D-11:** **Официальный потолок — 1000 пользователей** в LAN-squad'ах. 5k и 20k замеряются только для справки (DSGN-03) и в документации не обещаются. — **Reversibility:** costly — потолок попадает в публичную документацию.
- **D-12:** **Нагрузка:** 1000 реальных пользователей создаются через API Panel и проходят всю цепочку до ноды; заодно проверяется троттлинг Panel. Для 5k и 20k в `user`-списки профиля подставляются синтетические id, замеряется размер тела PATCH и время рестарта Xray.
- **D-13:** **Лимит тела PATCH.** Если профиль на 1k не помещается в лимит backend 3.4.11, а у backend есть настройка лимита через env, роль `panel` выставляет её переменной с запасом на 1k. Это записывается как требование в фазу 7. Если настройки нет — checkpoint.

**Стенд Samba AD**
- **D-14:** **Samba AD DC — контейнер из собственного Containerfile** на пиненном Debian или Ubuntu с пакетом `samba` из дистрибутива; provision идёт при старте. Готовые образы сообщества и третья VM не используются. Где запускать контейнер (Panel-VM или раннер), выбирает планировщик. Этот же Containerfile потом служит фикстурой VM-тира фазы 9 (ADOP-06). — **Reversibility:** costly — фаза 9 строит на нём интеграционный тест.
- **D-15:** **Объём проверок на Samba**, кроме двух фильтров DSGN-04:
  - LDAPS bind через `python3-ldap` из AppStream EL10 с проверкой CA и отказ при чужом CA;
  - paged results до финального cookie на объёме больше 1000 объектов, чтение `objectGUID` и `accountExpires`;
  - замер времени сборки и provision DC, чтобы понять, укладывается ли фикстура в бюджет VM-тира фазы 9.

### Claude's Discretion
- Имя сценария и workflow, раскладка файлов внутри `extensions/molecule/`.
- Как устроена фикстура DNS-rebinding (подмена ответа LAN-DNS в netns между двумя запросами, отдельный резолвер и т. п.) и измеритель разрыва TCP (долгоживущее соединение через клиент Xray к LAN-хосту).
- Как сценарий читает access-лог ноды для C1 (log level, путь).
- Как проверяется C9 (DNS-запрос с `user`-правилом) и длина `description`.
- Где запускается контейнер Samba (Panel-VM, отдельный rootless-пользователь или раннер) и версия базового образа.
- Как собрать артефакт с замерами (формат JSON, загрузка через `actions/upload-artifact`).

### Deferred Ideas (OUT OF SCOPE)
- **Бэклог (исследование):** можно ли менять LAN `user`-списки без перезапуска Xray (Xray `RoutingService` `AddRule`/`RemoveRule`, иной механизм remnanode). В v1.1 не входит.
- **Отдельная quick-задача (вне фазы 6):** `LogDriver=k8s-file` + `LogOpt=max-size=50m` во всех Quadlet-юнитах v1.0 (отклонение от дефолта `journald`). Проверить зависимости verify/диагностики от `podman logs` и решить, возвращать ли дефолт.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DSGN-01 | Что Xray видит как `email`: `id` или `username` | Источник: `email: user.id.toString()` (backend) и `username: id.toString()` (node API). Живая проверка: строка access-лога `email: <id>` в `/var/log/xray/current` ноды (раздел «C1») |
| DSGN-02 | `user`+`ip` → `DIRECT-<squad>` + `finalRules` + `UseIP` пускает в LAN только членов, в том числе по имени и при rebinding | Семантика `finalRules`/`UseIP` прочитана в `proxy/freedom/freedom.go` Xray v26.11.9; матрица кейсов и фикстура rebinding в разделе «C3» |
| DSGN-03 | Цена изменения `user`-списка: рестарт, разрыв TCP, размер/лимит на 1k/5k/20k | Хэш-проверка рестарта в `internal.service.ts`; лимит тела 100mb прочитан; метод замера в разделе «C7» |
| DSGN-04 | Строки scope'ов токена на 3.4.11; фильтры 1941 и 803 в Samba AD | Формат scope'ов выведен из `scope.ts`/`controllers-info.ts`; Samba: известная регрессия bug 15515, фикстура в разделе «Samba AD» |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

- Общение с пользователем на русском; код, пути, термины и промпты субагентов на английском (`response_language: "ru"`).
- Платформа: Rocky/Alma Linux 10 (в спайке только AlmaLinux 10, D-04), SELinux **enforcing** обязателен; `SecurityLabelDisable`, `--privileged`, `setenforce 0` запрещены для продуктовых юнитов. ~~Фикстуры (Samba) на одноразовой VM могут просить `AddCapability`, но это записывается как отступление фикстуры, а не продукта.~~ **SUPERSEDED by D-16 (2026-12-07):** фикстура Samba запускается rootless без добавленных capabilities; `AddCapability`/root podman для неё — только по ответу пользователя на `checkpoint:decision` плана 06-08 Task 4 (тогда записывается как отступление фикстуры, а не продукта).
- Рантайм: rootless Podman + Quadlet; Docker запрещён.
- Идемпотентность, Molecule + CI, ansible-lint; новые YAML должны проходить `ansible-lint` profile `production` и `yamllint` (в репо цепочка lint живёт в `.github/workflows/lint.yml`).
- Публичность: фикстурные пароли/токены помечать как в репо (`# xvpn-test-fixture: non-secret`), иначе gitleaks (`gate.yml`, запуск на каждый push) красит CI.
- Любые правки репо идут через GSD-команды; пуши планов идут напрямую в `origin/main` + ci_watch (память пользователя).

## Summary

Исходники подтверждают почти все допущения дизайна без запуска, поэтому спайк нужен как доказательство на живой системе, а не как разведка. **C1:** Xray `email` = `user.id.toString()` [VERIFIED backend `xray-config.validator.ts:236,251`, `add-user-to-node.handler.ts:66`]; **C7:** `PATCH /api/config-profiles` с `config` всегда ведёт к `startAllNodesByProfile`, нода рестартует Xray при смене хэша «пустого конфига» (всё, кроме списков клиентов inbound'ов; routing входит) [VERIFIED `config-profile.service.ts:213-220`, `internal.service.ts:99-110`]; **C9:** DNS-запросы Xray диспетчеризуются с `session.Inbound{Tag: c.tag}` без `User`, поэтому `user`-правило их не ловит [VERIFIED `app/dns/nameserver.go:184`]; **C3:** `finalRules` — упорядоченный first-match список, `allow` просто останавливает перебор до встроенного блока приватных диапазонов; блок проверяется по IP из `UseIP`-резолва до дозвона **и повторно по реальному `RemoteAddr` после дозвона** [VERIFIED `freedom.go:182-194, 289-390`]. Это закрывает TOCTOU rebinding на уровне Xray, но живой тест обязан показать это на 26.11.9 в узле.

Четыре находки меняют формулировки SUMMARY и должны попасть в планирование. (1) **Лимит тела PATCH не 100 KB, а 100 MB** (`json({ limit: '100mb' })`), у ноды 1000 MB; лимит 64 KB только на `/api/auth`. Настройки через env нет и не нужна, D-13 по факту закрыт, ожидаемый checkpoint «лимит» не возникнет (замер всё равно записать). (2) **disable, скорее всего, не рвёт живые сессии**: ноде для этого нужен `CAP_NET_ADMIN` (`sockdestroy`), а в `remnanode.container.j2` v1.0 нет `AddCapability`; в rootless с `Network=host` даже при добавленной capability netlink-SOCK_DESTROY по host-netns, вероятно, не пройдёт. Планировщику надо заранее заложить `checkpoint:decision` с готовыми вариантами. (3) **Samba bug 15515** (регрессия `LDAP_MATCHING_RULE_IN_CHAIN` после CVE-2023-0614, статус NEW, затронуты 4.18.x; Debian 13 даёт 4.22.11) — фильтр 1941 на выбранной версии должен быть проверен на дереве с «обычными» ACL и с одним OU с ограничивающим ACL (негативный control). (4) **Throttler в backend 3.4.11 не найден**, значит «троттлинг Panel» (D-12) — не риск, а проверка отсутствия 429.

Живые прогоны дорогие (VM-тир ~60–90 мин), поэтому сценарий должен быть собран из независимых «частей» с input `parts`, JSON-артефактом в `always`-блоке и всей тяжёлой логикой в stdlib-Python хелперах (а не в Ansible-циклах из 1000 `uri`).

**Primary recommendation:** Один новый сценарий `extensions/molecule/spike-v11` (test_sequence: destroy, create, prepare, converge, verify, destroy; БЕЗ idempotence/side_effect), `prepare` переиспользует `../node-vm/prepare.yml` через `import_playbook` и добавляет подсети/DNS/стрим-сервер, `verify` раскладывает спайк по независимым частям `c1,c3,c7,c10,secondary,samba`, замеры пишет JSON в `/var/lib/xvpn-spike/` и тянет на контроллер; workflow `molecule-spike-v11.yml` только `workflow_dispatch`; результаты — в `06-FINDINGS.md` с заранее расписанными checkpoint'ами (disable, Samba 1941, разрыв >10 с).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Ключ клиента Xray (`email`) | Panel backend (генерирует конфиг) | Node/Xray (access-лог) | Backend пишет `email` в `settings.clients`; Xray на ноде лишь использует его |
| Правила `user`+`ip` → `DIRECT-<squad>`, `finalRules` | Node/Xray (routing + freedom) | Panel (хранит профиль) | Решение о пропуске принимает Xray на ноде; Panel только хранит и пушит JSON |
| Рестарт Xray при смене `user`-списка | Node (`isNeedRestartCore`, s6) | Panel (инициирует `startAllNodesByProfile`) | Хэш и решение о рестарте на ноде |
| Лимит тела PATCH | Panel backend (Express `json`) | Reverse proxy (в спайке не участвует: вызовы на `127.0.0.1:3000`) | Лимит middleware `http-pipeline.ts` |
| Scope'ы API-токена | Panel backend (`ScopesGuard`) | — | Каталог строится из декораторов контроллеров при старте |
| Disable-пользователя и сброс сессий | Panel (событие) → Node/handler (gRPC `removeUser`, `DropConnectionsEvent`) | Ядро Linux (SOCK_DESTROY, нужен CAP_NET_ADMIN) | Фактический обрыв сокетов делает нода при наличии capability |
| Фикстура Samba AD DC и LDAPS-клиент | Panel-VM (контейнер DC + `python3-ldap` на хосте) | Раннер (только сборка артефактов) | Клиент фазы 9 тоже живёт на Panel-хосте; ту же топологию проверяет фикстура |
| Фикстуры rebinding и измеритель разрыва | Node-VM (netns `xvpn-lan`: DNS-стаб, стрим-сервер) | Panel-VM (клиент Xray, SOCKS-измеритель) | Совпадает с расположением LAN-хоста и клиента в `node-vm` |

## Standard Stack

### Core (всё уже в репо или в дистрибутиве; новых пакетов нет)

| Component | Version | Purpose | Why Standard |
|-----------|---------|---------|--------------|
| Molecule `vagrant`+libvirt, box `almalinux/10` 10.2.20260914 | как в `node-vm` | Два SELinux-enforcing VM | Уже работает в `molecule-node-vm.yml` [VERIFIED: extensions/molecule/node-vm/molecule.yml] |
| Pinned Xray client zip v26.11.9 (sha256 в prepare) | v26.11.9 | Клиент на Panel-VM | Совпадает с Xray в `remnawave/node` 3.4.6: `ARG XRAY_CORE_VERSION=v26.11.9` [VERIFIED: node `docker/Dockerfile:23`] |
| Python 3.12 stdlib (`urllib`, `socket`, `json`, `argparse`) | EL10 AppStream | Хелперы: API-клиент, генератор профиля, SOCKS5-измеритель, DNS-стаб | Тот же приём, что `xvpn_lan_dns.py`; ноль зависимостей на VM |
| `python3-ldap` (RPM) | 3.4.7-1.el10 | LDAPS-клиент пробы D-15 | Тот же стек, что у будущей синхронизации [CITED: .planning/research/SUMMARY.md, mirror Rocky 10; на AlmaLinux 10 проверить `dnf info`] |
| Samba из Debian trixie | `2:4.22.11+dfsg-0+deb13u1` (stable на 2026-12-07) | DC-фикстура | [VERIFIED: sources.debian.org API]; база `docker.io/library/debian:13-slim` / `trixie-20261123-slim` [VERIFIED: Docker Hub API] |

### Supporting

| Component | Version | Purpose | When to Use |
|-----------|---------|---------|-------------|
| Pebble issuer root `/var/lib/xvpn-molecule/pebble-issuer-root.pem` | из `node-vm/prepare.yml` | Готовый «чужой CA» для негатива LDAPS | Негатив D-15 без создания второго CA [VERIFIED: prepare.yml] |
| `actions/upload-artifact` | пин как в workflow (`cf430e03…`, v7.0.2) | JSON-артефакт замеров | Всегда `if: always()` |
| `extensions/molecule/diagnostics/collect.yml` | как есть | Диагностика при падении | Подключить тем же шагом, что в `molecule-node-vm.yml` |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| 1000 `ansible.builtin.uri` в цикле | Python-хелпер с `urllib` | Цикл Ansible на 1000 задач медленный и шумный; хелпер делает 1000 POST за секунды [ASSUMED по опыту] |
| Samba на раннере | Samba на Panel-VM | Раннер→VM по libvirt-мосту усложняет сеть и не повторяет топологию фазы 9; рекомендуем Panel-VM |
| Свой CA openssl | Автосертификат Samba (`/var/lib/samba/private/tls/{ca,cert,key}.pem`) | Автосертификат проще; наличие SAN с FQDN [ASSUMED], запасной путь — openssl CA |
| Расширить `xvpn_lan_dns.py` флагом `--cycle` | Новый файл `xvpn_spike_dns.py` | Существующий стаб использует и `selfsteal.yml`, и `node-vm`; новый файл не рискует v1.0 (рекомендуется) |

**Installation (на VM, в prepare):** `dnf install -y python3-ldap podman` (podman уже ставит роль; для спайка достаточно, `podman build` под root на Panel-VM).

## Package Legitimacy Audit

Фаза ставит **только пакеты дистрибутивов** (`python3-ldap` через dnf на AlmaLinux 10; `samba`, `krb5-user`, `ldb-tools`, `ldap-utils`, `openssl` через apt в Debian-контейнере). npm/PyPI/crates-пакетов нет, `gsd_run query package-legitimacy check` неприменим (он про реестры npm/pypi/crates). Дистрибутивные RPM/DEB подписаны ключами дистрибутивов. Единственный pip-подобный артефакт — `xray-typed` (npm) я скачал только для чтения `sortXrayConfig` в песочнице, в продукт он не попадает.

| Package | Registry | Verdict | Disposition |
|---------|----------|---------|-------------|
| python3-ldap | AlmaLinux AppStream (RPM) | n/a (distro) | Approved |
| samba (+ ldb-tools, ldap-utils, krb5-user) | Debian 13 main (DEB) | n/a (distro) | Approved; версию пинить в Containerfile |

## Architecture Patterns

### System Architecture Diagram

```
 workflow_dispatch (inputs: backend_version, node_version, parts, load_users)
        |
        v
 GitHub runner ubuntu-24.04 (KVM) -- molecule test -s spike-v11 --destroy=never
        |
        +--> create: VM "panel" (4 GiB) + VM "node" (2 GiB), AlmaLinux 10, SELinux enforcing
        +--> prepare: import ../node-vm/prepare.yml  (Pebble, Xray client zip, netns xvpn-lan,
        |             LAN host 10.77.0.2/10.78.0.2, DNS stub 10.77.0.2:53, own addr 198.51.100.20)
        |             + spike additions: 3rd subnet 10.79.0.0/24, switchable DNS stub, TCP stream
        |               server in netns, python3-ldap, Samba image build (panel VM)
        +--> converge: playbooks/site.yml with spike vars (image pins from inputs, LAN mode of v1.0)
        |
        +--> verify (each part independent, JSON to /var/lib/xvpn-spike/<part>.json, always fetched):
        |
        |   [c1]  create users (python helper, Panel API, bootstrap token)
        |            -> client Xray (Panel VM): N socks inbounds -> N vless outbounds (one per user)
        |            -> VLESS Reality :443 -> node Xray -> LAN host
        |            -> read node access log (podman exec remnanode cat /var/log/xray/current):
        |               assert  "email: <id>" ; control: rule user:[<username>] does NOT match
        |
        |   [c3]  PATCH full profile (raw API): per-squad freedom outbounds DIRECT-A/B/N,
        |         rules [own BLOCK, ruleA, ruleB, ruleN(sentinel), blocked-CIDR BLOCK]
        |            -> matrix: member A/B, non-member, sentinel-squad member x (IP, name, rebind)
        |            -> mutation control: user:[] rule fails open (profile variant, test only)
        |
        |   [c7]  PATCH identical (no restart)  vs  PATCH user-list only (restart) -> logs,
        |         long-lived stream through client: gap meter (drop ts, first new connect ts)
        |         1k real users -> PATCH; 5k/20k synthetic ids -> body size, PATCH time, restart time
        |
        |   [c10] GET /api/tokens/scopes (admin JWT) ; POST /api/tokens with sync scope set ;
        |         replay every sync call with the scoped token (+ negative: nodes:read -> 403)
        |
        |   [secondary] disable with live stream (with / without NET_ADMIN drop-in);
        |               description length (200/2000 chars); ruleTag round-trip; C9 DNS probe
        |
        |   [samba] podman build (time) ; start DC ; provision (time) ; LDAPS with own CA ;
        |           foreign CA rejected ; filters 1941 / 803 ; 1200 users paged ; objectGUID, accountExpires
        v
 artifact: spike-v11-results-<run>/ (JSON per part + node access-log excerpts + diagnostics on failure)
        v
 06-FINDINGS.md  -->  ROADMAP.md / REQUIREMENTS.md / research/SUMMARY.md / STATE.md edits
```

### Recommended Project Structure

```
extensions/molecule/spike-v11/
├── molecule.yml            # clone of node-vm/molecule.yml, XVPN_SPIKE_* env names, sequence without idempotence/side_effect
├── prepare.yml             # import_playbook ../node-vm/prepare.yml + spike additions
├── converge.yml            # site.yml with vars/spike.yml (image pins from env, v1.0 LAN mode)
├── verify.yml              # includes one tasks file per part, block/rescue/always, JSON fetch
├── vars/spike.yml          # node-vm vars + xvpn_panel_backend_image / xvpn_node_image from env
└── tasks/                  # c1.yml c3.yml c7.yml c10.yml secondary.yml samba.yml
extensions/molecule/shared/files/
├── xvpn_spike_panel.py     # Panel API helper (JWT login, create N users, list ids, GET/PATCH profile, tokens)
├── xvpn_spike_profile.py   # builds the spike profile from the stored one (+ N synthetic ids)
├── xvpn_spike_stream.py    # in netns: TCP stream server; on Panel VM: SOCKS5 client + gap meter (JSON out)
├── xvpn_spike_dns.py       # DNS stub with --cycle name=ip1,ip2 (per-A-query counter), query log
└── xvpn_spike_ldap.py      # python-ldap probes (bind, filters, paging)
extensions/molecule/shared/samba-ad/Containerfile   # reusable by Phase 9 (ADOP-06)
.github/workflows/molecule-spike-v11.yml            # workflow_dispatch only
```

`import_playbook ../node-vm/prepare.yml` оставляет `node-vm` нетронутым (D-01); `converge.yml` нужна своя копия (около 60 строк): `include_vars` у `node-vm/converge.yml` резолвится относительно его каталога и не подхватит спайковые пины.

### Pattern 1: Сырой PATCH профиля (D-05) — GET, мутация, PATCH целиком

**What:** прочитать сохранённый профиль (`GET /api/config-profiles/{uuid}`), сохранить `privateKey`/`shortIds` inbound'а, подменить `outbounds` и `routing.rules`, отправить `PATCH /api/config-profiles` с `{uuid, config}`. Роли v1.0 больше не запускаются, поэтому `enforce_own_and_lan` не откатит профиль (поэтому **в test_sequence нет `idempotence`/`side_effect`**: повторный converge вернул бы профиль к форме v1.0 и вызвал бы лишний рестарт).
**When to use:** все части c3/c7.
**Example (форма из репо, ключи v1.0 в профиле):**
```json
// Source: roles/node/templates/config-profile.json.j2 (форма LAN-режима v1.0); per-squad расширение по SUMMARY C3
"outbounds": [
  {"tag": "DIRECT", "protocol": "freedom", "settings": {"domainStrategy": "UseIP", "finalRules": [{"action": "block", "ip": ["<own>"]}]}},
  {"tag": "DIRECT-lan-a", "protocol": "freedom", "settings": {"domainStrategy": "UseIP", "finalRules": [{"action": "block", "ip": ["<own>"]}, {"action": "allow", "ip": ["10.77.0.0/24"]}]}},
  {"tag": "BLOCK", "protocol": "blackhole"}
],
"routing": {"domainStrategy": "IPIfNonMatch", "rules": [
  {"type": "field", "ip": ["<own>"], "outboundTag": "BLOCK"},
  {"type": "field", "ruleTag": "xvpn-lan:lan-a", "user": ["<id>"], "ip": ["10.77.0.0/24"], "outboundTag": "DIRECT-lan-a"},
  {"type": "field", "ip": ["127.0.0.0/8", "10.0.0.0/8", "..."], "outboundTag": "BLOCK"}
]}
```
Профиль v1.0 сегодня: `{"tag": "DIRECT", ..."domainStrategy": "UseIP", "finalRules": [{"action": "block", "ip": own}, {"action": "allow", "ip": lan_cidrs}]}` [VERIFIED: config-profile.json.j2, строка с `"tag": "DIRECT"`]. Дефолтный DIRECT в per-squad форме держит только `block own` (SUMMARY C3).

### Pattern 2: Один клиентский Xray на все тестовые роли

**What:** на Panel-VM один процесс `/opt/xray/xray` с N SOCKS-inbound'ами (порты 10801…) и N VLESS-outbound'ами (по одному на пользователя; `id` = `vlessUuid` из ответа `POST /api/users`) + правила `inboundTag → outboundTag`. Роли «член A», «член B», «не член», «член sentinel-squad'а», «пользователь с `user: []`-контролем» различаются только портом SOCKS. Существующий паттерн один пользователь/один порт 10808 из `verify_client.yml` [VERIFIED: verify_client.yml, блок `write the client config`] масштабируется на N.
**Why:** не нужен подписочный парсинг для каждого пользователя; `vlessUuid` и `id` возвращает создание пользователя (`id: z.number()`, `vlessUuid: z.guid()` [VERIFIED: libs/contract/models/users.schema.ts:6,20]). Параметры Reality (`pbk`, `sid`, `sni`, `fp`) берутся один раз из подписки служебного пользователя, как сегодня в `verify_client.yml`.

### Pattern 3: Фикстура DNS-rebinding

**What:** новый UDP-стаб `xvpn_spike_dns.py` в netns `xvpn-lan` на 10.77.0.2:53 вместо `xvpn_lan_dns.py` (на время спайка — остановить старый юнит, тот же listen). Флаг `--cycle name=ip1,ip2,...`: каждый **A-запрос** к имени возвращает следующий адрес по кругу (AAAA — пустой NOERROR и счётчик не двигает), TTL 0–1, лог запросов как в существующем стабе. Для детерминизма в профиле спайка ставится `"dns": {"disableCache": true, ...}` [VERIFIED ключ существует: Xray `infra/conf/dns.go:31`], иначе второй lookup попадёт в кэш Xray.
**Схема имён (рекомендация):**

| Имя | Ответы по кругу | Что проверяет |
|-----|------------------|----------------|
| `fileserver-a.corp.test` | 10.77.0.2 | позитив по имени, squad A |
| `fileserver-b.corp.test` | 10.78.0.2 | позитив по имени, squad B |
| `rebind-ab.corp.test` | 10.77.0.2, 10.78.0.2 | член A: routing увидел A, дозвон ушёл в B → `finalRules` A блокируют |
| `rebind-pub-lan.corp.test` | 203.0.113.9, 10.77.0.2 | не член: routing видит «публичный» (TEST-NET-3 не в blocked CIDR), дозвон в LAN → дефолтный `DIRECT` блокирует (IN-01 v1.0) |
| `rebind-own.corp.test` | 10.77.0.2, 10.77.0.1 | член A: второй ответ внутри CIDR A, но это own-адрес ноды → `block own` стоит перед `allow` |
| `rebind-sentinel.corp.test` | 10.79.0.2 | sentinel-squad: имя в его CIDR, членов нет → не пускает никого |

203.0.113.0/24 не входит в `xvpn_node_blocked_cidrs` [VERIFIED: roles/node/vars/main.yml:28-39], поэтому первый ответ проходит routing и попадает в дефолтный DIRECT.

### Pattern 4: Измеритель разрыва TCP

**What:** в netns `xvpn-lan` стрим-сервер (stdlib, юнит с `NetworkNamespacePath=/run/netns/xvpn-lan`, как LAN-юниты в prepare — `ip netns exec` в SELinux-домене `ifconfig_t` не может bind, [VERIFIED: комментарий в prepare.yml]) шлёт строку `seq,ts` каждые 100 мс. Клиент-измеритель на Panel-VM открывает SOCKS5 CONNECT на 10.77.0.2:порт через клиентский Xray члена squad'а (Vision: тот же путь, что у реального клиента), пишет в JSON: `t_start`, `t_last_byte`, `t_eof_or_reset`, затем цикл повторного CONNECT каждые 100 мс до первой строки данных: `t_first_ok_after`. Разрыв = `t_first_ok_after - t_last_byte`. Параллельно хелпер пишет `t_patch_sent`, `t_patch_returned`; рестарт ноды подтверждается строками журнала `remnanode` (`podman logs`), см. C7.
Системные часы: измеритель и PATCH работают на одной VM (Panel), рестарт на node; расхождение часов исключается тем, что все метки берутся на Panel-VM.

### Anti-Patterns to Avoid

- **Раундтрип профиля через Jinja/`uri` на 20k id:** строить профиль и тело PATCH одним Python-хелпером.
- **Включать `idempotence` и `side_effect`:** вернут профиль v1.0 и сорвут измерения (см. Pattern 1).
- **Ассертить пороги замеров (D-03):** время рестарта и разрыв только в JSON; единственное исключение — бинарные допущения.
- **Читать access-лог через `podman logs`:** лог Xray идёт в s6-log, а не в stdout контейнера (см. C1).
- **Менять роли/шаблоны v1.0 или `shared/*` существующих сценариев ради спайка:** D-01/D-05; новые файлы рядом.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| TLS-удостоверение DC | Свой разбор сертификатов | Автосертификат Samba или `openssl req` + `tls cafile/certfile/keyfile` в `smb.conf` | Samba генерирует `ca.pem/cert.pem/key.pem` сам [ASSUMED по поведению provision; проверить `ls /var/lib/samba/private/tls`] |
| Массовое создание 1200 AD-пользователей | Цикл `samba-tool user create` | Пакетный `ldapadd`/`add_s` по LDAPS (пользователи без пароля, `userAccountControl: 514`) | `samba-tool` по одному пользователю очень медленный [ASSUMED] |
| LDAP paged results | Свой курсор | `ldap.controls.SimplePagedResultsControl` до пустого cookie | Уже решено в python-ldap, тот же код пойдёт в фазу 8 |
| Журнал замеров | Парсинг stdout Ansible | JSON-файл на VM + `fetch` + `upload-artifact` | D-03 |
| Сборка профиля с `ruleTag` | Правка вручную | Тот же генератор `xvpn_spike_profile.py` в c3 и c7 | Один код для всех частей, переиспользуется в фазе 7 как референс формы |

**Key insight:** вся ценность спайка в данных, поэтому код должен быть минимальным и детерминированным: stdlib-хелперы, JSON-вывод, никаких новых зависимостей.

## Runtime State Inventory

Не применимо: фаза не переименовывает и не мигрирует ничего (rename/refactor нет). Спайк создаёт состояние (пользователи, профиль, токен, контейнер DC) только на одноразовых VM, которые уничтожаются.

## Подробные находки по пунктам спайка

### C1 / DSGN-01: ключ клиента

- **Источник (HIGH):** `email: user.id.toString()` для `vless` в `addUsersToInbound` [VERIFIED: backend `src/common/helpers/xray-config/xray-config.validator.ts:251`, строка `email: user.id.toString(),`]; живое добавление пользователя: `username: id.toString(),` [VERIFIED: `src/modules/nodes/events/add-user-to-node/add-user-to-node.handler.ts:66`]. `UserMatcher.Apply` сравнивает `ctx.GetUser()` с элементами `user` точным строковым равенством, `regexp:` — отдельно; пустой email → `false` [VERIFIED: Xray `app/router/condition.go:158-200`].
- **Где смотреть живой email:** в профиле v1.0 есть блок `log` (`"log": {"loglevel": "warning"}`), значит access-лог включён «Console» (`AccessLogType: log.LogType_Console` при наличии блока `log` и пустом `access`) [VERIFIED: Xray `infra/conf/log.go:28-40`]; loglevel на access не влияет. Строка имеет вид `from … accepted … [inbound >> outbound] email: <id>` [VERIFIED: `common/log/access.go:27-56`: `" email: "`]. Xray на ноде запущен под s6 (`rw-core … 2>&1`), вывод попадает в `s6-log -b n0 s10485760 /var/log/xray`, то есть в файл `/var/log/xray/current` **внутри контейнера** с ротацией 10 МБ без архивов [VERIFIED: node `docker/rootfs/etc/s6-overlay/s6-rc.d/xray/run`, `…/xray-log/run`; `xray.service.ts:36` `XRAY_LOG_FILE = '/var/log/xray/current'`]. Чтение: `podman exec remnanode tail -n 200 /var/log/xray/current` от пользователя `rw-node` с `XDG_RUNTIME_DIR=/run/user/<uid>` (паттерн из `converge.yml`: `become_user: rw-node`, `systemctl --user show …`). Перед нагрузкой на 1k читать лог сразу после теста (10 МБ ротируются, архивов нет). Формат строк s6-log с TAI64N-префиксом (`@4000…`) [ASSUMED до первого прогона].
- **Ассерты (бинарные):** (1) свежесозданный пользователь U с id=N выходит через клиент → в логе есть `email: N`, и **нет** `email: <username>`; (2) правило `user:["N"]` → `DIRECT-x` срабатывает (в строке `>> DIRECT-x`); (3) контроль: правило `user:["<username>"]` для того же пользователя не срабатывает; (4) пользователь, удалённый и созданный заново с тем же username, получает **другой** id, и старое правило его не ловит (последствия «повторное использование имени»); (5) переименование: username не меняется через API (PATCH принимает `username` как селектор) [CITED: SUMMARY F2; в спайке достаточно assert, что `PATCH /api/users` с новым значением не меняет `username`, либо зафиксировать как не проверявшееся].
- **Ожидание:** `id`. Фолбэк при `username`: D-07 (авто).

### C3 / DSGN-02: per-squad DIRECT, finalRules, UseIP, rebinding

Прочитанная семантика Xray v26.11.9 (`proxy/freedom/freedom.go`), от которой зависит дизайн тестов:
1. `matchFinalRule` идёт по `finalRules` по порядку, **первое совпадение выигрывает** (в том числе `allow`), после них проверяется встроенное `defaultRule`; для inbound `vless` оно блокирует приватные диапазоны [VERIFIED: строки 165-195, `case "vless", …: return defaultBlockPrivateRule`]. Поэтому `[block own, allow squad CIDRs]` открывает ровно CIDR squad'а, остальные приватные диапазоны блокирует дефолт.
2. Для доменной цели при `domainStrategy: UseIP` Xray резолвит имя (`internet.LookupForIP`) и проверяет **все** адреса до дозвона [VERIFIED: строки 321-336], затем **после дозвона** проверяет `conn.RemoteAddr()` ещё раз («pre-check may fail or dialer may select another IP») [VERIFIED: строки 380-385]. Это и есть защита от rebinding между резолвом и connect.
3. `finalRules` игнорируются, если на freedom стоит `sockopt.dialerProxy` [VERIFIED: строки 199-201] — в спайке не использовать.
4. Routing: `domainStrategy: IPIfNonMatch` сначала перебирает правила без резолва, затем один раз резолвит и перебирает **все правила заново** [VERIFIED: `app/router/router.go:201-232`]; правило с `user`+`ip` — AND условий, поэтому для имени сработает только на втором проходе.
5. Пустой `user` отключает условие, правило становится ip-only (fail-open) [CITED: SUMMARY F4/C4 из `app/router/config.go`; в этой сессии файл не перечитывался]. Sentinel `xvpn:noone` — обычная строка без префикса `regexp:` [VERIFIED: `condition.go:163-178`], совпасть с числовым email не может.
6. Нода добавляет **первым** правилом свой `REMNAWAVE_API` и отфильтровывает пользовательские правила с этим outboundTag; при включённом torrent-blocker вставляет ещё правило [VERIFIED: node `src/common/utils/generate-api-config.ts`]. Индексы «правило 0/1» в ассертах не использовать, искать по `ruleTag`/outboundTag.

**Матрица кейсов (жёсткие assert; единица = (роль, цель)):**

| Роль | IP LAN-A | IP LAN-B | Имя A | Имя B | rebind-ab | rebind-pub-lan | rebind-own | IP/имя sentinel-подсети 10.79 | Интернет |
|------|----------|----------|-------|-------|-----------|----------------|------------|-------------------------------|----------|
| член A | пускает | блок | пускает | блок | блок | блок | блок | блок | пускает |
| член B | блок | пускает | блок | пускает | блок | блок | блок | блок | пускает |
| не член | блок | блок | блок | блок | блок | блок | блок | блок | пускает |
| член sentinel-squad'а (только `xvpn:noone` в списке; пользователь в списках A/B не состоит) | = «не член» | | | | | | | блок | пускает |

Интернет — через стабильную цель из `verify_client.yml` (github.com/kernel.org) либо через TEST-NET-алиас на ноде, если CI-сеть без выхода (в `node-vm` выход во внешний интернет уже используется).
**Положительный контроль чувствительности теста (mutation):** отдельный PATCH-вариант с `user: []` на правиле A → не-член **должен** пройти в LAN-A. Если не прошёл, значит либо тест слеп, либо Xray изменил семантику; записать как результат C4. После контроля вернуть профиль.
**Доказательство «по access-логу»:** для позитивов проверять в строке лога `>> DIRECT-<squad>` и `email: <id>`, для негативов — что строка есть с `>> BLOCK` или DIRECT-блокировка (в логе `freedom` пишет Warning через `blockedRule.log`) [VERIFIED: `freedom.go:234-250` существует метод `log`; формат строки не читался].
Дополнительно: `curl --socks5-hostname` ждёт rc; негативы по правилам v1.0 (`item.rc not in [7, 97]`, нет маркера `xvpn-lan-host-ok`) — готовый образец в `verify_client.yml` [VERIFIED: блок `assert the private destinations are blocked`].

### C4 / sentinel

Отдельного теста сверх C3 два: (1) sentinel-squad в профиле с подсетью 10.79.0.0/24 не пускает никого (в матрице); (2) контроль `user: []` (выше). Дополнительно проверить **Panel round-trip**: `PATCH` → `GET` возвращает правило с `ruleTag`, `user` с `xvpn:noone`, порядок правил и массива `user` без изменений [Panel хранит конфиг как `z.looseObject({})`, сортирует только ключи верхнего уровня: `sortXrayConfig` из `xray-typed@1.2.3` переупорядочивает лишь `XRAY_CONFIG_KEY_ORDER` верхнего уровня; VERIFIED чтением `dist/xray-config.js`].

### C7 / DSGN-03: рестарт и цена

- **Рестарт (источник):** `PATCH /api/config-profiles` с `config` вызывает `startAllNodesByProfile` [VERIFIED: `config-profile.service.ts:213-220`]. Backend считает `configHash = config.getConfigHash()` по конфигу после `cleanInboundClients(true)` и **до** подстановки пользователей (`emptyConfig`) [VERIFIED: `get-prepared-config-with-users.handler.ts:56-66`]. Хэш: `hasher({ trim: true, sort: false })` [VERIFIED: `xray-config.validator.ts:87-90`]. Нода рестартует Xray, если `incomingHashes.emptyConfig !== this.emptyConfigHash` [VERIFIED: `internal.service.ts:99-110`], иначе пишет «Xray Core configuration is up-to-date - no restart required». Список `user` внутри `routing.rules` — часть «пустого конфига», значит **любое** изменение `user`-списка (включая перестановку, `sort: false`) = рестарт; идентичный PATCH = нет рестарта. Строки журнала ноды для ассертов: `Detected changes in Xray Core base configuration` (рестарт) и `Xray Core configuration is up-to-date - no restart required` (нет) [VERIFIED: те же строки в `internal.service.ts`]. Читать `podman logs remnanode` (драйвер `k8s-file`, это логи NestJS ноды, не Xray) — отдельно от access-лога.
- **Ассерты (бинарные):** (a) identical PATCH → «no restart required»; (b) PATCH с изменённым только `user` → «Detected changes…»; (c) перестановка ids при том же наборе → рестарт (подтверждает требование сортировать списки в `lan_rules.py`; фиксируется как требование фазы 7).
- **Замеры (JSON, без порогов):** `t_patch_sent`, `t_patch_returned`, `t_restart_logged` (метка строки нода-лога), `t_port_ready` (первый успешный TCP-connect к `node:443` с Panel-VM, цикл 100 мс), `gap_ms` долгоживущего стрима, `profile_json_bytes` (длина тела PATCH), `config_hash_before/after`. Для 1k: реальные пользователи (D-12); для 5k/20k: синтетические числовые id (например 10_000_001…) в `user` одного правила; сравнить `profile_json_bytes`, время PATCH, время рестарта.
- **Лимит тела (D-13 закрывается источником):** `app.use(json({ limit: '100mb', inflate: false }))` [VERIFIED: backend `src/common/utils/startup-app/http-pipeline.ts:97`]; для `/api/auth` — 64 KiB (`AUTH_BODY_LIMIT_BYTES = 64 * 1024`, строка 26), для подписки 0; у ноды `limit: '1000mb'` [VERIFIED: node `src/main.ts:103-104`]. Через env лимит не настраивается (в коде нет чтения env для этого). SUMMARY («100 KB по умолчанию, может понадобиться поднять») **устарел**. Вывод для фазы 7: на 20k ids (~7-8 байт на id, порядка 150–200 КБ) лимит не создаёт проблем; роль `panel` ничего выставлять не должна. Живой замер всё равно записать. Ограничение сверху задают не лимиты тела, а время рестарта/парсинга Xray и линейный перебор `[]string` в `UserMatcher` на каждое соединение [VERIFIED: `condition.go:185-199`]; зафиксировать, что официальный потолок 1000 (D-11) остаётся.
- **Если рестарт Xray не происходит при PATCH user-only:** маловероятно по источнику; тогда это приятный сюрприз, но нужен ассерт, что новое правило реально действует (проверка позитивом).

### C9: DNS и `user`

Источник: DNS-клиент Xray диспетчеризует запросы с контекстом `session.Inbound{Tag: c.tag}` без `User` [VERIFIED: Xray `app/dns/nameserver.go:184`]; `UserMatcher.Apply` при пустом user возвращает `false` [VERIFIED: `condition.go:185-188`]. Значит user-scoped DNS-правило не сработает на запросах самого Xray (C9 → DNS глобальный, как рекомендовано, авто-фолбэк). Живой ассерт дёшев: правило `{user:[id], inboundTag:["xvpn-dns"]}` (или любое с user) для DNS-outbound не получает запрос, а стаб-лог показывает, что запрос пришёл. Фиксируется как подтверждение источника.

### C10 / DSGN-04 (токен)

- **Формат строк (выведен из кода, подтвердить живым `GET /api/tokens/scopes`):** ресурс-wildcard `<resource>:*`, действия `<resource>:read` / `<resource>:write`, эндпоинт `<resource>:<slug>` [VERIFIED: `libs/contract/constants/scopes/scope.ts` — `buildResourceScope = (resource) => \`${resource}:${SCOPE_WILDCARD}\``, `buildActionScope = … \`${resource}:${action}\``, `SCOPE_ACTION = { READ: 'read', WRITE: 'write' }`, `SCOPE_WILDCARD = '*'`]. Имена ресурсов: `users`, `internal-squads`, `config-profiles` [VERIFIED: `libs/contract/api/controllers-info.ts`, поля `resource:`]. Набор для синхронизации: `["users:*", "internal-squads:read", "config-profiles:read", "config-profiles:write"]` (ожидание; точные строки должен подтвердить живой ответ `GET /api/tokens/scopes`, формат ответа `{response:{wildcard, resources:[{resource, resourceScopes, endpoints:[{key,kind,method,path,description}]}]}}` [VERIFIED: `get-scopes.command.ts`]).
- **Проверка прав:** `ScopesGuard` пускает admin-роль всегда, иначе проверяет `*`, `<resource>:*`, `<resource>:<kind>` и `<resource>:<slug>` [VERIFIED: `scopes.guard.ts`]. Эндпоинты, нужные синхронизации: users `create`, `update`, `by-username`, `by-id`, `stream`, `disable`, `enable`, `delete`, `list`; internal-squads `list`; config-profiles `list`, `get`, `update` (PATCH) [VERIFIED: slug'и из `commands/*/**.command.ts`]. Создание и просмотр токенов, `GET /api/tokens/scopes` — **только admin JWT**, не API-токен («Forbidden via "API-key", admin JWT only») [VERIFIED: `get-scopes.command.ts`, `create.command.ts`]. Поэтому спайк логинится как admin (`POST /api/auth/login`, пароль из `panel-secrets.yml`, паттерн `bootstrap.yml`; для `/api/tokens` нужен заголовок `X-Remnawave-Client-Type: browser` [VERIFIED: bootstrap.yml]).
- **Тело создания:** `{ name: 2..30 символов, expiresInDays >= 1, scopes: [...] }` [VERIFIED: `create.command.ts`]. Неверные scope'ы отвергаются валидацией (`findInvalidScopes`) [VERIFIED: `scope-catalog.service.ts`].
- **Ассерты:** (1) каждая строка набора присутствует в `GET /api/tokens/scopes` (иначе токен не создастся, а Panel выдаст 4xx); (2) токен выполняет **каждый** вызов синхронизации: `POST /api/users`, `PATCH /api/users`, `GET /api/users/by-username/…`, `GET /api/users` или `/stream`, `POST …/actions/disable|enable`, `DELETE /api/users/{id}`, `GET /api/internal-squads`, `GET /api/config-profiles`, `PATCH /api/config-profiles`; (3) негатив: тот же токен получает 403 на `GET /api/nodes` и на `POST /api/tokens`; (4) `GET /api/system/metadata` (его вызывает модуль v1.0 с bootstrap-токеном, не синхронизация) — зафиксировать, нужен ли ему scope `system:read` (влияет на stdlib-клиент фазы 8, если тот захочет проверять версию).
- **Прочее:** `tag` — `^[A-Z0-9_]+$`, ≤ 16 символов; `AD_SYNC` (7) подходит [VERIFIED: `create-user.command.ts`]. `username` `^[a-zA-Z0-9_-]+$`, 3–36 [VERIFIED там же]. Метаданных-API `metadata` ресурс существует (`controllers-info.ts`), но дизайн на него не опирается (C11).

### Вторичные вопросы

- **disable и живые сессии (вероятный checkpoint):** `UsersService.disableUser` ставит `DISABLED` и публикует `RemoveUserFromNodeEvent` [VERIFIED: `users.service.ts:396-420`]. Нода в `removeUser` вызывает gRPC `removeUser(tag, username)` и `DropConnectionsEvent(userIps)`, но IP пользователя читаются **только при `capNetAdminAvailable`**, а `DropConnectionsHandler` ничего не делает без `hasCapNetAdmin()` [VERIFIED: node `handler.service.ts:43-48, 208, 219, 459-463`; `drop-connections.handler.ts:20-33`]. В `remnanode.container.j2` v1.0 нет `AddCapability` [VERIFIED: файл; в `roles/` нет `NET_ADMIN`]. Ожидание [ASSUMED]: живая сессия **не** обрывается, новые подключения отклоняются. Тест: стрим члена через клиент → disable → наблюдать 30 с (сессия жива?) + новый CONNECT (отклонён). Вариант B в том же прогоне: drop-in `AddCapability=NET_ADMIN` на `remnanode` (rootless `Network=host`), повтор теста; ожидание [ASSUMED]: обрыва всё равно нет, так как netlink SOCK_DESTROY над host-netns требует прав в `init_user_ns`. Результат определяет формулировку ADS-04 («отключается сразу»); запасные решения для checkpoint: (i) принять «новые подключения запрещены, текущая сессия живёт до реконнекта, `expireAt` не помогает»; (ii) принудительный разрыв через рестарт Xray при disable (цена C7, бьёт всех клиентов ноды); (iii) NET_ADMIN, если он реально работает в rootless.
- **Длина `description`:** Prisma `description String?` [VERIFIED: `prisma/schema.prisma`, модель Users], в `create-user.command.ts` у поля нет `max` [VERIFIED]. Предел практически PostgreSQL text (по умолчанию, 1 ГБ) [ASSUMED о типе столбца: в схеме нет `@db.VarChar`]. Живой ассерт: создать/обновить пользователя с `ad:guid=<36 hex>;off=2026-12-31T23:59:59Z` (≈ 70 символов) и 2000 символов, `GET` возвращает без усечения; проверить также `PATCH /api/users` (схема update не читалась) [ASSUMED]. Фолбэк D-07 не нужен, если ассерт зелёный.
- **Throttling Panel:** `ThrottlerGuard`/`@nestjs/throttler` в исходниках 3.4.11 не найден (grep по `src` и `package.json` без совпадений, кроме внутреннего `throttle-queue.util.ts` для очередей) [ASSUMED из отсутствия совпадений]. Проверка: 1000 последовательных `POST /api/users` без единого 429, замерить время, включая момент, когда нода «догоняет» (последний пользователь подключаем).
- **`ruleTag` round-trip:** см. C4; плюс `ruleTag` на ноде: `generateApiConfig` читает `rule.ruleTag` только для torrent-blocker [VERIFIED: `generate-api-config.ts`], остальное не трогает.
- **Версии как inputs (D-06):** образы задаются `xvpn_panel_backend_image` и `xvpn_node_image` [VERIFIED: roles/panel/defaults/main.yml:17 `docker.io/remnawave/backend:3.4.11`, roles/node/defaults/main.yml:29 `docker.io/remnawave/node:3.4.6`]. **Ограничение:** модули v1.0 отказывают при версии Panel вне серии `3.4` (`SUPPORTED_PANEL_SERIES = "3.4"`; обход `panel_version_check: false`) [VERIFIED: module_utils/remnawave.py:22,142-150]; прогон против другой серии потребует отключить проверку в спайковых vars (и валидатор образа `image_ref_validate.yml`).

### Samba AD DC (DSGN-04, D-14, D-15)

- **Версия:** Debian 13 (trixie) `samba` 2:4.22.11+dfsg-0+deb13u1 [VERIFIED: sources.debian.org], Ubuntu 24.04 — 4.19.5 [VERIFIED: Launchpad API]. Рекомендуется Debian 13 (новее). Пины: тег базы `debian:13-slim` или датированный `trixie-20261123-slim`, `apt-get install samba=<версия>` из зеркала на дату сборки (иначе при выходе обновления пин сломается; для воспроизводимости использовать `snapshot.debian.org` либо записывать установленную версию в артефакт) [ASSUMED о политике пинов apt].
- **Риск 1: bug 15515.** «Regression in LDAP_MATCHING_RULE_IN_CHAIN after CVE-2023-0614 fix»: транзитивный поиск по `1.2.840.113556.1.4.1941` через LDAP возвращает пусто/ошибку, если промежуточный объект (например OU) не проходит проверку доступа; статус NEW, версия 4.18.5, без целевой версии, последний комментарий 2024-12-19 [CITED: https://bugzilla.samba.org/show_bug.cgi?id=15515]. В свежем provision с дефолтными ACL баг обычно не проявляется [ASSUMED]. Тесты спайка: (1) позитив на дереве: пользователь → вложенная группа B → группа A; `(memberOf:1.2.840.113556.1.4.1941:=<DN A>)` возвращает пользователя; (2) контрольный случай: пользователь в OU с ограничивающим ACL; записать, как ведёт себя 4.22.11 (информационно, без падения гейта: боевой AD — Windows, Samba лишь прокси). Если (1) падает, это `checkpoint:decision` (D-07): запасной вариант в дизайне фазы 8 — клиентское раскрытие вложенных групп обходом `member` вместо серверного 1941.
- **Риск 2: provision в контейнере.** Запись `security.NTACL` требует CAP_SYS_ADMIN, в Docker-подобных контейнерах без неё provision/SYSVOL ругается [CITED: https://lists.samba.org/archive/samba/2021-June/236463.html]; обходы: `posix:eadb` в `smb.conf` («не рекомендуется», [CITED: https://wiki.samba.org/index.php/File_System_Support]), `xattr_tdb`/`acl_xattr` через `vfs objects` [CITED: https://lists.samba.org/archive/samba-technical/2022-June/137437.html]. ~~Для фикстуры (SYSVOL не нужен) допустимы: `AddCapability=SYS_ADMIN` на фикстурном контейнере или smb.conf с `posix:eadb`. Решение и обоснование записать (фикстура на одноразовой VM, не продуктовый юнит; в продукте остаётся запрет `--privileged`).~~ (история, не выполнять) **SUPERSEDED by D-16 (2026-12-07):** вариант `AddCapability=SYS_ADMIN` больше не применяется автоматически; фикстура запускается rootless без доп. capabilities с `posix:eadb`/`xattr_tdb`, а при провале provision план 06-08 останавливается на `checkpoint:decision` до любой попытки с root podman или SYS_ADMIN.
- ~~**Топология (рекомендация, на усмотрение планировщика по CONTEXT):** контейнер на Panel-VM под root-owned podman (`podman build` + `podman run`/Quadlet-юнит), `PublishPort=127.0.0.1:636:636` (и `389` для диагностики), `--hostname dc1.corp.test`, запись `127.0.0.1 dc1.corp.test` в `/etc/hosts` VM (проверка CA по имени); клиент `python3 -I xvpn_spike_ldap.py` на хосте с `python3-ldap` из AppStream. Это повторяет топологию фазы 9 (клиент на Panel-хосте, DC по сети) без третьей VM. Rootless под `rw-panel` не рекомендуется для фикстуры (subuid, портов нет проблем, но xattr/capabilities сложнее).~~ (история, не выполнять) **SUPERSEDED by D-16 (2026-12-07):** контейнер на Panel-VM запускается rootless под отдельным непривилегированным пользователем `spk-samba` (subuid/subgid, linger), без root-owned podman и без добавленных capabilities; публикация на `127.0.0.1:10636`/`10389` (порты выше 1024), `--hostname dc1.corp.test`, `127.0.0.1 dc1.corp.test` в `/etc/hosts`, клиент `python3 -I xvpn_spike_ldap.py` на хосте; root podman или SYS_ADMIN только по ответу пользователя на `checkpoint:decision` плана 06-08 Task 4.
- **TLS:** `tls enabled = yes` по умолчанию; Samba создаёт `tls/{ca,cert,key}.pem` в `private/` при первом старте [ASSUMED]. Взять `ca.pem` из контейнера (`podman cp`) как CA клиента. Негатив: тот же сервер, но `OPT_X_TLS_CACERTFILE=/var/lib/xvpn-molecule/pebble-issuer-root.pem` → `ldap.SERVER_DOWN` (assert на исключение и на отсутствие бинда). Python-ldap: `ldap.set_option(ldap.OPT_X_TLS_CACERTFILE, path)`, `ldap.OPT_X_TLS_REQUIRE_CERT = ldap.OPT_X_TLS_DEMAND`, `OPT_X_TLS_NEWCTX = 0` после установки [ASSUMED по типичному использованию python-ldap; сверить с `help(ldap)` на VM].
- **Фильтры (бинарные assert):** дерево: `u-direct` (в группе A), `u-nested` (в группе B ⊂ A), `u-outside`, `u-disabled` (UAC |= 2 через `samba-tool user disable`/`add`-атрибут 514), `u-enabled`. Позитив 1941: поиск пользователей с `(memberOf:1.2.840.113556.1.4.1941:=CN=A,…)` возвращает `{u-direct, u-nested}`, не `u-outside`. Позитив 803: `(userAccountControl:1.2.840.113556.1.4.803:=2)` возвращает ровно `u-disabled`; `(!(userAccountControl:1.2.840.113556.1.4.803:=2))` не содержит его. Комбинация `(&(objectClass=user)(memberOf:1941:=A)(!(UAC:803:=2)))`.
- **Paging (D-15):** 1200 пользователей `u0001…u1200` одним батчем по LDAPS `add_s` (userAccountControl=514, без пароля), затем `SimplePagedResultsControl` с `size=500` до пустого cookie; ассерт: суммарно ≥ 1200 уникальных `objectGUID` (16 байт) и `accountExpires` читается (значения `0` или `9223372036854775807` = «не задан» [CITED: SUMMARY, MS AD docs]); дополнительно записать число записей первой страницы при запросе size=1000 (информативно: поведение Samba против AD MaxPageSize 1000).
- **Тайминги (JSON):** `build_seconds` (`podman build`), `provision_seconds`, `ready_seconds` (до первого успешного LDAPS bind), `bulk_add_seconds`; размер образа. Бюджет VM-тира фазы 9 интерпретирует FINDINGS.
- **Пароли фикстуры:** в репо помечать `# xvpn-test-fixture: non-secret` (паттерн `vars/node-vm.yml`), иначе gitleaks.

## Common Pitfalls

### Pitfall 1: sort:false в хэше — перестановка id перезапускает Xray
**What goes wrong:** повторный PATCH с теми же id в другом порядке меняет `emptyConfig`-хэш и роняет сессии.
**Why:** `hasher({ trim: true, sort: false })` [VERIFIED], порядок массивов значим [ASSUMED семантика `node-object-hash`, подтвердить кейсом (c)].
**How to avoid:** в спайке закрепить ассертом; в фазе 7 `lan_rules.py` выдаёт ids отсортированными по числовому значению.
**Warning signs:** «Detected changes in Xray Core base configuration» при неизменном составе.

### Pitfall 2: access-лог не в `podman logs`
**What goes wrong:** `podman logs remnanode` не показывает `email:`, тест красный на пустом месте.
**Why:** Xray пишет через s6-log в файл `/var/log/xray/current` [VERIFIED].
**How to avoid:** `podman exec remnanode` + `tail`, читать сразу после действия (ротация 10 МБ, `n0` без архивов).

### Pitfall 3: idempotence/side_effect затирают профиль спайка
**What goes wrong:** повторный `site.yml` возвращает профиль v1.0 и ещё раз рестартует ноду.
**How to avoid:** сокращённая `test_sequence` (D-05).

### Pitfall 4: кэш DNS Xray скрывает rebinding
**What goes wrong:** второй lookup идёт из кэша, подмена «не видна», тест ложно зелёный.
**How to avoid:** `dns.disableCache: true` в спайковом профиле + счётчик A-запросов в логе стаба как доказательство, что резолв был дважды; продуктовый профиль кэш оставляет, остаточное окно = TTL кэша (защищено `finalRules`).

### Pitfall 5: резолв AAAA сдвигает счётчик цикла
**What goes wrong:** Xray спрашивает A и AAAA параллельно; если стаб считает оба, порядок ответов нестабилен.
**How to avoid:** `--cycle` считает только A; AAAA → пустой NOERROR (как в `xvpn_lan_dns.py`).

### Pitfall 6: стрим-сервер/стаб запущены через `ip netns exec`
**What goes wrong:** SELinux `ifconfig_t` не даёт bind (EACCES) [VERIFIED: комментарий prepare.yml].
**How to avoid:** юниты с `NetworkNamespacePath=/run/netns/xvpn-lan` (образец в prepare).

### Pitfall 7: создание токена только admin JWT
**What goes wrong:** `POST /api/tokens` бутстрап-токеном `["*"]` даёт отказ.
**How to avoid:** admin login (`/api/auth/login`), заголовок `X-Remnawave-Client-Type: browser`.

### Pitfall 8: артефакт с секретами
**What goes wrong:** в JSON попадают токены/пароли/uuid подписок.
**How to avoid:** allowlist полей в записи JSON (числа, булевы, имена частей), `no_log` на задачах с токеном, `retention-days: 7` как у диагностики.

### Pitfall 9: потеря всех результатов при падении одной части
**What goes wrong:** упал Samba, JSON c1–c7 не выгружен, прогон 60+ мин впустую.
**How to avoid:** каждая часть в `block/rescue`, всегда пишет `<part>.json` со `status`, финальный play `always` + `fetch`; в workflow `upload-artifact` с `if: always()`; input `parts` для повторных прогонов только упавших частей.

### Pitfall 10: 1000 пользователей и очередь ноды
**What goes wrong:** клиент созданного пользователя подключается раньше, чем нода применила gRPC-добавление.
**How to avoid:** перед тестами c3/c7 ждать, пока последний созданный пользователь подключится (цикл `until`); время ожидания записать в JSON.

## Code Examples

### Чтение access-лога ноды (паттерн запуска rootless-юнита из `converge.yml`)
```yaml
# Source: extensions/molecule/node-vm/converge.yml (become_user rw-node + XDG_RUNTIME_DIR); log path from node xray.service.ts
- name: Spike | read the node access log
  ansible.builtin.command:
    argv: [podman, exec, remnanode, tail, -n, "400", /var/log/xray/current]
  become: true
  become_user: rw-node
  become_method: ansible.builtin.sudo
  environment:
    XDG_RUNTIME_DIR: "/run/user/{{ ansible_facts['getent_passwd']['rw-node'][1] }}"
  register: xvpn_spike_access_log
  changed_when: false
```

### Разбор строки (хелпер, не Jinja)
```python
# access line (Xray common/log/access.go): from tcp:1.2.3.4:5555 accepted tcp:10.77.0.2:18090 [vless-reality-node >> DIRECT-lan-a] email: 12
import re
LINE = re.compile(r"accepted (?P<to>\S+) \[(?P<in>[^ ]+) >> (?P<out>[^\]]+)\](?: email: (?P<email>\S+))?")
```

### Создание scoped-токена и проверка вызовов (форма тела из контракта)
```python
# Source: libs/contract/commands/api-tokens/create.command.ts (name 2..30, expiresInDays >= 1, scopes[])
body = {"name": "xvpn-spike-sync", "expiresInDays": 1,
        "scopes": ["users:*", "internal-squads:read", "config-profiles:read", "config-profiles:write"]}
# POST /api/tokens with admin JWT + header X-Remnawave-Client-Type: browser
```

### LDAP paging (python-ldap)
```python
# Source: python-ldap docs (SimplePagedResultsControl); verify with help(ldap.controls) on the VM
from ldap.controls import SimplePagedResultsControl
ctrl = SimplePagedResultsControl(True, size=500, cookie="")
while True:
    msgid = conn.search_ext(base, ldap.SCOPE_SUBTREE, flt, ["objectGUID", "accountExpires"], serverctrls=[ctrl])
    _t, data, _i, ctrls = conn.result3(msgid)
    ...
    cookies = [c.cookie for c in ctrls if c.controlType == SimplePagedResultsControl.controlType]
    if not cookies or not cookies[0]:
        break
    ctrl.cookie = cookies[0]
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Один DIRECT с union-`finalRules` | `DIRECT-<squad>` на squad | SUMMARY C3 | Закрывает rebinding между squad'ами; спайк доказывает |
| `finalRules` как «блок после allow»-ключ | first-match список + дефолт приватных диапазонов для vless inbound | Xray 25.x/26.x | `allow` пропускает только свой CIDR, остальной приватный диапазон остаётся заблокированным |
| Лимит PATCH «100 KB» (SUMMARY) | 100 MB на backend | 3.4.11 (прочитано) | D-13 закрыт без env |
| Drop connections при disable «из коробки» | Только при CAP_NET_ADMIN на ноде | node 3.4.6 | В rootless v1.0 не работает, вероятен checkpoint |

**Deprecated/outdated:** утверждение SUMMARY о «100 KB default» и «Panel throttler values — LOW»: оба сняты чтением кода.

## Gate Policy: что делать при провале (шаблон для планировщика)

| Результат | Действие | Тип | Что менять |
|-----------|----------|-----|------------|
| C1: ключ `username` (маловероятно) | Применить фолбэк | авто (D-07) | SUMMARY C1/C12; сделать обязательными стражи PITFALLS 6/14 в фазах 7–8; `xray_client_key()` |
| C1: `id` | Подтвердить | авто | записать в FINDINGS; STATE Decisions |
| C3: любой негатив проходит (rebinding, чужой squad, sentinel) | Остановиться | `checkpoint:decision` | Модель per-squad; варианты: ужесточить `finalRules` (`block` всех приватных перед `allow` не выражается first-match), отказаться от доменных целей, отдельный inbound (нарушает D-01 v1.0) |
| Контроль `user: []` не fail-open | Записать | авто | Уточнить C4; sentinel всё равно остаётся (defence in depth) |
| C7: user-only PATCH без рестарта | Записать | авто | Фаза 9 docs: убрать оговорку про рестарт; тест на живое действие правила обязателен |
| C7: разрыв > ~10 с | Остановиться | `checkpoint:decision` (D-10) | Варианты: увеличить интервал, окно обслуживания, потолок ниже |
| C7: 1k не проходит PATCH | Остановиться | `checkpoint:decision` (D-12/D-13) | По источнику не ожидается (лимит 100 MB) |
| 5k/20k тяжело/медленно | Записать | авто | Потолок 1000 остаётся (D-11), цифры в FINDINGS |
| C9: user-DNS не сопоставим (ожидается) | Подтвердить | авто | DNS глобальный, остаток «oracle существования» в docs |
| C10: строка scope не совпала или вызов 403 | Исправить набор | авто | Фаза 9 ADOP-02: точные строки из FINDINGS; если нужен `system:read` — добавить |
| Samba: 1941 не работает | Остановиться | `checkpoint:decision` (D-07) | Варианты: другая версия Samba (D-09: пины без тихого подъёма), клиентский обход `member`, смена фикстуры |
| Samba: 803 не работает | Остановиться | `checkpoint:decision` | Клиентская проверка UAC после чтения атрибута |
| Samba provision требует CAP_SYS_ADMIN/eadb | ~~Применить обход фикстуры~~ **SUPERSEDED by D-16:** rootless + `posix:eadb` — авто; при провале rootless provision — остановиться | `checkpoint:decision` (D-16, план 06-08 Task 4) | Варианты `samba-root-podman` / `samba-rootless-sys-admin` / `samba-stop`; root/SYS_ADMIN только по ответу пользователя |
| disable не рвёт сессии (ожидаемо) | Остановиться | `checkpoint:decision` | см. «вторичные вопросы»: ADS-04 формулировка, NET_ADMIN, рестарт при disable |
| `description` не вмещает метку | Фолбэк | авто | Срок в `tag`/`expireAt` (SUMMARY C11) |
| Баг пина (D-09) | Остановиться | `checkpoint:decision` | Сравнительный прогон через inputs как свидетельство |

Рекомендация по формату: собрать все «Остановиться» в **один** итоговый checkpoint в конце плана FINDINGS (после того как все части отработали), а не прерываться посреди сбора данных: прогон дорогой, а решения независимы. Исключение — провал C3 (ломает основание остальных частей).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Xray не обрывает установленные VLESS-соединения при `removeUser` | Вторичные вопросы | Если рвёт — disable «сразу» и ADS-04 выполнимы без NET_ADMIN |
| A2 | Rootless + `Network=host` + `AddCapability=NET_ADMIN` не даёт `killSockets` по host-netns | Вторичные вопросы | Если работает — решение «добавить capability» становится рабочим вариантом ADS-04 |
| A3 | Форматы строк s6-log (TAI64N-префикс) и наличие `tail` в образе ноды | C1 | Парсер лога нужно подправить, не дизайн |
| A4 | `description` — text без ограничения; `PATCH /api/users` не ограничивает длину | Вторичные вопросы | Срок хранится в tag/`expireAt` (авто-фолбэк) |
| A5 | В 3.4.11 нет HTTP-throttler (по отсутствию совпадений grep) | Вторичные вопросы | Создание 1000 пользователей упрётся в 429; нужно пейсить хелпер |
| A6 | Samba автогенерирует `tls/ca.pem,cert.pem,key.pem` с SAN = FQDN | Samba | Нужно создать CA и сертификат openssl (запасной путь описан) |
| A7 | Свежий provision Samba 4.22.11 не страдает bug 15515 на дефолтных ACL | Samba | Checkpoint по 1941 |
| A8 | `samba-tool domain provision` в контейнере требует SYS_ADMIN/eadb обход | Samba | Если не требует — проще; если не помогает — ~~rootful с `--privileged` на одноразовой VM (отступление)~~ **SUPERSEDED by D-16:** `checkpoint:decision` плана 06-08, без автоматического фолбэка |
| A9 | `node-object-hash` при `sort:false` не сортирует массивы | Pitfall 1 | Если сортирует — перестановка не рестартует; требование сортировки ослабляется |
| A10 | Пакетный `ldapadd` 1200 пользователей быстрее `samba-tool` | Don't Hand-Roll | Время сборки фикстуры больше |
| A11 | Дистрибутивный `python3-ldap` 3.4.7 есть в AlmaLinux 10 AppStream (подтверждено только по зеркалу Rocky 10) | Standard Stack | Другая стратегия установки клиента |
| A12 | Политика пинов apt (`samba=<версия>`/snapshot) | Samba | Сборка фикстуры ломается при выходе обновления |
| A13 | `user: []` ведёт к fail-open именно в 26.11.9 (источник: `config.go`, не перечитывался) | C3 | Контроль в спайке покажет фактическое поведение |

## Open Questions (RESOLVED)

Все четыре вопроса закрыты планированием: у каждого есть задача, которая отвечает на него на живом стенде и записывает ответ в JSON-артефакт рана; итог попадает в `06-FINDINGS.md` (план 06-09).

1. **Достаточно ли `AddCapability=SYS_ADMIN` для provision Samba в rootful podman под SELinux enforcing на AlmaLinux 10?** (вопрос переформулирован D-16: проходит ли rootless provision без доп. capabilities; root/SYS_ADMIN только по ответу пользователя)
   - Известно: без `security.NTACL` provision ругается (источники 2021–2022).
   - Неясно: поведение Samba 4.22 + podman 6.x.
   - Рекомендация (история, **SUPERSEDED by D-16** — вторая половина про SYS_ADMIN не действует): первая реализация фикстуры проходит `smb.conf` с `posix:eadb`; ~~если provision падает — `AddCapability=SYS_ADMIN`~~ → если provision падает — `checkpoint:decision` (D-16); записать выбранное в `Containerfile`-комментарий.
   - ~~**RESOLVED (план 06-08, Task 2):** `entrypoint.sh` сначала провижинит с `posix:eadb`/`xattr_tdb` без доп. capability; `samba.yml` при отказе повторяет запуск фикстуры с доп. capability и пишет соответствующую заметку.~~ (история, не выполнять)
   - **SUPERSEDED by D-16 (решение пользователя 2026-12-07), действующая резолюция:** фикстура запускается rootless под непривилегированным `spk-samba` без добавленных capabilities, xattr через `posix:eadb`/`xattr_tdb` (`entrypoint.sh`, план 06-08 Task 2). Автоматического повтора с root podman или добавленной capability НЕТ: если rootless provision не проходит, план 06-08 останавливается на `checkpoint:decision` (Task 4) с вариантами `samba-root-podman` / `samba-rootless-sys-admin` / `samba-stop`, и только ответ пользователя меняет рантайм. Итог (`samba_runtime`) фиксируется в `samba.json` и в `## Fixture deviations` FINDINGS (план 06-09).
2. **Нужен ли scope `system:read` для проверки версии Panel из синхронизации?**
   - Известно: модуль v1.0 запрашивает `/api/system/metadata` bootstrap-токеном.
   - Неясно: доступен ли он scoped-токену без отдельного scope.
   - Рекомендация: проверить в части c10; фаза 8 решит, нужна ли ей проверка версии.
   - **RESOLVED (план 06-07, Task 1, шаг 4):** c10 пишет `measurements.system_metadata_status` для `GET /api/system/metadata` со scoped-токеном (без assert). Решение, нужен ли `system:read` в наборе ADOP-02, принимается в FINDINGS по этому статусу и передаётся фазе 8.
3. **Хватит ли 4 GiB Panel-VM на Panel-стек + 1000 пользователей + Samba-контейнер + клиентский Xray?**
   - Рекомендация: input `panel_memory` (по умолчанию 4096) с запасом до 6144; бюджет памяти раннера (16 GiB) уже проверяется шагом «Memory budget» в workflow.
   - **RESOLVED (план 06-01, Task 1):** workflow получает input `panel_memory` с дефолтом 6144 (не 4096, с запасом под 1000 пользователей, Samba и клиент на 1000 ролей), шаг «Memory budget» проверяет его против бюджета раннера (пол 3072/1536). Samba (06-08) и нагрузка 1k (06-11) идут в разных ранах; полный ран (06-09) при нехватке делится по документированной схеме.
4. **Достаточно ли 100 мс на детектирование порта 443 для замера рестарта?**
   - Рекомендация: цикл `connect()` с интервалом 100 мс; точность записать в JSON.
   - **RESOLVED (план 06-05, Task 1):** режим `port-ready` хелпера `xvpn_spike_stream.py` опрашивает `connect()` с `--interval-ms 100` и пишет `interval_ms` рядом с `t_ready`, так что точность замера есть в самих данных; для разрыва клиента используется отдельный метр (тот же интервал переподключения 100 мс). Порогов нет (D-03), интерпретация в FINDINGS.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| KVM на раннере CI (`/dev/kvm`) | весь VM-спайк | ✓ в GitHub-hosted (через `99-kvm4all.rules`, как `molecule-node-vm.yml`) | — | — |
| KVM в devcontainer | локальный прогон | ✗ | — | Только CI (по CONTEXT D-01) |
| Vagrant + vagrant-libvirt | Molecule create | ✓ в workflow (шаг Install libvirt and Vagrant) | 0.12.2 | — |
| Docker Hub / Debian archive с раннера и VM | `podman build` Samba, pull образов | ✓ (доступны в CI) | — | зеркало/кэш слоёв, если лимиты |
| Интернет с node-VM (github.com, kernel.org) | кейс «интернет пускает» | ✓ (используется в `verify_client.yml`) | — | TEST-NET-алиас на ноде |
| `gh` CLI локально | запуск `workflow_dispatch`, чтение ран-логов | ✓ (в devcontainer) | — | веб-UI |
| `python3-ldap` на Alma 10 | клиент D-15 | не проверено | 3.4.7 по Rocky | `pip` запрещён; пересобрать ставку на RPM |

**Missing dependencies with no fallback:** нет.
**Missing dependencies with fallback:** прогон локально невозможен (только CI).

Практика итерации (память пользователя: пуши напрямую в `origin/main` + ci_watch): `workflow_dispatch` запускается только для workflow-файла, существующего на default branch; поэтому первый коммит с `.github/workflows/molecule-spike-v11.yml` должен попасть в `main` до первого `gh workflow run molecule-spike-v11.yml -f parts=c1,c3`. Бюджет одного прогона ~ создание 2 VM + converge v1.0 (в `molecule-node-vm.yml` `timeout-minutes: 120`, шаг Molecule 95) + спайк; закладывать 2–4 итерации, первые прогоны по частям (`parts`) с `parts=c1` для отладки хелперов.

## Validation Architecture

Пропущено: `workflow.nyquist_validation` в `.planning/config.json` явно `false` [VERIFIED: config.json]. Самопроверка фазы встроена в сценарий (жёсткие assert на бинарные допущения, D-03). Для хелперов рекомендовано (необязательно): быстрый pytest в container-тире на чистые функции разбора лога/профиля; если планировщик добавляет, учесть требования линтеров репо к `.py`.

## Security Domain

`security_enforcement` не отключён; применимо к фикстурам и токенам спайка.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | да | Admin JWT только для создания токена; Samba bind-пароль — фикстурный, помечен `xvpn-test-fixture: non-secret` |
| V3 Session Management | ограниченно | Токены спайка с `expiresInDays: 1`, удаляются вместе с VM |
| V4 Access Control | да (предмет спайка) | Scoped-токен с минимальным набором + негатив 403; per-squad DIRECT как контроль доступа в LAN |
| V5 Input Validation | да | LDAP-фильтры и id — константы фикстуры, не пользовательский ввод |
| V6 Cryptography | да | LDAPS с проверкой CA и негатив чужого CA; CA Samba/Pebble, не отключать `TLS_REQCERT` |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| DNS-rebinding в чужую подсеть/на адрес ноды | Elevation of Privilege | Per-squad `finalRules` + post-dial проверка Xray; доказывается c3 |
| Fail-open при пустом `user` | Elevation of Privilege | Sentinel `xvpn:noone`; контроль «user: []» |
| Утечка токена/пароля в артефакт CI | Information Disclosure | allowlist полей JSON, `no_log`, `retention-days: 7`, gitleaks |
| Привилегии фикстуры (SYS_ADMIN) переехали в продукт | Elevation of Privilege | Контейнер фикстуры только в спайк-сценарии; продуктовые юниты без `--privileged`/`SecurityLabelDisable` (CLAUDE.md). **D-16:** сама фикстура запускается rootless без SYS_ADMIN; повышение привилегий только по ответу пользователя (план 06-08 Task 4) |
| Широкий bootstrap-токен `["*"]` в процессах хелпера | Information Disclosure | токен читается из файла `0600`, не в argv (хелпер читает путь), `no_log` |

## Sources

### Primary (HIGH confidence)
- remnawave/backend tag 3.4.11 (клонирован): `src/common/utils/startup-app/http-pipeline.ts`, `src/common/helpers/xray-config/xray-config.validator.ts`, `src/modules/config-profiles/config-profile.service.ts`, `src/modules/users/queries/get-prepared-config-with-users/get-prepared-config-with-users.handler.ts`, `src/modules/users/users.service.ts`, `src/modules/api-tokens/scope-catalog.service.ts`, `src/common/guards/scopes/scopes.guard.ts`, `libs/contract/constants/scopes/scope.ts`, `libs/contract/api/controllers-info.ts`, `libs/contract/commands/{api-tokens,users,config-profiles,internal-squads}/**`, `libs/contract/models/users.schema.ts`, `prisma/schema.prisma`
- remnawave/node tag 3.4.6 (клонирован): `src/modules/internal/internal.service.ts`, `src/modules/xray-core/xray.service.ts`, `src/modules/handler/handler.service.ts`, `src/modules/_plugin/events/drop-connections/drop-connections.handler.ts`, `src/common/utils/generate-api-config.ts`, `src/main.ts`, `docker/Dockerfile`, `docker/rootfs/etc/s6-overlay/s6-rc.d/{xray,xray-log}/run`
- XTLS/Xray-core v26.11.9 (клонирован): `proxy/freedom/freedom.go`, `app/router/{router.go,condition.go}`, `app/dns/nameserver.go`, `infra/conf/{log.go,dns.go,router.go}`, `common/log/access.go`
- npm `xray-typed@1.2.3` (только чтение): `dist/xray-config.js` (`sortXrayConfig`)
- Репозиторий: `extensions/molecule/node-vm/{molecule,prepare,converge}.yml`, `vars/node-vm.yml`, `shared/verify_client.yml`, `shared/files/xvpn_lan_dns.py`, `diagnostics/collect.yml`, `.github/workflows/molecule-node-vm.yml`, `roles/node/templates/{config-profile.json.j2,remnanode.container.j2}`, `roles/node/vars/main.yml`, `roles/panel/tasks/bootstrap.yml`, `plugins/module_utils/remnawave.py`
- Debian: https://sources.debian.org/api/src/samba/ (trixie 2:4.22.11+dfsg-0+deb13u1); Docker Hub API (`library/debian` 13-slim, `trixie-20261123-slim`); Launchpad API (Ubuntu samba 4.19.5 в noble)

### Secondary (MEDIUM confidence)
- https://bugzilla.samba.org/show_bug.cgi?id=15515 — регрессия 1941, статус NEW, 4.18.5 (страница получена в сессии)
- https://lists.samba.org/archive/samba/2021-June/236463.html, https://wiki.samba.org/index.php/File_System_Support, https://lists.samba.org/archive/samba-technical/2022-June/137437.html — provision в контейнерах, xattr (по результатам веб-поиска, страницы целиком не читались)
- `.planning/research/{SUMMARY,ARCHITECTURE,PITFALLS,STACK}.md` — исходные допущения и фолбэки

### Tertiary (LOW confidence, подтверждается спайком)
- Поведение Xray при `removeUser` на живых сессиях; SOCK_DESTROY в rootless; TLS-автосертификат Samba; скорость массовых операций Samba; формат строки s6-log

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — нового стека нет, всё из репо и дистрибутивов
- Architecture (дизайн сценария): MEDIUM-HIGH — паттерны `node-vm` существуют; новые хелперы и фикстуры Samba не запускались
- Pitfalls: MEDIUM — источники прочитаны, живое поведение не наблюдалось
- Исходные факты Panel/node/Xray: HIGH — прочитано в тегах

**Research date:** 2026-12-07
**Valid until:** 2026-12-21 (пины backend/node/Xray и версия Samba в Debian меняются; перепроверить `apt` версию и теги перед планированием)
