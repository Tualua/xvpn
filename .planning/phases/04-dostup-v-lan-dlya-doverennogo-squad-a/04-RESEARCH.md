# Phase 4: Доступ в LAN для доверенного squad'а - Research

**Researched:** 2026-11-29
**Domain:** Xray-core 26.11.9 (inside `remnawave/node:3.4.6`): routing, freedom `finalRules`, built-in DNS; Remnawave config-profile reconciliation; Molecule VM-tier e2e
**Confidence:** HIGH on Xray semantics (all behaviours below were executed this session against the exact pinned binary), MEDIUM on the VM-stand design (not executed here: no libvirt/podman in this sandbox)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** У ноды один инбаунд, порт 443. Это жёсткое требование пользователя. Второго (LAN-)инбаунда, отдельного порта и отдельных Reality-ключей нет. LAN включается на инбаунде, который фаза 3 создала в профиле ноды. Схема «отдельный LAN-инбаунд на отдельном порту» из `.planning/research/ARCHITECTURE.md` §6 отклонена. LAN-01..04 в REQUIREMENTS.md и критерии фазы 4 в ROADMAP.md переписаны под эту модель. — Reversibility: costly.
- **D-02:** Вариант C: на ноде один набор подсетей, доступный всем её клиентам. Кто вообще видит ноду, по-прежнему решают `xvpn_node_squads` (Ф3 D-06, по умолчанию `Default-Squad`). Новых squad'ов фаза не создаёт, кроме тех, что оператор сам перечислил в этом списке.
- **D-03:** LAN включается непустым списком `xvpn_node_lan_cidrs` (host_vars ноды, по умолчанию `[]`). Отдельного флага нет. Пустой список означает поведение фазы 3. — Reversibility: costly (публичный интерфейс inventory).
- **D-04:** Порядок правил в профиле ноды (первое совпавшее выигрывает): 1. BLOCK на собственные адреса ноды (все IPv4/IPv6 из facts плюс loopback), перед LAN-allow, открыть адрес ноды переменной нельзя; 2. LAN-allow `ip: xvpn_node_lan_cidrs` -> DIRECT; 3. BLOCK по `xvpn_node_blocked_cidrs` (CR-01); 4. всё остальное -> DIRECT.
- **D-05:** Инвариант CR-01 сохраняется: `routing.domainStrategy: IPIfNonMatch` + `sniffing.routeOnly: true`. Домен, резолвящийся в приватный адрес вне объявленных подсетей или в адрес ноды, блокируется как IP. `enforce_declared` в `remnawave_config_profile` расширяется так, чтобы override не мог убрать правило 1 и сохранялся порядок 1 -> 2 -> 3.
- **D-06:** `xvpn_node_lan_dns` — список пар `{domains: [...], servers: [...]}`; домен покрывает свои поддомены; фолбэка нет (`skipFallback`); остальные имена резолвит системный резолвер ноды; пустой список оставляет DNS как в фазе 3; отдельного «общего» резолвера (1.1.1.1) в v1 нет.
- **D-07:** IP, полученный через LAN-DNS, проходит те же правила D-04: в LAN он попадает, только если входит в `xvpn_node_lan_cidrs`.

### Claude's Discretion
- Сбор собственных адресов ноды (`ansible_all_ipv4_addresses`/`ansible_all_ipv6_addresses`, плюс `xvpn_public_ip` за NAT), дрейф адресов (DHCP) и идемпотентность.
- Валидация: CIDR, публичный диапазон в `xvpn_node_lan_cidrs` (warning или fail), IPv6, пересечения.
- Проходят ли запросы встроенного DNS Xray через routing; ограничение серверов `xvpn_node_lan_dns` подсетями LAN (assert) или отдельное правило.
- VM-стенд для e2e: LAN-хост за нодой, LAN-DNS, набор негативных кейсов.
- Имена переменных `xvpn_node_*`, `argument_specs`, README (443 + 80 проброшены на роутере, если нода за NAT).

### Deferred Ideas (OUT OF SCOPE)
- Вариант B: подсети на squad/группу через правила по `user` в одном инбаунде.
- Синхронизация пользователей Panel с Active Directory.
- Отдельный «общий» DNS-резолвер для не-LAN имён (1.1.1.1) — не в v1.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| LAN-01 | LAN включается на единственном инбаунде (443) непустым `xvpn_node_lan_cidrs`; второго инбаунда и портов нет | Template change is routing + outbound + dns only; the inbound block stays untouched (see Pattern 1) |
| LAN-02 | Доступ к объявленным подсетям по IP и по внутренним именам через LAN-DNS | **Executed**: freedom needs `settings.domainStrategy: UseIP` + `finalRules` allow; `dns.servers[].domains` works (Findings 1, 3, 4) |
| LAN-03 | Нет доступа к адресам ноды, loopback, link-local, приватным вне подсетей, в т.ч. через домены | Own-address BLOCK first in routing AND first in `finalRules`; both layers executed (Findings 2, 5, 6) |
| LAN-04 | Позитивные и негативные e2e в VM-тире | netns+veth LAN host on the node VM, case matrix below; Tier-1 gate extension with loopback aliases |
</phase_requirements>

