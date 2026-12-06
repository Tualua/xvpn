# Phase 5: Эксплуатация, hardening и готовность к публикации - Context

**Gathered:** 2026-12-01
**Status:** Ready for planning

<domain>
## Phase Boundary

Фаза готовит коллекцию к долгой эксплуатации и к публикации:
- Postgres Panel бэкапится по таймеру с ротацией. Restore-playbook восстанавливает Panel на тот же или на новый хост (OPS-01, OPS-02).
- Компонент обновляется сменой закреплённого тега. Перед сменой тега образа Panel-стека автоматически снимается дамп. Rollback-playbook возвращает предыдущий тег (OPS-03, OPS-04).
- Оператор получает оповещение, если сертификат скоро истечёт, а также если упал бэкап или dnf-automatic (OPS-05).
- Хост ужесточается: SSH drop-in, fail2ban, dnf-automatic. Каждый компонент выключается своей переменной (HARD-01..04).
- CI покрывает ansible-core 2.21 и 2.22. Повторный прогон полного `site.yml` даёт `changed=0` (QA-04, QA-06).
- Документация: короткий README на английском, `docs/en` и `docs/ru`, пример inventory и vault, справочник переменных, сгенерированный из `argument_specs` (DOC-01..03).

**Основной сценарий коллекции — доступ в LAN.** Ноды без LAN не планируются. Пример inventory и CI-проверка полного playbook используют топологию **Panel + 1 LAN-нода** (D-20). Формулировки «Panel + 2 ноды, одна с LAN» в ROADMAP (критерий 5 фазы 5) и в REQUIREMENTS (DOC-02) planner переписывает под эту топологию, как это делалось в Ф2 D-02 и Ф4 D-01.

В фазу **не входят**: offsite-бэкапы и шифрование (OPS-V2-01), мажорное обновление Postgres, CrowdSec, обязательный LAN на ноде (см. Deferred).

</domain>

<decisions>
## Implementation Decisions

### Бэкапы и restore (OPS-01, OPS-02)
- **D-01:** Дампы лежат **на Panel-хосте**, в каталоге 0700 в home `rw-panel`. Дамп снимается `pg_dump -Fc` через `podman exec` (PITFALLS 17: копировать файлы volume нельзя). Запускает его systemd **user**-таймер `rw-panel`. По умолчанию таймер срабатывает **ежедневно**, хранятся **последние 7 успешных** архивов. Расписание, N и каталог задаются переменными. Неудачный дамп не должен вытеснять успешные: запись идёт во временный файл, затем `mv` под pipefail. Забирать архивы с хоста — забота оператора, offsite остаётся в v2.
- **D-02:** **Каждый бэкап самодостаточен**: дамп БД и файл секретов Panel (`xvpn_panel_secrets_file`: JWT/APP-секреты, пароль PG и прочее по Ф2 D-07) лежат в **одном архиве 0600**. Без этих секретов дамп при восстановлении бесполезен. Архив критично чувствителен, и документация это прямо говорит. Шифрование age остаётся в v2. — **Reversibility:** costly — формат архива становится контрактом restore-playbook; при смене формата restore должен читать оба.
- **D-03:** Restore-playbook поддерживает **два сценария**: (a) **тот же хост**: выбор архива из локального каталога; (b) **новый хост** после потери старого: архив с контроллера (путь задаётся переменной) разворачивается на чистую установку Panel. Секреты из архива становятся секретами хоста, не вступая в конфликт с guard'ами расхождения Ф2 D-10. Ноды переподключаются сами, если домен Panel тот же. Restore проверяется в VM-тире (критерий 1).
- **D-04:** Restore и откат с восстановлением дампа — разрушительные операции. Они требуют **явного флага подтверждения**, по образцу `xvpn_node_decommission_confirm` (Ф3 D-08).

### Обновления и откат (OPS-03, OPS-04)
- **D-05:** Автоматический дамп перед обновлением запускается при смене тега **любого образа Panel-стека**: backend, postgres, valkey, subscription-page. Смена тегов Traefik и ноды дамп не запускает.
- **D-06:** Перед сменой тега роль записывает **state-файл на хосте**: прежние теги образов и имя дампа, снятого перед обновлением. Rollback-playbook берёт данные из этого файла и параметров не требует. После отката роль **явно напоминает**, что тег нужно вернуть в inventory, иначе следующий прогон снова обновит компонент. — **Reversibility:** costly — формат state-файла читают будущие версии rollback.
- **D-07:** Откат **backend и Panel-стека** = предыдущие теги **+ restore дампа**, снятого перед обновлением (миграции новой версии старый backend может не прочитать). Изменения данных после обновления теряются, и playbook об этом предупреждает. Нужен флаг подтверждения (D-04).
- **D-08:** Откат **нод и Traefik** выполняет **тот же rollback-playbook**, но возвращает только тег, без дампа (БД там нет). Один playbook на все хосты.
- **D-09:** Если меняется **мажорная версия Postgres** (например, 18 → 19), роль **останавливается с понятной ошибкой**. Разрешены только минорные обновления. Ручная процедура (дамп → новый кластер → restore) описана в документации. Тег `latest` и плавающие теги нигде не используются; это уже обеспечено закреплёнными переменными, и проверка сохраняется.

