# Phase 7: LAN-доступ по squad'ам на ноде - Pattern Map

**Mapped:** 2026-12-09
**Files analyzed:** 27 (новые и изменяемые; список взят из CONTEXT.md D-01..D-11 и раздела «Recommended Project Structure» в 07-RESEARCH.md)
**Analogs found:** 25 / 27 (для `lan_rules.py` и `squads-vm` аналог только частичный)

Все пути аналогов проверены по `git ls-files` (tracked). Зеркал `.gsd/capabilities` в аналогах нет.
Строки указаны по состоянию репозитория на 2026-12-09 (HEAD 57df635).

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `plugins/module_utils/lan_rules.py` (NEW) | utility (pure stdlib) | transform | `plugins/filter/node_lan.py` (`_lan_cidr_errors`, `_parse_net`) + `plugins/module_utils/remnawave.py` (`normalize`) | partial (нет module_utils без ansible-импортов) |
| `plugins/filter/node_lan_squads.py` (NEW) | filter | transform | `plugins/filter/node_lan.py` | exact |
| `plugins/filter/node_lan.py` (MOD) | filter | transform | он сам (`_lan_dns_errors`, `node_lan_errors`) | exact |
| `plugins/modules/remnawave_lan_squad_members.py` (NEW) | module (read-only) | request-response (keyset-чтение) | `plugins/modules/remnawave_internal_squad.py` (чтение `GET /api/internal-squads`) | role-match |
| `plugins/modules/remnawave_config_profile.py` (MOD) | module | request-response / CRUD | он сам (`enforce_own_and_lan`, `enforce_declared`, `main`) | exact |
| `roles/node/defaults/main.yml` (MOD) | config | n/a | он сам (блок `xvpn_node_lan_cidrs`, строки 76-85) | exact |
| `roles/node/meta/argument_specs.yml` (MOD) | config | n/a | он сам (`xvpn_node_lan_cidrs`, `xvpn_node_lan_dns`, строки 112-142) | exact |
| `roles/node/vars/main.yml` (MOD) | config | n/a | он сам (`xvpn_node_dns_upstreams_resolved`, строка 47) | exact |
| `roles/node/tasks/lan.yml` (MOD) | task | request-response | он сам | exact |
| `roles/node/tasks/lan_squads.yml` (NEW) | task | request-response | `roles/node/tasks/lan.yml` + `register.yml` (delegate_to Panel) | role-match |
| `roles/node/tasks/main.yml` (MOD) | task | request-response | он сам (блок «validate the inputs») | exact |
| `roles/node/tasks/register.yml` (MOD) | task | CRUD | он сам | exact |
| `roles/node/templates/config-profile.json.j2` (MOD) | template | transform | он сам (ветки `lan`/`dnson`) | exact |
| `playbooks/node.yml` (MOD) | playbook | request-response | он сам (play «Node preflight (read-only)») | exact |
| `scripts/lan_squads/golden/nolan.raw.json`, `scripts/lan_squads/golden/cidrs.raw.json` (NEW, Wave 0; location per 07-01 decision: all phase-7 render goldens in `scripts/lan_squads/golden/`, not `scripts/selfsteal/`) | test fixture | transform | `scripts/selfsteal/profile-nolan.golden.json` | exact |
| `scripts/lan_squads/render.yml` (NEW) | script (render-golden) | transform | `scripts/selfsteal/render.yml` | exact |
| `scripts/lan_squads/run.sh` (NEW) | script | batch | `scripts/selfsteal/run.sh` (только каркас) | role-match |
| `scripts/check.sh` (MOD) | script | batch | он сам (строки 81, 122, 282) | exact |
| `scripts/check_no_log.py` (MOD) | script | transform | он сам (`SENSITIVE`, строки 14-37) | exact |
| `tests/unit/test_lan_rules.py` (NEW) | test | transform | `tests/unit/test_node_lan.py` | role-match |
| `tests/unit/test_node_lan_squads.py` (NEW) | test | transform | `tests/unit/test_node_lan.py` | exact |
| `tests/unit/test_lan_squad_members.py` (NEW) | test | request-response | `tests/unit/test_internal_squad.py` | exact |
| `tests/unit/test_config_profile.py` (MOD) | test | request-response | он сам (`run_module`, `base_config`) | exact |
| `tests/unit/fake_panel.py` (MOD) | test helper | request-response | он сам (`_squads_request`, `seed_squad`) | exact |
| `extensions/molecule/squads-vm/**` (NEW) | molecule scenario | e2e | `extensions/molecule/spike-v11/` + `extensions/molecule/node-vm/` | role-match |
| `.github/workflows/molecule-squads-vm.yml` (NEW) | CI | batch | `.github/workflows/molecule-node-vm.yml` | exact |
| `examples/inventory/group_vars/all/main.yml`, `host_vars/node1.yml` (MOD) | config | n/a | существующие закомментированные примеры LAN | exact |
| `docs/variables.md` (REGEN) | doc | n/a | `scripts/gen_variables.py` (генерируется, руками не править) | exact |

