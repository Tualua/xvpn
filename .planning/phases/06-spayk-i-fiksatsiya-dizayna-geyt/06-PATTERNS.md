# Phase 6: Спайк и фиксация дизайна (гейт) - Pattern Map

**Mapped:** 2026-12-07
**Files analyzed:** 31 (новые и изменяемые; список взят из CONTEXT.md D-01..D-17 и `files_modified` планов 06-01..06-11)
**Analogs found:** 27 / 31 (4 файла: аналога нет или он только частичный)

Все пути аналогов проверены по `git ls-files` (tracked). Зеркал `.gsd/capabilities` в аналогах нет.
Продуктовый код (роли, модули, шаблоны v1.0) не меняется (D-05). Сценарий не включает `idempotence` и `side_effect` (спайк правит профиль сырым PATCH).

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `extensions/molecule/spike-v11/molecule.yml` | config | batch | `extensions/molecule/node-vm/molecule.yml` | exact |
| `extensions/molecule/spike-v11/prepare.yml` | config (test infra) | batch | `extensions/molecule/node-vm/prepare.yml` (через `import_playbook`) | exact |
| `extensions/molecule/spike-v11/converge.yml` | config (test infra) | batch | `extensions/molecule/node-vm/converge.yml` | exact |
| `extensions/molecule/spike-v11/vars/spike.yml` | config | transform | `extensions/molecule/node-vm/vars/node-vm.yml` | exact |
| `extensions/molecule/spike-v11/verify.yml` | test | request-response | `extensions/molecule/node-vm/verify.yml` | role-match |
| `extensions/molecule/spike-v11/collect.yml` | utility | file-I/O | `extensions/molecule/diagnostics/collect.yml` | role-match |
| `extensions/molecule/spike-v11/tasks/part.yml`, `client.yml` | test (helper tasks) | request-response | `extensions/molecule/shared/verify_client.yml` | role-match |
| `extensions/molecule/spike-v11/tasks/c1.yml`, `c3.yml`, `c7.yml`, `c7load.yml`, `c10.yml`, `secondary.yml`, `build_profile.yml` | test | request-response | `extensions/molecule/shared/verify_client.yml` (клиентские кейсы), `shared/node_panel_read.yml` (чтение Panel) | role-match |
| `extensions/molecule/spike-v11/tasks/fixtures_node.yml` | config (test infra) | event-driven | `extensions/molecule/node-vm/prepare.yml` строки 236-400 (LAN stand units) | exact |
| `extensions/molecule/spike-v11/tasks/samba.yml` | test | request-response | нет точного; `node-vm/prepare.yml` (юниты) + `vm/tasks/pebble.yml` (фикстурный сервис) | partial |
| `extensions/molecule/spike-v11/tests/build_profile_smoke.yml` | test | transform | `extensions/molecule/preflight/run_case.yml` | partial |
| `extensions/molecule/shared/files/xvpn_spike_dns.py` | utility | request-response (UDP) | `extensions/molecule/shared/files/xvpn_lan_dns.py` | exact |
| `extensions/molecule/shared/files/xvpn_spike_stream.py` | utility | streaming | `extensions/molecule/shared/files/xvpn_webhook_sink.py` (stdlib-сервер, argparse, лог) | role-match |
| `extensions/molecule/shared/files/xvpn_spike_panel.py` | utility | request-response | `plugins/module_utils/remnawave.py` (контракт: заголовки, ошибки) + `roles/panel/tasks/bootstrap.yml` (login) | role-match |
| `extensions/molecule/shared/files/xvpn_spike_accesslog.py`, `xvpn_spike_ldap.py` | utility | transform | `xvpn_lan_dns.py` (оформление stdlib-хелпера) | partial |
| `extensions/molecule/shared/samba-ad/Containerfile`, `entrypoint.sh` | config | batch | нет аналога (в репо нет самосборных образов) | none |
| `tests/unit/test_spike_{panel,accesslog,dns,stream,ldap}.py` | test | request-response | `tests/unit/test_client.py` + `tests/unit/fake_panel.py` | role-match |
| `.github/workflows/molecule-spike-v11.yml` | config (CI) | batch | `.github/workflows/molecule-node-vm.yml` | exact |
| `.planning/phases/06-.../evidence/*/run.json` | artifact | file-I/O | нет (формат на усмотрение, D-03) | none |
| `06-FINDINGS.md` | doc | transform | нет (структура задана D-08) | none |
| `.planning/{ROADMAP,REQUIREMENTS,STATE}.md`, `research/SUMMARY.md` | doc | transform | существующие разделы этих же файлов | exact |

