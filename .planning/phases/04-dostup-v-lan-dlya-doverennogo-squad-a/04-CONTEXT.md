# Phase 4: Доступ в LAN для доверенного squad'а - Context

**Gathered:** 2026-11-29
**Status:** Ready for planning

<domain>
## Phase Boundary

Коллекция обслуживает корпоративный удалённый доступ сотрудников и контракторов, публичным VPN-сервисом она не является. Клиент подключается **извне** к ноде, которая физически стоит во внутренней сети, и через неё попадает в LAN.

Оператор объявляет в host_vars ноды приватные подсети (`xvpn_node_lan_cidrs`). После прогона playbook:
- **единственный** Reality-инбаунд ноды на **443**, созданный в фазе 3, пропускает всех клиентов этой ноды в объявленные подсети (LAN-01, LAN-02);
- внутренние имена из объявленных доменов резолвятся через заданные для них LAN-DNS-серверы;
- клиентам по-прежнему недоступны адреса самой ноды (LAN-IP, публичный IP, loopback), приватные, link-local и прочие зарезервированные диапазоны вне объявленных подсетей, а также домены, которые резолвятся в такие адреса (LAN-03);
- позитивные и негативные e2e-тесты в Molecule VM-тире доказывают оба пункта (LAN-04).

Нода без `xvpn_node_lan_cidrs` ведёт себя как в фазе 3: все приватные адреса заблокированы.

В фазу **не входят**: разные подсети для разных squad'ов (правила по `user`) и синхронизация пользователей с Active Directory (см. Deferred), второй инбаунд и любые порты, кроме 443.

</domain>

<decisions>
## Implementation Decisions

### Модель доступа
- **D-01:** **У ноды один инбаунд, порт 443. Это жёсткое требование пользователя.** Второго (LAN-)инбаунда, отдельного порта и отдельных Reality-ключей нет. LAN включается на инбаунде, который фаза 3 создала в профиле ноды. Схема «отдельный LAN-инбаунд на отдельном порту» из `.planning/research/ARCHITECTURE.md` §6 **отклонена**. LAN-01..04 в REQUIREMENTS.md и критерии фазы 4 в ROADMAP.md переписаны под эту модель. — **Reversibility:** costly — если позже понадобятся разные наборы подсетей, их делают правилами по `user` внутри того же инбаунда (Deferred, вариант B), а не новыми портами.
- **D-02:** **Вариант C: на ноде один набор подсетей, доступный всем её клиентам.** Кто вообще видит ноду, по-прежнему решают `xvpn_node_squads` (Ф3 D-06, по умолчанию `Default-Squad`). Новых squad'ов фаза не создаёт, кроме тех, что оператор сам перечислил в этом списке.

### Inventory-интерфейс
- **D-03:** **LAN включается непустым списком `xvpn_node_lan_cidrs`** (host_vars ноды, по умолчанию `[]`). Отдельного флага нет. Пустой список означает поведение фазы 3. — **Reversibility:** costly — это публичный интерфейс inventory.

### Маршрутизация (первое совпавшее правило побеждает)
- **D-04:** Порядок правил в профиле ноды:
  1. **BLOCK на собственные адреса ноды**: все её IPv4/IPv6 из facts (LAN-IP, публичный IP) плюс loopback. Это правило стоит **перед** LAN-allow, поэтому клиенты не достают до SSH, API 2222, Traefik и прочих сервисов ноды, даже если её LAN-IP входит в объявленную подсеть. Открыть адрес ноды переменной нельзя.
  2. **LAN-allow**: `ip: xvpn_node_lan_cidrs` → DIRECT.
  3. **BLOCK по `xvpn_node_blocked_cidrs`** (правило фазы 3, CR-01) — все остальные приватные и зарезервированные диапазоны.
  4. Всё остальное → DIRECT (интернет).