## Pattern Assignments

### `plugins/filter/node_lan_squads.py` и `plugins/filter/node_lan.py` (filter, transform)

**Analog:** `plugins/filter/node_lan.py`

**Шапка и регистрация фильтров** (строки 1-6, 39-47, 247-249): заголовок GPL + `from __future__`, `DOCUMENTATION`/`RETURN` в raw-строках, `AnsibleFilterError`, `FilterModule.filters()` возвращает dict:
```python
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function

__metaclass__ = type
...
class FilterModule(object):
    def filters(self):
        return {"node_own_cidrs": node_own_cidrs, "node_lan_errors": node_lan_errors}
```
Фильтры-обёртки новой фазы (`node_lan_squads_normalize`, `node_lan_squads_errors`, `node_lan_squads_blocks`, `node_lan_route_warnings`) тонкие: бизнес-логика только в `lan_rules.py`.

**Валидация CIDR** (строки 135-164, копировать набор проверок, менять подпись переменной на `xvpn_lan_squads.<squad>`): `_parse_net` (strict) -> IPv4-only (`_V6_MSG`) -> `subnet_of(blocked)` -> `_NO_LAN_V4` (loopback, 0/8, 169.254/16) -> дубль внутри одного squad'а. Сообщения всегда начинаются с имени переменной:
```python
if not any(net.version == b.version and net.subnet_of(b) for b in blocked):
    errors.append(
        "xvpn_node_lan_cidrs: %s is not inside a private or reserved range of xvpn_node_blocked_cidrs "
        "(a public range or a supernet is never a LAN)" % net
    )
```
Отличие фазы: пересечение между squad'ами НЕ ошибка (только `declaration_warnings`); пересечение с own — ошибка только если CIDR целиком состоит из own-адресов (D-07 уточнение; подсеть, содержащая own-адрес, допустима).

**Модификация `_lan_dns_errors`** (строки 167-228): параметризовать подпись `xvpn_node_lan_cidrs` в сообщении строки 214 (`"... is outside every xvpn_node_lan_cidrs entry"`) аргументом `label`, по умолчанию старый текст (тесты `tests/unit/test_node_lan.py` проверяют тексты). В режиме squads `lan_nets` = `collapse_addresses` объединения подсетей всех squad'ов (D-03). Ошибка строки 241 (`lan_dns and not lan_cidrs`) в режиме squads не должна срабатывать.

---

### `plugins/module_utils/lan_rules.py` (utility, transform, NEW)

**Analog:** частичный. Шапка и стиль: `plugins/module_utils/remnawave.py`; CIDR-логика: `plugins/filter/node_lan.py:109-164`; нормализованное сравнение: `normalize()` в `remnawave.py:49-51`.

**Правило:** файл без `ansible`-импортов (только `ipaddress`, `json`, `re`), потому что Phase 8 вендорит его в образ синхронизации. Только `ValueError`, не `AnsibleFilterError`; фильтры и модули оборачивают исключения сами.

**Парсеры (копировать):** `node_lan.py:109-120`:
```python
def _parse_net(text):
    try:
        return ipaddress.ip_network(str(text).strip(), strict=True)
    except ValueError:
        return None
```

**Нормализованный diff (использовать, не переписывать)** `plugins/module_utils/remnawave.py:49-51`:
```python
def normalize(obj):
    """Key-order independent canonical JSON text."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))
```

