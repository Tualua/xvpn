# Phase 8: Ядро синхронизации с AD - Pattern Map

**Mapped:** 2026-12-14
**Files analyzed:** 24 (новых 23, изменяемых 1: `tests/unit/fake_panel.py`)
**Analogs found:** 19 / 24 (5 файлов без прямого аналога, шаблон берётся из RESEARCH.md)

Все аналоги проверены `git ls-files` (отслеживаются; зеркал `.gsd/capabilities` в репозитории нет). Раскладка пакета (`files/xvpn_ad_sync/`) и имена модулей — Claude's Discretion из CONTEXT, взяты из RESEARCH. Корневого каталога `files/` в репозитории ещё нет; `galaxy.yml` `build_ignore` его не исключает (учесть планировщику: каталог попадёт в сборку коллекции, что допустимо, Phase 9 копирует его в образ).

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `files/xvpn_ad_sync/__init__.py` | config | n/a | нет (пустой маркер пакета) | no-analog |
| `files/xvpn_ad_sync/__main__.py` | entrypoint | request-response | `extensions/molecule/shared/files/xvpn_spike_ldap.py` (`main`/argparse) | role-match |
| `files/xvpn_ad_sync/cli.py` | controller (CLI) | request-response | `extensions/molecule/shared/files/xvpn_spike_ldap.py` (subcommands, JSON stdout) | role-match |
| `files/xvpn_ad_sync/config.py` | config/validator | transform | `plugins/module_utils/remnawave.py` (`_read_token`, валидация) + `lan_rules.normalize_squads` (строгая ValueError-валидация) | role-match |
| `files/xvpn_ad_sync/rules.py` | utility (загрузчик) | file-I/O | `tests/unit/test_lan_rules.py` (spec_from_file_location) | exact (приём) |
| `files/xvpn_ad_sync/names.py` (08-01; бывш. `dn.py` + помощники `ad.py`: `normalize_dn`, `guid_from_bytes`, `account_expires`, `uac_disabled`, маркер, username) | utility | transform | `lan_rules.py` (`normalize`, `squad_tag`: чистые функции + ValueError) + `xvpn_spike_ldap.py` (`guid_to_str`, `accountexpires_is_never`) | role-match |
| `files/xvpn_ad_sync/directory.py` (08-01, 08-02; бывш. `ad.py`: `collect`, `LdapDirectory`) | service (LDAP edge) | streaming (paged) | `extensions/molecule/shared/files/xvpn_spike_ldap.py` (`paged_search`, `_connect`, `_escape`) | exact |
| `files/xvpn_ad_sync/model.py` | model | transform | нет (dataclass-модель) | no-analog |
| `files/xvpn_ad_sync/reconcile.py` (08-01, 08-03) | service (чистое ядро) | transform | `lan_rules.py` (`lan_user_rules`, `apply_user_lists`, `invariant_problems`) | role-match |
| `files/xvpn_ad_sync/profiles.py` (08-05) | service (чистое вычисление профилей) | transform | `lan_rules.py` (`lan_user_rules`, `apply_user_lists`, `invariant_problems`) + `remnawave_config_profile.py` | role-match |
| `files/xvpn_ad_sync/panel.py` | service (HTTP client) | CRUD + keyset-streaming | `plugins/module_utils/remnawave.py` (`_raw`, `_headers`) + `remnawave_lan_squad_members.read_users` | exact |
| `files/xvpn_ad_sync/runner.py` | service (оркестратор) | batch | `plugins/modules/remnawave_lan_squad_members.py` `main()` (read -> validate -> compute) | role-match |
| `files/xvpn_ad_sync/report.py` | utility | transform | нет (формат отчёта) | no-analog |
| `tests/unit/fake_panel.py` (MODIFY) | test fixture | CRUD (HTTP) | сам файл: `_users_request`, `_squads_request`, `_hosts_request` | exact |
| `tests/unit/fake_ldap.py` | test fixture | streaming | `tests/unit/test_spike_ldap.py` (`FakeConn`, `FakeControl`) | exact |
| `tests/unit/test_ad_sync_tracer.py` (08-01) | test | batch | `tests/unit/test_lan_squad_members.py` (FakePanel, tmp token file) | role-match |
| `tests/unit/test_ad_sync_names.py` (08-01; бывш. `test_ad_sync_helpers.py`) | test | transform | `tests/unit/test_spike_ldap.py` | exact |
| `tests/unit/test_ad_sync_config.py` (08-01) | test | transform | `tests/unit/test_lan_rules.py` (таблицы ValueError) | role-match |
| `tests/unit/test_ad_sync_reconcile.py` | test | transform | `tests/unit/test_lan_rules.py` | exact |
| `tests/unit/test_ad_sync_directory.py` (08-02; бывш. `test_ad_sync_source.py`) | test | streaming | `tests/unit/test_spike_ldap.py` (`PagedSearchTest`) | exact |
| `tests/unit/test_ad_sync_panel.py` | test | CRUD (HTTP) | `tests/unit/test_lan_squad_members.py` (FakePanel, tmp token file) | role-match |
| `tests/unit/test_ad_sync_profiles.py` | test | CRUD | `tests/unit/test_lan_rules.py` + `test_config_profile.py` | role-match |
| `tests/unit/test_ad_sync_runner.py` | test | batch | `tests/unit/test_lan_squad_members.py` | role-match |
| `tests/unit/test_ad_sync_cli.py` | test | request-response | `tests/unit/test_lan_squad_members.py` (`run_module` через subprocess) | role-match |
| `tests/unit/test_ad_sync_scenarios.py` | test | batch | `tests/unit/test_lan_squad_members.py` | role-match |