- **D-05:** **Инвариант CR-01 сохраняется**: `routing.domainStrategy: IPIfNonMatch` + `sniffing.routeOnly: true`. Домен, который резолвится в приватный адрес вне объявленных подсетей или в адрес ноды, блокируется так же, как IP. `enforce_declared` в `remnawave_config_profile` расширяется так, чтобы override не мог убрать правило 1 и сохранялся порядок 1 → 2 → 3.

### DNS для LAN-имён
- **D-06:** **`xvpn_node_lan_dns` — список пар `{domains: [...], servers: [...]}`**: у каждой группы внутренних доменов свои резолверы (например, контроллеры AD для `corp.local`, отдельный сервер для `lab.internal`). Домен покрывает и свои поддомены. Фолбэка нет (`skipFallback`): если внутренний сервер не ответил, запрос не уходит во внешний DNS. Все остальные имена резолвит системный резолвер ноды. Пустой список (по умолчанию) оставляет DNS как в фазе 3. Отдельного «общего» резолвера (вроде 1.1.1.1) в v1 нет.
- **D-07:** IP, полученный через LAN-DNS, проходит те же правила D-04: в LAN он попадает, только если входит в `xvpn_node_lan_cidrs`.

### Claude's Discretion
- Как собрать собственные адреса ноды (`ansible_all_ipv4_addresses`/`ansible_all_ipv6_addresses`, плюс `xvpn_public_ip`, если адрес за NAT), а также как дрейф адресов (DHCP) влияет на идемпотентность.
- Валидация: каждый элемент — корректный CIDR; поведение, если объявленная подсеть не пересекается с `xvpn_node_blocked_cidrs` (публичный диапазон: warning или fail); IPv6 в `xvpn_node_lan_cidrs`; пересечения подсетей.
- Проходят ли запросы встроенного DNS Xray через routing. Если проходят, серверы из `xvpn_node_lan_dns` должны лежать внутри `xvpn_node_lan_cidrs` (assert) или получить отдельное правило. Это проверяет research на Xray из образа `remnawave/node:3.4.6`.
- VM-стенд для e2e: как поднять «LAN-хост» за нодой (вторая libvirt-сеть/третья VM либо netns/dummy-интерфейс на node-VM с listener'ом), LAN-DNS для позитивного кейса с именем. Набор негативных кейсов: адреса самой ноды (включая её LAN-IP внутри объявленной подсети), loopback, необъявленные RFC1918/ULA/link-local, домен с приватным адресом вне подсетей; на ноде без LAN — прежние кейсы фазы 3.
- Точные имена переменных в конвенции `xvpn_node_*`, `argument_specs`, README-раздел про LAN (порт 443 + 80 проброшены на роутере, если нода за NAT).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Требования и roadmap
- `.planning/REQUIREMENTS.md` §LAN access — LAN-01..04 (переписаны 2026-11-29 под D-01/D-02); Out of Scope (туннели до LAN, произвольный DSL маршрутизации).
- `.planning/ROADMAP.md` §Phase 4 — цель, критерии успеха, research flag.
- `.planning/PROJECT.md` — ограничения, Key Decisions (строка про приватные назначения и `IPIfNonMatch`/`routeOnly`).
- `.planning/STATE.md` §Blockers/Concerns — заметка [Phase 4] про BLOCK-правило CR-01; [Phase 3] IN-01 (DNS rebinding между routing lookup и freedom dial).

### Решения предыдущих фаз
- `.planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-CONTEXT.md` — D-01 (один профиль на ноду), D-02/D-03 (ключи из Panel, без ротации), D-04 (дрейф → декларация, override JSON), D-05 (host_vars ноды), D-06 (`xvpn_node_squads`).
- `.planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-REVIEW-DISPOSITION.md` — CR-01 и IN-01.
- `.planning/phases/03-noda-s-reality-self-steal-i-avto-registratsiey/03-RESEARCH.md` — проверенное поведение Xray из образа ноды (routing ip, отказ от `::ffff:0:0/96`).

### Research проекта
- `.planning/research/PITFALLS.md` Pitfall 13 — утечки LAN, обход по домену, DNS, порядок правил.
- `.planning/research/ARCHITECTURE.md` §6 — **схема с двумя инбаундами отклонена (D-01)**; пригодны порядок правил и e2e-кейсы.

### Upstream (читает research)
- Xray routing: https://xtls.github.io/en/config/routing.html (`domainStrategy`, `ip`, порядок правил).
- Xray DNS: https://xtls.github.io/en/config/dns.html (`servers[].domains`, `skipFallback`, `queryStrategy`, прохождение DNS-запросов через routing).
- `remnawave/node` 3.4.6 — версия Xray-core в образе.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `roles/node/templates/config-profile.json.j2` — шаблон профиля: инбаунд 443, outbounds DIRECT/BLOCK, `routing.rules` с BLOCK по `xvpn_node_blocked_cidrs`. Сюда добавляются правила D-04 и блок `dns`.
- `roles/node/vars/main.yml` — `xvpn_node_blocked_cidrs` (комментарий: «Phase 4 prepends its LAN allow rule before the BLOCK rule»).
- `plugins/modules/remnawave_config_profile.py` — `enforce_declared()` (стр. ~160): проверяет IPIfNonMatch, routeOnly и наличие BLOCK-правила, допускает LAN-allow перед ним. Расширяется под D-05.
- `roles/node/tasks/register.yml` — передаёт `required_block_cidrs` в модуль.
- `extensions/molecule/shared/verify_client.yml` — реальный Xray-клиент через подписку тестового пользователя, кейсы `client-private-*`. Сюда добавляются позитивные LAN-кейсы и новые негативные.
- `extensions/molecule/node-vm/` — двухмашинный VM-стенд (Panel + node), куда добавляется LAN-хост.

### Established Patterns
- `argument_specs` на роль, `no_log` на токенах и ключах, регулярные выражения в Jinja без обратных слешей, приведение профиля к декларации с нормализованным diff (Ф3 D-04).
- Ключи и shortIds не трогаются: фаза меняет только routing и dns профиля.

### Integration Points
- Профиль ноды в Panel (через `remnawave_config_profile`), host_vars ноды, VM-тир node-vm в CI.

</code_context>

<specifics>
## Specific Ideas

- Сценарий использования: сотрудники и контракторы подключаются извне на `домен-ноды:443` и работают с внутренними ресурсами (файловые серверы, AD и т. п.) по IP и по внутренним именам.
- Пользователи в будущем будут приходить из Active Directory через скрипт синхронизации, вручную их не заводят. Этот же скрипт должен назначать подсети по группам (вариант B).
- Публичный порт ровно один, 443: никаких дополнительных портов для групп доступа.

</specifics>

<deferred>
## Deferred Ideas

- **Вариант B — подсети на squad/группу в одном инбаунде (отдельная фаза).** Правила `routing.rules` по полю `user` (email клиента) → свои подсети, которые наполняет скрипт синхронизации. Нужна проработка: как Remnawave 3.4.11 заполняет email клиента в Xray-конфиге и насколько он стабилен; кто пишет правила (скрипт через API профиля или коллекция); поведение для пользователя, ещё не попавшего в правила (deny по умолчанию?); совместимость с приведением профиля к декларации (Ф3 D-04), чтобы playbook не затирал правила скрипта.
- **Синхронизация пользователей Panel с Active Directory (отдельная фаза или milestone).** Пока нигде в `.planning` не записана; нужно добавить в roadmap/backlog. Связана с вариантом B.
- Отдельный «общий» DNS-резолвер для неLAN-имён (например, 1.1.1.1) вместо резолвера ноды — не в v1.

</deferred>

---

*Phase: 04-dostup-v-lan-dlya-doverennogo-squad-a*
*Context gathered: 2026-11-29*