**Форма профиля, которую строит `build_squad_blocks`** (источник формы: `extensions/molecule/spike-v11/tasks/build_profile.yml:86-87`; без изменений формы):
```python
{'type': 'field', 'ruleTag': 'xvpn-lan:' ~ s.name, 'user': emitted, 'ip': s.cidrs, 'outboundTag': 'DIRECT-' ~ s.name}
{'tag': 'DIRECT-' ~ s.name, 'protocol': 'freedom', 'settings': {'domainStrategy': 'UseIP',
  'finalRules': [{'action': 'block', 'ip': own}, {'action': 'allow', 'ip': s.cidrs}]}}
```
Sentinel там же: `emitted = [] if u.eu else (u.v if u.v | length > 0 else ['xvpn:noone'])` (строка спайка; в продукте ветка `u.eu` недопустима: `user: []` запрещён). Новое относительно спайка: `port` (нормализованная строка) в правиле и в `allow`; схема тегов `xvpn-lan:{tag}` / `xvpn-lan:{tag}#{k}` (Xray отвергает дубль ruleTag); имя squad'а `squad_tag()` заменяет пробел на `_` и отклоняет коллизию.

**Числовая сортировка и sentinel (из RESEARCH, исполнитель пишет окончательно):** `sorted({str(int(i)) for i in ids}, key=int) or [SENTINEL]`, никогда `[]`.

**Тестовый шов:** `invariant_problems(config)` вызывается и юнит-тестами, и enforce модуля (два независимых места; mutation-тест на каждое).

---

### `plugins/modules/remnawave_lan_squad_members.py` (module, request-response, NEW)

**Analog:** `plugins/modules/remnawave_internal_squad.py`

**Шапка/документация** (строки 1-57): shebang `#!/usr/bin/python`, GPL, `DOCUMENTATION` с `extends_documentation_fragment: - xvpn.remnawave.remnawave`, `notes`, `author: - xvpn.remnawave contributors`, `EXAMPLES`.

**Каркас `main()`** (строки 136-160):
```python
def main():
    spec = common_argument_spec()
    spec.update(
        name=dict(type="str"),
        ...
    )
    module = AnsibleModule(argument_spec=spec, supports_check_mode=True, ...)
    p = module.params
    client = RemnawaveClient(module)
    data = client.get("/api/internal-squads") or {}
    squad = find_by(data.get("internalSquads"), "name", name)
```
Копировать: `common_argument_spec()` + `RemnawaveClient(module)` + `find_by` для разрешения имени squad'а в uuid; отсутствие squad'а -> `module.fail_json(msg="xvpn_lan_squads: squad 'x' does not exist in the Panel; ...")`. Модуль read-only: `changed=False` всегда, check-mode ничего не меняет. Пагинация `GET /api/users/stream?size=1000` с keyset (`nextCursor`/`hasMore`), защита от зацикливания, дедуп по `id`. Для `return_report` вызывается только под `no_log` в задаче (D-10).

**Предупреждения:** `module.warn(...)` и дублирование в возвращаемый `warnings`.

---

### `plugins/modules/remnawave_config_profile.py` (module, MOD)

**Analog:** он сам.

**Опции:** по образцу `required_lan_cidrs` (строка 673: `required_lan_cidrs=dict(type="list", elements="str", default=[])`) добавить `lan_squads` (list of dict) и `lan_squad_users` (dict). Так как `required_lan_cidrs` по умолчанию `[]`, а не `None`, взаимоисключение делать явным `fail_json`, а не только `mutually_exclusive`.

**Точка встраивания в `main()`** (строки 716-754): между `enforce_declared(...)` и `inject_keys(...)`:
```python
desired = copy.deepcopy(declared)
own = _networks(module, "required_own_cidrs", p["required_own_cidrs"])
lan = _networks(module, "required_lan_cidrs", p["required_lan_cidrs"])
...
enforce_declared(module, desired, p["reality_inbounds"], p["required_block_cidrs"], p["block_outbound_tag"],
                 own=own, lan=lan, dns_groups=p["required_dns"], upstreams=p["required_dns_upstreams"],
                 direct_tag=p["direct_outbound_tag"], dns_tag=p["dns_tag"], dns_outbound_tag=p["dns_outbound_tag"])
```
Порядок: `apply_user_lists(desired, lists)` -> `enforce_lan_squads(...)` -> существующее сравнение (строка 761) `normalize(stored_config) == normalize(desired)` -> `changed=False` без PATCH.

**Enforce-паттерн** `enforce_own_and_lan` (строки 296-365): позиция правил среди клиентских (`client = [r for r in rules if not _is_dns_rule(...)]`), первое правило = own BLOCK (`_covers(own, first.get("ip"))`), blocked-BLOCK после LAN-правил, outbound `domainStrategy` `UseIP`/`ForceIP`, `finalRules[0]` блокирует own. Все ошибки через `_fail_override(module, "...")` (строки 292-295), текст называет переменную. `enforce_lan_squads` повторяет эту схему, но между own BLOCK и blocked BLOCK требует ровно правила `build_squad_blocks(...)['rules']`; ранний `return` при `not lan` (строка 316) сохраняет старое поведение. Plain `DIRECT` в режиме squads: `finalRules == [block own]` без `allow`.

