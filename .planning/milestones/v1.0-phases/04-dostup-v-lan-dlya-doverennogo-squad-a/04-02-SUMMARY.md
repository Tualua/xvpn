---
phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
plan: 02
subsystem: node-profile-lan
tags: [xray, routing, dns, finalRules, selfsteal-gate, ansible-module, tdd]

requires:
  - phase: 04-dostup-v-lan-dlya-doverennogo-squad-a
    provides: always-on own BLOCK, xvpn_node_own_cidrs fact, no-LAN golden and gate leg (plan 04-01)
provides:
  - "LAN branch of roles/node/templates/config-profile.json.j2 (routing, DIRECT finalRules, pinned DNS-DIRECT, localhost-free dns block)"
  - "Options xvpn_node_lan_cidrs / xvpn_node_lan_dns and internal xvpn_node_dns_upstreams_resolved"
  - "extensions/molecule/shared/files/xvpn_lan_dns.py (stdlib UDP DNS stub with a query log)"
  - "Selfsteal gate LAN leg: 28 cases"
  - "remnawave_config_profile guards: required_own_cidrs, required_lan_cidrs, required_dns, required_dns_upstreams, direct_outbound_tag, dns_tag, dns_outbound_tag"
affects: [04-03, 04-04]

actuals:
  tokens: 15900
  tasks: 4
  commits: 4
plan_head_before: 0e443b4220b41bc68d6f1fcb69f27256596503c9
plan_head_after: 536bceb10bf667dc14c3cec028a7e4b3b0e11fa5

tech-stack:
  added: []
  patterns:
    - "A bare Jinja set of mandatory(undefined) is lazy in ansible-core 2.21; force the check inside an if condition"
    - "DNS-DIRECT pinned through freedom finalRules (allow exactly the DNS set on :53, block all) instead of trusting rule order"

key-files:
  created:
    - extensions/molecule/shared/files/xvpn_lan_dns.py
  modified:
    - roles/node/templates/config-profile.json.j2
    - roles/node/defaults/main.yml
    - roles/node/meta/argument_specs.yml
    - roles/node/vars/main.yml
    - scripts/selfsteal/render.yml
    - scripts/selfsteal/run.sh
    - plugins/modules/remnawave_config_profile.py
    - tests/unit/test_config_profile.py

key-decisions:
  - "Spike shape B adopted: no localhost, tag xvpn-dns, disableFallbackIfMatch, skipFallback per LAN entry, plain resolv.conf upstreams"
  - "DNS-DIRECT spelling: network 'tcp,udp', port '53' (JSON string)"
  - "LAN branch fails closed without xvpn_node_lan_validated (set only by lan.yml in plan 04-03)"
  - "Module requires the own rule to carry no narrowing matcher (only type, ip, outboundTag, ruleTag)"

requirements-completed: [LAN-01, LAN-02, LAN-03]

coverage:
  - id: D1
    description: "LAN profile keeps one inbound on 443; own BLOCK, LAN DIRECT, blocked BLOCK in order; DIRECT UseIP with finalRules [block own, allow LAN]"
    requirement: LAN-01
    verification:
      - kind: integration
        ref: "scripts/selfsteal/render.yml assert 'one inbound on 443' + CI selfsteal 536bceb"
        status: pass
      - kind: integration
        ref: "gate cases lan-ip, lan-name, lan-name-second-group, lan-local-name, lan-own-in-lan, lan-loopback, lan-undeclared"
        status: pass
    human_judgment: false
  - id: D2
    description: "Names under a declared LAN-DNS domain (*.local included) never leave their declared servers"
    requirement: LAN-02
    verification:
      - kind: integration
        ref: "gate cases lan-local-down, lan-dns-only-internal, lan-upstream-public"
        status: pass
      - kind: unit
        ref: "tests/unit/test_config_profile.py: test_dns_localhost_string_fails, test_dns_localhost_object_fails"
        status: pass
    human_judgment: false
  - id: D3
    description: "DNS-DIRECT carries only DNS to the declared DNS set on :53; the module pins that shape"
    requirement: LAN-03
    verification:
      - kind: integration
        ref: "gate case dnsdirect-pinned (28 cases) + render assert 'DNS-DIRECT must allow only the DNS set on 53'"
        status: pass
      - kind: unit
        ref: "tests/unit/test_config_profile.py (41 new tests; redirect, extra ip, port 22, range, block-all missing)"
        status: pass
    human_judgment: false

