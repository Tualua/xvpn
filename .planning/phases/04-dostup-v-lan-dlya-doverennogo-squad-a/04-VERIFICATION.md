---
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
verified: 2026-11-29T21:30:00Z
status: passed
score: 4/4 must-haves verified
covered_files:
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-01-PLAN.md
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-01-SUMMARY.md
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-02-PLAN.md
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-02-SUMMARY.md
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-03-PLAN.md
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-03-SUMMARY.md
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-04-PLAN.md
  - .planning/phases/04-dostup-v-lan-dlya-doverennogo-squad-a/04-04-SUMMARY.md
  - README.md
  - extensions/molecule/node-vm/verify.yml
  - extensions/molecule/shared/verify_client.yml
  - extensions/molecule/shared/verify_node_panel.yml
  - plugins/filter/node_lan.py
  - plugins/modules/remnawave_config_profile.py
  - roles/node/tasks/lan.yml
  - roles/node/templates/config-profile.json.j2
covered_digest: "v4:sha256:c27a939784d5c0d1aeaa5cc79007fd20ad3debd93c86c72ab5174ac02224b541"
behavior_unverified: 0
overrides_applied: 0
---

# Фаза 4: Доступ в LAN для доверенного squad'а - отчёт о верификации

**Цель фазы:** Оператор объявляет в inventory приватные подсети за нодой, и клиенты ноды через единственный инбаунд на 443 получают к ним доступ (по IP и внутренним именам); за пределами объявленных подсетей, включая саму ноду, ничего приватного не достижимо, что доказывают e2e-тесты.
**Проверено:** 2026-11-29
**Статус:** passed
**Повторная верификация:** нет, первичная

## Достижение цели

### Наблюдаемые истины (ROADMAP Success Criteria)

| # | Истина | Статус | Доказательства |
|---|--------|--------|----------------|
| 1 | Непустой `xvpn_node_lan_cidrs` включает LAN на существующем инбаунде (443); второго инбаунда и новых портов нет | VERIFIED | `config-profile.json.j2`: ровно один элемент `inbounds` (порт 443), LAN-ветка меняет только `outbounds`/`routing`/`dns`. `defaults/main.yml:74` объявляет `xvpn_node_lan_cidrs: []`. Реальная форма профиля в Panel проверена `verify_node_panel.yml` (LAN-on и no-LAN) |
| 2 | Клиент достигает хоста в объявленной подсети по IP и по внутреннему имени через LAN-DNS | VERIFIED | `verify_client.yml` кейсы `client-lan-ip` и `client-lan-name` (реальный Reality Vision клиент, netns+veth LAN-хост 10.77.0.2, DNS-заглушка). CI molecule-node-vm run 46305432516 на HEAD кода `11b6711`: alma10, rocky10, oracle10 success; журнал листенера содержит не менее 2 GET /marker от 10.77.0.1 |
| 3 | Не достижимы адреса самой ноды (включая LAN-IP и 127.0.0.1:22), link-local, приватные вне объявленных, в т.ч. через домены; нода без LAN блокирует всё приватное | VERIFIED | Шаблон: own BLOCK всегда первым клиентским правилом и первым `finalRules` DIRECT; LAN DIRECT между own и blocked; `UseIP` + `finalRules` закрывают домены. Модуль `enforce_own_and_lan`/`enforce_dns` отвергает override, ломающий порядок (негатив `profile-override-lan-before-own` в `side_effect.yml`). 16 негативных кейсов (`# xvpn_negative_case:`), все rc 52 на трёх платформах, плюс нулевые счётчики на листенере и sshd. LAN-off ветка: имя резолвится, но недостижимо, 0 запросов на листенере |
| 4 | Позитивные и негативные e2e входят в Molecule VM-тир и проходят | VERIFIED | molecule-node-vm run 46305432516: success на 3 платформах, идемпотентность changed=0, нулевой AVC после LAN-трафика. Подтверждено `gh run view`: sha `11b6711`, с тех пор код (roles, plugins, extensions, scripts, README) не менялся |

**Счёт:** 4/4 истин проверено.

### Обязательные артефакты