## Pattern Assignments

### `extensions/molecule/spike-v11/molecule.yml` (config)

**Analog:** `extensions/molecule/node-vm/molecule.yml` (50 строк). Скопировать целиком, переименовать переменные `XVPN_NODE_VM_*` в `XVPN_SPIKE_*`, оставить только один бокс `almalinux/10` (D-04), заменить `test_sequence`.

**Platforms/driver** (строки 7-37):
```yaml
driver:
  name: vagrant
  provider:
    name: libvirt
platforms:
  - name: panel
    box: ${XVPN_NODE_VM_BOX:-almalinux/10}
    box_version: ${XVPN_NODE_VM_BOX_VERSION:-10.2.20260914}
    box_architecture: amd64
    memory: ${XVPN_NODE_VM_PANEL_MEMORY:-4096}
    cpus: 2
    groups: [remnawave_panel]
    provider_options:
      cpu_mode: host-passthrough
  - name: node
    ... memory: ${XVPN_NODE_VM_NODE_MEMORY:-2048}, groups: [remnawave_nodes]
```

**Sequence: отличие от analog** (в node-vm строки 40-50 содержат `idempotence` и `side_effect`; в спайке их НЕТ):
```yaml
scenario:
  test_sequence: [destroy, create, prepare, converge, verify, destroy]
```
Память Panel-VM в спайке с Samba и 1k пользователями, возможно, стоит поднять выше 4096 (решает планировщик); пол 3072/1536 из workflow сохранить.

---

### `extensions/molecule/spike-v11/prepare.yml` (config, test infra)

**Analog:** `extensions/molecule/node-vm/prepare.yml`, строка 5 уже использует тот же приём.

**Import pattern** (node-vm/prepare.yml:5):
```yaml
- name: ...
  ansible.builtin.import_playbook: ../vm/prepare.yml
```
Спайк делает `import_playbook: ../node-vm/prepare.yml` (D-01: node-vm не трогается), затем добавляет свои плеи: третья подсеть 10.79.0.0/24, переключаемый DNS-стаб, стрим-сервер, `dnf install python3-ldap podman`.

**Xray client и Pebble root** уже готовы после импорта: `/opt/xray/xray` (prepare.yml:58-131, sha256-пин, SELinux fcontext `/opt/xray(/.*)?`) и `/var/lib/xvpn-molecule/pebble-issuer-root.pem` (строка 24), последний годится как «чужой CA» для негатива LDAPS.

---

### `extensions/molecule/spike-v11/tasks/fixtures_node.yml` (config, event-driven: юниты в netns)

**Analog:** `extensions/molecule/node-vm/prepare.yml:236-400`. Ключевое правило из комментария (строки 236-239): слушатели в netns запускаются через `NetworkNamespacePath`, а НЕ `ip netns exec` (домен `ifconfig_t` не может bind, EACCES).