duration: 70min
completed: 2026-11-29
status: complete
---

# Phase 4 Plan 02: LAN profile, .local-proof DNS and module guards Summary

**The node template now renders a LAN mode that a real Vision client uses on the pinned Xray 26.11.9 (IP and names, *.local included, LAN names never reach a foreign resolver, DNS-DIRECT pinned to the DNS set on :53), and the profile module refuses any override that breaks that shape.**

## DNS spike (D-06 .local)

Environment: sha256-pinned Xray 26.11.9 (the zip of `scripts/selfsteal/run.sh`), loopback aliases 127.9.0.x, plain VLESS server and client (routing and DNS semantics do not depend on Reality), loglevel debug, stdlib stubs (this plan's `xvpn_lan_dns.py`). Own set 127.0.0.1/32, 127.9.0.10/32, ::1/128, LAN 127.9.0.0/24, blocked list as in `vars/main.yml`.

**Shape A (research shape: LAN server plus trailing "localhost").** Confirmed the residual: `other.corp.local` with the corp.local stub down is attached to two matchers, `custom:{Domain corp.local}(DNS idx:0)` and `custom:{Domain local}(DNS idx:2)`, and the order line is `[UDP:127.9.0.55:15353 localhost]`. Xray adds the local-TLD matchers to the built-in localhost server, so the name is handed to the node resolver. Also seen: with localhost present a plain upstream is not used for `outside.example.test` (order `[localhost]`).

**Shape B (adopted).** dns `tag` xvpn-dns, `disableFallbackIfMatch` true, LAN entry `domains: [domain:corp.local]` + `skipFallback` true, the upstream stub 127.9.0.99:15353 as a plain entry, no localhost; routing rule 0 `inboundTag [xvpn-dns] -> DNS-DIRECT`; DNS-DIRECT `finalRules` [allow tcp,udp port "15353" ip [127.9.0.55/32, 127.9.0.99/32], block 0.0.0.0/0 and ::/0]; then own BLOCK, LAN DIRECT, blocked BLOCK.

| Criterion | Result | Evidence (xs.log) |
|-----------|--------|-------------------|
| (1) `files.corp.local` with its stub up | pass, answered the LAN marker | `taking detour [DNS-DIRECT] for [udp:127.9.0.55:15353]`, `got answer: files.corp.local. TypeA -> [127.9.0.2]` |
| (2) stub down: `other.corp.local` fails, only the corp.local server listed, upstream sees no corp.local | pass | `domain other.corp.local matches following rules: [custom:{Domain corp.local}(DNS idx:0)]` (no `local` matcher), `will use DNS in order: [UDP:127.9.0.55:15353]`, upstream log holds only `outside.example.test` |
| (3) non-LAN name answered by the upstream stub | pass | `domain outside.example.test will use DNS in order: [UDP:127.9.0.99:15353]` |
| (4) DNS to a loopback upstream passes DNS-DIRECT | pass | `taking detour [DNS-DIRECT] for [udp:127.9.0.99:15353]` |
| (5) client traffic to 127.0.0.1 stays blocked | pass | `accepted tcp:127.0.0.1:18091 [in -> BLOCK]` |
| (6) forced client traffic into DNS-DIRECT: 127.9.0.99:18095 and 127.0.0.1:18091 | pass, no connection (curl timed out, finalRules blackhole delay, RESEARCH A4), listener on 18095 logged 0 requests | `taking detour [DNS-DIRECT] for [tcp:127.9.0.99:18095]` |

B2 was not needed. Observed on the way: `freedom.domainStrategy` is flagged deprecated in 26.11.9 and auto-migrated to `sockopt.domainStrategy` (see Deferred Issues).

SPELLING: network=tcp,udp port=53
(JSON strings: `"network": "tcp,udp"`, `"port": "53"`; the gate test copy rewrites the port to `"15353"`.)

SPIKE: PASS (shape B)

Task 2 (decision checkpoint): not raised, SPIKE PASS.

## Performance

- **Duration:** ~70 min (CI waits and the long local gate harness)
- **Tasks:** 4 (Task 2 not raised); **Commits:** 4
- **Files modified:** 9 (+1 created)

## Accomplishments

- Template LAN branch on top of the always-on own rule; no LAN renders exactly the Plan 04-01 golden (render assert green).
- Gate render asserts: one inbound on 443, no localhost, DNS-DIRECT pinned, IPv6 upstream as /128 with the dns-tag rule ahead of the own BLOCK covering fd00::/64, and a refusal assert for unvalidated LAN inputs.
- Gate LAN leg: 13 new cases, CI prints `selfsteal: OK (28 cases)`.
- Module guards (own, LAN, dns, DNS-DIRECT) with 41 new unit tests (68 in the file, 27 pre-existing unchanged).

## Task Commits

1. **Task 1 (tracer): template LAN branch, options, render asserts** - `5b89beb` (feat)
2. **Task 4 RED: failing own/LAN/dns guard tests** - `5ec60a9` (test; 40 of 41 new tests failed, the 41st, "lan cidrs without own cidrs fails", already passed on the unknown-parameter error)
3. **Task 3: gate LAN leg and DNS stub** - `49f43ac` (test)
4. **Task 4 GREEN: module guards** - `536bceb` (feat; unit 68 OK, check.sh OK, CI lint, gate, selfsteal success)

RED semantic assessment: every one of the 40 failing tests failed on the planned assertion or on the module rejecting the new parameters (`required_own_cidrs` and others unknown), none on import, syntax or fixture faults; the 27 pre-existing tests were green. The `check tdd-red-evidence` classifier was not run: the plan is `type: execute` with a tdd task, not a `type: tdd` plan.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `mandatory` inside a bare Jinja `set` never fails in ansible-core 2.21**
- **Found during:** Task 1 (the unvalidated-render assert did not fail)
- **Issue:** `{% set x = undefined_var | mandatory('msg') %}` is lazy; the value is never consumed, so the guard was a no-op (also for `| to_json`).
- **Fix:** the guards are `if (... | mandatory(msg)) is none` conditions, which force evaluation; an empty resolv.conf list fails with the same message through an undefined name.
- **Files modified:** roles/node/templates/config-profile.json.j2
- **Commit:** 5b89beb

**2. [Rule 2 - Missing critical] Own rule must not be narrowed**
- **Issue:** a first rule `{ip: own, port: 80, BLOCK}` would satisfy "first rule is an own BLOCK" while blocking almost nothing.
- **Fix:** the module requires the own BLOCK to carry only `type`, `ip`, `outboundTag`, `ruleTag`; a plain dns entry whose address is also a declared LAN server is refused (names outside its domains would reach it).
- **Commit:** 536bceb

None other; the Task 2 checkpoint was not raised.

## Issues Encountered

- No podman in the dev container: the LAN leg was run locally against a patched copy of `run.sh` (fake podman, `openssl s_server` as the Reality target, cert probe stubbed). All 13 LAN cases and nolan cases passed locally; the Traefik-dependent cases failed there as expected. The real proof is CI selfsteal for 536bceb (`selfsteal: OK (28 cases)`).

## Deferred Issues

- Xray 26.11.9 logs `freedom.domainStrategy setting is deprecated and will be removed` (auto-migrated to `sockopt.domainStrategy`). The plan fixes the shape to `settings.domainStrategy: UseIP`; it works on the pinned version. The node image (remnawave/node 3.4.6) ships its own Xray: Plan 04-04 (node-vm against a real Panel) should confirm the field there, and a later plan should move to `sockopt` if the spelling is removed.
- Plan 04-03 validation must reject a LAN DNS server that equals a resolv.conf nameserver: the module refuses a plain entry for a declared server address.

## Known Stubs

None.

## Threat Flags

None (no new network surface beyond the plan's threat model; the DNS stub is test tooling bound to loopback).

## Self-Check: PASSED

Files exist (template, defaults, specs, vars, render.yml, run.sh, stub, module, tests, this summary); commits 5b89beb, 5ec60a9, 536bceb in history; CI for 536bceb: lint, gate, selfsteal success, selfsteal log shows `selfsteal: OK (28 cases)` with all `ok lan-*`, `ok dnsdirect-pinned`, `ok nolan-own-public`; local check.sh OK, unit 68/68.