## Pattern Assignments

### `files/xvpn_ad_sync/rules.py` (utility, file-I/O) - загрузка `lan_rules.py` по пути

**Analog:** `tests/unit/test_lan_rules.py` lines 3-15 (тот же приём `spec_from_file_location`). Подтверждено, что `lan_rules.py` stdlib-only (docstring lines 4-7: "Phase 8 vendors it unchanged into the sync image").

```python
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
LIB = ROOT / "plugins" / "module_utils" / "lan_rules.py"

_spec = importlib.util.spec_from_file_location("xvpn_lan_rules", LIB)
lr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lr)
```

Для `rules.py`: порядок поиска `<пакет>/lan_rules.py` (кладёт образ Phase 9), затем `<repo>/plugins/module_utils/lan_rules.py`. Копию в репозиторий не коммитить. Тест паритета: sync-результат равен результату прямой загрузки на одних фикстурах (LSQ-06).

**Не импортировать** `ansible_collections...module_utils.remnawave` (тянет `ansible.module_utils`).

---

### `files/xvpn_ad_sync/reconcile.py` и `files/xvpn_ad_sync/profiles.py` (service, transform) - чистое ядро и профили

**Analog:** `plugins/module_utils/lan_rules.py` (чистые функции без I/O, `ValueError` на любую ошибку, ключ адресации `id`).

**Ключ пользователя** (lines 184-192):
```python
def xray_client_key(user):
    """The Xray client key of a Panel user: its numeric id as a decimal string (C1)."""
    uid = user.get("id") if isinstance(user, dict) else None
    if isinstance(uid, bool) or not isinstance(uid, (int, str)):
        raise ValueError("user %r has no integer id" % (user,))
    ...
```