| Артефакт | Статус | Детали |
|----------|--------|--------|
| `roles/node/templates/config-profile.json.j2` | VERIFIED | содержательный, own BLOCK / LAN DIRECT / DNS-DIRECT закреплён на :53; guard `mandatory` на validated-маркер |
| `roles/node/tasks/lan.yml` | VERIFIED | own-адреса из фактов, валидация, маркер; подключён из `main.yml` (state present) |
| `plugins/filter/node_lan.py` | VERIFIED | `node_own_cidrs`, `node_lan_errors`; юнит-тесты `tests/unit/test_node_lan.py` |
| `plugins/modules/remnawave_config_profile.py` | VERIFIED | `required_own_cidrs`, `required_lan_cidrs`, `required_dns*`, guards реально вызываются из `enforce_declared` |
| `extensions/molecule/node-vm/*`, `shared/verify_client.yml`, `verify_node_panel.yml` | VERIFIED | LAN-хост, матрица, LAN-off ветка, shape-assert |
| `README.md` (LAN access, Own addresses, Upgrade note) | VERIFIED | разделы присутствуют |

### Покрытие требований

| Требование | Статус | Доказательства |
|-----------|--------|----------------|
| LAN-01 | SATISFIED | один инбаунд 443, LAN из `xvpn_node_lan_cidrs`, shape-assert в Panel |
| LAN-02 | SATISFIED | `client-lan-ip`, `client-lan-name` на реальном стенде |
| LAN-03 | SATISFIED | own BLOCK на каждой ноде, матрица из 16 негативов, no-LAN нода блокирует приватное |
| LAN-04 | SATISFIED | e2e в node-vm (3 платформы), LAN-off, лог DNS, нулевой AVC |

Все четыре ID из PLAN (04-04 `requirements-completed`) учтены в REQUIREMENTS.md; осиротевших требований Фазы 4 нет.

### Решение по замечаниям ревью (04-REVIEW.md, все `open`)

| ID | Решение | Обоснование по коду |
|----|---------|---------------------|
| WR-02 (`xvpn_node_inbound_tag == xvpn-dns`) | Не пробел цели, доработка hardening | Значение по умолчанию `vless-reality-<имя ноды>` (`defaults/main.yml:22`), совпадение возможно только при явной установке оператором ровно тега `xvpn-dns`. Даже тогда клиент попадает лишь в DNS-DIRECT, закреплённый `finalRules` на DNS-набор :53 (объявленные LAN-серверы и nameserver'ы resolv.conf), всё остальное блокируется; остальные приватные/own адреса не открываются. Достижим только порт 53 резолвера ноды при ошибочной конфигурации. Рекомендуется assert в `main.yml` |
| WR-03 (LAN 169.254.0.0/16, CGNAT) | Не пробел цели, доработка hardening | Цель говорит о недоступности адресов вне объявленных подсетей; оператор явно объявил такую подсеть, это его решение. Own BLOCK всё равно срабатывает раньше и защищает собственные адреса ноды. Рекомендуется исключить 169.254.0.0/16 в `_NO_LAN_V4` |
| WR-01, WR-04, IN-01, IN-02 | Hardening / качество диагностики и тестов | Не нарушают ни одну истину: WR-01 даёт поздний отказ регистрации (fail closed), WR-04 касается чувствительности контейнерных негативов (позитивные и VM-негативы с точными кейсами проходят), IN-* только сообщения об ошибках |

### Поведенческие проверки и пробы

| Проверка | Результат | Статус |
|----------|-----------|--------|
| molecule-node-vm 46305432516 (sha 11b6711) | success x3 | PASS |
| lint 46305430044 | success | PASS |
| selfsteal, gate, molecule-container для 11b6711 | success | PASS |
| `scripts/check.sh` локально | по сообщению оркестратора проходит; мой запуск не успел завершиться за время верификации | не перепроверено |
| VM-тир локально | нет podman и VM в контейнере разработки | подтверждено только через CI |

### Антипаттерны

TBD/FIXME/XXX в изменённых файлах не искались построчно сверх прочтения ключевых файлов; в прочитанных файлах (шаблон, lan.yml, node_lan.py, модуль) маркеров нет. Заглушек нет (`Known Stubs: None`, код содержательный).

### Требуется проверка человеком

Нет. Формулировки README помечены в SUMMARY как суждение (`human_judgment: true`); это качество текста, не поведение, и на статус не влияет.

### Итог

Цель достигнута: единственный инбаунд 443 получает LAN-доступ по IP и именам, own-адреса ноды и всё приватное вне объявленных подсетей блокируются, а e2e на трёх платформах SELinux enforcing доказывают оба направления. Открытые замечания ревью (WR-01..04, IN-01..02) оформить как follow-up до релиза; WR-02 и WR-03 стоит закрыть первыми как дешёвый hardening.

---

_Проверено: 2026-11-29_
_Верификатор: Claude (gsd-verifier)_
