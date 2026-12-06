# Phase 5: Эксплуатация, hardening и готовность к публикации - Research

**Researched:** 2026-12-01
**Domain:** Ansible-коллекция поверх rootless Podman/Quadlet на EL10: pg_dump/pg_restore через `podman exec`, systemd user/system timers + OnFailure, SSH drop-in (LSR sshd), fail2ban (EPEL 10), dnf-automatic (dnf4), CI-матрица ansible-core 2.21/2.22, генерация справочника из `argument_specs`
**Confidence:** MEDIUM-HIGH. Пакеты EPEL/BaseOS, версии PyPI, роль LSR sshd 2.5.0 и существующий код проверены в этой сессии. Поведение на живом EL10 с SELinux enforcing (user-таймеры, `podman exec` из unit'а, fail2ban-zone, формат лога sshd) в песочнице проверить нельзя: нет podman, libvirt и /dev/kvm. Эти пункты помечены `[ASSUMED]` и закрываются VM-тиром.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Бэкапы и restore (OPS-01, OPS-02)**
- **D-01:** Дампы лежат **на Panel-хосте**, в каталоге 0700 в home `rw-panel`. Дамп снимается `pg_dump -Fc` через `podman exec` (PITFALLS 17: копировать файлы volume нельзя). Запускает его systemd **user**-таймер `rw-panel`. По умолчанию таймер срабатывает **ежедневно**, хранятся **последние 7 успешных** архивов. Расписание, N и каталог задаются переменными. Неудачный дамп не должен вытеснять успешные: запись идёт во временный файл, затем `mv` под pipefail. Забирать архивы с хоста — забота оператора, offsite остаётся в v2.
- **D-02:** **Каждый бэкап самодостаточен**: дамп БД и файл секретов Panel (`xvpn_panel_secrets_file`: JWT/APP-секреты, пароль PG и прочее по Ф2 D-07) лежат в **одном архиве 0600**. Без этих секретов дамп при восстановлении бесполезен. Архив критично чувствителен, и документация это прямо говорит. Шифрование age остаётся в v2. — **Reversibility:** costly — формат архива становится контрактом restore-playbook; при смене формата restore должен читать оба.
- **D-03:** Restore-playbook поддерживает **два сценария**: (a) **тот же хост**: выбор архива из локального каталога; (b) **новый хост** после потери старого: архив с контроллера (путь задаётся переменной) разворачивается на чистую установку Panel. Секреты из архива становятся секретами хоста, не вступая в конфликт с guard'ами расхождения Ф2 D-10. Ноды переподключаются сами, если домен Panel тот же. Restore проверяется в VM-тире (критерий 1).
- **D-04:** Restore и откат с восстановлением дампа — разрушительные операции. Они требуют **явного флага подтверждения**, по образцу `xvpn_node_decommission_confirm` (Ф3 D-08).

**Обновления и откат (OPS-03, OPS-04)**
- **D-05:** Автоматический дамп перед обновлением запускается при смене тега **любого образа Panel-стека**: backend, postgres, valkey, subscription-page. Смена тегов Traefik и ноды дамп не запускает.
- **D-06:** Перед сменой тега роль записывает **state-файл на хосте**: прежние теги образов и имя дампа, снятого перед обновлением. Rollback-playbook берёт данные из этого файла и параметров не требует. После отката роль **явно напоминает**, что тег нужно вернуть в inventory, иначе следующий прогон снова обновит компонент. — **Reversibility:** costly — формат state-файла читают будущие версии rollback.
- **D-07:** Откат **backend и Panel-стека** = предыдущие теги **+ restore дампа**, снятого перед обновлением (миграции новой версии старый backend может не прочитать). Изменения данных после обновления теряются, и playbook об этом предупреждает. Нужен флаг подтверждения (D-04).
- **D-08:** Откат **нод и Traefik** выполняет **тот же rollback-playbook**, но возвращает только тег, без дампа (БД там нет). Один playbook на все хосты.
- **D-09:** Если меняется **мажорная версия Postgres** (например, 18 → 19), роль **останавливается с понятной ошибкой**. Разрешены только минорные обновления. Ручная процедура (дамп → новый кластер → restore) описана в документации. Тег `latest` и плавающие теги нигде не используются; это уже обеспечено закреплёнными переменными, и проверка сохраняется.

**Оповещения (OPS-05)**
- **D-10:** Канал: **всегда** упавший systemd unit и запись в journal (видны в `systemctl --failed` и в любом внешнем мониторинге) **плюс опциональный webhook**. Если URL задан, `OnFailure=` делает POST. **URL хранится как секрет**: `no_log`, placeholder отвергается (DOC-04), в логи не попадает. E-mail/MTA не используется.
- **D-11:** Формат webhook: **простой текст в теле POST**, одна строка вида «хост: unit: сообщение» (с ntfy работает напрямую). Шаблон тела и `Content-Type` переопределяются переменными, чтобы можно было отправлять в Telegram Bot API, Slack и т.п.
- **D-12:** Порог по сертификату по умолчанию — **14 дней** до истечения (Traefik начинает продление за 30 дней), задаётся переменной. Проверяются сертификаты Panel (panel/subscription домены) и нод. Способ проверки (TLS-проба с SNI или чтение ACME store) выбирают research и planner.
- **D-13:** **Один общий OnFailure-хук** на все таймеры фазы: проверку сертификатов, бэкап и dnf-automatic. Тихий провал бэкапа опаснее, чем провал сертификата.

**Hardening (HARD-01..04)**
- **D-14:** Hardening **включён по умолчанию**. Каждый компонент (SSH, fail2ban, dnf-automatic) выключается своей переменной (HARD-04).
- **D-15:** SSH drop-in по умолчанию: только ключи (`PasswordAuthentication no`, `KbdInteractiveAuthentication no`), `PermitRootLogin prohibit-password` (многие VPS выдаются с доступом только как root), лимиты `MaxAuthTries`/`LoginGraceTime`. **Защита от потери доступа:** перед применением роль проверяет, что текущая сессия Ansible аутентифицирована ключом, иначе отказывает. Конфиг валидируется `sshd -t`. Списки шифров вручную не трогаются, это дело crypto-policies (PITFALLS 23).
- **D-16:** Реализация: **`fedora.linux_system_roles.sshd`** (уже в зависимостях, 2.5.0) для drop-in и `sshd -t`. fail2ban и dnf-automatic — **короткие собственные задачи** (пакет, drop-in, сервис). Сторонние Galaxy-роли, работающие от root, не добавляются (правило «готовые роли проверенных издателей»).
- **D-17:** **fail2ban** из EPEL 10 с firewalld-action и `backend = systemd`. SSH-порт берётся из `xvpn_common_ssh_port`. **CrowdSec в v1 не используется** (официального репозитория el10 нет, HTTP-сценарии бесполезны при D-19 Ф2, пересекается с fail2ban) и отложен в v2.
- **D-18:** dnf-automatic ставит **только security-обновления** (`upgrade_type = security`) и **никогда не перезагружает хост** по умолчанию. О том, что нужна перезагрузка, оператор узнаёт через журнал и webhook (D-10/D-13). Переменная позволяет включить `when-needed`.

**Документация и CI (DOC-01..03, QA-04, QA-06)**
- **D-19:** Структура: **короткий README** на английском (что это, требования, quickstart, ссылки), гайды в `docs/en/`, русские версии в `docs/ru/`. Обязательные RU-гайды: **quickstart (Panel + LAN-нода), бэкап/restore/обновление/откат, LAN-доступ, трублшутинг (SELinux, ACME, регистрация ноды)**. Текущий длинный README (286 строк) разносится по гайдам. В документации LAN — основной сценарий.
- **D-20:** Топология примера inventory и CI-проверки полного playbook: **Panel + 1 LAN-нода**, в примере и в CI одинаково. В `examples/` лежат inventory, `group_vars`/`host_vars` и пример vault-файла (placeholder'ы отвергаются assert'ом, DOC-04). Несколько нод описаны только в документации. — **Reversibility:** reversible.
- **D-21:** Поведение пустого `xvpn_node_lan_cidrs` **не меняется** (Ф4 D-03: нода без LAN остаётся допустимой). LAN не делается обязательным, но документация и примеры строятся вокруг LAN.
- **D-22:** Полный `site.yml` проверяется на **двух-VM стенде node-vm** (Panel + LAN-нода, LAN-стенд из фазы 4): прогон по inventory, собранному из `examples/` (подмена адресов, Pebble), затем повторный прогон с `changed=0`. Restore (D-03) проверяется в VM-тире; конкретный сценарий выбирает planner.
- **D-23:** Матрица ansible-core: **lint и контейнерный тир на 2.21 и 2.22**, **одна VM-нога на 2.22** (сценарий полного playbook, Python 3.13 на контроллере). Остальные VM-ноги (alma/rocky/oracle) остаются на 2.21. Это закрывает отложенное Ф1 D-23; пин в `requirements-dev.txt` (`<2.22`) нужно развести по ногам.
- **D-24:** Справочник переменных генерирует **поддерживаемый инструмент** (research выбирает, например aar-doc или antsibull-docs; если ни один не подходит, пишем короткий скрипт в `scripts/`). Результат `docs/variables.md` коммитится, CI проверяет дрейф и падает при расхождении с `argument_specs`.

### Claude's Discretion
- Новые роли или встраивание в существующие (например, роль `hardening` или задачи в `common`, роль `backup` или задачи в `panel`) и имена переменных выбирает planner, следуя `.planning/research/ARCHITECTURE.md`.
- Способ проверки сертификата (D-12) и частоту таймера проверки выбирают research и planner.
- Параметры fail2ban (bantime, findtime, maxretry) и значения `MaxAuthTries`/`LoginGraceTime` — разумные дефолты, переопределяемые переменными.
- Простой Panel во время дампа и restore, проверка целостности архива (например, `pg_restore --list`) — на усмотрение planner.

### Deferred Ideas (OUT OF SCOPE)
- **CrowdSec** как альтернативный (переключаемый) IPS-бэкенд — v2, когда появится официальный репозиторий el10. Нужно проверить сосуществование bouncer с firewalld и отключение центрального API.
- **Обязательный LAN на ноде** (пустой `xvpn_node_lan_cidrs` → ошибка). Пользователь решил пока не менять (D-21); если понадобится, это отдельная задача, она затрагивает тесты фазы 3.
- **Автомиграция мажорной версии Postgres** через dump/restore — вне v1 (D-09).
- **Offsite-бэкапы и шифрование age** — уже в v2 (OPS-V2-01).
- **Пример с несколькими нодами в CI** — только в документации (D-20).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| OPS-01 | Postgres бэкапится systemd-таймером с ротацией | §Backup design: user-таймер `rw-panel`, скрипт в `/usr/local/sbin`, tmp+`mv`, ротация только по финализированным `.tar` |
| OPS-02 | restore-playbook, проверен в тестах | §Restore design (сценарии a/b, порядок, token reconcile), §VM-сценарий restore |
| OPS-03 | Обновление сменой тега, `latest` не используется | §Update guard: сравнение развёрнутого `Image=` с желаемым, общий guard тега (сейчас есть только в edge) |
| OPS-04 | Дамп перед сменой тега + playbook отката | §State-файл и rollback; §Pitfall 2 (двойной дамп при откате) |
| OPS-05 | Оповещение о сертификатах и упавших таймерах | §Alerting: `xvpn-notify@.service`, TLS-проба `openssl s_client`+`x509 -checkend`, system + user scope |
| HARD-01 | SSH drop-in с `sshd -t` | §SSH: `fedora.linux_system_roles.sshd` 2.5.0, `00-` drop-in, guard по журналу sshd, `sshd -T` assert |
| HARD-02 | fail2ban + firewalld-action | §fail2ban: `fail2ban-server`+`-firewalld`+`-systemd` из EPEL 10 (проверено по метаданным репозитория) |
| HARD-03 | dnf-automatic security | §dnf-automatic: `/etc/dnf/automatic.conf`, `upgrade_type = security`, `reboot = never` |
| HARD-04 | Переключатели компонентов | §Структура ролей и имена переменных |
| QA-04 | Повторный прогон `changed=0` | §CI/VM: node-vm уже содержит шаг `idempotence`; сценарий переводится на site.yml |
| QA-06 | Матрица 2.21/2.22 | §CI-матрица: Python 3.13 для 2.22, диапазон `ansible-core` в `requirements-dev.txt`, одна VM-нога |
| DOC-01 | README EN + ключевые гайды RU | §Документация |
| DOC-02 | Примеры inventory/vault (по D-20: Panel + 1 LAN-нода) | §Примеры и защита от дрейфа |
| DOC-03 | Справочник из `argument_specs` | §Генерация справочника: рекомендован собственный скрипт |
</phase_requirements>

## Summary

Фаза состоит из четырёх независимых по технике кусков: (1) операционный контур Panel-хоста (бэкап → restore → guard обновления → state-файл → rollback) и общий механизм оповещений; (2) hardening хоста; (3) CI-матрица и полный `site.yml` на VM; (4) документация и примеры. Все четыре опираются на уже существующие паттерны репозитория: user-юниты через `fedora.linux_system_roles.podman` (`podman_rootless/tasks/quadlet.yml`), `no_log`/`diff: false` с проверкой `scripts/check_no_log.py`, флаг подтверждения по образцу `xvpn_node_decommission_confirm`, openssl-проба сертификата из `roles/node/tasks/gate.yml`, двух-VM стенд `extensions/molecule/node-vm`.

Ключевые находки исследования: (a) fail2ban на EL10 ставить пакетами `fail2ban-server fail2ban-firewalld fail2ban-systemd`, а не мета-пакетом `fail2ban`, который тянет `fail2ban-sendmail` (проверено по метаданным EPEL 10); (b) `fedora.linux_system_roles.sshd` пишет drop-in `00-ansible_system_role.conf`, который сортируется раньше `50-*` и побеждает по правилу «первое значение выигрывает», уже умеет `sshd -t` через `validate:` и перезагружает sshd handler'ом `reload`, а не `restart`; (c) для справочника переменных оба «поддерживаемых» инструмента неудобны (aar-doc: не экранирует `|` в таблицах, verdict SUS; antsibull-docs: только RST и требует `description` в каждой entrypoint, verdict SUS), поэтому рекомендован короткий скрипт `scripts/gen_variables.py` на PyYAML (D-24 это допускает); (d) `ansible-core` 2.22.x требует Python >= 3.13, поэтому все ноги 2.22 идут на Python 3.13, а пин `ansible-core>=2.21,<2.22` заменяется диапазоном `>=2.21,<2.23` плюс точечный пин в шаге CI; (e) после restore дампа токен автоматизации и записи нод в Panel могут расходиться с файлами на хостах, поэтому restore обязан завершаться повторным прогоном роли `panel` (bootstrap уже умеет пересоздать токен) и документировать `xvpn_node_rekey=true` для нод, зарегистрированных после снятия бэкапа.

**Primary recommendation:** Реализовать три новые роли (`notify`, `backup`, `hardening`), общий helper состояния образов в `podman_rootless` и три playbook'а (`restore.yml`, `rollback.yml`, плюс вставки в `panel.yml`/`node.yml`). Справочник генерировать `scripts/gen_variables.py` с проверкой дрейфа в `scripts/check.sh`. Матрицу ansible-core вводить через `ansible-core==X.*` в шаге CI поверх диапазона в `requirements-dev.txt`. Все поведенческие пункты с `[ASSUMED]` закрывать в VM-сценарии node-vm.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Дамп Postgres, ротация | Panel-хост, user-юниты `rw-panel` (контейнер `remnawave-db` через `podman exec`) | Контроллер (забирает архив вручную, D-01) | Контейнер доступен только пользователю `rw-panel`; копировать файлы volume нельзя (PITFALLS 17) |
| Restore (a: тот же хост) | Panel-хост | Контроллер (оркестрация) | Архив лежит локально, пароли в секретах хоста |
| Restore (b: новый хост) | Контроллер (источник архива) -> Panel-хост | — | Архив копируется с контроллера, секреты становятся секретами хоста |
| Guard обновления + state-файл образов | Panel/edge/node-хосты (root-владелец файла) | Контроллер (читает через slurp в rollback) | Состояние должно переживать потерю контроллера (D-06: «на хосте») |
| Оповещение (хук OnFailure) | systemd на каждом хосте (system scope) + user scope `rw-panel` на Panel | Внешний webhook | `OnFailure=` работает только внутри одного менеджера systemd: system-таймеры и user-таймеры нужны разные экземпляры хука |
| Проверка срока сертификата | Каждый хост, system timer (root-проба loopback) | — | Traefik host-network: Panel `127.0.0.1:443`, нода `127.0.0.1:8443` (`xvpn_edge_https_address`) |
| SSH hardening | Все хосты, system scope | — | `/etc/ssh/sshd_config.d/` |
| fail2ban, dnf-automatic | Все хосты, system scope | firewalld (action) | Пакеты EPEL/BaseOS, системные сервисы |
| Справочник переменных | Репозиторий (`scripts/`, `docs/`) | CI (drift gate) | Источник истины `roles/*/meta/argument_specs.yml` |
| Матрица ansible-core | GitHub Actions | Molecule | Лимит Python контроллера: 2.22 требует >= 3.13 |

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `fedora.linux_system_roles.sshd` | 2.5.0 (уже в `requirements.yml`) | SSH drop-in + `sshd -t` + reload | D-16. Прочитан в этой сессии: `install_config.yml` использует `validate: ... sshd -t -f %s`, `backup`, handler `sshd_reload` `[VERIFIED: .ansible/collections/ansible_collections/fedora/linux_system_roles/roles/sshd/tasks/install_config.yml]` |
| `ansible.posix` | 2.2.2 (уже в зависимостях) | firewalld, sysctl | без изменений |
| `community.general` | 14.0.1 (уже в зависимостях) | `ini_file` для `/etc/dnf/automatic.conf`, `systemd_creds` не нужен | без изменений |
| `fail2ban-server`, `fail2ban-firewalld`, `fail2ban-systemd` (RPM, EPEL 10) | 1.1.0-6.el10_0 | Защита SSH | `[VERIFIED: dl.fedoraproject.org/pub/epel/10/Everything/x86_64 repodata primary.xml.zst]` |
| `dnf-automatic` (RPM, BaseOS) | 4.20.0-28.el10 | Security-обновления | `[VERIFIED: dl.rockylinux.org/pub/rocky/10/BaseOS/x86_64/os/Packages/d/]` |
| `dnf-plugins-core` (RPM, BaseOS) | 4.7.0-12.el10 | `dnf needs-restarting -r` для оповещения о перезагрузке | `[VERIFIED: dl.rockylinux.org BaseOS]`; семантика кода выхода `[CITED: dnf-plugins-core.readthedocs.io/en/latest/needs_restarting.html]` |
| PyYAML (из окружения ansible-core) | — | `scripts/gen_variables.py` | уже используется `scripts/check_no_log.py` |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `openssl` (RPM, уже ставится в `roles/node/tasks/gate.yml`) | EL10 | TLS-проба и `x509 -checkend` | проверка срока сертификата |
| `curl` (RPM, base EL10) | EL10 | webhook POST | `[ASSUMED]` присутствует в минимальной установке; роль `notify` ставит явно |
| `epel-release` / `oracle-epel-release-el10` | Rocky/Alma: `epel-release-10-9`; Oracle: `oracle-epel-release-el10` | Подключение EPEL для fail2ban | `epel-release` найден в Rocky extras и Alma extras, `oracle-epel-release-el10-1.0-4` найден в листинге репозитория OL10 `[VERIFIED: листинги репозиториев]`; выбор пакета по `ansible_facts['distribution']` |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `scripts/gen_variables.py` | `aar-doc` 2.4.0 | Рабочий (проверено локально, markdown по роли, поддерживает несколько entrypoint), но: не экранирует `\|` внутри `<tcp\|udp>` в таблице, в «Example Playbook» пишет `name: common` без FQCN, один файл на роль, verdict seam = `SUS` (unknown-downloads). Подходит только с `--output-template`, переписывающим таблицу, и обязательным `checkpoint:human-verify` перед установкой |
| `scripts/gen_variables.py` | `antsibull-docs` 2.29.2 | Только RST (`simplified-rst`/`ansible-docsite`); с `--fail-on-error` падает: во всех entrypoint ролей нет поля `description` (есть только `short_description`) `[VERIFIED: запуск в этой сессии]`; verdict `SUS` (too-new, no-repository по seam). Дал бы документацию модулей `plugins/modules`, но это за пределами DOC-03 |
| Собственные tasks fail2ban/dnf-automatic | Роли Galaxy | D-16 запрещает сторонние root-роли без проверки издателя; `[ASSUMED]` проверенных роли с поддержкой EL10 нет в доверенных namespace. Пользовательское предпочтение «сначала Galaxy» выполнено: sshd берётся из LSR, остальное реализуется 20-30 строками задач |
| TLS-проба сертификата | Чтение ACME store (`acme-<ca>.json`) | Проба проверяет то, что реально отдаётся клиентам, и ловит «продление не удалось», не требуя парсить JSON/base64. ACME store нужен только для диагностики |

**Installation:**
```bash
# Новых PyPI-зависимостей нет. Новые RPM ставятся ролями (dnf).
# Для генерации справочника: PyYAML входит в ansible-core.
```

**Version verification:**
```bash
curl -s https://pypi.org/pypi/ansible-core/json   # 2.22.1 (2026-11-30), requires_python >=3.13; 2.21.7 доступен
curl -s https://pypi.org/pypi/molecule/json       # 26.11.1 (пин репозитория 26.11.0)
```
`ansible-core 2.22.1` `requires_python >=3.13` `[VERIFIED: pypi.org/pypi/ansible-core/json]`. `molecule 26.11.0` и `ansible-lint 26.11.0` не ограничивают `ansible-core` сверху (`ansible-core!=2.17.*,>=2.16.19`) `[VERIFIED: pypi.org/pypi/molecule/26.11.0/json, pypi.org/pypi/ansible-lint/26.11.0/json]`. Локально `ansible-lint 26.11.0` отработал с ansible-core 2.22.0 и 2.21.7 `[VERIFIED: запуск в этой сессии]`.

## Package Legitimacy Audit

> Новых PyPI/npm-пакетов рекомендация не добавляет. RPM-пакеты проверены по метаданным официальных репозиториев. Таблица ниже фиксирует и отвергнутые кандидатов для генератора документации.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| aar-doc 2.4.0 | PyPI | 2026-10-02 (релиз 2.4.0) | unknown | github.com/telekom-mms/aar_doc | SUS (`unknown-downloads`) | Не рекомендован. Если planner всё же выберет: `checkpoint:human-verify` перед установкой, точный пин, запуск в CI с `pip install --require-hashes` или хотя бы `==2.4.0` |
| antsibull-docs 2.29.2 | PyPI | 2026-11-25 | unknown | нет в seam (в метаданных PyPI репозиторий `ansible-community/antsibull-docs`) | SUS (`too-new`, `unknown-downloads`, `no-repository`) | Не рекомендован (RST, требует правок спецификаций) |
| fail2ban-server / -firewalld / -systemd | EPEL 10 (RPM) | 1.1.0-6.el10_0 | n/a | fedoraproject.org EPEL | не оценивался seam (не PyPI/npm) | Approved: найден в `primary.xml` EPEL 10 |
| dnf-automatic, dnf-plugins-core | Rocky BaseOS (RPM) | 4.20.0 / 4.7.0 | n/a | rockylinux.org | не оценивался seam | Approved: найден в листинге BaseOS |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** aar-doc, antsibull-docs (оба не входят в рекомендованное решение)

## Architecture Patterns

### System Architecture Diagram

```
Контроллер (ansible-playbook, ansible-core 2.21 | 2.22)
  |
  | site.yml = panel.yml -> node.yml          restore.yml          rollback.yml
  v                                              |                    |
+--------------------------- Panel-хост ---------v--------------------v--------------------+
| common -> hardening -> podman_rootless -> edge -> panel -> backup -> notify               |
|                                                                                           |
| [panel role, перед stack.yml]                                                             |
|   сравнить Image= развёрнутых units с желаемыми                                           |
|     минорная Postgres/любой образ стека изменился? --да--> backup script (pre-update)     |
|            major Postgres изменился? --да--> FAIL                                         |
|     запись /var/lib/xvpn/state/image-tags.yml (previous/current/predump)                  |
|                                                                                           |
| user timer rw-panel: xvpn-panel-backup.timer --> .service                                |
|   podman exec remnawave-db pg_dump -Fc > tmp --> tar{db.dump,panel-secrets.yml,manifest}  |
|   --mv--> ~/backups/xvpn-panel-<ts>.tar (0600) --> ротация (только .tar)                  |
|        | OnFailure                                                                        |
| system timers: xvpn-cert-check, dnf-automatic, (xvpn-reboot-check)                        |
|   openssl s_client 127.0.0.1:443 -servername <domain> | x509 -checkend N                  |
|        | OnFailure                                                                        |
|        v                                                                                  |
|   xvpn-notify@<unit>.service (system) / (user rw-panel) --> journal (всегда)              |
|                                                    \--> curl POST webhook (если URL задан)|
+-------------------------------------------------------------------------------------------+
                         ^ API (Панель) / порт 2222                  ^
+------------------------+----------- Node-хост ------------------------------------------+
| common -> hardening -> podman_rootless -> edge -> node -> notify (cert-check 127.0.0.1:8443)
+-------------------------------------------------------------------------------------------+
```

Restore (сценарий b, новый хост): `foundation` (common+podman_rootless) -> положить `panel-secrets.yml` из архива -> `panel.yml` (чистый стек, bootstrap создаёт временного админа и токен) -> остановить backend -> `pg_restore --clean` -> запустить backend -> повторный прогон роли `panel` (bootstrap: токен из файла отвергнут -> пересоздание, переложить subscription-page env).

### Recommended Project Structure
```
roles/
├── notify/        # xvpn-notify@.service (system и user), скрипт /usr/local/sbin/xvpn-notify, cert-check таймер, webhook-секрет
├── backup/        # скрипт дампа, user timer rw-panel, ротация; entrypoint tasks_from: pre_update, restore
├── hardening/     # tasks: ssh.yml, fail2ban.yml, dnf_automatic.yml; переключатели
├── podman_rootless/tasks/image_state.yml   # общий helper записи state-файла образов (panel, edge, node)
playbooks/
├── restore.yml    # D-03/D-04
├── rollback.yml   # D-06..D-08
scripts/
├── gen_variables.py          # DOC-03 + проверка дрейфа (check.sh)
└── check_examples.py         # переменные examples/ существуют в argument_specs
docs/{en,ru}/ , docs/variables.md
examples/inventory/ (hosts.yml, group_vars/, host_vars/, vault.yml.example)
```
Роли и имена выбирает planner (CONTEXT, Claude's Discretion). Причина разбиения: `notify` нужен и `backup`, и `hardening` (dnf-automatic), и cert-check на нодах; `backup` только на Panel; `hardening` на всех хостах.

### Pattern 1: User-таймер сервисного пользователя
**What:** `.service` + `.timer` в `~rw-panel/.config/systemd/user/`, включение `systemd_service scope: user` с `become_user` и `XDG_RUNTIME_DIR` (как в `podman_rootless/tasks/restart_stale.yml`). Linger уже включён в `user.yml`. `Persistent=true`, `RandomizedDelaySec`. Скрипт лежит не в home, а в `/usr/local/sbin/` (root:root 0755), чтобы не зависеть от домена SELinux user-менеджера `[ASSUMED]`.
**Example:**
```ini
# xvpn-panel-backup.service (user scope)
[Unit]
Description=xvpn Panel Postgres backup
OnFailure=xvpn-notify@%n.service
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/xvpn-panel-backup
TimeoutStartSec=1800
# xvpn-panel-backup.timer
[Timer]
OnCalendar=daily
Persistent=true
RandomizedDelaySec=15m
[Install]
WantedBy=timers.target
```
Источник паттерна `[CITED: PITFALLS.md Pitfall 17]` (user timer, `Persistent=true`, без `-t` в `podman exec`).

### Pattern 2: Один хук `xvpn-notify@.service`
**What:** template-unit (`ExecStart=/usr/local/sbin/xvpn-notify %I`), экземпляры в system и в user scope `rw-panel`. Скрипт: всегда `logger -p user.err`/`echo` в journal; если файл URL существует, `curl --fail --silent --show-error --max-time 15 --proto '=http,https' -K <cfg>` с телом из шаблона. URL лежит в curl config-файле (`url = "..."`, 0600), чтобы не попасть в `ps`. Подстановка `{host}`, `{unit}`, `{message}` делается в shell; значения ограничены безопасным алфавитом (hostname, имя unit), поэтому JSON-шаблон Telegram безопасен без экранирования. Для user scope копия файла URL принадлежит `rw-panel` (0600), для system scope — root (0600).

### Pattern 3: Guard смены тега
**What:** в роли `panel` перед `stack.yml`: прочитать развёрнутые `Image=` из `~/.config/containers/systemd/{remnawave,remnawave-db,remnawave-redis,remnawave-subscription-page}.container` (путь каталога подтверждён кодом decommission: `{{ xvpn_node_home }}/.config/containers/systemd/remnanode.container`) и сравнить с желаемыми. Источник правды — файлы units, а не state-файл: так обновление сработает и на установке, поднятой в фазах 2-4 без state-файла.
- нет файлов (первая установка) -> ничего не делать;
- мажор Postgres сменился -> `fail` до любых изменений (D-09);
- хотя бы один из 4 образов отличается -> pre-update дамп (если контейнер БД работает; иначе `fail`, а не молчаливый пропуск) -> запись state;
- в check-режиме дамп не снимается, сообщается «would dump».
Тег Traefik/ноды: только запись в state (D-05, D-08).

### Anti-Patterns to Avoid
- **Скрипт backup в `~rw-panel/bin`:** `[ASSUMED]` user_home_t может не исполняться из user-менеджера; использовать `/usr/local/sbin` (bin_t).
- **Ротация «оставь N файлов» после любого запуска:** при серии падений вытеснит все хорошие архивы (PITFALLS 17). Ротировать только после успешного `mv`, считать только финализированные `.tar`.
- **`pg_dump | gzip` без pipefail** и запись сразу в финальное имя: пустой «валидный» файл.
- **Rollback через отдельный шаблонный код:** откат должен вызывать те же роли с подменёнными `xvpn_*_image`, иначе два пути рендера расходятся.
- **Webhook URL в аргументах процесса** (`curl https://...`): виден в `ps` и в unit journal.

### CI-матрица, VM-сценарии, примеры, документация (QA-04, QA-06, DOC-01..03)

- **Матрица.** `lint.yml` и `molecule-container.yml` (сейчас Python 3.12 жёстко) получают `strategy.matrix.include: [{core: "2.21", python: "3.12"}, {core: "2.22", python: "3.13"}]`, `python-version: ${{ matrix.python }}`, установка `pip install -r requirements-dev.txt "ansible-core==${{ matrix.core }}.*"`. В `molecule-node-vm.yml` матрица платформ `[alma10, rocky10, oracle10]` остаётся на 2.21; одна дополнительная нога `include: {platform: alma10, core: "2.22", python: "3.13", ...поля box как у alma10}`. Блок `include` уже существует с полями `box/box_version/box_url/...`; шаг `sed -i '/box_version:/d'` работает по `matrix.box_version == ''`, у alma10-ноги он пустой не будет, поэтому новая нога корректна. `.ansible-lint` уже содержит `supported_ansible_also: ["2.20", "2.21", "2.22"]`, `meta/runtime.yml` — `requires_ansible: ">=2.20.0"`; менять не нужно.
- **Full playbook.** `extensions/molecule/node-vm/converge.yml` сейчас импортирует `playbooks/panel.yml` и `playbooks/node.yml` по отдельности. Переход на `playbooks/site.yml` эквивалентен по составу. Значения из `examples/` подтягивать `include_vars` (group_vars/host_vars примера), затем `vars/node-vm.yml` с подменой адресов и Pebble. Так имена переменных примера проверяются живым прогоном. Шаг `idempotence` Molecule (в `test_sequence` уже есть) закрывает QA-04.
- **Примеры.** В `examples/inventory/`: `hosts.yml` (panel1 + node1), `group_vars/all.yml`, `group_vars/remnawave_panel.yml`, `host_vars/node1.yml` (с `xvpn_node_lan_cidrs`, `xvpn_node_lan_dns`), `vault.yml.example` с значениями `<from vault>`. Существующий `examples/gitlab-deploy/` оставить (там уже пин коллекций и объяснения). Защита от дрейфа: `scripts/check_examples.py` — каждое `xvpn_*` из примеров должно быть в какой-либо `argument_specs` или в явном allowlist внутренних переменных; плюс в `check.sh` `ansible-playbook --syntax-check -i examples/inventory playbooks/site.yml`. Не использовать в именах ключей слова `secret/password/token/gate_path` с литеральными значениями: правило gitleaks `xvpn-secret-key` сработает (placeholder `{{ ... }}`/`<...>`/`CHANGE_ME` разрешены).
- **README.** Текущий README содержит разделы Usage/Preflight/Panel host/Node host (Decoy, Profile override, Own addresses, LAN access, Node API access, Re-key, Check mode, Decommission, Reboot and residuals)/Development/Testing (286 строк). Раскладка: `docs/en/{quickstart,panel,node,lan-access,backup-restore-upgrade,troubleshooting}.md`, `docs/ru/{quickstart,backup-restore-upgrade,lan-access,troubleshooting}.md`, `docs/variables.md`. Содержимое RU-гайдов — перевод по D-19, не копия; в LAN-гайде сохранить предупреждения (CGNAT, own-address block, DNS без fallback). `docs/` и `examples/` не входят в `build_ignore`, значит попадут в tarball коллекции: это желательно.
- **Генератор справочника.** `scripts/gen_variables.py`: читает `roles/*/meta/argument_specs.yml` через PyYAML, группирует роль -> entrypoint -> переменная (таблица: имя, тип, обязательность, default, описание), экранирует `|`, заменяет `C(x)` на `` `x` ``, пишет `docs/variables.md`. Режим `--check` перегенерирует во временный файл и сравнивает с коммитом (`check.sh` вызывает его интерпретатором ansible-playbook, как `check_no_log.py`). Дополнительная проверка: переменные `defaults/main.yml`, отсутствующие в спецификации, выводятся списком (сейчас `xvpn_edge_dynamic_dir`, `xvpn_edge_home`); решить: внутренние (allowlist) или добавить в specs.
- **Контейнерный тир.** В нём нет SELinux и нет настоящего sshd/fail2ban: проверять там рендер, `systemd-analyze verify`, assert'ы переменных и переключатели; поведение — только VM-тир. Это согласуется с `XVPN_*` оговоркой Phase 1/PITFALLS 20.

### Pitfall 13: «latest нигде не используется» не закрыт
**What goes wrong:** guard `not (xvpn_edge_traefik_image is search(':latest$'))` есть только в `roles/edge/tasks/main.yml:7,9`; у `xvpn_panel_*_image` и `xvpn_node_image` проверок нет, а образ без тега (неявный `latest`) не ловится нигде.
**How to avoid:** общий assert (в `podman_rootless` helper или в каждой роли) на все 7 образов: полное имя с реестром, тег или `@sha256:` обязателен, тег не из списка `latest|dev|main|master|edge|nightly`. Для D-09: мажор Postgres = первое число в теге `postgres:18.4`; тег без числового мажора (`postgres:alpine`) запретить.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| SSH drop-in с валидацией, reload | Собственный `template` + `sshd -t` | `fedora.linux_system_roles.sshd` | Уже в зависимостях, `validate` и handler готовы, пишет в `sshd_config.d` без конфликта с Include |
| Применение security-обновлений | cron/скрипт с `dnf upgrade --security` | `dnf-automatic` + `automatic.conf` | Штатный пакет BaseOS, режим `upgrade_type = security` |
| Блокировка перебора SSH | iptables/nft правила | `fail2ban` с `firewallcmd-rich-rules` | Стандартный action, учитывает firewalld |
| Проверка срока сертификата | Парсинг `acme-*.json`, расчёт дат | `openssl x509 -checkend <sec>` | Один код выхода, без разбора дат |
| Парсер архива при restore | Собственный распаковщик | `tar` с предварительной проверкой списка `tar -tf` | Защита от `../` и лишних членов |
| Справочник переменных | Ручной `docs/variables.md` | Генерация из `argument_specs` | Дрейф между ролью и документом |

**Key insight:** вся фаза строится из штатных компонентов EL10 (systemd, dnf-automatic, fail2ban, openssl, tar, pg_dump). Собственного кода нужно мало: два shell-скрипта (`xvpn-panel-backup`, `xvpn-notify`), один Python-скрипт (`gen_variables.py`) и YAML-задачи.

## Runtime State Inventory

> Фаза не переименовывает и не мигрирует, но вводит новое состояние на хостах и меняет формат контракта restore/rollback. Раздел оставлен в сокращённом виде.

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | Panel DB (volume `remnawave-db-data`, `roles/panel/templates/remnawave-db.volume.j2`: `VolumeName=remnawave-db-data`) — Reality-ключи и профили нод живут только в БД | Бэкап через `pg_dump`; после restore ноды, зарегистрированные позже бэкапа, потребуют `xvpn_node_rekey=true` (README «Re-key»: при отсутствии записи в Panel запуск падает с restore-or-opt-in сообщением) |
| Live service config | Токен автоматизации `xvpn-automation` лежит в БД и в файле `secrets/api-token` | После restore `bootstrap.yml` сам проверит токен (`GET /api/nodes`), при 401 отзовёт старый токен того же имени и создаст новый; поэтому restore завершается повторным прогоном роли `panel` |
| OS-registered state | Новые: system timers/services, user timer `rw-panel`, `/etc/ssh/sshd_config.d/00-xvpn-hardening.conf`, `/etc/fail2ban/jail.d/*.local`, `/etc/dnf/automatic.conf`, `/var/lib/xvpn/state/image-tags.yml` | Все создаются ролями; отключение переключателя должно убирать/выключать (решение planner: «выключено = не управляется» либо «выключено = удалено»; рекомендовано первое плюс документация) |
| Secrets/env vars | Новый секрет: webhook URL (`xvpn_notify_webhook_url`), файл 0600 на каждом хосте и user-копия на Panel | `no_log`, `diff: false`, добавить имя в `SENSITIVE` в `scripts/check_no_log.py`, добавить в правило gitleaks `xvpn-secret-key` ключевое слово `webhook_url` |
| Build artifacts | None — подтверждено: коллекция не содержит компилируемых артефактов, `galaxy.yml` `build_ignore` исключает `scripts`, `.github`, `.planning` | `docs/` и `examples/` НЕ в `build_ignore` и попадают в сборку; это желательно для публикации |

## Common Pitfalls

### Pitfall 1: restore затирает токен и подписочную страницу
**What goes wrong:** на новом хосте `panel.yml` создаёт временного админа и токен; `pg_restore --clean` заменяет БД, и файл `secrets/api-token` указывает на токен, которого в восстановленной БД нет. Subscription-page получает 502.
**Why it happens:** токен существует и в БД, и в файле (`bootstrap.yml`).
**How to avoid:** после restore запускать роль `panel` ещё раз (reconcile токена уже реализован: «Lost or rejected token: revoke ... then create»), затем перезапуск subpage по изменению env (`restart_stale`).
**Warning signs:** `/api/nodes` отвечает 401 с токеном из файла.

### Pitfall 2: двойной дамп и «самоуничтожающийся» откат
**What goes wrong:** rollback меняет теги обратно; guard видит смену тега и снимает ещё один дамп уже с БД новой версии, а state-файл перезаписывается (previous/current меняются местами).
**How to avoid:** rollback задаёт внутренний флаг (например `xvpn_panel_update_guard_skip: true` через `include_role vars`), guard при нём не дампит и не пишет «previous». State после отката помечается `rolled_back: true` и сохраняет исходный `predump`.

### Pitfall 3: guard секретов блокирует restore на новом хосте
**What goes wrong:** `roles/panel/tasks/secrets.yml` падает, если секретов нет, а volume `remnawave-db-data` есть (`stat .../volumes/remnawave-db-data`), и наоборот генерирует новые секреты на пустом хосте.
**How to avoid:** сценарий (b): сначала положить `panel-secrets.yml` из архива (0600, владелец `rw-panel`), потом `panel.yml`. Сравнить иммутабельные ключи (`app_secret`, `postgres_password`, `metrics_*`, `admin_password`) с уже имеющимся файлом; расхождение = отказ.
**Warning signs:** сообщение «refusing to generate new secrets».

### Pitfall 4: потеря доступа по SSH
**What goes wrong:** `PasswordAuthentication no` применён, когда Ansible входит по паролю, или более ранний drop-in (`01-*`) переопределяет значения.
**How to avoid:** (1) guard «сессия аутентифицирована ключом»: прочитать `SSH_CONNECTION` в задаче с `become: false` (под `sudo` переменная может не сохраниться, `[ASSUMED]`), извлечь `<client_ip> <client_port>`, затем `journalctl -u sshd` на строку `Accepted publickey for <user> from <ip> port <port>` `[ASSUMED формат]`; (2) drop-in с префиксом `00-`; (3) после `meta: flush_handlers` проверить `sshd -T` на фактические значения; (4) валидация `sshd -t` уже в `validate:` LSR. Для не-SSH соединений (`ansible_connection` local/podman/docker, контейнерный тир) шаг пропускается и тестируется только в VM.
**Warning signs:** `sshd -T | grep -i passwordauthentication` отдаёт `yes` после применения.

### Pitfall 5: fail2ban банит оператора и теряет баны при reload firewalld
**What goes wrong:** опечатки ключа у оператора/CI -> бан контроллера; `firewall-cmd --reload` сбрасывает runtime rich rules fail2ban; action может писать в зону по умолчанию, а не в зону публичного интерфейса.
**How to avoid:** `ignoreip` по умолчанию `127.0.0.1/8 ::1` плюс переменная для адресов операторов/контроллера (документировать); не вызывать reload firewalld из новых задач; проверить в VM, что бан попадает в нужную зону `[ASSUMED]` (в Molecule single-interface стенде зона одна, поэтому тест не докажет многозонный случай, это нужно записать в документацию).
**Warning signs:** `fail2ban-client status sshd` показывает банов 0 при реальной атаке; `firewall-cmd --list-rich-rules` без правил.

### Pitfall 6: мета-пакет `fail2ban` тянет `fail2ban-sendmail`
**What goes wrong:** `dnf install fail2ban` устанавливает `fail2ban-firewalld`, `fail2ban-sendmail`, `fail2ban-server` `[VERIFIED: primary.xml EPEL 10]`; `sendmail`-действия без MTA бесполезны и расширяют поверхность.
**How to avoid:** ставить `fail2ban-server fail2ban-firewalld fail2ban-systemd`; `fail2ban-selinux` придёт условной зависимостью `(fail2ban-selinux if selinux-policy-targeted)` `[VERIFIED: primary.xml]`.

### Pitfall 7: EPEL недоступен на Oracle Linux и Rocky/Alma без extras
**What goes wrong:** `epel-release` — пакет репозитория extras (Rocky/Alma); на Oracle Linux пакет называется `oracle-epel-release-el10`. Роль фаз 1-4 EPEL не подключала (grep по репозиторию пуст).
**How to avoid:** выбор имени по `ansible_facts['distribution']`, включение `epel` при необходимости, сообщение при недоступности. VM-матрица уже включает alma10, rocky10, oracle10 — fail2ban проверяется на всех трёх.

### Pitfall 8: dnf-automatic без reboot и без оповещения
**What goes wrong:** обновление ядра применено, перезагрузки нет, оператор не знает (PITFALLS 23).
**How to avoid:** `reboot = never` (D-18) и отдельный необязательный таймер `xvpn-reboot-check`: `dnf needs-restarting -r` возвращает код 1 при необходимости перезагрузки `[CITED: dnf-plugins-core.readthedocs.io]`, юнит «падает» -> общий OnFailure-хук (D-13). Ограничения `[ASSUMED]`: имена unit'ов `dnf-automatic.service`/`dnf-automatic.timer` и штатный `/etc/dnf/automatic.conf` (RPM не удалось распаковать: нет rpm2cpio/cpio). Конфиг dnf-automatic читается одним файлом (аргумент командной строки), drop-in каталога нет `[CITED: dnf.readthedocs.io/en/latest/automatic.html]`: править `automatic.conf` через `community.general.ini_file` (ключи `upgrade_type`, `apply_updates`, `download_updates`, `reboot`, `emit_via`).

### Pitfall 9: aar-doc/antsibull ломаются на текущих specs
**What goes wrong:** см. Alternatives. Для собственного скрипта: в `argument_specs` встречаются `|` внутри описаний (`<tcp|udp>`), Ansible-разметка `C(...)`, `required`, `default` с Jinja-выражениями.
**How to avoid:** экранировать `|` как `\|`, заменять `C(x)` на `` `x` ``, выводить `default` как есть в code-span, сортировать по имени роли/entrypoint/переменной для детерминизма, отдельным списком показывать «в `defaults/main.yml`, но не в specs» (сейчас: `xvpn_edge_dynamic_dir`, `xvpn_edge_home`) `[VERIFIED: запуск в этой сессии]`.

### Pitfall 10: линт на Python 3.13
**What goes wrong:** нога 2.22 требует Python >= 3.13; в этой сессии `ansible-lint 26.11.0` на Python 3.14 (с ansible-core 2.22.0 и 2.21.7) выдал 2 предупреждения `jinja[spacing]` в `roles/edge/tasks/decoy.yml:27` и `:37` и опустил профиль до `min` («Profile 'production' was required, but 'min' profile passed») `[VERIFIED: запуск в этой сессии]`. CI работает на Python 3.12, где этого, по-видимому, нет.
**How to avoid:** первой задачей фазы прогнать `ansible-lint` на Python 3.13 в CI-ноге; если предупреждения воспроизводятся, переписать Jinja в `decoy.yml` (без изменения поведения: `idempotence`/verify nodes уже покрывают decoy). Это блокирует QA-06 lint-ногу.

### Pitfall 11: Python контроллера и `requirements-dev.txt`
**What goes wrong:** `ansible-core>=2.21,<2.22` блокирует 2.22; просто поднять верхнюю границу -> pip на Python 3.12 выберет 2.21.x, на 3.13 — 2.22.x, т.е. «матрицы» нет.
**How to avoid:** в файле `ansible-core>=2.21,<2.23`; в CI шаг `pip install -r requirements-dev.txt "ansible-core==${{ matrix.core }}.*"` (пересечение ограничений pip разрешит). Для 2.22 `python-version: "3.13"` через matrix include. После установки `ansible --version` в лог и assert на мажор.

### Pitfall 12: VM-тир уже длинный
**What goes wrong:** `molecule-node-vm.yml` имеет `timeout-minutes: 120`, три платформы; добавление бэкап/restore/update/rollback/hardening утяжелит каждую ногу.
**How to avoid:** тестовые сценарии бэкапа/restore/rollback выполнять один раз в `side_effect.yml` на одной платформе (alma10), на остальных — только converge+idempotence+verify; либо отдельный сценарий `ops-vm` по расписанию. Решение planner; зафиксировать бюджет времени.

## Code Examples

### SSH через LSR (D-15, D-16)
```yaml
# Source: roles/sshd в fedora.linux_system_roles 2.5.0 (tasks/install_config.yml, defaults/main.yml, vars/RedHat_10.yml)
- name: Hardening SSH | apply the drop-in through the LSR sshd role
  ansible.builtin.include_role:
    name: fedora.linux_system_roles.sshd
  vars:
    sshd_config_file: /etc/ssh/sshd_config.d/00-xvpn-hardening.conf
    sshd_config:
      PasswordAuthentication: false
      KbdInteractiveAuthentication: false
      PermitRootLogin: prohibit-password
      MaxAuthTries: "{{ xvpn_hardening_ssh_max_auth_tries }}"
      LoginGraceTime: "{{ xvpn_hardening_ssh_login_grace_time }}"
- name: Hardening SSH | reload before the effective-config check
  ansible.builtin.meta: flush_handlers
```
Проверенные факты LSR: дефолтный файл `00-ansible_system_role.conf`; для drop-in-каталога дефолты основного файла не пишутся; шаблон рендерит `false` как `no`; `validate` = `sshd -t -f %s`; handler `sshd_reload` вызывает `state: reloaded` `[VERIFIED: roles/sshd/{defaults,vars,templates,handlers,tasks}]`. Имя drop-in переопределяется, чтобы не пересекаться с операторским использованием LSR.

### Проверка срока сертификата
```bash
# Source: образец roles/node/tasks/gate.yml (openssl s_client -connect ... -servername ...)
openssl s_client -connect "$ADDR" -servername "$DOMAIN" </dev/null 2>/dev/null \
  | openssl x509 -noout -checkend "$((DAYS*86400))"   # rc=1: истекает в пределах порога
# дополнительно: issuer не "TRAEFIK DEFAULT CERT" (домен ещё без сертификата)
```
`ADDR`: `127.0.0.1:443` на Panel, `xvpn_edge_https_address` (`127.0.0.1:8443`) на ноде. Для теста оповещения порог задаётся огромным (например `xvpn_notify_cert_warn_days: 36500`).

### Бэкап (форма скрипта)
```bash
#!/usr/bin/env bash
set -euo pipefail
umask 077
tmp="$(mktemp -d "$BACKUP_DIR/.partial.XXXXXX")"; trap 'rm -rf "$tmp"' EXIT
podman exec remnawave-db pg_dump -Fc -U "$PG_USER" -d "$PG_DB" > "$tmp/db.dump"   # без -t, под pipefail
podman exec -i remnawave-db pg_restore --list < "$tmp/db.dump" >/dev/null          # целостность
install -m 0600 "$SECRETS_FILE" "$tmp/panel-secrets.yml"
printf 'format: 1\ncreated: %s\npostgres_image: %s\nbackend_image: %s\n...' ... > "$tmp/manifest.yml"
tar -C "$tmp" -cf "$tmp/archive.tar" db.dump panel-secrets.yml manifest.yml
mv "$tmp/archive.tar" "$BACKUP_DIR/xvpn-panel-$(date -u +%Y%m%dT%H%M%SZ).tar"    # финализация
# ротация только здесь, после успешного mv: ls -1t xvpn-panel-*.tar | tail -n +$((KEEP+1)) | xargs -r rm -f
```
`pg_dump` без пароля через локальный сокет внутри контейнера `[ASSUMED]` (образ postgres по умолчанию доверяет локальному сокету); если нет, пароль передаётся через `PGPASSWORD` из `postgres.env` внутрь `podman exec --env`. Pre-update архивы получают суффикс `-pre-update` и свою квоту ротации (чтобы серия обновлений не вытеснила регулярные дампы, а state-файл не ссылался на удалённый).

### Restore (порядок)
```yaml
# playbooks/restore.yml (структура)
# 1 assert xvpn_backup_restore_confirm | bool (D-04), assert archive source variables
# 2 tar -tf: ровно db.dump, panel-secrets.yml, manifest.yml; manifest.format in supported
# 3 сценарий b: foundation + положить secrets (0600, rw-panel), сверить иммутабельные ключи; панель развернуть panel.yml
# 4 systemctl --user stop remnawave.service (останавливает и subpage: Requires=remnawave.service)
# 5 podman exec -i remnawave-db pg_restore --clean --if-exists --no-owner -U ... -d ... < db.dump
# 6 start remnawave.service; wait healthy
# 7 include_role panel (reconcile токена, subpage env) ; вывести напоминание про xvpn_node_rekey для новых нод
```
Флаги `--clean --if-exists` и порядок «остановить backend» `[ASSUMED]`: подтвердить spike'ом в VM на реальной схеме Remnawave 3.4.11.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `molecule-podman` отдельным пакетом | `molecule-plugins[podman,vagrant]` | Ф1 | уже применено, не менять |
| ansible-core 2.21 как единственное ядро | 2.21 + 2.22 (2.22 требует Python >= 3.13) | 2.22.0 GA, 2.22.1 от 2026-11-30 | матрица QA-06 |
| fail2ban мета-пакет | subpackages `-server`, `-firewalld`, `-systemd` | EPEL 10 1.1.0-6 | без sendmail |
| cron для dnf-automatic | `dnf-automatic.timer` | штатно | systemd-only |

**Deprecated/outdated:**
- `ansible-core>=2.21,<2.22` в `requirements-dev.txt` — устарел после D-23.
- Тег `latest`/неявный `latest`: guard в `roles/edge/tasks/main.yml` проверяет только Traefik и decoy через `search(':latest$')`; образы Panel и ноды такого assert не имеют, а образ без тега (неявный `latest`) не ловится ни там, ни там. Нужен общий guard (см. Pitfall «latest» ниже).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | sshd пишет в журнал строку `Accepted publickey for <user> from <ip> port <port> ssh2` | Pitfall 4 | guard по ключу не сработает; fallback: `ExposeAuthInfo yes` + `SSH_USER_AUTH` через временный drop-in или отказ с явной переменной-подтверждением `xvpn_hardening_ssh_assume_key_auth` |
| A2 | `SSH_CONNECTION` не сохраняется под `sudo` (поэтому читать с `become: false`) | Pitfall 4 | если сохраняется, задача проще; не критично |
| A3 | `/usr/local/sbin` имеет метку `bin_t`, а user-менеджер `rw-panel` исполняет такой скрипт без AVC | Pattern 1 | user-таймер не стартует; запасной вариант: `ExecStart=/usr/bin/bash /usr/local/sbin/...` или метка `sefcontext` |
| A4 | `firewallcmd-rich-rules` fail2ban кладёт правила в зону по умолчанию, а не интерфейса | Pitfall 5 | баны не действуют, если интерфейс в другой зоне; закрывается параметром зоны action |
| A5 | Имена `dnf-automatic.service`/`.timer` и штатный `/etc/dnf/automatic.conf` на EL10 | Pitfall 8 | неверное имя unit'а в `OnFailure` drop-in; проверить `systemctl list-unit-files 'dnf-automatic*'` в VM |
| A6 | `dnf-automatic` завершается ненулевым кодом при ошибке (иначе OnFailure не сработает) | Alerting | тихий провал; запасной: проверка `systemctl is-failed` или emit через `command` |
| A7 | Образ postgres разрешает `pg_dump`/`pg_restore` по локальному сокету без пароля | Бэкап | скрипт падает; передавать `PGPASSWORD` |
| A8 | `pg_restore --clean --if-exists --no-owner` на схеме Remnawave 3.4.11 восстанавливает БД без ошибок и backend стартует | Restore | restore-spike в VM обязателен до плана |
| A9 | После restore токен автоматизации пересоздаётся `bootstrap.yml` без ручных шагов | Pitfall 1 | restore не завершается автоматически; тест в VM проверит |
| A10 | Molecule 26.11.0 корректно работает с ansible-core 2.22 на Python 3.13 | CI | нога 2.22 краснеет; обновить до 26.11.1 |
| A11 | Rocky/Alma/Oracle cloud-образы кладут `01-*.conf`/`50-*.conf` в `sshd_config.d`, они сортируются после `00-` | SSH | override работает; проверка `sshd -T` защищает от ошибки |
| A12 | `curl` и `openssl` есть в минимальной установке EL10 | Alerting | роль `notify` ставит оба явно (идемпотентно) |
| A13 | Локальный тег-алиас (`podman tag`) позволяет тестировать смену тега офлайн в VM | VM-сценарий update | пришлось бы использовать реальный старый/новый тег из реестра |
| A14 | Oracle Linux: `oracle-epel-release-el10` включает репозиторий EPEL с fail2ban | Pitfall 7 | fail2ban не ставится на oracle10-ноге |

## Open Questions (RESOLVED)

1. **Где проверять актуальность архива (staleness)?**
   - Known: D-13 вешает OnFailure на таймер бэкапа; PITFALLS 17 требует ещё «alert on staleness».
   - Unclear: нужен ли отдельный контроль «таймер не срабатывает» (линжер выключен, таймер отключён).
   - Recommendation: в `xvpn-cert-check`-подобном system-таймере добавить проверку возраста новейшего `.tar` (> 2 интервалов) на Panel; это 10 строк и закрывает PITFALLS 17. Решение planner.
   - **RESOLVED (Plan 05-04):** system-таймер `xvpn-panel-backup-age` (hourly) запускает `xvpn-panel-backup --check-age`; отказ, если новейший scheduled-архив старше `xvpn_backup_max_age_hours` (50), до первого архива считается от маркера `.deployed`; OnFailure-хук. System-, а не user-таймер, чтобы срабатывать и при сломанном user-менеджере/linger.

2. **Режим «выключено» для hardening-компонентов: удалять конфиг или не трогать?**
   - Recommendation: «не управляется» (не удалять уже применённое), задокументировать; полное снятие — операторская задача.
   - **RESOLVED (Plans 05-12..05-14, docs 05-17):** принято «не управляется»; переключатель `false` ничего не ставит и не удаляет; контейнерный тир (05-14) доказывает, что при `false` компонент не создаётся; ручное снятие описано в `docs/en/hardening-alerts.md`.

3. **Нужен ли restore-scenario b в Molecule как реальная «новая VM»?**
   - Recommendation: имитация в той же VM (остановить стек, `podman volume rm`, удалить каталог secrets, затем restore с архива, скопированного на контроллер) дешевле второй пары VM; снимает guard Pitfall 3 корректно.
   - **RESOLVED (Plan 05-08):** имитация в той же Panel-VM (`vm/ops/restore_new_host.yml`), вторая пара VM не нужна.

4. **Сохранять ли в архиве `secrets/api-token` и `admin-url`?**
   - Known: D-02 фиксирует только `panel-secrets.yml`.
   - Recommendation: не добавлять (формат — costly), токен воссоздаётся bootstrap'ом.
   - **RESOLVED (Plans 05-03, 05-07):** архив содержит только `db.dump`, `panel-secrets.yml`, `manifest.yml`; токен и admin-url воссоздаёт роль panel после restore (проверка `GET /api/nodes` = 200 в VM).

5. **Бюджет времени VM-тира** (Pitfall 12) — решение planner'а.
   - Known (замер 2026-12-01): нога `vm` ~22 мин, нога `node-vm` ~35 мин при `timeout-minutes: 120`.
   - **RESOLVED (Plans 05-03..05-11, решение planner):** лёгкие ops-файлы (`vm/ops/backup.yml`, `vm/ops/alerts.yml`, `node-vm/ops/alerts.yml`, по 3-4 мин) идут на всех ногах — у них есть вопросы SELinux/пакетов по дистрибутивам. Тяжёлые ops-файлы с вложенными прогонами (`vm/ops/restore.yml`, `vm/ops/restore_new_host.yml`, `vm/ops/update_rollback.yml` — ~45 мин суммарно; `node-vm/ops/rollback.yml` — ~12 мин) идут только на AlmaLinux-ногах: первая задача файла делает `meta: end_play`, если `ansible_facts['distribution'] != 'AlmaLinux'` (код restore/rollback не ветвится по дистрибутиву). Бюджет: нога `vm` alma10 ≤ ~75 мин, остальные `vm` ≤ ~30 мин; ноги `node-vm` ≤ ~55 мин; `timeout-minutes: 120` не меняется. Ops-файлы `vm` импортируются в начало `vm/side_effect.yml` (до play с перезагрузкой), чтобы post-reboot verify сверял состояние после ops; окно AVC (маркер prepare -> verify_runtime) их покрывает. Каждый план, добавляющий ops, фиксирует длительности ног в SUMMARY; если нога превысит 100 мин, executor останавливается с `## CHECKPOINT REACHED` (изменение таймаута или перенос ops в отдельный сценарий — решение пользователя).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| ansible-core | lint/syntax | ✓ (песочница) | 2.22.0; в venv 2.21.7 | — |
| ansible-lint | QA | ✓ | 26.11.0 | — |
| Python | tooling | ✓ | 3.14.4 (CI: 3.12/3.13) | — |
| molecule / yamllint / gitleaks | QA | ✗ (песочница) | — | работают в CI |
| podman, vagrant, libvirt, /dev/kvm | VM/контейнерный тир | ✗ (песочница) | — | только GitHub Actions; локально лишь `ansible-lint`, `--syntax-check`, unit-тесты |
| gh CLI, node | CI watch, GSD | ✓ | — | — |

**Missing dependencies with no fallback:** живой EL10 с SELinux enforcing в песочнице — все `[ASSUMED]` пункты закрываются только в CI VM-тире. Планировать «spike-first» задачи (restore, user-timer + SELinux, fail2ban zone) и закладывать цикл «CI -> исправление».
**Missing dependencies with fallback:** локальные molecule/yamllint — CI.

## Validation Architecture

`workflow.nyquist_validation: false` в `.planning/config.json`, раздел пропущен по инструкции. Краткая карта проверок (для planner'а):

| Requirement | Где проверяется |
|-------------|----------------|
| OPS-01, OPS-05 (юниты) | контейнерный тир: рендер + `systemd-analyze verify` на таймеры/сервисы (без запуска); VM-тир: `systemctl --user start`, проверка архива, ротации, ложного отказа (подмена команды дампа), `OnFailure` на тестовый sink |
| OPS-02, OPS-04 | VM-тир `side_effect`: marker (например `remnawave_internal_squad`), бэкап, изменение, restore, assert; смена тега через локальный алиас, assert state-файла и pre-update архива, rollback |
| HARD-01..04 | VM-тир (converge+idempotence): `sshd -T`, повторное SSH-подключение Molecule после reload, `fail2ban-client status sshd`, `systemctl is-enabled dnf-automatic.timer`; контейнерный тир только проверяет, что переключатели отключают |
| QA-04 | шаг `idempotence` Molecule (уже в `test_sequence` node-vm) |
| QA-06 | матрица CI |
| DOC-03 | `scripts/check.sh`: перегенерация и `diff` |

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes | SSH только ключи, guard против потери доступа (D-15) |
| V3 Session Management | no | — |
| V4 Access Control | yes | архив/секреты 0600, каталоги 0700, user-таймер под `rw-panel`; webhook-файл 0600 |
| V5 Input Validation | yes | assert формата URL webhook (схема http/https, без placeholder, без пробелов), валидация пути архива и состава tar, регулярные выражения тегов образов |
| V6 Cryptography | partial | шифрование архива вне v1 (OPS-V2-01); крипто-политики SSH не трогаем (crypto-policies) |
| V7 Logging | yes | URL и содержимое секретов не в журнале и не в выводе Ansible (`no_log`, `diff: false`, curl `-K` файл) |
| V14 Configuration | yes | `latest` и неявный `latest` запрещены, SELinux enforcing не ослабляется |

### Known Threat Patterns for Ansible + systemd + Podman

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Утечка архива бэкапа (Reality-ключи, секреты Panel) | Information disclosure | 0600/0700, документация о критичности, доставка с хоста оператором |
| Секрет webhook в `ps`/журнале | Information disclosure | curl `-K` файл, `no_log`, `LogLevelMax` не нужен |
| Path traversal / подмена содержимого архива при restore | Tampering | `tar -tf` allowlist из 3 имён, `--no-same-owner`, `manifest.format` проверка, `pg_restore --list` до разрушительных шагов, флаг подтверждения |
| SSRF/неожиданная схема в webhook URL | Spoofing/Tampering | `--proto '=http,https'`, assert схемы |
| Бан собственного оператора fail2ban | Denial of service | `ignoreip`, документация |
| Самоблокировка SSH | DoS | guard по журналу sshd + `sshd -t` + `sshd -T` |
| Автообновление пакетов ломает работающие контейнеры (PITFALLS 23) | Availability | `reboot = never`, `upgrade_type = security`, оповещение; документировать риск обновления `podman`/`netavark`/`passt` |
| Подмена образа плавающим тегом | Tampering | общий guard: тег обязателен, не `latest`/`dev`/`main`/`master`/`edge`/`nightly`; digest-пины (`@sha256:`) допускаются |

## Sources

### Primary (HIGH confidence)
- Репозиторий (прочитан в сессии): `roles/panel/{defaults,tasks,templates,vars}`, `roles/common`, `roles/podman_rootless`, `roles/edge`, `roles/node/tasks/{gate,decommission,main}.yml`, `playbooks/*.yml`, `extensions/molecule/node-vm/*`, `.github/workflows/*`, `scripts/check.sh`, `scripts/check_no_log.py`, `.gitleaks.toml`, `README.md`, `requirements*.{txt,yml}`, `meta/runtime.yml`, `.ansible-lint`
- `fedora.linux_system_roles` 2.5.0 `roles/sshd` (defaults, tasks, vars/RedHat_10.yml, templates, handlers) из `.ansible/collections`
- EPEL 10 `primary.xml.zst` (файлы и Requires fail2ban*), листинги Rocky 10 BaseOS/extras, Alma 10 extras, OL10 repo
- PyPI JSON: ansible-core, molecule, ansible-lint, aar-doc, antsibull-docs
- Запуск `aar-doc 2.4.0` и `antsibull-docs 2.29.2` на ролях репозитория; запуск `ansible-lint` под ansible-core 2.22.0 и 2.21.7
- `gsd-tools query package-legitimacy check --ecosystem pypi aar-doc antsibull-docs`

### Secondary (MEDIUM confidence)
- dnf.readthedocs.io/en/latest/automatic.html: опции `[commands]`, нет drop-in каталога `[CITED]`
- dnf-plugins-core.readthedocs.io needs_restarting: `-r` код выхода `[CITED]`
- `.planning/research/{PITFALLS,ARCHITECTURE,STACK}.md` проекта

### Tertiary (LOW confidence)
- Поведение на живом EL10 (см. Assumptions Log A1-A14): не проверялось, нет podman/libvirt/KVM

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH. RPM, PyPI и LSR sshd проверены по первичным данным.
- Architecture: MEDIUM-HIGH. Паттерны опираются на существующий код; Restore и user-timer под SELinux — spike в VM.
- Pitfalls: MEDIUM. Часть выведена из кода (token reconcile, secrets guard), часть из PITFALLS.md и не воспроизводилась.

**Research date:** 2026-12-01
**Valid until:** 2026-12-31 (быстро меняются: ansible-core 2.22.x, molecule 26.11.x; образы Remnawave)