**Тесты:** запуск через `run_module(args, check_mode=..., diff=...)` (`tests/unit/test_config_profile.py:116-134`, subprocess + `FakePanel`).

---

### `roles/node/templates/config-profile.json.j2` (template, MOD)

**Analog:** он сам.

**Ограничение LSQ-05:** вывод веток no-LAN и cidrs должен остаться байт в байт. Новые ветки оборачивать `{%- if squads -%}`; не менять пробелы в старых путях. Перед правкой снять golden cidrs-профиля в `scripts/lan_squads/golden/` (Wave 0, 07-01).

**Существующие переменные ветвления** (строки 22-25):
```jinja
{%- set own = xvpn_node_own_cidrs | mandatory('...') | to_json %}
{%- set lan = xvpn_node_lan_cidrs | length > 0 -%}
{%- set dnson = lan and (xvpn_node_lan_dns | length > 0) -%}
```
Изменить: `{%- set dnson = (lan or squads) and (xvpn_node_lan_dns | length > 0) -%}`; `squads` вводится как `xvpn_node_lan_squads_enabled | default(false) | bool`.

**Принудительная проверка `validated`** (строки 25-28): «if forces evaluation» трюк для ленивого `mandatory` в ansible-core 2.21, копировать его и для ветки squads (`xvpn_node_lan_validated`).

**Outbounds/rules** (строки 76-99): `DIRECT` в режиме squads берёт форму no-LAN (строка 80, без `UseIP`); блок `DIRECT-{tag}` вставляется после DNS-DIRECT-ветки перед `BLOCK`; правила `xvpn-lan:*` вставляются между own BLOCK (строка 94) и blocked BLOCK (строка 98) вместо `{%- if lan %}`-строки 95-97. Скелет рендерится с `user: ["xvpn:noone"]`, реальные id внедряет модуль. DNS-правило xvpn-dns остаётся нулевым (строки 90-93, D-04 Phase 4).

Рекомендуемый путь: шаблон вызывает `node_lan_squads_blocks` (фильтр над `lan_rules.build_squad_blocks`) и печатает `| to_json`, а не повторяет форму в Jinja, чтобы форма жила в одном месте (она же ожидаемое значение enforce).

---

### `roles/node/tasks/lan.yml` и `lan_squads.yml` (task, request-response)

**Analog:** `roles/node/tasks/lan.yml` (39 строк).

**Own-адреса и валидация до изменений** (строки 5-27):
```yaml
- name: Node LAN | compute the own addresses
  ansible.builtin.set_fact:
    xvpn_node_own_cidrs: "{{ ansible_facts | xvpn.remnawave.node_own_cidrs(xvpn_public_ip | default('')) }}"
...
- name: Node LAN | validate the LAN inputs
  ansible.builtin.assert:
    that: xvpn_node_lan_problems | length == 0
    fail_msg: "{{ xvpn_node_lan_problems | join('; ') }}"
    quiet: true
  vars:
    xvpn_node_lan_problems: >-
      {{ xvpn_node_lan_cidrs
         | xvpn.remnawave.node_lan_errors(xvpn_node_lan_dns, xvpn_node_blocked_cidrs, xvpn_node_own_cidrs,
                                          xvpn_node_dns_upstreams_resolved) }}
```
`lan.yml` получает ветку режима: при `xvpn_node_lan_squads_enabled` вызывает `include_tasks: lan_squads.yml` и использует `node_lan_squads_errors` вместо `node_lan_errors`; маркер `xvpn_node_lan_validated: true` (строки 29-33) ставится после любой из веток. Старый путь (флаг выключен) выполняется как раньше, без новых задач с `changed`.

**`lan_squads.yml` (новый):** шаги из RESEARCH Pattern 4-6: assert взаимоисключения флаг XOR `xvpn_node_lan_cidrs` (сообщение называет обе переменные) и непустой `xvpn_lan_squads`; валидация фильтром; `ip -j route get` на node-хосте (`check_mode: false`, `changed_when: false`) для LSQ-07; чтение членства `delegate_to: "{{ xvpn_node_panel_host }}"` с `module_defaults` как в `register.yml:9-13`; отчёт: две задачи (без `no_log` для сводки, с `no_log: true` для `return_report`), `ansible.builtin.copy` на контроллер (`delegate_to: localhost`, `become: false`, `check_mode: false`, `diff: false`, `changed_when: false`, `mode: "0600"`). Предупреждения печатать через `ansible.builtin.debug` с префиксом `WARNING:` (`NOTICE:` в `lan.yml:9-14` и 34-39 как образец формы и условия `when:`).