**Списки правил (единственный источник)** (lines 201-233):
```python
def _sorted_ids(ids):
    return sorted(set(ids), key=int)

def _member_ids(users, uuid):
    """Client keys of the users that belong to the squad uuid; the user status is never read (D-08)."""
    ...
def lan_user_rules(users, squad_uuids):
    return dict((name, _sorted_ids(_member_ids(users, uuid))) for name, uuid in squad_uuids.items())

def apply_user_lists(config, lists):
    out = copy.deepcopy(config)
    by_tag = dict((squad_tag(name), ids) for name, ids in lists.items())
    for rule in (out.get("routing") or {}).get("rules") or []:
        tag = rule_tag_squad(rule.get("ruleTag"))
        if tag is None:
            continue
        rule["user"] = _user_list(by_tag.get(tag, []))   # F5: пропущенный тег -> sentinel
    return out
```
Планировщик: `desired_profile()` из RESEARCH Pattern 6 обязан передавать списки для ВСЕХ `xvpn-lan:*` правил профиля (иначе sentinel затрёт чужие правила). Сравнивать `lr.normalize(desired) == lr.normalize(config)`; перед PATCH `lr.invariant_problems(desired)` должно быть пустым (lines 251+). Один PATCH на профиль и только при изменении.

**Стиль:** модуль начинается с `# -*- coding: utf-8 -*-`, `# Copyright (c) xvpn.remnawave contributors`, `# GNU General Public License v3.0+ ...`, docstring, `from __future__ import ...`. Для нового пакета (Python 3.9+, не Ansible) `__future__`/`__metaclass__` не нужны; лицензионный заголовок и docstring сохранить.

**Правила жизненного цикла:** таблица L1-L9/C1-C3/S1/E1-E3 из 08-RESEARCH.md Pattern 2 копируется как есть; порядок записей `delete -> create -> stamp+disable -> enable/update`, затем профили.

---

### `files/xvpn_ad_sync/panel.py` (service, CRUD + keyset-streaming)

**Analog 1:** `plugins/module_utils/remnawave.py` lines 85-140 (токен из файла, заголовки, обработка ошибок). Переписать на stdlib `urllib.request` без `ansible.module_utils.urls.open_url`.

**Токен и заголовки** (lines ~89-107):
```python
def _read_token(self, path):
    try:
        with open(path, "r") as handle:
            token = handle.read().strip()
    except (IOError, OSError):
        token = ""
    if not token:
        self.module.fail_json(msg="api_token_file %s is empty or unreadable" % path)
    return token

def _headers(self):
    return {
        "Authorization": "Bearer " + self.token,
        "X-Forwarded-For": "127.0.0.1",
        "X-Forwarded-Proto": "https",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
```
Также скопировать правило из line ~85: отказ от plain http к не-loopback (`refusing to send the API token over plain http to a non-loopback host`).

**Разбор ошибок** (lines 108-139): `HTTPError` -> читать `errorCode`/`message` из JSON; таймаут -> `TIMEOUT`; прочее -> `CONNECTION` без заголовков запроса; не-JSON -> `BAD_RESPONSE`; успешный ответ распаковывать как `payload["response"]` (lines 155-158). В sync вместо `module.fail_json` бросать собственное исключение (напр. `PanelError`/`AdAbort`).

**Analog 2:** `plugins/modules/remnawave_lan_squad_members.py` lines 104-146 - копировать цикл `users/stream` целиком (константы, guard страниц, повтор курсора, `hasMore` без `nextCursor`):
```python
USERS_STREAM_CURSOR_PARAM = "cursor"
PAGE_SIZE = 1000
TOTAL_GUARD = 200000
MAX_PAGES = int(math.ceil(TOTAL_GUARD / float(PAGE_SIZE))) + 2
...
path = "/api/users/stream?size=%d" % PAGE_SIZE
if cursor is not None:
    path += "&%s=%s" % (USERS_STREAM_CURSOR_PARAM, quote(cursor, safe=""))
...
if not data.get("hasMore"):
    break
nxt = data.get("nextCursor")
if nxt is None or nxt == "":
    <fail: hasMore but no nextCursor>
nxt = str(nxt)
if nxt in seen_cursors:
    <fail: repeated cursor>
```
Заменить `module.fail_json(...)` на исключение; расширить строгий разбор (D-12): обязательные `id:int` (не bool), `username`, `status` in {ACTIVE, DISABLED, LIMITED, EXPIRED}, `activeInternalSquads:list`, `description`/`tag` str|None, `expireAt`. `shortUuid`/`subscriptionUrl` в модель не копировать (D-15).