**Unit pattern** (prepare.yml:319-380):
```yaml
- name: LAN stand | install the DNS stub unit
  ansible.builtin.copy:
    content: |
      # TEST STAND ONLY
      [Unit]
      Description=xvpn molecule LAN host DNS stub
      Requires=xvpn-molecule-lan-nsconf.service
      After=xvpn-molecule-lan-nsconf.service
      [Service]
      NetworkNamespacePath=/run/netns/xvpn-lan
      ExecStart=/usr/bin/python3 -I \
        /usr/local/libexec/xvpn-molecule/xvpn_lan_dns.py --listen 10.77.0.2 --port 53 \
        --log /var/lib/xvpn-molecule/lan-dns.log --record fileserver.corp.test=10.77.0.2 ...
      Restart=on-failure
      [Install]
      WantedBy=multi-user.target
    dest: /etc/systemd/system/xvpn-molecule-lan-dns.service
    owner: root
    group: root
    mode: "0644"
```
Применить для `xvpn-spike-dns.service` (останавливает/заменяет `xvpn-molecule-lan-dns`, тот же listen 10.77.0.2:53) и `xvpn-spike-stream.service`. Хелперы класть в `/usr/local/libexec/xvpn-molecule/` (prepare.yml:263-264, каталог создаётся с 0755). Запуск всегда `python3 -I`.

---

### `extensions/molecule/shared/files/xvpn_spike_dns.py` (utility, UDP request-response)

**Analog:** `extensions/molecule/shared/files/xvpn_lan_dns.py` (93 строки). Новый файл, существующий НЕ менять (им пользуются `selfsteal.yml` и `node-vm`). Копировать шапку, `parse_question`, `build_reply`, цикл `main()`; добавить `--cycle name=ip1,ip2,...` (счётчик по A-запросам, AAAA не двигает счётчик), TTL 0-1.

**Header/docstring pattern** (строки 1-13):
```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Tiny UDP DNS responder ... (stdlib only, never recurses).
Usage: ... --listen ADDR --port N --log FILE --record NAME=IPV4 [--record ...]
"""
```
**Reply builder и TTL** (строки 52-59): TTL зашит как `5` в `struct.pack("!HHIH", 1, 1, 5, 4)`; в спайке параметризовать (0/1).
**Main loop и лог** (строки 61-90): `argparse`, `SO_REUSEADDR`, `open(args.log, "a", buffering=1)`, лог одного имени на строку, malformed -> `continue`, `KeyboardInterrupt -> sys.exit(0)`.

Схема имён см. RESEARCH Pattern 3 (`rebind-ab`, `rebind-pub-lan`, `rebind-own`, `rebind-sentinel`, ...).

---

### `extensions/molecule/shared/files/xvpn_spike_stream.py` (utility, streaming)

**Analog:** `extensions/molecule/shared/files/xvpn_webhook_sink.py` (50 строк): stdlib, `argparse` с `--port/--log/--bind`, один файл-лог на запись. Для спайка две роли в одном файле (подкоманды): `serve` (в netns, шлёт `seq,ts` каждые 100 мс) и `meter` (SOCKS5 CONNECT через клиентский Xray, JSON с `t_last_byte`, `t_first_ok_after`).

**Header pattern**: как в xvpn_lan_dns.py (лицензия GPL-3.0+, docstring с Usage). Юнит с `NetworkNamespacePath` для serve (см. fixtures_node.yml). Метки времени брать на Panel-VM (RESEARCH Pattern 4).

---

### `extensions/molecule/shared/files/xvpn_spike_panel.py` (utility, request-response к Panel API)

**Analog:** контракт клиента в `plugins/module_utils/remnawave.py` (читать как справку, не импортировать: спайк без зависимостей от `ansible_collections`, stdlib `urllib`).

**Заголовки и auth** (remnawave.py:98-105, `_headers`):
```python
"Authorization": "Bearer " + self.token,
```
плюс `X-Forwarded-For: 127.0.0.1` и `X-Forwarded-Proto: https` (без них loopback-вызовы отвергаются). Для `/api/tokens*` добавить `X-Remnawave-Client-Type: browser` (roles/panel/tasks/bootstrap.yml:5, подтверждено в RESEARCH C10).