---

### `roles/node/tasks/register.yml` (task, CRUD, MOD)

**Analog:** он сам.

**Делегирование на Panel-хост + module_defaults** (строки 8-14):
```yaml
- name: Node register | create or reconcile the Panel objects of the node
  delegate_to: "{{ xvpn_node_panel_host }}"
  module_defaults:
    group/xvpn.remnawave.remnawave:
      api_url: "{{ xvpn_node_panel_api_url }}"
      api_token_file: "{{ xvpn_node_panel_api_token_file }}"
  block:
```
Перед `remnawave_config_profile` (строка 18) добавить перечитывание членства (`remnawave_lan_squad_members`, только когда включён режим) и передать в модуль `lan_squads`/`lan_squad_users` рядом с `required_lan_cidrs` (строки 30-36). `register.yml` вызывает `lan.yml` напрямую (строки 5-6), поэтому валидация повторяется. Пустые значения для режимов без squads: `lan_squads: []`, `lan_squad_users: {}`. Токен остаётся на Panel-хосте.

**Не менять:** блок `internal_squad`/prune (строки 41-58): LAN-squad'ы инбаунд не получают (D-09).

---

### `playbooks/node.yml` (playbook, MOD)

**Analog:** он сам.

**Образец первого read-only play** (строки 1-21):
```yaml
- name: Node preflight (read-only)
  hosts: "{{ xvpn_node_hosts_group | default('remnawave_nodes') }}"
  become: true
  gather_facts: true
  any_errors_fatal: true
  tags: [preflight]
  pre_tasks:
    - name: Skip the preflight when the node is decommissioned
      ansible.builtin.meta: end_host
      when: xvpn_node_state | default('present') == 'absent'
```
Новый play «Node LAN squads check (read-only)» ставится ПЕРЕД ним (роль `node` стоит последней в play «Node host», строки 45-51, поэтому проверка внутри роли идёт после `common`/`hardening`/`edge`). Пропуск при `absent` как выше; `include_role: xvpn.remnawave.node tasks_from: lan` с `when` на флаг режима. Тег `always` (`--tags`/`--check` не должны его пропускать). Старые inventory (флага нет) проходят play без задач.

Предупреждение: `tasks_from: lan` без записи `argument_specs` (как `expose_defaults`, `scripts/check.sh`), поэтому типы флага и карты проверяются явными `assert`.

---

### `roles/node/defaults/main.yml`, `meta/argument_specs.yml`, `vars/main.yml` (config, MOD)

**Analog:** сами файлы.

**defaults** (строки 76-85: комментарий-блок над каждой переменной, `xvpn_node_lan_cidrs: []`, `xvpn_node_lan_dns: []`). Добавить `xvpn_lan_squads: {}`, `xvpn_node_lan_squads_enabled: false`, `xvpn_node_lan_report_dir` (дефолт `~/.cache/xvpn/lan-report` на контроллере по решению пользователя D-12; не каталог запуска и не `playbook_dir`).

**argument_specs** (строки 112-142): формат `description: >-`, `type`, `elements`, `default`, вложенные `options` с `required: true`. Для `xvpn_lan_squads`: `type: dict`; элементы-записи смешанного типа (строка или `{cidr, ports}`) в `argument_specs` не выражаются; указать `type: dict` без `options` и валидировать фильтром. Описание обязано содержать порядок миграции (сначала членство, потом флаг, сначала `--check`, D-04), формулировку D-07 (fail только когда CIDR целиком из own-адресов) и ограничение «пересекающиеся подсети разных площадок». `docs/variables.md` перегенерировать `scripts/gen_variables.py` (проверка `--check` в `check.sh`).

**vars** (строка 47): внутренние производные только здесь:
```yaml
xvpn_node_dns_upstreams_resolved: "{{ ((ansible_facts['dns'] | default({})).nameservers | default([])) if (xvpn_node_lan_dns | length > 0) else [] }}"
```
Обновить условие: `if (xvpn_node_lan_dns | length > 0)` остаётся верным для обоих режимов (DNS задаётся той же переменной, D-03).

---

### `roles/node/tasks/main.yml` (task, MOD)