---

### `files/xvpn_ad_sync/directory.py` (service LDAP edge, streaming; помощники guid/FILETIME/UAC — в `names.py`)

**Analog:** `extensions/molecule/shared/files/xvpn_spike_ldap.py` (образец, не продуктовый код).

**Ленивый импорт и константы без python-ldap** (lines 7-9, 35-38): `import ldap` только внутри функций; `SCOPE_SUBTREE = 2  # ldap.SCOPE_SUBTREE, spelled out so the unit tests need no python-ldap`; `PAGED_OID = "1.2.840.113556.1.4.319"`.

**Подключение LDAPS + CA** (lines 104-114):
```python
conn = ldap.initialize(uri)
conn.set_option(ldap.OPT_REFERRALS, 0)
conn.set_option(ldap.OPT_PROTOCOL_VERSION, 3)
conn.set_option(ldap.OPT_NETWORK_TIMEOUT, 15)
conn.set_option(ldap.OPT_X_TLS_CACERTFILE, ca_file)
conn.set_option(ldap.OPT_X_TLS_REQUIRE_CERT, ldap.OPT_X_TLS_DEMAND)
conn.set_option(ldap.OPT_X_TLS_NEWCTX, 0)
```
Продукт добавляет: `ldaps://` обязателен, непустой пароль (F8), `getattr` для `OPT_X_TLS_PROTOCOL_MIN` (A2), инъекция фабрики `conn` ради фейков.

**Paged search** (lines 73-96) - ОТЛИЧИЕ от продукта (F7): спайк считает отсутствие control концом (`if not cookies or not cookies[0]: break`). В продукте: отсутствие paged-control в любом ответе = `AdAbort`; `SIZELIMIT_EXCEEDED` = `AdAbort`; лимит страниц.
```python
ctrl = _control(True, size, b"")
while True:
    msgid = conn.search_ext(base, SCOPE_SUBTREE, flt, attrs, serverctrls=[ctrl])
    _rtype, data, _rmsgid, ctrls = conn.result3(msgid)
    page = [(dn, attributes) for dn, attributes in data if dn is not None]   # referrals dropped (считать и предупреждать)
    cookies = [c.cookie for c in ctrls if c.controlType == PAGED_OID]
    ...
    ctrl.cookie = cookies[0]
```
Инъекция класса control (`_control=None` -> `from ldap.controls import SimplePagedResultsControl`) сохраняет тестируемость без `ldap`.

**GUID и expires** (lines 62-70): `str(uuid.UUID(bytes_le=bytes(raw)))`; для `accountExpires` значения `"0"`/`"9223372036854775807"` = никогда (в продукте дополнительно FILETIME -> aware datetime, Pattern 5 RESEARCH).

**Экранирование фильтров RFC 4515** (lines 43-51, `_escape`): копировать для любых подставляемых значений.

**Классы исключений** сопоставлять по `type(exc).__name__` (RESEARCH Pattern 7), чтобы фейки поднимали одноимённые исключения без установленного `ldap`.

---

### `files/xvpn_ad_sync/cli.py`, `__main__.py` (CLI, request-response)

**Analog:** `extensions/molecule/shared/files/xvpn_spike_ldap.py` (docstring lines 11-17: подкоманды, JSON в stdout, секреты из файлов `--password-file`, `_read(path)` lines 99-101).
```python
def _read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read().strip()
```
Скопировать: подкоманды (`run`, `explain <user>`), секреты только из файлов по путям конфига, JSON-вывод без секретов. Добавить `--config`, `--dry-run`, `--json`; коды выхода 0/2/3/4/1 (RESEARCH Open Question 6). `apply` из конфига, `--dry-run` только понижает (D-13).

---

### `files/xvpn_ad_sync/config.py` (config, transform)