**Admin login pattern** (roles/panel/tasks/bootstrap.yml:78-92):
```yaml
url: http://127.0.0.1:3000/api/auth/login
method: POST
headers: {X-Forwarded-For: 127.0.0.1, X-Forwarded-Proto: https}
body_format: json
body: {username: "{{ xvpn_panel_admin_username }}", password: "{{ xvpn_panel_secrets.admin_password }}"}
```
Для C10 нужен именно admin JWT (создание токенов и `GET /api/tokens/scopes` недоступны API-токену). Для остальных частей достаточно bootstrap-токена `/var/lib/xvpn/rw-panel/secrets/api-token` (verify_client.yml:30-33).
**Версия:** 3.4.x защиту `SUPPORTED_PANEL_SERIES = "3.4"` (remnawave.py:22,142-150) в хелпере не воспроизводить; если версия вне серии, это input D-06.
**Секреты:** токен/JWT не печатать в stdout; в Ansible-тасках `no_log: true` (как в verify_client.yml).

---

### `extensions/molecule/spike-v11/tasks/c1.yml`, `c3.yml`, `c7.yml`, `c10.yml`, `secondary.yml` (test, request-response)

**Analog:** `extensions/molecule/shared/verify_client.yml` (344 строки). Копировать структуру: input-переменные через `set_fact` с `default`, чтение токена через `slurp` + `no_log`, создание пользователя `uri` с `status_code`, клиентский Xray как transient unit, `curl --socks5-hostname`, негативы с `rc not in [7, 97]`.

**Inputs/no_log pattern** (verify_client.yml:19-31):
```yaml
- name: Verify client | resolve the inputs
  ansible.builtin.set_fact:
    xvpn_vc_user: "{{ xvpn_verify_client_user | default('xvpn-molecule-client') }}"
    xvpn_vc_headers_base: {X-Forwarded-For: 127.0.0.1, X-Forwarded-Proto: https}
- name: Verify client | read the API token
  ansible.builtin.slurp: {src: /var/lib/xvpn/rw-panel/secrets/api-token}
  register: xvpn_vc_token
  no_log: true
```
**Клиент Xray (SOCKS+VLESS Reality Vision)** (verify_client.yml:140-163): inbound `socks 127.0.0.1:10808`, outbound `vless` с `flow: xtls-rprx-vision`, `realitySettings{serverName, fingerprint, publicKey, shortId, spiderX}`. Для спайка расширить до N inbound/outbound пар (по `vlessUuid` каждого пользователя), порты 10801+; параметры `pbk/sid/sni/fp` берутся один раз из подписки (verify_client.yml:78-119).
**Запуск клиента** (verify_client.yml:167-190): `systemd-run --unit <unit> /opt/xray/xray run -c /opt/xray/client.json`, `wait_for` порта.
**Негативы** (verify_client.yml:12-16 и далее): `curl -sS --max-time 20 --socks5-hostname 127.0.0.1:PORT`, assert `rc not in [7, 97]` и отсутствие маркера `xvpn-lan-host-ok` (LAN-хост на :18090).
**Ретраи:** `until` + `retries` + `delay`, как verify_client.yml:96-100 (`retries: 12`, `delay: 5`).
**D-03:** бинарные допущения как `assert` (`quiet: true`, `fail_msg`), замеры только пишутся в JSON без порогов.
**Живое чтение состояния Panel:** `extensions/molecule/shared/node_panel_read.yml` и `node_registration_read.yml` через `include_tasks` с `vars: xvpn_np_name: node` (node-vm/converge.yml:132-137, 156-160); профиль читать оттуда же или GET через хелпер.
**Чтение access-лога ноды (C1):** `become_user: rw-node`, `XDG_RUNTIME_DIR=/run/user/<uid>`, `podman exec remnanode tail -n 200 /var/log/xray/current` (паттерн запуска от rw-node: node-vm/converge.yml:44-62). Не использовать `podman logs` для Xray access-лога.

---

### `extensions/molecule/spike-v11/converge.yml` (config, test infra)