**Analog:** он сам, блок «Node | validate ...» (`ansible.builtin.assert` с `fail_msg` и `quiet: true`, например строки 60-130 файла). Добавить assert взаимоисключения (флаг + непустой `xvpn_node_lan_cidrs`) рядом с остальными проверками входов; сообщение называет обе переменные. Тот же assert дублируется в `lan_squads.yml` (первый play).

---

### `tests/unit/test_lan_rules.py`, `test_node_lan_squads.py` (test, transform)

**Analog:** `tests/unit/test_node_lan.py`

**Загрузка плагина без установки** (строки 1-20):
```python
import importlib.util, pathlib, unittest
ROOT = pathlib.Path(__file__).resolve().parents[2]
FILTER = ROOT / "plugins" / "filter" / "node_lan.py"
_spec = importlib.util.spec_from_file_location("xvpn_node_lan_filter", FILTER)
node_lan = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(node_lan)
from ansible.errors import AnsibleFilterError  # noqa: E402
```
Для `lan_rules.py` (без ansible-импортов) та же загрузка через `spec_from_file_location`; для `node_lan_squads.py` тот же шаблон. Проверять не только факт ошибки, но и текст (начинается с имени переменной). Mutation-набор из RESEARCH («Минимальный mutation-набор»): мутант должен ловиться `invariant_problems` или тестом устойчивости порядка; тест падает, если мутант «проходит».

**Запуск:** `PYTHONPATH=/workspaces/xvpn/.ansible/collections /opt/uv-tools/ansible-core/bin/python -m unittest ...` (системный `python3` без `ansible`; `scripts/check.sh:122` вызывает `unittest discover -s tests/unit -t "$ROOT" -q`).

---

### `tests/unit/test_lan_squad_members.py`, `fake_panel.py`, `test_config_profile.py` (test, request-response)

**Analog:** `tests/unit/test_internal_squad.py` (строки 1-40) и `tests/unit/fake_panel.py`.

**Запуск модуля как subprocess** (`test_internal_squad.py:17-26`):
```python
def run_module(args, check_mode=False):
    params = dict(args)
    if check_mode:
        params["_ansible_check_mode"] = True
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / ".ansible" / "collections") + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run([sys.executable, str(MODULE)], input=json.dumps({"ANSIBLE_MODULE_ARGS": params}),
                          capture_output=True, text=True, env=env, timeout=60)
    return json.loads(proc.stdout)
```
`setUp` создаёт `tempfile.TemporaryDirectory()` с токен-файлом (`secrets.token_hex(16)`); модуль запускается против `FakePanel` как контекст-менеджера (`with FakePanel() as fake:`).

**Расширение `fake_panel.py`:** добавить `seed_user(...)` (поля `id` числом, `username`, `status`, `activeInternalSquads: [{uuid, name}]`) и обработчик `GET /api/users/stream` по образцу `_squads_request` (строки 191-209): `command == "GET"`, возврат `(200, {"response": {...}})`, на ненайденный путь `None`. Для squad'ов добавить `info.membersCount` (допущение A1; модуль только warning). Включить новый обработчик в диспетчер `_handle` (строка 362). Кейсы `enforce_lan_squads` в `test_config_profile.py`: пустой `user`, неизвестный `DIRECT-*`, порядок правил, `finalRules` не равны декларации, `user` не отсортирован, plain `DIRECT` с `allow`.

---

### Render-golden: `scripts/lan_squads/render.yml`, `run.sh`, `scripts/lan_squads/golden/` (script, transform)

**Analog:** `scripts/selfsteal/render.yml` и `profile-nolan.golden.json`.