**Analog:** `plugins/module_utils/lan_rules.py` `normalize_squads` (lines 110-138): строгая валидация с `ValueError` и сообщениями вида `xvpn_lan_squads.%s: ...`, отказ на неизвестные ключи (`_entry_parts`, lines 88-100):
```python
unknown = sorted(str(k) for k in entry if k not in ("cidr", "ports"))
if unknown or "cidr" not in entry or not isinstance(entry["cidr"], str):
    raise ValueError("entry %r must be ... (unknown keys: %s)" % (entry, ", ".join(unknown) or "-"))
```
Схема ключей: `ldap{uri,ca_file,bind_dn,bind_password_file,base_dn,user_search_base,page_size,timeout}`, `panel{url,token_file,timeout}`, `vpn_groups{DN:[squad]}`, `squad_groups{DN:[squad]}`, `delete_after_days` (30), `apply` (false). Валидация DN через `dn.normalize_dn`; предупреждение при `st_mode & 0o077` файла секрета.

---

### `files/xvpn_ad_sync/names.py` (utility, transform: `normalize_dn` и помощники guid/FILETIME/UAC/маркер/username)

**Analog:** `lan_rules.squad_tag` (lines 32-40) - единственный санитайзер, одна функция, `fullmatch`, `ValueError` с `%r`. `panel_username`, `normalize_dn`, `parse_marker`/`format_marker` (регэкспы Pattern 4/5 из RESEARCH) оформлять так же. Регэксп имени: `^[a-zA-Z0-9_-]{3,36}$`.

---

### `files/xvpn_ad_sync/runner.py` (service, batch)

**Analog:** `plugins/modules/remnawave_lan_squad_members.py` `main()` lines 161-179: порядок «читать squad'ы -> проверить существование -> читать пользователей -> вычислять», fail до записей.
```python
data = client.get("/api/internal-squads") or {}
panel_squads = dict((s.get("name"), s) for s in data.get("internalSquads") or [] if isinstance(s, dict))
missing = [s["name"] for s in squads if s["name"] not in panel_squads]
if missing:
    module.fail_json(msg="xvpn_lan_squads: squad %s does not exist in the Panel; ..." )
squad_uuids = dict((s["name"], panel_squads[s["name"]]["uuid"]) for s in squads)
```
Для sync: тот же шаблон для обеих карт (D-04) плюс проверка `inbounds` непусты у базовых squad'ов; `module.fail_json` -> `AdAbort`. Предупреждения (lines 184-231) накапливать в список, выводить в отчёт.

---

### `tests/unit/fake_panel.py` (MODIFY: users CRUD/actions)

**Analog:** сам файл. Расширять в стиле существующих `_squads_request`/`_hosts_request` (lines 199-250): метод возвращает `(status, payload)` или `None`; ошибки `{"errorCode": "A...", "message": ...}`; ответы под `{"response": ...}`.

**Существующие хуки для расширения:**
- `seed_user(self, id, username, status="ACTIVE", squad_uuids=())` (lines 146-151) - сохранить сигнатуру, добавить необязательные `tag`, `description`, `expire_at`, `short_uuid`.
- `_users_request` (lines 156-178) обрабатывает только `GET /api/users/stream`; в начале `if command != "GET" or not path.startswith("/api/users/stream"): return None` - переписать, добавив POST/PATCH `/api/users`, `POST /api/users/{id}/actions/enable|disable`, `DELETE /api/users/{id}`.
- Диспетчер в `_handle` (lines 426-429) уже вызывает `_users_request`; новые маршруты подключать там же. Пишущие запросы попадают в `panel.requests` (line 413) - основа проверок «ни одной записи» (SAFE-01/04) и «ровно 1 PATCH на профиль».
- `fail_next(status, code, message)` (lines 381-382) - для тестов частичного сбоя.