**Analog:** `extensions/molecule/node-vm/converge.yml` (166 строк). Нужна своя копия: `include_vars` резолвится относительно каталога файла (RESEARCH).

**Pattern** (строки 1-34):
```yaml
- name: Load the example values shared by every host
  hosts: all
  gather_facts: false
  tasks:
    - ansible.builtin.include_vars: ../../../examples/inventory/group_vars/all/main.yml
... (remnawave_panel.yml, remnawave_nodes.yml, host_vars/node1.yml)
- name: Load the two-VM stand overrides
  tasks:
    - ansible.builtin.include_vars: vars/spike.yml
- name: Full site playbook
  ansible.builtin.import_playbook: ../../../playbooks/site.yml
  vars:
    ansible_pipelining: true
```
Хвостовые плеи «Record ... after the first converge» (строки 36-166) для спайка не нужны (они обслуживают idempotence/side_effect).

---

### `extensions/molecule/spike-v11/vars/spike.yml` (config)

**Analog:** `extensions/molecule/node-vm/vars/node-vm.yml`. Скопировать всё, добавить образы из env (D-06):
```yaml
xvpn_panel_backend_image: "docker.io/remnawave/backend:{{ lookup('env', 'XVPN_SPIKE_BACKEND_VERSION') | default('3.4.11', true) }}"
xvpn_node_image: "docker.io/remnawave/node:{{ lookup('env', 'XVPN_SPIKE_NODE_VERSION') | default('3.4.6', true) }}"
```
(имена переменных образов: `roles/panel/defaults/main.yml:17`, `roles/node/defaults/main.yml:29`; при версии вне серии 3.4 нужен `panel_version_check: false` и учёт валидатора `image_ref_validate.yml`).
**Секреты/gitleaks:** любая строка с паролем/токеном обязана оканчиваться комментарием `# xvpn-test-fixture: non-secret` (пример: node-vm.yml строки с `xvpn_notify_webhook_url`; правило `.gitleaks.toml:75`, действует для `^extensions/molecule/.+`).
**LAN:** `xvpn_node_lan_cidrs: [10.77.0.0/24]` и `xvpn_node_lan_dns` как в node-vm.yml (профиль потом заменяется сырым PATCH).

---

### `extensions/molecule/spike-v11/verify.yml` (test)

**Analog:** `extensions/molecule/node-vm/verify.yml` (824 строки; читать только структуру плеев, не копировать). Приём из RESEARCH: один файл-оркестратор, который `include_tasks: tasks/part.yml` для каждой части из input `parts` (`c1,c3,c7,c10,secondary,samba`), с `block/rescue/always`: JSON с замерами пишется в `/var/lib/xvpn-spike/<part>.json` и fetch на контроллер даже при падении. Прямого аналога `block/rescue/always`+`parts` в репо нет.

---

### `extensions/molecule/spike-v11/collect.yml` (utility)

**Analog:** `extensions/molecule/diagnostics/collect.yml` (80 строк). Он уже подключается тем же шагом workflow; отдельная копия нужна только если требуется дополнительно собрать access-лог ноды и `/var/lib/xvpn-spike/*.json` на отказе. Иначе использовать существующий файл как есть. Если копируется, сохранить правила: best-effort (`timeout`, `|| true`), `no_log: true`, redaction (`sed -E ... <redacted>`), никогда не собирать env-файлы, `podman inspect`, `podman secret`.

**Redact pattern** (collect.yml:32-37):
```bash
redact() {
  sed -E \
    -e 's/((PASSWORD|PASSWD|SECRET|TOKEN|JWT|API_KEY|PRIVATE_KEY|AUTH)[A-Za-z0-9_]*"? *[=:] *"?)[^ ,;"]+/\1<redacted>/Ig' \
    -e 's/(Bearer +)[A-Za-z0-9._~+\/=-]+/\1<redacted>/Ig'
}
```
Access-лог Xray может содержать email=id и IP клиентов: прогонять через тот же redact и ограничивать хвост.