**Рендер продуктового шаблона без копий** (render.yml:1-4, 95-110):
```yaml
- name: Self-steal gate | render the production templates
  hosts: localhost
  connection: local
  gather_facts: false
  vars_files:
    - ../../roles/node/vars/main.yml
...
      ansible.builtin.copy:
        content: "{{ lookup('ansible.builtin.template', xvpn_selfsteal_root ~ '/roles/node/templates/config-profile.json.j2') | from_json | to_nice_json }}"
...
      vars:
        xvpn_node_own_cidrs: ["127.0.0.0/8", "::1/128", "198.51.100.10/32"]
...
      ansible.builtin.assert:
        that:
          - >-
            (lookup('ansible.builtin.file', xvpn_selfsteal_work ~ '/profile-nolan.json') | from_json)
            == (lookup('ansible.builtin.file', playbook_dir ~ '/profile-nolan.golden.json') | from_json)
```
Для LSQ-05 дополнить сравнением по ТЕКСТУ до `from_json` (JSON-сравнение скрывает смену пробелов). Golden'ы старых веток (`scripts/lan_squads/golden/nolan.raw.json`, `scripts/lan_squads/golden/cidrs.raw.json`, сырой текст) снимать с неизменённого шаблона до правок (Wave 0, 07-01); golden'ы новых squad-кейсов (07-04) лежат там же как разобранный JSON. Фикстурные переменные (`xvpn_node_inbound_tag`, `xvpn_edge_https_address`, `xvpn_node_domain`, `xvpn_node_blocked_cidrs`...) брать из `render.yml:1-40`. `run.sh` без podman/Xray (нужен только `ansible-playbook`): каркас `set -euo pipefail; ROOT=...; cd "$ROOT"` из `scripts/selfsteal/run.sh:11-13`, вывод `lan_squads: OK (<n> cases)` / `FAIL <case id>` по конвенции селфстил-гейта. Подключить в `scripts/check.sh` рядом с `scripts/selfsteal/*.yml` (строки 81 и 282) и в список lint.

---

### `scripts/check_no_log.py` (script, MOD)

**Analog:** он сам (строки 14-37): список регэкспов `SENSITIVE`:
```python
SENSITIVE = [
    r"\bxvpn_panel_secrets\b",
    ...
    r"\bxvpn_panel_api_token\b",
    r"_password\b",
```
Добавить `r"\bxvpn_node_lan_members\b"` (и имя факта/регистра с полным отчётом), чтобы задачи, трогающие список пользователей, требовали `no_log`.

---

### `extensions/molecule/squads-vm/**` и `.github/workflows/molecule-squads-vm.yml` (e2e / CI, NEW)

**Analog:** `extensions/molecule/spike-v11/` (фикстуры, prepare, клиент) и `extensions/molecule/node-vm/`; workflow: `.github/workflows/molecule-node-vm.yml`.

**prepare.yml** (spike-v11/prepare.yml:1-4): не копировать, импортировать:
```yaml
- name: Prepare both VMs like the node-vm stand
  ansible.builtin.import_playbook: ../node-vm/prepare.yml
```
**converge.yml:** в отличие от spike-v11 (там копия node-plays с `module_defaults`, converge.yml:1-9), здесь импортировать ПРОДУКТОВЫЕ плейбуки `../../../playbooks/panel.yml` и `../../../playbooks/node.yml` (новый первый play входит автоматически); значения inventory грузить `include_vars` из `examples/inventory/...` как в spike-v11/converge.yml:11-25. Фикстуры включать по относительному пути без переноса: `../spike-v11/tasks/fixtures_node.yml`, `client.yml`, `c3_attempt.yml`; хелперы `extensions/molecule/shared/files/*`.
**Стадии:** `create, prepare, converge, idempotence (changed=0), side_effect (смена членства -> один рестарт Xray), verify (матрица)`, плюс negative (флаг + `xvpn_node_lan_cidrs`; squad не в Panel; CIDR целиком из own-адресов `10.77.0.1/32`; публичный CIDR) через `block`/`rescue` с assert на текст и на отсутствие изменений.
**Матрица:** позитив/негатив по маркеру `xvpn-lan-host-ok` и SSH-баннеру `SSH-`, класс блока из лога ноды; клетка `nonmember__rebind-pub-lan` по маркеру И баннеру; cache-on нога `rebindc-*`; порт-клетки (допущения A3/A4: позитив, негатив, диапазон).
**Workflow:** скопировать `molecule-node-vm.yml` (runner `ubuntu-24.04`, `timeout-minutes: 120`, matrix `platform` с `include` для `box`/`box_version`/`box_sha256`: значения брать как в `extensions/molecule/vm/molecule.yml`), триггер: PR в main с path-фильтром `roles/node/**`, `plugins/**`, `extensions/molecule/squads-vm/**`, три ОС ночью. Из `molecule-spike-v11.yml` взять артефакт с результатами «даже при падении».

---

## Shared Patterns

### Сообщения об ошибках называют переменную
**Source:** `plugins/filter/node_lan.py:141,148,157` (`"xvpn_node_lan_cidrs: ..."`), `plugins/modules/remnawave_config_profile.py:292-295` (`_fail_override`)
**Apply to:** `node_lan_squads.py`, `lan_rules.declaration_problems`, `enforce_lan_squads`, `lan_squads.yml` assert'ы
Каждое сообщение начинается с имени переменной (`xvpn_lan_squads.<squad>:`, `xvpn_node_lan_squads_enabled`) и в playbook собирается `fail_msg: "{{ problems | join('; ') }}"` (`roles/node/tasks/lan.yml:21`).

