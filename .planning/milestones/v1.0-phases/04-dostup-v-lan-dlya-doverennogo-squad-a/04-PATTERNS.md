# Phase 4: Доступ в LAN для доверенного squad'а - Pattern Map

**Mapped:** 2026-11-29
**Files analyzed:** 13 (все модификации существующих файлов или новые файлы рядом с существующими аналогами)
**Analogs found:** 12 / 13 (все пути проверены как git-tracked; зеркал `.gsd/capabilities` нет)

Фаза почти целиком состоит из расширения уже существующих файлов Фазы 3. Поэтому "аналог" в большинстве случаев это сам изменяемый файл или его соседний образец. Новых ролей нет.

> **Note (USER DECISIONS 2026-11-29, plan-check iterations 1-3):** (1) the node's own addresses are blocked on every node — the no-LAN profile is Phase 3 + own BLOCK (Plans 04-01/04-03), so the "Нулевой дрейф без LAN" pattern below is superseded; (2) `*.local` LAN-DNS names are closed by configuration (no `localhost`, resolv.conf upstreams, DNS-DIRECT pinned to the DNS servers on :53, Plan 04-02); (3) no operator upstream variable. The plan split is 04-01 own block, 04-02 LAN template + gate + module, 04-03 role wiring + node-vm switch, 04-04 VM LAN e2e + README.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `roles/node/defaults/main.yml` (+`xvpn_node_lan_cidrs`, `xvpn_node_lan_dns`) | config | request-response | тот же файл (`xvpn_node_panel_sources`, `xvpn_node_squads`) | exact |
| `roles/node/meta/argument_specs.yml` | config | request-response | тот же файл (`xvpn_node_panel_sources`, `xvpn_node_squads`) | exact |
| `roles/node/tasks/main.yml` или новый `roles/node/tasks/lan.yml` (валидация + `xvpn_node_own_cidrs`) | utility (assert + set_fact) | transform | `roles/node/tasks/main.yml` стр. 109-159 (блок Panel sources) | exact |
| `roles/node/templates/config-profile.json.j2` | config (template) | transform | тот же файл | exact |
| `roles/node/tasks/register.yml` | service (task) | request-response | тот же файл (`required_block_cidrs`) | exact |
| `roles/node/vars/main.yml` (комментарий про Phase 4) | config | - | тот же файл | exact |
| `plugins/modules/remnawave_config_profile.py` (`enforce_declared`) | service (module) | request-response | тот же файл стр. 160-215 | exact |
| `tests/unit/test_config_profile.py` | test | request-response | тот же файл (тесты enforcement стр. 313-355) | exact |
| `extensions/molecule/shared/verify_client.yml` | test | request-response | тот же файл (кейсы `client-private-*`, стр. 208-264) | exact |
| `extensions/molecule/node-vm/prepare.yml` (netns+veth LAN host, DNS stub) | test (stand) | event-driven | тот же файл, play "Loopback sink on the node VM" стр. 124-166 | role-match |
| `extensions/molecule/node-vm/vars/node-vm.yml` | config | - | тот же файл (нужно убрать/сделать LAN-aware override) | exact |
| `extensions/molecule/shared/templates/test-sink-override.json.j2` | config (template) | transform | тот же файл | exact |
| `extensions/molecule/node-vm/side_effect.yml` (LAN-off leg) | test | request-response | тот же файл, play "Profile drift repair" стр. 31-53 | exact |
| `scripts/selfsteal/render.yml`, `scripts/selfsteal/run.sh` (опц. LAN-кейсы Tier-1) | test (gate) | transform | `scripts/selfsteal/render.yml` | exact |
| `README.md` (раздел LAN) | doc | - | существующий README (раздел ноды) | role-match |

## Pattern Assignments

### `roles/node/defaults/main.yml` (config)

**Analog:** тот же файл. Стиль: комментарий-описание над переменной, значения по умолчанию пустые списки.

**Образец** (стр. 60-62, 71-74):
```yaml
# IPv4 addresses or CIDRs of the Panel that may reach the node API port. Empty: taken from the Panel host
# (inventory xvpn_public_ip, else its default IPv4 address). IPv4 only in v1.
xvpn_node_panel_sources: []
...
xvpn_node_squads:
  - Default-Squad
```
Добавить: `xvpn_node_lan_cidrs: []` и `xvpn_node_lan_dns: []` с комментарием о D-03/D-06 (пустой список = поведение Фазы 3; пары `{domains, servers}`).