---

### `.github/workflows/molecule-spike-v11.yml` (CI)

**Analog:** `.github/workflows/molecule-node-vm.yml` (195 строк). Копировать job целиком, изменения:
- триггер ТОЛЬКО `workflow_dispatch` (D-02; без `pull_request` и `schedule`), с `inputs`: `backend_version` (default 3.4.11), `node_version` (default 3.4.6), `parts`, `load_users`;
- матрицы нет (D-04: один лег alma10, `core: "2.21"`, `python: "3.12"`);
- `molecule test -s spike-v11 --destroy=never`; `destroy` шаг с `if: always()`; env `XVPN_SPIKE_*`;
- добавить шаг `actions/upload-artifact` для JSON замеров с `if: always()`.

**Pinned actions** (использовать те же SHA):
```yaml
uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1
uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0  # v7.1.0
uses: actions/cache@55cc8345863c7cc4c66a329aec7e433d2d1c52a9  # v6.1.0
uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9  # v7.0.2
```
**Шаги для копирования без изменений:** KVM gate (строки 82-88), Memory budget (89-109), Install libvirt and Vagrant (110-130-ish), Cache test binaries (ключ с sha256 клиента Xray v26.11.9), Install tooling, Assert ansible-core line, Link collection and install deps, Collect failure diagnostics (`failure() && steps.molecule.outcome == 'failure'`, `continue-on-error`, `timeout-minutes: 15`), Upload failure diagnostics (`retention-days: 7`).
**Concurrency/permissions:** `permissions: contents: read`, `concurrency.group: ${{ github.workflow }}-${{ github.ref }}`.
**Inputs в env:** значения inputs передавать через `env:`, не подставлять `${{ inputs.* }}` в `run:` напрямую (инъекция в shell).
`timeout-minutes` job 120, шаг Molecule 95 (при 1k+Samba может потребоваться больше; решает планировщик).

---

### `tests/unit/test_spike_*.py` (test)

**Analog:** `tests/unit/test_client.py` (стиль) и `tests/unit/fake_panel.py` (поддельный Panel для `xvpn_spike_panel.py`). Хелперы лежат в `extensions/molecule/shared/files/` и не пакет, поэтому импортировать через `importlib.util.spec_from_file_location`, а не как `ansible_collections...`.

**Header/imports pattern** (test_client.py:1-18):
```python
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import pathlib
import sys
import unittest
ROOT = pathlib.Path(__file__).resolve().parents[2]
from tests.unit.fake_panel import FakePanel  # noqa: E402
class ClientTest(unittest.TestCase):
    def setUp(self): ...
```
Использовать `unittest` (не pytest-фикстуры), `tempfile.TemporaryDirectory()` + `addCleanup`, случайные токены через `secrets.token_hex(16)` (не литералы, иначе gitleaks).

---

### `extensions/molecule/shared/samba-ad/Containerfile`, `entrypoint.sh`, `spike-v11/tasks/samba.yml` (config / test)

**Analog:** аналога нет (в репо нет самосборных образов и запуска фикстурного сервиса rootless). Планировщик использует RESEARCH «Samba AD DC» и решение D-16. Частично применимо:
- **Rootless-запуск от отдельного пользователя** (`spk-samba`, subuid/subgid, linger): паттерн создания сервисных пользователей и linger смотреть в `roles/common/tasks/main.yml` и шаблонах `roles/*/templates/*.container.j2` (Quadlet `.container`, `TimeoutStartSec=900`). Для фикстуры допустим простой `podman run` из systemd-юнита или Quadlet.
- **Порты:** публикация на `127.0.0.1:10636` / `10389` (выше 1024, D-16).
- **Запрещено без `checkpoint:decision`:** root podman, `--cap-add SYS_ADMIN`, `--privileged`.
- **Фикстурные пароли:** `# xvpn-test-fixture: non-secret` в YAML. Для `Containerfile`/`entrypoint.sh` правило gitleaks `^extensions/molecule/.+` применимо по пути, но маркер должен быть в той же строке; избегать литералов вида `password=...` без маркера.
- Базовый образ: `docker.io/library/debian:13-slim` (пин по датированному тегу), `samba` из дистрибутива.