## Summary

The CONTEXT routing model (own-block, LAN-allow, blocked-CIDR block, CR-01 invariant) is correct and implementable on the Xray 26.11.9 shipped in `remnawave/node:3.4.6`, **but a routing rule alone is not enough, and the DNS decision D-06 as worded cannot be implemented with `skipFallback` alone**. Four facts, all reproduced this session with the sha256-pinned Xray binary (`b651f7e1...`, the same one the repo already pins), change the plan:

1. **`freedom` `finalRules` are mandatory.** The `DIRECT` outbound (`"settings": {}` today) applies the built-in fallback "block private/reserved for VLESS inbounds". A routing LAN-allow alone sends the connection to DIRECT and freedom then blackholes it (`target blocked by a finalrule ... blackholing connection for 1m20s`). The profile must carry explicit `finalRules`, **in order: block own addresses first, then allow LAN CIDRs**; finalRules are first-match (executed).
2. **`finalRules` alone already enforce the whole policy** (executed with an empty `routing.rules`): LAN IP and LAN names pass; own LAN IP, loopback, undeclared private, and names resolving to them are blackholed. Routing rules (D-04) are therefore the fast first layer, `finalRules` the authoritative second layer (also closes the sniffed-domain / DNS-rebinding class, STATE IN-01).
3. **`freedom` resolves domain targets with the system resolver unless `settings.domainStrategy` is set** (executed: `lookup fileserver.corp.local on 10.224.30.1:53: no such host` although Xray's DNS had the answer). LAN names work only with `"domainStrategy": "UseIP"` (or `UseIPv4`) on the DIRECT freedom outbound (`sockopt.domainStrategy` also works). Without it, LAN-02-by-name silently fails.
4. **`skipFallback: true` does NOT mean "do not fall back when the internal server fails".** It only removes that server from the fallback list used for *other* domains. With the internal server down, a matched name still falls through to `localhost` (executed: both `skipFallback` true and false resolved `example.com` via the system resolver). The no-fallback behaviour of D-06 needs the **global `dns.disableFallbackIfMatch: true`** (executed: matched name then fails, never reaches `localhost`). Residual: for domains ending in `.local` the built-in `localhost` server is in the matched list too, so `disableFallbackIfMatch` cannot prevent a system-resolver attempt for `*.local` (executed). Its answer still passes the IP rules.

**Primary recommendation:** render, when `xvpn_node_lan_cidrs` is non-empty: routing rules (own BLOCK, LAN DIRECT, blocked BLOCK) + DIRECT freedom with `domainStrategy: UseIP` and `finalRules` `[block own, allow LAN]` + `dns` block (`disableFallbackIfMatch: true`, per-server `domains` with `domain:` prefix and `skipFallback: true`, trailing `"localhost"`); extend `enforce_declared` to require all of it; keep the no-LAN rendering byte-identical to Phase 3. Test on the VM with a netns+veth LAN host on the node VM.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| LAN access decision (routing + finalRules) | Node host: Xray in `remnanode` | Panel (stores the profile) | The decision is enforced in Xray on the node; the Panel only stores/pushes the config |
| Profile rendering (own addresses, CIDR validation) | Ansible role `node` on the node host (facts) | Module `remnawave_config_profile` (enforcement) | Own addresses exist only in node facts; the module is the guard against override drift |
| LAN-DNS resolution | Node host: Xray built-in DNS | LAN DNS servers (operator) | `dns` block lives in the profile; system resolver stays for everything else |
| Reachability of LAN | Node host network (host netns, `Network=host`) | Operator LAN / router | Egress from the host netns uses the host routing table |
| e2e proof | Molecule VM tier (node VM hosts the LAN netns) | Tier-1 selfsteal gate | Only the VM tier has real SELinux + `container_t` + host networking |

## Standard Stack

No new packages. Everything used is already pinned in the repo. [VERIFIED: repo grep + Phase 3 research] 

### Core
| Component | Version | Purpose | Why Standard |
|-----------|---------|---------|--------------|
| Xray-core inside `docker.io/remnawave/node` | 26.11.9 (image 3.4.6) | Routing, freedom finalRules, DNS | Already pinned; reproduced here with `Xray-linux-64.zip` sha256 `b651f7e1d9966ee2c1b1ee1bf8b52c72771824d3065dce96bbc8bcc19ed95f82` (matches `extensions/molecule/node-vm/prepare.yml`). `xray version` printed `Xray 26.11.9 ... go1.27.3` [VERIFIED: executed this session] |
| Python stdlib `ipaddress` | Python 3.12 on Panel host | CIDR validation inside `remnawave_config_profile` | No dependency; modules already run on the Panel host |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| stdlib `ipaddress` in the module | `ansible.utils.ipaddr` / `cidr_merge` | Adds a collection dependency plus `netaddr` on the controller; core has no ip filters (checked `ansible-doc -t filter -l`). Prefer module-side validation. |
| `dnsmasq` for the LAN-DNS stub in the VM | 40-line Python UDP responder (stdlib) | No package install, deterministic records, can log queries. Recommended. |
| Third VM as LAN host | netns + veth on the node VM | Saves ~1.5-2 GiB RAM and ~3 min of CI per leg. Recommended. |

**Installation:** none. **Package Legitimacy Audit:** not applicable, this phase installs no external packages (VM test helper is a stdlib Python script).

## Architecture Patterns

### System Architecture Diagram

```
Client (Xray, Reality Vision) --443--> remnanode Xray (single inbound, sniffing routeOnly)
   |
   v  destination (IP, or domain)
 routing (domainStrategy IPIfNonMatch; for a domain: resolve via Xray DNS, then ip rules):
   1. ip = own addresses + loopback ........ BLOCK
   2. ip = xvpn_node_lan_cidrs ............. DIRECT
   3. ip = xvpn_node_blocked_cidrs ......... BLOCK
   4. (default) ............................ DIRECT
   |
   v DIRECT = freedom { domainStrategy: UseIP, finalRules:
   |           [ block own, allow LAN ] ; fallback: block private/reserved for VLESS inbounds }
   |   (checks every resolved IP BEFORE dial and the actual remote IP AFTER dial)
   v
 LAN host / internet

 Domain names:  dns.servers = [ {LAN-DNS ip, domains:[domain:corp.local], skipFallback}, ..., "localhost" ]
                disableFallbackIfMatch=true ; the DNS query itself re-enters routing (rules 1-3):
                a LAN-DNS server outside xvpn_node_lan_cidrs is BLOCKED (executed) -> must be asserted.
```

### Recommended change set
```
roles/node/defaults/main.yml            + xvpn_node_lan_cidrs: [], xvpn_node_lan_dns: []
roles/node/meta/argument_specs.yml      + both options (list[str]; list[dict{domains,servers}])
roles/node/tasks/<validate/own>.yml     + validation + xvpn_node_own_cidrs fact (runs on the node host, before register)
roles/node/templates/config-profile.json.j2   conditional LAN branch (routing rules, DIRECT settings, dns)
roles/node/tasks/register.yml           + pass required_own_cidrs / required_lan_cidrs / required_dns to the module
plugins/modules/remnawave_config_profile.py   enforce_declared extended (D-05)
extensions/molecule/shared/templates/test-sink-override.json.j2   must become LAN-aware or be dropped in node-vm
extensions/molecule/{node-vm,shared}/...  LAN stand + cases
scripts/selfsteal/{render.yml,run.sh}   LAN cases in the Tier-1 gate (optional but cheap)
README.md                               LAN section
```

### Pattern 1: LAN-mode profile (verified shape)

Source: executed `srv_full.json` against Xray 26.11.9 (scratchpad); schema from https://xtls.github.io/en/config/outbounds/freedom.html [CITED]. Only the keys that differ from Phase 3 are shown; the inbound is untouched.

```jinja
{# only when xvpn_node_lan_cidrs | length > 0 #}
"outbounds": [
  {"tag": "DIRECT", "protocol": "freedom",
   "settings": {
     "domainStrategy": "UseIP",
     "finalRules": [
       {"action": "block", "ip": {{ xvpn_node_own_cidrs | to_json }}},
       {"action": "allow", "ip": {{ xvpn_node_lan_cidrs | to_json }}}
     ]}},
  {"tag": "BLOCK", "protocol": "blackhole"}
],
"routing": {
  "domainStrategy": "IPIfNonMatch",
  "rules": [
    {"type": "field", "ip": {{ xvpn_node_own_cidrs | to_json }},     "outboundTag": "BLOCK"},
    {"type": "field", "ip": {{ xvpn_node_lan_cidrs | to_json }},     "outboundTag": "DIRECT"},
    {"type": "field", "ip": {{ xvpn_node_blocked_cidrs | to_json }}, "outboundTag": "BLOCK"}
  ]
},
"dns": {
  "disableFallbackIfMatch": true,
  "servers": [
    {"address": "<lan dns ip>", "port": 53, "domains": ["domain:corp.local"], "skipFallback": true},
    "localhost"
  ]
}
```
- One `servers[]` entry per (server, group) pair, each carrying the group's `domains`; the template prefixes each operator domain with `domain:` (operator gives bare names, validated by regex; this blocks `geosite:`/`regexp:` injection and `full:` ambiguity).
- Omit the `dns` block entirely when `xvpn_node_lan_dns` is empty (Phase 3 DNS behaviour); keep `domainStrategy: UseIP` + `finalRules` whenever LAN is on.
- With `xvpn_node_lan_cidrs: []` the template must render exactly the Phase 3 document (`"settings": {}`, one routing rule) so an upgrade does not PATCH the profile (a PATCH restarts every node of the profile, Phase 3 finding 4).
- `own` list is first in BOTH routing and finalRules. In finalRules this is required: executed `allow LAN` before `block own` let the node's own LAN IP through (`NODEOWNLAN` returned); `block own` first blocked it.

### Pattern 2: own-address set
> **Superseded in part (2026-11-29):** own IPv6 is now the interface subnet capped at /64 (prefix max(fact prefix, 64)), uncovered addresses /128 — see Open Question 2 and Plan 04-01.

`xvpn_node_own_cidrs` = sorted unique of `ansible_all_ipv4_addresses` (as `/32`) + `ansible_all_ipv6_addresses` excluding `fe80::/10` (covered by `xvpn_node_blocked_cidrs`; as `/128`) + `xvpn_public_ip` (README: "Expected public IPv4 given directly") + `127.0.0.1/32` + `::1/128`.
- Facts exclude loopback: `ansible localhost -m setup` printed `ansible_all_ipv4_addresses: ["10.88.0.15"]` with no `127.0.0.1` [VERIFIED: executed, ansible-core 2.22.0]. Add loopback explicitly.
- Compute it in a task on the node host (`ansible_facts` there) and `set_fact`, then reference in register.yml. The register block uses `delegate_to` the Panel; do not rely on facts resolving inside the delegated block.
- Facts must be gathered before this task: `playbooks/node.yml` has `gather_facts: true` [VERIFIED: playbooks/node.yml:5,28]; `side_effect.yml` also gathers (line ~35 `gather_facts: true`).
- Drift: any address change rewrites the profile and restarts the node's Xray. IPv4 DHCP address changes are a legitimate re-converge. IPv6 temporary (privacy) addresses would rotate and cause churn; recommended v1 handling: take IPv6 addresses only from `ansible_facts` interfaces' `scope == 'global'`; document that a static address is recommended; warn rather than fail. See Open Question 2.

### Pattern 3: enforce_declared extension (D-05)
Current code [VERIFIED: plugins/modules/remnawave_config_profile.py:160-216]: checks `domainStrategy in ("IPIfNonMatch","IPOnDemand")`, `sniffing.routeOnly`, and that some rule with `outboundTag == block_tag` has `set(required_cidrs) <= set(r.get("ip"))`. New optional params (all default empty = Phase 3 behaviour):
- `required_own_cidrs`: a BLOCK rule covering every entry must exist **and** its index must be lower than the index of any rule whose `ip` intersects `required_lan_cidrs`; the DIRECT outbound's `finalRules` must start with a `block` rule covering all own CIDRs placed before every `allow`.
- `required_lan_cidrs`: a non-BLOCK rule covering them must sit after the own rule and before the blocked rule; `finalRules` must contain an `allow` covering them; the DIRECT freedom outbound must have `settings.domainStrategy` in `UseIP/UseIPv4/UseIPv6` (not `AsIs`).
- `required_dns_domains` (optional): every `dns.servers[].domains` entry present, and `dns.disableFallbackIfMatch` true.
- Reject an override that adds an `allow` finalRule or a routing DIRECT rule for an address inside own CIDRs (D-04 "открыть адрес ноды переменной нельзя"): simplest is to require own BLOCK as the first element of both lists and to compare the whole `ip` list rather than a subset.
- The override merge is `combine(recursive=True)`; lists are replaced, so an override of `routing.rules`, `outbounds` or `dns.servers` replaces the managed ones. The existing module message pattern ("must keep that rule") applies.

### Anti-Patterns to Avoid
- **LAN-allow in routing only.** freedom blackholes the connection (executed). Always pair with `finalRules`.
- **`allow` before `block own` in finalRules.** Own LAN IP becomes reachable (executed).
- **Relying on `skipFallback` for "no external fallback".** It does not do that (executed). Use `disableFallbackIfMatch`.
- **Omitting freedom `domainStrategy`.** LAN names resolve through the node's system resolver at dial time and fail; names appear to work in routing (Xray DNS) but not at connect.
- **A LAN-DNS server outside `xvpn_node_lan_cidrs`.** DNS queries are routed through rules 1-3 and blocked (executed: the server outside the LAN subnet received zero queries; the request timed out). Assert instead of adding an `inboundTag` rule.
- **Putting a LAN-DNS server at an own address.** Rule 1 blocks DNS queries to it too.
- **Test sink on loopback in LAN mode.** Loopback is an own address; D-04 forbids opening it, and `test-sink-override.json.j2` replaces `outbounds` and `routing.rules` wholesale (it would drop the LAN rules). Move the sink to the LAN host (below).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Blocking names that resolve to forbidden IPs | Own DNS filter/proxy | Xray routing `IPIfNonMatch` + freedom `finalRules` (checks every resolved IP before dial and the real peer after dial, [CITED: xtls.github.io/en/config/outbounds/freedom.html]) | Executed: `own.corp.local`, `priv.corp.local`, `localhost` all blocked with routing empty |
| Per-domain DNS server selection | A resolver sidecar / dnsmasq on the node | Xray `dns.servers[].domains` | Executed; no extra process, no extra port |
| CIDR parsing/overlap | Regex-only Jinja | stdlib `ipaddress` in the module | `ip_network(strict=True)`, `.subnet_of()`, `.overlaps()` |
| LAN host in CI | A third VM or real LAN | `ip netns` + veth on the node VM | Gives a declared subnet, an undeclared private, link-local and ULA, all on one box |

## Common Pitfalls

### Pitfall 1: LAN names fail although Xray DNS knows them
**What goes wrong:** curl through the client to `fileserver.corp.local` returns an empty reply; the server log says `proxy/freedom: failed to get IP address for domain ... lookup ... on <system resolver>:53: no such host`.
**Why:** freedom `settings.domainStrategy` defaults to resolving with the Go system resolver, bypassing `dns.servers`.
**How to avoid:** `settings.domainStrategy: UseIP` on DIRECT. **Warning sign:** LAN IP works, LAN name does not. [VERIFIED: executed]

### Pitfall 2: `skipFallback` misread
See Finding 4. The correct trio: per-server `skipFallback: true` (keeps internal servers out of the list used for public names, so no public name is ever sent to the internal server; executed: the internal server logs show only `*.corp.local`), global `disableFallbackIfMatch: true` (no system fallback for matched names), and a trailing `"localhost"` for everything else. [VERIFIED: executed]

### Pitfall 3: `.local` zones always get a system-resolver attempt
The built-in `localhost` server is in the matched list for `.local` suffixes (log: `domain fileserver.corp.local will use DNS in order: [UDP:127.9.0.99:5353 localhost]` even with `disableFallbackIfMatch`), while for `corp.example` the order was `[localhost]`-only-after-no-match and the matched name failed hard. Active Directory deployments often use `corp.local`. **Handling:** document it as a known residual (only the name is sent to the node's resolver; any returned IP still passes rules 1-3 and finalRules); add a negative-test note rather than a test; do not claim "no fallback" for `.local` in the README. [VERIFIED: executed]

**Superseded (USER DECISION 2026-11-29, plan-check iteration 2):** the residual is NOT accepted. Plan 04-02 removes the built-in `localhost` server from the LAN-mode dns block (Xray attaches its local-TLD matchers to it) and resolves non-LAN names through explicit upstream servers (`xvpn_node_dns_upstreams`, default: the node's resolv.conf nameservers) reached through a dns-tag route (`inboundTag: [xvpn-dns]` -> `DNS-DIRECT`); Task 1 of Plan 04-02 spikes this on Xray 26.11.9 first and stops at a decision checkpoint (accept residual / reject `.local`) if no configuration closes it.

### Pitfall 4: blackholed connections hang, they do not reset
finalRules blocks use a 30-90 s `blockDelay` (`blackholing connection for 1m20s`); routing BLOCK returns an empty reply immediately. Negative tests that go through finalRules time out instead of failing fast. Use `curl --max-time` and assert `rc != 0` plus no marker in the body; do not assert on `Empty reply`. A lower `blockDelay` is an untested option (A4); keep the default and bound the test timeout. [VERIFIED: executed; blockDelay option from docs, value 0 not tested]

### Pitfall 5: the DNS query is itself routed
A name's resolver traffic goes through rules 1-3. A LAN-DNS server outside the declared subnets or on the node itself yields timeouts for every LAN name. Assert at run time (role validation): each server IP is inside some `xvpn_node_lan_cidrs` entry and is not in `xvpn_node_own_cidrs`. [VERIFIED: executed for "outside LAN"; own-address case follows from rule order]

### Pitfall 6: Phase 3 test-sink override and `enforce_declared`
`node-vm.yml` sets `xvpn_node_profile_override` from `test-sink-override.json.j2`, which replaces `outbounds` and `routing.rules`. In LAN mode this would silently remove rules 1-2 and the finalRules (and the new enforcement would then fail the converge, which is the desired signal). The selfsteal gate also renders it (`scripts/selfsteal/render.yml`). Decide per scenario: node-vm drops the override and uses the LAN host as sink; the Tier-1 gate keeps the override for its no-LAN NODE-03 case. [VERIFIED: extensions/molecule/shared/templates/test-sink-override.json.j2, node-vm/vars/node-vm.yml]

### Pitfall 7: PATCH restarts the node and the client drops
Turning LAN on/off re-PATCHes the profile and restarts all nodes of the profile. The test must wait for the node to be connected again and restart the client unit before the next matrix (`remnawave_node` `wait_connected` already exists, Phase 3). [CITED: 03-RESEARCH.md finding 4]

### Pitfall 8: SELinux AVC on new traffic classes
Phase 3 has a zero-AVC gate after client traffic (`verify.yml` "Verify zero AVC on the node VM after the client traffic"). `container_t` will now `name_connect` to a LAN TCP port and send UDP/53 to the LAN DNS. The repo sets no booleans (`grep seboolean roles playbooks` found nothing) and the Phase 3 sink on 18090 passed, so ports like 18100 are probably fine, but UDP/53 and a low-numbered LAN service port are new. Run the LAN matrix **inside** the zero-AVC window; if an AVC appears, prefer `container_connect_any` over any custom module (project constraint). [ASSUMED: not executable here; sandbox has no SELinux VM]

## Code Examples

### Case matrix executed in the spike (use as the e2e specification)

Spike layout (scratchpad, loopback aliases standing in for networks): LAN = `127.9.0.0/24`; node-own-in-LAN = `127.9.0.10`; undeclared private = `127.7.0.5`; own loopback = `127.0.0.1`; blocked list stood in by `127.0.0.0/8` etc.; LAN DNS `127.9.0.53` (`corp.local`), second group `127.9.0.54` (`lab.internal`). Result with the Pattern 1 config (`srv_full`):

| Case (client via socks `--socks5-hostname`) | Expected | Observed |
|---|---|---|
| IP in declared LAN | reachable | `LANHOST` |
| IP of the node itself inside the declared LAN | blocked | blocked (empty reply, routing rule 1) |
| loopback IP | blocked | blocked |
| undeclared private IP | blocked | blocked |
| `fileserver.corp.local` -> LAN IP | reachable | `LANHOST` |
| `app.lab.internal` (second DNS group) -> LAN IP | reachable | `LANHOST` |
| `own.corp.local` -> node's LAN IP | blocked | blocked |
| `priv.corp.local` -> undeclared private | blocked | blocked |
| `localhost` | blocked | blocked |
| `example.com` (public, system resolver) | reachable | HTML returned |
| Host-header spoof: target = loopback, `Host: fileserver.corp.local` | blocked | blocked |
| Host-header spoof: target = node's LAN IP, Host = LAN name | blocked | blocked |
| Host-header spoof: target = undeclared, Host = LAN name | blocked | blocked |
| LAN-DNS server outside LAN cidrs | names fail | no query reached the server; timeout |

Also executed: finalRules only, routing empty -> same allow/deny for IPs and both LAN names; `allow` before `block` -> node's own LAN IP and `own.corp.local` reachable (the negative proof that ordering matters).

### Molecule VM LAN host (design, not executed here)

On the node VM in `prepare.yml` (a new play after the sink play; facts of the node are gathered later at converge, so the veth addresses are included in `xvpn_node_own_cidrs`):

```
ip netns add xvpn-lan
ip link add xvlan0 type veth peer name xvlan1 ; ip link set xvlan1 netns xvpn-lan
node side : 10.77.0.1/24 (declared), 10.78.0.1/24 (undeclared private), 169.254.77.1/16, fd00:77::1/64
netns side: 10.77.0.2/24 (LAN host + DNS), 10.78.0.2/24, 169.254.77.2/16, fd00:77::2/64
listeners (python http.server) in the netns on :18090 with the marker, per address; python UDP DNS stub on 10.77.0.2:53
```
- Persist as systemd units (netns setup oneshot + two listener units with `ip netns exec xvpn-lan`) so a VM reboot in the scenario keeps it; no forwarding sysctl is needed (Xray terminates the connection on the node, no routing between hosts).
- node-vm vars: `xvpn_node_lan_cidrs: [10.77.0.0/24]`, `xvpn_node_lan_dns: [{domains: [corp.test], servers: [10.77.0.2]}]`; the DNS stub answers `fileserver.corp.test -> 10.77.0.2`, `own.corp.test -> 10.77.0.1` (node's own LAN IP), `priv.corp.test -> 10.78.0.2`. Avoid `.local` in the stand.
- Matrix runs in `shared/verify_client.yml` (new variable `xvpn_verify_lan: on|off`): positive `client-lan-ip` (10.77.0.2:18090 marker), `client-lan-name` (fileserver.corp.test), negative `client-private-node-ssh` (`10.77.0.1:22` = node LAN IP inside the declared subnet; keep `127.0.0.1:22`), `client-private-undeclared` (10.78.0.2), `client-private-linklocal` (169.254.77.2), `client-private-ula` (`[fd00:77::2]`), `client-private-domain-own` (own.corp.test), `client-private-domain-undeclared` (priv.corp.test), `client-private-domain-localhost`. Assert `rc != 0` and marker absent; give each negative `--max-time` long enough only for the blackhole to be irrelevant (10 s as Phase 3).
- LAN-off leg (success criterion 3, "нода без LAN блокирует всё приватное"): after the LAN-on matrix, a play re-runs `roles/node tasks_from: register` with `xvpn_node_lan_cidrs: []` (same pattern as the profile-drift repair in `side_effect.yml`), waits for the node, restarts the client unit, and re-runs the Phase 3 negatives plus `10.77.0.2` expecting blocked. The Tier-1 gate can also carry a no-LAN render check (the existing gate already renders the production template with empty LAN).
- The node `xvpn_public_ip`/NAT own-address case needs no VM leg: add an Ansible-level (container tier) assertion that `xvpn_public_ip` appears in `xvpn_node_own_cidrs`.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Routing rule only (`geoip:private` / CIDR block) | `freedom.finalRules` with default fallback blocking private/reserved for proxy inbounds | Xray 26.x (introduction version not stated in docs) | LAN needs explicit `allow` finalRules; own addresses need an explicit `block` ahead of it |
| Per-server `skipFallback` as "no fallback" | global `disableFallbackIfMatch` | present in 26.11.9 (executed) | Correct way to forbid system-resolver fallback for matched names |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `container_t` TCP/UDP to the LAN host and UDP/53 raise no AVC under enforcing | Pitfall 8 | A `container_connect_any` boolean task (and a role-level seboolean) is needed; surfaces only in the VM tier |
| A2 | netns+veth LAN host works unchanged with `Network=host` rootless remnanode and firewalld on the node VM (no extra rules needed for outbound traffic) | VM design | The stand needs a small firewalld/zone tweak for `xvlan0`; test-only |
| A3 | EL10 server NetworkManager does not enable IPv6 privacy addresses by default, so IPv6 own-address churn is rare | Pattern 2 | Frequent PATCH/restarts on IPv6 hosts; fallback is the global-scope filter + docs |
| A4 | `blockDelay` can be lowered for faster negative tests | Pitfall 4 | None if left default; only test duration is affected (not executed) |
| A5 | Freedom `domainStrategy: UseIP` shares the Xray DNS cache with the routing lookup, shrinking the rebinding window further | Pattern 1 | finalRules (checks all resolved IPs and the real peer) already closes it; only a speed/consistency nicety |

## Open Questions (RESOLVED)

1. **LAN CIDR outside `xvpn_node_blocked_cidrs` (public range declared as LAN).**
   - Known: an allow for a public range is harmless to the policy but pointless and signals an operator mistake; a LAN subnet *wider than* a blocked range (e.g. `0.0.0.0/0`) would open the whole internet path ordering and would also allow the node's public destinations only (own is blocked first).
   - Recommendation: **fail** when a CIDR is not fully contained in one `xvpn_node_blocked_cidrs` entry; reject `/0`..`/7` style supernets by the same containment test (they are not contained). Message names the CIDR. Escape hatch not offered in v1.
   - **RESOLVED (Plan 04-03):** adopted as recommended; `node_lan_errors` fails a CIDR not contained in one `xvpn_node_blocked_cidrs` entry, plus host bits, loopback/0.0.0.0/8 overlap, duplicates and overlaps.
2. **IPv6 in `xvpn_node_lan_cidrs` and own IPv6 addresses.**
   - Known: ULA `fc00::/7` is in the blocked list; own global v6 addresses must be `/128` blocked; privacy addresses rotate.
   - Recommendation: accept IPv6 CIDRs only if contained in the blocked list (ULA); own IPv6 from global-scope facts only; warn on more than one global address; the VM stand covers `fd00:77::/64` as an **undeclared** negative case (declared IPv6 LAN positive is out of the mandatory matrix).
   - **RESOLVED (USER DECISION 2026-11-29, Plans 04-01, 04-03):** v1 supports IPv4 LAN only — IPv6 CIDRs in `xvpn_node_lan_cidrs` and IPv6 LAN-DNS servers are rejected ("IPv6 LAN subnets are not supported in v1"); own IPv6 = global-scope /128, always blocked, NOTICE on more than one; README states IPv4-only LAN. **Revised in review round 1 (e9ad6fa):** own IPv6 = every `all_ipv6_addresses` entry except fe80::/10 and ::1 (superset of global scope, complete from the Plan 04-01 tracer commit). **Revised by USER DECISION 2026-11-29:** each non-link-local interface IPv6 address contributes its interface subnet with prefix max(fact prefix, 64) (a /48 or /56 yields the /64 around the address; /64 or longer stays); addresses without interface data stay /128.
3. **Where own-address CIDRs are computed relative to `delegate_to`.** Recommendation: a node-host task before register.yml's block, `set_fact: xvpn_node_own_cidrs`, passed as module params (`required_own_cidrs` and the rendering variable are the same list).
   - **RESOLVED (Plans 04-01, 04-03):** `roles/node/tasks/lan.yml` runs on the node host (from `main.yml` and at the top of `register.yml`) and sets `xvpn_node_own_cidrs` for EVERY node. USER DECISION 2026-11-29: the own-address block is rendered on every node, LAN or not (no-LAN profile = Phase 3 + own BLOCK; one PATCH + one Xray restart on upgrade); the byte-identical no-LAN recommendation above is superseded.
4. **Fate of the Phase 3 loopback sink in node-vm.** Recommendation: retire it in node-vm (client-sink becomes `client-lan-ip`), keep it in the Tier-1 gate (no-LAN). The plan must state this, since NODE-03 evidence is currently the loopback sink.
   - **RESOLVED (Plans 04-03, 04-04):** the test-sink override is removed from node-vm in Plan 04-03 (the own block covers loopback); node-vm positives become `client-public` and later `client-lan-ip`/`client-lan-name`; the sink unit stays as a negative target; the Tier-1 gate keeps the override for its sink matrix.
5. **`*.local` LAN-DNS names reaching the node resolver when the LAN server does not answer (Pitfall 3).**
   - **RESOLVED (USER DECISION 2026-11-29, Plans 04-02/04-03/04-04):** close through configuration — no `localhost` in the LAN-mode dns block, explicit upstreams without domains, `disableFallbackIfMatch`, a dns-tag route to `DNS-DIRECT`; gate cases `lan-local-name` / `lan-local-down` prove it on Xray 26.11.9; spike first, decision checkpoint on failure; the README describes the closed behaviour, no residual text. User guidance (iteration 3): upstreams come only from the node's resolv.conf (no operator variable); DNS-DIRECT carries finalRules [allow the declared DNS server set on :53 tcp+udp, block all], which makes a loopback resolver such as 127.0.0.53 acceptable; the dns-tag rule preceding the own BLOCK is a recorded D-04 order deviation with that pinned residual; a failed spike stops for a NEW user decision (no pre-committed alternative).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Xray-core binary | Research spike (done), Tier-1 gate | yes (downloaded) | 26.11.9 | - |
| libvirt/vagrant, podman, SELinux VM | VM-tier e2e | no (research sandbox) | - | Run in CI; plan must be written without local VM execution, so the VM stand tasks cannot be pre-validated here |
| `ip netns`, python3 in the node VM | LAN host | yes on EL10 (`iproute`, python3 in the box per Phase 3 stand) | - | [ASSUMED] |
| internet access in sandbox | spike | yes | - | - |

## Validation Architecture

Skipped: `workflow.nyquist_validation` is `false` in `.planning/config.json` [VERIFIED: .planning/config.json]. Test mapping is given in the case matrix above (LAN-04).

## Security Domain

`security_enforcement` is enabled (absent/true, ASVS level 1).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (Reality + Panel users, unchanged) | - |
| V4 Access Control | yes | Default-deny routing + finalRules; own-first ordering enforced by the module (D-05) |
| V5 Input Validation | yes | `argument_specs` types; CIDR validation by `ipaddress`; domain regex; DNS server IP type; `domain:` prefix added by the template, never operator-supplied matchers |
| V6 Cryptography | no | - |
| V14 Configuration | yes | Override cannot remove own-block/LAN ordering; no-LAN render byte-identical to Phase 3 |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Client pivots to node services (SSH, API 2222, Traefik) via the node's LAN IP inside the declared subnet | Elevation of Privilege | Own-address BLOCK first in routing and finalRules (executed) |
| Domain resolving to own/private address (rebinding, attacker DNS) | Tampering | `IPIfNonMatch` + finalRules checking every resolved IP and the actual peer |
| Sniffed Host/SNI spoof to steer routing | Tampering | `routeOnly: true`; executed: Host spoof against loopback/own/undeclared stayed blocked |
| Operator override drops the guards | Tampering | Module enforcement of ordering, finalRules, dns flags |
| Internal name leak to the node resolver after LAN-DNS failure | Information Disclosure | `disableFallbackIfMatch`, no `localhost` in the LAN dns block, explicit upstreams (user decision 2026-11-29: `.local` closed, Plan 04-02 spike) |
| LAN-DNS server abused as resolver for public names | Information Disclosure | per-server `skipFallback: true` (executed: internal server saw only its own domains) |
| Panel host inside the declared LAN becomes reachable by clients | Elevation of Privilege | Document: any host in `xvpn_node_lan_cidrs` is reachable by every client of the node (D-02) |

## Sources

### Primary (HIGH confidence)
- Executed spike against Xray-core 26.11.9 (sha256-verified, scratchpad `.../scratchpad/work/`: `srv_nofinal`, `srv_final`, `srv_final_uip`, `srv_final_sock`, `srv_dnsout`, `srv_sf_*`, `srv_dfim*`, `srv_full`, `srv_order_*`, `srv_finalonly`): all behavioural claims above marked "executed".
- https://xtls.github.io/en/config/outbounds/freedom.html - finalRules schema (`action`, `network`, `port`, `ip`, `blockDelay`), fallback policy, resolve-before/after-dial checks [CITED]
- https://xtls.github.io/en/config/dns.html - `skipFallback`, `disableFallback`, `disableFallbackIfMatch`, `queryStrategy`, `tag`, DNS-query routing and the `IPIfNonMatch` loop-avoidance note [CITED]
- Repo files read this session: `roles/node/templates/config-profile.json.j2` (DIRECT `"settings": {}` line 28, routing line 31, `routeOnly` line 24), `roles/node/vars/main.yml` (blocked list from line 19), `roles/node/defaults/main.yml`, `roles/node/tasks/register.yml`, `plugins/modules/remnawave_config_profile.py` (160-216), `extensions/molecule/shared/verify_client.yml`, `extensions/molecule/shared/templates/test-sink-override.json.j2`, `extensions/molecule/node-vm/{molecule.yml,converge.yml,prepare.yml,side_effect.yml,vars/node-vm.yml,verify.yml}`, `scripts/selfsteal/{run.sh,render.yml}`, `.planning/phases/03-*/03-RESEARCH.md`, `03-REVIEW-DISPOSITION.md`, `STATE.md`.

### Secondary (MEDIUM)
- `ansible localhost -m setup` for facts shape (ansible-core 2.22.0) [VERIFIED: executed].

### Tertiary (LOW)
- SELinux behaviour of `container_t` for LAN ports/UDP-53 (A1), netns+firewalld interplay (A2): not executable in this sandbox.

## Metadata

**Confidence breakdown:**
- Xray routing/finalRules/DNS semantics: HIGH, reproduced on the pinned binary
- Role/module change set: HIGH, grounded in read source
- VM stand design: MEDIUM, not executed (no libvirt/SELinux here)
- SELinux outcome: LOW, flagged A1

**Research date:** 2026-11-29
**Valid until:** until `xvpn_node_image` (Xray 26.11.9) changes; re-run the spike matrix on any image bump (the matrix doubles as the Tier-1 gate extension).