---

### `roles/node/meta/argument_specs.yml` (config)

**Analog:** тот же файл, `argument_specs.main.options` (стр. 76-80, 100-106).
```yaml
      xvpn_node_panel_sources:
        description: IPv4 addresses or CIDRs of the Panel allowed ...
        type: list
        elements: str
        default: []
```
Для `xvpn_node_lan_dns`: `type: list`, `elements: dict`, `options: {domains: {type: list, elements: str, required: true}, servers: {type: list, elements: str, required: true}}`, `default: []`. В других `argument_specs.yml` ролей (`roles/edge/meta/argument_specs.yml`, `roles/panel/meta/argument_specs.yml`) можно сверить синтаксис вложенных `options` у dict-элементов; здесь явного образца вложенного dict нет, брать из документации Ansible.

---

### `roles/node/tasks/main.yml` / новый `lan.yml` (валидация и own-адреса, utility, transform)

> **Ревизия (решения пользователя 2026-11-29):** `lan.yml` выполняется для КАЖДОЙ ноды (own-адреса считаются всегда, Plan 04-01), а не только при непустом `xvpn_node_lan_cidrs`; LAN-валидация добавляется в Plan 04-03; LAN только IPv4 в v1.

**Analog:** `roles/node/tasks/main.yml` стр. 3-94 (блок `assert` с `fail_msg` + `quiet: true`) и стр. 109-159 (`set_fact` из фактов, regex без обратных слешей).

**Assert-образец** (стр. 16-22):
```yaml
    - name: Node | validate the node domain
      ansible.builtin.assert:
        that:
          - xvpn_node_domain is regex('^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?[.])+(...)$')
        fail_msg: "xvpn_node_domain must be a real lowercase FQDN, got '{{ xvpn_node_domain }}'"
        quiet: true
```
**Образец сбора адресов** (стр. 132-139): `set_fact` с `>-` Jinja-выражением из `ansible_facts`. Применить к `xvpn_node_own_cidrs`: `ansible_facts['all_ipv4_addresses']` как `/32`, `all_ipv6_addresses` (только global scope, без `fe80::`) как `/128`, `xvpn_public_ip`, плюс `127.0.0.1/32` и `::1/128`; `sort | unique`.

Замечания:
- Facts гарантированы: `playbooks/node.yml` имеет `gather_facts: true`.
- Задача выполняется на node-хосте до `register.yml`; блок register делегируется на Panel, поэтому `xvpn_node_own_cidrs` вычислить заранее (RESEARCH Open Question 3).
- Валидация CIDR (`ipaddress` недоступен в core-фильтрах): либо regex в assert (как для `panel_sources`, стр. 145-147), либо проверка вложенности в `xvpn_node_blocked_cidrs` в модуле. Wide supernets/public CIDR: fail (RESEARCH OQ1). Серверы `xvpn_node_lan_dns` должны попадать в LAN-подсеть и не быть own (Pitfall 5).
- Условие: выполнять только при `xvpn_node_state == 'present'` и непустом `xvpn_node_lan_cidrs`.

---

### `roles/node/templates/config-profile.json.j2` (config, transform)

**Analog:** тот же файл. Текущие строки 27-36 (`"settings": {}` и единственное routing-правило) — то, что нужно сделать условным.
```jinja
  "outbounds": [
    {"tag": "DIRECT", "protocol": "freedom", "settings": {}},
    {"tag": "BLOCK", "protocol": "blackhole"}
  ],
  "routing": {
    "domainStrategy": "IPIfNonMatch",
    "rules": [
      {"type": "field", "ip": {{ xvpn_node_blocked_cidrs | to_json }}, "outboundTag": "BLOCK"}
    ]
  }
```
Паттерн: `{% if xvpn_node_lan_cidrs | length > 0 %}` ... `{% else %}` прежний вывод ... `{% endif %}`. Целевая форма LAN-режима в RESEARCH Pattern 1 (own BLOCK, LAN DIRECT, blocked BLOCK; DIRECT с `domainStrategy: UseIP` и `finalRules` `[block own, allow LAN]`; блок `dns` с `disableFallbackIfMatch`, префикс `domain:`, `skipFallback: true`, хвост `"localhost"`). Без LAN вывод должен быть байт-в-байт Фазы 3 (иначе PATCH и рестарт ноды). Стиль: `| to_json` для всех списков, комментарий `{# #}` в шапке. Инбаунд (стр. 8-26) не трогать.