### Валидация до изменений
**Source:** `roles/node/tasks/lan.yml:18-27`, `playbooks/node.yml:1-23`
**Apply to:** `lan_squads.yml`, новый первый play, `register.yml`
Assert + `quiet: true`; первый read-only play с `any_errors_fatal: true` и `gather_facts: true`; в роли повторная проверка (дёшево).

### Panel API только с Panel-хоста
**Source:** `roles/node/tasks/register.yml:8-14`
**Apply to:** любые задачи, вызывающие `remnawave_*` модули (`lan_squads.yml`, `register.yml`)
`delegate_to: "{{ xvpn_node_panel_host }}"` + `module_defaults: group/xvpn.remnawave.remnawave` с `api_url` и `api_token_file`. Токен не покидает Panel-хост.

### Нормализованный diff, PATCH только при отличии
**Source:** `plugins/modules/remnawave_config_profile.py:761-762` и `plugins/module_utils/remnawave.py:49-51`
**Apply to:** `remnawave_config_profile` (squads), `lan_rules.apply_user_lists`
`normalize(stored_config) == normalize(desired)` -> `changed=False`, без PATCH и без рестарта Xray. Это механизм LSQ-06; списки сортируются числово и стабильно.

### no_log / diff: false для персональных данных
**Source:** `scripts/check_no_log.py:14-37`; конвенция `no_log` на токенах (CONTEXT «Established Patterns»)
**Apply to:** задача с `return_report`, `copy` файла отчёта, фактические регистры со списками
`no_log: true`, `diff: false`, файл `0600`, каталог `0700`, в stdout только сводка без username.

### Тест модуля через subprocess + FakePanel
**Source:** `tests/unit/test_internal_squad.py:17-26`, `tests/unit/test_config_profile.py:116-134`
**Apply to:** `test_lan_squad_members.py`, новые кейсы `test_config_profile.py`

### Jinja-регэкспы без обратных слешей, ленивый `mandatory`
**Source:** `roles/node/templates/config-profile.json.j2:25-28`
**Apply to:** ветка squads шаблона и фильтры (CONTEXT: «Jinja-регэкспы без обратных слешей»)

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `plugins/module_utils/lan_rules.py` | utility (pure stdlib, вендорится в Phase 8) | transform | Нет существующего ansible-free module_utils; брать куски из `node_lan.py` (CIDR) и `remnawave.py` (`normalize`), структуру функций из 07-RESEARCH Pattern 1 |
| `extensions/molecule/squads-vm/**` (матрица squad'ов) | molecule scenario | e2e | Матрицы с несколькими squad'ами, портами и членством нет; только фикстуры/клиент спайка (`spike-v11/tasks/*`) и стенд `node-vm`; раскладку подсетей решает планировщик (RESEARCH «Дизайн e2e») |

## Блокирующие пункты для планировщика (из RESEARCH, Приложение)

1. D-07 уточнён в CONTEXT 2026-12-09: fail только когда CIDR целиком состоит из own-адресов; подсеть, содержащая own-адрес (`10.77.0.0/24` при own `10.77.0.1`), допустима. Реализовать в `lan_rules.declaration_problems` и e2e-негативе `10.77.0.1/32`.
2. Имя переменной каталога отчёта и дефолт (A6) выбирает планировщик.
3. Допущения A1-A5 (membersCount, формат `ip -j route`, `port` в routing/finalRules, `#` в ruleTag) закрываются юнит-тестами формы и порт-клетками e2e.

## Metadata

**Analog search scope:** `plugins/`, `roles/node/`, `playbooks/`, `scripts/`, `tests/unit/`, `extensions/molecule/`, `.github/workflows/`, `.planning/phases/06-*/06-PATTERNS.md` (формат)
**Files scanned:** ~25 (прочитаны полностью: `node_lan.py`, `config-profile.json.j2`, `lan.yml`, `register.yml`, `playbooks/node.yml`; фрагментами: `remnawave_config_profile.py`, `remnawave_internal_squad.py`, `fake_panel.py`, `test_internal_squad.py`, `test_config_profile.py`, `render.yml`, `check_no_log.py`, `argument_specs.yml`, `defaults/main.yml`, spike-v11 и workflows)
**Pattern extraction date:** 2026-12-09