---

## Shared Patterns

### Лицензионная шапка и stdlib-only для Python-хелперов
**Source:** `extensions/molecule/shared/files/xvpn_lan_dns.py:1-4`
**Apply to:** все `xvpn_spike_*.py`
```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
```
Запуск на VM всегда `python3 -I`. Исключение зависимостей: только `python3-ldap` (RPM AppStream) для `xvpn_spike_ldap.py`.

### Фикстурные секреты и gitleaks
**Source:** `.gitleaks.toml:63-75`
**Apply to:** любой YAML/скрипт под `extensions/molecule/` с паролем, токеном, ключом
Строка должна оканчиваться `# xvpn-test-fixture: non-secret`. Пример: `xvpn_notify_webhook_url: http://127.0.0.1:18099/hook  # xvpn-test-fixture: non-secret` (node-vm/vars/node-vm.yml).

### no_log для всего, что касается токена, uuid, ссылки
**Source:** `extensions/molecule/shared/verify_client.yml` (каждая такая таска)
**Apply to:** все таски спайка с `Authorization`, `vlessUuid`, `password`.

### Слушатели в netns только через NetworkNamespacePath
**Source:** `extensions/molecule/node-vm/prepare.yml:236-239, 319-380`
**Apply to:** DNS-стаб, стрим-сервер на node-VM.

### Заголовки loopback-вызовов Panel
**Source:** `extensions/molecule/shared/verify_client.yml:29-31`, `roles/panel/tasks/bootstrap.yml:82-84`
**Apply to:** `xvpn_spike_panel.py`, все `uri` в c*.yml
```yaml
X-Forwarded-For: 127.0.0.1
X-Forwarded-Proto: https
```
(+ `X-Remnawave-Client-Type: browser` для `/api/tokens*`).

### Замеры без порогов, бинарные допущения как assert (D-03)
**Apply to:** все части verify. Замеры: JSON в `/var/lib/xvpn-spike/<part>.json` -> `fetch` -> `upload-artifact` (`if: always()`).

### Диагностика при падении
**Source:** `extensions/molecule/diagnostics/collect.yml` + шаги workflow `Collect failure diagnostics` / `Upload failure diagnostics` (molecule-node-vm.yml:160-185).

### Закреплённые версии
Xray client v26.11.9 (sha256 в `node-vm/prepare.yml`), backend 3.4.11, node 3.4.6, box `almalinux/10` 10.2.20260914. Подъём пинов без `checkpoint:decision` запрещён (D-09).

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `extensions/molecule/shared/samba-ad/Containerfile`, `entrypoint.sh` | config | batch | В репо нет самосборных образов; использовать RESEARCH (Samba) и D-14/D-16 |
| `extensions/molecule/spike-v11/tasks/samba.yml` | test | request-response | Нет rootless-фикстуры стороннего сервиса; частично `vm/tasks/pebble.yml` как образец сервиса-фикстуры |
| `extensions/molecule/spike-v11/verify.yml` (`parts` + `block/rescue/always`) | test | request-response | В `node-vm/verify.yml` нет селективных частей; оркестрацию строить по RESEARCH |
| `evidence/*/run.json`, `06-FINDINGS.md` | artifact/doc | file-I/O | Формат определяют D-03 и D-08; шаблон у планировщика (06-09, 06-10) |

## Metadata

**Analog search scope:** `extensions/molecule/**`, `.github/workflows/`, `plugins/module_utils/`, `roles/panel/tasks/`, `tests/unit/`, `.gitleaks.toml`
**Files scanned:** ~25 прочитано/просмотрено, `git ls-files` по всему репо
**Pattern extraction date:** 2026-12-07