Образец ответа конфликта (line 118-119): `return 409, {"errorCode": "A114", "message": "..."}` - так же для дубля username.
Поведение 3.4.11 (RESEARCH F1-F4): PATCH `status` только ACTIVE<-не-ACTIVE и DISABLED<-ACTIVE; `expireAt` в прошлом -> 400; EXPIRED+будущий `expireAt` -> ACTIVE; повтор enable/disable -> ошибка; `activeInternalSquads` - полная замена. Профили: `seed_profile`/PATCH уже есть (lines 77-134).

---

### `tests/unit/fake_ldap.py` (test fixture, streaming)

**Analog:** `tests/unit/test_spike_ldap.py` lines 46-68 - перенести `FakeConn`/`FakeControl` в общий модуль и расширить:
```python
class FakeConn:
    def search_ext(self, base, scope, flt, attrs, serverctrls=None):
        self.calls += 1
        return self.calls
    def result3(self, msgid):
        entries, cookie = self.pages[msgid - 1]
        return (100, entries, msgid, [FakeControl(True, 0, cookie)])

class FakeControl:
    controlType = "1.2.840.113556.1.4.319"
    def __init__(self, criticality=True, size=0, cookie=b""): ...
```
Добавить режимы: нет control в ответе, SIZELIMIT_EXCEEDED (класс с `__name__`), `member;range=a-b`, NO_SUCH_OBJECT. Плюс `FakeDirectory` (уровень источника, Pattern 7 RESEARCH).

---

### Тесты `tests/unit/test_ad_sync_*.py`

**Чистые функции (helpers, reconcile, profiles):** образец `tests/unit/test_lan_rules.py` lines 1-40 - заголовок лицензии, `unittest`, загрузка модуля по пути, фабрики `make_config(...)`/`user(uid, status, squads, name)` в начале файла:
```python
def user(uid, status="ACTIVE", squads=(), name=None):
    return {"id": uid, "username": name or "u%s" % uid, "status": status,
            "activeInternalSquads": [{"uuid": "uuid-" + s, "name": s} for s in squads]}
```
Пакет `files/xvpn_ad_sync` импортировать так: `from files.xvpn_ad_sync import reconcile` (при `python3 -m unittest discover -s tests/unit -t <ROOT>` корень в `sys.path`; нужен `files/__init__.py`, либо загрузка по пути как в `test_spike_ldap.py` lines 3-13; планировщику выбрать один способ и применить во всех тестах).

**LDAP-слой (`test_ad_sync_source.py`):** образец `test_spike_ldap.py` `PagedSearchTest` lines 71-85 (`_control=FakeControl` инъекция, проверка `conn.calls`, referrals без dn отбрасываются).

**Panel-клиент/runner/CLI/scenarios:** образец `tests/unit/test_lan_squad_members.py` lines 3-60: `with FakePanel() as fake:`, временный файл токена, `fake.seed_squad/seed_user`, проверка `{r["method"] for r in fake.requests}`:
```python
def setUp(self):
    self.tmp = tempfile.TemporaryDirectory()
    self.addCleanup(self.tmp.cleanup)
    self.token_file = os.path.join(self.tmp.name, "tok")
    with open(self.token_file, "w") as handle:
        handle.write(secrets.token_hex(16) + "\n")
...
def test_only_get_requests(self):
    with FakePanel() as fake:
        ...
        methods = set(r["method"] for r in fake.requests)
    self.assertEqual(methods, {"GET"})
```
Для CLI-тестов запускать `subprocess.run([sys.executable, "-m", "xvpn_ad_sync", ...], env PYTHONPATH=files)` по образцу `run_module` (lines 18-28). Тест утечек: «канарейки» в токене/пароле/`subscriptionUrl`, поиск в stdout/stderr.

Мутационные проверки (v1.0): для каждого защитного условия (тег, `off=`, сравнение с `now`, строгий cookie, ranged-цикл, проверка статуса перед enable/disable) - тест, падающий при удалении условия.

---

## Shared Patterns