### Оповещения (OPS-05)
- **D-10:** Канал: **всегда** упавший systemd unit и запись в journal (видны в `systemctl --failed` и в любом внешнем мониторинге) **плюс опциональный webhook**. Если URL задан, `OnFailure=` делает POST. **URL хранится как секрет**: `no_log`, placeholder отвергается (DOC-04), в логи не попадает. E-mail/MTA не используется.
- **D-11:** Формат webhook: **простой текст в теле POST**, одна строка вида «хост: unit: сообщение» (с ntfy работает напрямую). Шаблон тела и `Content-Type` переопределяются переменными, чтобы можно было отправлять в Telegram Bot API, Slack и т.п.
- **D-12:** Порог по сертификату по умолчанию — **14 дней** до истечения (Traefik начинает продление за 30 дней), задаётся переменной. Проверяются сертификаты Panel (panel/subscription домены) и нод. Способ проверки (TLS-проба с SNI или чтение ACME store) выбирают research и planner.
- **D-13:** **Один общий OnFailure-хук** на все таймеры фазы: проверку сертификатов, бэкап и dnf-automatic. Тихий провал бэкапа опаснее, чем провал сертификата.

### Hardening (HARD-01..04)
- **D-14:** Hardening **включён по умолчанию**. Каждый компонент (SSH, fail2ban, dnf-automatic) выключается своей переменной (HARD-04).
- **D-15:** SSH drop-in по умолчанию: только ключи (`PasswordAuthentication no`, `KbdInteractiveAuthentication no`), `PermitRootLogin prohibit-password` (многие VPS выдаются с доступом только как root), лимиты `MaxAuthTries`/`LoginGraceTime`. **Защита от потери доступа:** перед применением роль проверяет, что текущая сессия Ansible аутентифицирована ключом, иначе отказывает. Конфиг валидируется `sshd -t`. Списки шифров вручную не трогаются, это дело crypto-policies (PITFALLS 23).
- **D-16:** Реализация: **`fedora.linux_system_roles.sshd`** (уже в зависимостях, 2.5.0) для drop-in и `sshd -t`. fail2ban и dnf-automatic — **короткие собственные задачи** (пакет, drop-in, сервис). Сторонние Galaxy-роли, работающие от root, не добавляются (правило «готовые роли проверенных издателей»).
- **D-17:** **fail2ban** из EPEL 10 с firewalld-action и `backend = systemd`. SSH-порт берётся из `xvpn_common_ssh_port`. **CrowdSec в v1 не используется** (официального репозитория el10 нет, HTTP-сценарии бесполезны при D-19 Ф2, пересекается с fail2ban) и отложен в v2.
- **D-18:** dnf-automatic ставит **только security-обновления** (`upgrade_type = security`) и **никогда не перезагружает хост** по умолчанию. О том, что нужна перезагрузка, оператор узнаёт через журнал и webhook (D-10/D-13). Переменная позволяет включить `when-needed`.

### Документация и CI (DOC-01..03, QA-04, QA-06)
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

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Требования и roadmap
- `.planning/ROADMAP.md` §Phase 5 — цель, критерии успеха 1–5. Критерий 5 нужно переписать под D-20.
- `.planning/REQUIREMENTS.md` §Operations, §Hardening, §Quality, §Documentation — OPS-01..05, HARD-01..04, QA-04, QA-06, DOC-01..03. DOC-02 нужно переписать под D-20. §v2 (OPS-V2-01) и Out of Scope.
- `.planning/PROJECT.md` — ограничения (SELinux enforcing, rootless, публичность) и Key Decisions.
- `.planning/STATE.md` §Blockers/Concerns — отложенные пункты (`molecule-vm` как required check, `--check` на неразвёрнутой ноде).