---

### `roles/node/tasks/register.yml` (service, request-response)

**Analog:** тот же файл, стр. 13-26.
```yaml
    - name: Node register | reconcile the config profile
      xvpn.remnawave.remnawave_config_profile:
        name: "{{ xvpn_node_profile_name }}"
        config: >-
          {{ lookup('ansible.builtin.template', 'config-profile.json.j2') | from_json
             | combine(xvpn_node_profile_override, recursive=True) }}
        reality_inbounds: [...]
        required_block_cidrs: "{{ xvpn_node_blocked_cidrs }}"
```
Добавить рядом `required_own_cidrs`, `required_lan_cidrs`, `required_dns` и `required_dns_upstreams` (ревизия планов: вместо `required_dns_domains`; исходное предложение — (плоский список доменов из `xvpn_node_lan_dns`). Значения вычислять до блока, т.к. задача делегируется на Panel (`delegate_to`). Обновить комментарий стр. 11-12. Важно: `side_effect.yml` вызывает `tasks_from: register` напрямую, поэтому `xvpn_node_own_cidrs` должен быть доступен и там (вынести вычисление в отдельный `tasks_from`-файл либо считать в самом register.yml на node-хосте до delegated-блока).

---

### `plugins/modules/remnawave_config_profile.py` (module, request-response)

**Analog:** тот же файл. Три места.

1. **DOCUMENTATION `options`** (стр. 64-76) — шаблон для новых параметров:
```yaml
  required_block_cidrs:
    description: [...]
    type: list
    elements: str
    default: []
```
2. **`enforce_declared`** (стр. 160-215) — сигнатура `(module, desired, managed, required_cidrs, block_tag)`; стиль проверок: `module.fail_json(msg=...)` с упоминанием `OVERRIDE` (`xvpn_node_profile_override`). Текущая проверка BLOCK:
```python
        rules = (desired.get("routing") or {}).get("rules") or []
        ok = any(
            isinstance(r, dict)
            and r.get("outboundTag") == block_tag
            and set(required_cidrs) <= set(r.get("ip") or [])
            for r in rules
        )
```
   Расширить: индексы правил (own BLOCK < LAN DIRECT < blocked BLOCK), проверка `finalRules` DIRECT-outbound (первый элемент block own, затем allow LAN), `settings.domainStrategy` in `UseIP/UseIPv4/UseIPv6`, `dns.disableFallbackIfMatch` и наличие доменов. Новые параметры по умолчанию пустые, чтобы Фаза 3 вела себя как раньше.
3. **argument_spec в `main()`** (стр. 293-294) и вызов (стр. 322):
```python
        required_block_cidrs=dict(type="list", elements="str", default=[]),
        block_outbound_tag=dict(type="str", default="BLOCK"),
...
        enforce_declared(module, desired, p["reality_inbounds"], p["required_block_cidrs"], p["block_outbound_tag"])
```
Валидацию CIDR в модуле делать через stdlib `ipaddress` (импорты модуля стр. 120-134: `copy, json, re, secrets`; добавить `ipaddress`). Не логировать ключи (`redact` уже применяется).

---

### `tests/unit/test_config_profile.py` (test)

**Analog:** тот же файл. Фабрика `base_config(**changes)` (стр. ~20-45), `managed()`, `self.args(fake, **extra)` (стр. 83-93), `run_module`. Образец негативного теста enforcement (стр. 313-321):
```python
    def test_override_dropping_block_rule_fails(self):
        cfg = base_config()
        cfg["routing"]["rules"] = [{"type": "field", "ip": ["10.0.0.0/8"], "outboundTag": "BLOCK"}]
        with FakePanel() as fake:
            res = run_module(self.args(fake, config=cfg))
            self.assertTrue(res.get("failed"))
            self.assertIn("xvpn_node_profile_override", res["msg"])
            self.assertEqual(self.writes(fake), [])
```
Новые тесты: LAN-правило до own BLOCK -> fail; нет `finalRules`/`domainStrategy: AsIs` на DIRECT -> fail; own BLOCK после allow в finalRules -> fail; корректный LAN-конфиг -> pass и идемпотентность; отсутствие `dns.disableFallbackIfMatch` -> fail. Для LAN-варианта добавить отдельный `lan_config()` рядом с `base_config()`.

---

### `extensions/molecule/shared/verify_client.yml` (test, request-response)

**Analog:** тот же файл. Позитивный образец (стр. 208-224, `client-sink` с `until`/`retries`) и негативный loop (стр. 232-264):
```yaml
    - name: Verify client | private destinations through the client
      ansible.builtin.command:
        argv: [curl, -sS, --http0.9, --max-time, "10", --socks5-hostname, "127.0.0.1:10808", "{{ item.url }}"]
      register: xvpn_vc_private
      changed_when: false
      failed_when: false
      loop:
        - {case: client-private-node, url: "http://127.0.0.1:22/"}
        ...
      loop_control:
        label: "{{ item.case }}"
    - name: Verify client | assert the private destinations are blocked
      ansible.builtin.assert:
        that:
          - "'SSH-' not in item.stdout"
          - item.rc != 0
```
Добавить: переменная `xvpn_verify_lan` (on/off), позитивные `client-lan-ip`, `client-lan-name` (копия блока `client-sink`, маркер из LAN-хоста), расширенный negative loop (LAN-IP ноды внутри подсети, undeclared RFC1918, link-local, ULA, домены own/priv). Негативы через finalRules висят до blockDelay, поэтому `--max-time` и assert только `rc != 0` и отсутствие маркера. Переименовать/снять комментарий-индекс `# xvpn_negative_case:` (стр. 228-231) и добавить новые строки в том же формате: он служит индексом кейсов. Каждая задача, трогающая токен/uuid/ссылку, имеет `no_log: true`.
Позитивный `client-sink` на loopback в LAN-режиме больше не работает (loopback own): отключить через `when: not xvpn_verify_lan`.

---

### `extensions/molecule/node-vm/prepare.yml` (stand, event-driven)

**Analog:** play "Loopback sink on the node VM" (стр. 124-166): `hosts: remnawave_nodes`, `become: true`, `gather_facts: false`; `copy` unit-файла в `/etc/systemd/system/`, `systemd_service` с `enabled/state/daemon_reload`.
```yaml
    - name: Install the sink unit
      ansible.builtin.copy:
        content: |
          [Unit]
          Description=xvpn molecule loopback sink
          [Service]
          ExecStart=/usr/bin/python3 -m http.server 18090 --bind 127.0.0.1 --directory /var/lib/xvpn-molecule/sink
          Restart=on-failure
          [Install]
          WantedBy=multi-user.target
        dest: /etc/systemd/system/xvpn-molecule-sink.service
```
Новый play "LAN host on the node VM": oneshot unit для `ip netns add` + veth (10.77.0.0/24 declared, 10.78.0.0/24, 169.254.77.0/16, fd00:77::/64), listener-юниты через `ip netns exec xvpn-lan ...`, Python UDP DNS stub (stdlib, 40 строк) на 10.77.0.2:53. Каталог `/var/lib/xvpn-molecule/` и маркер-файл по тому же образцу. Если sink на loopback остаётся нужен Tier-1 gate, этот play не удалять, а сделать условным.

---

### `extensions/molecule/node-vm/vars/node-vm.yml` и `shared/templates/test-sink-override.json.j2`

**Analog:** оба файла сами. `node-vm.yml` стр. 22-25 задаёт `xvpn_node_profile_override` через `lookup('template', MOLECULE_SCENARIO_DIRECTORY ~ '/../shared/templates/test-sink-override.json.j2')`. Шаблон-override полностью заменяет `outbounds` и `routing.rules` (стр. 10-27 шаблона), т.е. в LAN-режиме снимет own/LAN-правила и `finalRules`, и новый `enforce_declared` провалит converge. План должен явно:
- в node-vm убрать override и добавить `xvpn_node_lan_cidrs: [10.77.0.0/24]`, `xvpn_node_lan_dns: [{domains: [corp.test], servers: [10.77.0.2]}]`;
- в Tier-1 gate (`scripts/selfsteal/render.yml`) оставить override для no-LAN кейса NODE-03.

---

### `extensions/molecule/node-vm/side_effect.yml` (LAN-off leg)

**Analog:** тот же файл, стр. 31-53: play на `remnawave_nodes` с `include_vars: vars/node-vm.yml`, затем `include_role: xvpn.remnawave.node tasks_from: register` с `xvpn_edge_https_address: "127.0.0.1:8443"` и assert `xvpn_node_profile.changed`.
```yaml
    - name: Profile drift | run the registration of the node role
      ansible.builtin.include_role:
        name: xvpn.remnawave.node
        tasks_from: register
      vars:
        xvpn_edge_https_address: "127.0.0.1:8443"
```
Повторить с `xvpn_node_lan_cidrs: []` (LAN-off), затем дождаться ноды, перезапустить клиентский unit и перепрогнать негативы (Pitfall 7).

---

## Shared Patterns

### no_log и секреты
**Source:** `extensions/molecule/shared/verify_client.yml` (все задачи с токеном/uuid/ссылкой) и `plugins/modules/remnawave_config_profile.py` (`redact`). Новые LAN-задачи ключей не трогают, но любое чтение профиля через API (node_panel_read.yml) сохраняет `no_log: true`.

### Assert с понятным `fail_msg`
**Source:** `roles/node/tasks/main.yml` стр. 16-22. **Apply to:** вся валидация LAN-переменных; `quiet: true`, значение оператора в сообщении (домены/CIDR не секреты).

### Regex в Jinja без обратных слешей
**Source:** `roles/node/vars/main.yml` стр. 4-6, `main.yml` стр. 19, 146 (`[.]` вместо `\.`). **Apply to:** regex доменов LAN-DNS и CIDR в assert.

### Error handling модуля
**Source:** `enforce_declared`, `module.fail_json(msg=...)` с упоминанием `xvpn_node_profile_override`. **Apply to:** все новые проверки в модуле.

### Нулевой дрейф без LAN
> **Superseded (USER DECISION 2026-11-29):** собственные адреса ноды блокируются на каждой ноде, поэтому профиль без LAN = профиль фазы 3 + правило own BLOCK (один PATCH и один рестарт Xray при обновлении, далее changed=0). Эталон: `scripts/selfsteal/profile-nolan.golden.json` (Plan 04-01).

**Source:** `roles/node/templates/config-profile.json.j2` и unit-тесты идемпотентности. **Apply to:** шаблон, `register.yml`: с пустым `xvpn_node_lan_cidrs` рендер идентичен Фазе 3.

### Zero-AVC окно
**Source:** `extensions/molecule/node-vm/verify.yml` стр. 318 (include `verify_client.yml`) и стр. 326-327 (zero AVC после клиентского трафика). **Apply to:** LAN-матрицу запускать внутри этого окна, чтобы AVC от `container_t` (UDP/53, LAN-порты) были пойманы.

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| netns+veth LAN-хост, Python UDP DNS stub (внутри `node-vm/prepare.yml`) | test stand | event-driven | В репозитории нет стендов с сетевыми namespace и DNS-заглушкой; за основу берётся только оформление play/unit из sink-play. Сам дизайн в RESEARCH "Molecule VM LAN host" (не исполнялся). |
| Валидация CIDR (вложенность в `xvpn_node_blocked_cidrs`, пересечения) | utility | transform | В ролях нет CIDR-проверок; `ipaddress` использовать внутри модуля (RESEARCH, Alternatives), либо ограничиться regex в assert. |

## Metadata

**Analog search scope:** `roles/node`, `plugins/modules`, `tests/unit`, `extensions/molecule/{shared,node-vm}`, `scripts/selfsteal` (из `git ls-files`, все пути tracked).
**Files scanned:** ~15 прочитано целиком или фрагментами (список `git ls-files` просмотрен полностью).
**Pattern extraction date:** 2026-11-29