### Единая функция LAN-списков
**Source:** `plugins/module_utils/lan_rules.py` (`lan_user_rules`, `apply_user_lists`, `invariant_problems`, `SENTINEL`, `rule_tag_squad`, `squad_tag`, `normalize`)
**Apply to:** `reconcile.py` (профили), `rules.py`, `test_ad_sync_profiles.py`
Не копировать логику; пользователи без статусного фильтра (D-08 Phase 7); тест паритета с прямой загрузкой файла.

### Строгий разбор ответов Panel (fail до записей)
**Source:** `plugins/modules/remnawave_lan_squad_members.py` lines 129-135 и 136-145
**Apply to:** `panel.py`, `runner.py`
```python
if isinstance(uid, bool) or not isinstance(uid, int):
    module.fail_json(msg="Panel contract: users/stream returned a user without a numeric id")
if not isinstance(user.get("activeInternalSquads"), list):
    module.fail_json(msg="Panel contract: users/stream returned a user without activeInternalSquads")
```
В sync - исключение `AdAbort`/`PanelContractError` с префиксом `Panel contract:`; любое поднятое до записи = ненулевой код выхода, ноль записей.

### Секреты только из файлов, не в выводе
**Source:** `plugins/module_utils/remnawave.py` `_read_token`; `xvpn_spike_ldap.py` `_read`; docstring spike line 16-17 ("never a password")
**Apply to:** `config.py`, `panel.py`, `directory.py`, `report.py`, `cli.py`
Токен, пароль bind, `shortUuid`, `subscriptionUrl`, `config` профиля (Reality privateKey) не попадают в stdout/stderr/`--json`/исключения.

### Исключение вместо `fail_json`; ValueError для валидации
**Source:** `lan_rules.py` (каждая ошибка - `ValueError` с `%r`), `remnawave.py` `RemnawaveError(status, code, message)`
**Apply to:** все модули пакета; `cli.py` ловит и мапит на коды выхода.

### Заголовок файла и лицензия
**Source:** `lan_rules.py` lines 1-3 / `test_lan_rules.py` lines 1-2
```python
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
```
**Apply to:** все новые `.py` файлы (тесты: две строки; библиотека: плюс `# -*- coding: utf-8 -*-` и docstring).

### Стек тестов
Только stdlib `unittest`; общий прогон `PYTHONPATH=.ansible/collections python3 -m unittest discover -s tests/unit -t "$ROOT" -q` (`scripts/check.sh` line ~123). Новые тесты обязаны проходить без установленного `python3-ldap` (ленивый импорт).

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `files/xvpn_ad_sync/__init__.py` | package marker | n/a | пустой файл, шаблон не нужен |
| `files/xvpn_ad_sync/model.py` | model | transform | в кодовой базе нет dataclass-моделей; брать `AdUser`/`PanelUser`/`Action` из RESEARCH Pattern 1 (Python 3.9+, `dataclasses`, frozen) |
| `files/xvpn_ad_sync/report.py` | utility | transform | нет текстового/JSON-отчёта; использовать RESEARCH Open Question 6 (`counters`, `actions[]`, `conflicts[]`, `warnings[]`) и экранирование управляющих символов (Pitfall 8) |
| `normalize_dn` в `names.py` | utility | transform | нет RFC 4514-парсера; RESEARCH Pattern 5 |
| `FakeDirectory` в `fake_ldap.py` | test fixture | transform | нет фейков источника каталога; RESEARCH Pattern 7 |

## Metadata

**Analog search scope:** `plugins/module_utils/`, `plugins/modules/`, `tests/unit/`, `extensions/molecule/shared/files/`, `scripts/check.sh`, `galaxy.yml`
**Files scanned:** ~30 (прочитаны полностью или по диапазонам: `lan_rules.py` 1-260, `fake_panel.py` целиком, `remnawave_lan_squad_members.py` 95-242, `xvpn_spike_ldap.py` 1-180, `test_spike_ldap.py`, `test_lan_squad_members.py` 1-90, `remnawave.py` 85-200)
**Pattern extraction date:** 2026-12-14
