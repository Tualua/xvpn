# Phase 5: Эксплуатация, hardening и готовность к публикации - Pattern Map

**Mapped:** 2026-12-01
**Files analyzed:** 29 (новые и изменяемые)
**Analogs found:** 25 / 29 (все пути проверены как git-tracked; зеркал `.gsd/capabilities` в аналогах нет)

Имена ролей и файлов ниже рабочие (CONTEXT: выбирает planner). Номера строк относятся к текущему состоянию репозитория.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `roles/backup/tasks/main.yml` (+ шаблоны скрипта, `.service`, `.timer`; age-юниты) | role (user timer + script) | batch | `roles/panel/tasks/stack.yml` + `roles/podman_rootless/tasks/restart_stale.yml` | role-match |
| `roles/backup/tasks/script.yml` (каталог бэкапов 0700 + скрипт; общий для `main` и `pre_update`) | task-file | file-I/O | `roles/panel/tasks/stack.yml` строки 14-31 | role-match |
| `roles/backup/tasks/pre_update.yml` | guard / task-file | request-response | `roles/panel/tasks/secrets.yml` (guard + assert; в read_first Plan 05-10) | partial |
| `roles/backup/tasks/restore_validate.yml` (флаг подтверждения, allowlist tar, manifest) | task-file | file-I/O | `roles/node/tasks/main.yml:108-116` (confirm assert) + `roles/node/tasks/decommission.yml` | role-match |
| `roles/backup/tasks/restore_stage.yml` (размещение/сверка `panel-secrets.yml`) | task-file | file-I/O | `roles/panel/tasks/secrets.yml` строки 40-50 | role-match |
| `roles/backup/tasks/restore_apply.yml` (stop, `pg_restore`, start, wait; общий с rollback) | task-file | CRUD | `roles/node/tasks/decommission.yml` (user-scope stop) + `roles/panel/tasks/bootstrap.yml` (ожидание backend) | role-match |
| `roles/backup/meta/{main,argument_specs}.yml` | config | - | `roles/common/meta/{main,argument_specs}.yml` | exact |
| `roles/notify/tasks/main.yml` (+ `xvpn-notify@.service`, скрипт, cert-check timer) | role (system+user units) | event-driven | `roles/node/tasks/gate.yml` (openssl-проба) + `roles/panel/tasks/stack.yml` (рендер, no_log) | partial |
| `roles/hardening/tasks/{main,ssh,fail2ban,dnf_automatic}.yml` | role | request-response (config) | `roles/common/tasks/main.yml` + `roles/common/tasks/firewalld.yml` | role-match |
| `roles/podman_rootless/tasks/image_state.yml`, `image_deployed.yml`, `image_ref_validate.yml` (helpers) | utility task-file | file-I/O | `roles/podman_rootless/tasks/restart_stale.yml` | exact (формат inputs) |
| `roles/panel/tasks/main.yml` (изм.: guard смены тега, вызов backup) | role (modify) | request-response | сам файл, строки 37-42 | exact |
| `roles/panel/tasks/secrets.yml` (изм.: restore-совместимость guard'а) | role (modify) | file-I/O | сам файл, строки 21-37 | exact |
| `roles/{edge,node,panel}/tasks/*` общий assert тегов образов | validation | - | `roles/edge/tasks/main.yml:1-30` | exact |
| `playbooks/restore.yml` | playbook | request-response | `playbooks/panel.yml` + `playbooks/foundation.yml` | role-match |
| `playbooks/rollback.yml` | playbook | request-response | `playbooks/node.yml` (`end_host` + confirm) | role-match |
| `playbooks/panel.yml`, `playbooks/node.yml` (изм.: roles hardening/backup/notify) | playbook (modify) | - | сами файлы | exact |
| `scripts/gen_variables.py` | utility | transform | `scripts/check_no_log.py` | role-match |
| `scripts/check_examples.py` | utility | transform | `scripts/check_no_log.py` / `scripts/check_until_set_fact.py` | role-match |
| `scripts/check.sh` (изм.: drift gate, examples syntax-check) | config/gate | batch | сам файл | exact |
| `scripts/check_no_log.py` (изм.: SENSITIVE + webhook) | utility | transform | сам файл, строки 14-35 | exact |
| `.gitleaks.toml` (изм.: ключевое слово `webhook_url`) | config | - | сам файл (правило `xvpn-secret-key`) | exact |
| `requirements-dev.txt` | config | - | сам файл (строки 3-4) | exact |
| `.github/workflows/lint.yml` (матрица core) | CI | batch | сам файл | exact |
| `.github/workflows/molecule-container.yml` (матрица core) | CI | batch | сам файл (строки 28-38) | exact |
| `.github/workflows/molecule-node-vm.yml` (нога 2.22) | CI | batch | сам файл (строки 30-64) | exact |
| `extensions/molecule/node-vm/converge.yml` (-> site.yml + examples) | test | batch | сам файл | exact |
| `extensions/molecule/node-vm/side_effect.yml` (backup/restore/rollback/hardening) | test | event-driven | сам файл | exact |
| `extensions/molecule/node-vm/verify.yml`, `vars/node-vm.yml` | test | - | сами файлы | exact |
| `extensions/molecule/container/{converge,verify}.yml` (рендер юнитов, переключатели) | test | - | сами файлы | exact |
| `tests/unit/test_gen_variables.py` (опц.) | test | transform | `tests/unit/test_node_secret.py` | role-match |
| `examples/inventory/{hosts.yml,group_vars/*,host_vars/*,vault.yml.example}` | config / example | - | `examples/gitlab-deploy/inventory/hosts.yml` | role-match |
| `docs/{en,ru}/*.md`, `docs/variables.md`, README | docs | - | текущий `README.md` | partial |

## Pattern Assignments

### Новые роли: `meta/main.yml` и `meta/argument_specs.yml`

**Analog:** `roles/common/meta/main.yml` (1-12) и `roles/common/meta/argument_specs.yml` (1-28). `scripts/check.sh` падает, если у роли нет `meta/argument_specs.yml`.

```yaml
---
galaxy_info:
  author: Dmitry Popovich
  description: <одна строка>
  license: GPL-3.0-or-later
  min_ansible_version: "2.20"
  platforms:
    - name: EL
      versions:
        - "10"
  galaxy_tags: []
dependencies: []
```
```yaml
---
argument_specs:
  main:
    short_description: ...
    options:
      xvpn_<role>_<name>:
        description: ...
        type: bool
        default: false
```
Замечание (RESEARCH Pitfall 9): в specs каждый entrypoint (`pre_update`, `restore_validate`, `restore_stage`, `restore_apply`) должен иметь только `short_description` (текущий стиль). Переменные из `defaults/main.yml` без записи в specs (сейчас `xvpn_edge_dynamic_dir`, `xvpn_edge_home`) генератор выводит отдельным списком. Новые роли не должны повторять этот дрейф.

---

### `roles/backup` (user timer `rw-panel`, скрипт дампа)

**Analog (развёртывание user-units и рестарт):** `roles/podman_rootless/tasks/restart_stale.yml`; (рендер env 0600, no_log): `roles/panel/tasks/stack.yml`.

**Паттерн выполнения команд в user-менеджере** (restart_stale.yml 57-67), копировать для `systemd_service scope: user` над `.timer`:
```yaml
- name: Restart stale | restart the unit
  ansible.builtin.systemd_service:
    name: "{{ xvpn_podman_rootless_restart_unit }}"
    scope: user
    state: restarted
  become: true
  become_user: "{{ xvpn_podman_rootless_restart_user }}"
  become_method: ansible.builtin.sudo
  environment:
    XDG_RUNTIME_DIR: "/run/user/{{ ansible_facts['getent_passwd'][xvpn_podman_rootless_restart_user][1] }}"
```
Перед этим обязателен `getent passwd` (restart_stale.yml 8-11, panel/main.yml 24-35 с `fail_key: false` + assert «service user does not exist»).

**Рендер файла с секретом** (stack.yml 22-31): `template` + `owner/group {{ xvpn_panel_user }}` + `mode: "0600"` + `diff: false` + `no_log: true`. Каталог бэкапов: `file state: directory mode "0700"` по образцу stack.yml 14-20 (`xvpn_panel_env_dir`) и secrets.yml 5-11 (`{{ xvpn_panel_home }}/secrets`).

**Источники значений:** `roles/panel/defaults/main.yml`: `xvpn_panel_home` (61), `xvpn_panel_secrets_file` (62), `xvpn_panel_env_dir` (63), образы (10, 17-19). Контейнер БД: `ContainerName=remnawave-db`, `HealthCmd=pg_isready -U {{ xvpn_panel_postgres_user }} -d {{ xvpn_panel_postgres_db }}` (`roles/panel/templates/remnawave-db.container.j2`), volume `remnawave-db-data`.

**Скрипт и юниты:** образца timer в репозитории нет (grep по `OnFailure|.timer` пуст). Использовать форму из RESEARCH §Pattern 1 и §Бэкап (скрипт в `/usr/local/sbin`, `set -euo pipefail`, tmp + `mv`, ротация после `mv`). Сами `.service`/`.timer` шаблонизировать как обычные `template` в `~/.config/systemd/user/` (не Quadlet, `podman_rootless/tasks/quadlet.yml` для них не подходит: он принимает только Quadlet-спеки).

---

### `roles/panel/tasks/main.yml` (изменение: guard смены тега, D-05/D-06/D-09)

**Analog:** сам файл. Точка встраивания: между `secrets.yml` (строка 37-38) и `stack.yml` (40-41).

```yaml
- name: Panel | generate-once secrets file
  ansible.builtin.include_tasks: secrets.yml

# <-- сюда: include_role backup, tasks_from: pre_update (guard, дамп, state-файл)

- name: Panel | deploy the Postgres, Valkey and backend stack
  ansible.builtin.include_tasks: stack.yml
```
**Источник «развёрнутого» тега:** файлы `~/.config/containers/systemd/{remnawave,remnawave-db,remnawave-redis,remnawave-subscription-page}.container` (путь подтверждён `roles/node/tasks/decommission.yml:35`: `{{ xvpn_node_home }}/.config/containers/systemd/remnanode.container`). Читать `slurp` + `regex_search('^Image=(.+)$')`; не state-файл (RESEARCH Pattern 3).

**Общий assert тегов (Pitfall 13)**, копировать форму из `roles/edge/tasks/main.yml:1-30`:
```yaml
- name: Edge | validate the inputs
  ansible.builtin.assert:
    that:
      - xvpn_edge_traefik_image is search(':[^/:]+$')
      - not (xvpn_edge_traefik_image is search(':latest$'))
    fail_msg: >-
      Invalid edge inputs: ... the image tags (exact, not latest) ...
    quiet: true
```
Расширить на все 7 образов (panel x4, node, traefik, decoy) и добавить `latest|dev|main|master|edge|nightly`; major Postgres = первое число тега `xvpn_panel_postgres_image` (`postgres:18.4`).

**Rollback без двойного дампа (Pitfall 2):** внутренний флаг `xvpn_panel_update_guard_skip` передаётся через `include_role ... vars`, как `xvpn_podman_rootless_quadlet_*` в stack.yml 60-66.

---

### `roles/panel/tasks/secrets.yml` (изменение, restore сценарий b)

**Analog:** сам файл, guard на строках 21-37:
```yaml
- name: Panel secrets | refuse to generate new secrets next to an existing database volume
  ansible.builtin.assert:
    that:
      - xvpn_panel_secrets_stat.stat.exists or not xvpn_panel_db_volume_stat.stat.exists
    fail_msg: >-
      panel-secrets.yml is missing but the database volume remnawave-db-data exists: restore the secrets file
      from backup (Phase 5) ...
```
Сообщение уже ссылается на Phase 5; обновить указанием на `playbooks/restore.yml`. Restore кладёт `panel-secrets.yml` (0600, `rw-panel`) до `panel.yml`, поэтому guard проходит. Парсинг и список ключей `xvpn_panel_secret_keys` (app_secret, postgres_password, metrics_*, admin_password, gate_*) - образец для сверки иммутабельных ключей при restore (`slurp` + `from_yaml` под `no_log: true`, строки 40-50).

---

### `roles/backup/tasks/restore_{validate,stage,apply}.yml` и `playbooks/restore.yml`, `playbooks/rollback.yml` (D-03, D-04, D-07, D-08)

**Analog флага подтверждения:** `roles/node/tasks/main.yml:108-116` (и дефолт `roles/node/defaults/main.yml:43`: `xvpn_node_decommission_confirm: false`):
```yaml
    - name: Node | require the decommission confirmation
      ansible.builtin.assert:
        that:
          - xvpn_node_decommission_confirm | bool
        fail_msg: >-
          xvpn_node_state is absent: set xvpn_node_decommission_confirm: true to remove node ... (D-08)
        quiet: true
      when: xvpn_node_state == 'absent'
```
Копировать для `xvpn_backup_restore_confirm` / `xvpn_rollback_confirm` (assert первым в плее, до любых изменений).

**Analog структуры разрушительной операции:** `roles/node/tasks/decommission.yml`: заголовок-комментарий с перечнем «Removed / Kept», остановка user-unit (35-51), удаление Quadlet через `include_role podman_rootless tasks_from: quadlet` со `state: absent` (53-69), чтение состояния с `check_mode: false` + `changed_when: false` (105-112).

**Analog playbook:** `playbooks/node.yml:1-23` (preflight-плей с `meta: end_host` по условию) и `playbooks/foundation.yml` (foundation = common + podman_rootless) для сценария b:
```yaml
  pre_tasks:
    - name: Skip the preflight when the node is decommissioned
      ansible.builtin.meta: end_host
      when: xvpn_node_state | default('present') == 'absent'
```
Порядок restore (RESEARCH §Restore): assert confirm -> `tar -tf` allowlist 3 имён + `manifest.format` -> (b) foundation + secrets -> stop `remnawave.service` (user scope, паттерн restart_stale) -> `podman exec -i remnawave-db pg_restore --clean --if-exists --no-owner` (`command` с `stdin`/`argv`, не shell) -> start -> повторный `include_role panel` (reconcile токена в `roles/panel/tasks/bootstrap.yml`).

**Rollback одним playbook на все хосты (D-08):** читать state-файл `slurp` на хосте; для Panel-стека вызвать `restore.yml`-логику с подменёнными `xvpn_panel_*_image`; для node/Traefik только вернуть тег. Не дублировать шаблоны: вызывать те же роли (Anti-pattern в RESEARCH).

---

### `roles/podman_rootless/tasks/image_state.yml` (общий helper, D-06)

**Analog:** `roles/podman_rootless/tasks/restart_stale.yml` (стиль «single interface», заголовок с перечнем входных переменных, `xvpn_podman_rootless_*` префикс) и `quadlet.yml:1-4`:
```yaml
---
# Single deployment interface for Quadlet units (D-10). Inputs:
#   xvpn_podman_rootless_quadlet_user, xvpn_podman_rootless_quadlet_specs,
#   xvpn_podman_rootless_quadlet_activate
```
Вызывается как `include_role: name: xvpn.remnawave.podman_rootless tasks_from: image_state` (образец вызова: `roles/panel/tasks/stack.yml:60-66`, `roles/node/tasks/decommission.yml:61-69`). Файл state: `/var/lib/xvpn/state/image-tags.yml`, root:root 0600 (формат - контракт, поле `format: 1`).

---

### `roles/hardening` (SSH, fail2ban, dnf-automatic; D-14..D-18)

**Analog:** `roles/common/tasks/main.yml` (структура: assert входов -> проверка -> `dnf` -> сервис -> include_tasks). Копировать:

```yaml
- name: Common | install the baseline packages
  ansible.builtin.dnf:
    name: "{{ xvpn_common_packages }}"
    state: present

- name: Common | enable and start firewalld
  ansible.builtin.systemd_service:
    name: firewalld
    enabled: true
    state: started
  when: not xvpn_common_firewalld_offline

- name: Common | configure the firewall
  ansible.builtin.include_tasks: firewalld.yml
```
**Переключатели (HARD-04):** булевы `xvpn_hardening_{ssh,fail2ban,dnf_automatic}_enabled` в `defaults` и `argument_specs` (формат `type: bool`, `default:` как у `xvpn_common_firewalld_offline`, specs 15-18); каждый подфайл подключается `include_tasks ... when: <flag> | bool`.

**Защита от потери доступа SSH:** образец существующего guard'а - `xvpn_common_ssh_port` (specs 19-24; используется в `roles/common/tasks/firewalld.yml` как SSH lockout guard). SSH-порт для fail2ban брать оттуда же. Для SSH drop-in использовать `include_role: fedora.linux_system_roles.sshd` (в зависимостях; образец вызова LSR - `roles/podman_rootless/tasks/quadlet.yml:38-48`):
```yaml
- name: Deploy Quadlet specs through the LSR podman role
  ansible.builtin.include_role:
    name: fedora.linux_system_roles.podman
  vars:
    podman_pull_image: false
    podman_run_as_user: "{{ xvpn_podman_rootless_quadlet_user }}"
```
Готовый вызов sshd приведён в RESEARCH §Code Examples (`sshd_config_file: /etc/ssh/sshd_config.d/00-xvpn-hardening.conf`, затем `meta: flush_handlers` и проверка `sshd -T`).

**Defence-in-depth паттерн «читать состояние, затем fail»** (common/tasks/main.yml 21-40): `command` с `changed_when: false`, `check_mode: false`, `failed_when: false`, затем `fail` с понятным `msg`. Использовать для проверки `sshd -T` и guard'а публичного ключа.

**fail2ban/dnf-automatic:** образцов нет в репозитории; `community.general.ini_file` для `/etc/dnf/automatic.conf` (RESEARCH Pitfall 8), пакеты `fail2ban-server fail2ban-firewalld fail2ban-systemd` (Pitfall 6), EPEL по `ansible_facts['distribution']` (Pitfall 7).

---

### `roles/notify` (xvpn-notify@.service, cert-check, webhook; D-10..D-13)

**Analog пробы сертификата:** `roles/node/tasks/gate.yml:1-40`:
```yaml
- name: Node gate | install openssl
  ansible.builtin.dnf:
    name: openssl
    state: present
...
- name: Node gate | probe the certificate on the loopback entrypoint
  ansible.builtin.command:
    argv: >-
      {{ ['openssl', 's_client', '-connect', xvpn_edge_https_address, '-servername', xvpn_node_domain,
          '-verify_hostname', xvpn_node_domain]
         + (['-verify_return_error'] if xvpn_node_gate_verify_chain | bool else [])
         + (['-CAfile', xvpn_node_cert_gate_ca_file] if xvpn_node_cert_gate_ca_file | length > 0 else []) }}
    stdin: ""
```
Роль notify переносит ту же пробу в shell-скрипт таймера (`... | openssl x509 -noout -checkend`), адрес: `127.0.0.1:443` на Panel, `xvpn_edge_https_address` на ноде (`playbooks/node.yml:36`).

**Секрет webhook:** рендер по паттерну `roles/panel/tasks/stack.yml:22-31` (`mode: "0600"`, `diff: false`, `no_log: true`). Placeholder-отказ: паттерн assert из `roles/panel/tasks/main.yml:3-9` (`not (... is regex('(^|[.])example[.]...'))`) + `<...>`/`CHANGE_ME`/`{{ }}` (допустимые placeholder'ы гейтятся gitleaks, см. self-test `placeholders` в `scripts/check.sh`).

**Два scope:** system-экземпляр хука (root) и user-экземпляр `rw-panel` (запуск как в restart_stale.yml 57-67). `OnFailure=` не пересекает границу менеджеров.

---

### `playbooks/panel.yml`, `playbooks/node.yml` (изменение)

**Analog:** сами файлы. Добавить роли в конец списка (`panel.yml:40-44`, `node.yml:40-44`):
```yaml
  roles:
    - xvpn.remnawave.common
    - xvpn.remnawave.podman_rootless
    - xvpn.remnawave.edge
    - xvpn.remnawave.panel
```
Порядок по ARCHITECTURE был `common -> hardening -> podman_rootless -> edge -> panel -> backup -> notify`; планы фазы ставят notify раньше, чтобы юниты следующих ролей могли ссылаться на хук: Panel `common -> notify -> hardening -> podman_rootless -> edge -> panel -> backup`, node `common -> notify -> hardening -> podman_rootless -> edge -> node`. `playbooks/site.yml` (7 строк, `import_playbook` panel -> node) менять не нужно. Новые `restore.yml`/`rollback.yml` в `check.sh` попадают в syntax-check автоматически (`playbooks/*.yml`).

---

### `scripts/gen_variables.py` и `scripts/check_examples.py`

**Analog:** `scripts/check_no_log.py` (docstring-контракт, `import yaml`, `pathlib`, `sys.exit` при нарушении, обход `roles/*/...`):
```python
#!/usr/bin/env python3
"""Static DOC-04 guard: ... Walks roles/*/tasks/*.yml ..."""
import json
import pathlib
import re
import sys

import yaml
```
Читать `roles/*/meta/argument_specs.yml` через `yaml.safe_load`, детерминированная сортировка, режим `--check` (перегенерация во временный файл и сравнение). Экранировать `|` как `\|`, `C(x)` -> `` `x` ``.

**Подключение в gate:** `scripts/check.sh` 98-103 (интерпретатор ansible-playbook, т.к. PyYAML):
```bash
ANSIBLE_PYTHON="$(head -1 "$(command -v ansible-playbook)" | sed -n 's/^#![[:space:]]*//p' | awk '{print $1}')"
...
"$ANSIBLE_PYTHON" scripts/check_no_log.py
"$ANSIBLE_PYTHON" scripts/check_until_set_fact.py
```
Добавить рядом `"$ANSIBLE_PYTHON" scripts/gen_variables.py --check` и `check_examples.py`. Для syntax-check примера: цикл в `check.sh` 148-151 (`ansible-playbook --syntax-check -i localhost, "$f"`); для `examples/inventory` отдельная строка с `-i examples/inventory playbooks/site.yml`.

**Unit-тест (опц.):** `tests/unit/test_node_secret.py` + `check.sh` строка 106 (`python -m unittest discover -s tests/unit -t "$ROOT"`); `tests/unit/__init__.py` существует.

---

### `scripts/check_no_log.py`, `.gitleaks.toml` (изменение)

**Analog:** `scripts/check_no_log.py:14-35` список `SENSITIVE`; добавить:
```python
    r"\bxvpn_notify_webhook_url\b",
    r"\bwebhook_url\b",
```
Путь секретных файлов проверяется `SECRET_FILE` (`.env` и `/secrets/`), `SECRET_FILE_VAR`; если webhook-файл лежит вне `secrets/`, расширить `SECRET_FILE_VAR` (`xvpn_\w*webhook\w*_file`). Бэкап-архив содержит `panel-secrets.yml`: задачи `slurp`/`fetch` архива покрываются `READER_MODULES`, но tar-задачи нужно проверить вручную на `no_log`.

---

### CI: `requirements-dev.txt`, workflows (QA-06, D-23)

**`requirements-dev.txt`** сейчас (строки 3-4): `ansible-core>=2.21,<2.22`; заменить на `>=2.21,<2.23` (RESEARCH Pitfall 11) и ставить в CI `pip install -r requirements-dev.txt "ansible-core==${{ matrix.core }}.*"`.

**`.github/workflows/lint.yml`:** шаг Python (29-34) сейчас `python-version: "3.12"`, `run: python -m pip install -r requirements-dev.txt`; превратить в `strategy.matrix.include: [{core: "2.21", python: "3.12"}, {core: "2.22", python: "3.13"}]`.

**`.github/workflows/molecule-container.yml`:** `matrix:` на строке 28 (scenario), `python-version` строка 36, установка строка 38; добавить ось `core` через `include`.

**`.github/workflows/molecule-node-vm.yml`:** образец `include` с полями `box/box_version/box_url/box_sha256/box_sha256_type` (строки 30-51), передача через `env: XVPN_NODE_VM_BOX*` (52-57). Нога 2.22 - дополнительный `include`-элемент `{platform: alma10, core: "2.22", python: "3.13", box: almalinux/10, box_version: 10.2.20260914, box_url: "", box_sha256: "", box_sha256_type: ""}`; шаг `python-version: "3.12"` (строка 64) параметризовать `matrix.python`; шаг `sed -i '/box_version:/d'` (127-128) срабатывает по `matrix.box_version == ''` и для alma10 не нужен.

**Lint на 3.13 (Pitfall 10):** первым делом проверить `roles/edge/tasks/decoy.yml:27,37` (`jinja[spacing]`).

---

### `extensions/molecule/node-vm/*` (D-22, QA-04)

**Analog:** сам сценарий. `converge.yml:1-17` сейчас:
```yaml
- name: Load the two-VM stand values
  hosts: all
  gather_facts: false
  tasks:
    - name: Load vars/node-vm.yml
      ansible.builtin.include_vars: vars/node-vm.yml

- name: Panel host
  ansible.builtin.import_playbook: ../../../playbooks/panel.yml
  vars:
    ansible_pipelining: true

- name: Node host
  ansible.builtin.import_playbook: ../../../playbooks/node.yml
```
Заменить два `import_playbook` на `../../../playbooks/site.yml` и перед `vars/node-vm.yml` подгрузить `include_vars` из `examples/inventory/group_vars/*` и `host_vars/*` (подмена адресов и Pebble остаются в `vars/node-vm.yml`). `molecule.yml` `test_sequence` уже содержит `idempotence` (QA-04). Не забыть `check_acme_ca` в `scripts/check.sh` 64-92: converge, который ссылается на `playbooks/(panel|node|site).yml`, обязан закреплять `xvpn_edge_acme_ca: staging|custom`.

**side_effect.yml (backup/restore/rollback/hardening):** образец формата - заголовок-комментарий про проверяемый контракт, затем плеи по группам хостов (`hosts: remnawave_panel`, `become: true`, `gather_facts: false`), shared-таски через `include_tasks: ../shared/<name>.yml` с `vars: xvpn_np_*` (сторожевые `no_log: true` для токенов). Использовать `extensions/molecule/shared/node_panel_read.yml` для чтения Panel API (маркер перед бэкапом/после restore), `uri` с заголовками `X-Forwarded-For: 127.0.0.1` / `X-Forwarded-Proto: https` (side_effect.yml 12-24). Бюджет времени (Pitfall 12): сценарии OPS выполнять один раз на alma10, остальные ноги только converge+idempotence+verify.

**Контейнерный тир:** `extensions/molecule/container/{converge,verify}.yml`: рендер юнитов, `systemd-analyze verify`, assert на переключатели; поведение sshd/fail2ban/SELinux не проверять (нет SELinux в контейнере).

---

### `examples/inventory/*` (DOC-02, D-20)

**Analog:** `examples/gitlab-deploy/inventory/hosts.yml` и `examples/gitlab-deploy/requirements.yml` (пин коллекций). Группы: `remnawave_panel`, `remnawave_nodes` (используются в `playbooks/*.yml` через `xvpn_panel_hosts_group`/`xvpn_node_hosts_group` и в `molecule.yml` `groups:`). Минимум: panel1 + node1 (`xvpn_node_domain`, `xvpn_node_lan_cidrs`, `xvpn_node_lan_dns`). Ключи с секретами - только placeholder (`<from vault>`, `CHANGE_ME`, `{{ vault_... }}`), иначе gitleaks (`xvpn-secret-key`) сработает; допустимые формы зафиксированы в self-test `placeholders` (`scripts/check.sh` 64-67 блок `elif case == "placeholders"`).

---

## Shared Patterns

### no_log и diff: false для секретов
**Source:** `roles/panel/tasks/stack.yml:22-31`
**Apply to:** webhook-файл (`notify`), архивы бэкапа/restore (`backup`), чтение `panel-secrets.yml` при restore.
```yaml
- name: Panel stack | render the Postgres env file
  ansible.builtin.template:
    src: postgres.env.j2
    dest: "{{ xvpn_panel_env_dir }}/postgres.env"
    owner: "{{ xvpn_panel_user }}"
    group: "{{ xvpn_panel_user }}"
    mode: "0600"
  register: xvpn_panel_postgres_env
  diff: false
  no_log: true
```
Гейт: `scripts/check_no_log.py` (не обойти).

### Выполнение в user-менеджере сервисного пользователя
**Source:** `roles/podman_rootless/tasks/restart_stale.yml:8-11, 57-67`; `roles/node/tasks/decommission.yml:39-51`
**Apply to:** backup timer, restore (stop/start `remnawave.service`), rollback, user-экземпляр `xvpn-notify@`.
`getent passwd` -> `become_user` + `become_method: ansible.builtin.sudo` + `environment: XDG_RUNTIME_DIR: /run/user/<uid>`.

### Assert входов и понятные fail_msg
**Source:** `roles/common/tasks/main.yml:1-18`; `roles/edge/tasks/main.yml:1-24`
**Apply to:** все новые роли (расписание, N копий, пути, URL webhook, пороги, теги образов).
Форма: `ansible.builtin.assert` + `that` + `fail_msg` (с перечнем допустимых значений) + `quiet: true`.

### Опрос состояния без побочных эффектов
**Source:** `roles/common/tasks/main.yml:21-33`; `roles/node/tasks/decommission.yml:105-112`
**Apply to:** `sshd -T`, `getenforce`, `systemctl show`, `firewall-cmd`: `command` + `argv` + `register` + `changed_when: false` + `check_mode: false` (+ `failed_when: false`, когда решение принимает следующая задача).

### Деплой Quadlet через единый интерфейс
**Source:** `roles/podman_rootless/tasks/quadlet.yml:1-48`; вызов `roles/panel/tasks/stack.yml:60-66`
**Apply to:** изменения unit'ов панели при rollback (подмена `xvpn_panel_*_image`); `role_path` вычисляется до `include_role` (комментарий stack.yml 46-47).

### Флаг подтверждения разрушительных операций
**Source:** `roles/node/tasks/main.yml:108-116`, `roles/node/defaults/main.yml:43`
**Apply to:** restore, rollback с дампом.

### Quality gate
**Source:** `scripts/check.sh` (ansible-lint production, yamllint -s, `check_acme_ca`, `check_no_log.py`, unittest, gitleaks, syntax-check всех `playbooks/*.yml` и `extensions/molecule/*/{converge,prepare,verify,side_effect}.yml`, `ansible-galaxy collection build`).
**Apply to:** все новые файлы; `.ansible-lint` (profile production, `var-naming[no-role-prefix]` в skip_list - новые переменные `xvpn_<role>_*`).

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `xvpn-panel-backup` (shell-скрипт), `.service`/`.timer` шаблоны | script / unit | batch | В репозитории нет systemd timer и shell-скриптов на хосте; использовать RESEARCH §Pattern 1 и §Бэкап |
| `xvpn-notify` (скрипт хука, curl `-K`), `xvpn-notify@.service` | script / unit | event-driven | Нет `OnFailure`-хуков и webhook; RESEARCH §Pattern 2 |
| fail2ban jail/filter, `automatic.conf` | config | - | Нет сторонних конфигов хоста (EPEL не подключался); RESEARCH Pitfall 5-8 |
| `docs/{en,ru}/*`, `docs/variables.md` | docs | - | Каталога `docs/` нет (`git ls-files docs` пуст); материал берётся из текущего `README.md` (286 строк), раскладка в RESEARCH §README |

## Metadata

**Analog search scope:** `roles/`, `playbooks/`, `extensions/molecule/`, `scripts/`, `.github/workflows/`, `tests/unit/`, `examples/`, `requirements-dev.txt`, `.ansible-lint`
**Files scanned:** ~35 (прочитаны целиком или по диапазонам; все пути из `git ls-files`)
**Pattern extraction date:** 2026-12-01