### Решения предыдущих фаз
- `.planning/phases/01-rootless-fundament-i-testovyy-stend/01-CONTEXT.md` — D-22 (VM-ноги), D-23 (нога 2.22 отложена до QA-06).
- `.planning/phases/02-panel-za-traefik-s-zaschischennym-vhodom/02-CONTEXT.md` — D-07 (секреты на Panel-хосте), D-10 (нет ротации, guard расхождения), D-11 (`no_log`, placeholder'ы), D-13/D-14 (ACME CA, Pebble), D-19 (access log без пути).
- `.planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-CONTEXT.md` — D-08 (флаг подтверждения для разрушительных операций).
- `.planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-CONTEXT.md` — D-03 (пустой `xvpn_node_lan_cidrs`), LAN-стенд VM-тира.

### Research проекта
- `.planning/research/PITFALLS.md` — Pitfall 17 (бэкапы из rootless-контейнера), 18 (теги и миграции), 23 (SSH/fail2ban/auto-updates на EL10), 1 (реальный IP клиента и fail2ban).
- `.planning/research/ARCHITECTURE.md` — таблица ролей (`common`/hardening, `backup`), Pattern 3 (версии как переменные), `playbooks/update.yml`, `backup_restore.yml`.
- `.planning/research/STACK.md` — fail2ban из EPEL 10, dnf-automatic, версии ansible-core 2.21/2.22 и Python.

### Upstream (читает research)
- `fedora.linux_system_roles.sshd` (в коллекции 2.5.0) — drop-in, валидация.
- Документация dnf-automatic (`upgrade_type`, `reboot`), fail2ban (`backend = systemd`, firewalld action).
- Генераторы документации из argument_specs: aar-doc, antsibull-docs.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `roles/panel/defaults/main.yml`: `xvpn_panel_home`, `xvpn_panel_secrets_file` (`secrets/panel-secrets.yml`), `xvpn_panel_env_dir`, переменные образов (`xvpn_panel_backend_image` и т.д.). Это источники для бэкапа, state-файла и триггера D-05.
- `roles/panel/templates/remnawave-db.container.j2` и `remnawave-db.volume.j2`: контейнер и volume Postgres, цель для `podman exec pg_dump`/`pg_restore`.
- `roles/edge/vars/main.yml`: имя ACME store для каждого CA (`acme-<ca>.json`), полезно для проверки сертификата.
- `roles/common/` (`firewalld.yml`, `xvpn_common_ssh_port`, SSH lockout guard): естественное место или сосед для hardening.
- Флаг подтверждения decommission в `roles/node/tasks/decommission.yml`: образец для D-04.
- `scripts/check.sh`, `scripts/check_no_log.py`: общий quality gate, сюда же добавляется проверка дрейфа справочника (D-24).
- `examples/gitlab-deploy/`: существующий пример inventory, отправная точка для `examples/` (D-20).

### Established Patterns
- Rootless user-юниты под сервисным пользователем с linger. Таймеры бэкапа и проверок по возможности тоже user-юниты; dnf-automatic и fail2ban системные.
- Секреты в файлах 0600 на хосте, `no_log` на всех задачах с секретами, placeholder'ы отвергаются assert'ом.
- Molecule: контейнерный тир (`container`, `preflight`, `node`) и VM-тир (`vm`, `node-vm`), Pebble вместо production LE.
- ansible-lint production profile, yamllint, gitleaks в `scripts/check.sh`.

### Integration Points
- `playbooks/site.yml` (panel → node): сюда встраивается hardening для всех хостов.
- Новые playbook'и: restore, rollback (рабочие имена `backup_restore.yml`/`rollback.yml` — выбирает planner).
- `.github/workflows/lint.yml`, `molecule-container.yml`, `molecule-node-vm.yml`: матрица ansible-core (D-23).
- `requirements-dev.txt`: пин `ansible-core>=2.21,<2.22` нужно параметризовать по ногам.

</code_context>

<specifics>
## Specific Ideas

- Пользователь подчеркнул: «Нод без LAN пока НЕ планируется. Смысл проекта — доступ в LAN». Примеры, quickstart и CI строятся вокруг LAN-ноды.
- Webhook должен работать с ntfy без адаптера (простой текст).
- Пользователь спрашивал про CrowdSec вместо fail2ban или вместе с ним. Решение: fail2ban в v1, CrowdSec в v2.

</specifics>

<deferred>
## Deferred Ideas

- **CrowdSec** как альтернативный (переключаемый) IPS-бэкенд — v2, когда появится официальный репозиторий el10. Нужно проверить сосуществование bouncer с firewalld и отключение центрального API.
- **Обязательный LAN на ноде** (пустой `xvpn_node_lan_cidrs` → ошибка). Пользователь решил пока не менять (D-21); если понадобится, это отдельная задача, она затрагивает тесты фазы 3.
- **Автомиграция мажорной версии Postgres** через dump/restore — вне v1 (D-09).
- **Offsite-бэкапы и шифрование age** — уже в v2 (OPS-V2-01).
- **Пример с несколькими нодами в CI** — только в документации (D-20).

</deferred>

---

*Phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii*
*Context gathered: 2026-12-01*
